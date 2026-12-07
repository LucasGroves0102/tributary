"""The crawl queue in Postgres (db/migrations/020_doc_crawl.sql, doc_fetcher.crawl_db). Skipped
unless TEST_DATABASE_URL is set; every test is rolled back."""

import gzip
import os
from datetime import date, timedelta

import pytest

from doc_fetcher import crawl_db
from doc_fetcher.crawl_fetch import Fetched
from doc_fetcher.db import Blob
from doc_fetcher.index import Exhibit, FilingIndex

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

TRACKED, OPERATING, NO_GOLD = "9000000201", "9000000202", "9000000203"
SINCE = date(2021, 10, 20)
ITEMS = ["2.02", "7.01", "8.01"]
LEASE = timedelta(minutes=30)


def submission(conn, acc, cik, form, filed, items=None, primary="doc.htm"):
    conn.execute(
        "INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
        " report_date, primary_document, items) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (acc, cik, form, filed, filed - timedelta(days=30), primary, items))


@pytest.fixture
def conn():
    with psycopg.connect(DSN, autocommit=True) as c, c.transaction(force_rollback=True):
        for cid, tracked in ((TRACKED, True), (OPERATING, False), (NO_GOLD, False)):
            c.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked)"
                      " VALUES (%s, %s, %s, %s)", (cid, f"Test {cid}", cid, tracked))
            c.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                      (cid, cid))
        for cid in (TRACKED, OPERATING):
            c.execute(
                "INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
                " period_end, value, unit, value_source, source_tag, accession_no, form, filed,"
                " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-01-01',"
                " '2026-03-31', 1, 'USD', 'reported', 'us-gaap:X', 'x', '10-Q', '2026-04-30',"
                " ARRAY['x'], now())", (cid,))
        yield c


def queued(conn):
    return {r[0]: r[1:] for r in conn.execute(
        "SELECT accession_no, cik, form, priority, status FROM ops.doc_crawl_targets"
        " WHERE accession_no LIKE 'tc-%'")}


def test_plan_selects_operating_companies_recent_filings(conn):
    s = submission
    s(conn, "tc-10k", TRACKED, "10-K", date(2026, 2, 1))
    s(conn, "tc-10q", OPERATING, "10-Q", date(2025, 8, 1))
    s(conn, "tc-10ka", OPERATING, "10-K/A", date(2025, 4, 1))
    s(conn, "tc-10qa", OPERATING, "10-Q/A", date(2024, 4, 1))
    s(conn, "tc-8k-results", OPERATING, "8-K", date(2025, 7, 30), items="2.02,9.01")
    s(conn, "tc-8k-unknown", OPERATING, "8-K", date(2025, 7, 30), items=None)
    s(conn, "tc-8k-officer", OPERATING, "8-K", date(2025, 7, 30), items="5.02,9.01")
    s(conn, "tc-form4", OPERATING, "4", date(2025, 7, 30))
    s(conn, "tc-old", OPERATING, "10-K", date(2021, 3, 1))
    s(conn, "tc-no-gold", NO_GOLD, "10-K", date(2026, 3, 1))
    s(conn, "tc-stored", OPERATING, "10-Q", date(2026, 5, 1))
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
        " url, content_gzip, content_sha256, size_bytes) VALUES ('tc-stored', %s, '10-Q',"
        " '2026-05-01', 'd.htm', 'u', '\\x00', 'x', 1)", (OPERATING,))
    # one filing, two filers: queued once, under the tracked company
    s(conn, "tc-joint", OPERATING, "10-K", date(2026, 3, 2))
    s(conn, "tc-joint", TRACKED, "10-K", date(2026, 3, 2))

    assert crawl_db.plan(conn, SINCE, ITEMS) >= 7
    assert queued(conn) == {
        "tc-10k": (TRACKED, "10-K", 0, "pending"),
        "tc-10q": (OPERATING, "10-Q", 1, "pending"),
        "tc-10ka": (OPERATING, "10-K/A", 1, "pending"),
        "tc-10qa": (OPERATING, "10-Q/A", 1, "pending"),
        "tc-8k-results": (OPERATING, "8-K", 1, "pending"),
        "tc-8k-unknown": (OPERATING, "8-K", 1, "pending"),
        "tc-joint": (TRACKED, "10-K", 0, "pending"),
    }
    assert crawl_db.plan(conn, SINCE, ITEMS) == 0  # idempotent
    crawl_db.plan(conn, SINCE, None)  # every 8-K
    assert "tc-8k-officer" in queued(conn)
    assert conn.execute("SELECT planned_at IS NOT NULL FROM ops.doc_crawl_control").fetchone()[0]


def plan_three(conn):
    submission(conn, "tc-a", OPERATING, "10-Q", date(2026, 5, 1))
    submission(conn, "tc-b", OPERATING, "10-K", date(2026, 2, 1))
    submission(conn, "tc-c", TRACKED, "10-Q", date(2024, 5, 1))
    conn.execute("DELETE FROM ops.doc_crawl_targets")  # only this test's targets
    crawl_db.plan(conn, SINCE, ITEMS)


def test_claim_order_lease_and_backoff(conn):
    plan_three(conn)
    first = crawl_db.claim(conn, 2, LEASE)
    # tracked companies first, then most recent first
    assert [t.accession_no for t in first] == ["tc-c", "tc-a"]
    assert first[0].primary_document == "doc.htm"
    assert first[0].report_date == date(2024, 4, 1)
    assert [t.accession_no for t in crawl_db.claim(conn, 5, LEASE)] == ["tc-b"]
    assert crawl_db.claim(conn, 5, LEASE) == []

    # a crashed run's claims come back once the lease expires
    conn.execute("UPDATE ops.doc_crawl_targets SET claimed_at = now() - interval '1 hour'"
                 " WHERE accession_no = 'tc-a'")
    assert [t.accession_no for t in crawl_db.claim(conn, 5, LEASE)] == ["tc-a"]

    crawl_db.retry_later(conn, "tc-a", "ReadTimeout", timedelta(minutes=10))
    crawl_db.release(conn, ["tc-b"])
    assert [t.accession_no for t in crawl_db.claim(conn, 5, LEASE)] == ["tc-b"]
    conn.execute("UPDATE ops.doc_crawl_targets SET not_before = now() - interval '1 s'"
                 " WHERE accession_no = 'tc-a'")
    again = crawl_db.claim(conn, 5, LEASE)
    assert [(t.accession_no, t.attempts) for t in again] == [("tc-a", 1)]

    crawl_db.finish(conn, "tc-a", "failed", "HTTPStatusError: 404")
    crawl_db.finish(conn, "tc-b", "skipped", "Unusable: over 100 MB")
    assert crawl_db.remaining(conn) == 1  # tc-c, still claimed
    assert queued(conn)["tc-a"][3] == "failed"


def test_store_publish_and_ops_views(conn):
    plan_three(conn)
    targets = {t.accession_no: t for t in crawl_db.claim(conn, 5, LEASE)}
    doc = Blob.of(b"<html>10-Q</html>")
    index = FilingIndex(date(2026, 5, 1), None, "doc.htm", "https://sec/doc.htm")
    ex = Exhibit("EX-99.1", "PRESS RELEASE", "pr.htm", "https://sec/pr.htm")
    fetched = Fetched(index, doc, [(ex, Blob.of(b"<html>press</html>"))], 3)
    crawl_db.store(conn, targets["tc-a"], fetched)
    crawl_db.store(conn, targets["tc-a"], fetched)  # a retried batch: no duplicate rows

    stored = conn.execute("SELECT content_gzip, size_bytes FROM bronze.filing_documents"
                          " WHERE accession_no = 'tc-a'").fetchone()
    assert gzip.decompress(stored[0]) == b"<html>10-Q</html>"
    assert conn.execute("SELECT count(*) FROM bronze.filing_exhibits"
                        " WHERE accession_no = 'tc-a'").fetchone()[0] == 1

    events = crawl_db.unpublished(conn, 10)
    assert [e["accession_no"] for e in events] == ["tc-a"]
    assert events[0] == {"accession_no": "tc-a", "cik": OPERATING, "form": "10-Q",
                         "document_name": "doc.htm", "url": "https://sec/doc.htm",
                         "content_sha256": doc.sha256, "size_bytes": doc.size}
    crawl_db.mark_published(conn, ["tc-a"])
    assert crawl_db.unpublished(conn, 10) == []

    assert crawl_db.already_stored(conn, ["tc-a", "tc-b"]) == {"tc-a"}
    crawl_db.mark_already_stored(conn, ["tc-b"])
    crawl_db.finish(conn, "tc-c", "failed", "HTTPStatusError: 404")
    crawl_db.report(conn, "running", 300 * 10**9, 50 * 10**9)
    assert crawl_db.control(conn).paused is False

    conn.execute("SET LOCAL ROLE ops_reader")  # what Grafana and ops-exporter log in as
    progress = {r[0]: r[1:] for r in conn.execute(
        "SELECT form, targets, done, remaining, failed, files, raw_bytes, stored_bytes"
        " FROM ops.doc_crawl_progress WHERE year = 2026")}
    raw = doc.size + len(b"<html>press</html>")
    assert progress["10-Q"][:6] == (1, 1, 0, 0, 2, raw)
    assert progress["10-K"][:4] == (1, 1, 0, 0)  # already stored by doc-fetcher
    status = conn.execute(
        "SELECT state, disk_free_bytes, targets, done, remaining, failed, unpublished,"
        " raw_bytes, finished_last_hour, compression_ratio IS NOT NULL,"
        " projected_stored_bytes >= stored_bytes FROM ops.doc_crawl_status").fetchone()
    assert status == ("running", 300 * 10**9, 3, 2, 0, 1, 0, raw, 3, True, True)
    conn.execute("RESET ROLE")


def test_catchup_status_reads_every_kind(conn):
    rows = {r[0]: r[1:] for r in crawl_db.catchup_status(conn)}
    assert set(rows) == {"parser", "passages", "diffs", "gold", "check_financials",
                         "check_segments", "check_sections", "statements", "known", "releases",
                         "gate"}
    assert all(isinstance(r[4], float) for r in rows.values())


# every scheduled job's output (migration 171) ---------------------------------------------------

OUTPUTS = {"filings recheck", "daily index check", "submissions history", "company identity",
           "companyfacts",
           "extremes", "coverage", "trust count", "segments and gold catch-up",
           "search index and What changed", "business peers", "6-K covers"}  # 235
TRUST_COUNTS = ("figures, since_ixbrl, reported, linked, agreeing, disagreeing,"
                " filings_gated, facts_gated, facts_agree, facts_disagree, facts_not_located,"
                " facts_not_applicable")


def outputs(conn):
    return {r[0]: r[1:] for r in crawl_db.pipeline_outputs(conn)}


def test_pipeline_outputs_flag_a_job_that_never_ran_or_stopped(conn):
    # hermes on 2026-12-02: ops.trust_runs empty (the bulk job swallowed the error nightly)
    conn.execute("DELETE FROM ops.trust_runs; DELETE FROM ops.coverage_runs;"
                 " DELETE FROM ops.catchup_runs")
    conn.execute("INSERT INTO ops.coverage_runs (run_at, listed, gaps)"
                 " VALUES (now() - interval '31 hours', 1, 0)")
    conn.execute("INSERT INTO ops.catchup_runs (kind, run_at, version, behind)"
                 " VALUES ('gold', now() - interval '5 hours', '1', 0),"
                 "        ('diffs', now() - interval '50 minutes', '1', 0)")
    conn.execute("DELETE FROM ops.company_loads; DELETE FROM ops.cover_runs")
    # the bulk job stopped 31 hours ago while the financials job checked a payload just now
    conn.execute("DELETE FROM bronze.bulk_loads")
    conn.execute("INSERT INTO bronze.bulk_loads (source, last_modified, started_at, updated_at,"
                 " completed_at, checked_at) VALUES ('https://www.sec.gov/x/companyfacts.zip',"
                 " 'Mon', now() - interval '31 hours', now() - interval '31 hours',"
                 " now() - interval '31 hours', now() - interval '31 hours')")
    conn.execute("INSERT INTO bronze.company_facts (cik, payload_sha256, payload, source,"
                 " fetched_at, last_checked_at) VALUES ('9000000201', 'sha', '{}', 'api', now(),"
                 " now())")
    rows = outputs(conn)
    assert set(rows) == OUTPUTS
    assert rows["companyfacts"][2] is True
    assert rows["trust count"] == ("financials-bulk", None, True)
    assert rows["company identity"] == ("companies", None, True)  # the nightly job never recorded
    assert rows["6-K covers"] == ("covers-recent", None, True)    # 235: nor the covers run
    job, age, stale = rows["coverage"]
    assert (job, stale) == ("financials-bulk", True) and age == pytest.approx(31 * 3600, abs=5)
    assert rows["segments and gold catch-up"][2] is True       # hourly job, 5 hours since
    assert rows["search index and What changed"][2] is False   # ran 50 minutes ago

    conn.execute(f"INSERT INTO ops.trust_runs (run_at, {TRUST_COUNTS})"
                 " VALUES (now() - interval '1 hour', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)")
    conn.execute("INSERT INTO ops.coverage_runs (run_at, listed, gaps)"
                 " VALUES (now() - interval '7 hours', 1, 0)")
    conn.execute("INSERT INTO ops.catchup_runs (kind, run_at, version, behind)"
                 " VALUES ('check_segments', now() - interval '20 minutes', '1', 0)")
    rows = outputs(conn)
    assert [rows[o][2] for o in ("trust count", "coverage", "segments and gold catch-up")] \
        == [False, False, False]

    conn.execute("SET LOCAL ROLE ops_reader")  # what ops-exporter logs in as
    assert conn.execute("SELECT count(*) FROM ops.pipeline_outputs").fetchone()[0] == len(OUTPUTS)
    conn.execute("RESET ROLE")


def test_a_weekend_without_a_new_companyfacts_zip_is_no_stopped_job(conn):
    """The SEC rebuilds companyfacts.zip on weeknights only: by Monday morning the last new zip
    is 72 hours old, while the bulk job checked it (304) an hour ago."""
    conn.execute("DELETE FROM bronze.bulk_loads")
    conn.execute("INSERT INTO bronze.bulk_loads (source, last_modified, started_at, updated_at,"
                 " completed_at, checked_at) VALUES ('https://www.sec.gov/x/companyfacts.zip',"
                 " 'Sat', now() - interval '72 hours', now() - interval '72 hours',"
                 " now() - interval '72 hours', now() - interval '1 hour')")
    job, age, stale = outputs(conn)["companyfacts"]
    assert (job, stale) == ("financials-bulk", False)
    assert age == pytest.approx(3600, abs=5)


def test_the_recheck_is_judged_weekdays_from_nine_new_york(conn):
    def expected(at):
        return conn.execute("SELECT ops.recheck_expected(%s::timestamptz)", (at,)).fetchone()[0]
    assert expected("2026-12-02 22:02-05") is True    # a Wednesday evening
    assert expected("2026-12-02 08:59-05") is False   # before the 6:05-8:05 runs had a chance
    assert expected("2026-12-05 12:00-05") is False   # Saturday
    assert expected("2026-12-07 09:00-05") is True    # Monday
    assert expected("2026-07-06 12:59+00") is False   # 08:59 EDT
    assert expected("2026-07-06 13:00+00") is True    # 09:00 EDT

    def stale(evidence, judged):
        return conn.execute(
            "SELECT ops.output_stale(%s::timestamptz, interval '3 hours', %s,"
            " '2026-12-02 22:02-05')", (evidence, judged)).fetchone()[0]
    assert stale("2026-12-02 09:05-05", True) is True   # hermes, finding 1
    assert stale("2026-12-02 21:05-05", True) is False
    assert stale(None, True) is True
    assert stale("2026-12-02 09:05-05", False) is False


# foreign filers (migration 095) ------------------------------------------------------------------

def results(conn, period, filed, fye, document, description=None) -> bool:
    return conn.execute("SELECT ops.results_release(%s, %s, %s, %s, %s)",
                        (period, filed, fye, document, description)).fetchone()[0]


def test_results_release_rule(conn):
    d = date.fromisoformat
    # A: a fiscal quarter's end (52-53 week quarters too), filed 8-120 days on
    assert results(conn, d("2026-09-30"), d("2026-10-15"), "1231", "tsm-20261015x6k.htm")
    assert results(conn, d("2025-09-28"), d("2025-10-15"), "1231", "form6-k.htm", "6-K")  # ASML
    assert results(conn, d("2026-04-30"), d("2026-06-13"), "1031", "form6xk.htm")  # FYE October
    assert not results(conn, d("2026-04-30"), d("2026-06-13"), "1231", "form6xk.htm")
    assert results(conn, d("2026-03-31"), d("2026-05-08"), None, "x.htm")  # no FYE: December
    assert not results(conn, d("2026-09-30"), d("2026-10-05"), "1231", "x.htm")  # 5 days: monthly
    assert not results(conn, d("2026-06-30"), d("2026-11-01"), "1231", "x.htm")  # 124 days
    assert not results(conn, d("2026-09-15"), d("2026-10-15"), "1231", "x.htm")
    assert not results(conn, d("2026-11-12"), d("2026-11-12"), "1231", "board.htm", "6-K")
    # B: the name or description says results, and nothing a notice says
    for document, description in (("a8880w.htm", "1ST QUARTER RESULTS"),
                                  ("a0058u.htm", "PRELIMINARY RESULTS"),
                                  ("a8492c.htm", "3RD QUARTER TRADING STATEMENT"),
                                  ("a2q26earningsreleaseerpt.htm", "6-K"),
                                  ("a0595o.htm", "HALF-YEAR FINANCIAL REPORT"),
                                  ("x.htm", "Q3 2026 TRADING UPDATE")):
        assert results(conn, d("2026-07-28"), d("2026-07-28"), "1231", document, description), \
            description
    for document, description in (("a2523b.htm", "NOTICE OF Q1 2023 RESULTS"),
                                  ("nomad2026agmvotingresults.htm", "6-K"),
                                  ("a7916f.htm", "2016 EU-WIDE STRESS TEST RESULTS"),
                                  ("a4972s.htm", "ANNUAL FINANCIAL REPORT ON FORM 20-F 2025"),
                                  ("a6kalamosdeclaresquarterly.htm", "6-K"),
                                  ("ntz_3q_2025_dates1.htm", "6-K"),
                                  ("a6-kxq126conferencecall.htm", "6-K"),
                                  ("crh201603316k4.htm", "BLOCKLISTING INTERIM REVIEW")):
        assert not results(conn, d("2026-07-28"), d("2026-07-28"), "1231", document,
                           description), description
    assert not results(conn, None, None, None, None, None)
    # C: never a Brazilian CVM 358 insider report (monthly, so at quarter ends too) or a notice
    assert not results(conn, d("2026-09-30"), d("2026-10-13"), "1231", "bakcvm358sep26_6k1.htm")
    assert not results(conn, d("2026-10-01"), d("2026-10-02"), "1231",
                       "notification_of_q326_er_.htm", "6-K")
    assert not results(conn, d("2021-03-01"), d("2021-03-03"), "1231",
                       "q12021boughtdealclosingmcr.htm", "6-K")


def test_plan_adds_foreign_annual_reports_and_results_releases(conn):
    s = submission
    s(conn, "tc-20f", OPERATING, "20-F", date(2026, 4, 16))
    s(conn, "tc-20fa", OPERATING, "20-F/A", date(2026, 5, 20))
    s(conn, "tc-40f", OPERATING, "40-F", date(2026, 3, 10))
    s(conn, "tc-40fa", OPERATING, "40-F/A", date(2026, 3, 30))
    s(conn, "tc-20f-no-gold", NO_GOLD, "20-F", date(2026, 4, 16))
    for acc, period, filed, primary, description in (
            ("tc-6k-q3", "2026-09-30", "2026-10-15", "tsm-20261015x6k.htm", "6-K"),
            ("tc-6k-rns", "2026-07-28", "2026-07-28", "a0595o.htm", "HALF-YEAR FINANCIAL REPORT"),
            ("tc-6k-board", "2026-11-12", "2026-11-12", "board.htm", "6-K"),
            ("tc-6k-notice", "2026-04-11", "2026-04-11", "a2171c.htm", "NOTICE OF RESULTS")):
        conn.execute(
            "INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
            " report_date, primary_document, primary_doc_description) VALUES"
            " (%s, %s, '6-K', %s, %s, %s, %s)", (acc, OPERATING, filed, period, primary,
                                                description))
    s(conn, "tc-6ka", OPERATING, "6-K/A", date(2026, 10, 20))
    crawl_db.plan(conn, SINCE, ITEMS)
    got = {a: f for a, (_, f, _, _) in queued(conn).items()}
    assert got == {"tc-20f": "20-F", "tc-20fa": "20-F/A", "tc-40f": "40-F", "tc-40fa": "40-F/A",
                   "tc-6k-q3": "6-K", "tc-6k-rns": "6-K"}


def test_plan_takes_8k_and_6k_amendments_by_their_originals_rules(conn):
    """258 (finding 199): no 8-K/A or 6-K/A was planned, so IAMGOLD's Q2 2024 results release,
    its 6-K/A (q220246k.htm, "6-K/A", dated 2024-06-30, filed 2024-08-08), was never read. An
    8-K/A is taken by the 8-K's items, a 6-K/A by ops.results_release (rules A-C)."""
    s = submission
    s(conn, "tc-8ka-results", OPERATING, "8-K/A", date(2025, 8, 4), items="2.02,9.01")
    s(conn, "tc-8ka-unknown", OPERATING, "8-K/A", date(2025, 8, 4), items=None)
    s(conn, "tc-8ka-vote", OPERATING, "8-K/A", date(2025, 8, 4), items="5.07")
    for acc, period, filed, primary, description in (
            ("tc-6ka-q2", "2024-06-30", "2024-08-08", "q220246k.htm", "6-K/A"),
            ("tc-6ka-board", "2024-08-09", "2024-08-09", "form6ka.htm", "6-K/A")):
        conn.execute(
            "INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
            " report_date, primary_document, primary_doc_description) VALUES"
            " (%s, %s, '6-K/A', %s, %s, %s, %s)", (acc, OPERATING, filed, period, primary,
                                                  description))
    crawl_db.plan(conn, SINCE, ITEMS)
    got = {a: f for a, (_, f, _, _) in queued(conn).items() if "ka-" in a}
    assert got == {"tc-8ka-results": "8-K/A", "tc-8ka-unknown": "8-K/A", "tc-6ka-q2": "6-K/A"}
    crawl_db.plan(conn, SINCE, None)  # every 8-K, and so every 8-K/A
    assert "tc-8ka-vote" in queued(conn) and "tc-6ka-board" not in queued(conn)


def test_plan_adds_transition_reports_once_the_owner_turns_them_on(conn):
    """204: 10-KT, 10-QT and their amendments (Ferguson's, Greif's, AnaptysBio's annual reports
    for the period between two fiscal years) were never planned; the backfill (167 on hermes)
    waits for the owner's switch, ops.doc_crawl_control.transition_reports."""
    for acc, form in (("tc-10kt", "10-KT"), ("tc-10kta", "10-KT/A"), ("tc-10qt", "10-QT"),
                      ("tc-10qta", "10-QT/A")):
        submission(conn, acc, OPERATING, form, date(2026, 2, 27))
    crawl_db.plan(conn, SINCE, ITEMS)
    assert not {"tc-10kt", "tc-10kta", "tc-10qt", "tc-10qta"} & set(queued(conn))
    conn.execute("UPDATE ops.doc_crawl_control SET transition_reports = true")
    crawl_db.plan(conn, SINCE, ITEMS)
    got = {a: f for a, (_, f, _, _) in queued(conn).items() if a.startswith("tc-10")}
    assert got == {"tc-10kt": "10-KT", "tc-10kta": "10-KT/A", "tc-10qt": "10-QT",
                   "tc-10qta": "10-QT/A"}


def test_a_failed_live_fetch_is_recorded_once_per_attempt(conn):
    """187: one row per attempt; a replayed message's first attempt is recorded once."""
    from doc_fetcher.db import record_live_failure

    acc = "0009000202-26-000001"
    for _ in range(2):
        record_live_failure(conn, acc, 1, OPERATING, "8-K", "sec",
                            "HTTPStatusError: Server error '503 Service Unavailable'", True)
    record_live_failure(conn, acc, 2, OPERATING, "8-K", "invalid", "x" * 600, False)
    rows = conn.execute("SELECT attempt, reason, length(error), retrying FROM"
                        " ops.live_fetch_failures WHERE accession_no = %s ORDER BY 1",
                        (acc,)).fetchall()
    assert rows == [(1, "sec", 55, True), (2, "invalid", 500, False)]
    with pytest.raises(psycopg.errors.CheckViolation):
        record_live_failure(conn, acc, 3, OPERATING, "8-K", "timeout", "?", False)


def test_companyfacts_lag_reads_a_tracked_companys_filing_its_facts_lack(conn):
    """188: the view doc-crawler reports hourly for CompanyFactsBehindEdgar; tracked only."""
    conn.execute(
        "INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at, payload,"
        " kafka_partition, kafka_offset) VALUES"
        " ('0009000201-26-000001', %s, '10-Q', now() - interval '4 days', '{}', 0, 0),"
        " ('0009000202-26-000001', %s, '10-Q', now() - interval '4 days', '{}', 0, 1)",
        (TRACKED, OPERATING))
    rows = {r[0]: r[1:] for r in crawl_db.companyfacts_lag(conn)}
    company, missing, behind = rows[TRACKED]
    assert (company, missing) == (f"Test {TRACKED}", 1)
    assert behind == pytest.approx(4 * 86400, abs=60)
    assert OPERATING not in rows  # not tracked



def test_insider_gaps_count_an_operating_companys_filing_a_run_should_have_taken(conn):
    """192: the view doc-crawler reports hourly for InsiderFilingsOverdue."""
    before = crawl_db.insider_gaps(conn)
    conn.execute("UPDATE gold.quarterly_financials SET ingested_at = now() - interval '3 days'"
                 " WHERE company_id = %s", (OPERATING,))  # operating for three days
    conn.execute(
        "INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date) VALUES"
        " ('0009000301-26-000001', %s, '4', current_date - 30),"
        " ('0009000302-26-000001', %s, '4', current_date)", (OPERATING, OPERATING))
    overdue, failed, missing = crawl_db.insider_gaps(conn)
    assert (overdue, failed, missing) == (before[0] + 1, before[1], before[2] + 2)
