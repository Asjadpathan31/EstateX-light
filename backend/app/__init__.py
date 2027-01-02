import os

from flask import Flask, request
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from flask_bcrypt import Bcrypt
from flask_migrate import Migrate
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from ipaddress import ip_address
from .config import Config

def get_client_ip():
    """Use Render's documented first X-Forwarded-For address in production.

    Render documents that inbound requests pass through Cloudflare and its load
    balancers, and instructs applications to use X-Forwarded-For for the client
    address. Local/test environments continue to use the socket address.
    """
    if os.getenv("RENDER", "").lower() == "true":
        forwarded_for = request.headers.get("X-Forwarded-For", "")
        if forwarded_for:
            candidate = forwarded_for.split(",", 1)[0].strip()
            try:
                return str(ip_address(candidate))
            except ValueError:
                # Never accept an unvalidated header value as a limiter key.
                pass
    return get_remote_address()


db = SQLAlchemy()
jwt = JWTManager()
bcrypt = Bcrypt()
migrate = Migrate()
limiter = Limiter(
    key_func=get_client_ip,
    default_limits=[],
    storage_uri=os.getenv('RATELIMIT_STORAGE_URI', 'memory://'),
    headers_enabled=True,
)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.setdefault(
        "FRONTEND_DIST",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")),
    )
    if test_config:
        app.config.update(test_config)

    # Fail fast on Render instead of silently launching with local secrets or SQLite.
    if os.getenv("RENDER", "").lower() == "true" and not test_config:
        required = (
            "SECRET_KEY", "JWT_SECRET_KEY", "DATABASE_URL", "FRONTEND_BASE_URL", "FRONTEND_ORIGINS",
            "MAIL_SERVER", "MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_DEFAULT_SENDER", "AIZAD_PARTNER_NOTIFY_EMAIL",
        )
        missing = [key for key in required if not os.getenv(key)]
        if missing:
            raise RuntimeError("Missing required production environment variables: " + ", ".join(missing))

        secret_key = os.getenv("SECRET_KEY", "")
        jwt_secret_key = os.getenv("JWT_SECRET_KEY", "")
        if secret_key == "local-only-change-before-deploy" or jwt_secret_key == "local-only-jwt-change-before-deploy":
            raise RuntimeError("Production must not use the built-in local development secrets.")
        if len(secret_key) < 32 or len(jwt_secret_key) < 32:
            raise RuntimeError("Production SECRET_KEY and JWT_SECRET_KEY must each contain at least 32 characters.")
        if secret_key == jwt_secret_key:
            raise RuntimeError("Production SECRET_KEY and JWT_SECRET_KEY must be different values.")

        if os.getenv("DATABASE_URL", "").startswith("sqlite"):
            raise RuntimeError("Production requires a persistent PostgreSQL DATABASE_URL; SQLite is not supported.")
        if not os.getenv("FRONTEND_BASE_URL", "").startswith("https://"):
            raise RuntimeError("Production FRONTEND_BASE_URL must use HTTPS.")
        configured_origins = [
            origin.strip()
            for origin in os.getenv("FRONTEND_ORIGINS", "").split(",")
            if origin.strip()
        ]
        if not configured_origins or any(
            not origin.startswith("https://") for origin in configured_origins
        ):
            raise RuntimeError("Production FRONTEND_ORIGINS must contain only HTTPS origins.")
        if os.getenv("MAIL_USE_TLS", "true").lower() != "true":
            raise RuntimeError("Production SMTP delivery must use STARTTLS (MAIL_USE_TLS=true).")

    allowed_origins = [
        origin.strip()
        for origin in os.getenv(
            "FRONTEND_ORIGINS",
            "http://localhost:5173,http://localhost:3000"
        ).split(",")
        if origin.strip()
    ]
    CORS(
        app,
        resources={r"/api/*": {"origins": allowed_origins}},
        supports_credentials=True,
        allow_headers=["Content-Type", "Authorization", "X-CSRF-TOKEN"],
        expose_headers=["X-CSRF-TOKEN"],
    )

    db.init_app(app)
    migrate.init_app(app, db, compare_type=True)
    limiter.init_app(app)
    jwt.init_app(app)

    @jwt.additional_claims_loader
    def add_auth_token_version(identity):
        from .models import User
        user = db.session.get(User, int(identity))
        return {"auth_token_version": user.auth_token_version if user else -1}

    @jwt.token_in_blocklist_loader
    def is_token_revoked(jwt_header, jwt_payload):
        from .models import RevokedToken, User
        if RevokedToken.query.filter_by(jti=jwt_payload["jti"]).first() is not None:
            return True
        user = db.session.get(User, int(jwt_payload["sub"]))
        if user is None:
            return True
        # Tokens issued before the version column existed default to version 0.
        return jwt_payload.get("auth_token_version", 0) != user.auth_token_version

    bcrypt.init_app(app)

    from . import models
    from . import project_data_models  # Register AIZAD project tables with SQLAlchemy metadata
    from .project_data_ingestion import register_project_ingestion_commands
    register_project_ingestion_commands(app)
    from .account_token_maintenance import register_account_action_token_cleanup
    from .uploaded_image_maintenance import register_uploaded_image_cleanup
    from .partner_notification_outbox import register_partner_notification_worker
    register_account_action_token_cleanup(app)
    register_uploaded_image_cleanup(app)
    register_partner_notification_worker(app)
    from .upload_routes import upload_bp
    from .auth import auth
    from .property_routes import property_bp
    from .project_routes import project_directory_bp
    from .user_routes import user_bp
    from .review_routes import review_bp
    from .inquiry_routes import inquiry_bp
    from .report_routes import report_bp
    from .admin_routes import admin_bp
    from .appointment_routes import appointment_bp
    from .routes import main

    app.register_blueprint(main)
    app.register_blueprint(auth, url_prefix="/api/auth")
    app.register_blueprint(upload_bp, url_prefix="/api/uploads")
    app.register_blueprint(property_bp, url_prefix="/api/properties")
    app.register_blueprint(project_directory_bp, url_prefix="/api/projects")
    app.register_blueprint(user_bp, url_prefix="/api/users")
    app.register_blueprint(review_bp, url_prefix="/api/reviews")
    app.register_blueprint(inquiry_bp, url_prefix="/api/inquiries")
    app.register_blueprint(report_bp, url_prefix="/api/reports")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(appointment_bp, url_prefix="/api/appointments")

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        if os.getenv("RENDER", "").lower() == "true":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response

    return app
