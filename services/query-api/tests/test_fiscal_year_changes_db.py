"""gold.fiscal_year_changes (migration 223, the `fiscal_year_changed` data note) over real Postgres,
through Store as query_api with app.user_id set (RLS): made-up filings on L3Harris' real report
dates (Harris' years near June 30 until 2019, the 10-KT to 2020-01-03, then near December 31), and
the rules that keep a change out (a mis-dated report, labels that already read right, a shell's
years, no quarter in gold, a reader without access) or read a 10-KT as the transition it was.
Skipped unless TEST_DATABASE_URL is set; every test is rolled back."""

import os
from contextlib import contextmanager
from datetime import date, timedelta

import pytest

from query_api.store import Store

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

L3, ONE_OFF, NOVEMBER, SHELL, HRB, SPAC = (f"92230000{i:02d}" for i in range(1, 7))
USER = "t-fy"

# (form, period of report, filed): L3Harris' annual reports as EDGAR lists them since 2009
L3_REPORTS = [("10-K", date(y, m, d), filed) for y, m, d, filed in (
    (2009, 7, 3, date(2009, 8, 31)), (2010, 7, 2, date(2010, 8, 30)),
    (2011, 7, 1, date(2011, 8, 29)), (2012, 6, 29, date(2012, 8, 27)),
    (2013, 6, 28, date(2013, 8, 26)), (2014, 6, 27, date(2014, 8, 25)),
    (2015, 7, 3, date(2015, 8, 31)), (2016, 7, 1, date(2016, 8, 29)),
    (2017, 6, 30, date(2017, 8, 29)), (2018, 6, 29, date(2018, 8, 27)),
    (2019, 6, 28, date(2019, 8, 22)))] + [
    ("10-KT", date(2020, 1, 3), date(2020, 3, 3)),
    ("10-K", date(2021, 1, 1), date(2021, 3, 1)),
    ("10-K", date(2021, 12, 31), date(2022, 2, 25)),
    ("10-K", date(2022, 12, 30), date(2023, 2, 24)),
    ("10-K", date(2023, 12, 29), date(2024, 2, 20)),
    ("10-K", date(2025, 1, 3), date(2025, 2, 14)),
    ("10-K", date(2026, 1, 2), date(2026, 2, 12)),
    # an amendment repeats its original's period: never a report of its own here
    ("10-K/A", date(2018, 6, 29), date(2018, 10, 1))]
# Harris' quarters from fiscal 2017 to the change, then L3Harris' first two
L3_QUARTERS = [date(2016, 9, 30), date(2016, 12, 30), date(2017, 3, 31), date(2017, 6, 30),
               date(2017, 9, 29), date(2017, 12, 29), date(2018, 3, 30), date(2018, 6, 29),
               date(2018, 9, 28), date(2018, 12, 28), date(2019, 3, 29), date(2019, 6, 28),
               date(2019, 9, 27), date(2020, 1, 3), date(2020, 4, 3), date(2020, 7, 3)]


class OneConnection:
    def __init__(self, conn):
        self.conn = conn

    @contextmanager
    def connection(self):
        yield self.conn


def company(conn, cid, fiscal_year_end):
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, fiscal_year_end)"
                 " VALUES (%s, %s, %s, %s)", (cid, f"Co {cid}", cid, fiscal_year_end))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)", (cid, cid))
    conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier)"
                 " VALUES (%s, %s, 'financials')", (USER, cid))


def filings(conn, cid, rows, items=None):
    for i, (form, period, filed) in enumerate(rows):
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                     " report_date, items) VALUES (%s, %s, %s, %s, %s, %s)",
                     (accession(cid, i), cid, form, filed, period,
                      items if form == "8-K" else None))


def accession(cid, i):
    return f"{cid}-00-{i:06d}"


def quarters(conn, cid, ends):
    for end in ends:
        conn.execute(
            "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
            " value, unit, value_source, source_tag, accession_no, form, filed,"
            " source_accessions, ingested_at) VALUES (%s, 'revenue', %s, %s, 1000, 'USD',"
            " 'reported', 'us-gaap:Revenues', %s, '10-Q', %s, ARRAY[%s], now())",
            (cid, end - timedelta(days=90), end, accession(cid, 999), end + timedelta(days=40),
             accession(cid, 999)))


def annual(years, month, day, form="10-K"):
    return [(form, date(y, month, day), date(y, month, day) + timedelta(days=60)) for y in years]


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as conn, conn.transaction(force_rollback=True):
        company(conn, L3, "0102")
        filings(conn, L3, L3_REPORTS)
        quarters(conn, L3, L3_QUARTERS)
        yield conn


def changes(conn, ids, user=USER):
    return Store(OneConnection(conn)).fiscal_year_changes(user, ids)


def test_l3harris_june_years_then_its_10kt_to_january_2020(conn):
    (r,) = changes(conn, [L3])
    assert {k: r[k] for k in ("company_id", "current_end", "old_end", "old_first_period_end",
                              "old_reports", "old_form", "old_period_end", "new_end",
                              "new_form", "new_period_end", "transition_form",
                              "transition_period_end")} == {
        "company_id": L3, "current_end": "0102", "old_end": "0628",
        "old_first_period_end": date(2009, 7, 3), "old_reports": 11, "old_form": "10-K",
        "old_period_end": date(2019, 6, 28), "new_end": "0103", "new_form": "10-KT",
        "new_period_end": date(2020, 1, 3), "transition_form": "10-KT",
        "transition_period_end": date(2020, 1, 3)}
    assert r["old_accession_no"] == accession(L3, 10)
    assert r["new_accession_no"] == r["transition_accession_no"] == accession(L3, 11)
    assert (r["old_filing_date"], r["new_filing_date"]) == (date(2019, 8, 22), date(2020, 3, 3))
    # gold's quarter ends in Harris' years (to 2019-06-28), and the last its labels make a Q4
    assert r["quarters_before"] == 12
    assert (r["example_period_end"], r["example_fiscal_year"]) == (date(2018, 12, 28), 2018)


def test_the_example_is_what_gold_financials_labels_and_the_old_year_end_isnt_a_q4(conn):
    """The function's label arithmetic is 014's: gold.financials calls the example FY2018 Q4 and
    Harris' last June year end FY2019 Q2."""
    labels = {end: (year, quarter) for end, year, quarter in conn.execute(
        "SELECT period_end, fiscal_year, fiscal_quarter FROM gold.financials"
        " WHERE company_id = %s AND span = 'quarter' AND metric = 'revenue'"
        " AND period_end IN ('2018-12-28', '2019-06-28')", (L3,)).fetchall()}
    assert labels == {date(2018, 12, 28): (2018, 4), date(2019, 6, 28): (2019, 2)}


def test_none_without_gold_quarters_of_the_old_years_or_without_access(conn):
    assert changes(conn, [L3], user="t-nobody") == []  # RLS: gold holds nothing for this reader
    conn.execute("DELETE FROM gold.quarterly_financials WHERE company_id = %s"
                 " AND period_end <= '2019-07-08'", (L3,))
    assert changes(conn, [L3]) == []


def test_a_mis_dated_report_between_two_on_one_end_is_no_change(conn):
    """Unum's 10-K "for" 2010-11-19 among its December years: a one-off, not two changes."""
    company(conn, ONE_OFF, "1231")
    filings(conn, ONE_OFF, annual(range(2006, 2010), 12, 31) + [
        ("10-K", date(2010, 11, 19), date(2011, 2, 24))] + annual(range(2011, 2016), 12, 31))
    quarters(conn, ONE_OFF, [date(2009, 12, 31), date(2010, 3, 31), date(2010, 9, 30)])
    assert changes(conn, [ONE_OFF]) == []


def test_november_years_the_labels_already_name_right_are_no_note(conn):
    """Goldman Sachs' years to the last Friday of November, then December from 2009: today's
    labels make the November quarter FY Q4 of the same year, so no year is misnamed."""
    company(conn, NOVEMBER, "1231")
    filings(conn, NOVEMBER, [("10-K", period, period + timedelta(days=55)) for period in (
        date(2005, 11, 25), date(2006, 11, 24), date(2007, 11, 30), date(2008, 11, 28))]
        + annual(range(2009, 2014), 12, 31))
    quarters(conn, NOVEMBER, [date(2008, 2, 29), date(2008, 5, 30), date(2008, 8, 29),
                              date(2008, 11, 28)])
    assert changes(conn, [NOVEMBER]) == []


def test_a_shells_years_before_a_reverse_merger_are_no_note(conn):
    """A shell with September years, an 8-K with item 5.06 (no longer a shell), then the
    business's December years: the years before are the shell's."""
    company(conn, SHELL, "1231")
    rows = annual(range(2008, 2011), 9, 30) + [("8-K", date(2011, 2, 11), date(2011, 2, 15))] \
        + annual(range(2011, 2014), 12, 31)
    filings(conn, SHELL, rows, items="2.01,5.06,9.01")
    quarters(conn, SHELL, [date(2009, 12, 31), date(2010, 3, 31), date(2010, 6, 30)])
    assert changes(conn, [SHELL]) == []
    # the same filings without item 5.06 are a change of year end like any other
    conn.execute("UPDATE bronze.submission_filings SET items = '2.01,9.01' WHERE cik = %s"
                 " AND form = '8-K'", (SHELL,))
    (r,) = changes(conn, [SHELL])
    assert (r["old_end"], r["old_period_end"], r["new_period_end"]) == (
        "0930", date(2010, 9, 30), date(2011, 12, 31))
    assert r["transition_form"] is None


def test_a_10qt_transition_and_no_quarter_on_a_fiscal_q4(conn):
    """H&R Block: April years to 2021, the 10-QT for May-June 2021, June years from 2022. Its
    April-year quarters (July, October, January, April) are never a June fiscal Q4: no example."""
    company(conn, HRB, "0630")
    filings(conn, HRB, annual(range(2017, 2022), 4, 30)
            + [("10-QT", date(2021, 6, 30), date(2021, 8, 9))] + annual(range(2022, 2024), 6, 30))
    quarters(conn, HRB, [date(2020, 7, 31), date(2020, 10, 31), date(2021, 1, 31),
                         date(2021, 4, 30)])
    rows = {r["company_id"]: r for r in changes(conn, [HRB, L3])}
    assert set(rows) == {HRB, L3}
    r = rows[HRB]
    assert (r["old_end"], r["old_period_end"], r["new_form"], r["new_period_end"]) == (
        "0430", date(2021, 4, 30), "10-K", date(2022, 6, 30))
    assert (r["transition_form"], r["transition_period_end"]) == ("10-QT", date(2021, 6, 30))
    assert r["quarters_before"] == 4
    assert r["example_period_end"] is None and r["example_fiscal_year"] is None


def test_a_10kt_the_next_report_isnt_a_year_after_is_the_transition_not_a_year_end(conn):
    """Concrete Pumping: its SPAC's December year to 2017, a 10-KT to 2018-12-05 (the business
    combination), then October years. One change, December to October, the 10-KT its transition."""
    company(conn, SPAC, "1031")
    filings(conn, SPAC, [("10-K", date(2017, 12, 31), date(2018, 3, 29)),
                         ("10-KT", date(2018, 12, 5), date(2019, 1, 29))]
            + annual(range(2019, 2023), 10, 31))
    quarters(conn, SPAC, [date(2017, 6, 30), date(2017, 9, 30), date(2017, 12, 31)])
    (r,) = changes(conn, [SPAC])
    assert (r["old_end"], r["old_period_end"], r["old_reports"]) == ("1231", date(2017, 12, 31), 1)
    assert (r["new_end"], r["new_form"], r["new_period_end"]) == (
        "1031", "10-K", date(2019, 10, 31))
    assert (r["transition_form"], r["transition_period_end"], r["transition_accession_no"]) == (
        "10-KT", date(2018, 12, 5), accession(SPAC, 1))
