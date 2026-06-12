from __future__ import annotations

import importlib
import io
import os
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

PROJECT_ROOT = Path(__file__).resolve().parents[1]
initial_migration = importlib.import_module(
    "news_scor.db.migrations.versions.20260612_0001_create_analysis_tables"
)


def alembic_config(database_url: str | None = None) -> Config:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    if database_url is not None:
        config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_alembic_has_single_head_revision() -> None:
    script = ScriptDirectory.from_config(alembic_config())

    assert script.get_heads() == ["20260612_0001"]


def test_initial_migration_renders_postgresql_sql() -> None:
    output = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql",
        opts={"as_sql": True, "output_buffer": output},
    )
    operations = Operations(context)
    original_op = initial_migration.op

    initial_migration.op = operations
    try:
        initial_migration.upgrade()
    finally:
        initial_migration.op = original_op

    migration_sql = output.getvalue()

    assert "CREATE TABLE analysis_runs" in migration_sql
    assert "CREATE TABLE news_items" in migration_sql
    assert "CREATE TABLE clusters" in migration_sql
    assert "CREATE TABLE analysis_results" in migration_sql
    assert "CREATE INDEX ix_news_items_analysis_run_id" in migration_sql
    assert "CREATE INDEX ix_clusters_analysis_run_id" in migration_sql
    assert "CREATE INDEX ix_analysis_results_analysis_run_id" in migration_sql
    assert "uq_clusters_analysis_run_cluster" in migration_sql
    assert "uq_analysis_results_news_item_id" in migration_sql


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL") or os.getenv("ALLOW_DESTRUCTIVE_DB_TESTS") != "1",
    reason="PostgreSQL migration test requires TEST_DATABASE_URL and ALLOW_DESTRUCTIVE_DB_TESTS=1.",
)
def test_alembic_migrations_apply_to_empty_postgresql_database() -> None:
    database_url = os.environ["TEST_DATABASE_URL"]
    engine = sa.create_engine(database_url)

    with engine.begin() as connection:
        connection.execute(sa.text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(sa.text("CREATE SCHEMA public"))

    command.upgrade(alembic_config(database_url), "head")

    inspector = inspect(engine)
    assert set(inspector.get_table_names()) == {
        "alembic_version",
        "analysis_runs",
        "news_items",
        "clusters",
        "analysis_results",
    }

    command.downgrade(alembic_config(database_url), "base")

    assert inspect(engine).get_table_names() == ["alembic_version"]
