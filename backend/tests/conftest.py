import os
import sys
from itertools import count

_test_client_ip_sequence = count(1)

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from app import create_app, db


@pytest.fixture()
def app():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "JWT_SECRET_KEY": "test-jwt-secret",
        "SQLALCHEMY_DATABASE_URI": os.getenv("TEST_DATABASE_URL", "sqlite://"),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        # Existing route tests exercise the legacy bearer-token API explicitly.
        # Dedicated cookie-session tests below verify the production default.
        "JWT_TOKEN_LOCATION": ["headers"],
        "JWT_COOKIE_CSRF_PROTECT": False,
        "AUTH_EMAIL_VERIFICATION_REQUIRED": False,
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    test_client = app.test_client()
    # Keep rate-limit counters isolated between tests while preserving the
    # real per-client limits exercised by each individual test.
    sequence = next(_test_client_ip_sequence)
    test_client.environ_base["REMOTE_ADDR"] = (
        f"10.255.{sequence // 254}.{sequence % 254 + 1}"
    )
    return test_client
