-- The statement check compared a 10-Q's quarter with a six- or nine-month column (db/DESIGN.md
-- "178"). Found and measured on hermes 2026-12-03, read-only.
--
-- 1. ops.statement_comparisons compares gold's figure with the filing's statement lines, the
--    titled tables' first when the filing has any (074, header 2). The reader keeps each table's
--    shortest duration (statements.py rule 3), but a table that prints only the year to date (a
--    cash flow statement's net income) keeps that: Gentherm's Q3 10-Q put gold's quarter, a net
--    loss of 2,590,000 printed in its income statement, against the cash flow statement's nine
--    months, 6,048,000, as `differs`; Apogee, Tilray and United Parks the same against six months.
--    A 10-Q's lines are now compared only at the shortest duration of 3 months or more the filing
--    states for the line, or none stated. Of the 5,580 `differs` comparisons on hermes (724
--    companies), 702 at 234 companies now agree and 40 have nothing to compare with; 67 with no
--    clear print agree too, and none turns to `differs`. They fed gold.company_confidence's "the
--    statements differ" mark: companies with any statement finding go from 738 to 571.
-- 2. ops.check_financials_version() 178, and the check_financials catch-up is paused with gold
--    and known: one owner's unpause re-checks every company (167's re-check of 8,129 companies ran
--    about 0.5 s a company, 2026-11-28 21:00-22:33, in the hourly job's budget; findings are
--    replaced, no table grows). gold's catch-up re-checks the companies it rebuilds anyway.
--
-- Left as found: a filing whose titled statement gives net income before noncontrolling
-- interests where gold's is attributable to the company (Century Casinos, WW International), or
-- whose title the reader misses (Royal Caribbean's income statement untitled, a note titled):
-- gold's figure is printed in the statements there, and about 1,100 such comparisons remain.
-- Telling them apart needs the line's own label rules (the reader's, statements.py); measured,
-- not changed here.
--
-- Locks on hermes: functions only, and one ops.catchup row. No backout (a check, as 074 and 167):
-- 074's body and version 167 undo it.

SET LOCAL lock_timeout = '3s';

-- 1. 074's body, the edits marked 178 --------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.statement_comparisons(p_company_ids text[])
RETURNS TABLE (company_id text, accession_no text, form text, filed date, period date, line text,
               gold_end date, gold numeric, own boolean, agree boolean, clear boolean,
               printed numeric, scale bigint, rule text)
LANGUAGE sql STABLE AS $$
    WITH read AS MATERIALIZED (
        SELECT k.company_id, r.accession_no, r.form, r.filed, r.period, l.line, l.n, l.value,
               l.scale, l.titled, l.loss_label, l.section_key, l.table_no, l.row_no, l.months,
               -- 178: the shortest duration the filing states for the line (the reader keeps
               -- each table's shortest: a cash flow statement prints only the year to date); a
               -- quarter is never under 3 months (AI Financial's six months read as "1 month")
               min(l.months) FILTER (WHERE l.months >= 3) OVER (PARTITION BY l.accession_no, l.line)
                   AS shortest
        FROM silver.company_ciks k
        JOIN silver.statement_reads r ON r.cik = k.cik
        JOIN silver.statement_lines l ON l.accession_no = r.accession_no
        WHERE k.company_id = ANY(p_company_ids)
    ),
    s AS MATERIALIZED (
        SELECT d.company_id, d.accession_no, d.form, d.filed, d.period, d.line, d.n, d.value,
               d.scale, d.titled, d.loss_label, d.section_key, d.table_no, d.row_no,
               count(*) OVER (PARTITION BY d.accession_no, d.line, d.section_key, d.table_no,
                                           d.row_no) AS in_row
        FROM read d
        -- 178: a 10-Q's quarter is compared with the quarter's column, never a longer one; a
        -- column with no stated duration stays (a 10-K's lines are a year: the reader's rule 3)
        WHERE d.months IS NULL OR d.months = d.shortest OR d.form !~ '^10-Q'
    ),
    candidates AS (
        SELECT s.* FROM s
        WHERE s.titled OR NOT EXISTS (SELECT 1 FROM s t WHERE t.accession_no = s.accession_no
                                                         AND t.line = s.line AND t.titled)
    ),
    lines AS (
        SELECT c.company_id, c.accession_no, c.form, c.filed, c.period, c.line,
               coalesce(max(c.scale), 1) AS unit
        FROM candidates c
        GROUP BY c.company_id, c.accession_no, c.form, c.filed, c.period, c.line
    ),
    gold AS (
        SELECT l.*, g.period_end AS gold_end, g.value AS gold, g.own
        FROM lines l
        CROSS JOIN LATERAL (
            (SELECT q.period_end, q.value,
                    EXISTS (SELECT 1 FROM silver.financial_facts f
                            WHERE f.accession_no = l.accession_no AND f.metric = 'total_assets'
                              AND f.period_end = q.period_end AND f.period_start IS NULL
                              AND abs(f.value - q.value) <= 0.5) AS own
             FROM gold.quarterly_financials q
             WHERE l.line IN ('total_assets', 'liabilities_and_equity')
               AND q.company_id = l.company_id AND q.metric = 'total_assets'
               AND q.period_end BETWEEN l.period - 3 AND l.period + 3
             ORDER BY abs(q.period_end - l.period) LIMIT 1)
            UNION ALL
            (SELECT q.period_end, q.value,
                    EXISTS (SELECT 1 FROM silver.financial_facts f
                            WHERE f.accession_no = l.accession_no AND f.metric = l.line
                              AND f.period_end = q.period_end AND f.period_start = q.period_start
                              AND abs(f.value - q.value) <= 0.5)
             FROM gold.quarterly_financials q
             WHERE l.line IN ('revenue', 'net_income') AND l.form = '10-Q'
               AND q.company_id = l.company_id AND q.metric = l.line
               AND q.period_end BETWEEN l.period - 7 AND l.period + 7
               AND q.period_end - q.period_start BETWEEN 80 AND 120
             ORDER BY abs(q.period_end - l.period) LIMIT 1)
            UNION ALL
            (SELECT d.period_end, d.value,
                    EXISTS (SELECT 1 FROM silver.financial_facts f
                            WHERE f.accession_no = l.accession_no AND f.metric = l.line
                              AND f.period_type = 'annual'
                              AND f.period_end BETWEEN d.period_end - 7 AND d.period_end + 7
                              AND abs(f.value - d.value) <= 2 * l.unit)
             FROM gold.derived_financials d
             WHERE l.line IN ('revenue', 'net_income') AND l.form = '10-K'
               AND d.company_id = l.company_id AND d.span = 'ttm' AND d.metric = l.line
               AND d.period_end BETWEEN l.period - 7 AND l.period + 7
             ORDER BY abs(d.period_end - l.period) LIMIT 1)
        ) g
    ),
    judged AS (
        SELECT g.company_id, g.accession_no, g.form, g.filed, g.period, g.line, g.gold_end,
               g.gold, g.own, c.n, c.value, c.scale, c.in_row,
               c.titled AND c.scale IS NOT NULL
                   AND c.section_key IN ('8', '15', '16', 'I-1') AS home,
               CASE WHEN c.scale IS NULL
                    THEN EXISTS (SELECT 1 FROM unnest('{1,1000,1000000,1000000000}'::numeric[]) k
                                 WHERE abs(g.gold - c.value * k) <= k / 2
                                    OR (c.loss_label AND abs(g.gold + c.value * k) <= k / 2))
                    ELSE abs(g.gold - c.value) <= c.scale * u.units
                         OR (c.loss_label AND abs(g.gold + c.value) <= c.scale * u.units) END AS agree
        FROM gold g
        JOIN candidates c ON c.accession_no = g.accession_no AND c.line = g.line
        CROSS JOIN LATERAL (
            SELECT CASE WHEN g.form = '10-K' AND g.line IN ('revenue', 'net_income') THEN 2
                        ELSE 1 END AS units
        ) u
    ),
    one AS (
        SELECT j.company_id, j.accession_no, j.form, j.filed, j.period, j.line, j.gold_end, j.gold,
               j.own, bool_or(j.agree) AS agree,
               (array_agg(j.in_row = 1 ORDER BY j.n) FILTER (WHERE j.home))[1] AS clear,
               (array_agg(j.value ORDER BY j.n) FILTER (WHERE j.home))[1] AS printed,
               (array_agg(j.scale ORDER BY j.n) FILTER (WHERE j.home))[1] AS scale
        FROM judged j
        GROUP BY j.company_id, j.accession_no, j.form, j.filed, j.period, j.line, j.gold_end, j.gold,
                 j.own
    )
    SELECT o.company_id, o.accession_no, o.form, o.filed, o.period, o.line, o.gold_end, o.gold,
           o.own, o.agree, coalesce(o.clear, false), o.printed, o.scale,
           CASE WHEN o.printed IS NULL OR o.printed = 0 OR o.agree THEN NULL
                WHEN abs(abs(o.gold / o.printed) - 1000) <= 5
                  OR abs(abs(o.gold / o.printed) - 1000000) <= 5000
                  OR abs(abs(o.printed / nullif(o.gold, 0)) - 1000) <= 5
                  OR abs(abs(o.printed / nullif(o.gold, 0)) - 1000000) <= 5000 THEN 'scale'
                WHEN abs(o.gold + o.printed) <= o.scale THEN 'sign'
                ELSE 'differs' END
    FROM one o
$$;

-- 2. The version and the catch-up ------------------------------------------------------------------
CREATE OR REPLACE FUNCTION ops.check_financials_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 178';

UPDATE ops.catchup SET paused = true WHERE kind = 'check_financials';
