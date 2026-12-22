"""Import a licensed/curated AIZAD CSV feed into the project intelligence table.

Usage from backend/: python ingest_pune_csv.py data/pune_project_leads.csv
"""
import csv
import sys
from pathlib import Path

from app import create_app, db
from app.market_intelligence import RealEstateProject, _date, _validate


def main(path):
    app = create_app()
    with app.app_context(), open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required_columns = {"source_key", "external_id", "name", "locality", "source_name", "source_url"}
        if not required_columns.issubset(set(reader.fieldnames or [])):
            raise SystemExit("CSV is missing required columns: " + ", ".join(sorted(required_columns)))
        inserted = updated = 0
        for line, row in enumerate(reader, start=2):
            row = {key: (value.strip() if isinstance(value, str) else value) for key, value in row.items()}
            row = {key: value for key, value in row.items() if value != ""}
            try:
                _validate(row)
                project = RealEstateProject.query.filter_by(
                    source_key=row["source_key"], external_id=row["external_id"]
                ).first()
                if project is None:
                    project = RealEstateProject(
                        source_key=row["source_key"], external_id=row["external_id"],
                        name=row["name"], locality=row["locality"],
                        source_name=row["source_name"], source_url=row["source_url"],
                    )
                    db.session.add(project)
                    inserted += 1
                else:
                    updated += 1
                for key in (
                    "name", "developer", "rera_number", "city", "locality", "project_status",
                    "listing_type", "availability_status", "property_types", "configurations",
                    "price_min", "price_max", "monthly_rent_min", "monthly_rent_max",
                    "source_name", "source_url", "verification_status", "notes",
                ):
                    if key in row:
                        setattr(project, key, row[key])
                for key in ("possession_date", "registered_on"):
                    if key in row:
                        setattr(project, key, _date(row[key]))
            except (ValueError, TypeError, OverflowError) as exc:
                db.session.rollback()
                raise SystemExit(f"CSV line {line}: {exc}") from exc
        db.session.commit()
        print(f"AIZAD import complete: {inserted} inserted, {updated} updated.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        raise SystemExit("Usage: python ingest_pune_csv.py path/to/feed.csv")
    main(sys.argv[1])
