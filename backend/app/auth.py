from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity, get_jwt
from sqlalchemy.exc import IntegrityError
from .models import User, RevokedToken
from . import db, bcrypt, limiter

auth = Blueprint("auth", __name__)


def _payload():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@auth.route("/signup", methods=["POST"])
@limiter.limit("5 per hour")
def signup():
    d = _payload()
    username = d.get("username", "")
    email = d.get("email", "")
    password = d.get("password", "")
    if not all(isinstance(v, str) for v in (username, email, password)):
        return jsonify({"message": "Invalid input"}), 400
    username, email, password = username.strip(), email.strip().lower(), password
    if not username or not email or not password:
        return jsonify({"message": "All fields are required"}), 400
    if len(username) > 100 or len(email) > 120 or "@" not in email:
        return jsonify({"message": "Enter a valid name and email"}), 400
    if len(password) < 8 or len(password) > 128:
        return jsonify({"message": "Password must be 8-128 characters"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"message": "Email already registered"}), 409

    user = User(username=username, email=email,
                password=bcrypt.generate_password_hash(password).decode("utf-8"))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Email already registered"}), 409

    return jsonify({
        "message": "Account created successfully",
        "access_token": create_access_token(identity=str(user.id)),
        "refresh_token": create_refresh_token(identity=str(user.id)),
        "user": user.to_dict()
    }), 201


@auth.route("/login", methods=["POST"])
@limiter.limit("5 per minute")
def login():
    d = _payload()
    email, password = d.get("email", ""), d.get("password", "")
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"message": "Invalid input"}), 400
    email = email.strip().lower()
    if not email or not password:
        return jsonify({"message": "Email and password required"}), 400
    user = User.query.filter_by(email=email).first()
    if not user or not bcrypt.check_password_hash(user.password, password):
        return jsonify({"message": "Invalid credentials"}), 401
    return jsonify({
        "message": "Login successful",
        "access_token": create_access_token(identity=str(user.id)),
        "refresh_token": create_refresh_token(identity=str(user.id)),
        "user": user.to_dict()
    })


@auth.route("/refresh", methods=["POST"])
@limiter.limit("10 per minute")
@jwt_required(refresh=True)
def refresh():
    claims = get_jwt()
    db.session.add(RevokedToken(
        jti=claims["jti"], token_type="refresh", user_id=int(get_jwt_identity())
    ))
    try:
        db.session.commit()
    except IntegrityError:
        # A concurrent refresh may have consumed this one-time token first.
        db.session.rollback()
        return jsonify({"message": "Refresh token has already been used"}), 401
    return jsonify({
        "access_token": create_access_token(identity=get_jwt_identity()),
        "refresh_token": create_refresh_token(identity=get_jwt_identity()),
    })


@auth.route("/logout", methods=["POST"])
@jwt_required(refresh=True)
def logout():
    claims = get_jwt()
    db.session.add(RevokedToken(
        jti=claims["jti"], token_type="refresh", user_id=int(get_jwt_identity())
    ))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Refresh token has already been used"}), 401
    return jsonify({"message": "Logged out successfully"})


@auth.route("/me", methods=["GET"])
@jwt_required()
def get_me():
    return jsonify(User.query.get_or_404(int(get_jwt_identity())).to_dict())
