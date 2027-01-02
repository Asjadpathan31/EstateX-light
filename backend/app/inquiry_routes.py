from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from . import db, limiter
from .models import Inquiry, Property

inquiry_bp = Blueprint("inquiry", __name__)


@inquiry_bp.route("/", methods=["POST"])
@limiter.limit("5 per minute")
@jwt_required()
def create_inquiry():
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

    message = data.get("message")
    if not isinstance(message, str):
        return jsonify({"message": "Message must be text"}), 400
    message = message.strip()
    if len(message) < 10 or len(message) > 2000:
        return jsonify({"message": "Message must be 10-2,000 characters"}), 400

    buyer_id = int(get_jwt_identity())
    listing = Property.query.filter_by(id=property_id, is_available=True).first_or_404()
    if listing.user_id == buyer_id:
        return jsonify({"message": "You cannot send an inquiry on your own listing"}), 403

    inquiry = Inquiry(
        message=message,
        buyer_id=buyer_id,
        seller_id=listing.user_id,
        property_id=listing.id,
    )
    db.session.add(inquiry)
    db.session.commit()
    return jsonify({"message": "Your inquiry was sent to the property owner", "inquiry": inquiry.to_dict()}), 201


@inquiry_bp.route("/sent", methods=["GET"])
@limiter.limit("60 per minute")
@jwt_required()
def sent_inquiries():
    user_id = int(get_jwt_identity())
    rows = Inquiry.query.filter_by(buyer_id=user_id).order_by(Inquiry.created_at.desc()).limit(100).all()
    return jsonify([row.to_dict() for row in rows])


@inquiry_bp.route("/inbox", methods=["GET"])
@limiter.limit("60 per minute")
@jwt_required()
def received_inquiries():
    user_id = int(get_jwt_identity())
    rows = Inquiry.query.filter_by(seller_id=user_id).order_by(Inquiry.created_at.desc()).limit(100).all()
    return jsonify([row.to_dict() for row in rows])


@inquiry_bp.route("/<int:inquiry_id>/status", methods=["PATCH"])
@limiter.limit("30 per minute")
@jwt_required()
def update_inquiry_status(inquiry_id):
    inquiry = db.get_or_404(Inquiry, inquiry_id)
    user_id = int(get_jwt_identity())
    if inquiry.seller_id != user_id:
        return jsonify({"message": "Only the listing owner can update this inquiry"}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A JSON object is required"}), 400
    status = data.get("status")
    if status not in ("contacted", "closed"):
        return jsonify({"message": "Status must be contacted or closed"}), 400

    inquiry.status = status
    db.session.commit()
    return jsonify({"message": "Inquiry status updated", "inquiry": inquiry.to_dict()})
