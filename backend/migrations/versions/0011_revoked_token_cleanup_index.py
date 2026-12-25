"""Index revoked-token timestamps for bounded cleanup scans."""
from alembic import op

revision = "0011_revoked_token_cleanup_index"
down_revision = "0010_account_action_tokens"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_revoked_tokens_revoked_at",
        "revoked_tokens",
        ["revoked_at"],
        unique=False,
    )


def downgrade():
    op.drop_index("ix_revoked_tokens_revoked_at", table_name="revoked_tokens")
