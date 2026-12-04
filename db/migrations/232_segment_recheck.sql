-- A company's segment check ran when its segments were written, before the financials job landed
-- the quarter's revenue, and nothing ran it again when gold financials changed: only a version bump
-- did (db/DESIGN.md "232"). Found by the segments survey; measured on hermes 2026-12-04, read-only.
--
-- The survey: 413 of 3,702 companies had their newest quarter checked before its revenue existed;
-- the check run on today's gold has 113 findings production lacks at 78 companies and 31 it no
-- longer makes at 20 (La-Z-Boy's quarter to 2026-10-24: Wholesale 362,192,000 and Retail
-- 252,487,000 against revenue of 526,057,000, no finding).
--
-- ops.company_backlog (167's body, the edit marked 232): a company is due for 'check_segments' also
-- when its gold financials were built ('gold' in ops.company_builds) after its segments were last
-- checked, and it has segment gold. The hourly segments job's catch-up (catchup.py, not paused)
-- re-checks it; nothing is written where gold is built. On hermes today 3,835 of the 3,848
-- companies with segment gold are due (their checks date from 2026-11-16, their gold from the
-- rebuild of 2026-11-20 and 21); 231's version bump re-checks all of them anyway. Since, gold
-- builds of companies with segment gold run 19 to 99 a day (2026-11-24 to 12-04: 57, 41, 99, 19,
-- 22, 24, 28, 44): about a second of check a day (41 s for all 3,848). The backlog reads in 76 ms.
-- Stamps are each transaction's start: a gold build already running when a check starts, that
-- commits after the check read gold, is caught at the company's next gold build, not this one.
--
-- Locks on hermes: one function (catalog only). The backouts' guards expect this body (regenerated:
-- scripts/backout_guards.py); release_figures_165.sql puts back 086's, which undoes this too. No
-- file of its own (it changes no gold): undo by hand with 167's body.

SET LOCAL lock_timeout = '3s';

-- ops.company_backlog: 167's body, the edit marked 232 -----------------------------------------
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
