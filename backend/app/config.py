import os
from datetime import timedelta


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "local-only-change-before-deploy")
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///estatex.db")
    SQLALCHEMY_DATABASE_URI = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "local-only-jwt-change-before-deploy")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)

    # Browser sessions use HttpOnly cookies. Access/refresh JWTs are never
    # exposed to frontend JavaScript or returned in production JSON payloads.
    JWT_TOKEN_LOCATION = ["cookies"]
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_COOKIE_SECURE = os.getenv(
        "JWT_COOKIE_SECURE",
        "true" if os.getenv("RENDER", "").lower() == "true" else "false",
    ).lower() == "true"
    JWT_COOKIE_SAMESITE = "Lax"
    JWT_ACCESS_COOKIE_PATH = "/api/"
    JWT_REFRESH_COOKIE_PATH = "/api/auth"
    # The CSRF values are intentionally readable by same-origin frontend JS.
    # The JWT cookies themselves remain HttpOnly.
    JWT_ACCESS_CSRF_COOKIE_PATH = "/"
    JWT_REFRESH_CSRF_COOKIE_PATH = "/"
    JWT_ACCESS_CSRF_HEADER_NAME = "X-CSRF-TOKEN"
    JWT_REFRESH_CSRF_HEADER_NAME = "X-CSRF-TOKEN"

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    AUTH_EMAIL_VERIFICATION_REQUIRED = True
    # SMTP settings are required for email verification and password recovery.
    MAIL_SERVER = os.getenv("MAIL_SERVER")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER")
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_TIMEOUT = int(os.getenv("MAIL_TIMEOUT", "10"))
    AIZAD_PARTNER_NOTIFY_EMAIL = os.getenv("AIZAD_PARTNER_NOTIFY_EMAIL")
    FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "http://localhost:5173").rstrip("/")

    # Cloudinary is optional in local development; the upload API returns 503
    # until all three credentials are configured.
    CLOUDINARY_CLOUD_NAME = os.getenv("CLOUDINARY_CLOUD_NAME")
    CLOUDINARY_API_KEY = os.getenv("CLOUDINARY_API_KEY")
    CLOUDINARY_API_SECRET = os.getenv("CLOUDINARY_API_SECRET")
