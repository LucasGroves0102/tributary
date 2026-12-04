-- An insider line whose price is the trade's total: its value (shares x price) was served as filed,
-- billions or trillions (the sixth re-survey, 2026-12-04; db/DESIGN.md "227").
--
-- Some filers type the aggregate amount into a Form 4's price: SL Science's Form 4
-- 0001104659-26-112844 buys 4,545,306 shares "at" 2,272,653 (its footnote: "aggregate purchase
-- price of US$2,272,653"), served as a $10.3 trillion trade; InnSuites' eight Forms 4 of 2026 sell at
-- 17,372 to 52,317 a share for a trust with 13.7M of assets; LeonaBio's 3,149,470 shares at
-- 3,149.47. The Query API multiplies as filed (query_api/insiders.py), and nothing checked.
--
-- gold.insider_total_as_price(company, accessions): the lines of these filings whose value can't
-- be the trade's: a non-derivative transaction with shares and a price whose shares x price is
-- above $50M and more than twice the company's latest total assets in dollars that gold holds
-- (gold.quarterly_financials under the caller's RLS: a company whose financials the caller can't
-- read has no lines here, and its values stay as filed). The API serves such a line's value as
-- null with `value_note` "price_looks_like_total"; its price stays as filed.
--
-- Measured on hermes 2026-12-04, read-only, over the 54,138 priced non-derivative transactions:
-- 16 lines in 15 filings at 7 companies (SL Science, Loop, LeonaBio, InnSuites, DeFi Capital
-- Markets, Advanced Biomed, Securetech), each wrong in its filing. A price against the company's
-- other prices instead (over 20 times their median within a year) named 49 lines, most of them
-- right (First Citizens' class A at 2,168, prices after a reverse split, option prices), and missed
-- InnSuites, whose prices are all wrong. Foreign filers' total assets in another currency name
-- nothing. One page of 100 filings reads in a few ms.
--
-- Read time only: nothing stored, no version bumped. Locks on hermes: a new function (catalog
-- only). Undo: drop the function after deploying the previous query-api image.

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION gold.insider_total_as_price(p_company_id text, p_accessions text[])
RETURNS TABLE (accession_no text, line integer)
LANGUAGE sql STABLE AS $fn$
    SELECT t.accession_no, t.line
    FROM silver.insider_transactions t
    CROSS JOIN LATERAL (
        SELECT q.value
        FROM gold.quarterly_financials q
        WHERE q.company_id = p_company_id AND q.metric = 'total_assets' AND q.unit = 'USD'
        ORDER BY q.period_end DESC
        LIMIT 1
    ) assets
    WHERE t.company_id = p_company_id AND t.accession_no = ANY(p_accessions)
      AND t.kind = 'transaction' AND NOT t.derivative
      AND t.shares > 0 AND t.price > 0
      AND t.shares * t.price > 50000000
      AND t.shares * t.price > 2 * assets.value
$fn$;

COMMENT ON FUNCTION gold.insider_total_as_price(text, text[]) IS
    'Insider lines of these filings whose shares x price is above $50M and twice the company''s '
    'latest total assets: a price typed as the total (migration 227). Read time only; RLS on '
    'silver.insider_transactions and gold.quarterly_financials applies.';

REVOKE EXECUTE ON FUNCTION gold.insider_total_as_price(text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION gold.insider_total_as_price(text, text[]) TO query_api;
