from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading

import pytest

from app import db
from app.models import User


def _register(client, email):
    response = client.post("/api/auth/signup", json={
        "username": email.split("@")[0],
        "email": email,
        "password": "strong-pass-123",
    })
    assert response.status_code == 201
    return response.get_json()["access_token"]


def _listing(client, token):
    response = client.post("/api/properties/add", headers={
        "Authorization": f"Bearer {token}",
    }, json={
        "title": "Visit-ready apartment",
        "description": "A spacious apartment available for an in-person visit.",
        "price": 8500000,
        "location": "Baner",
        "city": "Pune",
        "property_type": "Apartment",
        "listing_type": "sell",
    })
    assert response.status_code == 201
    return response.get_json()["property"]["id"]


def _future_time(days=2):
    return (datetime.now(timezone.utc) + timedelta(days=days)).replace(
        minute=0, second=0, microsecond=0
    ).isoformat()


def test_buyer_can_request_visit_and_seller_can_accept(client):
    seller = _register(client, "visit-seller@example.com")
    buyer = _register(client, "visit-buyer@example.com")
    property_id = _listing(client, seller)

    response = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"property_id": property_id, "scheduled_at": _future_time(), "note": "Two visitors"})
    assert response.status_code == 201
    appointment_id = response.get_json()["appointment"]["id"]
    assert response.get_json()["appointment"]["status"] == "requested"

    inbox = client.get("/api/appointments/inbox", headers={"Authorization": f"Bearer " + seller})
    assert inbox.status_code == 200
    assert len(inbox.get_json()) == 1

    accepted = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "accept"})
    assert accepted.status_code == 200
    assert accepted.get_json()["appointment"]["status"] == "accepted"


def test_appointment_rejects_unauthorized_and_self_booking(client):
    seller = _register(client, "visit-owner@example.com")
    buyer = _register(client, "visit-outsider@example.com")
    property_id = _listing(client, seller)

    own = client.post("/api/appointments/", headers={"Authorization": f"Bearer {seller}"}, json={
        "property_id": property_id, "scheduled_at": _future_time(),
    })
    assert own.status_code == 403

    created = client.post("/api/appointments/", headers={"Authorization": f"Bearer {buyer}"}, json={
        "property_id": property_id, "scheduled_at": _future_time(),
    })
    appointment_id = created.get_json()["appointment"]["id"]

    forbidden = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "cancel"})
    assert forbidden.status_code == 403

    other = _register(client, "visit-other@example.com")
    forbidden = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {other}",
    }, json={"action": "accept"})
    assert forbidden.status_code == 403


def test_seller_can_propose_new_time_and_buyer_can_accept(client):
    seller = _register(client, "visit-reschedule-seller@example.com")
    buyer = _register(client, "visit-reschedule-buyer@example.com")
    property_id = _listing(client, seller)
    created = client.post("/api/appointments/", headers={"Authorization": f"Bearer {buyer}"}, json={
        "property_id": property_id, "scheduled_at": _future_time(2),
    })
    appointment_id = created.get_json()["appointment"]["id"]

    proposed = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "propose_reschedule", "proposed_at": _future_time(4)})
    assert proposed.status_code == 200
    assert proposed.get_json()["appointment"]["status"] == "reschedule_proposed"

    confirmed = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"action": "accept_proposal"})
    assert confirmed.status_code == 200
    assert confirmed.get_json()["appointment"]["status"] == "accepted"


def test_appointment_requires_timezone_and_future_date(client):
    seller = _register(client, "visit-date-seller@example.com")
    buyer = _register(client, "visit-date-buyer@example.com")
    property_id = _listing(client, seller)

    naive = client.post("/api/appointments/", headers={"Authorization": f"Bearer {buyer}"}, json={
        "property_id": property_id, "scheduled_at": "2030-01-01T10:00:00",
    })
    assert naive.status_code == 400

    past = client.post("/api/appointments/", headers={"Authorization": f"Bearer {buyer}"}, json={
        "property_id": property_id, "scheduled_at": "2020-01-01T10:00:00+00:00",
    })
    assert past.status_code == 400


def test_seller_cannot_accept_visits_within_30_minute_conflict_window(client):
    seller = _register(client, "visit-conflict-seller@example.com")
    first_buyer = _register(client, "visit-conflict-first@example.com")
    second_buyer = _register(client, "visit-conflict-second@example.com")
    first_property = _listing(client, seller)
    second_property = _listing(client, seller)
    first_time = datetime.fromisoformat(_future_time())
    second_time = (first_time + timedelta(minutes=30)).isoformat()

    first_request = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {first_buyer}",
    }, json={"property_id": first_property, "scheduled_at": first_time.isoformat()})
    second_request = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {second_buyer}",
    }, json={"property_id": second_property, "scheduled_at": second_time})
    assert first_request.status_code == 201
    assert second_request.status_code == 201

    first_id = first_request.get_json()["appointment"]["id"]
    second_id = second_request.get_json()["appointment"]["id"]
    first_accept = client.patch(f"/api/appointments/{first_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "accept"})
    assert first_accept.status_code == 200
    seller_user = User.query.filter_by(email="visit-conflict-seller@example.com").first()
    db.session.refresh(seller_user)
    assert seller_user.appointment_lock_version == 1

    conflicting_accept = client.patch(f"/api/appointments/{second_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "accept"})
    assert conflicting_accept.status_code == 409
    db.session.refresh(seller_user)
    # The rejected conflict must roll back its lock-version update.
    assert seller_user.appointment_lock_version == 1


def test_buyer_cannot_accept_proposal_after_another_visit_takes_that_slot(client):
    seller = _register(client, "visit-stale-slot-seller@example.com")
    first_buyer = _register(client, "visit-stale-slot-first@example.com")
    second_buyer = _register(client, "visit-stale-slot-second@example.com")
    first_property = _listing(client, seller)
    second_property = _listing(client, seller)
    proposed_time = _future_time(4)

    first_request = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {first_buyer}",
    }, json={"property_id": first_property, "scheduled_at": _future_time(2)})
    assert first_request.status_code == 201
    first_id = first_request.get_json()["appointment"]["id"]

    proposal = client.patch(f"/api/appointments/{first_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "propose_reschedule", "proposed_at": proposed_time})
    assert proposal.status_code == 200

    second_request = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {second_buyer}",
    }, json={"property_id": second_property, "scheduled_at": proposed_time})
    assert second_request.status_code == 201
    second_id = second_request.get_json()["appointment"]["id"]

    accepted = client.patch(f"/api/appointments/{second_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "accept"})
    assert accepted.status_code == 200

    stale_acceptance = client.patch(f"/api/appointments/{first_id}", headers={
        "Authorization": f"Bearer {first_buyer}",
    }, json={"action": "accept_proposal"})
    assert stale_acceptance.status_code == 409


def test_concurrent_accepts_cannot_claim_the_same_seller_slot(app, client, monkeypatch):
    if db.engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL row-lock concurrency test")

    seller = _register(client, "visit-race-seller@example.com")
    first_buyer = _register(client, "visit-race-first@example.com")
    second_buyer = _register(client, "visit-race-second@example.com")
    first_property = _listing(client, seller)
    second_property = _listing(client, seller)
    same_time = _future_time(5)

    first_request = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {first_buyer}",
    }, json={"property_id": first_property, "scheduled_at": same_time})
    second_request = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {second_buyer}",
    }, json={"property_id": second_property, "scheduled_at": same_time})
    assert first_request.status_code == 201
    assert second_request.status_code == 201

    appointment_ids = [
        first_request.get_json()["appointment"]["id"],
        second_request.get_json()["appointment"]["id"],
    ]
    barrier = threading.Barrier(2)
    from app import appointment_routes
    original_lock = appointment_routes._lock_seller_schedule

    def synchronized_lock(seller_id):
        barrier.wait(timeout=10)
        return original_lock(seller_id)

    monkeypatch.setattr(appointment_routes, "_lock_seller_schedule", synchronized_lock)

    def accept(appointment_id, token):
        with app.test_client() as thread_client:
            response = thread_client.patch(
                f"/api/appointments/{appointment_id}",
                headers={"Authorization": f"Bearer {token}"},
                json={"action": "accept"},
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(accept, appointment_ids[0], seller)
        second = executor.submit(accept, appointment_ids[1], seller)
        statuses = [first.result(timeout=20), second.result(timeout=20)]

    assert sorted(statuses) == [200, 409]



def test_appointment_rejects_malformed_payload_and_invalid_property_ids(client):
    seller = _register(client, "visit-invalid-payload-seller@example.com")
    buyer = _register(client, "visit-invalid-payload-buyer@example.com")
    property_id = _listing(client, seller)
    headers = {"Authorization": f"Bearer {buyer}"}

    malformed = client.post("/api/appointments/", headers=headers, json=["not", "an", "object"])
    assert malformed.status_code == 400

    for invalid_id in (True, 0, -1, "not-a-number"):
        response = client.post("/api/appointments/", headers=headers, json={
            "property_id": invalid_id,
            "scheduled_at": _future_time(),
        })
        assert response.status_code == 400

    # This test is about payload validation, not the 5/minute endpoint limit.
    # Use a fresh test IP so the earlier malformed requests cannot mask the valid case.
    client.environ_base["REMOTE_ADDR"] = "10.254.0.1"
    valid = client.post("/api/appointments/", headers=headers, json={
        "property_id": property_id,
        "scheduled_at": _future_time(),
    })
    assert valid.status_code == 201


def test_appointment_rejects_invalid_notes(client):
    seller = _register(client, "visit-invalid-note-seller@example.com")
    buyer = _register(client, "visit-invalid-note-buyer@example.com")
    property_id = _listing(client, seller)
    headers = {"Authorization": f"Bearer {buyer}"}

    for invalid_note in (123, "x" * 1001):
        response = client.post("/api/appointments/", headers=headers, json={
            "property_id": property_id,
            "scheduled_at": _future_time(),
            "note": invalid_note,
        })
        assert response.status_code == 400


def test_archived_listing_cannot_accept_or_reschedule_pending_visits(client):
    seller = _register(client, "archived-visit-seller@example.com")
    buyer = _register(client, "archived-visit-buyer@example.com")
    property_id = _listing(client, seller)

    created = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"property_id": property_id, "scheduled_at": _future_time()})
    assert created.status_code == 201
    appointment_id = created.get_json()["appointment"]["id"]

    archived = client.delete(f"/api/properties/delete/{property_id}", headers={
        "Authorization": f"Bearer {seller}",
    })
    assert archived.status_code == 200

    for action in ("accept", "propose_reschedule"):
        response = client.patch(f"/api/appointments/{appointment_id}", headers={
            "Authorization": f"Bearer {seller}",
        }, json={"action": action, "proposed_at": _future_time(3)})
        assert response.status_code == 409

    inbox = client.get("/api/appointments/inbox", headers={
        "Authorization": f"Bearer {seller}",
    })
    assert inbox.status_code == 200
    assert inbox.get_json()[0]["status"] == "requested"
    assert inbox.get_json()[0]["property"]["is_available"] is False


def test_buyer_cannot_accept_reschedule_proposal_after_listing_archive(client):
    seller = _register(client, "archived-proposal-seller@example.com")
    buyer = _register(client, "archived-proposal-buyer@example.com")
    property_id = _listing(client, seller)

    created = client.post("/api/appointments/", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"property_id": property_id, "scheduled_at": _future_time(2)})
    assert created.status_code == 201
    appointment_id = created.get_json()["appointment"]["id"]

    proposed = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {seller}",
    }, json={"action": "propose_reschedule", "proposed_at": _future_time(4)})
    assert proposed.status_code == 200

    archived = client.delete(f"/api/properties/delete/{property_id}", headers={
        "Authorization": f"Bearer {seller}",
    })
    assert archived.status_code == 200

    accepted = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"action": "accept_proposal"})
    assert accepted.status_code == 409

    cancelled = client.patch(f"/api/appointments/{appointment_id}", headers={
        "Authorization": f"Bearer {buyer}",
    }, json={"action": "cancel"})
    assert cancelled.status_code == 200
    assert cancelled.get_json()["appointment"]["status"] == "cancelled"
