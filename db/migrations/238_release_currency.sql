-- Results releases' figures read in a currency the company had left (finding 152, the final
-- re-survey, 2026-12-04; db/DESIGN.md "238"). Measured on hermes 2026-12-04, read-only: the body
-- run inline beside 194's usable_facts and 225's best_facts and quarterly_rows over every company
-- with a release figure (836), on the figures releases-2 read (header, 4).
--
-- 1. gold.usable_facts (194's body, the edits marked 238): a release figure naming no currency
--    was read in the company's reporting currency, which 056 takes from its latest report, so a
--    company that changed presentation currency had its earlier releases read in the new one:
--    Standard Lithium's total assets of 2022-23, printed in Canadian dollars, as USD; Fresenius
--    Medical Care's first half of 2016, in dollars, as EUR. Now read only where the company's
--    XBRL report filed nearest before the release's day (none before: the first on or after it;
--    none at all: the company's currency) is in the company's currency, a report's currency being
--    the most of its money facts (056's tie-breaks). A bare '$' at a company reporting in a dollar
--    currency was read as that currency (OR Royalties' 2022-24 releases, Canadian dollars, as
--    USD); now only where that nearest report isn't in another dollar. Nothing is converted.
--    Measured: 55 quarters at 14 companies leave gold, none is added or changed; by each
--    release's own words ("expressed in ..."), 40 were wrong and 15 right. No currency named, 38
--    at 13: 26 wrong (Vizsla Silver 8, Integra 5, TRX Gold 3, Standard Lithium 3, Profound
--    Medical 2, Sigma Lithium's total assets of 2024 2, Altamira 1 (francs), Fresenius 1, Vision
--    Marine 1: the survey's 25 on served gold, Fresenius among them, and Vision Marine's total
--    assets of 2024-11-30, CAD as its 6-K reports were until July 2025) and 12 right (XORTX 7,
--    Silver North 2, Canagold 1, NovaBridge 1, Sigma's total assets at 2025-09-30: the company
--    changed currency before a report said so, or its reports' tags give another); '$', 17 at 2:
--    OR Royalties' 14 wrong, Sigma's Q1 2025 3 right. 58 release rows of usable_facts go: those
--    55 quarters and 3 half-years no quarter reads.
-- 2. gold.rules_version() 238. The gold and known catch-ups stay paused (the owner's one rebuild
--    takes this too).
-- 3. Scoped like 165's item 4: a company built at 225 (gold, known) is stamped 238 unless it has a
--    release figure naming no currency or a bare '$' and XBRL reports in more than one currency:
--    53 of 8,142 (551 have such a figure; every changed company is among the 53). On hermes today
--    none is built at 225 (gold and known at 165): the stamp moves nothing until the owner's
--    rebuild has run. Budget: the set alone, gold ~3 min, known ~25-30 min (1,210 replay dates at
--    ~1.25-1.5 s); hermes owes the full rebuild anyway (gold ~8.1 h, known ~82-101 h).
--    Timed inline on hermes, twice each: usable_facts over 8 large US filers 3.2-3.4 s (194's
--    3.3-3.5 s), over 8 release filers 0.46-0.47 s (194's 0.41-0.42 s).
-- 4. The counts are on the figures releases-2 read. 237's paused re-read (releases-3, 1,761 6-Ks:
--    a figure naming no currency or a bare '$' beside one currency read as that currency) shifts
--    them: re-measure after its catch-up ('releases') has run.
--
-- Locks on hermes: one function replaced (same signature: CREATE OR REPLACE), two ops.catchup
-- rows, the ops.company_builds rows stamped (none today). No SEC request. Backout:
-- db/backout/release_currency_238.sql (194's usable_facts); the guards are regenerated.

SET LOCAL lock_timeout = '3s';

-- 1. gold.usable_facts: 194's body, the edits marked 238 (header, 1) ------------------------------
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
    -- 176: the scale each filing's weighted share counts are short by (gold.share_scales)
    share_scales AS MATERIALIZED (
        SELECT s.accession_no, s.cik, s.tag, s.scale FROM gold.share_scales(p_company_ids) s
    ),
    tagged AS (
        -- by tag, not by silver's metric column: its identity index has no metric, so a tag two metrics
        -- map (EarningsPerShareBasicAndDiluted) is stored once, under one of them
        SELECT f.company_id, t.metric, f.tag, t.taxonomy, f.unit, f.period_start, f.period_end,
               f.period_type,
               -- 043: interest expense is a cost, its sign in a filing is presentation (header);
               -- 050: so is a debt balance's, which can't be below zero
               CASE WHEN t.metric IN ('interest_expense', 'long_term_debt', 'long_term_debt_current')
                    THEN abs(f.value)
                    -- 193: a CET1 ratio written as a percent, read as its fraction (gold.cet1_ratio)
                    WHEN t.metric = 'cet1_ratio' THEN gold.cet1_ratio(f.value)
                    ELSE f.value END
                   -- 176: a share count the filing tagged 1,000 or 1,000,000 times too small
                   -- (or too large)
                   * coalesce(sc.scale, 1) AS value,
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
        LEFT JOIN share_scales sc  -- 176
               ON t.metric IN ('weighted_shares_basic', 'weighted_shares_diluted')
              AND sc.accession_no = f.accession_no AND sc.cik = f.cik AND sc.tag = f.tag
        WHERE (m.unit NOT IN ('USD', 'USD/shares')
               OR f.unit = coalesce(cu.unit, 'USD')
                           || CASE WHEN m.unit = 'USD/shares' THEN '/shares' ELSE '' END)
          -- proxy and information statements (DEF 14A, DEFA14A, DEFR14A, DEFM14A,
          -- DEF 14C, PRE 14A, ...): pay-versus-performance net income, rounded
          AND coalesce(f.form, '') !~ '^(DEF|PRE)'
          AND f.period_end <= f.filed + 7
          -- 193: a CET1 ratio at a regulatory threshold is the requirement, not the bank's ratio
          AND (t.metric <> 'cet1_ratio' OR gold.cet1_ratio(f.value) IS NOT NULL)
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
    -- 238 (1): each report's currency (056's rule for one report: most of its money facts, then
    -- USD, then by name), at the companies with a release figure naming no currency or a bare
    -- dollar
    report_units AS MATERIALIZED (
        SELECT DISTINCT ON (x.company_id, x.accession_no) x.company_id, x.accession_no, x.filed,
               x.unit
        FROM (
            SELECT f.company_id, f.accession_no, f.filed, f.unit, count(*) AS n
            FROM facts f
            WHERE f.unit ~ '^[A-Z]{3}$' AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F|6-K)'
              AND f.company_id IN (
                  SELECT o.company_id
                  FROM own o
                  JOIN silver.release_reads r ON r.cik = o.cik
                  JOIN silver.release_figures g ON g.accession_no = r.accession_no
                  WHERE g.currency IS NULL OR g.currency = '$')
            GROUP BY f.company_id, f.accession_no, f.filed, f.unit
        ) x
        ORDER BY x.company_id, x.accession_no, x.n DESC, x.unit = 'USD' DESC, x.unit
    ),
    release_read AS MATERIALIZED (
        SELECT x.company_id, x.figure_id, x.metric, x.period_start, x.period_end, x.months,
               x.value, x.section_key, x.table_no, x.row_no, x.col_no, x.accession_no, x.form,
               x.filed, x.read_at, x.cik, cu.unit
        FROM (
            -- 238 (1): each figure with the currency of the company's report filed nearest
            -- before its release, else of the first filed on or after it: the figures and the
            -- reports in one order by day (a release before its own day's reports), the latest
            -- report up to each figure and the first from it (keys: day, accession, currency)
            SELECT y.*,
                   coalesce(
                       right(max(y.report_key) OVER (
                                 PARTITION BY y.company_id
                                 ORDER BY y.filed, y.report_key IS NOT NULL, y.accession_no
                                 ROWS UNBOUNDED PRECEDING), 3),
                       right(min(y.report_key) OVER (
                                 PARTITION BY y.company_id
                                 ORDER BY y.filed, y.report_key IS NOT NULL, y.accession_no
                                 ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING), 3))
                       AS near_unit
            FROM (
                SELECT o.company_id, f.figure_id, f.metric, f.period_start, f.period_end,
                       f.months, f.value, f.currency, f.section_key, f.table_no, f.row_no,
                       f.col_no, r.accession_no, r.form, r.filed, r.read_at, r.cik,
                       NULL::text AS report_key
                FROM own o
                JOIN silver.release_reads r ON r.cik = o.cik
                JOIN silver.release_figures f ON f.accession_no = r.accession_no
                WHERE p_as_of IS NULL OR r.filed <= p_as_of
                UNION ALL
                SELECT p.company_id, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                       NULL, p.accession_no, NULL, p.filed, NULL, NULL,
                       to_char(p.filed, 'YYYYMMDD') || p.accession_no || p.unit
                FROM report_units p
            ) y
        ) x
        JOIN currency cu ON cu.company_id = x.company_id
        WHERE x.report_key IS NULL
          -- named the company's currency, a bare dollar at a dollar company, or none named
          -- 238 (1): none named only where the report nearest before the release is in the
          -- company's currency (none before it: the first after; none at all: the company's), a
          -- bare dollar only where that report isn't in another dollar
          AND (x.currency = cu.unit
               OR (x.currency IS NULL AND coalesce(x.near_unit, cu.unit) = cu.unit)
               OR (x.currency = '$' AND cu.unit IN ('USD', 'CAD', 'AUD', 'NZD', 'HKD', 'SGD', 'TWD')
                   AND (coalesce(x.near_unit, cu.unit) = cu.unit
                        OR coalesce(x.near_unit, cu.unit)
                           NOT IN ('USD', 'CAD', 'AUD', 'NZD', 'HKD', 'SGD', 'TWD'))))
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
                        AND (l.value > (b.liabilities - b.liabilities_current) * 1.01
                             -- 176 (header, 4): or it and the portion would be more than every
                             -- liability of the date, as on a balance sheet with no current
                             -- liabilities (Alpine Income's 377,739 beside 100,000 due within a
                             -- year; liabilities 414,618)
                             OR (l.value <= b.liabilities * 1.01
                                 AND l.value + b.current_debt > b.liabilities * 1.01)))) AS total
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
      -- 194: a total with disposal groups' cash below the same filing's total without it is another
      -- line under its tag (Consolidated Water's 10-Qs: their discontinued operations' 45,947
      -- beside 132,629,006): the plain total is read
      AND NOT (l.tag = 'CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'
                       || 'IncludingDisposalGroupAndDiscontinuedOperations'
               AND EXISTS (
                   SELECT 1 FROM tagged t
                   WHERE t.company_id = l.company_id AND t.accession_no = l.accession_no
                     AND t.period_end = l.period_end AND t.period_start IS NULL AND t.unit = l.unit
                     AND t.tag = 'CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'
                     AND t.value > l.value * 1.01))
$$;

-- 2. The version; the catch-ups that rebuild every company wait for the owner (header, 2) -------
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 238';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');

-- 3. The scope (header, 3): a company built at 225 (gold, known) is built at 238 unless 238 can
-- change one of its rows: it has a release figure naming no currency or a bare dollar and XBRL
-- reports in more than one currency (elsewhere every report is in the company's currency, or
-- there is none, and each such figure reads as before). The reports counted are its own CIKs' and
-- those whose XBRL names one of them (050), a superset of what gold reads. One behind stays
-- behind.
WITH undeclared AS (
    SELECT DISTINCT k.company_id
    FROM silver.company_ciks k
    JOIN silver.release_reads r ON r.cik = k.cik
    JOIN silver.release_figures f ON f.accession_no = r.accession_no
    WHERE f.currency IS NULL OR f.currency = '$'
),
report_facts AS (
    SELECT u.company_id, f.cik, f.accession_no, f.unit
    FROM undeclared u
    JOIN silver.company_ciks k ON k.company_id = u.company_id
    JOIN silver.financial_facts f ON f.cik = k.cik
    WHERE f.unit ~ '^[A-Z]{3}$' AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F|6-K)'
    UNION ALL
    SELECT u.company_id, f.cik, f.accession_no, f.unit
    FROM undeclared u
    JOIN silver.company_ciks k ON k.company_id = u.company_id
    JOIN bronze.filing_xbrl x ON x.entity_cik = k.cik
    JOIN silver.financial_facts f ON f.accession_no = x.accession_no AND f.cik <> x.entity_cik
    WHERE f.unit ~ '^[A-Z]{3}$' AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F|6-K)'
),
report_units AS (
    SELECT DISTINCT ON (x.company_id, x.cik, x.accession_no) x.company_id, x.unit
    FROM (SELECT company_id, cik, accession_no, unit, count(*) AS n
          FROM report_facts GROUP BY 1, 2, 3, 4) x
    ORDER BY x.company_id, x.cik, x.accession_no, x.n DESC, x.unit = 'USD' DESC, x.unit
),
changed AS (
    SELECT company_id FROM report_units GROUP BY company_id HAVING count(DISTINCT unit) > 1
)
UPDATE ops.company_builds b SET version = 238
WHERE b.kind IN ('gold', 'known') AND b.version = 225
  AND NOT EXISTS (SELECT 1 FROM changed s WHERE s.company_id = b.company_id);
