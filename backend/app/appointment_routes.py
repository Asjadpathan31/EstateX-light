"""Buyer/seller property visit scheduling workflow."""
from datetime import datetime, timedelta, timezone
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from . import db, limiter
from .models import Property, PropertyAppointment, User

appointment_bp = Blueprint("appointment", __name__)


def _parse_future_datetime(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        now = datetime.utcnow()
        if parsed <= now or parsed > now + timedelta(days=60):
            return None
        return parsed
    except (ValueError, OverflowError):
        return None


def _has_seller_conflict(seller_id, when, exclude_id=None):
    start, end = when - timedelta(minutes=30), when + timedelta(minutes=30)
    query = PropertyAppointment.query.filter(
        PropertyAppointment.seller_id == seller_id,
        PropertyAppointment.status == "accepted",
        PropertyAppointment.scheduled_at >= start,
        PropertyAppointment.scheduled_at <= end,
    )
    if exclude_id is not None:
        query = query.filter(PropertyAppointment.id != exclude_id)
    return query.first() is not None


def _lock_seller_schedule(seller_id):
    """Acquire a per-seller write lock before checking/accepting a visit.

    The atomic UPDATE obtains a row lock in PostgreSQL. SQLite remains a
    development/test option and is not used to claim production concurrency safety.
    """
    updated = db.session.query(User).filter(
        User.id == seller_id
    ).update(
        {User.appointment_lock_version: User.appointment_lock_version + 1},
        synchronize_session=False,
    )
    return updated == 1


@appointment_bp.route("/", methods=["POST"])
@limiter.limit("5 per minute")
@jwt_required()
def create_appointment():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A JSON object is required"}), 400
    raw_property_id = data.get("property_id")
    if isinstance(raw_property_id, bool):
        return jsonify({"message": "A valid positive property_id is required"}), 400
    if isinstance(raw_property_id, int):
        property_id = raw_property_id
    elif isinstance(raw_property_id, str) and raw_property_id.isdecimal():
        property_id = int(raw_property_id)
    else:
        return jsonify({"message": "A valid positive property_id is required"}), 400
    if property_id <= 0:
        return jsonify({"message": "A valid positive property_id is required"}), 400
    scheduled_at = _parse_future_datetime(data.get("scheduled_at"))
    if scheduled_at is None:
        return jsonify({"message": "Choose a future date and time within the next 60 days, including a timezone"}), 400
    note = data.get("note", "")
    if not isinstance(note, str) or len(note.strip()) > 1000:
        return jsonify({"message": "Note must be text up to 1,000 characters"}), 400

    buyer_id = int(get_jwt_identity())
    listing = Property.query.filter_by(id=property_id, is_available=True).first_or_404()
    if listing.user_id == buyer_id:
        return jsonify({"message": "You cannot book a visit for your own listing"}), 403

    appointment = PropertyAppointment(
        scheduled_at=scheduled_at, note=note.strip() or None,
        buyer_id=buyer_id, seller_id=listing.user_id, property_id=listing.id,
    )
    db.session.add(appointment)
    db.session.commit()
    return jsonify({"message": "Visit request sent to the property owner", "appointment": appointment.to_dict()}), 201


@appointment_bp.route("/sent", methods=["GET"])
@limiter.limit("60 per minute")
@jwt_required()
def sent_appointments():
    user_id = int(get_jwt_identity())
    rows = PropertyAppointment.query.filter_by(buyer_id=user_id).order_by(
        PropertyAppointment.scheduled_at.desc()
    ).limit(100).all()
    return jsonify([row.to_dict() for row in rows])


@appointment_bp.route("/inbox", methods=["GET"])
@limiter.limit("60 per minute")
@jwt_required()
def received_appointments():
    user_id = int(get_jwt_identity())
    rows = PropertyAppointment.query.filter_by(seller_id=user_id).order_by(
        PropertyAppointment.scheduled_at.asc()
    ).limit(100).all()
    return jsonify([row.to_dict() for row in rows])


@appointment_bp.route("/<int:appointment_id>", methods=["PATCH"])
@limiter.limit("30 per minute")
@jwt_required()
def update_appointment(appointment_id):
    appointment = db.get_or_404(PropertyAppointment, appointment_id)
    user_id = int(get_jwt_identity())
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A JSON object is required"}), 400
    action = data.get("action")

    if user_id == appointment.seller_id:
        if (
            not appointment.property_listing.is_available
            and action in ("accept", "propose_reschedule")
        ):
            return jsonify({"message": "This listing is archived; new visit arrangements are disabled"}), 409
        if appointment.status != "requested":
            return jsonify({"message": "Only requested visits can be managed by the owner"}), 409
        if action == "accept":
            if not _lock_seller_schedule(appointment.seller_id):
                db.session.rollback()
                return jsonify({"message": "Unable to reserve the seller schedule; retry the request"}), 409
            if _has_seller_conflict(appointment.seller_id, appointment.scheduled_at, appointment.id):
                db.session.rollback()
                return jsonify({"message": "You already have an accepted visit within one hour of this time"}), 409
            appointment.status = "accepted"
        elif action == "reject":
            appointment.status = "rejected"
        elif action == "propose_reschedule":
            proposed_at = _parse_future_datetime(data.get("proposed_at"))
            if proposed_at is None:
                return jsonify({"message": "Provide a future proposed_at date with timezone, within 60 days"}), 400
            if _has_seller_conflict(appointment.seller_id, proposed_at, appointment.id):
                return jsonify({"message": "You already have an accepted visit within one hour of that time"}), 409
            appointment.proposed_at = proposed_at
            appointment.status = "reschedule_proposed"
        elif action == "cancel":
            return jsonify({"message": "Only the buyer can cancel a visit request"}), 403
        else:
            return jsonify({"message": "Action must be accept, reject, or propose_reschedule"}), 400
    elif user_id == appointment.buyer_id:
        if (
            not appointment.property_listing.is_available
            and action == "accept_proposal"
        ):
            return jsonify({"message": "This listing is archived; proposed visit changes cannot be accepted"}), 409
        if action == "cancel" and appointment.status in ("requested", "accepted", "reschedule_proposed"):
            appointment.status = "cancelled"
            appointment.proposed_at = None
        elif action == "accept_proposal" and appointment.status == "reschedule_proposed" and appointment.proposed_at:
            if not _lock_seller_schedule(appointment.seller_id):
                db.session.rollback()
                return jsonify({"message": "Unable to reserve the seller schedule; retry the request"}), 409
            if _has_seller_conflict(appointment.seller_id, appointment.proposed_at, appointment.id):
                db.session.rollback()
                return jsonify({"message": "That proposed time is no longer available"}), 409
            appointment.scheduled_at = appointment.proposed_at
            appointment.proposed_at = None
            appointment.status = "accepted"
        else:
            return jsonify({"message": "You can only cancel your visit or accept a seller's proposed time"}), 400
    else:
        return jsonify({"message": "You do not have permission to update this visit"}), 403

    db.session.commit()
    return jsonify({"message": "Visit updated", "appointment": appointment.to_dict()})
