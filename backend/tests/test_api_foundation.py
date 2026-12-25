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


def _create_user(client, email):
    response = client.post("/api/auth/signup", json={
        "username": "API Tester",
        "email": email,
        "password": "strongpass123",
    })
    return response.get_json()["access_token"]


def _create_property(client, token):
    return client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Validated home",
        "description": "A property used for API tests",
        "price": 2500000,
        "location": "Kothrud",
        "city": "Pune",
        "property_type": "apartment",
        "listing_type": "sell",
    })


def test_auth_endpoints_reject_malformed_payloads(client):
    assert client.post("/api/auth/signup", data="not-json").status_code == 400
    assert client.post("/api/auth/login", json={"email": [], "password": "x"}).status_code == 400


def test_property_creation_rejects_invalid_values(client):
    token = _create_user(client, "invalid-property@example.com")
    response = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Bad price",
        "description": "Invalid property",
        "price": -100,
        "location": "Pune",
        "city": "Pune",
        "property_type": "apartment",
    })
    assert response.status_code == 400
    assert "price" in response.get_json()["errors"]


def test_property_update_is_owner_only(client):
    owner_token = _create_user(client, "owner2@example.com")
    other_token = _create_user(client, "other@example.com")
    created = _create_property(client, owner_token)
    property_id = created.get_json()["property"]["id"]
    response = client.put(f"/api/properties/update/{property_id}", headers={
        "Authorization": f"Bearer {other_token}",
    }, json={"title": "Hijacked title"})
    assert response.status_code == 403


def test_duplicate_reviews_are_rejected(client):
    token = _create_user(client, "reviewer@example.com")
    created = _create_property(client, token)
    property_id = created.get_json()["property"]["id"]
    headers = {"Authorization": f"Bearer {token}"}
    first = client.post(f"/api/reviews/{property_id}", headers=headers,
                        json={"rating": 5, "comment": "Looks good"})
    second = client.post(f"/api/reviews/{property_id}", headers=headers,
                         json={"rating": 4, "comment": "Second review"})
    assert first.status_code == 201
    assert second.status_code == 409


def test_save_endpoint_toggles_saved_property(client, app):
    from app.models import SavedProperty
    token = _create_user(client, "saver@example.com")
    created = _create_property(client, token)
    property_id = created.get_json()["property"]["id"]
    headers = {"Authorization": f"Bearer {token}"}
    saved_response = client.post(f"/api/properties/save/{property_id}", headers=headers)
    assert saved_response.status_code == 200
    assert saved_response.get_json()["saved"] is True
    removed_response = client.post(f"/api/properties/save/{property_id}", headers=headers)
    assert removed_response.status_code == 200
    assert removed_response.get_json()["saved"] is False
    with app.app_context():
        assert SavedProperty.query.filter_by(property_id=property_id).count() == 0


def test_database_rejects_duplicate_saved_property_pair(client, app):
    from sqlalchemy.exc import IntegrityError
    from app import db
    from app.models import SavedProperty
    token = _create_user(client, "unique-save@example.com")
    created = _create_property(client, token)
    property_id = created.get_json()["property"]["id"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post(f"/api/properties/save/{property_id}", headers=headers).status_code == 200

    with app.app_context():
        user_id = 1
        db.session.add(SavedProperty(user_id=user_id, property_id=property_id))
        try:
            db.session.commit()
            assert False, "The database should reject a duplicate save pair"
        except IntegrityError:
            db.session.rollback()


def test_database_rejects_duplicate_review_pair(client, app):
    from sqlalchemy.exc import IntegrityError
    from app import db
    from app.models import Review
    token = _create_user(client, "unique-review@example.com")
    created = _create_property(client, token)
    property_id = created.get_json()["property"]["id"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post(f"/api/reviews/{property_id}", headers=headers,
                       json={"rating": 5, "comment": "First review"}).status_code == 201

    with app.app_context():
        db.session.add(Review(user_id=1, property_id=property_id, rating=4, comment="Duplicate"))
        try:
            db.session.commit()
            assert False, "The database should reject a duplicate review pair"
        except IntegrityError:
            db.session.rollback()


def test_private_inquiry_flow_and_owner_only_status_updates(client):
    owner_token = _create_user(client, "inquiry-owner@example.com")
    buyer_token = _create_user(client, "inquiry-buyer@example.com")
    created = _create_property(client, owner_token)
    property_id = created.get_json()["property"]["id"]
    buyer_headers = {"Authorization": f"Bearer {buyer_token}"}
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    sent = client.post("/api/inquiries/", headers=buyer_headers, json={
        "property_id": property_id,
        "message": "I am interested. Is the property available for a visit?",
    })
    assert sent.status_code == 201
    inquiry_id = sent.get_json()["inquiry"]["id"]

    inbox = client.get("/api/inquiries/inbox", headers=owner_headers)
    sent_items = client.get("/api/inquiries/sent", headers=buyer_headers)
    assert inbox.status_code == 200
    assert sent_items.status_code == 200
    assert inbox.get_json()[0]["message"].startswith("I am interested")
    assert sent_items.get_json()[0]["property"]["id"] == property_id
    assert "email" not in inbox.get_json()[0]["buyer"]
    assert "phone" not in inbox.get_json()[0]["buyer"]

    denied = client.patch(f"/api/inquiries/{inquiry_id}/status", headers=buyer_headers,
                          json={"status": "contacted"})
    assert denied.status_code == 403
    updated = client.patch(f"/api/inquiries/{inquiry_id}/status", headers=owner_headers,
                           json={"status": "contacted"})
    assert updated.status_code == 200
    assert updated.get_json()["inquiry"]["status"] == "contacted"


def test_property_owner_cannot_inquire_on_own_listing(client):
    token = _create_user(client, "self-inquiry@example.com")
    created = _create_property(client, token)
    property_id = created.get_json()["property"]["id"]
    response = client.post("/api/inquiries/", headers={
        "Authorization": f"Bearer {token}",
    }, json={"property_id": property_id, "message": "I want to contact myself."})
    assert response.status_code == 403



def test_property_images_require_valid_https_urls_and_limit_count(client):
    token = _create_user(client, "image-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    base = {
        "title": "Image validation home",
        "description": "A property used to validate image metadata.",
        "price": 3200000,
        "location": "Aundh",
        "city": "Pune",
        "property_type": "apartment",
    }

    for index, invalid_url in enumerate((
        "http://example.com/photo.jpg",
        "javascript:alert(1)",
        "https:///missing-host.jpg",
        "https://user:pass@example.com/photo.jpg",
        " https://example.com/photo.jpg",
        "https://example.com:invalid/photo.jpg",
        "https://exa mple.com/photo.jpg",
    )):
        # The create endpoint is limited to five requests per hour. Give each
        # validation-only request its own test IP so this test exercises URL
        # validation rather than the rate limiter.
        response = client.post(
            "/api/properties/add",
            headers=headers,
            environ_base={"REMOTE_ADDR": f"192.0.2.{20 + index}"},
            json={**base, "images": [invalid_url]},
        )
        assert response.status_code == 400
        assert "images" in response.get_json()["errors"]

    too_many = client.post("/api/properties/add", headers=headers,
                           json={**base, "images": [f"https://img.example/{i}.jpg" for i in range(11)]})
    assert too_many.status_code == 400
    assert "images" in too_many.get_json()["errors"]

    # Use a separate test client IP so the validation assertions above do not
    # consume the create-property rate-limit budget for this success case.
    valid = client.post("/api/properties/add", headers=headers,
                        environ_base={"REMOTE_ADDR": "192.0.2.10"},
                        json={**base, "images": ["https://images.example.com/home.jpg"]})
    assert valid.status_code == 201
    assert valid.get_json()["property"]["images"] == ["https://images.example.com/home.jpg"]


def test_property_amenities_must_be_bounded_text(client):
    token = _create_user(client, "amenity-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/api/properties/add", headers=headers, json={
        "title": "Amenity validation home",
        "description": "A property used to validate amenity metadata.",
        "price": 3200000,
        "location": "Aundh",
        "city": "Pune",
        "property_type": "apartment",
        "amenities": ["Lift", {"unexpected": "object"}],
    })
    assert response.status_code == 400
    assert "amenities" in response.get_json()["errors"]


def test_password_change_revokes_current_access_token_and_allows_new_login(client):
    signup = client.post("/api/auth/signup", json={
        "username": "Password Change User",
        "email": "password-change@example.com",
        "password": "oldpassword123",
    })
    access_token = signup.get_json()["access_token"]
    response = client.put("/api/users/change-password", headers={
        "Authorization": f"Bearer {access_token}",
    }, json={"old_password": "oldpassword123", "new_password": "newpassword456"})
    assert response.status_code == 200

    old_session = client.get("/api/auth/me", headers={
        "Authorization": f"Bearer {access_token}",
    })
    assert old_session.status_code == 401

    old_refresh_session = client.post("/api/auth/refresh", headers={
        "Authorization": f"Bearer {signup.get_json()['refresh_token']}",
    })
    assert old_refresh_session.status_code == 401

    old_password_login = client.post("/api/auth/login", json={
        "email": "password-change@example.com",
        "password": "oldpassword123",
    })
    assert old_password_login.status_code == 401

    new_password_login = client.post("/api/auth/login", json={
        "email": "password-change@example.com",
        "password": "newpassword456",
    })
    assert new_password_login.status_code == 200
    assert new_password_login.get_json()["access_token"]


def test_password_change_rejects_wrong_current_password(client):
    token = _create_user(client, "wrong-current-password@example.com")
    response = client.put("/api/users/change-password", headers={
        "Authorization": f"Bearer {token}",
    }, json={"old_password": "incorrect-password", "new_password": "newpassword456"})
    assert response.status_code == 401



def test_refresh_token_rotation_rejects_reuse_of_previous_token(client):
    signup = client.post("/api/auth/signup", json={
        "username": "Rotation User",
        "email": "rotation@example.com",
        "password": "strongpass123",
    })
    original_refresh = signup.get_json()["refresh_token"]

    rotated = client.post("/api/auth/refresh", headers={
        "Authorization": f"Bearer {original_refresh}",
    })
    assert rotated.status_code == 200
    replacement_refresh = rotated.get_json()["refresh_token"]
    assert replacement_refresh != original_refresh

    replay = client.post("/api/auth/refresh", headers={
        "Authorization": f"Bearer {original_refresh}",
    })
    assert replay.status_code == 401

    replacement_works = client.post("/api/auth/refresh", headers={
        "Authorization": f"Bearer {replacement_refresh}",
    })
    assert replacement_works.status_code == 200


def test_logout_revokes_refresh_token(client):
    signup = client.post("/api/auth/signup", json={
        "username": "Logout User",
        "email": "logout@example.com",
        "password": "strongpass123",
    })
    refresh_token = signup.get_json()["refresh_token"]

    logout = client.post("/api/auth/logout", headers={
        "Authorization": f"Bearer {refresh_token}",
    })
    assert logout.status_code == 200

    replay = client.post("/api/auth/refresh", headers={
        "Authorization": f"Bearer {refresh_token}",
    })
    assert replay.status_code == 401



def test_profile_avatar_requires_safe_https_url(client):
    token = _create_user(client, "avatar-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    for invalid_avatar in (
        "http://images.example.com/avatar.jpg",
        "javascript:alert(1)",
        "https:///missing-host.jpg",
        "https://user:pass@images.example.com/avatar.jpg",
        "https://images.example.com:invalid/avatar.jpg",
        "https://exa mple.com/avatar.jpg",
        " https://images.example.com/avatar.jpg",
        "https://images.example.com/" + ("x" * 240),
    ):
        response = client.put("/api/users/profile", headers=headers,
                              json={"avatar": invalid_avatar})
        assert response.status_code == 400

    valid = client.put("/api/users/profile", headers=headers, json={
        "avatar": "https://images.example.com/avatar.jpg",
    })
    assert valid.status_code == 200
    assert valid.get_json()["user"]["avatar"] == "https://images.example.com/avatar.jpg"

    cleared = client.put("/api/users/profile", headers=headers, json={"avatar": None})
    assert cleared.status_code == 200
    assert cleared.get_json()["user"]["avatar"] is None



def test_password_change_is_rate_limited(client):
    client.environ_base["REMOTE_ADDR"] = "198.51.100.77"
    token = _create_user(client, "password-rate-limit@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    for _ in range(5):
        response = client.put("/api/users/change-password", headers=headers, json={
            "old_password": "wrong-password",
            "new_password": "newpassword456",
        })
        assert response.status_code == 401

    limited = client.put("/api/users/change-password", headers=headers, json={
        "old_password": "wrong-password",
        "new_password": "newpassword456",
    })
    assert limited.status_code == 429



def test_profile_updates_are_rate_limited(client):
    client.environ_base["REMOTE_ADDR"] = "198.51.100.78"
    token = _create_user(client, "profile-rate-limit@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    for attempt in range(10):
        response = client.put("/api/users/profile", headers=headers, json={
            "bio": f"Profile update {attempt}",
        })
        assert response.status_code == 200

    limited = client.put("/api/users/profile", headers=headers, json={
        "bio": "This request should be rate limited",
    })
    assert limited.status_code == 429



def test_login_is_rate_limited(client):
    _create_user(client, "login-rate-limit@example.com")
    client.environ_base["REMOTE_ADDR"] = "198.51.100.79"

    for _ in range(5):
        response = client.post("/api/auth/login", json={
            "email": "login-rate-limit@example.com",
            "password": "incorrect-password",
        })
        assert response.status_code == 401

    limited = client.post("/api/auth/login", json={
        "email": "login-rate-limit@example.com",
        "password": "incorrect-password",
    })
    assert limited.status_code == 429


def test_signup_is_rate_limited(client):
    client.environ_base["REMOTE_ADDR"] = "198.51.100.80"

    for attempt in range(5):
        response = client.post("/api/auth/signup", json={
            "username": f"Rate Limit User {attempt}",
            "email": f"signup-limit-{attempt}@example.com",
            "password": "strongpassword123",
        })
        assert response.status_code == 201

    limited = client.post("/api/auth/signup", json={
        "username": "Blocked Signup",
        "email": "signup-limit-blocked@example.com",
        "password": "strongpassword123",
    })
    assert limited.status_code == 429



def test_appointment_conflict_includes_exactly_30_minute_boundary(client, app):
    from datetime import datetime, timedelta
    from app import db
    from app.models import User, PropertyAppointment
    from app.appointment_routes import _has_seller_conflict

    seller_token = _create_user(client, "appointment-seller@example.com")
    buyer_token = _create_user(client, "appointment-buyer@example.com")
    created = _create_property(client, seller_token)
    property_id = created.get_json()["property"]["id"]

    with app.app_context():
        seller = User.query.filter_by(email="appointment-seller@example.com").first()
        buyer = User.query.filter_by(email="appointment-buyer@example.com").first()
        accepted_time = datetime.utcnow() + timedelta(days=2)
        accepted = PropertyAppointment(
            scheduled_at=accepted_time,
            status="accepted",
            buyer_id=buyer.id,
            seller_id=seller.id,
            property_id=property_id,
        )
        db.session.add(accepted)
        db.session.commit()

        assert _has_seller_conflict(seller.id, accepted_time + timedelta(minutes=30))
        assert _has_seller_conflict(seller.id, accepted_time - timedelta(minutes=30))
        assert not _has_seller_conflict(seller.id, accepted_time + timedelta(minutes=30, seconds=1))



def test_admin_moderation_requires_admin_and_writes_audit_log(client, app):
    from app import db
    from app.models import User

    admin_token = _create_user(client, "moderation-admin@example.com")
    seller_token = _create_user(client, "moderation-seller@example.com")
    property_id = _create_property(client, seller_token).get_json()["property"]["id"]

    denied = client.get("/api/admin/reports", headers={
        "Authorization": f"Bearer {seller_token}",
    })
    assert denied.status_code == 403

    with app.app_context():
        admin = User.query.filter_by(email="moderation-admin@example.com").first()
        admin.role = "admin"
        db.session.commit()

    updated = client.patch(f"/api/admin/properties/{property_id}/moderation", headers={
        "Authorization": f"Bearer {admin_token}",
    }, json={"is_featured": True})
    assert updated.status_code == 200
    assert updated.get_json()["property"]["is_featured"] is True

    history = client.get("/api/admin/audit-logs", headers={
        "Authorization": f"Bearer {admin_token}",
    })
    assert history.status_code == 200
    assert history.get_json()["total"] == 1
    entry = history.get_json()["logs"][0]
    assert entry["action"] == "property_moderated"
    assert entry["before"] == {"is_featured": False}
    assert entry["after"] == {"is_featured": True}



def test_property_update_rejects_blank_required_fields(client):
    token = _create_user(client, "blank-update@example.com")
    property_id = _create_property(client, token).get_json()["property"]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    for field in ("title", "location", "city", "property_type"):
        response = client.put(
            f"/api/properties/update/{property_id}",
            headers=headers,
            json={field: "   "},
        )
        assert response.status_code == 400
        assert field in response.get_json()["errors"]


def test_property_numeric_fields_reject_fractional_boolean_and_infinite_values(client):
    token = _create_user(client, "numeric-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    base = {
        "title": "Numeric validation home",
        "description": "A property used to validate numeric values.",
        "price": 3200000,
        "location": "Aundh",
        "city": "Pune",
        "property_type": "apartment",
    }

    for invalid_field, invalid_value in (
        ("bedrooms", 1.5),
        ("bathrooms", True),
        ("floor", "2.7"),
        ("area_sqft", float("inf")),
        ("area_sqft", float("nan")),
    ):
        response = client.post(
            "/api/properties/add",
            headers=headers,
            json={**base, invalid_field: invalid_value},
        )
        assert response.status_code == 400
        assert invalid_field in response.get_json()["errors"]


def test_property_rejects_boolean_price_and_area(client):
    token = _create_user(client, "boolean-numeric@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    base = {
        "title": "Boolean numeric home",
        "description": "A property used to validate numeric booleans.",
        "location": "Aundh",
        "city": "Pune",
        "property_type": "apartment",
    }
    for field in ("price", "area_sqft"):
        response = client.post(
            "/api/properties/add",
            headers=headers,
            json={**base, "price": 3200000, field: True},
        )
        assert response.status_code == 400
        assert field in response.get_json()["errors"]


def test_property_update_normalizes_empty_optional_numeric_fields(client):
    token = _create_user(client, "clear-numeric@example.com")
    property_id = _create_property(client, token).get_json()["property"]["id"]
    headers = {"Authorization": f"Bearer {token}"}
    response = client.put(
        f"/api/properties/update/{property_id}",
        headers=headers,
        json={"bedrooms": "", "area_sqft": ""},
    )
    assert response.status_code == 200
    assert response.get_json()["property"]["bedrooms"] is None
    assert response.get_json()["property"]["area_sqft"] is None



def test_property_rera_number_must_be_bounded_text(client):
    token = _create_user(client, "rera-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    base = {
        "title": "RERA validation home",
        "description": "A property used to validate RERA metadata.",
        "price": 3200000,
        "location": "Aundh",
        "city": "Pune",
        "property_type": "apartment",
    }
    for invalid_value in (12345, "R" * 51):
        response = client.post(
            "/api/properties/add",
            headers=headers,
            json={**base, "rera_number": invalid_value},
        )
        assert response.status_code == 400
        assert "rera_number" in response.get_json()["errors"]


def test_appointment_rejects_boolean_fractional_and_nonpositive_property_ids(client):
    buyer_token = _create_user(client, "appointment-id-validation@example.com")
    headers = {"Authorization": f"Bearer {buyer_token}"}
    for invalid_id in (True, 1.5, 0, -1, "1.5"):
        response = client.post("/api/appointments/", headers=headers, json={
            "property_id": invalid_id,
            "scheduled_at": "2027-01-01T10:00:00+05:30",
        })
        assert response.status_code == 400



def test_property_numeric_values_are_normalized_before_persistence(client):
    token = _create_user(client, "numeric-normalization@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/api/properties/add", headers=headers, json={
        "title": "Numeric normalization home",
        "description": "A property used to validate numeric normalization.",
        "price": "3200000",
        "location": "Aundh",
        "city": "Pune",
        "property_type": "apartment",
        "bedrooms": "2.0",
        "area_sqft": "850",
    })
    assert created.status_code == 201
    prop = created.get_json()["property"]
    assert prop["bedrooms"] == 2
    assert prop["area_sqft"] == 850.0

    property_id = prop["id"]
    updated = client.put(
        f"/api/properties/update/{property_id}",
        headers=headers,
        json={"bedrooms": "3.0", "area_sqft": "900"},
    )
    assert updated.status_code == 200
    assert updated.get_json()["property"]["bedrooms"] == 3
    assert updated.get_json()["property"]["area_sqft"] == 900.0



def test_owner_can_view_and_restore_only_their_archived_listing(client, app):
    from app import db
    from app.models import ModerationAuditLog

    owner_token = _create_user(client, "restore-owner@example.com")
    other_token = _create_user(client, "restore-other@example.com")
    listing_id = _create_property(client, owner_token).get_json()["property"]["id"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    archived = client.delete(f"/api/properties/delete/{listing_id}", headers=owner_headers)
    assert archived.status_code == 200
    assert client.get("/api/properties/my-listings", headers=owner_headers).get_json() == []

    owner_archived = client.get("/api/properties/my-listings/archived", headers=owner_headers)
    assert owner_archived.status_code == 200
    assert [item["id"] for item in owner_archived.get_json()] == [listing_id]
    assert client.get("/api/properties/my-listings/archived", headers=other_headers).get_json() == []

    forbidden = client.post(f"/api/properties/restore/{listing_id}", headers=other_headers)
    assert forbidden.status_code == 403
    assert client.get(f"/api/properties/{listing_id}").status_code == 404

    restored = client.post(f"/api/properties/restore/{listing_id}", headers=owner_headers)
    assert restored.status_code == 200
    assert restored.get_json()["property"]["is_available"] is True
    assert client.get(f"/api/properties/{listing_id}").status_code == 200
    assert [item["id"] for item in client.get(
        "/api/properties/my-listings", headers=owner_headers
    ).get_json()] == [listing_id]
    assert client.get("/api/properties/my-listings/archived", headers=owner_headers).get_json() == []

    with app.app_context():
        log = ModerationAuditLog.query.filter_by(
            action="owner_listing_restored", entity_id=listing_id
        ).one()
        assert log.before_data == '{"is_available": false}'
        assert log.after_data == '{"is_available": true}'



def test_owner_cannot_restore_a_listing_archived_by_admin(client, app):
    from app import db
    from app.models import User

    owner_token = _create_user(client, "admin-hidden-owner@example.com")
    admin_token = _create_user(client, "admin-hidden-moderator@example.com")
    listing_id = _create_property(client, owner_token).get_json()["property"]["id"]
    with app.app_context():
        admin = User.query.filter_by(email="admin-hidden-moderator@example.com").first()
        admin.role = "admin"
        db.session.commit()

    hidden = client.patch(
        f"/api/admin/properties/{listing_id}/moderation",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_available": False},
    )
    assert hidden.status_code == 200

    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    archived = client.get("/api/properties/my-listings/archived", headers=owner_headers)
    assert archived.status_code == 200
    assert archived.get_json()[0]["can_restore"] is False

    restore = client.post(f"/api/properties/restore/{listing_id}", headers=owner_headers)
    assert restore.status_code == 409
    assert client.get(f"/api/properties/{listing_id}").status_code == 404



def test_uploaded_image_asset_can_only_be_attached_by_its_owner(client, app):
    from app import db
    from app.models import UploadedImageAsset, User

    owner_token = _create_user(client, "asset-owner-api@example.com")
    other_token = _create_user(client, "asset-other-api@example.com")
    with app.app_context():
        owner_id = User.query.filter_by(email="asset-owner-api@example.com").one().id
    image_url = "https://res.cloudinary.com/test-cloud/image/upload/owned.png"
    with app.app_context():
        asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/api-owned",
            secure_url=image_url,
            status="pending",
        )
        db.session.add(asset)
        db.session.commit()
        asset_id = asset.id

    response = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {other_token}",
    }, json={
        "title": "Other user's property",
        "description": "Should not attach someone else's image",
        "price": 2500000,
        "location": "Kothrud",
        "city": "Pune",
        "property_type": "apartment",
        "listing_type": "sell",
        "images": [image_url],
        "image_asset_ids": [asset_id],
    })
    assert response.status_code == 400
    assert "do not belong" in response.get_json()["message"]


def test_property_update_detaches_removed_uploaded_assets_for_delayed_cleanup(client, app):
    from datetime import datetime, timedelta
    from app import db
    from app.models import UploadedImageAsset, User

    token = _create_user(client, "asset-detach-api@example.com")
    with app.app_context():
        owner_id = User.query.filter_by(email="asset-detach-api@example.com").one().id
    image_url = "https://res.cloudinary.com/test-cloud/image/upload/detach.png"
    with app.app_context():
        asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/detach",
            secure_url=image_url,
            status="pending",
        )
        db.session.add(asset)
        db.session.commit()
        asset_id = asset.id

    created = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Image lifecycle property",
        "description": "Used to verify uploaded image association",
        "price": 3500000,
        "location": "Baner",
        "city": "Pune",
        "property_type": "apartment",
        "listing_type": "sell",
        "images": [image_url],
        "image_asset_ids": [asset_id],
    })
    assert created.status_code == 201
    property_id = created.get_json()["property"]["id"]
    assert created.get_json()["property"]["image_assets"][0]["id"] == asset_id

    updated = client.put(f"/api/properties/update/{property_id}", headers={
        "Authorization": f"Bearer {token}",
    }, json={"images": [], "image_asset_ids": []})
    assert updated.status_code == 200
    with app.app_context():
        detached = db.session.get(UploadedImageAsset, asset_id)
        assert detached.property_id is None
        assert detached.status == "pending"
        assert detached.cleanup_after is not None
        assert detached.cleanup_after >= datetime.utcnow() + timedelta(hours=23, minutes=59)

def test_legacy_property_image_update_detaches_removed_asset_without_asset_ids(client, app):
    from datetime import datetime, timedelta
    from app import db
    from app.models import UploadedImageAsset, User

    token = _create_user(client, "legacy-image-detach@example.com")
    with app.app_context():
        owner_id = User.query.filter_by(email="legacy-image-detach@example.com").one().id
        asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/legacy-detach",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/legacy-detach.png",
            status="pending",
        )
        db.session.add(asset)
        db.session.commit()
        asset_id = asset.id
        image_url = asset.secure_url

    created = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Legacy image lifecycle property",
        "description": "Created with the current asset-aware API",
        "price": 2500000,
        "location": "Kothrud",
        "city": "Pune",
        "property_type": "apartment",
        "images": [image_url],
        "image_asset_ids": [asset_id],
    })
    assert created.status_code == 201
    property_id = created.get_json()["property"]["id"]

    updated = client.put(
        f"/api/properties/update/{property_id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"images": []},
    )
    assert updated.status_code == 200
    with app.app_context():
        detached = db.session.get(UploadedImageAsset, asset_id)
        assert detached.property_id is None
        assert detached.status == "pending"
        assert detached.cleanup_after >= datetime.utcnow() + timedelta(hours=23, minutes=59)


def test_legacy_property_image_update_preserves_asset_url_without_asset_ids(client, app):
    from app import db
    from app.models import UploadedImageAsset, User

    token = _create_user(client, "legacy-image-retain@example.com")
    with app.app_context():
        owner_id = User.query.filter_by(email="legacy-image-retain@example.com").one().id
        asset = UploadedImageAsset(
            owner_id=owner_id,
            public_id="estatex/property-images/legacy-retain",
            secure_url="https://res.cloudinary.com/test-cloud/image/upload/legacy-retain.png",
            status="pending",
        )
        db.session.add(asset)
        db.session.commit()
        asset_id = asset.id
        image_url = asset.secure_url

    created = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Legacy image retention property",
        "description": "Created with the current asset-aware API",
        "price": 2500000,
        "location": "Kothrud",
        "city": "Pune",
        "property_type": "apartment",
        "images": [image_url],
        "image_asset_ids": [asset_id],
    })
    assert created.status_code == 201
    property_id = created.get_json()["property"]["id"]

    updated = client.put(
        f"/api/properties/update/{property_id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"images": [image_url]},
    )
    assert updated.status_code == 200
    with app.app_context():
        retained = db.session.get(UploadedImageAsset, asset_id)
        assert retained.property_id == property_id
        assert retained.status == "attached"
        assert retained.cleanup_after is None

def test_profile_fields_are_validated_before_database_update(client):
    token = _create_user(client, "profile-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    invalid_payloads = (
        {"username": None},
        {"username": "   "},
        {"username": "x" * 101},
        {"phone": 1234567890},
        {"phone": "x" * 21},
        {"bio": 123},
        {"bio": "x" * 2001},
    )
    for payload in invalid_payloads:
        response = client.put("/api/users/profile", headers=headers, json=payload)
        assert response.status_code == 400

    valid = client.put("/api/users/profile", headers=headers, json={
        "username": "  Updated User  ",
        "phone": None,
        "bio": "  Updated bio  ",
    })
    assert valid.status_code == 200
    user = valid.get_json()["user"]
    assert user["username"] == "Updated User"
    assert user["phone"] is None
    assert user["bio"] == "Updated bio"



def test_archiving_property_preserves_existing_inquiry_history(client, app):
    from app import db
    from app.models import Inquiry, Property

    seller_token = _create_user(client, "archive-history-seller@example.com")
    buyer_token = _create_user(client, "archive-history-buyer@example.com")
    created = _create_property(client, seller_token)
    property_id = created.get_json()["property"]["id"]

    inquiry = client.post("/api/inquiries/", headers={
        "Authorization": f"Bearer {buyer_token}",
    }, json={
        "property_id": property_id,
        "message": "Please share details about this property.",
    })
    assert inquiry.status_code == 201
    inquiry_id = inquiry.get_json()["inquiry"]["id"]

    archived = client.delete(
        f"/api/properties/delete/{property_id}",
        headers={"Authorization": f"Bearer {seller_token}"},
    )
    assert archived.status_code == 200
    assert archived.get_json()["archived"] is True

    with app.app_context():
        listing = db.session.get(Property, property_id)
        retained_inquiry = db.session.get(Inquiry, inquiry_id)
        assert listing is not None
        assert listing.is_available is False
        assert retained_inquiry is not None
        assert retained_inquiry.property_id == property_id
        assert retained_inquiry.buyer_id != retained_inquiry.seller_id

    # Archiving hides the listing publicly but must not erase the seller's
    # historical conversation.
    public_listing = client.get(f"/api/properties/{property_id}")
    assert public_listing.status_code == 404
    inbox = client.get("/api/inquiries/inbox", headers={
        "Authorization": f"Bearer {seller_token}",
    })
    assert inbox.status_code == 200
    assert any(item["id"] == inquiry_id for item in inbox.get_json())


def test_archived_listing_keeps_appointment_history_but_blocks_new_acceptance(client, app):
    from datetime import datetime, timedelta, timezone
    from app import db
    from app.models import PropertyAppointment

    seller_token = _create_user(client, "archive-appointment-seller@example.com")
    buyer_token = _create_user(client, "archive-appointment-buyer@example.com")
    listing_id = _create_property(client, seller_token).get_json()["property"]["id"]
    scheduled_at = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    requested = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {buyer_token}",
    }, json={"property_id": listing_id, "scheduled_at": scheduled_at})
    assert requested.status_code == 201
    appointment_id = requested.get_json()["appointment"]["id"]

    archived = client.delete(f"/api/properties/delete/{listing_id}", headers={
        "Authorization": f"Bearer {seller_token}",
    })
    assert archived.status_code == 200

    seller_headers = {"Authorization": f"Bearer {seller_token}"}
    buyer_headers = {"Authorization": f"Bearer {buyer_token}"}
    seller_inbox = client.get("/api/appointments/inbox", headers=seller_headers)
    assert seller_inbox.status_code == 200
    assert any(item["id"] == appointment_id for item in seller_inbox.get_json())

    cannot_accept = client.patch(f"/api/appointments/{appointment_id}", headers=seller_headers,
                                 json={"action": "accept"})
    assert cannot_accept.status_code == 409

    cancelled = client.patch(f"/api/appointments/{appointment_id}", headers=buyer_headers,
                             json={"action": "cancel"})
    assert cancelled.status_code == 200
    assert cancelled.get_json()["appointment"]["status"] == "cancelled"

    with app.app_context():
        retained = db.session.get(PropertyAppointment, appointment_id)
        assert retained is not None
        assert retained.property_id == listing_id
        assert retained.status == "cancelled"



def test_archiving_property_preserves_report_history_in_admin_queue(client, app):
    from app import db
    from app.models import PropertyReport, User

    seller_token = _create_user(client, "archive-report-seller@example.com")
    reporter_token = _create_user(client, "archive-report-user@example.com")
    admin_token = _create_user(client, "archive-report-admin@example.com")
    listing_id = _create_property(client, seller_token).get_json()["property"]["id"]

    report = client.post(f"/api/reports/properties/{listing_id}", headers={
        "Authorization": f"Bearer {reporter_token}",
    }, json={
        "reason": "incorrect_information",
        "details": "The listing details need to be checked.",
    })
    assert report.status_code == 201
    report_id = report.get_json()["report"]["id"]

    archived = client.delete(f"/api/properties/delete/{listing_id}", headers={
        "Authorization": f"Bearer {seller_token}",
    })
    assert archived.status_code == 200

    with app.app_context():
        admin = User.query.filter_by(email="archive-report-admin@example.com").one()
        admin.role = "admin"
        db.session.commit()
        retained = db.session.get(PropertyReport, report_id)
        assert retained is not None
        assert retained.property_id == listing_id
        assert retained.status == "open"

    queue = client.get("/api/admin/reports", headers={
        "Authorization": f"Bearer {admin_token}",
    })
    assert queue.status_code == 200
    matching = [item for item in queue.get_json()["reports"] if item["id"] == report_id]
    assert len(matching) == 1
    assert matching[0]["property"]["id"] == listing_id
    assert matching[0]["property"]["is_available"] is False
    assert matching[0]["status"] == "open"

    reviewed = client.patch(f"/api/admin/reports/{report_id}", headers={
        "Authorization": f"Bearer {admin_token}",
    }, json={"status": "reviewed"})
    assert reviewed.status_code == 200
    assert reviewed.get_json()["report"]["status"] == "reviewed"
    assert reviewed.get_json()["report"]["property"]["is_available"] is False

    audit = client.get("/api/admin/audit-logs", headers={
        "Authorization": f"Bearer {admin_token}",
    })
    assert audit.status_code == 200
    report_changes = [
        item for item in audit.get_json()["logs"]
        if item["action"] == "report_status_changed"
        and item["entity_id"] == report_id
    ]
    assert len(report_changes) == 1
    assert report_changes[0]["before"] == {"status": "open"}
    assert report_changes[0]["after"] == {"status": "reviewed"}
