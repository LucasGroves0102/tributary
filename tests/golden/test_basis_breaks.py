"""Migration 255 on real payloads: five companies' companyfacts as stored in bronze on hermes
(2026-12-06), trimmed by trim_facts.py's rule (fixtures/basis_breaks/), through bronze -> silver ->
gold with their real SICs and fiscal year ends, once for the module.

A later filing that re-presents earlier quarters (a business sold, spun off or discontinued) and
tags only some of their lines leaves gold's quarters on two bases, since gold serves each line
as its latest filing states it:
- Accendra's (ex-Owens & Minor) Q1 2026 10-Q recasts Q1 2025's revenue to 673,884,000 and prints
  no gross profit; gold served the original 10-Q's 526,013,000 (revenue there 2,632,048,000)
  beside it, a gross margin of 78% for 47%.
- Honeywell's Q3 2026 10-Q recasts Q3 2025 for the Aerospace separation (revenue 4,929M) with no
  gross profit; the 10-K's 3,233M (revenue there 9,437M) stood beside it. Its TTM revenue at
  2026-09-30 read 33,614M: that 10-Q's nine months are 15,004M, the three quarters gold serves
  23,856M (two as first filed).
- FMC's 2019 re-presentation for Livent gives 2017's gross profit (Q1 189.2M) beside revenue as
  first filed (596.0M), whose own filing gives gross profit of 216.2M.
gold.basis_breaks names such a line; gold.derived_rows serves no margin on it and no TTM sum a
year-to-date of its latest filing says is on two bases; ops.check_financials warns
(impossible_value, rule 'revenue_basis'). Hasbro's Q3 2025 (its 10-Q's two revenue tags, one
operating income) is no break; its latest TTM revenue, a sum of two tags, goes. Apple is
untouched.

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

HERE = Path(__file__).parent / "fixtures" / "basis_breaks"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
HONEYWELL, ACCENDRA, FMC, HASBRO, APPLE = (
    "0000773840", "0000075252", "0000037785", "0000046080", "0000320193")
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (HONEYWELL, "HONEYWELL INTERNATIONAL INC", "3724", "1231"),
    (ACCENDRA, "ACCENDRA HEALTH INC/VA/", "5047", "1231"),
    (FMC, "FMC CORP", "2800", "1231"),
    (HASBRO, "HASBRO, INC.", "3944", "1227"),
    (APPLE, "Apple Inc.", "3571", "0925"),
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
        for company, name, sic, year_end in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        refresh_gold(conn, IDS)
        yield conn


def quarter(conn, company: str, metric: str, end: str) -> tuple:
    row = conn.execute("SELECT value, accession_no FROM gold.quarterly_financials"
                       " WHERE company_id = %s AND metric = %s AND period_end = %s"
                       " AND period_start IS NOT NULL",
                       (company, metric, date.fromisoformat(end))).fetchone()
    return tuple(row) if row else ()


def derived(conn, company: str, span: str, metric: str, end: str):
    row = conn.execute("SELECT value FROM gold.derived_financials WHERE company_id = %s"
                       " AND span = %s AND metric = %s AND period_end = %s",
                       (company, span, metric, date.fromisoformat(end))).fetchone()
    return row[0] if row else None


def finding(conn, company: str, metric: str, end: str) -> tuple:
    row = conn.execute("SELECT severity, detail FROM ops.quality_findings WHERE company_id = %s"
                       " AND check_name = 'impossible_value' AND metric = %s AND period_end = %s"
                       " AND detail->>'rule' = 'revenue_basis'",
                       (company, metric, date.fromisoformat(end))).fetchone()
    return tuple(row) if row else ()


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_a_line_on_another_basis_keeps_its_figure_and_loses_its_margin(gold):
    assert gold.execute("SELECT gold.rules_version() >= 255,"
                        " ops.check_financials_version() >= 255").fetchone() == (True, True)
    # Accendra Q1 2025: revenue recast, gross profit as first filed
    assert quarter(gold, ACCENDRA, "revenue", "2025-03-31") == (
        673_884_000, "0001104659-26-058465")
    assert quarter(gold, ACCENDRA, "gross_profit", "2025-03-31") == (
        526_013_000, "0001558370-25-006964")
    assert derived(gold, ACCENDRA, "quarter", "gross_margin", "2025-03-31") is None
    severity, detail = finding(gold, ACCENDRA, "gross_profit", "2025-03-31")
    assert severity == "warning"
    assert detail["witness"] == "revenue"
    assert detail["accession_no"] == "0001558370-25-006964"
    assert detail["other_accession_no"] == "0001104659-26-058465"
    assert Decimal(str(detail["factor"])) == Decimal("3.9058")  # 2,632,048,000 / 673,884,000
    # Honeywell Q3 2025: the 10-K's gross profit beside the recast revenue
    assert quarter(gold, HONEYWELL, "revenue", "2025-09-30") == (
        4_929_000_000, "0000773840-26-000143")
    assert quarter(gold, HONEYWELL, "gross_profit", "2025-09-30") == (
        3_233_000_000, "0000773840-26-000013")
    assert derived(gold, HONEYWELL, "quarter", "gross_margin", "2025-09-30") is None
    assert finding(gold, HONEYWELL, "gross_profit", "2025-09-30")[1]["witness"] == "revenue"


def test_the_other_way_round_revenue_s_filing_gives_the_line(gold):
    """FMC's 2017: gross profit re-presented, revenue as first filed; the revenue's own filing
    gives gross profit of 216.2M for the 189.2M served."""
    assert quarter(gold, FMC, "gross_profit", "2017-03-31") == (189_200_000,
                                                                "0000037785-19-000101")
    assert quarter(gold, FMC, "revenue", "2017-03-31")[0] == 596_000_000
    assert derived(gold, FMC, "quarter", "gross_margin", "2017-03-31") is None
    severity, detail = finding(gold, FMC, "gross_profit", "2017-03-31")
    assert (severity, detail["witness"]) == ("warning", "line")
    assert Decimal(str(detail["factor"])) == Decimal("1.1427")  # 216.2 / 189.2


def test_a_ttm_across_a_recast_is_left_out(gold):
    """Honeywell's TTM revenue at 2026-09-30: 243's sum 33,614M; 255 serves none. Its year at
    2025-12-31 (the 10-K's) stays."""
    gold.execute(temp_copy("243_measuring_units.sql", "gold.derived_rows", "derived_rows_243"))
    before = gold.execute(
        "SELECT value FROM pg_temp.derived_rows_243(%s, NULL, NULL) WHERE span = 'ttm'"
        " AND metric = 'revenue' AND period_end = '2026-09-30'", ([HONEYWELL],)).fetchone()
    assert before == (33_614_000_000,)
    assert derived(gold, HONEYWELL, "ttm", "revenue", "2026-09-30") is None
    assert derived(gold, HONEYWELL, "ttm", "operating_margin", "2026-09-30") is None
    assert derived(gold, HONEYWELL, "ttm", "revenue", "2025-12-31") is not None


def test_hasbro_s_line_stays_and_its_tag_mix_goes(gold):
    """Hasbro's Q3 2025: its 10-Q tags revenue twice (Revenues 1,590.1M, RevenueFromContract...
    1,387.5M) and one operating income, the same in the Q3 2026 10-Q: no break. Its TTM revenue at
    2026-09-27 adds Q1 and Q2 2026 under Revenues to Q3 under RevenueFromContract... (the only tag
    of its Q3 2026 10-Q): 3,998.9M for the nine months that 10-Q states as 3,735.1M, so it goes
    too."""
    assert finding(gold, HASBRO, "operating_income", "2025-09-28") == ()
    assert derived(gold, HASBRO, "quarter", "operating_margin", "2025-09-28") is not None
    assert derived(gold, HASBRO, "ttm", "revenue", "2026-09-27") is None


def test_only_rows_on_two_bases_go(gold):
    """243's body beside 255's on the same quarters: 255 only takes rows away (TTM sums of the
    five lines, the gross and operating margins, and the ratios on a TTM revenue it takes);
    Apple keeps every row."""
    gold.execute(temp_copy("243_measuring_units.sql", "gold.derived_rows", "derived_rows_243"))
    cols = "company_id, span, metric, period_end, value"
    before = set(gold.execute(f"SELECT {cols} FROM pg_temp.derived_rows_243(%s, NULL, NULL)",
                              (IDS,)).fetchall())
    after = set(gold.execute(f"SELECT {cols} FROM gold.derived_rows(%s, NULL, NULL)",
                             (IDS,)).fetchall())
    assert after <= before
    gone = before - after
    assert {c for c, *_ in gone} == {HONEYWELL, ACCENDRA, FMC, HASBRO}
    for _, span, metric, _, _ in gone:
        assert (span == "ttm" and metric in (
            "revenue", "net_sales", "cost_of_revenue", "gross_profit", "operating_income")) \
            or metric in ("gross_margin", "operating_margin", "net_margin", "fcf_margin",
                          "revenue_growth"), (span, metric)
