from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy.exc import IntegrityError
from . import db, limiter
from .models import Property, PropertyReport

report_bp = Blueprint("reports", __name__)

ALLOWED_REASONS = {"fraud", "incorrect_information", "duplicate", "spam", "other"}


@report_bp.route("/properties/<int:property_id>", methods=["POST"])
@jwt_required()
@limiter.limit("5 per hour")
def report_property(property_id):
    listing = Property.query.filter_by(id=property_id, is_available=True).first_or_404()
    reporter_id = int(get_jwt_identity())
    if listing.user_id == reporter_id:
        return jsonify({"message": "You cannot report your own listing"}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A JSON object is required"}), 400
    reason = data.get("reason")
    details = data.get("details", "")
    if not isinstance(reason, str) or reason not in ALLOWED_REASONS:
        return jsonify({"message": "Choose a valid report reason"}), 400
    if not isinstance(details, str) or len(details.strip()) > 1000:
        return jsonify({"message": "Details must be text up to 1,000 characters"}), 400

    row = PropertyReport(
        reason=reason,
        details=details.strip() or None,
        reporter_id=reporter_id,
        property_id=listing.id,
    )
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "You have already reported this property"}), 409
    return jsonify({"message": "Report submitted for review", "report": row.to_dict()}), 201
