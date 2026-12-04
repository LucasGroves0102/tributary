-- A 6-K whose period of report is after its filing date was read as of that later day (the fourth
-- re-survey, 2026-12-03; db/DESIGN.md "216"). Measured on hermes 2026-12-03, read-only.
--
-- releases.py rule 3 reads a release as of its period of report (bronze.filing_documents, the
-- index page's "Period of Report"). 164 stored 6-Ks at 35 filers give one after their filing date
-- (1 to 3,628 days later: Santander Brasil's of 2018-07-25 says 2028-06-30), and 107 of them were
-- read as of a day that hadn't come. BrasilAgro's 4 with figures labelled a quarter that hadn't
-- ended: its release of 2020-05-07 ("3Q20" of a June year, Jan-Mar 2020) as Jul-Sep 2020, revenue
-- 119.9M BRL and net income 24.6M; 11 figures, gold's 2018-12-31 and 2020-09-30 quarters among them
-- (215 (4) keeps a figure for a period ending after its filing out of gold meanwhile). parser-index
-- now reads a 6-K as of its filing date when its period of report is later
-- (releases.reading_day), and the reader is releases-2.
--
-- Re-read locally from their stored tables (exported from hermes, read-only), 152 of the 164 read
-- as before and 12 change: BrasilAgro's 4 move to their own quarters and gain their balance sheets
-- (2016-03-31, 2018-03-31, 2018-06-30, 2020-03-31); 8 that read nothing gain 20 figures (Azul's and
-- Telefonica Brasil's Q4 2017, Cresud's and IRSA's 2015 balance sheets, BrasilAgro's 2017-12-31;
-- and two misreads gold's checks keep out: Pampa's note on foreign-currency assets, "Total
-- 12.30.2021", a day from its 20-F's year end, and Santander Brasil's derivatives total, no scale
-- named and far from its 20-F's size).
--
-- So that only those 164 are read again, every other releases-1 read is relabelled releases-2:
-- both readers read the same tables to the same figures when the period of report is no later than
-- the filing. The catch-up kind 'releases' then finds the 164 behind; it is paused here for the
-- owner: about 10 seconds of its next hourly run (on 2026-11-26 it read 16,182 6-Ks in 949 s of
-- four runs, 17 a second), a few hundred rows rewritten, and the 35 filers' gold due (the
-- facts-fetcher catch-up's hourly run, or the owner's one rebuild).
--
-- Locks: 16,027 rows of silver.release_reads updated (no trigger, not streamed), one ops.catchup
-- row. No backout: the previous image's reader (releases-1) would find every read behind and
-- re-read all 16,191 (about 3 hours); relabel back first to avoid that:
--   UPDATE silver.release_reads SET reader = 'releases-1' WHERE reader = 'releases-2';

SET LOCAL lock_timeout = '3s';

UPDATE silver.release_reads r SET reader = 'releases-2'
WHERE r.reader = 'releases-1'
  AND NOT EXISTS (SELECT 1 FROM bronze.filing_documents d
                  WHERE d.accession_no = r.accession_no AND d.period_of_report > d.filed);

UPDATE ops.catchup SET paused = true WHERE kind = 'releases';
