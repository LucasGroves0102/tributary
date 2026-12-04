-- Two companies' revenue was never read: each tags its whole revenue only under an industry tag
-- gold doesn't map (the fourth re-survey, 2026-12-03; db/DESIGN.md "217"). Measured on hermes
-- 2026-12-03, read-only.
--
-- 1. ONE Gas (0001587732) has no quarter of revenue in gold and no year after 2022, though every
--    10-Q prints "Total revenues" (Q3 2026: 391,313 thousand): it tags them
--    RegulatedOperatingRevenue since 2018 (equal to its 10-Ks' Revenues, which it gave for the
--    years 2016-2022 only: gold's seven years), and
--    RegulatedOperatingRevenueGas for 2012-2017, when gas sales were the whole (equal to Revenues
--    for 2016 and 2017; since 2018 the gas line, about 99% of the total). Moelis (0001596967)
--    prints "Revenues" (Q3 2026: 425,577 thousand) and tags them only InvestmentBankingRevenue,
--    2012 to 2026.
-- 2. 080's bar keeps both tags out of the general mapping, measured again on the documents
--    printing them: InvestmentBankingRevenue is a part of the company's revenue in 1,055 of 1,057
--    periods at 27 companies (Moelis' 92 periods are the 2 others: no other revenue tag),
--    RegulatedOperatingRevenue equal in 197 periods, a part in 318, above in 32 at 23 companies
--    (Southwest Gas's is a part). So each is mapped for its company only (silver.metric_tags'
--    company_id, as 084's net sales rows): ONE Gas's two after every other revenue tag, the total
--    before the gas line; Moelis' one.
-- 3. Of the 23 companies whose latest 10-K or 10-Q has a revenue line gold has never read, these
--    two are the only ones with revenue: 14 are pre-revenue (the line reads 0 or nothing), and 7
--    are BDCs and mortgage REITs (Ares Capital, Carlyle Secured Lending, Annaly, Chimera, ...),
--    whose income is investment income, no revenue in gold (the statement reader takes some of
--    their gains on investments sold for a sales line; nothing reads it against gold).
-- 4. gold.rules_version() 217: the catch-up re-projects each company's stored companyfacts with
--    the new tags (catchup.py) and rebuilds its gold. The gold and known catch-ups stay paused:
--    one rebuild for 172 to 217, on the owner's word.
--
-- Locks on hermes (lock_timeout 3 s): three rows into silver.metric_tags (row locks; facts-fetcher
-- reads them at the start of a run), gold.rules_version replaced, two ops.catchup rows. No function
-- the backouts guard. Undo, as the migrate login, then the two companies' rebuild:
--   DELETE FROM silver.metric_tags WHERE metric = 'revenue' AND company_id IS NOT NULL
--     AND tag IN ('RegulatedOperatingRevenue', 'RegulatedOperatingRevenueGas',
--                 'InvestmentBankingRevenue');
--   DELETE FROM silver.financial_facts WHERE tag IN ('RegulatedOperatingRevenue',
--     'RegulatedOperatingRevenueGas', 'InvestmentBankingRevenue');

SET LOCAL lock_timeout = '3s';

INSERT INTO silver.metric_tags (metric, tag, priority) VALUES
    ('revenue', 'RegulatedOperatingRevenue', 15),
    ('revenue', 'RegulatedOperatingRevenueGas', 16),
    ('revenue', 'InvestmentBankingRevenue', 17);
UPDATE silver.metric_tags SET company_id = '0001587732'  -- ONE Gas
WHERE metric = 'revenue' AND tag IN ('RegulatedOperatingRevenue', 'RegulatedOperatingRevenueGas');
UPDATE silver.metric_tags SET company_id = '0001596967'  -- Moelis
WHERE metric = 'revenue' AND tag = 'InvestmentBankingRevenue';

CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 217';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
