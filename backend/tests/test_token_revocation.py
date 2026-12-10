def _signup(client):
    return client.post("/api/auth/signup", json={
        "username": "Token User",
        "email": "token@example.com",
        "password": "strong-pass-123",
    })


def test_refresh_rotates_and_revokes_previous_token(client):
    signup = _signup(client)
    assert signup.status_code == 201
    old_refresh = signup.get_json()["refresh_token"]

    refreshed = client.post(
        "/api/auth/refresh",
        headers={"Authorization": f"Bearer {old_refresh}"},
    )
    assert refreshed.status_code == 200
    payload = refreshed.get_json()
    assert payload.get("access_token")
    assert payload.get("refresh_token")

    reused = client.post(
        "/api/auth/refresh",
        headers={"Authorization": f"Bearer {old_refresh}"},
    )
    assert reused.status_code == 401


def test_logout_revokes_refresh_token(client):
    signup = _signup(client)
    refresh_token = signup.get_json()["refresh_token"]

    logged_out = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert logged_out.status_code == 200

    reused = client.post(
        "/api/auth/refresh",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert reused.status_code == 401
