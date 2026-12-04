-- The segment check passed a member many times the company's revenue, and said nothing of a
-- derived segment quarter far above the member's reported ones (db/DESIGN.md "231"). Found by the
-- segments survey, re-measured on hermes 2026-12-04, read-only, on today's segment gold.
--
-- 1. ops.check_segments (200's body, the edits marked 231) adds segment_over_revenue (warning): a
--    member of revenue (business segments, geography, products and services) above three times the
--    quarter's revenue. The cover rule (070/072) passes a group when some set of its members makes
--    revenue, so one member far above it passed: Kopin's Q1 2026 10-Q gives Q1 2025's Medical
--    revenue as 358,920,000 (its table prints 358,920 in dollars) against revenue of 10,538,492,
--    and "ASC 606 revenues" alone covered it. Counts by factor, one finding per company and
--    quarter: 1.5 times 831 at 388 companies, 2 times 580 at 288, 3 times 355 at 191, 5 times 204
--    at 108, 10 times 135 at 71. Below 3 they are mostly another basis, not a fault: banks' segment
--    revenue before interest expense against net revenue, Bristol Myers' gross sales line (1.8
--    times). At 3: 355 findings at 191 companies, 65 since 2025, 151 at quarters with no segment
--    finding today (78 at 31 financial companies: insurers' and holding companies' revenue nets
--    losses and investees). The detail names the members (QNames), the largest ratio, the member's
--    filing and the total's, never a value.
-- 2. It adds segment_high_quarter (warning), 200's segment_negative_quarter above zero: a derived
--    quarter of revenue, capex or depreciation above five times the member's largest quarter
--    reported within 400 days (three at least, all above zero). The year and the nine months come
--    from filings on different bases or one mistags the member: Tigo's FY2025 10-K gives EMEA
--    69,478M for the year (its 10-Q quarters reach 21M), Medtronic's Q2 FY2027 10-Q gives Diabetes
--    the half year's total revenue, 17,620M, Broadridge's 2026 10-Qs tag single items of Global
--    Technology and Operations. Counts by factor (revenue, capex, depreciation): 2.5 times 581, 61,
--    53; 3 times 433, 39, 39; 5 times 204, 12, 25; 10 times 104, 6, 13. Under 5 many are seasonal
--    or lumpy lines (eHealth's open-enrollment commissions 3.4 times, Invesco's performance fees
--    2.6). At 5: 241 findings at 175 companies, 52 since 2025, 114 at quarters with no
--    segment finding today. A gold rule for one cause (nine months a later 10-Q recast, read beside
--    the old year: Pentair's Flow) was measured and not shipped (230's header).
-- 3. ops.check_segments_version() 200 -> 231: the check_segments catch-up (hourly segments job, not
--    paused) re-checks every company: 41 s of reads for the 3,848 companies with segment gold, and
--    4.3 s more for the two new findings over all of them. ops.quality_tiers (200's view) lists
--    both.
--
-- No rebuild: the catch-up does it. Locks on hermes: functions and a view (catalog only). Undo by
-- hand (no backout file, as for 200): 200's ops.check_segments, ops.check_segments_version() 200
-- and 200's ops.quality_tiers, then the catch-up re-checks every company again.

SET LOCAL lock_timeout = '3s';

-- 1-2. ops.check_segments: 200's body, the edits marked 231 ------------------------------------
CREATE OR REPLACE FUNCTION ops.check_segments(p_company_ids text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    run bigint;
    n integer;
BEGIN
    INSERT INTO ops.quality_runs (companies)
    SELECT count(DISTINCT id) FROM unnest(p_company_ids) id
    RETURNING run_id INTO run;

    DELETE FROM ops.quality_findings
    WHERE company_id = ANY(p_company_ids) AND check_name LIKE 'segment\_%';

    WITH members AS (
        SELECT company_id,
               CASE WHEN axis = 'reconciliation' THEN 'business_segment' ELSE axis END
                   AS checked_axis,
               axis, metric, period_end, value, accession_no
        FROM gold.segment_financials
        WHERE company_id = ANY(p_company_ids) AND span = 'quarter'
          AND (metric = 'revenue'
               OR (metric = 'operating_income' AND axis IN ('business_segment',
                                                            'reconciliation')))
    ),
    segment_sums AS (
        SELECT company_id, checked_axis, metric, period_end,
               sum(value) FILTER (WHERE axis <> 'reconciliation') AS segments
        FROM members
        GROUP BY company_id, checked_axis, metric, period_end
    ),
    kept AS (  -- a reconciliation member that just restates the segments' sum isn't an addend
        SELECT m.*
        FROM members m
        JOIN segment_sums s USING (company_id, checked_axis, metric, period_end)
        WHERE NOT (m.axis = 'reconciliation' AND s.segments <> 0
                   AND abs(m.value - s.segments) <= 0.005 * abs(s.segments))
    ),
    sums AS (
        SELECT company_id, checked_axis, metric, period_end,
               sum(value) AS total, array_agg(value) AS parts,
               count(*) FILTER (WHERE axis <> 'reconciliation') AS n_members,
               max(accession_no) AS accession_no
        FROM kept
        GROUP BY company_id, checked_axis, metric, period_end
    ),
    reported AS (  -- 200: each member's reported quarters of a metric that can't be below zero
        SELECT company_id, axis, member, metric, count(*) AS quarters,
               bool_and(value > 0) AS positive, max(value) AS top
        FROM gold.segment_financials
        WHERE company_id = ANY(p_company_ids) AND span = 'quarter' AND value_source = 'reported'
          AND metric IN ('revenue', 'capex', 'depreciation_amortization')
          AND axis <> 'reconciliation'
        GROUP BY company_id, axis, member, metric
    ),
    negative AS (  -- 200: one finding per company, metric and quarter (the table's key)
        SELECT q.company_id, q.metric, q.period_end,
               jsonb_build_object(
                   'axis', min(q.axis),
                   'members', to_jsonb(array_agg(DISTINCT q.member ORDER BY q.member)),
                   'ratio', round(min(q.value / r.top), 2),
                   'annual_accession', max(q.accession_no),
                   'quarter_accessions', to_jsonb(array_agg(DISTINCT q.source_accessions[1]
                                                            ORDER BY q.source_accessions[1])))
                   AS detail
        FROM gold.segment_financials q
        JOIN reported r ON r.company_id = q.company_id AND r.axis = q.axis
                       AND r.member = q.member AND r.metric = q.metric
        WHERE q.company_id = ANY(p_company_ids) AND q.span = 'quarter'
          AND q.value_source = 'derived' AND q.value < -0.1 * r.top
          AND r.positive AND r.quarters >= 2
        GROUP BY q.company_id, q.metric, q.period_end
    ),
    -- 231 (1): a member of revenue above three times the quarter's revenue, whatever the cover
    -- says (one member alone can cover it): Kopin's Q1 2026 10-Q gives Q1 2025's Medical revenue
    -- as 358,920,000 (it prints 358,920 in a whole-dollar table) against revenue of 10,538,492.
    -- The member isn't a share of that revenue: the filer's scale, another basis (an investee's
    -- revenue, gross sales), or a total gold has wrong. The detail names the members (QNames), the
    -- largest ratio and the two filings, never a value.
    over_revenue AS (
        SELECT s.company_id, s.period_end,
               jsonb_build_object(
                   'axis', min(s.axis),
                   'members', to_jsonb(array_agg(DISTINCT s.member ORDER BY s.member)),
                   'ratio', round(max(s.value / g.value), 2),
                   'accession_no', max(s.accession_no),
                   'total_accession', max(g.accession_no)) AS detail
        FROM gold.segment_financials s
        JOIN gold.quarterly_financials g
          ON g.company_id = s.company_id AND g.metric = 'revenue'
         AND g.period_end = s.period_end AND g.unit = s.unit
        WHERE s.company_id = ANY(p_company_ids) AND s.span = 'quarter' AND s.metric = 'revenue'
          AND s.axis IN ('business_segment', 'geography', 'product_service')
          AND g.value > 0 AND s.value > 3 * g.value
        GROUP BY s.company_id, s.period_end
    ),
    -- 231 (2): 200's twin above zero: a derived quarter of revenue, capex or depreciation above
    -- five times the member's largest quarter reported within 400 days (three at least, all above
    -- zero). Its two filings give the member on different bases, or one mistags it: Tigo's FY2025
    -- 10-K gives its regions in another scale (EMEA 69.5B for the year), Medtronic's Q2 FY2027
    -- 10-Q gives Diabetes the half year's total revenue (17,620M). The detail as 200's.
    high AS (
        SELECT q.company_id, q.metric, q.period_end,
               jsonb_build_object(
                   'axis', min(q.axis),
                   'members', to_jsonb(array_agg(DISTINCT q.member ORDER BY q.member)),
                   'ratio', round(max(q.value / r.top), 2),
                   'annual_accession', max(q.accession_no),
                   'quarter_accessions', to_jsonb(array_agg(DISTINCT q.source_accessions[1]
                                                            ORDER BY q.source_accessions[1])))
                   AS detail
        FROM gold.segment_financials q
        CROSS JOIN LATERAL (
            SELECT count(*) AS quarters, bool_and(x.value > 0) AS positive, max(x.value) AS top
            FROM gold.segment_financials x
            WHERE x.company_id = q.company_id AND x.axis = q.axis AND x.member = q.member
              AND x.metric = q.metric AND x.span = 'quarter' AND x.value_source = 'reported'
              AND abs(x.period_end - q.period_end) <= 400
        ) r
        WHERE q.company_id = ANY(p_company_ids) AND q.span = 'quarter'
          AND q.value_source = 'derived' AND q.axis <> 'reconciliation'
          AND q.metric IN ('revenue', 'capex', 'depreciation_amortization')
          AND r.quarters >= 3 AND r.positive AND q.value > 5 * r.top
        GROUP BY q.company_id, q.metric, q.period_end
    ),
    findings AS (
        SELECT s.company_id, 'segment_sum_' || s.checked_axis AS check_name, s.metric,
               s.period_end, 'warning' AS severity,
               jsonb_build_object('axis', s.checked_axis, 'members', s.n_members,
                                  'deviation', round((s.total - g.value) / abs(g.value), 4),
                                  'accession_no', s.accession_no,
                                  'total_accession', g.accession_no) AS detail
        FROM sums s
        JOIN gold.quarterly_financials g
          ON g.company_id = s.company_id AND g.metric = s.metric
         AND g.period_end = s.period_end
        WHERE s.n_members >= 2 AND g.value <> 0
          AND abs(s.total - g.value) > 0.01 * abs(g.value)
          AND NOT EXISTS (SELECT 1 FROM unnest(s.parts) p
                          WHERE abs(s.total - p - g.value) <= 0.01 * abs(g.value))
          -- 070: members that overlap (a parent beside its children, two cuts of the same
          -- revenue) aren't a deviation: some set of them makes the figure (header)
          -- 072: a zero member adds nothing to any set, and the members below zero (corporate
          -- costs, eliminations) count once in every set: the search is over the positive members
          -- for the figure less the negative ones (NVIDIA's two cuts beside its corporate costs)
          AND NOT coalesce(ops.segment_cover(
                  ARRAY(SELECT p FROM unnest(s.parts) p WHERE p > 0),
                  g.value - (SELECT coalesce(sum(p), 0) FROM unnest(s.parts) p WHERE p < 0),
                  0.005 * abs(g.value)), false)
        UNION ALL
        SELECT company_id, 'segment_negative_quarter', metric, period_end, 'warning', detail
        FROM negative  -- 200
        UNION ALL
        SELECT company_id, 'segment_over_revenue', 'revenue', period_end, 'warning', detail
        FROM over_revenue  -- 231
        UNION ALL
        SELECT company_id, 'segment_high_quarter', metric, period_end, 'warning', detail
        FROM high  -- 231
    )
    INSERT INTO ops.quality_findings
        (company_id, check_name, metric, period_end, severity, detail, run_id)
    SELECT company_id, check_name, metric, period_end, severity, detail, run
    FROM findings
    ON CONFLICT DO NOTHING;
    GET DIAGNOSTICS n = ROW_COUNT;

    UPDATE ops.quality_runs SET findings = n, by_check = coalesce((
        SELECT jsonb_object_agg(check_name, c)
        FROM (SELECT check_name, count(*) AS c FROM ops.quality_findings
              WHERE run_id = run GROUP BY check_name) x), '{}')
    WHERE run_id = run;

    INSERT INTO ops.quality_companies (company_id, run_id, checked_at, errors, warnings)
    SELECT c.company_id, run, now(),
           count(f.*) FILTER (WHERE f.severity = 'error'),
           count(f.*) FILTER (WHERE f.severity = 'warning')
    FROM silver.companies c
    LEFT JOIN ops.quality_findings f ON f.company_id = c.company_id
    WHERE c.company_id = ANY(p_company_ids)
    GROUP BY c.company_id
    ON CONFLICT (company_id) DO UPDATE SET run_id = EXCLUDED.run_id,
        checked_at = EXCLUDED.checked_at, errors = EXCLUDED.errors,
        warnings = EXCLUDED.warnings;

    RETURN n;
END
$$;


-- 3. ops.check_segments_version(): the catch-up re-checks every company -----------------------
CREATE OR REPLACE FUNCTION ops.check_segments_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 231';

-- 3. 200's view, the rows marked 231
CREATE OR REPLACE VIEW ops.quality_tiers AS
WITH found AS (
    SELECT f.check_name, f.severity, count(*) AS findings,
           count(DISTINCT f.company_id) AS companies,
           count(*) FILTER (WHERE q.figures IS NOT NULL) AS counted
    FROM ops.quality_findings f
    LEFT JOIN ops.quality_companies q ON q.company_id = f.company_id
    GROUP BY f.check_name, f.severity
),
checks AS (
    SELECT check_name, severity
    FROM (VALUES ('impossible_value', 'error'), ('overlapping_quarters', 'error'),
                 ('tag_disagreement', 'warning'), ('statement_mismatch', 'warning'),
                 ('printed_mismatch', 'warning'),  -- 167
                 ('outlier', 'warning'), ('sign_flip', 'warning'),
                 ('annual_sum', 'warning'), ('calendar_collision', 'warning'),
                 ('segment_sum_business_segment', 'warning'), ('segment_sum_geography', 'warning'),
                 ('segment_sum_product_service', 'warning'),
                 ('segment_negative_quarter', 'warning'),  -- 200
                 ('segment_over_revenue', 'warning'), ('segment_high_quarter', 'warning'),  -- 231
                 ('mistagged_fact', 'info'), ('series_gap', 'info'), ('net_debt_gap', 'info'),
                 ('outlier', 'info'), ('sign_flip', 'info'), ('annual_sum', 'info'),
                 ('restatement', 'info')) v(check_name, severity)
    UNION
    SELECT check_name, severity FROM found
),
figures AS (
    SELECT sum(figures) AS figures FROM ops.quality_companies
)
SELECT c.check_name, c.severity,
       coalesce(f.findings, 0) AS findings,
       coalesce(f.companies, 0) AS companies,
       -- 174: companies with figures to check (1,470 of 8,136 on hermes had none)
       (SELECT count(*) FROM ops.quality_companies WHERE figures > 0) AS companies_checked,
       (SELECT max(checked_at) FROM ops.quality_runs) AS last_checked_at,
       ops.quality_tier(c.check_name, c.severity) AS tier,
       g.figures,
       round(1000.0 * coalesce(f.counted, 0) / nullif(g.figures, 0), 3) AS per_1000
FROM checks c
LEFT JOIN found f ON f.check_name = c.check_name AND f.severity = c.severity
CROSS JOIN figures g;
