from pathlib import Path

def test_spa_routes_serve_index_and_static_assets(client, app, tmp_path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id='root'></div>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('EstateX');", encoding="utf-8")
    app.config["FRONTEND_DIST"] = str(dist)

    home = client.get("/")
    deep_link = client.get("/dashboard")
    asset = client.get("/assets/app.js")

    assert home.status_code == 200
    assert b"id='root'" in home.data
    assert deep_link.status_code == 200
    assert b"id='root'" in deep_link.data
    assert asset.status_code == 200
    assert b"EstateX" in asset.data


def test_spa_fallback_never_masks_unknown_api_routes(client, app, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><div id='root'></div>", encoding="utf-8")
    app.config["FRONTEND_DIST"] = str(dist)

    assert client.get("/api/unknown-endpoint").status_code == 404
    assert client.get("/api").status_code == 404


def test_spa_fallback_returns_404_when_frontend_build_is_missing(client, app, tmp_path):
    app.config["FRONTEND_DIST"] = str(tmp_path / "missing-dist")

    assert client.get("/").get_json()["message"] == "EstateX API Running"
    assert client.get("/dashboard").status_code == 404
