from datetime import datetime, timedelta\n\nfrom app import db
from app.models import User
from app.project_data_models import DevelopmentProject, ProjectPartnerSubmission


def _signup(client, email):
    response = client.post("/api/auth/signup", json={
        "username": email.split("@", 1)[0],
        "email": email,
        "password": "strong-pass-123",
    })
    assert response.status_code == 201
    return response.get_json()


def _payload(**overrides):
    data = {
        "contact_name": "Aarav Builder",
        "organisation": "Example Developments",
        "email": "partner@example.com",
        "phone": "+91 9000000000",
        "project_name": "Example Residency",
        "locality": "Wakad",
        "rera_number": "P52100000001",
        "project_url": "https://example.com/project",
        "message": "Please contact us for the authorised project information.",
        "confirms_authority": True,
        "confirms_data_rights": True,
    }
    data.update(overrides)
    return data


def test_partner_submission_is_private_and_pending(client, app):
    response = client.post("/api/projects/partner-submissions", json=_payload())
    assert response.status_code == 201
    body = response.get_json()
    assert body["status"] == "pending"
    assert "email" not in body and "phone" not in body

    with app.app_context():
        submission = ProjectPartnerSubmission.query.one()
        assert submission.email == "partner@example.com"
        assert submission.status == "pending"
        assert DevelopmentProject.query.count() == 0


def test_partner_submission_requires_explicit_authority_and_data_rights(client):
    no_authority = client.post(
        "/api/projects/partner-submissions",
        json=_payload(confirms_authority=False),
    )
    no_rights = client.post(
        "/api/projects/partner-submissions",
        json=_payload(confirms_data_rights=False),
    )
    assert no_authority.status_code == 400
    assert no_rights.status_code == 400


def test_partner_submission_validates_fields_and_project_url(client):
    missing = client.post(
        "/api/projects/partner-submissions",
        json=_payload(project_name=" "),
    )
    invalid_url = client.post(
        "/api/projects/partner-submissions",
        json=_payload(project_url="javascript:alert(1)"),
    )
    credential_url = client.post(
        "/api/projects/partner-submissions",
        json=_payload(project_url="https://user:secret@example.com/project"),
    )
    oversized = client.post(
        "/api/projects/partner-submissions",
        json=_payload(message="x" * 2001),
    )
    assert missing.status_code == 400
    assert invalid_url.status_code == 400
    assert credential_url.status_code == 400
    assert oversized.status_code == 400


def test_only_admin_can_review_partner_submissions(client, app):
    user = _signup(client, "partner-review-admin@example.com")
    submitted = client.post(
        "/api/projects/partner-submissions",
        json=_payload(email="review-partner@example.com"),
    )
    submission_id = submitted.get_json()["submission_id"]
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    denied = client.get("/api/admin/partner-submissions", headers=headers)
    assert denied.status_code == 403

    with app.app_context():
        admin = User.query.filter_by(email="partner-review-admin@example.com").one()
        admin.role = "admin"
        admin_id = admin.id
        db.session.commit()

    listing = client.get("/api/admin/partner-submissions", headers=headers)
    assert listing.status_code == 200
    assert listing.get_json()["total"] == 1
    assert listing.get_json()["submissions"][0]["email"] == "review-partner@example.com"

    reviewed = client.patch(
        f"/api/admin/partner-submissions/{submission_id}",
        headers=headers,
        json={"status": "reviewed", "note": "Authority documents received; manual verification still required."},
    )
    assert reviewed.status_code == 200
    assert reviewed.get_json()["submission"]["status"] == "reviewed"

    with app.app_context():
        submission = db.session.get(ProjectPartnerSubmission, submission_id)
        assert submission.status == "reviewed"
        assert submission.reviewed_by == admin_id


def test_partner_submission_notification_failure_is_saved_and_admin_can_retry(client, app, monkeypatch):
    attempts = [("failed", "SMTP temporarily unavailable"), ("sent", None)]

    def fake_notify(submission):
        return attempts.pop(0)

    monkeypatch.setattr("app.partner_notifications.send_partner_submission_notification", fake_notify)
    submitted = client.post("/api/projects/partner-submissions", json=_payload())
    assert submitted.status_code == 201
    submission_id = submitted.get_json()["submission_id"]

    with app.app_context():
        submission = db.session.get(ProjectPartnerSubmission, submission_id)
        assert submission is not None
        assert submission.notification_status == "failed"
        assert submission.notification_error == "SMTP temporarily unavailable"

    user_data = _signup(client, "partner-notify-admin@example.com")
    with app.app_context():
        admin = User.query.filter_by(email="partner-notify-admin@example.com").one()
        admin.role = "admin"
        db.session.commit()

    response = client.post(
        f"/api/admin/partner-submissions/{submission_id}/notify",
        headers={"Authorization": "Bearer " + user_data["access_token"]},
    )
    assert response.status_code == 200
    with app.app_context():
        submission = db.session.get(ProjectPartnerSubmission, submission_id)
        assert submission.notification_status == "sent"
        assert submission.notification_error is None


def test_partner_notification_fails_closed_when_smtp_configuration_is_incomplete(app):
    from types import SimpleNamespace
    from app.partner_notifications import send_partner_submission_notification

    with app.app_context():
        app.config["AIZAD_PARTNER_NOTIFY_EMAIL"] = "admin@example.com"
        app.config["MAIL_SERVER"] = None
        app.config["MAIL_DEFAULT_SENDER"] = None
        submission = SimpleNamespace(
            id=123,
            organisation="Example Developments",
            project_name="Example Residency",
            locality="Wakad",
        )
        assert send_partner_submission_notification(submission) == (
            "failed",
            "SMTP configuration incomplete",
        )



def test_partner_notification_claim_blocks_concurrent_delivery_and_recovers_stale_claim(client, app, monkeypatch):
    from app.partner_notifications import deliver_partner_submission_notification

    submitted = client.post("/api/projects/partner-submissions", json=_payload())
    assert submitted.status_code == 201
    submission_id = submitted.get_json()["submission_id"]

    nested_results = []

    def fake_notify(submission):
        nested_results.append(deliver_partner_submission_notification(submission.id))
        return "sent", None

    monkeypatch.setattr("app.partner_notifications.send_partner_submission_notification", fake_notify)

    with app.app_context():
        submission = db.session.get(ProjectPartnerSubmission, submission_id)
        submission.notification_status = "failed"
        db.session.commit()

        status, error = deliver_partner_submission_notification(submission_id)
        assert (status, error) == ("sent", None)
        assert nested_results == [("in_progress", None)]

        submission = db.session.get(ProjectPartnerSubmission, submission_id)
        assert submission.notification_status == "sent"

        # A process crash can leave a sending lease behind; a stale lease is reclaimable.
        submission.notification_status = "sending"
        submission.notification_attempted_at = datetime.utcnow() - timedelta(minutes=16)
        db.session.commit()

        recovered = deliver_partner_submission_notification(submission_id)
        assert recovered == ("sent", None)
        assert nested_results == [("in_progress", None), ("in_progress", None)]
