from app import db


def test_health_returns_service_unavailable_when_database_query_fails(client, monkeypatch):
    def fail_query(*args, **kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(db.session, "execute", fail_query)

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.get_json() == {
        "status": "unavailable",
        "database": "disconnected",
    }
