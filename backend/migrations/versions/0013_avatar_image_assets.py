"""Separate avatar assets from property image cleanup."""
from alembic import op
import sqlalchemy as sa

revision = "0013_avatar_image_assets"
down_revision = "0012_uploaded_image_assets"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("uploaded_image_assets") as batch_op:
        batch_op.add_column(sa.Column("purpose", sa.String(length=20), nullable=False, server_default="property"))
    op.create_index("ix_uploaded_image_assets_purpose", "uploaded_image_assets", ["purpose"])

    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("avatar_asset_id", sa.Integer(), nullable=True))
        batch_op.create_unique_constraint("uq_users_avatar_asset_id", ["avatar_asset_id"])
        batch_op.create_foreign_key(
            "fk_users_avatar_asset_id_uploaded_image_assets",
            "uploaded_image_assets",
            ["avatar_asset_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade():
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("fk_users_avatar_asset_id_uploaded_image_assets", type_="foreignkey")
        batch_op.drop_constraint("uq_users_avatar_asset_id", type_="unique")
        batch_op.drop_column("avatar_asset_id")
    op.drop_index("ix_uploaded_image_assets_purpose", table_name="uploaded_image_assets")
    with op.batch_alter_table("uploaded_image_assets") as batch_op:
        batch_op.drop_column("purpose")
