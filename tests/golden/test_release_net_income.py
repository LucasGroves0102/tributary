"""Migration 240 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-05), trimmed by trim_facts.py's rule (fixtures/release_net_income/), and their 6-K results
release figures as hermes read them (fixtures/release_net_income/releases.json: the releases of the
two years up to each fixture's end), through bronze -> silver -> gold with their real SICs, once
for the module.

- A release's net income on another basis than the company's net income years is left out where
  its XBRL shows material non-controlling interests: Methanex's owners' share of 2020 beside its
  ProfitLoss years (its equity's interests 20%), Grab's totals of 2023-2024 beside its owners'
  years (33.5% of 2024's net income), Magna's totals of 2022-2023 beside its NetIncomeLoss years
  (5.7% of 2023's). No quarter is a longer figure less one of them (Methanex's Q4 2020 read
  4,531,000, Grab's Q4 2024 64,000,000 and Q2 2024 from its half-year less Q1); the year stands
  (the TTM is the stated year); the check names each period and each such quarter.
- The evidence, gold.minority_shares, is one filing's total and owners' share: Methanex's equity
  (its 40-Fs give no owners' net income), Grab's 2024 net income.
- Kept: Pan American's owners' share beside its ProfitLoss years (its equity's interests 0.2%) and
  Teekay's owners' share beside its owners' years (interests 59% of 2022's net income): 225's
  best_facts rows exactly (Pan American's Q4 2016, the year less those nine months, 244 leaves
  out).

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

HERE = Path(__file__).parent / "fixtures" / "release_net_income"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
MX, GRAB, MG, PAAS, TK = "0000886977", "0001855612", "0000749098", "0000771992", "0000911971"
COMPANIES = [  # company_id, name, SIC (silver.companies on hermes)
    (MX, "METHANEX CORP", "2860"),
    (GRAB, "Grab Holdings Ltd", "7389"),
    (MG, "MAGNA INTERNATIONAL INC", "3714"),
    (PAAS, "PAN AMERICAN SILVER CORP", "1040"),
    (TK, "TEEKAY CORP LTD", "4412"),
]
# best_facts 225's release net income rows 240 leaves out: (company, start, end)
LEFT_OUT = {
    (MX, "2020-01-01", "2020-03-31"), (MX, "2020-04-01", "2020-06-30"),
    (MX, "2020-01-01", "2020-06-30"), (MX, "2020-07-01", "2020-09-30"),
    (MX, "2020-01-01", "2020-09-30"),
    (GRAB, "2023-01-01", "2023-03-31"), (GRAB, "2023-07-01", "2023-09-30"),
    (GRAB, "2023-01-01", "2023-09-30"), (GRAB, "2024-01-01", "2024-03-31"),
    (GRAB, "2024-07-01", "2024-09-30"), (GRAB, "2024-01-01", "2024-09-30"),
    (MG, "2022-01-01", "2022-03-31"), (MG, "2022-07-01", "2022-09-30"),
    (MG, "2022-01-01", "2022-09-30"), (MG, "2023-01-01", "2023-03-31"),
    (MG, "2023-04-01", "2023-06-30"), (MG, "2023-01-01", "2023-06-30"),
    (MG, "2023-07-01", "2023-09-30"), (MG, "2023-01-01", "2023-09-30"),
}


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


def findings(conn, company: str, end: str) -> list[tuple[str, dict]]:
    return conn.execute(
        "SELECT severity, detail FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = 'series_gap' AND metric = 'net_income' AND period_end = %s",
        (company, date.fromisoformat(end))).fetchall()


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_only_release_net_income_on_the_other_basis_leaves_best_facts(gold):
    """225's gold.best_facts beside 240's: the rows 240 leaves out are the release net income
    figures above and nothing else; Pan American's and Teekay's rows are 225's exactly. (240's
    body as its migration wrote it, a copy: later bodies judge these companies' figures too.)"""
    gold.execute(temp_copy("225_sign_twins.sql", "gold.best_facts", "best_facts_225"))
    gold.execute(temp_copy("240_release_net_income.sql", "gold.best_facts", "best_facts_240"))
    ids = [c[0] for c in COMPANIES]
    gone = gold.execute(
        "SELECT company_id, metric, taxonomy, period_start::text, period_end::text FROM ("
        " SELECT * FROM pg_temp.best_facts_225(%(ids)s) EXCEPT ALL"
        " SELECT * FROM pg_temp.best_facts_240(%(ids)s)) x", {"ids": ids}).fetchall()
    assert {(c, s, e) for c, _, _, s, e in gone} == LEFT_OUT
    assert {(m, t) for _, m, t, _, _ in gone} == {("net_income", "release")}
    assert len(gone) == len(LEFT_OUT)
    assert gold.execute(
        "SELECT count(*) FROM (SELECT * FROM pg_temp.best_facts_240(%(ids)s) EXCEPT ALL"
        " SELECT * FROM pg_temp.best_facts_225(%(ids)s)) x", {"ids": ids}).fetchone()[0] == 0


def test_the_evidence_is_one_filing_s_pair(gold):
    """gold.minority_shares: Methanex's 40-Fs give ProfitLoss alone, so its evidence is equity
    (2020's end: 1,441,457,000 in total, 1,149,100,000 the owners', both in its 40-F for 2021);
    Grab's 20-Fs give 2024's net income both ways (-158,000,000 and the owners' -105,000,000), and
    its year in gold is the owners' side of that pair."""
    assert gold.execute(
        "SELECT count(*) FROM gold.minority_shares(ARRAY[%s]) WHERE kind = 'net_income'",
        (MX,)).fetchone()[0] == 0
    assert gold.execute(
        "SELECT total, owners, round(share, 4) FROM gold.minority_shares(ARRAY[%s])"
        " WHERE kind = 'equity' AND period_end = '2020-12-31'", (MX,)).fetchall() == [
        (Decimal("1441457000"), Decimal("1149100000"), Decimal("0.2028"))]
    assert gold.execute(
        "SELECT period_start::text, total, owners, round(share, 4)"
        " FROM gold.minority_shares(ARRAY[%s]) WHERE kind = 'net_income'"
        " AND period_end = '2024-12-31'", (GRAB,)).fetchall() == [
        ("2024-01-01", Decimal("-158000000"), Decimal("-105000000"), Decimal("0.3354"))]


def test_an_owners_share_beside_total_years_is_left_out(gold):
    """Methanex's 40-Fs give ProfitLoss alone (2020: -125,327,000), its 2020 releases "Methanex
    Corporation shareholders" (Q3 -87,876,000; nine months -129,858,000); its equity at 2020's end
    is 20% non-controlling interests. Its 2020 net income quarters go, Q4 (4,531,000, the year
    less the owners' nine months) too; its revenue from the same releases stays; the TTM is the
    stated year. As of 2022's end, after the 40-F for 2021 restated the year, the same."""
    for end in ("2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31"):
        assert row(gold, MX, "net_income", end) is None, end
    rev = row(gold, MX, "revenue", "2020-09-30")
    assert (rev["value"], rev["accession_no"]) == (Decimal("581257000"), "0001628280-20-015001")
    ttm = row(gold, MX, "net_income", "2020-12-31", "ttm")
    assert (ttm["value"], ttm["accession_no"]) == (Decimal("-125327000"),
                                                   "0001628280-22-005943")
    metrics = {m for m, in gold.execute(
        "SELECT metric FROM gold.quarterly_rows(ARRAY[%s], '2022-12-31')"
        " WHERE period_end = '2020-09-30'", (MX,))}
    assert "revenue" in metrics and "net_income" not in metrics


def test_a_total_beside_owners_years_is_left_out(gold):
    """Grab's releases give "Profit/(Loss) for the period" in total, its 20-Fs the owners' share
    (2024: -105,000,000); its 2024 net income is 33.5% non-controlling interests. Its 2023-2024
    net income quarters go: Q1 and Q3 from releases, Q2 (its half-year less Q1's total), Q4
    (64,000,000, the owners' year less nine months in total). Magna's releases give "Net income"
    in total (Q3 2023 417,000,000; its release prints 394,000,000 attributable to Magna), its 40-F
    NetIncomeLoss: its 2022-2023 quarters go. Revenue stays (Grab's Q4 2024 764,000,000)."""
    for end in ("2023-03-31", "2023-06-30", "2023-09-30", "2023-12-31", "2024-03-31",
                "2024-06-30", "2024-09-30", "2024-12-31"):
        assert row(gold, GRAB, "net_income", end) is None, end
    for end in ("2022-03-31", "2022-09-30", "2022-12-31", "2023-03-31", "2023-06-30",
                "2023-09-30", "2023-12-31"):
        assert row(gold, MG, "net_income", end) is None, end
    assert row(gold, GRAB, "revenue", "2024-12-31")["value"] == Decimal("764000000")
    ttm = row(gold, GRAB, "net_income", "2024-12-31", "ttm")
    assert (ttm["value"], ttm["accession_no"]) == (Decimal("-105000000"),
                                                   "0001855612-26-000020")
    ttm = row(gold, MG, "net_income", "2023-12-31", "ttm")
    assert (ttm["value"], ttm["accession_no"]) == (Decimal("1213000000"),
                                                   "0001193125-25-066935")


def test_the_check_names_each_period_and_quarter_left_out(gold):
    left = {"reason": "release_net_income", "line": "owners", "tag": "ifrs-full:ProfitLoss",
            "annual_accession": "0001628280-22-005943", "evidence": "equity", "share": 0.2028}
    assert findings(gold, MX, "2020-09-30") == [("info", {
        **left, "missing_from": "2020-07-01", "missing_to": "2020-09-30",
        "accession_no": "0001628280-20-015001", "months": [3, 9]})]
    assert findings(gold, MX, "2020-12-31") == [("info", {
        **left, "missing_from": "2020-10-01", "missing_to": "2020-12-31",
        "accession_no": "0001628280-20-015001", "derived": True, "of_months": 12,
        "less_months": 9})]
    assert findings(gold, GRAB, "2024-06-30") == [("info", {
        "reason": "release_net_income", "missing_from": "2024-04-01", "missing_to": "2024-06-30",
        "accession_no": "0000950170-24-060727", "line": "total",
        "tag": "ifrs-full:ProfitLossAttributableToOwnersOfParent",
        "annual_accession": "0001855612-25-000052", "evidence": "net_income", "share": 0.3354,
        "derived": True, "of_months": 6, "less_months": 3})]
    assert findings(gold, MG, "2023-09-30") == [("info", {
        "reason": "release_net_income", "missing_from": "2023-07-01", "missing_to": "2023-09-30",
        "accession_no": "0001104659-23-113961", "months": [3, 9], "line": "total",
        "tag": "us-gaap:NetIncomeLoss", "annual_accession": "0001193125-25-066935",
        "evidence": "net_income", "share": 0.0568})]
    named = {(c, e) for c, e in gold.execute(
        "SELECT company_id, period_end::text FROM ops.quality_findings"
        " WHERE check_name = 'series_gap' AND detail->>'reason' = 'release_net_income'")}
    assert named == {(MX, e) for e in ("2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31")} \
        | {(GRAB, f"{y}-{md}") for y in (2023, 2024) for md in ("03-31", "06-30", "09-30",
                                                                "12-31")} \
        | {(MG, e) for e in ("2022-03-31", "2022-09-30", "2022-12-31", "2023-03-31",
                             "2023-06-30", "2023-09-30", "2023-12-31")}


def test_a_line_on_the_year_s_basis_or_without_material_interests_stays(gold):
    """Pan American's releases give "Equity holders of the Company" beside ProfitLoss years, its
    equity 0.2% non-controlling interests: Q3 2016 42,766,000 stays. Its Q4 (the year, 101,825,000,
    less nine months, 78,308,000: 23,517,000) 240 kept; since 244 it is left out, the Q4 release's
    year (the owners' 100.1M) being 2.2% of the nine months off the year gold subtracts from
    (test_release_year_change.py). Teekay's give the shareholders of Teekay Corporation's share
    beside NetIncomeLoss years: Q3 2022 33,133,000 and Q4 39,104,000 stay."""
    q3 = row(gold, PAAS, "net_income", "2016-09-30")
    assert (q3["value"], q3["accession_no"]) == (Decimal("42766000"), "0000771992-16-000008")
    assert row(gold, PAAS, "net_income", "2016-12-31") is None  # 244
    assert row(gold, TK, "net_income", "2022-09-30")["value"] == Decimal("33133000")
    q4 = row(gold, TK, "net_income", "2022-12-31")
    assert (q4["value"], q4["value_source"]) == (Decimal("39104000"), "derived")
    assert not gold.execute(
        "SELECT 1 FROM ops.quality_findings WHERE company_id = ANY(%s)"
        " AND detail->>'reason' = 'release_net_income'", ([PAAS, TK],)).fetchall()
