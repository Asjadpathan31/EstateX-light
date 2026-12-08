def test_health_checks_database(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "connected"}


def test_signup_login_and_authenticated_profile(client):
    signup = client.post("/api/auth/signup", json={
        "username": "Test User",
        "email": "test@example.com",
        "password": "testpass123",
    })
    assert signup.status_code == 201
    signup_data = signup.get_json()
    assert "access_token" in signup_data
    assert "refresh_token" in signup_data
    assert "password" not in signup_data["user"]

    login = client.post("/api/auth/login", json={
        "email": "TEST@example.com",
        "password": "testpass123",
    })
    assert login.status_code == 200
    token = login.get_json()["access_token"]

    profile = client.get("/api/auth/me", headers={
        "Authorization": f"Bearer {token}",
    })
    assert profile.status_code == 200
    assert profile.get_json()["email"] == "test@example.com"


def test_duplicate_signup_is_rejected(client):
    payload = {
        "username": "Test User",
        "email": "duplicate@example.com",
        "password": "testpass123",
    }
    assert client.post("/api/auth/signup", json=payload).status_code == 201
    response = client.post("/api/auth/signup", json=payload)
    assert response.status_code == 409


def test_refresh_token_returns_new_access_token(client):
    signup = client.post("/api/auth/signup", json={
        "username": "Refresh User",
        "email": "refresh@example.com",
        "password": "testpass123",
    })
    refresh_token = signup.get_json()["refresh_token"]
    response = client.post("/api/auth/refresh", headers={
        "Authorization": f"Bearer {refresh_token}",
    })
    assert response.status_code == 200
    assert response.get_json()["access_token"]

def test_public_listing_does_not_expose_seller_contact_details(client):
    signup = client.post("/api/auth/signup", json={
        "username": "Property Owner",
        "email": "owner@example.com",
        "password": "testpass123",
    })
    token = signup.get_json()["access_token"]
    created = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Test apartment",
        "description": "A test property",
        "price": 5000000,
        "location": "Baner",
        "city": "Pune",
        "property_type": "apartment",
        "listing_type": "sell",
    })
    assert created.status_code == 201

    listing = client.get("/api/properties/").get_json()["properties"][0]
    assert listing["owner"]["username"] == "Property Owner"
    assert "email" not in listing["owner"]
    assert "phone" not in listing["owner"]
