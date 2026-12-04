-- Failed live document fetches, one row per attempt (db/DESIGN.md "187"). Found and measured on
-- hermes 2026-12-03, read-only.
--
-- doc-fetcher dropped a filing in scope whose fetch failed (an SEC error, a page it couldn't
-- read, a database error on its data): a log line and a counter, then the crawl's next plan (every
-- 6 hours) took it. Over the 14 weekdays from 2026-11-10 to 2026-12-01, of 4,359 10-Ks, 10-Qs and
-- material 8-Ks accepted in EDGAR's listing hours, 201 were stored by the crawl instead, a median
-- 2.6 hours after acceptance: 1-3.4% a normal day, 81 of 265 on 2026-11-23 and 42 of 190 on
-- 2026-11-24. Nothing stored the errors, so the cause can't be read now.
--
-- doc-fetcher now retries a failed fetch itself (2 min, 10 min, 30 min, an hour; retry.py) and
-- records every failed attempt here: the error as raised, at most 500 characters. `retrying` is
-- false on the last one: the crawl's next plan takes the filing. Written by doc-fetcher only, not
-- streamed, no reader but people: about 10-100 rows a weekday, kept (no purge needed at that size).
--
-- Locks: CREATE TABLE (catalog only). Undo: DROP TABLE ops.live_fetch_failures.

SET LOCAL lock_timeout = '3s';

CREATE TABLE ops.live_fetch_failures (
    accession_no text        NOT NULL,
    attempt      smallint    NOT NULL CHECK (attempt >= 1),  -- 1: the first fetch; then retries
    cik          text        NOT NULL,
    form         text        NOT NULL,
    reason       text        NOT NULL CHECK (reason IN ('sec', 'invalid', 'db')),
    error        text        NOT NULL,
    retrying     boolean     NOT NULL,  -- false: the last attempt; left to the crawl's plan
    failed_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (accession_no, attempt)
);
CREATE INDEX live_fetch_failures_failed_at ON ops.live_fetch_failures (failed_at);
