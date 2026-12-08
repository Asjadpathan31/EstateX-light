import pytest

from app import get_client_ip


def test_render_rate_limit_uses_first_forwarded_client_ip(app, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    with app.test_request_context(
        "/",
        headers={"X-Forwarded-For": "203.0.113.10, 198.51.100.20"},
        environ_base={"REMOTE_ADDR": "192.0.2.1"},
    ):
        assert get_client_ip() == "203.0.113.10"


def test_render_rate_limit_validates_forwarded_ip_before_using_it(app, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    with app.test_request_context(
        "/",
        headers={"X-Forwarded-For": "not-an-ip, 198.51.100.20"},
        environ_base={"REMOTE_ADDR": "192.0.2.1"},
    ):
        assert get_client_ip() == "192.0.2.1"


def test_non_render_rate_limit_ignores_forwarded_header(app, monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    with app.test_request_context(
        "/",
        headers={"X-Forwarded-For": "203.0.113.10"},
        environ_base={"REMOTE_ADDR": "192.0.2.1"},
    ):
        assert get_client_ip() == "192.0.2.1"


def test_render_rate_limit_accepts_ipv6_forwarded_address(app, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    with app.test_request_context(
        "/",
        headers={"X-Forwarded-For": "2001:db8::10, 198.51.100.20"},
        environ_base={"REMOTE_ADDR": "192.0.2.1"},
    ):
        assert get_client_ip() == "2001:db8::10"
