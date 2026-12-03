"""Migration 184 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/counts/), through bronze -> silver -> gold
with their real SICs, once for the module.

- A share count of 0 that a later filing's comparative gives where another filing gives the date a
  count is not read: Wave Life Sciences' Q3 2026 10-Q prints "197,213,583 and nil shares issued and
  outstanding at September 30, 2026 and December 31, 2025" (its common stock is new; its 2025 10-K
  and two 10-Qs give 187,660,263 ordinary shares at 2025-12-31). Gold served 0.
- A 0 no filing contradicts stays: Clearthink 1 Acquisition (a SPAC) had no shares at 2025-12-31.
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
WAVE, CLEARTHINK = "0001631574", "0002094073"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (WAVE, "Wave Life Sciences, Inc.", "2834", "1231"),
    (CLEARTHINK, "Clearthink 1 Acquisition Corp.", "6770", "1231"),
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
    assert shares(gold, CLEARTHINK, "2025-12-31")[0] == 0
    assert shares(gold, CLEARTHINK, "2026-03-31")[0] == 315000


def test_as_of_a_day_reads_what_was_filed_by_then(gold):
    # before the 10-K (2026-02-26) nothing gave 2025-12-31; after it, the count; after the
    # Q3 10-Q (2026-10-27) the count still
    assert shares_as_of(gold, WAVE, "2025-12-31", date(2026, 2, 1)) is None
    assert shares_as_of(gold, WAVE, "2025-12-31", date(2026, 3, 1)) == 187660263
    assert shares_as_of(gold, WAVE, "2025-12-31", date(2026, 11, 1)) == 187660263
    # the SPAC's zero, the only figure for its day, as soon as it was filed (2026-05-15)
    assert shares_as_of(gold, CLEARTHINK, "2025-12-31", date(2026, 6, 1)) == 0
