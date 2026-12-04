"""Migration 217 on real payloads: nine companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule to the two years to the year end named below
(fixtures/industry_revenue/), through bronze -> silver -> gold with their real SICs and year ends.

Each tags its whole revenue (its income statement's top line) only under a tag gold maps for no
other company: ONE Gas RegulatedOperatingRevenue (and RegulatedOperatingRevenueGas, the gas line,
about 99% of it since 2018), Moelis InvestmentBankingRevenue, Werewolf collaboration revenue,
Aprea grant revenue (RevenueNotFromContractWithCustomer), and five IFRS filers: Volaris transport
services, StoneCo "total revenue and income", Nyxoah sales of goods, Vinci Compass services,
Telefonica Brasil telecommunication services. Before 217 gold had none of ONE Gas's quarters (only
its 10-Ks' years to 2022) and no revenue of the other eight's.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "industry_revenue"
OGS, MC, HOWL, APRE = "0001587732", "0001596967", "0001785530", "0001781983"
VLRS, STNE, NYXH, VINP, VIV = "0001520504", "0001745431", "0001857190", "0001826286", "0001066119"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes); trimmed to
    (OGS, "ONE Gas, Inc.", "4924", "1231"),                          # 2026-12-31
    (MC, "Moelis & Co", "6282", "1231"),                             # 2026-12-31
    (HOWL, "Werewolf Therapeutics, Inc.", "2834", "1231"),           # 2026-12-31
    (APRE, "Aprea Therapeutics, Inc.", "2834", "1231"),              # 2025-12-31
    (VLRS, "Controladora Vuela Compania de Aviacion, S.A.B. de C.V.", "4512", "1231"),  # 2024
    (STNE, "StoneCo Ltd.", "7374", "1231"),                          # 2024-12-31
    (NYXH, "Nyxoah SA", "3841", "1231"),                             # 2025-12-31
    (VINP, "Vinci Compass Investments Ltd.", "6282", "1231"),        # 2024-12-31
    (VIV, "TELEFONICA BRASIL S.A.", "4813", "1231"),  # 2025-12-31; hermes has no year end yet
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


def year(conn, company: str, y: int):
    """A stated year (a 20-F filer's years are TTM rows of gold.derived_financials)."""
    row = conn.execute("SELECT value, source_tag, unit FROM gold.derived_financials"
                       " WHERE company_id = %s AND metric = 'revenue' AND span = 'ttm'"
                       " AND period_start = %s AND period_end = %s",
                       (company, f"{y}-01-01", f"{y}-12-31")).fetchone()
    return None if row is None else (int(row[0]), row[1], row[2])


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


def test_werewolf_and_aprea_quarters(gold):
    """Werewolf's Q2 2026 collaboration revenue 21,000 thousand; Aprea's Q2 2025 grant revenue
    118,111."""
    assert revenue(gold, HOWL, "2026-04-01", "2026-06-30") == (
        21_000_000,
        "us-gaap:RevenueFromCollaborativeArrangementExcludingRevenueFromContractWithCustomer")
    assert revenue(gold, APRE, "2025-04-01", "2025-06-30") == (
        118_111, "us-gaap:RevenueNotFromContractWithCustomer")


def test_ifrs_filers_years(gold):
    """Each 20-F's income statement's top line for the year, in its own currency."""
    assert year(gold, VLRS, 2024) == (
        3_141_876_000, "ifrs-full:RevenueFromRenderingOfTransportServices", "USD")
    assert year(gold, STNE, 2024) == (
        13_257_454_000, "ifrs-full:RevenueAndOperatingIncome", "BRL")
    assert year(gold, NYXH, 2025) == (10_020_000, "ifrs-full:RevenueFromSaleOfGoods", "EUR")
    assert year(gold, VINP, 2024) == (
        600_779_000, "ifrs-full:RevenueFromRenderingOfServices", "BRL")
    assert year(gold, VIV, 2025) == (
        59_595_000_000, "ifrs-full:RevenueFromRenderingOfTelecommunicationServices", "BRL")


def test_the_tags_are_mapped_for_these_companies_only(gold):
    rows = gold.execute("SELECT tag, company_id FROM silver.metric_tags WHERE metric = 'revenue'"
                        " AND priority BETWEEN 15 AND 24 ORDER BY priority").fetchall()
    assert rows == [
        ("RegulatedOperatingRevenue", OGS), ("RegulatedOperatingRevenueGas", OGS),
        ("InvestmentBankingRevenue", MC),
        ("RevenueFromCollaborativeArrangementExcludingRevenueFromContractWithCustomer", HOWL),
        ("RevenueFromRenderingOfTransportServices", VLRS),
        ("RevenueNotFromContractWithCustomer", APRE), ("RevenueAndOperatingIncome", STNE),
        ("RevenueFromSaleOfGoods", NYXH), ("RevenueFromRenderingOfServices", VINP),
        ("RevenueFromRenderingOfTelecommunicationServices", VIV)]
