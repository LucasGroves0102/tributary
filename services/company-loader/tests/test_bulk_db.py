"""Bulk submissions load against a real Postgres; skipped unless TEST_DATABASE_URL is set.
Every test runs inside a transaction that is rolled back."""

import json
import os
from datetime import UTC, date, datetime

import pytest

from company_loader.build import TickerRow, build
from company_loader.bulk import run
from company_loader.db import load

from .conftest import FIXTURES, write_zip

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

APPLE, INSIDER = "0000320193", "0001801661"
NIGHT1, NIGHT2 = datetime(2026, 10, 17, 7, tzinfo=UTC), datetime(2026, 10, 18, 7, tzinfo=UTC)


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("DELETE FROM bronze.submission_filings; DELETE FROM bronze.submissions;"
                  " DELETE FROM bronze.submissions_loads; DELETE FROM bronze.filings;"
                  " DELETE FROM silver.company_aliases; DELETE FROM silver.company_ciks;"
                  " DELETE FROM silver.companies")
        c.execute("INSERT INTO silver.companies (company_id, name, current_cik)"
                  " VALUES (%s, 'Apple Inc.', %s)", (APPLE, APPLE))
        c.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                  (APPLE, APPLE))
        yield c


def load_zip(conn, path, snapshot, max_ciks=500):
    with path.open("rb") as f:
        return run(conn, f, snapshot, max_ciks)


def count(conn, sql, *params):
    return conn.execute(sql, params).fetchone()[0]


def test_loads_history_and_metadata(conn, bulk_zip):
    counts = load_zip(conn, bulk_zip, NIGHT1)
    assert counts | {"filings": 0} == {"scanned": 3, "unchanged": 0, "loaded": 3, "filings": 0,
                                       "companies_changed": 1, "complete": True}
    assert count(conn, "SELECT count(*) FROM bronze.submission_filings WHERE cik = %s",
                 APPLE) == 5
    apple = conn.execute(
        "SELECT sic, sic_description, tickers, exchanges, fiscal_year_end,"
        " state_of_incorporation, filer_categories, entity_type FROM silver.companies"
        " WHERE company_id = %s", (APPLE,)).fetchone()
    assert apple == ("3571", "Electronic Computers", ["AAPL"], ["Nasdaq"], "0926", "CA",
                     ["Large accelerated filer"], "operating")
    names = conn.execute("SELECT alias, valid_from FROM silver.company_aliases"
                         " WHERE cik = %s ORDER BY alias", (APPLE,)).fetchall()
    assert ("APPLE COMPUTER INC", date(1994, 1, 26)) in names and len(names) == 4
    assert count(conn, "SELECT finished_at IS NOT NULL FROM bronze.submissions_loads"
                       " WHERE snapshot = %s", NIGHT1)


def test_rerun_is_a_no_op(conn, bulk_zip):
    load_zip(conn, bulk_zip, NIGHT1)
    assert load_zip(conn, bulk_zip, NIGHT1)["loaded"] == 0
    assert load_zip(conn, bulk_zip, NIGHT2)["unchanged"] == 3  # new snapshot, same content
    assert count(conn, "SELECT count(*) FROM silver.company_aliases") == 4


def test_runs_are_bounded_and_resume(conn, bulk_zip):
    first = load_zip(conn, bulk_zip, NIGHT1, max_ciks=2)
    assert (first["loaded"], first["complete"]) == (2, False)
    assert count(conn, "SELECT finished_at FROM bronze.submissions_loads") is None
    second = load_zip(conn, bulk_zip, NIGHT1, max_ciks=2)
    assert (second["loaded"], second["unchanged"], second["complete"]) == (1, 2, True)
    assert count(conn, "SELECT runs FROM bronze.submissions_loads") == 2
    assert count(conn, "SELECT ciks_loaded FROM bronze.submissions_loads") == 3


def test_changed_cik_converges(conn, tmp_path, bulk_entries):
    load_zip(conn, write_zip(tmp_path / "1.zip", bulk_entries), NIGHT1)
    apple = json.loads(bulk_entries["CIK0000320193.json"])
    recent = apple["filings"]["recent"]
    for col in recent.values():
        del col[0]  # the Form 144 is gone
    recent["form"][0] = "10-K/A"  # and the 10-K was amended in place
    # a ticker and its exchange each (the SEC's arrays run in step: no stored payload of 995,270
    # on hermes, 2026-12-03, has more of one than the other)
    apple["tickers"], apple["exchanges"] = ["AAPL", "AAPLP", "AAPLW"], ["Nasdaq", "NYSE", "Nasdaq"]
    changed = {**bulk_entries, "CIK0000320193.json": json.dumps(apple).encode()}
    counts = load_zip(conn, write_zip(tmp_path / "2.zip", changed), NIGHT2)
    assert (counts["loaded"], counts["unchanged"]) == (1, 2)
    forms = conn.execute("SELECT form FROM bronze.submission_filings WHERE cik = %s"
                         " ORDER BY filing_date DESC", (APPLE,)).fetchall()
    assert [f for (f,) in forms][:2] == ["8-K", "10-K/A"] and len(forms) == 4
    assert count(conn, "SELECT exchanges FROM silver.companies") == ["Nasdaq", "NYSE"]
    assert count(conn, "SELECT tickers FROM silver.companies") == ["AAPL", "AAPLP", "AAPLW"]


def test_filings_view_prefers_the_live_feed(conn, bulk_zip):
    load_zip(conn, bulk_zip, NIGHT1)
    feed_time = datetime(2026, 10, 17, 1, 56, 48, tzinfo=UTC)
    for acc, cik, filed_at, source in (
        ("0001801661-26-000124", INSIDER, feed_time, "feed"),
        ("0000320193-26-000018", APPLE, datetime(2026, 1, 29, 5, tzinfo=UTC), "daily-index"),
    ):
        conn.execute(
            "INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at, payload,"
            " kafka_partition, kafka_offset) VALUES (%s, %s, '4', %s, %s, 0, 0)",
            (acc, cik, filed_at, json.dumps({"source": source})))
    rows = {acc: (source, accepted) for acc, source, accepted in conn.execute(
        "SELECT accession_no, source, accepted_at FROM silver.filings")}
    assert len(rows) == 6  # no duplicates across sources
    assert rows["0001801661-26-000124"] == ("feed", feed_time)
    # the history's acceptance time matches the feed's for the same filing
    assert count(conn, "SELECT accepted_at FROM bronze.submission_filings"
                       " WHERE accession_no = '0001801661-26-000124'") == feed_time
    source, accepted = rows["0000320193-26-000018"]
    assert source == "daily-index" and accepted.minute != 0  # from the history, not midnight
    assert {s for s, _ in rows.values()} == {"feed", "daily-index", "submissions"}


def test_company_loader_keeps_bulk_metadata(conn, bulk_zip, inputs):
    load_zip(conn, bulk_zip, NIGHT1)
    load(conn, build(**{**inputs, "submissions": {}}), date(2026, 10, 18))
    assert conn.execute("SELECT sic, fiscal_year_end FROM silver.companies"
                        " WHERE company_id = %s", (APPLE,)).fetchone() == ("3571", "0926")
    assert count(conn, "SELECT count(*) FROM silver.company_aliases"
                       " WHERE cik = %s AND source = 'sec_submissions'", APPLE) == 4


CACI = "0000016058"


def test_the_year_end_is_the_latest_annual_report_s_where_the_sec_s_is_off(conn, tmp_path):
    """CACI's submissions say fiscalYearEnd "1231"; its 10-K for the year to 2026-06-30
    (0001628280-26-054195) says June. Migration 175. fixtures/fye: bronze's payload on hermes
    (2026-12-03) and its 10-K, 10-Q, 11-K, 8-K and DEF 14A rows since 2025-06 in the SEC's
    column shape (bronze keeps no other column)."""
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik)"
                 " VALUES (%s, 'CACI INTERNATIONAL INC /DE/', %s)", (CACI, CACI))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)", (CACI, CACI))
    caci = json.loads((FIXTURES / "fye" / f"CIK{CACI}.json").read_text())
    assert caci["fiscalYearEnd"] == "1231"
    load_zip(conn, write_zip(tmp_path / "caci.zip",
                             {f"CIK{CACI}.json": json.dumps(caci).encode()}), NIGHT1)
    assert conn.execute("SELECT fiscal_year_end FROM silver.companies WHERE company_id = %s",
                        (CACI,)).fetchone() == ("0630",)


GENERAL_FUSION = "0002074850"


def test_a_shell_company_report_is_no_year_end(conn, tmp_path):
    """General Fusion's 20-F with period 2026-07-10 (filed 2026-07-16) is the shell company report
    of its business combination's closing, not an annual report: its 10-K's year ends 2025-12-31
    and its 10-Qs end in March, June and September, as the SEC's "1231" says. 175 read the 20-F's
    period as the year end ("0710"). fixtures/fye: bronze's payload on hermes (2026-12-03) and every
    filing row bronze holds for it, in the SEC's column shape."""
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik)"
                 " VALUES (%s, 'General Fusion Group Ltd.', %s)", (GENERAL_FUSION, GENERAL_FUSION))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                 (GENERAL_FUSION, GENERAL_FUSION))
    fusion = (FIXTURES / "fye" / f"CIK{GENERAL_FUSION}.json").read_bytes()
    recent = json.loads(fusion)["filings"]["recent"]
    assert ("20-F", "2026-07-10") in zip(recent["form"], recent["reportDate"], strict=True)
    load_zip(conn, write_zip(tmp_path / "fusion.zip", {f"CIK{GENERAL_FUSION}.json": fusion}),
             NIGHT1)
    assert conn.execute("SELECT fiscal_year_end FROM silver.companies WHERE company_id = %s",
                        (GENERAL_FUSION,)).fetchone() == ("1231",)


@pytest.mark.parametrize("sec, report, expected", [
    ("1231", date(2026, 6, 30), "0630"),   # CACI, Amcor: the SEC's is another month
    ("0119", date(2025, 12, 31), "1231"),  # Brown & Brown
    ("0926", date(2025, 9, 27), "0926"),   # Apple's 52/53-week year: the SEC's stays
    ("0103", date(2025, 12, 28), "0103"),  # J&J's, across the new year
    ("1226", date(2026, 1, 3), "0103"),    # Onto Innovation: 8 days off is another day
    (None, date(2026, 6, 30), "0630"),     # no value from the SEC
    ("1231", None, "1231"),                # no annual report: the SEC's
    ("0229", date(2025, 3, 1), "0229"),    # a leap day in a year without one: no error
])
def test_fiscal_year_end_of(conn, sec, report, expected):
    assert conn.execute("SELECT silver.fiscal_year_end_of(%s, %s)",
                        (sec, report)).fetchone() == (expected,)


KENVUE, KARYOPHARM, PBT_LAND = "0001944048", "0001503802", "0002142855"
LISTED = "{Nasdaq,NYSE,CBOE,TXSE}"  # ops.coverage's listed universe (076)


def listing(conn, company_id):
    return conn.execute("SELECT tickers, exchanges, exchanges && %s::text[]"
                        " FROM silver.companies WHERE company_id = %s",
                        (LISTED, company_id)).fetchone()


def test_a_company_keeps_only_the_tickers_the_sec_still_lists(conn, tmp_path, inputs):
    """Migration 197. fixtures/listing: bronze's submissions payloads on hermes (2026-12-03; bronze
    keeps no filings in them, so none here). Kenvue's still say KVUE on NYSE after its 25-NSE and
    15-12G; company_tickers.json dropped KVUE on 2026-11-14. Karyopharm's say KPTIQ (OTC) and KPTI
    (Nasdaq); the snapshot dropped KPTI on 2026-11-25. PBT Land & Minerals (8-K12B 2026-12-01) has
    PBT in the snapshot from 2026-12-03 and no ticker in its submissions."""
    def snapshot(*rows):
        return {**inputs, "submissions": {}, "tickers": [*inputs["tickers"], *rows]}

    before = snapshot(TickerRow(KENVUE, "KVUE", "Kenvue Inc."),
                      TickerRow(KARYOPHARM, "KPTI", "Karyopharm Therapeutics Inc."),
                      TickerRow(KARYOPHARM, "KPTIQ", "Karyopharm Therapeutics Inc."))
    load(conn, build(**before), date(2026, 11, 13))
    entries = {}
    for cik in (KENVUE, KARYOPHARM, PBT_LAND):
        payload = json.loads((FIXTURES / "listing" / f"CIK{cik}.json").read_text())
        entries[f"CIK{cik}.json"] = json.dumps({**payload, "filings": {"recent": {}, "files": []}}
                                               ).encode()
    load_zip(conn, write_zip(tmp_path / "listing.zip", entries), NIGHT1)
    assert listing(conn, KENVUE) == (["KVUE"], ["NYSE"], True)
    assert listing(conn, KARYOPHARM) == (["KPTIQ", "KPTI"], ["OTC", "Nasdaq"], True)

    # the SEC's snapshot after both left their exchange, with PBT Land's new ticker
    after = snapshot(TickerRow(KARYOPHARM, "KPTIQ", "Karyopharm Therapeutics Inc."),
                     TickerRow(PBT_LAND, "PBT", "PBT Land & Minerals, Inc."))
    load(conn, build(**after), date(2026, 12, 3))
    assert listing(conn, KENVUE) == ([], [], False)
    assert listing(conn, KARYOPHARM) == (["KPTIQ"], ["OTC"], False)
    # searchable by its ticker; outside the listed universe until the SEC names its exchange
    assert listing(conn, PBT_LAND) == (["PBT"], [], False)
    # the nightly submissions load reads the same rule
    load_zip(conn, write_zip(tmp_path / "again.zip", {
        k: v.replace(b'"Kenvue Inc."', b'"Kenvue Inc"') for k, v in entries.items()}), NIGHT2)
    assert listing(conn, KENVUE) == ([], [], False)
