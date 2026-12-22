"""Public read-only API for AIZAD's Pune Metro project directory."""
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, request
from sqlalchemy import or_
from .project_data_models import AVAILABILITY_MAX_AGE_DAYS, DevelopmentProject, ProjectOffer

project_directory_bp = Blueprint("project_directory", __name__)


@project_directory_bp.route("/", methods=["GET"])
def list_projects():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", 12, type=int) or 12, 1), 50)
    query = DevelopmentProject.query.filter_by(active=True)
    locality = request.args.get("locality", "").strip()[:160]
    status = request.args.get("status", "").strip().lower()
    offer_type = request.args.get("offer_type", "").strip().lower()
    search = request.args.get("search", "").strip()[:100]
    if locality:
        query = query.filter(DevelopmentProject.locality.ilike(f"%{locality}%"))
    if status in {"under_construction", "ready", "new_launch", "pre_launch", "completed", "unknown"}:
        query = query.filter_by(project_status=status)
    if search:
        term = f"%{search}%"
        query = query.filter(or_(
            DevelopmentProject.name.ilike(term),
            DevelopmentProject.developer_name.ilike(term),
            DevelopmentProject.locality.ilike(term),
            DevelopmentProject.rera_number.ilike(term),
        ))
    if offer_type in {"sale", "rent", "prebooking"}:
        query = query.join(ProjectOffer).filter(
            ProjectOffer.active.is_(True), ProjectOffer.offer_type == offer_type
        ).distinct()
    result = query.order_by(DevelopmentProject.updated_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "projects": [item.to_dict() for item in result.items],
        "total": result.total, "pages": result.pages,
        "current_page": result.page, "has_next": result.has_next,
    })


@project_directory_bp.route("/stats", methods=["GET"])
def project_stats():
    projects = DevelopmentProject.query.filter_by(active=True)
    offers = ProjectOffer.query.filter_by(active=True)
    fresh_after = datetime.utcnow() - timedelta(days=AVAILABILITY_MAX_AGE_DAYS)
    fresh_confirmed = offers.filter(
        ProjectOffer.availability_status.in_(["available", "unavailable"]),
        ProjectOffer.availability_checked_at.isnot(None),
        ProjectOffer.availability_checked_at >= fresh_after,
    )
    return jsonify({
        "projects": projects.count(),
        "under_construction": projects.filter_by(project_status="under_construction").count(),
        "new_launches": projects.filter(DevelopmentProject.project_status.in_(["new_launch", "pre_launch"])).count(),
        "sale_offers": offers.filter_by(offer_type="sale").count(),
        "rental_offers": offers.filter_by(offer_type="rent").count(),
        "prebooking_offers": offers.filter_by(offer_type="prebooking").count(),
        "availability_confirmed": fresh_confirmed.count(),
        "availability_max_age_days": AVAILABILITY_MAX_AGE_DAYS,
    })
