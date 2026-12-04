-- Acceptance times from the SEC's submissions data were 4-5 hours early, every one of them.
--
-- tributary_sec.acceptance_time shifted the SEC's acceptanceDateTime by the US Eastern offset,
-- after saved responses of 2026-10 that read 4-5 hours ahead of UTC. Every production load got
-- UTC (as labelled), so every bronze.submission_filings.accepted_at stored up to 2026-12-02 is
-- exactly the Eastern offset early. Measured on hermes 2026-12-03: all 143,849 filer rows the live
-- feed also caught (its own exact time) were 4 h (EDT) or 5 h (EST) early, none exact, from every
-- load day (10-24 to 12-02); rows only the initial load of 2026-10-20 wrote put 10.5% of
-- acceptances at 01:00-05:59 ET, when EDGAR accepts nothing (1.8% at 17:00-21:59, the after-close
-- rush). Recorded 2026-12-02: data.sec.gov gives NVIDIA's Form 4 0001696841-26-000016
-- 2026-11-23T21:54:28.000Z, the feed's 16:54:28 EST; stored was 16:54:28Z.
--
--   bronze.submission_filings.accepted_utc  true on rows the fixed loader writes (a catalog-only
--                                           column: no rewrite); NULL = stored 4-5 hours early
--   bronze.submission_accepted_at(t, utc)   the one rule: an unmarked time is the Eastern wall
--                                           clock written as UTC, so read it back as Eastern time
--   silver.filings                          169's view through the rule: every reader (the API's
--                                           filings, events, alerts, portfolio) is right from this
--                                           migration on, before any row is rewritten
--   bronze.correct_acceptance_times(n)      rewrites the next n CIKs' unmarked rows (optional:
--                                           the owner runs it; ~27.5 million rows, budget in
--                                           db/README.md "Acceptance times")
--
-- Locks on hermes: ADD COLUMN without a default and CREATE OR REPLACE VIEW take brief ACCESS
-- EXCLUSIVE locks (no rewrite, no index build); lock_timeout so a long reader fails this
-- migration (the deploy can be retried) instead of queueing every reader behind it.

SET LOCAL lock_timeout = '30s';

ALTER TABLE bronze.submission_filings ADD COLUMN accepted_utc boolean;

COMMENT ON COLUMN bronze.submission_filings.accepted_utc IS
    'true: accepted_at is the SEC''s UTC time; NULL: loaded before 2026-12-02, 4-5 hours early '
    '(read through bronze.submission_accepted_at, migration 170)';

-- Inlinable (a single SELECT, immutable): timezone(text, timestamptz) and timezone(text,
-- timestamp) are immutable. A shifted value S = T + offset(T) holds T's Eastern wall clock in
-- UTC digits; read as Eastern time it is T again (EDGAR accepts nothing near the DST change).
CREATE FUNCTION bronze.submission_accepted_at(p_accepted_at timestamptz, p_utc boolean)
RETURNS timestamptz
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN p_utc THEN p_accepted_at
                ELSE (p_accepted_at AT TIME ZONE 'UTC') AT TIME ZONE 'America/New_York' END
$$;

-- 169's body; both reads of h.accepted_at go through the rule.
CREATE OR REPLACE VIEW silver.filings AS
SELECT f.accession_no,
       f.cik,
       k.company_id,
       f.form_type AS form,
       coalesce(h.filing_date, (f.filed_at AT TIME ZONE 'America/New_York')::date)
           AS filing_date,
       CASE WHEN coalesce(f.payload->>'source', 'feed') IN ('feed', 'seed', 'recheck')
            THEN f.filed_at
            ELSE bronze.submission_accepted_at(h.accepted_at, h.accepted_utc) END AS accepted_at,
       h.report_date,
       h.primary_document,
       coalesce(f.payload->>'source', 'feed') AS source,
       (f.filed_at AT TIME ZONE 'America/New_York')::date AS filed_on
FROM bronze.filings f
LEFT JOIN bronze.submission_filings h USING (accession_no, cik)
LEFT JOIN silver.company_ciks k ON k.cik = f.cik
UNION ALL
SELECT h.accession_no,
       h.cik,
       k.company_id,
       h.form,
       h.filing_date,
       bronze.submission_accepted_at(h.accepted_at, h.accepted_utc),
       h.report_date,
       h.primary_document,
       'submissions',
       h.filing_date
FROM bronze.submission_filings h
LEFT JOIN silver.company_ciks k ON k.cik = h.cik
WHERE NOT EXISTS (
    SELECT 1 FROM bronze.filings f WHERE f.accession_no = h.accession_no AND f.cik = h.cik
);

-- The optional rewrite of stored rows, a batch of CIKs at a time in CIK order (an index range on
-- submission_filings_cik_date), resuming where the last call stopped. Each call is one
-- transaction; the owner runs it in a loop (db/README.md "Acceptance times") until it returns
-- 0 CIKs. Rows the fixed loader writes meanwhile are already marked and skipped.
CREATE TABLE bronze.acceptance_correction (
    id         boolean PRIMARY KEY DEFAULT true CHECK (id),
    last_cik   text    NOT NULL DEFAULT '',
    corrected  bigint  NOT NULL DEFAULT 0,  -- filer rows rewritten so far
    updated_at timestamptz
);
INSERT INTO bronze.acceptance_correction DEFAULT VALUES;

CREATE FUNCTION bronze.correct_acceptance_times(p_ciks integer DEFAULT 2000,
                                                OUT ciks integer, OUT filings bigint,
                                                OUT last_cik text)
LANGUAGE plpgsql AS $$
DECLARE
    v_from text;
BEGIN
    SELECT c.last_cik INTO v_from FROM bronze.acceptance_correction c FOR UPDATE;
    SELECT count(*)::integer, max(s.cik) INTO ciks, last_cik
    FROM (SELECT b.cik FROM bronze.submissions b WHERE b.cik > v_from ORDER BY b.cik
          LIMIT p_ciks) s;
    IF ciks = 0 THEN  -- past the last CIK: any row left beyond it, then done
        UPDATE bronze.submission_filings f
           SET accepted_at = bronze.submission_accepted_at(f.accepted_at, false),
               accepted_utc = true
         WHERE f.cik > v_from AND f.accepted_utc IS NOT TRUE;
        GET DIAGNOSTICS filings = ROW_COUNT;
        last_cik := v_from;
    ELSE
        UPDATE bronze.submission_filings f
           SET accepted_at = bronze.submission_accepted_at(f.accepted_at, false),
               accepted_utc = true
         WHERE f.cik > v_from AND f.cik <= last_cik AND f.accepted_utc IS NOT TRUE;
        GET DIAGNOSTICS filings = ROW_COUNT;
    END IF;
    UPDATE bronze.acceptance_correction c
       SET last_cik = correct_acceptance_times.last_cik,
           corrected = c.corrected + correct_acceptance_times.filings, updated_at = now();
END
$$;

REVOKE ALL ON FUNCTION bronze.correct_acceptance_times(integer) FROM PUBLIC;
