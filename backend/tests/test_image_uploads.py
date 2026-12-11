import io

import pytest

from app import db


def _cloudinary_config(app):
    app.config.update({
        "CLOUDINARY_CLOUD_NAME": "test-cloud",
        "CLOUDINARY_API_KEY": "test-key",
        "CLOUDINARY_API_SECRET": "test-secret",
    })


def test_image_upload_is_disabled_without_cloudinary_credentials(client):
    signup = client.post("/api/auth/signup", json={
        "username": "Upload Tester",
        "email": "upload-disabled@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 503
    assert response.get_json()["message"] == "Image uploads are not configured yet"


def test_image_upload_requires_authentication(client, app):
    _cloudinary_config(app)
    response = client.post("/api/uploads/image")
    assert response.status_code == 401


def test_image_upload_rejects_non_image_content(client, app):
    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Upload Tester",
        "email": "upload-invalid@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(b"not an image"), "payload.jpg", "image/jpeg")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "JPEG, PNG, and WebP" in response.get_json()["message"]


def test_image_upload_rejects_mismatched_mime_type(client, app):
    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Upload Tester",
        "email": "upload-mismatch@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(b"\x89PNG\r\n\x1a\nvalid-ish-png"), "payload.jpg", "image/jpeg")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "does not match" in response.get_json()["message"]


def test_image_upload_returns_only_validated_cloudinary_metadata(client, app, monkeypatch):
    import cloudinary.uploader

    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Upload Tester",
        "email": "upload-valid@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    captured = {}

    def fake_upload(stream, **kwargs):
        captured["options"] = kwargs
        assert stream.read().startswith(b"\x89PNG\r\n\x1a\n")
        return {
            "secure_url": "https://res.cloudinary.com/test-cloud/image/upload/v1/estatex/property-images/test.png",
            "public_id": "estatex/property-images/test",
            "width": 800,
            "height": 600,
            "format": "png",
            "bytes": 1024,
        }

    monkeypatch.setattr(cloudinary.uploader, "upload", fake_upload)
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(b"\x89PNG\r\n\x1a\nvalid-ish-png"), "home.png", "image/png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    image = response.get_json()["image"]
    assert image["url"].startswith("https://")
    assert image["public_id"] == "estatex/property-images/test"
    assert captured["options"]["resource_type"] == "image"
    assert captured["options"]["allowed_formats"] == ["jpg", "jpeg", "png", "webp"]


def test_image_upload_rejects_files_over_five_mb(client, app):
    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Upload Size Tester",
        "email": "upload-oversize@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    oversized_png = b"\\x89PNG\\r\\n\\x1a\\n" + (b"x" * (5 * 1024 * 1024))
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(oversized_png), "large.png", "image/png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "5 MB" in response.get_json()["message"]


def test_image_upload_accepts_webp_signature(client, app, monkeypatch):
    import cloudinary.uploader

    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Upload WebP Tester",
        "email": "upload-webp@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]

    monkeypatch.setattr(cloudinary.uploader, "upload", lambda stream, **kwargs: {
        "secure_url": "https://res.cloudinary.com/test-cloud/image/upload/test.webp",
        "public_id": "estatex/property-images/test-webp",
        "width": 640,
        "height": 480,
        "format": "webp",
        "bytes": 512,
    })
    webp = b"RIFF" + (4).to_bytes(4, "little") + b"WEBP" + b"VP8 "
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(webp), "home.webp", "image/webp")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    assert response.get_json()["image"]["format"] == "webp"



def test_upload_persists_owner_bound_asset_and_returns_asset_id(client, app, monkeypatch):
    import cloudinary.uploader
    from app.models import UploadedImageAsset

    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Asset Owner",
        "email": "asset-owner@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    monkeypatch.setattr(cloudinary.uploader, "upload", lambda stream, **kwargs: {
        "secure_url": "https://res.cloudinary.com/test-cloud/image/upload/owned.png",
        "public_id": "estatex/property-images/owned",
        "width": 100,
        "height": 100,
        "format": "png",
        "bytes": 100,
    })
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(bytes([137]) + b"PNG\r\n" + bytes([26]) + b"\nimage-data"), "home.png", "image/png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    asset_id = response.get_json()["image"]["asset_id"]
    with app.app_context():
        asset = db.session.get(UploadedImageAsset, asset_id)
        assert asset is not None
        assert asset.owner_id == int(signup.get_json()["user"]["id"])
        assert asset.property_id is None
        assert asset.status == "pending"

def test_upload_removes_cloudinary_image_when_asset_registration_fails(client, app, monkeypatch):
    import cloudinary.uploader

    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Upload Rollback Tester",
        "email": "upload-rollback@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    public_id = "estatex/property-images/rollback"
    destroyed = []

    monkeypatch.setattr(cloudinary.uploader, "upload", lambda stream, **kwargs: {
        "secure_url": "https://res.cloudinary.com/test-cloud/image/upload/rollback.png",
        "public_id": public_id,
        "width": 100,
        "height": 100,
        "format": "png",
        "bytes": 100,
    })
    monkeypatch.setattr(
        cloudinary.uploader,
        "destroy",
        lambda value, **kwargs: destroyed.append((value, kwargs)) or {"result": "ok"},
    )

    def fail_commit():
        raise RuntimeError("simulated database failure")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(bytes([137]) + b"PNG\r\n" + bytes([26]) + b"\nimage-data"), "home.png", "image/png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 500
    assert destroyed == [(public_id, {"resource_type": "image"})]
