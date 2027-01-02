"""Sourced project directory, distinct from user-created property listings."""
from datetime import datetime, timedelta
from . import db

# Inventory is considered current only for seven days after a direct check.
AVAILABILITY_MAX_AGE_DAYS = 7


class ProjectDataSource(db.Model):
    __tablename__ = "project_data_sources"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(80), nullable=False, unique=True)
    name = db.Column(db.String(160), nullable=False)
    source_type = db.Column(db.String(30), nullable=False)
    base_url = db.Column(db.String(2048))
    terms_reviewed = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    enabled = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    approval_status = db.Column(db.String(20), nullable=False, default="pending", server_default="pending")
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime)
    review_note = db.Column(db.String(500))
    reviewer = db.relationship("User", foreign_keys=[reviewed_by])
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id, "code": self.code, "name": self.name,
            "source_type": self.source_type, "base_url": self.base_url,
            "terms_reviewed": self.terms_reviewed, "enabled": self.enabled,
            "approval_status": self.approval_status,
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.reviewed_at.isoformat() + "Z" if self.reviewed_at else None,
            "review_note": self.review_note,
            "created_at": self.created_at.isoformat() + "Z",
            "updated_at": self.updated_at.isoformat() + "Z",
        }


class DevelopmentProject(db.Model):
    __tablename__ = "development_projects"
    __table_args__ = (
        db.UniqueConstraint("source_id", "external_id", name="uq_development_project_source_external"),
        db.Index("ix_development_projects_locality_status", "locality", "project_status"),
        db.Index("ix_development_projects_rera", "rera_number"),
    )
    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey("project_data_sources.id", ondelete="RESTRICT"), nullable=False)
    external_id = db.Column(db.String(160), nullable=False)
    name = db.Column(db.String(220), nullable=False)
    developer_name = db.Column(db.String(220))
    rera_number = db.Column(db.String(100))
    rera_status = db.Column(db.String(30), nullable=False, default="unknown", server_default="unknown")
    project_status = db.Column(db.String(30), nullable=False, default="unknown", server_default="unknown")
    locality = db.Column(db.String(160), nullable=False)
    city = db.Column(db.String(100), nullable=False, default="Pune", server_default="Pune")
    region = db.Column(db.String(80), nullable=False, default="Pune Metro", server_default="Pune Metro")
    address = db.Column(db.String(500))
    property_types = db.Column(db.String(300))
    possession_date = db.Column(db.Date)
    description = db.Column(db.Text)
    source_url = db.Column(db.String(2048), nullable=False)
    source_checked_at = db.Column(db.DateTime)
    active = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    source = db.relationship("ProjectDataSource")
    offers = db.relationship("ProjectOffer", back_populates="project", cascade="all, delete-orphan", lazy=True)

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "developer_name": self.developer_name,
            "rera_number": self.rera_number, "rera_status": self.rera_status,
            "project_status": self.project_status, "locality": self.locality,
            "city": self.city, "region": self.region, "address": self.address,
            "property_types": self.property_types,
            "possession_date": self.possession_date.isoformat() if self.possession_date else None,
            "description": self.description, "source_url": self.source_url,
            "source_name": self.source.name if self.source else None,
            "source_checked_at": self.source_checked_at.isoformat() + "Z" if self.source_checked_at else None,
            "offers": [
                offer.to_dict() for offer in self.offers
                if offer.active and offer.source_id == self.source_id
                and offer.source and offer.source.enabled
                and offer.source.terms_reviewed
                and offer.source.approval_status == "approved"
            ],
        }


class ProjectOffer(db.Model):
    __tablename__ = "project_offers"
    __table_args__ = (
        db.UniqueConstraint("project_id", "source_id", "offer_type", "configuration", name="uq_project_offer_source_config"),
        db.Index("ix_project_offers_type_availability", "offer_type", "availability_status"),
        db.Index("ix_project_offers_project_active", "project_id", "active"),
    )
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("development_projects.id", ondelete="CASCADE"), nullable=False)
    offer_type = db.Column(db.String(20), nullable=False)
    configuration = db.Column(db.String(80), nullable=False, default="unspecified", server_default="unspecified")
    area_sqft = db.Column(db.Integer)
    price_min = db.Column(db.BigInteger)
    price_max = db.Column(db.BigInteger)
    monthly_rent = db.Column(db.Integer)
    deposit = db.Column(db.Integer)
    availability_status = db.Column(db.String(24), nullable=False, default="unknown", server_default="unknown")
    availability_note = db.Column(db.String(500))
    source_id = db.Column(db.Integer, db.ForeignKey("project_data_sources.id", ondelete="RESTRICT"), nullable=False)
    source_url = db.Column(db.String(2048), nullable=False)
    source_imported_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    availability_checked_at = db.Column(db.DateTime)
    active = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    project = db.relationship("DevelopmentProject", back_populates="offers")
    source = db.relationship("ProjectDataSource")

    def availability_is_stale(self, now=None):
        checked = self.availability_checked_at
        if checked is None:
            return True
        # Database timestamps are stored as naive UTC values in this project.
        now = now or datetime.utcnow()
        return checked < now - timedelta(days=AVAILABILITY_MAX_AGE_DAYS)

    def to_dict(self):
        stale = self.availability_is_stale()
        return {
            "id": self.id, "offer_type": self.offer_type, "configuration": self.configuration,
            "area_sqft": self.area_sqft, "price_min": self.price_min, "price_max": self.price_max,
            "monthly_rent": self.monthly_rent, "deposit": self.deposit,
            # Never present an old positive/negative check as current availability.
            "availability_status": "unknown" if stale else self.availability_status,
            "reported_availability_status": self.availability_status,
            "availability_is_stale": stale,
            "availability_note": self.availability_note,
            "source_url": self.source_url, "source_name": self.source.name if self.source else None,
            "source_imported_at": self.source_imported_at.isoformat() + "Z",
            "availability_checked_at": self.availability_checked_at.isoformat() + "Z" if self.availability_checked_at else None,
        }


class ProjectIngestionRun(db.Model):
    __tablename__ = "project_ingestion_runs"
    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey("project_data_sources.id", ondelete="RESTRICT"), nullable=False)
    file_name = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(24), nullable=False)
    rows_seen = db.Column(db.Integer, nullable=False, default=0)
    projects_created = db.Column(db.Integer, nullable=False, default=0)
    projects_updated = db.Column(db.Integer, nullable=False, default=0)
    offers_created = db.Column(db.Integer, nullable=False, default=0)
    offers_updated = db.Column(db.Integer, nullable=False, default=0)
    errors_json = db.Column(db.Text)
    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime)
    source = db.relationship("ProjectDataSource")



class ProjectPartnerSubmission(db.Model):
    """Private intake record; never appears in the public project directory."""
    __tablename__ = "project_partner_submissions"
    id = db.Column(db.Integer, primary_key=True)
    contact_name = db.Column(db.String(160), nullable=False)
    organisation = db.Column(db.String(180), nullable=False)
    email = db.Column(db.String(254), nullable=False, index=True)
    phone = db.Column(db.String(30))
    project_name = db.Column(db.String(220), nullable=False)
    locality = db.Column(db.String(160), nullable=False)
    rera_number = db.Column(db.String(100))
    project_url = db.Column(db.String(2048))
    message = db.Column(db.String(2000))
    confirms_authority = db.Column(db.Boolean, nullable=False)
    confirms_data_rights = db.Column(db.Boolean, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending", server_default="pending", index=True)
    notification_status = db.Column(db.String(20), nullable=False, default="pending", server_default="pending")
    notification_attempted_at = db.Column(db.DateTime)
    notification_error = db.Column(db.String(300))
    review_note = db.Column(db.String(500))
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def to_admin_dict(self):
        return {
            "id": self.id, "contact_name": self.contact_name,
            "organisation": self.organisation, "email": self.email,
            "phone": self.phone, "project_name": self.project_name,
            "locality": self.locality, "rera_number": self.rera_number,
            "project_url": self.project_url, "message": self.message,
            "confirms_authority": self.confirms_authority,
            "confirms_data_rights": self.confirms_data_rights,
            "status": self.status, "review_note": self.review_note,
            "notification_status": self.notification_status,
            "notification_attempted_at": self.notification_attempted_at.isoformat() + "Z" if self.notification_attempted_at else None,
            "notification_error": self.notification_error,
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.reviewed_at.isoformat() + "Z" if self.reviewed_at else None,
            "created_at": self.created_at.isoformat() + "Z",
        }
    

class PartnerNotificationOutbox(db.Model):
    """Durable delivery event for private partner submission alerts."""
    __tablename__ = "partner_notification_outbox"
    __table_args__ = (
        db.UniqueConstraint("submission_id", "event_type", name="uq_partner_notification_submission_event"),
        db.UniqueConstraint("lease_token", name="uq_partner_notification_lease_token"),
        db.Index("ix_partner_notification_ready", "status", "available_at", "id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(db.Integer, db.ForeignKey("project_partner_submissions.id", ondelete="RESTRICT"), nullable=False)
    event_type = db.Column(db.String(60), nullable=False, default="partner_submission_received", server_default="partner_submission_received")
    status = db.Column(db.String(20), nullable=False, default="pending", server_default="pending")
    attempt_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    available_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    locked_at = db.Column(db.DateTime)
    locked_by = db.Column(db.String(120))
    lease_token = db.Column(db.String(64))
    last_error = db.Column(db.String(300))
    provider_message_id = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    submission = db.relationship("ProjectPartnerSubmission")
