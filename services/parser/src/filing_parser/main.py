"""Consume documents.fetched → parse sections → silver.filing_sections."""

import argparse
import json
import logging
import os
import signal
import threading
import time

import psycopg
from confluent_kafka import Consumer, KafkaError, KafkaException
from prometheus_client import Counter, Histogram

from filing_parser.db import all_accessions, load_document, load_exhibits, write_sections
from filing_parser.sections import exhibit_section, parse_document
from tributary_kafka import client_config
from tributary_telemetry import CONSUMED, SKIPPED, configure_logging, serve_metrics

# PARSER_TOPIC / PARSER_GROUP override these: the backfill parser consumes documents.backfill as
# group parser-backfill, so a crawl's backlog never delays live filings (streaming/topics.md).
TOPIC = "documents.fetched"
GROUP_ID = "parser-python"

log = logging.getLogger("parser")

PARSED = Counter("tributary_documents_parsed_total", "Documents parsed into sections", ["form"])
PARSE_FAILURES = Counter("tributary_parse_failures_total", "Documents the parser raised on",
                         ["form"])
PARSE_SECONDS = Histogram("tributary_parse_duration_seconds",
                          "Time to split one document (and its exhibits) into sections",
                          ["form"], buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30))


def parse_one(conn: psycopg.Connection, accession_no: str) -> None:
    """Rule 8: the document and each exhibit are parsed on their own. A part that raises
    ValueError (no Part or Item heading, a character lxml refuses) is left out and the rest kept;
    with nothing left the first ValueError is raised (the filing is skipped). Any other error
    raises at once."""
    form, content = load_document(conn, accession_no)
    t0 = time.perf_counter()
    try:
        sections, facts, failed = parts(form, content, load_exhibits(conn, accession_no))
        if not sections and failed:
            raise failed[0][1]
    except Exception:
        PARSE_FAILURES.labels(form).inc()
        raise
    for part, _ in failed:  # the Rust service writes the same line (its errors read otherwise)
        log.warning("%s %s: %s left out, unreadable", accession_no, form, part,
                    extra={"accession_no": accession_no, "form": form, "part": part})
    seconds = time.perf_counter() - t0
    write_sections(conn, accession_no, sections, facts)
    PARSED.labels(form).inc()
    PARSE_SECONDS.labels(form).observe(seconds)
    log.info("%s %s: %d sections in %.0f ms (%d KB)",
             accession_no, form, len(sections), seconds * 1000, len(content) // 1024,
             extra={"accession_no": accession_no, "form": form, "sections": len(sections),
                    "parse_ms": round(seconds * 1000)})


def parts(form: str, content: bytes, exhibits) -> tuple[list, list, list[tuple[str, ValueError]]]:
    """(sections, printed facts, [(part, its ValueError)]) of a document and its exhibits."""
    sections, facts, failed = [], [], []
    try:
        sections, facts = parse_document(content, form)
    except ValueError as e:
        failed.append((form, e))
    for exhibit_type, description, raw in exhibits:
        try:
            sections.append(exhibit_section(exhibit_type, description, raw))
        except ValueError as e:
            failed.append((exhibit_type, e))
    return sections, facts, failed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reparse-all", action="store_true",
                    help="re-parse every stored document without Kafka, then exit")
    args = ap.parse_args()
    configure_logging()
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        if args.reparse_all:
            # a document the parser can't split (no headings) is logged and passed, as the
            # consumer does; anything else stops the run
            for accession_no in all_accessions(conn):
                try:
                    parse_one(conn, accession_no)
                except (ValueError, KeyError) as e:
                    log.error("skipping %s: %s", accession_no, e)
            return
        consume(conn)


def consume(conn: psycopg.Connection) -> None:
    topic = os.environ.get("PARSER_TOPIC") or TOPIC
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    consumer = Consumer(client_config({
        "group.id": os.environ.get("PARSER_GROUP") or GROUP_ID,
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
    }))
    consumer.subscribe([topic])
    serve_metrics()
    log.info("consuming %s", topic)
    try:
        while not stop.is_set():
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError.UNKNOWN_TOPIC_OR_PART:
                    continue  # topic not created yet: nothing has been produced to it
                raise KafkaException(msg.error())
            CONSUMED.labels(topic).inc()
            try:
                parse_one(conn, json.loads(msg.value())["accession_no"])
            except (ValueError, KeyError) as e:
                # TODO: route to a dead-letter topic instead of dropping
                SKIPPED.labels(topic, "invalid").inc()
                log.error("skipping %d:%d: %s", msg.partition(), msg.offset(), e)
            consumer.commit(msg, asynchronous=False)
    finally:
        consumer.close()
    log.info("stopped")


if __name__ == "__main__":
    main()
