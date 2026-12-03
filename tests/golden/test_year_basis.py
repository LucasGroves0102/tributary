"""Migration 172 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/basis/), and ASML's 6-K results release
figures as hermes read them (fixtures/basis/asml_releases.json), through bronze -> silver -> gold
with their real SICs, once for the module.

- A fiscal Q4 is the year less the nine months as filed by the day the year was: IFF's 2026 10-Q
  recast 2025's nine months for a divestiture (8,301 -> 5,838) and Q4 read 5,052 for 2,589.
- A TTM sum of quarters restated after the year that no longer makes the year: the stated year.
- A 10-Q's figure dated as a whole year ranks after the annual report's (Comfort Systems' Q1 2026
  10-Q tags 1,831 for 2025-01-01..2025-12-31).
- An annual report's quarter-context fact carrying the year's value is the year (L3Harris' FY2025
  10-K: 21,325 for 2024-09-28..2025-01-03, read as Q4 FY2024).
- Commercial paper joins the current portion unless within 1% of it (Apple's 9,923 beside 9,345;
  Analog Devices' 547 beside 499; Parker-Hannifin's line of 1,791 beside its 1,800 of paper is one).
- A fiscal Q4 from three quarters where no nine months give it (ASML's releases print quarters).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "basis"
IFF, LHX, FIX, ASML = "0000051253", "0000202058", "0001035983", "0000937966"
ADI, PH, AAPL = "0000006281", "0000076334", "0000320193"
COMPANIES = [  # company_id, name, SIC (silver.companies on hermes)
    (IFF, "INTERNATIONAL FLAVORS & FRAGRANCES INC", "2860"),
    (LHX, "L3HARRIS TECHNOLOGIES, INC. /DE/", "3812"),
    (FIX, "COMFORT SYSTEMS USA INC", "1731"),
    (ASML, "ASML HOLDING NV", "3559"),
    (ADI, "ANALOG DEVICES INC", "3674"),
    (PH, "Parker-Hannifin Corp", "3490"),
    (AAPL, "Apple Inc.", "3571"),
]
M = Decimal(1_000_000)


def releases(conn) -> None:
    data = json.loads((HERE / "asml_releases.json").read_text())
    for r in data["reads"]:
        conn.execute("INSERT INTO silver.release_reads (accession_no, cik, form, period, filed,"
                     " reader, figures, left_out) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                     (r["accession_no"], r["cik"], r["form"], r["period"], r["filed"],
                      r["reader"], r["figures"], json.dumps(r["left_out"])))
    for f in data["figures"]:
        conn.execute(
            "INSERT INTO silver.release_figures (accession_no, metric, period_start, period_end,"
            " months, value, currency, scale, scale_named, label, section_key, table_no, row_no,"
            " col_no, titled, attributable) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
            " %s, %s, %s, %s, %s)",
            (f["accession_no"], f["metric"], f["period_start"], f["period_end"], f["months"],
             Decimal(str(f["value"])), f["currency"], f["scale"], f["scale_named"], f["label"],
             f["section_key"], f["table_no"], f["row_no"], f["col_no"], f["titled"],
             f["attributable"]))


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies, silver.release_figures,"
                     " silver.release_reads")
        for company, name, sic in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)", (company, name, company, sic))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        releases(conn)
        refresh_gold(conn, [c[0] for c in COMPANIES])
        yield conn


def row(conn, company: str, metric: str, end: str, span: str = "quarter") -> dict | None:
    table = "gold.quarterly_financials" if span == "quarter" else "gold.derived_financials"
    extra = "" if span == "quarter" else " AND span = 'ttm'"
    cur = conn.cursor(row_factory=psycopg.rows.dict_row)
    cur.execute(f"SELECT * FROM {table} WHERE company_id = %s AND metric = %s"
                f" AND period_end = %s{extra}", (company, metric, end))
    return cur.fetchone()


def test_fiscal_q4_is_the_year_less_the_nine_months_it_was_filed_beside(gold):
    """IFF's FY2025 10-K (0000051253-26-000006): revenue 10,890M; its Q3 2025 10-Q
    (0000051253-25-000049) nine months 8,301M; the Q3 2026 10-Q (0000051253-26-000041) recast
    them to 5,838M. Q4 is 2,589M (was 5,052M), citing the 10-Q the year was filed beside."""
    q4 = row(gold, IFF, "revenue", "2025-12-31")
    assert (q4["period_start"], q4["value"], q4["value_source"]) == (
        date(2025, 10, 1), 2_589 * M, "derived")
    assert q4["source_accessions"] == ["0000051253-25-000049", "0000051253-26-000006"]
    # the nine months gold reads for 2025 stay the latest filing's (the recast)
    nine = gold.execute(
        "SELECT value FROM gold.best_facts(ARRAY[%s]) WHERE metric = 'revenue'"
        " AND period_start = '2025-01-01' AND period_end = '2025-09-30'", (IFF,)).fetchall()
    assert nine == [(5_838 * M,)]


def test_a_ttm_of_quarters_restated_after_the_year_reads_the_stated_year(gold):
    """Gold's FY2025 TTM for IFF summed quarters on two bases (11,683M); the 10-K states
    10,890M."""
    ttm = row(gold, IFF, "revenue", "2025-12-31", "ttm")
    assert (ttm["value"], ttm["accession_no"]) == (10_890 * M, "0000051253-26-000006")


def test_a_10q_figure_dated_as_a_year_ranks_after_the_annual_report(gold):
    """Comfort Systems' Q1 2026 10-Q (0001104659-26-047689) tags Revenues 1,831.286M for
    2025-01-01..2025-12-31; its 10-K (0001104659-26-017530) gives the year 9,101.641M. Gold read
    the 10-Q's as the year (the later filing), and Q4 2025 came out negative and was left out."""
    q4 = row(gold, FIX, "revenue", "2025-12-31")
    assert (q4["value"], q4["value_source"]) == (Decimal("2646067000"), "derived")
    ttm = row(gold, FIX, "revenue", "2025-12-31", "ttm")
    assert ttm["value"] == Decimal("9101641000")


def test_an_annual_report_s_quarter_carrying_the_year_is_the_year(gold):
    """L3Harris' FY2025 10-K (0000202058-26-000015) tags FY2024 revenue 21,325M with the year's
    context and with a quarter's (2024-09-28..2025-01-03). Gold read the quarter fact as Q4
    (21,325M) and FY2024 as 37,127M."""
    q4 = row(gold, LHX, "revenue", "2025-01-03")
    assert (q4["value"], q4["value_source"]) == (5_523 * M, "derived")
    assert row(gold, LHX, "revenue", "2025-01-03", "ttm")["value"] == 21_325 * M


def test_commercial_paper_beside_the_current_portion_is_debt(gold):
    """Apple's Q3 FY2025 10-Q: commercial paper 9,923M, term debt due within a year 9,345M
    (paper 6.2% above it: 155 read it as a total holding the portion). Analog Devices' FY2023
    10-K: short-term debt (paper) 547.224M beside 499.052M due on its notes."""
    aapl = row(gold, AAPL, "long_term_debt_current", "2025-06-28")
    assert (aapl["value"], aapl["source_tag"]) == (
        19_268 * M, "us-gaap:LongTermDebtCurrent+CommercialPaper")
    adi = row(gold, ADI, "long_term_debt_current", "2023-10-28")
    assert adi["value"] == Decimal("1046276000")


def test_paper_within_one_percent_of_the_line_is_the_line(gold):
    """Parker-Hannifin's FY2025 10-K: 'notes payable and long-term debt payable within one year'
    1,791M, its commercial paper 1,800M: one line, not two."""
    ph = row(gold, PH, "long_term_debt_current", "2025-06-30")
    assert (ph["value"], ph["source_tag"]) == (
        1_791 * M, "us-gaap:LongTermDebtAndCapitalLeaseObligationsCurrent")


def test_fiscal_q4_from_three_release_quarters(gold):
    """ASML's 20-F gives 2025 revenue 32,667.3M; its 6-K releases Q1-Q3 7,742M, 7,692M and
    7,516M, no nine months. Q4 is 9,717.3M (its Q4 release prints 9,718M, never read: it ends at
    the 20-F's year), and the TTMs after it exist."""
    q4 = row(gold, ASML, "revenue", "2025-12-31")
    assert (q4["period_start"], q4["value"], q4["value_source"]) == (
        date(2025, 10, 1), Decimal("9717300000"), "derived")
    assert abs(q4["value"] - 9_718 * M) < Decimal("0.0001") * q4["value"]
    assert row(gold, ASML, "revenue", "2025-12-31", "ttm")["value"] == Decimal("32667300000")
    assert row(gold, ASML, "revenue", "2026-03-31", "ttm")["value"] == Decimal("33692300000")
