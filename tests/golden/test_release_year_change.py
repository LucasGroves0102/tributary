"""Migration 244: a fiscal Q4 isn't the annual report's year less a release's nine months where the
release's own table ties those nine months to a year the annual report changed after it, on real
payloads: SQM's and Ferroglobe's companyfacts as stored in bronze on hermes (2026-12-05, fetched
2026-10-20), trimmed by trim_facts.py's rule to the two years up to 2023-12-31 and 2017-12-31
(fixtures/release_year_change/), and their 6-K results release figures as hermes read them
(fixtures/release_year_change/releases.json: the releases of those years), through bronze ->
silver -> gold with their real SICs.

SQM's Q4 2023 release prints 2023 net income 2,012.7M and the quarter 203.2M (nine months
1,809.5M, its Q3 release's own figure); its 2023 20-F, filed after a Chilean court ruling,
gives the year as 923.2M (a tax charge of 1,089.5M). 243's rules made Q4 the 20-F's year less the
release's nine months: -886.3M. Ferroglobe's Q4 2017 release prints operating income 66.4M for the
year and 25.0M for the quarter (nine months 41.3M); its 20-F gives the year 39.7M: Q4 read -1.6M.
244 leaves both quarters out and the check names them; their revenue, which the releases and the
20-Fs give alike, stays.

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

HERE = Path(__file__).parent / "fixtures" / "release_year_change"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
SQM, GSM = "0000909037", "0001639877"
SQM_Q4_RELEASE, GSM_Q4_RELEASE = "0000909037-24-000010", "0001639877-18-000006"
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
        for company, name, sic in ((SQM, "CHEMICAL & MINING CO OF CHILE INC", "1400"),
                                   (GSM, "Ferroglobe PLC", "1000")):
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)", (company, name, company, sic))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        releases(conn)
        refresh_gold(conn, [SQM, GSM])
        conn.execute("SELECT ops.check_financials(%s)", ([SQM, GSM],))
        yield conn


def q4(conn, company: str, metric: str, end: str) -> tuple | None:
    return conn.execute(
        "SELECT value, value_source FROM gold.quarterly_financials WHERE company_id = %s"
        " AND metric = %s AND period_end = %s AND period_start > %s::date - 100",
        (company, metric, end, end)).fetchone()


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_the_release_and_the_20f_give_two_years(gold):
    """The trap: the 20-F's 2023 net income (owners') and the release's, which its nine months
    and quarter add up to."""
    assert gold.execute(
        "SELECT DISTINCT value FROM silver.financial_facts WHERE cik = %s"
        " AND tag = 'ProfitLossAttributableToOwnersOfParent' AND period_start = '2023-01-01'"
        " AND period_end = '2023-12-31'", (SQM,)).fetchall() == [(Decimal(923_191_000),)]
    year, quarter = (gold.execute(
        "SELECT value FROM silver.release_figures WHERE accession_no = %s AND metric ="
        " 'net_income' AND months = %s", (SQM_Q4_RELEASE, months)).fetchone()[0]
        for months in (12, 3))
    assert (year, quarter) == (Decimal("2012700000.0"), Decimal("203200000.0"))


def test_243s_body_read_the_changed_year_less_the_nine_months(gold):
    """243's gold.quarterly_candidates, as a temporary copy beside 244's: SQM's Q4 2023 net
    income -886.3M, Ferroglobe's Q4 2017 operating income -1.6M."""
    gold.execute(temp_copy("243_measuring_units.sql", "gold.quarterly_candidates",
                           "quarterly_candidates_243"))
    old = {(c, m): v for c, m, v in gold.execute(
        "SELECT company_id, metric, value FROM pg_temp.quarterly_candidates_243(%s)"
        " WHERE value_source = 'derived' AND ((company_id = %s AND metric = 'net_income'"
        " AND period_end = '2023-12-31') OR (company_id = %s AND metric = 'operating_income'"
        " AND period_end = '2017-12-31'))", ([SQM, GSM], SQM, GSM))}
    assert old == {(SQM, "net_income"): Decimal(-886_309_000),
                   (GSM, "operating_income"): Decimal(-1_627_000)}


def test_the_quarters_are_left_out(gold):
    assert q4(gold, SQM, "net_income", "2023-12-31") is None
    assert q4(gold, GSM, "operating_income", "2017-12-31") is None
    assert gold.execute(
        "SELECT count(*) FROM gold.quarterly_candidates(%s) WHERE company_id = %s"
        " AND metric = 'net_income' AND period_end = '2023-12-31'"
        " AND period_start = '2023-10-01'", ([SQM], SQM)).fetchone() == (0,)


def test_revenue_whose_years_agree_stays(gold):
    """The same release tables give revenue's year as the 20-Fs do (SQM 7,467.5M, 7,467.49M in
    the 20-F; Ferroglobe 1,741.7M): those Q4s stay the year less the nine months."""
    assert q4(gold, SQM, "revenue", "2023-12-31") == (Decimal(7_467_490_000 - 6_155_900_000),
                                                      "derived")
    revenue = q4(gold, GSM, "revenue", "2017-12-31")
    assert revenue is not None and revenue[1] == "derived"


def test_the_year_and_its_ttm_stay_the_20fs(gold):
    assert gold.execute(
        "SELECT value FROM gold.derived_financials WHERE company_id = %s AND span = 'ttm'"
        " AND metric = 'net_income' AND period_end = '2023-12-31'", (SQM,)).fetchone() \
        == (Decimal(923_191_000),)


def test_the_check_names_each_quarter_with_its_year_change(gold):
    """series_gap, info, reason release_basis, the release that printed the year, the change
    over the nine months ((923.2 - 2,012.7) / 1,809.5), no ratio (239's test fired nothing)
    and no basis_metric (the change proves its own metric only); 196's contiguity rule names
    the hole no second time."""
    found = gold.execute(
        "SELECT company_id, metric, severity, detail FROM ops.quality_findings"
        " WHERE check_name = 'series_gap' AND ((company_id = %s AND metric = 'net_income'"
        " AND period_end BETWEEN '2023-12-24' AND '2024-03-31') OR (company_id = %s"
        " AND metric = 'operating_income' AND period_end BETWEEN '2017-12-24' AND"
        " '2018-03-31'))", (SQM, GSM)).fetchall()
    by = {(c, m): (s, d) for c, m, s, d in found}
    assert len(found) == len(by) == 2
    severity, detail = by[(SQM, "net_income")]
    assert severity == "info"
    assert detail["reason"] == "release_basis"
    assert (detail["missing_from"], detail["missing_to"]) == ("2023-10-01", "2023-12-31")
    assert detail["accession_no"] == SQM_Q4_RELEASE
    assert detail["year_change"] == pytest.approx(-0.6021, abs=1e-4)
    assert "ratio" not in detail and "basis_metric" not in detail
    assert detail["annual_accession"].startswith("0000909037-")
    severity, detail = by[(GSM, "operating_income")]
    assert detail["accession_no"] == GSM_Q4_RELEASE
    assert detail["year_change"] == pytest.approx(-0.6453, abs=1e-4)
    assert detail["annual_accession"] == "0001558370-18-003516"  # the year as first filed (221)


def test_the_rule_on_its_own(gold):
    """gold.release_year_change: the year less the quarter must give the nine months (within
    2%), and the year must not be gold's (within 0.5%: 239's test); a table naming no scale is
    tried at each."""
    f = ("SELECT gold.release_year_change(%s::numeric, %s::numeric, %s::numeric, %s::bigint,"
         " %s, %s::numeric, %s::bigint, %s)")
    one = gold.execute(f, (923.191, 1809.5, 2012.7, 1, True, 203.2, 1, True)).fetchone()[0]
    assert float(one) == pytest.approx((923.191 - 2012.7) / 1809.5)
    assert gold.execute(f, (2012.0, 1809.5, 2012.7, 1, True, 203.2, 1, True)).fetchone() \
        == (None,)  # the same year: 239's
    assert gold.execute(f, (923.191, 1700.0, 2012.7, 1, True, 203.2, 1, True)).fetchone() \
        == (None,)  # the nine months aren't the release's
    unnamed = gold.execute(f, (923_191_000, 1_809_500_000, 2012.7, 1, False, 203.2, 1, False)
                           ).fetchone()[0]
    assert float(unnamed) == pytest.approx((923.191 - 2012.7) / 1809.5)
