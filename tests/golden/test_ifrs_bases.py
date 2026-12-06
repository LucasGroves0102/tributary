"""Migration 246, on real payloads: KEPCO's, Coca-Cola FEMSA's and Aon's companyfacts as stored in
bronze on hermes (2026-12-05; fetched 2026-10-20, Aon's 2026-11-17), trimmed by trim_facts.py's rule
to the two years up to 2017-12-31, 2019-12-31 and 2020-12-31 (fixtures/ifrs_bases/), and Coca-Cola
FEMSA's 6-K results release figures as hermes read them (fixtures/ifrs_bases/releases.json: the
releases of those years), through bronze -> silver -> gold with their real SICs.

1. A us-gaap figure an IFRS filing gives beside its own ifrs-full figure for the metric and period,
   at another value, is a note's line: KEPCO's 20-Fs tag their cash generated from operations,
   before interest and taxes paid, NetCashProvidedByUsedInOperatingActivitiesContinuingOperations
   (2017: 15,250,677M won), beside net cash from operating activities in ifrs-full (11,249,894M).
   us-gaap tags rank first, so gold read the note's line. 246 ranks such a tag after the others.
2. A net income quarter derived across bases: Coca-Cola FEMSA's H1 2019 is tagged only as its
   consolidated net income (ProfitLoss 6,356M), its Q1 release gives the owners' 2,590M: Q2 read
   3,766M (the owners' 3,497M); its nine months the owners' 10,095M less that half: Q3 read 3,739M
   (the owners' 4,008M). Its 2019 net income: 12,630M in total, 12,101M the owners' (4.2% apart).
   XBRL alone does it too: Aon's 2020 is NetIncomeLoss 1,969M, its nine months picked as
   ProfitLoss 1,484M, so Q4 read 485M (the owners' 524M; 2020's total 2,018M, 2.4% apart). 246
   leaves those quarters out.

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

HERE = Path(__file__).parent / "fixtures" / "ifrs_bases"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
KEPCO, KOF, AON = "0000887225", "0000910631", "0000315293"
BEST_BEFORE = "245_sign_slips.sql"  # the migration whose gold.best_facts 246 replaces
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
                     " silver.release_reads")
        for company, name, sic in ((KEPCO, "KOREA ELECTRIC POWER CORP", "4911"),
                                   (KOF, "COCA COLA FEMSA SAB DE CV", "2086"),
                                   (AON, "Aon plc", "6411")):
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)", (company, name, company, sic))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        releases(conn)
        refresh_gold(conn, [KEPCO, KOF, AON])
        yield conn


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def year(conn, company: str, metric: str, end: str):
    return conn.execute(
        "SELECT value, source_tag FROM gold.derived_financials WHERE company_id = %s"
        " AND span = 'ttm' AND metric = %s AND period_end = %s", (company, metric, end)).fetchone()


def quarter(conn, company: str, metric: str, end: str):
    return conn.execute(
        "SELECT value, value_source FROM gold.quarterly_financials WHERE company_id = %s"
        " AND metric = %s AND period_end = %s AND period_start > %s::date - 100",
        (company, metric, end, end)).fetchone()


def test_kepcos_filing_gives_two_operating_cash_flows(gold):
    """The trap: one 20-F, two lines of the statement of cash flows, one in each taxonomy."""
    rows = gold.execute(
        "SELECT taxonomy, tag, value FROM silver.financial_facts WHERE cik = %s"
        " AND metric = 'operating_cash_flow' AND period_start = '2017-01-01'"
        " AND period_end = '2017-12-31' AND accession_no = '0001193125-19-127526'"
        " ORDER BY taxonomy", (KEPCO,)).fetchall()
    assert rows == [
        ("ifrs-full", "CashFlowsFromUsedInOperatingActivities", 11_249_894 * M),
        ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
         15_250_677 * M)]


def test_the_note_line_ranked_first_before(gold):
    """The best_facts 246 replaces, as a temporary copy: the us-gaap line."""
    gold.execute(temp_copy(BEST_BEFORE, "gold.best_facts", "best_facts_before"))
    assert gold.execute(
        "SELECT value FROM pg_temp.best_facts_before(%s) WHERE metric = 'operating_cash_flow'"
        " AND period_start = '2017-01-01' AND period_end = '2017-12-31'",
        ([KEPCO],)).fetchall() == [(15_250_677 * M,)]


def test_the_statement_line_is_read(gold):
    assert year(gold, KEPCO, "operating_cash_flow", "2017-12-31") == (
        11_249_894 * M, "ifrs-full:CashFlowsFromUsedInOperatingActivities")


def test_the_quarters_across_bases_read_before(gold):
    """244's gold.quarterly_candidates, as a temporary copy: Coca-Cola FEMSA's Q2 and Q3 2019 and
    Aon's Q4 2020 across bases."""
    gold.execute(temp_copy("244_release_year_change.sql", "gold.quarterly_candidates",
                           "quarterly_candidates_244"))
    old = {(c, e): v for c, e, v in gold.execute(
        "SELECT company_id, period_end::text, value FROM pg_temp.quarterly_candidates_244(%s)"
        " WHERE metric = 'net_income' AND value_source = 'derived'"
        " AND ((company_id = %s AND period_end IN ('2019-06-30', '2019-09-30'))"
        " OR (company_id = %s AND period_end = '2020-12-31'))", ([KOF, AON], KOF, AON))}
    assert old == {(KOF, "2019-06-30"): 3_766 * M, (KOF, "2019-09-30"): 3_739 * M,
                   (AON, "2020-12-31"): 485 * M}


def test_aons_sides(gold):
    """The trap: both bases are tagged for each 2020 period, and gold picks a year and nine months
    on different ones."""
    rows = dict(gold.execute(
        "SELECT tag, value FROM silver.financial_facts WHERE cik = %s AND metric = 'net_income'"
        " AND period_start = '2020-01-01' AND period_end = '2020-09-30'", (AON,)).fetchall())
    assert rows == {"ProfitLoss": 1_484 * M,
                    "NetIncomeLossAvailableToCommonStockholdersBasic": 1_445 * M}


def test_the_quarters_across_bases_are_left_out(gold):
    assert quarter(gold, KOF, "net_income", "2019-06-30") is None
    assert quarter(gold, KOF, "net_income", "2019-09-30") is None
    assert quarter(gold, AON, "net_income", "2020-12-31") is None


def test_kofs_quarters_on_one_basis_stay(gold):
    """Q1 is its release's owners' line; Q4 the owners' year less the owners' nine months
    (12,101M - 10,095M); revenue, whose bases don't differ, keeps every quarter."""
    assert quarter(gold, KOF, "net_income", "2019-03-31") == (2_590 * M, "reported")
    assert quarter(gold, KOF, "net_income", "2019-12-31") == (2_006 * M, "derived")
    assert quarter(gold, KOF, "revenue", "2019-06-30") == (48_423 * M, "derived")
    assert quarter(gold, KOF, "revenue", "2019-09-30") == (48_060 * M, "derived")


def test_the_years_stay(gold):
    assert year(gold, KOF, "net_income", "2019-12-31") == (
        12_101 * M, "ifrs-full:ProfitLossAttributableToOwnersOfParent")
    assert year(gold, AON, "net_income", "2020-12-31") == (1_969 * M, "us-gaap:NetIncomeLoss")
