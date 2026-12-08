import pytest

from app import create_app, db
from app.models import RevokedToken


@pytest.fixture()
def cookie_client():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "cookie-test-secret",
        "JWT_SECRET_KEY": "cookie-test-jwt-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "JWT_TOKEN_LOCATION": ["cookies"],
        "JWT_COOKIE_CSRF_PROTECT": True,
        "AUTH_EMAIL_VERIFICATION_REQUIRED": False,
        "JWT_COOKIE_SECURE": False,
        "JWT_COOKIE_SAMESITE": "Lax",
        "JWT_ACCESS_COOKIE_PATH": "/api/",
        "JWT_REFRESH_COOKIE_PATH": "/api/auth",
        "JWT_ACCESS_CSRF_COOKIE_PATH": "/",
        "JWT_REFRESH_CSRF_COOKIE_PATH": "/",
        "JWT_ACCESS_CSRF_HEADER_NAME": "X-CSRF-TOKEN",
        "JWT_REFRESH_CSRF_HEADER_NAME": "X-CSRF-TOKEN",
    })
    with app.app_context():
        db.create_all()
        client = app.test_client()
        yield client
        db.session.remove()
        db.drop_all()


def _signup(client):
    return client.post("/api/auth/signup", json={
        "username": "Cookie User",
        "email": "cookie@example.com",
        "password": "strong-pass-123",
    })


def test_cookie_login_sets_httponly_session_and_csrf_protects_writes(cookie_client):
    signup = _signup(cookie_client)
    assert signup.status_code == 201
    payload = signup.get_json()
    assert "access_token" not in payload
    assert "refresh_token" not in payload

    access_cookie = cookie_client.get_cookie("access_token_cookie", path="/api/")
    refresh_cookie = cookie_client.get_cookie("refresh_token_cookie", path="/api/auth")
    access_csrf = cookie_client.get_cookie("csrf_access_token")
    refresh_csrf = cookie_client.get_cookie("csrf_refresh_token")
    assert access_cookie and refresh_cookie and access_csrf and refresh_csrf
    assert access_cookie.http_only is True
    assert refresh_cookie.http_only is True
    assert access_csrf.http_only is False
    assert refresh_csrf.http_only is False
    assert payload["csrf_access_token"] == access_csrf.value
    assert payload["csrf_refresh_token"] == refresh_csrf.value

    # A cross-origin frontend cannot read API-host cookies. The credentialed
    # bootstrap endpoint returns only CSRF values, never the HttpOnly JWTs.
    bootstrap = cookie_client.get("/api/auth/csrf")
    assert bootstrap.status_code == 200
    assert bootstrap.headers["Cache-Control"] == "no-store"
    assert bootstrap.get_json() == {
        "csrf_access_token": access_csrf.value,
        "csrf_refresh_token": refresh_csrf.value,
    }

    me = cookie_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.get_json()["email"] == "cookie@example.com"

    # A valid cookie alone cannot authorize a state-changing request.
    without_csrf = cookie_client.post("/api/appointments/", json={})
    assert without_csrf.status_code == 401

    with_csrf = cookie_client.post(
        "/api/appointments/",
        json={},
        headers={"X-CSRF-TOKEN": access_csrf.value},
    )
    assert with_csrf.status_code == 400


def test_cookie_refresh_rotates_token_and_logout_revokes_both_session_tokens(cookie_client):
    signup = _signup(cookie_client)
    assert signup.status_code == 201
    old_refresh = cookie_client.get_cookie("refresh_token_cookie", path="/api/auth").value
    old_refresh_csrf = cookie_client.get_cookie("csrf_refresh_token").value

    rotated = cookie_client.post(
        "/api/auth/refresh",
        json={},
        headers={"X-CSRF-TOKEN": old_refresh_csrf},
    )
    assert rotated.status_code == 200
    assert "access_token" not in rotated.get_json()
    assert "refresh_token" not in rotated.get_json()
    new_refresh = cookie_client.get_cookie("refresh_token_cookie", path="/api/auth").value
    assert new_refresh != old_refresh

    with cookie_client.application.app_context():
        assert RevokedToken.query.count() == 1

    # Keep a copy of the current access JWT to simulate a stolen token.
    access_cookie = cookie_client.get_cookie("access_token_cookie", path="/api/").value
    refresh_csrf = cookie_client.get_cookie("csrf_refresh_token").value
    logged_out = cookie_client.post(
        "/api/auth/logout",
        json={},
        headers={"X-CSRF-TOKEN": refresh_csrf},
    )
    assert logged_out.status_code == 200
    assert cookie_client.get_cookie("access_token_cookie", path="/api/") is None
    assert cookie_client.get_cookie("refresh_token_cookie", path="/api/auth") is None

    with cookie_client.application.app_context():
        # One old refresh token was revoked during rotation; logout revokes
        # the current refresh token and the current access token.
        assert RevokedToken.query.count() == 3

    # Replaying the copied access JWT must fail even though it has not expired.
    cookie_client.set_cookie("access_token_cookie", access_cookie, path="/api/")
    replay = cookie_client.get("/api/auth/me")
    assert replay.status_code == 401


def test_cookie_cors_allows_configured_frontend_with_credentials(cookie_client):
    response = cookie_client.options(
        "/api/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert response.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"
    assert response.headers.get("Access-Control-Allow-Credentials") == "true"
    allowed_headers = response.headers.get("Access-Control-Allow-Headers", "").lower()
    assert "x-csrf-token" in allowed_headers


def test_cookie_cors_rejects_unconfigured_frontend_origin(cookie_client):
    response = cookie_client.options(
        "/api/auth/login",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers.get("Access-Control-Allow-Origin") is None
    assert response.headers.get("Access-Control-Allow-Credentials") is None


def test_password_change_invalidates_existing_refresh_cookie(cookie_client):
    signup = _signup(cookie_client)
    assert signup.status_code == 201
    access_csrf = cookie_client.get_cookie("csrf_access_token").value
    refresh_csrf = cookie_client.get_cookie("csrf_refresh_token").value

    changed = cookie_client.put(
        "/api/users/change-password",
        json={"old_password": "strong-pass-123", "new_password": "new-strong-pass-456"},
        headers={"X-CSRF-TOKEN": access_csrf},
    )
    assert changed.status_code == 200

    # The browser still holds the old refresh cookie, but its account version
    # no longer matches the user's credential version.
    refresh = cookie_client.post(
        "/api/auth/refresh",
        json={},
        headers={"X-CSRF-TOKEN": refresh_csrf},
    )
    assert refresh.status_code == 401
