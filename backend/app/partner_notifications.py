"""Best-effort SMTP delivery for private partner submission alerts."""
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from flask import current_app


def send_partner_submission_notification(submission):
    recipient = current_app.config.get("AIZAD_PARTNER_NOTIFY_EMAIL")
    if not recipient:
        return "disabled", None

    message = EmailMessage()
    message["Subject"] = f"New AIZAD partner submission #{submission.id}"
    message["From"] = current_app.config["MAIL_DEFAULT_SENDER"]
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

    try:
        with smtplib.SMTP(
            current_app.config["MAIL_SERVER"],
            current_app.config["MAIL_PORT"],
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
    except (OSError, smtplib.SMTPException) as exc:
        # Persist only a short operational error, never credentials or message content.
        return "failed", str(exc)[:300]
