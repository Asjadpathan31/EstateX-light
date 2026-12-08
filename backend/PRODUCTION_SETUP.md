# EstateX production foundation

## Required environment variables

Set these in the backend hosting provider:

- `SECRET_KEY`: unique random secret, never commit it.
- `JWT_SECRET_KEY`: a separate unique random secret.
- `DATABASE_URL`: persistent PostgreSQL connection string. Do not use SQLite for a deployed multi-user service.
- `FRONTEND_ORIGINS`: comma-separated exact frontend origins.

The API intentionally refuses to start on Render if a required secret/database URL is missing or if the configured database is SQLite. Configure the database URL before deploying this branch.

## Local setup

1. Create a virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and set local values.
4. Run the backend with `python run.py`.

## Verification

Run `pytest -q tests` from the backend directory, then run `python -m compileall -q app run.py`.

The health endpoint `/api/health` checks database connectivity and returns HTTP 503 if the database cannot be reached. It does not expose connection strings or exception details.

## Important deployment note

The current schema is still initialized by the legacy `db.create_all()` call in `run.py`. That is suitable only for a new empty development database; it is not a schema migration strategy. Before deploying schema changes to an existing production database, add and apply versioned migrations. Do not delete or recreate a production database to resolve schema drift.
