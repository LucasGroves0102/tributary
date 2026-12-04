-- The nightly covers run's own record, for its pipeline output (db/DESIGN.md "235"). Found and
-- measured on hermes 2026-12-04 (finding 145), read-only.
--
-- Rule D (183, ops.results_cover: a 6-K whose cover lists its results) ran on the live path only,
-- and on doc-fetcher-covers, scheduled only as the owner's --silent history Job. Every fallback
-- decided 6-Ks with rules A-C alone: the crawl's plan (095, 204), and so a live fetch that gave up
-- after its retries (187), a retry a consumer restart lost, and a 6-K that reached bronze only
-- through the daily index. XP Inc.'s 3Q26 releases (0000950103-26-017560/61/62, dp256943_6k-er.htm,
-- "FORM 6-K", dated the filing day; its 3Q25 dp237481_6k-3q25.htm was taken) came by the daily
-- index on 2026-11-17 and are stored nowhere, nor Suncor's 2026 ones (su-20261103x6k.htm, dated
-- the day before filing); --silent leaves both filers out (one 6-K rules A-C took is enough). In the
-- 60 days to 2026-12-03, rules A-C rejected 4,248 6-Ks of 1,004 operating filers (about 104 a
-- filing day), none stored: 3,247 came live, 1,001 only by the daily index (none since the hourly
-- recheck began on 2026-11-30).
--
-- doc-fetcher-covers --days 7 now runs nightly (Helm covers-recent, 07:30 New York, after the
-- 05:30 submissions load and the 6 am feed): every filer's 6-Ks of the last week rules A-C reject,
-- unstored, that nothing has decided. The live path records its own rule D answers in
-- ops.cover_checks (a yes in the document's transaction), so a night reads only what it left:
-- daily-index arrivals, given-up fetches, lost retries (a handful; about 600 covers, 1,200 requests
-- on the first night). The crawl's plan is unchanged: a recorded yes is always stored, so no cover
-- check names a 6-K for the crawl to fetch.
--
-- 1. ops.cover_runs: each finished doc-fetcher-covers run (any window), written by doc-fetcher.
-- 2. ops.pipeline_outputs: 171's view, the row marked 235 (daily: 30 hours, as 171's daily jobs).
--
-- Locks: CREATE TABLE (catalog only); CREATE OR REPLACE VIEW takes the view's lock for a moment
-- (doc-crawler reads it each round). Undo: 171's view, then DROP TABLE ops.cover_runs.

SET LOCAL lock_timeout = '3s';

-- 1. Each finished run ------------------------------------------------------------------------------
CREATE TABLE ops.cover_runs (
    id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_at     timestamptz NOT NULL DEFAULT now(),
    since      date        NOT NULL,  -- the run's window: 6-Ks filed on or after
    candidates int         NOT NULL,  -- 6-Ks rules A-C reject, unstored, not decided
    read       int         NOT NULL,  -- covers read and decided (an HTTP error: not read)
    stored     int         NOT NULL   -- results 6-Ks stored by their cover
);

-- 2. ops.pipeline_outputs: 171's body, the row marked 235 -----------------------------------------
CREATE OR REPLACE VIEW ops.pipeline_outputs AS
WITH o (output, cronjob, evidence_at, max_age, judged) AS (
    VALUES
    ('filings recheck', 'filings-recheck',
     (SELECT max(checked_at) FROM ops.filing_rechecks), interval '3 hours',
     ops.recheck_expected(now())),
    ('daily index check', 'backfill',
     (SELECT max(checked_at) FROM ops.filing_completeness), interval '30 hours', true),
    ('submissions history', 'submissions',
     (SELECT max(finished_at) FROM bronze.submissions_loads), interval '4 days', true),
    ('company identity', 'companies',
     (SELECT max(run_at) FROM ops.company_loads), interval '30 hours', true),
    -- the bulk job's own check: bronze.company_facts.last_checked_at is also written by the
    -- financials job (the tracked companies, nightly), which kept it fresh with the bulk job
    -- stopped, and each job updates rows the other inserted (on hermes both sources' latest
    -- check was the bulk run's, 2026-12-03 10:05:56 UTC). checked_at moves with an unchanged
    -- zip (304) too: updated_at only with a new one, which the SEC skips at weekends.
    ('companyfacts', 'financials-bulk',
     (SELECT max(checked_at) FROM bronze.bulk_loads), interval '30 hours', true),
    ('extremes', 'financials-bulk',
     (SELECT max(refreshed_at) FROM ops.extremes), interval '30 hours', true),
    ('coverage', 'financials-bulk',
     (SELECT max(run_at) FROM ops.coverage_runs), interval '30 hours', true),
    ('trust count', 'financials-bulk',
     (SELECT max(run_at) FROM ops.trust_runs), interval '30 hours', true),
    -- each run that finishes its own work records every catch-up kind it owns
    ('segments and gold catch-up', 'segments',
     (SELECT max(run_at) FROM ops.catchup_runs
       WHERE kind IN ('check_segments', 'check_financials', 'gold', 'known')),
     interval '4 hours', true),
    ('search index and What changed', 'section-index',
     (SELECT max(run_at) FROM ops.catchup_runs
       WHERE kind IN ('parser', 'passages', 'diffs', 'check_sections', 'statements', 'releases',
                      'gate')),
     interval '4 hours', true),
    ('business peers', 'business-peers',
     (SELECT max(computed_at) FROM gold.business_profiles), interval '8 days', true),
    -- 235: the nightly covers run records every run, one that found nothing to read included
    ('6-K covers', 'covers-recent',
     (SELECT max(run_at) FROM ops.cover_runs), interval '30 hours', true)
)
SELECT output, cronjob, evidence_at, max_age,
       extract(epoch FROM now() - evidence_at)::float8 AS age_seconds,
       ops.output_stale(evidence_at, max_age, judged, now()) AS stale
FROM o;
