-- ops.companyfacts_lag read tracked companies first (db/DESIGN.md "188"). Found and measured on
-- hermes 2026-12-03, read-only.
--
-- CompanyFactsBehindEdgar (a tracked company's 10-K/10-Q on EDGAR that its facts don't reflect
-- for 3 days) reads tributary_companyfacts_behind_seconds, which only ops-exporter exported, and
-- hermes doesn't run it (its own login and secret): the alert could never fire. doc-crawler,
-- which already reports ops views for alerts (171, 071), reports it hourly instead. 010's view
-- took 23.3 s on hermes for its 22 rows: it ranked every company's latest 10-K/10-Q fact
-- (silver.financial_facts) and grouped every company's 10-K/10-Q in bronze.filings before
-- keeping the tracked ones. The same view, starting from the tracked companies' CIKs: 0.3 s,
-- and the same 22 rows (every column but behind_seconds, which reads now(), compared both ways
-- with EXCEPT ALL: 0 and 0).
--
-- Same columns and meaning; grants kept (CREATE OR REPLACE). Catalog only. Undo:
-- 010's body of the view.

SET LOCAL lock_timeout = '3s';

CREATE OR REPLACE VIEW ops.companyfacts_lag AS
WITH t AS (
    SELECT c.company_id, c.name FROM silver.companies c WHERE c.tracked
), tc AS (
    SELECT k.cik, k.company_id FROM silver.company_ciks k JOIN t USING (company_id)
), facts AS (
    SELECT DISTINCT ON (tc.company_id)
           tc.company_id, f.accession_no AS latest_accession, f.form AS latest_form,
           f.filed AS latest_filed
    FROM tc JOIN silver.financial_facts f ON f.cik = tc.cik
    WHERE f.form IN ('10-K', '10-Q', '10-K/A', '10-Q/A')
    ORDER BY tc.company_id, f.filed DESC, f.accession_no DESC
), checked AS (
    SELECT tc.company_id, max(b.last_checked_at) AS checked_at
    FROM tc JOIN bronze.company_facts b ON b.cik = tc.cik
    GROUP BY tc.company_id
), edgar AS (
    SELECT tc.company_id, f.accession_no, f.form_type AS form, min(f.filed_at) AS accepted_at
    FROM tc JOIN bronze.filings f ON f.cik = tc.cik
    WHERE f.form_type IN ('10-K', '10-Q')
    GROUP BY tc.company_id, f.accession_no, f.form_type
), missing AS (
    SELECT e.company_id,
           count(*) AS missing_filings,
           min(e.accepted_at) AS oldest_missing_at,
           (array_agg(e.accession_no ORDER BY e.accepted_at DESC))[1] AS newest_missing_accession,
           (array_agg(e.form ORDER BY e.accepted_at DESC))[1] AS newest_missing_form
    FROM edgar e
    LEFT JOIN facts fa ON fa.company_id = e.company_id
    WHERE (e.accepted_at AT TIME ZONE 'America/New_York')::date
              >= coalesce(fa.latest_filed, '-infinity'::date)
      AND NOT EXISTS (
          SELECT 1 FROM silver.financial_facts x WHERE x.accession_no = e.accession_no
      )
    GROUP BY e.company_id
)
SELECT t.company_id,
       t.name AS company,
       fa.latest_accession AS facts_latest_accession,
       fa.latest_form AS facts_latest_form,
       fa.latest_filed AS facts_latest_filed,
       ch.checked_at AS companyfacts_checked_at,
       coalesce(m.missing_filings, 0) AS missing_filings,
       m.newest_missing_accession,
       m.newest_missing_form,
       m.oldest_missing_at,
       coalesce(extract(epoch FROM now() - m.oldest_missing_at), 0)::float8 AS behind_seconds
FROM t
LEFT JOIN facts fa ON fa.company_id = t.company_id
LEFT JOIN checked ch ON ch.company_id = t.company_id
LEFT JOIN missing m ON m.company_id = t.company_id;
