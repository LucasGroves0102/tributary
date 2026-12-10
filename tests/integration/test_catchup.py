"""The catch-up's state and status (migration 071). The workers have their own tests
(services/parser/tests/test_catchup_db.py, services/facts-fetcher/tests/test_catchup_db.py).
Skipped unless TEST_DATABASE_URL is set; every test is rolled back."""

import os
import re
from datetime import timedelta
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("TRUNCATE ops.catchup_runs")
        c.execute("UPDATE ops.catchup SET paused = false, version = NULL, started_at = NULL")
        yield c


def run(conn, kind, hours_ago, behind, done, version="9", in_flight=0, failed=0):
    conn.execute("INSERT INTO ops.catchup_runs (kind, run_at, version, behind, in_flight, failed,"
                 " done) VALUES (%s, now() - %s * interval '1 hour', %s, %s, %s, %s, %s)",
                 (kind, hours_ago, version, behind, in_flight, failed, done))


def status(conn, kind):
    return conn.execute(
        "SELECT behind, in_flight, done_last_day, eta, progress_at, measured_at"
        " FROM ops.catchup_status WHERE kind = %s", (kind,)).fetchone()


def test_versions_live_with_their_rules():
    with psycopg.connect(DSN) as c:
        # 072 bumped both company checks (the catch-up re-checks every company) and added
        # the parser-output checks, per document; 074 the statement reconciliation; 077 gold's
        # net income rules, 080 its revenue industry tags, 155 its debt, citations and gross
        # profit (every company rebuilt), 165 a results release's figures (scoped: the companies
        # whose releases are read), 172 fiscal Q4 and the year on the year's basis, 176 share
        # counts' scale and EPS growth, 177 merger statements and sub-lines, 179 net interest
        # income's 2024 tag, 184 a nil share count beside a count, 193 CET1 ratios, 194 a cash
        # total with disposal groups, 198 equity off a balance sheet, other companies' 8-Ks and
        # mis-dated quarters, 209 a count of 0 for a day with shares weighted, 214 an acquired
        # company's statements in an 8-K, 215 shells' balance sheets, years under quarters'
        # dates and parts of revenue, 217 two companies' industry revenue tags, 221 a fiscal Q4
        # on its nine months' basis and the year as stated, 222 a figure under two tags 1,000
        # times apart, 224 a report in the wrong scale, 225 a line that can't be negative read
        # negative beside its positive twin (every company, paused below), 238 a release figure
        # naming no currency only beside a report in it, 239 no fiscal Q4 from a year and a
        # release's nine months on another basis, 240 no release net income on another basis
        # than the years where non-controlling interests are material (all three scoped:
        # companies outside their sets stamped as built), 241 a fiscal Q4 from three quarters on
        # the year as filed beside them (every company), 243 no figure from two filings in a
        # hyperinflationary currency's units (scoped like 240), 244 no fiscal Q4 across a year
        # changed after its release (scoped like 239), 245 no figure beside a twin of the other
        # sign that its own filing contradicts (every company), 246 an IFRS filing's us-gaap
        # note line ranked last and no net income quarter across bases (every company), 247 a year
        # re-presented under another tag keeping its first versions (every company), 253 a release
        # filed with other registrants read only within one reporting group (every company), 254 no
        # balance sheet dated days after a quarter end (every company), 255 no margin on a line and
        # revenue on two bases and no TTM sum across a recast (every company), 257 no total equity
        # with material noncontrolling interests as stockholders' equity (every company), 263 a
        # 10-Q's balance sheet figure copied under another day ranked after that day's own
        # (every company; the check stays 257's), 264 a fiscal Q4's nine months where a later
        # filing recast them again (every company), 265 a report filed before a change in shell
        # company status ranked after a later filing's figure (every company; the check stays
        # 264's); 095 the
        # parser-output checks' keys for 20-F, 40-F and 6-K (every document re-checked); 167 the
        # printed_mismatch finding, 178 the statement check's spans, 181 annual_sum's served
        # quarters, 191 EPS signs, debt above liabilities and scale dips, 193 CET1 thresholds, 194
        # cash below cash, 195 EPS scales, 196 a quarter missing after two, 203 the newest quarter's
        # scale, EPS pairs and gross profit, 226 every negative quarter of a line that can't be
        # negative (every company re-checked); 200 the negative segment
        # quarter, 231 a segment above revenue and a derived one far above its others (every
        # company re-checked, not paused), 239 a release_basis gap, 240 a release_net_income gap
        # (each scoped like its rules); 241 changes gold's rules only (the check stays 240's);
        # 243 a measuring_unit gap and restatements' measuring_unit, 244 a release_basis gap's
        # year_change (each scoped like its rules), 245 a sign_slip gap (every company), 247
        # the release-basis version across tags and annual_sum's restated year (every company), 248
        # a derived quarter its results release prints otherwise (every company re-checked),
        # 251 a scale restatement the series shows and a quarter derived across one, income tax its
        # quarter's arithmetic denies, EPS above net income per share, EPS a thousandth of net
        # income per share, operating income above revenue, a sign restatement its quarter denies
        # (every company re-checked), 253 the income checks and release_quarter on the releases
        # gold.release_owners gives the company, 255 a line on another basis than its revenue
        # (every company re-checked), 257 a balance sheet date whose equity gold leaves out for
        # its noncontrolling interests (every company re-checked), 264 a recast_nine_months gap
        # (every company re-checked), 272 a mistagged figure, debt_scale and sign_cos read through
        # the tag's every-company row and the company's own only (every company re-checked; gold's
        # rules stay 264's)
        assert c.execute("SELECT gold.rules_version(), ops.check_financials_version(),"
                         " ops.check_segments_version(), ops.check_sections_version()"
                         ).fetchone() == (265, 272, 231, 95)
        assert c.execute("SELECT kind, baseline FROM ops.catchup WHERE baseline IS NOT NULL"
                         " ORDER BY 1").fetchall() == [
            ("check_financials", 57), ("check_segments", 70), ("gold", 64),
            ("known", 0)]  # 086: no company has a history at the deploy
        # 071 ships the parser kind paused (the owner's call), and 166 pauses it again (version
        # 9's re-parse waits for the owner's OK of its budget, 185 version 10's, 228 version
        # 11's); 172, 176, 177, 179, 184, 193, 194, 198, 209, 214, 215, 217, 221, 222, 224 and
        # 225 pause gold and known, 178, 181, 191, 193-196, 203 and 226 check_financials (every
        # company's rebuild, history replay and re-check wait for the same OK); 216 releases (164
        # 6-Ks re-read), and 237 and 252 again (releases-3's and releases-4's re-reads of every
        # stored 6-K); every other kind running
        assert c.execute("SELECT kind FROM ops.catchup WHERE paused ORDER BY 1").fetchall() == [
            ("check_financials",), ("gold",), ("known",), ("parser",), ("releases",)]
        assert c.execute("SELECT ops.parser_version_number('rust-7'),"
                         " ops.parser_version_number('python-12'),"
                         " ops.parser_version_number('odd')").fetchone() == (7, 12, 0)


def test_status_reads_the_latest_run_the_last_days_pace_and_eta(conn):
    conn.execute("SELECT * FROM ops.catchup_begin('gold', '9')")
    conn.execute("UPDATE ops.catchup SET started_at = now() - interval '2 days'"
                 " WHERE kind = 'gold'")
    run(conn, "gold", 30, behind=500, done=100)  # over a day ago: not in the pace
    run(conn, "gold", 20, behind=400, done=100)
    run(conn, "gold", 2, behind=300, done=100)
    behind, in_flight, done, eta, progress, measured = status(conn, "gold")
    assert (behind, in_flight, done) == (300, 0, 200)
    assert eta == timedelta(days=1.5)  # 300 left at 200 a day
    assert progress == measured  # the latest run did something


def test_a_kind_that_stops_moving_keeps_its_last_progress(conn):
    conn.execute("SELECT * FROM ops.catchup_begin('parser', '7')")
    conn.execute("UPDATE ops.catchup SET started_at = now() - interval '3 days'"
                 " WHERE kind = 'parser'")
    run(conn, "parser", 50, behind=1000, done=3000, version="7")
    run(conn, "parser", 1, behind=1000, done=0, version="7", in_flight=2000)
    behind, in_flight, done, eta, progress, _ = status(conn, "parser")
    assert (behind, in_flight, done, eta) == (1000, 2000, 0, None)
    assert conn.execute("SELECT now() - interval '50 hours' = %s", (progress,)).fetchone()[0]


def test_a_new_version_restarts_the_clock(conn):
    first = conn.execute("SELECT started_at FROM ops.catchup_begin('passages', 'a')").fetchone()
    same = conn.execute("SELECT started_at FROM ops.catchup_begin('passages', 'a')").fetchone()
    new = conn.execute("SELECT started_at FROM ops.catchup_begin('passages', 'b')").fetchone()
    assert first == same and new[0] > first[0]


def test_nothing_behind_reads_done(conn):
    run(conn, "diffs", 1, behind=0, done=0)
    assert status(conn, "diffs")[3] == timedelta(0)


def test_state_tells_paused_from_stalled(conn):
    for kind in ("parser", "gold"):
        conn.execute("SELECT * FROM ops.catchup_begin(%s, '9')", (kind,))
    conn.execute("UPDATE ops.catchup SET started_at = now() - interval '3 days'"
                 " WHERE kind IN ('parser', 'gold')")
    run(conn, "parser", 1, behind=500, done=0)  # no progress for days...
    run(conn, "gold", 1, behind=500, done=0)
    conn.execute("UPDATE ops.catchup SET paused = (kind = 'parser')")
    states = dict(conn.execute("SELECT kind, state FROM ops.catchup_status"))
    assert states["parser"] == "paused"  # ... but paused by hand: not stalled
    assert states["gold"] == "stalled"
    assert states["diffs"] == "current"
    run(conn, "gold", 0, behind=499, done=1)
    assert dict(conn.execute("SELECT kind, state FROM ops.catchup_status"))["gold"] == \
        "catching_up"


def test_ops_reader_sees_the_status_only(conn):
    run(conn, "gold", 1, behind=3, done=1)
    conn.execute("SET LOCAL ROLE ops_reader")
    assert conn.execute("SELECT count(*) FROM ops.catchup_status").fetchone() == (11,)
    for table in ("ops.catchup", "ops.catchup_runs", "ops.company_builds"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute(f"SELECT 1 FROM {table} LIMIT 1")


def test_the_exporter_query_runs_as_ops_reader(conn):
    yaml = pytest.importorskip("yaml")
    path = (Path(__file__).parents[2] / "deploy" / "helm" / "monitoring" / "files"
            / "ops-exporter-queries.yaml")
    query = yaml.safe_load(path.read_text())["tributary_catchup"]["query"]
    run(conn, "gold", 1, behind=3, done=1)
    conn.execute("SET LOCAL ROLE ops_reader")
    rows = {r[0]: r[1:] for r in conn.execute(query)}
    assert set(rows) == {"parser", "passages", "diffs", "gold", "check_financials",
                         "check_segments", "check_sections", "statements", "known", "releases",
                         "gate"}
    assert rows["gold"][:5] == (3, 0, 0, 1, 0)
    assert rows["parser"][4] == 0  # the fixture unpaused it; paused = 1 keeps the alert quiet
    assert all(v is not None for r in rows.values() for v in r)


# ops.company_backlog (271: 253's set, faster). Made-up companies: A files under its second CIK.
A, A2, B, C, D, E, F, G, H = (f"99000271{i:02d}" for i in range(9))
OTHER = "9900027199"  # a co-registrant that is no company of ours: releases stored under it
BACKLOG_IDS = [A, B, C, D, E, F, G, H]
KINDS = ("check_segments", "check_financials", "gold", "known")  # catchup.KINDS


def backlog_253(conn) -> None:
    """253's ops.company_backlog as pg_temp.company_backlog_253 (its NOT IN calling itself)."""
    sql = (Path(__file__).parents[2] / "db" / "migrations" / "253_release_owners.sql").read_text()
    body = re.search(r"^CREATE OR REPLACE FUNCTION ops\.company_backlog\(.*?^\$\$;\n", sql,
                     re.M | re.S).group(0)
    body = body.replace("FUNCTION ops.company_backlog(", "FUNCTION pg_temp.company_backlog_253(")
    assert body.count("ops.company_backlog('gold')") == 1
    conn.execute(body.replace("ops.company_backlog('gold')", "pg_temp.company_backlog_253('gold')"))


def backlog(conn, kind: str, function: str = "ops.company_backlog") -> set[tuple]:
    return set(conn.execute(f"SELECT company_id, built_at, failed FROM {function}(%s)"
                            " WHERE company_id = ANY(%s)", (kind, BACKLOG_IDS)))


@pytest.fixture
def builds(conn):
    """Each company built and checked at today's versions (stamps: the transaction's now())."""
    for company in BACKLOG_IDS:
        conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked)"
                     " VALUES (%s, %s, %s, true)", (company, company, company))
        conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                     (company, company))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)", (A2, A))
    for kind in KINDS:
        conn.execute("SELECT ops.stamp_builds(%s, %s, ops.company_rule_version(%s))",
                     (kind, [c for c in BACKLOG_IDS if c != H], kind))
    conn.execute("INSERT INTO gold.known_companies (company_id, dates, facts, ids, replayed_at)"
                 " SELECT c, '{}', '{}', '{}', now() FROM unnest(%s::text[]) c",
                 ([A, C, D, E, F, H],))
    return conn


def release(conn, n: int, stored: str, filers: list[tuple], after: bool = True) -> str:
    """A 6-K read stored under `stored`; filers (cik, form, feed form or None)."""
    acc = f"9900027199-26-{n:06d}"
    conn.execute("INSERT INTO silver.release_reads (accession_no, cik, form, period, filed,"
                 " reader, figures, read_at) VALUES (%s, %s, '6-K', '2026-09-30', '2026-11-02',"
                 " 'releases-4', 1, now() + %s * interval '1 hour')",
                 (acc, stored, 1 if after else -1))
    for cik, form, feed in filers:
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                     " filing_date) VALUES (%s, %s, %s, '2026-11-02')", (acc, cik, form))
        if feed:
            conn.execute("INSERT INTO bronze.filings (accession_no, cik, form_type, filed_at,"
                         " payload, kafka_partition, kafka_offset) VALUES (%s, %s, %s,"
                         " '2026-11-02 12:00+00', '{}', 0, %s)", (acc, cik, feed, n))
    return acc


def test_a_release_filed_with_other_registrants_makes_each_filers_gold_due(builds):
    """253: a release stored under a co-registrant's CIK makes a company's gold due when one of its
    CIKs filed it as a 6-K and the read is after its build. The filers as silver.filings gives
    them: the feed's row, else the submissions' (271 reads the bronze tables by accession)."""
    conn = builds
    assert backlog(conn, "gold") == {(H, None, False)}  # never built
    release(conn, 1, OTHER, [(OTHER, "6-K", "6-K"), (A2, "6-K", None)])  # A's second CIK
    release(conn, 2, OTHER, [(B, "6-K/A", "6-K/A")])  # the feed's row, and the submissions'
    release(conn, 3, OTHER, [(C, "6-K", "SC 13G")])  # the feed's form is the filing's
    release(conn, 4, OTHER, [(D, "425", None)])  # not a 6-K of D's
    release(conn, 5, OTHER, [(E, "6-K", None)], after=False)  # read before E's build
    release(conn, 6, F, [])  # 165: stored under F's own CIK
    assert {r[0] for r in backlog(conn, "gold")} == {A, B, F, H}


def test_271_backlog_is_253s_for_every_kind(builds):
    """271 replaced 253's ops.company_backlog for speed only: the same rows for every kind the
    catch-up runs, each clause hit (074, 165, 167, 232, 253, 086 and the NOT IN on gold)."""
    conn = builds
    backlog_253(conn)
    release(conn, 1, OTHER, [(A2, "6-K", None)])
    release(conn, 2, OTHER, [(B, "6-K/A", "6-K/A")])
    release(conn, 3, OTHER, [(C, "6-K", "SC 13G")])
    release(conn, 4, OTHER, [(D, "425", None)])
    release(conn, 5, OTHER, [(E, "6-K", None)], after=False)
    release(conn, 6, F, [])
    # G's gold rebuild raised at today's version: due, failed, so its check and history aren't
    # held back by it
    version = conn.execute("SELECT gold.rules_version()").fetchone()[0]
    conn.execute("UPDATE ops.company_builds SET version = %s - 1 WHERE kind = 'gold'"
                 " AND company_id = %s", (version, G))
    conn.execute("SELECT ops.build_failed('gold', %s, %s, 'test')", (G, version))
    # 074 (A's waits for its gold, E's doesn't), 167 (D's gate)
    for acc, cik in (("9900027199-26-000101", A), ("9900027199-26-000105", E)):
        conn.execute("INSERT INTO silver.statement_reads (accession_no, cik, form, period, filed,"
                     " reader, lines, read_at) VALUES (%s, %s, '10-Q', '2026-09-30',"
                     " '2026-11-02', 'statements-1', 1, now() + interval '1 hour')", (acc, cik))
    conn.execute("INSERT INTO bronze.filing_documents (accession_no, cik, form, filed,"
                 " document_name, url, content_gzip, content_sha256, size_bytes)"
                 " VALUES ('9900027199-26-000104', %s, '10-Q', '2026-11-02', 'q.htm', 'u',"
                 " '\\x00', 'x', 1)", (D,))
    conn.execute("INSERT INTO silver.fact_gates (accession_no, cik, parser, parser_version,"
                 " printed_at, gate_version, gated_at, facts, agrees, disagrees, not_located,"
                 " not_applicable, lines) VALUES ('9900027199-26-000104', %s, 'rust', 'rust-9',"
                 " now(), 167, now() + interval '1 hour', 1, 1, 0, 0, 0, '[]')", (D,))
    # 232: F's gold built after its segments were checked
    conn.execute("UPDATE ops.company_builds SET built_at = built_at - interval '1 hour'"
                 " WHERE kind = 'check_segments' AND company_id = %s", (F,))
    conn.execute(
        "INSERT INTO gold.segment_financials (company_id, span, axis, member, member_label,"
        " member_aliases, metric, period_start, period_end, value, unit, value_source,"
        " source_tag, axis_qname, accession_no, filer_cik, form, filed, source_accessions,"
        " ingested_at) VALUES (%s, 'quarter', 'business_segment', 'f:AMember', 'A', '{}',"
        " 'revenue', '2026-07-01', '2026-09-30', 1, 'USD', 'reported', 'us-gaap:Revenues',"
        " 'us-gaap:StatementBusinessSegmentsAxis', 'acc', %s, '10-Q', '2026-11-02',"
        " ARRAY['acc'], now())", (F, F))
    due = {}
    for kind in KINDS:
        rows = backlog(conn, kind)
        assert rows == backlog(conn, kind, "pg_temp.company_backlog_253"), kind
        due[kind] = {r[0] for r in rows}
    assert due == {"gold": {A, B, F, G, H}, "check_financials": {D, E},
                   "known": {G},  # B's history waits for its gold, H's too; G's failed
                   "check_segments": {F, H}}  # H never checked
    assert {r[0] for r in backlog(conn, "gold") if r[2]} == {G}
