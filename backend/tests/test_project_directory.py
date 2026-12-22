from datetime import datetime

from app import db
from app.project_data_ingestion import ingest_projects_csv
from app.project_data_models import DevelopmentProject, ProjectDataSource, ProjectOffer


def _source():
    source = ProjectDataSource(
        code="test-source", name="Test source", source_type="partner",
        base_url="https://example.test/projects",
    )
    db.session.add(source)
    db.session.commit()
    return source


def test_project_directory_api_filters_and_stats(client, app):
    with app.app_context():
        source = _source()
        project = DevelopmentProject(
            source_id=source.id, external_id="PUNE-001", name="Test Heights",
            developer_name="Test Developer", rera_number="P52100000001",
            rera_status="registered", project_status="under_construction",
            locality="Wakad", city="Pune", region="Pune Metro",
            source_url="https://example.test/projects/1",
            source_checked_at=datetime.utcnow(),
        )
        db.session.add(project)
        db.session.flush()
        db.session.add(ProjectOffer(
            project_id=project.id, source_id=source.id, offer_type="sale",
            configuration="2 BHK", availability_status="unknown",
            source_url="https://example.test/projects/1",
        ))
        db.session.commit()

    response = client.get("/api/projects/?locality=Wakad&offer_type=sale")
    assert response.status_code == 200
    body = response.get_json()
    assert body["total"] == 1
    assert body["projects"][0]["name"] == "Test Heights"
    assert body["projects"][0]["offers"][0]["availability_status"] == "unknown"

    stats = client.get("/api/projects/stats").get_json()
    assert stats["projects"] == 1
    assert stats["sale_offers"] == 1
    assert stats["availability_confirmed"] == 0


def test_csv_ingestion_is_repeatable_and_dry_run_rolls_back(tmp_path, app):
    csv_path = tmp_path / "pune.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,project_status,rera_status,offer_type,configuration,price_min,price_max,availability_status\n"
        "PUNE-002,Sample Residency,Hinjewadi,https://example.test/p/2,under_construction,registered,sale,2 BHK,7000000,8500000,unknown\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        dry = ingest_projects_csv(csv_path, "test-source", dry_run=True)
        assert dry["status"] == "dry_run"
        assert dry["projects_created"] == 1
        assert DevelopmentProject.query.count() == 0

        first = ingest_projects_csv(csv_path, "test-source")
        assert first["projects_created"] == 1
        assert first["offers_created"] == 1
        second = ingest_projects_csv(csv_path, "test-source")
        assert second["projects_updated"] == 1
        assert second["offers_updated"] == 1
        assert DevelopmentProject.query.count() == 1
        assert ProjectOffer.query.count() == 1
