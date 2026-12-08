from datetime import datetime, timedelta

from sqlalchemy import or_

from . import db


def register_account_action_token_cleanup(app):
    """Register a CLI maintenance task; schedule it daily on the hosting platform."""

    @app.cli.command("cleanup-account-action-tokens")
    def cleanup_account_action_tokens():
        """Delete expired tokens and used tokens older than seven days."""
        from .models import AccountActionToken

        now = datetime.utcnow()
        used_token_retention = now - timedelta(days=7)
        deleted = AccountActionToken.query.filter(
            or_(
                AccountActionToken.expires_at < now,
                AccountActionToken.used_at < used_token_retention,
            )
        ).delete(synchronize_session=False)
        db.session.commit()
        print(f"Deleted {deleted} account-action token records.")
