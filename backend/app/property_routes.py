from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy.exc import IntegrityError
from .models import Property, SavedProperty, ModerationAuditLog, UploadedImageAsset
from . import db, limiter
import json
import math
from datetime import datetime, timedelta
from urllib.parse import urlsplit

property_bp = Blueprint("property", __name__)

TEXT_LIMITS = {
    "title": 200, "description": 10000, "location": 200,
    "city": 100, "state": 100, "pincode": 10,
    "property_type": 50, "listing_type": 20, "furnishing": 30, "rera_number": 50,
}


def _json_object():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _owner_can_restore(prop):
    logs = ModerationAuditLog.query.filter_by(
        entity_type="property", entity_id=prop.id
    ).filter(
        ModerationAuditLog.action.in_([
            "owner_listing_archived", "owner_listing_restored", "property_moderated"
        ])
    ).order_by(ModerationAuditLog.created_at.desc(), ModerationAuditLog.id.desc()).all()
    for log in logs:
        after = json.loads(log.after_data or "{}")
        if "is_available" in after:
            return log.action == "owner_listing_archived" and after["is_available"] is False
    return True


def _numeric_or_none(data, field):
    value = data.get(field)
    if value in (None, ""):
        return None
    return float(value) if field == "area_sqft" else int(float(value))


def _validate_property(data, partial=False):
    errors = {}
    for field, limit in TEXT_LIMITS.items():
        if field not in data:
            if not partial and field in ("title", "description", "location", "city", "property_type"):
                errors[field] = "This field is required"
            continue
        value = data[field]
        if not isinstance(value, str):
            errors[field] = "Must be text"
        elif len(value.strip()) > limit or (field in ("title", "location", "city", "property_type") and not value.strip()):
            errors[field] = f"Must be non-empty and at most {limit} characters"
    if "description" in data and isinstance(data["description"], str) and not data["description"].strip():
        errors["description"] = "Description cannot be empty"
    if "price" in data or not partial:
        try:
            if isinstance(data.get("price"), bool):
                raise ValueError()
            price = float(data.get("price"))
            if not math.isfinite(price) or not 0 < price <= 1000000000000:
                raise ValueError()
        except (TypeError, ValueError, OverflowError):
            errors["price"] = "Price must be a positive number"
    for field in ("bedrooms", "bathrooms", "floor", "total_floors", "age_years", "parking"):
        if field in data and data[field] not in (None, ""):
            try:
                if isinstance(data[field], bool):
                    raise ValueError()
                numeric_value = float(data[field])
                if not math.isfinite(numeric_value) or not numeric_value.is_integer() or numeric_value < 0:
                    raise ValueError()
            except (TypeError, ValueError, OverflowError):
                errors[field] = "Must be a non-negative integer"
    if "area_sqft" in data and data["area_sqft"] not in (None, ""):
        try:
            if isinstance(data["area_sqft"], bool):
                raise ValueError()
            area = float(data["area_sqft"])
            if not math.isfinite(area) or area <= 0:
                raise ValueError()
        except (TypeError, ValueError, OverflowError):
            errors["area_sqft"] = "Must be a finite positive number"
    if "images" in data:
        images = data["images"]
        if not isinstance(images, list) or len(images) > 10:
            errors["images"] = "Must be a list with at most 10 image URLs"
        else:
            for index, value in enumerate(images):
                if not isinstance(value, str) or len(value) > 2048:
                    errors["images"] = "Each image must be a valid HTTPS URL up to 2,048 characters"
                    break
                try:
                    # Keep stored URLs canonical and reject malformed authorities,
                    # including invalid ports and whitespace in the hostname.
                    if value != value.strip():
                        raise ValueError()
                    parsed = urlsplit(value)
                    hostname = parsed.hostname
                    parsed.port  # Accessing this validates the port range/syntax.
                    if (parsed.scheme != "https" or not hostname
                            or any(char.isspace() for char in hostname)
                            or parsed.username or parsed.password):
                        raise ValueError()
                except ValueError:
                    errors["images"] = "Each image must be a valid HTTPS URL"
                    break
    if "amenities" in data:
        amenities = data["amenities"]
        if (not isinstance(amenities, list) or len(amenities) > 30
                or any(not isinstance(item, str) or not item.strip() or len(item) > 80 for item in amenities)):
            errors["amenities"] = "Must be a list of up to 30 text items (80 characters each)"
    if "listing_type" in data and data["listing_type"] not in ("sell", "rent"):
        errors["listing_type"] = "Must be sell or rent"
    return errors


def _attach_uploaded_assets(data, user_id, prop):
    """Attach only pending assets owned by this user; detach removed assets for delayed cleanup."""
    if "image_asset_ids" not in data:
        # Older API clients may update the legacy images array without sending
        # asset IDs. Keep associations for retained URLs and detach removed uploads.
        if "images" in data:
            retained_urls = set(data.get("images") or [])
            for old_asset in UploadedImageAsset.query.filter_by(
                property_id=prop.id, status="attached"
            ).all():
                if old_asset.secure_url not in retained_urls:
                    old_asset.property_id = None
                    old_asset.status = "pending"
                    old_asset.cleanup_after = datetime.utcnow() + timedelta(hours=24)
        return None
    asset_ids = data["image_asset_ids"]
    if (not isinstance(asset_ids, list) or len(asset_ids) > 10
            or any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in asset_ids)
            or len(set(asset_ids)) != len(asset_ids)):
        return "Image asset IDs must be a unique list of up to 10 positive integers"

    assets = UploadedImageAsset.query.filter(
        UploadedImageAsset.id.in_(asset_ids),
        UploadedImageAsset.owner_id == user_id,
    ).all() if asset_ids else []
    if (len(assets) != len(asset_ids)
            or any(asset.purpose != "property" for asset in assets)
            or any(asset.status not in {"pending", "attached"} for asset in assets)):
        return "One or more uploaded images do not belong to this account or are not property images available to this account"
    if any(asset.property_id not in (None, prop.id) for asset in assets):
        return "One or more uploaded images are already attached to another property"

    supplied_urls = data.get("images", [])
    if any(asset.secure_url not in supplied_urls for asset in assets):
        return "Uploaded image URLs and asset IDs do not match"

    keep_ids = set(asset_ids)
    for old_asset in UploadedImageAsset.query.filter_by(property_id=prop.id, status="attached").all():
        if old_asset.id not in keep_ids:
            old_asset.property_id = None
            old_asset.status = "pending"
            old_asset.cleanup_after = datetime.utcnow() + timedelta(hours=24)

    # Conditional SQL updates fence the cleanup worker's pending -> deleting
    # transition. Whichever transaction wins makes the other operation fail.
    for asset in assets:
        attached = db.session.query(UploadedImageAsset).filter(
            UploadedImageAsset.id == asset.id,
            UploadedImageAsset.owner_id == user_id,
            UploadedImageAsset.purpose == "property",
            UploadedImageAsset.status.in_(("pending", "attached")),
            db.or_(
                UploadedImageAsset.property_id.is_(None),
                UploadedImageAsset.property_id == prop.id,
            ),
        ).update({
            "property_id": prop.id,
            "status": "attached",
            "attached_at": datetime.utcnow(),
            "cleanup_after": None,
        }, synchronize_session=False)
        if attached != 1:
            return "One or more uploaded images are being removed or are no longer available"
    return None


@property_bp.route("/", methods=["GET"])
def get_all():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = min(max(request.args.get("per_page", 12, type=int) or 12, 1), 50)
    p_type, l_type = request.args.get("type"), request.args.get("listing_type")
    city, furnishing, search = request.args.get("city"), request.args.get("furnishing"), request.args.get("search")
    min_price = request.args.get("min_price", type=float)
    max_price = request.args.get("max_price", type=float)
    bedrooms = request.args.get("bedrooms", type=int)
    q = Property.query.filter_by(is_available=True)
    if p_type: q = q.filter_by(property_type=p_type)
    if l_type in ("sell", "rent"): q = q.filter_by(listing_type=l_type)
    if city: q = q.filter(Property.city.ilike(f"%{city[:100]}%"))
    if min_price is not None and min_price >= 0: q = q.filter(Property.price >= min_price)
    if max_price is not None and max_price >= 0: q = q.filter(Property.price <= max_price)
    if bedrooms is not None and bedrooms >= 0: q = q.filter_by(bedrooms=bedrooms)
    if furnishing: q = q.filter_by(furnishing=furnishing)
    if search:
        term = search[:100]
        q = q.filter(db.or_(
            Property.title.ilike(f"%{term}%"),
            Property.location.ilike(f"%{term}%"),
            Property.city.ilike(f"%{term}%"),
            Property.description.ilike(f"%{term}%")
        ))
    sort_by = request.args.get("sort_by", "created_at")
    if sort_by == "price_asc": q = q.order_by(Property.price.asc())
    elif sort_by == "price_desc": q = q.order_by(Property.price.desc())
    elif sort_by == "views": q = q.order_by(Property.views.desc())
    elif sort_by == "area": q = q.order_by(Property.area_sqft.desc())
    else: q = q.order_by(Property.created_at.desc())
    pag = q.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "properties": [p.to_dict(include_owner=True) for p in pag.items],
        "total": pag.total, "pages": pag.pages, "current_page": pag.page,
        "has_next": pag.has_next, "has_prev": pag.has_prev
    })


@property_bp.route("/featured", methods=["GET"])
def get_featured():
    props = Property.query.filter_by(is_featured=True, is_available=True).order_by(Property.views.desc()).limit(9).all()
    return jsonify([p.to_dict(include_owner=True) for p in props])


@property_bp.route("/stats", methods=["GET"])
def get_stats():
    return jsonify({
        "total": Property.query.filter_by(is_available=True).count(),
        "for_sale": Property.query.filter_by(listing_type="sell", is_available=True).count(),
        "for_rent": Property.query.filter_by(listing_type="rent", is_available=True).count(),
        "cities": db.session.query(Property.city).filter(
            Property.is_available.is_(True)
        ).distinct().count()
    })


@property_bp.route("/<int:id>", methods=["GET"])
def get_one(id):
    prop = Property.query.filter_by(id=id, is_available=True).first_or_404()
    prop.views += 1
    db.session.commit()
    return jsonify(prop.to_dict(include_owner=True))


@property_bp.route("/add", methods=["POST"])
@jwt_required()
@limiter.limit("5 per hour")
def add_property():
    data = _json_object()
    if data is None:
        return jsonify({"message": "A JSON object is required"}), 400
    errors = _validate_property(data)
    if errors:
        return jsonify({"message": "Please correct the property details", "errors": errors}), 400
    user_id = int(get_jwt_identity())
    prop = Property(
        title=data["title"].strip(), description=data["description"].strip(),
        price=float(data["price"]), location=data["location"].strip(),
        city=data["city"].strip(), state=data.get("state"), pincode=data.get("pincode"),
        property_type=data["property_type"].strip(),
        listing_type=data.get("listing_type", "sell"),
        bedrooms=_numeric_or_none(data, "bedrooms"),
        bathrooms=_numeric_or_none(data, "bathrooms"),
        area_sqft=_numeric_or_none(data, "area_sqft"),
        floor=_numeric_or_none(data, "floor"),
        total_floors=_numeric_or_none(data, "total_floors"),
        facing=data.get("facing"),
        age_years=_numeric_or_none(data, "age_years"),
        furnishing=data.get("furnishing"),
        parking=_numeric_or_none(data, "parking"),
        amenities=json.dumps(data.get("amenities", [])),
        images=json.dumps(data.get("images", [])),
        rera_number=data.get("rera_number"), user_id=user_id
    )
    db.session.add(prop)
    try:
        db.session.flush()
        asset_error = _attach_uploaded_assets(data, user_id, prop)
        if asset_error:
            db.session.rollback()
            return jsonify({"message": asset_error}), 400
        db.session.commit()
    except (IntegrityError, ValueError, TypeError):
        db.session.rollback()
        return jsonify({"message": "Property could not be saved. Check the supplied details."}), 400
    return jsonify({"message": "Property listed successfully", "property": prop.to_dict()}), 201


@property_bp.route("/update/<int:id>", methods=["PUT"])
@jwt_required()
@limiter.limit("10 per hour")
def update_property(id):
    user_id = int(get_jwt_identity())
    prop = db.get_or_404(Property, id)
    if prop.user_id != user_id:
        return jsonify({"message": "Unauthorized"}), 403
    data = _json_object()
    if data is None:
        return jsonify({"message": "A JSON object is required"}), 400
    errors = _validate_property(data, partial=True)
    if errors:
        return jsonify({"message": "Please correct the property details", "errors": errors}), 400
    fields = ("title", "description", "price", "location", "city", "state", "pincode",
              "property_type", "listing_type", "bedrooms", "bathrooms", "area_sqft",
              "floor", "total_floors", "facing", "age_years", "furnishing", "parking",
              "rera_number")
    nullable_numeric_fields = {"bedrooms", "bathrooms", "area_sqft", "floor", "total_floors", "age_years", "parking"}
    for field in fields:
        if field in data:
            value = data[field]
            if field in nullable_numeric_fields:
                value = _numeric_or_none(data, field)
            setattr(prop, field, value.strip() if isinstance(value, str) else value)
    if "amenities" in data: prop.amenities = json.dumps(data["amenities"])
    if "images" in data: prop.images = json.dumps(data["images"])
    asset_error = _attach_uploaded_assets(data, user_id, prop)
    if asset_error:
        db.session.rollback()
        return jsonify({"message": asset_error}), 400
    try:
        db.session.commit()
    except (IntegrityError, ValueError, TypeError):
        db.session.rollback()
        return jsonify({"message": "Property could not be updated. Check the supplied details."}), 400
    return jsonify({"message": "Updated", "property": prop.to_dict()})


@property_bp.route("/delete/<int:id>", methods=["DELETE"])
@jwt_required()
@limiter.limit("10 per hour")
def delete_property(id):
    user_id = int(get_jwt_identity())
    prop = db.get_or_404(Property, id)
    if prop.user_id != user_id:
        return jsonify({"message": "Unauthorized"}), 403
    if not prop.is_available:
        return jsonify({"message": "This listing is already archived"}), 409
    # Archive rather than physically deleting: inquiries, reports and appointment
    # history reference this listing and must remain available for audit/support.
    prop.is_available = False
    db.session.add(ModerationAuditLog(
        actor_id=user_id,
        action="owner_listing_archived",
        entity_type="property",
        entity_id=prop.id,
        before_data=json.dumps({"is_available": True}),
        after_data=json.dumps({"is_available": False}),
    ))
    db.session.commit()
    return jsonify({"message": "Property removed from public listings", "archived": True})


@property_bp.route("/save/<int:id>", methods=["POST"])
@jwt_required()
@limiter.limit("30 per minute")
def toggle_save(id):
    prop = Property.query.filter_by(id=id, is_available=True).first_or_404()
    user_id = int(get_jwt_identity())
    existing = SavedProperty.query.filter_by(user_id=user_id, property_id=prop.id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return jsonify({"message": "Removed from saved", "saved": False})
    db.session.add(SavedProperty(user_id=user_id, property_id=prop.id))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Property is already saved", "saved": True}), 200
    return jsonify({"message": "Property saved", "saved": True})


@property_bp.route("/saved", methods=["GET"])
@jwt_required()
def get_saved():
    saves = SavedProperty.query.filter_by(user_id=int(get_jwt_identity())).all()
    return jsonify([
        s.property.to_dict(include_owner=True)
        for s in saves if s.property and s.property.is_available
    ])


@property_bp.route("/my-listings", methods=["GET"])
@jwt_required()
def my_listings():
    props = Property.query.filter_by(
        user_id=int(get_jwt_identity()), is_available=True
    ).order_by(Property.created_at.desc()).all()
    return jsonify([p.to_dict() for p in props])


@property_bp.route("/my-listings/archived", methods=["GET"])
@jwt_required()
@limiter.limit("30 per minute")
def my_archived_listings():
    props = Property.query.filter_by(
        user_id=int(get_jwt_identity()), is_available=False
    ).order_by(Property.updated_at.desc(), Property.created_at.desc()).all()
    return jsonify([
        {**prop.to_dict(), "can_restore": _owner_can_restore(prop)}
        for prop in props
    ])


@property_bp.route("/restore/<int:id>", methods=["POST"])
@jwt_required()
@limiter.limit("10 per hour")
def restore_property(id):
    user_id = int(get_jwt_identity())
    prop = db.get_or_404(Property, id)
    if prop.user_id != user_id:
        return jsonify({"message": "Unauthorized"}), 403
    if prop.is_available:
        return jsonify({"message": "This listing is already active"}), 409
    if not _owner_can_restore(prop):
        return jsonify({
            "message": "This listing was archived by an administrator. Contact support if you believe this is a mistake."
        }), 409

    before = {"is_available": False}
    prop.is_available = True
    db.session.add(ModerationAuditLog(
        actor_id=user_id,
        action="owner_listing_restored",
        entity_type="property",
        entity_id=prop.id,
        before_data=json.dumps(before),
        after_data=json.dumps({"is_available": True}),
    ))
    db.session.commit()
    return jsonify({"message": "Listing restored", "property": prop.to_dict()})
