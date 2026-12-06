"""Hourly recheck (`poller-recheck`): the filings EDGAR's latest-filings feed lists for today
and the previous filing day, against bronze; republishes only the missing ones.

Why the feed: it is the one EDGAR listing of today's filings with exact acceptance times and
the filer roles (the daily index only appears after the day; the full index is quarterly and
nightly). What the live poller misses is timing, not form types: bursts deeper than its walk,
its outages, and filings EDGAR lists late below entries already seen (accepted after 5:30 pm
ET, many are listed only the next morning, deep in the feed). So this walks every page back to
the start of the previous filing day (a weekday with filings in bronze: Friday on a Monday)
and compares each (accession_no, cik) row with bronze.filings and bronze.submission_filings
(completeness.missing, the nightly check's lookup). Entries accepted in the last GRACE are left
to the poller, so a filing it is publishing right now isn't taken from it.

Republished events carry `source: recheck` with the feed's own acceptance time and role, so
freshness metrics stay honest: only `feed` rows count as caught live and in latency, and the
status page shows these as caught later by the hourly check, with their typical lag (mostly
evening filings EDGAR lists only the next morning: the 06:05 run takes them, 12 hours or more
after acceptance). Each run is recorded in
ops.filing_rechecks (migration 169), including how far back the feed reached: `complete` is
false when the feed ended (or stopped paging, or MAX_PAGES) before the window's start. The
nightly daily-index check (`poller-backfill`) stays the final word.
"""

import argparse
import logging
import os
import time as clock_time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta

import httpx
import psycopg

from poller import completeness
from poller.daily_index import EASTERN
from poller.edgar import PAGE_SIZE, Filing, fetch_page
from poller.main import Publisher
from poller.producer import FilingProducer
from tributary_sec import sec_client
from tributary_telemetry import configure_logging

log = logging.getLogger("poller.recheck")

MAX_PAGES = 400  # 40,000 filer rows: two deadline days (the busiest, 2026-11-16, had ~16,000)
GRACE = timedelta(minutes=10)
KEEP_DAYS = 90  # ops.filing_rechecks rows kept

# The last weekday before `today` (ET) with a filing in bronze: the window's first day. An
# index scan backwards from today's start (filings_filed_at) that skips weekend strays.
_PREVIOUS_DAY = """
    SELECT (filed_at AT TIME ZONE 'America/New_York')::date
    FROM bronze.filings
    WHERE filed_at < %s
      AND extract(isodow FROM filed_at AT TIME ZONE 'America/New_York') < 6
    ORDER BY filed_at DESC
    LIMIT 1
"""

_RECORD = """
    INSERT INTO ops.filing_rechecks (checked_at, window_start, reached_back_to, complete, pages,
                                     listed, missing, republished)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""
_PRUNE = "DELETE FROM ops.filing_rechecks WHERE checked_at < %s"


@dataclass
class Listing:
    """The feed's entries back to `start`, newest first, one per (accession_no, cik)."""

    start: datetime
    filings: list[Filing] = field(default_factory=list)
    pages: int = 0
    reached_back_to: datetime | None = None  # how far back the feed's order reached (walk)
    complete: bool = False  # the walk reached `start`
    error: str | None = None  # a page after the first failed: the walk stopped there


@dataclass(frozen=True)
class Result:
    listing: Listing
    listed: int  # filer rows in the window, outside the grace period
    missing: list[Filing]

    @property
    def missing_accessions(self) -> int:
        return len({f.accession_no for f in self.missing})


def previous_weekday(day: date) -> date:
    day -= timedelta(days=1)
    while day.isoweekday() > 5:
        day -= timedelta(days=1)
    return day


def window_start(conn: psycopg.Connection | None, now: datetime) -> datetime:
    """Midnight ET of the previous filing day: the last weekday before today with a filing in
    bronze (a holiday has none), else the previous weekday."""
    today = datetime.combine(now.astimezone(EASTERN).date(), time(), EASTERN)
    day = None
    if conn is not None:
        row = conn.execute(_PREVIOUS_DAY, (today,)).fetchone()
        day = row[0] if row else None
    return datetime.combine(day or previous_weekday(today.date()), time(), EASTERN)


def walk(client: httpx.Client, start: datetime, max_pages: int = MAX_PAGES,
         page_size: int = PAGE_SIZE) -> Listing:
    """Every feed page until one lies wholly before `start`, the feed ends (EDGAR's empty page
    past its last entry: the feed holds ~5,100 filer rows, so a busy day's window is often
    longer), it stops paging (a page repeating the last) or `max_pages`. A page after the first
    that fails ends the walk with what it listed (`error`); a failed first page raises.

    `reached_back_to` is the oldest acceptance time among entries listed in the feed's order:
    EDGAR now and then re-lists an old filing among today's (2026-12-02: Goldman Sachs' 424B2
    accepted 2026-11-24, both filer rows, within the first 40 pages), and an entry older than
    one listed after it is such a re-listing, not how far back the walk got. Taking the oldest
    of all entries marked 3 of 9 runs complete that hadn't reached their window."""
    listing = Listing(start=start)
    found: dict[tuple[str, str], Filing] = {}
    last_keys: set[tuple[str, str]] = set()
    times: list[datetime] = []  # every entry's acceptance time, in the feed's order
    for n in range(max_pages):
        listing.pages += 1  # SEC requests, a failed one included
        try:
            page = fetch_page(client, n, page_size)
        except (httpx.HTTPError, ET.ParseError, ValueError) as e:
            if not n:
                raise
            listing.error = f"page {n + 1}: {type(e).__name__}: {e}"
            log.warning("feed page %d failed, the walk stops there: %s", n + 1, e)
            break
        keys = {f.key for f in page.filings}
        if n and keys and keys <= last_keys:
            log.warning("feed page %d repeats the last: the feed stopped paging", n + 1)
            break
        last_keys = keys
        for f in page.filings:
            found.setdefault(f.key, f)
            times.append(f.filed_at)
        if page.filings and all(f.filed_at < start for f in page.filings):
            listing.complete = True
            break
        if page.entries < page_size:  # the feed's end
            break
    listing.reached_back_to = in_order(times)
    listing.complete = listing.complete or (
        listing.reached_back_to is not None and listing.reached_back_to <= start)
    listing.filings = list(found.values())
    return listing


def in_order(times: Sequence[datetime]) -> datetime | None:
    """The oldest of `times` (newest first, the feed's order) that no later one is newer than:
    an entry older than one listed after it was re-listed out of order (walk)."""
    oldest, newest_after = None, None
    for t in reversed(times):
        if newest_after is None or t >= newest_after:
            oldest = t if oldest is None else min(oldest, t)
        newest_after = t if newest_after is None else max(newest_after, t)
    return oldest


def run(client: httpx.Client, producer: Publisher, start: datetime, now: datetime,
        missing: Callable[[Sequence[Filing]], list[Filing]], max_pages: int = MAX_PAGES,
        grace: timedelta = GRACE, page_size: int = PAGE_SIZE) -> Result:
    """List the window, find the rows bronze lacks, publish them as `recheck`."""
    listing = walk(client, start, max_pages, page_size)
    cutoff = now - grace
    listed = [f for f in listing.filings if start <= f.filed_at <= cutoff]
    absent = [replace(f, source="recheck") for f in missing(listed)]
    for f in reversed(absent):  # oldest first
        producer.publish(f)
    if undelivered := producer.flush():
        # no record of a republish Kafka didn't take: the run fails (KubeJobFailed) and the next
        # hour's finds the rows still missing
        raise RuntimeError(f"{undelivered} of {len(absent)} republished filings not delivered")
    return Result(listing=listing, listed=len(listed), missing=absent)


def recheck(conn: psycopg.Connection, client: httpx.Client, producer: Publisher,
            now: datetime, max_pages: int = MAX_PAGES, grace: timedelta = GRACE) -> Result:
    """One run, as `poller-recheck` runs it: the window, the walk, the republish, the record."""
    start = window_start(conn, now)
    result = run(client, producer, start, now,
                 lambda filings: completeness.missing(conn, filings),
                 max_pages=max_pages, grace=grace)
    record(conn, now, result)
    return result


def record(conn: psycopg.Connection, now: datetime, result: Result) -> None:
    """One ops.filing_rechecks row per run (counts only); rows past KEEP_DAYS go."""
    listing = result.listing
    with conn.transaction():
        conn.execute(_RECORD, (now, listing.start, listing.reached_back_to, listing.complete,
                               listing.pages, result.listed, result.missing_accessions,
                               len(result.missing)))
        conn.execute(_PRUNE, (now - timedelta(days=KEEP_DAYS),))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-pages", type=int, default=MAX_PAGES,
                    help=f"feed pages to read at most (default {MAX_PAGES})")
    ap.add_argument("--grace-minutes", type=float, default=GRACE.total_seconds() / 60,
                    help="leave entries accepted this recently to the live poller (default 10)")
    args = ap.parse_args()
    configure_logging()
    started = clock_time.monotonic()
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn, \
            sec_client(os.environ["SEC_USER_AGENT"]) as client:
        result = recheck(conn, client, FilingProducer(), datetime.now(UTC),
                         max_pages=args.max_pages,
                         grace=timedelta(minutes=args.grace_minutes))
    listing = result.listing
    log.info("recheck since %s: %d pages, %d filer rows listed, %d missing (%d filings) "
             "republished; reached back to %s (%s) in %.0fs",
             listing.start.isoformat(), listing.pages, result.listed, len(result.missing),
             result.missing_accessions,
             listing.reached_back_to.isoformat() if listing.reached_back_to else "nothing",
             "complete" if listing.complete else
             f"INCOMPLETE: {listing.error}" if listing.error else "INCOMPLETE",
             clock_time.monotonic() - started,
             extra={"pages": listing.pages, "listed": result.listed,
                    "missing": len(result.missing), "complete": listing.complete,
                    "error": listing.error})


if __name__ == "__main__":
    main()
