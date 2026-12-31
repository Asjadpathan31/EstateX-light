"""Run an isolated populated-database upgrade rehearsal from revision 0009 to head.

This script is intentionally restricted to disposable databases. It seeds users
before the historical verification migration, then seeds representative related
legacy rows at revision 0013 and verifies the full upgrade to head.
"""
import os
import sys
from datetime import datetime
from sqlalchemy import inspect, text

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app, db
from flask_migrate import upgrade

START_REVISION = "0009_auth_token_version"
LEGACY_FIXTURE_REVISION = "0013_avatar_image_assets"
EXPECTED_HEAD = "0020_partner_notification_outbox"
STAMP = datetime(2026, 1, 2, 3, 4, 5)


def require_disposable_database(database_url):
    if os.getenv("AIZAD_MIGRATION_REHEARSAL") != "1":
        raise RuntimeError("Set AIZAD_MIGRATION_REHEARSAL=1 to confirm this is a disposable rehearsal.")
    if database_url.startswith("sqlite:"):
        if "rehearsal" not in database_url.lower():
            raise RuntimeError("SQLite rehearsal URL must contain 'rehearsal' in its filename.")
    elif database_url.startswith(("postgresql:", "postgres:")):
        if "estatex_migration_rehearsal" not in database_url.lower():
            raise RuntimeError("PostgreSQL rehearsal URL must target estatex_migration_rehearsal.")
    else:
        raise RuntimeError("Only disposable SQLite or PostgreSQL rehearsal databases are supported.")


def seed_legacy_users():
    with db.engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO users
                (id, username, email, password, role, created_at, is_verified,
                 appointment_lock_version, auth_token_version)
            VALUES
                (101, 'legacy-seller', 'legacy-seller@example.test', 'not-a-real-password',
                 'seller', :stamp, FALSE, 0, 0),
                (102, 'legacy-buyer', 'legacy-buyer@example.test', 'not-a-real-password',
                 'user', :stamp, FALSE, 0, 0)
        """), {"stamp": STAMP.isoformat(sep=" ")})


def seed_legacy_relationships():
    with db.engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO properties
                (id, title, description, price, location, city, state, property_type,
                 listing_type, is_available, is_verified, views, created_at, updated_at, user_id)
            VALUES
                (201, 'Legacy Pune Flat', 'Historical fixture listing', 7500000,
                 'Baner', 'Pune', 'Maharashtra', 'apartment', 'sell',
                 TRUE, FALSE, 17, :stamp, :stamp, 101)
        """), {"stamp": STAMP})
        connection.execute(text("""
            INSERT INTO saved_properties (id, user_id, property_id, created_at)
            VALUES (301, 102, 201, :stamp)
        """), {"stamp": STAMP})
        connection.execute(text("""
            INSERT INTO reviews (id, rating, comment, created_at, user_id, property_id)
            VALUES (401, 5, 'Legacy review retained', :stamp, 102, 201)
        """), {"stamp": STAMP})
        connection.execute(text("""
            INSERT INTO inquiries
                (id, message, status, created_at, updated_at, buyer_id, seller_id, property_id)
            VALUES (501, 'Legacy inquiry retained', 'new', :stamp, :stamp, 102, 101, 201)
        """), {"stamp": STAMP})
        connection.execute(text("""
            INSERT INTO revoked_tokens (id, jti, token_type, user_id, revoked_at)
            VALUES (601, '00000000-0000-4000-8000-000000000601', 'refresh', 102, :stamp)
        """), {"stamp": STAMP})
        connection.execute(text("""
            INSERT INTO uploaded_image_assets
                (id, owner_id, property_id, public_id, secure_url, status, purpose, created_at)
            VALUES (701, 101, 201, 'rehearsal/legacy-property',
                    'https://example.test/legacy-property.jpg', 'attached', 'property', :stamp)
        """), {"stamp": STAMP})
        connection.execute(text("UPDATE users SET avatar_asset_id = 701 WHERE id = 101"))


def verify_upgrade():
    with db.engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert version == EXPECTED_HEAD, f"Unexpected Alembic head: {version}"

        seller = connection.execute(
            text("SELECT email, is_verified, avatar_asset_id FROM users WHERE id = 101")
        ).one()
        assert seller.email == "legacy-seller@example.test"
        # Revision 0010 must backfill pre-existing unverified accounts.
        assert bool(seller.is_verified) is True
        assert seller.avatar_asset_id == 701

        buyer = connection.execute(
            text("SELECT email, is_verified FROM users WHERE id = 102")
        ).one()
        assert buyer.email == "legacy-buyer@example.test"
        assert bool(buyer.is_verified) is True

        assert connection.execute(
            text("SELECT user_id FROM properties WHERE id = 201")
        ).scalar_one() == 101
        assert connection.execute(
            text("SELECT user_id, property_id FROM saved_properties WHERE id = 301")
        ).one() == (102, 201)
        assert connection.execute(
            text("SELECT rating, user_id, property_id FROM reviews WHERE id = 401")
        ).one() == (5, 102, 201)
        assert connection.execute(
            text("SELECT buyer_id, seller_id, property_id FROM inquiries WHERE id = 501")
        ).one() == (102, 101, 201)
        assert connection.execute(
            text("SELECT user_id FROM revoked_tokens WHERE id = 601")
        ).scalar_one() == 102
        asset = connection.execute(
            text("SELECT owner_id, property_id, purpose FROM uploaded_image_assets WHERE id = 701")
        ).one()
        assert asset == (101, 201, "property")

    tables = set(inspect(db.engine).get_table_names())
    expected_tables = {
        "project_data_sources",
        "development_projects",
        "project_offers",
        "project_ingestion_runs",
        "project_partner_submissions",
        "partner_notification_outbox",
    }
    missing = expected_tables - tables
    assert not missing, f"Missing AIZAD tables after upgrade: {sorted(missing)}"


def main():
    database_url = os.getenv("DATABASE_URL", "")
    require_disposable_database(database_url)
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "migration-rehearsal-secret",
        "JWT_SECRET_KEY": "migration-rehearsal-jwt-secret",
        "SQLALCHEMY_DATABASE_URI": database_url,
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
    })
    with app.app_context():
        upgrade(revision=START_REVISION)
        seed_legacy_users()
        upgrade(revision=LEGACY_FIXTURE_REVISION)
        seed_legacy_relationships()
        upgrade(revision="head")
        verify_upgrade()
    print("PASS: populated legacy database upgraded from 0009 to 0020; legacy rows and relationships survived.")


if __name__ == "__main__":
    main()
