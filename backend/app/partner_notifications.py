"""Best-effort SMTP delivery for private partner submission alerts."""
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage

from flask import current_app
from sqlalchemy import and_, or_

from . import db
from .project_data_models import ProjectPartnerSubmission

# SMTP has a short timeout. The lease allows process scheduling and DB commit
# overhead while permitting recovery if a process dies during delivery.
NOTIFICATION_CLAIM_LEASE = timedelta(minutes=15)


def send_partner_submission_notification(submission):
    recipient = current_app.config.get("AIZAD_PARTNER_NOTIFY_EMAIL")
    if not recipient:
        return "disabled", None

    mail_server = current_app.config.get("MAIL_SERVER")
    mail_port = current_app.config.get("MAIL_PORT")
    sender = current_app.config.get("MAIL_DEFAULT_SENDER")
    if not mail_server or not mail_port or not sender:
        return "failed", "SMTP configuration incomplete"

    try:
        message = EmailMessage()
        message["Subject"] = f"New AIZAD partner submission #{submission.id}"
        message["From"] = sender
        message["To"] = recipient
        message.set_content(
            "A new partner project submission is waiting for review.\n\n"
            f"Submission ID: {submission.id}\n"
            f"Organisation: {submission.organisation}\n"
            f"Project: {submission.project_name}\n"
            f"Locality: {submission.locality}\n\n"
            "Open the AIZAD admin Partner Submissions queue to review it. "
            "The email intentionally excludes personal contact details and submitted documents."
        )

        with smtplib.SMTP(
            mail_server,
            mail_port,
            timeout=current_app.config.get("MAIL_TIMEOUT", 10),
        ) as smtp:
            smtp.ehlo()
            if current_app.config.get("MAIL_USE_TLS", True):
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            username = current_app.config.get("MAIL_USERNAME")
            password = current_app.config.get("MAIL_PASSWORD")
            if username and password:
                smtp.login(username, password)
            smtp.send_message(message)
        return "sent", None
    except (OSError, smtplib.SMTPException, TypeError, ValueError) as exc:
        # Persist only a short operational error, never credentials or message content.
        return "failed", str(exc)[:300]


def deliver_partner_submission_notification(submission_id):
    """Atomically claim and deliver one alert; stale claims can be recovered."""
    now = datetime.utcnow()
    stale_before = now - NOTIFICATION_CLAIM_LEASE
    claimable = or_(
        ProjectPartnerSubmission.notification_status != "sending",
        ProjectPartnerSubmission.notification_attempted_at.is_(None),
        ProjectPartnerSubmission.notification_attempted_at < stale_before,
    )
    claimed = (
        ProjectPartnerSubmission.query
        .filter_by(id=submission_id)
        .filter(claimable)
        .filter(ProjectPartnerSubmission.notification_status != "sent")
        .update(
            {
                ProjectPartnerSubmission.notification_status: "sending",
                ProjectPartnerSubmission.notification_attempted_at: now,
                ProjectPartnerSubmission.notification_error: None,
            },
            synchronize_session=False,
        )
    )
    db.session.commit()

    if claimed != 1:
        current = db.session.get(ProjectPartnerSubmission, submission_id)
        if current and current.notification_status == "sent":
            return "already_sent", None
        return "in_progress", None

    submission = db.session.get(ProjectPartnerSubmission, submission_id)
    status, error = send_partner_submission_notification(submission)
    submission.notification_status = status
    submission.notification_attempted_at = datetime.utcnow()
    submission.notification_error = error
    db.session.commit()
    return status, error
