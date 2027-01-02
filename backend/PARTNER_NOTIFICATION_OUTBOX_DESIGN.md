# AIZAD partner notification outbox — implementation design

## Status

Implemented on the production-foundation branch. The latest lease-token and migration-ordering changes are awaiting exact-head CI verification. The submission route writes the private submission and its outbox event in one transaction; SMTP delivery runs through the separate bounded CLI worker. Production scheduling and live delivery verification remain deployment gates.

## Why change

The current flow commits a partner submission, then claims and sends an SMTP notification in the request. The atomic claim and 15-minute lease prevent simultaneous sends for the same row, but delivery still has two important limits:

- The HTTP request is coupled to SMTP availability and latency.
- SMTP can accept a message and the process can fail before the database records `sent`; a retry can then send a duplicate. SMTP alone does not provide an end-to-end exactly-once guarantee.

## Proposed data model

Add a dedicated `partner_notification_outbox` table rather than continuing to grow delivery state on `project_partner_submissions`.

Suggested fields:

- `id`: primary key.
- `submission_id`: non-null FK to `project_partner_submissions.id`, cascade only if product policy explicitly permits deleting the private submission; otherwise RESTRICT.
- `event_type`: bounded string, initially `partner_submission_received`.
- `status`: `pending`, `sending`, `sent`, `failed`, or `dead_letter`.
- `attempt_count`: non-negative integer, default 0.
- `available_at`: UTC timestamp controlling retry eligibility.
- `locked_at` and `locked_by`: lease/worker ownership metadata.
- `last_error`: bounded, sanitised operational error; never credentials or message body.
- `provider_message_id`: nullable provider identifier when available.
- `created_at` and `updated_at`: UTC timestamps.

Add a unique constraint on `(submission_id, event_type)` to make event creation idempotent. Add an index supporting pending/retry scans, such as `(status, available_at, id)`, and an index on `(submission_id)`.

## Transaction and request flow

1. Validate the public partner submission as today.
2. Insert the private submission and its outbox event in the same database transaction.
3. Commit once. Return the accepted response without waiting for SMTP.
4. Never create a public project or offer from this event.
5. Do not put partner contact details, message text, documents, or credentials in the outbox payload. The worker can load the submission by its FK and compose the minimal existing alert.

This transaction is the key guarantee: a committed submission has a committed notification event, and a rolled-back submission has no orphan event.

## Worker behaviour

- Run a separate Flask CLI command or dedicated worker process; do not run delivery in the request thread.
- Claim a bounded batch in a short transaction. On PostgreSQL, use row-level locking with `FOR UPDATE SKIP LOCKED`; commit the claim before network I/O. Define and test an explicit SQLite development/test fallback rather than assuming SQLite has equivalent locking.
- Use a lease with a worker identifier and expiry. Recover abandoned `sending` rows after lease expiry.
- Send outside the claim transaction, then persist the outcome in a new transaction.
- Retry transient SMTP/network errors with capped exponential backoff and jitter. Set a maximum attempt count and move exhausted events to `dead_letter`.
- Treat invalid recipient/configuration errors as operationally blocked, not as an infinite hot retry loop.
- Ensure a worker crash before sending is recoverable. A crash after SMTP accepts but before the database records success can still cause a duplicate with ordinary SMTP; document this as at-least-once delivery.
- If a future email provider supports idempotency keys, use the outbox event's stable identifier as the provider key. Do not claim this capability for generic SMTP.

## Security and operations

- Keep the alert body minimal and free of private contact details, as in the current implementation.
- Keep SMTP credentials in deployment secrets; never persist them in outbox rows or logs.
- Sanitize/truncate provider errors before persistence and exclude message bodies and credentials.
- Expose delivery state only to authorised administrators. Public submission responses must not reveal recipient addresses or internal errors.
- Add metrics/logging for pending count, oldest pending age, attempts, failures, dead letters, and worker heartbeat; avoid logging personal data.
- Configure a scheduled worker or continuously running worker with documented shutdown and health behaviour. A scheduler must not run multiple uncoordinated send loops without using the database claim protocol.

## Migration and rollout gates

1. Add the outbox table and indexes in a forward-only Alembic migration; do not remove the existing notification columns in the same release.
2. Update submission creation to insert the outbox event atomically.
3. Add the worker command and admin visibility/retry controls against outbox records.
4. Add tests for transaction atomicity, idempotent event creation, concurrent claims on PostgreSQL, SQLite fallback behaviour, lease recovery, transient retry/backoff, max attempts/dead-letter, missing SMTP config, sanitised errors, and worker crashes at each boundary.
5. Run clean SQLite and PostgreSQL migrations and full suites; rehearse upgrade against a sanitised representative existing database.
6. Deploy the worker only after persistent PostgreSQL, secrets, monitoring, and an operational schedule are configured.
7. Retain old notification fields until all old rows are reconciled and a later migration explicitly retires them.

## Delivery guarantee

The practical target is durable, at-least-once notification delivery with idempotent event creation and controlled retries. Exactly-once email delivery cannot be guaranteed by a database transaction plus generic SMTP because the mail server and database do not share a transaction. The system must tolerate and document a rare duplicate rather than silently lose a committed notification.


## Repository implementation checkpoint

The additive implementation now exists on the production-foundation branch:

- ORM model `PartnerNotificationOutbox` with a unique submission/event constraint and ready-queue index.
- Alembic revision `0020_partner_notification_outbox`.
- Bounded CLI worker command: `flask --app run:app process-partner-notification-outbox`.
- Claims use portable conditional updates; leases recover abandoned `sending` events.
- A unique per-claim lease token fences stale workers, including when a worker identifier is reused. The follow-on Alembic revision is ordered after the existing source-default revision.
- Retry backoff, maximum attempts, dead-letter handling, and tests for success/retry/disabled-recipient/lease-recovery paths.

**Current operational boundary:** the public partner-submission route now inserts the outbox event in the same transaction as the submission, and the admin retry endpoint queues/requeues outbox events. The worker is implemented and covered by the current CI suite, but it is not scheduled in `render.yaml`; configure and monitor a hosted scheduled job before enabling production partner intake. No live SMTP delivery has been verified.

**Reliability boundary:** lease finalization checks both the worker identifier and unique per-claim lease token, preventing a delayed worker from finalizing a later claim even if the worker identifier is reused. Generic SMTP still provides at-least-once delivery, not exactly-once delivery, across the SMTP/database boundary.
