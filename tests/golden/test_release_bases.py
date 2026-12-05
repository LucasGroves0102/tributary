"""Migration 239 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-04), trimmed by trim_facts.py's rule (fixtures/release_bases/), and their 6-K results
release figures as hermes read them (fixtures/release_bases/releases.json: the releases of the two
years up to each fixture's end), through bronze -> silver -> gold with their real SICs, once for
the module.

- A fiscal Q4 whose nine months are a release's figure isn't the year less them where a release
  table of the company's gives the year and the quarter on another basis (Equinox Gold's FY2025:
  Q4 revenue read 95,821,000, its release prints 681.4M), nor are the company-year's other
  metrics whose nine months are that release's and of which no release table gives a year and a
  quarter; one a table gives is tested by it alone (Jumia's 2023 net income stays). The TTM stays
  the stated year; the check names each such quarter (series_gap, reason release_basis), and
  196's contiguity rule, which names the hole without 239 (Jumia's Q4 2023 at Q1 2024), doesn't
  name it again.
- Releases on the year's basis change nothing (Grab's revenue, Pembina's), nor does one whose
  year isn't the annual report's (Grab's net income: no scale makes its release's year the 20-F's,
  so nothing tests it; since 240 its release net income, all holders' beside the owners' years,
  is left out before quarterly_rows reads it: test_release_net_income.py).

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

HERE = Path(__file__).parent / "fixtures" / "release_bases"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
EQX, JMIA, PBA, GRAB = "0001756607", "0001756708", "0001546066", "0001855612"
COMPANIES = [  # company_id, name, SIC (silver.companies on hermes)
    (EQX, "Equinox Gold Corp.", "1040"),
    (JMIA, "Jumia Technologies AG", "5961"),
    (PBA, "PEMBINA PIPELINE CORP", "1382"),
    (GRAB, "Grab Holdings Ltd", "7389"),
]
M = Decimal(1_000_000)


def releases(conn) -> None:
    data = json.loads((HERE / "releases.json").read_text())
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
                     " silver.release_reads, gold.financials_known, gold.known_companies")
        conn.execute("DELETE FROM ops.company_builds")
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


def findings(conn, company: str, check: str, end: str) -> dict[str, tuple[str, dict]]:
    return {m: (s, d) for m, s, d in conn.execute(
        "SELECT metric, severity, detail FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = %s AND period_end = %s", (company, check, date.fromisoformat(end)))}


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_a_q4_a_release_proves_on_another_basis_is_left_out(gold):
    """Equinox Gold's FY2025 40-F (0001628280-26-022120): revenue 1,817,195,000 (continuing
    operations); its Q3 2025 release (0001628280-25-049729): nine months 1,721,374,000, operations
    it has sold since included. Its Q4 release (0001628280-26-010153, EX-99.2 table 4) prints the
    year 1,817.2 and the quarter 681.4: nine months 1,135.8M, 0.66 of those gold would subtract.
    Q4 read 95,821,000. Net income (187,530,000; the 40-F prints 197.5M) and operating income
    (127,806,000; printed 292.5M), their nine months the same release's, go too."""
    for metric in ("revenue", "net_income", "operating_income"):
        assert row(gold, EQX, metric, "2025-12-31") is None, metric
    q3 = row(gold, EQX, "revenue", "2025-09-30")
    assert (q3["value"], q3["accession_no"]) == (Decimal("819010000"), "0001628280-25-049729")
    ttm = row(gold, EQX, "revenue", "2025-12-31", "ttm")
    assert (ttm["value"], ttm["accession_no"]) == (Decimal("1817195000"),
                                                   "0001628280-26-022120")


def test_the_check_names_each_quarter_left_out(gold):
    found = findings(gold, EQX, "series_gap", "2025-12-31")
    assert found["revenue"] == ("info", {
        "reason": "release_basis", "missing_from": "2025-10-01", "missing_to": "2025-12-31",
        "tag": "ifrs-full:Revenue", "accession_no": "0001628280-26-010153",
        "annual_accession": "0001628280-26-022120", "ratio": 0.6598})
    for metric in ("net_income", "operating_income"):  # the revenue table proved it
        severity, detail = found[metric]
        assert severity == "info"
        assert (detail["reason"], detail["basis_metric"], detail["accession_no"]) == (
            "release_basis", "revenue", "0001628280-26-010153")


def test_jumia_q4_2023_and_no_second_finding_for_the_hole(gold):
    """Jumia's Q4 2023 release (0001756708-24-000003) prints the year and the quarter: revenue's
    nine months 0.91 of its Q3 release's, operating income's 0.95; Q4 read 46,724,000 and
    -643,000. Net income's (-17,646,000) agrees and stays. Q1 2024 is served after the hole:
    226's check (196's contiguity rule) names the hole there; 239's names it once, at Q4 2023."""
    assert row(gold, JMIA, "revenue", "2023-12-31") is None
    assert row(gold, JMIA, "operating_income", "2023-12-31") is None
    assert row(gold, JMIA, "net_income", "2023-12-31")["value"] == Decimal("-17646000")
    for end in ("2023-06-30", "2023-09-30", "2024-03-31"):
        assert row(gold, JMIA, "revenue", end) is not None, end
    hole = {"missing_from": "2023-10-01", "missing_to": "2023-12-31"}
    with gold.transaction(force_rollback=True):
        gold.execute(temp_copy("226_negative_lines.sql", "ops.check_financials",
                               "check_financials_226"))
        gold.execute("SELECT pg_temp.check_financials_226(%s)", ([JMIA],))
        before = findings(gold, JMIA, "series_gap", "2024-03-31")
        assert before["revenue"] == ("info", hole)
        assert before["operating_income"] == ("info", hole)
        assert not findings(gold, JMIA, "series_gap", "2023-12-31")
    gold.execute("SELECT ops.check_financials(%s)", ([JMIA],))
    found = findings(gold, JMIA, "series_gap", "2023-12-31")
    assert found["revenue"][1]["reason"] == "release_basis"
    assert found["revenue"][1]["ratio"] == 0.9092
    assert found["operating_income"][1]["ratio"] == 0.9474
    assert "net_income" not in found
    later = findings(gold, JMIA, "series_gap", "2024-03-31")
    assert "revenue" not in later and "operating_income" not in later


def test_releases_on_the_year_s_basis_change_nothing(gold):
    """Grab's Q4 2024 release (0001855612-25-000005) table gives revenue 2,797M and 764M: nine
    months 2,033M, its Q3 release's ('$', at a USD reporter). Its net income there, -158M for the
    year, is all holders' where the 20-F's year is the owners' share: no scale makes it the year
    gold subtracts from, so nothing tests the Q4, which 225's quarterly_rows gives alike: none,
    since 240's best_facts leaves the release's nine months out (its non-controlling interests
    are 33.5% of 2024's net income; test_release_net_income.py). Pembina's Q3 2024 release ('$',
    at a CAD reporter whose reports are CAD) gives the nine months 5,239M."""
    grab = row(gold, GRAB, "revenue", "2024-12-31")
    assert (grab["value"], grab["unit"], grab["value_source"]) == (764 * M, "USD", "derived")
    pba = row(gold, PBA, "revenue", "2024-12-31")
    assert (pba["value"], pba["unit"], pba["value_source"]) == (2_145 * M, "CAD", "derived")
    gold.execute(temp_copy("225_sign_twins.sql", "gold.quarterly_rows", "quarterly_rows_225"))
    q = ("SELECT * FROM {}(%s, NULL) WHERE metric = 'net_income' AND period_end = '2024-12-31'")
    ni = gold.execute(q.format("gold.quarterly_rows"), ([GRAB],)).fetchall()
    assert ni == [] and ni == gold.execute(q.format("pg_temp.quarterly_rows_225"),
                                           ([GRAB],)).fetchall()
    for company in (GRAB, PBA):
        assert not gold.execute(
            "SELECT 1 FROM ops.quality_findings WHERE company_id = %s AND check_name ="
            " 'series_gap' AND detail->>'reason' = 'release_basis'", (company,)).fetchall()


def test_the_q4_left_out_is_never_known(gold):
    """Gold's history replays the same rule: Equinox's Q4 2025 revenue is never known, from its
    40-F's day (2026-03-31), when 225 read 95,821,000, as before it (no XBRL year then, and the Q4
    release prints its figures with no scale the reader reads: 165's size test leaves them out);
    its Q3 is."""
    gold.execute("SELECT gold.rebuild_known(%s)", ([EQX],))
    assert gold.execute(
        "SELECT count(*) FROM gold.financials_known WHERE company_id = %s AND span = 'quarter'"
        " AND metric = 'revenue' AND period_end = '2025-12-31'", (EQX,)).fetchone()[0] == 0
    assert gold.execute(
        "SELECT count(*) FROM gold.financials_known WHERE company_id = %s AND span = 'quarter'"
        " AND metric = 'revenue' AND period_end = '2025-09-30'", (EQX,)).fetchone()[0] >= 1
