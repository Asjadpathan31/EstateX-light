# AIZAD Pune Metro project data

The project directory is separate from user-created `properties`. It stores developer projects and sourced inventory for Pune Metro, including PCMC and surrounding urban corridors.

## Database and API

Migration: `0014_pune_project_directory`

- `project_data_sources`: source registry and licence/terms review flag.
- `development_projects`: one project record per source/external ID, RERA details, locality, construction/launch status and possession.
- `project_offers`: separately sourced sale, rental and pre-booking offer rows.
- `project_ingestion_runs`: CSV import audit summary and validation errors.

Public read-only endpoints:

- `GET /api/projects/?page=1&per_page=12`
- Filters: `locality`, `status`, `offer_type=sale|rent|prebooking`, `search`
- `GET /api/projects/stats`

## Register an approved source

Run inside `backend/` after applying migrations:

```bash
flask --app run:app register-project-source --code maharera_official --name "MahaRERA project records" --type maharera --url https://maharera.maharashtra.gov.in/
```

The `--terms-reviewed` flag is intentionally opt-in. Only set it after confirming the source's terms/licence permit AIZAD to retain and display the data. Registration is not legal approval. **Ingestion is blocked until this flag is set** for the source; this is a workflow guard, not a substitute for legal review.

Other source types: `developer`, `owner`, `partner`, `portal`. Third-party portal data must not be scraped or republished unless AIZAD has permission/licence.

## CSV ingestion

Use `backend/pune_projects_template.csv` as the header template. Required columns:

- `external_id`: stable ID from that source.
- `name`, `locality`, `source_url`.

Optional project fields include RERA number/status, project status, developer, property types and possession date (ISO `YYYY-MM-DD`). To record when project facts were directly checked, provide `project_checked_at` as an ISO 8601 timestamp with an explicit timezone. The CSV upload time is never treated as a project verification time; if omitted on a new record, `source_checked_at` remains null. Re-uploading without a new check preserves the previous evidence timestamp.

Offer fields are optional. The API field `source_imported_at` records when AIZAD imported the offer row; it is not a verification timestamp. Use `offer_type` = `sale`, `rent` or `prebooking`. For sale, use `price_min` / `price_max`; for rent, use `monthly_rent` / `deposit`. `availability_status` must be `available`, `unavailable` or `unknown`. To claim a current availability check, also provide `availability_checked_at` as an ISO 8601 timestamp with an explicit timezone (for example `2026-12-22T10:30:00+05:30`). A CSV upload timestamp is never treated as an availability check. If the timestamp is missing, the API exposes availability as `unknown`.

```bash
flask --app run:app ingest-projects-csv pune_projects.csv --source maharera_official --dry-run
flask --app run:app ingest-projects-csv pune_projects.csv --source maharera_official
```

Dry-run validates and rolls back all changes. Imports are repeatable: the same source/external ID updates the project, and source/project/type/configuration identifies an offer. CSV ingestion is capped at 2 MB and 10,000 data rows; text columns and numeric values are checked against database field limits before a row is written.

## Trust and freshness rules

- A MahaRERA registration record confirms a registration fact only; it does not prove that units are available.
- Do not infer sale/rental availability from project status, RERA registration, possession date, or a portal's cached search snippet.
- Set availability to `available` only after a dated, direct check with the developer/owner or an authorised live feed, and include that check time in `availability_checked_at`. Otherwise use `unknown`. An import/upload time does not refresh the seven-day availability window.
- Preserve the source URL and check timestamps. Offer `source_imported_at` is only an ingestion audit timestamp; it must never be interpreted as a direct check. Project `source_checked_at` is evidence-only and is not advanced by CSV uploads. Availability checks expire after **7 days**: the API returns `availability_status: unknown` and `availability_is_stale: true` for older or missing checks, while retaining `reported_availability_status` for audit context. Refresh inventory before showing it as currently available. The stats endpoint counts only fresh confirmations.
- Never place personal phone numbers, email addresses or other private contact details in the public project directory.
- The import command does not crawl the web. Data must be collected from official public sources within their terms, licensed providers, or direct developer/owner/partner submissions. CSV dates and numeric values are validated before a project row is modified, so a malformed row does not partially update an existing project.

## Current rollout state

The schema, API, CLI and regression tests are committed to `feat/production-foundation`. The migration has not been applied to production, and no project or offer records have been imported yet. Run exact-head CI and validate the data licence before loading a first dataset.


## Partner project submissions (migration 0018)

Builders, authorised channel partners and owners can submit a project lead without receiving access to the admin dashboard:

- `POST /api/projects/partner-submissions` accepts contact name, organisation, email, optional phone, project name, locality, optional RERA number, project URL and a short message.
- The submitter must explicitly confirm both that they are authorised to submit the project information and that they have the rights to share the supplied information.
- The endpoint is rate-limited to five submissions per hour per client IP. It validates field lengths and only accepts absolute HTTP(S) project URLs.
- A successful response contains only the submission ID and pending status. Contact details remain private and are not exposed by the public project directory.
- Submissions are stored as `pending`; they do not create a public project, approve a data source, or verify availability.

Admin review:

- `GET /api/admin/partner-submissions?status=pending` lists the private review queue (admin JWT required).
- `PATCH /api/admin/partner-submissions/<id>` accepts `{"status":"reviewed","note":"..."}` or `{"status":"rejected","note":"..."}`.
- Review actions are written to the moderation audit log. Marking a submission reviewed is not the same as approving the source or publishing project data.
- Before importing anything, staff must independently verify the submitter's identity/authority, obtain any required written data and media permissions, check RERA facts against the official record, and create/review an approved source. Only then can a separate CSV dry-run/import be performed.

Frontend entry points: public form at `/partner-with-us`; admin review queue at `/admin/partner-submissions` (admin role required). The public form is linked from the site navigation and footer. No document upload is enabled in this first intake version. Partners should not send identity documents, title deeds or other sensitive personal documents through this form; request only the minimum evidence needed through an approved secure channel.


## Partner submission email alerts

Partner submissions and their outbox events are committed in the same database transaction. The public intake route does not send email synchronously. Configure `AIZAD_PARTNER_NOTIFY_EMAIL` to the private admin mailbox and provide the existing SMTP settings; the alert contains only the submission ID, organisation, project name and locality (not personal contact details or uploaded documents).

The worker command is `flask --app run:app process-partner-notification-outbox` (run from `backend/`). It processes up to 25 due events per invocation. The current `render.yaml` does **not** schedule this command. Before enabling production partner intake, configure a separate scheduled job with the same application environment/database (a five-minute interval is a reasonable starting point if supported by the hosting plan), and monitor its exit status and the outbox backlog/dead-letter state.

Delivery uses a 15-minute claim lease, bounded retries with backoff, and dead-lettering after the configured retry limit. It is at-least-once, not exactly-once: a crash after SMTP acceptance but before the database records `sent` can cause a duplicate alert during recovery. Admin retry from the Partner Submissions queue only queues/requeues the event and returns HTTP 202; it does not send synchronously. A mail failure never deletes or rejects the saved submission, and an email alert is not proof that the submission is verified.
