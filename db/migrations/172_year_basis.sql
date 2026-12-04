-- Gold's fiscal Q4 and year on the annual report's own basis; a 10-Q's "year", a 10-K's "quarter"
-- that is the year, commercial paper beside the current portion, and a Q4 from three release
-- quarters (db/DESIGN.md "172"). Found and measured on hermes 2026-12-03, read-only.
--
-- 1. A fiscal Q4 is the year less the nine months as filed by the day the year was. best_facts
--    gives each quarter and year-to-date figure a basis_value and basis_accession: the latest
--    version filed by its year's filing day, where a later filing changed it; quarterly_rows'
--    derived Q4 reads it. IFF's FY2025 10-K gives revenue 10,890M; its Q3 2025 10-Q's nine months
--    were 8,301M, which its Q3 2026 10-Q recast to 5,838M (a divestiture): Q4 read 5,052M, now
--    2,589M. Not where the year's own report restated the year before it (the report is on the
--    later recasts' basis: Bank of America's 2025 10-K), a year matched by its end (Caterpillar's
--    FY2010 10-K tags 2009 from 2008-12-31). Every other read keeps the latest filing's value.
--    Scope: Q4s on mixed bases at 63 companies' revenue and 51 companies' net income, 61 and 49 in
--    their latest fiscal year (so their TTMs too).
-- 1b. A TTM sum at a fiscal year end that its quarters, one of them restated after the year, no
--    longer make (more than 1% off the year the annual report states: ops.check_financials'
--    annual_sum) gives way to the stated year. IFF's FY2025 read 11,683M of quarters on two bases.
-- 2. A 10-Q's figure dated as a whole year ranks after an annual report's: Comfort Systems' Q1
--    2026 10-Q tags Q1 2025's 1,831M as 2025, which replaced the 10-K's 9,102M; gold had no FY2025
--    revenue, Q4 or later TTM (37 such revenue facts at 27 CIKs, 132 net income at 71).
-- 3. An annual report's figure of a flow for a quarter ending on a year's last day, which the same
--    report gives the year with the same tag, unit and value, is the year: dropped. L3Harris'
--    FY2025 10-K gives FY2024 revenue 21,325M in both contexts; Q4 FY2024 read 21,325M (now the
--    derived 5,523M) and FY2024 37,127M. Silver holds 305 such revenue facts, 423 net income.
-- 4. Commercial paper joins the current portion of long-term debt unless within 1% of it (155's
--    0.99-1.10 band, a guard against a total holding the portion, read Apple's 9,923M of paper
--    beside 9,345M as one line: 9,345M against 19,268M printed; Analog Devices' FY2023 likewise).
--    Short-term borrowings keep 155's band. About 15 gold rows at 10 companies.
-- 5. A fiscal Q4 where no nine months give it: the year less three quarters the series holds one
--    after another from the year's start, with nothing of the series in the fourth. ASML's 6-K
--    releases print quarters only: Q4 2025 9,717.3M (its release prints 9,718M) and the TTMs after
--    FY2025, which stopped there.
-- 6. gold.rules_version() 172. The gold and known catch-ups ship paused: the owner unpauses them.
--
-- Checked on hermes, the new bodies run inline beside today's gold (read-only): the reference set
-- (tests/golden/reference_set.csv, 91 companies) has no row newly outside its tolerance; of its
-- changed quarters, Alphabet's Q4 2025 buybacks (5,499M) and Zions' Q4 2018 provision (6M) now
-- match their earnings releases. tests/golden/test_year_basis.py holds each rule on its companies'
-- recorded facts.
--
-- Speed (inline on hermes, 8 companies, today's bodies inlined the same way): best_facts 3.4 s
-- (3.0), quarterly_rows 4.9 s (3.5), derived_rows 9.8 s (8.8). No joins of the new sets: the
-- planner estimates usable_facts at a few rows and runs any join of them as a nested loop (a first
-- draft compared 800M pairs for these 8 companies); windows over one sorted set instead.
--
-- Rebuild budget (the owner's call, hence paused): gold 165 took 3.6 s a company on hermes and
-- known 36.5 s; at 1.1-1.4x, every company's gold (8,136) is about 9-11 hours of catch-up and its
-- point-in-time history (gold.financials_known, 10 GB) about 4-5 days, at the hourly jobs' budgets.
-- Gold's tables (quarterly 2.5 GB, derived 5.5 GB) are rewritten in place; the known replay adds
-- only changed versions. Disk free 2026-12-03: 183 GB of 468.
--   UPDATE ops.catchup SET paused = false WHERE kind IN ('gold', 'known');
--
-- Locks on hermes: functions only (best_facts dropped and created: no view or bound body depends on
-- it, and its callers read its columns by name or with SELECT *, the new ones last), and two
-- ops.catchup rows. Backout: db/backout/year_basis_172.sql.

SET LOCAL lock_timeout = '3s';

-- 1. gold.usable_facts: 165's body, the edit marked 172 (header, 4) ------------------------------
CREATE OR REPLACE FUNCTION gold.usable_facts(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS TABLE (company_id text, metric text, tag text, taxonomy text, unit text, period_start date,
               period_end date, period_type text, value numeric, accession_no text, form text,
               filed date, ingested_at timestamptz, cik text, priority numeric, additive boolean)
LANGUAGE sql STABLE AS $$
    WITH own AS (
        SELECT k.company_id, k.cik FROM silver.company_ciks k WHERE k.company_id = ANY(p_company_ids)
    ),
    -- 050: a filing's facts belong to the filer its XBRL names (header). lent: (filing, CIK) of
    -- these companies' facts that are another company's filing; borrowed: facts under another
    -- filer's CIK of a filing whose XBRL names one of these companies' CIKs, when none of the
    -- company's own CIKs has the filing's facts.
    lent AS MATERIALIZED (
        SELECT DISTINCT a.accession_no, a.cik
        FROM (SELECT DISTINCT f.accession_no, f.cik
              FROM own o JOIN silver.financial_facts f ON f.cik = o.cik) a
        JOIN bronze.filing_xbrl x ON x.accession_no = a.accession_no AND x.entity_cik <> a.cik
        JOIN silver.company_ciks e ON e.cik = x.entity_cik
        JOIN own o ON o.cik = a.cik
        WHERE e.company_id <> o.company_id
          AND gold.filed_by(a.accession_no, x.entity_cik)
    ),
    borrowed AS MATERIALIZED (
        SELECT DISTINCT o.company_id, f.accession_no, f.cik
        FROM own o
        JOIN bronze.filing_xbrl x ON x.entity_cik = o.cik
        JOIN silver.financial_facts f ON f.accession_no = x.accession_no AND f.cik <> x.entity_cik
        WHERE NOT EXISTS (SELECT 1 FROM silver.company_ciks k
                          WHERE k.cik = f.cik AND k.company_id = o.company_id)
          AND NOT EXISTS (SELECT 1 FROM own m
                          JOIN silver.financial_facts g
                            ON g.cik = m.cik AND g.accession_no = x.accession_no
                          WHERE m.company_id = o.company_id)
          AND gold.filed_by(x.accession_no, x.entity_cik)
    ),
    facts AS (
        SELECT o.company_id, f.*
        FROM own o
        JOIN silver.financial_facts f ON f.cik = o.cik
        WHERE NOT EXISTS (SELECT 1 FROM lent l
                          WHERE l.accession_no = f.accession_no AND l.cik = f.cik)
          AND (p_as_of IS NULL OR f.filed <= p_as_of)  -- 085: what was filed by the end of p_as_of
        UNION ALL
        SELECT b.company_id, f.*
        FROM borrowed b
        JOIN silver.financial_facts f ON f.accession_no = b.accession_no AND f.cik = b.cik
        WHERE p_as_of IS NULL OR f.filed <= p_as_of  -- 085
    ),
    -- 056: each company's reporting currency: the currency most of the monetary facts of its latest
    -- annual or quarterly report are in (a 20-F's convenience translation of one year into USD is
    -- the minority). One series never mixes currencies.
    report AS (
        SELECT DISTINCT ON (f.company_id) f.company_id, f.accession_no
        FROM facts f
        WHERE f.unit ~ '^[A-Z]{3}$' AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F|6-K)'
        ORDER BY f.company_id, f.filed DESC, f.accession_no DESC
    ),
    currency AS (
        SELECT DISTINCT ON (c.company_id) c.company_id, c.unit
        FROM (
            SELECT f.company_id, f.unit, count(*) AS n
            FROM facts f
            JOIN report r ON r.company_id = f.company_id AND r.accession_no = f.accession_no
            WHERE f.unit ~ '^[A-Z]{3}$'
            GROUP BY f.company_id, f.unit
        ) c
        ORDER BY c.company_id, c.n DESC, c.unit = 'USD' DESC, c.unit
    ),
    tagged AS (
        -- by tag, not by silver's metric column: its identity index has no metric, so a tag two metrics
        -- map (EarningsPerShareBasicAndDiluted) is stored once, under one of them
        SELECT f.company_id, t.metric, f.tag, t.taxonomy, f.unit, f.period_start, f.period_end,
               f.period_type,
               -- 043: interest expense is a cost, its sign in a filing is presentation (header);
               -- 050: so is a debt balance's, which can't be below zero
               CASE WHEN t.metric IN ('interest_expense', 'long_term_debt', 'long_term_debt_current')
                    THEN abs(f.value) ELSE f.value END AS value,
               f.accession_no, f.form, f.filed, f.ingested_at, f.cik,
               t.priority::numeric AS priority, m.additive, t.gold_line
        FROM facts f
        -- 055: and by taxonomy (an ifrs-full tag can share a us-gaap tag's name), and a company's own
        -- tags (an extension, a sum of members) only for that company
        JOIN silver.metric_tags t ON t.tag = f.tag AND t.taxonomy = f.taxonomy
                                 AND (t.company_id IS NULL OR t.company_id = f.company_id)
        -- 056: a currency for a monetary metric (silver.unit_fits), the company's own (header)
        JOIN silver.metrics m ON m.metric = t.metric AND silver.unit_fits(m.unit, f.unit)
        LEFT JOIN currency cu ON cu.company_id = f.company_id
        WHERE (m.unit NOT IN ('USD', 'USD/shares')
               OR f.unit = coalesce(cu.unit, 'USD')
                           || CASE WHEN m.unit = 'USD/shares' THEN '/shares' ELSE '' END)
          -- proxy and information statements (DEF 14A, DEFA14A, DEFR14A, DEFM14A,
          -- DEF 14C, PRE 14A, ...): pay-versus-performance net income, rounded
          AND coalesce(f.form, '') !~ '^(DEF|PRE)'
          AND f.period_end <= f.filed + 7
    ),
    summed AS (
        SELECT x.company_id, s.metric, array_to_string(s.tags, '+') AS tag, x.taxonomy, x.unit,
               x.period_start, x.period_end, x.period_type, sum(x.value) AS value, x.accession_no,
               x.form, x.filed, max(x.ingested_at) AS ingested_at, min(x.cik) AS cik, s.priority,
               x.additive, true AS gold_line
        FROM silver.metric_sums s
        JOIN tagged x ON x.metric = s.metric AND x.tag = ANY(s.tags)
        GROUP BY x.company_id, s.metric, s.tags, x.taxonomy, x.unit, x.period_start, x.period_end,
                 x.period_type, x.accession_no, x.form, x.filed, s.priority, x.additive
        -- every part present, and none a rounding of the other: State Street's 2019 10-Qs tag
        -- NoninterestIncome as -1 and 0 (it's a securities gain), beside 613 of interest income
        HAVING count(DISTINCT x.tag) = cardinality(s.tags)
           AND min(abs(x.value)) >= 0.01 * max(abs(x.value))
    ),
    loss_eps AS (  -- a loss quarter's diluted EPS is its basic EPS; ranks after the two diluted tags
        SELECT x.company_id, 'eps_diluted' AS metric, x.tag, x.taxonomy, x.unit, x.period_start,
               x.period_end, x.period_type, x.value, x.accession_no, x.form, x.filed,
               x.ingested_at, x.cik, 3::numeric AS priority, x.additive, true AS gold_line
        FROM tagged x
        WHERE x.metric = 'eps_basic' AND x.tag = 'EarningsPerShareBasic' AND x.value < 0
    ),
    -- 155: what a filing says is due within a year at a date, side by side: the current portion of
    -- long-term debt (LongTermDebtCurrent, else its tag with leases), the filer's own DebtCurrent,
    -- short-term borrowings and commercial paper (header, 1)
    current_debt AS (
        SELECT x.*,
               max(x.value) FILTER (WHERE x.tag = 'LongTermDebtCurrent') OVER w AS ltdc,
               max(x.value) FILTER (WHERE x.tag = 'LongTermDebtAndCapitalLeaseObligationsCurrent')
                   OVER w AS ltdc_leases,
               max(x.value) FILTER (WHERE x.tag = 'DebtCurrent') OVER w AS debt_current,
               max(x.value) FILTER (WHERE x.tag = 'ShortTermBorrowings') OVER w AS borrowings,
               bool_or(x.gold_line AND x.tag NOT IN ('LongTermDebtCurrent', 'DebtCurrent',
                       'LongTermDebtAndCapitalLeaseObligationsCurrent')) OVER w AS other_line
        FROM tagged x
        WHERE x.metric = 'long_term_debt_current' AND x.taxonomy = 'us-gaap'
          AND x.period_start IS NULL
        WINDOW w AS (PARTITION BY x.company_id, x.accession_no, x.period_end, x.unit)
    ),
    current_lines AS (
        SELECT d.company_id, d.metric,
               CASE WHEN k.joins THEN k.portion_tag || '+' || d.tag ELSE d.tag END AS tag,
               d.taxonomy, d.unit, d.period_start, d.period_end, d.period_type,
               CASE WHEN k.joins THEN k.portion + d.value ELSE d.value END AS value,
               d.accession_no, d.form, d.filed, d.ingested_at, d.cik,
               CASE WHEN d.tag = 'DebtCurrent' AND d.debt_current > k.portion THEN 0.5
                    WHEN k.joins AND d.tag = 'ShortTermBorrowings' THEN 0.6
                    WHEN k.joins THEN 0.7
                    WHEN k.alone AND d.tag = 'ShortTermBorrowings' THEN 14
                    WHEN k.alone THEN 15
                    ELSE d.priority END AS priority,
               d.additive, true AS gold_line
        FROM current_debt d
        CROSS JOIN LATERAL (
            SELECT coalesce(d.ltdc, d.ltdc_leases) AS portion,
                   CASE WHEN d.ltdc IS NOT NULL THEN 'LongTermDebtCurrent'
                        ELSE 'LongTermDebtAndCapitalLeaseObligationsCurrent' END AS portion_tag,
                   -- short-term borrowings, else commercial paper: the one part read
                   d.tag = 'ShortTermBorrowings'
                       OR (d.tag = 'CommercialPaper' AND d.borrowings IS NULL) AS part
        ) p
        CROSS JOIN LATERAL (
            -- a part added to the current portion where the filer gives no DebtCurrent and the part
            -- isn't the portion itself (equal, or up to 10% more: a total holding it). 172:
            -- commercial paper is never a total holding the portion: it is the portion only within
            -- 1% of it (Parker-Hannifin's "notes payable and long-term debt payable within one year"
            -- 1,791 beside its 1,800 of paper; Grainger's 126, CN's 1,184), and else a line of its
            -- own (Apple's 9,923 beside 9,345 of term debt, Analog Devices' 547 beside 499)
            SELECT p.portion, p.portion_tag,
                   p.part AND p.portion IS NOT NULL AND d.debt_current IS NULL AND d.value > 0
                   AND NOT (d.value BETWEEN 0.99 * p.portion
                                        AND CASE WHEN d.tag = 'CommercialPaper'
                                                 THEN 1.01 ELSE 1.10 END * p.portion) AS joins,
                   -- a part that is all the filing gives
                   p.part AND p.portion IS NULL AND d.debt_current IS NULL
                   AND NOT coalesce(d.other_line, false) AS alone
        ) k
        WHERE d.gold_line OR k.joins OR k.alone
    ),
    -- 155: a long-term debt of zero where a filing's balance sheet says there is none (header, 2):
    -- each periodic filing's assets at a date, whether it gives any long-term debt fact there (a
    -- line or an evidence tag) or a debt cash flow ending there, and its interest expense or paid,
    -- a year's worth
    debt_marks AS (
        SELECT x.company_id, x.accession_no, x.period_end,
               max(x.value) FILTER (WHERE x.tag = 'Assets' AND x.period_start IS NULL) AS assets,
               max(x.unit) FILTER (WHERE x.tag = 'Assets' AND x.period_start IS NULL) AS unit,
               max(x.form) AS form, max(x.filed) AS filed, max(x.ingested_at) AS ingested_at,
               min(x.cik) AS cik,
               coalesce(bool_or(x.value <> 0 AND (
                   (x.metric = 'long_term_debt' AND x.period_start IS NULL)
                   OR (x.metric = 'financing_cash_flow' AND NOT x.gold_line))), false) AS debt,
               max(x.value * 365 / (x.period_end - x.period_start + 1)) FILTER (
                   WHERE x.metric = 'interest_expense' AND x.period_end - x.period_start >= 80)
                   AS interest
        FROM tagged x
        WHERE (x.tag = 'Assets' OR x.metric IN ('long_term_debt', 'interest_expense')
               OR (x.metric = 'financing_cash_flow' AND NOT x.gold_line))
          AND coalesce(x.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
        GROUP BY x.company_id, x.accession_no, x.period_end
    ),
    no_debt AS (  -- any debt fact within the year to the date, in any periodic filing
        SELECT m.*,
               bool_or(m.debt) OVER (PARTITION BY m.company_id ORDER BY m.period_end
                                     RANGE BETWEEN '365 days' PRECEDING AND CURRENT ROW)
                   AS debt_in_year
        FROM debt_marks m
    ),
    no_debt_lines AS (
        SELECT n.company_id, 'long_term_debt'::text AS metric, 'no-debt'::text AS tag,
               'derived'::text AS taxonomy, n.unit, NULL::date AS period_start, n.period_end,
               'instant'::text AS period_type, 0::numeric AS value, n.accession_no, n.form, n.filed,
               n.ingested_at, n.cik, 99::numeric AS priority, false AS additive, true AS gold_line
        FROM no_debt n
        JOIN silver.companies co ON co.company_id = n.company_id
        WHERE n.assets > 0 AND NOT n.debt_in_year
          AND coalesce(n.interest, 0) <= 0.0025 * n.assets
          AND co.sic IS NOT NULL AND co.sic !~ '^6[0-7]'
    ),
    -- 165: a results release's figures (silver.release_figures, filing_parser/releases.py), after
    -- every tag, in the company's currency, and only where the company's XBRL gives the metric no
    -- figure ending within 7 days (a fiscal Q4 is then the 20-F's year less the releases' nine
    -- months, never the release's own quarter); revenue and total assets only at a size the
    -- company's own XBRL years and balance sheets within 450 days bear out, net income and
    -- operating income only beside the same release's revenue of the period (header, 2)
    release_read AS MATERIALIZED (
        SELECT o.company_id, f.figure_id, f.metric, f.period_start, f.period_end, f.months,
               f.value, f.section_key, f.table_no, f.row_no, f.col_no, r.accession_no, r.form,
               r.filed, r.read_at, r.cik, cu.unit
        FROM own o
        JOIN silver.release_reads r ON r.cik = o.cik
        JOIN silver.release_figures f ON f.accession_no = r.accession_no
        JOIN currency cu ON cu.company_id = o.company_id
        WHERE (p_as_of IS NULL OR r.filed <= p_as_of)
          -- named the company's currency, a bare dollar at a dollar company, or none named
          AND (f.currency = cu.unit OR f.currency IS NULL
               OR (f.currency = '$' AND cu.unit IN ('USD', 'CAD', 'AUD', 'NZD', 'HKD', 'SGD',
                                                     'TWD')))
    ),
    xbrl_ends AS MATERIALIZED (  -- where the company's XBRL gives each metric a figure
        SELECT DISTINCT x.company_id, x.metric, x.period_end, x.period_start IS NULL AS instant
        FROM tagged x
        WHERE x.gold_line AND x.metric IN ('revenue', 'net_income', 'operating_income',
                                           'total_assets')
          AND x.company_id IN (SELECT r.company_id FROM release_read r)
    ),
    release_refs AS MATERIALIZED (  -- the XBRL years and balance sheets a size is checked against
        SELECT x.company_id, x.metric, x.period_end, max(x.value) AS value
        FROM tagged x
        WHERE x.gold_line AND x.company_id IN (SELECT r.company_id FROM release_read r)
          AND ((x.metric = 'revenue' AND x.period_end - x.period_start BETWEEN 350 AND 380)
               OR (x.metric = 'total_assets' AND x.period_start IS NULL))
        GROUP BY x.company_id, x.metric, x.period_end
    ),
    release_open AS (  -- no XBRL figure of the metric ends within 7 days
        SELECT r.* FROM release_read r
        WHERE NOT EXISTS (SELECT 1 FROM xbrl_ends e
                          WHERE e.company_id = r.company_id AND e.metric = r.metric
                            AND e.instant = (r.months IS NULL)
                            AND abs(e.period_end - r.period_end) <= 7)
    ),
    release_sized AS MATERIALIZED (  -- revenue and total assets the nearest XBRL figure bears out
        SELECT s.* FROM (
            SELECT r.*, (SELECT x.value FROM release_refs x
                         WHERE x.company_id = r.company_id AND x.metric = r.metric
                           AND abs(x.period_end - r.period_end) <= 450
                         ORDER BY abs(x.period_end - r.period_end), x.period_end DESC
                         LIMIT 1) AS reference
            FROM release_open r
            WHERE r.metric IN ('revenue', 'total_assets')
        ) s
        WHERE s.reference > 0
          AND CASE WHEN s.metric = 'revenue'
                   THEN s.value * 12 / s.months BETWEEN 0.4 * s.reference AND 2.5 * s.reference
                   ELSE s.value BETWEEN 0.5 * s.reference AND 2 * s.reference END
    ),
    release_facts AS (
        SELECT l.company_id, l.metric,
               l.section_key || '/' || l.table_no || '/' || l.row_no || '/' || l.col_no AS tag,
               'release'::text AS taxonomy, l.unit, l.period_start, l.period_end,
               CASE WHEN l.period_start IS NULL THEN 'instant'
                    WHEN l.period_end - l.period_start BETWEEN 80 AND 120 THEN 'quarter'
                    WHEN l.period_end - l.period_start BETWEEN 350 AND 380 THEN 'annual'
                    ELSE 'ytd' END AS period_type,
               l.value, l.accession_no, l.form, l.filed, l.read_at AS ingested_at, l.cik,
               1000::numeric AS priority, m.additive, true AS gold_line
        FROM (
            SELECT s.company_id, s.metric, s.section_key, s.table_no, s.row_no, s.col_no, s.unit,
                   s.period_start, s.period_end, s.value, s.accession_no, s.form, s.filed,
                   s.read_at, s.cik
            FROM release_sized s
            UNION ALL
            SELECT r.company_id, r.metric, r.section_key, r.table_no, r.row_no, r.col_no, r.unit,
                   r.period_start, r.period_end, r.value, r.accession_no, r.form, r.filed,
                   r.read_at, r.cik
            FROM release_open r
            WHERE r.metric IN ('net_income', 'operating_income')
              AND EXISTS (SELECT 1 FROM release_sized v
                          WHERE v.accession_no = r.accession_no AND v.metric = 'revenue'
                            AND v.period_end = r.period_end AND v.months = r.months)
        ) l
        JOIN silver.metrics m ON m.metric = l.metric
    ),
    lines AS (
        SELECT * FROM tagged
        WHERE gold_line
          -- 155: these come from current_lines
          AND NOT (metric = 'long_term_debt_current' AND taxonomy = 'us-gaap'
                   AND period_start IS NULL)
        UNION ALL SELECT * FROM current_lines
        UNION ALL SELECT * FROM no_debt_lines
        UNION ALL SELECT * FROM summed
        UNION ALL SELECT * FROM loss_eps
        UNION ALL SELECT * FROM release_facts  -- 165
    ),
    -- 050: debt parts adding up to 1,000 or 1,000,000 times the same filing's total for the date
    -- are a scale slip in the parts (Bank First's 2019 10-K: 1,400,000,000 + 38,400,000,000 beside a
    -- LongTermDebt of 39,800,000)
    slipped AS (
        SELECT p.company_id, p.accession_no, p.period_end
        FROM (
            SELECT x.company_id, x.accession_no, x.period_end,
                   sum(x.value) FILTER (WHERE x.tag IN ('LongTermDebtCurrent', 'LongTermDebtNoncurrent'))
                       AS parts,
                   max(x.value) FILTER (WHERE x.tag = 'LongTermDebt') AS total
            FROM tagged x
            WHERE x.period_start IS NULL
              AND x.tag IN ('LongTermDebtCurrent', 'LongTermDebtNoncurrent', 'LongTermDebt')
            GROUP BY x.company_id, x.accession_no, x.period_end
        ) p
        WHERE p.total > 0
          AND (abs(p.parts / p.total - 1000) <= 5 OR abs(p.parts / p.total - 1000000) <= 5000)
    ),
    balance AS (  -- what the debt tests read at each date: each tag's latest filing
        SELECT y.company_id, y.period_end,
               max(y.value) FILTER (WHERE y.tag = 'Liabilities') AS liabilities,
               max(y.value) FILTER (WHERE y.tag = 'LiabilitiesCurrent') AS liabilities_current,
               max(y.value) FILTER (WHERE y.tag = 'Assets') AS assets,
               max(y.value) FILTER (WHERE y.metric = 'long_term_debt_current'
                                      AND y.rnk = 1) AS current_debt
        FROM (
            SELECT DISTINCT ON (x.company_id, x.tag, x.period_end) x.*,
                   dense_rank() OVER (PARTITION BY x.company_id, x.metric, x.period_end
                                      ORDER BY x.priority) AS rnk
            FROM tagged x
            WHERE x.period_start IS NULL
              AND (x.tag IN ('Liabilities', 'LiabilitiesCurrent', 'Assets')
                   -- 155: a short-term borrowing or commercial paper part isn't the current portion
                   OR (x.metric = 'long_term_debt_current' AND x.gold_line))
              AND NOT (x.tag IN ('LongTermDebtCurrent', 'LongTermDebtNoncurrent')  -- 050
                       AND EXISTS (SELECT 1 FROM slipped s
                                   WHERE s.company_id = x.company_id
                                     AND s.accession_no = x.accession_no
                                     AND s.period_end = x.period_end))
            ORDER BY x.company_id, x.tag, x.period_end, x.filed DESC, x.accession_no DESC
        ) y
        GROUP BY y.company_id, y.period_end
    )
    SELECT l.company_id, l.metric,
           CASE WHEN c.total THEN l.tag || '-' || 'CurrentPortion' ELSE l.tag END, l.taxonomy, l.unit,
           l.period_start, l.period_end, l.period_type,
           CASE WHEN c.total THEN l.value - b.current_debt ELSE l.value END,
           l.accession_no, l.form, l.filed, l.ingested_at, l.cik, l.priority, l.additive
    FROM lines l
    LEFT JOIN balance b ON (l.metric IN ('long_term_debt', 'long_term_debt_current') OR l.tag = 'Cash')
                       AND b.company_id = l.company_id AND b.period_end = l.period_end
    LEFT JOIN silver.companies co ON l.tag IN ('LongTermDebt', 'LongTermNotesPayable',
                                               'LongTermNotesAndLoans')
                                 AND co.company_id = l.company_id
    CROSS JOIN LATERAL (
        SELECT l.tag IN ('LongTermDebt', 'LongTermNotesPayable', 'LongTermNotesAndLoans')
               AND b.current_debt > 0
               -- a total holds its current portion: equal to it (all of the debt is current), or
               -- above it and above all noncurrent liabilities; below it, it's the noncurrent line
               AND (l.value = b.current_debt
                    OR (l.value > b.current_debt
                        AND l.value > (b.liabilities - b.liabilities_current) * 1.01)) AS total
    ) c
    WHERE NOT (l.metric IN ('long_term_debt', 'long_term_debt_current')
               AND l.value > coalesce(b.liabilities * 5, 'Infinity')
               AND l.value > coalesce(b.assets * 5, 'Infinity'))
      -- Cash only on a balance sheet's date: elsewhere it's a note (cash paid in a deal, Boston
      -- Scientific on 2023-02-20)
      AND NOT (l.tag = 'Cash' AND b.assets IS NULL)
      -- a negative "investment" under the tags 038 added is a mis-signed note (HCA's 2012 10-Q)
      AND NOT (l.metric = 'short_term_investments' AND l.priority > 4 AND l.value < 0)
      AND NOT (l.tag IN ('LongTermDebt', 'LongTermNotesPayable', 'LongTermNotesAndLoans')
               AND (co.sic IS NULL OR 'net_debt' = ANY(gold.not_applicable_metrics(l.company_id, co.sic))))
      -- 050: debt parts that are a scale slip of the filing's own total
      AND NOT (l.tag IN ('LongTermDebtCurrent', 'LongTermDebtNoncurrent') AND l.period_start IS NULL
               AND EXISTS (SELECT 1 FROM slipped s
                           WHERE s.company_id = l.company_id AND s.accession_no = l.accession_no
                             AND s.period_end = l.period_end))
$$;
-- 2. gold.best_facts: 155's body, the edits marked 172 (header, 1-3); two more columns, so DROP and
-- CREATE (SQL bodies calling it aren't bound to it: gold.quarterly_rows and ops.check_financials
-- read it with SELECT *, the new columns last)
DROP FUNCTION gold.best_facts(text[], date);

CREATE FUNCTION gold.best_facts(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS TABLE (company_id text, metric text, tag text, taxonomy text, unit text, period_start date,
               period_end date, period_type text, value numeric, accession_no text, form text,
               filed date, ingested_at timestamptz, cik text, priority numeric, additive boolean,
               basis_value numeric, basis_accession text)  -- 172
LANGUAGE sql STABLE AS $$
    -- 172: every usable version of each tag's figures (header, 1-3)
    WITH versions AS MATERIALIZED (
        SELECT v.*,
               -- 2: a 10-Q's figure for a whole year, ranked after an annual report's
               v.period_type = 'annual' AND coalesce(v.form, '') ~ '^10-Q' AS quarterly_year
        FROM (
            SELECT u.*,
                   -- 3: an annual report's figure of a flow for a quarter ending on a year's last
                   -- day that the same report gives the year (same tag, unit and value) is the
                   -- year (a share count or EPS can equal the year's)
                   u.additive AND u.period_type = 'quarter' AND u.value <> 0
                   AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)'
                   AND bool_or(u.period_type = 'annual') OVER (
                       PARTITION BY u.company_id, u.metric, u.tag, u.unit, u.accession_no,
                                    u.period_end, u.value) AS year_as_quarter
            FROM gold.usable_facts(p_company_ids, p_as_of) u  -- 085
        ) v
        WHERE NOT v.year_as_quarter
    ),
    -- 172 (1): the day each year's figure gold reads was filed, in tag_latest's order below
    years AS MATERIALIZED (
        SELECT DISTINCT ON (v.company_id, v.metric, v.tag, v.period_start, v.period_end)
               v.company_id, v.metric, v.tag, v.period_start, v.period_end, v.filed,
               v.accession_no
        FROM (
            SELECT v.*,
                   first_value(v.value) OVER (
                       PARTITION BY v.company_id, v.metric, v.tag, v.period_start, v.period_end
                       ORDER BY v.quarterly_year, v.filed DESC, v.accession_no DESC, v.cik)
                       AS latest_value
            FROM versions v
            WHERE v.period_type = 'annual'
        ) v
        ORDER BY v.company_id, v.metric, v.tag, v.period_start, v.period_end, v.quarterly_year,
                 v.value IS DISTINCT FROM v.latest_value,
                 coalesce(v.form, '') !~ '^(10-K|10-Q|20-F|40-F)', v.filed DESC,
                 v.accession_no DESC, v.cik
    ),
    -- 172 (1): a year whose own annual report restated the year before it (the tag's prior year
    -- in the report differs from what the filings before it gave): the report is on a new basis,
    -- as the later filings' recast quarters are, so the year has no basis of its own. Bank of
    -- America's 2025 10-K gave 2024's revenue as 105,856M against 101,887M in its 2024 10-K (a new
    -- presentation), and its 2026 10-Qs recast 2025's nine months to match (81,917M -> 84,730M):
    -- 2025's Q4 is 113,097 - 84,730. IFF's, S&P Global's and Resideo's 2025 10-Ks gave 2024 as
    -- before, and their recasts came after.
    -- No joins here or below: the planner's estimates of usable_facts' rows are a few, and a join
    -- of these sets runs as a nested loop (the first draft compared 800M pairs for 8 companies).
    -- Windows over one sorted set instead.
    -- an annual figure a filing changed from what an earlier day's filing gave for the year ending
    -- that day, whatever start either gave it (Caterpillar's FY2010 10-K: 2009's capex 1,504M for
    -- 2008-12-31..2009-12-31, against 1,348M for 2009-01-01..2009-12-31 in its FY2009 10-K)
    restated AS (
        SELECT v.company_id, v.metric, v.tag, v.accession_no, v.period_end
        FROM (SELECT v.*,
                     lag(v.value) OVER w AS earlier_value, lag(v.filed) OVER w AS earlier_filed
              FROM versions v
              WHERE v.period_type = 'annual'
              WINDOW w AS (PARTITION BY v.company_id, v.metric, v.tag, v.period_end
                           ORDER BY v.filed, v.accession_no)) v
        WHERE v.earlier_filed < v.filed AND v.value IS DISTINCT FROM v.earlier_value
    ),
    year_bases AS (  -- each year, and whether its report restated a year ending by its start
        SELECT x.company_id, x.metric, x.tag, x.period_start, x.period_end, x.filed,
               x.restating
        FROM (
            SELECT x.*,
                   bool_or(x.change) OVER (
                       PARTITION BY x.company_id, x.metric, x.tag, x.accession_no ORDER BY x.k
                       RANGE BETWEEN interval '8 days' PRECEDING AND interval '6 days' FOLLOWING)
                       AS restating
            FROM (
                SELECT y.company_id, y.metric, y.tag, y.accession_no, y.period_start AS k,
                       y.period_start, y.period_end, y.filed, false AS change
                FROM years y
                UNION ALL
                SELECT r.company_id, r.metric, r.tag, r.accession_no, r.period_end,
                       NULL, NULL, NULL, true
                FROM restated r
            ) x
        ) x
        WHERE NOT x.change
    ),
    -- 172 (1): each quarter's or year-to-date period's year: the first year of its tag ending on
    -- or after its end - 7, if that year starts by its start + 7 (one tag's years don't overlap).
    -- Every version and every year in one order by end: a running min from the latest end back
    -- gives each version the first year at or after it.
    marked AS (
        SELECT x.*,
               min(x.year_key) OVER (PARTITION BY x.company_id, x.metric, x.tag
                                     ORDER BY x.k DESC NULLS FIRST) AS next_year
        FROM (
            SELECT v.company_id, v.metric, v.tag, v.taxonomy, v.unit, v.period_start,
                   v.period_end, v.period_type, v.value, v.accession_no, v.form, v.filed,
                   v.ingested_at, v.cik, v.priority, v.additive, v.quarterly_year,
                   CASE WHEN v.period_type IN ('quarter', 'ytd') THEN v.period_end - 7 END AS k,
                   NULL::text AS year_key
            FROM versions v
            UNION ALL
            -- a restating year's key has no filing day: its periods have no year's basis
            SELECT y.company_id, y.metric, y.tag, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL, NULL, NULL, NULL, y.period_end,
                   to_char(y.period_end, 'YYYYMMDD') || to_char(y.period_start, 'YYYYMMDD')
                       || CASE WHEN y.restating THEN '' ELSE to_char(y.filed, 'YYYYMMDD') END
            FROM year_bases y
        ) x
    ),
    tag_latest AS (
        SELECT DISTINCT ON (u.company_id, u.metric, u.tag, u.period_start, u.period_end)
               u.company_id, u.metric, u.tag, u.taxonomy, u.unit, u.period_start, u.period_end,
               u.period_type, u.value, u.accession_no, u.form, u.filed, u.ingested_at, u.cik,
               u.priority, u.additive, u.first_filed,
               -- 172 (1): what the period's filings gave by the day its year was filed, where a
               -- later filing changed it: the year's own basis
               CASE WHEN u.basis_value IS DISTINCT FROM u.latest_value THEN u.basis_value END
                   AS basis_value,
               CASE WHEN u.basis_value IS DISTINCT FROM u.latest_value THEN u.basis_accession END
                   AS basis_accession
        FROM (
            SELECT u.*,
                   -- 077: when the tag first gave this period (a later filing's comparative or not)
                   min(u.filed) OVER k AS first_filed,
                   -- 155: the latest filing's value, which a periodic report stating it too cites;
                   -- 172 (2): an annual report's year first
                   first_value(u.value) OVER (k ORDER BY u.quarterly_year, u.filed DESC,
                                                         u.accession_no DESC, u.cik)
                       AS latest_value,
                   -- 172 (1): the latest filed by the year's day (none filed by then: the latest)
                   first_value(u.value) OVER (k ORDER BY u.filed > u.year_filed, u.filed DESC,
                                                         u.accession_no DESC, u.cik)
                       AS basis_value,
                   first_value(u.accession_no) OVER (k ORDER BY u.filed > u.year_filed,
                                                                u.filed DESC, u.accession_no DESC,
                                                                u.cik)
                       AS basis_accession
            FROM (
                SELECT m.*,
                       CASE WHEN length(m.next_year) = 24
                             AND to_date(substr(m.next_year, 9, 8), 'YYYYMMDD') <= m.period_start + 7
                            THEN to_date(substr(m.next_year, 17, 8), 'YYYYMMDD') END AS year_filed
                FROM marked m
                WHERE m.year_key IS NULL  -- the versions
            ) u
            WINDOW k AS (PARTITION BY u.company_id, u.metric, u.tag, u.period_start, u.period_end)
        ) u
        ORDER BY u.company_id, u.metric, u.tag, u.period_start, u.period_end,
                 u.quarterly_year,  -- 172 (2)
                 u.value IS DISTINCT FROM u.latest_value,
                 coalesce(u.form, '') !~ '^(10-K|10-Q|20-F|40-F)',  -- 155
                 u.filed DESC, u.accession_no DESC, u.cik
    ),
    -- 077: a year whose net income the company's own filings of the year tag ProfitLoss only (the
    -- annual figure ProfitLoss, never NetIncomeLoss; a year: 350-380 days), NetIncomeLoss for its
    -- periods coming only from later filings' comparatives (first filed 100+ days after the year
    -- ended). Inside it ProfitLoss reads first, so the year's quarters, its year-to-date figures and
    -- the fiscal Q4 derived from them are one line. PNC's 2025: ProfitLoss in every filing of the
    -- year, NetIncomeLoss only in two 2026 10-Qs' comparatives (Q2, Q3, six and nine months): gold
    -- read Q1 ProfitLoss, Q2-Q3 NetIncomeLoss and a Q4 of the year's ProfitLoss less nine months of
    -- NetIncomeLoss.
    profit_loss_years AS MATERIALIZED (
        SELECT y.company_id, y.period_start, y.period_end
        FROM (SELECT t.company_id, t.period_start, t.period_end
              FROM tag_latest t
              WHERE t.metric = 'net_income' AND t.taxonomy = 'us-gaap'
                AND t.tag IN ('NetIncomeLoss', 'ProfitLoss')
                AND t.period_end - t.period_start BETWEEN 350 AND 380
              GROUP BY t.company_id, t.period_start, t.period_end
              HAVING NOT bool_or(t.tag = 'NetIncomeLoss')) y
        WHERE NOT EXISTS (SELECT 1 FROM tag_latest n
                          WHERE n.company_id = y.company_id AND n.metric = 'net_income'
                            AND n.taxonomy = 'us-gaap' AND n.tag = 'NetIncomeLoss'
                            AND n.period_start >= y.period_start
                            AND n.period_end <= y.period_end
                            AND n.first_filed <= y.period_end + 100)
    ),
    ranked AS (  -- 077: the order tags are believed in; priority, but for that rule
        SELECT t.*,
               CASE WHEN t.metric = 'net_income' AND t.taxonomy = 'us-gaap' AND t.tag = 'ProfitLoss'
                         AND EXISTS (SELECT 1 FROM profit_loss_years y
                                     WHERE y.company_id = t.company_id
                                       AND t.period_start >= y.period_start
                                       AND t.period_end <= y.period_end)
                    THEN 0 ELSE t.priority END AS rank,
               -- 080: an industry total, read only where no other revenue tag gives the period
               (t.metric = 'revenue' AND t.taxonomy = 'us-gaap'
                AND t.tag IN ('RealEstateRevenueNet', 'SalesRevenueGoodsNet',
                              'SalesRevenueServicesNet')) AS fallback
        FROM tag_latest t
    ),
    -- 064: the period's positive revenue values, and the largest of its other money figures (any
    -- other metric with the same start and end), for the scale test below
    scales AS (
        SELECT t.*,
               array_agg(t.value) FILTER (WHERE t.metric = 'revenue' AND t.value > 0) OVER wm
                   AS revenue_values,
               max(abs(t.value)) FILTER (WHERE t.metric <> 'revenue' AND t.unit ~ '^[A-Z]{3}$')
                   OVER wp AS other_max
        FROM ranked t  -- 077
        WINDOW wp AS (PARTITION BY t.company_id, t.period_start, t.period_end),
               wm AS (PARTITION BY t.company_id, t.period_start, t.period_end, t.metric)
    ),
    -- 064: two revenue tags of a period 1,000 or 1,000,000 times apart (within 0.5%) are one figure
    -- in two scales. The larger is the slip when it is over 100 times every other money figure of
    -- the period, else the smaller is (also when the period has no other figure). A slip is no
    -- evidence for revenue's rules below and sorts after every other tag.
    slips AS (
        SELECT s.*,
               CASE WHEN s.metric = 'revenue' AND s.value > 0 THEN EXISTS (
                   SELECT 1 FROM unnest(s.revenue_values) v
                   WHERE ((s.value BETWEEN v * 995 AND v * 1005
                           OR s.value BETWEEN v * 995000 AND v * 1005000)
                          AND s.value > 100 * s.other_max)
                      OR ((v BETWEEN s.value * 995 AND s.value * 1005
                           OR v BETWEEN s.value * 995000 AND s.value * 1005000)
                          AND (s.other_max IS NULL OR v <= 100 * s.other_max)))
               ELSE false END AS slipped
        FROM scales s
    ),
    weighed AS (  -- revenue's rules (039's and 064's headers) read the period's other tags
        SELECT t.*,
               -- 064: a slip counts for none of these
               max(t.filed) FILTER (WHERE t.value >= 1000000 AND NOT t.slipped) OVER w AS large_filed,
               max(t.filed) FILTER (WHERE t.value > 0 AND t.value < 1000000 AND NOT t.slipped) OVER w
                   AS small_filed,
               max(t.value) FILTER (WHERE NOT t.slipped AND t.tag IN (
                   'RevenueFromContractWithCustomerExcludingAssessedTax',
                   'RevenueFromContractWithCustomerIncludingAssessedTax')) OVER w AS contract_value,
               -- 064: the gross line a net revenue figure is compared with
               max(t.value) FILTER (WHERE NOT t.slipped AND t.tag IN ('Revenues',
                   'RevenueFromContractWithCustomerExcludingAssessedTax',
                   'RevenueFromContractWithCustomerIncludingAssessedTax')) OVER w AS gross_value,
               -- 080: the period's industry totals (the first and last of their tags) and the
               -- largest of its other revenue values; positive, neither a slip
               min(t.tag) FILTER (WHERE t.fallback AND t.value > 0) OVER w AS fallback_tag,
               max(t.tag) FILTER (WHERE t.fallback AND t.value > 0) OVER w AS fallback_tag_last,
               max(t.value) FILTER (WHERE t.fallback AND t.value > 0 AND NOT t.slipped) OVER w
                   AS fallback_value,
               max(t.value) FILTER (WHERE t.metric = 'revenue' AND NOT t.fallback AND t.value > 0
                                      AND NOT t.slipped) OVER w AS trusted_value
        FROM slips t  -- 064
        WINDOW w AS (PARTITION BY t.company_id, t.metric, t.period_start, t.period_end)
    ),
    -- 080: an industry total the company's own filings give as a part: under 80% of another
    -- revenue tag's value for the same period, in any filing (Ultragenyx's product sales beside
    -- its total, Tiptree's real estate line beside an insurer's revenues). Never read there; nor
    -- where silver.industry_total_exclusions says so (sales before excise taxes, a predecessor).
    fallback_parts AS MATERIALIZED (
        SELECT x.company_id, x.tag
        FROM weighed x
        WHERE x.fallback AND x.value < 0.8 * x.trusted_value
        UNION
        SELECT e.company_id, e.tag
        FROM silver.industry_total_exclusions e
        WHERE e.company_id = ANY(p_company_ids)
    ),
    judged AS (
        SELECT x.*,
               -- 080: the period's one industry total, at a company that never gives it as a part
               -- (two of them in one period are parts of a total no tag gives: neither is read)
               CASE WHEN x.fallback_tag IS NULL OR x.fallback_tag <> x.fallback_tag_last THEN false
                    ELSE NOT EXISTS (SELECT 1 FROM fallback_parts p
                                     WHERE p.company_id = x.company_id
                                       AND p.tag = x.fallback_tag) END AS fallback_readable
        FROM weighed x
    )
    SELECT DISTINCT ON (x.company_id, x.metric, x.period_start, x.period_end)
           x.company_id, x.metric, x.tag, x.taxonomy, x.unit, x.period_start, x.period_end,
           x.period_type, x.value, x.accession_no, x.form, x.filed, x.ingested_at, x.cik, x.priority,
           x.additive, x.basis_value, x.basis_accession  -- 172
    FROM judged x  -- 080
    WHERE NOT (x.fallback AND (x.value <= 0 OR NOT x.fallback_readable))  -- 080
    ORDER BY x.company_id, x.metric, x.period_start, x.period_end,
             x.slipped,  -- 064: a scale slip after every other tag
             (x.metric = 'revenue' AND x.period_start IS NOT NULL
              AND ((x.value = 0 AND (x.large_filed >= x.filed OR x.small_filed > x.filed))
                   OR (x.tag = 'Revenues' AND x.value > 0 AND x.value < 0.2 * x.contract_value)
                   -- 064: net revenue under 20% of the gross line is a part too (Rectitude 0.2%)
                   OR (x.tag = 'RevenuesNetOfInterestExpense' AND x.value > 0
                       AND x.value < 0.2 * x.gross_value)
                   -- 080: any other revenue tag under 20% of the period's industry total is a part
                   -- (Conagra's Revenues of $1.6-1.7B beside $13B of net sales, FY2012-2016)
                   OR (NOT x.fallback AND x.fallback_readable AND x.value > 0
                       AND x.value < 0.2 * x.fallback_value)))
                 IS TRUE,
             x.rank, x.filed DESC, x.accession_no DESC, x.cik  -- 077: rank, not priority
$$;
-- 3. gold.quarterly_rows: 155's body, the edits marked 172 (header, 1 and 5) ----------------------
CREATE OR REPLACE FUNCTION gold.quarterly_rows(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS SETOF gold.quarter_row
LANGUAGE sql STABLE AS $$
    WITH RECURSIVE best AS MATERIALIZED (
        SELECT * FROM gold.best_facts(p_company_ids, p_as_of)  -- 085
    ),
    year_to_date AS (
        SELECT b.*,
               lag(value)        OVER w AS prev_value,
               lag(period_end)   OVER w AS prev_end,
               lag(accession_no) OVER w AS prev_accession,
               lag(ingested_at)  OVER w AS prev_ingested_at,
               lag(priority)     OVER w AS prev_priority,
               -- 172: a fiscal Q4 is the year less the nine months on the year's basis: as filed
               -- by the day the year was, where a later filing restated them (gold.best_facts)
               CASE WHEN period_type = 'annual' THEN lag(basis_value) OVER w END
                   AS prev_basis_value,
               CASE WHEN period_type = 'annual' THEN lag(basis_accession) OVER w END
                   AS prev_basis_accession
        FROM best b
        WHERE period_type <> 'instant'
        WINDOW w AS (PARTITION BY company_id, metric, period_start ORDER BY period_end)
    ),
    reported AS (
        SELECT company_id, metric, period_start, period_end, value, unit,
               'reported' AS value_source, taxonomy || ':' || tag AS source_tag, accession_no,
               form, filed, ARRAY[accession_no] AS source_accessions, ingested_at, priority
        FROM best
        -- instants are balance-sheet values; a flow metric tagged at an instant (UnitedHealth
        -- tags each dividend payment on its payment date) is not a quarter
        WHERE period_type = 'quarter' OR (period_type = 'instant' AND NOT additive)
    ),
    derived AS (
        SELECT company_id, metric, prev_end + 1 AS period_start, period_end, value - prior AS value,
               unit, 'derived' AS value_source, taxonomy || ':' || tag AS source_tag, accession_no,
               form, filed, ARRAY[prior_accession, accession_no] AS source_accessions,
               greatest(ingested_at, prev_ingested_at) AS ingested_at,
               greatest(priority, prev_priority) AS priority
        FROM year_to_date
        CROSS JOIN LATERAL (  -- 172
            SELECT coalesce(prev_basis_value, prev_value) AS prior,
                   coalesce(prev_basis_accession, prev_accession) AS prior_accession
        ) p
        WHERE additive AND period_end - prev_end BETWEEN 80 AND 120
          -- a derived quarter of a metric that can't be negative came out negative: one of its
          -- two inputs is wrong (Cytek's 2024 10-K re-tagged 2022 Revenues as 2,963,000 against
          -- 164,036,000 everywhere else). Leave the quarter missing rather than publish it.
          AND NOT (value - prior < 0 AND metric IN (
              'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
              'depreciation_amortization', 'stock_based_compensation', 'share_buybacks',
              'dividends_paid', 'interest_expense'))  -- interest_expense since 043
    ),
    both_kinds AS (
        SELECT * FROM reported UNION ALL SELECT * FROM derived
    ),
    compared AS (
        SELECT b.*, max(b.value) FILTER (WHERE b.value_source = 'derived') OVER (
                   PARTITION BY b.company_id, b.metric, b.period_end, b.accession_no, b.source_tag
               ) AS difference
        FROM both_kinds b
    ),
    candidates AS (
        SELECT company_id, metric, period_start, period_end, value, unit, value_source, source_tag,
               accession_no, form, filed, source_accessions, ingested_at, priority
        FROM compared c
        -- a figure rounded for a sentence ("we paid $6.0 billion"), tagged in the same filing as an
        -- exact year to date: the difference is the exact quarter (NVIDIA's Q2 FY2027 dividends,
        -- 6,290 - 243 = 6,047, not 6,000; Cisco's "$1.5 billion" against 1,486; American Eagle's
        -- "$9.3 million" of stock compensation against 9.257). The reported figure has at most two
        -- significant digits, the difference at least three that aren't zero, and they're 0.2-2%
        -- apart. Tried on the sample and narrowed: three digits also took IBM's 5,260 of SG&A, which a
        -- filer in millions can state exactly while an earlier quarter was restated; and a difference
        -- like Lowe's 449 against 450 is that filer's own rounding of each year-to-date figure.
        WHERE NOT (c.value_source = 'reported' AND c.difference IS NOT NULL AND c.value <> 0
                   AND abs(c.value - c.difference) BETWEEN 0.002 * abs(c.difference)
                                                       AND 0.02 * abs(c.difference)
                   AND mod(c.value, power(10::numeric, floor(log(nullif(abs(c.value), 0))) - 1)) = 0
                   AND mod(c.difference, power(10::numeric, floor(log(nullif(abs(c.value), 0))) - 2)) <> 0)
    ),
    -- calendar votes per company and date: metrics with a balance-sheet value on it, and
    -- metrics with any fact ending on it
    votes AS (
        SELECT company_id, period_end AS day,
               count(DISTINCT metric) FILTER (WHERE period_type = 'instant') AS instants,
               count(DISTINCT metric) AS metrics
        FROM best
        GROUP BY company_id, period_end
    ),
    scored AS (  -- a quarter's votes: its last day's plus the day before its first day's
        SELECT c.*,
               coalesce(e.instants, 0) + coalesce(s.instants, 0) AS calendar_instants,
               coalesce(e.metrics, 0) + coalesce(s.metrics, 0) AS calendar_metrics
        FROM candidates c
        LEFT JOIN votes e ON e.company_id = c.company_id AND e.day = c.period_end
        LEFT JOIN votes s ON s.company_id = c.company_id AND s.day = c.period_start - 1
    ),
    per_end AS (  -- one row per period end
        SELECT DISTINCT ON (company_id, metric, period_end) *
        FROM scored
        ORDER BY company_id, metric, period_end, calendar_instants DESC, calendar_metrics DESC,
                 priority, value_source = 'reported' DESC, filed DESC, accession_no DESC,
                 source_accessions DESC, period_start DESC, source_tag, value,
                 ingested_at DESC
    ),
    ranked AS MATERIALIZED (  -- the same order across period ends: rnk 1 is the best row
        SELECT p.*, daterange(period_start, period_end, '[]') AS span,
               row_number() OVER (
                   PARTITION BY company_id, metric
                   ORDER BY calendar_instants DESC, calendar_metrics DESC, priority,
                            value_source = 'reported' DESC, filed DESC, accession_no DESC,
                            source_accessions DESC, period_start DESC, source_tag, value,
                            ingested_at DESC, period_end DESC) AS rnk
        FROM per_end p
    ),
    clashing AS (  -- duration rows overlapping another of their metric by more than 7 days
        SELECT DISTINCT a.company_id, a.metric, a.rnk, a.span
        FROM ranked a
        JOIN ranked b ON b.company_id = a.company_id AND b.metric = a.metric AND b.rnk <> a.rnk
        WHERE a.period_start IS NOT NULL AND b.period_start IS NOT NULL
          AND upper(a.span * b.span) - lower(a.span * b.span) > 7
    ),
    queue AS MATERIALIZED (
        SELECT c.*, row_number() OVER (PARTITION BY company_id, metric ORDER BY rnk) AS i
        FROM clashing c
    ),
    greedy AS (  -- best first: keep a row unless it overlaps one already kept by > 7 days
        SELECT company_id, metric, i, ARRAY[span] AS kept, ARRAY[rnk] AS kept_ranks
        FROM queue
        WHERE i = 1
        UNION ALL
        SELECT q.company_id, q.metric, q.i,
               CASE WHEN x.clash THEN g.kept ELSE g.kept || q.span END,
               CASE WHEN x.clash THEN g.kept_ranks ELSE g.kept_ranks || q.rnk END
        FROM greedy g
        JOIN queue q ON q.company_id = g.company_id AND q.metric = g.metric AND q.i = g.i + 1
        CROSS JOIN LATERAL (
            SELECT EXISTS (SELECT 1 FROM unnest(g.kept) k
                           WHERE upper(k * q.span) - lower(k * q.span) > 7) AS clash
        ) x
    ),
    dropped AS (
        SELECT q.company_id, q.metric, q.rnk
        FROM queue q
        JOIN (SELECT DISTINCT ON (company_id, metric) company_id, metric, kept_ranks
              FROM greedy
              ORDER BY company_id, metric, i DESC) g
          ON g.company_id = q.company_id AND g.metric = q.metric
        WHERE q.rnk <> ALL (g.kept_ranks)
    ),
    -- 043's first INSERT: the series' rows
    kept AS MATERIALIZED (
        SELECT r.company_id, r.metric, r.period_start, r.period_end, r.value, r.unit,
               r.value_source, r.source_tag, r.accession_no, r.form, r.filed, r.source_accessions,
               r.ingested_at
        FROM ranked r
        LEFT JOIN dropped d
          ON d.company_id = r.company_id AND d.metric = r.metric AND d.rnk = r.rnk
        WHERE d.rnk IS NULL
    ),
    -- 172: a fiscal Q4 where no nine months give it: the year less its three quarters, where the
    -- series holds them, one after another from the year's start, and nothing ending at the year's
    -- end (ASML: its 6-K releases print quarters only, so its 20-F year never had a Q4 nor a TTM
    -- after it). One year per end: the best_facts order derived_rows' stated years use.
    q4_years AS (
        SELECT DISTINCT ON (b.company_id, b.metric, b.period_end) b.*
        FROM best b
        WHERE b.period_type = 'annual' AND b.additive
        ORDER BY b.company_id, b.metric, b.period_end, b.priority, b.filed DESC,
                 b.accession_no DESC, b.period_start DESC
    ),
    -- Without joins (the planner's estimates here are a few rows, and a join of these sets runs as
    -- a nested loop): the series' quarters and these years in one order by end. A quarter belongs
    -- to the first year whose last 80 days begin after it ends (a running min from the latest
    -- back), if it starts by the year's start - 7.
    q4_marks AS (
        SELECT x.*,
               min(x.year_key) OVER (PARTITION BY x.company_id, x.metric
                                     ORDER BY x.k DESC) AS year_of,
               -- for a year: the series' rows ending after its last 80 days begin, to its end + 7
               count(*) FILTER (WHERE x.year_key IS NULL) OVER (
                   PARTITION BY x.company_id, x.metric ORDER BY x.k
                   RANGE BETWEEN interval '1 day' FOLLOWING AND interval '87 days' FOLLOWING)
                   AS later
        FROM (
            SELECT k.company_id, k.metric, k.period_end AS k, NULL::text AS year_key,
                   k.period_start, k.period_end, k.value, k.unit, k.ingested_at,
                   array_to_string(k.source_accessions, ',') AS accessions,
                   NULL::text AS taxonomy, NULL::text AS tag, NULL::text AS accession_no,
                   NULL::text AS form, NULL::date AS filed
            FROM kept k
            WHERE k.period_start IS NOT NULL
            UNION ALL
            SELECT y.company_id, y.metric, y.period_end - 80,
                   to_char(y.period_end, 'YYYYMMDD') || to_char(y.period_start, 'YYYYMMDD'),
                   y.period_start, y.period_end, y.value, y.unit, y.ingested_at, NULL,
                   y.taxonomy, y.tag, y.accession_no, y.form, y.filed
            FROM q4_years y
        ) x
    ),
    q4_parts AS (  -- each such year and the quarters inside it, which the series holds three of
        SELECT m.company_id, m.metric,
               max(m.period_start) FILTER (WHERE m.year_key IS NOT NULL) AS year_start,
               max(m.period_end) FILTER (WHERE m.year_key IS NOT NULL) AS period_end,
               max(m.value) FILTER (WHERE m.year_key IS NOT NULL) AS year_value,
               max(m.unit) FILTER (WHERE m.year_key IS NOT NULL) AS year_unit,
               max(m.taxonomy) AS taxonomy, max(m.tag) AS tag,
               max(m.accession_no) AS accession_no, max(m.form) AS form, max(m.filed) AS filed,
               max(m.ingested_at) FILTER (WHERE m.year_key IS NOT NULL) AS ingested_at,
               max(m.later) FILTER (WHERE m.year_key IS NOT NULL) AS later,
               count(*) FILTER (WHERE m.year_key IS NULL) AS n,
               sum(m.value) FILTER (WHERE m.year_key IS NULL) AS nine_months,
               min(m.period_start) FILTER (WHERE m.year_key IS NULL) AS first_start,
               max(m.period_end) FILTER (WHERE m.year_key IS NULL) AS last_end,
               count(DISTINCT m.unit) = 1 AS one_unit,
               sum(m.period_end - m.period_start + 1) FILTER (WHERE m.year_key IS NULL) AS days,
               max(m.ingested_at) FILTER (WHERE m.year_key IS NULL) AS parts_ingested_at,
               string_agg(m.accessions, ',') FILTER (WHERE m.year_key IS NULL) AS accessions
        FROM q4_marks m
        WHERE m.year_of IS NOT NULL
          AND (m.year_key IS NOT NULL
               OR m.period_start >= to_date(substr(m.year_of, 9, 8), 'YYYYMMDD') - 7)
        GROUP BY m.company_id, m.metric, m.year_of
    ),
    q4_rows AS (
        SELECT p.company_id, p.metric, p.last_end + 1 AS period_start, p.period_end,
               p.year_value - p.nine_months AS value, p.year_unit AS unit,
               'derived' AS value_source, p.taxonomy || ':' || p.tag AS source_tag,
               p.accession_no, p.form, p.filed,
               ARRAY(SELECT DISTINCT a
                     FROM unnest(string_to_array(p.accessions, ',') || p.accession_no) a
                     ORDER BY 1) AS source_accessions,
               greatest(p.ingested_at, p.parts_ingested_at) AS ingested_at
        FROM q4_parts p
        -- three quarters one after another from the year's start (gaps of 7 days at most in all),
        -- and a fourth of 80-120 days left with nothing of the series in it
        WHERE p.n = 3 AND p.one_unit AND p.first_start <= p.year_start + 7
          AND p.days >= p.last_end - p.first_start + 1 - 7
          AND p.period_end - p.last_end BETWEEN 80 AND 120
          AND p.later = 0
          -- 039's rule for a derived quarter that can't be negative
          AND NOT (p.year_value - p.nine_months < 0 AND p.metric IN (
              'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
              'depreciation_amortization', 'stock_based_compensation', 'share_buybacks',
              'dividends_paid', 'interest_expense'))
    ),
    series AS MATERIALIZED (
        SELECT * FROM kept
        UNION ALL
        SELECT * FROM q4_rows
    ),
    -- revenue less cost, where the filing prints no gross profit (043's second INSERT, over the
    -- series' rows above instead of the table it read them back from). 085: its keyed reads of
    -- that table as one pass: each quarter's revenue, cost, operating income, SG&A and R&D side by
    -- side (one row per metric and end in the series)
    lines AS (
        SELECT s.company_id, s.period_end,
               max(s.value) FILTER (WHERE s.metric = 'revenue') AS revenue,
               max(s.period_start) FILTER (WHERE s.metric = 'revenue') AS revenue_start,
               max(s.unit) FILTER (WHERE s.metric = 'revenue') AS unit,
               max(s.accession_no) FILTER (WHERE s.metric = 'revenue') AS revenue_accession,
               max(s.form) FILTER (WHERE s.metric = 'revenue') AS revenue_form,
               max(s.filed) FILTER (WHERE s.metric = 'revenue') AS revenue_filed,
               max(s.source_accessions) FILTER (WHERE s.metric = 'revenue') AS revenue_accessions,
               max(s.ingested_at) FILTER (WHERE s.metric = 'revenue') AS revenue_ingested_at,
               max(s.value) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost,
               max(s.period_start) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_start,
               max(s.accession_no) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_accession,
               max(s.form) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_form,
               max(s.filed) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_filed,
               max(s.source_accessions) FILTER (WHERE s.metric = 'cost_of_revenue')
                   AS cost_accessions,
               max(s.ingested_at) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_ingested_at,
               max(s.value) FILTER (WHERE s.metric = 'operating_income') AS operating_income,
               max(s.value) FILTER (WHERE s.metric = 'sga') AS sga,
               max(s.value) FILTER (WHERE s.metric = 'research_and_development') AS rnd,
               -- 155: net sales (084: Walmart's and Costco's), with their provenance
               max(s.value) FILTER (WHERE s.metric = 'net_sales') AS net_sales,
               max(s.period_start) FILTER (WHERE s.metric = 'net_sales') AS net_sales_start,
               max(s.accession_no) FILTER (WHERE s.metric = 'net_sales') AS net_sales_accession,
               max(s.form) FILTER (WHERE s.metric = 'net_sales') AS net_sales_form,
               max(s.filed) FILTER (WHERE s.metric = 'net_sales') AS net_sales_filed,
               max(s.source_accessions) FILTER (WHERE s.metric = 'net_sales')
                   AS net_sales_accessions,
               max(s.ingested_at) FILTER (WHERE s.metric = 'net_sales') AS net_sales_ingested_at
        FROM series s
        WHERE s.metric IN ('revenue', 'cost_of_revenue', 'operating_income', 'sga',
                           'research_and_development', 'net_sales')
        GROUP BY s.company_id, s.period_end
    ),
    -- 155: a warehouse club's or variety store's gross profit is on its net sales where gold reads
    -- them (084: Walmart, Costco): the quarter's net sales stand in for revenue, provenance too
    based AS (
        SELECT l.company_id, l.period_end, l.unit, l.cost, l.cost_start, l.cost_accession,
               l.cost_form, l.cost_filed, l.cost_accessions, l.cost_ingested_at,
               l.operating_income, l.sga, l.rnd, co.sic, n.on_net_sales,
               CASE WHEN n.on_net_sales THEN l.net_sales ELSE l.revenue END AS revenue,
               CASE WHEN n.on_net_sales THEN l.net_sales_start ELSE l.revenue_start END
                   AS revenue_start,
               CASE WHEN n.on_net_sales THEN l.net_sales_accession ELSE l.revenue_accession END
                   AS revenue_accession,
               CASE WHEN n.on_net_sales THEN l.net_sales_form ELSE l.revenue_form END
                   AS revenue_form,
               CASE WHEN n.on_net_sales THEN l.net_sales_filed ELSE l.revenue_filed END
                   AS revenue_filed,
               CASE WHEN n.on_net_sales THEN l.net_sales_accessions ELSE l.revenue_accessions END
                   AS revenue_accessions,
               CASE WHEN n.on_net_sales THEN l.net_sales_ingested_at ELSE l.revenue_ingested_at END
                   AS revenue_ingested_at
        FROM lines l
        JOIN silver.companies co ON co.company_id = l.company_id
        CROSS JOIN LATERAL (
            SELECT coalesce(co.sic = '5331' AND l.net_sales > 0, false) AS on_net_sales
        ) n
    ),
    computable AS (  -- 043's tests of a quarter's revenue and cost
        SELECT l.*, (l.revenue - l.cost) / l.revenue AS margin
        FROM based l  -- 155
        WHERE l.revenue > 0 AND abs(l.cost_start - l.revenue_start) <= 7
          AND l.period_end >= DATE '2019-01-01'
          AND l.sic IS NOT NULL
          AND l.sic !~ '^(6[0-7]|13|48|58)'
          AND (l.sic !~ '^(4911|493.|2911|5331|5912)$' OR l.on_net_sales)  -- 155
          AND l.cost >= 0.15 * l.revenue
          AND (l.operating_income IS NULL OR l.revenue - l.cost >= l.operating_income)
          AND NOT (l.operating_income IS NOT NULL AND l.sga IS NOT NULL
                   AND l.revenue - l.cost - l.operating_income - l.sga - coalesce(l.rnd, 0)
                       > 0.25 * l.revenue)
    ),
    -- 085: no gross profit line of the series overlapping the quarter by more than 7 days (043's NOT
    -- EXISTS). A series' lines overlap each other by 7 days at most and last 79-120 days, so none
    -- lies inside another: the first one ending on or after the quarter's start + 7 is the only one
    -- to test (it overlaps when it starts by the quarter's end - 7). Found in one pass: the lines'
    -- ends and the quarters' starts + 7 in one order, the first line at or after each quarter.
    overlap AS (
        SELECT x.*,
               min(x.line COLLATE "C") OVER (PARTITION BY x.company_id ORDER BY x.k
                                             RANGE BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING)
                   AS next_line
        FROM (
            SELECT c.company_id, c.revenue_start + 7 AS k, NULL::text AS line, c.period_end,
                   c.revenue, c.cost, c.unit, c.margin, c.revenue_accession, c.revenue_form,
                   c.revenue_filed, c.revenue_accessions, c.revenue_ingested_at, c.cost_accession,
                   c.cost_form, c.cost_filed, c.cost_accessions, c.cost_ingested_at,
                   c.revenue_start AS period_start, c.on_net_sales  -- 155
            FROM computable c
            UNION ALL
            SELECT s.company_id, s.period_end,
                   to_char(s.period_end, 'YYYYMMDD') || to_char(s.period_start, 'YYYYMMDD'), NULL,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL
            FROM series s
            WHERE s.metric = 'gross_profit'
        ) x
    ),
    pairs AS (
        SELECT o.company_id, o.period_start, o.period_end, o.revenue, o.cost, o.unit, o.margin,
               CASE WHEN o.cost_filed > o.revenue_filed THEN o.cost_accession
                    ELSE o.revenue_accession END AS accession_no,
               CASE WHEN o.cost_filed > o.revenue_filed THEN o.cost_form
                    ELSE o.revenue_form END AS form,
               greatest(o.cost_filed, o.revenue_filed) AS filed,
               ARRAY(SELECT DISTINCT a FROM unnest(o.revenue_accessions || o.cost_accessions) a
                     ORDER BY 1) AS source_accessions,
               greatest(o.cost_ingested_at, o.revenue_ingested_at) AS ingested_at,
               o.on_net_sales  -- 155
        FROM overlap o
        WHERE o.line IS NULL
          AND NOT (o.next_line IS NOT NULL
                   AND to_date(substr(o.next_line, 9, 8), 'YYYYMMDD') <= o.period_end - 7)
    ),
    usual AS (
        SELECT company_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY margin)::numeric AS margin
        FROM pairs GROUP BY company_id
    )
    SELECT s.company_id, s.metric, s.period_start, s.period_end, s.value, s.unit, s.value_source,
           s.source_tag, s.accession_no, s.form, s.filed, s.source_accessions, s.ingested_at
    FROM series s
    UNION ALL
    SELECT p.company_id, 'gross_profit', p.period_start, p.period_end, p.revenue - p.cost, p.unit,
           'derived',
           CASE WHEN p.on_net_sales THEN 'derived:net_sales-cost_of_revenue'  -- 155
                ELSE 'derived:revenue-cost_of_revenue' END,
           p.accession_no, p.form, p.filed, p.source_accessions, p.ingested_at
    FROM pairs p
    JOIN usual u USING (company_id)
    WHERE abs(p.margin - u.margin) <= 0.08
$$;
-- 4. gold.derived_rows: 085's body, the edits marked 172 (header, 1) ------------------------------
CREATE OR REPLACE FUNCTION gold.derived_rows(p_company_ids text[], p_as_of date DEFAULT NULL,
                                  p_quarters gold.quarter_row[] DEFAULT NULL)
RETURNS SETOF gold.derived_row
LANGUAGE sql STABLE AS $$
    -- 085: the quarters these rows are computed from: gold's (the build just wrote them), the
    -- rows given, or the quarters as of p_as_of
    WITH stored AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, g.unit,
               g.value_source, g.source_tag, g.accession_no, g.form, g.filed,
               g.source_accessions, g.ingested_at
        FROM gold.quarterly_financials g
        WHERE p_quarters IS NULL AND p_as_of IS NULL AND g.company_id = ANY(p_company_ids)
        UNION ALL
        SELECT u.* FROM unnest(p_quarters) u
        WHERE p_quarters IS NOT NULL AND u.company_id = ANY(p_company_ids)
        UNION ALL
        SELECT r.* FROM gold.quarterly_rows(p_company_ids, p_as_of) r
        WHERE p_quarters IS NULL AND p_as_of IS NOT NULL
    ),
    quarters AS (
        SELECT g.*,
               coalesce(g.period_start - lag(g.period_end) OVER w BETWEEN 0 AND 7, false)
                   AS follows
        FROM stored g
        JOIN silver.metrics m ON m.metric = g.metric
        WHERE m.kind = 'duration' AND m.additive
        WINDOW w AS (PARTITION BY g.company_id, g.metric ORDER BY g.period_end)
    ),
    windows AS (
        SELECT q.*,
               count(*) OVER w4 AS n_quarters,
               bool_and(follows) OVER w3 AS contiguous,
               first_value(period_start) OVER w4 AS ttm_start,
               sum(value) OVER w4 AS ttm_value,
               max(ingested_at) OVER w4 AS ttm_ingested_at,
               max(filed) OVER w4 AS ttm_last_filed,  -- 172
               jsonb_agg(jsonb_build_object('period_start', period_start,
                                            'period_end', period_end, 'value', value,
                                            'accession_no', accession_no)) OVER w4 AS parts,
               source_accessions || lag(source_accessions, 1) OVER w
                   || lag(source_accessions, 2) OVER w || lag(source_accessions, 3) OVER w
                   AS accessions
        FROM quarters q
        WINDOW w AS (PARTITION BY company_id, metric ORDER BY period_end),
               w4 AS (w ROWS 3 PRECEDING),
               w3 AS (w ROWS 2 PRECEDING)
    ),
    -- 014's TTM sums (the first INSERT); 172: with their latest quarter's filing day
    all_sums AS MATERIALIZED (
        SELECT company_id, 'ttm'::text AS span, metric, ttm_start AS period_start, period_end,
               ttm_value AS value, unit, 'ttm'::text AS value_source, source_tag,
               jsonb_build_object('quarters', parts) AS inputs, accession_no, form, filed,
               ARRAY(SELECT DISTINCT a FROM unnest(accessions) a ORDER BY 1) AS source_accessions,
               ttm_ingested_at AS ingested_at, ttm_last_filed AS last_filed
        FROM windows
        WHERE n_quarters = 4 AND contiguous AND period_end - ttm_start + 1 BETWEEN 350 AND 380
    ),
    -- a year the 10-K states, where four quarters don't exist to sum (header). Not the quarters'
    -- gross_profit: a filing that printed one has it here, and revenue less cost is a quarter's rule.
    -- Ends within 7 days are one period (031's rule): ATI's FY2021 is tagged ending 2021-12-31 in one
    -- 10-K and 2022-01-02 in a later one, and was in gold twice. One per period end: two annual
    -- facts can end on one day (a re-labelled start).
    stated_years AS MATERIALIZED (
        SELECT DISTINCT ON (f.company_id, f.metric, f.period_end) f.*
        FROM gold.best_facts(p_company_ids, p_as_of) f  -- 085
        JOIN silver.metrics m ON m.metric = f.metric AND m.kind = 'duration'
        WHERE f.period_type = 'annual' AND f.additive
        ORDER BY f.company_id, f.metric, f.period_end, f.priority, f.filed DESC,
                 f.accession_no DESC, f.period_start DESC
    ),
    -- 085: 040's two reads of the quarters for each year (one ending on the year's end; the sum of
    -- those inside it, from 7 days before its start to 7 days after its end) in one pass over the
    -- quarters and the years. The quarters inside = those ending by its end + 7, less those starting
    -- before its start - 7: a quarter lasts 120 days at most, so one starting that early ends long
    -- before the year does.
    year_marks AS (
        SELECT x.*,
               sum(x.quarter_value) OVER (PARTITION BY x.company_id, x.metric ORDER BY x.k_end
                                          RANGE UNBOUNDED PRECEDING) AS ending_by,
               sum(x.quarter_value) OVER (PARTITION BY x.company_id, x.metric ORDER BY x.k_start
                                          RANGE BETWEEN UNBOUNDED PRECEDING AND '1 day' PRECEDING)
                   AS starting_before,
               bool_or(x.quarter_value IS NOT NULL)
                   OVER (PARTITION BY x.company_id, x.metric, x.own_end) AS in_series
        FROM (
            SELECT y.company_id, y.metric, y.period_end + 7 AS k_end, y.period_start - 7 AS k_start,
                   y.period_end AS own_end, NULL::numeric AS quarter_value, true AS is_year,
                   y.tag, y.taxonomy, y.unit, y.period_start, y.period_end, y.value, y.accession_no,
                   y.form, y.filed, y.ingested_at
            FROM stated_years y
            UNION ALL
            SELECT q.company_id, q.metric, q.period_end, q.period_start, q.period_end, q.value, false,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL
            FROM stored q
            WHERE q.metric IN (SELECT m.metric FROM silver.metrics m
                               WHERE m.kind = 'duration' AND m.additive)
        ) x
    ),
    years AS (
        SELECT y.company_id, y.metric, y.tag, y.taxonomy, y.unit, y.period_start, y.period_end,
               y.value, y.accession_no, y.form, y.filed, y.ingested_at, y.in_series
        FROM year_marks y
        WHERE y.is_year
          -- a year that can't hold the quarters gold has for it is another tag's part, not the year
          -- (Clover Health's 2022 revenue at 1,097 beside quarters of about 800 each; Peoples
          -- Bancorp's 2018 at -127): only for the metrics that can't be negative (029's list)
          AND NOT (y.metric IN ('revenue', 'cost_of_revenue', 'research_and_development', 'sga',
                                'capex', 'depreciation_amortization', 'stock_based_compensation',
                                'share_buybacks', 'dividends_paid')
                   AND (y.value < 0 OR y.value < 0.99 * (coalesce(y.ending_by, 0)
                                                         - coalesce(y.starting_before, 0))))
    ),
    -- 172: the TTM sums, less those at a fiscal year end that its quarters, one restated after the
    -- year (filed later), no longer make: more than 1% off the year the annual report states
    -- (ops.check_financials' annual_sum). The stated year below is that year's figure: IFF's
    -- FY2025 revenue is its 10-K's 10,890M, not 11,683M of two quarters recast for a divestiture.
    -- Without a join (the planner's estimates here are a few rows; a join runs as a nested loop):
    -- the sums and the years in one order by end, each sum with the years ending within 7 days.
    sum_years AS (
        SELECT x.*,
               array_agg(x.year_value) FILTER (WHERE NOT x.is_sum) OVER w AS year_values,
               array_agg(x.year_filed) FILTER (WHERE NOT x.is_sum) OVER w AS years_filed
        FROM (
            SELECT s.company_id, s.span, s.metric, s.period_start, s.period_end, s.value, s.unit,
                   s.value_source, s.source_tag, s.inputs, s.accession_no, s.form, s.filed,
                   s.source_accessions, s.ingested_at, s.last_filed, true AS is_sum,
                   NULL::numeric AS year_value, NULL::date AS year_filed
            FROM all_sums s
            UNION ALL
            SELECT y.company_id, NULL, y.metric, NULL, y.period_end, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL, NULL, NULL, NULL, false, y.value, y.filed
            FROM years y
            WHERE y.value <> 0
        ) x
        WINDOW w AS (PARTITION BY x.company_id, x.metric ORDER BY x.period_end
                     RANGE BETWEEN '7 days' PRECEDING AND '7 days' FOLLOWING)
    ),
    sums AS MATERIALIZED (
        SELECT s.company_id, s.span, s.metric, s.period_start, s.period_end, s.value, s.unit,
               s.value_source, s.source_tag, s.inputs, s.accession_no, s.form, s.filed,
               s.source_accessions, s.ingested_at
        FROM sum_years s
        WHERE s.is_sum
          AND NOT EXISTS (SELECT 1 FROM unnest(s.year_values, s.years_filed) AS y(value, filed)
                          WHERE s.last_filed > y.filed
                            AND abs(s.value - y.value) > 0.01 * abs(y.value))
    ),
    -- 040's stated years (the second INSERT): none where a TTM sum ends within 7 days (085: in the
    -- same pass as 063's window, the sums in the years' order); of two stated years ending within 7
    -- days, one: the end gold's quarters use, then the later filing, then the later end (063: the
    -- greatest (in_series, filed, period_end) among the years ending within 7 days of this one, as
    -- text that sorts like the row)
    year_choice AS (
        SELECT x.*,
               max(x.rank_key) OVER w AS best_key,
               bool_or(x.is_sum) OVER w AS near_sum
        FROM (
            SELECT y.company_id, y.metric, y.period_end, false AS is_sum,
                   y.in_series::int::text || to_char(y.filed, 'YYYYMMDD')
                       || to_char(y.period_end, 'YYYYMMDD') AS rank_key,
                   y.tag, y.taxonomy, y.unit, y.period_start, y.value, y.accession_no, y.form,
                   y.filed, y.ingested_at
            FROM years y
            UNION ALL
            SELECT s.company_id, s.metric, s.period_end, true, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL, NULL
            FROM sums s
        ) x
        WINDOW w AS (PARTITION BY x.company_id, x.metric ORDER BY x.period_end
                     RANGE BETWEEN '7 days' PRECEDING AND '7 days' FOLLOWING)
    ),
    stated AS (
        SELECT b.company_id, 'ttm'::text AS span, b.metric, b.period_start, b.period_end, b.value,
               b.unit, 'ttm'::text AS value_source, b.taxonomy || ':' || b.tag AS source_tag,
               jsonb_build_object('quarters', jsonb_build_array(jsonb_build_object(
                   'period_start', b.period_start, 'period_end', b.period_end, 'value', b.value,
                   'accession_no', b.accession_no))) AS inputs,
               b.accession_no, b.form, b.filed, ARRAY[b.accession_no] AS source_accessions,
               b.ingested_at
        FROM year_choice b
        WHERE NOT b.is_sum AND NOT b.near_sum AND b.rank_key = b.best_key
    ),
    ttm AS MATERIALIZED (
        SELECT * FROM sums
        UNION ALL
        SELECT * FROM stated
    ),

    -- 056: a computed amount (free cash flow, net debt, cash and investments) is in the currency of
    -- its inputs: the company's, which every monetary row of its gold shares (gold.usable_facts)
    currency AS (
        SELECT DISTINCT ON (q.company_id) q.company_id, q.unit
        FROM stored q
        WHERE q.unit ~ '^[A-Z]{3}$'
        ORDER BY q.company_id, q.period_end DESC
    ),
    facts AS (
        SELECT 'quarter' AS span, company_id, metric, period_start, period_end, value,
               accession_no, form, filed, source_accessions, ingested_at
        FROM stored
        UNION ALL
        SELECT 'ttm', company_id, metric, period_start, period_end, value,
               accession_no, form, filed, source_accessions, ingested_at
        FROM ttm  -- the TTM sums and stated years above
        UNION ALL
        SELECT 'ttm', g.company_id, g.metric, g.period_start, g.period_end, g.value,
               g.accession_no, g.form, g.filed, g.source_accessions, g.ingested_at
        FROM stored g
        JOIN silver.metrics m ON m.metric = g.metric
        WHERE m.kind = 'instant'
    ),
    base AS (  -- the inputs of derived metrics
        SELECT * FROM facts
        WHERE metric IN ('revenue', 'gross_profit', 'operating_income', 'net_income',
                         'eps_diluted', 'operating_cash_flow', 'capex', 'dividends_paid',
                         'long_term_debt', 'long_term_debt_current', 'cash',
                         'short_term_investments', 'current_assets', 'current_liabilities',
                         'stockholders_equity', 'total_assets', 'receivables', 'inventory',
                         -- 048: the efficiency ratio's inputs
                         'net_interest_income', 'noninterest_income', 'noninterest_expense',
                         -- 084: gross margin on net sales
                         'net_sales', 'cost_of_revenue')
    ),
    year_ago AS (
        SELECT b.*,
               last_value(value) OVER ya AS ya_value,
               last_value(source_accessions) OVER ya AS ya_accessions,
               -- 085: 040's two reads by key of each period (debt, below) in this pass: the latest
               -- positive short-term investments of gold's quarters in the two years before the
               -- period (its end and value as text: the latest sorts last), and the TTM interest
               -- expense ending there (any span's period reads the TTM one)
               max((to_char(b.period_end, 'YYYYMMDD') || b.value::text) COLLATE "C") FILTER (
                   WHERE b.span = 'quarter' AND b.metric = 'short_term_investments'
                     AND b.value > 0)
                   OVER (PARTITION BY b.company_id ORDER BY b.period_end
                         RANGE BETWEEN '730 days' PRECEDING AND '1 day' PRECEDING)
                   AS investments_mark,
               max(b.value) FILTER (WHERE b.span = 'ttm' AND b.metric = 'interest_expense')
                   OVER (PARTITION BY b.company_id, b.period_end) AS interest_mark
        FROM (
            SELECT f.*, false AS mark_only FROM base f
            UNION ALL
            SELECT f.*, true FROM facts f WHERE f.span = 'ttm' AND f.metric = 'interest_expense'
        ) b
        WINDOW ya AS (PARTITION BY span, company_id, metric ORDER BY period_end
                      RANGE BETWEEN '380 days' PRECEDING AND '350 days' PRECEDING)
    ),
    periods AS (  -- one row per (span, company, period end), with each input metric's value
        SELECT span, company_id, period_end,
               max(value) FILTER (WHERE metric = 'revenue') AS revenue,
               max(value) FILTER (WHERE metric = 'gross_profit') AS gross_profit,
               max(value) FILTER (WHERE metric = 'operating_income') AS operating_income,
               max(value) FILTER (WHERE metric = 'net_income') AS net_income,
               max(value) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted,
               max(value) FILTER (WHERE metric = 'operating_cash_flow') AS operating_cash_flow,
               max(value) FILTER (WHERE metric = 'capex') AS capex,
               max(value) FILTER (WHERE metric = 'dividends_paid') AS dividends_paid,
               max(value) FILTER (WHERE metric = 'long_term_debt') AS long_term_debt,
               max(value) FILTER (WHERE metric = 'long_term_debt_current')
                   AS long_term_debt_current,
               max(value) FILTER (WHERE metric = 'cash') AS cash,
               max(value) FILTER (WHERE metric = 'short_term_investments')
                   AS short_term_investments,
               max(value) FILTER (WHERE metric = 'current_assets') AS current_assets,
               max(value) FILTER (WHERE metric = 'current_liabilities') AS current_liabilities,
               max(value) FILTER (WHERE metric = 'stockholders_equity') AS stockholders_equity,
               max(value) FILTER (WHERE metric = 'total_assets') AS total_assets,
               max(value) FILTER (WHERE metric = 'receivables') AS receivables,
               max(value) FILTER (WHERE metric = 'inventory') AS inventory,
               -- 048
               max(value) FILTER (WHERE metric = 'net_interest_income') AS net_interest_income,
               max(value) FILTER (WHERE metric = 'noninterest_income') AS noninterest_income,
               max(value) FILTER (WHERE metric = 'noninterest_expense') AS noninterest_expense,
               -- 084
               max(value) FILTER (WHERE metric = 'net_sales') AS net_sales,
               max(value) FILTER (WHERE metric = 'cost_of_revenue') AS cost_of_revenue,
               max(ya_value) FILTER (WHERE metric = 'revenue') AS revenue_year_ago,
               max(ya_value) FILTER (WHERE metric = 'net_income') AS net_income_year_ago,
               max(ya_value) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted_year_ago,
               max(ya_value) FILTER (WHERE metric = 'stockholders_equity')
                   AS stockholders_equity_year_ago,
               max(ya_value) FILTER (WHERE metric = 'long_term_debt') AS long_term_debt_year_ago,
               jsonb_object_agg(metric, jsonb_build_object(
                   'period_start', period_start, 'accession_no', accession_no, 'form', form,
                   'filed', filed, 'accessions', source_accessions,
                   'ingested_at', ingested_at, 'year_ago_accessions', ya_accessions)) AS prov,
               max(investments_mark) AS investments_mark,  -- 085: one value per period
               max(interest_mark) AS interest_mark
        FROM year_ago
        WHERE NOT mark_only  -- 085
        GROUP BY span, company_id, period_end
    ),
    debt AS (  -- the net debt rule's reading of each balance sheet (header)
        SELECT p.*,
               coalesce(p.short_term_investments, 0) AS investments_now,
               p.current_assets - p.cash - coalesce(p.receivables, 0) - coalesce(p.inventory, 0)
                   AS room,
               -- 049: also where there is cash and no debt, for cash_and_investments (header);
               -- net_debt reads it only with debt, so it doesn't change (085: year_ago's marks)
               CASE WHEN p.short_term_investments IS NULL
                         AND (p.long_term_debt IS NOT NULL OR p.cash IS NOT NULL)
                    THEN substr(p.investments_mark, 9)::numeric END AS last_investments,
               CASE WHEN p.short_term_investments IS NULL
                         AND (p.long_term_debt IS NOT NULL OR p.cash IS NOT NULL)
                    THEN to_date(left(p.investments_mark, 8), 'YYYYMMDD') END
                   AS last_investments_end,
               CASE WHEN p.long_term_debt IS NOT NULL THEN p.interest_mark END AS interest
        FROM periods p
    ),
    derived AS (
        SELECT p.span, p.company_id, p.period_end, p.prov, d.metric,
               CASE WHEN dm.unit = 'ratio' THEN round(d.value, 6) ELSE d.value END AS value,
               dm.unit, jsonb_strip_nulls(d.inputs) AS inputs
        FROM debt p
        CROSS JOIN LATERAL (
            SELECT p.long_term_debt + coalesce(p.long_term_debt_current, 0) AS total,
                   p.long_term_debt + coalesce(p.long_term_debt_current, 0) > 0
                   AND p.interest > 2 * (p.long_term_debt + coalesce(p.long_term_debt_current, 0))
                   AND coalesce(p.long_term_debt_year_ago <= 2 * (p.long_term_debt
                                + coalesce(p.long_term_debt_current, 0)), true) AS sliver,
                   p.short_term_investments > p.room * 1.01 AS in_cash,
                   p.last_investments >= 0.01 * p.total_assets
                   AND p.last_investments >= 0.10 * abs(p.long_term_debt
                                                        + coalesce(p.long_term_debt_current, 0) - p.cash)
                   AND (p.room IS NULL OR p.last_investments <= p.room) AS unknown,
                   -- 049: investments missing here but reported lately: unknown, not zero
                   -- (unknown's test without the part about net debt's size)
                   p.last_investments >= 0.01 * p.total_assets
                   AND (p.room IS NULL OR p.last_investments <= p.room) AS investments_unknown
        ) r
        CROSS JOIN LATERAL (VALUES
            -- 084: on net sales where gold reads a company's net sales apart from its revenue
            -- (membership and other income: Walmart, Costco), for every period that has both
            ('gross_margin',
             CASE WHEN p.net_sales > 0 AND p.cost_of_revenue IS NOT NULL
                  THEN (p.net_sales - p.cost_of_revenue) / p.net_sales
                  WHEN p.revenue > 0 THEN p.gross_profit / p.revenue END,
             CASE WHEN p.net_sales > 0 AND p.cost_of_revenue IS NOT NULL
                  THEN jsonb_build_object('net_sales', p.net_sales,
                                          'cost_of_revenue', p.cost_of_revenue)
                  ELSE jsonb_build_object('gross_profit', p.gross_profit, 'revenue', p.revenue)
             END),
            ('operating_margin',
             CASE WHEN p.revenue > 0 THEN p.operating_income / p.revenue END,
             jsonb_build_object('operating_income', p.operating_income, 'revenue', p.revenue)),
            ('net_margin',
             CASE WHEN p.revenue > 0 THEN p.net_income / p.revenue END,
             jsonb_build_object('net_income', p.net_income, 'revenue', p.revenue)),
            ('free_cash_flow',
             p.operating_cash_flow - p.capex,
             jsonb_build_object('operating_cash_flow', p.operating_cash_flow,
                                'capex', p.capex)),
            ('fcf_margin',
             CASE WHEN p.revenue > 0 THEN (p.operating_cash_flow - p.capex) / p.revenue END,
             jsonb_build_object('operating_cash_flow', p.operating_cash_flow,
                                'capex', p.capex, 'revenue', p.revenue)),
            ('revenue_growth',
             CASE WHEN p.revenue_year_ago > 0 THEN p.revenue / p.revenue_year_ago - 1 END,
             jsonb_build_object('revenue', p.revenue,
                                'revenue_year_ago', p.revenue_year_ago)),
            ('net_income_growth',
             CASE WHEN p.net_income_year_ago > 0
                  THEN p.net_income / p.net_income_year_ago - 1 END,
             jsonb_build_object('net_income', p.net_income,
                                'net_income_year_ago', p.net_income_year_ago)),
            ('eps_growth',
             CASE WHEN p.eps_diluted_year_ago > 0
                  THEN p.eps_diluted / p.eps_diluted_year_ago - 1 END,
             jsonb_build_object('eps_diluted', p.eps_diluted,
                                'eps_diluted_year_ago', p.eps_diluted_year_ago)),
            ('payout_ratio',
             CASE WHEN p.net_income > 0 THEN p.dividends_paid / p.net_income END,
             jsonb_build_object('dividends_paid', p.dividends_paid,
                                'net_income', p.net_income)),
            ('debt_to_equity',
             CASE WHEN p.stockholders_equity > 0 AND r.sliver IS NOT TRUE
                  THEN r.total / p.stockholders_equity END,
             jsonb_build_object('long_term_debt', p.long_term_debt,
                                'long_term_debt_current', p.long_term_debt_current,
                                'stockholders_equity', p.stockholders_equity)),
            ('net_debt',
             CASE WHEN r.sliver IS NOT TRUE AND r.unknown IS NOT TRUE
                  THEN r.total - p.cash
                       - CASE WHEN r.in_cash THEN 0 ELSE p.investments_now END END,
             jsonb_build_object('long_term_debt', p.long_term_debt,
                                'long_term_debt_current', p.long_term_debt_current,
                                'cash', p.cash,
                                'short_term_investments',
                                CASE WHEN r.in_cash IS NOT TRUE THEN p.short_term_investments END)),
            ('current_ratio',
             CASE WHEN p.current_liabilities > 0
                  THEN p.current_assets / p.current_liabilities END,
             jsonb_build_object('current_assets', p.current_assets,
                                'current_liabilities', p.current_liabilities)),
            ('roe',
             CASE WHEN p.span = 'ttm'
                       AND p.stockholders_equity + p.stockholders_equity_year_ago > 0
                  THEN p.net_income
                       / ((p.stockholders_equity + p.stockholders_equity_year_ago) / 2) END,
             jsonb_build_object('net_income', p.net_income,
                                'stockholders_equity', p.stockholders_equity,
                                'stockholders_equity_year_ago',
                                p.stockholders_equity_year_ago)),
            -- 048: a bank's cost per dollar of revenue (header)
            ('efficiency_ratio',
             CASE WHEN p.net_interest_income + p.noninterest_income > 0
                  THEN p.noninterest_expense / (p.net_interest_income + p.noninterest_income) END,
             jsonb_build_object('noninterest_expense', p.noninterest_expense,
                                'net_interest_income', p.net_interest_income,
                                'noninterest_income', p.noninterest_income)),
            -- 049: cash and short-term investments, by net debt's reading of them (header)
            ('cash_and_investments',
             CASE WHEN r.investments_unknown IS NOT TRUE
                  THEN p.cash + CASE WHEN r.in_cash THEN 0 ELSE p.investments_now END END,
             jsonb_build_object('cash', p.cash,
                                'short_term_investments',
                                CASE WHEN r.in_cash IS NOT TRUE THEN p.short_term_investments END))
        ) d(metric, value, inputs)
        JOIN gold.derived_metrics dm ON dm.metric = d.metric
        WHERE d.value IS NOT NULL
    )
    SELECT t.company_id, t.span, t.metric, t.period_start, t.period_end, t.value, t.unit,
           t.value_source, t.source_tag, t.inputs, t.accession_no, t.form, t.filed,
           t.source_accessions, t.ingested_at
    FROM ttm t
    UNION ALL
    -- the computed metrics (the third INSERT)
    SELECT d.company_id, d.span, d.metric, c.period_start, d.period_end, d.value,
           CASE WHEN d.unit = 'USD' THEN coalesce(cu.unit, 'USD') ELSE d.unit END,  -- 056
           'computed', NULL, d.inputs, c.accession_no, c.form, c.filed, s.accessions, c.ingested_at
    FROM derived d
    LEFT JOIN currency cu ON cu.company_id = d.company_id  -- 056
    -- provenance of the inputs at this period end: latest filing, and the earliest start
    -- (NULL when all are instants)
    CROSS JOIN LATERAL (
        SELECT (array_agg(j->>'accession_no' ORDER BY j->>'filed' DESC,
                          j->>'accession_no' DESC))[1] AS accession_no,
               (array_agg(j->>'form' ORDER BY j->>'filed' DESC,
                          j->>'accession_no' DESC))[1] AS form,
               max((j->>'filed')::date) AS filed,
               min((j->>'period_start')::date) AS period_start,
               max((j->>'ingested_at')::timestamptz) AS ingested_at
        FROM jsonb_object_keys(d.inputs) k
        CROSS JOIN LATERAL (SELECT d.prov->k) x(j)
        WHERE k NOT LIKE '%\_year\_ago'
    ) c
    -- every filing behind the inputs, year-ago ones included
    CROSS JOIN LATERAL (
        SELECT array_agg(DISTINCT a ORDER BY a) AS accessions
        FROM jsonb_object_keys(d.inputs) k
        CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE WHEN k LIKE '%\_year\_ago' THEN d.prov->left(k, -9)->'year_ago_accessions'
                 ELSE d.prov->k->'accessions' END) a
    ) s
$$;
-- 5. The rules' version; the catch-ups that rebuild every company wait for the owner (header, 6) --
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 172';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
