from pathlib import Path

import pytest

QUERY_DIR = Path(__file__).resolve().parents[1] / "queries"

QUERY_FILES = sorted(QUERY_DIR.glob("*.sql"))


def test_there_are_twenty_queries():
    assert len(QUERY_FILES) == 20


@pytest.mark.parametrize("path", QUERY_FILES, ids=lambda p: p.stem)
def test_query_documents_business_question(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("-- Q"), "first line must be a '-- Qnn: title' comment"
    assert "-- Business question:" in text


@pytest.mark.parametrize("path", QUERY_FILES, ids=lambda p: p.stem)
def test_query_runs_and_returns_rows(db, path):
    cur = db.execute(path.read_text(encoding="utf-8"))
    rows = cur.fetchall()
    assert cur.description, "query must return columns"
    assert rows, f"{path.name} returned no rows on the seeded test data"
