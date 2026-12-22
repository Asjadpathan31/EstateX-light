# AIZAD Pune market-data ingestion

## Scope
The first ingestion domain is Pune metro (Pune city + PCMC and connected suburbs including Hinjawadi, Wakad, Tathawade, Ravet, Moshi, Kharadi, Hadapsar, Baner, Mahalunge and nearby areas). This module stores project intelligence separately from owner/agent property listings.

## Trust and availability rules
- A MahaRERA registration/project-directory record is a project record, **not proof that a flat is currently for sale or rent**.
- New launch/pre-booking availability stays `unverified` until the developer or an authorized channel confirms it.
- Never set `availability_status=available` or `verification_status=availability_confirmed` from a registration feed alone.
- Every record must include source name, source URL, and ingestion/check timestamp.
- Third-party listing portals are research leads only. Do not copy their listing descriptions, photos, contact details or bulk data without permission.
- Keep rent/sale inventory separate from project registration facts. User-submitted listings continue to use the existing `Property` model.

## API
- `GET /api/market/projects?page=1&per_page=20`
- Optional filters: `locality`, `listing_type` (project/sale/rent/prebooking), `project_status`, `availability_status`, `search`.
- `GET /api/market/projects/stats`
- `POST /api/market/ingest` (server-to-server only). Set `AIZAD_INGEST_API_KEY` as a secret and send it in `X-AIZAD-INGEST-KEY`.

Example payload:
```json
{"records":[{"source_key":"maharera","external_id":"PR1234567890","name":"Example project","locality":"Wakad","project_status":"registered","listing_type":"project","availability_status":"unverified","verification_status":"source_listed","source_name":"MahaRERA","source_url":"https://maharera.maharashtra.gov.in/"}]}
```

The endpoint validates the complete batch before writing. A bad row rejects the whole batch. Re-ingestion of the same `source_key + external_id` updates the existing record.

## Apply migration
From `backend/`:
```bash
flask --app run:app db upgrade
```

## First data source
Use the current official MahaRERA/MahaCRITI portal for registration and project details: https://maharera.maharashtra.gov.in/
Do not treat third-party “new projects” directories or rental portal search pages as verified live inventory. Obtain a permitted feed or direct builder/owner confirmation for sale, rent and pre-booking status before publishing it as available.
