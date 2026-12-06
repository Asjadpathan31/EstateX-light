# EstateX Light — Real Estate Platform

React + Flask real-estate application with property discovery, account workflows, listings, saved properties and reviews.

## Local setup

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python seed.py
python run.py
```

The API runs at `http://localhost:5000`. The health endpoint is `/api/health`.

### Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The Vite development server runs at `http://localhost:5173` and proxies `/api` requests to the local Flask API.

For a separately hosted API, set `VITE_API_URL` to the full API base URL including `/api`, for example `https://your-api.example.com/api`.

## Free deployment blueprint

This repository includes a Render Blueprint in `render.yaml` for:
- a free Flask web service;
- a free static Vite frontend;
- generated `SECRET_KEY` and `JWT_SECRET_KEY` values;
- a configured frontend origin and API URL.

To provision it, sign in to Render, create a new Blueprint deployment, and select this GitHub repository. The blueprint file prepares the services; it does not create a Render account or deploy without that account authorization.

**Free-tier data warning:** the current default database is SQLite. Free web-service filesystems may be ephemeral, so records can be lost when the service restarts or redeploys. For persistent production data, configure a managed PostgreSQL database and set `DATABASE_URL` before using real customer data. Free web services may also sleep while idle.

## Security and demo data

- Set unique production secrets through environment variables; never commit secrets.
- `seed.py` is intended for local demo data only. Do not expose seeded demo credentials as real accounts.
- Do not enter real payment details or sensitive personal information in a demo deployment.
- CORS permits localhost by default. Add the exact deployed frontend origin to `FRONTEND_ORIGINS` if the hosting URL changes.

## Project structure

- `backend/app/` — Flask application, models and API routes
- `backend/seed.py` — local sample data
- `frontend/src/` — React application
- `render.yaml` — free Render deployment blueprint

## Author

Asjad Pathan · [GitHub](https://github.com/Asjadpathan31) · [Portfolio](https://asjadpathan31.github.io/portfolio/)
