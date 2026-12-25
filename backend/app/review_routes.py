from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy.exc import IntegrityError
from .models import Review, Property
from . import db, limiter

review_bp = Blueprint("review", __name__)


@review_bp.route("/<int:property_id>", methods=["GET"])
@limiter.limit("60 per minute")
def get_reviews(property_id):
    Property.query.filter_by(id=property_id, is_available=True).first_or_404()
    reviews = Review.query.filter_by(property_id=property_id).order_by(Review.created_at.desc()).all()
    return jsonify([r.to_dict() for r in reviews])


@review_bp.route("/<int:property_id>", methods=["POST"])
@limiter.limit("10 per hour")
@jwt_required()
def add_review(property_id):
    prop = Property.query.filter_by(id=property_id, is_available=True).first_or_404()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A JSON object is required"}), 400
    try:
        rating = int(data.get("rating", 5))
    except (TypeError, ValueError):
        return jsonify({"message": "Rating must be an integer from 1 to 5"}), 400
    comment = data.get("comment", "")
    if not isinstance(comment, str) or len(comment) > 2000:
        return jsonify({"message": "Comment must be 2,000 characters or fewer"}), 400
    if not 1 <= rating <= 5:
        return jsonify({"message": "Rating must be 1-5"}), 400

    user_id = int(get_jwt_identity())
    if Review.query.filter_by(user_id=user_id, property_id=property_id).first():
        return jsonify({"message": "You have already reviewed this property"}), 409
    review = Review(rating=rating, comment=comment.strip(),
                    user_id=user_id, property_id=property_id)
    db.session.add(review)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "You have already reviewed this property"}), 409
    return jsonify({"message": "Review added", "review": review.to_dict()}), 201


@review_bp.route("/<int:review_id>", methods=["DELETE"])
@limiter.limit("10 per hour")
@jwt_required()
def delete_review(review_id):
    review = db.get_or_404(Review, review_id)
    if review.user_id != int(get_jwt_identity()):
        return jsonify({"message": "Unauthorized"}), 403
    db.session.delete(review)
    db.session.commit()
    return jsonify({"message": "Review deleted"})
