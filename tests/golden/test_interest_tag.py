"""Migration 179 on real payloads: two banks' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule to the two fiscal years up to 2025-12-31
(fixtures/interest/), through bronze -> silver -> gold with their real SICs, once for the module.

Arrow Financial and ACNB tag net interest income as InterestRevenueExpenseNet from Q3 2024 on (the
old name InterestIncomeExpenseNet last for Q2 2024). Before 179 Arrow's net interest income and
revenue stopped at 2024-06-30, and ACNB's revenue fell back to its Revenues tag (interest income
plus noninterest income, not a bank's net revenue).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "interest"
ARROW, ACNB = "0000717538", "0000715579"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (ARROW, "ARROW FINANCIAL CORP", "6021", "1231"),
    (ACNB, "ACNB CORP", "6022", "1231"),
]
NEW = "us-gaap:InterestRevenueExpenseNet"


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


def quarter(conn, company: str, metric: str, end: str) -> dict | None:
    cur = conn.cursor(row_factory=psycopg.rows.dict_row)
    cur.execute("SELECT * FROM gold.quarterly_financials WHERE company_id = %s AND metric = %s"
                " AND period_end = %s", (company, metric, end))
    return cur.fetchone()


def test_net_interest_income_under_the_new_name(gold):
    """Arrow's Q3 2025 10-Q: InterestRevenueExpenseNet 34,131,000 for the quarter."""
    q = quarter(gold, ARROW, "net_interest_income", "2025-09-30")
    assert (q["value"], q["source_tag"]) == (34_131_000, NEW)


def test_a_fiscal_q4_from_the_new_name(gold):
    """The 10-K's year (133,164,000) less the nine months (98,021,000)."""
    assert quarter(gold, ARROW, "net_interest_income", "2025-12-31")["value"] == 35_143_000


def test_a_banks_revenue_is_the_new_sum_where_no_old_one_is(gold):
    """Arrow had no revenue after Q2 2024: now 34,131,000 + noninterest income 8,716,000."""
    q = quarter(gold, ARROW, "revenue", "2025-09-30")
    assert (q["value"], q["source_tag"]) == (
        42_847_000, "us-gaap:InterestRevenueExpenseNet+NoninterestIncome")


def test_the_sum_outranks_a_banks_gross_revenues(gold):
    """ACNB's Q3 2025: 32,137,000 + 8,411,000, not its Revenues tag's 50,901,000 (interest and
    dividend income 42,490,000 plus noninterest income)."""
    q = quarter(gold, ACNB, "revenue", "2025-09-30")
    assert (q["value"], q["source_tag"]) == (
        40_548_000, "us-gaap:InterestRevenueExpenseNet+NoninterestIncome")


def test_the_old_name_keeps_first_place(gold):
    """Q2 2024, which ACNB's filings give under both names: the old sum, as before 179."""
    q = quarter(gold, ACNB, "revenue", "2024-06-30")
    assert (q["value"], q["source_tag"]) == (
        27_391_000, "us-gaap:InterestIncomeExpenseNet+NoninterestIncome")
    q = quarter(gold, ACNB, "net_interest_income", "2024-06-30")
    assert q["source_tag"] == "us-gaap:InterestIncomeExpenseNet"


def test_the_efficiency_ratio_returns(gold):
    """Noninterest expense 25,433,000 over 42,847,000 of net revenue."""
    cur = gold.cursor()
    cur.execute("SELECT value FROM gold.derived_financials WHERE company_id = %s"
                " AND metric = 'efficiency_ratio' AND span = 'quarter'"
                " AND period_end = '2025-09-30'", (ARROW,))
    assert abs(float(cur.fetchone()[0]) - 25_433_000 / 42_847_000) < 1e-6
