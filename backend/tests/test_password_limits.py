from app import bcrypt, db
from app.models import User


def _signup(client, email="password-limit@example.com", password="safe-password-123"):
    return client.post("/api/auth/signup", json={
        "username": "Password Limit User",
        "email": email,
        "password": password,
    })


def test_signup_rejects_passwords_over_bcrypt_byte_limit(client):
    too_long_ascii = _signup(client, password="a" * 73)
    assert too_long_ascii.status_code == 400
    assert "72 UTF-8 bytes" in too_long_ascii.get_json()["message"]

    too_long_unicode = _signup(
        client,
        email="unicode-password-limit@example.com",
        password="🙂" * 24,
    )
    assert too_long_unicode.status_code == 400
    assert "72 UTF-8 bytes" in too_long_unicode.get_json()["message"]


def test_signup_rejects_null_bytes_in_password(client):
    response = _signup(client, password="safe-pass\x00word")
    assert response.status_code == 400
    assert "null bytes" in response.get_json()["message"]


def test_password_change_rejects_password_over_bcrypt_byte_limit(client):
    signup = _signup(client, email="password-change-limit@example.com")
    assert signup.status_code == 201
    token = signup.get_json()["access_token"]

    response = client.put(
        "/api/users/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "old_password": "safe-password-123",
            "new_password": "b" * 73,
        },
    )
    assert response.status_code == 400
    assert "72 UTF-8 bytes" in response.get_json()["message"]


def test_login_preserves_legacy_bcrypt_truncation_for_existing_hashes(client, app):
    legacy_password = "a" * 72 + "-legacy-suffix"
    legacy_hash = bcrypt.generate_password_hash(
        legacy_password.encode("utf-8")[:72]
    ).decode("utf-8")

    with app.app_context():
        db.session.add(User(
            username="Legacy Password User",
            email="legacy-password@example.com",
            password=legacy_hash,
        ))
        db.session.commit()

    response = client.post("/api/auth/login", json={
        "email": "legacy-password@example.com",
        "password": legacy_password,
    })
    assert response.status_code == 200
    assert response.get_json()["access_token"]
