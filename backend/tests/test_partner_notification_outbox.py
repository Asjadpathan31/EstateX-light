from datetime import datetime, timedelta

from app import db
from app.partner_notification_outbox import process_partner_notification_batch
from app.project_data_models import PartnerNotificationOutbox, ProjectPartnerSubmission


def _submission():
    return ProjectPartnerSubmission(
        contact_name="Aarav Builder", organisation="Example Developments",
        email="partner@example.com", project_name="Example Residency",
        locality="Wakad", confirms_authority=True, confirms_data_rights=True,
        status="pending",
    )


def test_outbox_worker_sends_due_event_and_updates_submission(app, monkeypatch):
    with app.app_context():
        submission = _submission()
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
        db.session.commit()
        event_id = event.id
    calls = []
    monkeypatch.setattr(
        "app.partner_notification_outbox.send_partner_submission_notification",
        lambda submission: (calls.append(submission.id) or "sent", None),
    )
    with app.app_context():
        result = process_partner_notification_batch(worker_id="test-worker")
        event = db.session.get(PartnerNotificationOutbox, event_id)
        submission = db.session.get(ProjectPartnerSubmission, event.submission_id)
        assert result == {"sent": 1, "retry": 0, "dead_letter": 0, "missing_submission": 0}
        assert event.status == "sent" and event.attempt_count == 1
        assert event.locked_at is None and event.locked_by is None
        assert submission.notification_status == "sent"
        assert calls == [submission.id]


def test_outbox_worker_schedules_retry_with_backoff(app, monkeypatch):
    with app.app_context():
        submission = _submission()
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
        db.session.commit()
        event_id = event.id
    monkeypatch.setattr(
        "app.partner_notification_outbox.send_partner_submission_notification",
        lambda submission: ("failed", "SMTP unavailable"),
    )
    fixed_now = datetime.utcnow()
    with app.app_context():
        result = process_partner_notification_batch(now=fixed_now, worker_id="retry-worker")
        event = db.session.get(PartnerNotificationOutbox, event_id)
        assert result["retry"] == 1
        assert event.status == "pending" and event.attempt_count == 1
        assert event.available_at >= fixed_now + timedelta(seconds=59)
        assert event.last_error == "SMTP unavailable"


def test_outbox_worker_dead_letters_missing_recipient(app, monkeypatch):
    with app.app_context():
        submission = _submission()
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
        db.session.commit()
        event_id = event.id
    monkeypatch.setattr(
        "app.partner_notification_outbox.send_partner_submission_notification",
        lambda submission: ("disabled", None),
    )
    with app.app_context():
        result = process_partner_notification_batch(worker_id="disabled-worker")
        event = db.session.get(PartnerNotificationOutbox, event_id)
        assert result["dead_letter"] == 1
        assert event.status == "dead_letter"
        assert event.last_error == "Notification recipient is not configured"


def test_outbox_worker_recovers_expired_lease(app, monkeypatch):
    with app.app_context():
        submission = _submission()
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(
            submission_id=submission.id, status="sending",
            locked_at=datetime.utcnow() - timedelta(minutes=16),
            locked_by="crashed-worker",
        )
        db.session.add(event)
        db.session.commit()
        event_id = event.id
    monkeypatch.setattr(
        "app.partner_notification_outbox.send_partner_submission_notification",
        lambda submission: ("sent", None),
    )
    with app.app_context():
        result = process_partner_notification_batch(worker_id="recovery-worker")
        event = db.session.get(PartnerNotificationOutbox, event_id)
        assert result["sent"] == 1
        assert event.status == "sent"
        assert event.attempt_count == 1


def test_outbox_claim_is_exclusive_without_select_for_update(app):
    from app.partner_notification_outbox import claim_partner_notification_events

    with app.app_context():
        submission = _submission()
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
        db.session.commit()
        event_id = event.id
        fixed_now = datetime.utcnow()

        first_claim = claim_partner_notification_events(
            limit=25, now=fixed_now, worker_id="worker-one"
        )
        second_claim = claim_partner_notification_events(
            limit=25, now=fixed_now, worker_id="worker-two"
        )

        event = db.session.get(PartnerNotificationOutbox, event_id)
        assert [claimed_id for claimed_id, _ in first_claim] == [event_id]
        assert second_claim == []
        submission = db.session.get(ProjectPartnerSubmission, event.submission_id)
        assert event.status == "sending"
        assert event.locked_by == "worker-one"
        assert event.lease_token
        assert event.attempt_count == 1
        assert submission.notification_status == "sending"
        assert submission.notification_attempted_at == fixed_now


def test_stale_worker_cannot_finalize_reclaimed_event(app, monkeypatch):
    from sqlalchemy import update

    with app.app_context():
        submission = _submission()
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
        db.session.commit()
        event_id = event.id
        submission_id = submission.id

    def simulate_lease_reclaim(submission):
        db.session.execute(
            update(PartnerNotificationOutbox)
            .where(PartnerNotificationOutbox.id == event_id)
            .values(locked_by="newer-worker", locked_at=datetime.utcnow())
        )
        db.session.commit()
        return "sent", None

    monkeypatch.setattr(
        "app.partner_notification_outbox.send_partner_submission_notification",
        simulate_lease_reclaim,
    )
    with app.app_context():
        result = process_partner_notification_batch(worker_id="stale-worker")
        event = db.session.get(PartnerNotificationOutbox, event_id)
        submission = db.session.get(ProjectPartnerSubmission, submission_id)
        assert result["sent"] == 0
        assert event.status == "sending"
        assert event.locked_by == "newer-worker"
        assert event.lease_token
        assert submission.notification_status == "sending"



def test_reused_worker_id_cannot_finalize_previous_lease(app, monkeypatch):
    from sqlalchemy import update

    with app.app_context():
        submission = _submission()
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
        db.session.commit()
        event_id = event.id

    def reclaim_with_same_worker_id(submission):
        old_token = db.session.get(PartnerNotificationOutbox, event_id).lease_token
        db.session.execute(
            update(PartnerNotificationOutbox)
            .where(PartnerNotificationOutbox.id == event_id)
            .values(
                locked_by="reused-worker",
                lease_token="new-lease-token",
                locked_at=datetime.utcnow(),
            )
        )
        db.session.commit()
        return "sent", None

    monkeypatch.setattr(
        "app.partner_notification_outbox.send_partner_submission_notification",
        reclaim_with_same_worker_id,
    )
    with app.app_context():
        result = process_partner_notification_batch(worker_id="reused-worker")
        event = db.session.get(PartnerNotificationOutbox, event_id)
        assert result["sent"] == 0
        assert event.status == "sending"
        assert event.locked_by == "reused-worker"
        assert event.lease_token == "new-lease-token"
