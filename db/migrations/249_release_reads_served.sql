-- The Earnings tab took a foreign quarter's first stored 6-K as its results release, whatever it
-- said (finding 177, the final re-survey, 2026-12-06): a conference-call notice, a "to report on"
-- notice, monthly operating statistics or AGM results that ops.results_release (095, rule D 183)
-- stores for the word "results" or "earning" in a name or cover. ICON's Q3 2026 showed its 10-08
-- notice "ICON Schedules Third Quarter 2026 Earnings Conference Call" (no figures) over its 10-27
-- "ICON Reports Third Quarter 2026 Results" (7 release figures); the same at Shinhan, Birkenstock,
-- LATAM and others: on hermes, 57 quarters at 23 companies since 2025 by a conservative count.
--
-- query_api reads silver.release_reads (165: each stored 6-K the reader read, with its count of
-- figures) under the filings tier, silver.filing_tables' policy (067) by the read's own CIK, so the
-- route takes a quarter's first 6-K with release figures (query_api/events.py). Only the owner
-- (the migrate login, which the parser writes as) read the table before; no other role has it.
-- Measured on hermes (2026-12-06): 16,238 rows; nothing is rebuilt or re-read.

SET LOCAL lock_timeout = '3s';

GRANT SELECT ON silver.release_reads TO query_api;

ALTER TABLE silver.release_reads ENABLE ROW LEVEL SECURITY;
CREATE POLICY granted_filings ON silver.release_reads FOR SELECT TO query_api
    USING ((SELECT k.company_id FROM silver.company_ciks k WHERE k.cik = release_reads.cik)
           IN (SELECT r FROM authz.readable_companies('filings') r));
