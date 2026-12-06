"""Fetch the exhibits a stored filing's form keeps (index.EXHIBITS) for stored filings that have
none yet, and queue each one that gained exhibits for re-parsing (make exhibits; on hermes a Job).

    doc-fetcher-exhibits                                # every stored 8-K without exhibits
    doc-fetcher-exhibits --items 2.02 --since 2016-01-01  # earnings 8-Ks only
    doc-fetcher-exhibits --form 10-K --coverage         # 10-Ks ops.coverage says lack their EX-13
    doc-fetcher-exhibits --form 40-F --cover-only       # 40-Fs stored as their cover (211)
    doc-fetcher-exhibits --form 6-K --linked            # 6-Ks stored as their cover (176)

Each filing costs one index request plus one per exhibit, through the shared SEC limit. A filing
that gained exhibits is queued for documents.backfill (doc_fetcher.db.queue_parse), never
documents.fetched, so parser-backfill re-parses it with its exhibits behind no live filing.
"""

import argparse
import logging
import os
from datetime import date

import httpx
import psycopg

from doc_fetcher.db import (
    filings_linking_exhibits,
    filings_without_exhibits,
    insert_exhibit,
    queue_parse,
)
from doc_fetcher.index import EXHIBITS, fetch_index, index_url, note_left_out
from doc_fetcher.main import exhibit_bodies
from tributary_sec import sec_client
from tributary_telemetry import configure_logging

log = logging.getLogger("doc_fetcher.exhibits")


def backfill(conn: psycopg.Connection, client: httpx.Client,
             pending: list[tuple[str, str, str]]) -> tuple[int, int]:
    """(filings that gained exhibits, exhibits stored). A filing's exhibits are all fetched, then
    stored with its parse request in one transaction; an HTTP error skips the filing."""
    filings = stored = 0
    for accession, cik, form in pending:
        try:
            page, page_url, _ = fetch_index(client, index_url(cik, accession))
            bodies = exhibit_bodies(client, page, form, page_url)
            note_left_out(page, form, page_url, accession)
        except httpx.HTTPError as e:
            log.error("%s: %s", accession, e)
            continue
        if bodies:
            with conn.transaction():
                for exhibit, content in bodies:
                    insert_exhibit(conn, accession, exhibit, content)
                queue_parse(conn, accession)
            filings += 1
            stored += len(bodies)
        log.info("%s: %d exhibits", accession, len(bodies))
    return filings, stored


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="doc-fetcher-exhibits",
                                 description=" ".join(__doc__.split("\n\n")[0].split()))
    ap.add_argument("--form", default="8-K", choices=sorted(EXHIBITS))
    ap.add_argument("--items", nargs="*", default=None,
                    help="8-K items, e.g. 2.02: only filings the submissions data lists with one")
    ap.add_argument("--since", type=date.fromisoformat, default=None, help="filed on or after")
    ap.add_argument("--coverage", action="store_true",
                    help="only filings an ops.coverage statements_exhibit gap names")
    ap.add_argument("--cover-only", action="store_true",
                    help="only filings an ops.section_findings cover_only finding names (40-Fs"
                         " stored as their cover), whether or not an exhibit is stored")
    ap.add_argument("--linked", action="store_true",
                    help="only filings with no exhibit stored whose stored primary document links"
                         " another HTML file of the filing (176: 6-Ks stored as their cover)")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)
    configure_logging()
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn, \
            sec_client(os.environ["SEC_USER_AGENT"]) as client:
        if args.linked:
            pending = filings_linking_exhibits(conn, args.form, since=args.since,
                                               limit=args.limit)
        else:
            pending = filings_without_exhibits(conn, args.form, items=args.items,
                                               since=args.since, coverage=args.coverage,
                                               cover_only=args.cover_only, limit=args.limit)
        log.info("%d %s filings without exhibits", len(pending), args.form)
        filings, stored = backfill(conn, client, pending)
        log.info("%d filings gained %d exhibits, queued for re-parsing", filings, stored)


if __name__ == "__main__":
    main()
