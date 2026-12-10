from pathlib import Path


def test_frontend_routes_serve_spa_assets_and_keep_unknown_api_paths_json(client, app, tmp_path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id='root'></div>", encoding="utf-8")
    (assets / "app.js").write_text("window.estatexLoaded = true;", encoding="utf-8")
    app.config["FRONTEND_DIST"] = str(dist)

    home = client.get("/")
    assert home.status_code == 200
    assert b"<div id='root'></div>" in home.data

    deep_link = client.get("/properties/123")
    assert deep_link.status_code == 200
    assert b"<div id='root'></div>" in deep_link.data

    asset = client.get("/assets/app.js")
    assert asset.status_code == 200
    assert b"window.estatexLoaded" in asset.data

    missing_api = client.get("/api/route-that-does-not-exist")
    assert missing_api.status_code == 404
    assert b"<div id='root'></div>" not in missing_api.data
