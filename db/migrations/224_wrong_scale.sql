-- A report in the wrong scale: every money figure a thousand times too large or too small (the
-- sixth re-survey, 2026-12-04; db/DESIGN.md "224"). Measured on hermes 2026-12-04, read-only, the
-- body run inline beside 222's.
--
-- 1. Some reports tag every money figure in the wrong scale: Dyadic's 10-Q for Q1 2022 gives total
--    assets of 18,530,241,000 (its other reports: 21.3M at the year end before, 17.2M after),
--    revenue of 648,427,000 and its comparatives the same way; Great Southern Bancorp's 10-Q for Q3
--    2020 gives total assets of 5,443,010 for a $5.4B bank (its figures in thousands, tagged as
--    dollars), BankUnited's Q1 2012 and Groupon's 2011 10-K too; StoneX's of December 2018 in
--    millions. Gold served them: 222 reads one figure in two scales inside one filing, and 064
--    revenue's; a report whose figures all slipped has no second tag, only other reports.
--    ops.check_financials named the quarters, mostly as `restatement` at info (a change of x999
--    reads as one), a few as outlier or statement_mismatch warnings. 126 companies have a
--    candidate report (three or more money figures 1,000 or 1,000,000 times what two other
--    reports give: every report the rule can touch); 31 reports at 19 of them are left out, and
--    gold serves 17 differently: 341 quarterly figures take another report's value, 288 become
--    gaps (155 of them balance-sheet figures), 28 appear (a fiscal Q4 or a comparative quarter
--    the slipped report hid); 60 annual figures change and 47 become gaps. Every report left out
--    is off by the factor (BK Technologies' 10-Q for Q2 2011: total assets of 33,018 between
--    34,792,000 and 33,193,000; Southern Missouri Bancorp's 10-Q for March 2019: 2,176,447 for a
--    $2.2B bank). In a run of reports that slipped alike, each whose figures contradict the
--    company's other reports more often than they agree with them is left out (Transcontinental
--    Realty's 10-Ks for 2012 and 2013 and three of its 10-Qs, all in thousands); one whose figures
--    agree with the run as often as they contradict the rest stays (Transcontinental's 10-Q for Q1
--    2013, Big Digital Energy's reports of 2013-2016): the check names those quarters.
-- 2. gold.best_facts (222's body, the edits marked 224): none of a report's money figures is read
--    where the report is in the wrong scale: at least three of its money figures are 1,000 or
--    1,000,000 times (within 0.5%) what two or more of the company's other reports (10-K, 10-Q,
--    20-F, 40-F) give the tag, unit and period, more than agree or go the other way; its
--    own basic EPS times its weighted share count (else its count on the period's last day) says
--    the same of its net income for a period (a thousandth or a millionth where its figures are the
--    larger); and for no period does that EPS times that count, or a count on a day the company's
--    own reports give within 200 days, make the figure within a factor of 2. Or all of that the
--    other way round. Counting reports alone decides wrongly: New Concept Energy's 10-Q/A for Q2
--    2011 is in dollars between 10-Ks in thousands tagged as dollars, and its weighted shares are
--    in thousands too (1,947: its EPS says its figures are 1,000 times too large); its 10-Ks' count
--    of 1,946,935 makes its net income. Other reports' weighted counts would spare too much: Great
--    Southern's correct 10-Qs of 2020 give them in thousands (14,084), which make the slipped
--    10-Q's net income of 13,454; so only counts on a day (shares outstanding) excuse. A report's
--    EPS and share counts stay. The period's figures come from the company's other reports where
--    they give it (a later 10-Q's comparative quarter), else gold has none for it.
-- 3. Speed: the decision runs per report in its own CTEs after versions_raw (scale_reports, then
--    scale_counts, scale_eps and wrong_scale for the few candidates). quarterly_rows over 8 large
--    companies took 7.1 s against 222's 6.2-6.7 s (EXPLAIN ANALYZE, two runs each, 2026-12-04).
-- 4. gold.rules_version() 224. The gold and known catch-ups stay paused: the one rebuild the owner
--    starts for 172 to 224 takes this too.
--
-- Locks on hermes: one function (same signature: CREATE OR REPLACE) and two ops.catchup rows.
-- Backout: db/backout/wrong_scale_224.sql (222's body); the guards are regenerated.

SET LOCAL lock_timeout = '3s';

-- 1. gold.best_facts: 222's body, the edits marked 224 (header, 2) ----------------------------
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
                SELECT u.*,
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
                           AS filing_count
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
                       fe AS (PARTITION BY u.company_id, u.accession_no, u.period_end)  -- 224
            ) w
        ) v
        WHERE NOT v.year_as_quarter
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
                   bool_or(r.scale_vote = 'slip' AND NOT r.scale_up) OVER ft AS tag_down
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
                       END AS scale_vote
                FROM versions_raw r
            ) r
            WINDOW ft AS (PARTITION BY r.company_id, r.accession_no, r.tag)
        ) r
        WHERE r.scale_vote IS DISTINCT FROM 'slip'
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
           x.additive, x.basis_value, x.basis_accession,  -- 172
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
$$;

-- 2. The rules' version; the catch-ups that rebuild every company wait for the owner (header, 4) --
CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 224';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
