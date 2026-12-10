"""Migration 265 on real payloads: Opendoor's companyfacts (215's fixtures/shells/) and, as stored
in bronze on hermes (2026-12-08), trimmed by trim_facts.py's rule (fixtures/shell_history/):
Addentax's to its 2018-03-31 year, Hyliion's, Clover's, AerSale's and Jasper Therapeutics' to
2020-12-31, Aedis Energy's to 2022-12-31, Lucid's, RUM Group's, Ensysce's and AmeriGuard's to
2021-12-31,
OneMedNet's to 2023-12-31, SDR Drone's to 2025-12-31; with the 8-Ks, 8-K/As and 8-K12B listing
item 5.06 (a change in shell company status) and the reports the SEC's submissions history gives
their CIKs (bronze.submission_filings rows as on hermes), through bronze -> silver -> gold with
their real SICs and fiscal year ends, once for the module.

A shell's filing ranks after any later filing's figure for the period (265): one a CIK that
reported a change in shell company status filed before that day (a report on the day too), or a
report it filed after the day for a period ending before the event:
- Opendoor (the 8-K of 2020-12-18): its SPAC's 10-Qs of 2020 gave net income 0, -277,902 and
  -6,043,293 for the first three quarters and stockholders' equity 3,369, 5,000,007 and 5,000,002;
  Opendoor's own 10-Qs of 2021 give -62,196,000, -55,919,000 and -80,853,000 (ProfitLoss) and
  -792,166,000, -843,519,000 and -708,650,000 (with noncontrolling interests). The fourth quarter
  was the year less the SPAC's nine months, -280,438,805; it is the 10-K's own, -87,792,000. The
  SPAC's total assets for those days stay: no later filing gives them.
- Addentax (the 8-K of 2017-09-25, the reverse acquisition of its operating company; three
  8-K/As of it to 2018-06-15): the shell's 10-Q of 2016-10-24 gave diluted weighted shares
  6,920,000 for the quarter to 2016-09-30, the 10-Q of 2017-11-20 506,920,000; its 10-Q of
  2017-02-21 gave equity 8,035 at 2016-12-31, the 8-K itself 699,402. An amendment of a 5.06 8-K
  is that 8-K's event: the 10-Q of 2017-11-20, filed between them, keeps its contract liabilities
  (290,099 at 2017-03-31, 492,553 at 2017-09-30) beside the 10-Q/As of 2018.
- Hyliion (the 8-K of 2020-10-07): its SPAC's 10-Q of 2020-11-12 for 2020-09-30, filed after it,
  is the shell's (cash 117,102,142 and equity 5,000,010 for Hyliion's 7,565,000 and -36,452,000).
- Lucid: its combination 8-K of 2021-07-26 lists no 5.06, its 8-K/A of the same day does.
- SDR Drone: two 8-Ks listing 5.06 (2024-10-02, 2026-06-16): its 10-K/A of 2026-05-28 is the
  second shell's (equity at 2024-12-31 -1,377,722 for the 10-Q/A of 2026-11-19's -557,375).
- AerSale: a successor's 8-K12B (2020-12-23) lists 5.06: its SPAC's equity at 2020-06-30
  (5,000,008) and cash at 2020-09-30 (96,288) give way to AerSale's own (287,107,000,
  17,370,000).
A report filed after the day whose total assets for an earlier day lie more than 5% from every
figure the CIK's reports gave it before the day is the business's, not the shell's:
- Ensysce (the 8-K of 2021-07-07; the combination closed 2021-06-30): its 10-Q of 2021-08-16
  gives 2020-12-31's 351,807 where its SPAC's 10-K gave 12,854,634. Its net income for the
  quarter (-935,544, the owners') and equity at 2021-06-30 (5,410,945) stay 264's, where 265's
  first form read later filings' ProfitLoss (-957,611) and total with noncontrolling interests
  (5,167,292); its equity at 2020-03-31 is its own (-7,667,012) for the SPAC's 5,000,004.
- OneMedNet (the 8-K of 2023-11-13): its 10-Q of 2023-11-20 gave OneMedNet Corp's statements
  (2022-12-31's 1,374,028 for its SPAC's 29,060,286); its 10-Q/A of 2023-12-18 gave the SPAC's
  back, so the 10-Q stays the shell's: the Q4 2022 net income is the restated year less the
  restated nine months (-8,052,000); without the 10-Q/A's row, 264's (-33,443,171).
A fiscal Q4 is one entity's year less its own nine months: Hyliion's 2019 and Clover's 2020 keep
264's (582,820, the SPAC's year less its nine months; -126,391,000, Clover's own), where 265's
first draft gave -15,854,568 and 3,256,160; RUM Group's 2021 is its own year less its own nine
months (-10,548,573, for 264's SPAC's -17,398,779); Aedis Energy's 2022 is none (264's marker on
the SPAC's nine months: its year is now the combined company's, -4,973,000 investing for the
SPAC's -233,357,975, and no SPAC year can pair). No second or third quarter of two entities:
Jasper Therapeutics' Q3 2020 net income is its own -10,825,000, not its nine months less its
SPAC's half year (23,685,200: the marker on the half year). Nor a fourth quarter from a year
quarterly_candidates can't read on the nine months' side: AmeriGuard's 2021 (its shell's year was
filed before its changed nine months), none for 264's 14,292 financing.
Without the 8-K's row, and as of a day before it, best_facts is 264's.
Each expectation was checked against the new body run inline on hermes (2026-12-07 and
2026-12-08; every silver fact of these companies there is companyfacts'), the asserted facts
found in the fixtures.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
OPEN, ADDENTAX = "0001801169", "0001650101"
HYLIION, CLOVER, LUCID = "0001759631", "0001801170", "0001811210"
SDR, RUM, AEDIS = "0001331421", "0001830081", "0001883984"
ENSYSCE, ONEMEDNET = "0001716947", "0001849380"
AERSALE, JASPER, AMERIGUARD = "0001754170", "0001788028", "0001514443"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes), fixture dir
    (OPEN, "Opendoor Technologies Inc.", "6531", "1231", "shells"),
    (ADDENTAX, "ADDENTAX GROUP CORP.", "7330", "0331", "shell_history"),
    (HYLIION, "Hyliion Holdings Corp.", "3713", "1231", "shell_history"),
    (CLOVER, "CLOVER HEALTH INVESTMENTS, CORP. /DE", "6324", "1231", "shell_history"),
    (LUCID, "Lucid Group, Inc.", "3711", "1231", "shell_history"),
    (SDR, "SDR Drone, Inc.", "3721", "1231", "shell_history"),
    (RUM, "RUM Group Inc.", "7370", "1231", "shell_history"),
    (AEDIS, "Aedis Energy Inc.", "4931", "1231", "shell_history"),
    (ENSYSCE, "Ensysce Biosciences, Inc.", "2834", "1231", "shell_history"),
    (ONEMEDNET, "OneMedNet Corp", "8731", "1231", "shell_history"),
    (AERSALE, "AerSale Corp", "5080", "1231", "shell_history"),
    (JASPER, "Jasper Therapeutics, Inc.", "2836", "1231", "shell_history"),
    (AMERIGUARD, "AMERIGUARD SECURITY SERVICES, INC.", "7381", "1231", "shell_history"),
]
IDS = [c[0] for c in COMPANIES]
OPEN_8K = "0001104659-20-137517"
HYLIION_SPAC_10Q = "0001213900-20-036352"  # for 2020-09-30, filed 2020-11-12
LUCID_8KA = "0001104659-21-095869"
SDR_SECOND_8K = "0001493152-26-028933"
ENSYSCE_10Q = "0001493152-21-019916"  # for 2021-06-30, filed 2021-08-16: Ensysce's own
ONEMEDNET_10QA = "0001493152-23-045125"  # for 2023-09-30, filed 2023-12-18: the SPAC's again
AERSALE_8K12B = "0001104659-20-139143"  # a successor's 8-K12B listing item 5.06
SUBMISSIONS = [  # accession_no, cik, form, filing_date, report_date, items (hermes)
    (OPEN_8K, OPEN, "8-K", "2020-12-18", "2020-12-18",
     "1.01,2.01,3.02,3.03,4.01,5.02,5.03,5.06,9.01"),
    ("0001493152-17-010859", ADDENTAX, "8-K", "2017-09-25", "2017-09-22", "2.01,5.01,5.06,9.01"),
    ("0001493152-18-003260", ADDENTAX, "8-K/A", "2018-03-13", "2018-03-13", "2.01,5.01,5.06,9.01"),
    ("0001493152-18-006944", ADDENTAX, "8-K/A", "2018-05-15", "2018-05-15", "2.01,5.01,5.06,9.01"),
    ("0001493152-18-008758", ADDENTAX, "8-K/A", "2018-06-15", "2018-06-15", "2.01,5.01,5.06,9.01"),
    ("0001213900-20-030492", HYLIION, "8-K", "2020-10-07", "2020-10-01",
     "1.01,2.01,3.02,3.03,4.01,5.01,5.02,5.06,9.01"),
    (HYLIION_SPAC_10Q, HYLIION, "10-Q", "2020-11-12", "2020-09-30", ""),
    ("0001193125-21-007348", CLOVER, "8-K", "2021-01-12", "2021-01-07",
     "1.01,2.01,3.02,3.03,4.01,5.02,5.03,5.06,9.01"),
    ("0001193125-21-102551", CLOVER, "10-K", "2021-03-31", "2020-12-31", ""),
    ("0001104659-21-095842", LUCID, "8-K", "2021-07-26", "2021-07-22",
     "1.01,2.01,3.02,4.01,5.01,5.02,5.07,8.01,9.01"),
    (LUCID_8KA, LUCID, "8-K/A", "2021-07-26", "2021-07-22", "3.03,5.03,5.05,5.06,9.01"),
    ("0001104659-21-106466", LUCID, "10-Q", "2021-08-16", "2021-06-30", ""),
    ("0001493152-24-039074", SDR, "8-K", "2024-10-02", "2024-09-20",
     "1.01,2.01,5.01,5.02,5.06,9.01"),
    (SDR_SECOND_8K, SDR, "8-K", "2026-06-16", "2026-06-16",
     "1.01,2.01,2.03,3.02,5.01,5.02,5.06,5.07,9.01"),
    ("0001213900-22-058065", RUM, "8-K", "2022-09-22", "2022-09-16",
     "1.01,2.01,2.02,3.02,3.03,4.01,5.01,5.02,5.03,5.05,5.06,8.01,9.01"),
    ("0001104659-23-128865", AEDIS, "8-K", "2023-12-22", "2023-12-22",
     "1.01,2.01,3.02,3.03,4.01,5.01,5.02,5.06,9.01"),
    ("0001493152-21-016378", ENSYSCE, "8-K", "2021-07-07", "2021-07-07",
     "1.01,2.01,3.03,4.01,5.01,5.02,5.03,5.06,9.01"),
    (ENSYSCE_10Q, ENSYSCE, "10-Q", "2021-08-16", "2021-06-30", ""),
    ("0001493152-23-040642", ONEMEDNET, "8-K", "2023-11-13", "2023-11-07",
     "1.01,2.01,3.02,3.03,5.01,5.02,5.03,5.05,5.06,7.01,8.01,9.01"),
    ("0001493152-23-042153", ONEMEDNET, "10-Q", "2023-11-20", "2023-09-30", ""),
    (ONEMEDNET_10QA, ONEMEDNET, "10-Q/A", "2023-12-18", "2023-09-30", ""),
    (AERSALE_8K12B, AERSALE, "8-K12B", "2020-12-23", "2020-12-22",
     "1.01,2.01,3.03,4.01,5.01,5.02,5.03,5.06,9.01"),
    ("0001213900-21-050592", JASPER, "8-K", "2021-09-29", "2021-09-24",
     "1.01,2.01,3.02,4.01,5.01,5.02,5.06,7.01,9.01"),
    ("0001829126-22-020293", AMERIGUARD, "8-K", "2022-12-14", "2022-12-09",
     "1.01,2.01,2.02,3.02,5.01,5.02,5.03,5.06,9.01"),
]
COLS = ("company_id, metric, period_start, period_end, period_type, taxonomy, tag, value,"
        " accession_no, basis_value, basis_accession, original_value")


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies")
        conn.execute("DELETE FROM bronze.submission_filings WHERE cik = ANY(%s)", (IDS,))
        for row in SUBMISSIONS:
            conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                         " filing_date, report_date, items) VALUES (%s, %s, %s, %s, %s, %s)", row)
        for company, name, sic, year_end, folder in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company, gzip.decompress(
                (FIXTURES / folder / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        refresh_gold(conn, IDS)  # gold, then its checks (gold.refresh_financials)
        old_bodies(conn)
        yield conn


def copy_264(name: str, as_name: str) -> str:
    """264's body of `name` as pg_temp.`as_name`."""
    sql = (MIGRATIONS / "264_q4_recast.sql").read_text()
    m = re.search(rf"^CREATE OR REPLACE FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, name
    return m.group(0).replace(f"FUNCTION {name}(", f"FUNCTION pg_temp.{as_name}(", 1)


def old_bodies(conn) -> None:
    """264's gold.best_facts and 264's gold.quarterly_candidates over it, as pg_temp copies (265
    replaces both)."""
    conn.execute(copy_264("gold.best_facts", "best_facts_264"))
    body = copy_264("gold.quarterly_candidates", "quarterly_candidates_264")
    old = "gold.best_facts(p_company_ids, p_as_of)"
    assert body.count(old) == 1
    conn.execute(body.replace(old, "pg_temp.best_facts_264(p_company_ids, p_as_of)"))


def quarter(conn, function: str, company: str, metric: str, start: str | None, end: str):
    """`function`'s (gold.quarterly_candidates or 264's copy) figure: value, source tag."""
    row = conn.execute(f"SELECT value, source_tag FROM {function}(%s, NULL)"
                       " WHERE company_id = %s AND metric = %s AND period_end = %s"
                       " AND period_start IS NOT DISTINCT FROM %s::date",
                       ([company], company, metric, end, start)).fetchone()
    return tuple(row) if row else ()


def served(conn, company: str, metric: str, start: str | None, end: str):
    row = conn.execute("SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
                       " AND metric = %s AND period_end = %s"
                       " AND period_start IS NOT DISTINCT FROM %s::date",
                       (company, metric, end, start)).fetchone()
    return row[0] if row else None


def best(conn, function: str, company: str, metric: str, start: str | None, end: str,
         period_type: str):
    """`function`'s (gold.best_facts or 264's copy) row for the period: value, accession."""
    return conn.execute(f"SELECT value, accession_no FROM {function}(%s)"
                        " WHERE metric = %s AND period_end = %s AND period_type = %s"
                        " AND period_start IS NOT DISTINCT FROM %s::date",
                        ([company], metric, end, period_type, start)).fetchall()


def test_the_spac_s_quarters_give_way_to_the_combined_company_s(gold):
    assert gold.execute("SELECT gold.rules_version() >= 265").fetchone() == (True,)
    old, new = "pg_temp.quarterly_candidates_264", "gold.quarterly_candidates"
    for start, end, before, after in (
            ("2020-01-01", "2020-03-31", 0, -62_196_000),
            ("2020-04-01", "2020-06-30", -277_902, -55_919_000),
            ("2020-07-01", "2020-09-30", -6_043_293, -80_853_000)):
        assert quarter(gold, old, OPEN, "net_income", start, end) == (
            Decimal(before), "us-gaap:NetIncomeLoss"), end
        assert quarter(gold, new, OPEN, "net_income", start, end) == (
            Decimal(after), "us-gaap:ProfitLoss"), end
        assert served(gold, OPEN, "net_income", start, end) == after, end


def test_the_fourth_quarter_is_the_combined_company_s(gold):
    """The year (-286,760,000) less the SPAC's nine months (-6,321,195) before; the 10-K's own
    fourth quarter now, and the four quarters sum to the year."""
    q4 = ("2020-10-01", "2020-12-31")
    assert quarter(gold, "pg_temp.quarterly_candidates_264", OPEN, "net_income", *q4)[0] == \
        Decimal(-280_438_805)
    assert served(gold, OPEN, "net_income", *q4) == Decimal(-87_792_000)
    assert sum(served(gold, OPEN, "net_income", s, e) for s, e in (
        ("2020-01-01", "2020-03-31"), ("2020-04-01", "2020-06-30"),
        ("2020-07-01", "2020-09-30"), q4)) == Decimal(-286_760_000)


def test_the_spac_s_equity_gives_way_and_its_total_assets_stay(gold):
    for end, before, after in (("2020-03-31", 3_369, -792_166_000),
                               ("2020-06-30", 5_000_007, -843_519_000),
                               ("2020-09-30", 5_000_002, -708_650_000)):
        assert quarter(gold, "pg_temp.quarterly_candidates_264", OPEN, "stockholders_equity",
                       None, end)[0] == before, end
        assert served(gold, OPEN, "stockholders_equity", None, end) == after, end
    # no later filing gives total assets for those days: the SPAC's stay (215's to judge)
    for end in ("2020-03-31", "2020-06-30", "2020-09-30"):
        assert quarter(gold, "pg_temp.quarterly_candidates_264", OPEN, "total_assets", None,
                       end) == quarter(gold, "gold.quarterly_candidates", OPEN, "total_assets",
                                       None, end), end


def test_a_shell_s_quarter_gives_way_to_the_operating_company_s(gold):
    """Addentax: the shell's diluted share count, and its equity beside the 5.06 8-K's own."""
    period = ("2016-07-01", "2016-09-30")
    assert best(gold, "pg_temp.best_facts_264", ADDENTAX, "weighted_shares_diluted", *period,
                "quarter") == [(Decimal(6_920_000), "0001650101-16-000018")]
    assert best(gold, "gold.best_facts", ADDENTAX, "weighted_shares_diluted", *period,
                "quarter") == [(Decimal(506_920_000), "0001493152-17-013560")]
    assert best(gold, "pg_temp.best_facts_264", ADDENTAX, "stockholders_equity", None,
                "2016-12-31", "instant") == [(Decimal(8_035), "0001493152-17-001791")]
    assert best(gold, "gold.best_facts", ADDENTAX, "stockholders_equity", None,
                "2016-12-31", "instant") == [(Decimal(699_402), "0001493152-17-010859")]


def test_an_amendment_of_the_8_k_moves_no_day(gold):
    """The 10-Q of 2017-11-20 follows the 8-K: its figures stay beside the 10-Q/As of 2018,
    filed before the 8-K/As."""
    for end, value in (("2017-03-31", 290_099), ("2017-09-30", 492_553)):
        for function in ("pg_temp.best_facts_264", "gold.best_facts"):
            assert best(gold, function, ADDENTAX, "contract_liabilities_current", None, end,
                        "instant") == [(Decimal(value), "0001493152-17-013560")], (function, end)


def test_without_the_8_k_or_before_it_best_facts_is_264_s(gold):
    def differ(new: str, old: str, args: tuple) -> set:
        a = set(gold.execute(f"SELECT {COLS} FROM {new}", args).fetchall())
        b = set(gold.execute(f"SELECT {COLS} FROM {old}", args).fetchall())
        return a ^ b

    # as of the day before the 8-K: no change of status known yet
    assert not differ("gold.best_facts(%s, %s)", "pg_temp.best_facts_264(%s, %s)",
                      ([OPEN], "2020-12-17"))
    with gold.transaction(force_rollback=True):
        gold.execute("DELETE FROM bronze.submission_filings WHERE accession_no = %s", (OPEN_8K,))
        assert not differ("gold.best_facts(%s)", "pg_temp.best_facts_264(%s)", ([OPEN],))
    assert differ("gold.best_facts(%s)", "pg_temp.best_facts_264(%s)", ([OPEN],))


def test_a_shell_s_report_filed_after_the_day_gives_way(gold):
    """Hyliion: its SPAC's 10-Q for the quarter to 2020-09-30, filed after the 5.06 8-K for a
    period before the combination, gave cash 117,102,142 and equity 5,000,010; Hyliion's own
    10-Q of 2021-11-10 gives 7,565,000 and -36,452,000. Without that 10-Q's submissions row (its
    period of report) it is a filing after the day again."""
    for metric, before, after in (("cash", 117_102_142, 7_565_000),
                                  ("stockholders_equity", 5_000_010, -36_452_000)):
        assert best(gold, "pg_temp.best_facts_264", HYLIION, metric, None, "2020-09-30",
                    "instant") == [(Decimal(before), HYLIION_SPAC_10Q)], metric
        assert best(gold, "gold.best_facts", HYLIION, metric, None, "2020-09-30",
                    "instant") == [(Decimal(after), "0001628280-21-022659")], metric
        assert served(gold, HYLIION, metric, None, "2020-09-30") == after, metric
    with gold.transaction(force_rollback=True):
        gold.execute("DELETE FROM bronze.submission_filings WHERE accession_no = %s",
                     (HYLIION_SPAC_10Q,))
        assert best(gold, "gold.best_facts", HYLIION, "cash", None, "2020-09-30",
                    "instant") == [(Decimal(117_102_142), HYLIION_SPAC_10Q)]


def test_a_fourth_quarter_never_pairs_two_entities(gold):
    """Hyliion's 2019: the year is Hyliion's own, the nine months only its SPAC's 10-Q of
    2020-11-12 gives (filed after the day): the Q4 stays the SPAC's 10-K year less them, 582,820
    (221's year as of the nine months' day), not Hyliion's year less them (-15,854,568, 265's
    first draft). Clover's 2020: its SPAC's 10-K for the year, filed after the 8-K, is the
    shell's; the Q4 stays Clover's year less its nine months, -126,391,000 (the draft: 3,256,160,
    the SPAC's year sorted first as filed first)."""
    old, new = "pg_temp.quarterly_candidates_264", "gold.quarterly_candidates"
    for company, q4, value in ((HYLIION, ("2019-10-01", "2019-12-31"), 582_820),
                               (CLOVER, ("2020-10-01", "2020-12-31"), -126_391_000)):
        for function in (old, new):
            assert quarter(gold, function, company, "net_income", *q4) == (
                Decimal(value), "us-gaap:NetIncomeLoss"), (company, function)
        assert served(gold, company, "net_income", *q4) == value, company


def test_a_fourth_quarter_is_the_year_less_nine_months_of_its_side(gold):
    """RUM Group (the 8-K of 2022-09-22): the year 2021 is its own 10-K's (-13,413,532), the
    nine months its own 10-Q/A's of 2022-11-15 (ProfitLoss, -2,864,959), ranked before the
    SPAC's. 221's year as of the nine months' day was the SPAC's 10-K (-17,908,151); the year's
    versions keep their side's, so the Q4 is -10,548,573 (264: the SPAC's year less its nine
    months, -17,398,779)."""
    q4 = ("2021-10-01", "2021-12-31")
    assert quarter(gold, "pg_temp.quarterly_candidates_264", RUM, "net_income", *q4)[0] == \
        Decimal(-17_398_779)
    assert quarter(gold, "gold.quarterly_candidates", RUM, "net_income", *q4)[0] == \
        Decimal(-10_548_573)
    assert served(gold, RUM, "net_income", *q4) == Decimal(-10_548_573)


def test_no_fourth_quarter_where_no_year_of_the_nine_months_side_pairs(gold):
    """Aedis Energy (the 8-K of 2023-12-22): its 2022 investing cash flow is now the combined
    company's (-4,973,000, ContinuingOperations, its 10-K of 2024) for the SPAC's -233,357,975;
    the nine months only the SPAC gives (-232,300,000). They carry 264's marker (their filing, no
    figure) and no Q4 is derived (264 served the SPAC's, -1,057,975)."""
    nine = ("2022-01-01", "2022-09-30")
    assert gold.execute("SELECT value, basis_value, basis_accession FROM gold.best_facts(%s)"
                        " WHERE metric = 'investing_cash_flow' AND period_type = 'ytd'"
                        " AND period_start = %s AND period_end = %s", ([AEDIS], *nine)
                        ).fetchall() == [(Decimal(-232_300_000), None, "0001410578-23-002490")]
    q4 = ("2022-10-01", "2022-12-31")
    assert quarter(gold, "pg_temp.quarterly_candidates_264", AEDIS, "investing_cash_flow",
                   *q4)[0] == Decimal(-1_057_975)
    assert quarter(gold, "gold.quarterly_candidates", AEDIS, "investing_cash_flow", *q4) == ()
    assert served(gold, AEDIS, "investing_cash_flow", *q4) is None


def test_an_8_k_a_lists_the_item_its_8_k_left_out(gold):
    """Lucid: its combination 8-K lists no item 5.06, its 8-K/A does: the day is the 8-K's. Its
    SPAC's equity at 2021-03-31 (-1,083,360,382, a 10-Q filed before it) and at 2021-06-30
    (-1,672,180,297, the 10-Q of 2021-08-16, filed after it) give way to Lucid's 10-Qs of 2022
    (-4,227,863,000 and -4,469,172,000). Without the 8-K/A's row best_facts is 264's."""
    for end, before, after in (
            ("2021-03-31", (-1_083_360_382, "0001104659-21-074484"),
             (-4_227_863_000, "0001628280-22-020609")),
            ("2021-06-30", (-1_672_180_297, "0001104659-21-106466"),
             (-4_469_172_000, "0001628280-22-028925"))):
        assert best(gold, "pg_temp.best_facts_264", LUCID, "stockholders_equity", None, end,
                    "instant") == [(Decimal(before[0]), before[1])], end
        assert best(gold, "gold.best_facts", LUCID, "stockholders_equity", None, end,
                    "instant") == [(Decimal(after[0]), after[1])], end
    with gold.transaction(force_rollback=True):
        gold.execute("DELETE FROM bronze.submission_filings WHERE accession_no = %s",
                     (LUCID_8KA,))
        new = set(gold.execute(f"SELECT {COLS} FROM gold.best_facts(%s)", ([LUCID],)).fetchall())
        old = set(gold.execute(f"SELECT {COLS} FROM pg_temp.best_facts_264(%s)",
                               ([LUCID],)).fetchall())
        assert new == old


def test_a_cik_that_left_shell_status_twice(gold):
    """SDR Drone: its 10-K/A of 2026-05-28, filed between its two 5.06 8-Ks, is the second
    shell's: equity at 2024-12-31 is the 10-Q/A of 2026-11-19's -557,375, not -1,377,722 (264's,
    and again without the second 8-K's row)."""
    args = (SDR, "stockholders_equity", None, "2024-12-31", "instant")
    assert best(gold, "pg_temp.best_facts_264", *args) == [
        (Decimal(-1_377_722), "0001493152-26-025572")]
    assert best(gold, "gold.best_facts", *args) == [(Decimal(-557_375), "0001493152-26-053308")]
    with gold.transaction(force_rollback=True):
        gold.execute("DELETE FROM bronze.submission_filings WHERE accession_no = %s",
                     (SDR_SECOND_8K,))
        assert best(gold, "gold.best_facts", *args) == [
            (Decimal(-1_377_722), "0001493152-26-025572")]


def test_a_report_with_the_business_s_balance_sheet_is_the_business_s(gold):
    """Ensysce: its 10-Q of 2021-08-16, filed after the 8-K for the quarter to 2021-06-30, gives
    2020-12-31's total assets as 351,807 (its own), its SPAC's 10-K 12,854,634: its figures rank
    as any filing's. Net income and equity are 264's; the SPAC's equity at 2020-03-31 gives way
    to Ensysce's own (the 10-Q's equity statement)."""
    for metric, period, kind, value in (
            ("net_income", ("2021-04-01", "2021-06-30"), "quarter", -935_544),
            ("net_income", ("2021-01-01", "2021-06-30"), "ytd", -1_883_275),
            ("stockholders_equity", (None, "2021-06-30"), "instant", 5_410_945)):
        for function in ("pg_temp.best_facts_264", "gold.best_facts"):
            assert best(gold, function, ENSYSCE, metric, *period, kind) == [
                (Decimal(value), ENSYSCE_10Q)], (metric, period, function)
    assert served(gold, ENSYSCE, "net_income", "2021-04-01", "2021-06-30") == -935_544
    assert served(gold, ENSYSCE, "stockholders_equity", None, "2021-06-30") == 5_410_945
    args = (ENSYSCE, "stockholders_equity", None, "2020-03-31", "instant")
    assert best(gold, "pg_temp.best_facts_264", *args) == [
        (Decimal(5_000_004), "0001213900-20-011276")]
    assert best(gold, "gold.best_facts", *args) == [(Decimal(-7_667_012), ENSYSCE_10Q)]


def test_a_report_the_registrant_gave_back_to_the_shell_stays_the_shell_s(gold):
    """OneMedNet: its 10-Q of 2023-11-20 gave OneMedNet Corp's statements, its 10-Q/A of
    2023-12-18 the SPAC's again (2022-12-31's total assets 29,060,286, as the SPAC's 10-K): the
    10-Q stays the shell's, and Q4 2022's net income is the restated year (-30,451,000, the
    10-K/A of 2024-11-05) less the restated nine months (-22,399,000, the 8-K/A of 2024-11-22).
    264 subtracted the SPAC's nine months (-33,443,171); so does 265 without the 10-Q/A's row
    (a filing after the day then, the latest of its tag)."""
    q4 = ("2022-10-01", "2022-12-31")
    assert quarter(gold, "pg_temp.quarterly_candidates_264", ONEMEDNET, "net_income",
                   *q4)[0] == Decimal(-33_443_171)
    assert quarter(gold, "gold.quarterly_candidates", ONEMEDNET, "net_income", *q4)[0] == \
        Decimal(-8_052_000)
    assert served(gold, ONEMEDNET, "net_income", *q4) == Decimal(-8_052_000)
    with gold.transaction(force_rollback=True):
        gold.execute("DELETE FROM bronze.submission_filings WHERE accession_no = %s",
                     (ONEMEDNET_10QA,))
        assert quarter(gold, "gold.quarterly_candidates", ONEMEDNET, "net_income", *q4)[0] == \
            Decimal(-33_443_171)


def test_a_successor_s_8_k12b_is_a_day(gold):
    """AerSale (the 8-K12B of 2020-12-23, item 5.06: a successor's 8-K, the de-SPAC taking over
    its SPAC's registration): the SPAC's equity at 2020-06-30 (5,000,008) and cash at 2020-09-30
    (96,288) give way to AerSale's own 10-Q of 2021-11-09 (287,107,000 and 17,370,000), and the
    Q4 2019 pretax income is none: the year is AerSale's (its 10-K of 2021-03-16), the nine months
    only the SPAC's 10-Q of 2020-11-03 gives (264 derived 18,006,091). Without the 8-K12B's row
    best_facts is 264's."""
    for metric, end, before, after in (
            ("stockholders_equity", "2020-06-30", (5_000_008, "0001104659-20-094881"),
             (287_107_000, "0001558370-21-015321")),
            ("cash", "2020-09-30", (96_288, "0001104659-20-120867"),
             (17_370_000, "0001558370-21-015321"))):
        assert best(gold, "pg_temp.best_facts_264", AERSALE, metric, None, end, "instant") == [
            (Decimal(before[0]), before[1])], metric
        assert best(gold, "gold.best_facts", AERSALE, metric, None, end, "instant") == [
            (Decimal(after[0]), after[1])], metric
        assert served(gold, AERSALE, metric, None, end) == after[0], metric
    q4 = ("2019-10-01", "2019-12-31")
    assert quarter(gold, "pg_temp.quarterly_candidates_264", AERSALE, "pretax_income",
                   *q4)[0] == Decimal(18_006_091)
    assert quarter(gold, "gold.quarterly_candidates", AERSALE, "pretax_income", *q4) == ()
    with gold.transaction(force_rollback=True):
        gold.execute("DELETE FROM bronze.submission_filings WHERE accession_no = %s",
                     (AERSALE_8K12B,))
        new = set(gold.execute(f"SELECT {COLS} FROM gold.best_facts(%s)",
                               ([AERSALE],)).fetchall())
        old = set(gold.execute(f"SELECT {COLS} FROM pg_temp.best_facts_264(%s)",
                               ([AERSALE],)).fetchall())
        assert new == old


def test_no_second_or_third_quarter_of_two_entities(gold):
    """Jasper Therapeutics (the 8-K of 2021-09-29): its SPAC's 10-Q of 2021-08-16 gives
    2020's half year (net income -2,003,200), Jasper's own 10-Q of 2021-11-12 the nine months.
    With the SPAC's quarters (NetIncomeLoss -3,432,059 and -201,191) ranked after Jasper's, 264's
    quarterly_candidates derive the third from the two: Jasper's nine months as tagged
    (21,682,000) less the SPAC's half year, 23,685,200. The half year carries 264's marker (its
    filing, no figure) and the quarter is Jasper's own, -10,825,000 (ProfitLoss), as its second
    is (-9,423,000)."""
    half = ("2020-01-01", "2020-06-30")
    marked = "SELECT value, basis_value, basis_accession FROM {}(%s) WHERE metric = 'net_income'" \
        " AND period_type = 'ytd' AND period_start = %s AND period_end = %s"
    assert gold.execute(marked.format("gold.best_facts"), ([JASPER], *half)).fetchall() == [
        (Decimal(-2_003_200), None, "0001213900-21-043115")]
    assert gold.execute(marked.format("pg_temp.best_facts_264"), ([JASPER], *half)
                        ).fetchall() == [(Decimal(-2_003_200), None, None)]
    old, new = "pg_temp.quarterly_candidates_264", "gold.quarterly_candidates"
    for start, end, before, after in (
            ("2020-04-01", "2020-06-30", (-3_432_059, "us-gaap:NetIncomeLoss"),
             (-9_423_000, "us-gaap:ProfitLoss")),
            ("2020-07-01", "2020-09-30", (-201_191, "us-gaap:NetIncomeLoss"),
             (-10_825_000, "us-gaap:ProfitLoss"))):
        assert quarter(gold, old, JASPER, "net_income", start, end) == (
            Decimal(before[0]), before[1]), end
        assert quarter(gold, new, JASPER, "net_income", start, end) == (
            Decimal(after[0]), after[1]), end
        assert served(gold, JASPER, "net_income", start, end) == after[0], end
    # 264's quarterly_candidates over 265's best_facts: 265's reading of the marker keeps it out
    gold.execute(copy_264("gold.quarterly_candidates", "candidates_264_over_265"))
    assert quarter(gold, "pg_temp.candidates_264_over_265", JASPER, "net_income", "2020-07-01",
                   "2020-09-30")[0] == Decimal(23_685_200)


def test_no_fourth_quarter_where_the_nine_months_side_year_came_first(gold):
    """AmeriGuard (the 8-K of 2022-12-14, item 5.06, its second shell's): the 2021 nine months
    are the shell's (its 10-Q of 2022-11-10: financing 7,208, first filed 16,420), the year the
    combined company's (the 10-K/A of 2023-09-15: -678,835). The shell's own year (21,316, its
    10-K of 2022-03-31) was filed before the nine months' filing, and quarterly_candidates pairs
    nine months a filing changed only with a year filed on or after their day (221, 247): it
    can't stand in, so the nine months carry the marker and no Q4 is derived. 264 derived 14,292
    (the 10-K of 2023-03-30's 21,500 less them) and operating cash flow 283,947 (the combined
    company's 276,739 less the shell's -7,208); 265 before this test's rule, -686,043 for
    financing."""
    nine = ("2021-01-01", "2021-09-30")
    assert gold.execute("SELECT value, basis_value, basis_accession FROM gold.best_facts(%s)"
                        " WHERE metric = 'financing_cash_flow' AND period_type = 'ytd'"
                        " AND period_start = %s AND period_end = %s", ([AMERIGUARD], *nine)
                        ).fetchall() == [(Decimal(7_208), None, "0001829126-22-019160")]
    q4 = ("2021-10-01", "2021-12-31")
    for metric, before in (("financing_cash_flow", 14_292), ("operating_cash_flow", 283_947)):
        assert quarter(gold, "pg_temp.quarterly_candidates_264", AMERIGUARD, metric, *q4)[0] == \
            Decimal(before), metric
        assert quarter(gold, "gold.quarterly_candidates", AMERIGUARD, metric, *q4) == (), metric
        assert served(gold, AMERIGUARD, metric, *q4) is None, metric
