"""Prevent duplicate property saves and reviews per user."""
from alembic import op
import sqlalchemy as sa

revision = "0002_unique_user_property"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def _has_duplicates(table):
    connection = op.get_bind()
    query = sa.text(
        f"SELECT 1 FROM {table} "
        "GROUP BY user_id, property_id HAVING COUNT(*) > 1 LIMIT 1"
    )
    return connection.execute(query).first() is not None


def upgrade():
    if _has_duplicates("saved_properties"):
        raise RuntimeError(
            "Duplicate saved_properties rows exist. Back up the database, "
            "deduplicate user_id/property_id pairs, then rerun flask db upgrade."
        )
    if _has_duplicates("reviews"):
        raise RuntimeError(
            "Duplicate reviews exist for a user/property pair. Back up the database, "
            "resolve duplicates, then rerun flask db upgrade."
        )

    with op.batch_alter_table("saved_properties") as batch_op:
        batch_op.create_unique_constraint(
            "uq_saved_property_user_property", ["user_id", "property_id"]
        )
    with op.batch_alter_table("reviews") as batch_op:
        batch_op.create_unique_constraint(
            "uq_review_user_property", ["user_id", "property_id"]
        )


def downgrade():
    with op.batch_alter_table("reviews") as batch_op:
        batch_op.drop_constraint("uq_review_user_property", type_="unique")
    with op.batch_alter_table("saved_properties") as batch_op:
        batch_op.drop_constraint("uq_saved_property_user_property", type_="unique")
