"""The nightly trust refresh (facts_fetcher.trust, migration 168) as financials-bulk calls it,
against a real Postgres; skipped unless TEST_DATABASE_URL is set. Rolled back."""

import os

import psycopg
import pytest

from facts_fetcher import trust

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")


@pytest.fixture
def conn():
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as c, \
            c.transaction(force_rollback=True):
        c.execute("DELETE FROM ops.trust_runs")
        yield c


def runs(conn):
    return conn.execute("SELECT count(*) FROM ops.trust_runs").fetchone()[0]


def test_the_nightly_refresh_records_a_run_on_an_empty_table(conn):
    # As on hermes until 2026-12-02: ops.trust_runs empty. The old query called
    # ops.refresh_trust() in a WHERE clause, once per row scanned: never, on an empty table.
    trust.refresh_quietly(conn)
    assert runs(conn) == 1
    run = trust.refresh(conn)
    assert runs(conn) == 2  # one run per refresh, not one per row already there
    assert run["run_at"] is not None and run["figures"] >= 0
    assert conn.execute("SELECT run_at FROM ops.public_trust()").fetchone()[0] == run["run_at"]
