-- The status figures' latency within EDGAR's listing hours (db/DESIGN.md "186"). Found and
-- measured on hermes 2026-12-03, read-only.
--
-- ops.public_ingest (028) times every live-feed filing of the last 7 days from EDGAR's acceptance
-- to bronze. EDGAR lists a filing accepted on a weekday 6 am-5:30 pm New York time as it accepts it,
-- and most accepted later (or on a weekend) only at 6 am the next business day (insiders' Forms
-- 3/4/5/144 at once: 810 of 810 evening ones within the hour, 87 of 751 others), so the p95 is
-- EDGAR's overnight hold: the sign-in page read "typically 52s from EDGAR to here; 95% within 5h 50m".
-- Over the 7 days to 2026-12-03: 13,805 feed filings, p50 51.8 s, p95 20,959 s; the 12,189
-- accepted in listing hours p50 51.0 s, p95 77.8 s, none over an hour.
--
-- 1. ops.edgar_listing_hours(ts): the one rule for those hours (weekday, 06:00 to before 17:30 New
--    York time). Pure; SECURITY INVOKER.
-- 2. ops.public_ingest gains in_hours, in_hours_p50_seconds, in_hours_p95_seconds (the feed
--    filings accepted in listing hours); its other columns are unchanged. Dropped and created (its
--    OUT columns change), with 028's owner rights, REVOKE and GRANT.
--
-- Locks on hermes: catalog only (two functions). Nothing stored changes. Undo: 028's body of
-- ops.public_ingest (drop, create, REVOKE, GRANT) and DROP FUNCTION ops.edgar_listing_hours.

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION ops.edgar_listing_hours(p_at timestamptz) RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT extract(isodow FROM p_at AT TIME ZONE 'America/New_York') < 6
       AND (p_at AT TIME ZONE 'America/New_York')::time >= time '06:00'
       AND (p_at AT TIME ZONE 'America/New_York')::time < time '17:30'
$$;

DROP FUNCTION ops.public_ingest();

CREATE FUNCTION ops.public_ingest(
    OUT window_start timestamptz,
    OUT filings bigint,                -- distinct accessions accepted in the window, any source
    OUT via_feed bigint,               -- of those, caught by the live poller (source feed)
    OUT p50_seconds float8,            -- EDGAR acceptance → bronze, feed filings only
    OUT p95_seconds float8,
    OUT in_hours bigint,               -- 186: feed filings accepted in EDGAR's listing hours
    OUT in_hours_p50_seconds float8,   --      (ops.edgar_listing_hours), their p50 and p95
    OUT in_hours_p95_seconds float8)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    WITH a AS (
        SELECT f.accession_no,
               bool_or(f.payload->>'source' = 'feed') AS live,
               min(f.filed_at) FILTER (WHERE f.payload->>'source' = 'feed') AS accepted_at,
               min(f.ingested_at) FILTER (WHERE f.payload->>'source' = 'feed') AS bronze_at
        FROM bronze.filings f
        WHERE f.filed_at >= now() - interval '7 days'
        GROUP BY f.accession_no
    ), b AS (
        SELECT a.live, extract(epoch FROM a.bronze_at - a.accepted_at)::float8 AS seconds,
               a.live AND ops.edgar_listing_hours(a.accepted_at) AS in_hours
        FROM a
    )
    SELECT now() - interval '7 days',
           count(*),
           count(*) FILTER (WHERE live),
           percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds) FILTER (WHERE live),
           percentile_cont(0.95) WITHIN GROUP (ORDER BY seconds) FILTER (WHERE live),
           count(*) FILTER (WHERE in_hours),
           percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds) FILTER (WHERE in_hours),
           percentile_cont(0.95) WITHIN GROUP (ORDER BY seconds) FILTER (WHERE in_hours)
    FROM b
$$;
REVOKE ALL ON FUNCTION ops.public_ingest() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ops.public_ingest() TO query_api;  -- USAGE on ops: 023
