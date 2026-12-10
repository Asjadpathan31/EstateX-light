from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy import or_

from . import db


def register_account_action_token_cleanup(app):
    """Register a CLI maintenance task; schedule it daily on the hosting platform."""

    @app.cli.command("cleanup-account-action-tokens")
    def cleanup_account_action_tokens():
        """Delete expired action tokens and safely expired JWT revocation records."""
        from .models import AccountActionToken, RevokedToken

        now = datetime.utcnow()
        used_token_retention = now - timedelta(days=7)
        deleted_actions = AccountActionToken.query.filter(
            or_(
                AccountActionToken.expires_at < now,
                AccountActionToken.used_at < used_token_retention,
            )
        ).delete(synchronize_session=False)

        # A revoked JWT no longer needs a blocklist row after its maximum
        # configured lifetime has elapsed. Keep an extra day as a safety margin.
        refresh_lifetime = current_app.config["JWT_REFRESH_TOKEN_EXPIRES"]
        if not isinstance(refresh_lifetime, timedelta):
            raise RuntimeError("JWT_REFRESH_TOKEN_EXPIRES must be a timedelta for safe revocation cleanup.")
        revoked_token_retention = now - refresh_lifetime - timedelta(days=1)
        deleted_revoked = RevokedToken.query.filter(
            RevokedToken.revoked_at < revoked_token_retention
        ).delete(synchronize_session=False)

        db.session.commit()
        print(
            f"Deleted {deleted_actions} account-action token records and "
            f"{deleted_revoked} revoked-token records."
        )
