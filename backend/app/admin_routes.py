import json
import os
import tempfile
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from . import db, limiter
from .models import User, Property, PropertyReport, ModerationAuditLog
from .project_data_models import ProjectDataSource, ProjectIngestionRun, ProjectPartnerSubmission, PartnerNotificationOutbox
from .project_data_ingestion import ingest_projects_csv
from datetime import datetime, timedelta
from urllib.parse import urlparse

admin_bp = Blueprint("admin", __name__)


def _require_admin():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or user.role != "admin":
        return None
    return user


@admin_bp.route("/reports", methods=["GET"])
@jwt_required()
@limiter.limit("60 per minute")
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
@limiter.limit("30 per minute")
def update_report(report_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"message": "Admin access required"}), 403
    report = db.get_or_404(PropertyReport, report_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("status") not in ("reviewed", "dismissed"):
        return jsonify({"message": "Status must be reviewed or dismissed"}), 400
    before = {"status": report.status}
    report.status = data["status"]
    db.session.add(ModerationAuditLog(
        actor_id=admin.id, action="report_status_changed", entity_type="property_report",
        entity_id=report.id, before_data=json.dumps(before),
        after_data=json.dumps({"status": report.status}),
    ))
    db.session.commit()
    return jsonify({"message": "Report updated", "report": report.to_dict()})


@admin_bp.route("/properties/<int:property_id>/moderation", methods=["PATCH"])
@jwt_required()
@limiter.limit("30 per minute")
def moderate_property(property_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"message": "Admin access required"}), 403
    listing = db.get_or_404(Property, property_id)
    data = request.get_json(silent=True)
    allowed = {"is_available", "is_verified", "is_featured"}
    if not isinstance(data, dict) or not data or set(data) - allowed:
        return jsonify({"message": "Provide only is_available, is_verified, or is_featured"}), 400
    if any(not isinstance(value, bool) for value in data.values()):
        return jsonify({"message": "Moderation values must be boolean"}), 400
    before = {field: getattr(listing, field) for field in data}
    for field, value in data.items():
        setattr(listing, field, value)
    after = {field: getattr(listing, field) for field in data}
    db.session.add(ModerationAuditLog(
        actor_id=admin.id, action="property_moderated", entity_type="property",
        entity_id=listing.id, before_data=json.dumps(before), after_data=json.dumps(after),
    ))
    db.session.commit()
    return jsonify({"message": "Property moderation updated", "property": listing.to_dict(include_owner=True)})


@admin_bp.route("/audit-logs", methods=["GET"])
@jwt_required()
@limiter.limit("60 per minute")
def list_audit_logs():
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", 25, type=int) or 25, 1), 100)
    pagination = ModerationAuditLog.query.order_by(
        ModerationAuditLog.created_at.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "logs": [row.to_dict() for row in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "pages": pagination.pages,
    })


@admin_bp.route("/project-sources", methods=["GET"])
@jwt_required()
@limiter.limit("60 per minute")
def list_project_sources():
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    status = request.args.get("status", "all")
    if status not in ("all", "pending", "approved", "rejected"):
        return jsonify({"message": "Invalid approval status"}), 400
    query = ProjectDataSource.query
    if status != "all":
        query = query.filter_by(approval_status=status)
    sources = query.order_by(ProjectDataSource.created_at.desc()).limit(200).all()
    return jsonify({"sources": [source.to_dict() for source in sources], "total": len(sources)})


@admin_bp.route("/project-ingestion-runs", methods=["GET"])
@jwt_required()
@limiter.limit("60 per minute")
def list_project_ingestion_runs():
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", 20, type=int) or 20, 1), 100)
    source_id = request.args.get("source_id", type=int)
    query = ProjectIngestionRun.query
    if source_id is not None:
        query = query.filter_by(source_id=source_id)
    pagination = query.order_by(ProjectIngestionRun.started_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    runs = []
    for run in pagination.items:
        try:
            errors = json.loads(run.errors_json or "[]")
        except (TypeError, ValueError):
            errors = []
        runs.append({
            "id": run.id,
            "source_id": run.source_id,
            "source_name": run.source.name if run.source else None,
            "file_name": run.file_name,
            "status": run.status,
            "rows_seen": run.rows_seen,
            "projects_created": run.projects_created,
            "projects_updated": run.projects_updated,
            "offers_created": run.offers_created,
            "offers_updated": run.offers_updated,
            "errors": errors[:20],
            "started_at": run.started_at.isoformat() + "Z",
            "finished_at": run.finished_at.isoformat() + "Z" if run.finished_at else None,
        })
    return jsonify({
        "runs": runs,
        "total": pagination.total,
        "page": pagination.page,
        "pages": pagination.pages,
    })


@admin_bp.route("/project-sources", methods=["POST"])
@jwt_required()
@limiter.limit("20 per minute")
def register_project_source():
    admin = _require_admin()
    if not admin:
        return jsonify({"message": "Admin access required"}), 403
    data = request.get_json(silent=True)
    allowed = {"code", "name", "source_type", "base_url"}
    if not isinstance(data, dict) or set(data) - allowed:
        return jsonify({"message": "Provide code, name, source_type, and optional base_url only"}), 400
    code = data.get("code")
    name = data.get("name")
    source_type = data.get("source_type")
    base_url = data.get("base_url", "")
    if not all(isinstance(value, str) for value in (code, name, source_type, base_url)):
        return jsonify({"message": "Source fields must be text"}), 400
    code, name, source_type, base_url = code.strip().lower(), name.strip(), source_type.strip().lower(), base_url.strip()
    if not code or len(code) > 80 or not all(ch.isalnum() or ch in "-_" for ch in code):
        return jsonify({"message": "Code must be 1-80 characters using letters, numbers, hyphens, or underscores"}), 400
    if not name or len(name) > 160:
        return jsonify({"message": "Name must be 1-160 characters"}), 400
    if source_type not in {"maharera", "developer", "owner", "partner", "portal"}:
        return jsonify({"message": "Invalid source_type"}), 400
    if base_url:
        parsed = urlparse(base_url)
        if (len(base_url) > 2048 or parsed.scheme not in {"http", "https"}
                or not parsed.hostname or parsed.username is not None or parsed.password is not None):
            return jsonify({
                "message": "base_url must be an absolute http(s) URL up to 2,048 characters without embedded credentials"
            }), 400
    if ProjectDataSource.query.filter_by(code=code).first():
        return jsonify({"message": "A source with this code already exists"}), 409
    source = ProjectDataSource(
        code=code, name=name, source_type=source_type, base_url=base_url or None,
        terms_reviewed=False, enabled=False, approval_status="pending",
    )
    db.session.add(source)
    db.session.flush()
    db.session.add(ModerationAuditLog(
        actor_id=admin.id, action="project_source_registered",
        entity_type="project_data_source", entity_id=source.id,
        before_data=None,
        after_data=json.dumps({"code": source.code, "source_type": source.source_type,
                               "approval_status": source.approval_status, "enabled": source.enabled}),
    ))
    db.session.commit()
    return jsonify({"message": "Project data source registered and held for review",
                    "source": source.to_dict()}), 201


@admin_bp.route("/project-sources/<int:source_id>/terms-review", methods=["PATCH"])
@jwt_required()
@limiter.limit("30 per minute")
def review_project_source_terms(source_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"message": "Admin access required"}), 403
    source = db.get_or_404(ProjectDataSource, source_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) - {"reviewed", "note"}:
        return jsonify({"message": "Provide reviewed and optional note only"}), 400
    reviewed = data.get("reviewed")
    note = data.get("note", "")
    if not isinstance(reviewed, bool) or not isinstance(note, str) or len(note) > 500:
        return jsonify({"message": "reviewed must be boolean and note must be at most 500 characters"}), 400
    before = {"terms_reviewed": source.terms_reviewed, "enabled": source.enabled,
              "approval_status": source.approval_status}
    source.terms_reviewed = reviewed
    if not reviewed:
        source.enabled = False
        source.approval_status = "pending"
    else:
        # Terms review is a prerequisite, not approval. A pending source must
        # remain disabled until the separate approval action is completed.
        source.enabled = source.approval_status == "approved"
    db.session.add(ModerationAuditLog(
        actor_id=admin.id, action="project_source_terms_reviewed" if reviewed else "project_source_terms_review_revoked",
        entity_type="project_data_source", entity_id=source.id,
        before_data=json.dumps(before),
        after_data=json.dumps({"terms_reviewed": source.terms_reviewed,
                               "enabled": source.enabled, "approval_status": source.approval_status,
                               "note": note.strip() or None}),
    ))
    db.session.commit()
    return jsonify({"message": "Source terms review state updated", "source": source.to_dict()})


@admin_bp.route("/project-sources/<int:source_id>/ingest-csv", methods=["POST"])
@jwt_required()
@limiter.limit("10 per hour")
def upload_project_source_csv(source_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"message": "Admin access required"}), 403

    source = db.get_or_404(ProjectDataSource, source_id)
    if not source.enabled or not source.terms_reviewed or source.approval_status != "approved":
        return jsonify({"message": "Source must have reviewed terms and admin approval before ingestion"}), 409

    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"message": "Choose a CSV file"}), 400
    filename = os.path.basename(uploaded.filename.replace("\\", "/"))
    if not filename.lower().endswith(".csv"):
        return jsonify({"message": "Only .csv files are accepted"}), 400

    raw = uploaded.stream.read(2 * 1024 * 1024 + 1)
    if not raw or len(raw) > 2 * 1024 * 1024:
        return jsonify({"message": "CSV must be between 1 byte and 2 MB"}), 400
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return jsonify({"message": "CSV must use UTF-8 encoding"}), 400
    if "\x00" in decoded:
        return jsonify({"message": "CSV contains invalid binary data"}), 400

    dry_run_value = request.form.get("dry_run", "true").strip().lower()
    if dry_run_value not in {"true", "false"}:
        return jsonify({"message": "dry_run must be true or false"}), 400
    dry_run = dry_run_value == "true"

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".csv", prefix="aizad-import-", delete=False) as handle:
            handle.write(raw)
            temp_path = handle.name
        result = ingest_projects_csv(temp_path, source.code, dry_run=dry_run)
        if not dry_run and result.get("run_id"):
            ingestion_run = db.session.get(ProjectIngestionRun, result["run_id"])
            if ingestion_run:
                ingestion_run.file_name = filename[:255]
                db.session.commit()
    except (ValueError, OSError) as exc:
        return jsonify({"message": str(exc)[:500]}), 400
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)

    db.session.add(ModerationAuditLog(
        actor_id=admin.id,
        action="project_csv_dry_run" if dry_run else "project_csv_ingested",
        entity_type="project_data_source",
        entity_id=source.id,
        before_data=None,
        after_data=json.dumps({
            "file_name": filename,
            "status": result.get("status"),
            "rows_seen": result.get("rows_seen", 0),
            "errors": len(result.get("errors", [])),
            "dry_run": dry_run,
        }),
    ))
    db.session.commit()
    return jsonify({"message": "CSV validation preview complete" if dry_run else "CSV ingestion complete",
                    "result": result}), 200


@admin_bp.route("/project-sources/<int:source_id>/approval", methods=["PATCH"])
@jwt_required()
@limiter.limit("30 per minute")
def review_project_source(source_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"message": "Admin access required"}), 403
    source = db.get_or_404(ProjectDataSource, source_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) - {"status", "note"}:
        return jsonify({"message": "Provide status and optional note only"}), 400
    status = data.get("status")
    note = data.get("note", "")
    if status not in ("approved", "rejected"):
        return jsonify({"message": "Status must be approved or rejected"}), 400
    if not isinstance(note, str) or len(note) > 500:
        return jsonify({"message": "Note must be text of at most 500 characters"}), 400
    if status == "approved" and not source.terms_reviewed:
        return jsonify({"message": "Data-use terms must be reviewed before approval"}), 409
    before = {
        "approval_status": source.approval_status,
        "terms_reviewed": source.terms_reviewed,
        "enabled": source.enabled,
        "reviewed_by": source.reviewed_by,
        "reviewed_at": source.reviewed_at.isoformat() + "Z" if source.reviewed_at else None,
        "review_note": source.review_note,
    }
    source.approval_status = status
    source.enabled = status == "approved"
    source.reviewed_by = admin.id
    source.reviewed_at = datetime.utcnow()
    source.review_note = note.strip() or None
    db.session.add(ModerationAuditLog(
        actor_id=admin.id, action="project_source_" + status,
        entity_type="project_data_source", entity_id=source.id,
        before_data=json.dumps(before),
        after_data=json.dumps({
            "approval_status": source.approval_status,
            "terms_reviewed": source.terms_reviewed,
            "enabled": source.enabled,
            "reviewed_by": source.reviewed_by,
            "reviewed_at": source.reviewed_at.isoformat() + "Z" if source.reviewed_at else None,
            "review_note": source.review_note,
        }),
    ))
    db.session.commit()
    return jsonify({"message": "Project data source review saved", "source": source.to_dict()})



@admin_bp.route("/partner-submissions", methods=["GET"])
@jwt_required()
@limiter.limit("60 per minute")
def list_partner_submissions():
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    status = request.args.get("status", "pending")
    if status not in {"pending", "reviewed", "rejected", "all"}:
        return jsonify({"message": "Invalid submission status"}), 400
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", 20, type=int) or 20, 1), 100)
    query = ProjectPartnerSubmission.query
    if status != "all":
        query = query.filter_by(status=status)
    result = query.order_by(ProjectPartnerSubmission.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "submissions": [item.to_admin_dict() for item in result.items],
        "total": result.total, "page": result.page, "pages": result.pages,
    })


@admin_bp.route("/partner-submissions/<int:submission_id>/notify", methods=["POST"])
@jwt_required()
@limiter.limit("10 per minute")
def retry_partner_submission_notification(submission_id):
    if not _require_admin():
        return jsonify({"message": "Admin access required"}), 403
    submission = db.get_or_404(ProjectPartnerSubmission, submission_id)
    event = PartnerNotificationOutbox.query.filter_by(
        submission_id=submission.id,
        event_type="partner_submission_received",
    ).first()
    now = datetime.utcnow()
    if event is not None and event.status == "sent":
        return jsonify({"message": "Notification was already sent"}), 409
    if (event is not None and event.status == "sending"
            and event.locked_at is not None
            and event.locked_at >= now - timedelta(minutes=15)):
        return jsonify({"message": "Notification delivery is already in progress"}), 409

    if event is None:
        event = PartnerNotificationOutbox(submission_id=submission.id)
        db.session.add(event)
    else:
        # An explicit admin retry starts a fresh bounded retry cycle.
        event.status = "pending"
        event.attempt_count = 0
        event.available_at = now
        event.locked_at = None
        event.locked_by = None
        event.last_error = None
    submission.notification_status = "pending"
    submission.notification_error = None
    db.session.commit()
    return jsonify({
        "message": "Partner notification queued for background delivery",
        "notification_status": "pending",
    }), 202


@admin_bp.route("/partner-submissions/<int:submission_id>", methods=["PATCH"])
@jwt_required()
@limiter.limit("30 per minute")
def review_partner_submission(submission_id):
    admin = _require_admin()
    if not admin:
        return jsonify({"message": "Admin access required"}), 403
    submission = db.get_or_404(ProjectPartnerSubmission, submission_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) - {"status", "note"}:
        return jsonify({"message": "Provide status and optional note only"}), 400
    status = data.get("status")
    note = data.get("note", "")
    if status not in {"reviewed", "rejected"}:
        return jsonify({"message": "Status must be reviewed or rejected"}), 400
    if not isinstance(note, str) or len(note) > 500:
        return jsonify({"message": "Note must be text of at most 500 characters"}), 400
    before = {
        "status": submission.status,
        "review_note": submission.review_note,
        "reviewed_by": submission.reviewed_by,
        "reviewed_at": submission.reviewed_at.isoformat() + "Z" if submission.reviewed_at else None,
    }
    submission.status = status
    submission.review_note = note.strip() or None
    submission.reviewed_by = admin.id
    submission.reviewed_at = datetime.utcnow()
    after = {
        "status": submission.status,
        "review_note": submission.review_note,
        "reviewed_by": submission.reviewed_by,
        "reviewed_at": submission.reviewed_at.isoformat() + "Z",
    }
    db.session.add(ModerationAuditLog(
        actor_id=admin.id,
        action="partner_submission_" + status,
        entity_type="project_partner_submission",
        entity_id=submission.id,
        before_data=json.dumps(before),
        after_data=json.dumps(after),
    ))
    db.session.commit()
    return jsonify({
        "message": "Partner submission review saved",
        "submission": submission.to_admin_dict(),
    })
