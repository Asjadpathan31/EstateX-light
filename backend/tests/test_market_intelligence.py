import os

from app.market_intelligence import RealEstateProject


def _record(**overrides):
    row = {
        "source_key": "test-source", "external_id": "TEST-PUNE-001",
        "name": "Test Residency", "locality": "Wakad", "city": "Pune",
        "project_status": "registered", "listing_type": "project",
        "availability_status": "unverified", "verification_status": "source_listed",
        "source_name": "Test registry", "source_url": "https://example.org/project/1",
    }
    row.update(overrides)
    return row


def test_market_projects_are_public_and_unverified_by_default(client, app):
    with app.app_context():
        from app import db
        db.session.add(RealEstateProject(**{
            **_record(), "source_checked_at": __import__("datetime").datetime.utcnow()
        }))
        db.session.commit()
    response = client.get("/api/market/projects")
    assert response.status_code == 200
    body = response.get_json()
    assert body["total"] == 1
    assert body["projects"][0]["availability_status"] == "unverified"


def test_ingestion_requires_secret(client, monkeypatch):
    monkeypatch.setenv("AIZAD_INGEST_API_KEY", "test-ingest-key")
    response = client.post("/api/market/ingest", json={"records": [_record()]})
    assert response.status_code == 401


def test_ingestion_upserts_by_source_and_external_id(client, app, monkeypatch):
    monkeypatch.setenv("AIZAD_INGEST_API_KEY", "test-ingest-key")
    headers = {"X-AIZAD-INGEST-KEY": "test-ingest-key"}
    first = client.post("/api/market/ingest", json={"records": [_record()]}, headers=headers)
    assert first.status_code == 200
    second = client.post("/api/market/ingest", json={"records": [
        _record(name="Test Residency Phase 2")
    ]}, headers=headers)
    assert second.status_code == 200
    assert second.get_json()["updated"] == 1
    with app.app_context():
        assert RealEstateProject.query.count() == 1
        assert RealEstateProject.query.one().name == "Test Residency Phase 2"


def test_ingestion_rejects_entire_batch_when_one_row_invalid(client, app, monkeypatch):
    monkeypatch.setenv("AIZAD_INGEST_API_KEY", "test-ingest-key")
    headers = {"X-AIZAD-INGEST-KEY": "test-ingest-key"}
    response = client.post("/api/market/ingest", json={"records": [
        _record(), _record(external_id="BAD", source_url="http://insecure.example")
    ]}, headers=headers)
    assert response.status_code == 400
    with app.app_context():
        assert RealEstateProject.query.count() == 0
