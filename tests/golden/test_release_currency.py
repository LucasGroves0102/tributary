"""Migration 238 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-04), trimmed by trim_facts.py's rule (fixtures/release_currency/), and their 6-K results
release figures as hermes read them (fixtures/release_currency/releases.json: the releases of the
two years up to each fixture's end), through bronze -> silver -> gold with their real SICs, once
for the module.

- A release figure naming no currency is read in the company's currency only where its report
  nearest before the release is in it (Integra's CAD total assets of 2020-2021, Sigma Lithium's
  of 2024); a bare '$' only where that report isn't in another dollar (OR Royalties' CAD quarters
  of 2022-2023). As of a day the company reported in CAD, they read in CAD.
- A company that never changed currency reads every figure as before (Aduro, CAD; Pembina's '$'
  beside its CAD reports).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import json
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "release_currency"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
ITR, SGML, OR, ADUR, PBA = "0001722387", "0001848309", "0001627272", "0001863934", "0001546066"
COMPANIES = [  # company_id, name, SIC (silver.companies on hermes)
    (ITR, "Integra Resources Corp.", "1040"),
    (SGML, "Sigma Lithium Corp", "1000"),
    (OR, "OR Royalties Inc.", "1040"),
    (ADUR, "ADURO CLEAN TECHNOLOGIES INC.", "2800"),
    (PBA, "PEMBINA PIPELINE CORP", "1382"),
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


def row(conn, company: str, metric: str, end: str) -> dict | None:
    cur = conn.cursor(row_factory=psycopg.rows.dict_row)
    cur.execute("SELECT * FROM gold.quarterly_financials WHERE company_id = %s AND metric = %s"
                " AND period_end = %s", (company, metric, end))
    return cur.fetchone()


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_a_figure_naming_no_currency_reads_as_its_report_nearest_before(gold):
    """Integra's releases name no currency. Its FY2020 40-F (filed 2021-03-12) is in CAD, its
    FY2021 40-F (2022-03-30) and every report since in USD: the five total assets of 2020-06-30
    to 2021-09-30 (CAD; the two of 2020 before any report: the first after) are left out,
    2022-03-31's (63,368,304) reads as USD."""
    for end in ("2020-06-30", "2020-09-30", "2021-03-31", "2021-06-30", "2021-09-30"):
        assert row(gold, ITR, "total_assets", end) is None, end
    ta = row(gold, ITR, "total_assets", "2022-03-31")
    assert (ta["value"], ta["unit"], ta["accession_no"]) == (
        Decimal("63368304"), "USD", "0001062993-22-012109")
    # as of 2021-12-31 the company reported in CAD: its figures read in CAD
    assert gold.execute(
        "SELECT unit, value FROM gold.usable_facts(ARRAY[%s], '2021-12-31') WHERE taxonomy ="
        " 'release' AND metric = 'total_assets' AND period_end = '2021-09-30'",
        (ITR,)).fetchall() == [("CAD", Decimal("100821034"))]
    # Sigma Lithium: 40-Fs in CAD to FY2024, in USD since: 2024's total assets left out
    for end in ("2024-03-31", "2024-09-30"):
        assert row(gold, SGML, "total_assets", end) is None, end


def test_a_bare_dollar_reads_only_beside_a_report_in_no_other_dollar(gold):
    """OR Royalties' releases of 2022-2023 print '$', its 40-Fs then were in CAD (USD from
    FY2024's, filed 2025): its Q1 2023 revenue (59,587,000) and total assets of 2023-06-30
    (2,191,128,000) are left out. Pembina's Q3 2024 release prints '$' beside CAD reports: its
    nine months read in CAD, and Q4 2024 revenue is the 40-F's year less them."""
    assert row(gold, OR, "revenue", "2023-03-31") is None
    assert row(gold, OR, "total_assets", "2023-06-30") is None
    pba = row(gold, PBA, "revenue", "2024-12-31")
    assert (pba["value"], pba["unit"], pba["value_source"]) == (2_145 * M, "CAD", "derived")


def test_a_company_that_never_changed_currency_reads_as_before(gold):
    """Aduro's releases name no currency, its 40-Fs are CAD; the release of 2024-11-05 came before
    any of them (the first after: CAD). Pembina's print '$', its reports CAD. 194's
    gold.usable_facts gives the same rows for both."""
    ta = row(gold, ADUR, "total_assets", "2024-08-31")
    assert (ta["value"], ta["unit"]) == (Decimal("10454655"), "CAD")
    gold.execute(temp_copy("194_cash_restricted.sql", "gold.usable_facts", "usable_facts_194"))
    ids = [ADUR, PBA]
    assert gold.execute("SELECT count(*) FROM gold.usable_facts(%s, NULL) WHERE taxonomy ="
                        " 'release'", (ids,)).fetchone()[0] > 0
    assert gold.execute(
        "WITH n AS MATERIALIZED (SELECT * FROM gold.usable_facts(%(ids)s, NULL)),"
        " o AS MATERIALIZED (SELECT * FROM pg_temp.usable_facts_194(%(ids)s, NULL))"
        " SELECT count(*) FROM ((SELECT * FROM n EXCEPT ALL SELECT * FROM o) UNION ALL"
        " (SELECT * FROM o EXCEPT ALL SELECT * FROM n)) x", {"ids": ids}).fetchone()[0] == 0
