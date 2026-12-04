"""Migration 217 on real payloads: ONE Gas's and Moelis' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule to the two years to 2026-12-31
(fixtures/industry_revenue/), through bronze -> silver -> gold with their real SICs and year ends.

Each tags its whole revenue only under an industry tag gold maps for no other company: ONE Gas
RegulatedOperatingRevenue (and RegulatedOperatingRevenueGas, the gas line, about 99% of it since
2018), Moelis InvestmentBankingRevenue. Before 217 gold had none of ONE Gas's quarters (only its
10-Ks' years to 2022) and no revenue of Moelis'.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "industry_revenue"
OGS, MC = "0001587732", "0001596967"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (OGS, "ONE Gas, Inc.", "4924", "1231"),
    (MC, "Moelis & Co", "6282", "1231"),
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


def revenue(conn, company: str, start: str, end: str):
    row = conn.execute("SELECT value, source_tag FROM gold.quarterly_financials"
                       " WHERE company_id = %s AND metric = 'revenue' AND period_start = %s"
                       " AND period_end = %s", (company, start, end)).fetchone()
    return None if row is None else (int(row[0]), row[1])


def test_one_gas_revenue_is_its_total_not_its_gas_line(gold):
    """Q3 2026: "Total revenues" 391,313 thousand (RegulatedOperatingRevenue), gas sales 386,988
    thousand (RegulatedOperatingRevenueGas)."""
    assert revenue(gold, OGS, "2026-07-01", "2026-09-30") == (
        391_313_000, "us-gaap:RegulatedOperatingRevenue")
    assert revenue(gold, OGS, "2026-04-01", "2026-06-30") == (
        411_639_000, "us-gaap:RegulatedOperatingRevenue")


def test_moelis_revenue_is_its_investment_banking_revenue(gold):
    """Q3 2026: "Revenues" 425,577 thousand, tagged InvestmentBankingRevenue."""
    assert revenue(gold, MC, "2026-07-01", "2026-09-30") == (
        425_577_000, "us-gaap:InvestmentBankingRevenue")


def test_the_tags_are_mapped_for_these_companies_only(gold):
    rows = gold.execute("SELECT tag, company_id FROM silver.metric_tags WHERE metric = 'revenue'"
                        " AND tag IN ('RegulatedOperatingRevenue', 'RegulatedOperatingRevenueGas',"
                        " 'InvestmentBankingRevenue') ORDER BY tag").fetchall()
    assert rows == [("InvestmentBankingRevenue", MC), ("RegulatedOperatingRevenue", OGS),
                    ("RegulatedOperatingRevenueGas", OGS)]
