-- Two status-page counts said more than they count (db/DESIGN.md "174"). Measured on hermes
-- 2026-12-03, read-only:
--
-- 1. ops.public_coverage().companies_with_financials, worded "with quarterly financials" by the
--    status page, counted companies with any gold row: 6,666, of which 785 have only annual
--    figures (a year's balance sheet, a 20-F filer's years). It now counts companies with a
--    quarter (a row with a period start): 5,881. Same skip scan, one index probe per company
--    (about 1 s against 0.1 s; the route caches 60 s).
-- 2. ops.quality_tiers.companies_checked (ops.public_quality, the "companies checked" count and the
--    Share column's base) counted every row of ops.quality_companies: 8,136, of which 1,470 have no
--    figures at all (no finding is on any of them). It now counts companies with figures: 6,666,
--    which is also the companies with any gold row: the status page's sentence "N companies have
--    XBRL figures to check; M of them have no quarterly series, which is why K show as having
--    quarterly financials" becomes true (6,666; 785; 5,881).
--
-- Locks on hermes: CREATE OR REPLACE of the function and the view (same columns). Nothing
-- re-processed; no version bumped.

SET LOCAL lock_timeout = '3s';

CREATE OR REPLACE FUNCTION ops.public_coverage(
    OUT companies_with_financials bigint,  -- 174: companies with a quarterly gold row
    OUT documents bigint,                  -- primary documents stored (bronze.filing_documents)
    OUT indexed_filings bigint,            -- filings whose parsed sections are search-indexed
    OUT sections bigint,                   -- sections gold serves for those filings
    OUT last_indexed_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    WITH RECURSIVE companies(company_id) AS (
        (SELECT q.company_id FROM gold.quarterly_financials q ORDER BY q.company_id LIMIT 1)
        UNION ALL
        SELECT (SELECT q.company_id FROM gold.quarterly_financials q
                WHERE q.company_id > c.company_id ORDER BY q.company_id LIMIT 1)
        FROM companies c
        WHERE c.company_id IS NOT NULL
    )
    SELECT (SELECT count(c.company_id) FROM companies c
            WHERE EXISTS (SELECT 1 FROM gold.quarterly_financials q  -- 174
                          WHERE q.company_id = c.company_id AND q.period_start IS NOT NULL)),
           (SELECT count(*) FROM bronze.filing_documents),
           i.filings, i.sections, i.last_indexed_at
    FROM (SELECT count(*) AS filings, coalesce(sum(sections), 0)::bigint AS sections,
                 max(indexed_at) AS last_indexed_at
          FROM ops.section_index) i
$$;

-- 167's view, the edit marked 174
CREATE OR REPLACE VIEW ops.quality_tiers AS
WITH found AS (
    SELECT f.check_name, f.severity, count(*) AS findings,
           count(DISTINCT f.company_id) AS companies,
           count(*) FILTER (WHERE q.figures IS NOT NULL) AS counted
    FROM ops.quality_findings f
    LEFT JOIN ops.quality_companies q ON q.company_id = f.company_id
    GROUP BY f.check_name, f.severity
),
checks AS (
    SELECT check_name, severity
    FROM (VALUES ('impossible_value', 'error'), ('overlapping_quarters', 'error'),
                 ('tag_disagreement', 'warning'), ('statement_mismatch', 'warning'),
                 ('printed_mismatch', 'warning'),  -- 167
                 ('outlier', 'warning'), ('sign_flip', 'warning'),
                 ('annual_sum', 'warning'), ('calendar_collision', 'warning'),
                 ('segment_sum_business_segment', 'warning'), ('segment_sum_geography', 'warning'),
                 ('segment_sum_product_service', 'warning'),
                 ('mistagged_fact', 'info'), ('series_gap', 'info'), ('net_debt_gap', 'info'),
                 ('outlier', 'info'), ('sign_flip', 'info'), ('annual_sum', 'info'),
                 ('restatement', 'info')) v(check_name, severity)
    UNION
    SELECT check_name, severity FROM found
),
figures AS (
    SELECT sum(figures) AS figures FROM ops.quality_companies
)
SELECT c.check_name, c.severity,
       coalesce(f.findings, 0) AS findings,
       coalesce(f.companies, 0) AS companies,
       -- 174: companies with figures to check (1,470 of 8,136 on hermes had none)
       (SELECT count(*) FROM ops.quality_companies WHERE figures > 0) AS companies_checked,
       (SELECT max(checked_at) FROM ops.quality_runs) AS last_checked_at,
       ops.quality_tier(c.check_name, c.severity) AS tier,
       g.figures,
       round(1000.0 * coalesce(f.counted, 0) / nullif(g.figures, 0), 3) AS per_1000
FROM checks c
LEFT JOIN found f ON f.check_name = c.check_name AND f.severity = c.severity
CROSS JOIN figures g;

