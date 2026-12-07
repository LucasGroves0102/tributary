"""UI data over real Postgres (migration 017): expected filing dates, filing recaps, flags and
peers, through the API with both layers. Skipped unless TEST_DATABASE_URL is set; every test is
rolled back."""

import os
from contextlib import contextmanager
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from query_api.app import create_app
from query_api.authorizer import Access
from query_api.store import Store

from .conftest import SECRET

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

C, W, S = "9100000001", "9100000002", "9100000003"  # calendar-year, 52-week, stale filer

# (company, form, period end, filed)
REPORTS = [
    (C, "10-K", "2024-12-31", "2025-02-14"),
    (C, "10-Q", "2025-03-31", "2025-04-30"),
    (C, "10-Q", "2025-06-30", "2025-07-31"),
    (C, "10-Q", "2025-09-30", "2025-10-30"),
    (C, "10-K", "2025-12-31", "2026-02-13"),
    (C, "10-Q", "2026-03-31", "2026-04-30"),
    (C, "10-Q", "2026-06-30", "2026-07-30"),
    (C, "10-Q/A", "2026-06-30", "2026-08-10"),  # amendments never count as the latest period
    (W, "10-K", "2024-09-28", "2024-11-01"),
    (W, "10-K", "2025-09-27", "2025-10-31"),
    (W, "10-Q", "2026-06-27", "2026-08-01"),
    (S, "10-Q", "2023-09-30", "2023-11-01"),
]


class AllowAll:
    def can(self, *_):
        return True

    def access(self, user_id):
        return Access(frozenset(), self.readable(user_id))

    def readable(self, _):
        return {}


class OneConnection:
    def __init__(self, conn):
        self.conn = conn

    @contextmanager
    def connection(self):
        yield self.conn


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as conn, conn.transaction(force_rollback=True):
        # "today" for the readings (gold.is_stale reads tributary.today, else current_date): the
        # fixtures' 2026-06-30 periods would read stale from 2027-03-28
        conn.execute("SET tributary.today = '2026-11-15'")
        for cid, fye, categories in ((C, "1231", ["Large accelerated filer"]),
                                     (W, "0927", None), (S, "1231", None)):
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik,"
                         " fiscal_year_end, filer_categories, sic)"
                         " VALUES (%s, %s, %s, %s, %s, '3571')",
                         (cid, f"UI Test {cid}", cid, fye, categories))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (cid, cid))
        for i, (cid, form, period, filed) in enumerate(REPORTS):
            conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                         " filing_date, report_date) VALUES (%s, %s, %s, %s, %s)",
                         (f"{cid}-00-{i:06d}", cid, form, filed, period))
        conn.execute("DELETE FROM authz.user_access WHERE user_id LIKE 't-%'")
        yield conn


def client(conn, today=date(2026, 8, 15)):
    return TestClient(create_app(AllowAll(), Store(OneConnection(conn)), SECRET,
                                 today=lambda: today))


def as_query_api(conn, sql, params=()):
    with conn.cursor() as cur:
        cur.execute("SET LOCAL ROLE query_api")
        cur.execute("SELECT set_config('app.user_id', 't-nobody', true)")
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.execute("RESET ROLE")
        return rows


def test_filer_category_and_deadlines(conn):
    assert as_query_api(conn, """
        SELECT gold.filer_category('{Large accelerated filer}'),
               gold.filer_category('{Accelerated filer,Smaller reporting company}'),
               gold.filer_category('{Non-accelerated filer,Smaller reporting company}'),
               gold.filer_category('{Smaller reporting company}'),
               gold.filer_category(NULL),
               gold.filing_deadline_days('large_accelerated', '10-K'),
               gold.filing_deadline_days('accelerated', '10-K'),
               gold.filing_deadline_days('non_accelerated', '10-Q'),
               gold.filing_deadline_days(NULL, '10-Q'),
               gold.next_business_day('2027-02-13'), gold.next_business_day('2027-02-14'),
               gold.next_business_day('2027-02-12')""") == [(
        "large_accelerated", "accelerated", "non_accelerated", "non_accelerated", None,
        60, 75, 45, None, date(2027, 2, 15), date(2027, 2, 15), date(2027, 2, 12))]


def expected(conn, token, company, today=date(2026, 8, 15)):
    r = client(conn, today).get(f"/v1/companies/{company}/expected-filings",
                                headers=token("t-nobody"))
    assert r.status_code == 200, r.text
    return [{k: e[k] for k in ("form", "period_end", "expected_date", "deadline", "basis",
                               "typical_lag_days", "lag_samples", "status")}
            for e in r.json()["expected"]]


def test_expected_from_history_and_deadlines(conn, token):
    assert expected(conn, token, C) == [
        # median 10-Q lag 30 days; deadline 40 days (large accelerated)
        {"form": "10-Q", "period_end": "2026-09-30", "expected_date": "2026-10-30",
         "deadline": "2026-11-09", "basis": "history", "typical_lag_days": 30,
         "lag_samples": 5, "status": "upcoming"},
        # median 10-K lag 44 days lands on a Saturday; deadline 60 days
        {"form": "10-K", "period_end": "2026-12-31", "expected_date": "2027-02-15",
         "deadline": "2027-03-01", "basis": "history", "typical_lag_days": 44,
         "lag_samples": 2, "status": "upcoming"}]


def test_overdue_after_the_deadline(conn, token):
    assert [e["status"] for e in expected(conn, token, C, date(2026, 11, 20))] == \
        ["overdue", "upcoming"]


def test_52_week_year_without_filer_category(conn, token):
    assert expected(conn, token, W) == [
        {"form": "10-K", "period_end": "2026-09-26", "expected_date": "2026-10-30",
         "deadline": None, "basis": "history", "typical_lag_days": 34, "lag_samples": 2,
         "status": "upcoming"},
        # one 10-Q of history and no category: no estimate, said so
        {"form": "10-Q", "period_end": "2026-12-26", "expected_date": None, "deadline": None,
         "basis": None, "typical_lag_days": 35, "lag_samples": 1, "status": "upcoming"}]


def test_stale_filers_get_no_estimate(conn, token):
    assert expected(conn, token, S) == []


def test_a_company_that_filed_form_15_is_expected_no_more(conn, token):
    """206: Encision filed its 15-12G (0001079973-26-000133) on 2026-01-29, after its 10-Q of
    2025-11-13, and the calendar still had its next 10-Q and 10-K overdue ten months on. A Form 15
    after the last report ends the estimates; one before it (a company reporting again) doesn't."""
    def form_15(cid, form, filed):
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date)"
                     " VALUES (%s, %s, %s, %s)", (f"{cid}-15-{filed}", cid, form, filed))
    form_15(W, "15-12B", "2026-07-01")  # before W's last 10-Q (2026-08-01): reporting again
    form_15(C, "15-12G", "2026-08-05")  # after C's last 10-Q (2026-07-30)
    assert expected(conn, token, C) == []
    assert [e["period_end"] for e in expected(conn, token, W)] == ["2026-09-26", "2026-12-26"]


def test_a_plan_or_a_move_to_12b_is_not_the_company_stopping(conn, token):
    """259 (finding 211): a 15-15D filed the same day as S-8 POS suspends an employee plan's
    registration (Magnera, Omega Flex); a 15-12G filed the same day as an 8-A12B moves the class to
    12(b) (PetMed, with an 8-A12B/A too). Both keep reporting, so both keep their estimates, in
    the company calendar and the home page's. A day apart is no pair (Qwest's 8-A12B came the day
    before its 15-12G, and it stopped), nor is a 15-12G beside S-8 POS (a merger's)."""
    def filed(cid, form, day):
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date)"
                     " VALUES (%s, %s, %s, %s)", (f"{cid}-{form}-{day}", cid, form, day))

    for cid in (C, W):
        conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier)"
                     " VALUES ('t-nobody', %s, 'financials')", (cid,))

    def periods(company):
        return [e["period_end"] for e in expected(conn, token, company)]

    def recent():  # gold.expected_filings_recent: every company t-nobody reads
        return {cid for cid, in as_query_api(
            conn, "SELECT DISTINCT company_id FROM gold.expected_filings_recent('2026-08-15')")}

    def last_form_15(as_of):
        return {cid: (form, str(day)) for cid, day, form in as_query_api(
            conn, "SELECT company_id, filing_date, form FROM silver.last_form_15(%s::date)"
                  " WHERE company_id = ANY(%s::text[])", (as_of, [C, W]))}

    filed(C, "15-15D", "2026-08-05")  # after C's last 10-Q (2026-07-30), with S-8 POS
    filed(C, "S-8 POS", "2026-08-05")
    filed(W, "15-12G", "2026-08-05")  # after W's last 10-Q (2026-08-01), with an 8-A12B/A
    filed(W, "8-A12B/A", "2026-08-05")
    assert last_form_15("2026-08-15") == {}
    assert periods(C) == ["2026-09-30", "2026-12-31"]
    assert periods(W) == ["2026-09-26", "2026-12-26"]
    assert recent() == {C, W}

    filed(C, "15-12G", "2026-08-06")  # beside S-8 POS: a merger's, no pair
    filed(C, "S-8 POS", "2026-08-06")
    filed(W, "8-A12B", "2026-08-07")  # a day before the 15-12G: no pair
    filed(W, "15-12G", "2026-08-08")
    assert last_form_15("2026-08-15") == {C: ("15-12G", "2026-08-06"),
                                          W: ("15-12G", "2026-08-08")}
    assert last_form_15("2026-08-07") == {C: ("15-12G", "2026-08-06")}
    assert periods(C) == [] and periods(W) == []
    assert recent() == set()


def test_last_reports_include_amendments(conn):
    last = Store(OneConnection(conn)).last_reports("t-nobody", [C, W])
    assert (last[C]["form"], str(last[C]["period_end"])) == ("10-Q/A", "2026-06-30")
    assert last[W]["form"] == "10-Q"


R = "9100000004"
ACC = f"{R}-26-000002"
MDNA = ("We recorded a goodwill impairment of $5 million and restructuring charges. "
        "Impairment testing continues.")


@pytest.fixture
def recap_conn(conn):
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, fiscal_year_end)"
                 " VALUES (%s, 'UI Test R', %s, '1231')", (R, R))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)", (R, R))
    for period, value, acc in (("2025-06-30", 100, f"{R}-25-000002"),
                               ("2026-03-31", 120, f"{R}-26-000001"),
                               ("2026-06-30", 130, ACC)):
        conn.execute(
            "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
            " value, unit, value_source, source_tag, accession_no, form, filed,"
            " source_accessions, ingested_at) VALUES (%s, 'revenue', %s::date - 90, %s, %s,"
            " 'USD', 'reported', 'us-gaap:Revenues', %s, '10-Q', %s::date + 30, ARRAY[%s], now())",
            (R, period, period, value, acc, period, acc))
    conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                 " report_date) VALUES (%s, %s, '10-Q', '2026-07-30', '2026-06-30')", (ACC, R))
    conn.execute("INSERT INTO bronze.filing_documents (accession_no, cik, form, filed,"
                 " period_of_report, document_name, url, content_gzip, content_sha256,"
                 " size_bytes) VALUES (%s, %s, '10-Q', '2026-07-30', '2026-06-30', 'q.htm',"
                 " 'https://www.sec.gov/q.htm', '\\x00', 'x', 1)", (ACC, R))
    conn.execute("INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
                 " parser_version, part, item, title, text, char_start, char_end)"
                 " VALUES (%s, 'I-2', 'python', 't', 'I', '2', 'MD&A', %s, 1000, %s)",
                 (ACC, MDNA, 1000 + len(MDNA)))
    conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier) VALUES"
                 " ('t-free', %s, 'financials'), ('t-pro', %s, 'financials'),"
                 " ('t-pro', %s, 'filings')", (R, R, R))
    return conn


def recap(conn, token, user):
    r = client(conn).get(f"/v1/filings/{ACC}/recap?metrics=revenue", headers=token(user))
    assert r.status_code == 200, r.text
    return r.json()


def test_recap_vs_prior_and_year_ago(recap_conn, token):
    body = recap(recap_conn, token, "t-free")
    assert (body["form"], body["period_end"]) == ("10-Q", "2026-06-30")
    [rev] = body["metrics"]
    assert (rev["metric"], rev["span"], rev["current"]["value"]) == ("revenue", "quarter", "130")
    assert rev["current"]["fiscal_period"] == "FY2026 Q2"
    assert rev["current"]["citation"]["accession_no"] == ACC
    assert (rev["prior_quarter"]["value"], rev["prior_quarter"]["change"],
            rev["prior_quarter"]["pct_change"]) == ("120", "10", "0.083333")
    assert (rev["year_ago"]["value"], rev["year_ago"]["pct_change"]) == ("100", "0.300000")
    assert body["flags"] == []  # layer 1 allows all here; RLS has no filings rows for t-free
    assert rev["current"]["not_meaningful"] is None  # a reported figure: nothing to say


def test_recap_says_when_a_margin_isnt_meaningful(recap_conn, token):
    recap_conn.execute(
        "INSERT INTO gold.derived_financials (company_id, span, metric, period_start, period_end,"
        " value, unit, value_source, inputs, accession_no, form, filed, source_accessions,"
        " ingested_at) VALUES (%s, 'quarter', 'gross_margin', '2026-04-01', '2026-06-30', 20.9,"
        " 'ratio', 'computed', %s, %s, '10-Q', '2026-07-30', ARRAY[%s], now())",
        (R, '{"revenue": 420, "gross_profit": 8778}', ACC, ACC))
    r = client(recap_conn).get(f"/v1/filings/{ACC}/recap?metrics=gross_margin",
                               headers=token("t-free"))
    assert r.status_code == 200, r.text
    [margin] = r.json()["metrics"]
    assert float(margin["current"]["value"]) == 20.9
    assert "under $100K" in margin["current"]["not_meaningful"]


def test_a_filter_on_accession_reaches_the_sections_table(recap_conn):
    """033: outputting s.accession_no lets the filter into the DISTINCT ON, as query_api too; on
    d.accession_no it stayed on a Subquery Scan above a sort of every section (recap 503)."""
    with recap_conn.cursor() as cur:
        cur.execute("SET LOCAL ROLE query_api")
        cur.execute("SELECT set_config('app.user_id', 't-pro', true)")
        cur.execute("EXPLAIN SELECT * FROM gold.filing_sections WHERE accession_no = %s", (ACC,))
        plan = "\n".join(r[0] for r in cur.fetchall())
        cur.execute("RESET ROLE")
    assert ACC not in plan.split("Unique")[0], plan  # no filter left above the DISTINCT ON
    assert ACC in plan


def test_recap_and_flags_respect_rls(recap_conn, token):
    assert recap(recap_conn, token, "t-nobody")["metrics"] == []
    flags = recap(recap_conn, token, "t-pro")["flags"]
    assert [(f["flag"], f["matches"], f["citation"]["char_start"]) for f in flags] == [
        ("impairment", 2, 1023), ("restructuring", 1, 1052)]
    assert "goodwill impairment" in flags[0]["snippet"]


def test_a_6k_recaps_the_quarter_its_release_reports(recap_conn, token):
    """165: a foreign filer's 6-K, whose period of report is its filing day: the recap reads the
    quarter gold cites it for (or the one asked for) and the release's table and cell."""
    six_k, press = f"{R}-26-000726", f"{R}-26-000700"
    recap_conn.execute(
        "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
        " value, unit, value_source, source_tag, accession_no, form, filed,"
        " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-07-01', '2026-09-30',"
        " 150, 'USD', 'reported', 'release:EX-99.1/0/1/1', %s, '6-K', '2026-10-15', ARRAY[%s],"
        " now())", (R, six_k, six_k))
    for acc in (six_k, press):
        recap_conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                           " filing_date, report_date) VALUES (%s, %s, '6-K', '2026-10-15',"
                           " '2026-10-15')", (acc, R))
    c = client(recap_conn)
    body = c.get(f"/v1/filings/{six_k}/recap?metrics=revenue", headers=token("t-free")).json()
    assert (body["form"], body["period_end"]) == ("6-K", "2026-09-30")
    [rev] = body["metrics"]
    assert rev["current"]["citation"]["release"] == {"section": "EX-99.1", "table": 0, "row": 1,
                                                     "column": 1}
    assert (rev["prior_quarter"]["value"], rev["year_ago"]) == ("130", None)
    assert "release" not in rev["prior_quarter"]["citation"]
    # the quarter's first 6-K, which gold doesn't cite: the quarter asked for, else nothing
    asked = c.get(f"/v1/filings/{press}/recap?metrics=revenue&period_end=2026-09-30",
                  headers=token("t-free")).json()
    assert asked["metrics"][0]["current"]["value"] == "150"
    assert c.get(f"/v1/filings/{press}/recap?metrics=revenue",
                 headers=token("t-free")).json()["metrics"] == []


P1, P2, P3, P4 = "9100000011", "9100000012", "9100000013", "9100000014"


class AllowAllCompanies(AllowAll):
    def access(self, user_id):
        return Access(frozenset(), self.readable(user_id))

    def readable(self, _):
        return {c: {"financials"} for c in (P1, P2, P3, P4)}


@pytest.fixture
def peer_conn(conn):
    # P4 is not granted to t-free and sorts first by name: only RLS keeps its revenue out
    for cid, name, sic, revenue in ((P1, "UI Peer target", "3571", 200),
                                    (P2, "UI Peer B", "3571", 150),
                                    (P3, "UI Peer C", "3572", 210),
                                    (P4, "UI Peer A", "3571", 190)):
        conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, sic)"
                     " VALUES (%s, %s, %s, %s)", (cid, name, cid, sic))
        conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                     (cid, cid))
        acc = f"{cid}-26-000001"
        conn.execute(
            "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
            " value, unit, value_source, source_tag, accession_no, filed, source_accessions,"
            " ingested_at) VALUES (%s, 'revenue', '2026-04-01', '2026-06-30', %s, 'USD',"
            " 'reported', 'us-gaap:Revenues', %s, '2026-08-01', ARRAY[%s], now())",
            (cid, revenue // 4, acc, acc))
        conn.execute(
            "INSERT INTO gold.derived_financials (company_id, span, metric, period_start,"
            " period_end, value, unit, value_source, inputs, accession_no, filed,"
            " source_accessions, ingested_at) VALUES (%s, 'ttm', 'revenue', '2025-07-01',"
            " '2026-06-30', %s, 'USD', 'ttm', '{}', %s, '2026-08-01', ARRAY[%s], now())",
            (cid, revenue, acc, acc))
    conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier) VALUES"
                 " ('t-free', %s, 'financials'), ('t-free', %s, 'financials'),"
                 " ('t-free', %s, 'financials')", (P1, P2, P3))
    return conn


def peers(conn, token, user):
    c = TestClient(create_app(AllowAllCompanies(), Store(OneConnection(conn)), SECRET))
    r = c.get(f"/v1/companies/{P1}/peers?columns=revenue_ttm", headers=token(user))
    assert r.status_code == 200, r.text
    return r.json()


def test_peers_rank_by_sic_then_size_band(peer_conn, token):
    body = peers(peer_conn, token, "t-free")
    assert body["company"]["revenue_band"] == "<$100M"
    assert [(p["company_id"], p["match"]["sic_level"], p["match"]["same_revenue_band"],
             p["values"]["revenue_ttm"]) for p in body["peers"]] == [
        (P2, 4, True, "150"), (P4, 4, False, None), (P3, 3, True, "210")]


def test_a_peers_old_revenue_gives_no_size_band(peer_conn, token):
    """An old TTM (over 300 days behind the company's own latest period, 035) is no size: P2's
    revenue stops in 2024 while its balance sheet goes on, so it isn't 'same size band'."""
    peer_conn.execute("UPDATE gold.derived_financials SET period_start = '2023-07-01',"
                      " period_end = '2024-06-30' WHERE company_id = %s AND metric = 'revenue'",
                      (P2,))
    peer_conn.execute("UPDATE gold.quarterly_financials SET period_start = '2024-04-01',"
                      " period_end = '2024-06-30' WHERE company_id = %s AND metric = 'revenue'",
                      (P2,))
    acc = f"{P2}-26-000002"
    peer_conn.execute(
        "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
        " value, unit, value_source, source_tag, accession_no, filed, source_accessions,"
        " ingested_at) VALUES (%s, 'total_assets', NULL, '2026-06-30', 900, 'USD',"
        " 'reported', 'us-gaap:Assets', %s, '2026-08-01', ARRAY[%s], now())", (P2, acc, acc))
    body = peers(peer_conn, token, "t-free")
    p2 = next(p for p in body["peers"] if p["company_id"] == P2)
    assert p2["match"]["revenue_band"] is None and p2["match"]["same_revenue_band"] is False
    assert next(p for p in body["peers"] if p["company_id"] == P3)["match"]["same_revenue_band"]


def test_peers_without_access_rank_by_public_metadata_only(peer_conn, token):
    body = peers(peer_conn, token, "t-nobody")
    assert body["company"]["revenue_band"] is None
    assert [p["company_id"] for p in body["peers"]] == [P4, P2, P3]  # SIC level, then name
    assert all(p["values"]["revenue_ttm"] is None for p in body["peers"])


def test_peers_and_search_can_be_only_granted_companies(peer_conn):
    """A demo sandbox lists only its companies: the SQL filter, not just the client."""
    store = Store(OneConnection(peer_conn))
    ranked = store.peers("t-free", P1, [P1, P3], None, 10, granted_only=True)
    assert [p["company_id"] for p in ranked] == [P3]
    assert {p["company_id"] for p in store.peers("t-free", P1, [P1, P3], None, 10)} \
        == {P2, P3, P4}
    assert [r["company_id"] for r in store.search("t-free", P2)] == [P2]
    assert store.search("t-free", P2, only=[P1, P3]) == []
    assert [r["company_id"] for r in store.search("t-free", P3, only=[P3])] == [P3]


def ten_k(conn, cid, acc, days_ago, item1=None):
    """A stored 10-K filed `days_ago`, with an Item 1 of that text (None: no sections at all)."""
    conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                 " report_date) VALUES (%s, %s, '10-K', current_date - %s, NULL)",
                 (acc, cid, days_ago))
    conn.execute("INSERT INTO bronze.filing_documents (accession_no, cik, form, filed,"
                 " document_name, url, content_gzip, content_sha256, size_bytes)"
                 " VALUES (%s, %s, '10-K', current_date - %s, 'k.htm',"
                 " 'https://www.sec.gov/k.htm', '\\x00', 'x', 1)", (acc, cid, days_ago))
    if item1 is not None:
        conn.execute("INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
                     " parser_version, part, item, title, text, char_start, char_end)"
                     " VALUES (%s, '1', 'rust', 't', 'I', '1', 'Business:', %s, 500, %s)",
                     (acc, item1, 500 + len(item1)))


def test_peers_say_the_10k_business_section_is_a_cross_reference(peer_conn, token):
    """Intel's Item 1 (2026-01-23 10-K) is 143 characters of page numbers: SIC and size, and the
    answer says why. The section is read under RLS (filings tier), the 10-Ks by the CIK."""
    peer_conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier)"
                      " VALUES ('t-free', %s, 'filings')", (P1,))
    ten_k(peer_conn, P1, f"{P1}-26-000009", 300, "x" * 5_000)  # an older, usable one
    ten_k(peer_conn, P1, f"{P1}-26-000010", 40, "Item 1. Business: General development of"
          " business Pages 3-5, 18 Description of business Pages 3-24")
    store = Store(OneConnection(peer_conn))
    text = store.business_text("t-free", P1, 1100)
    assert text["accession_no"] == f"{P1}-26-000010" and text["chars"] < 3_000
    body = peers(peer_conn, token, "t-free")
    assert (body["basis"], body["basis_reason"]) == ("sic", "cross_reference")
    # without the filings tier RLS hides the section: the same 10-K reads as having none
    assert store.business_text("t-nobody", P1, 1100)["chars"] is None


def test_peers_say_the_10k_has_no_business_section(peer_conn, token):
    """Citigroup's 10-Ks are stored but the parser finds no Item heading in them."""
    peer_conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier)"
                      " VALUES ('t-free', %s, 'filings')", (P1,))
    ten_k(peer_conn, P1, f"{P1}-26-000011", 30)
    assert peers(peer_conn, token, "t-free")["basis_reason"] == "no_business_section"
    assert Store(OneConnection(peer_conn)).business_text("t-free", P1, 20) is None  # too old


def test_a_company_that_stopped_reporting_is_no_peer_and_says_so(peer_conn, token):
    """260 (silver.stopped_reporting): P4, a 10-K then a Form 15 and no ticker, is no candidate by
    SIC and size; P1, no report in 400 days, has a usable Item 1 business-3 leaves unprofiled:
    its answer says it stopped, not "read weekly"."""
    peer_conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier)"
                      " VALUES ('t-free', %s, 'filings')", (P1,))
    ten_k(peer_conn, P4, f"{P4}-26-000003", 60)
    peer_conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                      " filing_date) VALUES (%s, %s, '15-12B', current_date - 10)",
                      (f"{P4}-26-000004", P4))
    ten_k(peer_conn, P1, f"{P1}-25-000012", 500, "x" * 5_000)
    body = peers(peer_conn, token, "t-free")
    assert (body["basis"], body["basis_reason"]) == ("sic", "stopped_reporting")
    assert [p["company_id"] for p in body["peers"]] == [P2, P3]
    store = Store(OneConnection(peer_conn))
    assert store.stopped_reporting("t-nobody", P4) and not store.stopped_reporting("t-free", P2)


def test_screener_lists_a_data_check_only_for_companies_the_caller_can_read(recap_conn, token):
    """The status page's drill-through: same RLS as everything, so an unreadable company with a
    finding simply isn't there (no oracle), and the check's name goes in as a bind parameter."""
    run = recap_conn.execute("INSERT INTO ops.quality_runs (companies, findings) VALUES (1, 1)"
                             " RETURNING run_id").fetchone()[0]
    recap_conn.execute("INSERT INTO ops.quality_findings (company_id, check_name, metric,"
                       " period_end, severity, run_id) VALUES (%s, 'impossible_value', 'revenue',"
                       " '2026-06-30', 'error', %s)", (R, run))
    api = client(recap_conn)

    def listed(user, issue):
        r = api.get(f"/v1/screener?issue={issue}", headers=token(user))
        assert r.status_code == 200, r.text
        return [row["company_id"] for row in r.json()["rows"]]

    assert listed("t-free", "impossible_value") == [R]
    assert listed("t-free", "outlier") == []
    assert listed("t-nobody", "impossible_value") == []
    assert api.get("/v1/screener?issue=DROP%20TABLE", headers=token("t-free")).status_code == 422
    # echoed, so the web app can tell this from an older API that ignored it and listed everyone
    echoed = api.get("/v1/screener?issue=outlier", headers=token("t-free")).json()
    assert echoed["issue"] == "outlier"
    assert "issue" not in api.get("/v1/screener", headers=token("t-free")).json()

    # the status page counts each check's companies per severity, and its links say which:
    # outlier on hermes 2026-12-03, 2,703 companies with a warning, 3,983 with either
    def of(severity):
        r = api.get(f"/v1/screener?issue=impossible_value&issue_severity={severity}",
                    headers=token("t-free"))
        assert r.status_code == 200, r.text
        return [row["company_id"] for row in r.json()["rows"]], r.json().get("issue_severity")

    assert of("error") == ([R], "error")
    assert of("warning") == ([], "warning")
    assert api.get("/v1/screener?issue=outlier&issue_severity=fatal",
                   headers=token("t-free")).status_code == 422
    # a severity alone filters nothing and isn't echoed
    alone = api.get("/v1/screener?issue_severity=error", headers=token("t-free")).json()
    assert "issue_severity" not in alone


def test_screener_rows_carry_the_confidence_mark_for_a_reader_only(recap_conn, token):
    """074: gold.company_confidence per page row, under RLS: a reader of the company's figures
    gets the level and its reasons, anyone else nothing."""
    run = recap_conn.execute("INSERT INTO ops.quality_runs (companies, findings) VALUES (1, 1)"
                             " RETURNING run_id").fetchone()[0]
    recap_conn.execute("INSERT INTO ops.quality_companies (company_id, run_id, checked_at, errors,"
                       " warnings, figures, core_figures) VALUES (%s, %s, now(), 1, 0, 40, 6)",
                       (R, run))

    class ReadsR(AllowAll):  # layer 1 lets everyone read R; RLS (layer 2) decides
        def readable(self, _):
            return {R: {"financials"}}

    api = TestClient(create_app(ReadsR(), Store(OneConnection(recap_conn)), SECRET,
                                today=lambda: date(2026, 8, 15)))

    def row(user):
        r = api.get(f"/v1/screener?company_id={R}&columns=revenue_q", headers=token(user))
        assert r.status_code == 200, r.text
        return next(x for x in r.json()["rows"] if x["company_id"] == R)

    assert row("t-free")["confidence"] == {
        "level": "low", "reasons": ["1 error a reader could see in its 40 figures"]}
    assert row("t-nobody")["confidence"] is None


S_APPLE, S_APPLEBY, S_ACME, S_GS, S_SPROUT, S_SPROUTS = (
    "9100000021", "9100000022", "9100000023", "9100000024", "9100000025", "9100000026")


@pytest.fixture
def search_conn(conn):
    """Fictional names (no SEC data in fixtures): rows the search must rank, in every shape."""
    for cid, name, filer, tickers, former in (
        (S_APPLE, "ZQAPPLE Inc.", "Large accelerated filer", ["ZQAP"], "Zqfruit Computer Corp"),
        (S_APPLEBY, "ZQAPPLE Hospitality REIT", "Accelerated filer", ["ZQAH"], None),
        (S_ACME, "Holding of ZQAPPLE Trust", None, None, None),
        (S_GS, "ZQGOLD SACHSEN GROUP INC", "Large accelerated filer", ["ZQG"], None),
        (S_SPROUT, "ZQSprout Social, Inc.", "Large accelerated filer", ["ZQS"], None),
        (S_SPROUTS, "ZQSprouts Farmers Market, Inc.", "Accelerated filer", ["ZQSF"], None),
    ):
        conn.execute("INSERT INTO silver.companies (company_id, name, current_cik,"
                     " filer_categories, tickers) VALUES (%s, %s, %s, %s, %s)",
                     (cid, name, cid, [filer] if filer else None, tickers))
        conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                     (cid, cid))
        conn.execute("INSERT INTO silver.company_aliases (company_id, cik, alias_type, alias,"
                     " source) VALUES (%s, %s, 'name', %s, 'sec_submissions')", (cid, cid, name))
        for t in tickers or []:
            conn.execute("INSERT INTO silver.company_aliases (company_id, cik, alias_type, alias,"
                         " source) VALUES (%s, %s, 'ticker', %s, 'sec_tickers')", (cid, cid, t))
        if former:
            conn.execute("INSERT INTO silver.company_aliases (company_id, cik, alias_type, alias,"
                         " valid_to, source) VALUES (%s, %s, 'name', %s, '2020-01-01',"
                         " 'sec_submissions')", (cid, cid, former))
    # a retired ticker on one company, the same letters starting another's current ticker
    conn.execute("INSERT INTO silver.company_aliases (company_id, cik, alias_type, alias,"
                 " valid_to, source) VALUES (%s, %s, 'ticker', 'ZQO', '2020-01-01', 'curated')",
                 (S_ACME, S_ACME))
    return conn


def found(conn, q, **kw):
    return [r["company_id"] for r in Store(OneConnection(conn)).search("t-free", q, 25, **kw)]


def test_search_exact_ticker_first_then_prefix(search_conn):
    assert found(search_conn, "zqs")[:2] == [S_SPROUT, S_SPROUTS]
    assert found(search_conn, "ZQSF") == [S_SPROUTS]
    assert found(search_conn, "ZQA")[:2] == [S_APPLE, S_APPLEBY]  # prefix: bigger filer first
    row = Store(OneConnection(search_conn)).search("t-free", "ZQAP", 25)[0]
    assert (row["matched_on"], row["matched_alias"], row["tickers"]) == ("ticker", "ZQAP", ["ZQAP"])


def test_search_name_prefix_word_and_contains(search_conn):
    # a whole-word prefix beats the same letters run together: Sprouts isn't Sprout Social
    assert found(search_conn, "ZQSprouts")[:2] == [S_SPROUTS, S_SPROUT]
    assert found(search_conn, "zqapple")[:2] == [S_APPLE, S_APPLEBY]  # exact name, then prefix
    assert found(search_conn, "zqapple")[2] == S_ACME  # a later word
    assert found(search_conn, "sachsen") == [S_GS]  # a word that isn't the first
    assert found(search_conn, "achsen") == [S_GS]  # contained
    assert found(search_conn, "zq gold") == [S_GS]  # spaces ignored


def test_search_ranks_a_company_with_figures_and_a_short_name_first(conn):
    """044: "bank of" found Bank of Chile (a 20-F filer, no figures here) and banks with shorter
    raw names before BANK OF AMERICA CORP /DE/."""
    rows = (("9100000071", "ZQBANK OF CHILE", False),
            ("9100000072", "ZQBANK OF HAWAIIAN ISLES CORP", True),
            ("9100000073", "ZQBANK OF AMERICA CORP /DE/", True))
    for cid, name, figures in rows:
        conn.execute("INSERT INTO silver.companies (company_id, name, current_cik,"
                     " filer_categories, exchanges) VALUES (%s, %s, %s,"
                     " ARRAY['Large accelerated filer'], ARRAY['NYSE'])", (cid, name, cid))
        conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                     (cid, cid))
        conn.execute("INSERT INTO silver.company_aliases (company_id, cik, alias_type, alias,"
                     " source) VALUES (%s, %s, 'name', %s, 'sec_submissions')", (cid, cid, name))
        if figures:
            acc = f"{cid}-26-000001"
            conn.execute(
                "INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
                " period_end, value, unit, value_source, source_tag, accession_no, filed,"
                " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-04-01',"
                " '2026-06-30', 1, 'USD', 'reported', 'us-gaap:Revenues', %s, '2026-08-01',"
                " ARRAY[%s], now())", (cid, acc, acc))
    assert found(conn, "zqbank of") == ["9100000073", "9100000072", "9100000071"]


def test_search_ranks_a_classified_company_before_a_fund_named_after_it(conn):
    """066 (analyst test 4): "Goldman Sachs" found Goldman Sachs BDC (no SIC code) before The
    Goldman Sachs Group (6211): same rank, filer, exchange and figures, and a shorter name. A
    company the SEC classifies goes first; the name's length decides only after that."""
    for cid, name, sic in (("9100000081", "ZQGOLD SACHSEN BDC, Inc.", None),
                           ("9100000082", "ZQGOLD SACHSEN GROUP INC", "6211"),
                           ("9100000083", "ZQGOLD SACHSEN PHYSICAL GOLD ETF", "6221")):
        conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, sic,"
                     " filer_categories, exchanges) VALUES (%s, %s, %s, %s,"
                     " ARRAY['Large accelerated filer'], ARRAY['NYSE'])", (cid, name, cid, sic))
        conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                     (cid, cid))
        conn.execute("INSERT INTO silver.company_aliases (company_id, cik, alias_type, alias,"
                     " source) VALUES (%s, %s, 'name', %s, 'sec_submissions')", (cid, cid, name))
    assert found(conn, "zqgold sachsen") == ["9100000082", "9100000083", "9100000081"]
    # an exact name still wins whatever its code
    assert found(conn, "zqgold sachsen bdc")[0] == "9100000081"


def test_search_former_names_and_retired_tickers_rank_below_current(search_conn):
    rows = Store(OneConnection(search_conn)).search("t-free", "Zqfruit Computer", 25)
    assert [(r["company_id"], r["is_current"]) for r in rows] == [(S_APPLE, False)]
    assert found(search_conn, "ZQO") == [S_ACME]


def test_search_takes_no_pattern_from_what_is_typed(search_conn):
    assert found(search_conn, "zq%") == found(search_conn, "zq")
    assert found(search_conn, "z_apple") == []
    assert found(search_conn, "%") == found(search_conn, "_") == []


def test_search_finds_a_cik_and_narrows_before_the_limit(search_conn):
    assert found(search_conn, S_GS.lstrip("0")) == [S_GS]
    assert found(search_conn, "ZQ", only=[S_ACME]) == [S_ACME]
    # identity is public: t-free reads nothing here and still finds it, unless asked to narrow
    assert S_GS in found(search_conn, "ZQ")
    assert found(search_conn, "ZQ", readable_only=True) == []
    search_conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier)"
                        " VALUES ('t-free', %s, 'financials')", (S_ACME,))
    assert found(search_conn, "ZQ", readable_only=True) == [S_ACME]


def test_filings_meta_reads_the_public_index_as_query_api(conn):
    """Recent filings on Home: form and dates from silver.filings for any accession."""
    meta = Store(OneConnection(conn)).filings_meta("t-nobody", [f"{C}-00-000001", "nope"])
    assert meta == {f"{C}-00-000001": {"form": "10-Q", "filed": date(2025, 4, 30),
                                       "period_end": date(2025, 3, 31)}}


def test_feed_status_runs_as_query_api_without_bronze_access(conn):
    conn.execute("INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at, payload,"
                 " kafka_partition, kafka_offset) VALUES ('9100000001-26-000001', %s, '8-K',"
                 " '2999-01-01T15:00:00Z', '{}', 0, 0)", (C,))
    rows = as_query_api(conn, "SELECT last_accepted_at::date::text FROM ops.feed_status()")
    assert rows == [("2999-01-01",)]
    r = client(conn).get("/v1/status")
    assert r.status_code == 200 and r.json()["last_accepted_at"].startswith("2999-01-01")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            as_query_api(conn, "SELECT 1 FROM bronze.filings LIMIT 1")


def test_feed_status_reads_the_live_paths_only(conn):
    """189: the nightly republish from the daily index (here a CORRESP released years after it was
    filed, ingested after the feed's newest) moved "newest filing listed" to 2 am every night."""
    conn.execute("DELETE FROM bronze.filings")
    conn.execute(
        "INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at, payload,"
        " kafka_partition, kafka_offset, ingested_at) VALUES"
        " ('9100000001-26-000001', %s, '8-K', '2026-12-02T21:57:38Z', '{\"source\": \"feed\"}',"
        "  0, 0, '2026-12-02T21:58:50Z'),"
        " ('9100000002-26-000001', %s, '4', '2026-12-01T23:24:43Z',"
        "  '{\"source\": \"recheck\"}', 0, 1, '2026-12-02T11:07:00Z'),"
        " ('9100000003-21-000001', %s, 'CORRESP', '2021-06-01T04:00:00Z',"
        "  '{\"source\": \"daily-index\"}', 0, 2, '2026-12-03T07:00:19Z')", (C, C, C))
    rows = as_query_api(conn, "SELECT last_accepted_at, last_ingested_at FROM ops.feed_status()")
    utc = datetime.fromisoformat
    assert rows == [(utc("2026-12-02T21:57:38+00:00"), utc("2026-12-02T21:58:50+00:00"))]


def test_status_data_runs_as_query_api_without_bronze_or_ops_access(conn):
    """The public status page (migration 028): aggregates through SECURITY DEFINER functions,
    while query_api still can't read the tables behind them."""
    before = as_query_api(conn, "SELECT * FROM ops.public_coverage()")[0]
    # the window queries are exact on emptied tables (the test's transaction rolls back)
    conn.execute("DELETE FROM bronze.filings")
    conn.execute("DELETE FROM ops.filing_completeness")
    conn.execute(
        "INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at, payload,"
        " kafka_partition, kafka_offset, ingested_at) VALUES"
        # caught live, 30 s from acceptance to bronze; the daily-index row of the same
        # accession (midnight ET) must not count as its acceptance time
        " ('9100000001-26-000001', %(c)s, '8-K', now() - interval '1 hour',"
        "  '{\"source\": \"feed\"}', 0, 0, now() - interval '1 hour' + interval '30 seconds'),"
        " ('9100000001-26-000001', %(w)s, '8-K', now() - interval '1 day',"
        "  '{\"source\": \"daily-index\"}', 0, 1, now()),"
        # only the backfill had this one; the last is outside the 7-day window
        " ('9100000002-26-000001', %(w)s, '10-Q', now() - interval '2 days',"
        "  '{\"source\": \"daily-index\"}', 0, 2, now()),"
        " ('9100000003-26-000001', %(s)s, '8-K', now() - interval '8 days',"
        "  '{\"source\": \"feed\"}', 0, 3, now() - interval '8 days')",
        {"c": C, "w": W, "s": S})
    conn.execute(  # 173: what a day's checks found (the latest re-check finds them stored)
        "INSERT INTO ops.filing_completeness (day, indexed, missing, republished, found_missing,"
        " found_republished) VALUES"
        " ((now() AT TIME ZONE 'America/New_York')::date - 1, 100, 0, 0, 1, 2),"
        " ((now() AT TIME ZONE 'America/New_York')::date - 2, 50, 0, 0, 0, 0),"
        " ((now() AT TIME ZONE 'America/New_York')::date - 40, 9, 9, 9, 9, 9)")  # outside
    conn.execute("INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
                 " period_end, value, unit, value_source, source_tag, accession_no, filed,"
                 " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-04-01',"
                 " '2026-06-30', 1, 'USD', 'reported', 'us-gaap:Revenues',"
                 " '9100000001-26-000002', '2026-07-30', '{}', now())", (C,))
    conn.execute("INSERT INTO bronze.filing_documents (accession_no, cik, form, filed,"
                 " document_name, url, content_gzip, content_sha256, size_bytes) VALUES"
                 " ('9100000001-26-000002', %s, '10-Q', '2026-07-30', 'q.htm', 'https://x', '',"
                 " 'h', 0)", (C,))
    conn.execute("INSERT INTO ops.section_index (accession_no, company_id, form, filed, period,"
                 " sections_parsed_at, sections, passages) VALUES ('9100000001-26-000002', %s,"
                 " '10-Q', '2026-07-30', '2026-06-30', now(), 7, 30)", (C,))

    assert as_query_api(conn, "SELECT filings, via_feed, p50_seconds, p95_seconds"
                              " FROM ops.public_ingest()") == [(2, 1, 30.0, 30.0)]
    # 186: the live filing counts in EDGAR's listing hours when it was accepted in them (the
    # rule's own test is test_edgar_listing_hours)
    hours = conn.execute("SELECT ops.edgar_listing_hours(filed_at) FROM bronze.filings"
                         " WHERE accession_no = '9100000001-26-000001'"
                         " AND payload->>'source' = 'feed'").fetchone()[0]
    assert as_query_api(conn, "SELECT in_hours, in_hours_p50_seconds, in_hours_p95_seconds"
                              " FROM ops.public_ingest()") == [
        (1, 30.0, 30.0) if hours else (0, None, None)]
    assert as_query_api(conn, "SELECT days, indexed, missing, republished, days_with_missing"
                              " FROM ops.public_completeness()") == [(2, 150, 1, 2, 1)]
    coverage = as_query_api(conn, "SELECT * FROM ops.public_coverage()")[0]
    assert coverage[:4] == (before[0] + 1, before[1] + 1, before[2] + 1, before[3] + 7)
    # 023's eleven checks, 041's mistagged_fact and net_debt_gap, 072's tag_disagreement, 074's
    # statement_mismatch, 167's printed_mismatch, 200's segment_negative_quarter, 231's
    # segment_over_revenue and segment_high_quarter, 248's release_quarter, and the checks with
    # findings of two severities (outlier, sign_flip, annual_sum, and since 251 restatement and
    # impossible_value): one row each, by tier
    quality = as_query_api(conn, "SELECT check_name, severity, tier FROM ops.public_quality()")
    assert len(quality) == 25
    assert ("release_quarter", "warning", "warning") in quality
    assert ("restatement", "warning", "warning") in quality
    assert ("impossible_value", "warning", "warning") in quality
    assert ("segment_negative_quarter", "warning", "warning") in quality
    assert ("segment_over_revenue", "warning", "warning") in quality
    assert ("segment_high_quarter", "warning", "warning") in quality
    assert ("printed_mismatch", "warning", "warning") in quality
    assert ("statement_mismatch", "warning", "warning") in quality
    assert [t for _, _, t in quality] == sorted(
        (t for _, _, t in quality),
        key=["error", "warning", "kept_out", "coverage", "info"].index)
    assert ("mistagged_fact", "info", "kept_out") in quality
    assert ("series_gap", "info", "coverage") in quality
    # 182, 199, 210, 211
    assert len(as_query_api(conn, "SELECT * FROM ops.public_parser_quality()")) == 10

    body = client(conn).get("/v1/status/data").json()  # no token
    assert body["ingest"]["filings"] == 2 and body["ingest"]["live_pct"] == 50.0
    assert body["completeness"]["days_checked"] == 2
    assert {c["tier"] for c in body["quality"]["checks"]} == {
        "error", "warning", "kept_out", "coverage", "info"}
    assert {c["check"] for c in body["parser"]["checks"]} == {
        "invalid_key", "no_sections", "exhibit_unread", "missing_core_item", "missing_listed_item",
        "text_between", "figures_outside", "cover_only", "duplicate_section", "empty_section"}
    # 141: the public catalog's size, a count only, though query_api reads public_access only with
    # a user (Riley, test 10, finding 36: one company count everywhere)
    conn.execute("DELETE FROM authz.public_access")
    conn.execute("INSERT INTO authz.public_access (company_id, tier) VALUES (%s, 'financials'),"
                 " (%s, 'filings'), (%s, 'financials')", (C, C, W))
    assert client(conn).get("/v1/status/data").json()["coverage"]["catalog_companies"] == 2
    assert as_query_api(conn, "SELECT ops.public_catalog_size()") == [(2,)]
    # 076: the coverage sweep's counts (none before its first run), never a company
    assert body["gaps"]["kinds"] == [] or all(
        set(k) == {"kind", "reason", "companies"} for k in body["gaps"]["kinds"])
    for table in ("bronze.filings", "ops.filing_completeness", "ops.section_index"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                as_query_api(conn, f"SELECT 1 FROM {table} LIMIT 1")


def test_status_counts_companies_with_quarters_and_figures(conn):
    """174: hermes, 2026-12-03: 'with quarterly financials' counted 6,666 companies with any gold
    row (785 with annual figures only: 5,881), and 'companies checked' 8,136 checked companies
    (1,470 with no figures at all: 6,666)."""
    before = as_query_api(conn, "SELECT companies_with_financials FROM ops.public_coverage()")[0]
    checked = as_query_api(conn, "SELECT max(companies_checked) FROM ops.public_quality()")[0]
    for cid, start in ((W, None), (S, "2026-04-01")):  # W: a year's balance sheet only
        conn.execute("INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
                     " period_end, value, unit, value_source, source_tag, accession_no, filed,"
                     " source_accessions, ingested_at) VALUES (%s, %s, %s, '2026-06-30', 1, 'USD',"
                     " 'reported', 'us-gaap:Assets', 'x', '2026-07-30', '{}', now())",
                     (cid, "total_assets" if start is None else "revenue", start))
    run = conn.execute("INSERT INTO ops.quality_runs (companies, findings) VALUES (2, 0)"
                       " RETURNING run_id").fetchone()[0]
    for cid, figures in ((W, 0), (S, 40)):
        conn.execute("INSERT INTO ops.quality_companies (company_id, run_id, checked_at, errors,"
                     " warnings, figures) VALUES (%s, %s, now(), 0, 0, %s)"
                     " ON CONFLICT (company_id) DO UPDATE SET figures = EXCLUDED.figures",
                     (cid, run, figures))
    assert as_query_api(conn, "SELECT companies_with_financials FROM ops.public_coverage()")[0] \
        == (before[0] + 1,)
    assert as_query_api(conn, "SELECT max(companies_checked) FROM ops.public_quality()")[0] \
        == ((checked[0] or 0) + 1,)


def test_status_catch_splits_live_hourly_and_nightly(conn):
    """169: each filing of the last 7 days was caught live (any feed row), found by the hourly
    recheck (its lag exact: the feed's acceptance time) or only by the nightly daily-index
    check; seed rows are none of these. Counts only, as query_api, which can't read the rows."""
    conn.execute("DELETE FROM bronze.filings")
    conn.execute("DELETE FROM ops.filing_rechecks")
    feed, recheck = '{"source": "feed"}', '{"source": "recheck"}'
    conn.execute(
        "INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at, payload,"
        " kafka_partition, kafka_offset, ingested_at) VALUES"
        # live; the recheck found its issuer's line later, and it still counts live
        " ('9100000001-26-000001', %(c)s, '4', now() - interval '1 hour', %(f)s, 0, 0,"
        "  now() - interval '1 hour' + interval '30 seconds'),"
        " ('9100000001-26-000001', %(w)s, '4', now() - interval '1 hour', %(r)s, 0, 1,"
        "  now() - interval '20 minutes'),"
        # found only by the recheck, 20 and 50 minutes after EDGAR accepted them
        " ('9100000002-26-000001', %(c)s, '8-K', now() - interval '3 hours', %(r)s, 0, 2,"
        "  now() - interval '3 hours' + interval '20 minutes'),"
        " ('9100000003-26-000001', %(c)s, '8-K', now() - interval '5 hours', %(r)s, 0, 3,"
        "  now() - interval '5 hours' + interval '50 minutes'),"
        # only the nightly check had it; a history load's row is none of the three
        " ('9100000004-26-000001', %(w)s, '10-Q', now() - interval '2 days',"
        "  '{\"source\": \"daily-index\"}', 0, 4, now()),"
        " ('9100000005-26-000001', %(s)s, '10-K', now() - interval '3 days',"
        "  '{\"source\": \"seed\"}', 0, 5, now())",
        {"c": C, "w": W, "s": S, "f": feed, "r": recheck})
    conn.execute("INSERT INTO ops.filing_rechecks (checked_at, window_start, reached_back_to,"
                 " complete, pages, listed, missing, republished) VALUES (now(),"
                 " now() - interval '1 day', now() - interval '1 day', true, 80, 7000, 2, 3)")
    assert as_query_api(conn, "SELECT filings, via_feed, via_recheck, via_index,"
                              " recheck_p50_seconds, recheck_p95_seconds,"
                              " last_recheck_at IS NOT NULL FROM ops.public_catch()") == \
        [(5, 1, 2, 1, 2100.0, 2910.0, True)]
    ingest = client(conn).get("/v1/status/data").json()["ingest"]
    assert (ingest["via_feed"], ingest["via_recheck"], ingest["via_index"]) == (1, 2, 1)
    assert ingest["recheck_p50_seconds"] == 2100.0
    for table in ("bronze.filings", "ops.filing_rechecks"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                as_query_api(conn, f"SELECT 1 FROM {table} LIMIT 1")


def test_a_filing_index_period_on_the_filing_date_reads_as_unknown(conn):
    """NVIDIA's 2008 10-K: the SEC's index gives the filing date as the period. An 8-K's event can
    be the day it's filed, so only periodic reports lose it."""
    for accession, form, filed, period in (
            (f"{C}-08-000001", "10-K", "2008-03-21", "2008-03-21"),
            (f"{C}-08-000002", "10-Q", "2008-05-21", "2008-04-27"),
            (f"{C}-08-000003", "8-K", "2008-05-08", "2008-05-08")):
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                     " report_date) VALUES (%s, %s, %s, %s, %s)",
                     (accession, C, form, filed, period))
    rows = Store(OneConnection(conn)).filing_index(
        "t-nobody", [C], [], date(2008, 1, 1), date(2008, 12, 31), 10, 0, None)
    assert {r["form"]: r["period_of_report"] for r in rows} == {
        "10-K": None, "10-Q": date(2008, 4, 27), "8-K": date(2008, 5, 8)}


def test_a_filing_index_row_is_the_company_the_filing_is_about(conn):
    """219: EDGAR lists a 13G or a Form 4 under the holder and the company it is about (BlackRock's
    13G on Navient). With both in scope the row is the feed's Subject or Issuer; co-registrants
    (each a Filer) and daily-index rows (role Unknown) keep the lowest CIK."""
    filings = [  # accession, form, (cik, role) for each company it names
        ("9100000001-26-000101", "SCHEDULE 13G", ((C, "Filed by"), (W, "Subject"))),
        ("9100000001-26-000102", "4", ((C, "Reporting"), (W, "Issuer"))),
        ("9100000001-26-000103", "10-K", ((C, "Filer"), (W, "Filer"))),
        ("9100000001-26-000104", "SCHEDULE 13G", ((C, "Unknown"), (W, "Unknown"))),
    ]
    offset = 0
    for accession, form, rows in filings:
        for cik, role in rows:
            source = "daily-index" if role == "Unknown" else "feed"
            offset += 1
            conn.execute("INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at,"
                         " payload, kafka_partition, kafka_offset) VALUES (%s, %s, %s,"
                         " '2026-11-04T15:00:00Z', %s, 0, %s)",
                         (accession, cik, form,
                          f'{{"role": "{role}", "source": "{source}"}}', offset))
    rows = Store(OneConnection(conn)).filing_index(
        "t-nobody", [C, W], [], date(2026, 11, 1), date(2026, 11, 30), 10, 0, None)
    assert {r["accession_no"]: r["company_id"] for r in rows} == {
        "9100000001-26-000101": W, "9100000001-26-000102": W,
        "9100000001-26-000103": C, "9100000001-26-000104": C}


def test_a_combined_reports_company_is_the_one_asked_about(conn):
    """Southern Co's 10-Q is filed under Georgia Power (a lower CIK) too: the recap's company is
    the one named, else the one whose CIK starts the accession number (the parent files its own),
    else the lowest CIK; a company the filing isn't under finds nothing."""
    for accession in (f"{W}-26-000201", "0001193125-26-000202"):  # W's own; a filing agent's
        for cik in (C, W):
            conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                         " filing_date, report_date) VALUES (%s, %s, '10-Q', '2026-11-04',"
                         " '2026-09-30')", (accession, cik))
    store = Store(OneConnection(conn))
    assert store.filing("t-nobody", f"{W}-26-000201")["company_id"] == W
    assert store.filing("t-nobody", f"{W}-26-000201", C)["company_id"] == C
    assert store.filing("t-nobody", "0001193125-26-000202")["company_id"] == C
    assert store.filing("t-nobody", "0001193125-26-000202", W)["company_id"] == W
    assert store.filing("t-nobody", f"{W}-26-000201", S) is None


def test_edgar_listing_hours(conn):
    """186: weekdays 06:00 to before 17:30 New York time, when EDGAR lists a filing as it accepts
    it, in winter (EST) and summer (EDT)."""
    cases = {
        "2026-12-02 11:00Z": True,      # Wednesday 06:00 EST
        "2026-12-02 10:59Z": False,     # 05:59
        "2026-12-02 22:29:59Z": True,   # 17:29:59
        "2026-12-02 22:30Z": False,     # 17:30: EDGAR lists it the next business morning
        "2026-12-05 15:00Z": False,     # Saturday 10:00
        "2026-07-01 10:00Z": True,      # Wednesday 06:00 EDT
        "2026-07-01 21:30Z": False,     # 17:30 EDT
    }
    got = {at: conn.execute("SELECT ops.edgar_listing_hours(%s::timestamptz)", (at,)).fetchone()[0]
           for at in cases}
    assert got == cases
