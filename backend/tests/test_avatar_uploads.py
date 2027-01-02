import io

from app import db
from app.models import UploadedImageAsset, User


def configure_cloudinary(app):
    app.config.update({"CLOUDINARY_CLOUD_NAME": "test-cloud", "CLOUDINARY_API_KEY": "test-key", "CLOUDINARY_API_SECRET": "test-secret"})


def test_avatar_upload_is_separate_and_can_be_attached_to_profile(client, app, monkeypatch):
    import cloudinary.uploader
    configure_cloudinary(app)
    signup = client.post("/api/auth/signup", json={"username": "Avatar Owner", "email": "avatar-owner@example.com", "password": "strongpass123"}).get_json()
    monkeypatch.setattr(cloudinary.uploader, "upload", lambda stream, **kwargs: {
        "secure_url": "https://res.cloudinary.com/test-cloud/image/upload/avatar.png",
        "public_id": "estatex/profile-images/avatar", "width": 200, "height": 200, "format": "png", "bytes": 1200,
    })
    uploaded = client.post("/api/uploads/image", headers={"Authorization": f"Bearer {signup['access_token']}"},
        data={"purpose": "avatar", "image": (io.BytesIO(b"\x89PNG\r\n\x1a\nimage-data"), "avatar.png", "image/png")}, content_type="multipart/form-data")
    assert uploaded.status_code == 201
    asset_id = uploaded.get_json()["image"]["asset_id"]
    with app.app_context():
        asset = db.session.get(UploadedImageAsset, asset_id)
        assert asset.purpose == "avatar" and asset.status == "pending"
    updated = client.put("/api/users/profile", headers={"Authorization": f"Bearer {signup['access_token']}"},
        json={"avatar_asset_id": asset_id})
    assert updated.status_code == 200
    assert updated.get_json()["user"]["avatar"].endswith("/avatar.png")
    with app.app_context():
        asset = db.session.get(UploadedImageAsset, asset_id)
        user = User.query.filter_by(email="avatar-owner@example.com").one()
        assert asset.status == "attached" and asset.cleanup_after is None
        assert user.avatar_asset_id == asset_id


def test_profile_rejects_another_users_avatar_asset(client, app, monkeypatch):
    import cloudinary.uploader
    configure_cloudinary(app)
    owner = client.post("/api/auth/signup", json={"username": "Avatar Owner", "email": "avatar-owner-2@example.com", "password": "strongpass123"}).get_json()
    other = client.post("/api/auth/signup", json={"username": "Other User", "email": "avatar-other@example.com", "password": "strongpass123"}).get_json()
    monkeypatch.setattr(cloudinary.uploader, "upload", lambda stream, **kwargs: {
        "secure_url": "https://res.cloudinary.com/test-cloud/image/upload/avatar-2.png",
        "public_id": "estatex/profile-images/avatar-2", "width": 200, "height": 200, "format": "png", "bytes": 1200,
    })
    uploaded = client.post("/api/uploads/image", headers={"Authorization": f"Bearer {owner['access_token']}"},
        data={"purpose": "avatar", "image": (io.BytesIO(b"\x89PNG\r\n\x1a\nimage-data"), "avatar.png", "image/png")}, content_type="multipart/form-data")
    rejected = client.put("/api/users/profile", headers={"Authorization": f"Bearer {other['access_token']}"},
        json={"avatar_asset_id": uploaded.get_json()["image"]["asset_id"]})
    assert rejected.status_code == 400


def test_replacing_avatar_schedules_previous_asset_for_cleanup(client, app):
    signup = client.post("/api/auth/signup", json={"username": "Replace Avatar", "email": "avatar-replace@example.com", "password": "strongpass123"}).get_json()
    with app.app_context():
        user = User.query.filter_by(email="avatar-replace@example.com").one()
        old_asset = UploadedImageAsset(owner_id=user.id, public_id="old-avatar", secure_url="https://res.cloudinary.com/test/old.png", purpose="avatar", status="attached")
        new_asset = UploadedImageAsset(owner_id=user.id, public_id="new-avatar", secure_url="https://res.cloudinary.com/test/new.png", purpose="avatar", status="pending")
        db.session.add_all([old_asset, new_asset])
        db.session.flush()
        old_id, new_id = old_asset.id, new_asset.id
        user.avatar_asset_id = old_id
        user.avatar = old_asset.secure_url
        db.session.commit()
    response = client.put("/api/users/profile", headers={"Authorization": f"Bearer {signup['access_token']}"}, json={"avatar_asset_id": new_id})
    assert response.status_code == 200
    with app.app_context():
        old_asset = db.session.get(UploadedImageAsset, old_id)
        new_asset = db.session.get(UploadedImageAsset, new_id)
        user = User.query.filter_by(email="avatar-replace@example.com").one()
        assert user.avatar_asset_id == new_id
        assert old_asset.status == "pending" and old_asset.cleanup_after is not None
        assert new_asset.status == "attached" and new_asset.cleanup_after is None


def test_clearing_avatar_detaches_asset_for_delayed_cleanup(client, app):
    signup = client.post("/api/auth/signup", json={"username": "Clear Avatar", "email": "avatar-clear@example.com", "password": "strongpass123"}).get_json()
    with app.app_context():
        user = User.query.filter_by(email="avatar-clear@example.com").one()
        asset = UploadedImageAsset(owner_id=user.id, public_id="clear-avatar", secure_url="https://res.cloudinary.com/test/clear.png", purpose="avatar", status="attached")
        db.session.add(asset)
        db.session.flush()
        asset_id = asset.id
        user.avatar_asset_id = asset_id
        user.avatar = asset.secure_url
        db.session.commit()
    response = client.put("/api/users/profile", headers={"Authorization": f"Bearer {signup['access_token']}"}, json={"avatar_asset_id": None})
    assert response.status_code == 200
    assert response.get_json()["user"]["avatar"] is None
    with app.app_context():
        asset = db.session.get(UploadedImageAsset, asset_id)
        user = User.query.filter_by(email="avatar-clear@example.com").one()
        assert user.avatar_asset_id is None
        assert asset.status == "pending" and asset.cleanup_after is not None


def test_upload_rejects_unknown_image_purpose(client, app, monkeypatch):
    import cloudinary.uploader
    configure_cloudinary(app)
    signup = client.post("/api/auth/signup", json={"username": "Purpose User", "email": "avatar-purpose@example.com", "password": "strongpass123"}).get_json()
    monkeypatch.setattr(cloudinary.uploader, "upload", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("provider must not be called")))
    response = client.post("/api/uploads/image", headers={"Authorization": f"Bearer {signup['access_token']}"},
        data={"purpose": "unknown", "image": (io.BytesIO(bytes([137]) + b"PNG\r\n" + bytes([26]) + b"\nimage-data"), "avatar.png", "image/png")}, content_type="multipart/form-data")
    assert response.status_code == 400


def test_property_listing_rejects_avatar_asset(client, app):
    signup = client.post("/api/auth/signup", json={"username": "Avatar Property", "email": "avatar-property@example.com", "password": "strongpass123"}).get_json()
    with app.app_context():
        user = User.query.filter_by(email="avatar-property@example.com").one()
        asset = UploadedImageAsset(
            owner_id=user.id,
            public_id="avatar-not-property",
            secure_url="https://res.cloudinary.com/test/avatar-not-property.png",
            purpose="avatar",
            status="pending",
        )
        db.session.add(asset)
        db.session.commit()
        asset_id = asset.id
    response = client.post("/api/properties/add", headers={"Authorization": f"Bearer {signup['access_token']}"}, json={
        "title": "Avatar isolation test",
        "description": "An avatar must never be used as a property photo.",
        "price": 2500000,
        "location": "Kothrud",
        "city": "Pune",
        "property_type": "apartment",
        "images": ["https://res.cloudinary.com/test/avatar-not-property.png"],
        "image_asset_ids": [asset_id],
    })
    assert response.status_code == 400
    assert "not property images" in response.get_json()["message"]
