"""AIZAD Pune project intelligence: provenance-first project and availability records."""
import hmac
import math
import os
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import Index, UniqueConstraint

from . import db

market_bp = Blueprint("market_intelligence", __name__)


class RealEstateProject(db.Model):
    __tablename__ = "real_estate_projects"
    __table_args__ = (
        UniqueConstraint("source_key", "external_id", name="uq_project_source_external"),
        Index("ix_projects_city_locality", "city", "locality"),
        Index("ix_projects_availability", "availability_status", "listing_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    source_key = db.Column(db.String(80), nullable=False)
    external_id = db.Column(db.String(120), nullable=False)
    name = db.Column(db.String(220), nullable=False)
    developer = db.Column(db.String(180))
    rera_number = db.Column(db.String(80), index=True)
    city = db.Column(db.String(100), nullable=False, default="Pune")
    locality = db.Column(db.String(140), nullable=False)
    project_status = db.Column(db.String(30), nullable=False, default="unknown")
    listing_type = db.Column(db.String(20), nullable=False, default="project")
    availability_status = db.Column(db.String(30), nullable=False, default="unverified")
    property_types = db.Column(db.String(180))
    configurations = db.Column(db.String(180))
    price_min = db.Column(db.Numeric(14, 2))
    price_max = db.Column(db.Numeric(14, 2))
    monthly_rent_min = db.Column(db.Numeric(12, 2))
    monthly_rent_max = db.Column(db.Numeric(12, 2))
    possession_date = db.Column(db.Date)
    registered_on = db.Column(db.Date)
    source_name = db.Column(db.String(120), nullable=False)
    source_url = db.Column(db.String(1000), nullable=False)
    source_checked_at = db.Column(db.DateTime, nullable=False)
    verification_status = db.Column(db.String(30), nullable=False, default="source_listed")
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "developer": self.developer,
            "rera_number": self.rera_number, "city": self.city, "locality": self.locality,
            "project_status": self.project_status, "listing_type": self.listing_type,
            "availability_status": self.availability_status,
            "property_types": self.property_types, "configurations": self.configurations,
            "price_min": float(self.price_min) if self.price_min is not None else None,
            "price_max": float(self.price_max) if self.price_max is not None else None,
            "monthly_rent_min": float(self.monthly_rent_min) if self.monthly_rent_min is not None else None,
            "monthly_rent_max": float(self.monthly_rent_max) if self.monthly_rent_max is not None else None,
            "possession_date": self.possession_date.isoformat() if self.possession_date else None,
            "registered_on": self.registered_on.isoformat() if self.registered_on else None,
            "source": {"name": self.source_name, "url": self.source_url,
                       "checked_at": self.source_checked_at.isoformat()},
            "verification_status": self.verification_status, "notes": self.notes,
        }


def _date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def _validate(row):
    required = ("source_key", "external_id", "name", "locality", "source_name", "source_url")
    if any(not isinstance(row.get(k), str) or not row[k].strip() for k in required):
        raise ValueError("source_key, external_id, name, locality, source_name and source_url are required text fields")
    if len(row["source_url"]) > 1000 or not row["source_url"].startswith("https://"):
        raise ValueError("source_url must be an HTTPS URL up to 1,000 characters")
    if row.get("city", "Pune") != "Pune":
        raise ValueError("city must be Pune; PCMC and metro localities are stored under the Pune metro umbrella")
    limits = {"source_key": 80, "external_id": 120, "name": 220, "locality": 140,
              "source_name": 120, "developer": 180, "rera_number": 80}
    for key, limit in limits.items():
        if key in row and len(str(row[key])) > limit:
            raise ValueError(f"{key} exceeds {limit} characters")
    allowed = {
        "project_status": {"unknown", "registered", "ongoing", "completed", "stalled"},
        "listing_type": {"project", "sale", "rent", "prebooking"},
        "availability_status": {"unverified", "available", "limited", "not_available"},
        "verification_status": {"source_listed", "rera_checked", "availability_confirmed", "stale"},
    }
    for key, values in allowed.items():
        if row.get(key) is not None and row[key] not in values:
            raise ValueError(f"{key} must be one of: {', '.join(sorted(values))}")
    for key in ("price_min", "price_max", "monthly_rent_min", "monthly_rent_max"):
        value = row.get(key)
        if value not in (None, ""):
            try:
                number = float(value)
                if isinstance(value, bool) or not math.isfinite(number) or number < 0:
                    raise ValueError()
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{key} must be a finite non-negative number")


@market_bp.get("/projects")
def list_projects():
    page = min(max(request.args.get("page", 1, type=int) or 1, 1), 100000)
    per_page = min(max(request.args.get("per_page", 20, type=int) or 20, 1), 100)
    q = RealEstateProject.query.filter_by(city="Pune")
    for key in ("locality", "listing_type", "project_status", "availability_status"):
        value = request.args.get(key)
        if value:
            q = q.filter(getattr(RealEstateProject, key) == value[:180])
    search = request.args.get("search")
    if search:
        term = "%" + search[:100].replace("%", "\\%").replace("_", "\\_") + "%"
        q = q.filter(db.or_(RealEstateProject.name.ilike(term), RealEstateProject.locality.ilike(term),
                            RealEstateProject.developer.ilike(term), RealEstateProject.rera_number.ilike(term)))
    pag = q.order_by(RealEstateProject.updated_at.desc(), RealEstateProject.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False)
    return jsonify({"projects": [p.to_dict() for p in pag.items], "total": pag.total,
                    "page": pag.page, "pages": pag.pages})


@market_bp.get("/projects/stats")
def project_stats():
    rows = RealEstateProject.query.filter_by(city="Pune").all()
    return jsonify({
        "total_project_records": len(rows),
        "registered_or_ongoing": sum(p.project_status in {"registered", "ongoing"} for p in rows),
        "sale_records": sum(p.listing_type == "sale" for p in rows),
        "rental_records": sum(p.listing_type == "rent" for p in rows),
        "prebooking_records": sum(p.listing_type == "prebooking" for p in rows),
        "availability_unverified": sum(p.availability_status == "unverified" for p in rows),
        "message": "Project registration does not prove that a unit is currently available."
    })


@market_bp.post("/ingest")
def ingest_projects():
    expected = os.getenv("AIZAD_INGEST_API_KEY", "")
    supplied = request.headers.get("X-AIZAD-INGEST-KEY", "")
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        return jsonify({"message": "Not authorized"}), 401
    payload = request.get_json(silent=True)
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list) or not records or len(records) > 500:
        return jsonify({"message": "records must be a non-empty array of at most 500 objects"}), 400
    inserted = updated = 0
    errors = []
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for index, row in enumerate(records):
        try:
            if not isinstance(row, dict):
                raise ValueError("each record must be an object")
            _validate(row)
            item = RealEstateProject.query.filter_by(
                source_key=row["source_key"], external_id=row["external_id"]).first()
            if item is None:
                item = RealEstateProject(source_key=row["source_key"], external_id=row["external_id"],
                                         source_checked_at=now, source_name=row["source_name"],
                                         source_url=row["source_url"], name=row["name"],
                                         locality=row["locality"])
                db.session.add(item)
                inserted += 1
            else:
                updated += 1
            for key in ("name", "developer", "rera_number", "city", "locality", "project_status",
                        "listing_type", "availability_status", "property_types", "configurations",
                        "price_min", "price_max", "monthly_rent_min", "monthly_rent_max",
                        "source_name", "source_url", "verification_status", "notes"):
                if key in row:
                    setattr(item, key, row[key] or None if key not in {"name", "city", "locality"} else row[key])
            if "possession_date" in row:
                item.possession_date = _date(row["possession_date"])
            if "registered_on" in row:
                item.registered_on = _date(row["registered_on"])
            item.source_checked_at = now
        except (ValueError, TypeError, OverflowError) as exc:
            errors.append({"index": index, "error": str(exc)})
    if errors:
        db.session.rollback()
        return jsonify({"message": "No records were written; correct invalid rows and retry.",
                        "errors": errors[:50], "error_count": len(errors)}), 400
    db.session.commit()
    return jsonify({"inserted": inserted, "updated": updated, "total_received": len(records)}), 200
