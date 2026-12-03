-- Transition reports (10-KT, 10-QT and their amendments) were never stored (db/DESIGN.md "204").
-- Found and measured on hermes 2026-12-03 (the second re-survey), read-only.
--
-- A 10-KT is a company's annual report for the period between two fiscal years, with a 10-K's
-- items, and after a fiscal-year change it is the latest annual report: Ferguson's for the five
-- months to 2025-12-31, Greif's, AnaptysBio's, Starz's. doc-fetcher's live forms and the crawl's
-- plan (095) list 10-K and 10-Q only, so none was stored (bronze.filing_documents holds no 10-KT):
-- no text, sections, search or printed lines, while gold cites them for 5,057 figures at about 150
-- companies; and What changed paired a 10-K with the 10-K before the gap (92 of its 10-K diffs skip
-- a 10-KT: Greif's FY2026 10-K is compared with its FY2024 one). The parser already reads them as
-- 10-Ks and 10-Qs (forms starting "10-K"/"10-Q").
--
-- 1. ops.doc_crawl_control.transition_reports (false): the crawl's plan adds 10-KT, 10-KT/A, 10-QT
--    and 10-QT/A once the owner sets it. In the crawl's window (11 years) on hermes: 125 10-KT, 16
--    10-KT/A, 25 10-QT, 1 10-QT/A at about 140 companies with gold financials, about 37 MB of
--    gzip documents (10-Ks average 237 KB stored, 10-Qs 124 KB) and 48 MB of section text; minutes
--    of the crawl's requests and parsing. doc-fetcher's live path takes new ones (about a dozen a
--    year) without it: services/doc-fetcher FORMS.
-- 2. ops.doc_crawl_plan: 095's body, the edit marked 204.
-- 3. ops.section_index_priors (021's body) and ops.section_index_pending (071's): What changed
--    pairs a filing with the latest earlier one of its family, a 10-KT among the 10-Ks and a 10-QT among
--    the 10-Qs, so once a 10-KT is stored the next 10-K re-diffs against it (pending sees its prior
--    change). Nothing moves at the deploy: no transition report is stored yet.
--
-- Locks on hermes: ADD COLUMN with a constant default on a one-row table, three functions.
-- No backout: the column is unread by older bodies, which 095, 021 and 071 restore.

SET LOCAL lock_timeout = '3s';

-- 1. The owner's switch for the backfill ---------------------------------------------------------
ALTER TABLE ops.doc_crawl_control ADD COLUMN transition_reports boolean NOT NULL DEFAULT false;

-- 2. ops.doc_crawl_plan: 095's body, the edit marked 204 ------------------------------------------
CREATE OR REPLACE FUNCTION ops.doc_crawl_plan(p_since date, p_8k_items text[] DEFAULT NULL)
RETURNS int
LANGUAGE plpgsql AS $$
DECLARE
    added int;
BEGIN
    INSERT INTO ops.doc_crawl_targets
        (accession_no, cik, company_id, form, filing_date, report_date, primary_document, items,
         priority)
    SELECT DISTINCT ON (f.accession_no)
           f.accession_no, f.cik, f.company_id, f.form, f.filing_date, f.report_date,
           f.primary_document, h.items, CASE WHEN c.tracked THEN 0 ELSE 1 END
    FROM silver.filings f
    JOIN silver.companies c ON c.company_id = f.company_id
    LEFT JOIN bronze.submission_filings h
           ON h.accession_no = f.accession_no AND h.cik = f.cik
    WHERE (f.form IN ('10-K', '10-K/A', '10-Q', '10-Q/A', '8-K',
                      '20-F', '20-F/A', '40-F', '40-F/A', '6-K')  -- 095
           -- 204: transition reports, once the owner turns them on (their backfill's budget)
           OR (f.form IN ('10-KT', '10-KT/A', '10-QT', '10-QT/A')
               AND (SELECT k.transition_reports FROM ops.doc_crawl_control k)))
      AND f.filing_date >= p_since
      AND EXISTS (SELECT 1 FROM gold.quarterly_financials q WHERE q.company_id = f.company_id)
      AND (f.form <> '8-K' OR p_8k_items IS NULL OR h.items IS NULL
           OR regexp_split_to_array(btrim(h.items), '\s*,\s*') && p_8k_items)
      -- 095: a 6-K only when the filing index says it is a results release; one the nightly
      -- submissions load hasn't brought yet waits for it
      AND (f.form <> '6-K'
           OR ops.results_release(h.report_date, h.filing_date, c.fiscal_year_end,
                                  h.primary_document, h.primary_doc_description))
      AND NOT EXISTS (SELECT 1 FROM bronze.filing_documents d
                      WHERE d.accession_no = f.accession_no)
    ORDER BY f.accession_no, c.tracked DESC, f.primary_document IS NULL, f.cik
    ON CONFLICT (accession_no) DO NOTHING;
    GET DIAGNOSTICS added = ROW_COUNT;
    UPDATE ops.doc_crawl_control SET planned_at = now();
    RETURN added;
END
$$;

-- 3. What changed pairs within a form family (021's and 071's bodies, the edits marked 204) -------
CREATE OR REPLACE FUNCTION ops.section_index_priors(p_accessions text[])
RETURNS TABLE (accession_no text, prior_accession_no text, year_ago_accession_no text)
LANGUAGE sql STABLE AS $$
    SELECT f.accession_no,
           (SELECT p.accession_no FROM ops.section_index p
            WHERE p.company_id = f.company_id
              -- 204: a transition report among its family's (10-KT with 10-Ks, 10-QT with 10-Qs)
              AND left(p.form, 4) = left(f.form, 4) AND p.form IN ('10-K', '10-Q', '10-KT', '10-QT')
              AND (p.period, p.filed, p.accession_no) < (f.period, f.filed, f.accession_no)
            ORDER BY p.period DESC, p.filed DESC, p.accession_no DESC
            LIMIT 1),
           CASE WHEN f.form IN ('10-Q', '10-QT') THEN  -- 204
               (SELECT y.accession_no FROM ops.section_index y
                WHERE y.company_id = f.company_id AND y.form IN ('10-Q', '10-QT')  -- 204
                  AND y.period BETWEEN f.period - 400 AND f.period - 330
                ORDER BY abs(f.period - y.period - 364), y.filed DESC, y.accession_no DESC
                LIMIT 1)
           END
    FROM ops.section_index f
    WHERE f.accession_no = ANY(p_accessions)
      AND f.form IN ('10-K', '10-Q', '10-KT', '10-QT')  -- 204
$$;

CREATE OR REPLACE FUNCTION ops.section_index_pending(p_algorithm text, p_limit int)
RETURNS TABLE (accession_no text, reason text)
LANGUAGE sql STABLE AS $$
    (SELECT s.accession_no, 'sections'
     FROM (SELECT accession_no, max(parsed_at) AS parsed_at
           FROM silver.filing_sections GROUP BY accession_no) s
     JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
     JOIN silver.company_ciks k ON k.cik = d.cik  -- gold serves only filings of a company
     LEFT JOIN ops.section_index i ON i.accession_no = s.accession_no
     WHERE i.accession_no IS NULL OR i.sections_parsed_at < s.parsed_at
     ORDER BY i.accession_no IS NOT NULL, d.filed, s.accession_no
     LIMIT p_limit)
    UNION ALL
    (SELECT i.accession_no, 'diffs'
     FROM ops.section_index i
     JOIN ops.section_index_priors(ARRAY(
         SELECT accession_no FROM ops.section_index
         WHERE form IN ('10-K', '10-Q', '10-KT', '10-QT'))) e  -- 204
       ON e.accession_no = i.accession_no
     LEFT JOIN ops.section_index p ON p.accession_no = i.prior_accession_no
     LEFT JOIN ops.section_index y ON y.accession_no = i.year_ago_accession_no
     WHERE i.diffed_at IS NULL
        OR i.algorithm IS DISTINCT FROM p_algorithm
        OR i.prior_accession_no IS DISTINCT FROM e.prior_accession_no
        OR i.year_ago_accession_no IS DISTINCT FROM e.year_ago_accession_no
        OR p.indexed_at > i.diffed_at
        OR y.indexed_at > i.diffed_at
     ORDER BY i.diffed_at IS NOT NULL, i.filed, i.accession_no
     LIMIT p_limit)
$$;
