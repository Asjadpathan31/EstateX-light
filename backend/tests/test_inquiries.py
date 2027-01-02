from app.models import Inquiry


def _register(client, email):
    response = client.post("/api/auth/signup", json={
        "username": email.split("@")[0],
        "email": email,
        "password": "strong-pass-123",
    })
    assert response.status_code == 201
    return response.get_json()["access_token"]


def _listing(client, token):
    response = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Inquiry-ready apartment",
        "description": "A spacious apartment available for interested buyers.",
        "price": 7500000,
        "location": "Baner",
        "city": "Pune",
        "property_type": "Apartment",
        "listing_type": "sell",
    })
    assert response.status_code == 201
    return response.get_json()["property"]["id"]


def test_buyer_can_send_inquiry_and_only_participants_can_read_it(client):
    seller = _register(client, "inquiry-seller@example.com")
    buyer = _register(client, "inquiry-buyer@example.com")
    outsider = _register(client, "inquiry-outsider@example.com")
    property_id = _listing(client, seller)

    created = client.post("/api/inquiries/", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"property_id": property_id, "message": "I would like to know more about this property."})
    assert created.status_code == 201
    inquiry = created.get_json()["inquiry"]
    inquiry_id = inquiry["id"]
    assert inquiry["buyer"]["username"] == "inquiry-buyer"
    assert inquiry["seller"]["username"] == "inquiry-seller"
    assert inquiry["status"] == "new"

    seller_inbox = client.get("/api/inquiries/inbox", headers={"Authorization": f"Bearer {seller}"})
    buyer_sent = client.get("/api/inquiries/sent", headers={"Authorization": f"Bearer {buyer}"})
    outsider_inbox = client.get("/api/inquiries/inbox", headers={"Authorization": f"Bearer {outsider}"})
    outsider_sent = client.get("/api/inquiries/sent", headers={"Authorization": f"Bearer {outsider}"})
    assert seller_inbox.status_code == buyer_sent.status_code == 200
    assert [row["id"] for row in seller_inbox.get_json()] == [inquiry_id]
    assert [row["id"] for row in buyer_sent.get_json()] == [inquiry_id]
    assert outsider_inbox.get_json() == []
    assert outsider_sent.get_json() == []


def test_inquiry_status_is_seller_only_and_rejects_invalid_values(client):
    seller = _register(client, "inquiry-status-seller@example.com")
    buyer = _register(client, "inquiry-status-buyer@example.com")
    outsider = _register(client, "inquiry-status-outsider@example.com")
    property_id = _listing(client, seller)
    created = client.post("/api/inquiries/", headers={"Authorization": f"Bearer {buyer}"}, json={
        "property_id": property_id,
        "message": "Please share the complete property details.",
    })
    inquiry_id = created.get_json()["inquiry"]["id"]

    forbidden = client.patch(f"/api/inquiries/{inquiry_id}/status", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"status": "contacted"})
    outsider_forbidden = client.patch(f"/api/inquiries/{inquiry_id}/status", headers={
        "Authorization": f"Bearer {outsider}",
    }, json={"status": "contacted"})
    assert forbidden.status_code == outsider_forbidden.status_code == 403

    invalid = client.patch(f"/api/inquiries/{inquiry_id}/status", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"status": "deleted"})
    assert invalid.status_code == 400

    updated = client.patch(f"/api/inquiries/{inquiry_id}/status", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"status": "contacted"})
    assert updated.status_code == 200
    assert updated.get_json()["inquiry"]["status"] == "contacted"

    closed = client.patch(f"/api/inquiries/{inquiry_id}/status", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"status": "closed"})
    assert closed.status_code == 200
    assert closed.get_json()["inquiry"]["status"] == "closed"


def test_inquiry_rejects_self_contact_and_malformed_payloads(client):
    seller = _register(client, "inquiry-self-seller@example.com")
    buyer = _register(client, "inquiry-self-buyer@example.com")
    property_id = _listing(client, seller)
    headers = {"Authorization": f"Bearer {buyer}"}

    malformed = client.post("/api/inquiries/", headers=headers, json=["not", "an", "object"])
    assert malformed.status_code == 400

    for invalid_id in (True, 0, -1, "not-a-number"):
        response = client.post("/api/inquiries/", headers=headers, json={
            "property_id": invalid_id,
            "message": "Please share the complete property details.",
        })
        assert response.status_code == 400

    # Keep the validation assertions independent of the production 5/minute
    # creation limit: each remaining request gets its own test-client IP.
    client.environ_base["REMOTE_ADDR"] = "10.254.0.1"
    short_message = client.post("/api/inquiries/", headers=headers, json={
        "property_id": property_id, "message": "short",
    })
    client.environ_base["REMOTE_ADDR"] = "10.254.0.2"
    long_message = client.post("/api/inquiries/", headers=headers, json={
        "property_id": property_id, "message": "x" * 2001,
    })
    client.environ_base["REMOTE_ADDR"] = "10.254.0.3"
    non_text = client.post("/api/inquiries/", headers=headers, json={
        "property_id": property_id, "message": 123,
    })
    assert short_message.status_code == long_message.status_code == non_text.status_code == 400

    own_listing = _listing(client, seller)
    client.environ_base["REMOTE_ADDR"] = "10.254.0.4"
    self_contact = client.post("/api/inquiries/", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"property_id": own_listing, "message": "I am trying to contact myself here."})
    assert self_contact.status_code == 403


def test_inquiry_requires_authentication(client):
    response = client.post("/api/inquiries/", json={
        "property_id": 1,
        "message": "Please share the complete property details.",
    })
    assert response.status_code == 401
