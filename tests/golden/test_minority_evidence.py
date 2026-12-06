"""Migration 240's evidence and year basis on real payloads: GFL's, Grupo Simec's and KNOT
Offshore's companyfacts as stored in bronze on hermes (2026-12-05), trimmed by trim_facts.py's rule
(fixtures/minority_evidence/), and their 6-K results release figures as hermes read them
(fixtures/minority_evidence/releases.json: the releases of the two years up to each fixture's
end), through bronze -> silver -> gold with their real SICs, once for the module. Each company
holds a trap that a looser rule falls into. 240 leaves out none of their release net income.

- Figures from two filings never make a pair (GFL's 2020). Its 20-F gives -994,900,000 both in
  total and for the owners. Its 40-F of 2022 gives the owners' -1,102,400,000 alone, which is
  gold's year. Paired across the two filings, its interests would be 9.8%, and its 2020 releases'
  "Net loss" (a total beside the owners' years) would go.
- A pair of one size and opposite signs is a sign slip, not evidence (Grupo Simec's 2020). Its
  20-Fs of 2022 and 2023 give ProfitLoss 2,798,083,000 beside the owners' -2,798,083,000. The
  first 20-F's pair (the owners' 2,798,188,000) is read instead: 0.004% apart. Read as a pair,
  the slip would be 200% apart, and its Q1 2020 "Net Income" (1,914,000,000) would go.
- The year's basis is the side of the pair its value is on (KNOT Offshore's 2017). Gold's year
  is NetIncomeLoss 68,064,000 from its later 20-Fs. Its first 20-F gives that figure as the total,
  beside the owners' 62,811,000 (7.7% apart). Read by its tag, the year would be the owners'
  share, and its Q3 2017 release's "Net income" (21,079,000, a total) would go.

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

HERE = Path(__file__).parent / "fixtures" / "minority_evidence"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
GFL, SIM, KNOP = "0001780232", "0000887153", "0001564180"
COMPANIES = [  # company_id, name, SIC (silver.companies on hermes)
    (GFL, "GFL Environmental Inc.", "4953"),
    (SIM, "GRUPO SIMEC, S.A.B. de C.V.", "3312"),
    (KNOP, "KNOT Offshore Partners LP", "4400"),
]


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


def quarter(conn, company: str, end: str) -> tuple:
    return conn.execute(
        "SELECT value, value_source, accession_no FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = 'net_income' AND period_end = %s",
        (company, end)).fetchone()


def facts(conn, company: str, tag: str, start: str, end: str) -> list[tuple]:
    return conn.execute(
        "SELECT DISTINCT accession_no, value FROM silver.financial_facts WHERE cik = %s"
        " AND tag = %s AND period_start = %s AND period_end = %s ORDER BY 1",
        (company, tag, start, end)).fetchall()


def evidence(conn, company: str, end: str) -> list[tuple]:
    return conn.execute(
        "SELECT period_start::text, total, owners, round(share, 4)"
        " FROM gold.minority_shares(ARRAY[%s]) WHERE kind = 'net_income' AND period_end = %s",
        (company, end)).fetchall()


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_figures_from_two_filings_never_pair(gold):
    """GFL's 2020: the 20-F gives the total and the owners' share, equal; the 40-F of 2022 gives
    only the restated owners' share. The evidence is the 20-F's pair alone, so the releases'
    quarters stay, with Q4 the 20-F's year less their nine months."""
    assert facts(gold, GFL, "ProfitLoss", "2020-01-01", "2020-12-31") == [
        ("0001104659-21-028535", Decimal("-994900000"))]
    assert facts(gold, GFL, "ProfitLossAttributableToOwnersOfParent", "2020-01-01",
                 "2020-12-31") == [("0001104659-21-028535", Decimal("-994900000")),
                                   ("0001104659-22-019470", Decimal("-1102400000"))]
    assert evidence(gold, GFL, "2020-12-31") == [
        ("2020-01-01", Decimal("-994900000"), Decimal("-994900000"), Decimal("0"))]
    assert quarter(gold, GFL, "2020-03-31") == (Decimal("-277900000"), "reported",
                                                "0001047469-20-002996")
    assert quarter(gold, GFL, "2020-06-30") == (Decimal("-115500000"), "reported",
                                                "0001104659-20-091103")
    assert quarter(gold, GFL, "2020-09-30") == (Decimal("-114700000"), "reported",
                                                "0001104659-20-121570")
    assert quarter(gold, GFL, "2020-12-31")[:2] == (Decimal("-486700000"), "derived")


def test_a_sign_slip_is_not_evidence(gold):
    """Grupo Simec's 2020: the owners' share in the 20-Fs of 2022 and 2023 is the total with its
    sign flipped. The 20-F of 2021's pair is read instead (0.004% apart), so the Q1 2020
    release's "Net Income" stays."""
    assert facts(gold, SIM, "ProfitLossAttributableToOwnersOfParent", "2020-01-01",
                 "2020-12-31") == [("0000891092-21-004699", Decimal("2798188000")),
                                   ("0001213900-22-027975", Decimal("-2798083000")),
                                   ("0001213900-23-034743", Decimal("-2798083000"))]
    assert evidence(gold, SIM, "2020-12-31") == [
        ("2020-01-01", Decimal("2798083000"), Decimal("2798188000"), Decimal("0"))]
    assert quarter(gold, SIM, "2020-03-31") == (Decimal("1914000000"), "reported",
                                                "0000891092-20-005967")


def test_the_year_s_basis_is_read_from_its_value(gold):
    """KNOT Offshore's 2017: gold's year is tagged NetIncomeLoss, but its value is the total in its
    first 20-F's pair, so the year's basis is the total. Its releases' "Net income" (a total) is on
    that basis and stays, although the pair is 7.7% apart."""
    assert gold.execute(
        "SELECT tag, value FROM gold.best_facts(ARRAY[%s]) WHERE metric = 'net_income'"
        " AND period_start = '2017-01-01' AND period_end = '2017-12-31'", (KNOP,)).fetchall() == [
        ("NetIncomeLoss", Decimal("68064000"))]
    assert evidence(gold, KNOP, "2017-12-31") == [
        ("2017-01-01", Decimal("68064000"), Decimal("62811000"), Decimal("0.0772"))]
    assert quarter(gold, KNOP, "2017-09-30") == (Decimal("21079000"), "reported",
                                                 "0001193125-17-364449")


def test_nothing_is_left_out_or_named(gold):
    """245's gold.best_facts beside 240's (both as their migrations wrote them, copies, so later
    bodies don't move this): the same rows at the three companies but two years of Grupo Simec's
    owners' share, which 245 reads from the 20-F whose EPS agrees (test_sign_slips.py:
    -1,635,909,000 and 2,798,188,000 from its 20-F of 2021, where 240 read 1,639,858,000 and
    -2,798,083,000 from its 20-Fs of 2022 and 2023), and KNOT's change in cash for 2015, the same
    -7,173,000 from its 20-F of 2018 without its 20-Fs of 2016 and 2017's 7,173,000 (against their
    own cash flows: 89,160,000 - 46,488,000 - 49,575,000) as its first version. The check names no
    release net income."""
    gold.execute(temp_copy("240_release_net_income.sql", "gold.best_facts", "best_facts_240"))
    gold.execute(temp_copy("245_sign_slips.sql", "gold.best_facts", "best_facts_245"))
    ids = [c[0] for c in COMPANIES]
    rows = gold.execute(
        "WITH n AS MATERIALIZED (SELECT * FROM pg_temp.best_facts_245(%(ids)s)),"
        " o AS MATERIALIZED (SELECT * FROM pg_temp.best_facts_240(%(ids)s))"
        " SELECT 'new', company_id, metric, period_end::text, value, accession_no"
        " FROM (SELECT * FROM n EXCEPT ALL SELECT * FROM o) x"
        " UNION ALL SELECT 'old', company_id, metric, period_end::text, value, accession_no"
        " FROM (SELECT * FROM o EXCEPT ALL SELECT * FROM n) x", {"ids": ids}).fetchall()
    assert sorted(rows) == sorted([
        ("new", SIM, "net_income", "2019-12-31", Decimal("-1635909000"), "0000891092-21-004699"),
        ("new", SIM, "net_income", "2020-12-31", Decimal("2798188000"), "0000891092-21-004699"),
        ("old", SIM, "net_income", "2019-12-31", Decimal("1639858000"), "0001213900-22-027975"),
        ("old", SIM, "net_income", "2020-12-31", Decimal("-2798083000"), "0001213900-23-034743"),
        ("new", KNOP, "change_in_cash", "2015-12-31", Decimal("-7173000"),
         "0001193125-18-131307"),
        ("old", KNOP, "change_in_cash", "2015-12-31", Decimal("-7173000"),
         "0001193125-18-131307")])
    assert gold.execute(
        "SELECT count(*) FROM gold.best_facts(%s) WHERE metric = 'net_income'"
        " AND taxonomy = 'release'", (ids,)).fetchone()[0] > 0
    assert not gold.execute(
        "SELECT 1 FROM ops.quality_findings WHERE company_id = ANY(%s)"
        " AND detail->>'reason' = 'release_net_income'", (ids,)).fetchall()
