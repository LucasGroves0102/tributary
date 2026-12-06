"""Migration 254 on real payloads: four companies' companyfacts as stored in bronze on hermes
(2026-12-06), trimmed by trim_facts.py's rule (fixtures/after_quarter/), with their periodic
reports' dates from the submissions (submissions.json.gz: 125 rows), through bronze -> silver ->
gold with their real SICs and fiscal year ends, once for the module.

A balance-sheet figure dated 1 to 7 days after a quarter end that gives the same metric, on a day
no quarter of the company ends (no duration quarter of gold's, no periodic report's period), is no
quarter's balance sheet, and gold leaves it out:
- Axon's 10-K for 2018 (0001069183-19-000023) prints ASC 606's "January 1, 2018 (As adjusted)
  ... Total impacted assets 169,376", tagged us-gaap:Assets: gold served it as Q4 2017's total
  assets (338,112,000 printed), with "Total impacted stockholders' equity" 142,179,000 as its
  equity (167,444,000) and a current ratio of 1.17 (1.90), the calendar quarter's figures. ASC
  842's 2019-01-01 column likewise (732,023,000).
- TJX's ASC 842 table: "Adjusted February 3, 2019 ... Total Assets 22,570,137", a day after its
  fiscal year end (14,326,029,000 printed).
- Plumas Bancorp's 10-Qs tag "the newly combined company ... had total assets of approximately
  $2.3 billion" as us-gaap:Assets at 2025-07-02 (1,628,517,000 at 2025-06-30).
- BP's 20-F: IFRS 9 and 15's opening balance at 2018-01-01; BP's quarter end is its 20-F's
  period of report.
Every other figure stays as before (243's body beside 254's).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import json
import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "after_quarter"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
AXON, TJX, PLUMAS, BP = "0001069183", "0000109198", "0001168455", "0000313807"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (AXON, "AXON ENTERPRISE, INC.", "3480", "1231"),
    (TJX, "TJX COMPANIES INC /DE/", "5651", "0201"),
    (PLUMAS, "PLUMAS BANCORP", "6153", "1231"),
    (BP, "BP PLC", "2911", "1231"),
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
        for row in json.loads(gzip.decompress((HERE / "submissions.json.gz").read_bytes())):
            conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                         " filing_date, report_date) VALUES (%s, %s, %s, %s, %s)"
                         " ON CONFLICT (accession_no, cik) DO UPDATE SET form = EXCLUDED.form,"
                         " filing_date = EXCLUDED.filing_date, report_date = EXCLUDED.report_date",
                         (row["accession_no"], row["cik"], row["form"], row["filing_date"],
                          row["report_date"]))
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


def served(conn, company: str, metric: str, end: str):
    row = conn.execute("SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
                       " AND metric = %s AND period_end = %s AND period_start IS NULL",
                       (company, metric, date.fromisoformat(end))).fetchone()
    return row[0] if row else None


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_a_balance_sheet_dated_after_the_quarter_end_is_no_quarters(gold):
    assert gold.execute("SELECT gold.rules_version() >= 254").fetchone()[0]
    # Axon: ASC 606's and ASC 842's adoption columns
    assert served(gold, AXON, "total_assets", "2017-12-31") == 338_112_000
    assert served(gold, AXON, "total_assets", "2018-01-01") is None
    assert served(gold, AXON, "total_assets", "2019-01-01") is None
    assert served(gold, AXON, "stockholders_equity", "2017-12-31") == 167_444_000
    assert served(gold, AXON, "stockholders_equity", "2018-01-01") is None
    # TJX: ASC 842's "Adjusted February 3, 2019", a day after its fiscal year end
    assert served(gold, TJX, "total_assets", "2019-02-02") == 14_326_029_000
    assert served(gold, TJX, "total_assets", "2019-02-03") is None
    # Plumas: a sentence's "approximately $2.3 billion"
    assert served(gold, PLUMAS, "total_assets", "2025-06-30") == 1_628_517_000
    assert served(gold, PLUMAS, "total_assets", "2025-07-02") is None
    # BP: its 20-F's period of report is the quarter end
    assert served(gold, BP, "cash", "2017-12-31") is not None
    assert served(gold, BP, "cash", "2018-01-01") is None


def test_the_quarter_has_one_balance_sheet_and_its_ratios(gold):
    """The fiscal quarter's one column, the calendar quarter's figure, and no ratio on the day
    after (Axon's current ratio read 1.17 there for 1.90)."""
    assert gold.execute(
        "SELECT period_end::text, calendar_primary FROM gold.financials WHERE company_id = %s"
        " AND metric = 'total_assets' AND span = 'quarter' AND fiscal_year = 2017"
        " AND fiscal_quarter = 4", (AXON,)).fetchall() == [("2017-12-31", True)]
    assert gold.execute(
        "SELECT period_end::text, round(value, 2) FROM gold.derived_financials"
        " WHERE company_id = %s AND metric = 'current_ratio' AND span = 'quarter'"
        " AND period_end BETWEEN '2017-12-01' AND '2018-01-31'", (AXON,)).fetchall() == [
        ("2017-12-31", Decimal("1.90"))]


def test_only_instants_after_a_quarter_end_go(gold):
    """243's body beside 254's on the same candidates: nothing else changes."""
    gold.execute(temp_copy("243_measuring_units.sql", "gold.quarterly_rows", "quarterly_rows_243"))
    cols = "company_id, metric, period_start, period_end, value"
    before = set(gold.execute(f"SELECT {cols} FROM pg_temp.quarterly_rows_243(%s, NULL)",
                              (IDS,)).fetchall())
    after = set(gold.execute(f"SELECT {cols} FROM gold.quarterly_rows(%s, NULL)",
                             (IDS,)).fetchall())
    assert after <= before
    gone = before - after
    assert {(c, m, str(e)) for c, m, _, e, _ in gone} >= {
        (AXON, "total_assets", "2018-01-01"), (AXON, "total_assets", "2019-01-01"),
        (AXON, "stockholders_equity", "2018-01-01"), (TJX, "total_assets", "2019-02-03"),
        (PLUMAS, "total_assets", "2025-07-02"), (BP, "cash", "2018-01-01")}
    for c, m, start, end, _ in gone:
        assert start is None, (c, m, end)  # instants only
        # no duration quarter of the company ends that day
        assert not any(c2 == c and s2 is not None and e2 == end for c2, _, s2, e2, _ in after)
        # the metric's figure 1 to 7 days before stays
        assert any(c2 == c and m2 == m and s2 is None and 1 <= (end - e2).days <= 7
                   for c2, m2, s2, e2, _ in after), (c, m, end)


def test_as_of_a_day_the_same(gold):
    """As of 2018-06-30 (the known history's replay): Axon's Q1 10-Q gave 2018-01-01's column;
    its 10-K for 2017 dated the quarter end."""
    rows = gold.execute(
        "SELECT period_end::text, value FROM gold.quarterly_rows(%s, '2018-06-30')"
        " WHERE company_id = %s AND metric = 'total_assets' AND period_start IS NULL"
        " AND period_end BETWEEN '2017-12-01' AND '2018-01-31' ORDER BY 1",
        (IDS, AXON)).fetchall()
    assert rows == [("2017-12-31", 338_112_000)]
