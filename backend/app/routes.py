from pathlib import Path

from flask import Blueprint, abort, current_app, jsonify, send_from_directory
from sqlalchemy import text

from . import db

main = Blueprint("main", __name__)


def _frontend_dist():
    configured = current_app.config.get("FRONTEND_DIST")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[2] / "frontend" / "dist"


def _frontend_available():
    return (_frontend_dist() / "index.html").is_file()


@main.route("/")
def home():
    if _frontend_available():
        return send_from_directory(_frontend_dist(), "index.html")
    return jsonify({"message": "EstateX API Running", "version": "3.1"})


@main.route("/<path:path>")
def frontend_fallback(path):
    # Never turn unknown API endpoints into an HTML response.
    if path == "api" or path.startswith("api/"):
        abort(404)

    dist = _frontend_dist()
    requested = dist / path
    if requested.is_file():
        return send_from_directory(dist, path)
    if (dist / "index.html").is_file():
        # React Router routes are served by the SPA entry point.
        return send_from_directory(dist, "index.html")
    abort(404)


@main.route("/api/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception:
        db.session.rollback()
        return jsonify({"status": "unavailable", "database": "disconnected"}), 503
