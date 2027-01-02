# AIZAD production database migration runbook

This runbook is for validating the existing EstateX/AIZAD database before production rollout. It does not authorise running migrations against production.

## Safety rules

- Never test migrations against the only copy of a database.
- Never run `flask db stamp` to bypass missing or unverified migrations. A baseline stamp is only a narrowly controlled adoption step for a database proven to match the exact historical baseline; it is not a general recovery or upgrade shortcut. Follow every stop condition in `PRODUCTION_SETUP.md` and rehearse on an isolated restored copy first.
- Never run `flask db downgrade` against production as a rollback strategy.
- Take a verified backup and confirm that it can be restored before any upgrade.
- Use a staging database with the same PostgreSQL major version, extensions, collation and relevant schema/data shape as production.
- Keep credentials in the deployment secret manager; do not place them in this repository, logs, screenshots or support messages.

## Downgrade data-loss register

The migration downgrade functions are schema-reversal operations, not a safe application rollback mechanism. In particular, the following revisions drop tables or remove data-bearing columns:

| Revision | Downgrade impact |
|---|---|
| 0001_initial_schema | Drops the original users, properties, saved-properties and reviews tables; destroys core account and listing data. |
| 0004_revoked_tokens | Drops revoked-token records; previously revoked JWT identifiers would no longer be represented in the database. |
| 0008_appointment_schedule_lock | Drops the user appointment lock-version column; removes concurrency-version state. |
| 0009_auth_token_version | Drops the account auth-token version column; removes the persisted account-wide token-version/revocation state. |
| 0012_uploaded_image_assets | Drops uploaded image asset records and their ownership, property, lifecycle and cleanup metadata. |
| 0015_project_source_approval | Drops source approval status, reviewer identity, review timestamp and review note; source approval history/state is lost. |
| 0003_inquiries | Drops inquiry records and their indexes. |
| 0005_property_reports | Drops property reports and their indexes. |
| 0006_moderation_audit | Drops moderation audit history and its indexes. |
| 0007_property_appointments | Drops appointment records and their indexes. |
| 0010_account_action_tokens | Drops outstanding/used account action token records. The upgrade's legacy-user verification update is not reversed. |
| 0013_avatar_image_assets | Removes user avatar associations and uploaded-asset purpose metadata. |
| 0014_pune_project_directory | Drops ingestion runs, offers, development projects and source registry. |
| 0018_partner_submissions | Drops private builder/owner partner submissions and review history. |
| 0019_partner_notification_status | Removes notification delivery status, attempt timestamp and error details. |
| 0020_partner_notification_outbox | Drops queued notification events, retry/lease state and delivery metadata. |

This is not an exhaustive substitute for reviewing each migration's downgrade code before any controlled rollback. Treat every downgrade as potentially destructive. Do not downgrade to recover from a failed deployment. Stop, preserve logs and database state, and use the approved verified-backup restore/recovery procedure. A downgrade may be considered only in an isolated disposable rehearsal with explicit data-loss acceptance and a retained pre-test backup.

## 1. Record the source database state

On a read-only connection to the source database, record:

- PostgreSQL server version, database encoding, installed extensions and collation.
- Current Alembic revision from `alembic_version`, if that table exists; record absence explicitly.
- Complete table and column inventory, including nullability and server-side defaults.
- All indexes, unique constraints, foreign keys, check constraints, sequences and relevant triggers.
- Row counts for business-critical tables and key relationship/orphan checks.
- Every schema object and data transformation introduced by revisions 0001–0020, including objects that may have been created by historical `db.create_all()` calls.
- Any manually applied schema or data changes outside Alembic.

Do not assume that a database is at the expected revision based only on application version. Compare the live schema with the full historical migration sequence, not only the current ORM models or the presence of the latest project tables.

## 2. Create and verify a restorable copy

1. Take a consistent database backup using the organisation's approved PostgreSQL backup process.
2. Restore it into an isolated staging database.
3. Confirm the restored database opens and key table row counts match the source snapshot.
4. Preserve the untouched backup until migration validation is signed off.

Example commands (adapt host, database and secure authentication to the environment):

```bash
pg_dump --format=custom --no-owner --file=aizad-pre-migration.dump "$SOURCE_DATABASE_URL"
createdb aizad_migration_staging
pg_restore --no-owner --dbname=aizad_migration_staging aizad-pre-migration.dump
```

Do not put real database URLs or passwords in shell history or shared logs.

## 3. Validate Alembic state on staging

From the backend directory and with the staging database URL supplied through a secure environment variable:

```bash
flask --app run:app db current
flask --app run:app db history
flask --app run:app db upgrade
flask --app run:app db current
```

The final revision must be the repository head (`0020_partner_notification_outbox` on this branch at the time this runbook was reviewed). Stop if the source revision is unknown, the migration graph is branched unexpectedly, or any migration reports an error. Do not use `stamp` to force the revision.

## 4. Verify data and schema after upgrade

Compare pre-upgrade and post-upgrade snapshots:

- Existing users, properties, inquiries, appointments, moderation records and uploaded-asset metadata retain their expected row counts and key relationships.
- New project directory tables exist: `project_data_sources`, `development_projects`, `project_offers`, `project_ingestion_runs`.
- Partner intake table exists: `project_partner_submissions`.
- Durable notification table exists: `partner_notification_outbox`, with its unique submission/event constraint and ready-event index.
- `development_projects.source_checked_at` is nullable.
- `project_offers.source_imported_at` exists and the old `source_checked_at` offer column is absent.
- Project-source review foreign key points to `users.id` with the intended delete behaviour.
- Partner-submission indexes and foreign key exist.
- Partner-submission notification columns exist: `notification_status`, `notification_attempted_at`, and `notification_error` (migration `0019_partner_notification_status`).
- Outbox lease and delivery columns exist: `available_at`, `locked_at`, `locked_by`, `attempt_count`, `last_error`, and `provider_message_id` (migration `0020_partner_notification_outbox`).
- No unexpected nulls, duplicate keys, orphaned rows or failed constraints are introduced.

Run the backend test suite against both SQLite and PostgreSQL after the schema upgrade. Exercise login, property listing, inquiry creation, admin moderation and partner submission/review using staging-only test accounts.

### Test coverage boundary

CI now runs an isolated populated-database rehearsal on both SQLite and PostgreSQL. The rehearsal upgrades from revision `0009_auth_token_version`, inserts representative legacy users before revision 0010, verifies that the historical verification backfill runs, inserts related legacy property/save/review/inquiry/revocation/image-asset rows at revision 0013, and upgrades through head `0020_partner_notification_outbox`. It checks that those fixture rows and key relationships survive and that the AIZAD project/partner tables exist. The migration-safety regression test also protects the evidence-preserving downgrade behaviour of revision 0016.

This is meaningful migration regression coverage, but it is not a rehearsal of an actual historical EstateX database created or altered outside Alembic. It does not prove that such a database matches any migration baseline, nor validate unknown manual schema changes, production data quality, scale, extensions, or collation. A sanitized, representative restored-database adoption rehearsal remains a separate release gate.

## 5. Production change approval

Only schedule production migration after all of the following are true:

- A staging restore and migration completed successfully from a representative production backup.
- Row-count and relationship checks are reviewed and recorded.
- CI is green for the exact commit intended for deployment.
- A tested restore procedure and named operator are available.
- Maintenance/rollback communications are prepared.
- Application release and database migration order are documented.

Run the migration once through the approved release process. Monitor application errors and database health. If the migration fails, stop deployment and restore using the approved recovery plan; do not improvise schema downgrades.

## Current AIZAD status

This runbook is documentation only. It does not mean a production database has been provisioned, backed up, restored, migrated or tested. Migrations 0014–0020 still require validation against a sanitised, representative existing-database copy before production use.
