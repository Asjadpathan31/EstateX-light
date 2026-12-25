import re
from datetime import datetime, timedelta

import pytest

from app import create_app, db
from app.models import AccountActionToken, User


@pytest.fixture()
def verification_client(monkeypatch):
    outbox = []

    def fake_send(recipient, subject, body):
        outbox.append({"recipient": recipient, "subject": subject, "body": body})

    monkeypatch.setattr("app.auth.send_account_action_email", fake_send)
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "verification-test-secret",
        "JWT_SECRET_KEY": "verification-test-jwt-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "JWT_TOKEN_LOCATION": ["headers"],
        "JWT_COOKIE_CSRF_PROTECT": False,
        "AUTH_EMAIL_VERIFICATION_REQUIRED": True,
        "FRONTEND_BASE_URL": "https://estatex.example.test",
    })
    with app.app_context():
        db.create_all()
    client = app.test_client()
    yield client, outbox, app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def _signup(client):
    return client.post("/api/auth/signup", json={
        "username": "Verified User",
        "email": "verified@example.com",
        "password": "strong-pass-123",
    })


def _token_from_email(message):
    match = re.search(r"[?&]token=([A-Za-z0-9_-]+)", message["body"])
    assert match, "email should contain a URL-safe action token"
    return match.group(1)


def test_signup_requires_email_verification_before_login(verification_client):
    client, outbox, app = verification_client
    response = _signup(client)
    assert response.status_code == 201
    assert response.get_json()["user"]["is_verified"] is False
    assert len(outbox) == 1
    assert outbox[0]["subject"] == "Verify your EstateX email"

    blocked = client.post("/api/auth/login", json={
        "email": "verified@example.com", "password": "strong-pass-123"
    })
    assert blocked.status_code == 403

    raw_token = _token_from_email(outbox[0])
    with app.app_context():
        stored = AccountActionToken.query.one()
        assert stored.token_hash != raw_token
        assert len(stored.token_hash) == 64

    verified = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert verified.status_code == 200
    assert verified.get_json()["message"] == "Email verified. You can now sign in."

    login = client.post("/api/auth/login", json={
        "email": "verified@example.com", "password": "strong-pass-123"
    })
    assert login.status_code == 200

    replay = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert replay.status_code == 400


def test_password_reset_is_single_use_and_invalidates_old_password(verification_client):
    client, outbox, app = verification_client
    assert _signup(client).status_code == 201
    verify_token = _token_from_email(outbox[-1])
    assert client.post("/api/auth/verify-email", json={"token": verify_token}).status_code == 200

    old_login = client.post("/api/auth/login", json={
        "email": "verified@example.com", "password": "strong-pass-123"
    })
    assert old_login.status_code == 200
    old_access_token = old_login.get_json()["access_token"]

    requested = client.post("/api/auth/forgot-password", json={"email": "verified@example.com"})
    assert requested.status_code == 200
    assert requested.get_json() == {
        "message": "If an account exists for that email, password reset instructions will be sent."
    }
    reset_token = _token_from_email(outbox[-1])
    reset = client.post("/api/auth/reset-password", json={
        "token": reset_token, "new_password": "replacement-pass-456"
    })
    assert reset.status_code == 200

    with app.app_context():
        user = User.query.filter_by(email="verified@example.com").one()
        assert user.auth_token_version == 1

    stale_session = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {old_access_token}"},
    )
    assert stale_session.status_code == 401

    old_password_login = client.post("/api/auth/login", json={
        "email": "verified@example.com", "password": "strong-pass-123"
    })
    assert old_password_login.status_code == 401
    new_password_login = client.post("/api/auth/login", json={
        "email": "verified@example.com", "password": "replacement-pass-456"
    })
    assert new_password_login.status_code == 200

    replay = client.post("/api/auth/reset-password", json={
        "token": reset_token, "new_password": "another-pass-789"
    })
    assert replay.status_code == 400


def test_forgot_password_response_does_not_disclose_account_existence(verification_client):
    client, outbox, _app = verification_client
    assert _signup(client).status_code == 201

    existing = client.post("/api/auth/forgot-password", json={"email": "verified@example.com"})
    missing = client.post("/api/auth/forgot-password", json={"email": "missing@example.com"})
    assert existing.status_code == missing.status_code == 200
    assert existing.get_json() == missing.get_json()
    assert len(outbox) == 2



def test_resend_verification_rotates_previous_single_use_token(verification_client):
    client, outbox, _app = verification_client
    assert _signup(client).status_code == 201
    original_token = _token_from_email(outbox[0])

    resent = client.post("/api/auth/resend-verification", json={
        "email": "verified@example.com"
    })
    assert resent.status_code == 200
    assert len(outbox) == 2
    replacement_token = _token_from_email(outbox[1])
    assert replacement_token != original_token

    stale = client.post("/api/auth/verify-email", json={"token": original_token})
    assert stale.status_code == 400
    current = client.post("/api/auth/verify-email", json={"token": replacement_token})
    assert current.status_code == 200


def test_expired_verification_token_cannot_be_consumed(verification_client):
    client, outbox, app = verification_client
    assert _signup(client).status_code == 201
    token = _token_from_email(outbox[0])

    with app.app_context():
        action = AccountActionToken.query.one()
        action.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.session.commit()

    expired = client.post("/api/auth/verify-email", json={"token": token})
    assert expired.status_code == 400
    with app.app_context():
        action = AccountActionToken.query.one()
        assert action.used_at is None
