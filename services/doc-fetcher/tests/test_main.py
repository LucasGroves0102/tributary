"""The live consumer's coverage (H10): tracked companies, then every operating company's new
filings from the feed, 8-Ks filtered by item from the index page. And a filing is stored whole or
not at all, its event owed until Kafka confirms it (review B2)."""

import contextlib
import gzip
import json
import os
from pathlib import Path

import httpx
import pytest

from doc_fetcher import crawl_db, db
from doc_fetcher.index import EXHIBITS, parse_items
from doc_fetcher.main import (
    FORMS,
    MATERIAL_8K_ITEMS,
    Config,
    Coverage,
    fetch_live,
    handle,
    sweep,
)
from doc_fetcher.retry import Retries

FIXTURES = Path(__file__).parent / "fixtures"
INDEX_8K = (FIXTURES / "nvda-8-K-index.htm").read_bytes()
NVDA = "0001045810"
OTHER = "0000320193"


def event(cik: str = NVDA, form: str = "8-K", **extra) -> dict:
    return {"accession_no": "0001045810-26-000073", "cik": cik, "form_type": form,
            "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000073/"
                   "0001045810-26-000073-index.htm", **extra}


def test_items_from_8k_index():
    assert parse_items(INDEX_8K) == {"2.02", "9.01"}
    assert parse_items((FIXTURES / "nvda-10-K-index.htm").read_bytes()) == frozenset()


def test_scope_tracked_takes_every_source():
    cov = Coverage(tracked=frozenset({NVDA}), operating=frozenset({NVDA, OTHER}))
    assert cov.scope(event(source="seed")) == "all"
    assert cov.scope(event(source="daily-index")) == "all"
    assert cov.scope(event(form="4")) is None


def test_scope_operating_takes_the_live_feed_only():
    cov = Coverage(tracked=frozenset(), operating=frozenset({OTHER}))
    assert cov.scope(event(cik=OTHER, form="10-Q")) == "live"           # no source: the feed
    assert cov.scope(event(cik=OTHER, form="10-K", source="feed")) == "live"
    # the hourly recheck's: a feed entry the poller missed, found within the hour
    assert cov.scope(event(cik=OTHER, form="10-Q", source="recheck")) == "live"
    assert cov.scope(event(cik=OTHER, form="10-Q", source="daily-index")) is None  # the crawl's
    assert cov.scope(event(cik=OTHER, form="10-K/A")) is None
    assert cov.scope(event(cik="0000000001", form="10-Q")) is None      # not an operating company


def test_config_from_env():
    assert Config.from_env({}) == Config(True, frozenset(MATERIAL_8K_ITEMS))
    assert Config.from_env({"FETCH_OPERATING": "false"}).operating is False
    assert Config.from_env({"FETCH_8K_ITEMS": "all"}).eight_k_items is None
    assert Config.from_env({"FETCH_8K_ITEMS": "2.02, 7.01"}).eight_k_items == {"2.02", "7.01"}


class FakeResult:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConn:
    """Records each statement as "VERB table", and whether it ran inside a transaction; answers
    ops.results_release (migration 095's 6-K rule, tested in test_crawl_db) with `results` and
    ops.results_cover (183's rule D, test_covers) with `cover`; keeps the rule D answers written
    to ops.cover_checks (235) in `checked`."""

    def __init__(self, results: bool = False, cover: bool = False):
        self.statements: list[str] = []
        self.in_tx: list[str] = []
        self.results = results
        self.cover = cover
        self.asked: list[tuple] = []
        self.covers: list[str] = []
        self.failures: list[tuple] = []
        self.checked: list[tuple] = []
        self._depth = 0

    def execute(self, sql, params=()):
        if "ops.live_fetch_failures" in sql:
            self.failures.append(params)
        if "ops.cover_checks" in sql:
            self.checked.append(params)
        if "ops.results_release" in sql:
            self.asked.append(params)
            return FakeResult((self.results,))
        if "ops.results_cover" in sql:
            self.covers.append(params[0])
            return FakeResult((self.cover,))
        words = sql.split()
        statement = words[0] + " " + words[2]
        self.statements.append(statement)
        if self._depth:
            self.in_tx.append(statement)
        return FakeResult()

    @contextlib.contextmanager
    def transaction(self):
        self._depth += 1
        try:
            yield
        finally:
            self._depth -= 1


class FakeMessage:
    def __init__(self, topic):
        self._topic = topic

    def topic(self):
        return self._topic


class FakeProducer:
    """Confirms every event at flush, unless `fail` (Kafka down: nothing confirmed)."""

    def __init__(self, fail: bool = False):
        self.events: list[dict] = []
        self.fail = fail
        self._pending: list = []

    def produce(self, topic, key, value, on_delivery=None):
        self.events.append({"topic": topic, **json.loads(value)})
        self._pending.append((topic, on_delivery))

    def flush(self, timeout=None):
        for topic, on_delivery in self._pending:
            if on_delivery is not None:
                on_delivery("broker down" if self.fail else None, FakeMessage(topic))
        self._pending = []
        return 0


def client(requests: list[str], failing: str | None = None) -> httpx.Client:
    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        requests.append(name)
        if name == failing:
            return httpx.Response(503)
        if request.url.path.endswith("-index.htm"):
            return httpx.Response(200, content=INDEX_8K)
        return httpx.Response(200, content=b"<html>press release</html>")
    return httpx.Client(transport=httpx.MockTransport(respond))


def test_material_8k_is_fetched_with_its_exhibits():
    requests: list[str] = []
    conn, producer = FakeConn(), FakeProducer()
    assert handle(conn, client(requests), producer, event(),
                  eight_k_items=frozenset(MATERIAL_8K_ITEMS)) is True
    assert requests == ["0001045810-26-000073-index.htm", "nvda-20260826.htm",
                        "q2fy27pr.htm", "q2fy27cfocommentary.htm"]
    assert [e["topic"] for e in producer.events] == ["documents.fetched"]
    assert conn.statements.count("INSERT bronze.filing_exhibits") == 2


def test_a_10k_is_stored_with_its_annual_report_exhibit():
    """076: a 10-K's EX-13 (its statements, where Item 8 points to the annual report) comes from
    the index the live path reads anyway: one more request, only when the 10-K has one."""
    index_10k = (FIXTURES / "nvda-10-K-index-ex13.htm").read_bytes()
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        requests.append(name)
        if name.endswith("-index.htm"):
            return httpx.Response(200, content=index_10k)
        return httpx.Response(200, content=b"<html>10-K</html>")

    conn, producer = FakeConn(), FakeProducer()
    tenk = event(form_type="10-K", accession_no="0001045810-26-000021",
                 url="https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/"
                     "0001045810-26-000021-index.htm")
    assert handle(conn, httpx.Client(transport=httpx.MockTransport(respond)), producer,
                  tenk) is True
    assert requests == ["0001045810-26-000021-index.htm", "nvda-20260125.htm",
                        "nvda-2026xex13.htm"]
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT ops.document_outbox"]


def test_an_8k_whose_index_page_has_no_table_is_stored_from_its_headers_page():
    """The live path dropped Walmart's Q3 FY2027 earnings 8-K: its index page lists no documents
    (EDGAR's, recorded); the headers page lists the 8-K and its two EX-99s."""
    base = "https://www.sec.gov/Archives/edgar/data/104169/000010416926000168/"
    pages = {"0000104169-26-000168-index.htm": FIXTURES / "wmt-8-K-index-no-table.htm",
             "0000104169-26-000168-index-headers.html": FIXTURES / "wmt-8-K-index-headers.html"}
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        requests.append(name)
        if name in pages:
            return httpx.Response(200, content=pages[name].read_bytes())
        return httpx.Response(200, content=b"<html>release</html>")

    conn, producer = FakeConn(), FakeProducer()
    wmt = event(cik="0000104169", accession_no="0000104169-26-000168",
                url=f"{base}0000104169-26-000168-index.htm")
    assert handle(conn, httpx.Client(transport=httpx.MockTransport(respond)), producer, wmt,
                  eight_k_items=frozenset(MATERIAL_8K_ITEMS)) is True
    assert requests == [*pages, "wmt-20261119.htm", "earningsreleasefy27q3.htm",
                        "earningspresentationfy27.htm"]
    assert conn.statements.count("INSERT bronze.filing_exhibits") == 2


def test_the_document_its_exhibits_and_the_owed_event_commit_together():
    conn, producer = FakeConn(), FakeProducer()
    assert handle(conn, client([]), producer, event()) is True
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT bronze.filing_exhibits", "INSERT ops.document_outbox"]
    # confirmed by Kafka: the outbox row goes, after the transaction
    assert conn.statements[-1] == "DELETE ops.document_outbox"


def test_a_failed_exhibit_fetch_stores_nothing():
    """Before: the document was committed, the exhibit failed, no event was sent, and the crawl
    later marked the stored filing published: never parsed."""
    conn, producer = FakeConn(), FakeProducer()
    with pytest.raises(httpx.HTTPStatusError):
        handle(conn, client([], failing="q2fy27cfocommentary.htm"), producer, event())
    assert not any(s.startswith("INSERT") for s in conn.statements)
    assert producer.events == []


def test_an_unconfirmed_event_stays_owed():
    conn, producer = FakeConn(), FakeProducer(fail=True)
    assert handle(conn, client([]), producer, event()) is True  # stored; the offset can move on
    assert "INSERT ops.document_outbox" in conn.in_tx
    assert "DELETE ops.document_outbox" not in conn.statements  # the sweep sends it again


def test_8k_without_a_fetched_item_stops_at_the_index():
    requests: list[str] = []
    conn, producer = FakeConn(), FakeProducer()
    assert handle(conn, client(requests), producer, event(),
                  eight_k_items=frozenset({"5.07"})) is False
    assert requests == ["0001045810-26-000073-index.htm"]
    assert producer.events == []
    assert not any(s.startswith("INSERT") for s in conn.statements)


def test_tracked_8k_ignores_items():
    requests: list[str] = []
    producer = FakeProducer()
    assert handle(FakeConn(), client(requests), producer, event(), eight_k_items=None) is True
    assert len(producer.events) == 1


DSN = os.environ.get("TEST_DATABASE_URL")


def stored_document(conn, acc: str, target: str | None = "claimed") -> None:
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed,"
        " document_name, url, content_gzip, content_sha256, size_bytes) VALUES"
        " (%s, %s, '8-K', '2026-11-09', 'd.htm', 'https://sec/d.htm', %s, 'abc', 4)",
        (acc, NVDA, gzip.compress(b"<h/>")))
    if target:
        conn.execute(
            "INSERT INTO ops.doc_crawl_targets (accession_no, cik, company_id, form,"
            " filing_date, priority, status, claimed_at) VALUES (%s, %s, %s, '8-K',"
            " '2026-11-09', 0, %s, now())", (acc, NVDA, NVDA, target))


@pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
def test_owed_events_are_republished_and_the_crawl_never_sends_them_again():
    """Pre-ship review: the crawl left a filing the live side owed an event for unpublished and
    sent documents.backfill for it too, so it was parsed twice. The live outbox announces it."""
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN, autocommit=True) as conn, conn.transaction(force_rollback=True):
        for acc in ("tm-owed", "tm-paid"):
            stored_document(conn, acc)
        db.owe_event(conn, "tm-owed")  # stored by the live consumer, event not confirmed yet
        conn.execute("UPDATE ops.document_outbox SET queued_at = now() - interval '5 minutes'")

        # the crawl finds both stored: the live side's events announce both, owed or sent
        crawl_db.mark_already_stored(conn, ["tm-owed", "tm-paid"])
        published = dict(conn.execute(
            "SELECT accession_no, published_at IS NOT NULL FROM ops.doc_crawl_targets"
            " WHERE accession_no LIKE 'tm-%'").fetchall())
        assert published == {"tm-owed": True, "tm-paid": True}
        assert crawl_db.unpublished(conn, 10) == []

        down, up = FakeProducer(fail=True), FakeProducer()
        assert sweep(conn, down) == 0
        assert conn.execute("SELECT attempts FROM ops.document_outbox").fetchone() == (1,)
        assert sweep(conn, up) == 1
        assert up.events == [{"topic": "documents.fetched", "accession_no": "tm-owed",
                              "cik": NVDA, "form": "8-K", "document_name": "d.htm",
                              "url": "https://sec/d.htm", "content_sha256": "abc",
                              "size_bytes": 4}]
        assert conn.execute("SELECT count(*) FROM ops.document_outbox").fetchone() == (0,)
        # a row just written is left to the send in progress
        db.owe_event(conn, "tm-paid")
        assert db.owed_events(conn, 10) == []


@pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
def test_a_crawl_target_the_live_side_also_stored_is_announced_once():
    """The race: the crawl stored the filing and marked it done, and the live consumer stored it
    too and owes its event. The crawl's publish skips it (marked published, nothing sent); a done
    target with no owed event is still sent as documents.backfill."""
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN, autocommit=True) as conn, conn.transaction(force_rollback=True):
        for acc in ("tm-race", "tm-crawl"):
            stored_document(conn, acc, target="done")
        db.owe_event(conn, "tm-race")
        assert [e["accession_no"] for e in crawl_db.unpublished(conn, 10)] == ["tm-crawl"]
        published = dict(conn.execute(
            "SELECT accession_no, published_at IS NOT NULL FROM ops.doc_crawl_targets"
            " WHERE accession_no LIKE 'tm-%'").fetchall())
        assert published == {"tm-race": True, "tm-crawl": False}  # sent on delivery only
        assert [e["accession_no"] for e in crawl_db.unpublished(conn, 10)] == ["tm-crawl"]


@pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
def test_owed_rows_whose_document_is_gone_never_block_the_outbox():
    """Pre-ship review: owed_events took the 500 oldest outbox rows before joining documents, so
    500 rows whose documents were deleted would have held every other event back for good. The
    oldest are taken among rows with a document, and the orphans are cleared."""
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN, autocommit=True) as conn, conn.transaction(force_rollback=True):
        for i in range(3):
            db.owe_event(conn, f"tm-gone-{i}")
        stored_document(conn, "tm-here", target=None)
        db.owe_event(conn, "tm-here")
        conn.execute("UPDATE ops.document_outbox SET queued_at = now() - interval '5 minutes'"
                     " - CASE WHEN accession_no LIKE 'tm-gone%' THEN interval '1 hour'"
                     "        ELSE interval '0' END")  # the orphans are the oldest
        assert [e["accession_no"] for e in db.owed_events(conn, 2)] == ["tm-here"]
        assert conn.execute("SELECT array_agg(accession_no) FROM ops.document_outbox"
                            ).fetchone() == (["tm-here"],)
        up = FakeProducer()
        assert sweep(conn, up) == 1 and [e["accession_no"] for e in up.events] == ["tm-here"]


# foreign filers (migration 095) ------------------------------------------------------------------

# A 6-K's filing index, shaped like EDGAR's (the 8-K fixture's page with a 6-K's rows): the cover
# page as the 6-K document, the results release as EX-99.1.
ROW = b'</td>\n            <td scope="row"><a href="/ix?doc='
INDEX_6K = (INDEX_8K
            .replace(b'<td scope="row">8-K' + ROW, b'<td scope="row">FORM 6-K' + ROW)
            .replace(b'<td scope="row">8-K</td>\n            <td scope="row">26457',
                     b'<td scope="row">6-K</td>\n            <td scope="row">26457')
            .replace(b'<div class="infoHead">Period of Report</div>\n         '
                     b'<div class="info">2026-08-26</div>',
                     b'<div class="infoHead">Period of Report</div>\n         '
                     b'<div class="info">2026-06-30</div>'))


def test_scope_takes_foreign_forms_from_the_live_feed():
    cov = Coverage(tracked=frozenset(), operating=frozenset({OTHER}))
    for form in ("20-F", "40-F", "6-K"):
        assert cov.scope(event(cik=OTHER, form=form)) == "live"
    assert cov.scope(event(cik=OTHER, form="20-F/A")) is None  # amendments: the crawl's
    assert cov.scope(event(cik=OTHER, form="40-F/A")) is None


def test_scope_takes_transition_reports_from_the_live_feed():
    """204: a 10-KT (Ferguson's for the five months to 2025-12-31) or 10-QT is the company's
    annual or quarterly report for the period between two fiscal years; none was stored."""
    cov = Coverage(tracked=frozenset({NVDA}), operating=frozenset({OTHER}))
    for form in ("10-KT", "10-QT"):
        assert cov.scope(event(cik=OTHER, form=form)) == "live"
        assert cov.scope(event(cik=NVDA, form=form, source="daily-index")) == "all"
    assert cov.scope(event(cik=OTHER, form="10-KT/A")) is None  # amendments: the crawl's
    assert EXHIBITS["10-KT"].fullmatch("EX-13")  # its annual report exhibit, as a 10-K's


def test_scope_takes_8k_and_6k_amendments_as_their_originals():
    """258 (finding 199): no 8-K/A or 6-K/A was ever stored, so a results release re-filed as an
    amendment was never read (IAMGOLD's Q2 2024 release is its 6-K/A, 0001628280-24-036222).
    Both are taken as their originals are: live from the feed, every source for a tracked
    company; a periodic report's amendment stays the crawl's."""
    cov = Coverage(tracked=frozenset({NVDA}), operating=frozenset({OTHER}))
    for form in ("8-K/A", "6-K/A"):
        assert form in FORMS
        assert cov.scope(event(cik=OTHER, form=form)) == "live"
        assert cov.scope(event(cik=OTHER, form=form, source="recheck")) == "live"
        assert cov.scope(event(cik=OTHER, form=form, source="daily-index")) is None
        assert cov.scope(event(cik=NVDA, form=form, source="daily-index")) == "all"
    assert cov.scope(event(cik=OTHER, form="10-Q/A")) is None
    # their exhibits are their originals': an 8-K's EX-99.x, a 6-K's numbered ones
    assert EXHIBITS["8-K/A"] is EXHIBITS["8-K"] and EXHIBITS["6-K/A"] is EXHIBITS["6-K"]


# An 8-K/A's filing index, shaped like EDGAR's (the 8-K fixture's page, its primary document typed
# and described 8-K/A, as EDGAR types an amendment; the items listed are the amendment's own)
INDEX_8KA = (INDEX_8K
             .replace(b"<strong>Form 8-K</strong>", b"<strong>Form 8-K/A</strong>")
             .replace(b'<td scope="row">8-K' + ROW, b'<td scope="row">8-K/A' + ROW)
             .replace(b'<td scope="row">8-K</td>\n            <td scope="row">26457',
                      b'<td scope="row">8-K/A</td>\n            <td scope="row">26457'))


def test_an_8ka_with_a_fetched_item_is_stored_with_its_releases():
    assert INDEX_8KA.count(b'<td scope="row">8-K/A</td>') == 2 and parse_items(INDEX_8KA) == {
        "2.02", "9.01"}
    requests: list[str] = []
    conn, producer = FakeConn(), FakeProducer()
    assert handle(conn, foreign_client(requests, INDEX_8KA), producer, event(form_type="8-K/A"),
                  eight_k_items=frozenset(MATERIAL_8K_ITEMS)) is True
    assert requests == ["0001045810-26-000073-index.htm", "nvda-20260826.htm",
                        "q2fy27pr.htm", "q2fy27cfocommentary.htm"]
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT bronze.filing_exhibits", "INSERT ops.document_outbox"]
    assert [e["form"] for e in producer.events] == ["8-K/A"]
    assert conn.asked == []  # the 6-K rule never


def test_an_8ka_without_a_fetched_item_stops_at_the_index():
    requests: list[str] = []
    conn, producer = FakeConn(), FakeProducer()
    assert handle(conn, foreign_client(requests, INDEX_8KA), producer, event(form_type="8-K/A"),
                  eight_k_items=frozenset({"5.07"})) is False
    assert requests == ["0001045810-26-000073-index.htm"]
    assert not any(s.startswith("INSERT") for s in conn.statements) and producer.events == []
    # a tracked company's: every one
    assert handle(FakeConn(), foreign_client([], INDEX_8KA), FakeProducer(),
                  event(form_type="8-K/A"), eight_k_items=None) is True


def foreign_client(requests: list[str], index: bytes) -> httpx.Client:
    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        requests.append(name)
        if name.endswith("-index.htm"):
            return httpx.Response(200, content=index)
        return httpx.Response(200, content=b"<html>results</html>")
    return httpx.Client(transport=httpx.MockTransport(respond))


def test_a_6k_results_release_is_stored_with_its_press_release():
    assert b"FORM 6-K" in INDEX_6K and b'<div class="info">2026-06-30</div>' in INDEX_6K
    requests: list[str] = []
    conn, producer = FakeConn(results=True), FakeProducer()
    assert handle(conn, foreign_client(requests, INDEX_6K), producer, event(form_type="6-K"))
    assert requests == ["0001045810-26-000073-index.htm", "nvda-20260826.htm",
                        "q2fy27pr.htm", "q2fy27cfocommentary.htm"]
    # the rule's inputs: period of report, filing date, the CIK, document name, description
    (period, filed, cik, name, description), = conn.asked
    assert (str(period), str(filed), cik, name, description) == (
        "2026-06-30", "2026-08-26", NVDA, "nvda-20260826.htm", "FORM 6-K")
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT bronze.filing_exhibits", "INSERT ops.document_outbox"]
    assert [e["form"] for e in producer.events] == ["6-K"]


def test_a_6k_that_is_not_a_results_release_stops_at_its_cover():
    """Rules A-C say no, and its cover lists nothing (183's rule D): one more request. The answer
    is recorded (235), so the nightly covers run doesn't read the cover again."""
    requests: list[str] = []
    conn, producer = FakeConn(results=False), FakeProducer()
    assert handle(conn, foreign_client(requests, INDEX_6K), producer,
                  event(form_type="6-K")) is False
    assert requests == ["0001045810-26-000073-index.htm", "nvda-20260826.htm"]
    assert conn.covers == []  # "<html>results</html>" lists no material: not asked
    assert conn.checked == [("0001045810-26-000073", False)]
    assert [s for s in conn.statements if s.startswith("INSERT")] == ["INSERT ops.cover_checks"]
    assert producer.events == []


def test_a_6k_taken_by_its_name_records_no_cover_check():
    conn = FakeConn(results=True)
    assert handle(conn, foreign_client([], INDEX_6K), FakeProducer(), event(form_type="6-K"))
    assert conn.checked == [] and conn.covers == []


def test_alibabas_results_6k_is_taken_by_its_cover():
    """Alibaba's September quarter 2026 6-K (0001104659-26-130115, recorded 2026-12-03): named
    tm2630263d1_6k.htm, "FORM 6-K", dated its filing day, so rules A-C say no; its cover lists
    "Announcement of the September Quarter 2026 Results". Stored with its release."""
    covers = FIXTURES / "covers"
    pages = {"0001104659-26-130115-index.htm": covers / "alibaba-results-index.htm",
             "tm2630263d1_6k.htm": covers / "alibaba-results.htm"}
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        requests.append(name)
        if name in pages:
            return httpx.Response(200, content=pages[name].read_bytes())
        return httpx.Response(200, content=b"<html>release</html>")

    conn, producer = FakeConn(results=False, cover=True), FakeProducer()
    baba = event(cik="0001577552", form_type="6-K", accession_no="0001104659-26-130115",
                 url="https://www.sec.gov/Archives/edgar/data/1577552/000110465926130115/"
                     "0001104659-26-130115-index.htm")
    assert handle(conn, httpx.Client(transport=httpx.MockTransport(respond)), producer, baba)
    assert requests == [*pages, "tm2630263d1_ex99-1.htm"]  # the cover fetched once
    assert len(conn.covers) == 1 and "September Quarter 2026 Results" in conn.covers[0]
    # rule D's yes is recorded with the document (235): a recorded yes is always stored
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT ops.document_outbox", "INSERT ops.cover_checks"]
    assert conn.checked == [("0001104659-26-130115", True)]


def test_elbits_results_6k_is_stored_with_its_release_typed_ex1():
    """176: Elbit Systems' Q3 2026 6-K (0001027664-26-000025) as the SEC served its index on
    2026-12-06 and hermes stores its cover: the release is typed EX-1, which a 6-K never kept, so
    each of Elbit's 49 stored 6-Ks since 2016 is its cover alone. Now stored with it."""
    six_k = FIXTURES / "six-k"
    pages = {"0001027664-26-000025-index.htm": six_k / "elbit-6-K-index.htm",
             "coveresltq320266k.htm": six_k / "elbit-6-K-cover.htm"}
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        requests.append(name)
        if name in pages:
            return httpx.Response(200, content=pages[name].read_bytes())
        return httpx.Response(200, content=b"<html>Elbit Systems Reports Third Quarter</html>")

    conn, producer = FakeConn(results=True), FakeProducer()
    elbit = event(cik="0001027664", form_type="6-K", accession_no="0001027664-26-000025",
                  url="https://www.sec.gov/Archives/edgar/data/1027664/000102766426000025/"
                      "0001027664-26-000025-index.htm")
    assert handle(conn, httpx.Client(transport=httpx.MockTransport(respond)), producer, elbit)
    assert requests == [*pages, "esltq320266k.htm"]
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT ops.document_outbox"]
    assert [e["form"] for e in producer.events] == ["6-K"]


def test_a_results_6k_whose_exhibit_fails_records_no_answer():
    """Rule D said yes but the release's fetch failed: nothing is stored or recorded, so a retry,
    or after the last the nightly covers run, reads it again (the crawl's plan never would)."""
    covers = FIXTURES / "covers"
    pages = {"0001104659-26-130115-index.htm": covers / "alibaba-results-index.htm",
             "tm2630263d1_6k.htm": covers / "alibaba-results.htm"}

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if name in pages:
            return httpx.Response(200, content=pages[name].read_bytes())
        return httpx.Response(503)

    conn, retries = FakeConn(results=False, cover=True), Retries(clock=lambda: 0.0)
    baba = event(cik="0001577552", form_type="6-K", accession_no="0001104659-26-130115",
                 url="https://www.sec.gov/Archives/edgar/data/1577552/000110465926130115/"
                     "0001104659-26-130115-index.htm")
    fetch_live(conn, httpx.Client(transport=httpx.MockTransport(respond)), FakeProducer(), baba,
               None, retries)
    assert conn.checked == [] and len(retries) == 1
    assert not any(s.startswith("INSERT bronze") for s in conn.statements)


# A 6-K/A's: the 6-K page's primary document typed and described as the amendment
INDEX_6KA = (INDEX_6K
             .replace(b'<td scope="row">FORM 6-K' + ROW, b'<td scope="row">FORM 6-K/A' + ROW)
             .replace(b'<td scope="row">6-K</td>\n            <td scope="row">26457',
                      b'<td scope="row">6-K/A</td>\n            <td scope="row">26457'))


def test_a_6ka_results_release_is_stored_by_rules_a_c_with_its_exhibits():
    """An amended results release (IAMGOLD's Q2 2024: q220246k.htm, dated the quarter's end,
    filed 2024-08-08) is asked ops.results_release as a 6-K is and stored with its exhibits."""
    assert INDEX_6KA.count(b'<td scope="row">6-K/A</td>') == 1
    requests: list[str] = []
    conn, producer = FakeConn(results=True), FakeProducer()
    assert handle(conn, foreign_client(requests, INDEX_6KA), producer, event(form_type="6-K/A"))
    assert requests == ["0001045810-26-000073-index.htm", "nvda-20260826.htm",
                        "q2fy27pr.htm", "q2fy27cfocommentary.htm"]
    (period, filed, cik, name, description), = conn.asked
    assert (str(period), name, description) == ("2026-06-30", "nvda-20260826.htm", "FORM 6-K/A")
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT bronze.filing_exhibits", "INSERT ops.document_outbox"]
    assert [e["form"] for e in producer.events] == ["6-K/A"]
    assert conn.checked == []  # rules A-C took it: no cover read


def test_a_6ka_rules_a_c_reject_is_decided_by_its_cover():
    """Rules A-C say no: rule D reads the cover (one more request) and its answer is recorded, a
    no alone, a yes with the document (235), as for a 6-K."""
    requests: list[str] = []
    conn, producer = FakeConn(results=False), FakeProducer()
    assert handle(conn, foreign_client(requests, INDEX_6KA), producer,
                  event(form_type="6-K/A")) is False
    assert requests == ["0001045810-26-000073-index.htm", "nvda-20260826.htm"]
    assert conn.checked == [("0001045810-26-000073", False)] and producer.events == []

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if name.endswith("-index.htm"):
            return httpx.Response(200, content=INDEX_6KA)
        if name == "nvda-20260826.htm":  # a cover listing the quarter's results
            return httpx.Response(200, content=b"<html><p>Exhibit Index</p><p>99.1 Press"
                                               b" release: second quarter 2024 results</p>"
                                               b"<p>Signatures</p></html>")
        return httpx.Response(200, content=b"<html>results</html>")

    conn, producer = FakeConn(results=False, cover=True), FakeProducer()
    assert handle(conn, httpx.Client(transport=httpx.MockTransport(respond)), producer,
                  event(form_type="6-K/A")) is True
    assert conn.covers == ["99.1 Press release: second quarter 2024 results"]
    assert conn.in_tx == ["INSERT bronze.filing_documents", "INSERT bronze.filing_exhibits",
                          "INSERT bronze.filing_exhibits", "INSERT ops.document_outbox",
                          "INSERT ops.cover_checks"]
    assert [e["form"] for e in producer.events] == ["6-K/A"]


def test_a_20f_is_its_document_and_a_40f_has_its_exhibits():
    index_20f = INDEX_6K.replace(b'<td scope="row">6-K</td>', b'<td scope="row">20-F</td>')
    index_40f = INDEX_6K.replace(b'<td scope="row">6-K</td>', b'<td scope="row">40-F</td>')
    requests: list[str] = []
    conn = FakeConn()
    assert handle(conn, foreign_client(requests, index_20f), FakeProducer(),
                  event(form_type="20-F"))
    assert requests == ["0001045810-26-000073-index.htm", "nvda-20260826.htm"]
    assert conn.asked == []  # the 6-K rule only
    requests.clear()
    conn = FakeConn()
    assert handle(conn, foreign_client(requests, index_40f), FakeProducer(),
                  event(form_type="40-F"))
    assert requests[-2:] == ["q2fy27pr.htm", "q2fy27cfocommentary.htm"]
    assert conn.in_tx.count("INSERT bronze.filing_exhibits") == 2


INDEX_NAME = "0001045810-26-000073-index.htm"


def test_a_failed_live_fetch_is_recorded_and_retried_until_stored():
    """187: the index page failed at first. Before, the filing waited for the crawl's next plan
    (a median 2.6 hours on hermes, 201 filings in 14 weekdays) and nothing recorded why. Now the
    failure is recorded and the consumer itself tries again 2 minutes later."""
    now = [0.0]
    retries = Retries(clock=lambda: now[0])
    conn, producer = FakeConn(), FakeProducer()
    items = frozenset(MATERIAL_8K_ITEMS)
    fetch_live(conn, client([], failing=INDEX_NAME), producer, event(), items, retries)
    [(accession, attempt, cik, form, reason, error, retrying)] = conn.failures
    assert (accession, attempt, cik, form, reason, retrying) == (
        "0001045810-26-000073", 1, NVDA, "8-K", "sec", True)
    assert error.startswith("HTTPStatusError: Server error '503 Service Unavailable'")
    assert not any(s.startswith("INSERT bronze") for s in conn.statements)
    assert producer.events == []
    now[0] = 119.0
    assert retries.due() == []
    now[0] = 120.0
    [failed] = retries.due()
    requests: list[str] = []
    fetch_live(conn, client(requests), producer, failed.event, failed.eight_k_items, retries,
               attempt=failed.attempts + 1)
    assert requests == [INDEX_NAME, "nvda-20260826.htm", "q2fy27pr.htm", "q2fy27cfocommentary.htm"]
    assert conn.statements.count("INSERT bronze.filing_exhibits") == 2
    assert [e["topic"] for e in producer.events] == ["documents.fetched"]
    assert len(retries) == 0 and len(conn.failures) == 1


def test_a_live_fetch_that_keeps_failing_is_left_to_the_crawl_after_four_retries():
    now = [0.0]
    retries = Retries(clock=lambda: now[0])
    conn, producer = FakeConn(), FakeProducer()
    failing = client([], failing=INDEX_NAME)
    fetch_live(conn, failing, producer, event(), None, retries)
    waits = []
    while len(retries):
        [failed] = retries.due() or [None]
        if failed is None:
            waits.append(min(f.due for f in retries._waiting.values()) - now[0])
            now[0] += waits[-1]
            continue
        fetch_live(conn, failing, producer, failed.event, failed.eight_k_items, retries,
                   attempt=failed.attempts + 1)
    assert waits == [120.0, 600.0, 1800.0, 3600.0]
    assert [(f[1], f[6]) for f in conn.failures] == [
        (1, True), (2, True), (3, True), (4, True), (5, False)]
    assert not any(s.startswith("INSERT bronze") for s in conn.statements)



def test_live_failure_series_read_zero_before_any_failure():
    # LiveDocumentFetchesFailing reads increase(): a series that first appears at 1 has none, so
    # without these the first failure of each form and reason would not count
    from prometheus_client import REGISTRY

    from doc_fetcher.main import FORMS
    for form in FORMS:
        for reason in ("sec", "invalid", "db"):
            assert REGISTRY.get_sample_value("tributary_documents_live_failed_total",
                                             {"form": form, "reason": reason}) is not None
    assert REGISTRY.get_sample_value("tributary_documents_live_retried_total",
                                     {"outcome": "gave_up"}) is not None
