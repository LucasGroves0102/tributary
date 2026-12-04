-- Nine companies' revenue was never read: each tags its whole revenue only under a tag gold
-- doesn't map (the fourth re-survey, 2026-12-03; db/DESIGN.md "217"). Measured on hermes
-- 2026-12-03, read-only.
--
-- 1. ONE Gas (0001587732) has no quarter of revenue in gold and no year after 2022, though every
--    10-Q prints "Total revenues" (Q3 2026: 391,313 thousand): it tags them
--    RegulatedOperatingRevenue since 2018 (equal to its 10-Ks' Revenues, which it gave for the
--    years 2016-2022 only: gold's seven years), and RegulatedOperatingRevenueGas for 2012-2017,
--    when gas sales were the whole (equal to Revenues for 2016 and 2017; since 2018 the gas line,
--    about 99% of the total). Moelis (0001596967) prints "Revenues" (Q3 2026: 425,577 thousand)
--    and tags them only InvestmentBankingRevenue, 2012 to 2026.
-- 2. The latest 10-K, 10-Q, 20-F or 40-F's printed facts of every listed company with figures and
--    no revenue in gold: 29 print a revenue line under a tag gold doesn't read. Seven more are
--    mapped here, each its income statement's top line, checked against the lines under it:
--    Werewolf Therapeutics (0001785530) collaboration revenue (Q2 2026 21,000 thousand), Aprea
--    (0001781983) grant revenue, RevenueNotFromContractWithCustomer; and five 20-F filers: Volaris
--    (0001520504) transport services (2024 3,141.9M USD, its passenger, non-passenger and cargo
--    lines' total), StoneCo (0001745431) RevenueAndOperatingIncome ("total revenue and income",
--    13,257.5M BRL), Nyxoah (0001857190) sales of goods (10.0M EUR; less cost of sales its gross
--    profit), Vinci Compass (0001826286) services (600.8M BRL), Telefonica Brasil (0001066119)
--    telecommunication services (59,595M BRL; less cost of sales its gross profit).
-- 3. 080's bar keeps every one of these tags out of the general mapping, measured on the latest
--    annual reports' printed facts against a mapped total of the same period (equal / a part /
--    above): InvestmentBankingRevenue 0 / 1,055 / 2 periods (on 2012-2026 documents; Moelis has no
--    other revenue tag), RegulatedOperatingRevenue 197 / 318 / 32 (Southwest Gas's is a part),
--    collaboration revenue 1 / 19 / 0, RevenueNotFromContractWithCustomer 7 / 260 / 9, transport
--    services 0 / 5 / 0, RevenueAndOperatingIncome 20 / 22 / 41, sales of goods 25 / 86 / 10,
--    services 8 / 101 / 0, telecommunication services 0 / 12 / 0. So each is mapped for its company
--    only (silver.metric_tags' company_id, as 084's net sales rows), after every other revenue tag
--    (ONE Gas's total before its gas line). silver.metric_tags keys a tag once, so a tag serves one
--    company: Telkom Indonesia's telecommunication services (it also gives USD translations
--    beside its rupiah) and the other 21 of the 29 wait on the owner with ops.coverage rows (218):
--    Novartis and Sanofi (net sales plus other revenues, a sum silver.metric_sums can't scope), 12
--    IFRS banks (no bank revenue sum in IFRS tags), Abivax and Oculis (income with grants),
--    Samfine, BW LPG (its total is its own tag), Safe Bulkers and Immatics (own tags only).
-- 4. The other 23 of the first sweep (statement lines against gold): 14 pre-revenue (the line
--    reads 0 or nothing) and 7 BDCs and mortgage REITs, whose income is investment income, no
--    revenue in gold (the statement reader takes some of their gains on investments sold for a
--    sales line; nothing reads it against gold).
-- 5. gold.rules_version() 217: the catch-up re-projects each company's stored companyfacts with
--    the new tags (catchup.py) and rebuilds its gold. The gold and known catch-ups stay paused:
--    one rebuild for 172 to 217, on the owner's word. The projection stores a company-scoped tag's
--    facts for every company (gold reads them for its company only): the stored documents print
--    16,451 facts under the ten tags (Revenues: 273,735 printed, 626,745 silver rows), so about
--    38,000 silver rows, 17 MB at silver.financial_facts' 450 bytes a row (14 GB, 32.8M rows).
-- 6. Before that rebuild, facts-fetcher-filings' extras (daily 09:30, 500 a run) read the stored
--    10-K and 10-Qs of companies with their own tags: ONE Gas's 30, Moelis' 30, Aprea's 24 and
--    Werewolf's 23 (107 bronze.filing_facts rows beside today's 842 in 1.4 MB; at most two SEC
--    requests each, only where the stored extract is short) and rebuild those four companies'
--    gold in the same run. The five 20-F filers have no stored XBRL documents: theirs waits.
--
-- Locks on hermes (lock_timeout 3 s): ten rows into silver.metric_tags (row locks; facts-fetcher
-- reads them at the start of a run), gold.rules_version replaced, two ops.catchup rows. No function
-- the backouts guard. Undo, as the migrate login, then the nine companies' rebuild:
--   DELETE FROM silver.metric_tags WHERE metric = 'revenue' AND priority BETWEEN 15 AND 24;
--   DELETE FROM silver.financial_facts f USING (VALUES ('RegulatedOperatingRevenue'),
--     ('RegulatedOperatingRevenueGas'), ('InvestmentBankingRevenue'),
--     ('RevenueFromCollaborativeArrangementExcludingRevenueFromContractWithCustomer'),
--     ('RevenueNotFromContractWithCustomer'), ('RevenueFromRenderingOfTransportServices'),
--     ('RevenueAndOperatingIncome'), ('RevenueFromSaleOfGoods'),
--     ('RevenueFromRenderingOfServices'),
--     ('RevenueFromRenderingOfTelecommunicationServices')) x(tag)
--   WHERE f.metric = 'revenue' AND f.tag = x.tag;

SET LOCAL lock_timeout = '3s';

INSERT INTO silver.metric_tags (metric, tag, priority) VALUES
    ('revenue', 'RegulatedOperatingRevenue', 15),
    ('revenue', 'RegulatedOperatingRevenueGas', 16),
    ('revenue', 'InvestmentBankingRevenue', 17),
    ('revenue', 'RevenueFromCollaborativeArrangementExcludingRevenueFromContractWithCustomer', 18),
    ('revenue', 'RevenueNotFromContractWithCustomer', 20);
INSERT INTO silver.metric_tags (metric, taxonomy, tag, priority) VALUES
    ('revenue', 'ifrs-full', 'RevenueFromRenderingOfTransportServices', 19),
    ('revenue', 'ifrs-full', 'RevenueAndOperatingIncome', 21),
    ('revenue', 'ifrs-full', 'RevenueFromSaleOfGoods', 22),
    ('revenue', 'ifrs-full', 'RevenueFromRenderingOfServices', 23),
    ('revenue', 'ifrs-full', 'RevenueFromRenderingOfTelecommunicationServices', 24);
UPDATE silver.metric_tags t SET company_id = x.company_id
FROM (VALUES ('RegulatedOperatingRevenue', '0001587732'),     -- ONE Gas
             ('RegulatedOperatingRevenueGas', '0001587732'),
             ('InvestmentBankingRevenue', '0001596967'),      -- Moelis
             ('RevenueFromCollaborativeArrangementExcludingRevenueFromContractWithCustomer',
              '0001785530'),                                  -- Werewolf Therapeutics
             ('RevenueFromRenderingOfTransportServices', '0001520504'),  -- Volaris
             ('RevenueNotFromContractWithCustomer', '0001781983'),       -- Aprea Therapeutics
             ('RevenueAndOperatingIncome', '0001745431'),                -- StoneCo
             ('RevenueFromSaleOfGoods', '0001857190'),                   -- Nyxoah
             ('RevenueFromRenderingOfServices', '0001826286'),           -- Vinci Compass
             ('RevenueFromRenderingOfTelecommunicationServices', '0001066119')  -- Telefonica Brasil
     ) x(tag, company_id)
WHERE t.metric = 'revenue' AND t.tag = x.tag AND t.priority BETWEEN 15 AND 24;

CREATE OR REPLACE FUNCTION gold.rules_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 217';

UPDATE ops.catchup SET paused = true WHERE kind IN ('gold', 'known');
