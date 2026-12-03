"""Acceptance times from the submissions data (migration 170) against a real Postgres; skipped
unless TEST_DATABASE_URL is set. Rolled back.

Until 2026-12-02 every stored acceptance time was 4-5 hours early (tributary_sec.acceptance_time
shifted the SEC's UTC value by the Eastern offset). Rows the fixed loader writes are marked
accepted_utc; older rows read corrected through silver.filings, and
bronze.correct_acceptance_times rewrites them."""

import json
import os
from datetime import UTC, datetime

import pytest

from company_loader.bulk import run

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

INSIDER, ACC = "0001801661", "0001801661-26-000124"
NIGHT = datetime(2026, 10, 17, 7, tzinfo=UTC)
FEED_TIME = datetime(2026, 10, 17, 1, 56, 48, tzinfo=UTC)  # the live feed's (21:56:48 EDT)


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("DELETE FROM bronze.submission_filings; DELETE FROM bronze.submissions;"
                  " DELETE FROM bronze.submissions_loads; DELETE FROM bronze.filings;"
                  " UPDATE bronze.acceptance_correction SET last_cik = '', corrected = 0")
        yield c


def loaded(conn, bulk_zip):
    with bulk_zip.open("rb") as f:
        run(conn, f, NIGHT, 500)


def times(conn):
    return (conn.execute("SELECT accepted_at, accepted_utc FROM bronze.submission_filings"
                         " WHERE accession_no = %s", (ACC,)).fetchone(),
            conn.execute("SELECT accepted_at FROM silver.filings WHERE accession_no = %s"
                         " AND cik = %s", (ACC, INSIDER)).fetchone()[0])


def test_the_loader_stores_the_secs_utc_time_and_marks_it(conn, bulk_zip):
    loaded(conn, bulk_zip)
    assert times(conn) == ((FEED_TIME, True), FEED_TIME)


def test_a_row_stored_before_the_fix_reads_corrected_then_is_rewritten(conn, bulk_zip):
    loaded(conn, bulk_zip)
    # as the old loader stored it: the Eastern offset early, unmarked
    conn.execute("UPDATE bronze.submission_filings SET accepted_at = accepted_at - interval"
                 " '4 hours', accepted_utc = NULL")
    early = datetime(2026, 10, 16, 21, 56, 48, tzinfo=UTC)
    assert times(conn) == ((early, None), FEED_TIME)  # silver reads the true time already
    stored = conn.execute("SELECT count(*) FROM bronze.submission_filings").fetchone()[0]
    assert conn.execute("SELECT ciks FROM bronze.correct_acceptance_times(1)").fetchone()[0] == 1
    while conn.execute("SELECT * FROM bronze.correct_acceptance_times(1)").fetchone()[0]:
        pass
    assert times(conn) == ((FEED_TIME, True), FEED_TIME)
    assert conn.execute("SELECT corrected FROM bronze.acceptance_correction").fetchone()[0] \
        == stored
    # a second pass changes nothing: every row is marked
    conn.execute("UPDATE bronze.acceptance_correction SET last_cik = ''")
    assert conn.execute("SELECT filings FROM bronze.correct_acceptance_times(10)").fetchone()[0] \
        == 0


def test_an_eastern_standard_time_row_is_corrected_by_five_hours(conn):
    est = datetime(2026, 2, 25, 21, 42, 19, tzinfo=UTC)  # NVIDIA's 10-K, 16:42:19 EST
    got = conn.execute("SELECT bronze.submission_accepted_at(%s - interval '5 hours', NULL),"
                       " bronze.submission_accepted_at(%s, true)", (est, est)).fetchone()
    assert got == (est, est)


def test_the_feed_and_history_agree_on_a_daily_index_row(conn, bulk_zip):
    loaded(conn, bulk_zip)
    conn.execute("INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at, payload,"
                 " kafka_partition, kafka_offset) VALUES (%s, %s, '4', '2026-10-16 04:00:00+00',"
                 " %s, 0, 0)", (ACC, INSIDER, json.dumps({"source": "daily-index"})))
    conn.execute("UPDATE bronze.submission_filings SET accepted_at = accepted_at - interval"
                 " '4 hours', accepted_utc = NULL")
    row = conn.execute("SELECT source, accepted_at FROM silver.filings WHERE accession_no = %s"
                       " AND cik = %s", (ACC, INSIDER)).fetchone()
    assert row == ("daily-index", FEED_TIME)
