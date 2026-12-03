-- ops.feed_status() reads the live paths only (db/DESIGN.md "189"). Found on hermes 2026-12-03,
-- read-only.
--
-- 026's two timestamps, the public /v1/status that the uptime check reads and the status page's
-- "Newest filing listed here", were max(filed_at) and max(ingested_at) over every bronze row. The
-- nightly completeness check republishes from EDGAR's daily index at about 2 am New York, mostly
-- filings EDGAR released days or years after filing (CORRESP, UPLOAD): on 2026-12-03 the newest
-- ingested row was a daily-index one at 07:00 UTC, while the live feed's newest was 02:58. So every
-- night the "newest filing listed" moved to 2 am whatever the live path did, and the uptime
-- check's 4-day off-hours limit measured the nightly job, not the poller.
--
-- Now both read rows of the live paths only: the feed's and the hourly recheck's (a missing source
-- is a feed row, as everywhere since 016). Same signature: grants kept. 25 ms on hermes (bronze
-- holds ~160,000 filer rows). Undo: 026's body.

SET LOCAL lock_timeout = '3s';

CREATE OR REPLACE FUNCTION ops.feed_status(OUT last_accepted_at timestamptz,
                                           OUT last_ingested_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT max(filed_at), max(ingested_at)
    FROM bronze.filings
    WHERE coalesce(payload->>'source', 'feed') IN ('feed', 'recheck')
$$;
