"""Migration 243: figures in a currency of gold.measuring_units (IAS 29) are never made from two
filings' figures, on Edenor's real payload: its companyfacts as stored in bronze on hermes
(2026-12-05, fetched 2026-10-20), trimmed by trim_facts.py's rule to the two years to 2024-12-31
(fixtures/measuring_units/), and its 6-K results release figures as hermes read them
(fixtures/measuring_units/releases.json: the releases of those two years), through bronze ->
silver -> gold with its real SIC. GSK (fixtures/q4_as_filed/, pounds) is the control.

Edenor reports in Argentine pesos, hyperinflationary under IAS 29 since mid-2018: each filing
states every period, earlier ones included, in pesos of its own period end. Its 2024 20-F gives
2024 revenue 2,043,127M (December 2024 pesos) and 2023's 1,526,735M, which its 2023 20-F gave as
701,098M. Its Q3 2024 release gives nine months 1,412,638M (September 2024 pesos). 241's rules make
Q4 2024 the year less those nine months, 630,489M, two filings in two units: 243 leaves it out (on
hermes today, the 2025 20-F's year in December 2025 pesos less the same nine months reads
1,275,070M).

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

FIXTURES = Path(__file__).parent / "fixtures"
EDENOR, GSK = "0001395213", "0001131399"
M = Decimal(1_000_000)
FY2024_20F, Q3_2024_6K, Q2_2024_6K = ("0001292814-25-001581", "0001292814-24-004162",
                                      "0001292814-24-003027")


def releases(conn, path: Path) -> None:
    data = json.loads(path.read_text())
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
        for company, name, sic, folder in ((EDENOR, "EDENOR", "4911", "measuring_units"),
                                           (GSK, "GSK plc", "2834", "q4_as_filed")):
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)", (company, name, company, sic))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company, gzip.decompress(
                (FIXTURES / folder / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
            releases(conn, FIXTURES / folder / "releases.json")
        refresh_gold(conn, [EDENOR, GSK])
        yield conn


def quarter(conn, fn: str, metric: str, end: str) -> tuple | None:
    return conn.execute(
        f"SELECT value, value_source, accession_no, source_accessions FROM {fn}(%s, NULL)"
        " WHERE metric = %s AND period_end = %s AND period_start > %s::date - 100",
        ([EDENOR], metric, end, end)).fetchone()


def test_two_filings_two_units(gold):
    """The trap: 2023 revenue in December 2023 pesos (its 2023 20-F) and December 2024 pesos
    (its 2024 20-F), more than twice as many."""
    assert gold.execute(
        "SELECT accession_no, value FROM silver.financial_facts WHERE cik = %s"
        " AND metric = 'revenue' AND period_start = '2023-01-01' AND period_end = '2023-12-31'"
        " ORDER BY 1", (EDENOR,)).fetchall() == [
        ("0001292814-24-001535", 701_098 * M), (FY2024_20F, 1_526_735 * M)]


def test_241s_q4_from_two_filings_is_left_out(gold):
    """241's rules (gold.quarterly_candidates) make Q4 2024 revenue 630,489M and net income 39,332M
    from the 20-F's year and the Q3 release's nine months; gold.quarterly_rows serves neither,
    and gold holds neither."""
    value, source, cited, sources = quarter(gold, "gold.quarterly_candidates", "revenue",
                                            "2024-12-31")
    assert (value, source, cited, sorted(sources)) == (
        630_489 * M, "derived", FY2024_20F, [Q3_2024_6K, FY2024_20F])
    assert quarter(gold, "gold.quarterly_candidates", "net_income", "2024-12-31")[0] == \
        39_332 * M
    for metric in ("revenue", "net_income"):
        assert quarter(gold, "gold.quarterly_rows", metric, "2024-12-31") is None
        assert gold.execute(
            "SELECT count(*) FROM gold.quarterly_financials WHERE company_id = %s"
            " AND metric = %s AND period_end = '2024-12-31' AND period_start = '2024-10-01'",
            (EDENOR, metric)).fetchone() == (0,)


def test_each_filings_own_quarters_and_years_stay(gold):
    """A quarter one release states stays (Q2 and Q3 2024 revenue, 436,721M and 555,788M), and so
    does the year at its end (the TTM row is the 20-F's own 2,043,127M)."""
    assert quarter(gold, "gold.quarterly_rows", "revenue", "2024-06-30")[:3] == (
        436_721 * M, "reported", Q2_2024_6K)
    assert quarter(gold, "gold.quarterly_rows", "revenue", "2024-09-30")[:3] == (
        555_788 * M, "reported", Q3_2024_6K)
    assert gold.execute(
        "SELECT value, accession_no FROM gold.derived_financials WHERE company_id = %s"
        " AND metric = 'revenue' AND span = 'ttm' AND period_end = '2024-12-31'",
        (EDENOR,)).fetchone() == (2_043_127 * M, FY2024_20F)


def test_no_figure_of_edenor_is_made_from_two_filings(gold):
    """Every Edenor figure here was filed after 2018-07-01: none of gold's rows, quarters or
    derived (margins, growth, TTM), comes from more than one filing; 241's candidates did."""
    many = ("SELECT count(*) FROM {} WHERE company_id = %s"
            " AND (SELECT count(DISTINCT a) FROM unnest(source_accessions) a) > 1")
    assert gold.execute(many.format("gold.quarterly_financials"), (EDENOR,)).fetchone() == (0,)
    assert gold.execute(many.format("gold.derived_financials"), (EDENOR,)).fetchone() == (0,)
    assert gold.execute(
        "SELECT count(*) FROM gold.quarterly_candidates(%s, NULL) WHERE"
        " (SELECT count(DISTINCT a) FROM unnest(source_accessions) a) > 1",
        ([EDENOR],)).fetchone()[0] > 0


def test_pounds_are_no_measuring_unit(gold):
    """GSK: gold.quarterly_rows is gold.quarterly_candidates, both ways (its Q4s from three
    release quarters and the 20-F's year stay, test_q4_as_filed.py)."""
    for a, b in (("gold.quarterly_candidates", "gold.quarterly_rows"),
                 ("gold.quarterly_rows", "gold.quarterly_candidates")):
        assert gold.execute(f"SELECT count(*) FROM (SELECT * FROM {a}(%(c)s, NULL) EXCEPT ALL"
                            f" SELECT * FROM {b}(%(c)s, NULL)) x",
                            {"c": [GSK]}).fetchone()[0] == 0
    assert gold.execute(
        "SELECT count(*) FROM gold.quarterly_financials WHERE company_id = %s"
        " AND value_source = 'derived' AND period_end = '2021-12-31'", (GSK,)).fetchone()[0] > 0


def test_the_check_names_the_quarter_and_the_note_the_company(gold):
    """ops.check_financials names Q4 2024 revenue (series_gap, reason measuring_unit, info: 072's
    coverage) with the filing gold would cite and the one its nine months come from, never a
    value; gold.measuring_unit_companies gives the data note's row."""
    gold.execute("SELECT ops.check_financials(%s)", ([EDENOR],))
    found = {m: (s, d) for m, s, d in gold.execute(
        "SELECT metric, severity, detail FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = 'series_gap' AND period_end = %s",
        (EDENOR, date(2024, 12, 31)))}
    severity, detail = found["revenue"]
    assert severity == "info"
    assert detail == {"reason": "measuring_unit", "missing_from": "2024-10-01",
                      "missing_to": "2024-12-31", "currency": "ARS", "accession_no": FY2024_20F,
                      "quarter_accessions": [Q3_2024_6K]}
    (row,) = gold.execute("SELECT * FROM gold.measuring_unit_companies(%s)", ([EDENOR],))
    assert row[:3] == (EDENOR, "ARS", date(2018, 7, 1))
    assert row[5] == date(2024, 12, 31) and row[4] <= date(2023, 6, 30)
    assert gold.execute("SELECT * FROM gold.measuring_unit_companies(%s)", ([GSK],)).fetchall() \
        == []
