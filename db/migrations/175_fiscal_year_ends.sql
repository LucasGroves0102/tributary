-- A company's fiscal year end from its own annual reports where the SEC's disagrees (db/DESIGN.md
-- "175"). silver.companies.fiscal_year_end (013) copies the submissions data's `fiscalYearEnd`;
-- the fiscal period labels read it (014's gold.fiscal_year_end, so gold.financials' fiscal_year
-- and fiscal_quarter, 087's reads, 018's segments), so do query_api/per_share.py's fiscal Q4 and
-- TTM EPS (from those labels) and 095's results-release rule. Measured on hermes 2026-12-03,
-- read-only: of 8,136 companies, 6,503 have an annual report; 43 of those hold a value more than 7
-- days from the latest one's period end, and 211 hold none (202 filed since 2025-06). The SEC's value is the wrong one: CACI's and Amcor's "1231" against 10-Ks ending
-- 2026-06-30, Brown & Brown's "0119" against 2025-12-31, Gaming & Leisure's "1207", Sun
-- Communities' "0513" (042 took it for a changed fiscal year: its 10-Ks end in December),
-- Lifecore's "0525" after its 10-KT to 2025-12-31. CACI's quarter to 2026-09-30 (its FY2027 Q1)
-- is served as FY2026 Q3, April-June as Q2 with no fiscal Q4 EPS, and query_api.per_share on
-- hermes' rows gives a latest TTM EPS ending 2022-03-31.
--
-- 1. silver.fiscal_year_end_of(sec, report): the latest annual report's (10-K, 10-KT, 20-F, 40-F)
--    month and day, unless the SEC's lies within 7 days of it (a 52/53-week year: J&J's "0103",
--    Disney's "1003" stay); the SEC's where there is no annual report. An annual report filed
--    within 14 days of its period end is no year end's: a shell company report, the 20-F a company
--    files dated at its business combination's closing (General Fusion's 20-F to 2026-07-10 filed
--    2026-07-16, beside its 10-K for the year to 2025-12-31), or an old shell's. Real ones take 15
--    days or more: since 2020, 97 20-Fs and 12 10-Ks within 14 days, none from 15 to 21 days but
--    16 10-Ks (fast filers). 12 companies keep the SEC's value so (NorthStar Earth & Space,
--    General Fusion, Pasqal, SL Science, WISeSat).
-- 2. silver.refresh_company_metadata (013's body, the edits marked 175) sets it so, from the
--    current CIK's latest annual report in bronze.submission_filings: every nightly load.
-- 3. Applied now to every company: 254 change (43 corrected, 211 filled), 7.7 s on hermes.
--
-- Read time only: the labels and per-share Q4 and TTM follow at once; nothing stored is
-- re-processed and no version is bumped (no table but silver.companies holds a fiscal label or
-- year end). A company that changes its fiscal year reads its old year end until its transition
-- report or first annual report at the new one. The report counts whatever its age (CACI's are
-- 2026's).
--
-- Locks on hermes: a new function, CREATE OR REPLACE of one, UPDATE of 254 silver.companies rows
-- (the nightly companies load writes it; lock_timeout so the migration fails rather than waits).

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION silver.fiscal_year_end_of(p_sec text, p_report date) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE
        WHEN p_report IS NULL THEN p_sec
        WHEN p_sec IS NULL OR p_sec !~ '^(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])$'
            THEN to_char(p_report, 'MMDD')
        -- the SEC's month and day in the report's year, the year before or after (a "0229" or a
        -- "0431" lands a day later: no matter at 7 days)
        WHEN least(abs(p_report - (make_date(extract(year FROM p_report)::int - 1,
                                             left(p_sec, 2)::int, 1) + (right(p_sec, 2)::int - 1))),
                   abs(p_report - (make_date(extract(year FROM p_report)::int,
                                             left(p_sec, 2)::int, 1) + (right(p_sec, 2)::int - 1))),
                   abs(p_report - (make_date(extract(year FROM p_report)::int + 1,
                                             left(p_sec, 2)::int, 1) + (right(p_sec, 2)::int - 1))))
             <= 7 THEN p_sec
        ELSE to_char(p_report, 'MMDD') END
$$;

-- 013's body, the edits marked 175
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
    CROSS JOIN LATERAL (
        SELECT ARRAY(SELECT t FROM jsonb_array_elements_text(s.payload->'tickers')
                         WITH ORDINALITY AS x(t, i)
                     WHERE t <> '' ORDER BY i) AS tickers,
               ARRAY(SELECT e FROM jsonb_array_elements_text(s.payload->'exchanges')
                         WITH ORDINALITY AS x(e, i)
                     WHERE e <> '' GROUP BY e ORDER BY min(i)) AS exchanges,  -- SEC order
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
          AND f.filing_date - f.report_date >= 15  -- not a shell company report (header, 1)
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

-- 3. Every company now (what the nightly load would do for each, fiscal year ends only)
UPDATE silver.companies c
SET fiscal_year_end = x.fiscal_year_end, updated_at = now()
FROM (
    SELECT c2.company_id,
           silver.fiscal_year_end_of(CASE WHEN s.payload->>'fiscalYearEnd' ~ '^\d{4}$'
                                          THEN s.payload->>'fiscalYearEnd' END,
                                     a.report_date) AS fiscal_year_end
    FROM silver.companies c2
    JOIN bronze.submissions s ON s.cik = c2.current_cik
    LEFT JOIN LATERAL (
        SELECT f.report_date
        FROM bronze.submission_filings f
        WHERE f.cik = s.cik AND f.form IN ('10-K', '10-KT', '20-F', '40-F')
          AND f.report_date IS NOT NULL
          AND f.filing_date - f.report_date >= 15  -- not a shell company report (header, 1)
        ORDER BY f.filing_date DESC, f.report_date DESC
        LIMIT 1
    ) a ON true
) x
WHERE x.company_id = c.company_id AND c.fiscal_year_end IS DISTINCT FROM x.fiscal_year_end;
