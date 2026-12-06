"""Migration 247: a year a later filing re-presents under another of the metric's tags keeps the
figures the earlier filings gave as its first versions, on real payloads: companyfacts as stored in
bronze on hermes, trimmed by trim_facts.py's rule to the two fiscal years up to a year end
(fixtures/versions_across_tags/), and ASML's 6-K results release figures as hermes read them
(releases.json: the releases filed 2016-01-01 to 2018-01-31), through bronze -> silver -> gold with
each company's real SIC.

ASML (fetched 2026-10-20, to 2017-12-31): its 20-Fs for 2016 and 2017 tag revenue SalesRevenueNet:
6,794,752,000 for 2016 and 9,052,800,000 for 2017. Its 20-F for 2018 (filed 2019-02-06)
re-presents both years under RevenueFromContractWithCustomerExcludingAssessedTax (ASC 606):
6,875,100,000 and 8,962,700,000, and gold reads that tag first. Its releases print the quarters;
gold derives each fiscal Q4 as the year less the three release quarters, the year as filed beside
them (241). A year's versions were its tag's own, and the new tag had one, so Q4 2016 read
6,875.1M - 4,888M = 1,987.1M and Q4 2017 8,962.7M - 6,492M = 2,470.7M, where the Q4 releases print
1,907.4M and 2,560.4M. 247 reads the SalesRevenueNet figures as the years' first versions: Q4
1,906.752M and 2,560.8M, cited to the 20-Fs that gave them. The years and their TTMs stay the 2018
20-F's; the TTMs of the three quarters after each Q4 move with it, and the check names the
quarters' sums against the re-presented years as restated years (info). As of a day before the
2018 20-F, gold has no other tag's version.

Murphy Oil (fetched 2026-11-05, to 2017-12-31) is a re-tag that must not mix two reporting cycles:
its 2017 10-Qs give the nine months of operating cash flow under continuing operations' tag
(819.6M), its 2018 10-Qs under the total's (818.8M); its 2018 10-K gives the year under continuing
operations' (1,129.7M), its 2019 10-K under the total's (1,128.1M), and its 2020 10-K restates the
year for its Malaysian sale (613.4M). The nine months now have a first version, so Q4 2017 is
172's: the year first filed on or after the day the nine months were last given (the 2019 10-K's
1,128.1M, not the latest 613.4M or the 2018 10-K's) less the nine months: 309.3M, as before 247.

Sphere Entertainment (fetched 2026-11-06, to 2020-06-30) is the restated year that must not reach
an earlier cycle's quarter: its May 2020 10-Q gives FY2020's nine months of revenue 767.0M (tagged
including assessed tax), its August 2020 10-K the year 762.9M (Revenues), its May 2021 10-Q the
nine months re-presented, 753.9M, its August 2021 10-K the year again, and its August 2022 10-K
recasts the year for a merger: 1,436.0M. Q4 stays 762.9M - 753.9M = 9.0M (the latest year less
them: 682.1M), cited to the August 2021 10-K.

Atlassian (fetched 2026-11-07, to 2022-06-30) moved from IFRS 20-Fs to U.S. GAAP 10-Ks: FY2022's
net income was -614.1M in its 20-F (ifrs-full ProfitLossAttributableToOwnersOfParent) and
-519.5M in its FY2023 10-K, whose 10-Qs give the nine months -428.9M. The IFRS figure is the
year's first version, but no IFRS nine months exist: Q4 stays the U.S. GAAP year less the U.S.
GAAP nine months, -90.6M (the IFRS year less them: -185.3M). Its R&D and gross profit have the
same tag name in both taxonomies (ResearchAndDevelopmentExpense, GrossProfit): the 20-F's IFRS
years (1,397.6M and 2,337.2M) were the us-gaap tags' own, so Q4 read the IFRS year less the U.S.
GAAP nine months (472.7M and 616.6M, cited to the 20-F). 247 reads another taxonomy's figure as
another tag's: 1,291.9M - 924.9M = 367.0M and 2,350.0M - 1,720.5M = 629.4M.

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

HERE = Path(__file__).parent / "fixtures" / "versions_across_tags"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
# The migrations whose gold.best_facts and gold.quarterly_candidates 247 replaces
BEST_BEFORE = "246_ifrs_bases.sql"
CANDIDATES_BEFORE = "246_ifrs_bases.sql"
ASML = "0000937966"
FIRST_20F_2016, FIRST_20F_2017 = "0000937966-17-000007", "0000937966-18-000007"
RESTATED_20F, LATER_20F = "0000937966-19-000007", "0000937966-20-000011"
SALES, CONTRACT = "SalesRevenueNet", "RevenueFromContractWithCustomerExcludingAssessedTax"
MURPHY, MURPHY_10K_2017, MURPHY_10K_2018 = ("0000717423", "0000717423-18-000011",
                                             "0000717423-19-000020")
SPHERE = "0001795250"
SPHERE_10K_2020, SPHERE_10K_2021 = "0001795250-20-000011", "0001795250-21-000015"
ATLASSIAN, ATLASSIAN_20F_2022 = "0001650372", "0001650372-22-000060"
COMPANIES = ((ASML, "ASML HOLDING NV", "3559"), (MURPHY, "MURPHY OIL CORP", "1311"),
             (SPHERE, "SPHERE ENTERTAINMENT CO.", "7900"), (ATLASSIAN, "ATLASSIAN CORP", "7372"))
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
        for company, name, sic in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)", (company, name, company, sic))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        releases(conn)
        ids = [c for c, _, _ in COMPANIES]
        refresh_gold(conn, ids)
        conn.execute("SELECT ops.check_financials(%s)", (ids,))
        yield conn


def q4(conn, end: str, company: str = ASML, metric: str = "revenue") -> tuple | None:
    return conn.execute(
        "SELECT value, value_source, source_tag, accession_no FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = %s AND period_end = %s"
        " AND period_start > %s::date - 100", (company, metric, end, end)).fetchone()


def fact(conn, company: str, metric: str, start: str, end: str, as_of: str | None = None):
    """gold.best_facts' value, tag, original_value and year_versions for one period."""
    return conn.execute(
        "SELECT value, tag, original_value, year_versions FROM gold.best_facts(%s, %s::date)"
        " WHERE metric = %s AND period_start = %s AND period_end = %s",
        ([company], as_of, metric, start, end)).fetchone()


def before_q4(conn, company: str, metric: str, end: str) -> tuple:
    return conn.execute(
        "SELECT value, source_tag, accession_no FROM pg_temp.quarterly_candidates_before(%s)"
        " WHERE value_source = 'derived' AND metric = %s AND period_end = %s"
        " AND period_start > %s::date - 100", ([company], metric, end, end)).fetchone()


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_two_tags_give_each_year(gold):
    """The trap: the first 20-Fs' SalesRevenueNet and the 2018 20-F's re-presentation under
    RevenueFromContractWithCustomerExcludingAssessedTax (2016 also in the 2017 20-F, rounded)."""
    rows = gold.execute(
        "SELECT DISTINCT period_end::text, tag, accession_no, value FROM silver.financial_facts"
        " WHERE cik = %s AND tag IN (%s, %s) AND period_start IN ('2016-01-01', '2017-01-01')"
        " AND period_end IN ('2016-12-31', '2017-12-31') ORDER BY 1, 3, 2",
        (ASML, SALES, CONTRACT)).fetchall()
    assert rows == [
        ("2016-12-31", SALES, FIRST_20F_2016, Decimal(6_794_752_000)),
        ("2016-12-31", SALES, FIRST_20F_2017, Decimal(6_794_800_000)),
        ("2016-12-31", CONTRACT, RESTATED_20F, Decimal(6_875_100_000)),
        ("2017-12-31", SALES, FIRST_20F_2017, Decimal(9_052_800_000)),
        ("2017-12-31", CONTRACT, RESTATED_20F, Decimal(8_962_700_000)),
        ("2017-12-31", CONTRACT, LATER_20F, Decimal(8_962_700_000))]


@pytest.fixture(scope="module")
def before(gold):
    """BEST_BEFORE's gold.best_facts under CANDIDATES_BEFORE's gold.quarterly_candidates, as
    temporary copies (pg_temp.quarterly_candidates_before)."""
    gold.execute(temp_copy(BEST_BEFORE, "gold.best_facts", "best_facts_before"))
    candidates = temp_copy(CANDIDATES_BEFORE, "gold.quarterly_candidates",
                           "quarterly_candidates_before")
    call = "gold.best_facts(p_company_ids, p_as_of)"
    assert candidates.count(call) == 1
    gold.execute(candidates.replace(call, "pg_temp.best_facts_before(p_company_ids, p_as_of)"))
    return gold


def test_before_247_q4_read_the_new_tags_year(before):
    """Q4 2016 1,987.1M and Q4 2017 2,470.7M: the re-presented years less the quarters filed on
    the first basis."""
    old = {(end, v, tag, acc) for end, v, tag, acc in before.execute(
        "SELECT period_end::text, value, source_tag, accession_no"
        " FROM pg_temp.quarterly_candidates_before(%s) WHERE metric = 'revenue'"
        " AND value_source = 'derived' AND period_end IN ('2016-12-31', '2017-12-31')",
        ([ASML],))}
    assert old == {("2016-12-31", Decimal(1_987_100_000), f"us-gaap:{CONTRACT}", RESTATED_20F),
                   ("2017-12-31", Decimal(2_470_700_000), f"us-gaap:{CONTRACT}", LATER_20F)}


def test_q4_is_the_year_as_first_filed_less_the_quarters(gold):
    """Each Q4 is the first 20-F's year less the three release quarters, cited to that 20-F and
    its tag, within 0.05% of the Q4 release's own figure."""
    assert q4(gold, "2016-12-31") == (Decimal(1_906_752_000), "derived",
                                      f"us-gaap:{SALES}", FIRST_20F_2016)
    assert q4(gold, "2017-12-31") == (Decimal(2_560_800_000), "derived",
                                      f"us-gaap:{SALES}", FIRST_20F_2017)
    printed = dict(gold.execute(
        "SELECT period_end::text, value FROM silver.release_figures WHERE metric = 'revenue'"
        " AND months = 3 AND period_end IN ('2016-12-31', '2017-12-31')").fetchall())
    assert printed == {"2016-12-31": Decimal("1907400000.0"),
                       "2017-12-31": Decimal("2560400000.0")}
    for end, value in printed.items():
        quarter = q4(gold, end)
        assert quarter is not None and abs(quarter[0] - value) <= Decimal("0.0005") * value


def test_the_years_keep_their_first_versions(gold):
    """gold.best_facts: each year is the 2018 20-F's, its first versions the SalesRevenueNet
    figures with their tag; a cash flow re-tagged without quarters keeps its year too."""
    def year(metric: str, end: str) -> tuple:
        return gold.execute(
            "SELECT value, tag, original_value, year_versions FROM gold.best_facts(%s)"
            " WHERE metric = %s AND period_type = 'annual' AND period_end = %s",
            ([ASML], metric, end)).fetchone()

    # another tag's entries: [day, value, accession, form, filed, taxonomy, tag, the last day of
    # that tag's year-to-date figures, the least and greatest figure it gave for them (ASML's are
    # releases': none)]
    assert year("revenue", "2016-12-31") == (
        Decimal(6_875_100_000), CONTRACT, Decimal(6_794_752_000),
        [["2017-02-08", 6_794_752_000, FIRST_20F_2016, "20-F", "2017-02-08", "us-gaap", SALES,
          None, None, None],
         ["2018-02-07", 6_794_800_000, FIRST_20F_2017, "20-F", "2018-02-07", "us-gaap", SALES,
          None, None, None],
         ["2019-02-06", 6_875_100_000, RESTATED_20F, "20-F", "2019-02-06"]])
    assert year("revenue", "2017-12-31") == (
        Decimal(8_962_700_000), CONTRACT, Decimal(9_052_800_000),
        [["2018-02-07", 9_052_800_000, FIRST_20F_2017, "20-F", "2018-02-07", "us-gaap", SALES,
          None, None, None],
         ["2019-02-06", 8_962_700_000, RESTATED_20F, "20-F", "2019-02-06"],
         ["2019-02-06", 8_962_700_000, LATER_20F, "20-F", "2020-02-12"]])
    value, tag, original, _ = year("operating_cash_flow", "2017-12-31")
    assert (value, tag, original) == (Decimal(1_818_300_000),
                                      "NetCashProvidedByUsedInOperatingActivities",
                                      Decimal(1_798_600_000))


def test_the_years_and_their_ttms_stay(gold):
    """The year-end TTMs are the 2018 20-F's years; the TTM ending a quarter after Q4 2016 moves
    with it (7,486.1M before 247)."""
    ttm = dict(gold.execute(
        "SELECT period_end::text, value FROM gold.derived_financials WHERE company_id = %s"
        " AND span = 'ttm' AND metric = 'revenue'"
        " AND period_end IN ('2016-12-31', '2017-03-31', '2017-12-31')", (ASML,)).fetchall())
    assert ttm == {"2016-12-31": Decimal(6_875_100_000), "2017-03-31": Decimal(7_405_752_000),
                   "2017-12-31": Decimal(8_962_700_000)}


def test_the_check_names_the_sums_as_restated_years(gold):
    """annual_sum: the four quarters sum to the year as first filed, more than 1% off the
    re-presented year: info, restated 'year' (247: the year's first figure under another tag),
    not a warning."""
    found = {end: (severity, detail) for end, severity, detail in gold.execute(
        "SELECT period_end::text, severity, detail FROM ops.quality_findings"
        " WHERE company_id = %s AND check_name = 'annual_sum' AND metric = 'revenue'"
        " AND period_end IN ('2016-12-31', '2017-12-31')", (ASML,)).fetchall()}
    assert set(found) == {"2016-12-31", "2017-12-31"}
    for end, deviation, accession in (("2016-12-31", -0.0117, RESTATED_20F),
                                      ("2017-12-31", 0.0101, LATER_20F)):
        severity, detail = found[end]
        assert severity == "info"
        assert detail["restated"] == "year"
        assert detail["deviation"] == pytest.approx(deviation, abs=1e-4)
        assert detail["annual_accession"] == accession


def test_as_of_a_day_before_the_re_presentation(gold):
    """Point in time: as of 2019-02-05, the day before the 2018 20-F, the years are
    SalesRevenueNet's with their own versions only, and the Q4s are the same; as of 2019-12-31 the
    years are the new tag's and lead with SalesRevenueNet's figures."""
    for end, value, versions in (("2016-12-31", 6_794_800_000, 2),
                                 ("2017-12-31", 9_052_800_000, 0)):
        start = end[:4] + "-01-01"
        then = fact(gold, ASML, "revenue", start, end, "2019-02-05")
        assert then[:2] == (Decimal(value), SALES)
        assert len(then[3] or []) == versions
        assert all(len(e) == 5 for e in then[3] or [])
        later = fact(gold, ASML, "revenue", start, end, "2019-12-31")
        assert later[1] == CONTRACT and later[3][0][5:7] == ["us-gaap", SALES]
    quarters = {end: (v, tag, acc) for end, v, tag, acc in gold.execute(
        "SELECT period_end::text, value, source_tag, accession_no"
        " FROM gold.quarterly_candidates(%s, '2019-02-05') WHERE metric = 'revenue'"
        " AND value_source = 'derived' AND period_end IN ('2016-12-31', '2017-12-31')",
        ([ASML],))}
    assert quarters == {
        "2016-12-31": (Decimal(1_906_752_000), f"us-gaap:{SALES}", FIRST_20F_2016),
        "2017-12-31": (Decimal(2_560_800_000), f"us-gaap:{SALES}", FIRST_20F_2017)}


def test_a_re_tagged_year_to_date_takes_the_next_years_figure(gold, before):
    """Murphy Oil: the nine months' first version is continuing operations' 819.6M (2017 10-Q),
    their figure the total's 818.8M (2018 10-Q), so Q4 2017's operating cash flow is 172's: the
    year first filed on or after the day the nine months were last given (the 2019 10-K's total,
    1,128.1M) less them: 309.3M, not the 2020 10-K's restated 613.4M less them (-205.4M) nor the
    2018 10-K's continuing operations' year (310.9M, the two tags mixed). Financing and investing
    keep their values, cited to the 2018 10-K's tags (the years' first versions)."""
    nine = fact(gold, MURPHY, "operating_cash_flow", "2017-01-01", "2017-09-30")
    assert nine[0::2] == (Decimal(818_798_000), Decimal(819_568_000))
    year = fact(gold, MURPHY, "operating_cash_flow", "2017-01-01", "2017-12-31")
    assert year[0::2] == (Decimal(613_351_000), Decimal(1_129_675_000))
    assert year[3][0] == ["2018-02-26", 1_129_675_000, MURPHY_10K_2017, "10-K", "2018-02-26",
                          "us-gaap",
                          "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
                          "2017-09-30", 819_568_000, 819_568_000]
    quarters = {m: (v, tag, acc) for m, v, tag, acc in gold.execute(
        "SELECT metric, value, source_tag, accession_no FROM gold.quarterly_financials"
        " WHERE company_id = %s AND period_end = '2017-12-31' AND period_start = '2017-10-01'",
        (MURPHY,)).fetchall() if m.endswith("_cash_flow")}
    tag = "us-gaap:NetCashProvidedByUsedIn{}ActivitiesContinuingOperations"
    assert quarters == {
        "operating_cash_flow": (Decimal(309_277_000),
                                "us-gaap:NetCashProvidedByUsedInOperatingActivities",
                                MURPHY_10K_2018),
        "investing_cash_flow": (Decimal(-302_890_000), tag.format("Investing"), MURPHY_10K_2017),
        "financing_cash_flow": (Decimal(-45_730_000), tag.format("Financing"), MURPHY_10K_2017)}
    old = dict(before.execute(
        "SELECT metric, value FROM pg_temp.quarterly_candidates_before(%s)"
        " WHERE value_source = 'derived' AND period_end = '2017-12-31'"
        " AND metric LIKE '%%cash_flow'", ([MURPHY],)).fetchall())
    assert old == {"operating_cash_flow": Decimal(309_277_000),
                   "investing_cash_flow": Decimal(-302_890_000),
                   "financing_cash_flow": Decimal(-45_730_000)}


def test_a_year_restated_after_the_cycle_stays_out_of_its_q4(gold, before):
    """Sphere Entertainment: the nine months to March 2020 have a first version (767.0M, another
    tag), so Q4 is 172's; the year first filed on or after the May 2021 10-Q is the August 2021
    10-K's 762.9M, not the August 2022 10-K's merger recast (1,436.0M, Q4 682.1M)."""
    nine = fact(gold, SPHERE, "revenue", "2019-07-01", "2020-03-31")
    assert nine[0::2] == (Decimal(753_937_000), Decimal(767_038_000))
    year = fact(gold, SPHERE, "revenue", "2019-07-01", "2020-06-30")
    assert year[0::2] == (Decimal(1_436_018_000), Decimal(762_936_000))
    assert q4(gold, "2020-06-30", SPHERE) == (Decimal(8_999_000), "derived", "us-gaap:Revenues",
                                              SPHERE_10K_2021)
    assert before_q4(before, SPHERE, "revenue", "2020-06-30") == (
        Decimal(8_999_000), "us-gaap:Revenues", SPHERE_10K_2020)


def test_another_taxonomys_year_without_its_nine_months(gold, before):
    """Atlassian: FY2022's first version is the 20-F's IFRS figure, but the IFRS tag gave no nine
    months, so Q4 is the U.S. GAAP year less the U.S. GAAP nine months, as before 247."""
    year = fact(gold, ATLASSIAN, "net_income", "2021-07-01", "2022-06-30")
    assert year[:3] == (Decimal(-519_510_000), "NetIncomeLoss", Decimal(-614_124_000))
    assert year[3][0] == ["2022-08-19", -614_124_000, ATLASSIAN_20F_2022, "20-F", "2022-08-19",
                          "ifrs-full", "ProfitLossAttributableToOwnersOfParent", None, None, None]
    nine = fact(gold, ATLASSIAN, "net_income", "2021-07-01", "2022-03-31")
    assert nine[0::2] == (Decimal(-428_871_000), None)
    quarter = (Decimal(-90_639_000), "us-gaap:NetIncomeLoss", "0001650372-24-000036")
    got = q4(gold, "2022-06-30", ATLASSIAN, "net_income")
    assert got is not None and (got[0], got[2], got[3]) == quarter and got[1] == "derived"
    assert before_q4(before, ATLASSIAN, "net_income", "2022-06-30") == quarter


@pytest.mark.parametrize("metric, tag, ifrs_year, year, nine, quarter, before_247", [
    ("research_and_development", "ResearchAndDevelopmentExpense", 1_397_568_000, 1_291_877_000,
     924_870_000, 367_007_000, 472_698_000),
    ("gross_profit", "GrossProfit", 2_337_175_000, 2_349_968_000, 1_720_531_000, 629_437_000,
     616_644_000)])
def test_another_taxonomys_tag_of_the_same_name(gold, before, metric, tag, ifrs_year, year, nine,
                                                quarter, before_247):
    """Atlassian: the 20-F's ifrs-full year is another tag's first version, not the us-gaap tag's
    own, so its IFRS-only year (no nine months) stays out of Q4: the U.S. GAAP year less the U.S.
    GAAP nine months, cited to the FY2024 10-K. Before 247 the IFRS year was the tag's own version
    and Q4 read it less the U.S. GAAP nine months, cited to the 20-F."""
    got = fact(gold, ATLASSIAN, metric, "2021-07-01", "2022-06-30")
    assert got[:3] == (Decimal(year), tag, Decimal(ifrs_year))
    assert got[3][0] == ["2022-08-19", ifrs_year, ATLASSIAN_20F_2022, "20-F", "2022-08-19",
                         "ifrs-full", tag, None, None, None]
    assert fact(gold, ATLASSIAN, metric, "2021-07-01", "2022-03-31")[0::2] == (Decimal(nine),
                                                                               None)
    assert q4(gold, "2022-06-30", ATLASSIAN, metric) == (
        Decimal(quarter), "derived", f"us-gaap:{tag}", "0001650372-24-000036")
    assert before_q4(before, ATLASSIAN, metric, "2022-06-30") == (
        Decimal(before_247), f"us-gaap:{tag}", ATLASSIAN_20F_2022)
