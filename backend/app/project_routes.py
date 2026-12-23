"""Public read-only API for AIZAD's Pune Metro project directory."""
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, request
from sqlalchemy import or_
from urllib.parse import urlparse
from . import db, limiter
from .project_data_models import AVAILABILITY_MAX_AGE_DAYS, DevelopmentProject, ProjectDataSource, ProjectOffer, ProjectPartnerSubmission
from .partner_notifications import send_partner_submission_notification

project_directory_bp = Blueprint("project_directory", __name__)


@project_directory_bp.route("/", methods=["GET"])
def list_projects():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", 12, type=int) or 12, 1), 50)
    query = DevelopmentProject.query.join(ProjectDataSource).filter(
        DevelopmentProject.active.is_(True), ProjectDataSource.enabled.is_(True),
        ProjectDataSource.terms_reviewed.is_(True), ProjectDataSource.approval_status == "approved",
    )
    locality = request.args.get("locality", "").strip()[:160]
    status = request.args.get("status", "").strip().lower()
    offer_type = request.args.get("offer_type", "").strip().lower()
    search = request.args.get("search", "").strip()[:100]
    if locality:
        query = query.filter(DevelopmentProject.locality.ilike(f"%{locality}%"))
    if status in {"under_construction", "ready", "new_launch", "pre_launch", "completed", "unknown"}:
        query = query.filter(DevelopmentProject.project_status == status)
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
            ProjectOffer.active.is_(True),
            ProjectOffer.source_id == DevelopmentProject.source_id,
            ProjectOffer.offer_type == offer_type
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
    projects = DevelopmentProject.query.join(ProjectDataSource).filter(
        DevelopmentProject.active.is_(True), ProjectDataSource.enabled.is_(True),
        ProjectDataSource.terms_reviewed.is_(True), ProjectDataSource.approval_status == "approved",
    )
    offers = ProjectOffer.query.join(
        DevelopmentProject, ProjectOffer.project_id == DevelopmentProject.id
    ).join(
        ProjectDataSource, DevelopmentProject.source_id == ProjectDataSource.id
    ).filter(
        ProjectOffer.active.is_(True), DevelopmentProject.active.is_(True),
        ProjectOffer.source_id == DevelopmentProject.source_id,
        ProjectDataSource.enabled.is_(True), ProjectDataSource.terms_reviewed.is_(True),
        ProjectDataSource.approval_status == "approved",
    )
    fresh_after = datetime.utcnow() - timedelta(days=AVAILABILITY_MAX_AGE_DAYS)
    fresh_confirmed = offers.filter(
        ProjectOffer.availability_status.in_(["available", "unavailable"]),
        ProjectOffer.availability_checked_at.isnot(None),
        ProjectOffer.availability_checked_at >= fresh_after,
    )
    return jsonify({
        "projects": projects.count(),
        "under_construction": projects.filter(DevelopmentProject.project_status == "under_construction").count(),
        "new_launches": projects.filter(DevelopmentProject.project_status.in_(["new_launch", "pre_launch"])).count(),
        "sale_offers": offers.filter(ProjectOffer.offer_type == "sale").count(),
        "rental_offers": offers.filter(ProjectOffer.offer_type == "rent").count(),
        "prebooking_offers": offers.filter(ProjectOffer.offer_type == "prebooking").count(),
        "availability_confirmed": fresh_confirmed.count(),
        "availability_max_age_days": AVAILABILITY_MAX_AGE_DAYS,
    })



@project_directory_bp.route("/partner-submissions", methods=["POST"])
@limiter.limit("5 per hour")
def submit_partner_project():
    data = request.get_json(silent=True)
    allowed = {
        "contact_name", "organisation", "email", "phone", "project_name",
        "locality", "rera_number", "project_url", "message",
        "confirms_authority", "confirms_data_rights",
    }
    if not isinstance(data, dict) or set(data) - allowed:
        return jsonify({"message": "Provide valid partner and project fields only"}), 400

    required = ("contact_name", "organisation", "email", "project_name", "locality")
    values = {}
    limits = {
        "contact_name": 160, "organisation": 180, "email": 254,
        "phone": 30, "project_name": 220, "locality": 160,
        "rera_number": 100, "project_url": 2048, "message": 2000,
    }
    for field, maximum in limits.items():
        value = data.get(field, "")
        if value is None and field not in required:
            value = ""
        if not isinstance(value, str):
            return jsonify({"message": field + " must be text"}), 400
        value = value.strip()
        if field in required and not value:
            return jsonify({"message": field + " is required"}), 400
        if len(value) > maximum:
            return jsonify({"message": field + " is too long"}), 400
        values[field] = value or None

    email = values["email"]
    if email.count("@") != 1 or any(ch.isspace() for ch in email) or "." not in email.rsplit("@", 1)[1]:
        return jsonify({"message": "Provide a valid email address"}), 400
    if values["project_url"]:
        parsed = urlparse(values["project_url"])
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None):
            return jsonify({"message": "project_url must be an absolute http(s) URL without embedded credentials"}), 400

    if data.get("confirms_authority") is not True or data.get("confirms_data_rights") is not True:
        return jsonify({"message": "You must confirm authority to submit and rights to share the supplied information"}), 400

    submission = ProjectPartnerSubmission(
        **values,
        confirms_authority=True,
        confirms_data_rights=True,
        status="pending",
    )
    db.session.add(submission)
    db.session.commit()

    # Persist the submission first. A mail outage must never lose the partner's data.
    notification_status, notification_error = send_partner_submission_notification(submission)
    submission.notification_status = notification_status
    submission.notification_attempted_at = datetime.utcnow()
    submission.notification_error = notification_error
    db.session.commit()

    return jsonify({
        "message": "Submission received for AIZAD review. It is not yet published or verified.",
        "submission_id": submission.id,
        "status": submission.status,
    }), 201
