"""Migration 225 on real payloads: the companies' companyfacts as stored in bronze on hermes
(payloads of 2026-10-20, Southwest's and Gen Digital's of 2026-10-29/30, Kartoon Studios' of
2026-12-02, read 2026-12-04), trimmed by trim_facts.py's
rule (fixtures/sign_twins/), through bronze -> silver -> gold with their real SICs and year ends,
once for the module.

A line that can't be negative (222's sign_flip list and noninterest expense) isn't read negative
where a filing gives the metric and period at the same magnitude positive, nor from a filing that
gave one so: a 10-K's quarterly data with the sign slipped no longer replaces the 10-Qs' quarters,
and its fiscal Q4, which no 10-Q gives, is the year less the nine months. Nor is a fiscal Q4
derived from a year and quarters, or a year and nine months, of opposite signs: one of them slipped.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "sign_twins"
CARVER, TIMBERLAND, SOUTHWEST = "0001016178", "0001046050", "0000092380"
GEN_DIGITAL, KARTOON = "0000849399", "0001355848"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (CARVER, "CARVER BANCORP INC", "6035", "0331"),
    (TIMBERLAND, "TIMBERLAND BANCORP INC", "6036", "0930"),
    (SOUTHWEST, "SOUTHWEST AIRLINES CO", "4512", "1231"),
    (GEN_DIGITAL, "Gen Digital Inc.", "7372", "0328"),
    (KARTOON, "Kartoon Studios, Inc.", "7812", "1231"),
]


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


def quarter(conn, company: str, metric: str, start: str, end: str):
    row = conn.execute(
        "SELECT value, accession_no FROM gold.quarterly_financials WHERE company_id = %s"
        " AND metric = %s AND period_start = %s::date AND period_end = %s",
        (company, metric, start, end)).fetchone()
    return row and (row[0], row[1])


def test_a_10k_that_slipped_the_sign_of_its_quarters_does_not_replace_the_10qs(gold):
    """Carver Bancorp's 10-K of 2013 (0001016178-13-000012) gives its fiscal 2012 quarters'
    noninterest expense negative (-7,294,000 for Apr-Jun 2011); its 10-Qs give the same quarters
    positive. Gold read the latest filing's: four negative quarters. Its Q4, which no 10-Q
    gives, is the year (30,934,000) less the nine months (22,696,000), not the 10-K's -8,239,000."""
    assert quarter(gold, CARVER, "noninterest_expense", "2011-04-01", "2011-06-30") == (
        Decimal(7_294_000), "0001016178-12-000022")
    assert quarter(gold, CARVER, "noninterest_expense", "2011-10-01", "2011-12-31")[0] == \
        Decimal(7_776_000)
    assert quarter(gold, CARVER, "noninterest_expense", "2012-01-01", "2012-03-31")[0] == \
        Decimal(8_238_000)


def test_a_fiscal_q4_from_a_filing_that_slipped_signs_is_the_year_less_nine_months(gold):
    """Timberland Bancorp's 10-K of 2012 (0000939057-12-000372) gives fiscal 2011's quarters
    negative; its 10-Qs give the first three positive. Its Q4 (-6,627,000) has no twin, but the
    filing gave its other quarters so: the Q4 is the year (25,963,000) less the nine months
    (19,336,000)."""
    assert quarter(gold, TIMBERLAND, "noninterest_expense", "2010-10-01", "2010-12-31") == (
        Decimal(6_376_000), "0000939057-12-000054")
    assert quarter(gold, TIMBERLAND, "noninterest_expense", "2011-07-01", "2011-09-30")[0] == \
        Decimal(6_627_000)
    # never negative anywhere in the module's gold
    assert gold.execute("SELECT count(*) FROM gold.quarterly_financials"
                        " WHERE metric = 'noninterest_expense' AND value < 0").fetchone()[0] == 0


def test_no_fiscal_q4_from_a_year_and_quarters_of_opposite_signs(gold):
    """Southwest's 10-Qs of 2009 and 2010 give capex, dividends and buybacks negative; its 10-K of
    2010 gives the years positive (capex 585M for 2009, buybacks 54M for 2008), its 10-K of 2011
    some negative again. Production served the Q4s as the year less nine negative months: capex
    1,056M for Q4 2009 (the year was 585M), dividends 26M (the year 13M). With the 10-K of 2011's
    -54M for 2008 set aside for its positive twin, buybacks' Q4 2008 would be the 10-K of 2010's
    54M less the nine months' -54M: 108M. Gaps, not those. The quarters as filed stay (no twin:
    226's check names them)."""
    for metric, start, end in [("capex", "2009-10-01", "2009-12-31"),
                               ("dividends_paid", "2009-10-01", "2009-12-31"),
                               ("share_buybacks", "2008-10-01", "2008-12-31")]:
        assert quarter(gold, SOUTHWEST, metric, start, end) is None, metric
    assert quarter(gold, SOUTHWEST, "share_buybacks", "2008-01-01", "2008-03-31") == (
        Decimal(-54_000_000), "0000092380-09-000018")
    assert quarter(gold, SOUTHWEST, "capex", "2009-07-01", "2009-09-30")[0] == \
        Decimal(-198_000_000)


def test_stock_compensation_from_a_filing_that_slipped_its_signs_is_not_read(gold):
    """Kartoon Studios' 10-Qs of 2026 give 2025's stock-based compensation negative (its 10-Qs of
    2025 give the same figures positive) and 2026's too: Q2 -193,000 after Q1's 191,000, the six
    months -384,000. The columns slipped, so neither 2026 quarter is read. Gen Digital's 10-K of
    2010 gives fiscal 2010's -155M beside its later 10-Ks' 155M, and fiscal 2009's -157M (another
    first day than the 157M its 10-K of 2011 gives: no twin): production read the 10-Q of
    2009's nine months less that quarter, 85M less -49M, as Q2 fiscal 2010's 134M; the 10-Q of
    2010 gives the quarter, 36M."""
    assert quarter(gold, KARTOON, "stock_based_compensation", "2026-04-01", "2026-06-30") is None
    assert quarter(gold, KARTOON, "stock_based_compensation", "2026-07-01", "2026-09-30") is None
    assert quarter(gold, KARTOON, "stock_based_compensation", "2026-01-01", "2026-03-31") == (
        Decimal(191_000), "0001683168-26-003977")
    assert quarter(gold, KARTOON, "stock_based_compensation", "2025-04-01", "2025-06-30") == (
        Decimal(48_000), "0001683168-25-006078")
    assert quarter(gold, GEN_DIGITAL, "stock_based_compensation", "2009-07-04", "2009-10-02") == (
        Decimal(36_000_000), "0000950123-10-100162")
    assert quarter(gold, GEN_DIGITAL, "stock_based_compensation", "2009-04-04", "2009-07-03") == (
        Decimal(49_000_000), "0000950123-10-072515")


def test_a_negative_quarter_no_filing_gives_positive_is_named(gold):
    """226: Southwest's Q1 2008 buybacks, -54M in its 10-Q/A of 2009 between quarters of none, had
    no finding: sign_flip named only a quarter between two of the other sign."""
    assert gold.execute(
        "SELECT severity, detail->>'rule' FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = 'sign_flip' AND metric = 'share_buybacks'"
        " AND period_end = '2008-03-31'", (SOUTHWEST,)).fetchone() == ("warning", "negative")
