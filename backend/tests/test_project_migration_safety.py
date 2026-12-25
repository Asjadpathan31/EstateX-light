"""Regression tests for evidence-preserving project schema migrations."""
import importlib.util
from pathlib import Path

import pytest


def _load_migration():
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "0016_project_source_freshness.py"
    )
    spec = importlib.util.spec_from_file_location(
        "migration_0016_project_source_freshness", migration_path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Result:
    def __init__(self, row):
        self.row = row

    def first(self):
        return self.row


class _Connection:
    def __init__(self, dialect_name, row):
        self.dialect = type("Dialect", (), {"name": dialect_name})()
        self.row = row
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        return _Result(self.row)


def test_downgrade_refuses_to_fabricate_source_check_timestamp(monkeypatch):
    migration = _load_migration()
    connection = _Connection("postgresql", (1,))
    altered = []

    monkeypatch.setattr(migration.op, "get_bind", lambda: connection)
    monkeypatch.setattr(
        migration.op,
        "alter_column",
        lambda *args, **kwargs: altered.append((args, kwargs)),
    )

    with pytest.raises(RuntimeError, match="would fabricate source-check evidence"):
        migration.downgrade()

    assert len(connection.statements) == 1
    assert altered == []

def test_downgrade_restores_non_nullable_column_when_all_projects_are_verified(monkeypatch):
    migration = _load_migration()
    connection = _Connection("postgresql", None)
    altered = []

    monkeypatch.setattr(migration.op, "get_bind", lambda: connection)
    monkeypatch.setattr(
        migration.op,
        "alter_column",
        lambda *args, **kwargs: altered.append((args, kwargs)),
    )

    migration.downgrade()

    assert len(connection.statements) == 1
    assert len(altered) == 1
    args, kwargs = altered[0]
    assert args[:2] == ("development_projects", "source_checked_at")
    assert kwargs["nullable"] is False
