-- A 10-K's or 10-Q's period of report given as its filing date made the statements reader find no
-- current column (db/DESIGN.md "205"). Found and measured on hermes 2026-12-03 (the second
-- re-survey), read-only.
--
-- statements.py rule 3 takes as current the columns dated within 7 days of the filing's period
-- of report, which parser-index reads from bronze.filing_documents: the index page's "Period of
-- Report" (or the crawl plan's report_date). For some filings the SEC gives the filing date
-- there: Sonic Automotive's Q3 2026 10-Q (0001628280-26-068200) says 2026-10-29, filed that day,
-- for the quarter to 2026-09-30, and its Q1 10-Q (0001628280-26-028847) likewise. Both read 0
-- statement lines, so the statement check (statement_mismatch, the confidence mark) had nothing
-- to compare, and What changed paired by the wrong date (ops.section_index.period). On hermes 82
-- statement reads (62 of them with no lines) and 95 periodic reports' index rows have such a date
-- that the filing's own XBRL corrects.
--
-- silver.report_period(accession, form, period, filed): a periodic report's (10-K, 10-Q, 20-F,
-- 40-F, 10-KT, 10-QT and amendments) period of report within 10 days of its filing date is the
-- latest end of the filing's own duration facts (silver.financial_facts with a start: a cover
-- page's share count is an instant) 20 to 190 days before it, where it has one; otherwise the
-- period as given (8-Ks and 6-Ks keep theirs). parser-index reads the period through it for the
-- statement lines and the index rows of filings it reads from now on.
--
-- Stored history is the owner's (db/README "205"): the 82 reads and 95 index rows, minutes of
-- the hourly section-index job (statements catch-up and re-diffs). No locks beyond the catalog.
-- No backout: unread by 205's predecessors.

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION silver.report_period(p_accession_no text, p_form text, p_period date,
                                     p_filed date)
RETURNS date
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN p_filed - p_period < 10
                 AND split_part(p_form, '/', 1) IN ('10-K', '10-Q', '20-F', '40-F', '10-KT',
                                                    '10-QT')
                THEN coalesce((SELECT max(f.period_end) FROM silver.financial_facts f
                               WHERE f.accession_no = p_accession_no
                                 AND f.period_start IS NOT NULL
                                 AND f.period_end < p_period - 20
                                 AND f.period_end > p_period - 190), p_period)
                ELSE p_period END
$$;
