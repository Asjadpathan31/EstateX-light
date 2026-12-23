from datetime import datetime

from app import db
from app.project_data_models import DevelopmentProject, ProjectDataSource, ProjectOffer


def _add_source(code, *, enabled=True, terms_reviewed=True, approval_status="approved"):
    source = ProjectDataSource(
        code=code,
        name=code,
        source_type="partner",
        base_url="https://example.test",
        enabled=enabled,
        terms_reviewed=terms_reviewed,
        approval_status=approval_status,
    )
    db.session.add(source)
    db.session.flush()
    return source


def _add_project(source, external_id, name):
    project = DevelopmentProject(
        source_id=source.id,
        external_id=external_id,
        name=name,
        locality="Wakad",
        city="Pune",
        region="Pune Metro",
        source_url=f"https://example.test/{external_id}",
        source_checked_at=datetime.utcnow(),
    )
    db.session.add(project)
    db.session.flush()
    db.session.add(ProjectOffer(
        project_id=project.id,
        source_id=source.id,
        offer_type="sale",
        configuration="2 BHK",
        availability_status="unknown",
        source_url=f"https://example.test/{external_id}",
    ))


def test_public_directory_hides_projects_when_source_is_not_approved(client, app):
    with app.app_context():
        approved = _add_source("approved-public-source")
        rejected = _add_source("rejected-public-source", approval_status="rejected")
        disabled = _add_source("disabled-public-source", enabled=False)
        unreviewed = _add_source("unreviewed-public-source", terms_reviewed=False)
        _add_project(approved, "PUBLIC-001", "Approved Residency")
        _add_project(rejected, "PRIVATE-001", "Rejected Residency")
        _add_project(disabled, "PRIVATE-002", "Disabled Residency")
        _add_project(unreviewed, "PRIVATE-003", "Unreviewed Residency")
        db.session.commit()

    response = client.get("/api/projects/")
    assert response.status_code == 200
    names = {item["name"] for item in response.get_json()["projects"]}
    assert names == {"Approved Residency"}

    stats = client.get("/api/projects/stats").get_json()
    assert stats["projects"] == 1
    assert stats["sale_offers"] == 1
