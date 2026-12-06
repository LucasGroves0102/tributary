-- A results release several registrants file together read as the company whose CIK stored it
-- (finding 183, from the triage of 248's release_quarter names).
--
-- EDGAR files a co-registrants' 6-K once, under one accession, and lists it under every filer;
-- doc-fetcher stores it under one of them, and 165 reads it under that CIK. Where the filers are one
-- reporting group that is right: Rio Tinto plc and Rio Tinto Ltd (a dual listing: one 20-F, every
-- release filed by both), Granite REIT and Granite REIT Inc. (stapled units). Where they are a
-- parent and its subsidiary it is not: Credit Suisse Group's releases, filed with Credit Suisse AG
-- and stored under the AG's CIK, gave the AG its quarters. Its Q3 2018 net income read 424,000,000,
-- the Group's, and its Q4 2018 -36,000,000, the AG's year less the Group's nine months. UBS Group's
-- releases, filed with UBS AG, gave UBS AG's Q3 2018 total assets.
--
-- 1. gold.release_owners(company_ids, as_of) (new): the one rule for whose release a read is
--    (its comment). A release one company files alone is its own, as before. A release filed with
--    registrants outside the company's lineage is its own only where they are one reporting group:
--    an other filer of ours reports the company's net income years (some agree within 0.5%, none
--    disagrees), or has none and files the company's annual reports with it; with none of ours,
--    the releases' twelve months agree with the company's own year and none disagrees. Otherwise
--    the release is no one's: a gap, never another company's figures. A shared annual report alone
--    is no evidence (Credit Suisse AG's 20-Fs are joint with the Group's). As of a day, on what was
--    filed by then. The filers come from the bronze tables, never the silver.filings view. JIT off:
--    compiling took 1.1 s of a 4 ms call.
-- 2. Every gold reader of release reads goes through it: gold.usable_facts (238's body: the release
--    figures, and the units a report names), gold.best_facts (247's: the release lines that prove a
--    basis), gold.release_years (239's), ops.check_financials (251's: the income checks and 248's
--    release_quarter), gold.knowledge_facts (165's: the replay's release days) and
--    ops.company_backlog (232's: gold is due when a release filed under any of the company's CIKs
--    is read after its build, wherever it is stored).
-- 3. gold.rules_version() and ops.check_financials_version() 253. Not scoped: the gold, known and
--    check_financials catch-ups stay paused (the owner's one rebuild takes this too).
--
-- Measured on hermes (2026-12-06, read-only, the rule inline over the 990 companies with a release
-- read, 16,238 reads): five companies change, no other read moves. Credit Suisse AG loses 59 reads
-- (92 figures), UBS AG 158 (39), BHP 2 (4), TC Energy 24 (0), Barclays 5 (0). In gold, Credit
-- Suisse AG's release quarters go (net income 9, revenue 10, total assets 18 and the balance
-- sheet's other lines; 6 derived net income and 6 revenue quarters), with their TTMs, margins and
-- growth; UBS AG's Q3 2018 total assets and BHP's H1 2019 and H1 2020 balance sheets become gaps
-- (BHP Group Ltd and Plc were one group until 2022, but Plc is not a company of ours and its
-- releases give no twelve months: a known cost). Rio Tinto plc's and Granite's quarters stay. The
-- function takes 4 ms for one company, 0.26 s for 56, 2.6 s for all 990; ops.company_backlog's new
-- EXISTS 2 s over every company.
--
-- Locks on hermes: one function created, six replaced (same signatures: CREATE OR REPLACE), two
-- version functions, one ops.catchup UPDATE. No scope UPDATE. No SEC request.
-- Backout: db/backout/release_owners_253.sql (the six bodies before; gold.release_owners dropped).

SET LOCAL lock_timeout = '3s';

-- 1. gold.release_owners (new; header, 1): the one rule for whose results release a read is. A
-- release one company files alone (every filer CIK of its accession, silver.filings, in the
-- company's lineage) is its own, as before. A release several registrants file together is a
-- company's only where they are one reporting group: every other filer that is a company of ours
-- reports the company's net income years (some year agrees within 0.5%, any tag, none disagrees),
-- or has no year of its own and files the company's annual reports with it (Rio Tinto Ltd); where
-- none of them is ours, the releases of that submitter and those filers give a twelve-month
-- revenue, operating income or net income agreeing with the company's own year and none
-- disagreeing (Granite REIT's stapled units). A parent and its subsidiary report different years:
-- neither reads what they file together (Credit Suisse Group's releases under Credit Suisse AG,
-- UBS Group's and its subsidiaries' under UBS AG). Never a pick: a membership test of the
-- company's own facts (gold.best_facts still picks). Filed by p_as_of, on what was filed by then.
CREATE FUNCTION gold.release_owners(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS TABLE (company_id text, accession_no text)
LANGUAGE sql STABLE
SET jit = off  -- its estimates are far above its work: compiling took 1.1 s of a 4 ms call
AS $$
    WITH
    own AS MATERIALIZED (
        SELECT k.company_id, k.cik FROM silver.company_ciks k
        WHERE k.company_id = ANY (p_company_ids)
    ),
    -- each release a CIK of the company stored or filed, alone or with others (by p_as_of); the
    -- filers from bronze (the feed's and the submissions' rows), never the silver.filings view
    filed AS MATERIALIZED (
        SELECT o.company_id, r.accession_no
        FROM own o JOIN silver.release_reads r ON r.cik = o.cik
        WHERE p_as_of IS NULL OR r.filed <= p_as_of
        UNION
        SELECT o.company_id, r.accession_no
        FROM own o
        JOIN bronze.submission_filings h ON h.cik = o.cik AND h.form IN ('6-K', '6-K/A')
        JOIN silver.release_reads r ON r.accession_no = h.accession_no
        WHERE p_as_of IS NULL OR r.filed <= p_as_of
        UNION
        SELECT o.company_id, r.accession_no
        FROM own o
        JOIN bronze.filings b ON b.cik = o.cik AND b.form_type IN ('6-K', '6-K/A')
        JOIN silver.release_reads r ON r.accession_no = b.accession_no
        WHERE p_as_of IS NULL OR r.filed <= p_as_of
    ),
    filers AS MATERIALIZED (  -- every filer CIK of those releases
        SELECT DISTINCT f.accession_no, x.cik
        FROM (SELECT DISTINCT accession_no FROM filed) f
        CROSS JOIN LATERAL (
            SELECT b.cik FROM bronze.filings b WHERE b.accession_no = f.accession_no
            UNION SELECT h.cik FROM bronze.submission_filings h
                  WHERE h.accession_no = f.accession_no
            UNION SELECT r.cik FROM silver.release_reads r WHERE r.accession_no = f.accession_no
        ) x
    ),
    -- those filed with registrants outside the company's lineage: the submitter (the
    -- accession's own CIK, an agent's or a filer's) and the other filers
    co AS MATERIALIZED (
        SELECT f.company_id, f.accession_no, split_part(f.accession_no, '-', 1) AS submitter,
               array_agg(DISTINCT x.cik ORDER BY x.cik) AS others
        FROM filed f
        JOIN filers x ON x.accession_no = f.accession_no
        WHERE NOT EXISTS (SELECT 1 FROM silver.company_ciks k
                          WHERE k.company_id = f.company_id AND k.cik = x.cik)
        GROUP BY 1, 2
    ),
    -- the twelve-month figures of such releases against the company's own years of the metric
    -- (any tag; a scale tried only where the table names none)
    evidence AS MATERIALIZED (
        SELECT c.company_id, c.submitter, c.others,
               count(*) FILTER (WHERE m.agrees) AS agree,
               count(*) FILTER (WHERE NOT m.agrees) AS disagree
        FROM co c
        JOIN silver.release_figures g ON g.accession_no = c.accession_no AND g.months = 12
                                     AND g.metric IN ('revenue', 'net_income', 'operating_income')
        CROSS JOIN LATERAL (
            SELECT bool_or(abs(g.value * s.m - x.value) <= 0.005 * abs(x.value)) AS agrees
            FROM silver.company_ciks k
            JOIN silver.financial_facts x ON x.cik = k.cik AND x.metric = g.metric
            CROSS JOIN (VALUES (1::numeric), (1000), (1000000), (1000000000)) s(m)
            WHERE k.company_id = c.company_id
              AND x.period_end - x.period_start BETWEEN 350 AND 380
              AND abs(x.period_end - g.period_end) <= 7
              AND (s.m = 1 OR NOT g.scale_named)
              AND (p_as_of IS NULL OR x.filed <= p_as_of)
        ) m
        WHERE m.agrees IS NOT NULL
        GROUP BY 1, 2, 3
    ),
    -- each other filer that is a company of ours, and whether its own years are the company's:
    -- one reporting group (a dual listing, stapled units) where some year's net income agrees
    -- (within 0.5%, any tag) and none disagrees
    peers AS MATERIALIZED (
        SELECT c.company_id, c.submitter, c.others, p.company_id AS peer,
               count(DISTINCT y.period_end) FILTER (WHERE y.agrees) AS same,
               count(DISTINCT y.period_end) FILTER (WHERE NOT y.agrees) AS differ
        FROM (SELECT DISTINCT company_id, submitter, others FROM co) c
        JOIN silver.company_ciks p ON p.cik = ANY (c.others)
        CROSS JOIN LATERAL (
            SELECT a.period_end,
                   bool_or(abs(a.value - b.value) <= 0.005 * abs(b.value)) AS agrees
            FROM silver.company_ciks ka
            JOIN silver.financial_facts a ON a.cik = ka.cik AND a.metric = 'net_income'
            JOIN silver.company_ciks kb ON kb.company_id = p.company_id
            JOIN silver.financial_facts b ON b.cik = kb.cik AND b.metric = 'net_income'
                                         AND abs(b.period_end - a.period_end) <= 7
                                         AND b.period_end - b.period_start BETWEEN 350 AND 380
            WHERE ka.company_id = c.company_id
              AND a.period_end - a.period_start BETWEEN 350 AND 380
              AND (p_as_of IS NULL OR (a.filed <= p_as_of AND b.filed <= p_as_of))
            GROUP BY a.period_end
        ) y
        GROUP BY 1, 2, 3, 4
    ),
    -- a peer with no year of its own (its XBRL filed under the company's CIK) whose annual
    -- reports are the company's, filed by both: Rio Tinto Ltd's 20-Fs are Rio Tinto plc's
    peers_shared AS MATERIALIZED (
        SELECT DISTINCT c.company_id, c.submitter, c.others, p.company_id AS peer
        FROM (SELECT DISTINCT company_id, submitter, others FROM co) c
        JOIN silver.company_ciks p ON p.cik = ANY (c.others)
        CROSS JOIN LATERAL (  -- one index probe a peer (never an anti-join over every fact)
            SELECT count(*) AS years FROM (
                SELECT 1 FROM silver.company_ciks kb
                JOIN silver.financial_facts b ON b.cik = kb.cik AND b.metric = 'net_income'
                WHERE kb.company_id = p.company_id
                  AND b.period_end - b.period_start BETWEEN 350 AND 380
                  AND (p_as_of IS NULL OR b.filed <= p_as_of)
                LIMIT 1) z
        ) y
        WHERE y.years = 0
          AND EXISTS (SELECT 1 FROM silver.company_ciks ka
                      JOIN bronze.submission_filings a ON a.cik = ka.cik
                       AND a.form IN ('20-F', '40-F', '10-K', '20-F/A', '40-F/A', '10-K/A')
                      JOIN bronze.submission_filings b
                        ON b.accession_no = a.accession_no AND b.cik = p.cik
                      WHERE ka.company_id = c.company_id
                        AND (p_as_of IS NULL OR a.filing_date <= p_as_of))
    ),
    owners AS (
        SELECT f.company_id, f.accession_no
        FROM filed f
        LEFT JOIN co c ON c.company_id = f.company_id AND c.accession_no = f.accession_no
        WHERE c.accession_no IS NULL
           OR (NOT EXISTS (SELECT 1 FROM peers p
                           WHERE p.company_id = c.company_id AND p.submitter = c.submitter
                             AND p.others = c.others AND (p.differ > 0 OR p.same = 0))
               AND (EXISTS (SELECT 1 FROM peers p
                            WHERE p.company_id = c.company_id AND p.submitter = c.submitter
                              AND p.others = c.others)
                    OR EXISTS (SELECT 1 FROM peers_shared p
                               WHERE p.company_id = c.company_id AND p.submitter = c.submitter
                                 AND p.others = c.others)
                    OR EXISTS (SELECT 1 FROM evidence e
                               WHERE e.company_id = c.company_id AND e.submitter = c.submitter
                                 AND e.others = c.others AND e.agree > 0 AND e.disagree = 0)))
    )
    SELECT o.company_id, o.accession_no FROM owners o
$$;

COMMENT ON FUNCTION gold.release_owners(text[], date) IS
    'Whose results release each read is (253): its own, or co-filed within one reporting group.';

-- 2. gold.usable_facts: 238's body, the edits marked 253 (header, 2) ------------------------------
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
                  FROM gold.release_owners(p_company_ids, p_as_of) o  -- 253 (header, 2)
                  JOIN silver.release_figures g ON g.accession_no = o.accession_no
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
                FROM gold.release_owners(p_company_ids, p_as_of) o  -- 253 (header, 2)
                JOIN silver.release_reads r ON r.accession_no = o.accession_no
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

-- 3. gold.best_facts: 247's body, the edits marked 253 (header, 2) --------------------------------
CREATE OR REPLACE FUNCTION gold.best_facts(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS TABLE (company_id text, metric text, tag text, taxonomy text, unit text, period_start date,
               period_end date, period_type text, value numeric, accession_no text, form text,
               filed date, ingested_at timestamptz, cik text, priority numeric, additive boolean,
               basis_value numeric, basis_accession text,  -- 172
               original_value numeric, year_versions jsonb)  -- 221
LANGUAGE sql STABLE AS $$
    -- 172: every usable version of each tag's figures (header, 1-3)
    -- 215 (3): the companies asked for that are financial (SIC 60-67)
    WITH financial AS MATERIALIZED (
        SELECT c.company_id FROM silver.companies c
        WHERE c.company_id = ANY(p_company_ids) AND c.sic ~ '^6[0-7]'
    ),
    versions_raw AS MATERIALIZED (
        SELECT v.*,
               -- 2: a 10-Q's figure for a whole year, ranked after an annual report's
               (v.period_type = 'annual' AND coalesce(v.form, '') ~ '^10-Q')
               -- 198 (3): a 10-Q's figure for a quarter neither its own nor the one a year
               -- before, equal to the filing's own figure (or the year before's) of the tag, unit
               -- and value: its quarter under another date (H&R Block's Q1 FY2027 10-Q tags its
               -- Jul-Sep losses as Jan-Mar 2025 and 2026), ranked after the quarter's own filing
               OR (coalesce(v.form, '') ~ '^10-Q' AND v.period_type = 'quarter' AND v.value <> 0
                   AND NOT v.own_quarter
                   AND bool_or(v.own_quarter) OVER (
                       PARTITION BY v.company_id, v.accession_no, v.tag, v.unit, v.value))
               -- 215 (2): an annual report's quarter that is its year; 215 (3): a revenue part
               -- tagged as the whole
               OR coalesce(v.year_inside, false) OR coalesce(v.revenue_part, false)
                   AS quarterly_year,
               -- 177 (1): a business combination's registration statement (S-4, F-4 and their
               -- amendments) presents other companies' figures beside the filer's, and some tag
               -- them as the filer's: any other filing's value for the tag and period first
               coalesce(v.form, '') ~ '^(S-4|F-4)'
               -- 198 (2): so does an 8-K whose total assets for a day lie more than 5% outside
               -- every value the company's own reports (10-K, 10-Q, 20-F, 40-F) give the day: a
               -- merger partner's or an acquired business's statements (Essential Utilities' of
               -- American Water, Amcor's of Berry), all its figures
               OR coalesce(v.foreign_8k, false) AS merger_statement,
               -- 245 (1): the figures of the metric, unit and period the rule judges (not a
               -- net income line its own filing gives with both signs, outside (c)'s pair: no
               -- twin of another filing's), and those among them their own filing gives the
               -- sign of
               array_agg(v.value) FILTER (
                   WHERE v.sign_word IS NOT NULL
                     AND NOT (v.metric = 'net_income' AND NOT v.sign_pair
                              AND EXISTS (SELECT 1 FROM unnest(v.income_values) n(x)
                                          WHERE sign(n.x) = -sign(v.value)
                                            AND abs(abs(n.x) - abs(v.value))
                                                <= 0.005 * greatest(abs(n.x), abs(v.value)))))
                   OVER (
                   PARTITION BY v.company_id, v.metric, v.unit, v.period_start, v.period_end)
                   AS sign_values,
               array_agg(v.value) FILTER (WHERE v.sign_word = 1) OVER (
                   PARTITION BY v.company_id, v.metric, v.unit, v.period_start, v.period_end)
                   AS sure_values,
               -- 245 (1): a figure of this value that its own filing's pair proves slipped
               bool_or(v.sign_pair AND v.sign_word = -1) OVER (
                   PARTITION BY v.company_id, v.metric, v.unit, v.period_start, v.period_end,
                                v.value) AS sign_proven,
               -- 198 (1): equity for a day from a filing with no balance sheet that day (no
               -- total assets for it): an equity statement's balance, ranked after a balance
               -- sheet's, so equity is the balance sheet's that gives the day's assets and
               -- liabilities (Strategy's Q3 2026 10-Q gives 2024-12-31's equity after ASU
               -- 2023-08, 30,976M beside the 10-K's assets of 25,844M)
               v.metric = 'stockholders_equity' AND v.period_type = 'instant'
               AND NOT coalesce(v.balance_sheet, false) AS equity_aside,
               -- 222: the figure the filing gives the period under another tag 1,000 or
               -- 1,000,000 times as large or as small (within 0.5%): one figure in two scales,
               -- and how many facts give that figure (revenue's pairs are 064's, later)
               CASE WHEN cardinality(v.pair_values) > 1 THEN (
                   SELECT p.v FROM unnest(v.pair_values, v.pair_counts) p(v, n)
                   WHERE (abs(p.v) BETWEEN abs(v.value) * 995 AND abs(v.value) * 1005
                        OR abs(p.v) BETWEEN abs(v.value) * 995000 AND abs(v.value) * 1005000
                        OR abs(v.value) BETWEEN abs(p.v) * 995 AND abs(p.v) * 1005
                        OR abs(v.value) BETWEEN abs(p.v) * 995000 AND abs(p.v) * 1005000)
                   ORDER BY p.n DESC LIMIT 1) END AS scale_partner,
               CASE WHEN cardinality(v.pair_values) > 1 THEN (
                   SELECT p.n FROM unnest(v.pair_values, v.pair_counts) p(v, n)
                   WHERE (abs(p.v) BETWEEN abs(v.value) * 995 AND abs(v.value) * 1005
                        OR abs(p.v) BETWEEN abs(v.value) * 995000 AND abs(v.value) * 1005000
                        OR abs(v.value) BETWEEN abs(p.v) * 995 AND abs(p.v) * 1005
                        OR abs(v.value) BETWEEN abs(p.v) * 995000 AND abs(p.v) * 1005000)
                   ORDER BY p.n DESC LIMIT 1) END AS scale_partner_count
        FROM (
            SELECT w.*,
                   -- 225: the filing gives the metric negative where a filing gives the same
                   -- figure positive, for some period: its signs slipped
                   bool_or(w.value < 0 AND w.positive_twin
                           AND w.tag <> 'DepreciationAmortizationAndAccretionNet') OVER (
                       PARTITION BY w.company_id, w.accession_no, w.metric) AS filing_flipped,
                   -- 245 (1): what the figure's own filing says of its sign: 1 its sign, -1 the
                   -- other, 0 nothing or both; NULL a metric or figure the rule doesn't judge (a
                   -- zero, a results release's). Net income: the filing's EPS for the period
                   -- (unless the common holders' share it gives has the EPS's sign: preferred
                   -- dividends); EPS: its net income. The rest by the filing's own arithmetic,
                   -- the figure as given (a) and negated (b), within 0.5%: pretax income less
                   -- tax is net income (the owners' or the total); the three cash flows add to
                   -- the change in cash; assets less liabilities are equity
                   CASE WHEN w.value = 0 OR w.taxonomy = 'release' THEN NULL
                        -- net income from a filing whose EPS is unsigned: no word, in a pair
                        -- too (EoCene's 20-F of 2025 gives 2022's total as 17,900,000 beside the
                        -- owners' -17,866,000, pretax income 17,866,000 and EPS of 127.8, all
                        -- positive; its 20-F of 2023, -17,900,000 and -17,866,000 beside 0.71)
                        WHEN w.metric = 'net_income' AND w.eps_unsigned THEN 0
                        -- an owners' line and the total of one filing and period, of opposite
                        -- signs within 2% (240's sign slip pair): one of them slipped, and the
                        -- EPS can slip with either (Forrester's 10-K of 2021 gives 2019's EPS with
                        -- its total's slipped sign; PolyPid's 20-F of 2021 its losses per share
                        -- unsigned), so the pair's word is the EPS's and the arithmetic's
                        -- together: pretax income less tax (none where the filing gives no tax) is
                        -- the total as given and the EPS has its sign, the total's sign stands
                        -- and the owners' line slipped (Banco Santander Chile's 20-F of 2024:
                        -- 2021's owners' -842,467M beside a total of 852,428M, 1,074,092M less
                        -- 221,664M, EPS 4.471); the total negated and the EPS has the owners'
                        -- sign, the other way; else neither has a word
                        WHEN w.metric = 'net_income' AND w.income_line = w.income_low
                             AND w.total_line = w.total_low
                             AND sign(w.income_line) = -sign(w.total_line)
                             AND abs(abs(w.income_line) - abs(w.total_line))
                                 <= 0.02 * greatest(abs(w.income_line), abs(w.total_line))
                             AND ((w.tag IN ('NetIncomeLoss',
                                             'ProfitLossAttributableToOwnersOfParent')
                                   AND w.value = w.income_line)
                                  OR (w.tag = 'ProfitLoss' AND w.value = w.total_line)) THEN
                            CASE WHEN w.eps_up <> w.eps_down AND (w.total_line > 0) = w.eps_up
                                      AND w.pretax_hi = w.pretax_lo
                                      AND coalesce(w.tax_hi = w.tax_lo, true)
                                      AND abs(w.pretax_hi - coalesce(w.tax_hi, 0) - w.total_line)
                                          <= 0.005 * greatest(abs(w.pretax_hi),
                                                              abs(coalesce(w.tax_hi, 0)),
                                                              abs(w.total_line))
                                 THEN CASE WHEN w.tag = 'ProfitLoss' THEN 1 ELSE -1 END
                                 WHEN w.eps_up <> w.eps_down AND (w.income_line > 0) = w.eps_up
                                      AND w.pretax_hi = w.pretax_lo
                                      AND coalesce(w.tax_hi = w.tax_lo, true)
                                      AND abs(w.pretax_hi - coalesce(w.tax_hi, 0) + w.total_line)
                                          <= 0.005 * greatest(abs(w.pretax_hi),
                                                              abs(coalesce(w.tax_hi, 0)),
                                                              abs(w.total_line))
                                 THEN CASE WHEN w.tag = 'ProfitLoss' THEN -1 ELSE 1 END
                                 ELSE 0 END
                        -- another of the filing's net income lines gives the figure at its size
                        -- with the other sign (within 0.5%): the filing says both, so nothing
                        -- (PolyPid's 20-F of 2023 gives 2021's net loss of 42,601,000 beside a
                        -- common holders' share of 42,601,000, its losses per share unsigned)
                        WHEN w.metric = 'net_income'
                             AND EXISTS (SELECT 1 FROM unnest(w.income_values) n(x)
                                         WHERE sign(n.x) = -sign(w.value)
                                           AND abs(abs(n.x) - abs(w.value))
                                               <= 0.005 * greatest(abs(n.x), abs(w.value)))
                        THEN 0
                        WHEN w.metric = 'net_income' THEN
                            CASE WHEN w.eps_up = w.eps_down THEN 0
                                 WHEN (w.value > 0) = w.eps_up THEN 1
                                 WHEN w.tag <> 'NetIncomeLossAvailableToCommonStockholdersBasic'
                                      AND CASE WHEN w.eps_up THEN w.common_up
                                               ELSE w.common_down END THEN 0
                                 ELSE -1 END
                        -- EPS: the filing's common holders' share, its numerator, where it gives
                        -- one of one sign that no filing gives with the other (Binah Capital's
                        -- 10-Q of 2026 gives H1 2025's EPS of -0.02 beside net income of 378,000
                        -- and a common holders' share of -385,000), but not a positive one where
                        -- any of the filing's net income lines (NetIncomeLoss, the owners' share,
                        -- ProfitLoss) is a loss: the preferred holders' claims make a profit a
                        -- loss to the common holders, and a positive share beside a loss is the
                        -- loss given unsigned (Microbot's 10-Q of 2017 gives Q1 2016's as 166,000
                        -- beside a net loss of 276,000 and EPS of -0.01, as its note prints it);
                        -- else its net income
                        WHEN w.metric IN ('eps_basic', 'eps_diluted') THEN
                            CASE WHEN w.common_up <> w.common_down AND NOT w.common_twinned
                                      AND NOT (w.common_up AND w.loss_line)
                                 THEN CASE WHEN (w.value > 0) = w.common_up THEN 1 ELSE -1 END
                                 WHEN w.income_up = w.income_down THEN 0
                                 WHEN (w.value > 0) = w.income_up THEN 1
                                 ELSE -1 END
                        WHEN w.metric IN ('pretax_income', 'income_tax', 'operating_cash_flow',
                                          'investing_cash_flow', 'financing_cash_flow',
                                          'change_in_cash', 'stockholders_equity') THEN (
                            SELECT CASE WHEN x.a AND NOT x.b THEN 1
                                        WHEN x.b AND NOT x.a THEN -1 ELSE 0 END
                            FROM (SELECT CASE
                                    WHEN w.metric IN ('pretax_income', 'income_tax')
                                         AND w.pretax_hi = w.pretax_lo AND w.tax_hi = w.tax_lo
                                         AND coalesce(w.income_line, w.total_line) IS NOT NULL
                                    THEN EXISTS (
                                        SELECT 1
                                        FROM unnest(ARRAY[w.income_line, w.total_line]) n(v)
                                        WHERE abs(w.pretax_hi - w.tax_hi - n.v)
                                              <= 0.005 * greatest(abs(w.pretax_hi), abs(w.tax_hi),
                                                                  abs(n.v)))
                                    WHEN w.metric IN ('operating_cash_flow', 'investing_cash_flow',
                                                      'financing_cash_flow', 'change_in_cash')
                                         AND w.operating_hi = w.operating_lo
                                         AND w.investing_hi = w.investing_lo
                                         AND w.financing_hi = w.financing_lo
                                         AND w.change_hi = w.change_lo
                                    THEN abs(w.operating_hi + w.investing_hi + w.financing_hi
                                             - w.change_hi)
                                         <= 0.005 * greatest(abs(w.operating_hi),
                                                             abs(w.investing_hi),
                                                             abs(w.financing_hi), abs(w.change_hi))
                                    WHEN w.metric = 'stockholders_equity'
                                         AND w.period_type = 'instant'
                                         AND w.assets_hi = w.assets_lo
                                         AND w.liabilities_hi = w.liabilities_lo
                                    THEN abs(w.assets_hi - w.liabilities_hi - w.value)
                                         <= 0.005 * abs(w.assets_hi) END AS a,
                                  CASE
                                    WHEN w.metric = 'pretax_income' AND w.tax_hi = w.tax_lo
                                         AND coalesce(w.income_line, w.total_line) IS NOT NULL
                                    THEN EXISTS (
                                        SELECT 1
                                        FROM unnest(ARRAY[w.income_line, w.total_line]) n(v)
                                        WHERE abs(-w.value - w.tax_hi - n.v)
                                              <= 0.005 * greatest(abs(w.value), abs(w.tax_hi),
                                                                  abs(n.v)))
                                    WHEN w.metric = 'income_tax' AND w.pretax_hi = w.pretax_lo
                                         AND coalesce(w.income_line, w.total_line) IS NOT NULL
                                    THEN EXISTS (
                                        SELECT 1
                                        FROM unnest(ARRAY[w.income_line, w.total_line]) n(v)
                                        WHERE abs(w.pretax_hi + w.value - n.v)
                                              <= 0.005 * greatest(abs(w.pretax_hi), abs(w.value),
                                                                  abs(n.v)))
                                    WHEN w.metric IN ('operating_cash_flow', 'investing_cash_flow',
                                                      'financing_cash_flow', 'change_in_cash')
                                         AND w.operating_hi = w.operating_lo
                                         AND w.investing_hi = w.investing_lo
                                         AND w.financing_hi = w.financing_lo
                                         AND w.change_hi = w.change_lo
                                    THEN abs(w.operating_hi + w.investing_hi + w.financing_hi
                                             - w.change_hi
                                             - CASE WHEN w.metric = 'change_in_cash'
                                                    THEN -2 ELSE 2 END * w.value)
                                         <= 0.005 * greatest(abs(w.operating_hi),
                                                             abs(w.investing_hi),
                                                             abs(w.financing_hi), abs(w.change_hi))
                                    WHEN w.metric = 'stockholders_equity'
                                         AND w.period_type = 'instant'
                                         AND w.assets_hi = w.assets_lo
                                         AND w.liabilities_hi = w.liabilities_lo
                                    THEN abs(w.assets_hi - w.liabilities_hi + w.value)
                                         <= 0.005 * abs(w.assets_hi) END AS b) x)
                   END AS sign_word,
                   -- 245 (1): the figure is one of such a pair (the two are twins in (a), at 2%)
                   coalesce(w.value <> 0 AND w.taxonomy <> 'release'
                            AND w.metric = 'net_income' AND w.income_line = w.income_low
                            AND w.total_line = w.total_low
                            AND sign(w.income_line) = -sign(w.total_line)
                            AND abs(abs(w.income_line) - abs(w.total_line))
                                <= 0.02 * greatest(abs(w.income_line), abs(w.total_line))
                            AND ((w.tag IN ('NetIncomeLoss',
                                            'ProfitLossAttributableToOwnersOfParent')
                                  AND w.value = w.income_line)
                                 OR (w.tag = 'ProfitLoss' AND w.value = w.total_line)),
                            false) AS sign_pair,
                   -- 224: of the company's other own reports giving a report's money figure's
                   -- tag, unit and period, how many give a thousandth or a millionth of it, how
                   -- many 1,000 or 1,000,000 times it (within 0.5%), and whether one agrees
                   CASE WHEN coalesce(w.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
                         AND w.unit ~ '^[A-Z]{3}$' AND w.value <> 0 THEN (
                       SELECT count(DISTINCT r.acc) FROM unnest(w.report_values,
                                                                w.report_accessions) r(val, acc)
                       WHERE r.acc <> w.accession_no
                         AND (abs(w.value) BETWEEN abs(r.val) * 995 AND abs(r.val) * 1005
                              OR abs(w.value) BETWEEN abs(r.val) * 995000
                                                  AND abs(r.val) * 1005000)) END
                       AS reports_below,
                   CASE WHEN coalesce(w.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
                         AND w.unit ~ '^[A-Z]{3}$' AND w.value <> 0 THEN (
                       SELECT count(DISTINCT r.acc) FROM unnest(w.report_values,
                                                                w.report_accessions) r(val, acc)
                       WHERE r.acc <> w.accession_no
                         AND (abs(r.val) BETWEEN abs(w.value) * 995 AND abs(w.value) * 1005
                              OR abs(r.val) BETWEEN abs(w.value) * 995000
                                                AND abs(w.value) * 1005000)) END
                       AS reports_above,
                   CASE WHEN coalesce(w.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
                         AND w.unit ~ '^[A-Z]{3}$' AND w.value <> 0 THEN EXISTS (
                       SELECT 1 FROM unnest(w.report_values, w.report_accessions) r(val, acc)
                       WHERE r.acc <> w.accession_no
                         AND abs(w.value - r.val) <= 0.005 * abs(r.val)) END
                       AS report_agrees,
                   CASE WHEN w.metric = 'net_income' AND w.unit ~ '^[A-Z]{3}$' AND w.value <> 0
                         AND w.period_start IS NOT NULL AND w.filing_eps <> 0
                         AND coalesce(w.filing_weighted, w.filing_count) > 0
                        THEN (w.filing_eps * coalesce(w.filing_weighted, w.filing_count)
                              / w.value)::float8 END AS eps_ratio,
                   -- 177 (1): where one of its figures for a period contradicts the company's
                   -- own report (any 10-K, 10-Q, 20-F or 40-F's value for the tag, unit and
                   -- period, by more than rounding), a merger statement's figures for that period
                   -- are another company's: none is read, even where nothing else gives one
                   bool_or(w.contradicts) OVER (
                       PARTITION BY w.company_id, w.accession_no, w.period_end) AS contradicted,
                   -- 222: the values the filing gives the metric, unit and period (a money
                   -- figure but revenue, not zero), and how many facts give each
                   array_agg(w.value) FILTER (WHERE w.scale_test) OVER (
                       PARTITION BY w.company_id, w.accession_no, w.metric, w.unit,
                                    w.period_start, w.period_end) AS pair_values,
                   array_agg(w.same_value) FILTER (WHERE w.scale_test) OVER (
                       PARTITION BY w.company_id, w.accession_no, w.metric, w.unit,
                                    w.period_start, w.period_end) AS pair_counts,
                   -- 198 (1): the filing gives total assets for the day: a balance sheet
                   bool_or(w.metric = 'total_assets') OVER (
                       PARTITION BY w.company_id, w.accession_no, w.period_end) AS balance_sheet,
                   -- 198 (2): an 8-K with another company's total assets, whichever day
                   bool_or(w.foreign_assets) OVER (
                       PARTITION BY w.company_id, w.accession_no) AS foreign_8k,
                   -- 214: an 8-K whose total assets lie more than 5% outside the company's own
                   -- reports' within 7 days of some day and agree with them within 7 days of none
                   bool_or(w.foreign_assets_near) OVER (
                       PARTITION BY w.company_id, w.accession_no)
                   AND NOT coalesce(bool_or(w.agreeing_assets_near) OVER (
                       PARTITION BY w.company_id, w.accession_no), false) AS alien_8k,
                   -- 215 (1): the filing's total assets for the day under a thousandth of the
                   -- company's own reports' (10-K, 10-Q, 20-F, 40-F) within 7 days of it, or of
                   -- theirs both within 200 days before and within 200 days after it, unless the
                   -- two are one figure in two scales (900-1,100 or 900,000-1,100,000 times: a
                   -- slip the checks flag): a registrant's own balance sheet from before the
                   -- business was combined into it (Jersey Mike's Subs Inc.'s $1 between the
                   -- business's 8,181M and 8,471M; HMH's $10; a SPAC's before its IPO)
                   -- one in two scales is no shell: a filing with any day's total assets a
                   -- thousandth or a millionth of another filing's is a scale question (064's
                   -- slips; Golden Sun's 2025 6-K beside its 20-F's 1,000 times as much)
                   bool_or(w.metric = 'total_assets' AND w.value >= 0
                       AND ((w.assets_near > 1000 * w.value
                             AND (w.value = 0
                                  OR NOT (w.assets_near / w.value BETWEEN 900 AND 1100
                                          OR w.assets_near / w.value BETWEEN 900000 AND 1100000)))
                            OR (w.assets_prior > 1000 * w.value AND w.assets_later > 1000 * w.value
                                AND (w.value = 0
                                     OR NOT (w.assets_prior / w.value BETWEEN 900 AND 1100
                                             OR w.assets_prior / w.value BETWEEN 900000 AND 1100000
                                             OR w.assets_later / w.value BETWEEN 900 AND 1100
                                             OR w.assets_later / w.value
                                                BETWEEN 900000 AND 1100000))))) OVER (
                       PARTITION BY w.company_id, w.accession_no, w.period_end)
                   AND NOT bool_or(coalesce(w.assets_scaled, false)) OVER (
                       PARTITION BY w.company_id, w.accession_no) AS shell_day,
                   -- 215 (1): and so for the filing's own latest balance sheet: a shell's report
                   bool_or(w.metric = 'total_assets' AND w.value >= 0
                       AND ((w.assets_near > 1000 * w.value
                             AND (w.value = 0
                                  OR NOT (w.assets_near / w.value BETWEEN 900 AND 1100
                                          OR w.assets_near / w.value BETWEEN 900000 AND 1100000)))
                            OR (w.assets_prior > 1000 * w.value AND w.assets_later > 1000 * w.value
                                AND (w.value = 0
                                     OR NOT (w.assets_prior / w.value BETWEEN 900 AND 1100
                                             OR w.assets_prior / w.value BETWEEN 900000 AND 1100000
                                             OR w.assets_later / w.value BETWEEN 900 AND 1100
                                             OR w.assets_later / w.value
                                                BETWEEN 900000 AND 1100000))))
                           AND w.period_end = w.assets_last) OVER (
                       PARTITION BY w.company_id, w.accession_no)
                   AND NOT bool_or(coalesce(w.assets_scaled, false)) OVER (
                       PARTITION BY w.company_id, w.accession_no) AS shell_report,
                   -- 215 (3): a revenue figure under a fifth of the revenue the same filing gives
                   -- the period in the unit under a tag for the whole, unless one figure in two
                   -- scales: a part tagged as the whole (GE's 2016 10-K: GE Capital's 2,866M as
                   -- Revenues beside 23,839M of sales, each quarter of 2015)
                   w.metric = 'revenue' AND w.value > 0
                   AND w.tag IN ('Revenues', 'SalesRevenueNet',
                                 'RevenueFromContractWithCustomerExcludingAssessedTax',
                                 'RevenueFromContractWithCustomerIncludingAssessedTax',
                                 'Revenue', 'RevenueFromContractsWithCustomers',
                                 'RegulatedAndUnregulatedOperatingRevenue')
                   AND w.whole_value > 5 * w.value
                   AND abs(w.whole_value / w.value - 1000) > 5
                   AND abs(w.whole_value / w.value - 1000000) > 5000 AS revenue_part,
                   -- 215 (3): and at a financial company, one under a fifth of the net interest
                   -- income the filing gives the period: its fee income, never its revenue
                   -- (FVCBankcorp's 458K of contract revenue beside 17,404K of net interest
                   -- income, Q1 2026)
                   w.metric = 'revenue' AND w.value > 0 AND w.financial
                   AND w.tag IN ('Revenues', 'SalesRevenueNet',
                                 'RevenueFromContractWithCustomerExcludingAssessedTax',
                                 'RevenueFromContractWithCustomerIncludingAssessedTax',
                                 'Revenue', 'RevenueFromContractsWithCustomers',
                                 'RegulatedAndUnregulatedOperatingRevenue')
                   AND w.interest_value > 5 * w.value
                   AND abs(w.interest_value / w.value - 1000) > 5
                   AND abs(w.interest_value / w.value - 1000000) > 5000 AS fee_part,
                   -- 198 (2): the company's own reports give some figure for the day
                   bool_or(coalesce(w.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER (
                       PARTITION BY w.company_id, w.period_end) AS own_day,
                   -- 209: a filing (not a merger statement) gives a weighted share count above
                   -- 0 for a period ending that day
                   bool_or(w.metric IN ('weighted_shares_basic', 'weighted_shares_diluted')
                           AND w.value > 0 AND coalesce(w.form, '') !~ '^(S-4|F-4)') OVER (
                       PARTITION BY w.company_id, w.period_end) AS weighted_day,
                   -- 221 (2): and every figure that filing gives for a quarter ending that day:
                   -- the year's, in another scale (its EPS and share counts equal the year's)
                   w.period_type = 'quarter'
                   AND bool_or(w.year_scaled) OVER (PARTITION BY w.company_id, w.accession_no,
                                                                 w.period_end) AS scaled_year,
                   -- 198 (3): the filing's own quarter, or the one a year before (within 7 days)
                   w.period_type = 'quarter'
                   AND (abs(w.period_end - w.filing_quarter_end) <= 7
                        OR abs(w.period_end - (w.filing_quarter_end - interval '1 year')::date)
                           <= 7) AS own_quarter
            FROM (
                SELECT w1.*,
                       -- 245 (1): and so is any filing's of the company where none of it is
                       -- negative: a filing that slipped its net income, its own period's too,
                       -- gives it beside the same unsigned EPS (Oramed's 10-K of 2015 gives fiscal
                       -- 2014's and 2015's net income as 5,696,000 and 7,232,000 beside 0.62 and
                       -- 0.67, its 10-Ks of 2014 and 2016 the losses beside the same EPS; EoCene's
                       -- 20-F of 2025 its own 2024's total as 8,000,000 beside the owners'
                       -- -7,517,000 and 8.08, its 20-F of 2023 2022's lines all negative beside 0.71)
                       w1.eps_signless AND bool_or(w1.eps_unsigned_here) OVER (
                           PARTITION BY w1.company_id) AS eps_unsigned
                FROM (
                SELECT w0.*,
                       -- 245 (1): the filing's common holders' share for the period is one some
                       -- filing gives at its size (within 0.5%) with the other sign (Kite Realty's
                       -- 10-Q of 2016 gives H1 2015's as -9,677,000, its 10-Q of 2015 9,677,000)
                       coalesce(bool_or(w0.value <> 0 AND EXISTS (
                                    SELECT 1 FROM unnest(w0.common_values) t(v)
                                    WHERE sign(t.v) = -sign(w0.value)
                                      AND abs(abs(t.v) - abs(w0.value))
                                          <= 0.005 * greatest(abs(t.v), abs(w0.value))))
                                OVER fpd0, false) AS common_twinned,
                       NOT coalesce(bool_or(w0.value < 0) FILTER (
                                        WHERE w0.metric IN ('eps_basic', 'eps_diluted'))
                                        OVER fl, false) AS eps_signless,
                       -- 245 (1): the filing's EPS is unsigned where none of it is negative and
                       -- its own period (the latest it gives net income for) has every net income
                       -- line negative beside a positive EPS: losses per share given as positive
                       -- numbers (Oramed's 10-Ks, EoCene's and SciSparc's 20-Fs). One line of the
                       -- other sign tells nothing: Banco Santander Chile's 20-F of 2024 gives its
                       -- own 2023's owners' share slipped beside a total of 593,837M and EPS 3.075
                       NOT coalesce(bool_or(w0.value < 0) FILTER (
                                        WHERE w0.metric IN ('eps_basic', 'eps_diluted'))
                                        OVER fl, false)
                       AND coalesce(bool_and(w0.income_down AND NOT w0.income_up
                                             AND w0.eps_up AND NOT w0.eps_down)
                           FILTER (WHERE w0.metric = 'net_income'
                                     AND w0.period_end = w0.income_end) OVER fl, false)
                           AS eps_unsigned_here
                FROM (
                SELECT u.*,
                       -- 245 (1): the latest period the filing gives net income for
                       max(u.period_end) FILTER (WHERE u.metric = 'net_income'
                                                   AND u.period_start IS NOT NULL) OVER (
                           PARTITION BY u.company_id, u.accession_no) AS income_end,
                       -- 221 (2): a figure of a flow for a quarter, from a filing that isn't an
                       -- annual report, 1,000 or 1,000,000 times the figure the company's annual
                       -- reports give the tag and unit for a year ending that day (Spectral
                       -- Capital's S-1 of 2026-07-20: Oct-Dec 2025 revenue 21,839,868,000, its
                       -- 2025 10-K's year 21,839,868)
                       u.additive AND u.period_type = 'quarter' AND u.value <> 0
                       AND coalesce(u.form, '') !~ '^(10-K|20-F|40-F)'
                       AND coalesce(u.value IN (
                               1000 * min(u.value) FILTER (WHERE u.period_type = 'annual'
                                   AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)') OVER te,
                               1000 * max(u.value) FILTER (WHERE u.period_type = 'annual'
                                   AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)') OVER te,
                               1000000 * min(u.value) FILTER (WHERE u.period_type = 'annual'
                                   AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)') OVER te,
                               1000000 * max(u.value) FILTER (WHERE u.period_type = 'annual'
                                   AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)') OVER te),
                           false) AS year_scaled,
                       -- 3: an annual report's figure of a flow for a quarter ending on a year's
                       -- last day that the same report gives the year (same tag, unit and value)
                       -- is the year (a share count or EPS can equal the year's)
                       u.additive AND u.period_type = 'quarter' AND u.value <> 0
                       AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)'
                       AND bool_or(u.period_type = 'annual') OVER (
                           PARTITION BY u.company_id, u.metric, u.tag, u.unit, u.accession_no,
                                        u.period_end, u.value) AS year_as_quarter,
                       coalesce(u.form, '') ~ '^(S-4|F-4)'
                       AND (u.value < min(u.value) FILTER (WHERE coalesce(u.form, '')
                                                           ~ '^(10-K|10-Q|20-F|40-F)') OVER own
                                      - greatest(0.005 * abs(min(u.value) FILTER (
                                            WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)')
                                            OVER own), 0.01)
                            OR u.value > max(u.value) FILTER (WHERE coalesce(u.form, '')
                                                              ~ '^(10-K|10-Q|20-F|40-F)') OVER own
                                         + greatest(0.005 * abs(max(u.value) FILTER (
                                               WHERE coalesce(u.form, '')
                                                     ~ '^(10-K|10-Q|20-F|40-F)') OVER own), 0.01))
                       AS contradicts,
                       -- 184: a share count of 0 where another filing (not a merger statement)
                       -- gives the tag, unit and date a count: a later filing's comparative for
                       -- a new registrant or share class (Cigna's 2016-2017, Sirius XM's 2023,
                       -- Wave Life Sciences' 2025)
                       u.metric = 'shares_outstanding' AND u.value = 0
                       AND max(u.value) FILTER (WHERE coalesce(u.form, '') !~ '^(S-4|F-4)')
                           OVER own > 0 AS nil_count,
                       -- 198 (2): an 8-K's total assets more than 5% outside the company's own
                       -- reports' values for the day
                       coalesce(u.form, '') ~ '^8-K' AND u.metric = 'total_assets'
                       AND (u.value < 0.95 * min(u.value) FILTER (
                                WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER own
                            OR u.value > 1.05 * max(u.value) FILTER (
                                WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER own)
                           AS foreign_assets,
                       -- 214: the same within 7 days of the day (a 52-53-week year ends on
                       -- another day than the company's own: Kraft Foods' 2014-12-27 in Kraft
                       -- Heinz's 8-K, Kraft Heinz's 2014-12-28), and whether it agrees there
                       coalesce(u.form, '') ~ '^8-K' AND u.metric = 'total_assets'
                       AND (u.value < 0.95 * min(u.value) FILTER (
                                WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER near
                            OR u.value > 1.05 * max(u.value) FILTER (
                                WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER near)
                           AS foreign_assets_near,
                       coalesce(u.form, '') ~ '^8-K' AND u.metric = 'total_assets'
                       AND u.value >= 0.95 * min(u.value) FILTER (
                               WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER near
                       AND u.value <= 1.05 * max(u.value) FILTER (
                               WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER near
                           AS agreeing_assets_near,
                       -- 215 (1): the largest total assets the company's own reports give
                       -- within 7 days of the day, and within 200 days before and after it
                       max(u.value) FILTER (WHERE u.metric = 'total_assets'
                                                   AND coalesce(u.form, '')
                                                       ~ '^(10-K|10-Q|20-F|40-F)')
                           OVER near AS assets_near,
                       max(u.value) FILTER (WHERE u.metric = 'total_assets'
                                                   AND coalesce(u.form, '')
                                                       ~ '^(10-K|10-Q|20-F|40-F)')
                           OVER prior200 AS assets_prior,
                       max(u.value) FILTER (WHERE u.metric = 'total_assets'
                                                   AND coalesce(u.form, '')
                                                       ~ '^(10-K|10-Q|20-F|40-F)')
                           OVER later200 AS assets_later,
                       -- 215 (1): total assets one in two scales with another filing's for the
                       -- day (within 0.5% of 1,000 or 1,000,000 times)
                       u.metric = 'total_assets' AND u.value > 0
                       AND (max(u.value) OVER day BETWEEN 995 * u.value AND 1005 * u.value
                            OR max(u.value) OVER day BETWEEN 995000 * u.value
                                                         AND 1005000 * u.value) AS assets_scaled,
                       -- 215 (1): the filing's latest balance sheet: its own
                       max(u.period_end) FILTER (WHERE u.metric = 'total_assets') OVER (
                           PARTITION BY u.company_id, u.accession_no) AS assets_last,
                       -- 215 (2): an annual report's figure of a flow or EPS for a quarter inside
                       -- a year some report gives the tag, unit and value, not ending on the
                       -- year's last day (3's): the year under a quarter's dates (LabCorp's 2016
                       -- 10-K: 2014's revenue of 6,011.6M as Q1 2014's, its 10-Q's 1,430.7M; its
                       -- 2017 10-K: 2014's net income of 511.2M, other 10-Ks' year, as Q1's),
                       -- unless a 10-Q gives the quarter the same value (Titan's restated Q2 2018
                       -- EPS of 0.06, its year's too)
                       (u.additive OR u.metric IN ('eps_basic', 'eps_diluted'))
                       AND u.period_type = 'quarter' AND u.value <> 0
                       AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)'
                       AND u.period_start >= min(u.period_start) FILTER (
                               WHERE u.period_type = 'annual') OVER yv - 7
                       AND u.period_end < max(u.period_end) FILTER (
                               WHERE u.period_type = 'annual') OVER yv - 7
                       AND NOT coalesce(bool_or(coalesce(u.form, '') ~ '^10-Q') OVER qv, false)
                           AS year_inside,
                       -- 215 (3): the largest revenue the filing gives the period in the unit
                       -- under a tag for the whole, and its net interest income (or a bank's sum
                       -- of it and noninterest income)
                       max(u.value) FILTER (WHERE u.metric = 'revenue' AND u.tag IN (
                                    'Revenues', 'SalesRevenueNet',
                                    'RevenueFromContractWithCustomerExcludingAssessedTax',
                                    'RevenueFromContractWithCustomerIncludingAssessedTax',
                                    'Revenue', 'RevenueFromContractsWithCustomers',
                                    'RegulatedAndUnregulatedOperatingRevenue'))
                           OVER fp AS whole_value,
                       max(u.value) FILTER (WHERE u.metric = 'net_interest_income'
                                               OR (u.metric = 'revenue'
                                                   AND u.tag LIKE 'Interest%+NoninterestIncome'))
                           OVER fp AS interest_value,
                       u.company_id IN (SELECT f.company_id FROM financial f) AS financial,
                       -- 222: a money figure but revenue's, not zero: one the scale test reads;
                       -- how many of the company's facts (any filing, tag or metric) give this
                       -- value for the period; for a part of the balance sheet, the largest total
                       -- assets (liabilities: the larger of the largest total liabilities and
                       -- assets) any filing gives the company within 200 days of the day (not the
                       -- day's alone: a filing in thousands tagged as dollars gives its own total
                       -- in the same scale); the largest and
                       -- smallest the metric's shorter periods from the same start give (the
                       -- year's nine months, six, three)
                       u.unit ~ '^[A-Z]{3}$' AND u.metric <> 'revenue' AND u.value <> 0
                           AS scale_test,
                       count(*) OVER sv AS same_value,
                       CASE WHEN u.period_type <> 'instant' THEN NULL
                            WHEN u.metric IN ('cash', 'cash_and_restricted_cash', 'current_assets',
                                              'inventory', 'receivables', 'short_term_investments',
                                              'loans')
                            THEN max(u.value) FILTER (WHERE u.metric = 'total_assets'
                                                        AND u.period_type = 'instant') OVER dy
                            WHEN u.metric IN ('accounts_payable', 'contract_liabilities',
                                              'contract_liabilities_current',
                                              'current_liabilities', 'deposits', 'long_term_debt',
                                              'long_term_debt_current')
                            THEN greatest(
                                max(u.value) FILTER (WHERE u.metric = 'total_liabilities'
                                                       AND u.period_type = 'instant') OVER dy,
                                max(u.value) FILTER (WHERE u.metric = 'total_assets'
                                                       AND u.period_type = 'instant') OVER dy)
                       END AS part_bound,
                       max(abs(u.value)) OVER ns AS nested_max,
                       min(abs(u.value)) OVER ns AS nested_min,
                       -- 198 (3): the filing's latest quarter: its own
                       max(u.period_end) FILTER (WHERE u.period_type = 'quarter') OVER (
                           PARTITION BY u.company_id, u.accession_no) AS filing_quarter_end,
                       -- 224: the money figures the company's own reports (10-K, 10-Q, 20-F,
                       -- 40-F) give the tag, unit and period, and the report giving each; the
                       -- report's basic EPS and weighted count for the period, and its share
                       -- count on the period's last day
                       array_agg(u.value) FILTER (
                           WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
                             AND u.unit ~ '^[A-Z]{3}$' AND u.value <> 0)
                           OVER own AS report_values,
                       array_agg(u.accession_no) FILTER (
                           WHERE coalesce(u.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
                             AND u.unit ~ '^[A-Z]{3}$' AND u.value <> 0)
                           OVER own AS report_accessions,
                       max(u.value) FILTER (WHERE u.metric = 'eps_basic') OVER fpd AS filing_eps,
                       max(u.value) FILTER (WHERE u.metric = 'weighted_shares_basic') OVER fpd
                           AS filing_weighted,
                       max(u.value) FILTER (WHERE u.metric = 'shares_outstanding'
                                              AND u.period_type = 'instant') OVER fe
                           AS filing_count,
                       -- 225: whether some filing gives the metric and period the same figure
                       -- positive
                       bool_or(u.value > 0) OVER twin AS positive_twin,
                       -- 245 (1): what the filing gives beside the figure for its period: the
                       -- signs of its EPS (basic or diluted), its net income and its common
                       -- holders' share (EPS's numerator); its pretax income, income tax, three
                       -- cash flows and change in cash, each where its tags agree (largest =
                       -- smallest); its net income lines (NetIncomeLoss, else the owners' IFRS
                       -- line; and ProfitLoss, the total); and its total assets and liabilities on
                       -- the day
                       bool_or(u.metric IN ('eps_basic', 'eps_diluted') AND u.value > 0) OVER fpd
                           AS eps_up,
                       bool_or(u.metric IN ('eps_basic', 'eps_diluted') AND u.value < 0) OVER fpd
                           AS eps_down,
                       bool_or(u.metric = 'net_income' AND u.value > 0) OVER fpd AS income_up,
                       bool_or(u.metric = 'net_income' AND u.value < 0) OVER fpd AS income_down,
                       CASE WHEN u.metric = 'net_income'
                            THEN array_agg(u.value) FILTER (WHERE u.metric = 'net_income')
                                     OVER fpd END AS income_values,
                       bool_or(u.tag = 'NetIncomeLossAvailableToCommonStockholdersBasic'
                               AND u.value > 0) OVER fpd AS common_up,
                       bool_or(u.tag = 'NetIncomeLossAvailableToCommonStockholdersBasic'
                               AND u.value < 0) OVER fpd AS common_down,
                       -- 245 (1): the common holders' shares any filing gives for the period
                       CASE WHEN u.tag = 'NetIncomeLossAvailableToCommonStockholdersBasic'
                            THEN array_agg(u.value) OVER own END AS common_values,
                       -- and whether one of the filing's net income lines is a loss
                       bool_or(u.tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent',
                                         'ProfitLoss')
                               AND u.value < 0) OVER fpd AS loss_line,
                       max(u.value) FILTER (WHERE u.metric = 'pretax_income') OVER fpd AS pretax_hi,
                       min(u.value) FILTER (WHERE u.metric = 'pretax_income') OVER fpd AS pretax_lo,
                       max(u.value) FILTER (WHERE u.metric = 'income_tax') OVER fpd AS tax_hi,
                       min(u.value) FILTER (WHERE u.metric = 'income_tax') OVER fpd AS tax_lo,
                       coalesce(max(u.value) FILTER (WHERE u.tag = 'NetIncomeLoss') OVER fpd,
                                max(u.value) FILTER (
                                    WHERE u.tag = 'ProfitLossAttributableToOwnersOfParent') OVER fpd)
                           AS income_line,
                       max(u.value) FILTER (WHERE u.tag = 'ProfitLoss') OVER fpd AS total_line,
                       coalesce(min(u.value) FILTER (WHERE u.tag = 'NetIncomeLoss') OVER fpd,
                                min(u.value) FILTER (
                                    WHERE u.tag = 'ProfitLossAttributableToOwnersOfParent') OVER fpd)
                           AS income_low,
                       min(u.value) FILTER (WHERE u.tag = 'ProfitLoss') OVER fpd AS total_low,
                       max(u.value) FILTER (WHERE u.metric = 'operating_cash_flow') OVER fpd
                           AS operating_hi,
                       min(u.value) FILTER (WHERE u.metric = 'operating_cash_flow') OVER fpd
                           AS operating_lo,
                       max(u.value) FILTER (WHERE u.metric = 'investing_cash_flow') OVER fpd
                           AS investing_hi,
                       min(u.value) FILTER (WHERE u.metric = 'investing_cash_flow') OVER fpd
                           AS investing_lo,
                       max(u.value) FILTER (WHERE u.metric = 'financing_cash_flow') OVER fpd
                           AS financing_hi,
                       min(u.value) FILTER (WHERE u.metric = 'financing_cash_flow') OVER fpd
                           AS financing_lo,
                       max(u.value) FILTER (WHERE u.metric = 'change_in_cash') OVER fpd AS change_hi,
                       min(u.value) FILTER (WHERE u.metric = 'change_in_cash') OVER fpd AS change_lo,
                       max(u.value) FILTER (WHERE u.metric = 'total_assets'
                                              AND u.period_type = 'instant') OVER fe AS assets_hi,
                       min(u.value) FILTER (WHERE u.metric = 'total_assets'
                                              AND u.period_type = 'instant') OVER fe AS assets_lo,
                       max(u.value) FILTER (WHERE u.metric = 'total_liabilities'
                                              AND u.period_type = 'instant') OVER fe
                           AS liabilities_hi,
                       min(u.value) FILTER (WHERE u.metric = 'total_liabilities'
                                              AND u.period_type = 'instant') OVER fe
                           AS liabilities_lo
                FROM gold.usable_facts(p_company_ids, p_as_of) u  -- 085
                WINDOW own AS (PARTITION BY u.company_id, u.tag, u.unit, u.period_start,
                                            u.period_end),
                       near AS (PARTITION BY u.company_id, u.metric, u.unit ORDER BY u.period_end
                                RANGE BETWEEN '7 days' PRECEDING AND '7 days' FOLLOWING),  -- 214
                       prior200 AS (PARTITION BY u.company_id, u.metric, u.unit
                                    ORDER BY u.period_end
                                    RANGE BETWEEN '200 days' PRECEDING AND '1 day' PRECEDING),
                       later200 AS (PARTITION BY u.company_id, u.metric, u.unit
                                    ORDER BY u.period_end
                                    RANGE BETWEEN '1 day' FOLLOWING AND '200 days' FOLLOWING),
                       day AS (PARTITION BY u.company_id, u.metric, u.unit, u.period_end),
                       qv AS (PARTITION BY u.company_id, u.tag, u.unit, u.period_start,
                                           u.period_end, u.value),
                       yv AS (PARTITION BY u.company_id, u.metric, u.tag, u.unit, u.value),
                       fp AS (PARTITION BY u.company_id, u.accession_no, u.period_start,
                                           u.period_end, u.unit),  -- 215
                       te AS (PARTITION BY u.company_id, u.tag, u.unit, u.period_end),  -- 221
                       sv AS (PARTITION BY u.company_id, u.unit, u.period_start, u.period_end,
                                           u.value),
                       dy AS (PARTITION BY u.company_id, u.unit ORDER BY u.period_end
                              RANGE BETWEEN '200 days' PRECEDING AND '200 days' FOLLOWING),
                       ns AS (PARTITION BY u.company_id, u.metric, u.unit, u.period_start
                              ORDER BY u.period_end
                              RANGE BETWEEN UNBOUNDED PRECEDING AND '1 day' PRECEDING),  -- 222
                       fpd AS (PARTITION BY u.company_id, u.accession_no, u.period_start,
                                            u.period_end),  -- 224
                       fe AS (PARTITION BY u.company_id, u.accession_no, u.period_end),  -- 224
                       twin AS (PARTITION BY u.company_id, u.metric, u.unit, u.period_start,
                                             u.period_end, abs(u.value))  -- 225
                ) w0
                WINDOW fl AS (PARTITION BY w0.company_id, w0.accession_no),  -- 245
                       fpd0 AS (PARTITION BY w0.company_id, w0.accession_no, w0.period_start,
                                             w0.period_end)  -- 245
                ) w1
            ) w
        ) v
        WHERE NOT v.year_as_quarter
          -- 225: nor a line that can't be negative read negative where a filing gives the
          -- period the same figure positive, or from a filing whose signs slipped so (D&A net
          -- of accretion can be negative: a bank's accretion above its depreciation)
          AND NOT coalesce(v.value < 0
                           AND v.metric IN ('cost_of_revenue', 'research_and_development', 'sga',
                                 'capex', 'depreciation_amortization',
                                 'stock_based_compensation', 'share_buybacks',
                                 'dividends_paid', 'interest_expense',
                                 'noninterest_expense')
                           AND v.tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
                           AND (v.positive_twin OR v.filing_flipped), false)
          AND NOT coalesce(v.scaled_year, false)  -- 221 (2)
          AND NOT v.nil_count  -- 184
          -- 209: nor a share count of 0 for a day some filing has shares weighted to: the plain
          -- count is an empty class's (Community West's non-voting stock, "none issued"), its
          -- shares tagged by class
          AND NOT (v.metric = 'shares_outstanding' AND v.value = 0
                   AND coalesce(v.weighted_day, false))
          AND NOT coalesce(v.contradicted, false)  -- 177 (1): only a merger statement's are
          -- 198 (2): such an 8-K's figures for a day the company's own reports give figures for
          AND NOT (coalesce(v.foreign_8k, false) AND coalesce(v.own_day, false))
          -- 214: and none of an 8-K's figures, whatever the day, where it is another company's
          -- statements wherever the company's own can be compared (Kraft Foods' in Kraft Heinz's
          -- 8-K of 2015-08-10, Former Six Flags' in Six Flags' of 2024): an acquired business's
          AND NOT coalesce(v.alien_8k, false)
          -- 215 (1): none of a shell's own report, nor any filing's figures for a day its balance
          -- sheet is a shell's (Opendoor's SPAC's 2019-12-31, $52,673 beside Opendoor's 2,231.7M)
          AND NOT coalesce(v.shell_report, false) AND NOT coalesce(v.shell_day, false)
          -- 215 (3): nor a financial company's fee income as its revenue
          AND NOT coalesce(v.fee_part, false)
          -- 215 (4): nor a figure for a period ending after its filing was filed: a filer's date
          -- or the release reader's (BrasilAgro's release of 2020-05-07 as Jul-Sep 2020's)
          AND v.period_end <= coalesce(v.filed, v.period_end)
    ),
    -- 224: the company's own reports (10-K, 10-Q, 20-F, 40-F) at least three of whose money
    -- figures are 1,000 or 1,000,000 times what two or more of its other reports give the tag, unit
    -- and period, more than agree or go the other way (up: the report's are the larger)
    scale_reports AS MATERIALIZED (
        SELECT r.company_id, r.accession_no,
               count(*) FILTER (WHERE r.reports_below > 0) >= 3 AS up
        FROM versions_raw r
        WHERE r.reports_below IS NOT NULL
        GROUP BY r.company_id, r.accession_no
        HAVING (count(*) FILTER (WHERE r.reports_below > 0) >= 3
                AND max(r.reports_below) >= 2
                AND count(*) FILTER (WHERE r.reports_below > 0)
                    > count(*) FILTER (WHERE r.report_agrees OR r.reports_above > 0))
            OR (count(*) FILTER (WHERE r.reports_above > 0) >= 3
                AND max(r.reports_above) >= 2
                AND count(*) FILTER (WHERE r.reports_above > 0)
                    > count(*) FILTER (WHERE r.report_agrees OR r.reports_below > 0))
    ),
    -- 224: the share counts on a day the own reports of such a company give (a balance sheet
    -- prints its count of shares in units more often than its weighted averages, which sit under
    -- the statements' "in thousands": Great Southern Bancorp's 10-Qs of 2020 give 14,084)
    scale_counts AS MATERIALIZED (
        SELECT DISTINCT s.company_id, s.period_end, s.value
        FROM versions_raw s
        WHERE s.metric = 'shares_outstanding' AND s.period_type = 'instant' AND s.value > 0
          AND coalesce(s.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
          AND s.company_id IN (SELECT c.company_id FROM scale_reports c)
    ),
    -- 224: such a report's net income figures, its basic EPS times its share count over each,
    -- and whether that EPS times a count on a day its own reports give within 200 days of the
    -- period's end makes the figure, within a factor of 2 (New Concept Energy's 10-Q/A for Q2
    -- 2011, in dollars, gives its weighted shares in thousands, 1,947; its 10-Ks a count of
    -- 1,946,935)
    scale_eps AS MATERIALIZED (
        SELECT n.company_id, n.accession_no, c.up, n.eps_ratio,
               n.eps_ratio BETWEEN 0.5 AND 2
               OR EXISTS (SELECT 1 FROM scale_counts s
                          WHERE s.company_id = n.company_id
                            AND s.period_end BETWEEN n.period_end - 200 AND n.period_end + 200
                            AND n.filing_eps * s.value / n.value BETWEEN 0.5 AND 2) AS consistent
        FROM scale_reports c
        JOIN versions_raw n ON n.company_id = c.company_id AND n.accession_no = c.accession_no
        WHERE n.eps_ratio IS NOT NULL
    ),
    -- 224: a report in the wrong scale: its EPS says the same of its net income for a period (a
    -- thousandth or a millionth where its figures are the larger, else 1,000 or 1,000,000 times),
    -- and for none is any share count consistent with it (header, 2)
    wrong_scale AS MATERIALIZED (
        SELECT e.company_id, e.accession_no
        FROM scale_eps e
        GROUP BY e.company_id, e.accession_no
        HAVING bool_or(CASE WHEN e.up THEN e.eps_ratio BETWEEN 0.0005 AND 0.002
                                           OR e.eps_ratio BETWEEN 0.0000005 AND 0.000002
                            ELSE e.eps_ratio BETWEEN 500 AND 2000
                                 OR e.eps_ratio BETWEEN 500000 AND 2000000 END)
           AND NOT bool_or(e.consistent)
    ),
    -- 222: of one figure a filing gives in two scales (two tags of a money metric but revenue,
    -- one period, 1,000 or 1,000,000 times apart), the slip isn't read. The slip is, for a part
    -- of the balance sheet, the one above every total the company gives within 200 days while
    -- the other isn't (Origin Investment Corp I's cash of 1,429,005,000 on total assets of 71.9M);
    -- else the one fewer of the company's facts give (any filing, tag or metric: the year again
    -- in a later report, the quarter in a 10-Q, cash again as cash and restricted cash: Nordicus
    -- Partners' 172,000 in nine beside 172 in four, its 2019 filings in thousands tagged as
    -- dollars); where as many give each, for a flow that can't be negative, the one its shorter
    -- periods from the same start all disagree with (a year 1,430 times its own nine months);
    -- else the tag the same filing slipped that way in another period. First Northern Community
    -- Bancorp's 10-K of 2026 tags D&A as 1,057,000,000 for 2024 beside 1,057,000 (its 2025 10-K
    -- and the same filing's other tag), so its 996,000,000 for 2025 beside 996,000 is the same
    -- slip; InspireMD's 10-Ks give D&A of 476,000,000 for 2025 beside depreciation of 476,000,
    -- after nine months of 333,000. Neither when both or neither look slipped: the check names
    -- the pair (tag_disagreement, rule scale).
    versions AS MATERIALIZED (
        SELECT r.*
        FROM (
            SELECT r.*,
                   bool_or(r.scale_vote = 'slip' AND r.scale_up) OVER ft AS tag_up,
                   bool_or(r.scale_vote = 'slip' AND NOT r.scale_up) OVER ft AS tag_down,
                   -- 245 (1): whether the filing gave a figure of the tag with its sign slipped,
                   -- and the end of the filing's own period (its latest duration's)
                   bool_or(r.sign_slip) OVER ft AS tag_slipped,
                   -- and whether it did for two periods or more of the figure's kind (quarter,
                   -- year to date, year, balance sheet date) ending within a year of the figure's
                   min(r.period_end) FILTER (WHERE r.sign_slip) OVER near
                       < max(r.period_end) FILTER (WHERE r.sign_slip) OVER near
                   OR min(r.period_start) FILTER (WHERE r.sign_slip) OVER near
                       < max(r.period_start) FILTER (WHERE r.sign_slip) OVER near AS table_slipped,
                   max(r.period_end) FILTER (WHERE r.period_start IS NOT NULL) OVER (
                       PARTITION BY r.company_id, r.accession_no) AS filing_end
            FROM (
                SELECT r.*,
                       abs(r.value) > abs(r.scale_partner) AS scale_up,
                       CASE WHEN r.scale_partner IS NULL THEN NULL
                            -- a part of the balance sheet larger than the company's whole
                            -- (Origin Investment Corp I's cash of 1,429,005,000 beside 1,429,005
                            -- on total assets of 71,947,756)
                            WHEN r.part_bound IS NOT NULL
                                 AND (abs(r.value) > r.part_bound)
                                     <> (abs(r.scale_partner) > r.part_bound)
                            THEN CASE WHEN abs(r.value) > r.part_bound THEN 'slip' ELSE 'kept' END
                            WHEN r.scale_partner_count > r.same_value THEN 'slip'
                            WHEN r.scale_partner_count < r.same_value THEN 'kept'
                            WHEN r.metric IN ('cost_of_revenue', 'research_and_development',
                                              'sga', 'capex', 'depreciation_amortization',
                                              'stock_based_compensation', 'share_buybacks',
                                              'dividends_paid', 'interest_expense')
                                 AND r.nested_max IS NOT NULL THEN
                                CASE WHEN r.nested_max < sqrt(abs(r.value * r.scale_partner))
                                     THEN CASE WHEN abs(r.value) > abs(r.scale_partner)
                                               THEN 'slip' ELSE 'kept' END
                                     WHEN r.nested_min > sqrt(abs(r.value * r.scale_partner))
                                     THEN CASE WHEN abs(r.value) < abs(r.scale_partner)
                                               THEN 'slip' ELSE 'kept' END
                                END
                       END AS scale_vote,
                       -- 245 (1): a figure another figure of the metric, unit and period gives at
                       -- its size (within 0.5%) with the other sign, one of them slipped: left
                       -- out where its own filing gives the other sign (Covenant's 10-K of 2013:
                       -- Q1 2011 net income 2,464,000 beside its EPS of -0.17), or where its own
                       -- filing doesn't say, some figure of the other sign has its filing's word
                       -- and none of its own sign does (Bionano's 10-K of 2019: Q3 2017's net
                       -- income 5,085,452, no EPS beside it, against its 10-Q's -5,085,452 beside
                       -- -1.74). Where both have their filings' word, the latest stands (a
                       -- restatement); where neither has, too
                       coalesce(r.sign_word IS NOT NULL
                                AND (r.sign_pair OR EXISTS (SELECT 1 FROM unnest(r.sign_values) t(v)
                                            WHERE sign(t.v) = -sign(r.value)
                                              AND abs(abs(t.v) - abs(r.value))
                                                  <= 0.005 * greatest(abs(t.v), abs(r.value))))
                                AND (r.sign_word = -1
                                     OR (EXISTS (SELECT 1 FROM unnest(r.sure_values) t(v)
                                                 WHERE sign(t.v) = -sign(r.value)
                                                   AND abs(abs(t.v) - abs(r.value))
                                                       <= 0.005 * greatest(abs(t.v),
                                                                           abs(r.value)))
                                         AND NOT EXISTS (
                                             SELECT 1 FROM unnest(r.sure_values) t(v)
                                             WHERE sign(t.v) = sign(r.value)
                                               AND abs(abs(t.v) - abs(r.value))
                                                   <= 0.005 * greatest(abs(t.v),
                                                                       abs(r.value))))),
                                false)
                       -- nor, with no word of its own, the same figure that another filing's
                       -- pair proves slipped (Santander's 20-F of 2022 gives 2021's -842,467M
                       -- beside its EPS of 4.487 and no pretax income), unless a figure of its
                       -- sign has its filing's word
                       OR coalesce(r.sign_word = 0 AND r.sign_proven
                                   AND NOT EXISTS (SELECT 1 FROM unnest(r.sure_values) t(v)
                                                   WHERE sign(t.v) = sign(r.value)
                                                     AND abs(abs(t.v) - abs(r.value))
                                                         <= 0.005 * greatest(abs(t.v),
                                                                             abs(r.value))),
                                   false) AS sign_slip
                FROM versions_raw r
            ) r
            WINDOW ft AS (PARTITION BY r.company_id, r.accession_no, r.tag),
                   near AS (PARTITION BY r.company_id, r.accession_no, r.tag, r.period_type
                            ORDER BY r.period_end
                            RANGE BETWEEN '366 days' PRECEDING AND '366 days' FOLLOWING)
        ) r
        WHERE r.scale_vote IS DISTINCT FROM 'slip'
          -- 245 (1): nor a figure of the tag from a filing that slipped its sign for another
          -- period where its own filing gives the other sign (Covenant's of 2013: Q4 2011's net
          -- income 2,245,000 beside its EPS of -0.15), or, for an earlier period than the filing's
          -- own, where it gives none and another filing gives it with the other sign (the earlier
          -- stands: Aflac's 10-K of 2012 gives 2010's quarterly tax negative, its 10-K of 2011
          -- positive) or none does but the filing slipped two periods or more of its kind within
          -- a year of it: a table slipped whole (Bionano's 10-K of 2019 gives 2017's first, second
          -- and fourth quarters positive too, which no other filing gives, beside its third and
          -- 2018's slipped). One slip says nothing of a figure no other filing contradicts (IEH's
          -- 10-K of 2024 slipped fiscal 2022's tax, not fiscal 2021's provisions). The filing's
          -- own period without its word stays: a later filing gives it again
          AND NOT r.sign_slip
          AND NOT (r.tag_slipped
                   AND coalesce(r.sign_word = -1
                                OR (r.sign_word = 0 AND r.period_end < r.filing_end
                                    AND (r.table_slipped OR r.sign_pair
                                         OR EXISTS (SELECT 1 FROM unnest(r.sign_values) t(v)
                                                    WHERE sign(t.v) = -sign(r.value)
                                                      AND abs(abs(t.v) - abs(r.value))
                                                          <= 0.005 * greatest(abs(t.v),
                                                                              abs(r.value))))),
                                false))
          -- 224: none of a report's money figures where it is in the wrong scale (its EPS and
          -- share counts stay)
          AND NOT (r.unit ~ '^[A-Z]{3}$'
                   AND EXISTS (SELECT 1 FROM wrong_scale ws
                               WHERE ws.company_id = r.company_id
                                 AND ws.accession_no = r.accession_no))
          AND NOT (r.scale_partner IS NOT NULL AND r.scale_vote IS NULL
                   AND ((r.scale_up AND coalesce(r.tag_up, false))
                        OR (NOT r.scale_up AND coalesce(r.tag_down, false))))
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
                       ORDER BY v.quarterly_year, v.merger_statement,  -- 177 (1)
                                v.filed DESC, v.accession_no DESC, v.cik)
                       AS latest_value
            FROM versions v
            WHERE v.period_type = 'annual'
        ) v
        ORDER BY v.company_id, v.metric, v.tag, v.period_start, v.period_end, v.quarterly_year,
                 v.merger_statement,  -- 177 (1)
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
                   v.merger_statement,  -- 177 (1)
                   v.equity_aside,  -- 198 (1)
                   v.revenue_part,  -- 215 (3)
                   CASE WHEN v.period_type IN ('quarter', 'ytd') THEN v.period_end - 7 END AS k,
                   NULL::text AS year_key
            FROM versions v
            UNION ALL
            -- a restating year's key has no filing day: its periods have no year's basis
            SELECT y.company_id, y.metric, y.tag, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, y.period_end,
                   to_char(y.period_end, 'YYYYMMDD') || to_char(y.period_start, 'YYYYMMDD')
                       || CASE WHEN y.restating THEN '' ELSE to_char(y.filed, 'YYYYMMDD') END
            FROM year_bases y
        ) x
    ),
    tag_latest AS (
        SELECT t.company_id, t.metric, t.tag, t.taxonomy, t.unit, t.period_start, t.period_end,
               t.period_type, t.value, t.accession_no, t.form, t.filed, t.ingested_at, t.cik,
               t.priority, t.additive, t.first_filed, t.merger_statement,  -- 177 (1)
               t.revenue_part,  -- 215 (3)
               t.basis_value, t.basis_accession,  -- 172 (1)
               -- 221: where a later filing changed the period's figure: a year-to-date figure's as
               -- first filed, a year's as its first annual report gave it, and a year's versions
               -- in order of the first day the metric gave each value, [that day, value,
               -- accession, form, filed] (the year as of a day: gold.quarterly_rows' fiscal Q4).
               -- 247: the figures other tags gave the period before this tag did come first, each
               -- with its taxonomy, tag, the last end of a year-to-date that tag gave from the
               -- year's start and the least and greatest figure it gave for it ([..., taxonomy,
               -- tag, end, least, greatest]: what a fiscal Q4 cites and pairs). Where another
               -- tag's first figure is the latest but the tag's own isn't, the tag's own (221's)
               CASE WHEN t.period_type IN ('annual', 'ytd')
                    THEN CASE WHEN coalesce(p.original, t.original_value)
                                   IS DISTINCT FROM t.latest_value
                              THEN coalesce(p.original, t.original_value)
                              WHEN t.original_value IS DISTINCT FROM t.latest_value
                              THEN t.original_value END
                    END AS original_value,
               CASE WHEN t.period_type = 'annual'
                     AND (coalesce(p.original, t.original_value) IS DISTINCT FROM t.latest_value
                          OR t.original_value IS DISTINCT FROM t.latest_value)
                    THEN coalesce(p.versions || coalesce(t.year_versions, '[]'::jsonb),
                                  t.year_versions)
                    END AS year_versions
        FROM (
            SELECT DISTINCT ON (u.company_id, u.metric, u.tag, u.period_start, u.period_end)
                   u.company_id, u.metric, u.tag, u.taxonomy, u.unit, u.period_start, u.period_end,
                   u.period_type, u.value, u.accession_no, u.form, u.filed, u.ingested_at, u.cik,
                   u.priority, u.additive, u.first_filed, u.merger_statement,  -- 177 (1)
                   u.revenue_part,  -- 215 (3)
                   -- 172 (1): what the period's filings gave by the day its year was filed, where a
                   -- later filing changed it: the year's own basis
                   CASE WHEN u.basis_value IS DISTINCT FROM u.latest_value THEN u.basis_value END
                       AS basis_value,
                   CASE WHEN u.basis_value IS DISTINCT FROM u.latest_value
                        THEN u.basis_accession END AS basis_accession,
                   u.latest_value, u.original_value, u.year_versions,  -- 221
                   u.period_versions  -- 247
            FROM (
                SELECT u.*,
                       -- 077: when the tag first gave this period (a later filing's comparative or
                       -- not); 247: under this taxonomy (an IFRS year re-presented under the
                       -- us-gaap tag of the same name is another tag's figure: Atlassian's)
                       min(u.filed) OVER kt AS first_filed,
                       -- 155: the latest filing's value, which a periodic report stating it too
                       -- cites; 172 (2): an annual report's year first
                       first_value(u.value) OVER (k ORDER BY u.quarterly_year, u.merger_statement,
                                                             u.equity_aside,  -- 198 (1)
                                                             u.filed DESC, u.accession_no DESC,
                                                             u.cik)
                           AS latest_value,  -- 177 (1): a merger statement's last
                       -- 172 (1): the latest filed by the year's day (none filed by then: the
                       -- latest)
                       first_value(u.value) OVER (k ORDER BY u.filed > u.year_filed,
                                                             u.merger_statement,  -- 177 (1)
                                                             u.filed DESC, u.accession_no DESC,
                                                             u.cik)
                           AS basis_value,
                       first_value(u.accession_no) OVER (k ORDER BY u.filed > u.year_filed,
                                                                    u.merger_statement,  -- 177 (1)
                                                                    u.filed DESC,
                                                                    u.accession_no DESC, u.cik)
                           AS basis_accession,
                       -- 221: the first filing to give the period, a year's first annual report
                       -- (247: under this taxonomy)
                       first_value(u.value) OVER (kt ORDER BY u.period_type = 'annual'
                                                             AND coalesce(u.form, '')
                                                                 !~ '^(10-K|20-F|40-F)',
                                                             u.quarterly_year, u.merger_statement,
                                                             u.equity_aside, u.filed,
                                                             u.accession_no, u.cik)
                           AS original_value,
                       jsonb_agg(jsonb_build_array(u.value_filed, u.value, u.accession_no, u.form,
                                                   u.filed))
                           FILTER (WHERE u.period_type = 'annual'
                                     AND NOT coalesce(u.quarterly_year, false)
                                     AND NOT coalesce(u.merger_statement, false)
                                     AND NOT coalesce(u.equity_aside, false))
                           OVER (kt ORDER BY u.value_filed, u.filed, u.accession_no, u.cik
                                 ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
                           AS year_versions,
                       -- 247: where this tag first gave the period after another of the metric's
                       -- tags had, every figure of the period a later tag may re-present (below),
                       -- [day its value was first given, value, accession, form, filed, taxonomy,
                       -- tag, priority, unit, the tag's last year-to-date end from the start, the
                       -- least and greatest figure the tag gave for that year-to-date]
                       CASE WHEN min(u.filed) OVER kt
                                 > min(u.filed) FILTER (WHERE u.versioned) OVER pd
                            THEN jsonb_agg(jsonb_build_array(u.value_filed, u.value,
                                                             u.accession_no, u.form, u.filed,
                                                             u.taxonomy, u.tag, u.priority,
                                                             u.unit, u.ytd_end, u.ytd_least,
                                                             u.ytd_greatest))
                                     FILTER (WHERE u.versioned) OVER pd END
                           AS period_versions
                FROM (
                    SELECT v.*,
                           -- 247: the last end of a year-to-date this tag gave from the period's
                           -- start (whether it gave a year's nine months), and the least and
                           -- greatest figure it gave for it (an array's least and greatest: the
                           -- end first, then the figure)
                           max(v.period_end) FILTER (WHERE v.versioned AND v.period_type = 'ytd')
                               OVER y AS ytd_end,
                           (min(ARRAY[date '2000-01-01' - v.period_end, v.value])
                                FILTER (WHERE v.versioned AND v.period_type = 'ytd') OVER y)[2]
                               AS ytd_least,
                           (max(ARRAY[v.period_end - date '2000-01-01', v.value])
                                FILTER (WHERE v.versioned AND v.period_type = 'ytd') OVER y)[2]
                               AS ytd_greatest
                    FROM (
                        SELECT m.*,
                               CASE WHEN length(m.next_year) = 24
                                     AND to_date(substr(m.next_year, 9, 8), 'YYYYMMDD')
                                         <= m.period_start + 7
                                    THEN to_date(substr(m.next_year, 17, 8), 'YYYYMMDD') END
                                   AS year_filed,
                               -- 221: the first day any of the metric's tags gave the period this
                               -- value (a figure re-tagged is the same figure)
                               min(m.filed) OVER (PARTITION BY m.company_id, m.metric,
                                                               m.period_start, m.period_end,
                                                               m.value) AS value_filed,
                               -- 247: a figure a later tag's year or year-to-date may re-present:
                               -- a flow's, from an XBRL filing (not a release), neither a merger
                               -- statement's (177), a quarter's or a part's under a year's dates
                               -- (172, 215) nor an equity statement's (198)
                               m.period_type IN ('annual', 'ytd') AND m.additive
                               AND m.taxonomy <> 'release'
                               AND NOT coalesce(m.quarterly_year, false)
                               AND NOT coalesce(m.merger_statement, false)
                               AND NOT coalesce(m.equity_aside, false) AS versioned
                        FROM marked m
                        WHERE m.year_key IS NULL  -- the versions
                    ) v
                    WINDOW y AS (PARTITION BY v.company_id, v.metric, v.taxonomy, v.tag,
                                              v.unit, v.period_start
                                 ORDER BY v.period_end
                                 ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
                ) u
                WINDOW k AS (PARTITION BY u.company_id, u.metric, u.tag, u.period_start,
                                          u.period_end),
                       kt AS (PARTITION BY u.company_id, u.metric, u.taxonomy, u.tag,
                                           u.period_start, u.period_end),  -- 247
                       pd AS (PARTITION BY u.company_id, u.metric, u.period_start,
                                          u.period_end)  -- 247
            ) u
            ORDER BY u.company_id, u.metric, u.tag, u.period_start, u.period_end,
                     u.quarterly_year,  -- 172 (2), 198 (3)
                     u.merger_statement,  -- 177 (1), 198 (2)
                     u.equity_aside,  -- 198 (1)
                     u.value IS DISTINCT FROM u.latest_value,
                     coalesce(u.form, '') !~ '^(10-K|10-Q|20-F|40-F)',  -- 155
                     u.filed DESC, u.accession_no DESC, u.cik
        ) t
        -- 247: a year (or year-to-date) a later filing re-presents under another of the metric's
        -- tags (or the same name in another taxonomy) is the figure the earlier filings gave under
        -- theirs: each earlier filing's figure in the tag's unit, filed before this tag first gave
        -- the period, is a first version (221's: a year's versions, its as first filed). A filing's
        -- figure: its first tag's by priority, where its tags' figures for the period are within
        -- 0.5% of each other (none where they aren't: a part beside its total, a note's line beside
        -- the statement's, 246), a year's only from an annual report or an 8-K (Nyxoah's 6-K gave
        -- 2021's share-based payments to employees, 0.8M, its 20-Fs the total, 1.3M). None where
        -- the filing this tag first gave the period in gives another tag a figure more than 0.5%
        -- away, nor from a tag any filing gives beside this one more than 0.5% away (a part or
        -- another line, never a re-presentation). Unless a filing gives the two tags alike: none
        -- under 0.2 or over 5 times the tag's own first figure (Ford's 2023 interest expense,
        -- 7,613M with Ford Credit's against 1,302M of its company debt; REGENXBIO's 2017 cost of
        -- revenue, a part of 6K against 1,709K; not change in cash, a difference of flows that a
        -- restricted cash re-presentation moves far), nor of another line of the same name (the
        -- owners' net income and the common shareholders'; revenue gross or net of taxes collected;
        -- interest expense in total, nonoperating, operating or on debt; the equity's buybacks and
        -- the common stock's: Accel Entertainment's 2019 nine months were its SPAC's net income to
        -- common shareholders). None zero, none in another scale than the tag's first or latest
        -- figure (1,000 or 1,000,000 times, within 0.5%: 222's pairs) nor of its size with the
        -- other sign (172's sign slips), nor, for net income, another side of the non-controlling
        -- interests than the tag's (240's: ProfitLoss a total; NetIncomeLoss,
        -- ProfitLossAttributableToOwnersOfParent, NetIncomeLossAvailableToCommonStockholdersBasic
        -- the owners'), nor a part of the tag ops.tag_relations declares, or the tag a part of it
        -- (Berkshire Hathaway's Depreciation, 4,683M in 2011, beside its later
        -- DepreciationDepletionAndAmortization, 5,492M). A tag without a line class (Revenues,
        -- other net income tags) matches any (Sphere's Revenues after its contract revenue)
        CROSS JOIN LATERAL (
            SELECT jsonb_agg(jsonb_build_array(f.value_filed, f.v, f.accession_no, f.form,
                                               f.filed, f.taxonomy, f.tag, f.ytd_end,
                                               f.ytd_least, f.ytd_greatest)
                             ORDER BY f.value_filed, f.filed, f.accession_no) AS versions,
                   (array_agg(f.v ORDER BY f.filed, f.accession_no)
                        FILTER (WHERE t.period_type = 'ytd'
                                   OR coalesce(f.form, '') ~ '^(10-K|20-F|40-F)'))[1] AS original
            FROM (
                SELECT e.*,
                       bool_and(e.agrees) FILTER (WHERE e.taxonomy = t.taxonomy AND e.tag = t.tag
                                                    AND e.filed = t.first_filed) OVER ()
                           AS first_agrees,
                       -- whether a filing gives this tag beside the row's, apart or alike
                       bool_or(abs(e.v - e.t_v) > 0.005 * greatest(abs(e.v), abs(e.t_v)))
                           OVER (PARTITION BY e.taxonomy, e.tag) AS apart,
                       bool_or(abs(e.v - e.t_v) <= 0.005 * greatest(abs(e.v), abs(e.t_v)))
                           OVER (PARTITION BY e.taxonomy, e.tag) AS alike,
                       max(e.line) FILTER (WHERE e.taxonomy = t.taxonomy AND e.tag = t.tag)
                           OVER () AS t_line,
                       row_number() OVER (PARTITION BY e.accession_no ORDER BY e.priority, e.tag)
                           AS n
                FROM (
                    SELECT x.value_filed, x.v, x.accession_no, x.form, x.filed, x.taxonomy,
                           x.tag, x.priority, x.ytd_end, x.ytd_least, x.ytd_greatest,
                           max(x.v) OVER a - min(x.v) OVER a
                               <= 0.005 * greatest(abs(max(x.v) OVER a), abs(min(x.v) OVER a))
                               AS agrees,
                           max(x.v) FILTER (WHERE x.taxonomy = t.taxonomy AND x.tag = t.tag)
                               OVER a AS t_v,
                           CASE t.metric
                               WHEN 'net_income'
                                   THEN CASE WHEN x.tag = 'ProfitLoss' THEN 'total'
                                             WHEN x.tag = 'NetIncomeLossAvailableToCommonStockholdersBasic'
                                             THEN 'common'
                                             WHEN x.tag IN ('NetIncomeLoss',
                                                            'ProfitLossAttributableToOwnersOfParent')
                                             THEN 'owners' END
                               WHEN 'revenue'
                                   THEN substring(x.tag FROM '(In|Ex)cludingAssessedTax$')
                               WHEN 'interest_expense'
                                   THEN CASE WHEN x.taxonomy = 'us-gaap'
                                              AND x.tag ~ '^InterestExpense(Nonoperating|Operating|Debt)?$'
                                             THEN x.tag END
                               WHEN 'share_buybacks'
                                   THEN CASE WHEN x.tag IN ('PaymentsForRepurchaseOfEquity',
                                                            'PaymentsForRepurchaseOfCommonStock')
                                             THEN x.tag END
                           END AS line
                    FROM (
                        SELECT (x.e->>0)::date AS value_filed, (x.e->>1)::numeric AS v,
                               x.e->>2 AS accession_no, x.e->>3 AS form, (x.e->>4)::date AS filed,
                               x.e->>5 AS taxonomy, x.e->>6 AS tag, (x.e->>7)::numeric AS priority,
                               (x.e->>9)::date AS ytd_end, (x.e->>10)::numeric AS ytd_least,
                               (x.e->>11)::numeric AS ytd_greatest
                        FROM jsonb_array_elements(t.period_versions) x(e)
                        WHERE t.period_versions IS NOT NULL AND x.e->>8 = t.unit
                    ) x
                    WINDOW a AS (PARTITION BY x.accession_no)
                ) e
            ) f
            WHERE f.n = 1 AND f.agrees AND coalesce(f.first_agrees, false)
              AND f.filed < t.first_filed AND f.v <> 0
              AND (t.period_type = 'ytd' OR coalesce(f.form, '') ~ '^(10-K|20-F|40-F|8-K)')
              AND NOT coalesce(f.apart, false)
              AND (coalesce(f.alike, false)
                   OR ((t.metric = 'change_in_cash'  -- a difference of flows: no size bound
                        OR abs(f.v) BETWEEN 0.2 * abs(t.original_value)
                                        AND 5 * abs(t.original_value))
                       AND coalesce(f.line = f.t_line, true)))
              AND NOT EXISTS (
                  SELECT 1
                  FROM unnest(ARRAY[t.original_value, t.latest_value]) r(x)
                  WHERE abs(f.v) BETWEEN abs(r.x) * 995 AND abs(r.x) * 1005
                     OR abs(f.v) BETWEEN abs(r.x) * 995000 AND abs(r.x) * 1005000
                     OR abs(r.x) BETWEEN abs(f.v) * 995 AND abs(f.v) * 1005
                     OR abs(r.x) BETWEEN abs(f.v) * 995000 AND abs(f.v) * 1005000
                     OR (sign(f.v) = -sign(r.x)
                         AND abs(abs(f.v) - abs(r.x)) <= 0.1 * greatest(abs(f.v), abs(r.x))))
              AND (t.metric <> 'net_income'
                   OR (f.line = 'total') IS NOT DISTINCT FROM (f.t_line = 'total'))
              AND NOT EXISTS (SELECT 1 FROM ops.tag_relations r
                              WHERE r.metric = t.metric AND r.relation = 'part'
                                AND ((r.tag = t.tag AND r.other = f.tag)
                                     OR (r.tag = f.tag AND r.other = t.tag)))
        ) p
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
    -- 198 (4): the days total equity with noncontrolling interests is more than 15% above the
    -- parent's (Interactive Brokers' 23,251M beside its own 6,215M at 2026-09-30), and the periods
    -- the common holders' share of net income is tagged for
    nci_days AS MATERIALIZED (
        SELECT t.company_id, t.period_end
        FROM tag_latest t
        WHERE t.metric = 'stockholders_equity' AND t.taxonomy = 'us-gaap'
          AND t.period_type = 'instant'
          AND t.tag IN ('StockholdersEquity',
                        'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest')
        GROUP BY t.company_id, t.period_end
        HAVING max(t.value) FILTER (WHERE t.tag = 'StockholdersEquity') > 0
           AND max(t.value) FILTER (
                   WHERE t.tag = 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest')
               > 1.15 * max(t.value) FILTER (WHERE t.tag = 'StockholdersEquity')
    ),
    common_periods AS MATERIALIZED (
        SELECT DISTINCT t.company_id, t.period_start, t.period_end
        FROM tag_latest t
        WHERE t.metric = 'net_income' AND t.taxonomy = 'us-gaap'
          AND t.tag = 'NetIncomeLossAvailableToCommonStockholdersBasic'
    ),
    -- 246 (1): a us-gaap figure an IFRS filing gives beside its own ifrs-full figure for the
    -- metric and period, at another value (neither within 0.5% of any nor one size with the other
    -- sign, 172's sign slips): a note's line tagged in the US taxonomy, never the statements'.
    -- Coca-Cola FEMSA's 20-F of 2024 tags its segment note's external revenues Revenues (2023:
    -- 236,635M; its revenue, ifrs-full RevenueFromContractsWithCustomers, 245,088M), KEPCO's
    -- 20-Fs its cash generated from operations, before interest and taxes,
    -- NetCashProvidedByUsedInOperatingActivitiesContinuingOperations (2017: 15,250,677M; net cash
    -- from operating activities 11,249,894M), ENI's of 2019 NetIncomeLoss 36M for 2016 (its loss,
    -- ifrs-full ProfitLoss, -1,457M). The tag ranks after the metric's every other tag for the
    -- period, in every filing: a us-gaap tag's priority is above every ifrs-full one's, so it read
    -- first.
    -- (the IFRS figures first, so a company filing none, every US filer, joins nothing)
    ifrs_versions AS MATERIALIZED (
        SELECT v.company_id, v.accession_no, v.metric, v.period_start, v.period_end, v.value
        FROM versions v
        WHERE v.taxonomy = 'ifrs-full'
    ),
    note_tags AS MATERIALIZED (
        SELECT DISTINCT u.company_id, u.metric, u.tag, u.period_start, u.period_end
        FROM versions u
        JOIN ifrs_versions i ON i.company_id = u.company_id AND i.accession_no = u.accession_no
                            AND i.metric = u.metric
                            AND i.period_start IS NOT DISTINCT FROM u.period_start
                            AND i.period_end = u.period_end
        WHERE u.taxonomy = 'us-gaap'
        GROUP BY u.company_id, u.metric, u.tag, u.period_start, u.period_end, u.accession_no,
                 u.value
        HAVING NOT bool_or(abs(i.value - u.value) <= 0.005 * greatest(abs(i.value), abs(u.value))
                           -- one figure in two scales (222's pairs: 064's and 222's rules)
                           OR abs(abs(i.value) * 1000 - abs(u.value)) <= 0.005 * abs(u.value)
                           OR abs(abs(u.value) * 1000 - abs(i.value)) <= 0.005 * abs(i.value)
                           OR abs(abs(i.value) * 1000000 - abs(u.value)) <= 0.005 * abs(u.value)
                           OR abs(abs(u.value) * 1000000 - abs(i.value)) <= 0.005 * abs(i.value)
                           OR (sign(i.value) = -sign(u.value)
                               AND abs(abs(i.value) - abs(u.value))
                                   <= 0.1 * greatest(abs(i.value), abs(u.value))))
    ),
    ranked AS (  -- 077: the order tags are believed in; priority, but for that rule
        SELECT t.*,
               -- 198 (4): consolidated profit where noncontrolling interests are material at the
               -- period's end and the common holders' share is tagged for it: after that share
               CASE WHEN t.taxonomy = 'us-gaap'  -- 246 (1): after every other tag
                         AND EXISTS (SELECT 1 FROM note_tags o
                                     WHERE o.company_id = t.company_id AND o.metric = t.metric
                                       AND o.tag = t.tag
                                       AND o.period_start IS NOT DISTINCT FROM t.period_start
                                       AND o.period_end = t.period_end)
                    THEN 100 + t.priority
                    WHEN t.metric = 'net_income' AND t.taxonomy = 'us-gaap' AND t.tag = 'ProfitLoss'
                         AND EXISTS (SELECT 1 FROM nci_days n
                                     WHERE n.company_id = t.company_id
                                       AND n.period_end = t.period_end)
                         AND EXISTS (SELECT 1 FROM common_periods c
                                     WHERE c.company_id = t.company_id
                                       AND c.period_start = t.period_start
                                       AND c.period_end = t.period_end)
                    THEN 5.5
                    WHEN t.metric = 'net_income' AND t.taxonomy = 'us-gaap' AND t.tag = 'ProfitLoss'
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
                                       AND p.tag = x.fallback_tag) END AS fallback_readable,
               -- 177 (2): the metric's tags in this filing for the period, for the part rule
               jsonb_object_agg(x.tag, x.value) OVER (
                   PARTITION BY x.company_id, x.metric, x.period_start, x.period_end,
                                x.accession_no) AS filing_values
        FROM weighed x
    ),
    -- 240 (2): a results release's net income on another basis than the company's year
    -- (owners' share against total) where its non-controlling interests are material: left out.
    -- The release's line: net income attributable to the owners (silver.release_figures
    -- .attributable) or a total. The year's: of the company's net income year holding the
    -- figure's end (else the nearest year; a release's own year is never one), as picked above,
    -- the side of the year's evidence pair its value is (within 0.5%), else its tag's: ProfitLoss
    -- a total, NetIncomeLoss, ProfitLossAttributableToOwnersOfParent and
    -- NetIncomeLossAvailableToCommonStockholdersBasic the owners' (income_years below).
    -- Material: one filing of the company's gives that year's net income in total and the
    -- owners' share more than 2% apart, or, where none gives such a pair for the year, its equity
    -- at the year's end so (gold.minority_shares); no evidence, nothing left out. Kept where the
    -- company's releases prove the line on the year's basis: the same line (label, attributable
    -- or not) gives twelve months within 0.5% of gold's year in a year so evidenced, and never
    -- otherwise in one (SQM's "Net Income", below its minority interest: 2025's 588.1M, the
    -- 20-F's owners' share 588,138,000). Methanex's 40-Fs give ProfitLoss alone, its releases the
    -- owners' share ("Methanex Corporation shareholders"), its equity in total and the owners' 20%
    -- apart at 2020's end: its 2020 release figures left out (Q4 read 2020's ProfitLoss less nine
    -- months of the owners' share, 4,531,000). Nothing converted or substituted.
    picked AS MATERIALIZED (  -- 240: 225's picks, as its final SELECT made them
        SELECT DISTINCT ON (x.company_id, x.metric, x.period_start, x.period_end)
               x.company_id, x.metric, x.tag, x.taxonomy, x.unit, x.period_start, x.period_end,
               x.period_type, x.value, x.accession_no, x.form, x.filed, x.ingested_at, x.cik,
               x.priority, x.additive, x.basis_value, x.basis_accession,  -- 172
               x.original_value, x.year_versions  -- 221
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
                 -- 215 (3): a part tagged as the whole that no other filing gives for the period
                 coalesce(x.revenue_part, false),
                 -- 177 (2): a figure under a fifth of a part of it (ops.tag_relations) that its own
                 -- filing gives for the period is a sub-line tagged as the whole (McDonald's 10-Qs:
                 -- DepreciationDepletionAndAmortization 111M beside the cash flow statement's
                 -- DepreciationAndAmortization 566M), unless the two are one figure in two scales;
                 -- a total of zero or less beside a positive part too (SPACs' 10-Qs: cash and
                 -- equivalents 0 beside Cash 971,702); every metric with parts is never negative
                 EXISTS (SELECT 1
                         FROM ops.tag_relations r
                         CROSS JOIN LATERAL (SELECT (x.filing_values ->> r.other)::numeric AS part) p
                         WHERE r.metric = x.metric AND r.tag = x.tag AND r.relation = 'part'
                           AND p.part > 0 AND p.part > 5 * x.value
                           AND CASE WHEN x.value > 0
                                    THEN abs(p.part / x.value - 1000) > 5
                                         AND abs(p.part / x.value - 1000000) > 5000
                                    ELSE true END),
                 x.merger_statement,  -- 177 (1): after any other filing's figure of another tag
                 x.rank, x.filed DESC, x.accession_no DESC, x.cik  -- 077: rank, not priority
    ),
    release_incomes AS MATERIALIZED (  -- 240: the release net income figures picked, their lines
        SELECT p.company_id, p.period_start, p.period_end, f.attributable,
               lower(btrim(f.label)) AS label
        FROM picked p
        JOIN silver.release_figures f
          ON f.accession_no = p.accession_no AND f.metric = 'net_income'
         AND f.period_start = p.period_start AND f.period_end = p.period_end
         AND f.section_key || '/' || f.table_no || '/' || f.row_no || '/' || f.col_no = p.tag
        WHERE p.metric = 'net_income' AND p.taxonomy = 'release'
    ),
    minority AS MATERIALIZED (  -- 240
        SELECT * FROM gold.minority_shares(ARRAY(SELECT DISTINCT r.company_id
                                                 FROM release_incomes r), p_as_of)
    ),
    income_years AS MATERIALIZED (  -- 240: those companies' net income years as picked, each with
        -- its evidence (its own net income pair, else equity at its end) and its basis: the side
        -- of that pair its figure is (within 0.5%), else its tag's (KNOT Offshore's 2017,
        -- NetIncomeLoss 68,064,000 in its later 20-Fs, is its first 20-F's ProfitLoss, the owners'
        -- 62,811,000 there)
        SELECT p.company_id, p.tag, p.period_start, p.period_end, p.priority, p.filed,
               p.accession_no, p.value,
               coalesce(i.share, (SELECT max(m.share) FROM minority m
                                  WHERE m.company_id = p.company_id AND m.kind = 'equity'
                                    AND abs(m.period_end - p.period_end) <= 7)) AS share,
               CASE WHEN i.is_total AND NOT i.is_owners THEN 'total'
                    WHEN i.is_owners AND NOT i.is_total THEN 'owners'
                    WHEN p.tag = 'ProfitLoss' THEN 'total'
                    WHEN p.tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent',
                                   'NetIncomeLossAvailableToCommonStockholdersBasic')
                         THEN 'owners' END AS basis
        FROM picked p
        CROSS JOIN LATERAL (
            SELECT max(m.share) AS share,
                   bool_or(abs(p.value - m.total) <= 0.005 * abs(m.total)) AS is_total,
                   bool_or(abs(p.value - m.owners) <= 0.005 * abs(m.owners)) AS is_owners
            FROM minority m
            WHERE m.company_id = p.company_id AND m.kind = 'net_income'
              AND abs(m.period_start - p.period_start) <= 7
              AND abs(m.period_end - p.period_end) <= 7
        ) i
        WHERE p.metric = 'net_income' AND p.taxonomy <> 'release'
          AND p.period_end - p.period_start BETWEEN 350 AND 380
          AND p.company_id IN (SELECT r.company_id FROM release_incomes r)
    ),
    proven_lines AS MATERIALIZED (  -- 240: release lines whose twelve months are gold's year
        SELECT k.company_id, lower(btrim(f.label)) AS label, f.attributable
        FROM gold.release_owners(p_company_ids, p_as_of) k  -- 253 (header, 2)
        JOIN silver.release_reads rr ON rr.accession_no = k.accession_no
        JOIN silver.release_figures f ON f.accession_no = rr.accession_no
        JOIN income_years y ON y.company_id = k.company_id
                           AND abs(y.period_end - f.period_end) <= 7 AND y.share > 0.02
        WHERE k.company_id IN (SELECT r.company_id FROM release_incomes r)
          AND f.metric = 'net_income' AND f.months = 12
          AND (p_as_of IS NULL OR rr.filed <= p_as_of)
        GROUP BY k.company_id, lower(btrim(f.label)), f.attributable
        HAVING bool_and(abs(f.value - y.value) <= 0.005 * abs(y.value))
    ),
    basis_withheld AS MATERIALIZED (  -- 240
        SELECT r.company_id, r.period_start, r.period_end
        FROM release_incomes r
        CROSS JOIN LATERAL (
            SELECT y.basis, y.share
            FROM income_years y
            WHERE y.company_id = r.company_id
            ORDER BY CASE WHEN r.period_end BETWEEN y.period_start AND y.period_end + 7 THEN 0
                          ELSE least(abs(r.period_end - y.period_end),
                                     abs(r.period_end - y.period_start)) END,
                     y.period_end DESC, y.priority, y.filed DESC, y.accession_no DESC,
                     y.period_start DESC
            LIMIT 1
        ) y
        WHERE y.basis = CASE WHEN r.attributable THEN 'total' ELSE 'owners' END
          AND y.share > 0.02
          AND NOT EXISTS (SELECT 1 FROM proven_lines l
                          WHERE l.company_id = r.company_id AND l.label = r.label
                            AND l.attributable = r.attributable)
    )
    SELECT p.*
    FROM picked p
    WHERE NOT (p.metric = 'net_income' AND p.taxonomy = 'release'  -- 240
               AND EXISTS (SELECT 1 FROM basis_withheld w
                           WHERE w.company_id = p.company_id AND w.period_start = p.period_start
                             AND w.period_end = p.period_end))
$$;

-- 4. gold.release_years: 239's body, the edits marked 253 (header, 2) -----------------------------
CREATE OR REPLACE FUNCTION gold.release_years(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS TABLE (company_id text, metric text, quarter_end date, year_end date,
               accession_no text, filed date, quarter_value numeric, quarter_scale bigint,
               quarter_named boolean, year_value numeric, year_scale bigint, year_named boolean)
LANGUAGE sql STABLE AS $$
    -- the release rows gold.usable_facts' release_read reads (the company's CIKs' releases filed
    -- by p_as_of), in any currency: a year in another currency or scale never comes within 0.5%
    -- of gold's (gold.release_basis_ratio). Each figure as silver.release_figures holds it (as
    -- printed times its scale where the table names one), with its scale and whether named; the
    -- two in one table, so in one currency.
    SELECT o.company_id, q.metric, q.period_end, y.period_end, r.accession_no, r.filed, q.value,
           q.scale, q.scale_named, y.value, y.scale, y.scale_named
    FROM gold.release_owners(p_company_ids, p_as_of) o  -- 253 (header, 2)
    JOIN silver.release_reads r ON r.accession_no = o.accession_no
    JOIN silver.release_figures q ON q.accession_no = r.accession_no AND q.months = 3
    JOIN silver.release_figures y ON y.accession_no = q.accession_no AND y.metric = q.metric
                                 AND y.months = 12 AND y.section_key = q.section_key
                                 AND y.table_no = q.table_no
                                 AND abs(y.period_end - q.period_end) <= 7
    WHERE p_as_of IS NULL OR r.filed <= p_as_of
$$;

-- 5. ops.check_financials: 251's body, the edits marked 253 (header, 2) ---------------------------
CREATE OR REPLACE FUNCTION ops.check_financials(p_company_ids text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    run bigint;
    n integer;
BEGIN
    INSERT INTO ops.quality_runs (companies)
    SELECT count(DISTINCT id) FROM unnest(p_company_ids) id
    RETURNING run_id INTO run;

    DELETE FROM ops.quality_findings
    WHERE company_id = ANY(p_company_ids) AND check_name NOT LIKE 'segment\_%';

    WITH q AS (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, m.kind,
               m.additive, g.accession_no, g.source_tag,  -- 194: the tag, for the cash pair
               g.filed,  -- 203: which of an EPS pair is the earlier filing's
               g.period_start - lag(g.period_end) OVER w AS gap,
               lag(g.value) OVER w AS prev_value,
               lag(g.value, 2) OVER w AS prev2_value,  -- 203: the newest quarter's two before
               lead(g.value) OVER w AS next_value
        FROM gold.quarterly_financials g
        JOIN silver.metrics m ON m.metric = g.metric
        WHERE g.company_id = ANY(p_company_ids)
        WINDOW w AS (PARTITION BY g.company_id, g.metric ORDER BY g.period_end)
    ),
    runs AS (  -- durations: are the three quarters before this one contiguous?
        SELECT q.*,
               count(*) FILTER (WHERE gap BETWEEN 0 AND 7) OVER (
                   PARTITION BY company_id, metric ORDER BY period_end
                   ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS contiguous_before,
               -- 196: did the quarter before this one follow its own predecessor?
               lag(gap) OVER (PARTITION BY company_id, metric ORDER BY period_end) AS prev_gap
        FROM q
        WHERE kind = 'duration'
    ),
    pairs AS (
        SELECT company_id, period_end,
               max(value) FILTER (WHERE metric = 'revenue') AS revenue,
               max(value) FILTER (WHERE metric = 'gross_profit') AS gross_profit,
               max(value) FILTER (WHERE metric = 'current_assets') AS current_assets,
               max(value) FILTER (WHERE metric = 'total_assets') AS total_assets,
               max(value) FILTER (WHERE metric = 'current_liabilities') AS current_liabilities,
               max(value) FILTER (WHERE metric = 'total_liabilities') AS total_liabilities,
               -- 191: the quarter's net income, EPS and counts, and its debt (header, 1-2)
               max(value) FILTER (WHERE metric = 'net_income') AS net_income,
               max(value) FILTER (WHERE metric = 'eps_basic') AS eps_basic,
               max(value) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted,
               max(value) FILTER (WHERE metric = 'weighted_shares_basic') AS shares_basic,
               max(value) FILTER (WHERE metric = 'weighted_shares_diluted') AS shares_diluted,
               max(value) FILTER (WHERE metric = 'long_term_debt') AS long_term_debt,
               max(value) FILTER (WHERE metric = 'long_term_debt_current')
                   AS long_term_debt_current,
               -- 194: cash, and cash with restricted cash, each one's filing, and the total's tag
               max(value) FILTER (WHERE metric = 'cash') AS cash,
               max(accession_no) FILTER (WHERE metric = 'cash') AS cash_accession,
               max(value) FILTER (WHERE metric = 'cash_and_restricted_cash') AS cash_restricted,
               max(accession_no) FILTER (WHERE metric = 'cash_and_restricted_cash')
                   AS cash_restricted_accession,
               max(source_tag) FILTER (WHERE metric = 'cash_and_restricted_cash')
                   AS cash_restricted_tag,
               -- 195: shares outstanding at the quarter's end, and the filing of each figure
               max(value) FILTER (WHERE metric = 'shares_outstanding') AS shares_outstanding,
               max(accession_no) FILTER (WHERE metric = 'shares_outstanding')
                   AS shares_outstanding_accession,
               max(accession_no) FILTER (WHERE metric = 'eps_basic') AS eps_basic_accession,
               max(accession_no) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted_accession,
               -- 203: each EPS figure's filing date, and gross profit's identity in one filing
               max(filed) FILTER (WHERE metric = 'eps_basic') AS eps_basic_filed,
               max(filed) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted_filed,
               max(value) FILTER (WHERE metric = 'cost_of_revenue') AS cost_of_revenue,
               max(accession_no) FILTER (WHERE metric = 'revenue') AS revenue_accession,
               max(accession_no) FILTER (WHERE metric = 'cost_of_revenue')
                   AS cost_of_revenue_accession,
               max(accession_no) FILTER (WHERE metric = 'gross_profit') AS gross_profit_accession,
               -- 253: net income's and the weighted counts' filings
               max(accession_no) FILTER (WHERE metric = 'net_income') AS net_income_accession,
               max(accession_no) FILTER (WHERE metric = 'weighted_shares_basic')
                   AS shares_basic_accession,
               max(accession_no) FILTER (WHERE metric = 'weighted_shares_diluted')
                   AS shares_diluted_accession,
               -- 254: operating income and its filing
               max(value) FILTER (WHERE metric = 'operating_income') AS operating_income,
               max(accession_no) FILTER (WHERE metric = 'operating_income')
                   AS operating_income_accession
        FROM q
        GROUP BY company_id, period_end
    ),
    -- 072: what gold believes, once: the annual comparison and the tag check read it
    best AS MATERIALIZED (
        SELECT * FROM gold.best_facts(p_company_ids)
    ),
    -- 239 (3): the fiscal Q4s gold.quarterly_rows leaves out because a release of the company's
    -- proves their nine months on another basis than the year, found as it finds them: the same
    -- release tables (gold.release_years) and rule (gold.release_basis_ratio) over the year it
    -- subtracts from (221's version of best's year) less the year-to-date before it, or, where
    -- there is none, the year (its one pick per end) less the three quarters gold serves (172's
    -- path); with its tests, so a quarter another rule leaves out (one that can't be negative, a
    -- year and nine months of opposite signs) is never named here
    basis_releases AS MATERIALIZED (
        SELECT * FROM gold.release_years(p_company_ids)
    ),
    basis_flows AS MATERIALIZED (  -- quarterly_rows' year_to_date at the companies with one
        SELECT b.company_id, b.metric, b.period_start, b.period_end, b.period_type, b.additive,
               b.value, b.taxonomy, b.tag, b.accession_no, b.year_versions,
               lag(b.period_end) OVER w AS prev_end,
               lag(b.taxonomy) OVER w AS prev_taxonomy,
               coalesce(lag(b.basis_value) OVER w, lag(b.value) OVER w) AS prior,
               coalesce(lag(b.basis_accession) OVER w, lag(b.accession_no) OVER w)
                   AS prior_accession,
               lag(b.basis_value) OVER w AS prev_basis_value,
               lag(b.original_value) OVER w AS prev_original_value,
               lag(b.filed) OVER w AS prev_filed
        FROM best b
        WHERE b.period_type <> 'instant'
          AND b.company_id IN (SELECT r.company_id FROM basis_releases r)
        WINDOW w AS (PARTITION BY b.company_id, b.metric, b.period_start ORDER BY b.period_end)
    ),
    basis_ytd AS MATERIALIZED (  -- its derived path: the year less the year-to-date before it
        SELECT t.company_id, t.metric, t.prev_end + 1 AS period_start, t.period_end,
               coalesce(y.value, t.value) AS year_value, t.prior AS nine,
               t.prior_accession AS nine_accession,
               coalesce(t.prev_taxonomy = 'release', false) AS from_release,
               coalesce(y.source_tag, t.taxonomy || ':' || t.tag) AS tag,  -- 247
               coalesce(y.accession_no, t.accession_no) AS annual_accession, 'ytd' AS path
        FROM basis_flows t
        CROSS JOIN LATERAL (
            SELECT t.metric IN ('revenue', 'cost_of_revenue', 'research_and_development', 'sga',
                                'capex', 'depreciation_amortization', 'stock_based_compensation',
                                'share_buybacks', 'dividends_paid', 'interest_expense',
                                'noninterest_expense') AS never_negative
        ) p
        LEFT JOIN LATERAL (  -- 221's version of the year, as quarterly_rows picks it
            SELECT (v.e->>1)::numeric AS value, v.e->>2 AS accession_no,
                   (v.e->>5) || ':' || (v.e->>6) AS source_tag  -- 247: another tag's version
            FROM jsonb_array_elements(t.year_versions) WITH ORDINALITY v(e, i)
            WHERE t.prev_basis_value IS NULL
              -- 247: as gold.quarterly_candidates: on 172's path the year first filed on or
              -- after the nine months' last day
              AND (t.prev_original_value IS NULL OR (v.e->>4)::date >= t.prev_filed)
              -- another tag's year only with nine months that tag gave, agreeing (a release's: any)
              AND ((v.e->>6) IS NULL OR coalesce(t.prev_taxonomy = 'release', false)
                   OR ((v.e->>7)::date >= t.prev_end - 7
                       AND (abs((v.e->>8)::numeric - t.prior) <= 0.005 * abs(t.prior)
                            OR abs((v.e->>9)::numeric - t.prior) <= 0.005 * abs(t.prior))))
              AND (v.e->>1)::numeric NOT IN (0, -t.value)
              AND NOT (p.never_negative AND (v.e->>1)::numeric - t.prior < 0
                       AND t.value - t.prior >= 0)
            -- 247: of nine months a filing changed, the first filed on or after their last day
            ORDER BY CASE WHEN t.prev_original_value IS NOT NULL THEN (v.e->>4)::date END,
                     CASE WHEN (v.e->>0)::date <= t.prev_filed THEN (v.e->>0)::date END
                         DESC NULLS LAST,
                     (v.e->>3) !~ '^(10-K|20-F|40-F)', v.i
            LIMIT 1
        ) y ON y.value <> t.value
        WHERE t.period_type = 'annual' AND t.additive
          AND t.period_end - t.prev_end BETWEEN 80 AND 120
          -- quarterly_rows' tests: none that can't be negative below zero, none from a year and
          -- nine months of opposite signs
          AND NOT (coalesce(y.value, t.value) - t.prior < 0 AND p.never_negative)
          AND NOT coalesce(p.never_negative AND t.metric <> 'stock_based_compensation'
                           AND t.tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
                           AND sign(coalesce(y.value, t.value)) * sign(t.prior) < 0, false)
    ),
    basis_q4s AS MATERIALIZED (  -- the fiscal Q4s quarterly_rows derives there
        SELECT * FROM basis_ytd
        UNION ALL
        -- 172's, where the derived path has none: the year (its one pick per end) less the three
        -- quarters of the series gold serves (not a computed gross profit) from the year's start,
        -- the last 80-120 days before its end, with q4_rows' tests
        SELECT y.company_id, y.metric, max(s.period_end) + 1, y.period_end, y.value,
               sum(s.value), (array_agg(s.accession_no ORDER BY s.period_end DESC))[1],
               bool_and(s.source_tag LIKE 'release:%'), y.taxonomy || ':' || y.tag,
               y.accession_no, 'quarters'
        FROM (
            SELECT DISTINCT ON (b.company_id, b.metric, b.period_end) b.*
            FROM best b
            WHERE b.period_type = 'annual' AND b.additive
              AND b.company_id IN (SELECT r.company_id FROM basis_releases r)
            ORDER BY b.company_id, b.metric, b.period_end, b.priority, b.filed DESC,
                     b.accession_no DESC, b.period_start DESC
        ) y
        JOIN gold.quarterly_financials s
          ON s.company_id = y.company_id AND s.metric = y.metric
         AND s.period_end > y.period_start AND s.period_end <= y.period_end - 80
         AND s.period_start >= y.period_start - 7 AND s.source_tag NOT LIKE 'derived:%'
        WHERE NOT EXISTS (SELECT 1 FROM basis_ytd t
                          WHERE t.company_id = y.company_id AND t.metric = y.metric
                            AND t.period_end = y.period_end)
          -- nothing of the series in the quarter's 80 days
          AND NOT EXISTS (SELECT 1 FROM gold.quarterly_financials l
                          WHERE l.company_id = y.company_id AND l.metric = y.metric
                            AND l.period_start IS NOT NULL AND l.source_tag NOT LIKE 'derived:%'
                            AND l.period_end BETWEEN y.period_end - 79 AND y.period_end + 7)
        GROUP BY y.company_id, y.metric, y.period_start, y.period_end, y.value, y.unit,
                 y.taxonomy, y.tag, y.accession_no
        HAVING count(*) = 3 AND y.period_end - max(s.period_end) BETWEEN 80 AND 120
           AND min(s.period_start) <= y.period_start + 7
           AND sum(s.period_end - s.period_start + 1)
               >= max(s.period_end) - min(s.period_start) + 1 - 7
           AND count(DISTINCT s.unit) = 1 AND min(s.unit) = y.unit
           AND NOT (y.value - sum(s.value) < 0 AND y.metric IN (
                   'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
                   'depreciation_amortization', 'stock_based_compensation', 'share_buybacks',
                   'dividends_paid', 'interest_expense', 'noninterest_expense'))
           AND NOT coalesce(y.metric IN (
                   'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
                   'depreciation_amortization', 'share_buybacks', 'dividends_paid',
                   'interest_expense', 'noninterest_expense')
                   AND y.tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
                   AND ((y.value > 0 AND min(s.value) < 0)
                        OR (y.value < 0 AND max(s.value) > 0)), false)
    ),
    -- 244: or the year changed after the release (gold.release_year_change), which proves the
    -- metric's own quarter only (spreads: 239's test fired; a release that fires it first)
    basis_fired AS MATERIALIZED (  -- each metric's Q4 a release's table proves, its ratio
        SELECT DISTINCT ON (c.company_id, c.metric, c.period_end, c.nine_accession)
               c.company_id, c.metric, c.period_end, c.nine_accession, c.path,
               CASE WHEN abs(x.ratio - 1) > 0.02 THEN x.ratio END AS ratio,
               CASE WHEN abs(x.change) > 0.02 THEN x.change END AS change,
               coalesce(abs(x.ratio - 1) > 0.02, false) AS spreads,
               x.accession_no AS release_accession
        FROM basis_q4s c
        CROSS JOIN LATERAL (
            SELECT r.accession_no, r.filed,
                   gold.release_basis_ratio(c.year_value, c.nine, r.year_value, r.year_scale,
                                            r.year_named, r.quarter_value, r.quarter_scale,
                                            r.quarter_named) AS ratio,
                   gold.release_year_change(c.year_value, c.nine, r.year_value, r.year_scale,
                                            r.year_named, r.quarter_value, r.quarter_scale,
                                            r.quarter_named) AS change
            FROM basis_releases r
            WHERE r.company_id = c.company_id AND r.metric = c.metric
              AND abs(r.quarter_end - c.period_end) <= 7 AND abs(r.year_end - c.period_end) <= 7
        ) x
        WHERE c.from_release AND (abs(x.ratio - 1) > 0.02 OR abs(x.change) > 0.02)
        ORDER BY c.company_id, c.metric, c.period_end, c.nine_accession,
                 coalesce(abs(x.ratio - 1) > 0.02, false) DESC, x.filed, x.accession_no
    ),
    -- each such Q4 gold doesn't serve, and every other metric's of the company-year whose nine
    -- months are the same release's and of which no release table gives a year and fourth
    -- quarter (a derived path's by a derived path's only, as quarterly_rows): one finding, the
    -- metric's own ratio where it has one
    basis_gaps AS MATERIALIZED (
        SELECT DISTINCT ON (c.company_id, c.metric, c.period_end)
               c.company_id, c.metric, c.period_start, c.period_end, c.tag, c.annual_accession,
               f.metric AS basis_metric, f.ratio, f.change, f.release_accession
        FROM basis_q4s c
        JOIN basis_fired f ON f.company_id = c.company_id AND f.period_end = c.period_end
                          AND f.nine_accession = c.nine_accession
                          AND (c.path = 'quarters' OR f.path = 'ytd')
        WHERE (f.metric = c.metric
               OR (f.spreads  -- 244
                   AND NOT EXISTS (SELECT 1 FROM basis_releases r
                                   WHERE r.company_id = c.company_id AND r.metric = c.metric
                                     AND abs(r.quarter_end - c.period_end) <= 7
                                     AND abs(r.year_end - c.period_end) <= 7)))
          AND NOT EXISTS (SELECT 1 FROM gold.quarterly_financials g
                          WHERE g.company_id = c.company_id AND g.metric = c.metric
                            AND g.period_end BETWEEN c.period_end - 7 AND c.period_end + 7)
        ORDER BY c.company_id, c.metric, c.period_end, f.metric = c.metric DESC,
                 f.metric = 'revenue' DESC, f.metric, c.period_start DESC
    ),
    -- 240 (3): the release net income figures gold.best_facts leaves out because they are on
    -- another basis than the company's year and its non-controlling interests are material, found
    -- as it finds them: gold.usable_facts' release net income rows at the companies with one (none
    -- for a period ending after its release: 215, best_facts' rule) that best doesn't serve, their
    -- lines, the year best picks holding each (else the nearest), the evidence
    -- (gold.minority_shares), the lines the releases prove on the year's basis
    income_releases AS MATERIALIZED (
        SELECT u.company_id, u.period_start, u.period_end, u.accession_no, u.filed,
               f.attributable, f.months, lower(btrim(f.label)) AS label
        FROM gold.usable_facts(ARRAY(SELECT DISTINCT k.company_id  -- 253 (header, 2)
                                     FROM gold.release_owners(p_company_ids) k
                                     JOIN silver.release_figures g
                                       ON g.accession_no = k.accession_no
                                      AND g.metric = 'net_income'), NULL) u
        JOIN silver.release_figures f
          ON f.accession_no = u.accession_no AND f.metric = 'net_income'
         AND f.period_start = u.period_start AND f.period_end = u.period_end
         AND f.section_key || '/' || f.table_no || '/' || f.row_no || '/' || f.col_no = u.tag
        WHERE u.metric = 'net_income' AND u.taxonomy = 'release' AND u.period_end <= u.filed
          AND NOT EXISTS (SELECT 1 FROM best b
                          WHERE b.company_id = u.company_id AND b.metric = 'net_income'
                            AND b.period_start = u.period_start AND b.period_end = u.period_end)
    ),
    income_minority AS MATERIALIZED (
        SELECT * FROM gold.minority_shares(ARRAY(SELECT DISTINCT r.company_id
                                                 FROM income_releases r))
    ),
    income_years AS MATERIALIZED (
        SELECT y.company_id, y.taxonomy, y.tag, y.period_start, y.period_end, y.priority,
               y.filed, y.accession_no, y.value, coalesce(i.share, q.share) AS share,
               CASE WHEN i.share IS NOT NULL THEN 'net_income' ELSE 'equity' END AS kind,
               CASE WHEN i.is_total AND NOT i.is_owners THEN 'total'
                    WHEN i.is_owners AND NOT i.is_total THEN 'owners'
                    WHEN y.tag = 'ProfitLoss' THEN 'total'
                    WHEN y.tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent',
                                   'NetIncomeLossAvailableToCommonStockholdersBasic')
                         THEN 'owners' END AS basis
        FROM best y
        CROSS JOIN LATERAL (SELECT max(m.share) AS share,
                                   bool_or(abs(y.value - m.total) <= 0.005 * abs(m.total))
                                       AS is_total,
                                   bool_or(abs(y.value - m.owners) <= 0.005 * abs(m.owners))
                                       AS is_owners
                            FROM income_minority m
                            WHERE m.company_id = y.company_id AND m.kind = 'net_income'
                              AND abs(m.period_start - y.period_start) <= 7
                              AND abs(m.period_end - y.period_end) <= 7) i
        CROSS JOIN LATERAL (SELECT max(m.share) AS share FROM income_minority m
                            WHERE m.company_id = y.company_id AND m.kind = 'equity'
                              AND abs(m.period_end - y.period_end) <= 7) q
        WHERE y.metric = 'net_income' AND y.taxonomy <> 'release'
          AND y.period_end - y.period_start BETWEEN 350 AND 380
          AND y.company_id IN (SELECT r.company_id FROM income_releases r)
    ),
    income_proven AS MATERIALIZED (
        SELECT k.company_id, lower(btrim(f.label)) AS label, f.attributable
        FROM gold.release_owners(p_company_ids) k  -- 253 (header, 2)
        JOIN silver.release_figures f ON f.accession_no = k.accession_no
        JOIN income_years y ON y.company_id = k.company_id
                           AND abs(y.period_end - f.period_end) <= 7 AND y.share > 0.02
        WHERE k.company_id IN (SELECT r.company_id FROM income_releases r)
          AND f.metric = 'net_income' AND f.months = 12
        GROUP BY k.company_id, lower(btrim(f.label)), f.attributable
        HAVING bool_and(abs(f.value - y.value) <= 0.005 * abs(y.value))
    ),
    income_withheld AS MATERIALIZED (
        SELECT r.company_id, r.period_start, r.period_end, r.accession_no, r.filed,
               r.attributable, r.months, y.taxonomy || ':' || y.tag AS tag,
               y.accession_no AS annual_accession, y.kind, y.share
        FROM income_releases r
        CROSS JOIN LATERAL (
            SELECT y.taxonomy, y.tag, y.accession_no, y.kind, y.share, y.basis
            FROM income_years y
            WHERE y.company_id = r.company_id
            ORDER BY CASE WHEN r.period_end BETWEEN y.period_start AND y.period_end + 7 THEN 0
                          ELSE least(abs(r.period_end - y.period_end),
                                     abs(r.period_end - y.period_start)) END,
                     y.period_end DESC, y.priority, y.filed DESC, y.accession_no DESC,
                     y.period_start DESC
            LIMIT 1
        ) y
        WHERE y.basis = CASE WHEN r.attributable THEN 'total' ELSE 'owners' END
          AND y.share > 0.02
          AND NOT EXISTS (SELECT 1 FROM income_proven l
                          WHERE l.company_id = r.company_id AND l.label = r.label
                            AND l.attributable = r.attributable)
    ),
    -- one finding per period end the figures left out end on (the shortest's start, the latest
    -- release's), and one per quarter gold doesn't serve that was a longer figure best keeps less
    -- one of them: a fiscal Q4 the year less nine months, a Q2 the half-year less a first quarter
    -- (a figure starting with the longer one, ending 80-120 days before it), or 172's fiscal Q4
    -- the year less its three quarters, one of them left out and the other two served or left out
    income_gaps AS MATERIALIZED (
        SELECT w.company_id, max(w.period_start) AS missing_from, w.period_end AS missing_to,
               (array_agg(w.accession_no ORDER BY w.filed DESC, w.accession_no DESC))[1]
                   AS accession_no,
               array_agg(DISTINCT w.months) AS months,
               (array_agg(w.attributable ORDER BY w.months))[1] AS attributable,
               (array_agg(w.tag ORDER BY w.months))[1] AS tag,
               (array_agg(w.annual_accession ORDER BY w.months))[1] AS annual_accession,
               (array_agg(w.kind ORDER BY w.months))[1] AS kind,
               (array_agg(w.share ORDER BY w.months))[1] AS share,
               NULL::integer AS of_months
        FROM income_withheld w
        GROUP BY w.company_id, w.period_end
        UNION ALL
        (SELECT DISTINCT ON (y.company_id, y.period_end)
                y.company_id, greatest(w.period_end, s.last_end) + 1, y.period_end, w.accession_no,
                ARRAY[w.months], w.attributable, y.taxonomy || ':' || y.tag, y.accession_no,
                w.kind, w.share, round((y.period_end - y.period_start) / 30.4)::integer
         FROM best y
         JOIN income_withheld w
           ON w.company_id = y.company_id AND w.period_start >= y.period_start - 7
          AND w.period_end <= y.period_end - 80
         CROSS JOIN LATERAL (  -- the year's other quarters: served, or left out too
             SELECT count(DISTINCT q.period_end) AS n, max(q.period_end) AS last_end
             FROM (SELECT g.period_start, g.period_end FROM gold.quarterly_financials g
                   WHERE g.company_id = y.company_id AND g.metric = 'net_income'
                   UNION ALL
                   SELECT o.period_start, o.period_end FROM income_withheld o
                   WHERE o.company_id = y.company_id AND o.months = 3) q
             WHERE q.period_start >= y.period_start - 7 AND q.period_end <= y.period_end - 80
               AND abs(q.period_end - w.period_end) > 7
         ) s
         WHERE y.metric = 'net_income' AND y.period_end - y.period_start BETWEEN 170 AND 380
           AND ((w.period_start <= y.period_start + 7
                 AND y.period_end - w.period_end BETWEEN 80 AND 120)
                OR (y.period_end - y.period_start BETWEEN 350 AND 380
                    AND w.period_end - w.period_start BETWEEN 80 AND 100 AND s.n = 2
                    AND y.period_end - greatest(w.period_end, s.last_end) BETWEEN 80 AND 120))
           AND NOT EXISTS (SELECT 1 FROM gold.quarterly_financials g
                           WHERE g.company_id = y.company_id AND g.metric = 'net_income'
                             AND g.period_end BETWEEN y.period_end - 7 AND y.period_end + 7)
         ORDER BY y.company_id, y.period_end, y.period_end - y.period_start DESC,
                  w.months DESC, w.filed DESC, w.accession_no DESC)
    ),
    -- 245 (2): the periods gold.best_facts leaves out for their sign: a figure with a twin of the
    -- other sign at its size its own filing's word goes against, or one from a filing that slipped
    -- the tag's sign for another period. The words are best's alone; the figures are its own
    -- input, gold.usable_facts' (a loss's basic EPS as its diluted too), of the rule's metrics
    -- (none from a results release, none zero, none an annual report's quarter it gives as its
    -- year: best's input drops it, Powerfleet's Q4 2019) at the companies whose silver facts give
    -- one a figure of the other sign at its size (a superset: any tag, EPS basic and diluted as
    -- one, within 2%), each with whether its period gives such a twin (within 0.5%; an owners'
    -- line and the total of one filing within 2%, rule c's pair). The filings and tags that gave a
    -- twinned figure best reads with the other sign or not at all slipped there (best's own
    -- exclusion as far as the check can see it: it never sees a word); the periods best has
    -- nothing for where a figure has a twin or comes from such a filing and tag are the holes.
    -- Where gold serves nothing for the period: the latest figure's filing and tag, how many
    -- figures, whether they give both signs
    sign_cos AS MATERIALIZED (
        SELECT DISTINCT x.company_id
        FROM (
            SELECT k.company_id, f.unit, f.period_start, f.period_end,
                   CASE WHEN t.metric = 'eps_diluted' THEN 'eps_basic' ELSE t.metric END AS metric,
                   array_agg(f.value) FILTER (WHERE f.value > 0) AS ups,
                   array_agg(f.value) FILTER (WHERE f.value < 0) AS downs
            FROM silver.company_ciks k
            JOIN silver.financial_facts f ON f.cik = k.cik
            JOIN silver.metric_tags t ON t.taxonomy = f.taxonomy AND t.tag = f.tag
            WHERE k.company_id = ANY(p_company_ids) AND f.value <> 0
              AND t.metric IN ('net_income', 'eps_basic', 'eps_diluted', 'pretax_income',
                                   'income_tax', 'operating_cash_flow', 'investing_cash_flow',
                                   'financing_cash_flow', 'change_in_cash', 'stockholders_equity')
            GROUP BY 1, 2, 3, 4, 5
        ) x
        WHERE EXISTS (SELECT 1 FROM unnest(x.ups) p(v), unnest(x.downs) n(v)
                      WHERE p.v + n.v BETWEEN -0.02 * greatest(p.v, -n.v)
                                          AND 0.02 * greatest(p.v, -n.v))
    ),
    sign_facts AS MATERIALIZED (
        SELECT u.company_id, u.metric, u.period_start, u.period_end, u.value, u.accession_no,
               u.filed, u.tag, u.taxonomy || ':' || u.tag AS tag_name,
               EXISTS (SELECT 1 FROM unnest(u.period_values) t(v)
                       WHERE sign(t.v) = -sign(u.value)
                         AND abs(abs(t.v) - abs(u.value))
                             <= 0.005 * greatest(abs(t.v), abs(u.value)))
               OR (u.metric = 'net_income'
                   AND EXISTS (SELECT 1
                               FROM unnest(CASE WHEN u.tag = 'ProfitLoss' THEN u.owners_values
                                                WHEN u.tag IN ('NetIncomeLoss',
                                                       'ProfitLossAttributableToOwnersOfParent')
                                                THEN u.total_values END) t(v)
                               WHERE sign(t.v) = -sign(u.value)
                                 AND abs(abs(t.v) - abs(u.value))
                                     <= 0.02 * greatest(abs(t.v), abs(u.value)))) AS twinned
        FROM (
            SELECT u.*,
                   array_agg(u.value) OVER (PARTITION BY u.company_id, u.metric, u.unit,
                                                         u.period_start, u.period_end)
                       AS period_values,
                   array_agg(u.value) FILTER (WHERE u.tag IN (
                       'NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent')) OVER fp
                       AS owners_values,
                   array_agg(u.value) FILTER (WHERE u.tag = 'ProfitLoss') OVER fp AS total_values
            FROM (
                -- best's input: an annual report's quarter that the report gives as the year
                -- (same tag, unit, end and value) is the year, and best never reads it
                SELECT u.*,
                       u.additive AND u.period_type = 'quarter' AND u.value <> 0
                       AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)'
                       AND bool_or(u.period_type = 'annual') OVER (
                           PARTITION BY u.company_id, u.metric, u.tag, u.unit, u.accession_no,
                                        u.period_end, u.value) AS year_as_quarter
                FROM gold.usable_facts(ARRAY(SELECT c.company_id FROM sign_cos c), NULL) u
            ) u
            WHERE u.metric IN ('net_income', 'eps_basic', 'eps_diluted', 'pretax_income',
                                   'income_tax', 'operating_cash_flow', 'investing_cash_flow',
                                   'financing_cash_flow', 'change_in_cash', 'stockholders_equity')
              AND u.taxonomy <> 'release' AND u.value <> 0 AND NOT u.year_as_quarter
            WINDOW fp AS (PARTITION BY u.company_id, u.accession_no, u.metric, u.unit,
                                       u.period_start, u.period_end)
        ) u
    ),
    sign_holes AS MATERIALIZED (
        SELECT DISTINCT s.company_id, s.metric, s.period_start, s.period_end
        FROM sign_facts s
        WHERE (s.twinned
               OR (s.company_id, s.accession_no, s.tag) IN (
                      SELECT o.company_id, o.accession_no, o.tag FROM sign_facts o
                      WHERE o.twinned
                        AND NOT EXISTS (SELECT 1 FROM best b
                                        WHERE b.company_id = o.company_id
                                          AND b.metric = o.metric
                                          AND coalesce(b.period_start, '-infinity')
                                              = coalesce(o.period_start, '-infinity')
                                          AND b.period_end = o.period_end
                                          AND sign(b.value) = sign(o.value))))
          AND NOT EXISTS (SELECT 1 FROM best b
                          WHERE b.company_id = s.company_id AND b.metric = s.metric
                            AND coalesce(b.period_start, '-infinity')
                                = coalesce(s.period_start, '-infinity')
                            AND b.period_end = s.period_end)
    ),
    sign_gaps AS MATERIALIZED (
        SELECT DISTINCT ON (s.company_id, s.metric, s.period_start, s.period_end)
               s.company_id, s.metric, s.period_start, s.period_end, s.accession_no,
               s.tag_name AS tag, count(*) OVER p AS figures, bool_or(s.twinned) OVER p AS twinned
        FROM sign_facts s
        WHERE EXISTS (SELECT 1 FROM sign_holes h
                      WHERE h.company_id = s.company_id AND h.metric = s.metric
                        AND coalesce(h.period_start, '-infinity')
                            = coalesce(s.period_start, '-infinity')
                        AND h.period_end = s.period_end)
          -- a period gold serves all the same isn't named: a quarter or a balance sheet date
          -- gold.quarterly_financials holds (a fiscal Q4 the year less nine months: Covenant's
          -- 2011), a year its TTM (derived_financials holds no EPS TTM: per share is derived at
          -- read time, so an EPS year is always named); a half-year or nine months is never
          -- served itself (a quarter it costs is 196's contiguity gap)
          AND CASE WHEN s.period_start IS NULL OR s.period_end - s.period_start <= 100
                   THEN NOT EXISTS (SELECT 1 FROM gold.quarterly_financials g
                                    WHERE g.company_id = s.company_id AND g.metric = s.metric
                                      AND abs(g.period_end - s.period_end) <= 7)
                   WHEN s.period_end - s.period_start >= 350
                   THEN NOT EXISTS (SELECT 1 FROM gold.derived_financials d
                                    WHERE d.company_id = s.company_id AND d.span = 'ttm'
                                      AND d.metric = s.metric
                                      AND abs(d.period_end - s.period_end) <= 7)
                   ELSE false END
        WINDOW p AS (PARTITION BY s.company_id, s.metric, s.period_start, s.period_end)
        ORDER BY s.company_id, s.metric, s.period_start, s.period_end, s.filed DESC,
                 s.accession_no DESC, s.tag_name
    ),
    annual AS (  -- each reported fiscal year, picked as gold picks its facts
        SELECT b.company_id, b.metric, b.period_start, b.period_end, b.value, b.accession_no,
               b.tag, b.unit, b.filed,
               b.original_value  -- 247
        FROM best b
        WHERE b.period_type = 'annual' AND b.additive
    ),
    -- 181: what annual_sum compares with each year: the derived TTM rows, as before, and where 172
    -- lets the year the 10-K states stand for a sum its quarters no longer make (one of them
    -- restated after the year), the derived row is that year itself (one input) and finds nothing
    -- against it: there the four quarters gold serves are compared too, summed by the TTM sum's own
    -- rule (four, each starting within 7 days of the one before, 350-380 days in all), under the
    -- stated year's dates. The derived row's own comparison comes first (pref 0). Materialized and
    -- read through a LATERAL beside the derived row (below), so the year is joined to the derived
    -- table as before 181: a UNION in its place cost the branch 4x on hermes, and 26x with nested
    -- loops (a planner without statistics, as in CI's golden suite).
    quarter_sums AS MATERIALIZED (
        SELECT s.company_id, s.metric, s.period_start, s.period_end, s.value, s.source_accessions
        FROM (
            SELECT r.company_id, r.metric, r.period_end,
                   first_value(r.period_start) OVER w4 AS period_start,
                   sum(r.value) OVER w4 AS value,
                   count(*) OVER w4 AS n,
                   count(*) FILTER (WHERE r.gap BETWEEN 0 AND 7) OVER w3 AS contiguous,
                   array_agg(r.accession_no) OVER w4 AS source_accessions
            FROM runs r
            WHERE r.additive
            WINDOW w AS (PARTITION BY r.company_id, r.metric ORDER BY r.period_end),
                   w4 AS (w ROWS 3 PRECEDING), w3 AS (w ROWS 2 PRECEDING)
        ) s
        WHERE s.n = 4 AND s.contiguous = 3
          AND s.period_end - s.period_start + 1 BETWEEN 350 AND 380
    ),
    -- 072: the metric's other gold tags in the believed fact's own filing and period, positive
    -- (interest expense and debt without their sign, as gold reads them)
    tag_facts AS MATERIALIZED (
        SELECT k.company_id, t.metric, f.tag, f.unit, f.period_start, f.period_end,
               f.accession_no,
               CASE WHEN t.metric IN ('interest_expense', 'long_term_debt',
                                      'long_term_debt_current')
                    THEN abs(f.value) ELSE f.value END AS value
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.taxonomy = f.taxonomy AND t.tag = f.tag AND t.gold_line
                                 AND (t.company_id IS NULL OR t.company_id = k.company_id)
        WHERE k.company_id = ANY(p_company_ids) AND f.value <> 0
    ),
    -- 072: two tags of one line in one filing and period that can't both be right: the figure gold
    -- reads under a fifth of a part of it (ops.tag_relations 'part'), two names of one line 5x
    -- apart ('same'), or any two 1,000 or 1,000,000 times apart (one figure in two scales; revenue's
    -- 064 resolves in best_facts, so a revenue pair that far apart is no finding at all). One per
    -- company, metric and period end: the shortest period, then the largest gap.
    disagree AS (
        SELECT DISTINCT ON (b.company_id, b.metric, b.period_end)
               b.company_id, b.metric, b.period_start, b.period_end, b.tag, b.accession_no,
               b.form, b.filed, o.tag AS other_tag, o.value / b.value AS factor,
               CASE WHEN x.scale THEN 'scale'
                    WHEN r.relation = 'same' THEN 'same_line'
                    ELSE 'total_below_part' END AS rule
        FROM best b
        JOIN tag_facts o ON o.company_id = b.company_id AND o.metric = b.metric
                        AND o.accession_no = b.accession_no AND o.unit = b.unit
                        AND o.period_start IS NOT DISTINCT FROM b.period_start
                        AND o.period_end = b.period_end AND o.tag <> b.tag
        LEFT JOIN ops.tag_relations r
          ON r.metric = b.metric
         AND ((r.tag = b.tag AND r.other = o.tag)
              OR (r.relation = 'same' AND r.tag = o.tag AND r.other = b.tag))
        CROSS JOIN LATERAL (
            SELECT greatest(o.value, b.value) / least(o.value, b.value) AS gap
        ) g
        CROSS JOIN LATERAL (
            SELECT abs(g.gap - 1000) <= 5 OR abs(g.gap - 1000000) <= 5000 AS scale
        ) x
        WHERE b.value > 0 AND o.value > 0
          AND CASE WHEN x.scale THEN b.metric <> 'revenue'
                   ELSE (r.relation = 'same' AND g.gap > 5)
                        OR (r.relation = 'part' AND r.tag = b.tag AND b.value * 5 < o.value) END
        ORDER BY b.company_id, b.metric, b.period_end,
                 b.period_end - coalesce(b.period_start, b.period_end), g.gap DESC, o.tag
    ),
    -- 072: quarters whose first filing (same tag, unit, dates) said something else; the
    -- restatement finding, and what explains a year whose quarters don't add up
    restated AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.accession_no, g.filed,
               g.unit,  -- 243
               o.accession_no AS original_accession, o.filed AS original_filed,
               round((g.value - o.value) / abs(o.value), 4) AS change,
               g.value / o.value AS factor, g.value AS served  -- 251: never in detail (014)
        FROM gold.quarterly_financials g
        CROSS JOIN LATERAL (
            -- 050: the metrics gold reads without their sign are compared without it
            SELECT f.accession_no, f.filed,
                   CASE WHEN g.metric IN ('interest_expense', 'long_term_debt',
                                          'long_term_debt_current')
                        THEN abs(f.value) ELSE f.value END AS value
            FROM silver.company_ciks k
            JOIN silver.financial_facts f ON f.cik = k.cik
            WHERE k.company_id = g.company_id AND f.metric = g.metric
              AND f.period_end = g.period_end
              AND f.period_start IS NOT DISTINCT FROM g.period_start
              AND f.tag = split_part(g.source_tag, ':', 2) AND f.unit = g.unit
            ORDER BY f.filed, f.accession_no
            LIMIT 1
        ) o
        WHERE g.company_id = ANY(p_company_ids) AND g.value_source = 'reported'
          AND o.filed < g.filed AND o.value <> 0
          AND abs(g.value - o.value) > 0.005 * abs(o.value)
    ),
    -- what gold drops, for the reader: facts of mapped tags that can't be a figure of the period.
    -- Never the value (014's rule for detail).
    mistagged AS (  -- one per company and metric, its latest, with how many periods
        SELECT DISTINCT ON (x.company_id, x.metric) x.*, count(*) OVER (PARTITION BY x.company_id, x.metric) AS periods
        FROM (
            SELECT DISTINCT ON (k.company_id, t.metric, f.period_end)
                   k.company_id, t.metric, f.period_end, f.tag, f.accession_no, f.form, f.filed
            FROM silver.company_ciks k
            JOIN silver.financial_facts f ON f.cik = k.cik
            JOIN silver.metric_tags t ON t.tag = f.tag AND t.gold_line
            WHERE k.company_id = ANY(p_company_ids)
              -- 215: any day after its filing (gold.best_facts reads none; usable_facts' and this
              -- check's 7 days let Bravo's 10-Q of 2023-07-28 date its balance sheet 2023-07-30)
              AND f.period_end > f.filed
              AND coalesce(f.form, '') !~ '^(DEF|PRE)'
            ORDER BY k.company_id, t.metric, f.period_end, f.filed DESC, f.accession_no DESC
        ) x
        ORDER BY x.company_id, x.metric, x.period_end DESC
    ),
    debt_scale AS (  -- a debt fact over five times the same date's total liabilities and total assets
        SELECT DISTINCT ON (k.company_id, t.metric, f.period_end)
               k.company_id, t.metric, f.period_end, f.tag, f.accession_no, f.form, f.filed
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.tag = f.tag AND t.metric IN ('long_term_debt', 'long_term_debt_current')
        JOIN LATERAL (
            SELECT x.value FROM silver.financial_facts x
            WHERE x.cik = f.cik AND x.metric = 'total_liabilities' AND x.tag = 'Liabilities'
              AND x.period_end = f.period_end AND x.period_start IS NULL
              AND x.unit = f.unit  -- 057: in the debt's own currency (header, 4)
            ORDER BY x.filed DESC, x.accession_no DESC LIMIT 1
        ) l ON f.value > l.value * 5
        JOIN LATERAL (
            SELECT x.value FROM silver.financial_facts x
            WHERE x.cik = f.cik AND x.metric = 'total_assets' AND x.tag = 'Assets'
              AND x.period_end = f.period_end AND x.period_start IS NULL
              AND x.unit = f.unit  -- 057
            ORDER BY x.filed DESC, x.accession_no DESC LIMIT 1
        ) a ON f.value > a.value * 5
        WHERE k.company_id = ANY(p_company_ids) AND f.period_start IS NULL
        ORDER BY k.company_id, t.metric, f.period_end, f.filed DESC, f.accession_no DESC
    ),
    -- 050: debt parts adding up to 1,000 or 1,000,000 times the same filing's total for the date
    -- (gold.usable_facts leaves them out); one per company and date, its latest filing
    parts_scale AS (
        SELECT DISTINCT ON (k.company_id, p.period_end)
               k.company_id, p.period_end, p.accession_no, p.form, p.filed,
               round(p.parts / p.total) AS factor
        FROM silver.company_ciks k
        CROSS JOIN LATERAL (
            SELECT f.period_end, f.accession_no, max(f.form) AS form, max(f.filed) AS filed,
                   sum(abs(f.value)) FILTER (WHERE f.tag IN ('LongTermDebtCurrent',
                                                             'LongTermDebtNoncurrent')) AS parts,
                   max(abs(f.value)) FILTER (WHERE f.tag = 'LongTermDebt') AS total
            FROM silver.financial_facts f
            WHERE f.cik = k.cik AND f.metric IN ('long_term_debt', 'long_term_debt_current')
              AND f.period_start IS NULL
              AND f.tag IN ('LongTermDebtCurrent', 'LongTermDebtNoncurrent', 'LongTermDebt')
            GROUP BY f.period_end, f.accession_no, f.unit  -- 057: parts and total in one unit
        ) p
        WHERE k.company_id = ANY(p_company_ids) AND p.total > 0
          AND (abs(p.parts / p.total - 1000) <= 5 OR abs(p.parts / p.total - 1000000) <= 5000)
        ORDER BY k.company_id, p.period_end, p.filed DESC, p.accession_no DESC
    ),
    -- 193: a CET1 ratio at a regulatory threshold, the requirement's column tagged as the bank's
    -- ratio (gold.usable_facts leaves it out: gold.cet1_ratio); one per company and date, its
    -- latest filing
    cet1_threshold AS (
        SELECT DISTINCT ON (k.company_id, f.period_end)
               k.company_id, f.period_end, f.tag, f.accession_no, f.form, f.filed
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.tag = f.tag AND t.taxonomy = f.taxonomy
                                 AND t.metric = 'cet1_ratio'
                                 AND (t.company_id IS NULL OR t.company_id = k.company_id)
        WHERE k.company_id = ANY(p_company_ids) AND f.period_start IS NULL
          AND gold.cet1_ratio(f.value) IS NULL
        ORDER BY k.company_id, f.period_end, f.filed DESC, f.accession_no DESC
    ),
    -- net debt left out: the latest balance sheet with debt and cash has no figure (040's rule)
    net_debt_gap AS (
        SELECT b.company_id, b.period_end,
               (SELECT max(s.period_end) FROM q s
                WHERE s.company_id = b.company_id AND s.metric = 'short_term_investments'
                  AND s.period_end < b.period_end AND s.value > 0
                  AND s.period_end >= b.period_end - 730
                  AND NOT EXISTS (SELECT 1 FROM q x
                                  WHERE x.company_id = b.company_id AND x.period_end = b.period_end
                                    AND x.metric = 'short_term_investments')) AS investments_end
        FROM (
            SELECT DISTINCT ON (d.company_id) d.company_id, d.period_end
            FROM q d
            JOIN q c ON c.company_id = d.company_id AND c.metric = 'cash' AND c.period_end = d.period_end
            WHERE d.metric = 'long_term_debt'
            ORDER BY d.company_id, d.period_end DESC
        ) b
        WHERE NOT EXISTS (SELECT 1 FROM gold.derived_financials n
                          WHERE n.company_id = b.company_id AND n.span = 'quarter'
                            AND n.metric = 'net_debt' AND n.period_end = b.period_end)
    ),
    -- the same quarter missing year after year: the 10-K tags the year in a way the 10-Qs don't, so
    -- no fourth quarter and no annual total (NVIDIA's capex, FY2017-21). series_gap needs four contiguous
    -- quarters first, which a hole every fourth quarter never has. One finding, the latest.
    -- 243 (3): the quarters gold.quarterly_rows leaves out because they would be made from
    -- filings in different measuring units, found as it finds them: its candidates at the
    -- companies with a quarter in a currency of gold.measuring_units, by its test
    unit_gaps AS MATERIALIZED (
        SELECT c.company_id, c.metric, c.period_start, c.period_end, c.accession_no,
               ARRAY(SELECT DISTINCT a FROM unnest(c.source_accessions) a
                     WHERE a <> c.accession_no ORDER BY 1) AS other_accessions,
               split_part(c.unit, '/', 1) AS currency
        FROM gold.quarterly_candidates(ARRAY(
                 SELECT DISTINCT g.company_id
                 FROM gold.quarterly_financials g
                 JOIN gold.measuring_units u ON u.currency = g.unit
                 WHERE g.company_id = ANY(p_company_ids)), NULL) c
        WHERE EXISTS (
            SELECT 1 FROM gold.measuring_units u
            WHERE u.currency = split_part(c.unit, '/', 1)
              AND (SELECT count(DISTINCT a) FROM unnest(c.source_accessions) a) > 1
              AND (c.filed >= u.applies_from
                   OR EXISTS (SELECT 1 FROM silver.filings f
                              WHERE f.accession_no = ANY(c.source_accessions)
                                AND f.filing_date >= u.applies_from)))
    ),
    repeated_gap AS (
        SELECT DISTINCT ON (company_id, metric) company_id, metric, period_end, period_start, gap,
               count(*) OVER (PARTITION BY company_id, metric) AS years
        FROM runs
        WHERE additive AND gap > 7 AND contiguous_before = 2
        ORDER BY company_id, metric, period_end DESC
    ),
    -- 074: each filing's statement lines against the figure gold holds for the period
    stmt AS MATERIALIZED (
        SELECT * FROM ops.statement_comparisons(p_company_ids)
    ),
    -- 167: a fact whose filing prints another number at its line (silver.fact_disagreements), one
    -- per metric and period: the latest filing's, with how many filings and tags disagree
    misprinted AS (
        SELECT DISTINCT ON (k.company_id, x.metric, x.period_end)
               k.company_id, x.metric, x.period_end, x.period_start, x.tag, x.accession_no,
               x.section_key, x.value / nullif(x.printed, 0) AS factor, d.form, d.filed,
               count(*) OVER (PARTITION BY k.company_id, x.metric, x.period_end) AS facts
        FROM silver.company_ciks k
        JOIN silver.fact_disagreements x ON x.cik = k.cik
        JOIN bronze.filing_documents d ON d.accession_no = x.accession_no
        WHERE k.company_id = ANY(p_company_ids)
        ORDER BY k.company_id, x.metric, x.period_end, d.filed DESC, x.accession_no DESC, x.tag
    ),
    -- 203 (header, 2): one quarter's EPS pair, which is the earlier filing's, and whether the two
    -- are from two filings on two share bases: 1.5 times or more apart, of one sign, at 10 cents
    -- or more (under that, rounding to the cent moves a ratio that far)
    eps_pair AS (
        SELECT company_id, period_end, eps_basic, eps_diluted, eps_basic_accession,
               eps_diluted_accession,
               (eps_basic_filed, eps_basic_accession)
                   < (eps_diluted_filed, eps_diluted_accession) AS basic_first,
               eps_basic_accession <> eps_diluted_accession AND eps_basic * eps_diluted > 0
               AND greatest(abs(eps_basic), abs(eps_diluted)) >= 0.1
               AND greatest(abs(eps_basic), abs(eps_diluted))
                   >= 1.5 * least(abs(eps_basic), abs(eps_diluted)) AS two_bases
        FROM pairs
        WHERE eps_basic IS NOT NULL AND eps_diluted IS NOT NULL
    ),
    -- 248 (header, 1): each derived quarter (gold's year less its nine months, or a year-to-date
    -- less the quarters before it) beside the quarter the company's own results release prints
    -- (silver.release_figures, three months ending within 7 days of it): in gold's currency (or
    -- none named, or a bare dollar at a dollar company) and, for net income, on gold's basis (each
    -- side's as 246 reads it: ProfitLoss the total, the owners' tags and a release's line read as
    -- attributable to them the owners'; else unsaid), or at a company whose year gives the two
    -- within 2% (240's gold.minority_shares, 246's rule). A figure printed with no scale named is
    -- read at the power of 1,000 nearest gold's (as gold reads one only where its size checks out,
    -- 165: Magna's "Sales 10,391" is 10,391 million)
    release_quarter_gold AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, g.source_tag,
               g.value_source, g.unit
        FROM gold.quarterly_financials g
        WHERE g.company_id = ANY(p_company_ids)
          AND g.metric IN ('revenue', 'operating_income', 'net_income')
          AND g.company_id IN (SELECT k.company_id  -- 253 (header, 2)
                               FROM gold.release_owners(p_company_ids) k)
    ),
    -- a release witnesses a quarter as it ties to its own year or year-to-date ending with the
    -- quarter (the longest it prints) against gold's quarters over the same months: 'year' where
    -- the two agree within 0.5% (QIAGEN's Q4 2016, Costamare's Q2 2025); 'months_before' where they
    -- differ but the release's months before the quarter are gold's within 0.5% (the year changed
    -- after the release, as 244 reads a release's year: named as info within 244's 2% of those
    -- months, Gogoro's audited years); none where neither (the release was restated later or is
    -- on another basis, and gold is consistent on its own: ICON's 6-K/A, Teekay Tankers',
    -- Atlassian's IFRS releases). A release printing no such figure witnesses as it is ('quarter')
    release_quarter_pairs AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, g.source_tag,
               CASE WHEN split_part(g.source_tag, ':', 2) = 'ProfitLoss' THEN 'total'
                    WHEN split_part(g.source_tag, ':', 2)
                         IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent',
                             'NetIncomeLossAvailableToCommonStockholdersBasic') THEN 'owners'
               END AS basis,
               CASE WHEN f.attributable THEN 'owners' END AS printed_basis,
               CASE WHEN f.scale_named OR f.value = 0 OR g.value = 0 THEN f.value
                    ELSE f.value * power(1000::numeric, least(3, greatest(0,
                             round(log(1000::numeric, abs(g.value / f.value))))))
               END AS printed, f.scale, r.accession_no, r.form, r.filed,
               f.section_key || '/' || f.table_no || '/' || f.row_no AS printed_at,
               y.long_printed, y.long_scale, y.gold_long
        FROM release_quarter_gold g
        JOIN gold.release_owners(p_company_ids) k ON k.company_id = g.company_id  -- 253
        JOIN silver.release_reads r ON r.accession_no = k.accession_no
        JOIN silver.release_figures f ON f.accession_no = r.accession_no
         AND f.metric = g.metric AND f.months = 3
         AND abs(f.period_end - g.period_end) <= 7 AND abs(f.period_start - g.period_start) <= 7
        LEFT JOIN LATERAL (
            SELECT CASE WHEN l.scale_named OR l.value = 0 OR s.total = 0 THEN l.value
                        ELSE l.value * power(1000::numeric, least(3, greatest(0,
                                 round(log(1000::numeric, abs(s.total / l.value))))))
                   END AS long_printed, l.scale AS long_scale, s.total AS gold_long
            FROM silver.release_figures l
            CROSS JOIN LATERAL (
                SELECT sum(q.value) AS total, count(*) AS n FROM release_quarter_gold q
                WHERE q.company_id = g.company_id AND q.metric = g.metric
                  AND q.period_start >= l.period_start - 7 AND q.period_end <= g.period_end + 7
            ) s
            WHERE l.accession_no = r.accession_no AND l.metric = g.metric
              AND l.months IN (6, 9, 12) AND abs(l.period_end - g.period_end) <= 7
              AND s.n = l.months / 3 AND l.currency IS NOT DISTINCT FROM f.currency
            ORDER BY l.months DESC LIMIT 1
        ) y ON true
        WHERE g.value_source = 'derived'
          AND (f.currency = g.unit OR f.currency IS NULL
               OR (f.currency = '$'
                   AND g.unit IN ('USD', 'CAD', 'AUD', 'NZD', 'HKD', 'SGD', 'TWD')))
    ),
    release_quarter_shares AS MATERIALIZED (
        SELECT m.* FROM gold.minority_shares(ARRAY(
                   SELECT DISTINCT p.company_id FROM release_quarter_pairs p
                   WHERE p.metric = 'net_income'
                     AND p.basis IS DISTINCT FROM p.printed_basis)) m
        WHERE m.kind = 'equity' OR m.period_end - m.period_start BETWEEN 350 AND 380
    ),
    -- named where no release printing the quarter agrees within 2% (or one unit of its table's
    -- scale: a release rounds); the earliest release's factor (gold's over the printed)
    release_quarter AS (
        SELECT DISTINCT ON (x.company_id, x.metric, x.period_end) x.*,
               x.value / x.printed AS factor
        FROM (
            SELECT p.*, bool_or(p.agrees) OVER w AS any_agrees, count(*) OVER w AS printed_in
            FROM (
                SELECT p.*,
                       abs(p.value - p.printed)
                           <= greatest(0.02 * abs(p.printed), coalesce(p.scale, 0)) AS agrees
                FROM (
                    SELECT p.*,
                           CASE WHEN p.long_printed IS NULL THEN 'quarter'
                                WHEN abs(p.gold_long - p.long_printed)
                                     <= greatest(0.005 * abs(p.gold_long),
                                                 coalesce(p.long_scale, 0))
                                THEN 'year'
                                WHEN abs((p.gold_long - p.value) - (p.long_printed - p.printed))
                                     <= greatest(0.005 * abs(p.gold_long - p.value),
                                                 coalesce(p.long_scale, 0))
                                THEN 'months_before'
                           END AS witness,
                           p.long_printed IS NOT NULL
                               AND abs(p.gold_long - p.long_printed)
                                   <= 0.02 * abs(p.gold_long - p.value) AS within_244
                    FROM release_quarter_pairs p
                ) p
                WHERE p.witness IS NOT NULL
                  AND (p.metric <> 'net_income' OR p.basis = p.printed_basis
                   OR NOT coalesce(
                       EXISTS (SELECT 1 FROM release_quarter_shares n
                               WHERE n.company_id = p.company_id AND n.kind = 'net_income'
                                 AND p.period_end BETWEEN n.period_start AND n.period_end + 7
                                 AND n.share > 0.02)
                       OR (NOT EXISTS (SELECT 1 FROM release_quarter_shares n
                                       WHERE n.company_id = p.company_id
                                         AND n.kind = 'net_income'
                                         AND p.period_end
                                             BETWEEN n.period_start AND n.period_end + 7)
                           AND (SELECT n.share > 0.02 FROM release_quarter_shares n
                                WHERE n.company_id = p.company_id AND n.kind = 'equity'
                                  AND n.period_end BETWEEN p.period_end AND p.period_end + 380
                                ORDER BY n.period_end LIMIT 1)), false))
            ) p
            WINDOW w AS (PARTITION BY p.company_id, p.metric, p.period_end)
        ) x
        WHERE NOT x.any_agrees AND x.printed <> 0
        ORDER BY x.company_id, x.metric, x.period_end, x.filed, x.accession_no
    ),
    -- 251 (header, 1): a quarter a later filing restated by a factor of 1,000 or 1,000,000 (to
    -- within 0.1%, the same sign) that sits that way off the company's other quarters of the
    -- metric within three years: their median 100 to 10,000 times it (100,000 to 10,000,000), or
    -- it as many times their median. Gold serves the later filing's scale slip (Glen Burnie's
    -- 2012 and 2013 quarters at a thousandth: net income 730 for 730,000), a run of them included,
    -- which 191's rule (two agreeing neighbours) never names
    scale_restated AS MATERIALIZED (
        SELECT r.company_id, r.metric, r.period_start, r.period_end, r.accession_no, m.vs_median
        FROM (
            SELECT r.*, CASE WHEN abs(r.factor * 1000 - 1) <= 0.001 THEN 1000
                             WHEN abs(r.factor * 1000000 - 1) <= 0.001 THEN 1000000
                             WHEN abs(r.factor / 1000 - 1) <= 0.001 THEN 0.001
                             WHEN abs(r.factor / 1000000 - 1) <= 0.001 THEN 0.000001
                        END AS original_scale
            FROM restated r
        ) r
        CROSS JOIN LATERAL (
            SELECT abs(g.value) / percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(n.value))
                       AS vs_median
            FROM gold.quarterly_financials g
            JOIN gold.quarterly_financials n
              ON n.company_id = g.company_id AND n.metric = g.metric
             AND n.period_end BETWEEN g.period_end - 1100 AND g.period_end + 1100
             AND n.period_end <> g.period_end AND n.value <> 0
            WHERE g.company_id = r.company_id AND g.metric = r.metric
              AND g.period_end = r.period_end AND g.value <> 0
            GROUP BY g.value
        ) m
        WHERE r.original_scale IS NOT NULL
          -- the first filing's figure sits within 10 times the median, gold's 100 times off it
          AND m.vs_median * r.original_scale BETWEEN 0.1 AND 10
    ),
    -- 251 (header, 7): a quarter of operating income or gross profit a later filing restated
    -- to the other sign at its size (gold's over the first filing's -1, to within 0.5%) whose
    -- served sign the quarter's own figures deny: pretax income (else net income) of the other
    -- sign (operating income), revenue less cost of revenue of the other sign (gross profit).
    -- 245 judges neither (no one figure of a filing witnesses their sign), so gold reads a later
    -- filing's slip:
    -- Axsome's 10-Ks give 2015-2017's quarters' total operating expenses as operating income
    -- (Q1 2015 1,933,123 beside net income of -2,140,134; its 10-Qs -1,933,123)
    sign_restated AS MATERIALIZED (
        SELECT r.company_id, r.metric, r.period_end
        FROM restated r
        WHERE r.metric IN ('operating_income', 'gross_profit') AND abs(r.factor + 1) <= 0.005
          AND CASE WHEN r.metric = 'operating_income'
                   THEN r.served * coalesce(
                            (SELECT p.value FROM gold.quarterly_financials p
                             WHERE p.company_id = r.company_id AND p.metric = 'pretax_income'
                               AND p.period_start = r.period_start
                               AND p.period_end = r.period_end),
                            (SELECT p.value FROM gold.quarterly_financials p
                             WHERE p.company_id = r.company_id AND p.metric = 'net_income'
                               AND p.period_start = r.period_start
                               AND p.period_end = r.period_end)) < 0
                   ELSE (SELECT r.served * (v.value - c.value) < 0
                         FROM gold.quarterly_financials v
                         JOIN gold.quarterly_financials c
                           ON c.company_id = v.company_id AND c.metric = 'cost_of_revenue'
                          AND c.period_start = v.period_start AND c.period_end = v.period_end
                         WHERE v.company_id = r.company_id AND v.metric = 'revenue'
                           AND v.period_start = r.period_start AND v.period_end = r.period_end)
              END
    ),
    -- 251 (header, 2): a derived quarter of the metric made from the filing that gave such a
    -- quarter (its source_accessions), an earlier quarter of its year (within 280 days before its
    -- start), that sits more than 1.5 times off (either way) the median of its own quarters within
    -- three years: it subtracted the slip (BK Technologies' Q2 2023 capex, 917,408: H1's 918,000
    -- less Q1's 592; H.B. Fuller's Q4 of fiscal 2013, the year less nine months its 10-Q gave in
    -- thousands)
    scale_absorbed AS MATERIALIZED (
        SELECT DISTINCT ON (d.company_id, d.metric, d.period_end)
               d.company_id, d.metric, d.period_end, d.accession_no, s.period_end AS slipped,
               m.vs_median
        FROM gold.quarterly_financials d
        JOIN scale_restated s ON s.company_id = d.company_id AND s.metric = d.metric
         AND s.period_end < d.period_start AND s.period_end >= d.period_start - 280
         AND s.accession_no = ANY(d.source_accessions)
        CROSS JOIN LATERAL (
            SELECT abs(d.value) / percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(n.value))
                       AS vs_median
            FROM gold.quarterly_financials n
            WHERE n.company_id = d.company_id AND n.metric = d.metric
              AND n.period_end BETWEEN d.period_end - 1100 AND d.period_end + 1100
              AND n.period_end <> d.period_end AND n.value <> 0
        ) m
        WHERE d.company_id = ANY(p_company_ids) AND d.value_source = 'derived'
          AND d.value <> 0 AND (m.vs_median > 1.5 OR m.vs_median < 1 / 1.5)
        ORDER BY d.company_id, d.metric, d.period_end, s.period_end DESC
    ),
    findings AS (
        SELECT company_id, 'impossible_value' AS check_name, metric, period_end,
               'error' AS severity, jsonb_build_object('rule', 'negative',
                                                       'accession_no', accession_no) AS detail
        FROM q
        WHERE value < 0 AND metric IN (
            'revenue', 'total_assets', 'current_assets', 'total_liabilities',
            'current_liabilities', 'cash', 'short_term_investments', 'inventory',
            'receivables', 'shares_outstanding', 'weighted_shares_basic',
            'weighted_shares_diluted', 'long_term_debt', 'long_term_debt_current')
        UNION ALL
        SELECT company_id, 'impossible_value', r.metric, period_end, 'error',
               jsonb_build_object('rule', r.rule)
        FROM pairs
        CROSS JOIN LATERAL (VALUES
            ('current_assets', 'current_assets > total_assets', current_assets > total_assets),
            ('current_liabilities', 'current_liabilities > total_liabilities',
             current_liabilities > total_liabilities),
            ('gross_profit', 'gross_profit > revenue', revenue > 0 AND gross_profit > revenue),
            -- 191 (header, 1): EPS times the quarter's count is net income to within 5%, but of
            -- the other sign: a loss per share tagged as a profit (DarioHealth's Q3 2026: 0.73 on
            -- a net loss of 8,849,000 and 12,060,332 shares) or the reverse. Not under 10 cents,
            -- where rounding to the cent moves the product more than that.
            ('eps_basic', 'sign',
             eps_basic * net_income < 0 AND abs(eps_basic) >= 0.1 AND shares_basic > 0
             AND abs(eps_basic * shares_basic / net_income) BETWEEN 0.95 AND 1.05),
            ('eps_diluted', 'sign',
             eps_diluted * net_income < 0 AND abs(eps_diluted) >= 0.1 AND shares_diluted > 0
             AND abs(eps_diluted * shares_diluted / net_income) BETWEEN 0.95 AND 1.05),
            -- 195: EPS a scale apart from net income over the share count: EPS times the
            -- quarter's weighted count, or times the shares outstanding its own filing gives for
            -- the date, is 1,000 or 1,000,000 times net income (to within 10%). One of the three
            -- is a scale slip: BridgeBio Oncology's Q2 2026 10-Q prints a loss per share of
            -- 705.20 on a net loss of 56,454 thousand and 80,054 thousand shares. 251 (header,
            -- 5): or a thousandth or a millionth of it, the count tagged in thousands where
            -- 176's share_scales can't scale it (Park Aerospace's 10-K for fiscal 2024: Q3 of
            -- fiscal 2023 20,471 shares beside net income of 2,230,000 and 0.11)
            ('eps_basic', 'scale',
             (SELECT bool_or(abs(x) BETWEEN 900 AND 1100 OR abs(x) BETWEEN 900000 AND 1100000
                           OR abs(x) BETWEEN 0.0009 AND 0.0011
                           OR abs(x) BETWEEN 0.0000009 AND 0.0000011)
              FROM (VALUES (eps_basic * shares_basic / nullif(net_income, 0)),
                           (CASE WHEN eps_basic_accession = shares_outstanding_accession
                                 THEN eps_basic * shares_outstanding / nullif(net_income, 0)
                            END)) v(x))),
            ('eps_diluted', 'scale',
             (SELECT bool_or(abs(x) BETWEEN 900 AND 1100 OR abs(x) BETWEEN 900000 AND 1100000
                           OR abs(x) BETWEEN 0.0009 AND 0.0011
                           OR abs(x) BETWEEN 0.0000009 AND 0.0000011)
              FROM (VALUES (eps_diluted * shares_diluted / nullif(net_income, 0)),
                           (CASE WHEN eps_diluted_accession = shares_outstanding_accession
                                 THEN eps_diluted * shares_outstanding / nullif(net_income, 0)
                            END)) v(x))),
            -- 191 (header, 2): debt can't be more than every liability of the date
            ('long_term_debt', 'debt > total_liabilities',
             total_liabilities > 0
             AND coalesce(long_term_debt, 0) + coalesce(long_term_debt_current, 0)
                 > total_liabilities * 1.01)
        ) r(metric, rule, failed)
        WHERE r.failed
        UNION ALL
        -- 251 (header, 4): EPS above net income over the quarter's weighted count by more than 10%
        -- of that and 5 cents, all three as one filing gives them: what lowers EPS beside net
        -- income (preferred dividends, the two-class method) never raises it, so the filing tags
        -- another line as EPS or another figure as net income or the count. Business development
        -- companies that tag net investment income per share as EPS: Main Street's Q1 2026 0.93
        -- beside its net increase in net assets of 0.54 a share (net income 48,981,000 on
        -- 90,654,821 shares), Crescent Capital's 0.42 beside a loss of 15,513,000. A warning, rule
        -- 'eps_above'; factor is EPS over net income per share. Not where 191's sign rule or
        -- 195's scale rule (item 5 too) says why
        SELECT company_id, 'impossible_value', r.metric, period_end, 'warning',
               jsonb_build_object('rule', 'eps_above', 'accession_no', r.accession,
                                  'factor', round(r.eps / (net_income / r.shares), 4))
        FROM pairs
        CROSS JOIN LATERAL (VALUES
            ('eps_basic', eps_basic, shares_basic, eps_basic_accession, shares_basic_accession,
             'weighted_shares_basic'),
            ('eps_diluted', eps_diluted, shares_diluted, eps_diluted_accession,
             shares_diluted_accession, 'weighted_shares_diluted')
        ) r(metric, eps, shares, accession, shares_accession, shares_metric)
        WHERE r.shares > 0 AND net_income <> 0 AND r.eps IS NOT NULL
          -- the EPS's own filing gives net income and the count as gold serves them (within
          -- 0.5%): gold reads each tag from its latest filing, often three filings alike
          AND (SELECT bool_and(x.same) FROM (
                   SELECT r.accession = net_income_accession OR EXISTS (
                              SELECT 1 FROM silver.company_ciks k
                              JOIN silver.financial_facts f ON f.cik = k.cik
                              WHERE k.company_id = pairs.company_id
                                AND f.accession_no = r.accession AND f.metric = 'net_income'
                                AND f.period_end = pairs.period_end
                                AND abs(f.value - net_income) <= 0.005 * abs(net_income))
                   UNION ALL
                   SELECT r.accession = r.shares_accession OR EXISTS (
                              SELECT 1 FROM silver.company_ciks k
                              JOIN silver.financial_facts f ON f.cik = k.cik
                              WHERE k.company_id = pairs.company_id
                                AND f.accession_no = r.accession AND f.metric = r.shares_metric
                                AND f.period_end = pairs.period_end
                                AND abs(f.value - r.shares) <= 0.005 * r.shares)
               ) x(same))
          AND r.eps - net_income / r.shares
              >= greatest(0.05, 0.1 * abs(net_income / r.shares))
          AND NOT (r.eps * net_income < 0
                   AND abs(r.eps * r.shares / net_income) BETWEEN 0.95 AND 1.05)
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 900 AND 1100
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 900000 AND 1100000
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 0.0009 AND 0.0011
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 0.0000009 AND 0.0000011
        UNION ALL
        -- 251 (header, 6): operating income above revenue, both positive and from one filing:
        -- revenue less operating costs can't exceed revenue, so the figure gold reads as revenue
        -- is one of its parts (Triton's equipment trading revenues, 13,971,000 in Q2 2024 beside
        -- operating income of 152,030,000: its leasing revenues are custom-tagged), the operating
        -- income a loss tagged as a profit, or it counts gains a reader should know of (Clearway's
        -- Q2 2022 sale of its thermal business). A warning, rule 'operating_income > revenue';
        -- factor is operating income over revenue
        SELECT company_id, 'impossible_value', 'operating_income', period_end, 'warning',
               jsonb_build_object('rule', 'operating_income > revenue',
                                  'accession_no', operating_income_accession,
                                  'factor', round(operating_income / revenue, 4))
        FROM pairs
        WHERE revenue > 0 AND operating_income > revenue
          AND operating_income_accession = revenue_accession
        UNION ALL
        -- 194: cash with restricted cash below the cash it holds (by 1%). An error within one
        -- filing or at a scale (1,000 or 1,000,000 times: Zura Bio's 10-Qs tag the total in
        -- thousands beside cash in dollars), else a warning: the two from filings on different
        -- bases (the total from a later filing's comparative). Not an IFRS total, which may net
        -- bank overdrafts
        SELECT company_id, 'impossible_value', 'cash_and_restricted_cash', period_end,
               CASE WHEN cash_restricted_accession = cash_accession
                         OR cash / cash_restricted BETWEEN 900 AND 1100
                         OR cash / cash_restricted BETWEEN 900000 AND 1100000
                    THEN 'error' ELSE 'warning' END,
               jsonb_build_object('rule', 'cash > cash_and_restricted_cash',
                                  'accession_no', cash_restricted_accession,
                                  'cash_accession_no', cash_accession)
        FROM pairs
        WHERE cash_restricted > 0 AND cash > cash_restricted * 1.01
          AND cash_restricted_tag NOT LIKE 'ifrs-full:%'
        UNION ALL
        -- 203 (header, 2): basic and diluted EPS of one quarter from two filings, on two share
        -- bases: a later filing restated the quarter (a reverse split's comparative, a 10-Q/A) and tagged
        -- only one of them (PAVmed's Q3 2025: basic -8.81 from the Q3 2026 10-Q, diluted -0.29 from
        -- the quarter's own). A warning on the earlier filing's figure, rule 'basis'; factor is it
        -- over the other, other_accession_no the later filing.
        SELECT company_id, 'impossible_value',
               CASE WHEN basic_first THEN 'eps_basic' ELSE 'eps_diluted' END, period_end, 'warning',
               jsonb_build_object(
                   'rule', 'basis',
                   'accession_no', CASE WHEN basic_first THEN eps_basic_accession
                                        ELSE eps_diluted_accession END,
                   'other_accession_no', CASE WHEN basic_first THEN eps_diluted_accession
                                              ELSE eps_basic_accession END,
                   'factor', round(CASE WHEN basic_first THEN eps_basic / eps_diluted
                                        ELSE eps_diluted / eps_basic END, 4))
        FROM eps_pair
        WHERE two_bases
        UNION ALL
        -- 203 (header, 2): diluted EPS above basic by more than rounding (1.5 cents): anti-dilution
        -- (ASC 260) keeps diluted at or below basic, save where continuing operations and net
        -- income differ in sign (the control number). Info where one filing prints both (Etsy's
        -- Q2 2026 10-Q: -0.49 and -0.36, the filing's own), a warning from two filings (Optimum's
        -- Q1 2026: basic -6.10 from the 10-Q, diluted -4.57 from its 10-Q/A). Each one's filing,
        -- basic's as other_accession_no. Not where the basis rule says why.
        SELECT company_id, 'impossible_value', 'eps_diluted', period_end,
               CASE WHEN eps_basic_accession = eps_diluted_accession THEN 'info' ELSE 'warning' END,
               jsonb_build_object('rule', 'eps_diluted > eps_basic',
                                  'accession_no', eps_diluted_accession,
                                  'other_accession_no', eps_basic_accession)
        FROM eps_pair
        WHERE eps_diluted > eps_basic + 0.015 AND NOT two_bases
        UNION ALL
        -- 203 (header, 3): gross profit is revenue less cost of revenue: all three from one filing,
        -- more than 5% of revenue apart, gross profit within revenue (014's rule says the rest).
        -- A warning over 20% (LendingTree's segment profit tagged GrossProfit: 96M beside revenue
        -- 344M less cost of revenue 12M), else info (a cost of revenue before depreciation, or one
        -- of its parts). Rule 'gross_identity'; factor is gross profit over revenue less cost.
        SELECT company_id, 'impossible_value', 'gross_profit', period_end,
               CASE WHEN abs(revenue - cost_of_revenue - gross_profit) > 0.2 * revenue
                    THEN 'warning' ELSE 'info' END,
               jsonb_build_object('rule', 'gross_identity', 'accession_no', gross_profit_accession,
                                  'factor', round(gross_profit
                                                  / nullif(revenue - cost_of_revenue, 0), 4))
        FROM pairs
        WHERE revenue > 0 AND gross_profit <= revenue
          AND gross_profit_accession = revenue_accession
          AND cost_of_revenue_accession = revenue_accession
          AND abs(revenue - cost_of_revenue - gross_profit) > 0.05 * revenue
        UNION ALL
        SELECT company_id, 'overlapping_quarters', metric, period_end, 'error',
               jsonb_build_object('overlap_days', -gap, 'accession_no', accession_no)
        FROM runs
        WHERE gap < 0
        UNION ALL
        SELECT company_id, 'calendar_collision', metric, max(period_end), 'warning',
               jsonb_build_object('calendar_quarter', to_char(cq, 'YYYY"Q"Q'),
                                  'period_ends', array_agg(period_end ORDER BY period_end))
        FROM (SELECT r.*, gold.calendar_quarter(period_end) AS cq FROM runs r) c
        GROUP BY company_id, metric, cq
        HAVING count(*) > 1
        UNION ALL
        -- 072: a year whose own figure a later filing changed, or with a restated quarter, is
        -- info and says which (restated: year | quarter); otherwise a warning as before. 181: one
        -- per year end, the derived row's own first (v.pref)
        SELECT x.company_id, x.check_name, x.metric, x.period_end, x.severity, x.detail
        FROM (
        SELECT DISTINCT ON (d.company_id, d.metric, d.period_end)
               d.company_id, 'annual_sum' AS check_name, d.metric, d.period_end,
               CASE WHEN y.restated IS NOT NULL THEN 'info' ELSE 'warning' END AS severity,
               jsonb_build_object('deviation', round((v.value - a.value) / abs(a.value), 4),
                                  'annual_accession', a.accession_no,
                                  'quarter_accessions', v.source_accessions)
               || CASE WHEN y.restated IS NOT NULL
                       THEN jsonb_build_object('restated', y.restated) ELSE '{}'::jsonb END
                   AS detail
        FROM gold.derived_financials d
        JOIN annual a ON a.company_id = d.company_id AND a.metric = d.metric
                     AND a.period_end = d.period_end
                     AND abs(a.period_start - d.period_start) <= 7
        CROSS JOIN LATERAL (  -- 181: the derived row, and where it is a stated year its quarters
            SELECT d.value, d.source_accessions, 0 AS pref
            UNION ALL
            SELECT s.value, s.source_accessions, 1
            FROM quarter_sums s
            WHERE jsonb_array_length(d.inputs -> 'quarters') = 1
              AND s.company_id = d.company_id AND s.metric = d.metric
              AND abs(s.period_end - d.period_end) <= 7
        ) v
        CROSS JOIN LATERAL (
            SELECT CASE
                WHEN EXISTS (
                    SELECT 1 FROM (
                        SELECT f.filed,
                               CASE WHEN a.metric IN ('interest_expense', 'long_term_debt',
                                                      'long_term_debt_current')
                                    THEN abs(f.value) ELSE f.value END AS value
                        FROM silver.company_ciks k
                        JOIN silver.financial_facts f ON f.cik = k.cik
                        WHERE k.company_id = a.company_id AND f.tag = a.tag
                          AND f.unit = a.unit AND f.period_start = a.period_start
                          AND f.period_end = a.period_end
                        ORDER BY f.filed, f.accession_no
                        LIMIT 1) o
                    WHERE o.filed < a.filed AND o.value <> 0
                      AND abs(a.value - o.value) > 0.005 * abs(o.value)) THEN 'year'
                -- 247: or first filed under another of the metric's tags: the year as first
                -- filed as gold reads it (gold.best_facts' original_value)
                WHEN a.original_value <> 0
                     AND abs(a.value - a.original_value) > 0.005 * abs(a.original_value)
                    THEN 'year'
                WHEN EXISTS (SELECT 1 FROM restated r
                             WHERE r.company_id = d.company_id AND r.metric = d.metric
                               AND r.period_end > d.period_start
                               AND r.period_end <= d.period_end) THEN 'quarter'
                END AS restated
        ) y
        WHERE d.company_id = ANY(p_company_ids) AND d.span = 'ttm' AND d.value_source = 'ttm'
          AND a.value <> 0
          AND abs(v.value - a.value) > 0.01 * abs(a.value)
        ORDER BY d.company_id, d.metric, d.period_end, v.pref
        ) x
        UNION ALL
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('missing_from', period_start - gap + 1,
                                  'missing_to', period_start - 1)
        FROM runs r
        WHERE additive AND gap > 7
          -- 196: after four contiguous quarters, or after two or three (the quarter before the
          -- hole followed its own), unless the hole is the yearly one repeated_gap reports once
          AND (contiguous_before = 3
               OR (prev_gap BETWEEN 0 AND 7
                   AND NOT (contiguous_before = 2
                            AND EXISTS (SELECT 1 FROM repeated_gap g
                                        WHERE g.company_id = r.company_id
                                          AND g.metric = r.metric AND g.years >= 3))))
          -- 239: nor a hole that is a fiscal Q4 basis_gaps explains (its own finding, below)
          AND NOT EXISTS (SELECT 1 FROM basis_gaps g
                          WHERE g.company_id = r.company_id AND g.metric = r.metric
                            AND r.period_start - r.gap + 1 >= g.period_start - 7
                            AND r.period_start - 1 <= g.period_end + 7)
          -- 240: nor a hole that release net income figures left out (or the fiscal Q4 they
          -- leave underivable) span, from the first's start to the last's end (below)
          AND NOT (r.metric = 'net_income'
                   AND EXISTS (SELECT 1 FROM income_gaps g
                               WHERE g.company_id = r.company_id
                                 AND abs(g.missing_from - (r.period_start - r.gap + 1)) <= 7)
                   AND EXISTS (SELECT 1 FROM income_gaps g
                               WHERE g.company_id = r.company_id
                                 AND abs(g.missing_to - (r.period_start - 1)) <= 7))
          -- 245: nor a hole inside a period left out for its sign (named below)
          AND NOT EXISTS (SELECT 1 FROM sign_gaps g
                          WHERE g.company_id = r.company_id AND g.metric = r.metric
                            AND g.period_start <= r.period_start - r.gap + 1 + 7
                            AND g.period_end >= r.period_start - 1 - 7)
          -- 243: nor a hole that quarters of two measuring units' figures leave (below)
          AND NOT EXISTS (SELECT 1 FROM unit_gaps g
                          WHERE g.company_id = r.company_id AND g.metric = r.metric
                            AND r.period_start - r.gap + 1 >= g.period_start - 7
                            AND r.period_start - 1 <= g.period_end + 7)
        UNION ALL
        -- 239 (3): a fiscal Q4 gold leaves out because a release of the company's proves its nine
        -- months on another basis than the year: the quarter, the year's tag and the report gold
        -- would subtract from, the release, the nine months the release implies over those gold
        -- would subtract, and, where the metric's own release gives no year, the metric whose
        -- release table proved it (never values: 014's rule). 244: or its year changed after the
        -- release: year_change (gold.release_year_change) in place of the ratio
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_strip_nulls(jsonb_build_object(
                   'reason', 'release_basis', 'missing_from', period_start,
                   'missing_to', period_end, 'tag', tag, 'accession_no', release_accession,
                   'annual_accession', annual_accession, 'ratio', round(ratio, 4)::float8,
                   'year_change', round(change, 4)::float8))
               || CASE WHEN basis_metric <> metric
                       THEN jsonb_build_object('basis_metric', basis_metric)
                       ELSE '{}'::jsonb END
        FROM basis_gaps
        UNION ALL
        -- 240 (3): release net income left out, on another basis than the company's year: the
        -- period, the release, the months its figures there give, its line (the owners' share or
        -- a total), the year's tag and report, the evidence of non-controlling interests (which
        -- pair, their part; never values); or the quarter it leaves underivable, the longer
        -- figure's tag and report, its months and those it would have been less
        SELECT company_id, 'series_gap', 'net_income', missing_to, 'info',  -- 072: coverage
               jsonb_build_object('reason', 'release_net_income', 'missing_from', missing_from,
                                  'missing_to', missing_to, 'accession_no', accession_no,
                                  'line', CASE WHEN attributable THEN 'owners' ELSE 'total' END,
                                  'tag', tag, 'annual_accession', annual_accession,
                                  'evidence', kind, 'share', round(share, 4)::float8)
               || CASE WHEN of_months IS NULL THEN jsonb_build_object('months', to_jsonb(months))
                       ELSE jsonb_build_object('derived', true, 'of_months', of_months,
                                               'less_months', months[1]) END
        FROM income_gaps
        UNION ALL
        -- 245 (2): a period left out for its sign: each figure the filings give it has a twin of
        -- the other sign and its own filing's word against it, or comes from a filing that
        -- slipped the tag's sign for another period. The period, the latest filing and tag, how
        -- many figures, whether the period's own figures give both signs (never values)
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('reason', 'sign_slip',
                                  'missing_from', coalesce(period_start, period_end),
                                  'missing_to', period_end, 'accession_no', accession_no,
                                  'tag', tag, 'figures', figures, 'twinned', twinned)
        FROM sign_gaps
        UNION ALL
        -- 243 (3): a quarter left out because it would be made from filings in different
        -- measuring units (IAS 29): the quarter, its currency, the filing gold would cite and the
        -- others its figures come from (never values: 014's rule)
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('reason', 'measuring_unit', 'missing_from', period_start,
                                  'missing_to', period_end, 'currency', currency,
                                  'accession_no', accession_no,
                                  'quarter_accessions', to_jsonb(other_accessions))
        FROM unit_gaps
        UNION ALL
        -- 251 (header, 3): income tax whose sign the quarter's own arithmetic denies: pretax income
        -- less the tax misses net income by more than 0.5% where pretax income plus it gives it
        -- to within 1% of the tax (a slip ties exactly; discontinued operations or minority
        -- interests near twice the tax tie only roughly: Baxter's Q2 2022), the tax over 2% of
        -- pretax income. The filer tags the tax with the other sign in every filing, so 245's word
        -- (pretax less tax is net income) never acts: it chooses only between filings that give
        -- both signs (Eastern Co's Q3 2023 tax -984,289 in its one filing: pretax 4,046,248,
        -- net income 3,061,959; Avino's 2022-2025). Rule 'arithmetic'; never values
        SELECT t.company_id, 'sign_flip', 'income_tax', t.period_end, 'warning',
               jsonb_build_object('rule', 'arithmetic', 'accession_no', t.accession_no,
                                  'tag', t.source_tag)
        FROM gold.quarterly_financials t
        JOIN gold.quarterly_financials p
          ON p.company_id = t.company_id AND p.metric = 'pretax_income'
         AND p.period_start = t.period_start AND p.period_end = t.period_end
        JOIN gold.quarterly_financials n
          ON n.company_id = t.company_id AND n.metric = 'net_income'
         AND n.period_start = t.period_start AND n.period_end = t.period_end
        WHERE t.company_id = ANY(p_company_ids) AND t.metric = 'income_tax' AND t.value <> 0
          AND abs(t.value) > 0.02 * abs(p.value)
          AND abs(p.value + t.value - n.value)
              <= greatest(0.01 * abs(t.value), 0.0002 * greatest(abs(n.value), abs(p.value)))
          AND abs(p.value - t.value - n.value) > 0.005 * greatest(abs(n.value), abs(p.value))
        UNION ALL
        -- 050: a negative stock-based compensation quarter is a benefit as filed (forfeitures
        -- reversing earlier expense, liability awards remeasured), not a slip, unless another filing
        -- reports the same quarter positive: info, rule 'benefit'
        -- 226: and any other line that can't be negative read negative, not only one between two
        -- of the other sign (Southwest's first quarter of 2008 buybacks, -54M between quarters of
        -- none), rule 'negative'; noninterest expense too
        SELECT company_id, 'sign_flip', metric, period_end, s.severity,
               jsonb_build_object('accession_no', accession_no)
               || CASE WHEN s.severity = 'info' THEN '{"rule": "benefit"}'::jsonb
                       WHEN NOT s.flanked THEN '{"rule": "negative"}'::jsonb
                       ELSE '{}'::jsonb END
        FROM q
        CROSS JOIN LATERAL (
            SELECT CASE WHEN q.metric = 'stock_based_compensation' AND q.value < 0
                             AND NOT EXISTS (
                                 SELECT 1 FROM silver.company_ciks k
                                 JOIN silver.financial_facts f ON f.cik = k.cik
                                 WHERE k.company_id = q.company_id
                                   AND f.metric = 'stock_based_compensation'
                                   AND f.period_end = q.period_end
                                   AND f.period_start = q.period_start AND f.value > 0)
                        THEN 'info' ELSE 'warning' END AS severity,
                   coalesce(q.value <> 0 AND q.prev_value <> 0 AND q.next_value <> 0
                            AND sign(q.value) <> sign(q.prev_value)
                            AND sign(q.prev_value) = sign(q.next_value), false) AS flanked
        ) s
        WHERE metric IN ('cost_of_revenue', 'research_and_development', 'sga',
                         'interest_expense', 'capex', 'depreciation_amortization',
                         'stock_based_compensation', 'dividends_paid', 'share_buybacks',
                         'noninterest_expense')  -- 226
          -- 226: D&A net of accretion can be negative (a bank's accretion above its depreciation)
          AND (s.flanked
               OR (value < 0 AND metric <> 'stock_based_compensation'
                   AND source_tag IS DISTINCT FROM
                       'us-gaap:DepreciationAmortizationAndAccretionNet'))
        UNION ALL
        -- 072: a spike on a line that swings by nature (cash flow subtotals, the change in cash,
        -- buybacks, dividends, income tax) is info, rule 'lumpy'; the test is 041's
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('vs_neighbours',
                                  round(value / greatest(abs(prev_value), abs(next_value)), 1),
                                  'accession_no', accession_no)
               || CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow',
                                       'change_in_cash', 'share_buybacks', 'dividends_paid',
                                       'income_tax')
                       THEN '{"rule": "lumpy"}'::jsonb ELSE '{}'::jsonb END
        FROM q
        WHERE prev_value <> 0 AND next_value <> 0 AND sign(prev_value) = sign(next_value)
          AND greatest(abs(prev_value), abs(next_value))
              <= 2 * least(abs(prev_value), abs(next_value))
          AND abs(value) >= 10 * greatest(abs(prev_value), abs(next_value))
        UNION ALL
        -- 191 (header, 3): the other way, a quarter a thousandth (or a millionth) of the two
        -- around it to within 10%: a scale slip, not a one-off (Digital Realty's shares
        -- outstanding at 2024-12-31: 336,637 between 331,347,000 and 336,743,000). Rule 'scale';
        -- vs_neighbours is the quarter over the smaller neighbour.
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('vs_neighbours',
                                  round(value / least(abs(prev_value), abs(next_value)), 7),
                                  'rule', 'scale', 'accession_no', accession_no)
        FROM q
        WHERE prev_value <> 0 AND next_value <> 0 AND value <> 0
          AND sign(prev_value) = sign(next_value)
          AND greatest(abs(prev_value), abs(next_value))
              <= 2 * least(abs(prev_value), abs(next_value))
          AND (least(abs(prev_value), abs(next_value)) / abs(value) BETWEEN 900 AND 1100
               OR least(abs(prev_value), abs(next_value)) / abs(value) BETWEEN 900000 AND 1100000)
        UNION ALL
        -- 203 (header, 1): the newest quarter (none after it) a thousandth or a millionth of the
        -- two before it, or 1,000 or 1,000,000 times them, those two agreeing within 2x: the same slip
        -- with one side to compare (Guided Therapeutics' shares outstanding at 2026-09-30: 98,188
        -- after 96,537,000 and 96,508,000). Up, it may be the two before that slipped. Rule
        -- 'scale', side 'before'; vs_neighbours is the quarter over the one before it.
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('vs_neighbours', round(value / prev_value, 7),
                                  'rule', 'scale', 'side', 'before', 'accession_no', accession_no)
        FROM q
        WHERE next_value IS NULL AND value <> 0 AND prev_value <> 0 AND prev2_value <> 0
          AND sign(prev_value) = sign(prev2_value)
          AND greatest(abs(prev_value), abs(prev2_value))
              <= 2 * least(abs(prev_value), abs(prev2_value))
          AND (least(abs(prev_value), abs(prev2_value)) / abs(value) BETWEEN 900 AND 1100
               OR least(abs(prev_value), abs(prev2_value)) / abs(value) BETWEEN 900000 AND 1100000
               OR abs(value) / greatest(abs(prev_value), abs(prev2_value)) BETWEEN 900 AND 1100
               OR abs(value) / greatest(abs(prev_value), abs(prev2_value))
                  BETWEEN 900000 AND 1100000)
        UNION ALL
        -- restatement: the period's first filing (same tag, unit, dates) said something else
        -- 251 (header, 1): a warning where it is a scale slip the series shows (scale_restated),
        -- rule 'scale', vs_median the quarter over its neighbours' median; (header, 7) or a sign
        -- slip the quarter's own figures deny (sign_restated), rule 'sign'; info otherwise
        SELECT restated.company_id, 'restatement', restated.metric, restated.period_end,
               CASE WHEN s.company_id IS NULL AND z.company_id IS NULL THEN 'info'
                    ELSE 'warning' END,  -- 072, 251
               jsonb_build_object('original_accession', original_accession,
                                  'original_filed', original_filed,
                                  'restated_accession', restated.accession_no,
                                  'restated_filed', filed,
                                  'change', change)
               || CASE WHEN s.company_id IS NOT NULL
                       THEN jsonb_build_object('rule', 'scale',
                                               'vs_median', round(s.vs_median::numeric, 7))
                       WHEN z.company_id IS NOT NULL THEN '{"rule": "sign"}'::jsonb
                       ELSE '{}'::jsonb
                  END
               -- 243: restated into a later measuring unit (IAS 29): the currency
               || coalesce((SELECT jsonb_build_object('measuring_unit', u.currency)
                            FROM gold.measuring_units u
                            WHERE u.currency = split_part(restated.unit, '/', 1)
                              AND restated.filed >= u.applies_from), '{}'::jsonb)
        FROM restated
        LEFT JOIN scale_restated s ON s.company_id = restated.company_id
         AND s.metric = restated.metric AND s.period_end = restated.period_end
        LEFT JOIN sign_restated z ON z.company_id = restated.company_id
         AND z.metric = restated.metric AND z.period_end = restated.period_end
        UNION ALL
        -- 251 (header, 2): a derived quarter that subtracted a scale slip: rule 'scale', side
        -- 'absorbed', the slipped quarter's end and vs_median (never values); info on the lines
        -- that swing by nature, as the outliers'
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('rule', 'scale', 'side', 'absorbed', 'slipped', slipped,
                                  'vs_median', round(vs_median::numeric, 4),
                                  'accession_no', accession_no)
        FROM scale_absorbed
        UNION ALL
        SELECT company_id, 'mistagged_fact', metric, period_end, 'info',  -- 072: kept out
               jsonb_build_object('rule', 'period_after_filing', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'tag', tag, 'periods', periods)
        FROM mistagged
        UNION ALL
        SELECT company_id, 'mistagged_fact', metric, period_end, 'info',  -- 072: kept out
               jsonb_build_object('rule', 'debt_above_liabilities', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'tag', tag)
        FROM debt_scale
        UNION ALL
        SELECT company_id, 'mistagged_fact', 'long_term_debt_current', period_end, 'info',
               jsonb_build_object('rule', 'debt_parts_scale', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'factor', factor)
        FROM parts_scale
        UNION ALL
        SELECT company_id, 'mistagged_fact', 'cet1_ratio', period_end, 'info',  -- 193: kept out
               jsonb_build_object('rule', 'regulatory_threshold', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'tag', tag)
        FROM cet1_threshold
        UNION ALL
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('missing_from', period_start - gap + 1,
                                  'missing_to', period_start - 1, 'repeated', years)
        FROM repeated_gap
        WHERE years >= 3
        UNION ALL
        SELECT company_id, 'net_debt_gap', 'net_debt', period_end, 'info',  -- 072: coverage
               jsonb_build_object('investments_end', investments_end)
        FROM net_debt_gap
        UNION ALL
        -- 072: the tags, the factor (the other tag's figure over gold's) and the filing; never the
        -- values (014's rule for detail)
        SELECT company_id, 'tag_disagreement', metric, period_end, 'warning',
               jsonb_build_object('rule', rule, 'tag', tag, 'other_tag', other_tag,
                                  'factor', round(factor, 6)::float8, 'accession_no', accession_no,
                                  'form', form, 'filed', filed, 'period_start', period_start)
        FROM disagree
        UNION ALL
        -- 074: the filing's own statement prints, unambiguously, another figure than the one gold
        -- holds and the filing states (ops.statement_comparisons: own, clear). The line, the
        -- factor (gold's over the printed), the filing; never the values (014's rule).
        SELECT company_id, 'statement_mismatch',
               CASE WHEN line = 'liabilities_and_equity' THEN 'total_assets' ELSE line END,
               gold_end, 'warning',
               jsonb_build_object('rule', rule, 'line', line,
                                  'factor', round(gold / printed, 6)::float8,
                                  'accession_no', accession_no, 'form', form, 'filed', filed)
        FROM stmt
        WHERE NOT agree AND own AND clear AND printed <> 0
        UNION ALL
        -- 167: the filing's inline XBRL prints, at the fact's own line, a number the fact doesn't
        -- equal (to the printed precision). The tag, the factor (the fact over the printed), the
        -- filing and the section; never the values (014's rule).
        SELECT company_id, 'printed_mismatch', metric, period_end, 'warning',
               jsonb_build_object('tag', tag, 'factor', round(factor, 6)::float8,
                                  'accession_no', accession_no, 'form', form, 'filed', filed,
                                  'section_key', section_key, 'period_start', period_start,
                                  'facts', facts)
        FROM misprinted
        UNION ALL
        -- 248: a derived quarter its company's results release prints as another figure. The
        -- tag, the factor (gold's over the printed) and its change, the release and the table it
        -- prints the quarter in (section/table/row: a reader's misread shows there), the witness;
        -- never the values. Info where the release's months before the quarter are gold's and its
        -- year changed after it within 244's margin (gold serves the audited year by design)
        SELECT company_id, 'release_quarter', metric, period_end,
               CASE WHEN witness = 'months_before' AND within_244 THEN 'info' ELSE 'warning' END,
               jsonb_build_object('tag', source_tag, 'factor', round(factor, 6)::float8,
                                  'witness', witness,
                                  'deviation', round(factor - 1, 4)::float8,
                                  'accession_no', accession_no, 'form', form, 'filed', filed,
                                  'printed_at', printed_at,
                                  'period_start', period_start, 'releases', printed_in)
        FROM release_quarter
    )
    INSERT INTO ops.quality_findings
        (company_id, check_name, metric, period_end, severity, detail, run_id)
    SELECT company_id, check_name, metric, period_end, severity, detail, run
    FROM findings
    ON CONFLICT DO NOTHING;
    GET DIAGNOSTICS n = ROW_COUNT;

    UPDATE ops.quality_runs SET findings = n, by_check = coalesce((
        SELECT jsonb_object_agg(check_name, c)
        FROM (SELECT check_name, count(*) AS c FROM ops.quality_findings
              WHERE run_id = run GROUP BY check_name) x), '{}')
    WHERE run_id = run;

    -- 072: and the gold figures checked (quarters, TTM and computed), for findings per 1,000
    -- 074: and the confidence mark's inputs (gold.company_confidence): statement lines compared
    -- and agreeing, the core figures at the latest period, what kind of entity it is
    INSERT INTO ops.quality_companies (company_id, run_id, checked_at, errors, warnings, figures,
                                       statements_checked, statements_agreed,
                                       statements_differ_at, core_figures, entity)
    SELECT c.company_id, run, now(),
           count(f.*) FILTER (WHERE f.severity = 'error'),
           count(f.*) FILTER (WHERE f.severity = 'warning'),
           (SELECT count(*) FROM gold.quarterly_financials g WHERE g.company_id = c.company_id)
           + (SELECT count(*) FROM gold.derived_financials g WHERE g.company_id = c.company_id),
           s.checked, s.agreed,
           max(f.period_end) FILTER (WHERE f.check_name = 'statement_mismatch'),
           ops.core_figures(c.company_id),
           ops.entity_kind(c.company_id, c.sic)
    FROM silver.companies c
    CROSS JOIN LATERAL (
        SELECT count(*) FILTER (WHERE x.agree OR (x.own AND x.clear)) AS checked,
               count(*) FILTER (WHERE x.agree) AS agreed
        FROM ops.statement_comparisons(ARRAY[c.company_id]) x
    ) s
    LEFT JOIN ops.quality_findings f ON f.company_id = c.company_id
    WHERE c.company_id = ANY(p_company_ids)
    GROUP BY c.company_id, c.sic, s.checked, s.agreed
    ON CONFLICT (company_id) DO UPDATE SET run_id = EXCLUDED.run_id,
        checked_at = EXCLUDED.checked_at, errors = EXCLUDED.errors,
        warnings = EXCLUDED.warnings, figures = EXCLUDED.figures,
        statements_checked = EXCLUDED.statements_checked,
        statements_agreed = EXCLUDED.statements_agreed,
        statements_differ_at = EXCLUDED.statements_differ_at,
        core_figures = EXCLUDED.core_figures, entity = EXCLUDED.entity;

    RETURN n;
END
$$;

-- 6. gold.knowledge_facts: 165's body, the edits marked 253 (header, 2) ---------------------------
CREATE OR REPLACE FUNCTION gold.knowledge_facts(p_company_id text)
RETURNS TABLE (filed date, facts bigint, ids numeric)
LANGUAGE sql STABLE AS $$
    SELECT x.filed, count(*), sum(x.fact_id)
    FROM (
        SELECT f.filed, f.fact_id
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        WHERE k.company_id = p_company_id
        UNION
        SELECT f.filed, f.fact_id
        FROM silver.company_ciks k
        JOIN bronze.filing_xbrl x ON x.entity_cik = k.cik
        JOIN silver.financial_facts f ON f.accession_no = x.accession_no AND f.cik <> x.entity_cik
        WHERE k.company_id = p_company_id
        UNION  -- 165: a release's figures (negative: never a silver fact's id)
        SELECT r.filed, -f.figure_id
        FROM gold.release_owners(ARRAY[p_company_id]) k  -- 253 (header, 2)
        JOIN silver.release_reads r ON r.accession_no = k.accession_no
        JOIN silver.release_figures f ON f.accession_no = r.accession_no
    ) x
    GROUP BY x.filed
$$;

-- 7. ops.company_backlog: 232's body, the edits marked 253 (header, 2) ----------------------------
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
           -- 253: or one it filed with other registrants, stored under another's CIK (header, 2)
           OR (p_kind = 'gold' AND EXISTS (
                  SELECT 1 FROM silver.company_ciks x
                  JOIN silver.filings fl ON fl.cik = x.cik AND fl.form IN ('6-K', '6-K/A')
                  JOIN silver.release_reads r ON r.accession_no = fl.accession_no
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

-- 8. The versions; the catch-ups that rebuild every company wait for the owner (header, 3) -------
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 253';

CREATE OR REPLACE FUNCTION ops.check_financials_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 253';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known', 'check_financials');
