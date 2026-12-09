from flask import Blueprint, request, jsonify, current_app
from datetime import datetime, timedelta
import hashlib
import secrets
from . import db, bcrypt, limiter
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    decode_token,
    jwt_required,
    get_jwt_identity,
    get_jwt,
    get_csrf_token,
    set_access_cookies,
    set_refresh_cookies,
    unset_jwt_cookies,
)
from sqlalchemy.exc import IntegrityError
from .models import User, RevokedToken, AccountActionToken
from .email_service import send_account_action_email
from .passwords import password_validation_error, verify_password_hash

auth = Blueprint("auth", __name__)


def _token_digest(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _send_action_token(user, purpose):
    """Create and email a hashed, single-use action token; caller owns rollback."""
    raw_token = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    db.session.query(AccountActionToken).filter_by(
        user_id=user.id, purpose=purpose, used_at=None
    ).delete(synchronize_session=False)
    minutes = 30 if purpose == "password_reset" else 60
    action = AccountActionToken(
        user_id=user.id,
        token_hash=_token_digest(raw_token),
        purpose=purpose,
        expires_at=now + timedelta(minutes=minutes),
    )
    db.session.add(action)
    db.session.flush()

    if purpose == "email_verification":
        path = "/verify-email"
        subject = "Verify your EstateX email"
        action_name = "verify your email address"
    else:
        path = "/reset-password"
        subject = "Reset your EstateX password"
        action_name = "reset your EstateX password"

    link = f"{current_app.config['FRONTEND_BASE_URL']}{path}?token={raw_token}"
    body = (
        f"Hello {user.username},\n\n"
        f"Use the link below to {action_name}. "
        f"This link expires in {minutes} minutes and can be used only once.\n\n"
        f"{link}\n\n"
        "If you did not request this, you can safely ignore this email."
    )
    send_account_action_email(user.email, subject, body)
    db.session.commit()


def _consume_action_token(raw_token, purpose):
    if not isinstance(raw_token, str) or not raw_token or len(raw_token) > 200:
        return None
    now = datetime.utcnow()
    action = AccountActionToken.query.filter_by(
        token_hash=_token_digest(raw_token), purpose=purpose, used_at=None
    ).filter(AccountActionToken.expires_at > now).first()
    if action is None:
        return None
    changed = AccountActionToken.query.filter_by(
        id=action.id, used_at=None
    ).filter(AccountActionToken.expires_at > now).update(
        {"used_at": now}, synchronize_session=False
    )
    if changed != 1:
        db.session.rollback()
        return None
    return db.session.get(User, action.user_id)


def _payload():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _session_response(payload, access_token=None, refresh_token=None, status=200):
    response_payload = dict(payload)
    response = jsonify(response_payload)
    if access_token and refresh_token:
        # CSRF values are not authentication credentials. Returning them in the
        # credentialed API response lets a separate frontend origin keep them
        # in memory without exposing HttpOnly JWT cookies or widening cookie
        # scope to every subdomain of the hosting provider.
        if current_app.config.get("JWT_COOKIE_CSRF_PROTECT", False):
            response_payload["csrf_access_token"] = get_csrf_token(access_token)
            response_payload["csrf_refresh_token"] = get_csrf_token(refresh_token)

        # Preserve bearer-token response compatibility only for isolated
        # legacy tests/clients explicitly configured to use Authorization.
        if "headers" in current_app.config.get("JWT_TOKEN_LOCATION", []):
            response_payload["access_token"] = access_token
            response_payload["refresh_token"] = refresh_token

        response = jsonify(response_payload)
        set_access_cookies(response, access_token)
        set_refresh_cookies(response, refresh_token)
    return response, status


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
    password_error = password_validation_error(password)
    if password_error:
        return jsonify({"message": password_error}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"message": "Email already registered"}), 409

    user = User(username=username, email=email,
                password=bcrypt.generate_password_hash(password).decode("utf-8"),
                is_verified=False)
    db.session.add(user)
    try:
        if current_app.config.get("AUTH_EMAIL_VERIFICATION_REQUIRED", True):
            db.session.flush()
            _send_action_token(user, "email_verification")
        else:
            # Explicit test/legacy compatibility mode; production defaults to verification.
            db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Email already registered"}), 409
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Signup email delivery failed")
        return jsonify({"message": "Account email could not be sent. Please try again later."}), 503

    if not current_app.config.get("AUTH_EMAIL_VERIFICATION_REQUIRED", True):
        return _session_response(
            {"message": "Account created successfully", "user": user.to_dict()},
            create_access_token(identity=str(user.id)),
            create_refresh_token(identity=str(user.id)),
            201,
        )

    return jsonify({
        "message": "Account created. Check your email to verify your address before signing in.",
        "user": user.to_dict(),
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
    if not user or not verify_password_hash(bcrypt, user.password, password):
        return jsonify({"message": "Invalid credentials"}), 401
    if current_app.config.get("AUTH_EMAIL_VERIFICATION_REQUIRED", True) and not user.is_verified:
        return jsonify({"message": "Please verify your email before signing in."}), 403
    return _session_response(
        {"message": "Login successful", "user": user.to_dict()},
        create_access_token(identity=str(user.id)),
        create_refresh_token(identity=str(user.id)),
    )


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
    return _session_response(
        {"message": "Session refreshed"},
        create_access_token(identity=get_jwt_identity()),
        create_refresh_token(identity=get_jwt_identity()),
    )


@auth.route("/logout", methods=["POST"])
@limiter.limit("20 per minute")
@jwt_required(refresh=True)
def logout():
    user_id = int(get_jwt_identity())
    refresh_claims = get_jwt()
    db.session.add(RevokedToken(
        jti=refresh_claims["jti"], token_type="refresh", user_id=user_id
    ))

    # Clearing a browser cookie is not enough: a copied access JWT would
    # otherwise remain usable until expiry. Revoke the matching access token
    # in the same transaction as the refresh token.
    access_cookie = request.cookies.get(current_app.config["JWT_ACCESS_COOKIE_NAME"])
    if access_cookie:
        try:
            access_claims = decode_token(access_cookie)
            if (
                access_claims.get("type") == "access"
                and access_claims.get("sub") == str(user_id)
            ):
                db.session.add(RevokedToken(
                    jti=access_claims["jti"], token_type="access", user_id=user_id
                ))
        except Exception:
            # An expired or malformed access cookie must not prevent logout.
            pass

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Refresh token has already been used"}), 401
    response = jsonify({"message": "Logged out successfully"})
    unset_jwt_cookies(response)
    return response


@auth.route("/resend-verification", methods=["POST"])
@limiter.limit("3 per hour")
def resend_verification():
    email = _payload().get("email", "")
    if not isinstance(email, str):
        return jsonify({"message": "If the account needs verification, an email will be sent."})
    user = User.query.filter_by(email=email.strip().lower()).first()
    if user and not user.is_verified:
        try:
            _send_action_token(user, "email_verification")
        except Exception:
            db.session.rollback()
            # Keep the response identical so this endpoint cannot enumerate accounts.
            current_app.logger.exception("Verification email delivery failed")
    return jsonify({"message": "If the account needs verification, an email will be sent."})


@auth.route("/verify-email", methods=["POST"])
@limiter.limit("10 per hour")
def verify_email():
    raw_token = _payload().get("token")
    user = _consume_action_token(raw_token, "email_verification")
    if user is None:
        db.session.rollback()
        return jsonify({"message": "Verification link is invalid, expired, or already used."}), 400
    user.is_verified = True
    db.session.commit()
    return jsonify({"message": "Email verified. You can now sign in."})


@auth.route("/forgot-password", methods=["POST"])
@limiter.limit("3 per hour")
def forgot_password():
    email = _payload().get("email", "")
    generic = {"message": "If an account exists for that email, password reset instructions will be sent."}
    if not isinstance(email, str) or not email.strip():
        return jsonify(generic)
    user = User.query.filter_by(email=email.strip().lower()).first()
    if user:
        try:
            _send_action_token(user, "password_reset")
        except Exception:
            db.session.rollback()
            # Do not reveal whether the address exists or whether delivery failed.
            current_app.logger.exception("Password reset email delivery failed")
    return jsonify(generic)


@auth.route("/reset-password", methods=["POST"])
@limiter.limit("5 per hour")
def reset_password():
    data = _payload()
    raw_token = data.get("token")
    new_password = data.get("new_password", "")
    if not isinstance(new_password, str):
        return jsonify({"message": "Password must be text"}), 400
    password_error = password_validation_error(new_password)
    if password_error:
        return jsonify({"message": password_error}), 400

    user = _consume_action_token(raw_token, "password_reset")
    if user is None:
        db.session.rollback()
        return jsonify({"message": "Password reset link is invalid, expired, or already used."}), 400

    user.password = bcrypt.generate_password_hash(new_password).decode("utf-8")
    user.auth_token_version += 1
    db.session.commit()
    return jsonify({"message": "Password reset successfully. Please sign in again."})


@auth.route("/csrf", methods=["GET"])
@limiter.limit("60 per minute")
def csrf_bootstrap():
    # CSRF values are safe to expose to the owning frontend via credentialed
    # CORS. JWT cookies remain HttpOnly and are never returned.
    access_cookie = request.cookies.get(current_app.config["JWT_ACCESS_COOKIE_NAME"])
    refresh_cookie = request.cookies.get(current_app.config["JWT_REFRESH_COOKIE_NAME"])

    def csrf_value(encoded_token):
        if not encoded_token:
            return None
        try:
            return get_csrf_token(encoded_token)
        except Exception:
            # An expired/invalid cookie must not prevent the refresh cookie
            # from bootstrapping its own CSRF header.
            return None

    response = jsonify({
        "csrf_access_token": csrf_value(access_cookie),
        "csrf_refresh_token": csrf_value(refresh_cookie),
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@auth.route("/me", methods=["GET"])
@limiter.limit("60 per minute")
@jwt_required()
def get_me():
    return jsonify(db.get_or_404(User, int(get_jwt_identity())).to_dict())
