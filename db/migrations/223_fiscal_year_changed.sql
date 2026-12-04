-- A company whose fiscal year end changed has its years before the change labelled by today's year
-- end, and nothing told the reader (the fourth re-survey, 2026-12-04; db/DESIGN.md "223").
--
-- gold.financials (014) names every period's fiscal_year and fiscal_quarter from
-- silver.companies.fiscal_year_end, the year end of the company's latest annual report (175). After
-- a change, the years before it are cut at the new end: the web's annual table (the TTM at each
-- fiscal Q4) shows L3Harris' "FY2016" as the four quarters to 2016-12-30, 5,952M, while Harris'
-- 10-K for its fiscal year ended 2016-07-01 reports 7,467M (Harris' years ended on the Friday
-- nearest June 30 until its 10-KT for 2019-06-29 to 2020-01-03). Relabelling history is the owner's
-- call (a transition period makes two "FY2019 Q4"s), so the labels stay; a data note says so.
--
-- gold.fiscal_year_changes(company ids): each change of a company's annual reports' year end
-- (10-K, 10-K405, 10-KT, 20-F, 40-F from silver.filings, one per period end; one filed within 14
-- days of its period end is a shell's, as 175 reads them) that today's labels get wrong:
--   1. runs: consecutive annual reports each within 7 days of an anniversary of the one before
--      (175's test, silver.fiscal_year_end_of: a 52/53-week year stays in its run); a change is
--      the step from one run to the next, the new end shown by at least its first report;
--   2. a one-off is no change: a report off the year end of the reports either side, which share
--      one, none of the three a 10-KT (a mis-dated period of report: Unum's 10-K "for" 2010-11-19,
--      Robert Half's 2012-12-13, Ameren's 2011-11-23, Micron's 2008-10-08); and a 10-KT the next
--      report isn't a year after is the transition between two ends, not an end of its own
--      (Concrete Pumping's 10-KT to 2018-12-05, between its SPAC's Decembers and its Octobers);
--   3. today's labels misname the old end's years: its last year end is not the fiscal Q4 of the
--      year gold.financials names it by under today's end (014's expressions). Goldman Sachs' and
--      Morgan Stanley's November years (to December in 2009) read as FY Q4 of the same year: no note;
--   4. gold holds a quarter of those years (gold.quarterly_financials under the caller's RLS: a
--      company the caller can't read has none);
--   5. not a shell's years: no 8-K or 8-K/A with item 5.06 (change in shell company status)
--      filed after the old end's last report and by the new end's first (a reverse merger or a
--      de-SPAC: the years before are the shell's, and the business's own history, as the later
--      filings give it, is on the new end: 22nd Century's 2010 quarters are its Decembers).
-- Each row: the old end (month and day of its last report, the run's first and last report and
-- how many), the new end's first report, the transition report (the 10-KT, else 10-QT, ending
-- after the old end and by the new end's first report; NULL when the filer reported the stub in a
-- 10-Q or 10-K), how many of gold's quarter ends fall in the old end's years, and the last of them
-- gold labels a fiscal Q4, with that label's year (the reader's example: L3Harris' FY2018, the
-- four quarters to 2018-12-28). The Query API's `fiscal_year_changed` data note (query_api/notes.py)
-- reads it for one company; the web words it (company/notes.ts).
--
-- Measured on hermes 2026-12-04, read-only, this body with 175's year ends computed as it will set
-- them (hermes runs 169): 248 changes at 233 of the 6,668 companies with gold quarters (L3Harris,
-- ADM, Greif, H&R Block, Best Buy, Take-Two, Oshkosh, Jefferies, VF, Deckers checked against their
-- filings); 143 with a transition report (123 a 10-KT, 20 a 10-QT), 33 foreign filers' (20-F/40-F
-- have no transition form), 66 more with an 8-K item 5.03 in between, 6 without (inspected: real).
-- Each rule alone kept out: rule 2 33 changes and its 10-KT half 3 (Concrete Pumping's 2 made 1),
-- rule 3 22, rule 4 130, rule 5 77. One company reads in under 10 ms; all 8,142 in about 15 s.
--
-- Read time only: nothing stored, no version bumped, gold.financials and every fiscal label as
-- before. Locks on hermes: a new function (catalog only). Undo: drop the function after deploying
-- the previous query-api image.

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION gold.fiscal_year_changes(p_company_ids text[])
RETURNS TABLE (company_id text, current_end text,
               old_end text, old_first_period_end date, old_reports int,
               old_accession_no text, old_form text, old_filing_date date, old_period_end date,
               new_end text, new_accession_no text, new_form text, new_filing_date date,
               new_period_end date,
               transition_accession_no text, transition_form text,
               transition_filing_date date, transition_period_end date,
               quarters_before int, example_period_end date, example_fiscal_year int)
LANGUAGE sql STABLE AS $fn$
WITH reports AS (
    -- the companies' annual reports, one per period end (the first filed), every CIK of each.
    -- OFFSET 0 keeps each LATERAL a subquery, so its CIK reaches both of silver.filings' branches
    -- as a parameter (their cik indexes); pulled up into a join, the plan reads every company's
    -- 10-Ks by form (L3Harris: 635 ms; fenced, the whole function takes 6 ms)
    SELECT DISTINCT ON (k.company_id, f.report_date)
           k.company_id, f.accession_no, f.form, f.filing_date, f.report_date
    FROM silver.company_ciks k
    CROSS JOIN LATERAL (
        SELECT s.accession_no, s.form, s.filing_date, s.report_date
        FROM silver.filings s
        WHERE s.cik = k.cik
          AND s.form IN ('10-K', '10-K405', '10-KT', '20-F', '40-F')
          AND s.report_date IS NOT NULL
          AND s.filing_date - s.report_date > 14  -- 175: a shell company report is no year end's
        OFFSET 0
    ) f
    WHERE k.company_id = ANY(p_company_ids)
    ORDER BY k.company_id, f.report_date, f.filing_date, f.accession_no
), around AS (
    SELECT r.*,
           lag(r.report_date) OVER w AS prev_date, lag(r.form) OVER w AS prev_form,
           lead(r.report_date) OVER w AS next_date, lead(r.form) OVER w AS next_form
    FROM reports r
    WINDOW w AS (PARTITION BY r.company_id ORDER BY r.report_date)
), kept AS (
    -- (2) a one-off left out, and a 10-KT the next report isn't a year after: the transition
    -- between two ends, no year end of its own. silver.fiscal_year_end_of(to_char(a, 'MMDD'), b)
    -- = to_char(a, 'MMDD') reads "b is within 7 days of an anniversary of a" (175)
    SELECT a.company_id, a.accession_no, a.form, a.filing_date, a.report_date,
           lag(a.report_date) OVER (PARTITION BY a.company_id ORDER BY a.report_date) AS prev_date
    FROM around a
    WHERE NOT (a.prev_date IS NOT NULL AND a.next_date IS NOT NULL
               AND '10-KT' NOT IN (a.form, a.prev_form, a.next_form)
               AND silver.fiscal_year_end_of(to_char(a.prev_date, 'MMDD'), a.report_date)
                   <> to_char(a.prev_date, 'MMDD')
               AND silver.fiscal_year_end_of(to_char(a.report_date, 'MMDD'), a.next_date)
                   <> to_char(a.report_date, 'MMDD')
               AND silver.fiscal_year_end_of(to_char(a.prev_date, 'MMDD'), a.next_date)
                   = to_char(a.prev_date, 'MMDD'))
      AND NOT (a.form = '10-KT' AND a.next_date IS NOT NULL
               AND silver.fiscal_year_end_of(to_char(a.report_date, 'MMDD'), a.next_date)
                   <> to_char(a.report_date, 'MMDD'))
), runs AS (
    -- (1) a run starts at a report off every anniversary of the one before
    SELECT k.*,
           count(*) FILTER (WHERE k.prev_date IS NULL
                               OR silver.fiscal_year_end_of(to_char(k.prev_date, 'MMDD'),
                                                            k.report_date)
                                  <> to_char(k.prev_date, 'MMDD'))
               OVER (PARTITION BY k.company_id ORDER BY k.report_date) AS run
    FROM kept k
), bounds AS (
    SELECT r.company_id, r.run, count(*)::int AS reports,
           min(r.report_date) AS first_report, max(r.report_date) AS last_report,
           (array_agg(r.accession_no ORDER BY r.report_date))[1] AS first_accession,
           (array_agg(r.form ORDER BY r.report_date))[1] AS first_form,
           (array_agg(r.filing_date ORDER BY r.report_date))[1] AS first_filed,
           (array_agg(r.accession_no ORDER BY r.report_date DESC))[1] AS last_accession,
           (array_agg(r.form ORDER BY r.report_date DESC))[1] AS last_form,
           (array_agg(r.filing_date ORDER BY r.report_date DESC))[1] AS last_filed
    FROM runs r
    GROUP BY r.company_id, r.run
), changes AS (
    SELECT o.company_id, c.fiscal_year_end AS current_end, o.reports AS old_reports,
           o.first_report AS old_first, o.last_accession AS old_accession, o.last_form AS old_form,
           o.last_filed AS old_filed, o.last_report AS old_report,
           n.first_accession AS new_accession, n.first_form AS new_form,
           n.first_filed AS new_filed, n.first_report AS new_report,
           p.last_report AS before_report,  -- the run before the old one: its years are its own
           gold.fiscal_year_end(o.last_report, c.fiscal_year_end) AS labelled_year_end
    FROM bounds o
    JOIN bounds n ON n.company_id = o.company_id AND n.run = o.run + 1
    LEFT JOIN bounds p ON p.company_id = o.company_id AND p.run = o.run - 1
    JOIN silver.companies c ON c.company_id = o.company_id
    WHERE c.fiscal_year_end IS NOT NULL
)
SELECT ch.company_id, ch.current_end,
       to_char(ch.old_report, 'MMDD'), ch.old_first, ch.old_reports,
       ch.old_accession, ch.old_form, ch.old_filed, ch.old_report,
       to_char(ch.new_report, 'MMDD'), ch.new_accession, ch.new_form, ch.new_filed,
       ch.new_report,
       t.accession_no, t.form, t.filing_date, t.report_date,
       g.quarters::int, g.last_q4,
       extract(year FROM gold.fiscal_year_end(g.last_q4, ch.current_end) - 7)::int
FROM changes ch
-- (4) gold's quarter ends in the old end's years (RLS), and the last its labels make a fiscal Q4
-- with revenue or net income in it (an annual column the reader sees)
CROSS JOIN LATERAL (
    SELECT count(DISTINCT q.period_end) AS quarters,
           max(q.period_end) FILTER (
               WHERE q.metric IN ('revenue', 'net_income')
                 AND greatest(1, least(4, 4 - round(
                     (gold.fiscal_year_end(q.period_end, ch.current_end) - q.period_end)
                     / 91.31)::int)) = 4) AS last_q4  -- gold.financials' fiscal_quarter (014)
    FROM gold.quarterly_financials q
    WHERE q.company_id = ch.company_id
      AND q.period_end <= ch.old_report + 10
      AND (ch.before_report IS NULL OR q.period_end > ch.before_report + 10)
) g
LEFT JOIN LATERAL (
    SELECT s.accession_no, s.form, s.filing_date, s.report_date
    FROM silver.company_ciks k
    CROSS JOIN LATERAL (
        SELECT s.accession_no, s.form, s.filing_date, s.report_date
        FROM silver.filings s
        WHERE s.cik = k.cik AND s.form IN ('10-KT', '10-QT')
          AND s.report_date > ch.old_report AND s.report_date <= ch.new_report
        OFFSET 0
    ) s
    WHERE k.company_id = ch.company_id
    ORDER BY s.form = '10-KT' DESC, s.report_date DESC, s.filing_date, s.accession_no
    LIMIT 1
) t ON true
-- (3) the old end's last year end isn't the fiscal Q4 of the year gold.financials names it by
-- (014: fiscal_year is the year of its year end less 7 days; a year end's own name is its year
-- less 7 days)
WHERE NOT (greatest(1, least(4, 4 - round((ch.labelled_year_end - ch.old_report)
                                          / 91.31)::int)) = 4
           AND extract(year FROM ch.labelled_year_end - 7) = extract(year FROM ch.old_report - 7))
  AND g.quarters > 0
  -- (5) not a shell's years
  AND NOT EXISTS (
      SELECT 1
      FROM silver.company_ciks k
      CROSS JOIN LATERAL (
          SELECT s.accession_no, s.cik
          FROM silver.filings s
          WHERE s.cik = k.cik AND s.form IN ('8-K', '8-K/A')
            AND s.filing_date > ch.old_report AND s.filing_date <= ch.new_filed
          OFFSET 0
      ) s
      JOIN bronze.submission_filings h ON h.accession_no = s.accession_no AND h.cik = s.cik
      WHERE k.company_id = ch.company_id
        AND '5.06' = ANY(regexp_split_to_array(btrim(h.items), '\s*,\s*')))
$fn$;

COMMENT ON FUNCTION gold.fiscal_year_changes(text[]) IS
    'Changes of these companies'' annual reports'' year end that today''s fiscal labels misname, '
    'where gold holds quarters of the old end''s years (migration 223): the data note '
    'fiscal_year_changed. Read time only; RLS on gold.quarterly_financials applies.';

GRANT EXECUTE ON FUNCTION gold.fiscal_year_changes(text[]) TO query_api;
