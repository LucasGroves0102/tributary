"""Store the results 6-Ks that ops.results_release (rules A-C, 095) missed, by what their covers say
(rule D, migration 183): 6-Ks (and since 258 6-K/As) of operating companies filed on or after
--since (or in the last --days days), not stored, not taken by rules A-C and not read before
(ops.cover_checks), newest first.

    doc-fetcher-covers --days 7                       # nightly (Helm covers-recent)
    doc-fetcher-covers --since 2015-11-17 --silent-before 2025-01-01   # history (covers-backfill)
    doc-fetcher-covers --silent --since 2015-11-17   # filers none of whose 6-Ks rules A-C take
    doc-fetcher-covers --since 2025-01-01 --limit 500

The nightly run is the fallback for a 6-K or 6-K/A rules A-C reject that the live path didn't
decide (the live path asks rule D of both): one
that reached bronze only through the daily index, whose live fetch gave up after its retries, or
whose retry a consumer restart lost (235). The crawl's plan never takes such a 6-K (rules A-C
only); the live path records its own rule D answers in ops.cover_checks, so the nightly run reads
only what it left. --silent and --silent-before bound a history run: only filers none of whose
6-Ks rules A-C take, for every 6-K or for those filed before the day.

Each candidate costs two requests through the shared SEC limit, its index and its cover (the 6-K's
document); a results one also its exhibits, stored with the document in one transaction and queued
for documents.backfill (db.queue_parse), never documents.fetched, so parser-backfill parses it
behind no live filing. Every cover read is recorded in ops.cover_checks with rule D's answer, so a
stopped run resumes where it stopped; each run that finishes is recorded in ops.cover_runs (235,
ops.pipeline_outputs). An HTTP error records nothing and moves on: the next run retries it.
"""

import argparse
import contextlib
import logging
import os
from collections.abc import Callable
from datetime import date, timedelta

import httpx
import psycopg

from doc_fetcher.db import (
    Blob,
    cover_candidates,
    insert_document,
    insert_exhibit,
    queue_parse,
    record_cover,
    record_cover_run,
    results_cover,
)
from doc_fetcher.index import (
    cover_material,
    fetch_index,
    index_url,
    note_left_out,
    parse_index,
)
from doc_fetcher.main import exhibit_bodies
from tributary_sec import sec_client
from tributary_telemetry import configure_logging

log = logging.getLogger("doc_fetcher.covers")


def backfill(conn: psycopg.Connection, client: httpx.Client,
             candidates: list[tuple[str, str, str]]) -> tuple[int, int]:
    """(covers read, results 6-Ks stored); candidates (accession, CIK, form: 6-K or 6-K/A)."""
    read = stored = 0
    for accession, cik, form in candidates:
        try:
            page, page_url, _ = fetch_index(client, index_url(cik, accession))
            index = parse_index(page, form, page_url)
            cover = client.get(index.url)
            cover.raise_for_status()
            results = results_cover(conn, cover_material(cover.content))
            bodies = exhibit_bodies(client, page, form, page_url) if results else []
            if results:
                note_left_out(page, form, page_url, accession)
        except (httpx.HTTPError, ValueError) as e:
            log.error("%s: %s", accession, e)
            continue
        with conn.transaction():
            if results:
                insert_document(conn, accession, cik, form, index, Blob.of(cover.content))
                for exhibit, content in bodies:
                    insert_exhibit(conn, accession, exhibit, content)
                queue_parse(conn, accession)
            record_cover(conn, accession, results)
        read += 1
        stored += results
        log.info("%s: %s", accession,
                 f"results, {len(bodies)} exhibits" if results else "not results")
    return read, stored


def run(conn: psycopg.Connection, client: httpx.Client, *, since: date, silent: bool = False,
        silent_before: date | None = None, limit: int | None = None) -> tuple[int, int, int]:
    """(candidates, covers read, results 6-Ks stored); the run is recorded in ops.cover_runs."""
    candidates = cover_candidates(conn, since=since, silent=silent, silent_before=silent_before,
                                  limit=limit)
    log.info("%d 6-Ks to read, filed since %s", len(candidates), since)
    read, stored = backfill(conn, client, candidates)
    record_cover_run(conn, since, len(candidates), read, stored)
    log.info("%d covers read, %d results 6-Ks stored and queued for parsing", read, stored)
    return len(candidates), read, stored


def arguments(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="doc-fetcher-covers",
                                 description=" ".join(__doc__.split("\n\n")[0].split()))
    window = ap.add_mutually_exclusive_group(required=True)
    window.add_argument("--since", type=date.fromisoformat, help="filed on or after")
    window.add_argument("--days", type=int, help="filed in the last DAYS days (the nightly run)")
    silent = ap.add_mutually_exclusive_group()
    silent.add_argument("--silent", action="store_true",
                        help="only filers none of whose 6-Ks since --since rules A-C take")
    silent.add_argument("--silent-before", type=date.fromisoformat, default=None,
                        help="as --silent for 6-Ks filed before this day; every filer's after")
    ap.add_argument("--limit", type=int, default=None)
    return ap.parse_args(argv)


def main(argv: list[str] | None = None, *, conn: psycopg.Connection | None = None,
         client: httpx.Client | None = None,
         today: Callable[[], date] = date.today) -> None:
    """The entry point; `conn`, `client` and `today` are injected by tests (DATABASE_URL, the
    shared SEC client and the clock otherwise)."""
    args = arguments(argv)
    since = args.since or today() - timedelta(days=args.days)
    configure_logging()
    with contextlib.ExitStack() as stack:
        if conn is None:
            conn = stack.enter_context(psycopg.connect(os.environ["DATABASE_URL"],
                                                       autocommit=True))
        if client is None:
            client = stack.enter_context(sec_client(os.environ["SEC_USER_AGENT"]))
        run(conn, client, since=since, silent=args.silent, silent_before=args.silent_before,
            limit=args.limit)


if __name__ == "__main__":
    main()
