import pytest
from datetime import datetime, timedelta

from app import create_app, db
from app.models import AccountActionToken, User, RevokedToken


@pytest.fixture()
def cleanup_client(monkeypatch):
    monkeypatch.setattr("app.auth.send_account_action_email", lambda *args, **kwargs: None)
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "cleanup-test-secret",
        "JWT_SECRET_KEY": "cleanup-test-jwt-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "JWT_TOKEN_LOCATION": ["headers"],
        "JWT_COOKIE_CSRF_PROTECT": False,
        "AUTH_EMAIL_VERIFICATION_REQUIRED": True,
        "FRONTEND_BASE_URL": "https://estatex.example.test",
    })
    with app.app_context():
        db.create_all()
    yield app.test_client(), app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_cleanup_command_removes_expired_and_old_used_tokens(cleanup_client):
    client, app = cleanup_client
    assert client.post("/api/auth/signup", json={
        "username": "Cleanup User",
        "email": "cleanup@example.com",
        "password": "strong-pass-123",
    }).status_code == 201

    now = datetime.utcnow()
    with app.app_context():
        user = User.query.filter_by(email="cleanup@example.com").one()
        signup_token = AccountActionToken.query.one()
        signup_token.expires_at = now - timedelta(minutes=1)
        db.session.add_all([
            AccountActionToken(
                user_id=user.id, token_hash="b" * 64, purpose="email_verification",
                expires_at=now + timedelta(days=1), used_at=now - timedelta(days=8),
            ),
            AccountActionToken(
                user_id=user.id, token_hash="c" * 64, purpose="email_verification",
                expires_at=now + timedelta(days=1), used_at=now - timedelta(days=1),
            ),
            AccountActionToken(
                user_id=user.id, token_hash="d" * 64, purpose="email_verification",
                expires_at=now + timedelta(days=1),
            ),
            RevokedToken(
                jti="old-revoked-jwt", token_type="refresh", user_id=user.id,
                revoked_at=now - timedelta(days=32),
            ),
            RevokedToken(
                jti="recent-revoked-jwt", token_type="access", user_id=user.id,
                revoked_at=now - timedelta(days=2),
            ),
            # A refresh-token revocation must survive until the configured
            # 30-day lifetime plus the one-day safety margin has elapsed.
            RevokedToken(
                jti="still-valid-refresh-revocation", token_type="refresh", user_id=user.id,
                revoked_at=now - timedelta(days=30),
            ),
        ])
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["cleanup-account-action-tokens"])
    assert result.exit_code == 0, result.output
    assert "Deleted 2 account-action token records and 1 revoked-token records." in result.output

    with app.app_context():
        remaining = {row.token_hash for row in AccountActionToken.query.all()}
        assert remaining == {"c" * 64, "d" * 64}
        remaining_jtis = {row.jti for row in RevokedToken.query.all()}
        assert remaining_jtis == {"recent-revoked-jwt", "still-valid-refresh-revocation"}

    # The maintenance command is safe to schedule repeatedly: a second run
    # should be a no-op and must leave still-valid tokens untouched.
    rerun = app.test_cli_runner().invoke(args=["cleanup-account-action-tokens"])
    assert rerun.exit_code == 0, rerun.output
    assert "Deleted 0 account-action token records and 0 revoked-token records." in rerun.output

    with app.app_context():
        remaining_after_rerun = {row.token_hash for row in AccountActionToken.query.all()}
        assert remaining_after_rerun == {"c" * 64, "d" * 64}
        remaining_jtis_after_rerun = {row.jti for row in RevokedToken.query.all()}
        assert remaining_jtis_after_rerun == {"recent-revoked-jwt", "still-valid-refresh-revocation"}



def test_uploaded_image_cleanup_deletes_only_expired_pending_assets(client, app, monkeypatch):
    from datetime import datetime, timedelta
    from click.testing import CliRunner
    import cloudinary.uploader
    from app import db
    from app.models import UploadedImageAsset

    signup = client.post("/api/auth/signup", json={
        "username": "Cleanup Owner",
        "email": "cleanup-owner@example.com",
        "password": "strongpass123",
    })
    owner_id = signup.get_json()["user"]["id"]
    app.config.update({
        "CLOUDINARY_CLOUD_NAME": "test-cloud",
        "CLOUDINARY_API_KEY": "test-key",
        "CLOUDINARY_API_SECRET": "test-secret",
    })
    with app.app_context():
        expired = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/expired",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/expired.png",
            status="pending",
            created_at=datetime.utcnow() - timedelta(hours=25),
        )
        active = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/active",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/active.png",
            status="pending",
            created_at=datetime.utcnow(),
        )
        attached = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/attached",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/attached.png",
            purpose="property",
            status="attached",
            created_at=datetime.utcnow() - timedelta(days=5),
        )
        attached_avatar = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/profile-images/attached-avatar",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/attached-avatar.png",
            purpose="avatar",
            status="attached",
            created_at=datetime.utcnow() - timedelta(days=5),
        )
        db.session.add_all([expired, active, attached, attached_avatar])
        db.session.commit()
        expired_id, active_id, attached_id, attached_avatar_id = (
            expired.id, active.id, attached.id, attached_avatar.id
        )

    deleted_public_ids = []
    monkeypatch.setattr(cloudinary.uploader, "destroy", lambda public_id, **kwargs: (
        deleted_public_ids.append(public_id) or {"result": "ok"}
    ))
    result = CliRunner().invoke(app.cli, ["cleanup-uploaded-images"])
    assert result.exit_code == 0, result.output
    assert deleted_public_ids == ["estatex/property-images/expired"]
    with app.app_context():
        assert db.session.get(UploadedImageAsset, expired_id) is None
        assert db.session.get(UploadedImageAsset, active_id) is not None
        assert db.session.get(UploadedImageAsset, attached_id) is not None
        # An attached avatar is live user profile data and must never be swept.
        assert db.session.get(UploadedImageAsset, attached_avatar_id) is not None


def test_image_cleanup_never_deletes_pending_assets_still_referenced_by_records(client, app, monkeypatch):
    import cloudinary.uploader
    from app.models import Property, UploadedImageAsset

    signup = client.post("/api/auth/signup", json={
        "username": "Referenced Cleanup Owner",
        "email": "referenced-cleanup@example.com",
        "password": "strongpass123",
    })
    owner_id = signup.get_json()["user"]["id"]
    app.config.update({
        "CLOUDINARY_CLOUD_NAME": "test-cloud",
        "CLOUDINARY_API_KEY": "test-key",
        "CLOUDINARY_API_SECRET": "test-secret",
    })

    old = datetime.utcnow() - timedelta(hours=25)
    with app.app_context():
        owner = User.query.filter_by(id=owner_id).one()
        listing = Property(
            title="Referenced image listing",
            description="A listing retaining an image reference",
            price=1000000,
            location="Pune",
            city="Pune",
            property_type="apartment",
            user_id=owner_id,
        )
        db.session.add(listing)
        db.session.flush()

        orphan = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/cleanup-orphan",
            secure_url="https://res.cloudinary.com/test/cleanup-orphan.png",
            status="pending",
            created_at=old,
        )
        linked_property = UploadedImageAsset(
            owner_id=owner_id,
            property_id=listing.id,
            public_id="estatex/property-images/cleanup-linked-property",
            secure_url="https://res.cloudinary.com/test/cleanup-linked-property.png",
            status="pending",
            created_at=old,
        )
        linked_avatar = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/profile-images/cleanup-linked-avatar",
            secure_url="https://res.cloudinary.com/test/cleanup-linked-avatar.png",
            purpose="avatar",
            status="pending",
            created_at=old,
        )
        db.session.add_all([orphan, linked_property, linked_avatar])
        db.session.flush()
        owner.avatar_asset_id = linked_avatar.id
        db.session.commit()
        orphan_id, property_asset_id, avatar_asset_id = (
            orphan.id, linked_property.id, linked_avatar.id
        )

    destroyed = []
    monkeypatch.setattr(cloudinary.uploader, "destroy", lambda public_id, **kwargs: (
        destroyed.append(public_id) or {"result": "ok"}
    ))
    result = app.test_cli_runner().invoke(args=["cleanup-uploaded-images"])
    assert result.exit_code == 0, result.output
    assert destroyed == ["estatex/property-images/cleanup-orphan"]

    with app.app_context():
        assert db.session.get(UploadedImageAsset, orphan_id) is None
        assert db.session.get(UploadedImageAsset, property_asset_id) is not None
        assert db.session.get(UploadedImageAsset, avatar_asset_id) is not None
