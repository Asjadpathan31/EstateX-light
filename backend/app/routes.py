from flask import Blueprint, jsonify
from sqlalchemy import text
from . import db

main = Blueprint("main", __name__)


@main.route("/")
def home():
    return jsonify({"message": "EstateX API Running", "version": "3.1"})


@main.route("/api/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception:
        db.session.rollback()
        return jsonify({"status": "unavailable", "database": "disconnected"}), 503
