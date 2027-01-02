import os
from pathlib import Path
import subprocess
import sys

import pytest

from app import create_app


REQUIRED_ENV_KEYS = (
    "SECRET_KEY",
    "JWT_SECRET_KEY",
    "DATABASE_URL",
    "FRONTEND_BASE_URL",
    "FRONTEND_ORIGINS",
    "MAIL_SERVER",
    "MAIL_USERNAME",
    "MAIL_PASSWORD",
    "MAIL_DEFAULT_SENDER",
    "AIZAD_PARTNER_NOTIFY_EMAIL",
)

PRODUCTION_ENV = {
    "SECRET_KEY": "production-secret-for-test-value-at-least-32",
    "JWT_SECRET_KEY": "production-jwt-secret-for-test-value-at-least-32",
    "DATABASE_URL": "postgresql://estatex:password@db.example.com/estatex",
    "FRONTEND_BASE_URL": "https://estatex.example.com",
    "FRONTEND_ORIGINS": "https://estatex.example.com",
    "MAIL_SERVER": "smtp.example.com",
    "MAIL_USERNAME": "estatex@example.com",
    "MAIL_PASSWORD": "smtp-test-password",
    "MAIL_DEFAULT_SENDER": "estatex@example.com",
    "AIZAD_PARTNER_NOTIFY_EMAIL": "ops@estatex.example.com",
    "MAIL_USE_TLS": "true",
}


def _configure_production_env(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    for key, value in PRODUCTION_ENV.items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize("missing_key", REQUIRED_ENV_KEYS)
def test_render_requires_every_production_environment_variable(monkeypatch, missing_key):
    _configure_production_env(monkeypatch)
    monkeypatch.delenv(missing_key)

    with pytest.raises(RuntimeError, match=missing_key):
        create_app()


def test_render_rejects_sqlite_database(monkeypatch):
    _configure_production_env(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/estatex.db")

    with pytest.raises(RuntimeError, match="persistent PostgreSQL"):
        create_app()


def test_render_requires_https_frontend_url(monkeypatch):
    _configure_production_env(monkeypatch)
    monkeypatch.setenv("FRONTEND_BASE_URL", "http://estatex.example.com")

    with pytest.raises(RuntimeError, match="must use HTTPS"):
        create_app()


def test_render_requires_smtp_starttls(monkeypatch):
    _configure_production_env(monkeypatch)
    monkeypatch.setenv("MAIL_USE_TLS", "false")

    with pytest.raises(RuntimeError, match="STARTTLS"):
        create_app()


def test_render_rejects_http_frontend_origin(monkeypatch):
    _configure_production_env(monkeypatch)
    monkeypatch.setenv("FRONTEND_ORIGINS", "http://estatex.example.com")

    with pytest.raises(RuntimeError, match="FRONTEND_ORIGINS.*HTTPS"):
        create_app()

def test_render_rejects_short_production_secrets(monkeypatch):
    _configure_production_env(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", "too-short")

    with pytest.raises(RuntimeError, match="at least 32 characters"):
        create_app()


def test_render_requires_distinct_production_secrets(monkeypatch):
    _configure_production_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET_KEY", PRODUCTION_ENV["SECRET_KEY"])

    with pytest.raises(RuntimeError, match="must be different"):
        create_app()


def test_render_rejects_builtin_development_secret(monkeypatch):
    _configure_production_env(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", "local-only-change-before-deploy")

    with pytest.raises(RuntimeError, match="built-in local development secrets"):
        create_app()



def _run_demo_seed_with_env(overrides):
    env = os.environ.copy()
    for key in ("AIZAD_ALLOW_DEMO_SEED", "RENDER", "DATABASE_URL"):
        env.pop(key, None)
    env.update(overrides)
    seed_script = Path(__file__).resolve().parents[1] / "seed.py"
    return subprocess.run(
        [sys.executable, str(seed_script)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_demo_seed_requires_explicit_opt_in():
    result = _run_demo_seed_with_env({})
    assert result.returncode != 0
    assert "AIZAD_ALLOW_DEMO_SEED=true" in result.stderr


def test_demo_seed_is_blocked_on_render_even_with_opt_in():
    result = _run_demo_seed_with_env({
        "AIZAD_ALLOW_DEMO_SEED": "true",
        "RENDER": "true",
    })
    assert result.returncode != 0
    assert "disabled on hosted Render" in result.stderr


def test_demo_seed_is_restricted_to_sqlite():
    result = _run_demo_seed_with_env({
        "AIZAD_ALLOW_DEMO_SEED": "true",
        "DATABASE_URL": "postgresql://example.invalid/aizad",
    })
    assert result.returncode != 0
    assert "local SQLite" in result.stderr
