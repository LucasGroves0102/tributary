-- Every scheduled job's own output, and whether it is overdue (alert PipelineOutputStale).
--
-- A job can fail for weeks without an alert that reaches anyone, or succeed while writing
-- nothing. Found 2026-12-02: the trust count (168) had never recorded a run (ops.trust_runs empty:
-- the bulk job's refresh_quietly swallowed the error every night), and the hourly filings
-- recheck (169) recorded 9 runs of ~69 (it died at the end of EDGAR's feed). Neither had a check:
-- KubeJobFailed sees a failed Job, not a job that succeeds having done nothing, and nothing saw
-- the trust count at all. This view reads each job's own record of its last run, so a job that
-- fails, is suspended, never scheduled, or skips its work all show the same way: its output is
-- older than its schedule allows.
--
-- Allowed ages, from the schedules (deploy/helm/tributary README) and the run logs on hermes
-- (2026-11-16 to 2026-12-03): segments and section-index run hourly, largest gap between runs
-- 1 h 22 min (2,214 and 1,553 runs): 4 hours. Coverage nightly, largest gap 24 h 07 min: daily
-- outputs 30 hours. The submissions load skips a night when the SEC hasn't changed
-- submissions.zip (none recorded on 2026-11-29 and 11-30): 4 days. The recheck runs weekdays
-- 06:05-23:05 New York, so it is judged only weekdays from 09:00 New York. The companies job
-- (company identity, nightly at 03:00 New York) recorded no run at all: silver.companies'
-- updated_at moves only when a company changes. It now records each load in ops.company_loads:
-- 30 hours.
--
-- The bulk companyfacts job records each check of companyfacts.zip in bronze.bulk_loads.checked_at,
-- an unchanged zip (304) included: the SEC rebuilds it on weeknights only (on hermes no new zip
-- reached the Sunday and Monday 10:00 UTC runs from 2026-11-15 to 12-01, nor Thanksgiving's), so
-- updated_at, which moves only with a new zip, is 72 hours old every Monday morning.
--
-- Read by doc-crawler (gauges, like the catch-up's) and by ops-exporter when it is enabled.
-- Lock impact: new objects, and one nullable column on bronze.bulk_loads (one row).

SET LOCAL lock_timeout = '30s';

-- When the recheck is expected to have run in the last 3 hours (pure, inlinable).
CREATE FUNCTION ops.recheck_expected(p_at timestamptz)
RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT extract(isodow FROM p_at AT TIME ZONE 'America/New_York') <= 5
       AND (p_at AT TIME ZONE 'America/New_York')::time >= time '09:00'
$$;

-- An output is stale when it is judged now and its last evidence is missing or too old.
CREATE FUNCTION ops.output_stale(p_evidence_at timestamptz, p_max_age interval,
                                 p_judged boolean, p_at timestamptz)
RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT p_judged AND (p_evidence_at IS NULL OR p_at - p_evidence_at > p_max_age)
$$;

-- The bulk job's own record of its last check of companyfacts.zip (facts_fetcher.bulk.checked).
ALTER TABLE bronze.bulk_loads ADD COLUMN checked_at timestamptz;
UPDATE bronze.bulk_loads SET checked_at = updated_at;

-- The companies job's own record of each run (company-loader's load, one transaction with it).
CREATE TABLE ops.company_loads (
    id                 bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_at             timestamptz NOT NULL DEFAULT now(),
    companies          int         NOT NULL,
    tracked            int         NOT NULL,
    tickers_opened     int         NOT NULL,
    tickers_closed     int         NOT NULL,
    companies_merged   int         NOT NULL,
    companies_relinked int         NOT NULL
);

CREATE VIEW ops.pipeline_outputs AS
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
     (SELECT max(computed_at) FROM gold.business_profiles), interval '8 days', true)
)
SELECT output, cronjob, evidence_at, max_age,
       extract(epoch FROM now() - evidence_at)::float8 AS age_seconds,
       ops.output_stale(evidence_at, max_age, judged, now()) AS stale
FROM o;

COMMENT ON VIEW ops.pipeline_outputs IS
    'Each scheduled job''s last recorded output and whether it is overdue (migration 171)';

GRANT SELECT ON ops.pipeline_outputs TO ops_reader;
