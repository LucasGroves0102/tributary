"""Migration 222 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-04), trimmed by trim_facts.py's rule (fixtures/scale_pairs/), through bronze -> silver ->
gold with their real SICs and year ends, once for the module.

Of one figure a filing gives under two tags of a money metric 1,000 or 1,000,000 times apart, the
slip isn't read: for a part of the balance sheet, the one above every total the company gives
within 200 days while the other isn't; else the one fewer of the company's facts give (any tag or
metric); on a tie, for a flow that can't be negative, the one its shorter periods from the same
start all disagree with; else the tag the filing slipped that way in another period.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "scale_pairs"
FNRN, NSPR, ORIGIN, NORDICUS = "0001114927", "0001433607", "0002044523", "0001011060"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (FNRN, "FIRST NORTHERN COMMUNITY BANCORP", "6035", "1231"),
    (NSPR, "InspireMD, Inc.", "3841", "1231"),
    (ORIGIN, "Origin Investment Corp I", "6770", "1231"),
    (NORDICUS, "Nordicus Partners Corp", "2836", "0331"),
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


def year(conn, company: str, end: str):
    return conn.execute(
        "SELECT value, tag FROM gold.best_facts(ARRAY[%s])"
        " WHERE metric = 'depreciation_amortization' AND period_type = 'annual'"
        " AND period_end = %s", (company, end)).fetchone()


def quarter(conn, company: str, start: str, end: str):
    row = conn.execute(
        "SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
        " AND metric = 'depreciation_amortization' AND period_start = %s AND period_end = %s",
        (company, start, end)).fetchone()
    return row and row[0]


def test_the_slip_fewer_facts_give(gold):
    """First Northern's 10-K of 2026 gives 2024's D&A as 1,057,000,000 under
    DepreciationDepletionAndAmortization beside 1,057,000 under
    DepreciationAmortizationAndAccretionNet; its 10-K of 2025 gives 1,057,000 under both."""
    assert year(gold, FNRN, "2024-12-31")[0] == Decimal(1_057_000)
    assert quarter(gold, FNRN, "2024-10-01", "2024-12-31") == Decimal(265_000)


def test_the_tag_the_filing_slipped_elsewhere(gold):
    """Its 2025 D&A, 996,000,000 beside 996,000, only that filing gives: the tag it slipped for
    2024 is slipped for 2025 too. Q4 is 996,000 less the nine months' 753,000 (it read 995.2M)."""
    assert year(gold, FNRN, "2025-12-31") == (Decimal(996_000),
                                              "DepreciationAmortizationAndAccretionNet")
    assert quarter(gold, FNRN, "2025-10-01", "2025-12-31") == Decimal(243_000)


def test_a_tie_its_shorter_periods_decide(gold):
    """InspireMD's 10-Ks of 2025 and 2026 both give DepreciationAndAmortization at 1,000 times
    their Depreciation (280,000,000 and 280,000 for 2024): as many facts give each. Its 10-Qs'
    shorter periods from the same start (2025's 98,000, 205,000, 333,000) are all under the two's
    geometric mean: the larger is the slip."""
    assert year(gold, NSPR, "2025-12-31") == (Decimal(476_000), "Depreciation")
    assert year(gold, NSPR, "2024-12-31")[0] == Decimal(280_000)
    assert quarter(gold, NSPR, "2025-10-01", "2025-12-31") == Decimal(143_000)


def cash(conn, company: str, end: str):
    row = conn.execute(
        "SELECT value FROM gold.quarterly_financials WHERE company_id = %s AND metric = 'cash'"
        " AND period_end = %s", (company, end)).fetchone()
    return row and row[0]


def test_a_part_of_the_balance_sheet_above_the_company_s_total_is_the_slip(gold):
    """Origin Investment Corp I's 10-Qs of 2026 give cash under Cash (834,106 at March 31) and,
    1,000 times it, under CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents
    (834,106,000), on total assets of 72.6M: as many facts give each, and the larger is above every
    total the company gives. Gold read the larger tag (it ranks first)."""
    assert [cash(gold, ORIGIN, d) for d in ("2026-03-31", "2026-06-30", "2026-09-30")] == [
        Decimal(834_106), Decimal(681_322), Decimal(346_123)]


def test_support_counts_across_metrics(gold):
    """Nordicus Partners' 10-Q of 2019-09-30, in thousands tagged as dollars, gives March 31,
    2019 cash as 172 under Cash beside 172,000 under CashAndCashEquivalentsAtCarryingValue. Within
    the cash metric 172 is given more often (its 2019 filings); counted across metrics, with cash
    and restricted cash, 172,000 is (its later filings): 172 is the slip. Both are under its
    largest total assets (2,981,000), so the balance bound can't tell. The first draft of 222
    counted within the metric and read 172."""
    assert cash(gold, NORDICUS, "2019-03-31") == Decimal(172_000)
    assert cash(gold, NORDICUS, "2019-06-30") == Decimal(446_000)
