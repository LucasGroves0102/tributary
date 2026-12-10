-- A 10-Q's balance-sheet figure under another quarter's date (the owner's decision 47, seen by the
-- second review of 257, 2026-12-06).
--
-- gold.best_facts reads each tag's figure for a day from the latest filing to give it. Some 10-Qs
-- tag a balance-sheet figure of one of their own columns also under another date, most often the
-- quarter a year before (a context slip), and as the later filing it won over that quarter's own
-- 10-Q:
-- - Mediaco's Q1 2025 10-Q (0001784254-25-000008) tags its 2024-12-31 total assets, 325,501,000,
--   also at 2024-03-31, where its Q1 2024 10-Q (0001784254-24-000009) gives 96,954,000: gold
--   served 325,501,000 for 2024-03-31, before the company bought Estrella.
-- - H&R Block's 10-Q for the quarter to 2026-09-30 gives its September equity, -242,334,000, also
--   at 2026-03-31 (the March 10-Q's own -24,372,000; 198 (1) already ranked it after, having no
--   total assets that day).
-- 198 (3) ranks a 10-Q's quarter under another date, equal to its own quarter's figure, after the
-- quarter's own filing; nothing did so for a balance sheet figure.
--
-- 1. gold.best_facts (257's body, the edits marked 263): a 10-Q's (10-Q, 10-Q/A, 10-QT) figure in
--    money for a day that is neither of its balance sheet days, equal (tag, unit, value) to its own
--    figure for one of them, ranks after any other filing's figure of the tag for the day (198
--    (3)'s rank, quarterly_year). Its balance sheet days, within 7 days: its own quarter's end (198
--    (3)'s latest quarter) and the day before its year to date began (the earliest start of a
--    quarter or year to date of up to 290 days ending with that quarter: the annual balance sheet
--    it compares with). Why so:
--    - The evidence is the copy, not the date: a 10-Q legitimately prints other days (a cash flow
--      statement's year-ago cash, an equity statement's opening balances, a retailer's year-ago
--      balance sheet), each a figure of its own. A figure equal to the filing's own column is that
--      column under another date; two real balances agreeing to the unit is rare in money.
--    - Money only: share counts repeat legitimately (no issuance in a year: 489 of the 798 count
--      figures the rule would judge give the same count as the day's other filings) and a later
--      count can be a split's restatement; their 124 changes at 97 companies stay the owner's
--      call.
--    - Ranked after, not left out: where no other filing gives the tag for the day the figure
--      stays (639 such figures at 390 companies), as 198 (3)'s; most are constants (a note's face
--      amount, a shell's cash). Within the tag, as 198 (3): another tag of the metric isn't
--      preferred (121 of those 639 have one in the day's own filing, mostly cash with restricted
--      cash and debt face amounts, where the constant is likely real).
-- 2. gold.rules_version() 263. ops.check_financials doesn't change: its version stays 257. The
--    gold, known and check_financials catch-ups pause with it: rebuilding every company is the
--    owner's run (as 257, header 3), not a deploy's.
--
-- Measured on hermes (2026-12-07, read-only). Over every company's silver facts (ten queries by
-- company hash; each tag's pick taken as its latest filing, the rule's figures last): 1,007 money
-- figures at 566 companies change value, 855 of them to the day's own 10-Q or 10-K (the filing
-- whose own period ends that day) and 152 to another filing's figure for the day (a comparative,
-- an amendment); 687 at the quarter a year before, 121 since 2025. By metric: total assets 388,
-- cash 124, long-term debt 101, inventory 97, stockholders' equity 82, current debt 52, receivables
-- 49, contract liabilities 63, the rest 51. 1,249 more figures at 386 companies keep their value
-- and cite the earlier filing instead. No reference set row's company, metric and day is among
-- them. The rule emulated over every golden fixture's payload (locally, the survey's latest-filing
-- pick): three figures change value, none asserted by a test (Titan's 2017-09-30 cash, Moelis'
-- 2025-06-30 contract liabilities, H&R Block's 2026-03-31 equity, which 198 (1) already ranks
-- after), and Duke's 2025-12-31 total assets only its citation (the fixture cuts its Q1 2026
-- 10-Q's own quarter).
-- The survey against both bodies run inline (all on 2026-12-07) for 60 companies, 30 random of the
-- 566 and 30 random of every company with gold: 46 figures change value and 2 only their citation,
-- every one an instant the survey names (5 figures at 3 of the random 30); 7 it names don't change,
-- another of gold's rules picking the day's figure, so about 870 change in all. No duration and no
-- other row changes. Mediaco's 2024-03-31 total assets read 96,954,000 (0001784254-24-000009) for
-- 325,501,000 (0001784254-25-000008), also as of 2025-06-01; KBR's 2024-03-29, 2024-06-28 and
-- 2024-09-27 their own 10-Qs' 5,623M, 5,764M and 6,781M for the year end's 6,663M; Southern Co's
-- 2011-06-30 56,023M for 59,267M. Gold stored on hermes serves Mediaco's and KBR's copies today.
-- Cost unchanged: each body alone, inline, warm (257 / 263, ms): Mediaco 482 / 510, Apple 1,240 /
-- 1,281, JPMorgan 1,092 / 1,120, KKR 804 / 815, Southern Co 972 / 972, GE 1,563 / 1,501; with hash
-- and merge joins off 507 / 512, 1,555 / 1,566, 1,318 / 1,387, 777 / 817, 1,106 / 1,156, 1,762 /
-- 1,805. Same row counts; Apple's, JPMorgan's, KKR's and GE's rows identical.
--
-- Locks: one function replaced (same signature), the version function, one ops.catchup UPDATE.
-- No SEC request.
-- Backout: db/backout/copied_instants_263.sql (257's best_facts; the version stays 263).

SET LOCAL lock_timeout = '3s';

-- 1. 257's gold.best_facts, the edits marked 263 (header, 1) ------------------------------------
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
               -- 263: a 10-Q's money figure for a day that is neither of its balance sheet days,
               -- equal to its own figure of the tag and unit for one of them: that day's figure
               -- under another date (Mediaco's Q1 2025 10-Q tags its 2024-12-31 total assets,
               -- 325,501,000, also at 2024-03-31, where its Q1 2024 10-Q gives 96,954,000),
               -- ranked after any other filing's figure of the tag for the day (198 (3)'s rank)
               OR (coalesce(v.form, '') ~ '^10-Q' AND v.period_type = 'instant' AND v.value <> 0
                   AND v.unit ~ '^[A-Z]{3}$' AND NOT coalesce(v.own_instant, false)
                   AND coalesce(bool_or(v.own_instant) OVER (
                       PARTITION BY v.company_id, v.accession_no, v.tag, v.unit, v.value), false))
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
                           <= 7) AS own_quarter,
                   -- 263: an instant on one of the filing's two balance sheet days (within 7
                   -- days): its own quarter's end, or the day before its year to date began
                   w.period_type = 'instant'
                   AND (abs(w.period_end - w.filing_quarter_end) <= 7
                        OR abs(w.period_end - (w.filing_year_start - 1)) <= 7) AS own_instant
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
                           AS eps_unsigned_here,
                       -- 263: the first day of the filing's year to date (its quarter's or year
                       -- to date's of up to 290 days ending with its own quarter, 198 (3)'s): the
                       -- day after the annual balance sheet it compares its own with
                       min(w0.period_start) FILTER (
                           WHERE w0.period_type IN ('quarter', 'ytd')
                             AND w0.period_end - w0.period_start <= 290
                             AND abs(w0.period_end - w0.filing_quarter_end) <= 7) OVER fl
                           AS filing_year_start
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
                     u.quarterly_year,  -- 172 (2), 198 (3), 263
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
    -- 257: each filing's stockholders' equity and its total equity with noncontrolling interests
    -- for a day, where it gives both (us-gaap StockholdersEquity beside
    -- StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest; ifrs-full
    -- EquityAttributableToOwnersOfParent beside Equity) and they are plausibly the two: of one sign,
    -- the smaller at least a tenth of the larger. A parent's line of the other sign, a sliver or
    -- ten times the total is another figure tagged as the parent's (National Fuel Gas'
    -- -76,153,000 beside 2,752,813,000, InflaRx's issued capital of 3,050,270 beside 105,280,996,
    -- eToro's 16,055,650,000 beside 1,394,590,000), never evidence
    equity_pairs AS MATERIALIZED (
        SELECT p.*
        FROM (
            SELECT v.company_id, v.taxonomy, v.unit, v.accession_no, v.period_end,
                   max(v.value) FILTER (WHERE v.tag IN ('StockholdersEquity',
                                                        'EquityAttributableToOwnersOfParent'))
                       AS parent,
                   max(v.value) FILTER (
                       WHERE v.tag IN ('StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest',
                                       'Equity')) AS total
            FROM versions v
            WHERE v.metric = 'stockholders_equity' AND v.period_type = 'instant'
            GROUP BY v.company_id, v.taxonomy, v.unit, v.accession_no, v.period_end
        ) p
        WHERE sign(p.parent) = sign(p.total) AND p.parent <> 0
          AND least(abs(p.parent), abs(p.total)) >= 0.1 * greatest(abs(p.parent), abs(p.total))
    ),
    picked AS MATERIALIZED (  -- 240: 225's picks, as its final SELECT made them
        SELECT DISTINCT ON (x.company_id, x.metric, x.period_start, x.period_end)
               x.company_id, x.metric, x.tag, x.taxonomy, x.unit, x.period_start, x.period_end,
               x.period_type, x.value, x.accession_no, x.form, x.filed, x.ingested_at, x.cik,
               x.priority, x.additive, x.basis_value, x.basis_accession,  -- 172
               x.original_value, x.year_versions  -- 221
        FROM judged x  -- 080
        WHERE NOT (x.fallback AND (x.value <= 0 OR NOT x.fallback_readable))  -- 080
          -- 257: total equity with noncontrolling interests is no stockholders' equity where the
          -- company's nearest day with a pair on or before the figure's and its nearest after
          -- (each within 400 days, the same unit; one side where the other has none) both show
          -- noncontrolling interests more than 5% of the figure less them, by every filing's pair
          -- those days: read as the parent's equity, it would be that far off. Both sides, so
          -- interests that arise after a day (an acquisition: Mediaco's 2024-03-31, its
          -- 2023-12-31 pair equal, its 2024-06-30 one after Estrella) or end before it leave it
          -- read. KKR's 10-Qs tag only the total (60,411,021,000 at 2023-06-30), printing the
          -- parent's 19,981,567 thousand beside noncontrolling interests of 40,429,454 thousand.
          -- The parent's line, if any filing gives it for the day, is read instead; a pair of
          -- either taxonomy judges a total of either
          AND NOT (x.metric = 'stockholders_equity'
                   AND ((x.taxonomy = 'us-gaap'
                    AND x.tag = 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest')
                   OR (x.taxonomy = 'ifrs-full' AND x.tag = 'Equity'))
                   AND coalesce((SELECT bool_and(abs(e.total - e.parent)
                                                 > 0.05 * abs(x.value - (e.total - e.parent)))
                                 FROM equity_pairs e
                                 WHERE e.company_id = x.company_id AND e.unit = x.unit
                                   AND e.period_end IN (
                                       (SELECT max(n.period_end) FROM equity_pairs n
                                        WHERE n.company_id = x.company_id AND n.unit = x.unit
                                          AND n.period_end <= x.period_end
                                          AND n.period_end >= x.period_end - 400),
                                       (SELECT min(n.period_end) FROM equity_pairs n
                                        WHERE n.company_id = x.company_id AND n.unit = x.unit
                                          AND n.period_end > x.period_end
                                          AND n.period_end <= x.period_end + 400))), false))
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

-- 2. The version; the catch-ups that rebuild every company wait for the owner (header, 2) -------
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 263';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known', 'check_financials');
