# AIZAD production setup and database migrations

## Required environment variables

Set these in the backend hosting provider:

- `SECRET_KEY`: unique random secret, never commit it.
- `JWT_SECRET_KEY`: a separate unique random secret.
- `DATABASE_URL`: persistent PostgreSQL connection string. Do not use SQLite for a deployed multi-user service.
- `FRONTEND_ORIGINS`: comma-separated exact frontend origins.
- `FRONTEND_BASE_URL`: canonical frontend origin used to build verification and password-reset links (no trailing slash required).
- `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`: SMTP delivery settings. Use a provider app password/API-backed SMTP credential, never a personal account password.
- `MAIL_USE_TLS`: defaults to `true`; use an SMTP submission endpoint that supports STARTTLS (typically port 587).
- `MAIL_TIMEOUT`: SMTP connection timeout in seconds; defaults to 10.
- `AIZAD_PARTNER_NOTIFY_EMAIL`: private admin mailbox for new builder/owner partner-submission alerts. This is required by the production configuration; use an inbox monitored by the AIZAD operations team.

The API intentionally refuses to start on Render if a required secret/database URL is missing or if the configured database is SQLite. Configure the database URL before deploying.

## Local setup

1. Create and activate a Python virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and set local values.
4. Initialize an empty local database with `flask --app run:app db upgrade`.
5. Start the API with `python run.py`.

## Migration workflow

Run these commands from the `backend/` directory:

- Check current revision: `flask --app run:app db current`
- View migration history: `flask --app run:app db history`
- Apply pending migrations: `flask --app run:app db upgrade`
- Generate a new migration after changing models: `flask --app run:app db migrate -m "describe schema change"`
- Review the generated migration carefully before committing it.

The application no longer calls `db.create_all()` during server startup. Schema changes must be applied explicitly through versioned migrations.

## Existing database adoption — read before deploying

The first revision, `0001_initial_schema`, describes only the original four-table baseline: `users`, `properties`, `saved_properties`, and `reviews`. It is not a snapshot of the current ORM models. Later revisions add tables and columns; for example, inquiries, reports, appointments, token fields, uploaded-image assets, and the Pune project directory are introduced after the baseline.

**Important: do not assume an existing EstateX database is at revision 0001.** Older application versions may have called `db.create_all()` after additional models were introduced, so the live database may already contain tables or columns that later Alembic revisions expect to create. Stamping such a database at 0001 and running the full upgrade can fail on existing objects or, worse, leave schema/data semantics inconsistent.

For an existing EstateX database:

1. Take a verified backup and rehearse restoring it into an isolated staging database.
2. Record the complete table, column, index, unique-constraint and foreign-key inventory, plus the current `alembic_version` value if present.
3. Compare the actual schema against the historical migration sequence, not just today's `backend/app/models.py`. The current ORM models include fields and relationships introduced by later migrations (for example `users.appointment_lock_version`, `users.auth_token_version`, `users.avatar_asset_id`, and tables created by revisions 0003–0019).
4. Determine the exact highest revision whose schema is already fully present, and verify that every intervening migration's data transformation has also been satisfied. A matching table name alone is not sufficient.
5. If the database contains only the exact original four-table baseline and no later migration objects, check for duplicate save/review pairs using the read-only queries below. Only after an isolated restore-and-adoption rehearsal proves the procedure safe may an operator stamp `0001_initial_schema` and apply later revisions.
6. If any later tables, columns, constraints, indexes, or data transformations already exist outside Alembic history, **stop**. Do not stamp 0001 or run `upgrade` blindly. Prepare a database-specific adoption migration/reconciliation plan, test it on the restored staging copy, and have it reviewed before production.

For a genuinely empty database, use `flask --app run:app db upgrade`; do not stamp it. Never delete, recreate, or blindly stamp a production database. This repository has not yet rehearsed adoption against a representative existing EstateX database, so no existing-database stamp procedure is currently approved.

### Duplicate preflight queries

Run these read-only queries before applying revision `0002_unique_user_property`:

```sql
SELECT user_id, property_id, COUNT(*)
FROM saved_properties
GROUP BY user_id, property_id
HAVING COUNT(*) > 1;

SELECT user_id, property_id, COUNT(*)
FROM reviews
GROUP BY user_id, property_id
HAVING COUNT(*) > 1;
```

If either query returns rows, resolve duplicates according to a reviewed data-retention rule before retrying the migration. The migration deliberately stops rather than deleting records automatically.


## Buyer and seller inquiry API

All inquiry routes require a valid access token:

- `POST /api/inquiries/`: buyer sends a 10–2,000 character message for an available property.
- `GET /api/inquiries/sent`: buyer views their sent inquiries.
- `GET /api/inquiries/inbox`: seller views inquiries for their own listings.
- `PATCH /api/inquiries/<id>/status`: only the listing owner may mark an inquiry `contacted` or `closed`.

Public property payloads and inquiry records do not expose email addresses or phone numbers. The current inquiry workflow is an in-app lead/message record; email/push notifications and real-time chat are not implemented yet.

Property deletion through `DELETE /api/properties/delete/<id>` archives the listing by setting `is_available=false`; it does not physically delete the row. Archived listings disappear from public search, detail pages, the owner's active listings, and saved-property results. Inquiry, appointment, review, report, and moderation history remains attached for support and audit purposes. New reviews are rejected and hidden for archived listings. Sellers cannot accept or reschedule pending visits after archiving, and buyers cannot accept a previously proposed reschedule after archiving; buyers can still cancel their existing visit requests.

## Deployment order

1. Provision persistent PostgreSQL and configure the database URL and application secrets.
2. Back up the current database (if any) and verify the restore procedure.
3. Apply or baseline migrations using the correct procedure above.
4. Deploy the single-origin Docker web service from the repository root using `render.yaml`.
5. Verify `/api/health` returns HTTP 200 and exercise signup, login, listing, save, and review flows against the deployed service.

Do not merge or declare production readiness based only on a successful build. A live deployment and real workflow verification are still required.

## Verification

From `backend/` run:

```bash
python -m compileall -q app run.py migrations
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/estatex_test pytest -q tests
TEST_DATABASE_URL=sqlite:// pytest -q tests
```

The health endpoint `/api/health` checks database connectivity and returns HTTP 503 if the database cannot be reached. It does not expose connection strings or exception details.


## Pune project directory and builder/owner partner intake

The Pune project directory is a separate, source-controlled catalogue; it is not the same as user-created property listings.

- Public read endpoints: `GET /api/projects/` and `GET /api/projects/stats`.
- Public partner intake: `POST /api/projects/partner-submissions`. The submitter must confirm authority to represent the organisation/project and rights to share the submitted information. The endpoint validates the contact/project fields and accepts only absolute HTTP(S) project URLs without embedded credentials.
- Partner submissions are private and remain pending. Submitting a form does not create a public project, verify ownership/RERA status, or grant AIZAD permission to publish. Admin review is an operational screening step, not independent legal, RERA, ownership, or data-rights verification.
- Admin-only queue: `GET /api/admin/partner-submissions?status=pending|reviewed|rejected|all&page=1&per_page=25`. Admins can review/reject with `PATCH /api/admin/partner-submissions/<id>`; decisions are written to the moderation audit log.
- Each submission and its `partner_notification_outbox` event are committed in the same database transaction. The public request does not send SMTP mail synchronously, so a mail outage does not block intake. The alert contains only the submission ID, organisation, project name and locality; it deliberately excludes private contact details.
- A separate worker must deliver queued alerts. From `backend/`, run `flask --app run:app process-partner-notification-outbox`; each run claims and processes up to 25 due events. **This command is not automatically scheduled by the current `render.yaml`**. Before enabling production partner intake, configure a hosting-platform cron/scheduled job (for example, every five minutes, subject to the hosting plan) with the same application environment and database. Monitor job exit status and outbox backlog/dead-letter events.
- Delivery is at-least-once, not exactly-once: if SMTP accepts a message but the worker crashes before recording `sent`, a later lease recovery may send a duplicate. Admin retry via `POST /api/admin/partner-submissions/<id>/notify` only queues/requeues an event and returns HTTP 202; it does not send mail inline. A successful alert is not proof that a submission is verified.
- Do not ask partners to upload identity documents or confidential files through the public form. Collect only minimum evidence through an approved secure channel during manual review.
- Before importing or publishing any project/offer, verify the source's licence/terms, written display rights, authority, MahaRERA information where applicable, and source provenance. Availability older than seven days or not checked is displayed as `unknown`.

## API abuse protection

On Render, the limiter derives its key from the first, IP-validated address in `X-Forwarded-For`, following Render's published guidance for its Cloudflare/load-balancer ingress. A Render staff response has specifically stated that the first address in this list is the real client IP. Other environments use the direct socket address. Do not copy this strategy to a different proxy topology without verifying its header ordering and sanitization; forwarded headers are untrusted unless the ingress proxy overwrites or safely constructs them. A live Render deployment test is still required before treating IP-based limits as verified.

The API applies request limits to high-risk write/authentication endpoints:

- Signup: 5 attempts per hour per client IP.
- Login: 5 attempts per minute per client IP.
- Refresh: 10 attempts per minute per client IP.
- Logout: 20 attempts per minute; CSRF bootstrap and current-session lookup: 60 requests per minute per client IP.
- Email verification resend: 3 attempts per hour per client IP.
- Email verification: 10 attempts per hour per client IP.
- Forgot password: 3 attempts per hour per client IP.
- Password reset: 5 attempts per hour per client IP.
- Password change: 5 attempts per hour per client IP.
- Profile update: 10 attempts per hour per client IP.
- New inquiry: 5 attempts per minute per client IP; inquiry inbox/sent/status routes: 60 reads or 30 status changes per minute per client IP.
- New appointment request: 5 attempts per minute per client IP; appointment inbox/sent routes: 60 reads per minute and appointment status changes: 30 per minute per client IP.
- Review listing reads: 60 per minute; review create/delete: 10 per hour per client IP.
- New property listing: 5 attempts per hour per client IP.
- Property update/delete: 10 attempts per hour per client IP.
- Save/unsave property: 30 attempts per minute per client IP.
- Property report: 5 attempts per hour per client IP.
- Admin report listing and audit-log listing: 60 attempts per minute per client IP.
- Admin report status changes and property moderation: 30 attempts per minute per client IP.

Flask-Limiter returns HTTP 429 when a limit is exceeded and includes standard rate-limit headers. By default, the limiter uses in-memory storage, which is suitable only as a basic single-process safeguard: counters are reset on restart and are not shared across multiple instances. For multi-instance production, configure `RATELIMIT_STORAGE_URI` to a managed Redis-compatible store. Do not treat in-memory limits as a complete anti-abuse system.


## Browser authentication and CSRF protection

Browser authentication uses JWTs in HttpOnly cookies; the access and refresh tokens are not returned in production JSON and are not stored in localStorage. The frontend receives only the non-HttpOnly CSRF values in the login/signup/refresh JSON responses, and can re-bootstrap them after reload through `GET /api/auth/csrf` (marked `Cache-Control: no-store`). It keeps these values in memory and sends them in the `X-CSRF-TOKEN` header for state-changing requests. Refresh and logout use the refresh CSRF value. The frontend never needs to read API-host cookies, and cookie scope is not widened across provider subdomains. The API requires credentialed CORS with exact origins; do not use wildcard origins with credentials.

The Render Blueprint deploys the React build and Flask API together as one Docker web service at `https://estatex-light-api.onrender.com`. The frontend calls relative `/api` routes, so browser sessions are same-origin and do not depend on third-party cookies or cross-subdomain cookie sharing. This is intentional: Render's shared `onrender.com` hostnames are separate sites under the Public Suffix List, so splitting the frontend and API across those hostnames breaks the current `SameSite=Lax` cookie flow in browsers. Keep `JWT_COOKIE_SECURE=true` in production. For local HTTP development, the configuration defaults cookie Secure to false; never carry that setting into a public deployment.

The root-level `Dockerfile` builds the frontend in a Node stage, installs the Python backend in the runtime stage, and copies the compiled React assets into the image. Flask serves the SPA entry point and static assets from the same origin as `/api`. Unknown `/api/*` routes remain 404 responses rather than falling through to the SPA. The unified app's canonical URL is `https://estatex-light-api.onrender.com`.

The existing Render static site `estatex-light` is retained in `render.yaml` as a legacy resource during migration so a Blueprint sync does not remove it prematurely. It is not the canonical login-capable app because it remains on a separate `onrender.com` site. Keep it until the unified web service has been deployed and verified in a real browser; only then should the legacy static site be deliberately retired.

Cookie-session regression tests run with CSRF enabled in `backend/tests/test_cookie_auth.py`. The rest of the API regression suite retains an explicit header-token test configuration; that compatibility mode is not the production browser configuration.

## Email verification and password recovery

Migration `0010_account_action_tokens` creates hashed, expiring, single-use account-action tokens. Apply it before deploying the auth changes.

- New signups are created as unverified and receive a verification link by email. They cannot sign in until verification succeeds.
- Existing accounts are marked verified by migration 0010 to avoid locking out users created before verification enforcement.
- `POST /api/auth/resend-verification` sends a fresh verification link when needed. The response does not disclose whether an email is registered.
- `POST /api/auth/verify-email` consumes a verification token exactly once.
- `POST /api/auth/forgot-password` sends a reset link when an account exists; its response is identical for known and unknown addresses.
- `POST /api/auth/reset-password` consumes a password-reset token exactly once, enforces the existing password policy, and increments the account token version to invalidate all previous sessions.
- Verification tokens expire after 60 minutes; password-reset tokens expire after 30 minutes. Only token hashes are stored in PostgreSQL.
- Configure SMTP, `AIZAD_PARTNER_NOTIFY_EMAIL`, and `FRONTEND_BASE_URL` before enabling signup and partner intake in production. If signup email delivery is unavailable, account creation is rolled back and the endpoint returns a temporary service error.

The frontend must provide routes at `/verify-email` and `/reset-password` that read the `token` query parameter and submit it to the matching API endpoint. Do not put raw action tokens in analytics, logs, or client-side persistent storage.


## Account-action token maintenance

Expired email-verification and password-reset tokens can be removed with the Flask CLI command:

```bash
flask --app run:app cleanup-account-action-tokens
```

The command deletes all expired action tokens, used action tokens older than seven days, and JWT revocation records older than the configured refresh-token lifetime plus a one-day safety margin. This keeps the blocklist bounded without removing records while their tokens could still be valid. Migration `0011_revoked_token_cleanup_index` adds an index on `revoked_tokens.revoked_at` so the retention scan can efficiently locate old records as the table grows. It does not expose a public HTTP endpoint. Schedule it once daily using the hosting platform's cron/job facility after deployment, and monitor the job's exit status. The command is safe to rerun; it reports the number of rows deleted from each table.

## Refresh-token security

Refresh tokens are single-use: a successful refresh revokes the presented token and returns a replacement refresh token alongside the new access token. The logout endpoint accepts the refresh token and revokes it server-side. Revoked token identifiers are stored in the `revoked_tokens` table, created by migration `0004_revoked_tokens`. Migration `0009_auth_token_version` adds an account-wide token version to users; changing a password increments it, invalidating all previously issued access and refresh tokens across devices. Tokens issued before this migration are treated as version 0, so the first password change after upgrade also invalidates those sessions.

Apply the migration with `flask --app run:app db upgrade` before deploying this code. Revocation records must remain until their corresponding tokens would naturally expire. The daily `cleanup-account-action-tokens` command removes records only after the configured refresh-token lifetime plus a one-day safety margin; keep that configured lifetime aligned with the JWT issuer.


## Property reports and admin moderation

Apply the latest schema with `flask --app run:app db upgrade` before using these endpoints.

- `POST /api/reports/properties/<property_id>` (JWT): submit one report per user/property. Allowed reasons: `fraud`, `incorrect_information`, `duplicate`, `spam`, `other`. Optional details are limited to 1,000 characters. Listing owners cannot report their own listings.
- `GET /api/admin/reports?status=open&page=1&per_page=25` (admin JWT): list reports; status may be `open`, `reviewed`, `dismissed`, or `all`.
- `PATCH /api/admin/reports/<report_id>` (admin JWT): set status to `reviewed` or `dismissed`.
- `PATCH /api/admin/properties/<property_id>/moderation` (admin JWT): set one or more boolean fields: `is_available`, `is_verified`, `is_featured`.

Admin access requires the existing `users.role` field to equal `admin`. There is deliberately no public API to grant admin privileges. Bootstrap the first administrator only through a trusted database administration session after verifying the account identity; never expose database credentials or add a public admin-registration route. The frontend admin moderation dashboard is available at `/admin` for authenticated users whose account role is `admin`. It supports report filtering, review/dismiss actions, listing availability/verification controls, and viewing moderation audit history.


Admin actions are written to `moderation_audit_logs` by migration `0006_moderation_audit`. The admin dashboard shows the latest 10 entries, and `GET /api/admin/audit-logs?page=1&per_page=25` provides a paginated history. Each record captures the admin, action, target, and before/after values. Audit records are append-only through the exposed API; no edit/delete endpoint is provided.


## Property visit appointments

Apply migrations through `0009_auth_token_version` before using visit scheduling and the latest authentication protections.

- `POST /api/appointments/` (JWT): buyer requests a visit with `property_id`, timezone-aware ISO-8601 `scheduled_at`, and optional note (up to 1,000 characters). Requests must be in the next 60 days. The owner cannot book their own listing; creation is limited to 5 requests per minute per IP.
- `GET /api/appointments/sent` and `GET /api/appointments/inbox` (JWT): buyer's requests and seller's received requests.
- `PATCH /api/appointments/<id>` (JWT): seller may `accept`, `reject`, or `propose_reschedule` with a timezone-aware future `proposed_at`. Buyer may `accept_proposal` or `cancel` their own request.
- Accepted visits for the same seller cannot be scheduled within 30 minutes of each other. A reschedule proposal is not final until the buyer accepts it. Acceptance first performs an atomic update on the seller schedule-lock row, then checks conflicts and commits the accepted visit in the same transaction. PostgreSQL row locking serializes simultaneous acceptance requests for the same seller under the default READ COMMITTED isolation level. The CI suite includes a concurrent PostgreSQL acceptance test; SQLite remains for local development and compatibility checks, not production concurrency guarantees.

The property detail page includes a visit request form. The user dashboard includes received/sent visit management. Email, SMS, calendar integration, and automated reminders are not implemented; both parties must check the dashboard for updates.


## Property image metadata validation

Property create/update requests accept up to 10 image URLs. Each URL must be a syntactically valid HTTPS URL with a hostname and without embedded credentials; each URL is limited to 2,048 characters. Amenities are limited to 30 text values of up to 80 characters each. These checks prevent malformed or unsafe URL schemes from being stored in public listing payloads.

The current listing form still accepts externally hosted HTTPS image URLs; direct binary uploads, image transformation, malware scanning, and managed cloud object storage are not implemented. Do not treat this as a production image-upload system. Configure and test a storage provider before enabling direct uploads.


## Profile avatar URL validation

Profile updates accept an optional avatar URL only when it is a valid HTTPS URL with a hostname and no embedded username/password. A null or empty value clears the avatar. The application stores URL metadata only; it does not download, scan, resize, or host avatar image files.
