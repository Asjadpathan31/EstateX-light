from flask import Blueprint, request, jsonify
from urllib.parse import urlsplit
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from .models import User, RevokedToken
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
    for field in ("username", "phone", "bio", "avatar"):
        if field in data and not isinstance(data[field], (str, type(None))):
            return jsonify({"message": f"{field} must be text"}), 400
    limits = {"username": 100, "phone": 20, "bio": 1000, "avatar": 255}
    for field, limit in limits.items():
        if field in data and data[field] is not None and len(data[field]) > limit:
            return jsonify({"message": f"{field} exceeds {limit} characters"}), 400
    if "avatar" in data and data["avatar"] is not None:
        avatar = data["avatar"].strip()
        if avatar:
            try:
                parsed_avatar = urlsplit(avatar)
                valid_avatar = (
                    parsed_avatar.scheme == "https"
                    and bool(parsed_avatar.hostname)
                    and parsed_avatar.username is None
                    and parsed_avatar.password is None
                )
            except ValueError:
                valid_avatar = False
            if not valid_avatar:
                return jsonify({"message": "Avatar must be a valid HTTPS URL without embedded credentials"}), 400
    if "username" in data and not (data["username"] or "").strip():
        return jsonify({"message": "Name cannot be empty"}), 400
    for field in ("username", "phone", "bio", "avatar"):
        if field in data:
            value = data[field]
            setattr(user, field, value.strip() if isinstance(value, str) else value)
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
