"""Migration 253 on real payloads: six companies' companyfacts as stored in bronze on hermes
(2026-12-06, whole; Rio Tinto Ltd has none: its 20-Fs' XBRL is filed under Rio Tinto plc's CIK),
their 6-K results releases as hermes read them (fixtures/release_owners/releases.json.gz: every
release filed or stored under their CIKs, 319 reads and 232 figures), and each release's filers and
each company's annual reports as the SEC's submissions list them (bronze.submission_filings rows),
through bronze -> silver -> gold with their real SICs, once for the module.

- A release one company files alone is its own, as before: Credit Suisse AG's 5, UBS AG's 19.
- A parent and its subsidiary report different years, so neither reads what they file together:
  Credit Suisse Group's releases, filed with Credit Suisse AG and stored under its CIK (59), and
  UBS Group's, filed with UBS AG (158 stored under UBS AG's CIK, 2 under Credit Suisse AG's).
  Credit Suisse AG's Q3 2018 net income was the Group's 424,000,000 and its Q4 2018 the AG's year
  less the Group's nine months (-36,000,000): both go, and 2019's.
- One reporting group keeps them: Rio Tinto plc and Ltd file one 20-F (Ltd has no year of its own)
  and every release together; Granite REIT and Granite REIT Inc. (stapled units, Inc. not a company
  of ours) file theirs together, and their 2015 year agrees with the REIT's.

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

HERE = Path(__file__).parent / "fixtures" / "release_owners"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
RIO, RIOL, CS, UBS, GRT, UBSG = ("0000863064", "0000887028", "0001053092", "0001114446",
                                 "0001564538", "0001610520")
COMPANIES = [  # company_id, name, SIC (silver.companies on hermes), payload stored
    (RIO, "RIO TINTO PLC", "1000", True),
    (RIOL, "RIO TINTO LTD", "1000", False),
    (CS, "CREDIT SUISSE AG", "6211", True),
    (UBS, "UBS AG", "6021", True),
    (GRT, "GRANITE REAL ESTATE INVESTMENT TRUST", "6798", True),
    (UBSG, "UBS Group AG", "6021", True),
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
        for company, name, sic, stored in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)", (company, name, company, sic))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            if stored:
                store_payload(conn, company,
                              gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
                refresh_silver(conn, [company])
        load_releases(conn)
        refresh_gold(conn, IDS)
        yield conn


def owned(conn, company: str) -> set[str]:
    return {a for a, in conn.execute(
        "SELECT accession_no FROM gold.release_owners(ARRAY[%s])"
        " WHERE company_id = %s", (company, company))}


def cofiled(conn, company: str) -> set[str]:
    """The releases filed or stored under the company's CIK with another registrant."""
    return {a for a, in conn.execute(
        "SELECT r.accession_no FROM silver.release_reads r"
        " WHERE (r.cik = %(c)s OR EXISTS (SELECT 1 FROM bronze.submission_filings h"
        "        WHERE h.accession_no = r.accession_no AND h.cik = %(c)s))"
        "   AND EXISTS (SELECT 1 FROM bronze.submission_filings h"
        "               WHERE h.accession_no = r.accession_no AND h.cik <> %(c)s)",
        {"c": company})}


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


def test_whose_release_each_is(gold):
    """Each company's releases: its own, and a co-filed one only in one reporting group."""
    counts = {c: len(owned(gold, c)) for c in IDS}
    assert counts == {RIO: 49, RIOL: 0, CS: 5, UBS: 19, GRT: 29, UBSG: 0}
    for c in (CS, UBS, UBSG, RIOL):
        assert not owned(gold, c) & cofiled(gold, c), c
    assert len(cofiled(gold, CS)) == 59 and len(cofiled(gold, UBS)) == 158
    assert len(cofiled(gold, UBSG)) == 160
    assert owned(gold, RIO) == cofiled(gold, RIO)  # every Rio Tinto plc release is filed with Ltd
    assert len(owned(gold, GRT) & cofiled(gold, GRT)) == 14
    figures = dict(gold.execute(
        "SELECT o.company_id, count(*) FROM gold.release_owners(%s) o"
        " JOIN silver.release_figures f ON f.accession_no = o.accession_no GROUP BY 1", (IDS,)))
    assert figures == {RIO: 8, CS: 3, UBS: 35, GRT: 55}


def test_usable_facts_lose_only_a_co_filed_release_s_figures(gold):
    """238's gold.usable_facts (the body before 253) beside 253's: the rows 253 leaves out are
    release figures of Credit Suisse AG and UBS AG from releases filed with another registrant,
    and nothing else; nothing is added."""
    gold.execute(temp_copy("238_release_currency.sql", "gold.usable_facts", "usable_facts_238"))
    gone = gold.execute(
        "SELECT company_id, taxonomy, accession_no FROM ("
        " SELECT * FROM pg_temp.usable_facts_238(%(ids)s) EXCEPT ALL"
        " SELECT * FROM gold.usable_facts(%(ids)s)) x", {"ids": IDS}).fetchall()
    assert {c for c, _, _ in gone} == {CS, UBS}
    assert {t for _, t, _ in gone} == {"release"}
    for c, _, a in gone:
        assert a in cofiled(gold, c), (c, a)
    assert gold.execute(
        "SELECT count(*) FROM (SELECT * FROM gold.usable_facts(%(ids)s) EXCEPT ALL"
        " SELECT * FROM pg_temp.usable_facts_238(%(ids)s)) x", {"ids": IDS}).fetchone()[0] == 0


def test_credit_suisse_ag_serves_none_of_the_group_s_quarters(gold):
    """Credit Suisse AG's 20-Fs give years only; its quarters were Credit Suisse Group's releases
    (Q3 2018 net income 424,000,000, 0001370368-18-000049) and its years less the Group's nine
    months (Q4 2018 -36,000,000). None is served now; the years stand."""
    for metric in ("net_income", "revenue"):
        for end in ("2018-09-30", "2018-12-31", "2019-09-30", "2019-12-31"):
            assert row(gold, CS, metric, end) is None, (metric, end)
    years = gold.execute(
        "SELECT count(*) FROM gold.derived_financials WHERE company_id = %s"
        " AND metric = 'net_income' AND span = 'ttm' AND period_end = '2018-12-31'",
        (CS,)).fetchone()[0]
    assert years == 1


def test_ubs_ag_keeps_its_own_releases_only(gold):
    """UBS AG's own releases (filed by it alone) still give its Q3 total assets; the one under
    UBS Group's submission (Q3 2018, 950,192,000,000) is a gap: whose report it is the filing
    doesn't say."""
    for end, value, accession in (("2022-09-30", "1111926000000", "0001114446-22-004817"),
                                  ("2019-09-30", "972048000000", "0001114446-19-004317")):
        r = row(gold, UBS, "total_assets", end)
        assert r is not None and (r["value"], r["accession_no"]) == (Decimal(value), accession)
    assert row(gold, UBS, "total_assets", "2018-09-30") is None


def test_one_reporting_group_keeps_its_releases(gold):
    """Rio Tinto plc's H1 2026 total assets from its release filed with Rio Tinto Ltd, and Granite
    REIT's Q3 2018 revenue from its release filed with Granite REIT Inc., stay as served."""
    r = row(gold, RIO, "total_assets", "2026-06-30")
    assert r is not None
    assert (r["value"], r["accession_no"]) == (Decimal("133500000000"), "0001628280-26-050377")
    r = row(gold, GRT, "revenue", "2018-09-30")
    assert r is not None
    assert (r["value"], r["accession_no"]) == (Decimal("63819000"), "0001047469-18-007092")
