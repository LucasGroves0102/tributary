"""Migration 194 on real payloads: two companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule to the year to 2026-09-30 (fixtures/cash/), through
bronze -> silver -> gold with their real SICs, once for the module; gold's refresh runs the checks.

- Consolidated Water's 10-Qs tag their discontinued operations' cash (45,947 at 2026-06-30) as
  cash, cash equivalents and restricted cash including disposal groups, the tag gold reads first,
  beside the plain total of 132,629,006: gold reads the plain total.
- Zura Bio's 10-Qs since 2026-08 tag the total in thousands (205,134) beside cash in dollars
  (205,134,000). Within one filing (2026-06-30) the total's other tag gives 205,134,000: since
  222 gold reads that one (one figure in two scales). Where the cash comes from an earlier filing
  (2025-06-30), the two are a scale apart: impossible_value, rule 'cash > cash_and_restricted_cash',
  an error.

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

HERE = Path(__file__).parent / "fixtures" / "cash"
WATER, ZURA = "0000928340", "0001855644"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (WATER, "Consolidated Water Co. Ltd.", "4941", "1231"),
    (ZURA, "Zura Bio Ltd", "2836", "1231"),
]
PLAIN = "us-gaap:CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
RULE = "cash > cash_and_restricted_cash"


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


def totals(conn, company: str) -> dict[str, tuple[Decimal, str, str]]:
    return {end.isoformat(): (value, tag, accession) for end, value, tag, accession in conn.execute(
        "SELECT period_end, value, source_tag, accession_no FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = 'cash_and_restricted_cash'", (company,))}


def findings(conn, company: str) -> dict[str, tuple[str, dict]]:
    return {end.isoformat(): (severity, detail) for end, severity, detail in conn.execute(
        "SELECT period_end, severity, detail FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = 'impossible_value' AND metric = 'cash_and_restricted_cash'",
        (company,))}


def test_a_disposal_group_total_below_the_filings_own_total_is_not_read(gold):
    read = totals(gold, WATER)
    assert read["2026-06-30"] == (Decimal(132_629_006), PLAIN, "0001104659-26-093370")
    assert read["2025-09-30"][:2] == (Decimal(123_554_648), PLAIN)
    assert read["2026-09-30"][:2] == (Decimal(129_150_692), PLAIN)
    assert findings(gold, WATER) == {}


def test_a_total_below_the_cash_it_holds_is_an_error(gold):
    found = findings(gold, ZURA)
    # one filing: the 10-Q for 2026-06-30 tags the total 205,134 under one tag and 205,134,000
    # under another (cash's): 222 reads the latter, so nothing is below the cash
    assert "2026-06-30" not in found
    assert totals(gold, ZURA)["2026-06-30"] == (
        Decimal(205_134_000), "us-gaap:CashAndCashEquivalentsAtCarryingValue",
        "0001855644-26-000006")
    # two filings, a scale apart: the later 10-Q's comparative in thousands, cash as first filed
    assert found["2025-06-30"] == ("error", {"rule": RULE,
                                             "accession_no": "0001855644-26-000006",
                                             "cash_accession_no": "0001410578-25-001783"})
    # the 10-Q for 2026-03-31 tags both in dollars
    assert "2026-03-31" not in found
    assert totals(gold, ZURA)["2026-03-31"][0] == Decimal(225_594_000)


def test_the_check_reads_both_figures_of_the_date(gold):
    pairs = dict(gold.execute(
        "SELECT q.period_end::text, (c.value > q.value * 1.01)"
        " FROM gold.quarterly_financials q JOIN gold.quarterly_financials c"
        " ON c.company_id = q.company_id AND c.period_end = q.period_end AND c.metric = 'cash'"
        " WHERE q.company_id = %s AND q.metric = 'cash_and_restricted_cash'", (ZURA,)).fetchall())
    assert {end for end, below in pairs.items() if below} == set(findings(gold, ZURA))
    assert date(2026, 6, 30).isoformat() in pairs
