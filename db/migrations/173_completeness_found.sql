-- The nightly completeness check's public figure kept only each day's latest re-check (db/DESIGN.md
-- "173"). poller-backfill checks a rolling window of days every night and upserts each day's row
-- (027: `missing` is what that night's check found), so the night after a check republishes a
-- day's missing filings its row reads 0. ops.public_completeness (028) sums `missing`, and the
-- status page and the README said 131 (one day) and 92 of 83,877 (one day) while bronze holds the
-- check's republished rows on 20 of the 20 days in the window. Measured on hermes 2026-12-03,
-- read-only: rows from EDGAR's daily index (source 'daily-index') by filing day, 2026-11-02 to
-- 12-01: 5,769 accessions (2,812 on 2026-11-16, the busiest day, before the hourly recheck), every
-- table row of those days at 0 but 12-01's 131 (SEC correspondence released under older dates).
--
-- 1. ops.filing_completeness.found_missing / found_republished: the most any check of the day found
--    absent and republished (normally the first: it republishes them, and later checks find them
--    there). poller's completeness.record keeps the larger on each re-check; `missing` and
--    `republished` stay the latest check's (027), what is still absent.
-- 2. Their history, from bronze: each day's accessions and rows the checks republished, by the
--    filing day the index gives them (a row listed in a later day's index under an older date
--    counts on its own day), or the table's own count where that is larger (12-01: 131 against 3).
-- 3. ops.public_completeness (028's columns, the status page's `completeness`) sums the found
--    counts: missing 131 -> 5,769, days_with_missing 1 -> 20 on hermes.
--
-- Locks on hermes: ADD COLUMN with a constant default (catalog only), UPDATE of the table's 39 rows,
-- CREATE OR REPLACE of the view (columns added last) and the function. Nothing re-processed; no
-- version bumped. Backout: none needed (the old function body ignores the new columns).

SET LOCAL lock_timeout = '3s';

ALTER TABLE ops.filing_completeness
    ADD COLUMN found_missing integer NOT NULL DEFAULT 0,      -- the most a check of the day found
    ADD COLUMN found_republished integer NOT NULL DEFAULT 0;  -- (accession, filer) rows it sent

UPDATE ops.filing_completeness c
SET found_missing = greatest(c.missing, x.accessions),
    found_republished = greatest(c.republished, x.rows)
FROM ops.filing_completeness d
CROSS JOIN LATERAL (
    SELECT count(DISTINCT f.accession_no)::integer AS accessions, count(*)::integer AS rows
    FROM bronze.filings f
    WHERE f.payload->>'source' = 'daily-index'
      AND f.filed_at >= d.day::timestamp AT TIME ZONE 'America/New_York'
      AND f.filed_at < (d.day + 1)::timestamp AT TIME ZONE 'America/New_York'
) x
WHERE d.day = c.day;

CREATE OR REPLACE VIEW ops.filing_completeness_status AS
SELECT day, indexed, missing, republished, checked_at, found_missing, found_republished
FROM ops.filing_completeness;

CREATE OR REPLACE FUNCTION ops.public_completeness(
    OUT window_start date,
    OUT days bigint,              -- days checked in the window (0 until the first nightly run)
    OUT indexed bigint,           -- accessions in those days' EDGAR master indexes
    OUT missing bigint,           -- 173: accessions a check of the day found absent from bronze
    OUT republished bigint,       -- 173: (accession, filer) rows it republished to filings.raw
    OUT days_with_missing bigint,
    OUT last_checked_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT (now() AT TIME ZONE 'America/New_York')::date - 30,
           count(*), sum(indexed), sum(found_missing), sum(found_republished),
           count(*) FILTER (WHERE found_missing > 0), max(checked_at)
    FROM ops.filing_completeness
    WHERE day >= (now() AT TIME ZONE 'America/New_York')::date - 30
$$;
