-- The first history load's acceptance times, finished (db/DESIGN.md "190"). Found and measured on
-- hermes 2026-12-03, read-only.
--
-- 016 meant to mark the early doc-fetcher-seed rows (no `source`, acceptance time the Eastern
-- offset late) `seed` and correct them, matching them against bronze.submission_filings. Those
-- times were themselves the offset early (finding fixed by 170), so the rows were 8-10 hours
-- apart and 016 matched none. On hermes 185 rows have no source, all from one load on 2026-10-19
-- 18:49 UTC (16 companies' 10-K/10-Q/8-Ks of 2024-11 to 2026-10); 140 of them are exactly the
-- offset late (NVIDIA's 10-K 0001045810-26-000021: 2026-02-26 02:42:19 UTC for the SEC's
-- 21:42:19Z; Costco's 10-K served as accepted at 1:13 am ET), the other 45 exact. silver.filings
-- served them as `feed` with those times; their filing dates come from the submissions data and
-- are right.
--
-- bronze.correct_seed_times() corrects every row without a source whose time, read as an Eastern
-- wall clock, is the SEC's acceptance time (bronze.submission_accepted_at, 170): filed_at (column
-- and payload) becomes that time and source `seed`. A feed row is never the offset off the SEC's
-- time, and a corrected row has a source, so it is idempotent. Called once here: 140 rows of
-- ~160,000 on hermes, well under a second. The 45 exact rows keep no source (read as feed, as
-- topics.md says rows before the field were): their times are right and they are older than every
-- window that counts feed rows.

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION bronze.correct_seed_times() RETURNS integer
LANGUAGE sql AS $$
    WITH c AS (
        SELECT f.accession_no, f.cik,
               (f.filed_at AT TIME ZONE 'America/New_York') AT TIME ZONE 'UTC' AS fixed
        FROM bronze.filings f
        JOIN bronze.submission_filings h USING (accession_no, cik)
        WHERE NOT f.payload ? 'source'
          AND (f.filed_at AT TIME ZONE 'America/New_York') AT TIME ZONE 'UTC'
              = bronze.submission_accepted_at(h.accepted_at, h.accepted_utc)
    ), u AS (
        UPDATE bronze.filings f
        SET filed_at = c.fixed,
            payload = f.payload || jsonb_build_object(
                'source', 'seed',
                'filed_at', to_char(c.fixed AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'))
        FROM c
        WHERE f.accession_no = c.accession_no AND f.cik = c.cik
        RETURNING 1
    )
    SELECT count(*)::integer FROM u
$$;
REVOKE ALL ON FUNCTION bronze.correct_seed_times() FROM PUBLIC;

SELECT bronze.correct_seed_times();
