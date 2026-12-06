import os
from datetime import timedelta

class Config:
    # Render injects generated secrets through environment variables.
    # Local fallbacks are for development only and must never be used in production.
    SECRET_KEY = os.getenv("SECRET_KEY", "local-only-change-before-deploy")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///estatex.db").replace(
        "postgres://", "postgresql://", 1
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "local-only-jwt-change-before-deploy")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=24)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)
