import smtplib
from email.message import EmailMessage
from flask import current_app


def send_account_action_email(recipient, subject, text_body):
    """Send an account-security email through configured SMTP credentials."""
    settings = current_app.config
    required = ("MAIL_SERVER", "MAIL_PORT", "MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_DEFAULT_SENDER")
    missing = [name for name in required if not settings.get(name)]
    if missing:
        raise RuntimeError("Email delivery is not configured: " + ", ".join(missing))

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["MAIL_DEFAULT_SENDER"]
    message["To"] = recipient
    message.set_content(text_body)

    host = settings["MAIL_SERVER"]
    port = int(settings["MAIL_PORT"])
    timeout = int(settings.get("MAIL_TIMEOUT", 10))
    with smtplib.SMTP(host, port, timeout=timeout) as smtp:
        smtp.ehlo()
        if settings.get("MAIL_USE_TLS", True):
            smtp.starttls()
            smtp.ehlo()
        smtp.login(settings["MAIL_USERNAME"], settings["MAIL_PASSWORD"])
        smtp.send_message(message)
