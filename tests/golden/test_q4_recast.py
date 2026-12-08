"""Migration 264 on real payloads: Sun Communities', Strata Critical Medical's and HeartCore's
companyfacts as stored in bronze on hermes (2026-12-07), trimmed by trim_facts.py's rule
(fixtures/q4_recast/; Honeywell's is fixtures/basis_breaks/'s, Bank of America's and CrowdStrike's
the reference set's), through bronze -> silver -> gold with their real SICs and fiscal year ends,
once for the module.

172's exception: a year whose own annual report restated the year before has no basis of its own,
and its fiscal Q4 subtracts the latest nine months (the later 10-Qs' recast). Right where the report
and the later 10-Qs are one re-presentation, wrong where a later filing recast the nine months
again:
- Bank of America's 2025 10-K gave 2024's revenue 105,856M for 101,887M; its Q3 2026 10-Q gave
  2025's nine months 84,730M for 81,917M, its first half and third quarter (55,690M + 29,040M)
  the same: Q4 113,097M - 84,730M = 28,367M, as its release prints. Kept.
- Honeywell's 2025 10-K re-presented 2024 for the Solstice spin-off (cost of sales 21,360M for
  23,836M); its Q3 2026 10-Q recast 2025's nine months for the Aerospace separation (8,928M),
  where its Q2 2026 10-Q's first half (11,121M) and the Q3 10-Q's own third quarter (3,155M) make
  14,276M: Q4 read 14,685M; its release prints 6,288M. No filing gives the nine months on the
  10-K's basis: left out, and named (series_gap, recast_nine_months).
- Sun Communities' Q3 2025 10-Q had re-presented 2024's nine months for the marinas it sold (0.705
  of their first figure) as its 2025 10-K did 2024's year (0.702); its 2026 10-Qs recast 2025
  again. Revenue: Q4 read 860.1M (2,306.1M less 1,446.0M); 264 reads 515.2M (less the Q3 2025
  10-Q's 1,790.9M), as its release prints.
- Strata Critical Medical's Q3 2025 10-Q re-presented 2024's nine months to 0.580, its 10-K 2024's
  year to 0.618 (not one re-presentation, more than 1% apart): its cost of revenue Q4 stays the
  year less the latest nine months, 52,375K, as its release prints.
- CrowdStrike's FY2026 10-K corrected FY2025's stock-based compensation (861,391K for 865,421K,
  0.995: no rounding) and its FY2027 10-Qs FY2026's nine months to match (802,042K for 822,728K)
  where the Q3 FY2026 10-Q had given FY2025's nine months as first filed: no evidence those were
  on the year's basis, so its Q4 stays the year less the latest nine months, 294,637K (the
  quarters then sum to the year, 1,096,679K).
- HeartCore's 2025 gross profit Q4 is left out as Honeywell's are (its Q3 2026 10-Q's nine months,
  1,334,557, against its Q2 2026 10-Q's half year, 74,767, plus that 10-Q's own third quarter,
  1,101,525). 043's step computes no gross profit from revenue and cost in its place: their Q4s
  stand on two bases (revenue less the nine months as filed by the year's day, cost less the
  latest), which would make -3,569,384.
Each expectation was checked against the new body run inline on hermes (2026-12-07).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
HONEYWELL, BOFA, SUN, STRATA = "0000773840", "0000070858", "0000912593", "0001779128"
CROWDSTRIKE, HEARTCORE = "0001535527", "0001892322"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes), fixture dir
    (HONEYWELL, "HONEYWELL INTERNATIONAL INC", "3724", "1231", "basis_breaks"),
    (BOFA, "BANK OF AMERICA CORP /DE/", "6021", "1231", ""),
    (SUN, "SUN COMMUNITIES INC", "6798", "1231", "q4_recast"),
    (STRATA, "Strata Critical Medical, Inc.", "4700", "1231", "q4_recast"),
    (CROWDSTRIKE, "CrowdStrike Holdings, Inc.", "7372", "0131", ""),
    (HEARTCORE, "HeartCore Enterprises, Inc.", "7374", "1231", "q4_recast"),
]
IDS = [c[0] for c in COMPANIES]
Q4_2025 = date(2025, 12, 31)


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


def q4(conn, function: str, company: str, metric: str, end: date = Q4_2025):
    """The fiscal Q4 ending `end` (2025's) `function` (gold.quarterly_candidates or a copy) gives:
    value, source, accessions; () when none."""
    row = conn.execute(f"SELECT value, value_source, source_accessions FROM {function}(%s, NULL)"
                       " WHERE company_id = %s AND metric = %s AND period_end = %s"
                       " AND period_start > %s", ([company], company, metric, end,
                                                  end - timedelta(days=92))).fetchone()
    return tuple(row) if row else ()


def served(conn, company: str, metric: str, end: date = Q4_2025):
    row = conn.execute("SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
                       " AND metric = %s AND period_end = %s AND period_start > %s",
                       (company, metric, end, end - timedelta(days=92))).fetchone()
    return row[0] if row else None


def old_candidates(conn) -> str:
    """263's gold.best_facts and 247's gold.quarterly_candidates over it, as pg_temp copies."""
    def copy(migration: str, name: str, as_name: str) -> str:
        sql = (MIGRATIONS / migration).read_text()
        m = re.search(rf"^CREATE OR REPLACE FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                      re.M | re.S)
        assert m, (migration, name)
        return m.group(0).replace(f"FUNCTION {name}(", f"FUNCTION pg_temp.{as_name}(", 1)
    conn.execute(copy("263_copied_instants.sql", "gold.best_facts", "best_facts_263"))
    body = copy("247_versions_across_tags.sql", "gold.quarterly_candidates",
                "quarterly_candidates_247")
    old = "gold.best_facts(p_company_ids, p_as_of)"
    assert body.count(old) == 1
    conn.execute(body.replace(old, "pg_temp.best_facts_263(p_company_ids, p_as_of)"))
    return "pg_temp.quarterly_candidates_247"


def test_a_q4_whose_nine_months_a_second_event_recast_is_left_out(gold):
    assert gold.execute("SELECT gold.rules_version() >= 264,"
                        " ops.check_financials_version() >= 264").fetchone() == (True, True)
    old = old_candidates(gold)
    assert q4(gold, old, HONEYWELL, "cost_of_revenue")[:2] == (Decimal(14_685_000_000),
                                                               "derived")
    for metric in ("cost_of_revenue", "research_and_development", "sga", "operating_income"):
        assert q4(gold, "gold.quarterly_candidates", HONEYWELL, metric) == (), metric
        assert served(gold, HONEYWELL, metric) is None, metric
    # the year and the quarters before it stay
    assert gold.execute("SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
                        " AND metric = 'cost_of_revenue' AND period_end = '2025-09-30'"
                        " AND period_start = '2025-07-01'", (HONEYWELL,)).fetchone() == (
        Decimal(3_155_000_000),)
    assert gold.execute("SELECT value FROM gold.best_facts(%s) WHERE metric = 'cost_of_revenue'"
                        " AND tag = 'CostOfGoodsAndServicesSold' AND period_type = 'annual'"
                        " AND period_end = '2025-12-31'", ([HONEYWELL],)).fetchall() == [
        (Decimal(23_613_000_000),)]


def test_best_facts_says_none_with_the_filing_and_no_figure(gold):
    """The nine months' row: basis_accession the Q3 2026 10-Q, basis_value none."""
    assert gold.execute("SELECT value, basis_value, basis_accession FROM gold.best_facts(%s)"
                        " WHERE metric = 'cost_of_revenue' AND tag = 'CostOfGoodsAndServicesSold'"
                        " AND period_type = 'ytd' AND period_start = '2025-01-01'"
                        " AND period_end = '2025-09-30'", ([HONEYWELL],)).fetchall() == [
        (Decimal(8_928_000_000), None, "0000773840-26-000143")]


def test_the_check_names_the_quarter(gold):
    """series_gap, info, reason recast_nine_months: the quarter, the year's tag and report, the
    latest nine months' filing (never values); no plain contiguity gap for it."""
    rows = gold.execute("SELECT severity, detail FROM ops.quality_findings"
                        " WHERE company_id = %s AND check_name = 'series_gap'"
                        " AND metric = 'cost_of_revenue' AND period_end = %s",
                        (HONEYWELL, Q4_2025)).fetchall()
    assert len(rows) == 1  # no plain gap beside it
    severity, detail = rows[0]
    assert severity == "info"
    assert detail == {"reason": "recast_nine_months", "missing_from": "2025-10-01",
                      "missing_to": "2025-12-31", "tag": "us-gaap:CostOfGoodsAndServicesSold",
                      "accession_no": "0000773840-26-000143",
                      "annual_accession": "0000773840-26-000013"}


def test_one_re_presentation_keeps_172_s_exception(gold):
    """Bank of America's 2025: the latest nine months, as before."""
    old = old_candidates(gold)
    for function in (old, "gold.quarterly_candidates"):
        value, source, accessions = q4(gold, function, BOFA, "revenue")
        assert (value, source) == (Decimal(28_367_000_000), "derived"), function
        assert "0000070858-26-000548" in accessions
    assert served(gold, BOFA, "revenue") == Decimal(28_367_000_000)


def test_nine_months_on_the_year_s_basis_already_are_its_basis(gold):
    """Sun Communities' 2025 revenue: the Q3 2025 10-Q's nine months, 1,790.9M, for 1,446.0M."""
    old = old_candidates(gold)
    assert q4(gold, old, SUN, "revenue")[:2] == (Decimal(860_100_000), "derived")
    value, source, accessions = q4(gold, "gold.quarterly_candidates", SUN, "revenue")
    assert (value, source) == (Decimal(515_200_000), "derived")
    assert "0000912593-25-000263" in accessions
    assert served(gold, SUN, "revenue") == Decimal(515_200_000)


def test_two_re_presentations_apart_keep_the_latest(gold):
    """Strata's 2025 cost of revenue: 0.580 against 0.618 is no match; the latest nine months."""
    old = old_candidates(gold)
    for function in (old, "gold.quarterly_candidates"):
        assert q4(gold, function, STRATA, "cost_of_revenue")[:2] == (Decimal(52_375_000),
                                                                     "derived"), function


def test_a_correction_in_the_report_keeps_the_latest(gold):
    """CrowdStrike's FY2026 stock-based compensation: the report's FY2025 0.995 of the figure
    before (a correction, no rounding), the Q3 FY2026 10-Q's FY2025 nine months as first filed: no
    evidence; the latest nine months (the FY2027 Q3 10-Q's), as 172's exception."""
    fy2026 = date(2026, 1, 31)
    old = old_candidates(gold)
    for function in (old, "gold.quarterly_candidates"):
        value, source, accessions = q4(gold, function, CROWDSTRIKE, "stock_based_compensation",
                                       fy2026)
        assert (value, source) == (Decimal(294_637_000), "derived"), function
        assert "0001535527-26-000038" in accessions, function
    assert served(gold, CROWDSTRIKE, "stock_based_compensation", fy2026) == Decimal(294_637_000)
    # the nine months' row: no basis of its own (172's exception), the latest
    assert gold.execute("SELECT value, basis_value, basis_accession FROM gold.best_facts(%s)"
                        " WHERE metric = 'stock_based_compensation'"
                        " AND tag = 'ShareBasedCompensation'"
                        " AND period_type = 'ytd' AND period_start = '2025-02-01'"
                        " AND period_end = '2025-10-31'", ([CROWDSTRIKE],)).fetchall() == [
        (Decimal(802_042_000), None, None)]


def test_no_gross_profit_is_computed_for_one_left_out(gold):
    """HeartCore's 2025: the tagged gross profit Q4 left out, none computed from revenue and cost
    (whose Q4s stay, on two bases), and the check names it."""
    old = old_candidates(gold)
    assert q4(gold, old, HEARTCORE, "gross_profit")[:2] == (Decimal(1_816_896), "derived")
    assert q4(gold, "gold.quarterly_candidates", HEARTCORE, "gross_profit") == ()
    assert served(gold, HEARTCORE, "gross_profit") is None
    for function in (old, "gold.quarterly_candidates"):
        assert q4(gold, function, HEARTCORE, "revenue")[:2] == (Decimal(1_915_933), "derived")
        assert q4(gold, function, HEARTCORE, "cost_of_revenue")[:2] == (Decimal(5_485_317),
                                                                        "derived")
    assert gold.execute("SELECT detail->>'reason', detail->>'accession_no'"
                        " FROM ops.quality_findings WHERE company_id = %s"
                        " AND check_name = 'series_gap' AND metric = 'gross_profit'"
                        " AND period_end = %s",
                        (HEARTCORE, Q4_2025)).fetchall() == [
        ("recast_nine_months", "0001493152-26-052056")]


def test_only_restating_years_fiscal_q4s_change(gold):
    """247's candidates over 263's best_facts beside 264's: every row that differs is a fiscal Q4
    2025 (Honeywell's, Sun's, HeartCore's), and Bank of America's, Strata's and CrowdStrike's rows
    are all the same."""
    old = old_candidates(gold)
    cols = "company_id, metric, period_start, period_end, value, value_source"
    before = set(gold.execute(f"SELECT {cols} FROM {old}(%s, NULL)", (IDS,)).fetchall())
    after = set(gold.execute(f"SELECT {cols} FROM gold.quarterly_candidates(%s, NULL)",
                             (IDS,)).fetchall())
    changed = before ^ after
    assert changed
    assert {r[0] for r in changed} == {HONEYWELL, SUN, HEARTCORE}
    for r in changed:
        assert r[3] == Q4_2025 and r[2] > date(2025, 9, 30), r
