"""Store the results 6-Ks that ops.results_release (rules A-C, 095) missed, by what their covers say
(rule D, migration 183): 6-Ks of operating companies filed on or after --since, not stored, not
taken by rules A-C and not read before (ops.cover_checks), newest first.

    doc-fetcher-covers --silent --since 2015-11-17   # filers none of whose 6-Ks rules A-C take
    doc-fetcher-covers --since 2025-01-01 --limit 500

Each candidate costs two requests through the shared SEC limit, its index and its cover (the 6-K's
document); a results one also its exhibits, stored with the document in one transaction and queued
for documents.backfill (db.queue_parse), never documents.fetched, so parser-backfill parses it
behind no live filing. Every cover read is recorded in ops.cover_checks with rule D's answer, so a
stopped run resumes where it stopped. An HTTP error records nothing and moves on.
"""

import argparse
import logging
import os
from datetime import date

import httpx
import psycopg

from doc_fetcher.db import (
    Blob,
    cover_candidates,
    insert_document,
    insert_exhibit,
    queue_parse,
    record_cover,
    results_cover,
)
from doc_fetcher.index import cover_material, fetch_index, index_url, parse_index
from doc_fetcher.main import exhibit_bodies
from tributary_sec import sec_client
from tributary_telemetry import configure_logging

log = logging.getLogger("doc_fetcher.covers")


def backfill(conn: psycopg.Connection, client: httpx.Client,
             candidates: list[tuple[str, str]]) -> tuple[int, int]:
    """(covers read, results 6-Ks stored)."""
    read = stored = 0
    for accession, cik in candidates:
        try:
            page, page_url, _ = fetch_index(client, index_url(cik, accession))
            index = parse_index(page, "6-K", page_url)
            cover = client.get(index.url)
            cover.raise_for_status()
            results = results_cover(conn, cover_material(cover.content))
            bodies = exhibit_bodies(client, page, "6-K", page_url) if results else []
        except (httpx.HTTPError, ValueError) as e:
            log.error("%s: %s", accession, e)
            continue
        with conn.transaction():
            if results:
                insert_document(conn, accession, cik, "6-K", index, Blob.of(cover.content))
                for exhibit, content in bodies:
                    insert_exhibit(conn, accession, exhibit, content)
                queue_parse(conn, accession)
            record_cover(conn, accession, results)
        read += 1
        stored += results
        log.info("%s: %s", accession,
                 f"results, {len(bodies)} exhibits" if results else "not results")
    return read, stored


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="doc-fetcher-covers",
                                 description=" ".join(__doc__.split("\n\n")[0].split()))
    ap.add_argument("--since", type=date.fromisoformat, required=True, help="filed on or after")
    ap.add_argument("--silent", action="store_true",
                    help="only filers none of whose 6-Ks since --since rules A-C take")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)
    configure_logging()
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn, \
            sec_client(os.environ["SEC_USER_AGENT"]) as client:
        candidates = cover_candidates(conn, since=args.since, silent=args.silent,
                                      limit=args.limit)
        log.info("%d 6-Ks to read", len(candidates))
        read, stored = backfill(conn, client, candidates)
        log.info("%d covers read, %d results 6-Ks stored and queued for parsing", read, stored)


if __name__ == "__main__":
    main()
