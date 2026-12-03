"""Migration 176's debt rule (header, 4) on real payloads: the companies' companyfacts as stored in
bronze on hermes (2026-12-03), trimmed by trim_facts.py's rule (fixtures/debt/), through bronze ->
silver -> gold with their real SICs, once for the module.

A LongTermDebt total beside its own current portion, where the two together would be more than
every liability of the date, holds the portion: gold reads its noncurrent part as the total less
the portion (155's rule for a classified balance sheet, which needs current liabilities to test).

- Alpine Income Property Trust's balance sheet has no current liabilities: "Long-Term Debt—Net"
  377,739 (thousands) at 2025-12-31 holds the 100,000 term loan due in 2026 (its 10-K's
  LongTermDebtCurrent); liabilities 414,618. Gold's net debt was 473,150,000 (377,739 + 100,000 -
  4,589 of cash), its debt to equity 1.71.
- CBL & Associates' 10-Q (0001193125-26-453440) tags LongTermDebtCurrent on the total of its
  principal-payments schedule (1,981,919; 2026's payments are 202,626) beside "Mortgage and other
  indebtedness, net" 2,025,450 and liabilities of 2,243,029: net debt read 3,946,414,000.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "debt"
ALPINE, CBL = "0001786117", "0000910612"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (ALPINE, "Alpine Income Property Trust, Inc.", "6798", "1231"),
    (CBL, "CBL & ASSOCIATES PROPERTIES INC", "6798", "1231"),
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


def quarter(conn, company: str, metric: str, end: str) -> tuple | None:
    return conn.execute("SELECT value, source_tag FROM gold.quarterly_financials"
                        " WHERE company_id = %s AND metric = %s AND period_end = %s",
                        (company, metric, end)).fetchone()


def derived(conn, company: str, metric: str, end: str) -> Decimal | None:
    row = conn.execute("SELECT value FROM gold.derived_financials WHERE company_id = %s"
                       " AND metric = %s AND span = 'quarter' AND period_end = %s",
                       (company, metric, end)).fetchone()
    return row and row[0]


def test_a_total_with_no_current_liabilities_beside_it_holds_its_portion(gold):
    assert quarter(gold, ALPINE, "long_term_debt", "2025-12-31") == (
        277_739_000, "us-gaap:LongTermDebt-CurrentPortion")
    assert quarter(gold, ALPINE, "long_term_debt_current", "2025-12-31")[0] == 100_000_000
    assert derived(gold, ALPINE, "net_debt", "2025-12-31") == 373_150_000  # 377,739 - 4,589
    # 377,739 / 279,876 of equity (was 477,739 / 279,876 = 1.706967)
    assert derived(gold, ALPINE, "debt_to_equity", "2025-12-31") == Decimal("1.349666")


def test_a_portion_tagged_on_the_whole_schedule_is_not_added_to_the_debt(gold):
    # the debt is the balance sheet's 2,025,450; the "portion" stays the filer's tag
    assert derived(gold, CBL, "net_debt", "2026-09-30") == 1_964_495_000  # 2,025,450 - 60,955
    assert quarter(gold, CBL, "long_term_debt", "2026-09-30")[0] == 43_531_000
