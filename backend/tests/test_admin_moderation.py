def _create_user(client, email):
    response = client.post("/api/auth/signup", json={
        "username": f"Test {email.split('@', 1)[0]}",
        "email": email,
        "password": "strong-pass-123",
    })
    assert response.status_code == 201
    return response.get_json()


def _create_listing(client, token):
    response = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Family apartment",
        "description": "A comfortable apartment near public transport.",
        "price": 7500000,
        "location": "Kothrud",
        "city": "Pune",
        "property_type": "Apartment",
        "listing_type": "sell",
    })
    assert response.status_code == 201
    return response.get_json()["property"]["id"]


def test_user_can_report_listing_once(client):
    owner = _create_user(client, "owner@example.com")
    buyer = _create_user(client, "buyer@example.com")
    listing_id = _create_listing(client, owner["access_token"])
    headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    report = client.post(f"/api/reports/properties/{listing_id}", headers=headers, json={
        "reason": "incorrect_information",
        "details": "The advertised area does not match the description.",
    })
    assert report.status_code == 201
    assert report.get_json()["report"]["status"] == "open"

    duplicate = client.post(f"/api/reports/properties/{listing_id}", headers=headers, json={
        "reason": "spam",
    })
    assert duplicate.status_code == 409


def test_admin_can_review_reports_and_moderate_listing(client, app):
    owner = _create_user(client, "owner2@example.com")
    buyer = _create_user(client, "buyer2@example.com")
    admin = _create_user(client, "admin@example.com")
    listing_id = _create_listing(client, owner["access_token"])
    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    report = client.post(f"/api/reports/properties/{listing_id}", headers=buyer_headers, json={
        "reason": "fraud",
    })
    report_id = report.get_json()["report"]["id"]

    denied = client.get("/api/admin/reports", headers=buyer_headers)
    assert denied.status_code == 403

    from app import db
    from app.models import User, Property
    with app.app_context():
        user = User.query.filter_by(email="admin@example.com").first()
        user.role = "admin"
        db.session.commit()

    reports = client.get("/api/admin/reports", headers=admin_headers)
    assert reports.status_code == 200
    assert reports.get_json()["total"] == 1

    reviewed = client.patch(f"/api/admin/reports/{report_id}", headers=admin_headers, json={
        "status": "reviewed",
    })
    assert reviewed.status_code == 200
    assert reviewed.get_json()["report"]["status"] == "reviewed"

    moderated = client.patch(f"/api/admin/properties/{listing_id}/moderation",
        headers=admin_headers, json={"is_available": False, "is_verified": False})
    assert moderated.status_code == 200
    assert moderated.get_json()["property"]["is_available"] is False
    assert moderated.get_json()["property"]["is_verified"] is False


def test_listing_owner_cannot_report_own_property(client):
    owner = _create_user(client, "owner3@example.com")
    listing_id = _create_listing(client, owner["access_token"])
    response = client.post(f"/api/reports/properties/{listing_id}", headers={
        "Authorization": f"Bearer {owner['access_token']}",
    }, json={"reason": "spam"})
    assert response.status_code == 403

def test_admin_moderation_writes_audit_log(client, app):
    owner = _create_user(client, "audit-owner@example.com")
    admin = _create_user(client, "audit-admin@example.com")
    listing_id = _create_listing(client, owner["access_token"])

    from app import db
    from app.models import User
    with app.app_context():
        user = User.query.filter_by(email="audit-admin@example.com").first()
        user.role = "admin"
        db.session.commit()

    headers = {"Authorization": f"Bearer {admin['access_token']}"}
    response = client.patch(
        f"/api/admin/properties/{listing_id}/moderation",
        headers=headers,
        json={"is_verified": True},
    )
    assert response.status_code == 200

    logs = client.get("/api/admin/audit-logs", headers=headers)
    assert logs.status_code == 200
    payload = logs.get_json()
    assert payload["total"] == 1
    assert payload["logs"][0]["action"] == "property_moderated"
    assert payload["logs"][0]["before"]["is_verified"] is False
    assert payload["logs"][0]["after"]["is_verified"] is True


def test_report_endpoint_rejects_malformed_and_invalid_report_payloads(client):
    owner = _create_user(client, "report-validation-owner@example.com")
    buyer = _create_user(client, "report-validation-buyer@example.com")
    listing_id = _create_listing(client, owner["access_token"])
    headers = {"Authorization": f"Bearer {buyer['access_token']}"}

    malformed = client.post(f"/api/reports/properties/{listing_id}", headers=headers,
                             json=["not", "an", "object"])
    invalid_reason = client.post(f"/api/reports/properties/{listing_id}", headers=headers,
                                 json={"reason": "made_up_reason"})
    non_text_details = client.post(f"/api/reports/properties/{listing_id}", headers=headers,
                                   json={"reason": "other", "details": 123})
    oversized_details = client.post(f"/api/reports/properties/{listing_id}", headers=headers,
                                    json={"reason": "other", "details": "x" * 1001})

    assert malformed.status_code == 400
    assert invalid_reason.status_code == 400
    assert non_text_details.status_code == 400
    assert oversized_details.status_code == 400


def test_admin_report_and_moderation_endpoints_reject_invalid_values(client, app):
    owner = _create_user(client, "invalid-moderation-owner@example.com")
    buyer = _create_user(client, "invalid-moderation-buyer@example.com")
    admin = _create_user(client, "invalid-moderation-admin@example.com")
    listing_id = _create_listing(client, owner["access_token"])
    report = client.post(f"/api/reports/properties/{listing_id}", headers={
        "Authorization": f"Bearer {buyer['access_token']}",
    }, json={"reason": "spam"})
    assert report.status_code == 201
    report_id = report.get_json()["report"]["id"]

    from app import db
    from app.models import User
    with app.app_context():
        user = User.query.filter_by(email="invalid-moderation-admin@example.com").first()
        user.role = "admin"
        db.session.commit()

    headers = {"Authorization": f"Bearer {admin['access_token']}"}
    invalid_report_status = client.patch(f"/api/admin/reports/{report_id}", headers=headers,
                                         json={"status": "open"})
    invalid_moderation_value = client.patch(
        f"/api/admin/properties/{listing_id}/moderation",
        headers=headers,
        json={"is_featured": "true"},
    )
    unknown_moderation_field = client.patch(
        f"/api/admin/properties/{listing_id}/moderation",
        headers=headers,
        json={"is_deleted": True},
    )
    assert invalid_report_status.status_code == 400
    assert invalid_moderation_value.status_code == 400
    assert unknown_moderation_field.status_code == 400


def test_deleting_listing_archives_it_and_preserves_inquiry_and_report_history(client, app):
    owner = _create_user(client, "archive-owner@example.com")
    buyer = _create_user(client, "archive-buyer@example.com")
    admin = _create_user(client, "archive-admin@example.com")
    listing_id = _create_listing(client, owner["access_token"])

    buyer_headers = {"Authorization": f"Bearer {buyer['access_token']}"}
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}

    inquiry = client.post("/api/inquiries/", headers=buyer_headers, json={
        "property_id": listing_id,
        "message": "I am interested in this property. Please contact me.",
    })
    assert inquiry.status_code == 201

    report = client.post(f"/api/reports/properties/{listing_id}", headers=buyer_headers, json={
        "reason": "incorrect_information",
        "details": "Please verify the listing details.",
    })
    assert report.status_code == 201

    saved = client.post(f"/api/properties/save/{listing_id}", headers=buyer_headers)
    assert saved.status_code == 200
    removed = client.delete(f"/api/properties/delete/{listing_id}", headers=owner_headers)
    assert removed.status_code == 200
    assert removed.get_json()["archived"] is True

    archived_review = client.post(f"/api/reviews/{listing_id}", headers=buyer_headers, json={
        "rating": 5,
        "comment": "This review should not be accepted for an archived listing.",
    })
    assert archived_review.status_code == 404
    assert client.get(f"/api/reviews/{listing_id}").status_code == 404

    assert client.get(f"/api/properties/{listing_id}").status_code == 404
    public_stats = client.get("/api/properties/stats").get_json()
    assert public_stats["total"] == 0
    assert public_stats["cities"] == 0
    assert client.get("/api/properties/my-listings", headers=owner_headers).get_json() == []
    assert client.get("/api/properties/saved", headers=buyer_headers).get_json() == []

    inbox = client.get("/api/inquiries/inbox", headers=owner_headers)
    assert inbox.status_code == 200
    assert len(inbox.get_json()) == 1
    assert inbox.get_json()[0]["property"]["id"] == listing_id

    from app import db
    from app.models import User
    with app.app_context():
        user = User.query.filter_by(email="archive-admin@example.com").first()
        user.role = "admin"
        db.session.commit()

    reports = client.get("/api/admin/reports", headers={
        "Authorization": f"Bearer {admin['access_token']}",
    })
    assert reports.status_code == 200
    assert reports.get_json()["total"] == 1
    assert reports.get_json()["reports"][0]["property"]["id"] == listing_id
    assert reports.get_json()["reports"][0]["property"]["is_available"] is False


def test_only_listing_owner_can_archive_a_property(client):
    owner = _create_user(client, "archive-auth-owner@example.com")
    outsider = _create_user(client, "archive-auth-outsider@example.com")
    listing_id = _create_listing(client, owner["access_token"])

    forbidden = client.delete(f"/api/properties/delete/{listing_id}", headers={
        "Authorization": f"Bearer {outsider['access_token']}",
    })
    assert forbidden.status_code == 403
    assert client.get(f"/api/properties/{listing_id}").status_code == 200

    archived = client.delete(f"/api/properties/delete/{listing_id}", headers={
        "Authorization": f"Bearer {owner['access_token']}",
    })
    assert archived.status_code == 200
    assert archived.get_json()["archived"] is True
    assert client.get(f"/api/properties/{listing_id}").status_code == 404


def test_owner_can_restore_self_archived_listing_but_not_admin_hidden_listing(client, app):
    owner = _create_user(client, "restore-policy-owner@example.com")
    admin = _create_user(client, "restore-policy-admin@example.com")
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    from app import db
    from app.models import User
    with app.app_context():
        user = User.query.filter_by(email="restore-policy-admin@example.com").first()
        user.role = "admin"
        db.session.commit()

    owner_archived_id = _create_listing(client, owner["access_token"])
    admin_hidden_id = _create_listing(client, owner["access_token"])

    # An owner-initiated archive remains reversible by that owner.
    archived = client.delete(
        f"/api/properties/delete/{owner_archived_id}", headers=owner_headers
    )
    assert archived.status_code == 200
    archived_listings = client.get(
        "/api/properties/my-listings/archived", headers=owner_headers
    )
    owner_entry = next(
        item for item in archived_listings.get_json()
        if item["id"] == owner_archived_id
    )
    assert owner_entry["can_restore"] is True

    restored = client.post(
        f"/api/properties/restore/{owner_archived_id}", headers=owner_headers
    )
    assert restored.status_code == 200
    assert restored.get_json()["property"]["is_available"] is True

    # An administrator's moderation decision cannot be overridden by the owner.
    hidden = client.patch(
        f"/api/admin/properties/{admin_hidden_id}/moderation",
        headers=admin_headers,
        json={"is_available": False},
    )
    assert hidden.status_code == 200

    archived_listings = client.get(
        "/api/properties/my-listings/archived", headers=owner_headers
    )
    admin_entry = next(
        item for item in archived_listings.get_json()
        if item["id"] == admin_hidden_id
    )
    assert admin_entry["can_restore"] is False

    blocked = client.post(
        f"/api/properties/restore/{admin_hidden_id}", headers=owner_headers
    )
    assert blocked.status_code == 409
    assert client.get(
        f"/api/properties/{admin_hidden_id}"
    ).status_code == 404


def test_only_listing_owner_can_restore_and_active_listing_cannot_be_restored(client):
    owner = _create_user(client, "restore-auth-owner@example.com")
    outsider = _create_user(client, "restore-auth-outsider@example.com")
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    outsider_headers = {"Authorization": f"Bearer {outsider['access_token']}"}
    listing_id = _create_listing(client, owner["access_token"])

    # An active listing cannot be restored a second time.
    already_active = client.post(
        f"/api/properties/restore/{listing_id}", headers=owner_headers
    )
    assert already_active.status_code == 409

    archived = client.delete(
        f"/api/properties/delete/{listing_id}", headers=owner_headers
    )
    assert archived.status_code == 200

    # Knowing an archived listing's ID does not grant restoration rights.
    forbidden = client.post(
        f"/api/properties/restore/{listing_id}", headers=outsider_headers
    )
    assert forbidden.status_code == 403
    assert client.get(f"/api/properties/{listing_id}").status_code == 404

    restored = client.post(
        f"/api/properties/restore/{listing_id}", headers=owner_headers
    )
    assert restored.status_code == 200
    assert restored.get_json()["property"]["is_available"] is True
