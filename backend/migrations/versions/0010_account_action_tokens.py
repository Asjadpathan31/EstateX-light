"""Add expiring, single-use account action tokens."""
from alembic import op
import sqlalchemy as sa

revision = "0010_account_action_tokens"
down_revision = "0009_auth_token_version"
branch_labels = None
depends_on = None


def upgrade():
    # Preserve access for accounts created before email verification was enforced.
    op.execute("UPDATE users SET is_verified = TRUE WHERE is_verified IS NULL OR is_verified = FALSE")
    op.create_table(
        "account_action_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_account_action_token_hash"),
    )
    op.create_index("ix_account_action_tokens_user_purpose", "account_action_tokens", ["user_id", "purpose"])
    op.create_index("ix_account_action_tokens_expires_at", "account_action_tokens", ["expires_at"])


def downgrade():
    op.drop_index("ix_account_action_tokens_expires_at", table_name="account_action_tokens")
    op.drop_index("ix_account_action_tokens_user_purpose", table_name="account_action_tokens")
    op.drop_table("account_action_tokens")
