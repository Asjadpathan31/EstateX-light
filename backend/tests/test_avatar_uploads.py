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
