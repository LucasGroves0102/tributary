-- The filing index named the holder, not the company a filing is about (the fourth re-survey,
-- 2026-12-03; db/DESIGN.md "219"). A Schedule 13G, a Form 4 or a 425 is listed by EDGAR under each
-- company it names: the filer ("Filed by", "Reporting") and the company it is about ("Subject",
-- "Issuer"). The Query API's filing index keeps one row per accession and broke the tie on the
-- lowest CIK, so with both companies in scope (the catalog-wide index, or a list naming both)
-- BlackRock's 13G on Navient Holdings (0002012383-26-003972) was BlackRock's, Blackstone's Form 4
-- on Medline (0001193125-26-478553) Blackstone's, GameStop's 425 on eBay GameStop's. The feed
-- gives each row's role (bronze.filings payload `role`); silver.filings had no column for it.
--
--   silver.filings.role   the feed's role for the row: Filer, Reporting, Issuer, Subject, Filed by
--                         (and ABS roles); 'Unknown' on daily-index rows; NULL on rows only the
--                         submissions data has (neither knows the subject)
--
-- query_api/store.py filing_index prefers the Issuer or Subject row, then as before. Measured on
-- hermes 2026-12-03, read-only: of the accessions filed in November 2026 with two or more company
-- rows, 569 change company (SCHEDULE 13G 258, 13G/A 175, 425 61, Form 4 32, 13D/A 28, F-6EF 6,
-- 13D 3, DFAN14A 3, Form 3 2, F-6 POS 1), every one from the filer to the company the filing is
-- about; daily-index rows (role Unknown) keep the old pick. 10-Ks, 10-Qs and 8-Ks are filed as
-- Filer by each co-registrant: none changes.
--
-- Locks on hermes: CREATE OR REPLACE VIEW (catalog only; the new column is appended, so readers
-- and dependents are unchanged). Undo: 170's view (deploy the previous query-api image first; it
-- doesn't read the column).

SET LOCAL lock_timeout = '30s';

-- 170's body, the role appended (219).
CREATE OR REPLACE VIEW silver.filings AS
SELECT f.accession_no,
       f.cik,
       k.company_id,
       f.form_type AS form,
       coalesce(h.filing_date, (f.filed_at AT TIME ZONE 'America/New_York')::date)
           AS filing_date,
       CASE WHEN coalesce(f.payload->>'source', 'feed') IN ('feed', 'seed', 'recheck')
            THEN f.filed_at
            ELSE bronze.submission_accepted_at(h.accepted_at, h.accepted_utc) END AS accepted_at,
       h.report_date,
       h.primary_document,
       coalesce(f.payload->>'source', 'feed') AS source,
       (f.filed_at AT TIME ZONE 'America/New_York')::date AS filed_on,
       f.payload->>'role' AS role
FROM bronze.filings f
LEFT JOIN bronze.submission_filings h USING (accession_no, cik)
LEFT JOIN silver.company_ciks k ON k.cik = f.cik
UNION ALL
SELECT h.accession_no,
       h.cik,
       k.company_id,
       h.form,
       h.filing_date,
       bronze.submission_accepted_at(h.accepted_at, h.accepted_utc),
       h.report_date,
       h.primary_document,
       'submissions',
       h.filing_date,
       NULL::text
FROM bronze.submission_filings h
LEFT JOIN silver.company_ciks k ON k.cik = h.cik
WHERE NOT EXISTS (
    SELECT 1 FROM bronze.filings f WHERE f.accession_no = h.accession_no AND f.cik = h.cik
);
