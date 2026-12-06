-- A balance-sheet figure dated a few days after a quarter end was served as a second balance sheet
-- of the same fiscal quarter, and won the calendar quarter (finding 198, the fifth full
-- re-survey, 2026-12-06).
--
-- Filers tag figures at a day after the quarter end with balance-sheet tags: an accounting
-- standard's adoption table ("As adjusted" columns, sometimes only the lines it changes, with
-- their subtotals tagged as totals), a narrative figure, an opening balance after a merger,
-- spin-off or fresh start. Gold kept each as a quarter's instant; gold.financials gave it the
-- quarter's fiscal label (its distance to the fiscal year end, rounded) and, the later date, the
-- calendar quarter (calendar_primary orders instants by period_end DESC). The web showed two
-- columns of one quarter, basis=calendar and the sheets add-in served the later one, and ratios
-- were computed on it:
-- - Axon's 10-K for 2018 (0001069183-19-000023) prints ASC 606's "January 1, 2018 (As adjusted)
--   ... Total impacted assets 169,376", tagged us-gaap:Assets: Q4 2017's total assets read
--   169,376,000 (338,112,000 printed), its equity 142,179,000 ("Total impacted stockholders'
--   equity": 167,444,000), its current ratio 1.17 (1.90), and 2018's TTM ROE took 142,179,000 as
--   its year-ago equity.
-- - TJX's ASC 842 table: "Adjusted February 3, 2019 ... Total Assets 22,570,137", a day after its
--   fiscal year end (14,326,029,000).
-- - Plumas Bancorp's 10-Qs tag "the newly combined company ... had total assets of approximately
--   $2.3 billion" as us-gaap:Assets at 2025-07-02 (1,628,517,000 at 2025-06-30).
--
-- 1. gold.quarterly_rows (243's body, the edits marked 254): a figure of an instant metric dated 1
--    to 7 days after a day a quarter of the company ends that gives the same metric, on a day no
--    quarter of the company ends, is no quarter's balance sheet and is left out. A quarter ends on
--    a day gold gives a duration figure for, or on the period of one of the company's periodic
--    reports (10-K, 10-Q, 20-F, 40-F, 10-KT, 10-QT and amendments) filed by the day it is built
--    as of, read through silver.report_period (a 20-F filer with no quarters: BP's IFRS 9 opening
--    balance at 2018-01-01). A metric with no figure at the quarter end keeps its figure (an
--    adoption's first lease liability). Duration figures are untouched; so is a day that is
--    itself a quarter end (52/53-week years). Ratios on the day go with it (derived_rows reads
--    the quarters).
-- 2. gold.rules_version() 254. Not scoped: the gold and known catch-ups stay paused (the owner's
--    one rebuild takes this too).
--
-- Measured on hermes (2026-12-06, read-only, the rule over gold's stored quarters): 4,261 figures
-- at 1,181 companies (1,946 days) leave out of 6,785,916; 1,394 of them at 695 companies differ
-- from the quarter end's figure by more than 2% (the rest repeat it); 190 since 2025 (56 differ);
-- 108 from an 8-K or 6-K. By metric: equity 617, cash with restricted cash 516, cash 502, contract
-- liabilities 429 and 327 current, receivables 376, total assets 250, the rest 1,244. A random
-- 30 of the differing ones, by their days and filings: adoption days (ASC 606/842, IFRS 9/15/16:
-- BP, Bruker, Santander Holdings), opening balances (GE Vernova's spin-off 2024-04-02, AlTi's
-- merger 2023-01-02, Janus), mis-dated duplicates (NVIDIA's cash at 2009-01-26, its year ending
-- 2009-01-25: the same figure). No check named them: 1,224 of the re-survey's 1,381 had no
-- finding (calendar_collision reads durations only). Inline for 8 companies (Axon,
-- TJX, Plumas, BP, Apple, JPMorgan, Microsoft, NVIDIA): 18.2-18.4 s against 243's 17.6-18.2 s,
-- the same within noise; 24 of 16,822 rows leave.
--
-- Locks: one function replaced (same signature), the version function, one ops.catchup UPDATE.
-- No scope UPDATE. No SEC request.
-- Backout: db/backout/after_quarter_instants_254.sql (243's gold.quarterly_rows).

SET LOCAL lock_timeout = '3s';

-- 1. gold.quarterly_rows: 243's body, the edits marked 254 (header, 1) --------------------------
CREATE OR REPLACE FUNCTION gold.quarterly_rows(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS SETOF gold.quarter_row
LANGUAGE sql STABLE AS $$
    -- 243: gold's quarters are gold.quarterly_candidates' (241's rules) less each figure made from
    -- more than one filing's figures in a currency of gold.measuring_units, one of those filings
    -- filed on or after the day its rule applies from (header, 2). A figure of one filing stays.
    WITH candidates AS MATERIALIZED (
        SELECT q.*
        FROM gold.quarterly_candidates(p_company_ids, p_as_of) q
        WHERE NOT EXISTS (
            SELECT 1 FROM gold.measuring_units u
            WHERE u.currency = split_part(q.unit, '/', 1)
              AND (SELECT count(DISTINCT a) FROM unnest(q.source_accessions) a) > 1
              AND (q.filed >= u.applies_from
                   OR EXISTS (SELECT 1 FROM silver.filings f
                              WHERE f.accession_no = ANY(q.source_accessions)
                                AND f.filing_date >= u.applies_from)))
    ),
    -- 254 (header, 1): the days a quarter of the company ends: a quarter gold gives a duration
    -- figure for, or the period of one of the company's periodic reports filed by p_as_of
    quarter_ends AS MATERIALIZED (
        SELECT c.company_id, c.period_end
        FROM candidates c
        JOIN silver.metrics m ON m.metric = c.metric
        WHERE m.kind = 'duration'
        UNION
        SELECT k.company_id,
               silver.report_period(s.accession_no, s.form, s.report_date, s.filing_date)
        FROM silver.company_ciks k
        JOIN bronze.submission_filings s ON s.cik = k.cik
        WHERE k.company_id = ANY(p_company_ids)
          AND split_part(s.form, '/', 1) IN ('10-K', '10-Q', '20-F', '40-F', '10-KT', '10-QT')
          AND s.report_date IS NOT NULL
          AND (p_as_of IS NULL OR s.filing_date <= p_as_of)
    ),
    instants AS MATERIALIZED (
        SELECT c.company_id, c.metric, c.period_end
        FROM candidates c
        JOIN silver.metrics m ON m.metric = c.metric
        WHERE m.kind = 'instant'
    ),
    -- 254 (header, 1): a balance-sheet figure dated 1 to 7 days after a quarter end that gives
    -- the same metric, on a day no quarter ends: an adoption table's adjusted column (Axon's
    -- "Total impacted assets" at 2018-01-01), a narrative figure (Plumas' "approximately $2.3
    -- billion" at 2025-07-02), an opening balance. It is no quarter's balance sheet.
    after_quarter AS MATERIALIZED (
        SELECT i.company_id, i.metric, i.period_end
        FROM instants i
        WHERE NOT EXISTS (SELECT 1 FROM quarter_ends e
                          WHERE e.company_id = i.company_id AND e.period_end = i.period_end)
          AND EXISTS (SELECT 1 FROM instants p
                      JOIN quarter_ends e ON e.company_id = p.company_id
                                         AND e.period_end = p.period_end
                      WHERE p.company_id = i.company_id AND p.metric = i.metric
                        AND p.period_end BETWEEN i.period_end - 7 AND i.period_end - 1)
    )
    SELECT c.*
    FROM candidates c
    WHERE NOT EXISTS (SELECT 1 FROM after_quarter a
                      WHERE a.company_id = c.company_id AND a.metric = c.metric
                        AND a.period_end = c.period_end
                        AND c.period_start IS NULL)
$$;

-- 2. The version; the catch-ups that rebuild every company wait for the owner (header, 2) -------
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 254';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
