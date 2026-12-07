-- gold.annual_per_share reads the years gold believes (finding 208, the seventh full re-survey,
-- 2026-12-06).
--
-- 036's function picked each fiscal year's EPS and weighted share counts by a rule of its own: the
-- latest filing of any form but a proxy, by tag priority, from silver. It never took gold.best_facts'
-- rules since (172's 10-Q figures for a whole year after an annual report's, 177's merger
-- registration statements, 198's and 214's 8-Ks carrying another company's statements, 245's sign
-- slips), and it read silver's metric column, where a tag two metrics map is stored once
-- (EarningsPerShareBasicAndDiluted under basic). So:
-- - Essential Utilities' FY2023-FY2025 diluted EPS read 4.90, 5.39 and 5.69 on 193M-195M shares,
--   from 8-K 0001193125-26-124163, which carries American Water's statements; its 10-K gives 1.86,
--   2.17 and 2.20 on 267.7M-280.6M. With the year's 195M beside Q1-Q3's 280M, query_api/per_share.py's
--   fiscal Q4 share count came out negative, and its TTM EPS stopped at 2023-09-30.
-- - Colony Bankcorp's FY2025 read 0.38 from its Q1 2026 10-Q (the Q1 2025 comparative tagged with the
--   year's dates) for the 10-K's 1.59; First Community Bankshares' 0.63 for 2.65; SmartKem's 64.48
--   from an S-4 for -1.29; Pinnacle Financial Partners' years from an 8-K of Synovus' figures.
-- - A company that tags one basic-and-diluted EPS, or only basic EPS in a loss year, had no yearly
--   diluted EPS (GeoVax's FY2025 -22.40).
-- The years reach users through /per-share's annual view, per_share.py's fiscal Q4 and TTM EPS (the
-- Overview's twelve-month EPS, the spreadsheet add-ins), models' years and /annual-per-share (the MCP
-- server's annual answers). No check read them: they aren't gold rows.
--
-- 1. gold.annual_per_share returns gold.best_facts' annual rows of the four per-share metrics (which
--    fact gold believes is one function): the read rule first; where two of them end on one day (a
--    restated comparative with another start), an annual report's first, then the latest filed, as
--    036 chose (best_facts ranks a 10-Q's or an 8-K's year after an annual report's only for the
--    same start: NCR's FY2010 diluted EPS 1.66 from an 8-K of 2013 for its 10-K's 0.83, the
--    8-K's year starting a day earlier). Share scales (176)
--    and the company's currency (056) are best_facts' own. Signature, columns and grants unchanged.
--    Nothing stored reads it (read time only): no version bump, no catch-up.
--
-- Measured on hermes (2026-12-06, read-only, 176's pick against best_facts' annual rows, the 225
-- companies the survey's test named and 600 at random, 810 in all): 31,896 year figures the same;
-- 186 differ (159 at the survey's companies, picks from 10-Qs, 8-Ks and S-4s; 27 at random, 10-K
-- figures whose sign gold corrects (245) and UGI's 2013 before its 3-for-2 split); 2,316 years at
-- 255 companies only best_facts gives (basic-and-diluted tags, basic EPS in a loss year); 20 years
-- only 176 gave (an S-4's, another company's 8-K's, 10-K years gold reads none of). The survey's
-- verifier: over the 225, 154 figures at 49 companies differ, 42 at 14 in the latest year, and seven
-- companies' current TTM EPS comes back (Essential, Pinnacle, SmartKem, Colony, FitLife, Cannae,
-- NeOnc). The reference set's 69 printed diluted EPS: best_facts gives each (StoneX's documented 2.62
-- too). Cost: a call takes 0.95-1.10 s against 0.45-0.57 s (Apple, Essential, JPMorgan); a sheet reads
-- at most 25 companies.
--
-- Locks: one function replaced (same signature). Nothing written. No SEC request.
-- Backout: db/backout/annual_per_share_256.sql (176's body).

SET LOCAL lock_timeout = '3s';

CREATE OR REPLACE FUNCTION gold.annual_per_share(p_company_id text, p_years int, p_as_of date DEFAULT NULL)
RETURNS TABLE (metric text, period_start date, period_end date, value numeric, unit text,
               source_tag text, accession_no text, filer_cik text, form text, filed date,
               ingested_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT y.metric, y.period_start, y.period_end, y.value, y.unit, y.tag, y.accession_no,
           y.cik, y.form, y.filed, y.ingested_at
    FROM (
        SELECT DISTINCT ON (b.metric, b.period_end)
               b.metric, b.period_start, b.period_end, b.value, b.unit, b.tag, b.accession_no,
               b.cik, b.form, b.filed, b.ingested_at,
               dense_rank() OVER (PARTITION BY b.metric ORDER BY b.period_end DESC) AS recency
        -- the read rule before gold's picks (087: filed by p_as_of, best_facts' own)
        FROM (SELECT p_company_id AS company_id
              WHERE p_company_id IN (SELECT r FROM authz.readable_companies('financials') r)) c
        CROSS JOIN LATERAL gold.best_facts(ARRAY[c.company_id], p_as_of) b
        WHERE b.metric IN ('eps_diluted', 'eps_basic', 'weighted_shares_diluted',
                           'weighted_shares_basic')
          AND b.period_type = 'annual'
        -- 256: two years ending on one day (a restated comparative with another start): an
        -- annual report's first (best_facts ranks a 10-Q's or an 8-K's year after one only for the
        -- same start), then the latest filed, as 036 chose
        ORDER BY b.metric, b.period_end, coalesce(b.form, '') ~ '^(10-K|20-F|40-F)' DESC,
                 b.filed DESC, b.accession_no DESC
    ) y
    WHERE y.recency <= p_years
$fn$;
