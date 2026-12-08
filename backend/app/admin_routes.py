from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from . import db
from .models import User, Property, PropertyReport

admin_bp = Blueprint("admin", __name__)


def _require_admin():
    user = User.query.get(int(get_jwt_identity()))
    if not user or user.role != "admin":
        return None
    return user


@admin_bp.route("/reports", methods=["GET"])
@jwt_required()
def list_reports():
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    status = request.args.get("status", "open")
    if status not in ("open", "reviewed", "dismissed", "all"):
        return jsonify({"message": "Invalid report status"}), 400
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", 25, type=int) or 25, 1), 100)
    query = PropertyReport.query
    if status != "all":
        query = query.filter_by(status=status)
    pagination = query.order_by(PropertyReport.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "reports": [row.to_dict() for row in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "pages": pagination.pages,
    })


@admin_bp.route("/reports/<int:report_id>", methods=["PATCH"])
@jwt_required()
def update_report(report_id):
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    report = PropertyReport.query.get_or_404(report_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("status") not in ("reviewed", "dismissed"):
        return jsonify({"message": "Status must be reviewed or dismissed"}), 400
    report.status = data["status"]
    db.session.commit()
    return jsonify({"message": "Report updated", "report": report.to_dict()})


@admin_bp.route("/properties/<int:property_id>/moderation", methods=["PATCH"])
@jwt_required()
def moderate_property(property_id):
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    listing = Property.query.get_or_404(property_id)
    data = request.get_json(silent=True)
    allowed = {"is_available", "is_verified", "is_featured"}
    if not isinstance(data, dict) or not data or set(data) - allowed:
        return jsonify({"message": "Provide only is_available, is_verified, or is_featured"}), 400
    if any(not isinstance(value, bool) for value in data.values()):
        return jsonify({"message": "Moderation values must be boolean"}), 400
    for field, value in data.items():
        setattr(listing, field, value)
    db.session.commit()
    return jsonify({"message": "Property moderation updated", "property": listing.to_dict(include_owner=True)})
