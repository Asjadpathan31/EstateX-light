from datetime import datetime, timedelta

from app import db
from app.models import AccountActionToken, User


def test_cleanup_command_removes_expired_and_old_used_tokens(verification_client):
    client, outbox, app = verification_client
    assert client.post("/api/auth/signup", json={
        "username": "Cleanup User",
        "email": "cleanup@example.com",
        "password": "strong-pass-123",
    }).status_code == 201

    now = datetime.utcnow()
    with app.app_context():
        user = User.query.filter_by(email="cleanup@example.com").one()
        db.session.add_all([
            AccountActionToken(
                user_id=user.id, token_hash="a" * 64, purpose="email_verification",
                expires_at=now - timedelta(minutes=1),
            ),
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
        ])
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["cleanup-account-action-tokens"])
    assert result.exit_code == 0, result.output
    assert "Deleted 2" in result.output

    with app.app_context():
        remaining = {row.token_hash for row in AccountActionToken.query.all()}
        assert remaining == {"c" * 64, "d" * 64}
