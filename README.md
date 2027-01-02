# AIZAD — Real Estate Platform

AIZAD is a React + Flask real-estate application with property discovery, listings, saved properties, reviews, buyer/seller inquiries, appointments, moderation, and account security workflows.

## Local development

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python seed.py
python run.py
```

The API runs at `http://localhost:5000`; its database health endpoint is `/api/health`.

### Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The Vite development server runs at `http://localhost:5173` and proxies API requests to Flask. Local defaults use SQLite and development-only secrets; they are not production settings.

## Deployment architecture

The canonical deployment path is the **unified Docker web service**: the React production build is served by Flask, and the browser calls the API on the same origin. The repository's `Dockerfile` builds the frontend and runs Gunicorn as a non-root user. The Render Blueprint retains a legacy static frontend service temporarily for migration; do not treat that separate-origin service as the canonical frontend.

Before accepting real users or data, configure all production environment variables in the hosting provider:

- `SECRET_KEY` and `JWT_SECRET_KEY`: independent, strong generated secrets.
- `DATABASE_URL`: managed persistent PostgreSQL; never use SQLite for production.
- `FRONTEND_BASE_URL`: the final HTTPS URL served by the unified service.
- `MAIL_SERVER`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`: working SMTP credentials and sender.
- `MAIL_USE_TLS=true`: SMTP STARTTLS.
- `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`: Cloudinary server-side credentials for direct image uploads. Keep the API secret private; the frontend never receives it.
- `FRONTEND_ORIGINS`: exact allowed browser origins. For same-origin deployment, keep the deployed app origin; add other origins only when intentionally supporting them.
- `RATELIMIT_STORAGE_URI`: configure shared Redis-compatible storage before running multiple app instances. The default in-memory limiter is per-process and is not sufficient for coordinated multi-instance limits.

The application intentionally fails fast on Render when required production configuration is missing, SQLite is configured, the frontend URL is not HTTPS, or SMTP TLS is disabled. Configure secrets in the provider dashboard; never commit them to this repository.

## Account-token maintenance

The backend provides a safe, repeatable cleanup command for expired account-action tokens and used tokens older than seven days:

```bash
flask --app run:app cleanup-account-action-tokens
```

Schedule it as a daily provider job and monitor its exit status/output. The free GitHub Actions maintenance workflow in `.github/workflows/maintenance.yml` can run both cleanup commands daily after it is merged into the default branch. Add repository Actions secrets `DATABASE_URL` (an externally reachable PostgreSQL connection string), `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET`. The workflow skips safely when any required secret is missing. GitHub-hosted runner usage is subject to the repository's included Actions quota; no paid cron service is required.

## Production-readiness limitations

A successful build or CI run does not by itself mean the service is production-ready. Complete and verify these operational items before launch:

- Provision PostgreSQL, take a backup, test restore, and follow the documented legacy-database adoption procedure before applying migrations to existing data.
- Configure and test SMTP delivery for email verification and password recovery.
- Configure shared Redis rate-limit storage if deploying multiple instances.
- Schedule and monitor account-action-token cleanup.
- The GitHub Actions maintenance workflow runs `cleanup-account-action-tokens` and `cleanup-uploaded-images` daily at 02:17 UTC after it is merged into the default branch and the required repository secrets are configured. It processes all eligible uploaded-image assets in each run; failed provider deletions remain queued in the database for a later retry. Check the Actions run history; no paid cron service is needed.
- Configure all three Cloudinary credentials and test authenticated property-image uploads in the deployed environment. The Render Blueprint exposes the three credentials as unsynced secrets; enter them in the service dashboard. The API accepts JPEG, PNG, and WebP up to 5 MB, verifies file signatures, and stores optimized images in the legacy `estatex/property-images` folder for compatibility with previously uploaded assets. Existing URL metadata remains supported. Uploaded assets are owner-bound in the database; schedule the cleanup command daily to remove abandoned or detached images after the 24-hour grace period. Add malware/content moderation scanning before broad public uploads.
- Run browser-level end-to-end checks against the deployed environment, including signup/verification, login/refresh/logout, password recovery, listings, inquiries, appointments, and authorization boundaries.
- Verify health checks, logs, backups, restore procedures, and rollback before inviting real users.

Do not put real customer data, payment details, or production credentials into a demo deployment.

## Project structure

- `backend/app/` — Flask application, models, API routes, and account workflows
- `backend/migrations/` — Alembic database migrations
- `frontend/src/` — React application
- `Dockerfile` — unified production image
- `render.yaml` — Render deployment blueprint

## Author

Asjad Pathan · [GitHub](https://github.com/Asjadpathan31) · [Portfolio](https://asjadpathan31.github.io/portfolio/)
