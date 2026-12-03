-- A segment's fiscal Q4 read a 10-Q's figure dated as a whole year over the annual report's, and
-- nothing said when a derived quarter of revenue, capex or depreciation came out below zero
-- (db/DESIGN.md "200"). Found and measured on hermes 2026-12-03, read-only.
--
-- 1. gold.refresh_segment_financials (062's body, the edits marked 200): a 10-Q's figure dated as a
--    whole year ranks after an annual report's, as gold's does since 172 (2). Comfort Systems' Q1
--    2026 10-Q tags Q1 2025's Mechanical revenue (1,402,215,000) with 2025's annual context; its
--    10-K gives 6,673,745,000, and Q4 2025 (less the nine months, 4,851,349,000) read
--    -3,449,134,000 instead of 1,822,396,000 (Electrical -1,175M instead of 824M). Run inline on
--    hermes beside 062's body over the 201 companies whose segments have such a figure (2,150
--    facts): 85 quarters change at 23 companies, 47 negative ones are no longer, 73 more cite the
--    10-K instead of the 10-Q at the same value; of the revenue quarters with reported ones on
--    either side, 24 move toward them and none away. 7 come out below zero: eliminations and
--    operating income, which can be, and Novocure's Other International Q4 2018 (a 2020 10-K's
--    recast year), which item 2 names.
-- 2. ops.check_segments (072's body, the edits marked 200) adds segment_negative_quarter (warning):
--    a derived quarter of revenue, capex or depreciation below zero by more than a tenth of the
--    member's largest reported quarter, for a member whose reported quarters (two at least) are all
--    above zero. Such a quarter is the year of one filing less the nine months of another on a
--    different basis: a recast year less nine months the filer never recast (Honeywell's FY2025
--    10-K recast 2024 for Solstice's spin-off: Energy and Sustainability Solutions Q4 2024 read
--    -2,048M), or a filer's own mistagging (Zoetis' FY2025 10-K tags its Dogs and Cats row with
--    HorsesMember contexts: Q4 2024 -4,231M). The filings say so: the detail names the year's
--    filing (annual_accession) and the nine months' (quarter_accessions), the axis, the members
--    (QNames) and the ratio to the largest reported quarter, never a value. One finding per
--    company, metric and quarter (the table's key), its members listed. On hermes, on today's
--    segment gold: 868 findings at 575 companies (705 revenue, 83 capex, 80 depreciation), 183
--    since 2025; 134 of the 338 negative revenue quarters at 211 companies since 2023 the re-survey
--    listed had no finding of any kind. ops.quality_tiers (174's view) lists it. Considered and not
--    shipped (DESIGN.md): pairing the nine months as filed by the year's day (172's rule 1) and the
--    year as filed by the nine months' day (Honeywell's shape). Run inline beside 062's body on 411
--    companies, measured against each member's reported quarters on either side: 120 quarters
--    closer, 35 farther (172's); 184 closer, 95 farther (the other, which made a 1.1M quarter
--    2,161M). Filers change what a member holds without a date to read it by, so the check names
--    those quarters instead.
-- 3. ops.check_segments_version() 72 -> 200: the check_segments catch-up (hourly segments job, not
--    paused) re-checks every company: the check's reads take 41 s for all 3,848 companies with
--    segment gold on hermes.
--
-- Rebuild (the owner's call): item 1 changes stored segment gold only when a company's segments are
-- refreshed (new facts) or rebuilt; it reaches the 201 companies with a 10-Q's figure dated as the
-- year. The refresh of all 201 reads in about 7.5 s on hermes (inline, all of them); writes replace
-- their 12,217 derived and their reported and TTM rows in place. Command (write-up):
--   SELECT gold.refresh_segments(ARRAY(
--       SELECT DISTINCT k.company_id FROM silver.segment_facts f
--       JOIN silver.company_ciks k USING (cik)
--       WHERE f.period_type = 'annual' AND f.form LIKE '10-Q%'));
--
-- Locks on hermes: functions and a view (catalog only). Backout: db/backout/segment_year_200.sql
-- (062's refresh_segment_financials); the check is undone by hand with 072's ops.check_segments,
-- ops.check_segments_version() 72 and 174's ops.quality_tiers.

SET LOCAL lock_timeout = '3s';

-- 1. gold.refresh_segment_financials: 062's body, the edits marked 200 ---------------------------
CREATE OR REPLACE FUNCTION gold.refresh_segment_financials(p_company_ids text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    n integer;
    v_company text;  -- 062
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('gold.segment_financials'), hashtext(id))
    FROM (SELECT DISTINCT id FROM unnest(p_company_ids) id ORDER BY id) ids;

    DELETE FROM gold.segment_financials WHERE company_id = ANY(p_company_ids);

    -- 062: one company at a time. Every step below keys on company_id, so the rows are the same,
    -- but a CTE has no index, so a join or lookup over one read every company of the call: its
    -- cost grew with the square of the call's facts (25 companies: minutes; 200: hours).
    FOR v_company IN SELECT DISTINCT id FROM unnest(p_company_ids) id ORDER BY id LOOP
    WITH RECURSIVE facts AS (
        SELECT k.company_id, f.*, t.priority, m.additive,
               regexp_replace(lower(replace(f.member_label, '&', ' and ')), '[^a-z0-9]+', '',
                              'g') AS label_key,
               -- 200: a 10-Q's figure dated as a whole year ranks after an annual report's
               f.period_type = 'annual' AND f.form LIKE '10-Q%' AS q_year
        FROM silver.company_ciks k
        JOIN silver.segment_facts f ON f.cik = k.cik
        JOIN silver.segment_metric_tags t ON t.metric = f.metric AND t.tag = f.concept
        JOIN silver.segment_metrics m ON m.metric = f.metric AND m.unit = f.unit
        WHERE k.company_id = v_company AND f.axis <> 'total'  -- 062
    ),
    keyed AS (  -- 1a: one QName per label key, the one filed most recently
        -- 062: the first member in 053's DISTINCT ON order, as a window, not a join back to facts
        SELECT f.*, first_value(f.member) OVER (
                   PARTITION BY f.company_id, f.axis, f.label_key
                   ORDER BY f.filed DESC, f.accession_no DESC, f.member) AS canon
        FROM facts f
    ),
    spans AS (
        SELECT company_id, axis, canon, min(filed) AS first_filed, max(filed) AS last_filed
        FROM keyed
        GROUP BY company_id, axis, canon
    ),
    -- 062: 053's self-join of keyed, counted per value instead: facts of each member with the
    -- same period and value, and the pairs of members within each such value. matched is the
    -- join's count(*) (a pair of members contributes rows a x rows b).
    same_value AS (
        SELECT company_id, axis, metric, period_start, period_end, value, canon, count(*) AS facts
        FROM keyed
        WHERE value <> 0
        GROUP BY company_id, axis, metric, period_start, period_end, value, canon
    ),
    shared AS (
        SELECT company_id, axis, array_agg(canon) AS canons, array_agg(facts) AS counts
        FROM same_value
        GROUP BY company_id, axis, metric, period_start, period_end, value
        HAVING count(*) > 1
    ),
    pairs AS (
        SELECT s.company_id, s.axis, a.canon AS old, b.canon AS new, a.facts * b.facts AS pairs
        FROM shared s
        CROSS JOIN LATERAL unnest(s.canons, s.counts) a (canon, facts)
        CROSS JOIN LATERAL unnest(s.canons, s.counts) b (canon, facts)
        WHERE b.canon <> a.canon
    ),
    matches AS (  -- 1b: equal values for the same period, the old member gone before the new
        SELECT p.company_id, p.axis, p.old, p.new, sum(p.pairs)::bigint AS matched,
               max(sb.last_filed) AS new_last_filed
        FROM pairs p
        JOIN spans sa ON sa.company_id = p.company_id AND sa.axis = p.axis
                     AND sa.canon = p.old
        JOIN spans sb ON sb.company_id = p.company_id AND sb.axis = p.axis
                     AND sb.canon = p.new
        WHERE sa.last_filed < sb.first_filed
        GROUP BY p.company_id, p.axis, p.old, p.new
    ),
    renames AS (
        SELECT DISTINCT ON (company_id, axis, old) company_id, axis, old, new
        FROM matches
        ORDER BY company_id, axis, old, matched DESC, new_last_filed DESC, new
    ),
    chain (company_id, axis, old, new, depth) AS (
        SELECT company_id, axis, old, new, 1 FROM renames
        UNION ALL
        SELECT c.company_id, c.axis, c.old, r.new, c.depth + 1
        FROM chain c
        JOIN renames r ON r.company_id = c.company_id AND r.axis = c.axis AND r.old = c.new
        WHERE c.depth < 20
    ),
    final AS (
        SELECT DISTINCT ON (company_id, axis, old) company_id, axis, old, new
        FROM chain
        ORDER BY company_id, axis, old, depth DESC
    ),
    resolved AS (
        SELECT k.*, coalesce(fn.new, k.canon) AS final_member,
               -- 062: 053's LATERAL `o`, the value as first reported at this row's tag priority,
               -- as a window (best's row carries it)
               first_value(k.value) OVER (
                   PARTITION BY k.company_id, k.axis, coalesce(fn.new, k.canon), k.metric,
                                k.period_start, k.period_end, k.priority
                   ORDER BY k.q_year, k.filed, k.accession_no, k.cik, k.member)  -- 200
                   AS first_reported
        FROM keyed k
        LEFT JOIN final fn ON fn.company_id = k.company_id AND fn.axis = k.axis
                          AND fn.old = k.canon
    ),
    aliases AS (  -- 062: every QName merged in, once per member (it was a sub-select per row)
        SELECT company_id, axis, final_member,
               coalesce(array_agg(DISTINCT member ORDER BY member)
                            FILTER (WHERE member <> final_member), '{}') AS aliases
        FROM resolved
        GROUP BY company_id, axis, final_member
    ),
    members AS (  -- label of the latest filing, and every QName merged in
        SELECT DISTINCT ON (r.company_id, r.axis, r.final_member)
               r.company_id, r.axis, r.final_member, r.member_label, a.aliases
        FROM resolved r
        JOIN aliases a USING (company_id, axis, final_member)  -- 062
        ORDER BY r.company_id, r.axis, r.final_member, (r.member = r.final_member) DESC,
                 r.filed DESC, r.accession_no DESC
    ),
    best AS (
        SELECT DISTINCT ON (company_id, axis, final_member, metric, period_start, period_end) *
        FROM resolved
        ORDER BY company_id, axis, final_member, metric, period_start, period_end, priority,
                 q_year, filed DESC, accession_no DESC, cik, member  -- 200
    ),
    year_to_date AS (
        SELECT b.*,
               lag(value)        OVER w AS prev_value,
               lag(period_end)   OVER w AS prev_end,
               lag(accession_no) OVER w AS prev_accession,
               lag(ingested_at)  OVER w AS prev_ingested_at,
               lag(priority)     OVER w AS prev_priority,
               lag(filed)        OVER w AS prev_filed  -- 053
        FROM best b
        WINDOW w AS (PARTITION BY company_id, axis, final_member, metric, period_start
                     ORDER BY period_end)
    ),
    -- 053: when the later year-to-date value was restated (its latest filing's value differs from
    -- the first one reported), a derived quarter takes it as the first filing on or after the
    -- earlier value's filing reported it (the same reporting cycle, so the same segment basis),
    -- not the latest restatement. JPMorgan's FY2022 from its FY2024 10-K, recast for the 2024
    -- merger of Commercial Banking into CIB, less nine months from a 2023 10-Q (the old CIB) made
    -- a CIB quarter of $22.13B beside quarters of $12B. Not restated, or no such filing: the
    -- latest, as before (Vertiv's FY2023 10-K alone reported FY2022 regions differently).
    same_basis AS (
        SELECT y.company_id, y.axis, y.final_member, y.metric, y.prev_end, y.period_end,
               coalesce(r.value, y.value) - y.prev_value AS value, y.unit,
               coalesce(r.concept, y.concept) AS concept, y.axis_qname,
               coalesce(r.accession_no, y.accession_no) AS accession_no,
               coalesce(r.cik, y.cik) AS cik, coalesce(r.form, y.form) AS form,
               coalesce(r.filed, y.filed) AS filed, y.prev_accession,
               greatest(coalesce(r.ingested_at, y.ingested_at), y.prev_ingested_at)
                   AS ingested_at,
               greatest(coalesce(r.priority, y.priority), y.prev_priority) AS priority
        FROM year_to_date y
        -- 062: the first row of 053's DISTINCT ON order, as a LATERAL whose restated test is a
        -- one-time filter: only a restated value reads `resolved` (a scan of it per row before)
        LEFT JOIN LATERAL (
            SELECT r.*
            FROM resolved r
            WHERE y.first_reported IS DISTINCT FROM y.value  -- restated since: pair by cycle
              AND r.company_id = y.company_id AND r.axis = y.axis
              AND r.final_member = y.final_member AND r.metric = y.metric
              AND r.period_start = y.period_start AND r.period_end = y.period_end
              AND r.filed >= y.prev_filed AND NOT r.q_year  -- 200
            ORDER BY r.priority = y.prev_priority DESC NULLS LAST, r.filed, r.accession_no, r.cik,
                     r.member
            LIMIT 1
        ) r ON true
        WHERE y.additive AND y.period_end - y.prev_end BETWEEN 80 AND 120
    ),
    candidates AS (
        SELECT company_id, axis, final_member, metric, period_start, period_end, value, unit,
               'reported' AS value_source, concept, axis_qname, accession_no, cik, form, filed,
               ARRAY[accession_no] AS source_accessions, ingested_at, priority
        FROM best
        WHERE period_type = 'quarter'
        UNION ALL
        SELECT company_id, axis, final_member, metric, prev_end + 1, period_end, value, unit,
               'derived', concept, axis_qname, accession_no, cik, form, filed,
               ARRAY[prev_accession, accession_no], ingested_at, priority
        FROM same_basis  -- 053
    ),
    quarters AS (
        SELECT DISTINCT ON (company_id, axis, final_member, metric, period_end) *
        FROM candidates
        ORDER BY company_id, axis, final_member, metric, period_end, priority,
                 value_source = 'reported' DESC, filed DESC, accession_no DESC,
                 source_accessions DESC, period_start DESC, concept, value, ingested_at DESC,
                 cik
    )
    INSERT INTO gold.segment_financials
        (company_id, span, axis, member, member_label, member_aliases, metric, period_start,
         period_end, value, unit, value_source, source_tag, axis_qname, accession_no,
         filer_cik, form, filed, source_accessions, ingested_at)
    SELECT q.company_id, 'quarter', q.axis, q.final_member, m.member_label, m.aliases, q.metric,
           q.period_start, q.period_end, q.value, q.unit, q.value_source, q.concept,
           q.axis_qname, q.accession_no, q.cik, q.form, q.filed, q.source_accessions,
           q.ingested_at
    FROM quarters q
    JOIN members m ON m.company_id = q.company_id AND m.axis = q.axis
                  AND m.final_member = q.final_member;
    END LOOP;  -- 062

    WITH quarters AS (
        SELECT g.*,
               coalesce(g.period_start - lag(g.period_end) OVER w BETWEEN 0 AND 7, false)
                   AS follows
        FROM gold.segment_financials g
        JOIN silver.segment_metrics m ON m.metric = g.metric
        WHERE g.company_id = ANY(p_company_ids) AND g.span = 'quarter' AND m.additive
        WINDOW w AS (PARTITION BY g.company_id, g.axis, g.member, g.metric ORDER BY g.period_end)
    ),
    windows AS (
        SELECT q.*,
               count(*) OVER w4 AS n_quarters,
               bool_and(follows) OVER w3 AS contiguous,
               first_value(period_start) OVER w4 AS ttm_start,
               sum(value) OVER w4 AS ttm_value,
               max(ingested_at) OVER w4 AS ttm_ingested_at,
               source_accessions || lag(source_accessions, 1) OVER w
                   || lag(source_accessions, 2) OVER w || lag(source_accessions, 3) OVER w
                   AS accessions
        FROM quarters q
        WINDOW w AS (PARTITION BY company_id, axis, member, metric ORDER BY period_end),
               w4 AS (w ROWS 3 PRECEDING),
               w3 AS (w ROWS 2 PRECEDING)
    )
    INSERT INTO gold.segment_financials
        (company_id, span, axis, member, member_label, member_aliases, metric, period_start,
         period_end, value, unit, value_source, source_tag, axis_qname, accession_no,
         filer_cik, form, filed, source_accessions, ingested_at)
    SELECT company_id, 'ttm', axis, member, member_label, member_aliases, metric, ttm_start,
           period_end, ttm_value, unit, 'ttm', source_tag, axis_qname, accession_no, filer_cik,
           form, filed, ARRAY(SELECT DISTINCT a FROM unnest(accessions) a ORDER BY 1),
           ttm_ingested_at
    FROM windows
    WHERE n_quarters = 4 AND contiguous AND period_end - ttm_start + 1 BETWEEN 350 AND 380;

    SELECT count(*) INTO n FROM gold.segment_financials
    WHERE company_id = ANY(p_company_ids) AND span = 'quarter';
    RETURN n;
END
$$;


-- 2. ops.check_segments: 072's body, the edits marked 200 -------------------------------------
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
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 200';


-- 174's view, the row marked 200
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
