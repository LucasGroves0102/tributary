"""Migration 248 on real payloads: three companies' companyfacts as stored in bronze on hermes
(2026-12-06, whole: every silver fact of theirs on hermes is companyfacts') and their 6-K results
releases as hermes read them (fixtures/release_quarter/releases.json.gz: 190 reads, 893 figures,
each release's filers from the submissions), through bronze -> silver -> gold and
ops.check_financials with their real SICs, once for the module.

ops.check_financials names a derived quarter (a year less its nine months, or a year-to-date less
the quarters before it) that the company's own results release prints as another figure, where the
release witnesses it: its own year or year-to-date ties gold's quarters over the same months
('year'), or its months before the quarter do ('months_before').
- QIAGEN's Q4 2016: gold derives net income 10,758,000 and operating income 6,973,000 (its
  year less nine months), its release 0001015820-17-000005 prints 8.623M and 4.193M, and its
  own year (80.404M, 98.827M) ties gold's year: a warning each, factor 1.2476 and 1.6630.
- Costamare's Q2 2025 operating income: gold derives 130,013,000 across a spin-off, its release
  0001171843-25-004873 prints 114.607M and its six months tie gold's: a warning, factor 1.1344.
- Teekay Tankers' Q4 2017 revenue: gold derives 100,666,000, its release 0001628280-18-002059 prints
  105.229M; the release's nine months are gold's and its year changed after it within 244's 2%:
  info (gold serves the audited year by design), factor 0.9566.
- Every other derived quarter of theirs that a release prints agrees within 2%: no finding.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import json
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "release_quarter"
QGEN, TNK, CMRE = "0001015820", "0001419945", "0001503584"
COMPANIES = [  # company_id, name, SIC (silver.companies on hermes)
    (QGEN, "QIAGEN N.V.", "2836"),
    (TNK, "TEEKAY TANKERS LTD.", "4400"),
    (CMRE, "Costamare Inc.", "4412"),
]
IDS = [c[0] for c in COMPANIES]


def load_releases(conn) -> None:
    data = json.loads(gzip.decompress((HERE / "releases.json.gz").read_bytes()))
    for f in data["filers"]:
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date)"
                     " VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                     (f["accession_no"], f["cik"], f["form"], f["filing_date"]))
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
        load_releases(conn)
        refresh_gold(conn, IDS)  # runs ops.check_financials
        yield conn


def named(conn) -> set[tuple]:
    return {(c, m, str(e), s, d["witness"], d["accession_no"], round(d["factor"], 4))
            for c, m, e, s, d in conn.execute(
                "SELECT company_id, metric, period_end, severity, detail"
                " FROM ops.quality_findings WHERE check_name = 'release_quarter'"
                " AND company_id = ANY(%s)", (IDS,))}


def test_the_quarters_their_releases_print_otherwise(gold):
    assert gold.execute("SELECT ops.check_financials_version() >= 248").fetchone()[0]
    assert named(gold) == {
        (QGEN, "net_income", "2016-12-31", "warning", "year", "0001015820-17-000005", 1.2476),
        (QGEN, "operating_income", "2016-12-31", "warning", "year", "0001015820-17-000005",
         1.663),
        (CMRE, "operating_income", "2025-06-30", "warning", "year", "0001171843-25-004873",
         1.1344),
        (TNK, "revenue", "2017-12-31", "info", "months_before", "0001628280-18-002059", 0.9566),
    }


def test_the_named_quarters_are_derived_and_served(gold):
    """Nothing is left out or changed: the finding says which of the two to read."""
    rows = gold.execute(
        "SELECT company_id, metric, period_end::text, value_source, value"
        " FROM gold.quarterly_financials WHERE (company_id, metric, period_end) IN"
        " ((%s, 'net_income', '2016-12-31'), (%s, 'operating_income', '2016-12-31'),"
        "  (%s, 'operating_income', '2025-06-30'), (%s, 'revenue', '2017-12-31'))"
        " ORDER BY 1, 2", (QGEN, QGEN, CMRE, TNK)).fetchall()
    assert [(c, m, e, s) for c, m, e, s, _ in rows] == [
        (QGEN, "net_income", "2016-12-31", "derived"),
        (QGEN, "operating_income", "2016-12-31", "derived"),
        (TNK, "revenue", "2017-12-31", "derived"),
        (CMRE, "operating_income", "2025-06-30", "derived"),
    ]
    assert [v for *_, v in rows] == [10_758_000, 6_973_000, 100_666_000, 130_013_000]


def test_the_status_page_counts_it(gold):
    assert gold.execute(
        "SELECT severity, findings, companies, tier FROM ops.quality_tiers"
        " WHERE check_name = 'release_quarter' ORDER BY 1").fetchall() == [
        ("info", 1, 1, "info"), ("warning", 3, 2, "warning")]
