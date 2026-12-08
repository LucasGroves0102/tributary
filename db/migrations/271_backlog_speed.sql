-- 271: ops.company_backlog gives 253's rows in about a second, not 21 minutes: the hourly catch-up
-- stalled once the rules-257 rebuild had stamped every company (db/DESIGN.md "271").
--
-- The catch-up (facts_fetcher/catchup.py, 071) calls ops.company_backlog(kind) to pick each batch
-- and to record each run, and check_financials' and known's backlogs call the gold backlog inside
-- (their NOT IN). On hermes on 2026-12-08 ops.catchup_status read gold stalled 1,302 behind with 0
-- done in a day, known 6,845 behind and check_financials 3,733; the segments job's log of
-- 17:09-19:04 UTC: check_financials 200 done in 76 minutes, then gold and known 0 done after 19
-- minutes each. 253's clause (gold is due when a release that one of the company's CIKs filed with
-- other registrants, stored under another's CIK, is read after the build) joined silver.filings
-- for each company as a correlated SubPlan. The view is bronze.filings UNION ALL the
-- bronze.submission_filings rows bronze.filings lacks (an anti-join), and the company's CIK never
-- reaches that branch: each execution produced the view's every 6-K and 6-K/A row and kept the
-- company's (the installed plan's estimates: 590,706 rows from 597,970 submission rows, cost
-- 725,519 a company), about 0.18 s each. The version test comes first in the OR, so while
-- companies were behind on version the SubPlan seldom ran; with the rebuild done it ran for nearly
-- all of the 7,144 companies current on version (the 165 clause runs 7,144 loops in the new plan,
-- db/DESIGN.md "271"): the gold backlog took 21 minutes (below).
--
-- 253's clause now runs once a call, a hashed SubPlan: from silver.release_reads, each read's
-- filers by its accession (bronze.filings' 6-K and 6-K/A rows by their key, and
-- bronze.submission_filings' 6-K and 6-K/A rows whose accession_no and cik bronze.filings lacks),
-- to their companies through silver.company_ciks, kept where the read is later than the company's
-- gold build (ops.company_builds' gold row, the row b is when p_kind is 'gold'; a NOT EXISTS
-- anti-join, as db/CLAUDE.md asks of catch-up backlogs). Those are the rows
-- silver.filings (219's view, unchanged since) gives those forms: every bronze.filings row, form =
-- form_type (its LEFT JOINs to the submissions and to company_ciks drop no row), and every
-- submissions row with no bronze.filings row of its accession_no and cik, form = form; no cast or
-- normalisation (every column text NOT NULL, default collation on hermes), no RLS on either table.
-- The catch-up already reads both tables directly: 253's gold.release_owners does in each gold
-- build. The other clauses (074, 165, 167, 232, 086) are index probes for each company (4-37 us
-- each in the EXPLAIN ANALYZEs); the NOT IN is a hashed SubPlan, once a call. Indexes used:
-- filings_pkey and submission_filings_pkey (accession_no, cik), company_ciks_pkey,
-- company_builds_pkey (hermes, pg_indexes): none added.
--
-- Measured on hermes (2026-12-08, read-only): each kind's old (253) and new body inlined as
-- queries, run back to back in one REPEATABLE READ snapshot, every row compared (company_id,
-- built_at, failed):
--   kind              rows (each)  symmetric difference  failed (each)  old          new
--   gold                    1,302                     0              0  1,273.2 s    1.16 s
--   check_financials        3,733                     0              0  1,273.3 s    1.83 s
--   known                   6,845                     0              0  1,273.3 s    1.11 s
--   check_segments              0                     0              0  58 ms        49 ms
-- (snapshots at 21:01, 21:23 and 21:44 UTC; check_segments 21:01). EXPLAIN ANALYZE of the new
-- body alone (about 21:01 UTC): gold 677 ms, check_financials 1,037 ms, known 630 ms,
-- check_segments 47 ms. No company is due by 253's clause alone today (305 are due by it, each also
-- by version or by 165's), so the clause itself was compared as well, over every release read in
-- one statement (22:06 UTC): the reads' 6-K filer rows through silver.filings and through the
-- bronze tables by accession, 16,987 (accession, CIK) pairs each, symmetric difference 0 (321 of
-- them filers other than the storing CIK; 4 companies have a co-filed release stored outside their
-- lineage). No failed flag is set on hermes: the DB test sets one. The clause's build test was then
-- made a NOT EXISTS anti-join (db/CLAUDE.md's rule for backlogs) in place of a LEFT JOIN on
-- company_builds: compared with that draft at 22:36 UTC, the clause names the same 305 companies
-- and the gold backlog the same 1,302 rows (0 different either way); gold 544 ms (JIT 245 ms).
--
-- The new plan's estimate (about 950,000) is above jit_above_cost, so it compiles (238 ms of the
-- gold backlog's 677 ms); SET jit = off would keep the function from being inlined (p_kind would no
-- longer fold to a constant), so it is left on.
--
-- Speed only, the same rows: no version bump (063's precedent), nothing paused or stamped.
-- Locks on hermes: CREATE OR REPLACE of one function, catalog only (lock_timeout 3 s); a catch-up
-- already inside a call keeps the old body until it returns. The backouts' guards expect this body
-- (regenerated); release_owners_253.sql puts back 232's, which undoes this too. No file of its own
-- (it changes no row): undo by hand with 253's body. Test: tests/integration/test_catchup.py (253's
-- body beside this one for every kind, each clause hit; the co-filed release by feed and by
-- submissions rows).

SET LOCAL lock_timeout = '3s';

-- ops.company_backlog: 253's body, the edit marked 271 -----------------------------------------
CREATE OR REPLACE FUNCTION ops.company_backlog(p_kind text)
RETURNS TABLE (company_id text, built_at timestamptz, failed boolean)
LANGUAGE sql STABLE AS $$
    SELECT c.company_id, b.built_at,
           b.failed_version IS NOT DISTINCT FROM ops.company_rule_version(p_kind)
    FROM silver.companies c
    JOIN ops.catchup k ON k.kind = p_kind
    LEFT JOIN ops.company_builds b ON b.kind = p_kind AND b.company_id = c.company_id
    WHERE (coalesce(b.version, k.baseline) < ops.company_rule_version(p_kind)
           -- 074
           OR (p_kind = 'check_financials' AND EXISTS (
                  SELECT 1 FROM silver.company_ciks x
                  JOIN silver.statement_reads r ON r.cik = x.cik
                  WHERE x.company_id = c.company_id
                    AND r.read_at > coalesce(b.built_at, '-infinity'::timestamptz)))
           -- 165: a results release read since the company's gold was built
           OR (p_kind = 'gold' AND EXISTS (
                  SELECT 1 FROM silver.company_ciks x
                  JOIN silver.release_reads r ON r.cik = x.cik
                  WHERE x.company_id = c.company_id
                    AND r.read_at > coalesce(b.built_at, '-infinity'::timestamptz)))
           -- 253: or one it filed with other registrants, stored under another's CIK. 271 (header):
           -- found once for every company from the reads, each read's filers by its accession,
           -- never per company through the silver.filings view; its 6-K rows as the view gives
           -- them: the feed's (bronze.filings), and the submissions' the feed lacks
           OR (p_kind = 'gold' AND c.company_id IN (
                  SELECT x.company_id
                  FROM silver.release_reads r
                  CROSS JOIN LATERAL (
                      SELECT f.cik FROM bronze.filings f
                      WHERE f.accession_no = r.accession_no AND f.form_type IN ('6-K', '6-K/A')
                      UNION ALL
                      SELECT h.cik FROM bronze.submission_filings h
                      WHERE h.accession_no = r.accession_no AND h.form IN ('6-K', '6-K/A')
                        AND NOT EXISTS (SELECT 1 FROM bronze.filings f
                                        WHERE f.accession_no = h.accession_no AND f.cik = h.cik)
                  ) fl
                  JOIN silver.company_ciks x ON x.cik = fl.cik
                  WHERE NOT EXISTS (SELECT 1 FROM ops.company_builds g
                                    WHERE g.kind = p_kind AND g.company_id = x.company_id
                                      AND g.built_at >= r.read_at)))
           -- 167: a filing of the company gated (silver.fact_gates) since its check
           OR (p_kind = 'check_financials' AND EXISTS (
                  SELECT 1 FROM silver.company_ciks x
                  JOIN silver.fact_gates g ON g.cik = x.cik
                  WHERE x.company_id = c.company_id
                    AND g.gated_at > coalesce(b.built_at, '-infinity'::timestamptz)))
           -- 232: gold financials built since the company's segments were checked (the check
           -- compares the members with gold's quarter, which may have landed since)
           OR (p_kind = 'check_segments' AND EXISTS (
                  SELECT 1 FROM ops.company_builds g
                  WHERE g.kind = 'gold' AND g.company_id = c.company_id
                    AND g.built_at > coalesce(b.built_at, '-infinity'::timestamptz))
               AND EXISTS (
                  SELECT 1 FROM gold.segment_financials s WHERE s.company_id = c.company_id))
           -- 086
           OR (p_kind = 'known' AND NOT EXISTS (
                  SELECT 1 FROM gold.known_companies kc WHERE kc.company_id = c.company_id)))
      AND (p_kind NOT IN ('check_financials', 'known') OR c.company_id NOT IN (  -- 086
              SELECT g.company_id FROM ops.company_backlog('gold') g WHERE NOT g.failed))
$$;
