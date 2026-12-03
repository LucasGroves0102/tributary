-- Insider filings the catch-up should have stored, and which filings it takes (db/DESIGN.md
-- "192"). Found and measured on hermes 2026-12-03, read-only.
--
-- 1,150 Forms 3/4 of the last 90 days at 177 companies were never stored (TSMC 83, AXIA 59, YPF
-- 44, Arqit 36; TSMC's 39 Form 3s of March 2026 among the older ones), and nothing said so. The
-- one-off insiders-backfill (90 days) ran once, from 2026-11-09 20:05, and takes only companies
-- with gold financials when it starts; 597 companies got their first gold row that day and the
-- next, all but 2 after it had started (TSMC 22:59, Honda 22:28, AXIA 23:28), and up to 33 a day
-- since.
-- The daily insiders-catchup looked back 7 days: a company's earlier filings were never taken.
-- The catch-up now looks back as far as the backfill (deploy/helm/tributary values.yaml), and
-- both read the filings to take from ops.insider_missing (doc_fetcher/ownership.py `pending`,
-- whose SQL it was).
--
-- ops.insider_gaps says what that leaves: `overdue` counts filings never tried that a catch-up
-- run has had the chance to take (filed two days ago or more, so in the 05:30 submissions load
-- before an 08:45 run, by a company whose first gold row is two days old or more), `failed`
-- those kept failed in ops.insider_queue (with their error), `missing` every one not stored.
-- doc-crawler reports it hourly (alert InsiderFilingsOverdue). On hermes before the fix: overdue
-- 1,123 at 173 CIKs, oldest filed 2026-09-04; missing 1,150; failed 0; 0.9 s (pending's own SQL,
-- grouped, 2.7 s). A gold rebuild that rewrote every row's ingested_at would hide new gaps for
-- two days, no more.
--
-- Lock impact: new objects only. Undo: DROP VIEW ops.insider_gaps; DROP FUNCTION
-- ops.insider_missing(date).

SET LOCAL lock_timeout = '3s';

-- Forms 3/4/5 of operating companies (with gold financials) filed since p_since that
-- bronze.ownership_documents lacks: one row per accession (the lowest CIK listing it, as the
-- feed's issuer line), whether ops.insider_queue keeps it failed, and since when its company has
-- gold rows.
CREATE FUNCTION ops.insider_missing(p_since date)
RETURNS TABLE (accession_no text, cik text, form text, filing_date date, failed boolean,
               operating_since timestamptz)
LANGUAGE sql STABLE AS $$
    WITH operating AS MATERIALIZED (
        SELECT k.cik, min(q.ingested_at) AS since
        FROM silver.company_ciks k
        JOIN gold.quarterly_financials q ON q.company_id = k.company_id
        GROUP BY k.cik
    )
    SELECT DISTINCT ON (s.accession_no)
           s.accession_no, s.cik, s.form, s.filing_date,
           EXISTS (SELECT 1 FROM ops.insider_queue f
                   WHERE f.accession_no = s.accession_no AND f.status = 'failed'),
           o.since
    FROM bronze.submission_filings s
    JOIN operating o ON o.cik = s.cik
    WHERE s.form IN ('3', '4', '5', '3/A', '4/A', '5/A') AND s.filing_date >= p_since
      AND NOT EXISTS (SELECT 1 FROM bronze.ownership_documents d
                      WHERE d.accession_no = s.accession_no)
    ORDER BY s.accession_no, s.cik
$$;

COMMENT ON FUNCTION ops.insider_missing(date) IS
    'Forms 3/4/5 of operating companies filed since the day that bronze lacks (migration 192)';

-- The insider jobs' window: 90 days (values.yaml INSIDERS_DAYS, ownership.HISTORY_DAYS).
CREATE VIEW ops.insider_gaps AS
WITH m AS (
    SELECT m.*,
           NOT m.failed AND m.filing_date <= current_date - 2
               AND m.operating_since <= now() - interval '2 days' AS overdue
    FROM ops.insider_missing(current_date - 90) m
)
SELECT count(*) FILTER (WHERE overdue) AS overdue,
       count(DISTINCT cik) FILTER (WHERE overdue) AS overdue_ciks,
       min(filing_date) FILTER (WHERE overdue) AS oldest_overdue,
       count(*) FILTER (WHERE failed) AS failed,
       count(*) AS missing
FROM m;

COMMENT ON VIEW ops.insider_gaps IS
    'Insider filings of the last 90 days the daily catch-up should have stored (migration 192)';
