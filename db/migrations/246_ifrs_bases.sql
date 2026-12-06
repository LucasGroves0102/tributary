-- An IFRS filing's us-gaap note line, and a net income quarter across the bases of the
-- non-controlling interests (findings 170 and 171, the final re-survey, 2026-12-05).
--
-- 1. gold.best_facts (245's body): a us-gaap figure an IFRS filing gives beside its own
--    ifrs-full figure for the metric and period, at another value, ranks after the metric's every
--    other tag for that period. Such a figure is a note's line tagged in the US taxonomy, never the
--    statements' (the filing's statements are ifrs-full): Coca-Cola FEMSA's 20-F of 2024 tags its
--    segment note's external revenues Revenues (2023: 236,635M; its revenue, ifrs-full
--    RevenueFromContractsWithCustomers, 245,088M); KEPCO's 20-Fs tag their cash generated from
--    operations, before interest and taxes paid,
--    NetCashProvidedByUsedInOperatingActivitiesContinuingOperations (2017: 15,250,677M; net cash
--    from operating activities 11,249,894M); ENI's 20-F of 2019 tags NetIncomeLoss 36M for 2016
--    (its loss, ifrs-full ProfitLoss, -1,457M). A us-gaap tag's priority was above every ifrs-full
--    one's, so gold read the note. "Another value" excludes one figure: within 0.5%, the same
--    figure a thousand or a million times larger (222's scale pairs, 064's and 222's rules), and
--    one size with the other sign (finding 172's sign slips, which aren't a note's). The tag ranks
--    last in every filing for that period, not only the one that gave both.
-- 2. gold.quarterly_candidates (244's body): no net income quarter derived across bases. A quarter
--    derived from a year-to-date, and a fiscal Q4 from three quarters, read each side's basis
--    from its own line: a release figure the owners' where the reader read its line attributable
--    to them (silver.release_figures.attributable), else unsaid; an XBRL figure by its tag, as
--    240's income_years reads it (ProfitLoss the total; NetIncomeLoss,
--    ProfitLossAttributableToOwnersOfParent and NetIncomeLossAvailableToCommonStockholdersBasic
--    the owners'). Where the two sides are on different bases and the company's year holding the
--    quarter gives its net income in total and the owners' more than 2% apart (240's
--    gold.minority_shares and its materiality; with no such year, its equity at the first date
--    within a year after the quarter's end), the difference is neither, and the quarter is left
--    out: a gap, unless another candidate gives it (a reported quarter, another derivation).
--    Nothing is converted, and with no evidence nothing is left out. Coca-Cola FEMSA's H1 2019 is
--    tagged only as its consolidated net income (ProfitLoss 6,356M; the controlling interest's
--    6,087M untagged), its Q1 release gives the owners' 2,590M: Q2 read 3,766M where the owners'
--    is 3,497M; its nine months are the owners' 10,095M (10,462M in total), so Q3 read 3,739M where
--    the owners' is 4,008M. Its 2019 net income: 12,630M in total, 12,101M the owners' (4.2%).
--    XBRL alone does it too, where best_facts picks each period's tag apart: Aon's 2020 is
--    NetIncomeLoss 1,969M, its nine months ProfitLoss 1,484M (198's rule ranks ProfitLoss after
--    the common holders' share only where equity shows material non-controlling interests): Q4
--    read 485M, the owners' 524M (1,969M less 1,445M), the total 534M. 240 tests a release figure
--    against the year's basis; 239's basis rule tests a release's year against gold's. Neither
--    reads the two sides of one subtraction.
-- 3. gold.rules_version() 246. Not scoped: every company built at 245 or before is rebuilt by the
--    gold and known catch-ups, which stay paused (the owner's one rebuild: on hermes every company
--    is built at 225 or before, so scoping would save nothing there). ops.check_financials is
--    unchanged: a quarter left out by item 2 is its generic `series_gap` (info, 072: coverage).
--
-- Measured on hermes (2026-12-05, read-only, inline):
-- Item 1, 245's gold.best_facts against item 1's body (240's too: the same rows) at the 32
-- companies whose IFRS filings give a us-gaap figure beside an ifrs-full one for a metric and
-- period at another value: 85 picks change at 28 companies, 78 to another figure, 5 in and 2 out
-- (Formula Systems' release quarters, which 240's basis rule tests against its years). KEPCO's
-- operating cash flow 2015-2020 move to the statement's net cash; Coca-Cola FEMSA's revenue
-- 2021-2023 to its income statement's; ENI's net income 2016-2018 to the owners' (-1,464M, 3,374M,
-- 4,126M; the us-gaap 36M, 44M, 129M); cash at Shinhan, KB Financial, LATAM, ASUR, Corporación
-- América and four others from us-gaap parts (CashAndDueFromBanks,
-- CashAndCashEquivalentsAtCarryingValue) to ifrs-full cash and cash equivalents; stock-based
-- compensation from a part to the cash flow statement's total; depreciation alone to depreciation
-- and amortization; Formula Systems' years to the owners' basis, and with them the release quarters
-- 240's basis rule tests. Shinhan's 2019 cash becomes the figure its 2023 20-F gives (23,092,227M;
-- its 2020-2022 20-Fs 8,579,174M): the latest version, best_facts' existing rule, now read on the
-- statement's tag.
-- Item 2, 244's gold.quarterly_candidates over 240's best_facts against item 2's body over the
-- same: at the 107 companies whose net income figures include a release's and name both bases,
-- every one, 5 quarters leave gold at 4 (Coca-Cola FEMSA's Q2 and Q3 2019, Formula Systems' Q4
-- 2018, ATA's Q1 2017, Waldencast's Q2 2022); at a sample of 600 of the other 3,236 companies with
-- evidence of non-controlling interests, 29 at 20, 8 of them given instead by another candidate
-- (6 a reported quarter, the common holders' share: Welltower's Q4 2012 90.6M for 104.8M,
-- Macerich's, Sterling's, Texas Roadhouse's, Enovis'; 2 another derivation: EchoStar's Q4 2024
-- 335.2M for 340.1M). Each left out subtracts one basis from the other at a company whose year
-- gives them more than 2% apart (Aon's Q4 2020 above, 7.5% under the owners' quarter; Sempra's Q4
-- 2021 and 2022, PNC's Q4 2009, Simon Property's Q4 2008, Permian Resources' Q4 2017-2019).
-- Across all 3,343 companies, by the sample: about 160 quarters leave, about 115 of them gaps, at
-- about 110 companies.
-- Timed inline, four times each (244's quarterly_candidates over 240's best_facts, and 246's over
-- 246's, counted): 8 US filers 11.0-13.7 s and 12.6-13.7 s; 8 of the changed IFRS filers 2.3-2.6 s
-- and 2.7-3.0 s. Item 1 joins the IFRS figures first: a self-join of the versions ran past 300 s
-- on the US filers, which give none.
--
-- Locks on hermes: two functions replaced (same signatures: CREATE OR REPLACE), one replaced
-- (rules_version), two ops.catchup rows. No SEC request. Backout: db/backout/ifrs_bases_246.sql
-- (245's and 244's bodies); the guards are regenerated.

SET LOCAL lock_timeout = '3s';

-- 1. gold.best_facts: 245's body, the edits marked 246 (1) (header, 1) -------------------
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
        SELECT DISTINCT ON (u.company_id, u.metric, u.tag, u.period_start, u.period_end)
               u.company_id, u.metric, u.tag, u.taxonomy, u.unit, u.period_start, u.period_end,
               u.period_type, u.value, u.accession_no, u.form, u.filed, u.ingested_at, u.cik,
               u.priority, u.additive, u.first_filed, u.merger_statement,  -- 177 (1)
               u.revenue_part,  -- 215 (3)
               -- 172 (1): what the period's filings gave by the day its year was filed, where a
               -- later filing changed it: the year's own basis
               CASE WHEN u.basis_value IS DISTINCT FROM u.latest_value THEN u.basis_value END
                   AS basis_value,
               CASE WHEN u.basis_value IS DISTINCT FROM u.latest_value THEN u.basis_accession END
                   AS basis_accession,
               -- 221: where a later filing changed the period's figure: a year-to-date figure's as
               -- first filed, a year's as its first annual report gave it, and a year's versions
               -- in order of the first day the metric gave each value, [that day, value,
               -- accession, form, filed] (the year as of a day: gold.quarterly_rows' fiscal Q4)
               CASE WHEN u.period_type IN ('annual', 'ytd')
                     AND u.original_value IS DISTINCT FROM u.latest_value THEN u.original_value END
                   AS original_value,
               CASE WHEN u.period_type = 'annual'
                     AND u.original_value IS DISTINCT FROM u.latest_value THEN u.year_versions END
                   AS year_versions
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
                       AS basis_accession,
                   -- 221: the first filing to give the period, a year's first annual report
                   first_value(u.value) OVER (k ORDER BY u.period_type = 'annual'
                                                         AND coalesce(u.form, '')
                                                             !~ '^(10-K|20-F|40-F)',
                                                         u.quarterly_year, u.merger_statement,
                                                         u.equity_aside, u.filed, u.accession_no,
                                                         u.cik)
                       AS original_value,
                   jsonb_agg(jsonb_build_array(u.value_filed, u.value, u.accession_no, u.form,
                                               u.filed))
                       FILTER (WHERE u.period_type = 'annual'
                                 AND NOT coalesce(u.quarterly_year, false)
                                 AND NOT coalesce(u.merger_statement, false)
                                 AND NOT coalesce(u.equity_aside, false))
                       OVER (k ORDER BY u.value_filed, u.filed, u.accession_no, u.cik
                             ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
                       AS year_versions
            FROM (
                SELECT m.*,
                       CASE WHEN length(m.next_year) = 24
                             AND to_date(substr(m.next_year, 9, 8), 'YYYYMMDD') <= m.period_start + 7
                            THEN to_date(substr(m.next_year, 17, 8), 'YYYYMMDD') END AS year_filed,
                       -- 221: the first day any of the metric's tags gave the period this value
                       -- (a figure re-tagged is the same figure)
                       min(m.filed) OVER (PARTITION BY m.company_id, m.metric, m.period_start,
                                                       m.period_end, m.value) AS value_filed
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
        FROM silver.company_ciks k
        JOIN silver.release_reads rr ON rr.cik = k.cik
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

-- 2. gold.quarterly_candidates: 244's body, the edits marked 246 (2) (header, 2) -----------------
CREATE OR REPLACE FUNCTION gold.quarterly_candidates(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS SETOF gold.quarter_row
LANGUAGE sql STABLE AS $$
    WITH RECURSIVE best AS MATERIALIZED (
        SELECT * FROM gold.best_facts(p_company_ids, p_as_of)  -- 085
    ),
    -- 239 (2): each release table of the company's giving a metric's year and fourth quarter
    release_years AS MATERIALIZED (
        SELECT * FROM gold.release_years(p_company_ids, p_as_of)
    ),
    -- 246 (2): the evidence of non-controlling interests (240's gold.minority_shares: one
    -- filing's net income in total and the owners' share, or its equity so, and how far apart),
    -- at the companies whose net income figures name both sides (a ProfitLoss figure, and an
    -- owners' tag or a release's line)
    basis_evidence AS MATERIALIZED (
        SELECT m.* FROM gold.minority_shares(ARRAY(
                   SELECT b.company_id FROM best b WHERE b.metric = 'net_income'
                   GROUP BY b.company_id
                   HAVING bool_or(b.tag = 'ProfitLoss')
                      AND bool_or(b.tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent', 'NetIncomeLossAvailableToCommonStockholdersBasic') OR b.taxonomy = 'release')),
                   p_as_of) m
        WHERE m.kind = 'equity' OR m.period_end - m.period_start BETWEEN 350 AND 380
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
                   AS prev_basis_accession,
               -- 221: the nine months as first filed where a later filing changed them, and the
               -- last day a filing gave them (the latest periodic report's)
               CASE WHEN period_type = 'annual' THEN lag(original_value) OVER w END
                   AS prev_original_value,
               CASE WHEN period_type = 'annual' THEN lag(filed) OVER w END AS prev_filed,
               -- 239: whether the year-to-date is a release's figure
               CASE WHEN period_type = 'annual' THEN lag(taxonomy) OVER w END AS prev_taxonomy,
               -- 246 (2): the shorter period's taxonomy and tag, whatever the longer's type
               lag(taxonomy) OVER w AS prior_taxonomy, lag(tag) OVER w AS prior_tag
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
    derived_all AS (
        SELECT company_id, metric, prev_end + 1 AS period_start, period_end,
               coalesce(y.value, t.value) - prior AS value, unit, 'derived' AS value_source,
               taxonomy || ':' || tag AS source_tag,
               coalesce(y.accession_no, t.accession_no) AS accession_no,  -- 239: named
               coalesce(y.form, t.form) AS form, coalesce(y.filed, t.filed) AS filed,
               ARRAY[prior_accession, coalesce(y.accession_no, t.accession_no)]
                   AS source_accessions,
               greatest(ingested_at, prev_ingested_at) AS ingested_at,
               greatest(priority, prev_priority) AS priority,
               -- 239: the year and the year-to-date subtracted, the latter's filing, and whether
               -- it is a release's figure
               coalesce(y.value, t.value) AS year_value, prior, prior_accession,
               coalesce(prev_taxonomy = 'release', false) AS release_ytd,
               s.longer_basis, s.shorter_basis  -- 246 (2)
        FROM year_to_date t
        CROSS JOIN LATERAL (  -- 172
            SELECT coalesce(prev_basis_value, prev_value) AS prior,
                   coalesce(prev_basis_accession, prev_accession) AS prior_accession,
                   -- a metric that can't be negative (221: named once, for both tests below)
                   metric IN ('revenue', 'cost_of_revenue', 'research_and_development', 'sga',
                              'capex', 'depreciation_amortization', 'stock_based_compensation',
                              'share_buybacks', 'dividends_paid',
                              'interest_expense',  -- since 043
                              'noninterest_expense') AS never_negative  -- 225
        ) p
        -- 221: a year a later filing changed (a restatement, a later annual report's comparative
        -- on a new basis, an 8-K recast), less nine months no filing changed: the year as filed
        -- by the last day a filing gave the nine months (none by then: as its first annual report
        -- gave it), so both are on one basis; of the filings giving that figure, the year's own
        -- annual report, then the first. Nine months a filing changed keep 172's rule. Becton
        -- Dickinson's FY2024 revenue: 20,178M in its FY2024 and FY2025 10-Ks, 16,820M in its
        -- FY2026 10-K; the nine months 14,741M, last given in August 2025: Q4 read 2,079M, now
        -- 5,437M. A 10-K/A whose year a later 10-Q's nine months confirm stands.
        LEFT JOIN LATERAL (
            SELECT (v.e->>1)::numeric AS value, v.e->>2 AS accession_no, v.e->>3 AS form,
                   (v.e->>4)::date AS filed
            FROM jsonb_array_elements(t.year_versions) WITH ORDINALITY v(e, i)
            WHERE t.period_type = 'annual'
              AND t.prev_original_value IS NULL AND t.prev_basis_value IS NULL
              -- no basis: a year filed as zero or as the latest figure with the other sign (one
              -- of the two filings slipped: Omnicom's 2008 capex, -212.2M in its 10-K of 2010,
              -- 212.2M in its 10-K/A), nor one that leaves a quarter that can't be negative
              -- negative where the latest year doesn't (a year filed without its stock-based
              -- compensation, 0, beside nine months of 222K)
              AND (v.e->>1)::numeric NOT IN (0, -t.value)
              AND NOT (p.never_negative AND (v.e->>1)::numeric - p.prior < 0
                       AND t.value - p.prior >= 0)
            ORDER BY CASE WHEN (v.e->>0)::date <= t.prev_filed THEN (v.e->>0)::date END
                         DESC NULLS LAST,
                     (v.e->>3) !~ '^(10-K|20-F|40-F)', v.i
            LIMIT 1
        ) y ON y.value <> t.value
        -- 246 (2): each side's net income basis where its own line says it: a release's the
        -- owners' share where the reader read its line attributable to them
        -- (silver.release_figures.attributable), else unsaid; an XBRL figure's by its tag as 240's
        -- income_years reads it (ProfitLoss a total; NetIncomeLoss,
        -- ProfitLossAttributableToOwnersOfParent, NetIncomeLossAvailableToCommonStockholdersBasic
        -- the owners')
        LEFT JOIN LATERAL (
            SELECT CASE WHEN t.taxonomy = 'release'
                        THEN (SELECT CASE WHEN bool_or(f.attributable) THEN 'owners' END
                              FROM silver.release_figures f
                              WHERE f.accession_no = coalesce(y.accession_no, t.accession_no) AND f.metric = 'net_income'
                                AND f.section_key || '/' || f.table_no || '/' || f.row_no || '/'
                                    || f.col_no = t.tag)
                        WHEN t.tag = 'ProfitLoss' THEN 'total'
                        WHEN t.tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent', 'NetIncomeLossAvailableToCommonStockholdersBasic') THEN 'owners' END AS longer_basis,
                   CASE WHEN t.prior_taxonomy = 'release'
                        THEN (SELECT CASE WHEN bool_or(f.attributable) THEN 'owners' END
                              FROM silver.release_figures f
                              WHERE f.accession_no = p.prior_accession AND f.metric = 'net_income'
                                AND f.section_key || '/' || f.table_no || '/' || f.row_no || '/'
                                    || f.col_no = t.prior_tag)
                        WHEN t.prior_tag = 'ProfitLoss' THEN 'total'
                        WHEN t.prior_tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent', 'NetIncomeLossAvailableToCommonStockholdersBasic') THEN 'owners' END AS shorter_basis
            WHERE t.metric = 'net_income'
        ) s ON true
        WHERE additive AND period_end - prev_end BETWEEN 80 AND 120
          -- a derived quarter of a metric that can't be negative came out negative: one of its
          -- two inputs is wrong (Cytek's 2024 10-K re-tagged 2022 Revenues as 2,963,000 against
          -- 164,036,000 everywhere else). Leave the quarter missing rather than publish it.
          AND NOT (coalesce(y.value, t.value) - prior < 0 AND never_negative)
          -- 225: nor from a period and its shorter one of opposite signs: one of them slipped
          -- (Southwest's 2009 capex: the year 585M in its 10-K of 2010, the nine months -471M in
          -- its 10-Qs: Q4 read 1,056M)
          -- (stock-based compensation can be a benefit for part of a year: 050; D&A net of
          -- accretion can be negative)
          AND NOT coalesce(never_negative AND metric <> 'stock_based_compensation'
                           AND tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
                           AND sign(coalesce(y.value, t.value)) * sign(prior) < 0, false)
    ),
    -- 239 (2): a fiscal Q4 whose nine months are a release's figure isn't the year less them
    -- where a release of the company's prints the metric's year and fourth quarter in one table,
    -- that year the one gold subtracts from (within 0.5%, at the table's scale) and the nine
    -- months it leaves more than 2% from those gold subtracts: the release proves them on another
    -- basis than the year (Equinox Gold's 40-F states 2025 for its continuing operations, 1,817.2M;
    -- its third quarter release's nine months, 1,721.4M, hold operations it sold since: Q4 read
    -- 95.8M, its release prints 681.4M). Nor is another metric's of that company-year whose nine
    -- months are the same release's and of which no release table gives a year and fourth
    -- quarter, nothing of its own to be tested by (Equinox's 2025 operating income read 127.8M,
    -- its 40-F prints 292.5M); one a table gives is tested by it alone (Jumia's 2023 net income
    -- stays). The metrics, company-years and releases: a small set
    -- 244: nor where such a table's year less its fourth quarter is the nine months gold
    -- subtracts (within 2%) but its year isn't the year gold subtracts from: the year changed
    -- after the release (SQM's 2023 20-F put a tax charge of 1,089.5M into the year its release
    -- gave as 2,012.7M; Q4 read -886.3M, its release prints 203.2M). That proves the metric's
    -- own quarter only (spreads: whether 239's test fired)
    basis_years AS MATERIALIZED (
        SELECT DISTINCT d.company_id, d.metric, d.period_end,
               d.prior_accession AS nine_accession, x.spreads
        FROM derived_all d
        CROSS JOIN LATERAL (
            SELECT coalesce(bool_or(abs(gold.release_basis_ratio(d.year_value, d.prior,
                                                                 r.year_value, r.year_scale,
                                                                 r.year_named, r.quarter_value,
                                                                 r.quarter_scale,
                                                                 r.quarter_named) - 1)
                                    > 0.02), false) AS spreads,
                   coalesce(bool_or(abs(gold.release_year_change(d.year_value, d.prior,
                                                                 r.year_value, r.year_scale,
                                                                 r.year_named, r.quarter_value,
                                                                 r.quarter_scale,
                                                                 r.quarter_named))
                                    > 0.02), false) AS changed  -- 244
            FROM release_years r
            WHERE r.company_id = d.company_id AND r.metric = d.metric
              AND abs(r.quarter_end - d.period_end) <= 7
              AND abs(r.year_end - d.period_end) <= 7
        ) x
        WHERE d.release_ytd AND (x.spreads OR x.changed)
    ),
    -- 246 (2): a net income quarter derived across bases, the longer period on one side of the
    -- non-controlling interests and the shorter on the other by their own lines, where the
    -- company's year holding it gives the two more than 2% apart (240's materiality:
    -- basis_evidence), so the difference is neither. Coca-Cola FEMSA's H1 2019 tags only its
    -- consolidated net income (ProfitLoss 6,356M; the controlling interest's 6,087M untagged), its
    -- Q1 release the owners' 2,590M: Q2 read 3,766M where the owners' is 3,497M; its nine months
    -- the owners' 10,095M (10,462M in total), Q3 read 3,739M where the owners' is 4,008M. Aon's
    -- 2020 is NetIncomeLoss 1,969M, its nine months picked as ProfitLoss 1,484M: Q4 read 485M (the
    -- owners' 524M, the total 534M). Left out, nothing converted; no evidence, nothing left out
    derived AS (
        SELECT d.company_id, d.metric, d.period_start, d.period_end, d.value, d.unit,
               d.value_source, d.source_tag, d.accession_no, d.form, d.filed,
               d.source_accessions, d.ingested_at, d.priority
        FROM derived_all d
        WHERE NOT coalesce(d.longer_basis <> d.shorter_basis  -- 246 (2)
                           AND (EXISTS (SELECT 1 FROM basis_evidence n
                     WHERE n.company_id = d.company_id AND n.kind = 'net_income'
                       AND d.period_end BETWEEN n.period_start AND n.period_end + 7 AND n.share > 0.02)
             OR (NOT EXISTS (SELECT 1 FROM basis_evidence n
                             WHERE n.company_id = d.company_id AND n.kind = 'net_income'
                               AND d.period_end BETWEEN n.period_start AND n.period_end + 7)
                 AND (SELECT n.share > 0.02 FROM basis_evidence n
                      WHERE n.company_id = d.company_id AND n.kind = 'equity'
                        AND n.period_end BETWEEN d.period_end AND d.period_end + 380
                      ORDER BY n.period_end LIMIT 1))), false)
          AND NOT EXISTS (  -- 239
            SELECT 1 FROM basis_years b
            WHERE b.company_id = d.company_id AND b.period_end = d.period_end
              AND b.nine_accession = d.prior_accession
              AND (b.metric = d.metric
                   OR (b.spreads  -- 244
                       AND NOT EXISTS (SELECT 1 FROM release_years r
                                       WHERE r.company_id = d.company_id AND r.metric = d.metric
                                         AND abs(r.quarter_end - d.period_end) <= 7
                                         AND abs(r.year_end - d.period_end) <= 7))))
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
                   NULL::text AS form, NULL::date AS filed,
                   -- 239: each quarter's filing, and whether it is a release's figure
                   k.accession_no AS part_accession, k.source_tag LIKE 'release:%' AS part_release,
                   -- 241: the day its filing gave it, and (a year's) the year's versions
                   k.filed AS part_filed, NULL::jsonb AS year_versions,
                   -- 246 (2): its net income basis, by its own line (derived_all's rule)
                   CASE WHEN k.metric = 'net_income'
                        THEN CASE WHEN split_part(k.source_tag, ':', 1) = 'release'
                        THEN (SELECT CASE WHEN bool_or(f.attributable) THEN 'owners' END
                              FROM silver.release_figures f
                              WHERE f.accession_no = k.accession_no AND f.metric = 'net_income'
                                AND f.section_key || '/' || f.table_no || '/' || f.row_no || '/'
                                    || f.col_no = substr(k.source_tag, strpos(k.source_tag, ':') + 1))
                        WHEN substr(k.source_tag, strpos(k.source_tag, ':') + 1) = 'ProfitLoss' THEN 'total'
                        WHEN substr(k.source_tag, strpos(k.source_tag, ':') + 1) IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent', 'NetIncomeLossAvailableToCommonStockholdersBasic') THEN 'owners' END END
                       AS part_basis
            FROM kept k
            WHERE k.period_start IS NOT NULL
            UNION ALL
            SELECT y.company_id, y.metric, y.period_end - 80,
                   to_char(y.period_end, 'YYYYMMDD') || to_char(y.period_start, 'YYYYMMDD'),
                   y.period_start, y.period_end, y.value, y.unit, y.ingested_at, NULL,
                   y.taxonomy, y.tag, y.accession_no, y.form, y.filed, NULL, NULL,  -- 239
                   NULL, y.year_versions,  -- 241
                   CASE WHEN y.metric = 'net_income'  -- 246 (2)
                        THEN CASE WHEN y.taxonomy = 'release'
                        THEN (SELECT CASE WHEN bool_or(f.attributable) THEN 'owners' END
                              FROM silver.release_figures f
                              WHERE f.accession_no = y.accession_no AND f.metric = 'net_income'
                                AND f.section_key || '/' || f.table_no || '/' || f.row_no || '/'
                                    || f.col_no = y.tag)
                        WHEN y.tag = 'ProfitLoss' THEN 'total'
                        WHEN y.tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent', 'NetIncomeLossAvailableToCommonStockholdersBasic') THEN 'owners' END END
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
               -- 225: the quarters' smallest and largest, for their signs
               min(m.value) FILTER (WHERE m.year_key IS NULL) AS parts_min,
               max(m.value) FILTER (WHERE m.year_key IS NULL) AS parts_max,
               min(m.period_start) FILTER (WHERE m.year_key IS NULL) AS first_start,
               max(m.period_end) FILTER (WHERE m.year_key IS NULL) AS last_end,
               count(DISTINCT m.unit) = 1 AS one_unit,
               sum(m.period_end - m.period_start + 1) FILTER (WHERE m.year_key IS NULL) AS days,
               max(m.ingested_at) FILTER (WHERE m.year_key IS NULL) AS parts_ingested_at,
               string_agg(m.accessions, ',') FILTER (WHERE m.year_key IS NULL) AS accessions,
               -- 239: the last quarter's filing, and whether every quarter is a release's
               (array_agg(m.part_accession ORDER BY m.period_end DESC)
                    FILTER (WHERE m.year_key IS NULL))[1] AS last_accession,
               coalesce(bool_and(m.part_release) FILTER (WHERE m.year_key IS NULL), false)
                   AS release_parts,
               -- 241: the last day a filing gave the quarters, and the year's versions
               max(m.part_filed) FILTER (WHERE m.year_key IS NULL) AS parts_filed,
               (array_agg(m.year_versions) FILTER (WHERE m.year_key IS NOT NULL))[1]
                   AS year_versions,
               -- 246 (2): the year's basis, and whether a quarter is on the other
               max(m.part_basis) FILTER (WHERE m.year_key IS NOT NULL) AS year_basis,
               array_agg(DISTINCT m.part_basis) FILTER (WHERE m.year_key IS NULL
                                                         AND m.part_basis IS NOT NULL)
                   AS part_bases
        FROM q4_marks m
        WHERE m.year_of IS NOT NULL
          AND (m.year_key IS NOT NULL
               OR m.period_start >= to_date(substr(m.year_of, 9, 8), 'YYYYMMDD') - 7)
        GROUP BY m.company_id, m.metric, m.year_of
    ),
    -- 241: a year a later filing changed (a restatement, a later annual report's comparative on a
    -- new presentation), less three quarters every one of which was filed before any report gave
    -- the year (a foreign filer's releases): the year as its first annual report gave it, so both
    -- are on one basis, cited to that report; 221's tests (no year filed as zero or as the latest
    -- figure with the other sign, nor one that leaves a quarter that can't be negative negative
    -- where the latest year doesn't). A quarter a filing gave after the year (a comparative, or
    -- recast with the year still on the old basis: Pediatrix's 2023 quarters, recast in its 2024
    -- 10-Qs, beside its 2023 10-K's year) keeps 172's rule. GSK's 2021 revenue: its three
    -- releases' quarters (with Consumer Healthcare) 24,587M, its 2022 20-F's year 34,114M, its
    -- 2023 20-F's 24,696M (Haleon demerged): Q4 read 109M, now 9,527M as its release prints.
    q4_basis AS (
        SELECT p.company_id, p.metric, p.year_start, p.period_end,
               coalesce(y.value, p.year_value) AS year_value, p.year_unit, p.taxonomy, p.tag,
               coalesce(y.accession_no, p.accession_no) AS accession_no,
               coalesce(y.form, p.form) AS form, coalesce(y.filed, p.filed) AS filed,
               p.ingested_at, p.later, p.n, p.nine_months, p.parts_min, p.parts_max,
               p.first_start, p.last_end, p.one_unit, p.days, p.parts_ingested_at, p.accessions,
               p.last_accession, p.release_parts,
               p.year_basis, p.part_bases  -- 246 (2)
        FROM q4_parts p
        LEFT JOIN LATERAL (
            SELECT (v.e->>1)::numeric AS value, v.e->>2 AS accession_no, v.e->>3 AS form,
                   (v.e->>4)::date AS filed
            FROM jsonb_array_elements(p.year_versions) WITH ORDINALITY v(e, i)
            WHERE NOT EXISTS (SELECT 1 FROM jsonb_array_elements(p.year_versions) w(e)
                              WHERE (w.e->>0)::date <= p.parts_filed)
              AND (v.e->>1)::numeric NOT IN (0, -p.year_value)
              AND NOT (p.metric IN ('revenue', 'cost_of_revenue', 'research_and_development',
                                    'sga', 'capex', 'depreciation_amortization',
                                    'stock_based_compensation', 'share_buybacks',
                                    'dividends_paid', 'interest_expense', 'noninterest_expense')
                       AND (v.e->>1)::numeric - p.nine_months < 0
                       AND p.year_value - p.nine_months >= 0)
            ORDER BY (v.e->>3) !~ '^(10-K|20-F|40-F)', v.i
            LIMIT 1
        ) y ON y.value <> p.year_value
    ),
    q4_rows_all AS (
        SELECT p.company_id, p.metric, p.last_end + 1 AS period_start, p.period_end,
               p.year_value - p.nine_months AS value, p.year_unit AS unit,
               'derived' AS value_source, p.taxonomy || ':' || p.tag AS source_tag,
               p.accession_no, p.form, p.filed,
               ARRAY(SELECT DISTINCT a
                     FROM unnest(string_to_array(p.accessions, ',') || p.accession_no) a
                     ORDER BY 1) AS source_accessions,
               greatest(p.ingested_at, p.parts_ingested_at) AS ingested_at,
               p.year_value, p.nine_months, p.last_accession, p.release_parts,  -- 239
               p.year_basis, p.part_bases  -- 246 (2)
        FROM q4_basis p  -- 241
        -- three quarters one after another from the year's start (gaps of 7 days at most in all),
        -- and a fourth of 80-120 days left with nothing of the series in it
        WHERE p.n = 3 AND p.one_unit AND p.first_start <= p.year_start + 7
          AND p.days >= p.last_end - p.first_start + 1 - 7
          AND p.period_end - p.last_end BETWEEN 80 AND 120
          AND p.later = 0
          -- 039's rule for a derived quarter that can't be negative (225: noninterest expense too)
          AND NOT (p.year_value - p.nine_months < 0 AND p.metric IN (
              'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
              'depreciation_amortization', 'stock_based_compensation', 'share_buybacks',
              'dividends_paid', 'interest_expense', 'noninterest_expense'))
          -- 225: nor from a year and quarters of opposite signs (Southwest's 2009 capex: the year
          -- 585M, its quarters 85M, -187M and -198M: Q4 read 885M); stock-based compensation can
          -- be a benefit for a quarter (050), D&A net of accretion negative
          AND NOT coalesce(p.metric IN (
              'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
              'depreciation_amortization', 'share_buybacks', 'dividends_paid',
              'interest_expense', 'noninterest_expense')
              AND p.tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
              AND ((p.year_value > 0 AND p.parts_min < 0)
                   OR (p.year_value < 0 AND p.parts_max > 0)), false)
    ),
    -- 239 (2): nor a Q4 from three release quarters a release proves on another basis than the
    -- year, the same test with the quarters' sum for the nine months; nor one of a metric,
    -- company-year and release (its last quarter's) a fiscal Q4 above was left out for, the same
    -- way (another metric's only where no release table gives this one's year and fourth quarter)
    basis_quarters AS MATERIALIZED (
        SELECT p.company_id, p.metric, p.period_end, p.last_accession AS nine_accession,
               x.spreads
        FROM q4_rows_all p
        CROSS JOIN LATERAL (  -- 244: either test, as basis_years
            SELECT coalesce(bool_or(abs(gold.release_basis_ratio(p.year_value, p.nine_months,
                                                                 r.year_value, r.year_scale,
                                                                 r.year_named, r.quarter_value,
                                                                 r.quarter_scale,
                                                                 r.quarter_named) - 1)
                                    > 0.02), false) AS spreads,
                   coalesce(bool_or(abs(gold.release_year_change(p.year_value, p.nine_months,
                                                                 r.year_value, r.year_scale,
                                                                 r.year_named, r.quarter_value,
                                                                 r.quarter_scale,
                                                                 r.quarter_named))
                                    > 0.02), false) AS changed
            FROM release_years r
            WHERE r.company_id = p.company_id AND r.metric = p.metric
              AND abs(r.quarter_end - p.period_end) <= 7
              AND abs(r.year_end - p.period_end) <= 7
        ) x
        WHERE p.release_parts AND (x.spreads OR x.changed)
        UNION
        SELECT b.company_id, b.metric, b.period_end, b.nine_accession, b.spreads
        FROM basis_years b
    ),
    q4_rows AS (
        SELECT p.company_id, p.metric, p.period_start, p.period_end, p.value, p.unit,
               p.value_source, p.source_tag, p.accession_no, p.form, p.filed,
               p.source_accessions, p.ingested_at
        FROM q4_rows_all p
        -- 246 (2): nor a net income Q4 from a year on one side of the non-controlling interests
        -- and a quarter on the other, by their own lines, where the year gives the two more than
        -- 2% apart
        WHERE NOT coalesce(p.year_basis IS NOT NULL
                           AND EXISTS (SELECT 1 FROM unnest(p.part_bases) b
                                       WHERE b <> p.year_basis)
                           AND (EXISTS (SELECT 1 FROM basis_evidence n
                     WHERE n.company_id = p.company_id AND n.kind = 'net_income'
                       AND p.period_end BETWEEN n.period_start AND n.period_end + 7 AND n.share > 0.02)
             OR (NOT EXISTS (SELECT 1 FROM basis_evidence n
                             WHERE n.company_id = p.company_id AND n.kind = 'net_income'
                               AND p.period_end BETWEEN n.period_start AND n.period_end + 7)
                 AND (SELECT n.share > 0.02 FROM basis_evidence n
                      WHERE n.company_id = p.company_id AND n.kind = 'equity'
                        AND n.period_end BETWEEN p.period_end AND p.period_end + 380
                      ORDER BY n.period_end LIMIT 1))), false)
          AND NOT EXISTS (  -- 239
            SELECT 1 FROM basis_quarters b
            WHERE b.company_id = p.company_id AND b.period_end = p.period_end
              AND b.nine_accession = p.last_accession
              AND (b.metric = p.metric
                   OR (b.spreads  -- 244
                       AND NOT EXISTS (SELECT 1 FROM release_years r
                                       WHERE r.company_id = p.company_id AND r.metric = p.metric
                                         AND abs(r.quarter_end - p.period_end) <= 7
                                         AND abs(r.year_end - p.period_end) <= 7))))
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

-- 3. The version; the catch-ups that rebuild every company wait for the owner (header, 3) --------
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 246';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
