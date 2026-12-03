-- Three ways gold read a figure from a filing that gives it for another purpose than the period's
-- own report (db/DESIGN.md "198"). Found and measured on hermes 2026-12-03, read-only; the new body
-- run inline beside 184's on hermes' facts.
--
-- 1. Equity for a day from a filing with no balance sheet that day. best_facts reads each tag's
--    figure for a date from the latest filing to give it, and a 10-Q's or 10-K's equity statement
--    gives balances for days its balance sheet doesn't: opening balances after a new standard
--    (Strategy's Q3 2026 10-Q gives 2024-12-31's equity after ASU 2023-08 as 30,976M, beside the
--    10-K's total assets of 25,844M and liabilities of 7,614M: its own equity was 18,230M), the
--    accounting acquirer's after a reverse merger (Mechanics Bancorp), or a mis-dated one (H&R
--    Block's -550.9M at 2025-03-31, its 2025-09-30 balance). Gold then served a balance sheet whose
--    equity was another day's, another basis' or another company's, and debt to equity and ROE
--    read it. Equity from a filing that gives no total assets for the day now ranks after one that
--    does. Over all history 8,495 equity values change at 2,398 companies (676 at 366 since 2025;
--    111,034 more are re-read from a balance sheet with the same value). Against gold's assets less
--    liabilities that day, 6,240 come closer and 993 move away; 1,797 start to balance within 2% of
--    assets and 250 stop (where the balance sheet's own equity is the slip: Guided Therapeutics'
--    10-Q tags -5,028 beside -5,028,000 of assets less liabilities).
-- 2. An 8-K with another company's statements. A merger 8-K or an 8-K/A under Item 9.01 presents
--    the partner's or the acquired business's statements, tagged under the filer's CIK, and gold
--    read them as the filer's because they were filed later. Essential Utilities' 8-K of
--    2026-03-25 carries American Water's: total assets 32,830M at 2024-12-31 against its own
--    18,027M, and its years' net income (1,111M for 2025 against its own 616M), from which gold
--    derived fiscal Q4s, so the latest TTM net income read 1,061M (about 567M from its own
--    filings). Amcor's (Berry's), Neuronetics' (Greenbrook TMS's), Pinnacle's, Akari's alike. 177
--    ranks a merger registration statement (S-4, F-4) after the company's own filings and drops
--    its figures for a day that contradicts the company's own report. An 8-K whose total assets
--    for some day lie more than 5% outside every value the company's own reports (10-K, 10-Q,
--    20-F, 40-F) give that day is another company's statements too: none of its figures is read
--    for a day the company's own reports give any figure for (Essential's own filings tag no
--    capex line gold maps, so American Water's capex was read), and for any other day it ranks
--    after every other filing. 69 8-Ks at 57 companies; gold reads 1,324 quarterly rows from them
--    (45 since 2025) and 1,452 derived ones. They include de-SPAC "super 8-Ks" (the target's
--    history beside the SPAC's own trust balance) and recasts (eHealth's ASC 606 8-K of 2018,
--    Western Midstream's common-control combination of 2019): for a day the company reported,
--    its own figures are read as filed then, unless a later report gives the day the recast or
--    the target's figure; a day only the 8-K covers (a target's years before the SPAC) keeps
--    the 8-K's.
-- 3. A 10-Q's quarter under another date. H&R Block's Q1 FY2027 10-Q (quarter to 2026-09-30) tags
--    its own Jul-Sep losses as Jan-Mar 2026 (-188.5M) and its year-ago Jul-Sep as Jan-Mar 2025
--    (-165.8M), and gold read them over the Jan-Mar quarters' own 10-Qs (847.9M and 722.3M): its
--    latest TTM net income read -325.4M instead of about 711M. 172 (2) ranks a 10-Q's whole-year
--    figure after an annual report's; a 10-Q's figure for a quarter neither its own nor the one a
--    year before, equal to its own (or the year before's) figure of the tag, unit and value, ranks
--    so too. A 10-Q's equity statement repeats earlier quarters' net income as filed: those are
--    other values, or the period's own filing agrees, and nothing moves. Since 2024: 40 gold
--    quarter rows at 24 companies where the quarter's own filing says otherwise (H&R Block's net
--    income; EPS, share counts and dividends at the others).
-- 4. Net income with material noncontrolling interests (found in the second re-survey). net_income
--    reads NetIncomeLoss, then us-gaap ProfitLoss (priority 2), then the common holders' share
--    (NetIncomeLossAvailableToCommonStockholdersBasic, 5), so a filer that never tags NetIncomeLoss
--    had its consolidated profit, noncontrolling interests included, served as its net income:
--    Interactive Brokers' Q3 2026 1,348M where its own share is 314M (its EPS of 0.69 on 454M
--    shares), a TTM of 5,058M for 1,177M, ROE 89% on its own 6,215M of equity. NextDecade,
--    Freeport-McMoRan, Tenet and others alike. Where total equity with noncontrolling interests is
--    more than 15% above the parent's at the period's end and the period has the common holders'
--    share, ProfitLoss now ranks after it (5.5). Preferred dividends alone don't move it
--    (Occidental's ProfitLoss stands: its noncontrolling interests are 1.5% of equity). On
--    hermes' facts 737 quarters at 64 companies change (443 by more than 20%, 183 since 2024).
-- 5. gold.rules_version() 198. The gold and known catch-ups stay paused: the one rebuild the owner
--    starts for 172 to 198 takes this too. Speed, inline on hermes for 8 companies: 4.5-5.2 s,
--    184's body 4.5-5.1 s (two more windows over the sort best_facts does already).
--
-- Locks on hermes: a function replaced (catalog only), gold.rules_version, two ops.catchup rows.
-- Backout: db/backout/balance_sheet_198.sql (184's body); the guards are regenerated (the newest
-- file's carries this body's md5).

SET LOCAL lock_timeout = '3s';

-- 1. gold.best_facts: 184's body, the edits marked 198 (header, 1-4) ----------------------------
CREATE OR REPLACE FUNCTION gold.best_facts(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS TABLE (company_id text, metric text, tag text, taxonomy text, unit text, period_start date,
               period_end date, period_type text, value numeric, accession_no text, form text,
               filed date, ingested_at timestamptz, cik text, priority numeric, additive boolean,
               basis_value numeric, basis_accession text)  -- 172
LANGUAGE sql STABLE AS $$
    -- 172: every usable version of each tag's figures (header, 1-3)
    WITH versions AS MATERIALIZED (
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
               -- 198 (1): equity for a day from a filing with no balance sheet that day (no
               -- total assets for it): an equity statement's balance, ranked after a balance
               -- sheet's, so equity is the balance sheet's that gives the day's assets and
               -- liabilities (Strategy's Q3 2026 10-Q gives 2024-12-31's equity after ASU
               -- 2023-08, 30,976M beside the 10-K's assets of 25,844M)
               v.metric = 'stockholders_equity' AND v.period_type = 'instant'
               AND NOT coalesce(v.balance_sheet, false) AS equity_aside
        FROM (
            SELECT w.*,
                   -- 177 (1): where one of its figures for a period contradicts the company's
                   -- own report (any 10-K, 10-Q, 20-F or 40-F's value for the tag, unit and
                   -- period, by more than rounding), a merger statement's figures for that period
                   -- are another company's: none is read, even where nothing else gives one
                   bool_or(w.contradicts) OVER (
                       PARTITION BY w.company_id, w.accession_no, w.period_end) AS contradicted,
                   -- 198 (1): the filing gives total assets for the day: a balance sheet
                   bool_or(w.metric = 'total_assets') OVER (
                       PARTITION BY w.company_id, w.accession_no, w.period_end) AS balance_sheet,
                   -- 198 (2): an 8-K with another company's total assets, whichever day
                   bool_or(w.foreign_assets) OVER (
                       PARTITION BY w.company_id, w.accession_no) AS foreign_8k,
                   -- 198 (2): the company's own reports give some figure for the day
                   bool_or(coalesce(w.form, '') ~ '^(10-K|10-Q|20-F|40-F)') OVER (
                       PARTITION BY w.company_id, w.period_end) AS own_day,
                   -- 198 (3): the filing's own quarter, or the one a year before (within 7 days)
                   w.period_type = 'quarter'
                   AND (abs(w.period_end - w.filing_quarter_end) <= 7
                        OR abs(w.period_end - (w.filing_quarter_end - interval '1 year')::date)
                           <= 7) AS own_quarter
            FROM (
                SELECT u.*,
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
                       -- 198 (3): the filing's latest quarter: its own
                       max(u.period_end) FILTER (WHERE u.period_type = 'quarter') OVER (
                           PARTITION BY u.company_id, u.accession_no) AS filing_quarter_end
                FROM gold.usable_facts(p_company_ids, p_as_of) u  -- 085
                WINDOW own AS (PARTITION BY u.company_id, u.tag, u.unit, u.period_start,
                                            u.period_end)
            ) w
        ) v
        WHERE NOT v.year_as_quarter
          AND NOT v.nil_count  -- 184
          AND NOT coalesce(v.contradicted, false)  -- 177 (1): only a merger statement's are
          -- 198 (2): such an 8-K's figures for a day the company's own reports give figures for
          AND NOT (coalesce(v.foreign_8k, false) AND coalesce(v.own_day, false))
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
                   CASE WHEN v.period_type IN ('quarter', 'ytd') THEN v.period_end - 7 END AS k,
                   NULL::text AS year_key
            FROM versions v
            UNION ALL
            -- a restating year's key has no filing day: its periods have no year's basis
            SELECT y.company_id, y.metric, y.tag, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, y.period_end,
                   to_char(y.period_end, 'YYYYMMDD') || to_char(y.period_start, 'YYYYMMDD')
                       || CASE WHEN y.restating THEN '' ELSE to_char(y.filed, 'YYYYMMDD') END
            FROM year_bases y
        ) x
    ),
    tag_latest AS (
        SELECT DISTINCT ON (u.company_id, u.metric, u.tag, u.period_start, u.period_end)
               u.company_id, u.metric, u.tag, u.taxonomy, u.unit, u.period_start, u.period_end,
               u.period_type, u.value, u.accession_no, u.form, u.filed, u.ingested_at, u.cik,
               u.priority, u.additive, u.first_filed, u.merger_statement,  -- 177 (1)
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
                   first_value(u.value) OVER (k ORDER BY u.quarterly_year, u.merger_statement,
                                                         u.equity_aside,  -- 198 (1)
                                                         u.filed DESC, u.accession_no DESC, u.cik)
                       AS latest_value,  -- 177 (1): a merger statement's last
                   -- 172 (1): the latest filed by the year's day (none filed by then: the latest)
                   first_value(u.value) OVER (k ORDER BY u.filed > u.year_filed,
                                                         u.merger_statement,  -- 177 (1)
                                                         u.filed DESC, u.accession_no DESC, u.cik)
                       AS basis_value,
                   first_value(u.accession_no) OVER (k ORDER BY u.filed > u.year_filed,
                                                                u.merger_statement,  -- 177 (1)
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
                 u.quarterly_year,  -- 172 (2), 198 (3)
                 u.merger_statement,  -- 177 (1), 198 (2)
                 u.equity_aside,  -- 198 (1)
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
    ranked AS (  -- 077: the order tags are believed in; priority, but for that rule
        SELECT t.*,
               -- 198 (4): consolidated profit where noncontrolling interests are material at the
               -- period's end and the common holders' share is tagged for it: after that share
               CASE WHEN t.metric = 'net_income' AND t.taxonomy = 'us-gaap' AND t.tag = 'ProfitLoss'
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
$$;

-- 2. The rules' version; the catch-ups that rebuild every company wait for the owner (header, 4) --
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 198';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
