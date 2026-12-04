-- Weighted share counts tagged 1,000 or 1,000,000 times off, EPS growth across a split, and a debt
-- total beside its own current portion (db/DESIGN.md "176"). Found and measured on hermes
-- 2026-12-03, read-only.
--
-- 1. gold.share_scales(companies): the scale each filing's weighted share count (a tag, basic or
--    diluted) is short by. In every period the filing gives net income, EPS (one currency) and the
--    count, net income / EPS is 1,000 (or 1,000,000) times the count, within a factor of 2 (EPS is
--    rounded to the cent), and in none is it the count itself; the count's values in the filing are
--    within 100 times of each other (one scale fits them all); and the filing's own shares
--    outstanding aren't at the count's scale. McDonald's 10-Qs print diluted shares in millions
--    and tag 708.3 with no scale: net income 2,486M / EPS 3.51 = 708.3M; Nutanix and Geron tag
--    thousands. Not where net income is the slip (Spectral Capital's Q4 2025: 918,355,000, beside
--    quarters at scale 1 in the same 10-K), the count's values span more than one scale (Fitness
--    Champs' 10-Q: 1 share in 2024 beside 15,000,000 in 2025) or the shares outstanding bear the
--    count out. gold.usable_facts, gold.annual_per_share and gold.per_share_originals read the
--    count times its scale. The tag stays the filer's: the figure is the line the filing
--    prints, in its table's millions (gold.printed_lines finds it).
--    Scope: gold's quarters hold 3,522 diluted or basic counts 1,000 times short at 418 companies
--    and 222 1,000,000 times short at 40; filings since 2025-07: 237 (103 CIKs) and 15 (7). Each
--    left per_share's fiscal Q4 EPS out (its check fails) and the Statements tab's shares wrong.
--    The other way (found 2026-12-03, the final survey): a count tagged 1,000 or 1,000,000 times
--    too large, net income / EPS a thousandth (or millionth) of it in every period, is read at
--    scale 0.001 (0.000001), but only where the filing's own shares outstanding bear the corrected
--    count out (else EPS may be the slip). Waters' Q2 2026 10-Q prints diluted shares 98,204 under
--    its table's "(In millions...)" and tags 98,204,000,000 (shares outstanding 98,225,000; net
--    income -136M / EPS -1.39 = 97.8M); F&M Bank's 10-Qs tag 3,587,229 at scale 3 (3,551,661
--    outstanding). On hermes (inline, every company with gold, read-only): 295 filings at 130
--    CIKs read at 0.001 and 34 at 13 at 0.000001 (Lincoln National's 2011 10-Q: 318,489,182,000,000
--    diluted beside 301,659,175 outstanding); since 2025-07, 23 at 16 and 2 at 2. No filing's
--    scale above 1 changes.
-- 2. gold.derived_rows' eps_growth reads a quarter's diluted EPS and the year-ago quarter's from
--    the latest periodic filing to state both under gold's tag: one filing's two figures are on one
--    share basis. Where none states both, gold's two quarters as before. Gold keeps each quarter
--    from the latest filing to state it, so a split between the two quarters' latest filings
--    compared figures on two bases: NVIDIA's Q1 FY2025 read -26.8% (0.60 after the 10-for-1 beside
--    0.82 before it; its 10-Q: 5.98 against 0.82, +629%), Netflix's Q3 2025 -89% (0.59 against
--    5.40; +8.7%). 1,063 eps_growth rows at 321 companies lie across a split (a split-ratio share
--    restatement in ops.quality_findings between the two filings) and are off by it, 136 since
--    2024. In a 400-company sample 4% of the other rows change too, where a recast for other
--    reasons (discontinued operations) reached one quarter and not the other.
-- 3. gold.rules_version() 176. The gold and known catch-ups pause again (172's): one rebuild for
--    both, on the owner's word, even where 172's has started.
-- 4. gold.usable_facts reads a LongTermDebt total (or LongTermNotesPayable, LongTermNotesAndLoans)
--    beside its own current portion as holding it also where the two together would be more than
--    every liability of the date (by 1%) and the total alone isn't: on a balance sheet without
--    current liabilities 155's test had nothing to compare. Alpine Income Property Trust's
--    "Long-Term Debt-Net" 377,739 (thousands) at 2025-12-31 holds the 100,000 term loan due in
--    2026, liabilities 414,618: net debt read 473,150,000 (373,150,000), debt to equity 1.71
--    (1.35). CBL's Q3 2026 10-Q tags LongTermDebtCurrent on its principal-payments schedule's total
--    (1,981,919 beside 2,025,450 of indebtedness, liabilities 2,243,029): net debt read
--    3,946,414,000 (1,964,495,000). Against gold on hermes today (its current portion under the
--    tags the rule reads): 26 quarters at 9 companies, 14 at 5 since 2025. An unclassified
--    balance sheet whose total and portion fit within its liabilities stays as read (the filing
--    doesn't say which it is; the owner's call).
--
-- Checked on hermes, the new bodies run inline beside 172's (read-only, 24 companies): only
-- weighted share counts (9 companies, 107 basic and 104 diluted quarters) and eps_growth (18
-- companies) change; McDonald's 708,300,000, Nutanix 294,602,000, NVIDIA +629%, Netflix +8.7%.
-- gold.share_scales takes about 30 ms a company; derived_rows for 8 companies 11.5 s against
-- 172's 12.9 s, within run-to-run noise.
--
-- Rebuild budget: 172's (its header); 176 adds nothing measurable. Shipped with 172, the owner's
-- one unpause rebuilds both; shipped after 172's rebuild has run, it is another such rebuild.
--
-- Locks on hermes: functions only (one created, four replaced with their signatures), and two
-- ops.catchup rows. Backout:
-- db/backout/share_scales_176.sql.

SET LOCAL lock_timeout = '3s';

-- 1. gold.share_scales (header, 1) ----------------------------------------------------------------
CREATE FUNCTION gold.share_scales(p_company_ids text[])
RETURNS TABLE (accession_no text, cik text, tag text, scale numeric)
LANGUAGE sql STABLE AS $$
    WITH facts AS (
        SELECT f.accession_no, f.cik, f.tag, t.metric, f.unit, f.period_start, f.period_end,
               f.value, t.priority
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.tag = f.tag AND t.taxonomy = f.taxonomy
                                 AND (t.company_id IS NULL OR t.company_id = k.company_id)
        WHERE k.company_id = ANY(p_company_ids)
          AND f.metric IN ('net_income', 'eps_basic', 'eps_diluted', 'weighted_shares_basic',
                           'weighted_shares_diluted')
          AND t.metric IN ('net_income', 'eps_basic', 'eps_diluted', 'weighted_shares_basic',
                           'weighted_shares_diluted')
          AND f.period_start IS NOT NULL
    ),
    periods AS (  -- each filing's net income and EPS for a period, in one currency: its best tags'
        SELECT x.accession_no, x.cik, x.period_start, x.period_end,
               (array_agg(x.value ORDER BY x.priority, x.tag)
                    FILTER (WHERE x.metric = 'net_income'))[1] AS net_income,
               (array_agg(x.value ORDER BY x.priority, x.tag)
                    FILTER (WHERE x.metric = 'eps_diluted'))[1] AS eps_diluted,
               (array_agg(x.value ORDER BY x.priority, x.tag)
                    FILTER (WHERE x.metric = 'eps_basic'))[1] AS eps_basic
        FROM facts x
        GROUP BY x.accession_no, x.cik, x.period_start, x.period_end, split_part(x.unit, '/', 1)
    ),
    ratios AS (  -- net income / EPS over the share count: 1, or the scale the count is off by
        SELECT s.accession_no, s.cik, s.tag, s.value,
               p.net_income / CASE s.metric WHEN 'weighted_shares_diluted' THEN p.eps_diluted
                                            ELSE p.eps_basic END / s.value AS r
        FROM facts s
        JOIN periods p ON p.accession_no = s.accession_no AND p.cik = s.cik
                      AND p.period_start = s.period_start AND p.period_end = s.period_end
        WHERE s.metric IN ('weighted_shares_basic', 'weighted_shares_diluted') AND s.value > 0
          AND p.net_income <> 0
          AND CASE s.metric WHEN 'weighted_shares_diluted' THEN p.eps_diluted
                            ELSE p.eps_basic END <> 0
    ),
    classed AS (
        SELECT r.accession_no, r.cik, r.tag,
               CASE WHEN r.r BETWEEN 0.5 AND 2 THEN 1
                    WHEN r.r BETWEEN 500 AND 2000 THEN 1000
                    WHEN r.r BETWEEN 500000 AND 2000000 THEN 1000000
                    WHEN r.r BETWEEN 0.0005 AND 0.002 THEN 0.001
                    WHEN r.r BETWEEN 0.0000005 AND 0.000002 THEN 0.000001 END AS scale
        FROM ratios r
    ),
    spans AS (  -- every value of the count in the filing, a ratio or not
        SELECT s.accession_no, s.cik, s.tag, min(s.value) AS low, max(s.value) AS high
        FROM facts s
        WHERE s.metric IN ('weighted_shares_basic', 'weighted_shares_diluted') AND s.value > 0
        GROUP BY s.accession_no, s.cik, s.tag
    )
    SELECT c.accession_no, c.cik, c.tag, min(c.scale)::numeric AS scale
    FROM classed c
    JOIN spans v ON v.accession_no = c.accession_no AND v.cik = c.cik AND v.tag = c.tag
    WHERE c.scale IS NOT NULL
    GROUP BY c.accession_no, c.cik, c.tag, v.low, v.high
    HAVING min(c.scale) = max(c.scale) AND min(c.scale) <> 1
       -- one scale fits every value of the count in the filing: within 100 times of each other
       -- (Fitness Champs' 10-Q: 1 share in 2024, 15,000,000 in 2025)
       AND v.high <= 100 * v.low
       -- and the filing's own shares outstanding aren't at the count's scale: the count is right,
       -- and net income or EPS is the slip
       AND NOT EXISTS (SELECT 1 FROM silver.financial_facts o
                       WHERE o.accession_no = c.accession_no AND o.cik = c.cik
                         AND o.metric = 'shares_outstanding'
                         AND o.value BETWEEN 0.5 * v.low AND 2 * v.high)
       -- a count too large (scale under 1) only where the filing's own shares outstanding bear
       -- the corrected count out: else EPS may be the slip (a count too small has 176's evidence)
       AND (min(c.scale) > 1
            OR EXISTS (SELECT 1 FROM silver.financial_facts o
                       WHERE o.accession_no = c.accession_no AND o.cik = c.cik
                         AND o.metric = 'shares_outstanding'
                         AND o.value BETWEEN 0.5 * v.low * min(c.scale)
                                         AND 2 * v.high * min(c.scale)))
$$;

-- 2. gold.usable_facts: 172's body, the edits marked 176 (header, 1) ------------------------------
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
                    THEN abs(f.value) ELSE f.value END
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
$$;

-- 3. gold.annual_per_share: 087's body, the edit marked 176 (header, 1) ---------------------------
CREATE OR REPLACE FUNCTION gold.annual_per_share(p_company_id text, p_years int, p_as_of date DEFAULT NULL)
RETURNS TABLE (metric text, period_start date, period_end date, value numeric, unit text,
               source_tag text, accession_no text, filer_cik text, form text, filed date,
               ingested_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT y.metric, y.period_start, y.period_end, y.value, y.unit, y.source_tag, y.accession_no,
           y.cik, y.form, y.filed, y.ingested_at
    FROM (
        SELECT DISTINCT ON (f.metric, f.period_end)
               f.metric, f.period_start, f.period_end, f.value * coalesce(sc.scale, 1) AS value,
               f.unit, f.tag AS source_tag,  -- 176: the share scale
               f.accession_no, f.cik, f.form, f.filed, f.ingested_at,
               dense_rank() OVER (PARTITION BY f.metric ORDER BY f.period_end DESC) AS recency
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.metric = f.metric AND t.tag = f.tag
                                 AND t.taxonomy = f.taxonomy AND t.company_id IS NULL
        JOIN silver.metrics m ON m.metric = f.metric
        -- 176: a share count the filing tagged 1,000 or 1,000,000 times too small
        LEFT JOIN gold.share_scales(ARRAY[p_company_id]) sc
               ON f.metric IN ('weighted_shares_basic', 'weighted_shares_diluted')
              AND sc.accession_no = f.accession_no AND sc.cik = f.cik AND sc.tag = f.tag
        CROSS JOIN LATERAL (
            SELECT coalesce((SELECT q.unit FROM gold.quarterly_financials q
                             WHERE p_as_of IS NULL
                               AND q.company_id = p_company_id AND q.unit ~ '^[A-Z]{3}$'
                             ORDER BY q.period_end DESC LIMIT 1),
                            -- 087
                            (SELECT q.unit FROM gold.financials_known q
                             WHERE p_as_of IS NOT NULL
                               AND q.company_id = p_company_id AND q.span = 'quarter'
                               AND q.unit ~ '^[A-Z]{3}$' AND q.value_source <> 'computed'
                               AND q.known_from <= p_as_of
                               AND (q.known_to IS NULL OR q.known_to > p_as_of)
                             ORDER BY q.period_end DESC LIMIT 1),
                            'USD') AS currency
        ) cu
        WHERE k.company_id = p_company_id
          AND k.company_id IN (SELECT r FROM authz.readable_companies('financials') r)
          AND f.metric IN ('eps_diluted', 'eps_basic', 'weighted_shares_diluted',
                           'weighted_shares_basic')
          AND f.unit = CASE m.unit WHEN 'USD/shares' THEN cu.currency || '/shares' ELSE m.unit END
          AND f.period_type = 'annual'
          AND coalesce(f.form, '') !~ '^(DEF|PRE)'
          AND (p_as_of IS NULL OR f.filed <= p_as_of)  -- 087
        ORDER BY f.metric, f.period_end, t.priority, f.filed DESC, f.accession_no DESC
    ) y
    WHERE y.recency <= p_years
$fn$;
REVOKE EXECUTE ON FUNCTION gold.annual_per_share(text, int, date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION gold.annual_per_share(text, int, date) TO query_api;

-- 4. gold.per_share_originals: 140's body, the edit marked 176 (header, 1) ------------------------
CREATE OR REPLACE FUNCTION gold.per_share_originals(p_company_id text, p_as_of date DEFAULT NULL)
RETURNS TABLE (metric text, span text, period_start date, period_end date, value numeric,
               unit text, source_tag text, accession_no text, filer_cik text, form text,
               filed date)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT DISTINCT ON (f.metric, f.period_type, f.period_end)
           f.metric, CASE f.period_type WHEN 'quarter' THEN 'quarter' ELSE 'annual' END,
           f.period_start, f.period_end, f.value * coalesce(sc.scale, 1),  -- 176: the share scale
           f.unit, f.tag, f.accession_no, f.cik, f.form,
           f.filed
    FROM silver.company_ciks k
    JOIN silver.financial_facts f ON f.cik = k.cik
    JOIN silver.metric_tags t ON t.metric = f.metric AND t.tag = f.tag
                             AND t.taxonomy = f.taxonomy AND t.company_id IS NULL
    -- 176: a share count the filing tagged 1,000 or 1,000,000 times too small
    LEFT JOIN gold.share_scales(ARRAY[p_company_id]) sc
           ON f.metric IN ('weighted_shares_basic', 'weighted_shares_diluted')
          AND sc.accession_no = f.accession_no AND sc.cik = f.cik AND sc.tag = f.tag
    WHERE k.company_id = p_company_id
      AND k.company_id IN (SELECT r FROM authz.readable_companies('financials') r)
      AND f.metric IN ('eps_diluted', 'eps_basic', 'weighted_shares_diluted',
                       'weighted_shares_basic')
      AND f.period_type IN ('quarter', 'annual')
      AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
      AND coalesce(f.form, '') !~ '/A$'
      AND (p_as_of IS NULL OR f.filed <= p_as_of)
    ORDER BY f.metric, f.period_type, f.period_end, f.filed, t.priority, f.accession_no
$fn$;
REVOKE EXECUTE ON FUNCTION gold.per_share_originals(text, date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION gold.per_share_originals(text, date) TO query_api;

-- 5. gold.derived_rows: 172's body, the edits marked 176 (header, 2) -----------------------------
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
    -- 176: each quarter's diluted EPS beside the quarter a year before, as the latest periodic
    -- filing to state both under gold's tag gives them: one filing's two figures are on one share
    -- basis (header, 2). Not for a figure gold computed, and none where no filing states both.
    eps_pairs AS MATERIALIZED (
        SELECT s.company_id AS pair_company, s.period_end AS pair_end, x.now_value AS pair_now,
               x.ya_value AS pair_ya, x.accession_no AS pair_accession, x.form AS pair_form,
               x.filed AS pair_filed, x.ingested_at AS pair_ingested_at
        FROM stored s
        CROSS JOIN LATERAL (
            SELECT a.value AS now_value, b.value AS ya_value, a.accession_no, a.form, a.filed,
                   a.ingested_at
            FROM silver.company_ciks k
            JOIN silver.financial_facts a
              ON a.cik = k.cik AND a.taxonomy = split_part(s.source_tag, ':', 1)
             AND a.tag = split_part(s.source_tag, ':', 2) AND a.unit = s.unit
             AND a.period_start = s.period_start AND a.period_end = s.period_end
            JOIN silver.financial_facts b
              ON b.accession_no = a.accession_no AND b.cik = a.cik AND b.tag = a.tag
             AND b.taxonomy = a.taxonomy AND b.unit = a.unit
             AND b.period_end BETWEEN s.period_end - 380 AND s.period_end - 350
             AND b.period_end - b.period_start BETWEEN 80 AND 100
            WHERE k.company_id = s.company_id
              AND coalesce(a.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
              AND (p_as_of IS NULL OR a.filed <= p_as_of)
            ORDER BY a.filed DESC, a.accession_no DESC, b.period_end DESC
            LIMIT 1
        ) x
        WHERE s.metric = 'eps_diluted' AND s.value_source = 'reported'
          AND s.period_end - s.period_start BETWEEN 80 AND 100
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
               coalesce(max(pair_now), max(value) FILTER (WHERE metric = 'eps_diluted'))
                   AS eps_diluted,  -- 176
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
               CASE WHEN max(pair_accession) IS NOT NULL THEN max(pair_ya)  -- 176
                    ELSE max(ya_value) FILTER (WHERE metric = 'eps_diluted') END
                   AS eps_diluted_year_ago,
               max(ya_value) FILTER (WHERE metric = 'stockholders_equity')
                   AS stockholders_equity_year_ago,
               max(ya_value) FILTER (WHERE metric = 'long_term_debt') AS long_term_debt_year_ago,
               jsonb_object_agg(metric, jsonb_build_object(
                   'period_start', period_start,
                   'accession_no', coalesce(pair_accession, accession_no),  -- 176
                   'form', CASE WHEN pair_accession IS NULL THEN form ELSE pair_form END,
                   'filed', coalesce(pair_filed, filed),
                   'accessions', CASE WHEN pair_accession IS NULL THEN source_accessions
                                      ELSE ARRAY[pair_accession] END,
                   'ingested_at', coalesce(pair_ingested_at, ingested_at),
                   'year_ago_accessions', CASE WHEN pair_accession IS NULL THEN ya_accessions
                                              ELSE ARRAY[pair_accession] END)) AS prov,
               max(investments_mark) AS investments_mark,  -- 085: one value per period
               max(interest_mark) AS interest_mark
        FROM year_ago
        LEFT JOIN eps_pairs ON span = 'quarter' AND metric = 'eps_diluted'  -- 176
                           AND pair_company = company_id AND pair_end = period_end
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

-- 6. The rules' version; the catch-ups that rebuild every company wait for the owner (header, 3) --
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 176';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
