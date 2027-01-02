"""Validated, repeatable CSV ingestion for licensed AIZAD project data."""
import csv
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
import click
from . import db
from .project_data_models import DevelopmentProject, ProjectDataSource, ProjectIngestionRun, ProjectOffer

PROJECT_STATUSES = {"under_construction", "ready", "new_launch", "pre_launch", "completed", "unknown"}
RERA_STATUSES = {"registered", "not_applicable", "not_verified", "unknown"}
OFFER_TYPES = {"sale", "rent", "prebooking"}
AVAILABILITY = {"available", "unavailable", "unknown"}
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 10000
TEXT_LIMITS = {
    "external_id": 160, "name": 220, "locality": 160, "source_url": 2048,
    "developer_name": 220, "rera_number": 100, "city": 100, "region": 80,
    "address": 500, "property_types": 300, "description": 5000,
    "configuration": 80, "availability_note": 500,
}


def _url(value, row, field):
    parsed = urlparse(value or "")
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise ValueError(
            f"row {row}: {field} must be an absolute http(s) URL without embedded credentials"
        )


def _integer(value, row, field, maximum=9223372036854775807):
    if not (value or "").strip():
        return None
    try:
        number = int(value)
        if number < 0 or number > maximum:
            raise ValueError()
        return number
    except ValueError:
        raise ValueError(f"row {row}: {field} must be a non-negative integer within the supported range")


def _possession(value, row):
    if not (value or "").strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(f"row {row}: possession_date must use YYYY-MM-DD")


def _checked_at(value, row, field):
    if not (value or "").strip():
        return None
    try:
        checked = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if checked.tzinfo is None:
            raise ValueError()
    except ValueError:
        raise ValueError(f"row {row}: {field} must be an ISO 8601 timestamp with timezone")
    # Permit small clock skew, but never accept a materially future-dated
    # check as evidence of a verification that has not happened yet.
    if checked > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError(f"row {row}: {field} cannot be in the future")
    return checked.astimezone(timezone.utc).replace(tzinfo=None)


def _availability_checked_at(value, row):
    return _checked_at(value, row, "availability_checked_at")


def ingest_projects_csv(csv_path, source_code, dry_run=False):
    source = ProjectDataSource.query.filter_by(code=source_code).first()
    if source is None:
        raise ValueError(f"Project data source '{source_code}' not found")
    if not source.enabled or not source.terms_reviewed or source.approval_status != "approved":
        raise ValueError(
            f"Source '{source_code}' is not approved for ingestion; complete the terms review and admin approval first"
        )
    path = Path(csv_path)
    if path.stat().st_size > MAX_CSV_BYTES:
        raise ValueError("CSV must not exceed 2 MB")
    counters = dict(projects_created=0, projects_updated=0, offers_created=0, offers_updated=0)
    errors, seen = [], 0
    run = ProjectIngestionRun(source_id=source.id, file_name=path.name, status="running")
    db.session.add(run)
    db.session.flush()
    now = datetime.utcnow()
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            required = {"external_id", "name", "locality", "source_url"}
            missing = required - set(reader.fieldnames or [])
            if missing:
                raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
            for row_no, row in enumerate(reader, start=2):
                seen += 1
                if seen > MAX_CSV_ROWS:
                    raise ValueError("CSV must not contain more than 10,000 data rows")
                try:
                    for field, maximum in TEXT_LIMITS.items():
                        value = row.get(field) or ""
                        if len(value) > maximum:
                            raise ValueError(f"row {row_no}: {field} exceeds {maximum} characters")
                    for field in required:
                        if not (row.get(field) or "").strip():
                            raise ValueError(f"row {row_no}: {field} is required")
                    _url(row["source_url"].strip(), row_no, "source_url")
                    project_status = (row.get("project_status") or "unknown").strip().lower()
                    rera_status = (row.get("rera_status") or "unknown").strip().lower()
                    offer_type = (row.get("offer_type") or "").strip().lower()
                    availability = (row.get("availability_status") or "unknown").strip().lower()
                    if project_status not in PROJECT_STATUSES:
                        raise ValueError(f"row {row_no}: invalid project_status")
                    if rera_status not in RERA_STATUSES:
                        raise ValueError(f"row {row_no}: invalid rera_status")
                    if offer_type and offer_type not in OFFER_TYPES:
                        raise ValueError(f"row {row_no}: invalid offer_type")
                    if availability not in AVAILABILITY:
                        raise ValueError(f"row {row_no}: invalid availability_status")
                    numbers = {
                        key: _integer(
                            row.get(key), row_no, key,
                            maximum=2147483647 if key in {"area_sqft", "monthly_rent", "deposit"} else 9223372036854775807,
                        )
                        for key in ("area_sqft", "price_min", "price_max", "monthly_rent", "deposit")
                    }
                    if numbers["price_min"] is not None and numbers["price_max"] is not None and numbers["price_max"] < numbers["price_min"]:
                        raise ValueError(f"row {row_no}: price_max cannot be below price_min")
                    # Validate every date before mutating an existing project record.
                    possession_date = _possession(row.get("possession_date"), row_no)
                    project_checked_at = _checked_at(row.get("project_checked_at"), row_no, "project_checked_at")
                    availability_checked_at = _availability_checked_at(row.get("availability_checked_at"), row_no)
                    project = DevelopmentProject.query.filter_by(
                        source_id=source.id, external_id=row["external_id"].strip()
                    ).first()
                    created = project is None
                    if created:
                        project = DevelopmentProject(source_id=source.id, external_id=row["external_id"].strip())
                        db.session.add(project)
                    project.name = row["name"].strip()
                    project.developer_name = (row.get("developer_name") or "").strip() or None
                    project.rera_number = (row.get("rera_number") or "").strip() or None
                    project.rera_status, project.project_status = rera_status, project_status
                    project.locality = row["locality"].strip()
                    project.city = (row.get("city") or "Pune").strip()
                    project.region = (row.get("region") or "Pune Metro").strip()
                    project.address = (row.get("address") or "").strip() or None
                    project.property_types = (row.get("property_types") or "").strip() or None
                    project.possession_date = possession_date
                    project.description = (row.get("description") or "").strip() or None
                    project.source_url, project.active = row["source_url"].strip(), True
                    # CSV upload time is not evidence that project facts were rechecked.
                    if project_checked_at is not None:
                        project.source_checked_at = project_checked_at
                    db.session.flush()
                    counters["projects_created" if created else "projects_updated"] += 1
                    if offer_type:
                        config = (row.get("configuration") or "unspecified").strip() or "unspecified"
                        offer = ProjectOffer.query.filter_by(
                            project_id=project.id, source_id=source.id,
                            offer_type=offer_type, configuration=config
                        ).first()
                        offer_created = offer is None
                        if offer is None:
                            offer = ProjectOffer(project_id=project.id, source_id=source.id,
                                                 offer_type=offer_type, configuration=config)
                            db.session.add(offer)
                        offer.area_sqft = numbers["area_sqft"]
                        offer.price_min, offer.price_max = numbers["price_min"], numbers["price_max"]
                        offer.monthly_rent, offer.deposit = numbers["monthly_rent"], numbers["deposit"]
                        offer.availability_status = availability
                        offer.availability_note = (row.get("availability_note") or "").strip() or None
                        offer.source_url, offer.source_imported_at, offer.active = row["source_url"].strip(), now, True
                        # Upload time is not evidence of when availability was actually checked.
                        offer.availability_checked_at = availability_checked_at if availability != "unknown" else None
                        counters["offers_created" if offer_created else "offers_updated"] += 1
                except ValueError as exc:
                    errors.append(str(exc))
        if dry_run:
            summary = {"status": "dry_run", "rows_seen": seen, **counters, "errors": errors}
            db.session.rollback()
            return summary
        run.rows_seen = seen
        for key, value in counters.items():
            setattr(run, key, value)
        run.status = "completed_with_errors" if errors else "completed"
        run.errors_json = json.dumps(errors[:200])
        run.finished_at = datetime.utcnow()
        db.session.commit()
        return {"status": run.status, "run_id": run.id, "rows_seen": seen, **counters, "errors": errors}
    except Exception:
        db.session.rollback()
        raise


def register_project_ingestion_commands(app):
    @app.cli.command("register-project-source")
    @click.option("--code", required=True)
    @click.option("--name", required=True)
    @click.option("--type", "source_type", required=True, type=click.Choice(["maharera", "developer", "owner", "partner", "portal"]))
    @click.option("--url", "base_url")
    @click.option("--terms-reviewed", is_flag=True)
    def register_source(code, name, source_type, base_url, terms_reviewed):
        """Register a data source; terms-reviewed requires a real licence review."""
        if base_url:
            _url(base_url, 0, "base_url")
        if ProjectDataSource.query.filter_by(code=code).first():
            raise click.ClickException(f"Source '{code}' already exists")
        db.session.add(ProjectDataSource(code=code, name=name, source_type=source_type,
                                         base_url=base_url, terms_reviewed=terms_reviewed))
        db.session.commit()
        click.echo(f"Registered source {code}")

    @app.cli.command("ingest-projects-csv")
    @click.argument("csv_path", type=click.Path(exists=True, dir_okay=False))
    @click.option("--source", "source_code", required=True)
    @click.option("--dry-run", is_flag=True)
    def ingest_command(csv_path, source_code, dry_run):
        """Import official/licensed project and offer data from a CSV file."""
        result = ingest_projects_csv(csv_path, source_code, dry_run)
        click.echo(json.dumps(result, indent=2))
        if result["errors"]:
            raise click.ClickException("Some rows failed validation; inspect the JSON report.")
