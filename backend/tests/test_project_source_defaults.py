from datetime import datetime

from sqlalchemy import text

from app import db
from app.project_data_models import ProjectDataSource


def test_new_project_source_is_disabled_by_orm_default(app):
    with app.app_context():
        source = ProjectDataSource(
            code="default-disabled-orm",
            name="Default Disabled ORM",
            source_type="partner",
            base_url="https://example.test",
        )
        db.session.add(source)
        db.session.flush()

        assert source.enabled is False
        assert source.terms_reviewed is False
        assert source.approval_status == "pending"


def test_database_default_keeps_new_project_source_disabled(app):
    with app.app_context():
        now = datetime.utcnow()
        db.session.execute(
            text("""
                INSERT INTO project_data_sources
                    (code, name, source_type, base_url, created_at, updated_at)
                VALUES
                    (:code, :name, :source_type, :base_url, :created_at, :updated_at)
            """),
            {
                "code": "default-disabled-database",
                "name": "Default Disabled Database",
                "source_type": "partner",
                "base_url": "https://example.test",
                "created_at": now,
                "updated_at": now,
            },
        )
        enabled = db.session.execute(
            text("""
                SELECT enabled FROM project_data_sources
                WHERE code = :code
            """),
            {"code": "default-disabled-database"},
        ).scalar_one()

        # SQLite may return a textual server-default literal while PostgreSQL
        # returns a native boolean; both represent the disabled state.
        assert enabled in (False, 0, "false")
