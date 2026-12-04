-- Net interest income under the 2024 taxonomy's tag (db/DESIGN.md "179"). Found and measured on
-- hermes 2026-12-03, read-only.
--
-- 1. us-gaap:InterestRevenueExpenseNet is where a growing number of filers now tag net interest
--    income; gold maps only InterestIncomeExpenseNet (048's net_interest_income, 038's bank revenue
--    sum with NoninterestIncome). Arrow Financial (since Q3 2024), ACNB (Q3 2024) and AmeriServ
--    (2026's quarters) tag only the new name: Arrow's net interest income and revenue stop at
--    2024-06-30 though every 10-Q since prints both (Q3 2026: 48,733 and noninterest income
--    11,415, in thousands); ACNB's revenue falls back to its Revenues tag, interest and dividend income plus
--    noninterest income (Q3 2026: 53,983 against the 43,807 net revenue the bank statement's
--    "Net revenue" row says it shows); AmeriServ's to RevenueFromContractWithCustomer, its fee
--    income alone. Where the filings give both names for one period they are one line: equal in
--    every shared period at Arrow, ACNB, PNC, Popular, Regions, Wintrust, Pathward, Ponce, Cherry
--    Hill, Fiserv, EMCOR, and at AmeriServ since 2024 (in 2011-2012 it put another line under the
--    new name, beside the old one). Elsewhere they differ (Bally's, Chicago Atlantic, Finance of
--    America, Park National, RBB, Heritage): the old name keeps first place, so nothing the old
--    name gives moves.
-- 2. The tag for net_interest_income (priority 2, after InterestIncomeExpenseNet), as a revenue
--    sum part (gold_line false, as 038's two parts) and a bank revenue sum of it and
--    NoninterestIncome (priority 1.6, after 038's 1.5; one filing gives both parts, 038's rule).
--
-- Effect, from the stored companyfacts (bronze) of the 101 companies whose stored documents print
-- the tag (silver.printed_facts): net interest income gains 988 quarter and
-- 321 year periods at 74 companies, each one the old name doesn't give (71 are not banks: their net
-- interest line, as gold already reads the old name at 480 companies outside the bank list). Bank
-- revenue: 9 periods added at Arrow (Q3 2024 on), 9 changed at ACNB (Revenues to the sum) and 5 at
-- AmeriServ (contract revenue to the sum); with them the efficiency ratio's quarters return.
-- No other metric reads the tag.
--
-- 3. gold.rules_version() 179: the catch-up re-projects each company's stored companyfacts with the
--    new tag (catchup.py) and rebuilds its gold. The gold and known catch-ups stay paused: one
--    rebuild for 172, 176, 177 and 179, on the owner's word (172's budget).
--
-- Locks on hermes (lock_timeout 3 s): two rows into silver.metric_tags, one into silver.metric_sums
-- (row locks; facts-fetcher reads them at the start of a run), gold.rules_version replaced, two
-- ops.catchup rows. No function the backouts guard. Undo, as the migrate login, then the rebuild:
--   DELETE FROM silver.metric_sums WHERE metric = 'revenue' AND priority = 1.6;
--   DELETE FROM silver.metric_tags WHERE tag = 'InterestRevenueExpenseNet';
--   DELETE FROM silver.financial_facts WHERE tag = 'InterestRevenueExpenseNet';

SET LOCAL lock_timeout = '3s';

INSERT INTO silver.metric_tags (metric, tag, priority) VALUES
    ('net_interest_income', 'InterestRevenueExpenseNet', 2),
    ('revenue', 'InterestRevenueExpenseNet', 14);
UPDATE silver.metric_tags SET gold_line = false
WHERE metric = 'revenue' AND tag = 'InterestRevenueExpenseNet';

INSERT INTO silver.metric_sums (metric, priority, tags) VALUES
    ('revenue', 1.6, ARRAY['InterestRevenueExpenseNet', 'NoninterestIncome']);

CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 179';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
