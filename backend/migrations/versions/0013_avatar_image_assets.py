"""Separate avatar assets from property image cleanup."""
from alembic import op
import sqlalchemy as sa

revision = "0013_avatar_image_assets"
down_revision = "0012_uploaded_image_assets"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("uploaded_image_assets", sa.Column("purpose", sa.String(length=20), nullable=False, server_default="property"))
    op.create_index("ix_uploaded_image_assets_purpose", "uploaded_image_assets", ["purpose"])
    op.add_column("users", sa.Column("avatar_asset_id", sa.Integer(), nullable=True))
    op.create_unique_constraint("uq_users_avatar_asset_id", "users", ["avatar_asset_id"])
    op.create_foreign_key("fk_users_avatar_asset_id_uploaded_image_assets", "users", "uploaded_image_assets", ["avatar_asset_id"], ["id"], ondelete="SET NULL")


def downgrade():
    op.drop_constraint("fk_users_avatar_asset_id_uploaded_image_assets", "users", type_="foreignkey")
    op.drop_constraint("uq_users_avatar_asset_id", "users", type_="unique")
    op.drop_column("users", "avatar_asset_id")
    op.drop_index("ix_uploaded_image_assets_purpose", table_name="uploaded_image_assets")
    op.drop_column("uploaded_image_assets", "purpose")
