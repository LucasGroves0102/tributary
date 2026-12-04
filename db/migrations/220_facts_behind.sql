-- "Newer filings aren't in the figures yet" said the SEC's data ran behind for filings it carries
-- (the fourth re-survey, 2026-12-03; db/DESIGN.md "220"). A data note (`companyfacts_behind`) and
-- ops.companyfacts_lag (the CompanyFactsBehindEdgar alert's view) count a 10-K or 10-Q as behind when
-- it is newer than the company's latest figures and has no fact in silver. silver only keeps facts
-- of mapped tags, so a filing whose XBRL holds none of them (a commodity fund's, a BDC's) stays
-- "behind" for the note's 120 days: "EDGAR has a 10-Q filed Aug 7, 2026 that the SEC's XBRL data
-- (companyfacts) doesn't include yet ... waiting 119 days", while companyfacts carries the filing
-- (United States Commodity Index Funds Trust's 0001104659-26-092635: TrusteeFees and one more
-- tag), and facts-fetcher-filings has already read it from its own XBRL and found no figure
-- Tributary reads (bronze.filing_facts: a row with no facts). Measured on hermes 2026-12-04,
-- read-only: 37 filings at 32 companies had the note; the 9 older than 3 days (when
-- facts-fetcher-filings reads a filing companyfacts lacks) include 8 read so, at 4 companies (United
-- States Commodity Index Funds Trust, MAN AHL Diversified I, Equus Total Return, VS Trust); the
-- ninth has no inline XBRL (Mount Logan's 10-Q).
--
--   silver.filings_read_from_xbrl   the filings facts-fetcher-filings read from their own XBRL
--                                   (accession numbers only), for the Query API (query_api reads
--                                   no bronze table)
--   ops.companyfacts_lag            188's view; a filing read so is not missing
--
-- query_api/store.py's two `behind` queries skip a filing read so, as the view does. A filing
-- companyfacts truly lacks is read within days and its figures reach silver either way; what stays
-- is one too new to read, or without XBRL.
--
-- Locks on hermes: CREATE VIEW and CREATE OR REPLACE VIEW (catalog only); grants kept. Undo: drop
-- the new view after 188's body of ops.companyfacts_lag (deploy the previous query-api image first).

SET LOCAL lock_timeout = '3s';

CREATE VIEW silver.filings_read_from_xbrl AS
SELECT b.accession_no FROM bronze.filing_facts b;

COMMENT ON VIEW silver.filings_read_from_xbrl IS
    'Filings facts-fetcher-filings read from their own XBRL (bronze.filing_facts), migration 220: '
    'one with no fact in silver holds no figure Tributary reads; it is not behind';

GRANT SELECT ON silver.filings_read_from_xbrl TO query_api;

-- 188's body, the read filings left out (220).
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
      -- 220: read from its own XBRL (facts-fetcher-filings) with no figure Tributary reads: the
      -- SEC's data isn't behind, the filing has nothing to add
      AND NOT EXISTS (
          SELECT 1 FROM silver.filings_read_from_xbrl r WHERE r.accession_no = e.accession_no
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
