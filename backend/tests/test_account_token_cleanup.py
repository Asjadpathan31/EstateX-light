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
        ])
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["cleanup-account-action-tokens"])
    assert result.exit_code == 0, result.output
    assert "Deleted 2 account-action token records and 1 revoked-token records." in result.output

    with app.app_context():
        remaining = {row.token_hash for row in AccountActionToken.query.all()}
        assert remaining == {"c" * 64, "d" * 64}
        remaining_jtis = {row.jti for row in RevokedToken.query.all()}
        assert remaining_jtis == {"recent-revoked-jwt"}

    # The maintenance command is safe to schedule repeatedly: a second run
    # should be a no-op and must leave still-valid tokens untouched.
    rerun = app.test_cli_runner().invoke(args=["cleanup-account-action-tokens"])
    assert rerun.exit_code == 0, rerun.output
    assert "Deleted 0 account-action token records and 0 revoked-token records." in rerun.output

    with app.app_context():
        remaining_after_rerun = {row.token_hash for row in AccountActionToken.query.all()}
        assert remaining_after_rerun == {"c" * 64, "d" * 64}
        remaining_jtis_after_rerun = {row.jti for row in RevokedToken.query.all()}
        assert remaining_jtis_after_rerun == {"recent-revoked-jwt"}
