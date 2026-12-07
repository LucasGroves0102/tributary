"""Migration 256 on real payloads: four companies' companyfacts as stored in bronze on hermes
(2026-12-06), trimmed by trim_facts.py's rule (fixtures/annual_per_share/; Apple's is
fixtures/basis_breaks/'s), through bronze -> silver -> gold with their real SICs and fiscal year
ends, once for the module, read the way the API reads them (gold.annual_per_share under the access
rule).

036's function picked each year's EPS and weighted shares by a rule of its own (the latest filing of
any form but a proxy) and from silver's metric column:
- Essential Utilities' FY2025 diluted EPS read 5.69 on 195,000,000 shares from 8-K
  0001193125-26-124163, which carries American Water's statements; its 10-K
  (0000078128-26-000050) gives 2.20 on 280,619,000.
- Colony Bankcorp's FY2025 read 0.38 from its Q1 2026 10-Q (the Q1 2025 comparative tagged with the
  year's dates); its 10-K (0000711669-26-000007) gives 1.59.
- GeoVax tags only basic EPS for its FY2025 loss (-22.40): no yearly diluted EPS at all; gold's
  rule reads a loss year's diluted EPS as its basic.
256 returns gold.best_facts' annual rows. Apple's are the same under both.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
ESSENTIAL, COLONY, GEOVAX, APPLE = "0000078128", "0000711669", "0000832489", "0000320193"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes), fixture dir
    (ESSENTIAL, "Essential Utilities, Inc.", "4941", "1231", "annual_per_share"),
    (COLONY, "COLONY BANKCORP INC", "6022", "1231", "annual_per_share"),
    (GEOVAX, "GeoVax Labs, Inc.", "2834", "1231", "annual_per_share"),
    (APPLE, "Apple Inc.", "3571", "0925", "basis_breaks"),
]
IDS = [c[0] for c in COMPANIES]
USER = "annual-per-share"
METRICS = ("eps_diluted", "eps_basic", "weighted_shares_diluted", "weighted_shares_basic")


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies")
        for company, name, sic, year_end, folder in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company, gzip.decompress(
                (FIXTURES / folder / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
            # the API's read applies the access rule: a reader of all four
            conn.execute("INSERT INTO authz.public_access (company_id, tier)"
                         " VALUES (%s, 'financials') ON CONFLICT DO NOTHING", (company,))
        conn.execute("INSERT INTO authz.user_tiers (user_id, tier) VALUES (%s, 'financials')"
                     " ON CONFLICT DO NOTHING", (USER,))
        refresh_gold(conn, IDS)
        conn.execute("SELECT set_config('app.user_id', %s, true)", (USER,))
        yield conn


def years(conn, company: str, function: str = "gold.annual_per_share") -> dict:
    """(metric, period_end) -> (value, accession_no, form, source_tag), as the API reads them."""
    rows = conn.execute(f"SELECT metric, period_end, value, accession_no, form, source_tag"
                        f" FROM {function}(%s, 30)", (company,)).fetchall()
    return {(m, e): (v, a, f, t) for m, e, v, a, f, t in rows}


def as_036(conn) -> str:
    """176's gold.annual_per_share (036's rule with 087's as-of and 176's scales), as
    pg_temp.annual_per_share_176."""
    sql = (MIGRATIONS / "176_share_scales.sql").read_text()
    m = re.search(r"^CREATE OR REPLACE FUNCTION gold\.annual_per_share\(.*?^\$fn\$;\n", sql,
                  re.M | re.S)
    assert m
    conn.execute(m.group(0).replace("FUNCTION gold.annual_per_share(",
                                    "FUNCTION pg_temp.annual_per_share_176(", 1))
    return "pg_temp.annual_per_share_176"


def test_another_company_s_8k_is_never_a_year(gold):
    before = years(gold, ESSENTIAL, as_036(gold))
    assert before[("eps_diluted", date(2025, 12, 31))][:2] == (
        Decimal("5.69"), "0001193125-26-124163")
    after = years(gold, ESSENTIAL)
    assert after[("eps_diluted", date(2025, 12, 31))][:3] == (
        Decimal("2.2"), "0000078128-26-000050", "10-K")
    assert after[("weighted_shares_diluted", date(2025, 12, 31))][0] == 280_619_000
    assert after[("eps_diluted", date(2024, 12, 31))][0] == Decimal("2.17")
    assert all(a != "0001193125-26-124163" for _, a, _, _ in after.values())


def test_a_10q_s_comparative_dated_as_the_year_is_never_the_year(gold):
    before = years(gold, COLONY, as_036(gold))
    assert before[("eps_diluted", date(2025, 12, 31))][:3] == (
        Decimal("0.38"), "0001104659-26-057671", "10-Q")
    assert years(gold, COLONY)[("eps_diluted", date(2025, 12, 31))][:3] == (
        Decimal("1.59"), "0000711669-26-000007", "10-K")


def test_a_loss_year_tagged_basic_only_has_its_diluted_eps(gold):
    assert ("eps_diluted", date(2025, 12, 31)) not in years(gold, GEOVAX, as_036(gold))
    value, _, form, tag = years(gold, GEOVAX)[("eps_diluted", date(2025, 12, 31))]
    assert (value, form, tag) == (Decimal("-22.4"), "10-K", "EarningsPerShareBasic")


def test_apple_reads_the_same_years(gold):
    before = years(gold, APPLE, as_036(gold))
    after = years(gold, APPLE)
    assert before and {k: v[0] for k, v in after.items()} == {k: v[0] for k, v in before.items()}


def test_the_years_are_gold_s_picks_under_the_access_rule(gold):
    """Every row is best_facts' annual figure for its period; a user who reads nothing gets none."""
    for company in IDS:
        picks = {(m, e, v) for m, e, v in gold.execute(
            "SELECT metric, period_end, value FROM gold.best_facts(%s, NULL)"
            " WHERE period_type = 'annual' AND metric = ANY(%s)",
            ([company], list(METRICS))).fetchall()}
        assert {(m, e, v[0]) for (m, e), v in years(gold, company).items()} <= picks
    gold.execute("SELECT set_config('app.user_id', 't-nobody', true)")
    try:
        assert years(gold, ESSENTIAL) == {}
    finally:
        gold.execute("SELECT set_config('app.user_id', %s, true)", (USER,))
