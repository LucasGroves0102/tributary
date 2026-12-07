"""Consume filings.raw → fetch 10-K/10-Q/8-K/20-F/40-F/6-K documents (and 10-KT/10-QT transition
reports, 8-K/As and 6-K/As) → bronze → documents.fetched.

Which filings (`Coverage.scope`):
- tracked companies: every FORMS event, whatever its source (feed, daily index, seed);
- every other operating company (gold financials, the document crawl's set): new filings from the
  live feed, so they're stored within minutes instead of at the crawl's next plan (up to
  CRAWL_PLAN_HOURS later, H10). 8-Ks only when one of their items (read from the filing index,
  the first request anyway) is in `FETCH_8K_ITEMS`; an index that lists no items is fetched.
- 6-Ks (foreign filers' current reports) only when they are a results release, by the crawl
  plan's rule (migration 095, ops.results_release) on the index page's period of report and the
  primary document's name and description, or else by what its cover says it carries (183,
  ops.results_cover on index.cover_material: one more request, the document; its answer is
  recorded in ops.cover_checks, 235); a 6-K's and a 40-F's exhibits are stored (their numbered
  ones but consents, certifications and clawback policies: index.FORTY_F; one it can't key is
  logged and counted, index.note_left_out).
- 8-K/As and 6-K/As (migration 258) as their originals: an 8-K/A by its items, a 6-K/A by rules
  A-C and then its cover, each with its original's exhibits (index.EXHIBITS). An amended results
  release is read like the release (IAMGOLD's Q2 2024 one is its 6-K/A).

Everything else (the 10-K, 10-Q, 20-F and 40-F amendments, the daily index's late filings, the
8-Ks left out here) is the document crawl's, which skips whatever this stored first. A 6-K or 6-K/A
rules A-C reject is never the crawl's (its plan reads rules A-C only): the nightly covers run
(`covers.py`, Helm covers-recent) reads the cover of each such filing of the last week that
nothing has decided.

A filing in scope whose fetch fails is recorded (ops.live_fetch_failures, migration 187) and
retried here after 2 min, 10 min, 30 min and an hour (`retry.Retries`); after that, or if the
consumer restarts, the crawl's next plan takes it, or for a 6-K rules A-C reject the nightly
covers run.

A filing is stored whole or not at all (review B2): the index, the document and an 8-K's exhibits
are fetched first; then the document, the exhibits and an ops.document_outbox row commit in one
transaction; the outbox row goes only when Kafka confirms documents.fetched. An unconfirmed event
is republished (`sweep`, at start and every OUTBOX_SWEEP_SECONDS), so a stored document is never
left unannounced; a fetch error stores nothing, and the filing is retried.

Insider filings (Forms 3/4/5, #117; `ownership.py`, FETCH_INSIDERS): each one in the live feed
under an operating or tracked company's CIK as issuer is queued (ops.insider_queue) and fetched
(one request), stored in bronze and parsed into silver when the consumer is idle, or for
INSIDER_BUSY_BUDGET seconds after INSIDER_MAX_WAIT of continuous traffic: 10-Ks, 10-Qs and 8-Ks
go first. A filing that fails is recorded and the consumer moves on (review B3).
`doc-fetcher-insiders` backfills a bounded window and, daily, catches up what the feed missed.
"""

import json
import logging
import os
import signal
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass

import httpx
import psycopg
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from prometheus_client import Counter, Gauge

from doc_fetcher import ownership
from doc_fetcher.db import (
    Blob,
    already_fetched,
    insert_document,
    insert_exhibit,
    operating_ciks,
    owe_event,
    owed_events,
    paid_events,
    record_cover,
    record_live_failure,
    results_cover,
    results_release,
    tracked_ciks,
)
from doc_fetcher.index import (
    Exhibit,
    cover_material,
    fetch_index,
    note_left_out,
    parse_exhibits,
    parse_index,
    parse_items,
)
from doc_fetcher.retry import Retries
from tributary_kafka import client_config
from tributary_sec import sec_client
from tributary_telemetry import (
    CONSUMED,
    SKIPPED,
    configure_logging,
    count_delivery,
    serve_metrics,
    watch_topic,
)

IN_TOPIC = "filings.raw"
OUT_TOPIC = "documents.fetched"
GROUP_ID = "doc-fetcher"
# 204: transition reports (the annual or quarterly report for the period between two fiscal
# years) too; the parser reads them as 10-Ks and 10-Qs. 258: 8-K/As and 6-K/As, by their
# originals' rules (EIGHT_K, SIX_K); the parser reads them as 8-Ks and 6-Ks (forms starting so)
FORMS = {"10-K", "10-Q", "8-K", "20-F", "40-F", "6-K", "10-KT", "10-QT", "8-K/A", "6-K/A"}
EIGHT_K = ("8-K", "8-K/A")  # stored only with an item in FETCH_8K_ITEMS (operating companies)
SIX_K = ("6-K", "6-K/A")    # stored only as a results release: rules A-C, else rule D's cover
TRACKED_REFRESH_SECONDS = 300
OUTBOX_SWEEP_SECONDS = 60      # republish documents.fetched events Kafka didn't confirm
INSIDER_IDLE_BUDGET = 10.0     # seconds of queued insider filings per idle poll
INSIDER_MAX_WAIT = 300.0       # without an idle poll this long, drain anyway ...
INSIDER_BUSY_BUDGET = 5.0      # ... for this long
DELIVERY_TIMEOUT = 10.0
# Results, Reg FD and other events, and the material events (deals, debt, leadership,
# impairments, auditor, non-reliance). Keep in step with the crawl's CRAWL_8K_ITEMS in
# deploy/helm/tributary/values.yaml, so the live path and the crawl store the same 8-Ks.
MATERIAL_8K_ITEMS = ("1.01", "1.02", "1.03", "1.05", "2.01", "2.02", "2.03", "2.04", "2.05",
                     "2.06", "3.01", "3.02", "3.03", "4.01", "4.02", "5.01", "5.02", "5.03",
                     "7.01", "8.01")

log = logging.getLogger("doc_fetcher")

DOCUMENTS = Counter("tributary_documents_fetched_total",
                    "Primary documents fetched and stored in bronze", ["form"])
PASSED = Counter("tributary_documents_passed_total",
                 "Filings of operating companies read but not stored: 8-Ks and 8-K/As with none"
                 " of the fetched items, 6-Ks and 6-K/As that aren't results releases", ["form"])
INSIDERS = Counter("tributary_insider_filings_fetched_total",
                   "Insider filings (Forms 3/4/5) fetched from the live feed and stored", ["form"])
REPUBLISHED = Counter("tributary_documents_republished_total",
                      "documents.fetched events sent again because Kafka hadn't confirmed them")
LIVE_FAILED = Counter("tributary_documents_live_failed_total",
                      "Filings in scope whose first live fetch failed (then retried), by form and"
                      " reason: sec (HTTP), invalid (a page or event it can't read), db",
                      ["form", "reason"])
RETRIED = Counter("tributary_documents_live_retried_total",
                  "Retries of failed live fetches, by outcome: done (stored, passed or stored"
                  " already), failed (retried again) or gave_up (left to the crawl's plan;"
                  " a 6-K rules A-C reject to the nightly covers run)",
                  ["outcome"])
RETRY_QUEUED = Gauge("tributary_documents_live_retry_queued",
                     "Failed live fetches waiting for their next attempt")
# At 0 from the start: a series that first appears at 1 shows no increase() in Prometheus, so
# LiveDocumentFetchesFailing would miss the first failure of each form and reason (up to 18).
for _form in FORMS:
    DOCUMENTS.labels(_form)
    for _reason in ("sec", "invalid", "db"):
        LIVE_FAILED.labels(_form, _reason)
for _outcome in ("done", "failed", "gave_up"):
    RETRIED.labels(_outcome)
# What a fetch can raise about one filing; anything else (a lost database connection, Kafka)
# crashes the consumer, which restarts and reads the message again.
FETCH_ERRORS = (ValueError, KeyError, httpx.HTTPError, psycopg.DataError, psycopg.IntegrityError)


def _on(env: Mapping[str, str], name: str) -> bool:
    return env.get(name, "true").strip().lower() not in ("false", "0", "no")


@dataclass(frozen=True)
class Config:
    operating: bool = True                            # FETCH_OPERATING
    eight_k_items: frozenset[str] | None = frozenset(MATERIAL_8K_ITEMS)  # None: every 8-K
    insiders: bool = True                             # FETCH_INSIDERS

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Config":
        items = env.get("FETCH_8K_ITEMS", ",".join(MATERIAL_8K_ITEMS))
        return cls(
            operating=_on(env, "FETCH_OPERATING"),
            eight_k_items=(None if items.strip().lower() == "all"
                           else frozenset(i.strip() for i in items.split(",") if i.strip())),
            insiders=_on(env, "FETCH_INSIDERS"),
        )


@dataclass(frozen=True)
class Coverage:
    """Which companies' filings this fetches; re-read every TRACKED_REFRESH_SECONDS."""
    tracked: frozenset[str]
    operating: frozenset[str]

    @classmethod
    def load(cls, conn: psycopg.Connection, config: Config) -> "Coverage":
        return cls(frozenset(tracked_ciks(conn)),
                   frozenset(operating_ciks(conn)) if config.operating else frozenset())

    @property
    def issuers(self) -> frozenset[str]:
        """Whose insider filings are stored: every tracked and operating company's."""
        return self.tracked | self.operating

    def scope(self, event: dict) -> str | None:
        """'all': a tracked company's filing; 'live': another operating company's filing from
        the live feed or the hourly recheck of it (8-Ks filtered by item); None: not ours (the
        crawl's, or nobody's)."""
        if event["form_type"] not in FORMS:
            return None
        if event["cik"] in self.tracked:
            return "all"
        live = event.get("source", "feed") in ownership.LIVE_SOURCES
        if event["cik"] in self.operating and live:
            return "live"
        return None


def main() -> None:
    configure_logging()
    dsn = os.environ["DATABASE_URL"]
    config = Config.from_env()

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    consumer = Consumer(client_config({
        "group.id": GROUP_ID,
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
    }))
    consumer.subscribe([IN_TOPIC])
    producer = Producer(client_config({"enable.idempotence": True}))
    watch_topic(OUT_TOPIC)
    serve_metrics()

    with psycopg.connect(dsn, autocommit=True) as conn, \
            sec_client(os.environ["SEC_USER_AGENT"]) as client:
        coverage, refreshed = Coverage.load(conn, config), time.monotonic()
        issuers = coverage.issuers if config.insiders else frozenset()
        log.info("consuming %s; %d tracked CIKs, %d operating CIKs", IN_TOPIC,
                 len(coverage.tracked), len(coverage.operating))
        sweep(conn, producer)
        swept = drained = time.monotonic()
        retries = Retries()
        try:
            while not stop.is_set():
                for failed in retries.due():  # failed live fetches whose next attempt is due
                    fetch_live(conn, client, producer, failed.event, failed.eight_k_items,
                               retries, attempt=failed.attempts + 1)
                RETRY_QUEUED.set(len(retries))
                now = time.monotonic()
                if now - refreshed > TRACKED_REFRESH_SECONDS:
                    coverage, refreshed = Coverage.load(conn, config), now
                    issuers = coverage.issuers if config.insiders else frozenset()
                if now - swept > OUTBOX_SWEEP_SECONDS:
                    sweep(conn, producer)
                    swept = now
                if config.insiders and now - drained > INSIDER_MAX_WAIT:
                    drain_insiders(conn, client, INSIDER_BUSY_BUDGET)
                    drained = time.monotonic()
                msg = consumer.poll(1.0)
                if msg is None:  # idle: the queued insider filings' turn
                    if config.insiders:
                        drain_insiders(conn, client, INSIDER_IDLE_BUDGET)
                        drained = time.monotonic()
                    continue
                if msg.error():
                    if msg.error().code() == KafkaError.UNKNOWN_TOPIC_OR_PART:
                        continue  # topic not created yet: nothing has been produced to it
                    raise KafkaException(msg.error())
                CONSUMED.labels(IN_TOPIC).inc()
                scope = None
                try:
                    event = json.loads(msg.value())
                    if ownership.wanted(event, issuers):
                        ownership.enqueue(conn, event)  # fetched when idle: 10-K/Q/8-K first
                    scope = coverage.scope(event)
                    if scope is not None and not isinstance(event.get("accession_no"), str):
                        raise ValueError("an event without an accession number")
                except FETCH_ERRORS as e:
                    # an event it can't read, or a database error on its data (a lost
                    # connection still crashes and restarts)
                    SKIPPED.labels(IN_TOPIC, reason_of(e)).inc()
                    log.error("skipping %d:%d: %s", msg.partition(), msg.offset(), e)
                if scope is not None:
                    fetch_live(conn, client, producer, event,
                               config.eight_k_items if scope == "live" else None, retries)
                consumer.commit(msg, asynchronous=False)
        finally:
            producer.flush(10)
            consumer.close()
    log.info("stopped")


def reason_of(error: Exception) -> str:
    return ("sec" if isinstance(error, httpx.HTTPError)
            else "db" if isinstance(error, psycopg.Error) else "invalid")


def fetch_live(conn: psycopg.Connection, client: httpx.Client, producer: Producer, event: dict,
               eight_k_items: frozenset[str] | None, retries: Retries, attempt: int = 1) -> None:
    """`handle` one filing in scope. A failure stores nothing; it is recorded (one row per
    attempt in ops.live_fetch_failures) and queued in `retries` for its next attempt, until
    retries are used up and the crawl's next plan takes it (a 6-K rules A-C reject: the nightly
    covers run, which reads its cover)."""
    accession, cik, form = event["accession_no"], event["cik"], event["form_type"]
    try:
        handle(conn, client, producer, event, eight_k_items=eight_k_items)
    except FETCH_ERRORS as e:
        reason = reason_of(e)
        if attempt == 1:
            LIVE_FAILED.labels(form, reason).inc()
            SKIPPED.labels(IN_TOPIC, reason).inc()
        retrying = retries.failed(event, eight_k_items, attempt)
        if attempt > 1:
            RETRIED.labels("failed" if retrying else "gave_up").inc()
        try:
            record_live_failure(conn, accession, attempt, cik, form, reason,
                                f"{type(e).__name__}: {e}", retrying)
        except (psycopg.DataError, psycopg.IntegrityError) as recording:
            log.error("%s: failure not recorded: %s", accession, recording)
        log.error("%s %s %s: attempt %d failed (%s): %s; %s", cik, form, accession, attempt,
                  reason, e, "retrying" if retrying else "left to the crawl or covers run",
                  extra={"cik": cik, "form": form, "accession_no": accession})
        return
    if attempt > 1:
        RETRIED.labels("done").inc()
        log.info("%s %s %s: attempt %d succeeded", cik, form, accession, attempt,
                 extra={"cik": cik, "form": form, "accession_no": accession})


def handle(conn: psycopg.Connection, client: httpx.Client, producer: Producer, event: dict,
           eight_k_items: frozenset[str] | None = None) -> bool:
    """Fetch, store and announce one filing; False when it was stored already, is an 8-K or
    8-K/A with none of `eight_k_items` (None: every 8-K) or a 6-K or 6-K/A that isn't a results
    release (db.results_release, then db.results_cover on its cover, whoever's it is). Every file is
    fetched before anything is stored (an HTTP error stores nothing); the document, its exhibits
    and the owed event commit together; the event's outbox row goes when Kafka confirms it, else
    `sweep` sends it again. Rule D's answer on a cover is recorded (ops.cover_checks, 235): a
    no when the 6-K is passed, a yes with the document, so the nightly covers run reads neither
    again and a recorded yes is always stored."""
    accession, cik, form = event["accession_no"], event["cik"], event["form_type"]
    if already_fetched(conn, accession):
        return False
    page, page_url, _ = fetch_index(client, event["url"])
    if form in EIGHT_K and eight_k_items is not None:
        items = parse_items(page)
        if items and not items & eight_k_items:
            PASSED.labels(form).inc()
            log.info("%s %s %s: items %s not fetched", cik, form, accession,
                     ",".join(sorted(items)), extra={"cik": cik, "form": form,
                                                     "accession_no": accession})
            return False
    index = parse_index(page, form, page_url)
    doc_resp = None
    by_cover = False
    if form in SIX_K and not results_release(conn, cik, index):
        doc_resp = client.get(index.url)  # rule D reads the cover: the document is the cover
        doc_resp.raise_for_status()
        by_cover = True
        if not results_cover(conn, cover_material(doc_resp.content)):
            record_cover(conn, accession, False)
            PASSED.labels(form).inc()
            log.info("%s %s %s: not a results release", cik, form, accession,
                     extra={"cik": cik, "form": form, "accession_no": accession})
            return False
    if doc_resp is None:
        doc_resp = client.get(index.url)
        doc_resp.raise_for_status()
    exhibits = exhibit_bodies(client, page, form, page_url)  # index.EXHIBITS
    note_left_out(page, form, page_url, accession)  # 176: an exhibit numbered otherwise
    blob = Blob.of(doc_resp.content)
    with conn.transaction():
        insert_document(conn, accession, cik, form, index, blob)
        for exhibit, content in exhibits:
            insert_exhibit(conn, accession, exhibit, content)
        owe_event(conn, accession)
        if by_cover:
            record_cover(conn, accession, True)
    if not publish(conn, producer, [{
            "accession_no": accession, "cik": cik, "form": form,
            "document_name": index.document_name, "url": index.url,
            "content_sha256": blob.sha256, "size_bytes": blob.size}]):
        log.warning("%s %s %s: event not confirmed yet; the outbox sends it again", cik, form,
                    accession, extra={"cik": cik, "form": form, "accession_no": accession})
    DOCUMENTS.labels(form).inc()
    log.info("%s %s %s: %d KB", cik, form, accession, len(doc_resp.content) // 1024,
             extra={"cik": cik, "form": form, "accession_no": accession,
                    "size_bytes": len(doc_resp.content)})
    return True


def publish(conn: psycopg.Connection, producer: Producer, events: list[dict]) -> int:
    """Send documents.fetched events and clear the outbox rows of those Kafka confirms within
    DELIVERY_TIMEOUT; returns how many were confirmed."""
    delivered: list[str] = []

    def on_delivery(err: object, msg: object, accession: str) -> None:
        count_delivery(err, msg)
        if err is None:
            delivered.append(accession)

    for e in events:
        producer.produce(OUT_TOPIC, key=e["cik"].encode(), value=json.dumps(e).encode(),
                         on_delivery=lambda err, msg, a=e["accession_no"]: on_delivery(err, msg, a))
    producer.flush(DELIVERY_TIMEOUT)
    if delivered:
        paid_events(conn, delivered)
    return len(delivered)


def sweep(conn: psycopg.Connection, producer: Producer) -> int:
    """Republish the events still owed (a failed delivery, a crash between commit and
    confirmation); returns how many were confirmed now."""
    events = owed_events(conn, 500)
    if not events:
        return 0
    sent = publish(conn, producer, events)
    REPUBLISHED.inc(sent)
    log.info("outbox: %d of %d owed documents.fetched events confirmed", sent, len(events))
    return sent


def drain_insiders(conn: psycopg.Connection, client: httpx.Client, budget: float) -> int:
    """The queued insider filings' turn (`ownership.drain`): one that fails is recorded there."""
    return ownership.drain(conn, client, budget,
                           on_stored=lambda form: INSIDERS.labels(form).inc())


def exhibit_bodies(client: httpx.Client, index_html: bytes, form: str = "8-K",
                   page_url: str | None = None) -> list[tuple[Exhibit, bytes]]:
    """Every exhibit of an index the form stores (index.EXHIBITS: an 8-K's EX-99.x, a 6-K's or
    40-F's numbered ones, a 10-K's EX-13), fetched; an HTTP error raises (nothing is stored).
    `page_url`: index.fetch_index's, for a headers page's relative links."""
    bodies = []
    for exhibit in parse_exhibits(index_html, form, page_url):
        resp = client.get(exhibit.url)
        resp.raise_for_status()
        bodies.append((exhibit, resp.content))
    return bodies


if __name__ == "__main__":
    main()
