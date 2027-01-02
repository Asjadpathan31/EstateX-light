from flask import Blueprint, request, jsonify
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from .models import User, RevokedToken, UploadedImageAsset
from .passwords import password_validation_error, verify_password_hash
from . import db, bcrypt, limiter

user_bp = Blueprint("user", __name__)


@user_bp.route("/profile", methods=["PUT"])
@limiter.limit("10 per hour")
@jwt_required()
def update_profile():
    user = db.get_or_404(User, int(get_jwt_identity()))
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A JSON object is required"}), 400
    profile_fields = ("username", "phone", "bio")
    validated_profile = {}
    for field in profile_fields:
        if field not in data:
            continue
        value = data[field]
        if field == "username":
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100:
                return jsonify({"message": "Username must be text between 1 and 100 characters"}), 400
            validated_profile[field] = value.strip()
        elif value is None and field in {"phone", "bio"}:
            validated_profile[field] = None
        elif not isinstance(value, str):
            return jsonify({"message": f"{field.capitalize()} must be text or null"}), 400
        else:
            value = value.strip()
            maximum = 20 if field == "phone" else 2000
            if len(value) > maximum:
                return jsonify({"message": f"{field.capitalize()} must be at most {maximum} characters"}), 400
            validated_profile[field] = value

    for field, value in validated_profile.items():
        setattr(user, field, value)

    previous_avatar = db.session.get(UploadedImageAsset, user.avatar_asset_id) if user.avatar_asset_id else None
    if "avatar_asset_id" in data:
        raw_asset_id = data["avatar_asset_id"]
        if raw_asset_id is None:
            avatar_asset = None
        elif isinstance(raw_asset_id, int) and not isinstance(raw_asset_id, bool) and raw_asset_id > 0:
            avatar_asset = db.session.get(UploadedImageAsset, raw_asset_id)
            if (avatar_asset is None or avatar_asset.owner_id != user.id
                    or avatar_asset.purpose != "avatar"
                    or avatar_asset.status not in {"pending", "attached"}):
                return jsonify({"message": "Avatar image is invalid or unavailable"}), 400
        else:
            return jsonify({"message": "avatar_asset_id must be a positive integer or null"}), 400

        if previous_avatar and (avatar_asset is None or previous_avatar.id != avatar_asset.id):
            previous_avatar.status = "pending"
            previous_avatar.cleanup_after = datetime.utcnow() + timedelta(hours=24)
        if avatar_asset:
            attached = db.session.query(UploadedImageAsset).filter(
                UploadedImageAsset.id == avatar_asset.id,
                UploadedImageAsset.owner_id == user.id,
                UploadedImageAsset.purpose == "avatar",
                UploadedImageAsset.status.in_(("pending", "attached")),
            ).update({
                "status": "attached",
                "attached_at": datetime.utcnow(),
                "cleanup_after": None,
            }, synchronize_session=False)
            if attached != 1:
                db.session.rollback()
                return jsonify({"message": "Avatar image is being removed or is no longer available"}), 409
        user.avatar_asset_id = avatar_asset.id if avatar_asset else None
        user.avatar = avatar_asset.secure_url if avatar_asset else None
    elif "avatar" in data:
        value = data["avatar"]
        if value is not None:
            if not isinstance(value, str):
                return jsonify({"message": "Avatar must be a secure HTTPS URL or null"}), 400
            # Reject surrounding or embedded whitespace instead of silently
            # normalizing a potentially malformed URL into a different value.
            if value != value.strip() or any(char.isspace() for char in value):
                return jsonify({"message": "Avatar must be a valid HTTPS URL up to 255 characters"}), 400
            try:
                parsed = urlsplit(value)
                hostname = parsed.hostname
                parsed.port  # Accessing this validates port syntax and range.
                valid_url = (
                    len(value) <= 255
                    and parsed.scheme == "https"
                    and bool(hostname)
                    and not any(char.isspace() for char in hostname)
                    and parsed.username is None
                    and parsed.password is None
                )
            except ValueError:
                valid_url = False
            if not valid_url:
                return jsonify({"message": "Avatar must be a valid HTTPS URL up to 255 characters"}), 400
        if previous_avatar:
            previous_avatar.status = "pending"
            previous_avatar.cleanup_after = datetime.utcnow() + timedelta(hours=24)
        user.avatar_asset_id = None
        user.avatar = value
    db.session.commit()
    return jsonify({"message": "Profile updated", "user": user.to_dict()})


@user_bp.route("/change-password", methods=["PUT"])
@limiter.limit("5 per hour")
@jwt_required()
def change_password():
    user = db.get_or_404(User, int(get_jwt_identity()))
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A JSON object is required"}), 400
    old_password = data.get("old_password", "")
    new_password = data.get("new_password", "")
    if not isinstance(old_password, str) or not isinstance(new_password, str):
        return jsonify({"message": "Passwords must be text"}), 400
    if not verify_password_hash(bcrypt, user.password, old_password):
        return jsonify({"message": "Current password is incorrect"}), 401
    password_error = password_validation_error(new_password)
    if password_error:
        return jsonify({"message": password_error}), 400
    user.password = bcrypt.generate_password_hash(new_password).decode("utf-8")
    # Invalidate every access and refresh token issued to this account.
    user.auth_token_version += 1

    # The version bump above invalidates all sessions, including other devices.
    claims = get_jwt()
    db.session.add(RevokedToken(
        jti=claims["jti"], token_type=claims.get("type", "access"), user_id=user.id
    ))
    db.session.commit()
    return jsonify({"message": "Password updated. Please sign in again."})
