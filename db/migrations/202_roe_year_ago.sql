-- A return on equity over a year whose opening equity was negative was served as a plain figure
-- (db/DESIGN.md "202"). Found and measured on hermes 2026-12-03, read-only.
--
-- gold.derived_rows divides a TTM's net income by the average of the latest equity and the equity
-- a year earlier wherever their sum is above zero, and gold.not_meaningful (155) reads ROE as not
-- meaningful only when the latest equity is zero or less, or ROE is over ten times. With the
-- year-ago end negative the average is smaller than either balance by an arbitrary amount, so the
-- return comes out at any size or sign: Seagate's TTM to 2026-10-02 reads 259% (net income 4,396M
-- over (3,453M - 63M) / 2; 127% on the ending equity), Boeing's to 2026-06-30 174% (equity 6,100M,
-- -3,295M a year earlier), Navan's -649%. The page, the screener's sort and filters and the
-- agent's readings took them as returns. Of the 5,906 latest TTM ROE figures the screener holds,
-- 232 have a year-ago equity of zero or less beside a positive latest one; 161 of those read as
-- plain figures (116 for periods in 2026), the rest already n/m by the ten-times rule.
--
-- gold.not_meaningful (155's body, the edit marked 202): ROE whose inputs' year-ago equity is zero
-- or less is not meaningful, with the reason said. Read time only: gold.reading, the screener's
-- figures and gold.latest_reading call it; nothing stored changes, nothing is rebuilt.
--
-- Locks on hermes: CREATE OR REPLACE of one function (catalog only).
-- Backout: db/backout/roe_202.sql (155's body); the guards are regenerated.

SET LOCAL lock_timeout = '3s';

-- gold.not_meaningful: 155's body, the edit marked 202 -------------------------------------------
CREATE OR REPLACE FUNCTION gold.not_meaningful(p_metric text, p_value numeric, p_inputs jsonb,
                                               p_equity numeric, p_currency text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE
        WHEN p_metric IN ('debt_to_equity', 'roe') AND p_equity <= 0
            THEN 'stockholders'' equity is negative'
        -- 202: a year's return on the average of a negative and a positive equity (header)
        WHEN p_metric = 'roe' AND (p_inputs->>'stockholders_equity_year_ago')::numeric <= 0
            THEN 'stockholders'' equity was negative a year earlier, so the year''s average '
                 'equity is no base for a return'
        WHEN p_value IS NULL THEN NULL
        -- 083: gross sales of traded assets; cost_of_revenue is in the inputs only where revenue
        -- can be that (gold.gross_sales_sic), from the readers (header)
        WHEN p_metric = 'revenue' THEN CASE
            WHEN p_value > 0 AND (p_inputs->>'cost_of_revenue')::numeric > 0.97 * p_value
                 AND (p_inputs->>'cost_of_revenue')::numeric <= p_value
                THEN 'cost of revenue is over 97% of revenue: a trading venue or dealer counts the '
                     'full value of the assets it sells as revenue, not what it earns on them, so '
                     'it isn''t compared with other companies'' revenue'
        END
        WHEN p_metric IN ('gross_margin', 'operating_margin', 'net_margin', 'fcf_margin') THEN CASE
            WHEN coalesce(p_currency, 'USD') = 'USD' AND (p_inputs->>'revenue')::numeric < 100000
                THEN 'revenue is under $100K, too small a base'
            WHEN p_metric = 'gross_margin' AND p_value > 1
                THEN 'gross profit is larger than revenue, so the two are on different bases'
            WHEN p_metric = 'operating_margin' AND p_value > 1
                THEN 'operating income is larger than revenue: a one-off gain, or revenue that '
                     'covers only part of the business'
            WHEN abs(p_value) > 10
                THEN 'the amount is more than ten times revenue'
        END
        WHEN p_metric = 'revenue_growth' THEN CASE
            WHEN coalesce(p_currency, 'USD') = 'USD'
                 AND (p_inputs->>'revenue_year_ago')::numeric < 100000
                THEN 'revenue a year earlier was under $100K, too small a base'
            WHEN p_value > 10 AND coalesce(p_currency, 'USD') = 'USD'
                 AND (p_inputs->>'revenue_year_ago')::numeric < 10000000
                THEN 'growth of over 1,000% from under $10M a year earlier'
            WHEN p_value < -1 THEN 'revenue is negative'
            -- 155: a year-earlier figure under a fifth of this one (growth over 400%)
            WHEN p_value > 4 THEN 'revenue a year earlier was under a fifth of this one, too small '
                                  'a base for a percentage'
        END
        WHEN p_metric = 'net_income_growth' THEN CASE
            WHEN p_value < -1 THEN 'net income went from a profit to a loss'
            WHEN p_value > 10 AND coalesce(p_currency, 'USD') = 'USD'
                 AND (p_inputs->>'net_income_year_ago')::numeric < 10000000
                THEN 'growth of over 1,000% from under $10M a year earlier'
            WHEN p_value > 4 THEN 'net income a year earlier was under a fifth of this one, too '
                                  'small a base for a percentage'  -- 155
        END
        WHEN p_metric = 'eps_growth' THEN CASE
            WHEN p_value < -1 THEN 'earnings per share went from a profit to a loss'
            WHEN p_value > 10 THEN 'growth of over 1,000% from a very small base'
            WHEN p_value > 4 THEN 'earnings per share a year earlier were under a fifth of this '
                                  'year''s, too small a base for a percentage'  -- 155
        END
        WHEN p_metric = 'debt_to_equity' THEN CASE
            WHEN p_value < 0 THEN 'debt is below zero, a sign error in the filing''s XBRL'
            WHEN p_value > 100 THEN 'debt is over 100 times equity, so equity is close to zero'
        END
        WHEN p_metric = 'roe' AND abs(p_value) > 10
            THEN 'net income is more than ten times equity, so equity is close to zero'
        WHEN p_metric = 'payout_ratio' AND p_value > 10
            THEN 'dividends are more than ten times net income, so net income is close to zero'
        WHEN p_metric = 'current_ratio' AND p_value > 100
            THEN 'current liabilities are close to zero'
    END
$$;
