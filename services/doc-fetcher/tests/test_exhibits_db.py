"""The exhibits back-fill (doc_fetcher.exhibits) against Postgres, with real index pages recorded
on 2026-12-03 served by a fake SEC: Target's earnings 8-K, whose release is typed plain "EX-99",
IBM's 10-K, whose statements are in its EX-13, and TransCanada PipeLines' 40-F, whose annual
report is EX-13.1 to 13.3; and (2026-12-06) Elbit Systems' Q3 2026 6-K, whose release is typed
EX-1, with its cover as hermes stores it. Skipped unless TEST_DATABASE_URL is set;
every test is rolled back."""

import gzip
import os
from datetime import date
from pathlib import Path

import httpx
import pytest

from doc_fetcher import exhibits
from doc_fetcher.db import filings_linking_exhibits, filings_without_exhibits, queue_parse

psycopg = pytest.importorskip("psycopg")
from psycopg.types.json import Jsonb  # noqa: E402

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

FIXTURES = Path(__file__).parent / "fixtures"
TARGET, IBM = "0000027419", "0000051143"
TGT_8K, TGT_OLD, TGT_OFFICER = "0000027419-26-000051", "0000027419-15-000001", "tx-officer"
IBM_10K = "0000051143-26-000010"
TRP, TRP_40F, TRP_OLD = "0000099070", "0001232384-26-000015", "trp-old"
ESLT, ESLT_6K, ESLT_NOTICE = "0001027664", "0001027664-26-000025", "eslt-notice"
INDEXES = {TGT_8K: "tgt-8-K-index-ex99.htm", IBM_10K: "ibm-10-K-index-ex13.htm",
           TRP_40F: "forty-f/trp-40-F-index.htm", ESLT_6K: "six-k/elbit-6-K-index.htm"}


def document(conn, acc, cik, form, filed, items=None):
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes) VALUES (%s, %s, %s, %s, 'd.htm', 'u',"
        " '\\x00', 'x', 1)", (acc, cik, form, filed))
    conn.execute(
        "INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
        " primary_document, items) VALUES (%s, %s, %s, %s, 'd.htm', %s)",
        (acc, cik, form, filed, items))


@pytest.fixture
def conn():
    with psycopg.connect(DSN, autocommit=True) as c, c.transaction(force_rollback=True):
        for cid, name in ((TARGET, "TARGET CORP"), (IBM, "INTERNATIONAL BUSINESS MACHINES")):
            c.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked)"
                      " VALUES (%s, %s, %s, false)", (cid, name, cid))
            c.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                      (cid, cid))
        document(c, TGT_8K, TARGET, "8-K", date(2026, 11, 18), "2.02,9.01")
        document(c, TGT_OLD, TARGET, "8-K", date(2015, 2, 25), "2.02,9.01")
        document(c, TGT_OFFICER, TARGET, "8-K", date(2026, 6, 1), "5.02")
        document(c, IBM_10K, IBM, "10-K", date(2026, 2, 24))
        c.execute("INSERT INTO ops.coverage (company_id, kind, cause, reason, detail)"
                  " VALUES (%s, 'statements_exhibit', 'ex13', 'fixable', %s)",
                  (IBM, Jsonb({"accession_no": IBM_10K})))
        yield c


def sec() -> httpx.Client:
    """EDGAR as recorded: each filing's index page, and a body for every document it links."""
    def respond(request: httpx.Request) -> httpx.Response:
        for acc, name in INDEXES.items():
            if request.url.path.endswith(f"{acc}-index.htm"):
                return httpx.Response(200, content=(FIXTURES / name).read_bytes())
        return httpx.Response(200, content=b"<html>exhibit</html>")
    return httpx.Client(transport=httpx.MockTransport(respond))


def pending(conn, form, **kw):
    return [r[0] for r in filings_without_exhibits(conn, form, **kw)
            if r[0] in (TGT_8K, TGT_OLD, TGT_OFFICER, IBM_10K, TRP_40F, TRP_OLD)]


def test_selects_by_items_date_and_coverage(conn):
    assert pending(conn, "8-K") == [TGT_OLD, TGT_OFFICER, TGT_8K]
    assert pending(conn, "8-K", items=["2.02"]) == [TGT_OLD, TGT_8K]
    assert pending(conn, "8-K", items=["2.02"], since=date(2016, 1, 1)) == [TGT_8K]
    assert pending(conn, "10-K", coverage=True) == [IBM_10K]


def test_a_plain_ex99_release_is_stored_and_the_8k_parsed_again(conn):
    filings, stored = exhibits.backfill(conn, sec(), [(TGT_8K, TARGET, "8-K")])
    assert (filings, stored) == (1, 1)
    assert conn.execute("SELECT exhibit_type, document_name FROM bronze.filing_exhibits"
                        " WHERE accession_no = %s", (TGT_8K,)).fetchall() == [
        ("EX-99", "a2026q3ex-99.htm")]
    # queued for documents.backfill: a done crawl target nothing has published yet
    assert conn.execute("SELECT status, published_at, company_id FROM ops.doc_crawl_targets"
                        " WHERE accession_no = %s", (TGT_8K,)).fetchone() == (
        "done", None, TARGET)
    assert pending(conn, "8-K", items=["2.02"], since=date(2016, 1, 1)) == []


def test_ibms_annual_report_is_stored(conn):
    assert exhibits.backfill(conn, sec(), [(IBM_10K, IBM, "10-K")]) == (1, 1)
    assert conn.execute("SELECT exhibit_type FROM bronze.filing_exhibits WHERE accession_no = %s",
                        (IBM_10K,)).fetchall() == [("EX-13",)]


def test_a_40f_stored_as_its_cover_gains_its_annual_report(conn):
    """211: TransCanada PipeLines' 40-F (0001232384-26-000015) was stored with its code of ethics
    (EX-99.1) alone; its annual information form, MD&A and statements are EX-13.1 to 13.3. A
    cover_only finding selects it, exhibit or not (--cover-only); the back-fill stores the three
    beside the one it had and queues the 40-F for re-parsing."""
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked)"
                 " VALUES (%s, 'TRANSCANADA PIPELINES LTD', %s, false)", (TRP, TRP))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)", (TRP, TRP))
    document(conn, TRP_40F, TRP, "40-F", date(2026, 2, 13))
    document(conn, TRP_OLD, TRP, "40-F", date(2016, 2, 12))
    conn.execute(
        "INSERT INTO bronze.filing_exhibits (accession_no, exhibit_type, description,"
        " document_name, url, content_gzip, content_sha256, size_bytes) VALUES (%s, 'EX-99.1',"
        " 'CODE OF BUSINESS ETHICS POLICY, AS AMENDED', 'exhibit_991xtcextcpl-jul.htm', 'u',"
        " '\\x00', 'x', 1)", (TRP_40F,))
    conn.execute("INSERT INTO ops.section_findings (accession_no, check_name, severity, detail)"
                 " VALUES (%s, 'cover_only', 'warning', '{}')", (TRP_40F,))
    assert pending(conn, "40-F", cover_only=True) == [TRP_40F]
    assert pending(conn, "40-F") == [TRP_OLD]  # the one with no exhibit at all
    assert exhibits.backfill(conn, sec(), [(TRP_40F, TRP, "40-F")]) == (1, 4)
    assert conn.execute("SELECT exhibit_type, document_name FROM bronze.filing_exhibits"
                        " WHERE accession_no = %s ORDER BY 1", (TRP_40F,)).fetchall() == [
        ("EX-13.1", "a12312025tceaifenglish.htm"), ("EX-13.2", "trp-12312025xmda.htm"),
        ("EX-13.3", "trp-20251231_d2.htm"), ("EX-99.1", "exhibit_991xtcextcpl-jul.htm")]
    assert conn.execute("SELECT status, published_at FROM ops.doc_crawl_targets"
                        " WHERE accession_no = %s", (TRP_40F,)).fetchone() == ("done", None)


def test_a_6k_stored_as_its_cover_gains_the_release_it_links(conn):
    """176: Elbit's Q3 2026 6-K was stored as its cover, which links esltq320266k.htm, its release
    typed EX-1. --linked selects it (a cover linking nothing is not), and the back-fill stores the
    release and queues the 6-K for re-parsing."""
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked)"
                 " VALUES (%s, 'ELBIT SYSTEMS LTD', %s, false)", (ESLT, ESLT))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                 (ESLT, ESLT))
    cover = (FIXTURES / "six-k" / "elbit-6-K-cover.htm").read_bytes()
    for acc, name, content in ((ESLT_6K, "coveresltq320266k.htm", cover),
                               (ESLT_NOTICE, "notice.htm", b"<html>Notice of call</html>")):
        conn.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes) VALUES (%s, %s, '6-K', '2026-11-17',"
            " %s, 'u', %s, 'x', %s)", (acc, ESLT, name, gzip.compress(content), len(content)))
    linked = [r for r in filings_linking_exhibits(conn, "6-K") if r[1] == ESLT]
    assert linked == [(ESLT_6K, ESLT, "6-K")]
    # a document a query (each above the cap), read as binary: the same answer
    assert [r for r in filings_linking_exhibits(conn, "6-K", batch_bytes=1)
            if r[1] == ESLT] == linked
    assert exhibits.backfill(conn, sec(), linked) == (1, 1)
    assert conn.execute("SELECT exhibit_type, document_name FROM bronze.filing_exhibits"
                        " WHERE accession_no = %s", (ESLT_6K,)).fetchall() == [
        ("EX-1", "esltq320266k.htm")]
    assert conn.execute("SELECT status, published_at FROM ops.doc_crawl_targets"
                        " WHERE accession_no = %s", (ESLT_6K,)).fetchone() == ("done", None)
    assert [r for r in filings_linking_exhibits(conn, "6-K") if r[1] == ESLT] == []


def test_queue_parse_republishes_a_published_target_and_leaves_a_pending_one(conn):
    conn.execute(
        "INSERT INTO ops.doc_crawl_targets (accession_no, cik, company_id, form, filing_date,"
        " priority, status, published_at) VALUES (%s, %s, %s, '8-K', '2026-11-18', 1, 'done',"
        " now()), (%s, %s, %s, '8-K', '2026-06-01', 1, 'pending', NULL)",
        (TGT_8K, TARGET, TARGET, TGT_OFFICER, TARGET, TARGET))
    queue_parse(conn, TGT_8K)
    queue_parse(conn, TGT_OFFICER)
    rows = {r[0]: r[1:] for r in conn.execute(
        "SELECT accession_no, status, published_at IS NULL FROM ops.doc_crawl_targets"
        " WHERE accession_no IN (%s, %s)", (TGT_8K, TGT_OFFICER))}
    assert rows == {TGT_8K: ("done", True), TGT_OFFICER: ("pending", True)}


def test_an_index_that_fails_stores_nothing(conn):
    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    assert exhibits.backfill(conn, failing, [(TGT_8K, TARGET, "8-K")]) == (0, 0)
    assert conn.execute("SELECT count(*) FROM ops.doc_crawl_targets WHERE accession_no = %s",
                        (TGT_8K,)).fetchone() == (0,)
