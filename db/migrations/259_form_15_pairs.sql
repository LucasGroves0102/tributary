-- 259: a Form 15 filed the same day as an S-8 POS (a 15-15D) or an 8-A12B (a 15-12G) doesn't stop
-- a company reporting (the owner's decision 46, finding 211, the seventh pass).
--
-- 206 ended a company's expected 10-Ks and 10-Qs after any Form 15 (15-12B, 15-12G, 15-15D, 15F and
-- their amendments) filed on or after its last report. Two pairs are not the company stopping:
-- - a 15-15D beside S-8 POS forms suspends the duty an employee plan's registration brought; the
--   company's own class stays registered (Magnera: 10-K 2026-11-25, then two 15-15Ds and S-8 POS on
--   2026-11-30; Omega Flex: 15-15D and S-8 POS 2026-11-19);
-- - a 15-12G beside an 8-A12B moves the class from 12(g) to 12(b) (PetMed: 15-12G, 8-A12B and
--   8-A12B/A 2026-11-27).
-- The calendar showed none of their next reports.
--
-- "Filed with" is the same company (silver.filings.company_id, as 206 reads Form 15s) and the same
-- filing date. Measured on hermes (2026-12-07, read-only, every Form 15 of a company, 1,721 rows,
-- against whether the company filed a 10-K or 10-Q within 200 days after it): same day, 98 15-15Ds
-- (60 companies) beside S-8 POS and 10 15-12Gs (10 companies) beside an 8-A12B or 8-A12B/A (2 only
-- beside the amendment); every one reported again but Magnera's, Omega Flex's and PetMed's, too
-- recent to tell. One day apart loses a real stop: Qwest's 8-A12B of 2026-06-11 and 15-12G of
-- 2026-06-12 (no 10-Q since 2026-05-05). A 15-12G beside S-8 POS is no pair: 10 of the 44
-- same-day ones filed 200 days or more before stopped. A Form 25 within 30 days changes nothing:
-- the six same-day pairs beside one all reported again. No 15-15D/A or 15-12G/A has a pair on
-- hermes; they follow their forms.
--
-- 1. silver.last_form_15(as_of): each company's latest Form 15 filed by that day, the pairs above
--    left out. The ONE Form 15 test: a company has stopped reporting when its row's filing date is
--    on or after its last periodic report's. The calendar reads it here; anything else asking
--    whether a company stopped (peers, decision 45) reads it too, never a form list of its own.
--    Filter on company_id outside it: the filter reaches the index (inlined, DISTINCT ON).
-- 2. gold.expected_filings and gold.expected_filings_recent read it (206's bodies, the stopped CTE
--    only).
--
-- Measured on hermes (2026-12-07, read-only, both bodies inline from this file): over every company
-- the estimates go from 10,470 to 10,476, the 6 upcoming ones of Magnera, Omega Flex and PetMed;
-- no other company's change (overdue 185, due 439 both). One company costs up to about 10 ms
-- more (JPMorgan 62 to 71 ms; Apple, Microsoft, Magnera 3-11 ms), custom or generic plan, hash and
-- merge joins on or off; every company 2.8-3.1 s both; the home page's body (the open catalog's
-- companies) about 1.3-1.5 s both (about 10.5-11 s without hash and merge joins; the order varies
-- between runs).
--
-- Read time: nothing stored, no version. Locks on hermes: one CREATE FUNCTION and CREATE OR REPLACE
-- of two (catalog only). No backout file touches them; to undo, 206's bodies, then DROP FUNCTION
-- silver.last_form_15(date).

SET LOCAL lock_timeout = '3s';

-- silver.last_form_15: the one Form 15 test --------------------------------------------------------
CREATE FUNCTION silver.last_form_15(p_as_of date DEFAULT current_date)
RETURNS TABLE (company_id text, filing_date date, accession_no text, form text)
LANGUAGE sql STABLE AS $$
SELECT DISTINCT ON (s.company_id) s.company_id, s.filing_date, s.accession_no, s.form
FROM silver.filings s
WHERE s.form = ANY(ARRAY['15-12B', '15-12G', '15-15D', '15F-12B', '15F-12G', '15F-15D', '15-12B/A',
                         '15-12G/A', '15-15D/A', '15F-12B/A', '15F-12G/A', '15F-15D/A'])
  AND s.filing_date <= p_as_of
  AND s.company_id IS NOT NULL
  -- not a plan's (15-15D with S-8 POS) or a move to 12(b) (15-12G with 8-A12B), the same company
  -- the same day. The OR keeps the probe per Form 15 row: as an anti-join it read every S-8 POS and
  -- 8-A12B (1.6 s for one company, under 3 ms this way)
  AND (s.form <> ALL (ARRAY['15-15D', '15-15D/A', '15-12G', '15-12G/A'])
       OR NOT EXISTS (
           SELECT 1
           FROM silver.filings p
           WHERE p.company_id = s.company_id
             AND p.filing_date = s.filing_date
             AND p.form = ANY(CASE WHEN s.form IN ('15-15D', '15-15D/A') THEN ARRAY['S-8 POS']
                                   ELSE ARRAY['8-A12B', '8-A12B/A'] END)))
ORDER BY s.company_id, s.filing_date DESC, s.accession_no DESC
$$;

COMMENT ON FUNCTION silver.last_form_15(date) IS
    'Each company''s latest Form 15 (15-12B, 15-12G, 15-15D, 15F; amendments) filed by p_as_of, '
    'a 15-15D filed the same day as S-8 POS (an employee plan) or a 15-12G the same day as an '
    '8-A12B (a move to 12(b)) left out (migration 259). The one Form 15 test: a company has stopped '
    'reporting when filing_date is on or after its last periodic report''s. Read time.';

-- gold.expected_filings: 206's body, the stopped CTE 259's ---------------------------------------
CREATE OR REPLACE FUNCTION gold.expected_filings(p_company_ids text[], p_as_of date DEFAULT current_date,
                                      p_periods int DEFAULT 2)
RETURNS TABLE (company_id text, form text, period_end date, expected_date date, deadline date,
               deadline_days int, filer_category text, basis text, typical_lag_days int,
               lag_samples int, last_period_end date, last_filed date, status text)
LANGUAGE sql STABLE AS $$
WITH reports AS (  -- originals: the first filing per form and period
    SELECT r.company_id, r.form, r.period_end, min(r.filing_date) AS filing_date
    FROM silver.company_reports(p_company_ids) r
    WHERE r.form IN ('10-K', '10-Q') AND r.period_end IS NOT NULL AND r.filing_date <= p_as_of
    GROUP BY r.company_id, r.form, r.period_end
),
latest AS (
    SELECT r.company_id, max(r.period_end) AS last_period_end, max(r.filing_date) AS last_filed
    FROM reports r
    GROUP BY r.company_id
),
-- 206: a company that files a Form 15 after its last 10-K or 10-Q has stopped reporting; 259: which
-- Form 15s count is silver.last_form_15's
stopped AS (
    SELECT f.company_id, f.filing_date AS stopped_on
    FROM silver.last_form_15(p_as_of) f
    WHERE f.company_id = ANY(p_company_ids)
),
lags AS (
    SELECT x.company_id, x.form,
           percentile_disc(0.5) WITHIN GROUP (ORDER BY x.lag) AS lag,
           count(*)::int AS samples
    FROM (
        SELECT r.company_id, r.form, r.filing_date - r.period_end AS lag,
               row_number() OVER (PARTITION BY r.company_id, r.form
                                  ORDER BY r.period_end DESC) AS n
        FROM reports r
        WHERE r.filing_date - r.period_end BETWEEN 1 AND 180
    ) x
    WHERE x.n <= CASE x.form WHEN '10-K' THEN 4 ELSE 8 END
    GROUP BY x.company_id, x.form
),
periods AS (
    SELECT l.company_id, l.last_period_end, l.last_filed,
           CASE WHEN l.last_period_end
                     = (date_trunc('month', l.last_period_end) + interval '1 month - 1 day')::date
                THEN (date_trunc('month', l.last_period_end + make_interval(months => 3 * k.k))
                      + interval '1 month - 1 day')::date
                ELSE l.last_period_end + 91 * k.k
           END AS period_end
    FROM latest l
    CROSS JOIN generate_series(1, p_periods) AS k(k)
    LEFT JOIN stopped st ON st.company_id = l.company_id  -- 206
    WHERE l.last_filed >= p_as_of - 400
      AND (st.stopped_on IS NULL OR st.stopped_on < l.last_filed)  -- 206
),
typed AS (
    SELECT p.*, gold.filer_category(c.filer_categories) AS category,
           CASE
               WHEN c.fiscal_year_end IS NOT NULL THEN
                   CASE WHEN gold.fiscal_year_end(p.period_end, c.fiscal_year_end) - p.period_end
                             <= 20
                        THEN '10-K' ELSE '10-Q' END
               WHEN EXISTS (SELECT 1 FROM reports r
                            WHERE r.company_id = p.company_id AND r.form = '10-K'
                              AND r.period_end BETWEEN p.period_end - 380 AND p.period_end - 350)
                   THEN '10-K'
               ELSE '10-Q'
           END AS form
    FROM periods p
    JOIN silver.companies c ON c.company_id = p.company_id
),
dated AS (
    SELECT t.*, g.lag, coalesce(g.samples, 0) AS samples,
           gold.filing_deadline_days(t.category, t.form) AS deadline_days,
           gold.next_business_day(t.period_end + gold.filing_deadline_days(t.category, t.form))
               AS deadline,
           CASE WHEN g.samples >= 2 THEN gold.next_business_day(t.period_end + g.lag) END
               AS from_history
    FROM typed t
    LEFT JOIN lags g ON g.company_id = t.company_id AND g.form = t.form
)
SELECT d.company_id, d.form, d.period_end,
       coalesce(least(d.from_history, d.deadline), d.from_history, d.deadline) AS expected_date,
       d.deadline, d.deadline_days, d.category,
       CASE WHEN d.from_history > d.deadline THEN 'history_capped'
            WHEN d.from_history IS NOT NULL THEN 'history'
            WHEN d.deadline IS NOT NULL THEN 'deadline'
       END AS basis,
       d.lag, d.samples, d.last_period_end, d.last_filed,
       CASE WHEN p_as_of <= d.period_end THEN 'upcoming'
            WHEN p_as_of <= coalesce(d.deadline, d.from_history, p_as_of) THEN 'due'
            ELSE 'overdue'
       END AS status
FROM dated d
ORDER BY d.company_id, d.period_end
$$;

-- gold.expected_filings_recent: 206's body, the stopped CTE 259's (change both together) ----------
CREATE OR REPLACE FUNCTION gold.expected_filings_recent(p_as_of date DEFAULT current_date,
                                             p_periods int DEFAULT 2)
RETURNS TABLE (company_id text, form text, period_end date, expected_date date, deadline date,
               deadline_days int, filer_category text, basis text, typical_lag_days int,
               lag_samples int, last_period_end date, last_filed date, status text)
LANGUAGE sql STABLE AS $$
WITH reports AS (  -- originals: the first filing per form and period
    SELECT r.company_id, r.form, r.period_end, min(r.filing_date) AS filing_date
    FROM (
        SELECT DISTINCT ON (f.company_id, f.accession_no)
               f.company_id, f.form, f.filing_date,
               coalesce(f.report_date, d.period_of_report) AS period_end
        FROM silver.filings f
        LEFT JOIN bronze.filing_documents d ON d.accession_no = f.accession_no
        WHERE f.form IN ('10-K', '10-Q')
          AND f.filing_date BETWEEN p_as_of - 1500 AND p_as_of
          AND f.filed_on >= p_as_of - 1507
          AND f.company_id IN (SELECT x FROM authz.readable_companies('financials') x
                               UNION SELECT x FROM authz.readable_companies('filings') x)
        ORDER BY f.company_id, f.accession_no, f.report_date NULLS LAST
    ) r
    WHERE r.period_end IS NOT NULL
    GROUP BY r.company_id, r.form, r.period_end
),
latest AS (
    SELECT r.company_id, max(r.period_end) AS last_period_end, max(r.filing_date) AS last_filed
    FROM reports r
    GROUP BY r.company_id
),
-- 206: a company that files a Form 15 after its last 10-K or 10-Q has stopped reporting; 259: which
-- Form 15s count is silver.last_form_15's
stopped AS (
    SELECT f.company_id, f.filing_date AS stopped_on
    FROM silver.last_form_15(p_as_of) f
),
lags AS (
    SELECT x.company_id, x.form,
           percentile_disc(0.5) WITHIN GROUP (ORDER BY x.lag) AS lag,
           count(*)::int AS samples
    FROM (
        SELECT r.company_id, r.form, r.filing_date - r.period_end AS lag,
               row_number() OVER (PARTITION BY r.company_id, r.form
                                  ORDER BY r.period_end DESC) AS n
        FROM reports r
        WHERE r.filing_date - r.period_end BETWEEN 1 AND 180
    ) x
    WHERE x.n <= CASE x.form WHEN '10-K' THEN 4 ELSE 8 END
    GROUP BY x.company_id, x.form
),
periods AS (
    SELECT l.company_id, l.last_period_end, l.last_filed,
           CASE WHEN l.last_period_end
                     = (date_trunc('month', l.last_period_end) + interval '1 month - 1 day')::date
                THEN (date_trunc('month', l.last_period_end + make_interval(months => 3 * k.k))
                      + interval '1 month - 1 day')::date
                ELSE l.last_period_end + 91 * k.k
           END AS period_end
    FROM latest l
    CROSS JOIN generate_series(1, p_periods) AS k(k)
    LEFT JOIN stopped st ON st.company_id = l.company_id  -- 206
    WHERE l.last_filed >= p_as_of - 400
      AND (st.stopped_on IS NULL OR st.stopped_on < l.last_filed)  -- 206
),
typed AS (
    SELECT p.*, gold.filer_category(c.filer_categories) AS category,
           CASE
               WHEN c.fiscal_year_end IS NOT NULL THEN
                   CASE WHEN gold.fiscal_year_end(p.period_end, c.fiscal_year_end) - p.period_end
                             <= 20
                        THEN '10-K' ELSE '10-Q' END
               WHEN EXISTS (SELECT 1 FROM reports r
                            WHERE r.company_id = p.company_id AND r.form = '10-K'
                              AND r.period_end BETWEEN p.period_end - 380 AND p.period_end - 350)
                   THEN '10-K'
               ELSE '10-Q'
           END AS form
    FROM periods p
    JOIN silver.companies c ON c.company_id = p.company_id
),
dated AS (
    SELECT t.*, g.lag, coalesce(g.samples, 0) AS samples,
           gold.filing_deadline_days(t.category, t.form) AS deadline_days,
           gold.next_business_day(t.period_end + gold.filing_deadline_days(t.category, t.form))
               AS deadline,
           CASE WHEN g.samples >= 2 THEN gold.next_business_day(t.period_end + g.lag) END
               AS from_history
    FROM typed t
    LEFT JOIN lags g ON g.company_id = t.company_id AND g.form = t.form
)
SELECT d.company_id, d.form, d.period_end,
       coalesce(least(d.from_history, d.deadline), d.from_history, d.deadline) AS expected_date,
       d.deadline, d.deadline_days, d.category,
       CASE WHEN d.from_history > d.deadline THEN 'history_capped'
            WHEN d.from_history IS NOT NULL THEN 'history'
            WHEN d.deadline IS NOT NULL THEN 'deadline'
       END AS basis,
       d.lag, d.samples, d.last_period_end, d.last_filed,
       CASE WHEN p_as_of <= d.period_end THEN 'upcoming'
            WHEN p_as_of <= coalesce(d.deadline, d.from_history, p_as_of) THEN 'due'
            ELSE 'overdue'
       END AS status
FROM dated d
ORDER BY d.company_id, d.period_end
$$;
