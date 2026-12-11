from . import db
from datetime import datetime
import json
from sqlalchemy import UniqueConstraint


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    password = db.Column(db.String(255), nullable=False)
    avatar = db.Column(db.String(255), nullable=True)
    avatar_asset_id = db.Column(db.Integer, db.ForeignKey("uploaded_image_assets.id", ondelete="SET NULL", name="fk_users_avatar_asset_id_uploaded_image_assets", use_alter=True), nullable=True, unique=True)
    phone = db.Column(db.String(20), nullable=True)
    bio = db.Column(db.Text, nullable=True)
    role = db.Column(db.String(20), default="user")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_verified = db.Column(db.Boolean, default=False)
    # Atomically incremented to serialize accepted-visit decisions per seller.
    appointment_lock_version = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    # Incremented on credential changes to invalidate every previously issued JWT.
    auth_token_version = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    properties = db.relationship("Property", backref="owner", lazy=True, cascade="all, delete-orphan")
    saves = db.relationship("SavedProperty", backref="user", lazy=True, cascade="all, delete-orphan")
    reviews = db.relationship("Review", backref="author", lazy=True, cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "avatar": self.avatar,
            "phone": self.phone,
            "bio": self.bio,
            "role": self.role,
            "created_at": self.created_at.isoformat(),
            "is_verified": self.is_verified,
            "total_properties": len(self.properties),
        }


class Property(db.Model):
    __tablename__ = "properties"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    location = db.Column(db.String(200), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), nullable=True)
    pincode = db.Column(db.String(10), nullable=True)
    property_type = db.Column(db.String(50), nullable=False)
    listing_type = db.Column(db.String(20), nullable=False, default="sell")
    bedrooms = db.Column(db.Integer, nullable=True)
    bathrooms = db.Column(db.Integer, nullable=True)
    area_sqft = db.Column(db.Float, nullable=True)
    floor = db.Column(db.Integer, nullable=True)
    total_floors = db.Column(db.Integer, nullable=True)
    facing = db.Column(db.String(20), nullable=True)
    age_years = db.Column(db.Integer, nullable=True)
    furnishing = db.Column(db.String(30), nullable=True)
    parking = db.Column(db.Integer, nullable=True)
    amenities = db.Column(db.Text, nullable=True)
    images = db.Column(db.Text, nullable=True)
    is_featured = db.Column(db.Boolean, default=False)
    is_verified = db.Column(db.Boolean, default=False)
    is_available = db.Column(db.Boolean, default=True)
    rera_number = db.Column(db.String(50), nullable=True)
    views = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    saves = db.relationship("SavedProperty", backref="property", lazy=True, cascade="all, delete-orphan")
    reviews = db.relationship("Review", backref="property", lazy=True, cascade="all, delete-orphan")
    appointments = db.relationship("PropertyAppointment", backref="property", lazy=True, cascade="all, delete-orphan")
    image_assets = db.relationship("UploadedImageAsset", backref="property", lazy=True)

    def to_dict(self, include_owner=False):
        data = {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "price": self.price,
            "location": self.location,
            "city": self.city,
            "state": self.state,
            "pincode": self.pincode,
            "property_type": self.property_type,
            "listing_type": self.listing_type,
            "bedrooms": self.bedrooms,
            "bathrooms": self.bathrooms,
            "area_sqft": self.area_sqft,
            "floor": self.floor,
            "total_floors": self.total_floors,
            "facing": self.facing,
            "age_years": self.age_years,
            "furnishing": self.furnishing,
            "parking": self.parking,
            "amenities": json.loads(self.amenities) if self.amenities else [],
            "images": json.loads(self.images) if self.images else [],
            "image_assets": [asset.to_dict() for asset in self.image_assets if asset.status == "attached"],
            "is_featured": self.is_featured,
            "is_verified": self.is_verified,
            "is_available": self.is_available,
            "rera_number": self.rera_number,
            "views": self.views,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "user_id": self.user_id,
            "saves_count": len(self.saves),
            "avg_rating": round(sum(review.rating for review in self.reviews) / len(self.reviews), 1) if self.reviews else 0,
            "review_count": len(self.reviews),
        }
        if include_owner and self.owner:
            # Public listing responses must not disclose private seller contact details.
            data["owner"] = {
                "id": self.owner.id,
                "username": self.owner.username,
                "avatar": self.owner.avatar,
                "role": self.owner.role,
                "is_verified": self.owner.is_verified,
            }
        return data


class SavedProperty(db.Model):
    __tablename__ = "saved_properties"
    __table_args__ = (UniqueConstraint("user_id", "property_id", name="uq_saved_property_user_property"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Review(db.Model):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("user_id", "property_id", name="uq_review_user_property"),)
    id = db.Column(db.Integer, primary_key=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id"), nullable=False)
    def to_dict(self):
        return {
            "id": self.id,
            "rating": self.rating,
            "comment": self.comment,
            "created_at": self.created_at.isoformat(),
            "user": {
                "id": self.author.id,
                "username": self.author.username,
                "avatar": self.author.avatar,
            },
        }


class Inquiry(db.Model):
    __tablename__ = "inquiries"
    id = db.Column(db.Integer, primary_key=True)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="new")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    buyer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    seller_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id"), nullable=False, index=True)
    buyer = db.relationship("User", foreign_keys=[buyer_id])
    seller = db.relationship("User", foreign_keys=[seller_id])
    property_listing = db.relationship("Property", foreign_keys=[property_id])

    def to_dict(self):
        return {
            "id": self.id,
            "message": self.message,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "buyer": {"id": self.buyer.id, "username": self.buyer.username},
            "seller": {"id": self.seller.id, "username": self.seller.username},
            "property": {"id": self.property_listing.id, "title": self.property_listing.title},
        }

class RevokedToken(db.Model):
    __tablename__ = "revoked_tokens"
    __table_args__ = (db.Index("ix_revoked_tokens_revoked_at", "revoked_at"),)
    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(36), nullable=False, unique=True, index=True)
    token_type = db.Column(db.String(10), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    revoked_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class PropertyReport(db.Model):
    __tablename__ = "property_reports"
    __table_args__ = (UniqueConstraint("reporter_id", "property_id", name="uq_property_reporter_property"),)
    id = db.Column(db.Integer, primary_key=True)
    reason = db.Column(db.String(40), nullable=False)
    details = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="open", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id"), nullable=False, index=True)
    reporter = db.relationship("User", foreign_keys=[reporter_id])
    property_listing = db.relationship("Property", foreign_keys=[property_id])

    def to_dict(self):
        return {
            "id": self.id,
            "reason": self.reason,
            "details": self.details,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "reporter": {"id": self.reporter.id, "username": self.reporter.username},
            "property": {
                "id": self.property_listing.id,
                "title": self.property_listing.title,
                "city": self.property_listing.city,
                "is_available": self.property_listing.is_available,
                "is_verified": self.property_listing.is_verified,
                "is_featured": self.property_listing.is_featured,
            },
        }


class ModerationAuditLog(db.Model):
    __tablename__ = "moderation_audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    action = db.Column(db.String(40), nullable=False)
    entity_type = db.Column(db.String(30), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False, index=True)
    before_data = db.Column(db.Text, nullable=True)
    after_data = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    actor = db.relationship("User", foreign_keys=[actor_id])

    def to_dict(self):
        return {
            "id": self.id,
            "actor": {"id": self.actor.id, "username": self.actor.username},
            "action": self.action,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "before": json.loads(self.before_data) if self.before_data else None,
            "after": json.loads(self.after_data),
            "created_at": self.created_at.isoformat(),
        }


class PropertyAppointment(db.Model):
    __tablename__ = "property_appointments"
    id = db.Column(db.Integer, primary_key=True)
    scheduled_at = db.Column(db.DateTime, nullable=False, index=True)
    proposed_at = db.Column(db.DateTime, nullable=True)
    note = db.Column(db.String(1000), nullable=True)
    status = db.Column(db.String(24), nullable=False, default="requested", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    buyer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    seller_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id"), nullable=False, index=True)
    buyer = db.relationship("User", foreign_keys=[buyer_id])
    seller = db.relationship("User", foreign_keys=[seller_id])
    property_listing = db.relationship("Property", foreign_keys=[property_id], overlaps="appointments,property")

    def to_dict(self):
        return {
            "id": self.id,
            "scheduled_at": self.scheduled_at.isoformat() + "Z",
            "proposed_at": self.proposed_at.isoformat() + "Z" if self.proposed_at else None,
            "note": self.note,
            "status": self.status,
            "created_at": self.created_at.isoformat() + "Z",
            "updated_at": self.updated_at.isoformat() + "Z",
            "buyer": {"id": self.buyer.id, "username": self.buyer.username},
            "seller": {"id": self.seller.id, "username": self.seller.username},
            "property": {"id": self.property_listing.id, "title": self.property_listing.title, "city": self.property_listing.city, "is_available": self.property_listing.is_available},
        }


class AccountActionToken(db.Model):
    """Hashed, expiring, single-use token for email verification and password reset."""
    __tablename__ = "account_action_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_account_action_token_hash"),
        db.Index("ix_account_action_tokens_user_purpose", "user_id", "purpose"),
        db.Index("ix_account_action_tokens_expires_at", "expires_at"),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash = db.Column(db.String(64), nullable=False)
    purpose = db.Column(db.String(32), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    user = db.relationship("User", foreign_keys=[user_id])


class UploadedImageAsset(db.Model):
    """Tracks Cloudinary uploads and prevents cross-account asset attachment."""
    __tablename__ = "uploaded_image_assets"
    __table_args__ = (UniqueConstraint("public_id", name="uq_uploaded_image_assets_public_id"),)
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="SET NULL"), nullable=True, index=True)
    public_id = db.Column(db.String(255), nullable=False)
    secure_url = db.Column(db.String(2048), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    purpose = db.Column(db.String(20), nullable=False, default="property", server_default="property", index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    attached_at = db.Column(db.DateTime, nullable=True)
    cleanup_after = db.Column(db.DateTime, nullable=True, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "url": self.secure_url,
            "status": self.status,
        }
