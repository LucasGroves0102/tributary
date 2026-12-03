"""facts_fetcher.trust against a migrated database (168): the nightly job's own path records one
run, on an empty ops.trust_runs too (from 2026-11-28 to 12-03 it recorded none). Rolled back."""

import os

import pytest

from facts_fetcher import trust

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")


def test_refresh_records_one_run_on_an_empty_table_and_returns_it(conn):
    conn.execute("DELETE FROM ops.trust_runs")
    run = trust.refresh(conn)
    assert run and run["figures"] is not None and run["reported"] is not None
    assert conn.execute("SELECT count(*) FROM ops.trust_runs").fetchone()[0] == 1
    second = trust.refresh(conn)
    assert second["run_at"] > run["run_at"]
    assert conn.execute("SELECT count(*) FROM ops.trust_runs").fetchone()[0] == 2


def test_refresh_quietly_logs_the_counts(conn, caplog):
    conn.execute("DELETE FROM ops.trust_runs")
    with caplog.at_level("INFO", logger="facts_fetcher.trust"):
        trust.refresh_quietly(conn)
    assert "trust numbers refreshed:" in caplog.text and "None of None" not in caplog.text
