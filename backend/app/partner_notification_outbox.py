"""Durable, at-least-once worker for AIZAD partner submission email alerts."""
import os
import socket
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, update

from . import db
from .project_data_models import PartnerNotificationOutbox, ProjectPartnerSubmission
from .partner_notifications import send_partner_submission_notification

OUTBOX_LEASE = timedelta(minutes=15)
MAX_ATTEMPTS = 8
MAX_BACKOFF = timedelta(hours=6)


def _retry_delay(attempt_count):
    seconds = min(60 * (2 ** max(attempt_count - 1, 0)), int(MAX_BACKOFF.total_seconds()))
    return timedelta(seconds=seconds)


def _ready_condition(now):
    stale_before = now - OUTBOX_LEASE
    return or_(
        and_(PartnerNotificationOutbox.status == "pending",
             PartnerNotificationOutbox.available_at <= now),
        and_(PartnerNotificationOutbox.status == "sending",
             PartnerNotificationOutbox.locked_at.isnot(None),
             PartnerNotificationOutbox.locked_at < stale_before),
        and_(PartnerNotificationOutbox.status == "sending",
             PartnerNotificationOutbox.locked_at.is_(None)),
    )


def claim_partner_notification_events(limit=25, now=None, worker_id=None):
    """Atomically claim due events using conditional UPDATEs on every database.

    A preliminary ID query is intentionally not treated as a lock. The UPDATE's
    status/lease predicate is the actual claim: competing workers may select the
    same ID, but only one can transition it from due to sending. This also works
    on SQLite, where SELECT FOR UPDATE is not enforced.
    """
    if not isinstance(limit, int) or limit < 1 or limit > 100:
        raise ValueError("limit must be an integer between 1 and 100")
    now = now or datetime.utcnow()
    worker_id = (worker_id or f"{socket.gethostname()}:{os.getpid()}")[:120]
    ready = _ready_condition(now)
    candidates = db.session.query(
        PartnerNotificationOutbox.id,
        PartnerNotificationOutbox.submission_id,
    ).filter(ready).order_by(
        PartnerNotificationOutbox.available_at.asc(),
        PartnerNotificationOutbox.id.asc(),
    ).limit(limit).all()

    claimed_events = []
    for event_id, submission_id in candidates:
        lease_token = uuid.uuid4().hex
        result = db.session.execute(
            update(PartnerNotificationOutbox)
            .where(PartnerNotificationOutbox.id == event_id, ready)
            .values(
                status="sending",
                locked_at=now,
                locked_by=worker_id,
                lease_token=lease_token,
                attempt_count=PartnerNotificationOutbox.attempt_count + 1,
                last_error=None,
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:
            # Keep the admin-facing submission state aligned with the durable
            # outbox claim. Both updates commit together before SMTP is called.
            db.session.execute(
                update(ProjectPartnerSubmission)
                .where(ProjectPartnerSubmission.id == submission_id)
                .values(
                    notification_status="sending",
                    notification_attempted_at=now,
                    notification_error=None,
                )
                .execution_options(synchronize_session=False)
            )
            claimed_events.append((event_id, lease_token))
    db.session.commit()
    return claimed_events


def process_partner_notification_batch(limit=25, now=None, worker_id=None):
    """Claim and process a bounded batch using portable atomic database updates."""
    now = now or datetime.utcnow()
    worker_id = (worker_id or f"{socket.gethostname()}:{os.getpid()}")[:120]
    claimed_events = claim_partner_notification_events(
        limit=limit, now=now, worker_id=worker_id
    )

    results = {"sent": 0, "retry": 0, "dead_letter": 0, "missing_submission": 0}
    for event_id, lease_token in claimed_events:
        event = db.session.get(PartnerNotificationOutbox, event_id)
        if (event is None or event.status != "sending"
                or event.locked_by != worker_id or event.lease_token != lease_token):
            continue
        submission = db.session.get(ProjectPartnerSubmission, event.submission_id)
        if submission is None:
            event.status = "dead_letter"
            event.last_error = "Partner submission no longer exists"
            event.locked_at = None
            event.locked_by = None
            event.lease_token = None
            results["missing_submission"] += 1
            db.session.commit()
            continue
        try:
            delivery_status, error = send_partner_submission_notification(submission)
        except Exception:
            delivery_status, error = "failed", "Unexpected notification worker error"

        completed_at = datetime.utcnow()
        if delivery_status == "sent":
            event_status = "sent"
            event_error = None
            submission_status = "sent"
            submission_error = None
            result_key = "sent"
            available_at = None
        elif delivery_status == "disabled" or event.attempt_count >= MAX_ATTEMPTS:
            event_status = "dead_letter"
            event_error = (
                "Notification recipient is not configured"
                if delivery_status == "disabled"
                else (error or "Maximum attempts reached")[:300]
            )
            submission_status = "failed"
            submission_error = event_error
            result_key = "dead_letter"
            available_at = None
        else:
            event_status = "pending"
            event_error = (error or "Notification delivery failed")[:300]
            submission_status = "failed"
            submission_error = error[:300] if error else None
            result_key = "retry"
            available_at = completed_at + _retry_delay(event.attempt_count)

        # A slow/stalled worker may finish after its lease has been reclaimed.
        # Only the current lease owner may finalize the event or submission.
        finalized = db.session.execute(
            update(PartnerNotificationOutbox)
            .where(
                PartnerNotificationOutbox.id == event_id,
                PartnerNotificationOutbox.status == "sending",
                PartnerNotificationOutbox.locked_by == worker_id,
                PartnerNotificationOutbox.lease_token == lease_token,
            )
            .values(
                status=event_status,
                available_at=available_at if available_at is not None else PartnerNotificationOutbox.available_at,
                last_error=event_error,
                locked_at=None,
                locked_by=None,
                lease_token=None,
            )
            .execution_options(synchronize_session=False)
        )
        if finalized.rowcount != 1:
            db.session.rollback()
            continue

        db.session.execute(
            update(ProjectPartnerSubmission)
            .where(ProjectPartnerSubmission.id == submission.id)
            .values(
                notification_status=submission_status,
                notification_attempted_at=completed_at,
                notification_error=submission_error,
            )
            .execution_options(synchronize_session=False)
        )
        db.session.commit()
        results[result_key] += 1
    return results


def register_partner_notification_worker(app):
    """Register a bounded CLI worker command for a hosting cron/job runner."""
    @app.cli.command("process-partner-notification-outbox")
    def process_partner_notification_outbox():
        """Deliver up to 25 due partner notification events."""
        result = process_partner_notification_batch(limit=25)
        print(
            "Partner notification outbox: "
            f"{result['sent']} sent, {result['retry']} scheduled for retry, "
            f"{result['dead_letter']} dead-lettered, "
            f"{result['missing_submission']} missing submissions."
        )
