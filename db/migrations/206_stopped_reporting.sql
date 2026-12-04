-- 206: no expected 10-K or 10-Q from a company that filed Form 15 to stop reporting (the third
-- re-survey, 2026-12-03). gold.expected_filings (017) and gold.expected_filings_recent (032) project
-- the next two periods for every company whose last 10-K or 10-Q was filed within 400 days, and
-- never read a later Form 15 (15-12B, 15-12G, 15-15D, 15F; and their amendments), which ends or
-- suspends the duty to file them. On hermes 93 of the 282 overdue expected filings (61
-- companies), 5 due and 58 upcoming were at such companies: Encision, 10 months "late" after its
-- 15-12G of 2026-01-29; Stratus Properties, Sleep Number, Qwest. The calendar, the home page's
-- Expected card and "late" marks, the company profile and MCP's get_company_profile read them.
-- A company that reports again after its Form 15 is expected again (the 15 is then before its last
-- report). Read time: nothing stored.
--
-- Locks on hermes: CREATE OR REPLACE of two functions (catalog only). No backout file touches
-- them; to undo, 017's and 032's bodies.

SET LOCAL lock_timeout = '3s';

-- gold.expected_filings: 017's body, the edits marked 206 -----------------------------------------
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
-- 206: the latest Form 15 (15-12B, 15-12G, 15-15D, a foreign issuer's 15F, or their amendments):
-- a company that files one after its last 10-K or 10-Q has stopped reporting
stopped AS (
    SELECT s.company_id, max(s.filing_date) AS stopped_on
    FROM silver.filings s
    WHERE s.form = ANY(ARRAY['15-12B', '15-12G', '15-15D', '15F-12B', '15F-12G', '15F-15D', '15-12B/A',
                           '15-12G/A', '15-15D/A', '15F-12B/A', '15F-12G/A', '15F-15D/A'])
      AND s.filing_date <= p_as_of
      AND s.company_id = ANY(p_company_ids)
    GROUP BY s.company_id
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

-- gold.expected_filings_recent: 032's body, the edits marked 206 (change both together) -----------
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
-- 206: the latest Form 15 (15-12B, 15-12G, 15-15D, a foreign issuer's 15F, or their amendments):
-- a company that files one after its last 10-K or 10-Q has stopped reporting
stopped AS (
    SELECT s.company_id, max(s.filing_date) AS stopped_on
    FROM silver.filings s
    WHERE s.form = ANY(ARRAY['15-12B', '15-12G', '15-15D', '15F-12B', '15F-12G', '15F-15D', '15-12B/A',
                           '15-12G/A', '15-15D/A', '15F-12B/A', '15F-12G/A', '15F-15D/A'])
      AND s.filing_date <= p_as_of
      AND s.company_id IS NOT NULL
    GROUP BY s.company_id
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
