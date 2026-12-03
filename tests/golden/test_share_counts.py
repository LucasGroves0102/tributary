"""Migration 184 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/counts/), through bronze -> silver -> gold
with their real SICs, once for the module.

- A share count of 0 that a later filing's comparative gives where another filing gives the date a
  count is not read: Wave Life Sciences' Q3 2026 10-Q prints "197,213,583 and nil shares issued and
  outstanding at September 30, 2026 and December 31, 2025" (its common stock is new; its 2025 10-K
  and two 10-Qs give 187,660,263 ordinary shares at 2025-12-31). Gold served 0.
- A 0 no filing contradicts stays: Canary HBAR ETF (a trust before its launch) had no shares at
  2025-09-30.
- Migration 209: a 0 for a day some filing has shares weighted to is an empty class's count, not
  read: Community West Bancshares' 10-Qs since 2026 tag "Non-voting common stock ... none issued
  and outstanding" undimensioned (its common shares by class; 27,083,107 weighted in Q3 2026), and
  Clearthink 1 Acquisition's 0 at 2025-12-31 (a SPAC's public class before its listing) beside its
  10-K's 4,166,667 founder shares weighted to that day.
- As of a day, only what was filed by then: before the zero was filed the count was read anyway.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "counts"
WAVE, CLEARTHINK, CWBC, CANARY = "0001631574", "0002094073", "0001127371", "0002039458"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (WAVE, "Wave Life Sciences, Inc.", "2834", "1231"),
    (CLEARTHINK, "Clearthink 1 Acquisition Corp.", "6770", "1231"),
    (CWBC, "Community West Bancshares", "6022", "1231"),
    (CANARY, "Canary HBAR ETF", "6199", "1231"),
]
WAVE_Q3_2026 = "0001193125-26-432714"  # prints "nil" for 2025-12-31


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies")
        for company, name, sic, year_end in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        refresh_gold(conn, [c[0] for c in COMPANIES])
        yield conn


def shares(conn, company: str, end: str) -> tuple | None:
    return conn.execute("SELECT value, accession_no FROM gold.quarterly_financials"
                        " WHERE company_id = %s AND metric = 'shares_outstanding'"
                        " AND period_end = %s", (company, end)).fetchone()


def shares_as_of(conn, company: str, end: str, as_of: date) -> Decimal | None:
    row = conn.execute("SELECT value FROM gold.best_facts(ARRAY[%s], %s)"
                       " WHERE metric = 'shares_outstanding' AND period_end = %s",
                       (company, as_of, end)).fetchone()
    return row and row[0]


def test_the_payload_gives_the_zero_beside_the_count(gold):
    # the filings as companyfacts serves them: three counts, then the Q3 10-Q's nil
    values = [r[0] for r in gold.execute(
        "SELECT value FROM silver.financial_facts WHERE cik = %s"
        " AND tag = 'CommonStockSharesOutstanding' AND period_end = '2025-12-31' ORDER BY filed",
        (WAVE,))]
    assert values == [187660263, 187660263, 187660263, 0]


def test_a_later_filings_nil_is_not_read_over_the_count(gold):
    # the latest filing to give the count: the Q2 10-Q
    assert shares(gold, WAVE, "2025-12-31") == (187660263, "0001193125-26-324949")
    # the same filing's own count for its quarter stands
    assert shares(gold, WAVE, "2026-09-30") == (197213583, WAVE_Q3_2026)


def test_a_zero_nothing_contradicts_stays(gold):
    # the trust's 10-Q for 2025-09-30, before its shares were issued: nothing weighted to the day
    assert shares(gold, CANARY, "2025-09-30") == (0, "0001999371-25-019916")
    assert shares(gold, CANARY, "2025-12-31")[0] == 3460000


def test_a_zero_for_a_day_with_shares_weighted_to_it_is_not_read(gold):
    """209: the plain count is an empty class's; the day reads no count, never 0."""
    # Community West: the 10-Q for Q3 2026 (0001628280-26-071247) tags 0 for 2026-09-30 and
    # 2025-12-31, and 27,083,107 shares weighted over its quarter (the 10-K: 18,996,714 over 2025)
    assert gold.execute("SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
                        " AND metric = 'weighted_shares_basic' AND period_end = '2026-09-30'",
                        (CWBC,)).fetchone() == (27083107,)
    for day in ("2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"):
        assert shares(gold, CWBC, day) is None, day
    # before the class was tagged so, its counts stand
    assert shares(gold, CWBC, "2025-09-30")[0] == 19138677
    # the SPAC's public class "0 issued" beside its 10-K's founder shares weighted to the day
    assert shares(gold, CLEARTHINK, "2025-12-31") is None
    assert shares(gold, CLEARTHINK, "2026-03-31")[0] == 315000


def test_as_of_a_day_reads_what_was_filed_by_then(gold):
    # before the 10-K (2026-02-26) nothing gave 2025-12-31; after it, the count; after the
    # Q3 10-Q (2026-10-27) the count still
    assert shares_as_of(gold, WAVE, "2025-12-31", date(2026, 2, 1)) is None
    assert shares_as_of(gold, WAVE, "2025-12-31", date(2026, 3, 1)) == 187660263
    assert shares_as_of(gold, WAVE, "2025-12-31", date(2026, 11, 1)) == 187660263
    # the trust's zero, the only figure for its day, as soon as it was filed (2025-12-09)
    assert shares_as_of(gold, CANARY, "2025-09-30", date(2025, 12, 10)) == 0
    # 209: Community West's zero for 2025-12-31 (filed 2026-05-08) beside the 10-K's weighted
    # count (2026-03-11): never read, as soon as it was filed
    assert shares_as_of(gold, CWBC, "2025-12-31", date(2026, 5, 9)) is None
