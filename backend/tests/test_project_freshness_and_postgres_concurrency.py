import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import pytest

from app import db
from app.partner_notification_outbox import claim_partner_notification_events
from app.project_data_models import (
    DevelopmentProject,
    PartnerNotificationOutbox,
    ProjectDataSource,
    ProjectOffer,
    ProjectPartnerSubmission,
)


def _approved_source():
    source = ProjectDataSource(
        code="freshness-test-source",
        name="Freshness test source",
        source_type="partner",
        terms_reviewed=True,
        enabled=True,
        approval_status="approved",
    )
    db.session.add(source)
    db.session.flush()
    return source


def test_missing_project_and_offer_checks_remain_unverified(client, app):
    with app.app_context():
        source = _approved_source()
        project = DevelopmentProject(
            source_id=source.id,
            external_id="FRESHNESS-MISSING",
            name="Missing Check Residency",
            locality="Wakad",
            city="Pune",
            region="Pune Metro",
            source_url="https://example.test/missing",
            source_checked_at=None,
        )
        db.session.add(project)
        db.session.flush()
        offer = ProjectOffer(
            project_id=project.id,
            source_id=source.id,
            offer_type="sale",
            configuration="2 BHK",
            availability_status="available",
            availability_checked_at=None,
            source_url="https://example.test/missing",
        )
        db.session.add(offer)
        db.session.commit()

    response = client.get("/api/projects/?locality=Wakad")
    assert response.status_code == 200
    project_json = response.get_json()["projects"][0]
    assert project_json["source_checked_at"] is None
    offer_json = project_json["offers"][0]
    assert offer_json["availability_status"] == "unknown"
    assert offer_json["reported_availability_status"] == "available"
    assert offer_json["availability_is_stale"] is True
    assert offer_json["availability_checked_at"] is None


def test_old_project_check_is_preserved_as_source_timestamp_not_availability(client, app):
    old_check = datetime.utcnow() - timedelta(days=30)
    with app.app_context():
        source = _approved_source()
        project = DevelopmentProject(
            source_id=source.id,
            external_id="FRESHNESS-OLD",
            name="Older Check Residency",
            locality="Baner",
            city="Pune",
            region="Pune Metro",
            source_url="https://example.test/old",
            source_checked_at=old_check,
        )
        db.session.add(project)
        db.session.flush()
        db.session.add(ProjectOffer(
            project_id=project.id,
            source_id=source.id,
            offer_type="rent",
            configuration="1 BHK",
            availability_status="available",
            availability_checked_at=None,
            source_url="https://example.test/old",
        ))
        db.session.commit()

    response = client.get("/api/projects/?locality=Baner")
    project_json = response.get_json()["projects"][0]
    assert project_json["source_checked_at"].startswith(old_check.isoformat())
    offer_json = project_json["offers"][0]
    assert offer_json["availability_status"] == "unknown"
    assert offer_json["availability_is_stale"] is True


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL", "").startswith(("postgresql://", "postgresql+")),
    reason="requires the dedicated PostgreSQL integration database",
)
def test_postgresql_workers_competing_for_one_event_create_one_lease(app):
    with app.app_context():
        submission = ProjectPartnerSubmission(
            contact_name="Concurrency Test",
            organisation="AIZAD Test",
            email="concurrency@example.test",
            project_name="Concurrency Residency",
            locality="Pune",
            confirms_authority=True,
            confirms_data_rights=True,
            status="pending",
        )
        db.session.add(submission)
        db.session.flush()
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
        db.session.commit()
        event_id = event.id

    start = Barrier(2)
    fixed_now = datetime.utcnow()

    def claim(worker_id):
        with app.app_context():
            try:
                start.wait(timeout=10)
                return claim_partner_notification_events(
                    limit=25, now=fixed_now, worker_id=worker_id
                )
            finally:
                db.session.remove()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(claim, "postgres-worker-one")
        second = pool.submit(claim, "postgres-worker-two")
        claims = [first.result(timeout=20), second.result(timeout=20)]

    with app.app_context():
        db.session.expire_all()
        event = db.session.get(PartnerNotificationOutbox, event_id)
        assert sum(len(claimed) for claimed in claims) == 1
        assert event.status == "sending"
        assert event.locked_by in {"postgres-worker-one", "postgres-worker-two"}
        assert event.attempt_count == 1
