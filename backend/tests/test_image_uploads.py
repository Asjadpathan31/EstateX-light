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


def test_invalid_cloudinary_response_cleans_up_uploaded_object(client, app, monkeypatch):
    import cloudinary.uploader

    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Upload Invalid Provider Tester",
        "email": "upload-invalid-provider@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    public_id = "estatex/property-images/invalid-response"
    destroyed = []

    monkeypatch.setattr(cloudinary.uploader, "upload", lambda stream, **kwargs: {
        "secure_url": "http://insecure.example.com/image.png",
        "public_id": public_id,
    })
    monkeypatch.setattr(
        cloudinary.uploader,
        "destroy",
        lambda value, **kwargs: destroyed.append((value, kwargs)) or {"result": "ok"},
    )

    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(bytes([137]) + b"PNG\r\n" + bytes([26]) + b"\nvalid-ish-png"), "home.png", "image/png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 502
    assert response.get_json()["message"] == "Image provider returned an invalid response"
    assert destroyed == [(public_id, {"resource_type": "image", "invalidate": True})]


def test_non_object_cloudinary_response_returns_bad_gateway(client, app, monkeypatch):
    import cloudinary.uploader

    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Malformed Provider Tester",
        "email": "upload-malformed-provider@example.com",
        "password": "strongpass123",
    })
    token = signup.get_json()["access_token"]
    monkeypatch.setattr(cloudinary.uploader, "upload", lambda stream, **kwargs: None)

    response = client.post(
        "/api/uploads/image",
        headers={"Authorization": f"Bearer {token}"},
        data={"image": (io.BytesIO(bytes([137]) + b"PNG\r\n" + bytes([26]) + b"\nvalid-ish-png"), "home.png", "image/png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 502
    assert response.get_json()["message"] == "Image provider returned an invalid response"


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


def test_property_image_asset_is_owner_bound_single_listing_and_detached_safely(client, app):
    from app.models import UploadedImageAsset, User, Property
    from datetime import datetime, timedelta

    signup = client.post("/api/auth/signup", json={
        "username": "Property Asset Owner",
        "email": "property-asset-owner@example.com",
        "password": "strongpass123",
    }).get_json()
    token = signup["access_token"]
    owner_id = signup["user"]["id"]

    with app.app_context():
        asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/lifecycle",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/lifecycle.png",
            purpose="property",
            status="pending",
        )
        db.session.add(asset)
        db.session.commit()
        asset_id = asset.id
        asset_url = asset.secure_url

    headers = {"Authorization": f"Bearer {token}"}
    property_payload = {
        "title": "Asset lifecycle home",
        "description": "A property used to test image ownership and lifecycle.",
        "price": 3500000,
        "location": "Baner",
        "city": "Pune",
        "property_type": "apartment",
        "images": [asset_url],
        "image_asset_ids": [asset_id],
    }
    created = client.post("/api/properties/add", headers=headers, json=property_payload)
    assert created.status_code == 201, created.get_json()
    property_id = created.get_json()["property"]["id"]

    with app.app_context():
        attached = db.session.get(UploadedImageAsset, asset_id)
        assert attached.property_id == property_id
        assert attached.status == "attached"
        assert attached.cleanup_after is None

    # A second listing cannot claim an image already attached elsewhere.
    duplicate = client.post(
        "/api/properties/add",
        headers=headers,
        environ_base={"REMOTE_ADDR": "192.0.2.77"},
        json={**property_payload, "title": "Second listing"},
    )
    assert duplicate.status_code == 400
    assert "already attached" in duplicate.get_json()["message"]

    # Removing the photo from the original listing detaches it and gives the
    # delayed cleanup job a 24-hour grace period.
    updated = client.put(
        f"/api/properties/update/{property_id}",
        headers=headers,
        json={"images": [], "image_asset_ids": []},
    )
    assert updated.status_code == 200, updated.get_json()
    with app.app_context():
        detached = db.session.get(UploadedImageAsset, asset_id)
        assert detached.property_id is None
        assert detached.status == "pending"
        assert detached.cleanup_after is not None
        assert detached.cleanup_after >= datetime.utcnow() + timedelta(hours=23, minutes=59)


def test_cleanup_fences_asset_before_cloudinary_delete_and_retries_sticky_claim(client, app, monkeypatch):
    import cloudinary.uploader
    from app.models import UploadedImageAsset
    from datetime import datetime, timedelta

    _cloudinary_config(app)
    signup = client.post("/api/auth/signup", json={
        "username": "Cleanup Race Owner",
        "email": "cleanup-race-owner@example.com",
        "password": "strongpass123",
    }).get_json()
    owner_id = signup["user"]["id"]

    with app.app_context():
        asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/cleanup-race",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/cleanup-race.png",
            purpose="property",
            status="pending",
            cleanup_after=datetime.utcnow() - timedelta(minutes=1),
        )
        db.session.add(asset)
        db.session.commit()
        asset_id = asset.id

    calls = []
    def destroy(public_id, **kwargs):
        calls.append(public_id)
        return {"result": "error"} if len(calls) == 1 else {"result": "ok"}

    monkeypatch.setattr(cloudinary.uploader, "destroy", destroy)
    first = app.test_cli_runner().invoke(args=["cleanup-uploaded-images"])
    assert first.exit_code == 0, first.output
    with app.app_context():
        asset = db.session.get(UploadedImageAsset, asset_id)
        assert asset is not None
        assert asset.status == "deleting"

    second = app.test_cli_runner().invoke(args=["cleanup-uploaded-images"])
    assert second.exit_code == 0, second.output
    assert calls == [
        "estatex/property-images/cleanup-race",
        "estatex/property-images/cleanup-race",
    ]
    with app.app_context():
        assert db.session.get(UploadedImageAsset, asset_id) is None


def test_deleting_image_cannot_be_attached_as_property_or_avatar(client, app):
    from app.models import UploadedImageAsset

    signup = client.post("/api/auth/signup", json={
        "username": "Deleting Asset Owner",
        "email": "deleting-asset-owner@example.com",
        "password": "strongpass123",
    }).get_json()
    token = signup["access_token"]
    owner_id = signup["user"]["id"]
    with app.app_context():
        property_asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/deleting",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/deleting.png",
            purpose="property",
            status="deleting",
        )
        avatar_asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/profile-images/deleting",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/avatar-deleting.png",
            purpose="avatar",
            status="deleting",
        )
        db.session.add_all([property_asset, avatar_asset])
        db.session.commit()
        property_asset_id, avatar_asset_id = property_asset.id, avatar_asset.id

    headers = {"Authorization": f"Bearer {token}"}
    property_response = client.post("/api/properties/add", headers=headers, json={
        "title": "Deleting image should not attach",
        "description": "A test listing for deletion fencing.",
        "price": 3500000,
        "location": "Baner",
        "city": "Pune",
        "property_type": "apartment",
        "images": ["https://res.cloudinary.com/test-cloud/image/upload/deleting.png"],
        "image_asset_ids": [property_asset_id],
    })
    assert property_response.status_code == 400

    avatar_response = client.put(
        "/api/users/profile",
        headers=headers,
        json={"avatar_asset_id": avatar_asset_id},
    )
    assert avatar_response.status_code == 400
