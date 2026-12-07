"""Migration 263 on real payloads: Mediaco's and KBR's companyfacts as stored in bronze on hermes
(2026-12-07), trimmed by trim_facts.py's rule (fixtures/copied_instants/; Apple's is
fixtures/basis_breaks/'s), through bronze -> silver -> gold with their real SICs and fiscal year
ends, once for the module.

Some 10-Qs tag a balance-sheet figure of their own columns also under another day, and gold, reading
each tag's figure for a day from the latest filing, served the copy over the day's own report:
- Mediaco's Q1 2025 10-Q (0001784254-25-000008) tags its 2024-12-31 total assets, 325,501,000,
  also at 2024-03-31, where its Q1 2024 10-Q (0001784254-24-000009) gives 96,954,000.
- KBR's three 10-Qs of 2025 tag its 2025-01-03 year end's 6,663,000,000 at the quarter a year
  before each (2024-03-29, 2024-06-28, 2024-09-27), where its 10-Qs of 2024 give 5,623,000,000,
  5,764,000,000 and 6,781,000,000.
263 ranks a 10-Q's money figure for a day that is neither of its balance sheet days (its own
quarter end, the day before its year to date began), equal to its own figure of the tag for one of
them, after any other filing's figure of the tag for the day. The copies' own days keep them;
Apple's 10-Qs copy nothing, and nothing of Apple's changes. Each expectation was checked against
the new body run inline on hermes (2026-12-07).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
import re
from datetime import date
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
MEDIACO, KBR, APPLE = "0001784254", "0001357615", "0000320193"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes), fixture dir
    (MEDIACO, "Mediaco Holding Inc.", "4832", "1231", "copied_instants"),
    (KBR, "KBR, INC.", "1600", "0101", "copied_instants"),
    (APPLE, "Apple Inc.", "3571", "0925", "basis_breaks"),
]
IDS = [c[0] for c in COMPANIES]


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
        refresh_gold(conn, IDS)  # gold, then its checks (gold.refresh_financials)
        yield conn


def assets(conn, company: str, end: str):
    row = conn.execute("SELECT value, accession_no FROM gold.quarterly_financials"
                       " WHERE company_id = %s AND metric = 'total_assets'"
                       " AND period_start IS NULL AND period_end = %s",
                       (company, date.fromisoformat(end))).fetchone()
    return tuple(row) if row else ()


def picks(conn, function: str, as_of: str | None = None) -> set:
    """Every row `function` gives the three companies: (company, metric, tag, unit, start, end,
    period type, value, accession, form)."""
    return set(conn.execute(f"SELECT company_id, metric, taxonomy || ':' || tag, unit,"
                            f" period_start, period_end, period_type, value, accession_no, form"
                            f" FROM {function}(%s, %s)", (IDS, as_of)).fetchall())


def best_facts_257(conn) -> str:
    """257's gold.best_facts, created as pg_temp.best_facts_257."""
    sql = (MIGRATIONS / "257_equity_basis.sql").read_text()
    m = re.search(r"^CREATE OR REPLACE FUNCTION gold\.best_facts\(.*?^\$\$;\n", sql, re.M | re.S)
    assert m
    conn.execute(m.group(0).replace("FUNCTION gold.best_facts(",
                                    "FUNCTION pg_temp.best_facts_257(", 1))
    return "pg_temp.best_facts_257"


def test_a_figure_copied_under_another_day_is_not_that_day_s(gold):
    assert gold.execute("SELECT gold.rules_version() >= 263").fetchone()[0]
    assert assets(gold, MEDIACO, "2024-03-31") == (96_954_000, "0001784254-24-000009")
    assert assets(gold, KBR, "2024-03-29") == (5_623_000_000, "0001357615-24-000030")
    assert assets(gold, KBR, "2024-06-28") == (5_764_000_000, "0001357615-24-000044")
    assert assets(gold, KBR, "2024-09-27") == (6_781_000_000, "0001357615-24-000059")


def test_the_copies_own_days_keep_them(gold):
    """The copy is the 10-Q's own column: its own day reads it, as every filing gives it."""
    assert assets(gold, MEDIACO, "2024-12-31")[0] == 325_501_000
    assert assets(gold, MEDIACO, "2025-03-31") == (317_655_000, "0001784254-25-000008")
    assert assets(gold, KBR, "2025-01-03")[0] == 6_663_000_000
    assert assets(gold, KBR, "2025-04-04") == (6_847_000_000, "0001357615-25-000031")


def test_only_copied_10_q_balance_sheet_figures_change(gold):
    """257's picks beside 263's on the same facts: only Mediaco's and KBR's copied instants move,
    each to another filing's figure of the tag for the day; Apple's rows are all the same."""
    before, after = picks(gold, best_facts_257(gold)), picks(gold, "gold.best_facts")
    gone, came = before - after, after - before
    assert {(r[0], r[1], r[5].isoformat()) for r in gone} == {
        (MEDIACO, "total_assets", "2024-03-31"), (KBR, "total_assets", "2024-03-29"),
        (KBR, "total_assets", "2024-06-28"), (KBR, "total_assets", "2024-09-27")}
    assert {r[:6] for r in gone} == {r[:6] for r in came} and len(gone) == len(came) == 4
    for r in gone:  # a 10-Q's instant in money, replaced by another filing's other figure
        assert r[2] == "us-gaap:Assets" and r[3] == "USD" and r[4] is None, r
        assert r[6] == "instant" and r[9].startswith("10-Q"), r
        new = next(n for n in came if n[:6] == r[:6])
        assert new[7] != r[7] and new[8] != r[8], (r, new)


def test_as_of_a_day_the_same(gold):
    """As of 2025-06-01 (the known history's replay) KBR's Q1 2025 10-Q is filed and its Q2 not
    yet: 2024-03-29 reads its own 10-Q's, the later quarters had no copy yet."""
    before = picks(gold, best_facts_257(gold), "2025-06-01")
    after = picks(gold, "gold.best_facts", "2025-06-01")
    assert {(r[0], r[5].isoformat(), r[7]) for r in before - after} == {
        (MEDIACO, "2024-03-31", 325_501_000), (KBR, "2024-03-29", 6_663_000_000)}
    assert {(r[0], r[5].isoformat(), r[7]) for r in after - before} == {
        (MEDIACO, "2024-03-31", 96_954_000), (KBR, "2024-03-29", 5_623_000_000)}
