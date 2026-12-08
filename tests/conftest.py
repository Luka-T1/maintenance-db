"""Test fixtures.

Postgres is provided, in order of preference, by:
1. TEST_DATABASE_URL  (CI service container or any local server; a throw-away schema is created
   inside it and dropped afterwards, existing objects are not touched),
2. a disposable container started with testcontainers (needs a running Docker daemon),
3. otherwise every database test is skipped with an explanatory message.
"""

from __future__ import annotations

import os
import uuid
from datetime import date
from pathlib import Path

import psycopg
import pytest

from maintenance_db.seed import Config, generate

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL = ROOT / "schema.sql"
QUERY_DIR = ROOT / "queries"

# Small but statistically meaningful data set; deterministic.
TEST_CONFIG = Config(
    plants=2, machines_per_plant=4, days=120, start=date(2025, 1, 1), random_seed=42
)


def _docker_ready() -> bool:
    try:
        import docker

        docker.from_env().ping()
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def server_dsn():
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        yield url
        return
    if _docker_ready():
        from testcontainers.postgres import PostgresContainer

        with PostgresContainer("postgres:16-alpine") as pg:
            host = pg.get_container_host_ip()
            port = pg.get_exposed_port(5432)
            yield f"postgresql://{pg.username}:{pg.password}@{host}:{port}/{pg.dbname}"
        return
    pytest.skip("No PostgreSQL available: set TEST_DATABASE_URL or start Docker")


@pytest.fixture(scope="session")
def db(server_dsn):
    """Connection whose search_path points to a fresh schema holding schema.sql and seed data."""
    schema = f"mdb_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(server_dsn, autocommit=True) as admin:
        admin.execute(f'CREATE SCHEMA "{schema}"')
    options = f"-c search_path={schema}"
    conn = psycopg.connect(server_dsn, autocommit=True, options=options)
    conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
    with psycopg.connect(server_dsn, options=options) as seeder:
        generate(seeder, TEST_CONFIG)
    try:
        yield conn
    finally:
        conn.close()
        with psycopg.connect(server_dsn, autocommit=True) as admin:
            admin.execute(f'DROP SCHEMA "{schema}" CASCADE')
