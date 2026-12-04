-- A company that left its exchange stays "exchange-listed" (db/DESIGN.md "197").
-- silver.companies.tickers and exchanges (013, 175) copy the submissions JSON's, which the SEC
-- rewrites only when the company files again: one that delists (Form 25) and deregisters (15-12B/G)
-- files nothing more, so its last ticker and exchange stay for good, while the SEC's daily
-- company_tickers.json, which company-loader reads into silver.company_aliases (source
-- sec_tickers), has already dropped the ticker. Measured on hermes 2026-12-03, read-only: 23 of
-- the 6,065 companies with an NYSE, Nasdaq, Cboe or TXSE exchange have no open ticker (Kenvue
-- {KVUE} {NYSE}, its ticker closed 2026-11-14 after its 25-NSE and 15-12G; Arcosa, Roku, CBIZ);
-- 20 of them have gold figures; 5 more keep a listed exchange only through a ticker the snapshot
-- dropped (Children's Place, Karyopharm, Mercer: after bankruptcy they trade as OTC "Q" tickers).
-- They are counted in ops.coverage's listed universe (the README's and the status page's
-- "exchange-listed" count), and the screener and the profile show them as trading. The other way, 60 companies have an open ticker and no ticker in their submissions
-- (PBT Land & Minerals, 8-K12B 2026-12-01): the screener's name-or-ticker search misses them.
--
-- 1. silver.trading_tickers(company, submissions payload): the SEC's tickers (its order) that
--    the company holds open in company_tickers.json, each with the exchange the SEC pairs it with
--    (the arrays are paired: 0 of 995,270 submissions differ in length), then any other open
--    ticker (no exchange: the snapshot names none). Before any snapshot is loaded (a new
--    database), the SEC's tickers as before.
-- 2. silver.refresh_company_metadata (175's body, the edits marked 197) reads it: every nightly
--    companies load (after it opens and closes tickers) and every submissions load.
-- 3. Applied now to every company whose tickers or exchanges change.
--
-- Read time only: nothing stored is re-processed and no version is bumped; coverage's next
-- nightly run counts the listed universe again. A successor whose submissions name no exchange
-- yet (PBT Land) gets its ticker but stays outside the listed universe until the SEC's JSON pairs
-- one (its next filing): the snapshot carries no exchange. A ticker company_tickers.json drops
-- for a day and lists again (7 such gaps since 2026-10-20, none at a listed company) drops the
-- company for that day.
--
-- Measured on hermes with the same query read-only: 244 companies change (134 lose every ticker,
-- 60 gain one, 50 lose or gain some), and the listed universe goes from 6,065 to 6,037.
--
-- Locks on hermes: a new function, CREATE OR REPLACE of one, an UPDATE of 244
-- silver.companies rows (the nightly companies load writes it; lock_timeout so the migration
-- fails rather than waits).

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION silver.trading_tickers(p_company_id text, p_payload jsonb)
RETURNS TABLE (tickers text[], exchanges text[])
LANGUAGE sql STABLE AS $$
    WITH snapshot AS (
        SELECT EXISTS (SELECT 1 FROM silver.company_aliases
                       WHERE source = 'sec_tickers' AND alias_type = 'ticker'
                         AND valid_to IS NULL) AS loaded
    ), held AS (
        SELECT DISTINCT o.alias FROM silver.company_aliases o
        WHERE o.company_id = p_company_id AND o.source = 'sec_tickers'
          AND o.alias_type = 'ticker' AND o.valid_to IS NULL
    ), sec AS (
        SELECT x.t, x.i, nullif(p_payload->'exchanges'->>(x.i::int - 1), '') AS e
        FROM jsonb_array_elements_text(coalesce(p_payload->'tickers', '[]')) WITH ORDINALITY
             AS x(t, i)
        WHERE x.t <> ''
          AND (NOT (SELECT loaded FROM snapshot) OR x.t IN (SELECT alias FROM held))
    )
    SELECT ARRAY(SELECT t FROM sec GROUP BY t ORDER BY min(i))
           || ARRAY(SELECT alias FROM held
                    WHERE alias NOT IN (SELECT t FROM sec) ORDER BY alias),
           ARRAY(SELECT e FROM sec WHERE e IS NOT NULL GROUP BY e ORDER BY min(i))  -- SEC order
$$;

-- 175's body, the edits marked 197
CREATE OR REPLACE FUNCTION silver.refresh_company_metadata(ciks text[] DEFAULT NULL)
RETURNS int
LANGUAGE plpgsql AS $$
DECLARE
    changed int;
BEGIN
    UPDATE silver.companies c SET
        sic = nullif(s.payload->>'sic', ''),
        sic_description = nullif(s.payload->>'sicDescription', ''),
        entity_type = nullif(s.payload->>'entityType', ''),
        tickers = m.tickers,
        exchanges = m.exchanges,
        fiscal_year_end = silver.fiscal_year_end_of(m.fiscal_year_end, a.report_date),  -- 175
        state_of_incorporation = nullif(s.payload->>'stateOfIncorporation', ''),
        filer_categories = m.filer_categories,
        updated_at = now()
    FROM bronze.submissions s
    JOIN silver.company_ciks k0 ON k0.cik = s.cik  -- 197
    CROSS JOIN LATERAL silver.trading_tickers(k0.company_id, s.payload) tt  -- 197
    CROSS JOIN LATERAL (
        SELECT tt.tickers, tt.exchanges,  -- 197
               CASE WHEN s.payload->>'fiscalYearEnd' ~ '^\d{4}$'
                    THEN s.payload->>'fiscalYearEnd' END AS fiscal_year_end,
               ARRAY(SELECT btrim(x) FROM regexp_split_to_table(
                         coalesce(s.payload->>'category', ''), '<br>') x
                     WHERE btrim(x) <> '') AS filer_categories
    ) m
    -- 175: the period end of the CIK's latest annual report
    LEFT JOIN LATERAL (
        SELECT f.report_date
        FROM bronze.submission_filings f
        WHERE f.cik = s.cik AND f.form IN ('10-K', '10-KT', '20-F', '40-F')
          AND f.report_date IS NOT NULL
          AND f.filing_date - f.report_date >= 15  -- not a shell company report (175)
        ORDER BY f.filing_date DESC, f.report_date DESC
        LIMIT 1
    ) a ON true
    WHERE s.cik = c.current_cik
      AND (ciks IS NULL OR EXISTS (
          SELECT 1 FROM silver.company_ciks k
          WHERE k.company_id = c.company_id AND k.cik = ANY(ciks)))
      AND (c.sic, c.sic_description, c.entity_type, c.tickers, c.exchanges, c.fiscal_year_end,
           c.state_of_incorporation, c.filer_categories)
          IS DISTINCT FROM
          (nullif(s.payload->>'sic', ''), nullif(s.payload->>'sicDescription', ''),
           nullif(s.payload->>'entityType', ''), m.tickers, m.exchanges,
           silver.fiscal_year_end_of(m.fiscal_year_end, a.report_date),  -- 175
           nullif(s.payload->>'stateOfIncorporation', ''), m.filer_categories);
    GET DIAGNOSTICS changed = ROW_COUNT;

    -- names and former names of every known CIK: same rows company-loader derives per CIK
    DELETE FROM silver.company_aliases a
    USING bronze.submissions s
    WHERE a.source = 'sec_submissions' AND a.cik = s.cik
      AND (ciks IS NULL OR s.cik = ANY(ciks));

    INSERT INTO silver.company_aliases
        (company_id, cik, alias_type, alias, valid_from, valid_to, source)
    SELECT k.company_id, s.cik, 'name', n.name, n.valid_from, n.valid_to, 'sec_submissions'
    FROM bronze.submissions s
    JOIN silver.company_ciks k ON k.cik = s.cik
    CROSS JOIN LATERAL (
        SELECT s.payload->>'name' AS name, k.valid_from, k.valid_to
        UNION ALL
        SELECT f->>'name', left(f->>'from', 10)::date, left(f->>'to', 10)::date
        FROM jsonb_array_elements(s.payload->'formerNames') f
    ) n
    WHERE (ciks IS NULL OR s.cik = ANY(ciks)) AND coalesce(n.name, '') <> '';

    RETURN changed;
END
$$;

-- 3. Every company now: tickers and exchanges only (what the nightly load would do for each)
UPDATE silver.companies c
SET tickers = tt.tickers, exchanges = tt.exchanges, updated_at = now()
FROM bronze.submissions s
JOIN silver.company_ciks k0 ON k0.cik = s.cik
CROSS JOIN LATERAL silver.trading_tickers(k0.company_id, s.payload) tt
WHERE s.cik = c.current_cik
  AND (c.tickers, c.exchanges) IS DISTINCT FROM (tt.tickers, tt.exchanges);
