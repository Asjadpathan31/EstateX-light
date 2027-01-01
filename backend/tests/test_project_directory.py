import json
from datetime import datetime, timedelta
from io import BytesIO

from app import db
from app.project_data_ingestion import ingest_projects_csv
from app.project_data_models import DevelopmentProject, ProjectDataSource, ProjectOffer


def _source():
    source = ProjectDataSource(
        code="test-source", name="Test source", source_type="partner",
        base_url="https://example.test/projects", terms_reviewed=True,
        enabled=True, approval_status="approved",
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


def test_stale_availability_is_exposed_as_unknown(client, app):
    with app.app_context():
        source = _source()
        project = DevelopmentProject(
            source_id=source.id, external_id="PUNE-STALE", name="Older Project",
            locality="Baner", city="Pune", region="Pune Metro",
            source_url="https://example.test/projects/stale",
            source_checked_at=datetime.utcnow(),
        )
        db.session.add(project)
        db.session.flush()
        db.session.add(ProjectOffer(
            project_id=project.id, source_id=source.id, offer_type="sale",
            configuration="2 BHK", availability_status="available",
            availability_checked_at=datetime.utcnow() - timedelta(days=8),
            source_url="https://example.test/projects/stale",
        ))
        db.session.commit()

    response = client.get("/api/projects/?locality=Baner")
    offer = response.get_json()["projects"][0]["offers"][0]
    assert offer["availability_status"] == "unknown"
    assert offer["reported_availability_status"] == "available"
    assert offer["availability_is_stale"] is True
    assert client.get("/api/projects/stats").get_json()["availability_confirmed"] == 0


def test_invalid_possession_date_does_not_partially_update_project(tmp_path, app):
    csv_path = tmp_path / "invalid-date.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,project_status,possession_date\n"
        "PUNE-EXISTING,Changed Name,Kharadi,https://example.test/p/old,ready,not-a-date\n",
        encoding="utf-8",
    )
    with app.app_context():
        source = _source()
        project = DevelopmentProject(
            source_id=source.id, external_id="PUNE-EXISTING", name="Original Name",
            locality="Kharadi", city="Pune", region="Pune Metro",
            source_url="https://example.test/p/old",
            source_checked_at=datetime.utcnow(),
        )
        db.session.add(project)
        db.session.commit()

        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed_with_errors"
        assert DevelopmentProject.query.filter_by(external_id="PUNE-EXISTING").one().name == "Original Name"


def test_unreviewed_source_cannot_ingest(tmp_path, app):
    csv_path = tmp_path / "blocked.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url\n"
        "PUNE-BLOCKED,Blocked Project,Hadapsar,https://example.test/p/blocked\n",
        encoding="utf-8",
    )
    with app.app_context():
        db.session.add(ProjectDataSource(
            code="unreviewed-source", name="Unreviewed source",
            source_type="portal", base_url="https://example.test",
            terms_reviewed=False, approval_status="pending",
        ))
        db.session.commit()
        try:
            ingest_projects_csv(csv_path, "unreviewed-source")
            assert False, "unreviewed source should not be ingested"
        except ValueError as exc:
            assert "not approved for ingestion" in str(exc)
        assert DevelopmentProject.query.count() == 0


def test_admin_can_register_project_source_disabled_until_approved(client, app):
    from app.models import User

    signup = client.post("/api/auth/signup", json={
        "username": "Source Registrar", "email": "source-registrar@example.com",
        "password": "strong-pass-123",
    })
    token = signup.get_json()["access_token"]
    with app.app_context():
        user = User.query.filter_by(email="source-registrar@example.com").one()
        user.role = "admin"
        db.session.commit()
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post("/api/admin/project-sources", headers=headers, json={
        "code": "maharera-pune", "name": "MahaRERA Pune",
        "source_type": "maharera", "base_url": "https://maharera.mahaonline.gov.in",
    })
    assert created.status_code == 201
    source = created.get_json()["source"]
    assert source["approval_status"] == "pending"
    assert source["terms_reviewed"] is False
    assert source["enabled"] is False

    duplicate = client.post("/api/admin/project-sources", headers=headers, json={
        "code": "maharera-pune", "name": "Duplicate", "source_type": "maharera",
    })
    assert duplicate.status_code == 409

    invalid_url = client.post("/api/admin/project-sources", headers=headers, json={
        "code": "bad-url", "name": "Bad URL", "source_type": "partner",
        "base_url": "javascript:alert(1)",
    })
    assert invalid_url.status_code == 400

    credential_url = client.post("/api/admin/project-sources", headers=headers, json={
        "code": "credential-url", "name": "Credential URL", "source_type": "partner",
        "base_url": "https://user:secret@example.test/projects",
    })
    assert credential_url.status_code == 400

    oversized_url = client.post("/api/admin/project-sources", headers=headers, json={
        "code": "oversized-url", "name": "Oversized URL", "source_type": "partner",
        "base_url": "https://example.test/" + "a" * 2050,
    })
    assert oversized_url.status_code == 400




def test_admin_can_review_project_sources_with_terms_gate(client, app):
    from app.models import User
    from app.project_data_models import ProjectDataSource
    admin_signup = client.post("/api/auth/signup", json={
        "username": "Source Admin", "email": "source-admin@example.com",
        "password": "strong-pass-123",
    })
    token = admin_signup.get_json()["access_token"]
    with app.app_context():
        user = User.query.filter_by(email="source-admin@example.com").one()
        user.role = "admin"
        source = ProjectDataSource(
            code="pending-source", name="Pending source", source_type="partner",
            base_url="https://example.test", terms_reviewed=False,
        )
        db.session.add(source)
        db.session.commit()
        source_id = source.id
    headers = {"Authorization": f"Bearer {token}"}
    pending = client.get("/api/admin/project-sources?status=pending", headers=headers)
    assert pending.status_code == 200
    assert pending.get_json()["total"] == 1
    blocked = client.patch(f"/api/admin/project-sources/{source_id}/approval",
                           headers=headers, json={"status": "approved"})
    assert blocked.status_code == 409
    terms_review = client.patch(f"/api/admin/project-sources/{source_id}/terms-review",
                                 headers=headers, json={"reviewed": True, "note": "Reviewed source terms"})
    assert terms_review.status_code == 200
    assert terms_review.get_json()["source"]["terms_reviewed"] is True
    assert terms_review.get_json()["source"]["enabled"] is False
    approved = client.patch(f"/api/admin/project-sources/{source_id}/approval",
                            headers=headers, json={"status": "approved", "note": "Terms reviewed"})
    assert approved.status_code == 200
    assert approved.get_json()["source"]["approval_status"] == "approved"
    assert approved.get_json()["source"]["enabled"] is True
    audit = client.get("/api/admin/audit-logs", headers=headers)
    assert audit.status_code == 200
    approval_log = audit.get_json()["logs"][0]
    assert approval_log["action"] == "project_source_approved"
    before = json.loads(approval_log["before_data"])
    after = json.loads(approval_log["after_data"])
    assert before["terms_reviewed"] is True
    assert before["enabled"] is False
    assert after["terms_reviewed"] is True
    assert after["enabled"] is True
    assert after["approval_status"] == "approved"
    assert after["reviewed_by"] is not None
    assert after["reviewed_at"] is not None
    assert after["review_note"] == "Terms reviewed"


def test_admin_csv_upload_dry_run_and_ingestion(client, app):
    from app.models import User
    from app.project_data_models import ProjectDataSource

    signup = client.post("/api/auth/signup", json={
        "username": "CSV Admin", "email": "csv-admin@example.com",
        "password": "strong-pass-123",
    })
    token = signup.get_json()["access_token"]
    with app.app_context():
        user = User.query.filter_by(email="csv-admin@example.com").one()
        user.role = "admin"
        source = ProjectDataSource(
            code="csv-upload-source", name="CSV upload source", source_type="partner",
            terms_reviewed=True, enabled=True, approval_status="approved",
        )
        db.session.add(source)
        db.session.commit()
        source_id = source.id
    headers = {"Authorization": f"Bearer {token}"}
    csv_text = (
        "external_id,name,locality,source_url,project_status\n"
        "PUNE-UPLOAD-01,Upload Residency,Wakad,https://example.test/upload,under_construction\n"
    )

    preview = client.post(
        f"/api/admin/project-sources/{source_id}/ingest-csv",
        headers=headers,
        data={"file": (BytesIO(csv_text.encode()), "projects.csv"), "dry_run": "true"},
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200
    assert preview.get_json()["result"]["status"] == "dry_run"
    assert preview.get_json()["result"]["projects_created"] == 1
    with app.app_context():
        assert DevelopmentProject.query.filter_by(external_id="PUNE-UPLOAD-01").count() == 0

    imported = client.post(
        f"/api/admin/project-sources/{source_id}/ingest-csv",
        headers=headers,
        data={"file": (BytesIO(csv_text.encode()), "projects.csv"), "dry_run": "false"},
        content_type="multipart/form-data",
    )
    assert imported.status_code == 200
    assert imported.get_json()["result"]["status"] == "completed"
    with app.app_context():
        assert DevelopmentProject.query.filter_by(external_id="PUNE-UPLOAD-01").count() == 1


def test_admin_can_view_project_ingestion_history(client, app):
    from app.models import User
    from app.project_data_models import ProjectDataSource

    signup = client.post('/api/auth/signup', json={'username': 'History Admin', 'email': 'history-admin@example.com', 'password': 'strong-pass-123'})
    token = signup.get_json()['access_token']
    with app.app_context():
        user = User.query.filter_by(email='history-admin@example.com').one()
        user.role = 'admin'
        source = ProjectDataSource(code='history-source', name='History source', source_type='partner', terms_reviewed=True, enabled=True, approval_status='approved')
        db.session.add(source)
        db.session.commit()
        source_id = source.id
    headers = {'Authorization': f'Bearer {token}'}
    csv_text = 'external_id,name,locality,source_url\nPUNE-HISTORY-01,History Residency,Baner,https://example.test/history\n'
    imported = client.post(f'/api/admin/project-sources/{source_id}/ingest-csv', headers=headers, data={'file': (BytesIO(csv_text.encode()), 'authorised-projects.csv'), 'dry_run': 'false'}, content_type='multipart/form-data')
    assert imported.status_code == 200
    second_import = client.post(
        f'/api/admin/project-sources/{source_id}/ingest-csv',
        headers=headers,
        data={'file': (BytesIO(csv_text.encode()), 'second-import.csv'), 'dry_run': 'false'},
        content_type='multipart/form-data',
    )
    assert second_import.status_code == 200

    history = client.get('/api/admin/project-ingestion-runs?page=1&per_page=1', headers=headers)
    assert history.status_code == 200
    body = history.get_json()
    assert body['total'] == 2
    assert body['pages'] == 2
    assert body['runs'][0]['file_name'] == 'second-import.csv'
    assert body['runs'][0]['source_id'] == source_id
    assert body['runs'][0]['projects_updated'] == 1

    older_history = client.get('/api/admin/project-ingestion-runs?page=2&per_page=1', headers=headers)
    assert older_history.status_code == 200
    assert older_history.get_json()['runs'][0]['file_name'] == 'authorised-projects.csv'
    assert client.get('/api/admin/project-ingestion-runs').status_code == 401

def test_admin_csv_upload_rejects_unapproved_source_and_non_csv(client, app):
    from app.models import User
    from app.project_data_models import ProjectDataSource

    signup = client.post("/api/auth/signup", json={
        "username": "CSV Gate Admin", "email": "csv-gate@example.com",
        "password": "strong-pass-123",
    })
    token = signup.get_json()["access_token"]
    with app.app_context():
        user = User.query.filter_by(email="csv-gate@example.com").one()
        user.role = "admin"
        source = ProjectDataSource(
            code="csv-pending-source", name="Pending CSV source", source_type="partner",
            terms_reviewed=False, enabled=False, approval_status="pending",
        )
        db.session.add(source)
        db.session.commit()
        source_id = source.id
    headers = {"Authorization": f"Bearer {token}"}

    blocked = client.post(
        f"/api/admin/project-sources/{source_id}/ingest-csv",
        headers=headers,
        data={"file": (BytesIO(b"external_id,name,locality,source_url\n"), "projects.csv")},
        content_type="multipart/form-data",
    )
    assert blocked.status_code == 409

    # Filename/content checks happen only after source authorization.
    with app.app_context():
        source = db.session.get(ProjectDataSource, source_id)
        source.terms_reviewed = True
        source.enabled = True
        source.approval_status = "approved"
        db.session.commit()
    rejected = client.post(
        f"/api/admin/project-sources/{source_id}/ingest-csv",
        headers=headers,
        data={"file": (BytesIO(b"not a csv"), "projects.txt")},
        content_type="multipart/form-data",
    )
    assert rejected.status_code == 400

def test_csv_upload_time_does_not_refresh_availability(tmp_path, app, client):
    csv_path = tmp_path / "availability.csv"
    checked_at = datetime.utcnow().isoformat() + "Z"
    csv_path.write_text(
        "external_id,name,locality,source_url,offer_type,configuration,availability_status,availability_checked_at\n"
        "PUNE-OLD-CHECK,Old Check Residency,Baner,https://example.test/old,sale,2 BHK,available,\n"
        f"PUNE-VERIFIED,Verified Residency,Wakad,https://example.test/verified,sale,2 BHK,available,{checked_at}\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["offers_created"] == 2
        old_offer = ProjectOffer.query.join(DevelopmentProject).filter(
            DevelopmentProject.external_id == "PUNE-OLD-CHECK"
        ).one()
        verified_offer = ProjectOffer.query.join(DevelopmentProject).filter(
            DevelopmentProject.external_id == "PUNE-VERIFIED"
        ).one()
        assert old_offer.availability_checked_at is None
        assert verified_offer.availability_checked_at is not None

    old_response = client.get("/api/projects/?search=Old Check Residency").get_json()
    old = old_response["projects"][0]["offers"][0]
    assert old["availability_status"] == "unknown"
    assert old["reported_availability_status"] == "available"
    assert old["availability_is_stale"] is True

    verified_response = client.get("/api/projects/?search=Verified Residency").get_json()
    verified = verified_response["projects"][0]["offers"][0]
    assert verified["availability_status"] == "available"
    assert verified["availability_is_stale"] is False


def test_availability_check_timestamp_requires_timezone(tmp_path, app):
    csv_path = tmp_path / "invalid-availability-time.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,offer_type,availability_status,availability_checked_at\n"
        "PUNE-INVALID-TIME,Invalid Time Residency,Baner,https://example.test/time,sale,available,2026-12-22T10:00:00\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed_with_errors"
        assert any("must be an ISO 8601 timestamp with timezone" in error for error in result["errors"])
        assert ProjectOffer.query.count() == 0





def test_future_verification_timestamps_are_rejected(tmp_path, app):
    from datetime import timezone

    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    csv_path = tmp_path / "future-check.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,project_checked_at,offer_type,availability_status,availability_checked_at\n"
        f"PUNE-FUTURE,Future Check Residency,Baner,https://example.test/future,{future},sale,available,{future}\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed_with_errors"
        assert len(result["errors"]) == 1
        assert "project_checked_at cannot be in the future" in result["errors"][0]
        assert DevelopmentProject.query.count() == 0
        assert ProjectOffer.query.count() == 0


def test_csv_upload_time_does_not_refresh_project_source_check(tmp_path, app):
    csv_path = tmp_path / "project-check.csv"
    checked_at = "2026-12-22T10:30:00+05:30"
    csv_path.write_text(
        "external_id,name,locality,source_url,project_checked_at\n"
        "PUNE-UNCHECKED,Unchecked Residency,Baner,https://example.test/unchecked,\n"
        f"PUNE-CHECKED,Checked Residency,Wakad,https://example.test/checked,{checked_at}\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["projects_created"] == 2
        unchecked = DevelopmentProject.query.filter_by(external_id="PUNE-UNCHECKED").one()
        checked = DevelopmentProject.query.filter_by(external_id="PUNE-CHECKED").one()
        assert unchecked.source_checked_at is None
        assert checked.source_checked_at == datetime(2026, 12, 22, 5, 0)

        # Re-uploading without a new check must not erase or refresh the old evidence.
        csv_path.write_text(
            "external_id,name,locality,source_url,project_checked_at\n"
            "PUNE-CHECKED,Checked Residency Updated,Wakad,https://example.test/checked,\n",
            encoding="utf-8",
        )
        ingest_projects_csv(csv_path, "test-source")
        checked = DevelopmentProject.query.filter_by(external_id="PUNE-CHECKED").one()
        assert checked.source_checked_at == datetime(2026, 12, 22, 5, 0)


def test_project_check_timestamp_requires_timezone(tmp_path, app):
    csv_path = tmp_path / "invalid-project-check.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,project_checked_at\n"
        "PUNE-INVALID-CHECK,Invalid Check Residency,Baner,https://example.test/invalid,2026-12-22T10:30:00\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed_with_errors"
        assert any("project_checked_at must be an ISO 8601 timestamp with timezone" in error
                   for error in result["errors"])
        assert DevelopmentProject.query.count() == 0



def test_offer_import_timestamp_is_not_presented_as_availability_verification(tmp_path, app):
    csv_path = tmp_path / "offer-import.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,offer_type,configuration,availability_status\n"
        "PUNE-OFFER-IMPORT,Offer Import Residency,Wakad,https://example.test/offer,sale,2 BHK,available\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed"
        offer = ProjectOffer.query.one()
        assert offer.source_imported_at is not None
        assert offer.availability_checked_at is None
        payload = offer.to_dict()
        assert payload["source_imported_at"] is not None
        assert payload["availability_status"] == "unknown"
        assert payload["availability_is_stale"] is True
        assert "source_checked_at" not in payload


def test_csv_ingestion_rejects_source_urls_with_embedded_credentials(tmp_path, app):
    csv_path = tmp_path / "credential-url.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url\n"
        "PUNE-CREDENTIAL,Credential Project,Baner,https://user:secret@example.test/project\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed_with_errors"
        assert result["projects_created"] == 0
        assert any("without embedded credentials" in error for error in result["errors"])
        assert DevelopmentProject.query.count() == 0



def test_csv_ingestion_continues_after_invalid_row_and_imports_later_valid_row(tmp_path, app):
    csv_path = tmp_path / "partial-recovery.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,project_status\n"
        "PUNE-BAD,,Baner,https://example.test/bad,ready\n"
        "PUNE-GOOD,Good Residency,Wakad,https://example.test/good,under_construction\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed_with_errors"
        assert result["rows_seen"] == 2
        assert result["projects_created"] == 1
        assert len(result["errors"]) == 1
        assert DevelopmentProject.query.filter_by(external_id="PUNE-BAD").count() == 0
        good = DevelopmentProject.query.filter_by(external_id="PUNE-GOOD").one()
        assert good.name == "Good Residency"
        assert good.locality == "Wakad"


def test_duplicate_project_and_offer_rows_in_one_csv_update_one_record(tmp_path, app):
    csv_path = tmp_path / "duplicate-rows.csv"
    csv_path.write_text(
        "external_id,name,locality,source_url,offer_type,configuration,price_min,price_max\n"
        "PUNE-DUP,First Name,Baner,https://example.test/first,sale,2 BHK,7000000,8000000\n"
        "PUNE-DUP,Updated Name,Kharadi,https://example.test/updated,sale,2 BHK,7500000,8500000\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed"
        assert result["projects_created"] == 1
        assert result["projects_updated"] == 1
        assert result["offers_created"] == 1
        assert result["offers_updated"] == 1
        assert DevelopmentProject.query.filter_by(external_id="PUNE-DUP").count() == 1
        assert ProjectOffer.query.count() == 1
        project = DevelopmentProject.query.filter_by(external_id="PUNE-DUP").one()
        offer = ProjectOffer.query.one()
        assert project.name == "Updated Name"
        assert project.locality == "Kharadi"
        assert offer.price_min == 7500000
        assert offer.price_max == 8500000


def test_csv_ingestion_rejects_files_over_two_megabytes(tmp_path, app):
    csv_path = tmp_path / "too-large.csv"
    csv_path.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    with app.app_context():
        _source()
        try:
            ingest_projects_csv(csv_path, "test-source")
            assert False, "Expected oversized CSV to be rejected"
        except ValueError as exc:
            assert "must not exceed 2 MB" in str(exc)
        assert DevelopmentProject.query.count() == 0


def test_csv_ingestion_rejects_overlong_project_fields_without_partial_write(tmp_path, app):
    csv_path = tmp_path / "overlong-name.csv"
    long_name = "X" * 221
    csv_path.write_text(
        "external_id,name,locality,source_url\n"
        f"PUNE-LONG,{long_name},Baner,https://example.test/long\n",
        encoding="utf-8",
    )
    with app.app_context():
        _source()
        result = ingest_projects_csv(csv_path, "test-source")
        assert result["status"] == "completed_with_errors"
        assert result["projects_created"] == 0
        assert any("name exceeds 220 characters" in error for error in result["errors"])
        assert DevelopmentProject.query.count() == 0
