def test_security_headers_are_set_on_api_and_spa_responses(client, app, tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><div id='root'></div>", encoding="utf-8")
    app.config["FRONTEND_DIST"] = str(dist)

    monkeypatch.delenv("RENDER", raising=False)
    api_response = client.get("/api/health")
    spa_response = client.get("/")

    for response in (api_response, spa_response):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
        assert "Strict-Transport-Security" not in response.headers

    monkeypatch.setenv("RENDER", "true")
    production_response = client.get("/")
    assert production_response.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"
