-- Backout of 255_basis_breaks.sql (never a migration: README.md): gold.derived_rows and
-- ops.check_financials back to their bodies before 255 (243's, 253's), gold.basis_breaks dropped (a
-- margin on a quarter whose line and revenue are on two bases served again, Accendra's Q1 2025
-- gross margin 78.1%, and TTM sums across a recast: Honeywell's TTM revenue at 2026-09-30,
-- 33,614M). The versions stay 255 (db/CLAUDE.md: a backout leaves the versions), so the catch-up
-- rebuilds nothing by itself: list the companies built at 255 first, then run this, then rebuild
-- them (facts-fetcher --rebuild --ciks, their CIKs; or the financials-rebuild job), replay their
-- history (gold.rebuild_known of the same list) and re-check them (ops.check_financials):
--
--   SELECT company_id FROM ops.company_builds WHERE kind = 'gold' AND version = 255;
--
-- Same signatures: no other image needed. Run it as the migration owner, the migrate login
-- `tributary` (SET ROLE as below): run as postgres, a function it re-creates would belong to
-- postgres, and the non-superuser migrate login could never replace it again. The guard below
-- refuses any login that doesn't own the functions, and any database where a newer backout hasn't
-- run yet (README.md, Order).
--
--   sudo -u postgres psql -d tributary -v ON_ERROR_STOP=1 -1 -c 'SET ROLE tributary' -f basis_breaks_255.sql

BEGIN;
SET LOCAL lock_timeout = '10s';

-- guard (scripts/backout_guards.py writes it; db/backout/README.md, Order). It refuses, changing
-- nothing, unless every newer backout has run (newest first: company_tags_272.sql,
-- shell_history_265.sql, q4_recast_264.sql, copied_instants_263.sql, equity_basis_257.sql,
-- annual_per_share_256.sql) and this one hasn't, and unless the login owns the functions (the
-- migrate login; header).
DO $guard$
DECLARE
    w record;
    fn_owner text;
BEGIN
    FOR w IN SELECT v.fn, v.want, to_regprocedure(v.fn) AS id FROM (VALUES
        ('gold.amount_currency(text)', 'd59a928b3b91fb9a6da98fc15e72a536'),
        ('gold.amount_currency_of(text)', NULL),
        ('gold.amount_currency_of(text,date)', '7ef505eacda72c0de066a26d5f3303ed'),
        ('gold.annual_per_share(text,integer)', NULL),
        ('gold.annual_per_share(text,integer,date)', '644d2e39b15eaed4cf66fa548f0a714b'),
        ('gold.basis_breaks(gold.quarter_row[])', 'd98938c97d0b5d2eb561ceedc1eb1814'),
        ('gold.best_facts(text[])', NULL),
        ('gold.best_facts(text[],date)', 'f2bc98984a9b44b7619719dc1862b69e'),
        ('gold.companies_for_ciks(text[])', '5f02b9f1e395d7f743635d0a399f8f6c'),
        ('gold.company_confidence(text,text,date)', '41c7e0fdee366021092db7988acda051'),
        ('gold.company_financials_at(text,date,text,text[])', '63de4900f9b4285f61d220d0141ceda7'),
        ('gold.derived_rows(text[],date,gold.quarter_row[])', 'ba799fd213a99b892ef65e10a474f358'),
        ('gold.figure_facts(text,text,date)', '6789892e97611dd6c0260a25f695d7fc'),
        ('gold.filing_figures(text,text)', '51376508ac8a1a66d7e42cc92852346f'),
        ('gold.financial_rows(text[],date)', '341a1dec1ff52a3b51a05312c7e0de16'),
        ('gold.financials_at(date)', '9bdd938e555828de0b4eed294e0dad5d'),
        ('gold.input_values(jsonb)', '06de5fab08b2d846d578a006a9efc859'),
        ('gold.knowledge_facts(text)', '5421543b48b7db69848a57c83217a158'),
        ('gold.known_changed_from(text)', '61c37386d5747694eadbb421824e579f'),
        ('gold.latest_equity(text)', NULL),
        ('gold.latest_equity(text,date)', '1890ba1959496c3ea2c74996620e23c1'),
        ('gold.latest_period(text)', NULL),
        ('gold.latest_period(text,date)', 'a666140990b5da7e3a53846f08a39bf6'),
        ('gold.latest_reading(text,text,text,text,date)', NULL),
        ('gold.latest_reading(text,text,text,text,date,date)', '57d405f2fb1fd44c33a77abaa962cd08'),
        ('gold.latest_row(text,text,text)', NULL),
        ('gold.latest_row(text,text,text,date)', '78b74abf479901f860df8e016ef725fb'),
        ('gold.measuring_unit_companies(text[])', '5c7c46a8037b9325dafaee0ba97d1064'),
        ('gold.minority_shares(text[],date)', '5cf4f8e92069f7c629fff3ff245a2317'),
        ('gold.not_applicable_metrics(text,text)', '31aa1cba6092282684aaf6b699539359'),
        ('gold.not_computed(text,text)', 'a1d6b45f36a10d029335de6f30893f96'),
        ('gold.not_meaningful(text,numeric,jsonb,numeric)', '472cb5abb2f6cb3ad0cbf64734468ee4'),
        ('gold.not_meaningful(text,numeric,jsonb,numeric,text)', '8a229e473bcb54c359796561d8fd2075'),
        ('gold.not_meaningful_for(text,text)', '11783b17a8285b739857e203ff81704e'),
        ('gold.per_share_originals(text,date)', '9316498f7d978e648a2c0c33e2779aae'),
        ('gold.quarterly_candidates(text[],date)', '630091f699d916a5cdabe936f0b0453f'),
        ('gold.quarterly_recent(text,date)', NULL),
        ('gold.quarterly_recent(text,date,date)', 'b7e20593a6dc7b936c9a138a15fb0951'),
        ('gold.quarterly_rows(text[],date)', '8650bec80bb4ac42af84fdf933b9925b'),
        ('gold.reading(text,text,text,date,date,numeric,jsonb,text,text,numeric,text,boolean)', '6a7f45b48ce2b53228f83bf5a1d63293'),
        ('gold.rebuild_known(text[])', '7c0e1472047486fb812194cfe5b5919b'),
        ('gold.refresh_derived_financials(text[])', '6e9debd1c4fec0936d3498b7a9e4c147'),
        ('gold.refresh_financials(text[])', 'b3f53c9f634d1d1383ec72d363982a61'),
        ('gold.refresh_known(text[])', '4e601c1d2eab3b6f283829ea2c4774fc'),
        ('gold.refresh_quarterly_financials(text[])', '4cf929c3db5e1b7830220b9b3574bfe2'),
        ('gold.release_basis_ratio(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)', '9d983daa6e440aa3d8ac1fa96f1698bc'),
        ('gold.release_owners(text[],date)', '3446268bf2e93a68c5dd17205beb9236'),
        ('gold.release_year_change(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)', '0be4c702c44e8754e6149b7343aa55b5'),
        ('gold.release_years(text[],date)', '261adb2f560ea6d5e721b27bf63fecbb'),
        ('gold.replay_companies(text[],boolean)', 'a88eba6b35d5504daf597ad643fe35a0'),
        ('gold.replay_known(text,date)', '39c0339c527f6718a084b2bc4c656f29'),
        ('gold.restatements(text,date)', '7097e219996f52c772e678e98917ef29'),
        ('gold.screen_backlog()', '972441f449f03e3d8fa36a9748610e85'),
        ('gold.screen_company(text)', 'd0ab770fb304683145115aeb8dcee30d'),
        ('gold.screen_reading(text,text,text,text,date,boolean,numeric,text,boolean)', 'f110e0894f0dff22b6fb8fe0423313fe'),
        ('gold.share_scales(text[])', '219096518e7bde2301c78c953392503f'),
        ('gold.usable_facts(text[])', NULL),
        ('gold.usable_facts(text[],date)', '3720f69368e89984c80c4f503d280b38'),
        ('ops.check_financials(text[])', 'c463d6d5944a6db72f169134c69f0f51'),
        ('ops.company_backlog(text)', '5cab918ee9622e096bfa115e4e42573a'),
        ('ops.company_rule_version(text)', 'c42c4ab6b3199df8659901cfcff470c4'),
        ('ops.coverage_found()', '17d150c970b0247c4ca2c2a27382b2a7'),
        ('ops.rebuild_soon(text[])', '9426fba21e20547353faa6ed8bc0824e'),
        ('ops.release_backlog(text)', '1c46b025634f8b394bb74d648620f22b'),
        ('silver.refresh_filing_facts(text[])', '3b400f0ebef7ea4ae47aeac60b50cca6'),
        ('silver.refresh_financial_facts(text[])', '9ff7d6b2312fd4c8cbd00ee0347eb547')
    ) v(fn, want) LOOP
        SELECT pg_get_userbyid(p.proowner) INTO fn_owner FROM pg_proc p WHERE p.oid = w.id;
        IF fn_owner IS NOT NULL AND fn_owner <> current_user THEN
            RAISE EXCEPTION USING MESSAGE = format('run this as %s, the owner of %s (the '
                'migrate login), not as %s: see the header. Nothing was changed.', fn_owner, w.fn,
                current_user);
        END IF;
        IF w.want IS DISTINCT FROM (SELECT md5(p.prosrc) FROM pg_proc p WHERE p.oid = w.id) THEN
            RAISE EXCEPTION USING MESSAGE = format('%s is not where this backout starts: run '
                'the newer backouts first, newest first (%s), and this one only once. Nothing was '
                'changed.', w.fn, 'company_tags_272.sql, shell_history_265.sql, q4_recast_264.sql, copied_instants_263.sql, equity_basis_257.sql, annual_per_share_256.sql');
        END IF;
    END LOOP;
END
$guard$;
-- end guard

-- 243's gold.derived_rows
CREATE OR REPLACE FUNCTION gold.derived_rows(p_company_ids text[], p_as_of date DEFAULT NULL,
                                  p_quarters gold.quarter_row[] DEFAULT NULL)
RETURNS SETOF gold.derived_row
LANGUAGE sql STABLE AS $$
    -- 085: the quarters these rows are computed from: gold's (the build just wrote them), the
    -- rows given, or the quarters as of p_as_of
    WITH stored AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, g.unit,
               g.value_source, g.source_tag, g.accession_no, g.form, g.filed,
               g.source_accessions, g.ingested_at
        FROM gold.quarterly_financials g
        WHERE p_quarters IS NULL AND p_as_of IS NULL AND g.company_id = ANY(p_company_ids)
        UNION ALL
        SELECT u.* FROM unnest(p_quarters) u
        WHERE p_quarters IS NOT NULL AND u.company_id = ANY(p_company_ids)
        UNION ALL
        SELECT r.* FROM gold.quarterly_rows(p_company_ids, p_as_of) r
        WHERE p_quarters IS NULL AND p_as_of IS NOT NULL
    ),
    -- 176: each quarter's diluted EPS beside the quarter a year before, as the latest periodic
    -- filing to state both under gold's tag gives them: one filing's two figures are on one share
    -- basis (header, 2). Not for a figure gold computed, and none where no filing states both.
    eps_pairs AS MATERIALIZED (
        SELECT s.company_id AS pair_company, s.period_end AS pair_end, x.now_value AS pair_now,
               x.ya_value AS pair_ya, x.accession_no AS pair_accession, x.form AS pair_form,
               x.filed AS pair_filed, x.ingested_at AS pair_ingested_at
        FROM stored s
        CROSS JOIN LATERAL (
            SELECT a.value AS now_value, b.value AS ya_value, a.accession_no, a.form, a.filed,
                   a.ingested_at
            FROM silver.company_ciks k
            JOIN silver.financial_facts a
              ON a.cik = k.cik AND a.taxonomy = split_part(s.source_tag, ':', 1)
             AND a.tag = split_part(s.source_tag, ':', 2) AND a.unit = s.unit
             AND a.period_start = s.period_start AND a.period_end = s.period_end
            JOIN silver.financial_facts b
              ON b.accession_no = a.accession_no AND b.cik = a.cik AND b.tag = a.tag
             AND b.taxonomy = a.taxonomy AND b.unit = a.unit
             AND b.period_end BETWEEN s.period_end - 380 AND s.period_end - 350
             AND b.period_end - b.period_start BETWEEN 80 AND 100
            WHERE k.company_id = s.company_id
              AND coalesce(a.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
              AND (p_as_of IS NULL OR a.filed <= p_as_of)
            ORDER BY a.filed DESC, a.accession_no DESC, b.period_end DESC
            LIMIT 1
        ) x
        WHERE s.metric = 'eps_diluted' AND s.value_source = 'reported'
          AND s.period_end - s.period_start BETWEEN 80 AND 100
    ),
    quarters AS (
        SELECT g.*,
               coalesce(g.period_start - lag(g.period_end) OVER w BETWEEN 0 AND 7, false)
                   AS follows
        FROM stored g
        JOIN silver.metrics m ON m.metric = g.metric
        WHERE m.kind = 'duration' AND m.additive
        WINDOW w AS (PARTITION BY g.company_id, g.metric ORDER BY g.period_end)
    ),
    windows AS (
        SELECT q.*,
               count(*) OVER w4 AS n_quarters,
               bool_and(follows) OVER w3 AS contiguous,
               first_value(period_start) OVER w4 AS ttm_start,
               sum(value) OVER w4 AS ttm_value,
               max(ingested_at) OVER w4 AS ttm_ingested_at,
               jsonb_agg(jsonb_build_object('period_start', period_start,
                                            'period_end', period_end, 'value', value,
                                            'accession_no', accession_no)) OVER w4 AS parts,
               source_accessions || lag(source_accessions, 1) OVER w
                   || lag(source_accessions, 2) OVER w || lag(source_accessions, 3) OVER w
                   AS accessions
        FROM quarters q
        WINDOW w AS (PARTITION BY company_id, metric ORDER BY period_end),
               w4 AS (w ROWS 3 PRECEDING),
               w3 AS (w ROWS 2 PRECEDING)
    ),
    -- 014's TTM sums (the first INSERT)
    all_sums AS MATERIALIZED (
        SELECT company_id, 'ttm'::text AS span, metric, ttm_start AS period_start, period_end,
               ttm_value AS value, unit, 'ttm'::text AS value_source, source_tag,
               jsonb_build_object('quarters', parts) AS inputs, accession_no, form, filed,
               ARRAY(SELECT DISTINCT a FROM unnest(accessions) a ORDER BY 1) AS source_accessions,
               ttm_ingested_at AS ingested_at
        FROM windows
        WHERE n_quarters = 4 AND contiguous AND period_end - ttm_start + 1 BETWEEN 350 AND 380
    ),
    -- a year the 10-K states, where four quarters don't exist to sum (header). Not the quarters'
    -- gross_profit: a filing that printed one has it here, and revenue less cost is a quarter's rule.
    -- Ends within 7 days are one period (031's rule): ATI's FY2021 is tagged ending 2021-12-31 in one
    -- 10-K and 2022-01-02 in a later one, and was in gold twice. One per period end: two annual
    -- facts can end on one day (a re-labelled start).
    annual_rows AS MATERIALIZED (
        SELECT f.*
        FROM gold.best_facts(p_company_ids, p_as_of) f  -- 085
        JOIN silver.metrics m ON m.metric = f.metric AND m.kind = 'duration'
        WHERE f.period_type = 'annual' AND f.additive
    ),
    stated_years AS MATERIALIZED (
        SELECT DISTINCT ON (f.company_id, f.metric, f.period_end) f.*
        FROM annual_rows f
        ORDER BY f.company_id, f.metric, f.period_end, f.priority, f.filed DESC,
                 f.accession_no DESC, f.period_start DESC
    ),
    -- 085: 040's two reads of the quarters for each year (one ending on the year's end; the sum of
    -- those inside it, from 7 days before its start to 7 days after its end) in one pass over the
    -- quarters and the years. The quarters inside = those ending by its end + 7, less those starting
    -- before its start - 7: a quarter lasts 120 days at most, so one starting that early ends long
    -- before the year does.
    year_marks AS (
        SELECT x.*,
               sum(x.quarter_value) OVER (PARTITION BY x.company_id, x.metric ORDER BY x.k_end
                                          RANGE UNBOUNDED PRECEDING) AS ending_by,
               sum(x.quarter_value) OVER (PARTITION BY x.company_id, x.metric ORDER BY x.k_start
                                          RANGE BETWEEN UNBOUNDED PRECEDING AND '1 day' PRECEDING)
                   AS starting_before,
               bool_or(x.quarter_value IS NOT NULL)
                   OVER (PARTITION BY x.company_id, x.metric, x.own_end) AS in_series
        FROM (
            SELECT y.company_id, y.metric, y.period_end + 7 AS k_end, y.period_start - 7 AS k_start,
                   y.period_end AS own_end, NULL::numeric AS quarter_value, true AS is_year,
                   y.tag, y.taxonomy, y.unit, y.period_start, y.period_end, y.value, y.accession_no,
                   y.form, y.filed, y.ingested_at, y.original_value  -- 221
            FROM stated_years y
            UNION ALL
            SELECT q.company_id, q.metric, q.period_end, q.period_start, q.period_end, q.value, false,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL::numeric
            FROM stored q
            WHERE q.metric IN (SELECT m.metric FROM silver.metrics m
                               WHERE m.kind = 'duration' AND m.additive)
        ) x
    ),
    years AS (
        SELECT y.company_id, y.metric, y.tag, y.taxonomy, y.unit, y.period_start, y.period_end,
               y.value, y.accession_no, y.form, y.filed, y.ingested_at, y.in_series,
               y.original_value
        FROM year_marks y
        WHERE y.is_year
          -- a year that can't hold the quarters gold has for it is another tag's part, not the year
          -- (Clover Health's 2022 revenue at 1,097 beside quarters of about 800 each; Peoples
          -- Bancorp's 2018 at -127): only for the metrics that can't be negative (029's list).
          -- 221: a year a later filing restated down is no part where its first annual report's
          -- figure held them (Becton Dickinson's FY2024 revenue: 16,820M in its FY2026 10-K, a
          -- divestiture's recast, 20,178M as first filed, its quarters' sum)
          AND NOT (y.metric IN ('revenue', 'cost_of_revenue', 'research_and_development', 'sga',
                                'capex', 'depreciation_amortization', 'stock_based_compensation',
                                'share_buybacks', 'dividends_paid')
                   AND (y.value < 0
                        OR greatest(y.value, coalesce(y.original_value, y.value))
                           < 0.99 * (coalesce(y.ending_by, 0) - coalesce(y.starting_before, 0))))
    ),
    -- 172: the TTM sums, less those at a fiscal year end that its quarters, one restated after the
    -- year (filed later), no longer make: more than 1% off the year the annual report states
    -- (ops.check_financials' annual_sum). The stated year below is that year's figure: IFF's
    -- FY2025 revenue is its 10-K's 10,890M, not 11,683M of two quarters recast for a divestiture.
    -- 221: so too where a later filing restated the year and not its quarters (a fiscal Q4 is then
    -- derived on the nine months' basis, so the quarters sum to the year as first filed):
    -- CrowdStrike's FY2025 net income is its FY2026 10-K's -15,241,000 (a revision of stock
    -- compensation its quarters don't carry), Becton Dickinson's FY2024 revenue its FY2026 10-K's
    -- 16,820M (a divestiture's recast), not the four quarters' -19,271,000 and 20,178M.
    -- The year a sum is held against is the one of its own start (of those ending within 7 days,
    -- the start nearest the sum's, then the end): a later filing's year on another calendar isn't
    -- the series' year (two 2023s ending on Dec 31, one from Jan 2 as the quarters run, one from
    -- Jan 1 as a later 10-K re-presents it). One per start and end: the year's tag by priority,
    -- then the latest filing, as stated_years.
    -- Without a join (the planner's estimates here are a few rows; a join runs as a nested loop):
    -- the sums and the years in one order by end, each sum with the years ending within 7 days.
    compare_years AS (
        SELECT DISTINCT ON (f.company_id, f.metric, f.period_start, f.period_end) f.*
        FROM annual_rows f
        WHERE f.value <> 0
        ORDER BY f.company_id, f.metric, f.period_start, f.period_end, f.priority, f.filed DESC,
                 f.accession_no DESC
    ),
    sum_years AS (
        SELECT x.*,
               array_agg(x.year_value) FILTER (WHERE NOT x.is_sum) OVER w AS year_values,
               array_agg(x.year_start) FILTER (WHERE NOT x.is_sum) OVER w AS year_starts,
               array_agg(x.period_end) FILTER (WHERE NOT x.is_sum) OVER w AS year_ends,
               array_agg(x.year_original) FILTER (WHERE NOT x.is_sum) OVER w AS year_originals
        FROM (
            SELECT s.company_id, s.span, s.metric, s.period_start, s.period_end, s.value, s.unit,
                   s.value_source, s.source_tag, s.inputs, s.accession_no, s.form, s.filed,
                   s.source_accessions, s.ingested_at, true AS is_sum,
                   NULL::numeric AS year_value, NULL::date AS year_start,
                   NULL::numeric AS year_original
            FROM all_sums s
            UNION ALL
            SELECT y.company_id, NULL, y.metric, NULL, y.period_end, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL, NULL, NULL, false, y.value, y.period_start, y.original_value
            FROM compare_years y
        ) x
        WINDOW w AS (PARTITION BY x.company_id, x.metric ORDER BY x.period_end
                     RANGE BETWEEN '7 days' PRECEDING AND '7 days' FOLLOWING)
    ),
    sums AS MATERIALIZED (
        SELECT s.company_id, s.span, s.metric, s.period_start, s.period_end, s.value, s.unit,
               s.value_source, s.source_tag, s.inputs, s.accession_no, s.form, s.filed,
               s.source_accessions, s.ingested_at
        FROM sum_years s
        WHERE s.is_sum
          AND NOT EXISTS (
              SELECT 1
              FROM (SELECT y.value, y.original
                    FROM unnest(s.year_values, s.year_starts, s.year_ends, s.year_originals)
                         AS y(value, start_on, end_on, original)
                    ORDER BY abs(y.start_on - s.period_start), abs(y.end_on - s.period_end),
                             y.value
                    LIMIT 1) y
              WHERE abs(s.value - y.value) > 0.01 * abs(y.value)
                -- a year that can't hold its quarters, nor could as first filed, is a part (the
                -- years rule above), not the year
                AND NOT (s.metric IN ('revenue', 'cost_of_revenue', 'research_and_development',
                                      'sga', 'capex', 'depreciation_amortization',
                                      'stock_based_compensation', 'share_buybacks',
                                      'dividends_paid')
                         AND (y.value < 0
                              OR greatest(y.value, coalesce(y.original, y.value))
                                 < 0.99 * s.value)))
    ),
    -- 040's stated years (the second INSERT): none where a TTM sum ends within 7 days (085: in the
    -- same pass as 063's window, the sums in the years' order); of two stated years ending within 7
    -- days, one: the end gold's quarters use, then the later filing, then the later end (063: the
    -- greatest (in_series, filed, period_end) among the years ending within 7 days of this one, as
    -- text that sorts like the row)
    year_choice AS (
        SELECT x.*,
               max(x.rank_key) OVER w AS best_key,
               bool_or(x.is_sum) OVER w AS near_sum
        FROM (
            SELECT y.company_id, y.metric, y.period_end, false AS is_sum,
                   y.in_series::int::text || to_char(y.filed, 'YYYYMMDD')
                       || to_char(y.period_end, 'YYYYMMDD') AS rank_key,
                   y.tag, y.taxonomy, y.unit, y.period_start, y.value, y.accession_no, y.form,
                   y.filed, y.ingested_at
            FROM years y
            UNION ALL
            SELECT s.company_id, s.metric, s.period_end, true, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL, NULL
            FROM sums s
        ) x
        WINDOW w AS (PARTITION BY x.company_id, x.metric ORDER BY x.period_end
                     RANGE BETWEEN '7 days' PRECEDING AND '7 days' FOLLOWING)
    ),
    stated AS (
        SELECT b.company_id, 'ttm'::text AS span, b.metric, b.period_start, b.period_end, b.value,
               b.unit, 'ttm'::text AS value_source, b.taxonomy || ':' || b.tag AS source_tag,
               jsonb_build_object('quarters', jsonb_build_array(jsonb_build_object(
                   'period_start', b.period_start, 'period_end', b.period_end, 'value', b.value,
                   'accession_no', b.accession_no))) AS inputs,
               b.accession_no, b.form, b.filed, ARRAY[b.accession_no] AS source_accessions,
               b.ingested_at
        FROM year_choice b
        WHERE NOT b.is_sum AND NOT b.near_sum AND b.rank_key = b.best_key
    ),
    ttm AS MATERIALIZED (
        SELECT * FROM sums
        UNION ALL
        SELECT * FROM stated
    ),

    -- 056: a computed amount (free cash flow, net debt, cash and investments) is in the currency of
    -- its inputs: the company's, which every monetary row of its gold shares (gold.usable_facts)
    currency AS (
        SELECT DISTINCT ON (q.company_id) q.company_id, q.unit
        FROM stored q
        WHERE q.unit ~ '^[A-Z]{3}$'
        ORDER BY q.company_id, q.period_end DESC
    ),
    facts AS (
        SELECT 'quarter' AS span, company_id, metric, period_start, period_end, value,
               accession_no, form, filed, source_accessions, ingested_at
        FROM stored
        UNION ALL
        SELECT 'ttm', company_id, metric, period_start, period_end, value,
               accession_no, form, filed, source_accessions, ingested_at
        FROM ttm  -- the TTM sums and stated years above
        UNION ALL
        SELECT 'ttm', g.company_id, g.metric, g.period_start, g.period_end, g.value,
               g.accession_no, g.form, g.filed, g.source_accessions, g.ingested_at
        FROM stored g
        JOIN silver.metrics m ON m.metric = g.metric
        WHERE m.kind = 'instant'
    ),
    base AS (  -- the inputs of derived metrics
        SELECT * FROM facts
        WHERE metric IN ('revenue', 'gross_profit', 'operating_income', 'net_income',
                         'eps_diluted', 'operating_cash_flow', 'capex', 'dividends_paid',
                         'long_term_debt', 'long_term_debt_current', 'cash',
                         'short_term_investments', 'current_assets', 'current_liabilities',
                         'stockholders_equity', 'total_assets', 'receivables', 'inventory',
                         -- 048: the efficiency ratio's inputs
                         'net_interest_income', 'noninterest_income', 'noninterest_expense',
                         -- 084: gross margin on net sales
                         'net_sales', 'cost_of_revenue')
    ),
    year_ago AS (
        SELECT b.*,
               last_value(value) OVER ya AS ya_value,
               last_value(source_accessions) OVER ya AS ya_accessions,
               -- 085: 040's two reads by key of each period (debt, below) in this pass: the latest
               -- positive short-term investments of gold's quarters in the two years before the
               -- period (its end and value as text: the latest sorts last), and the TTM interest
               -- expense ending there (any span's period reads the TTM one)
               max((to_char(b.period_end, 'YYYYMMDD') || b.value::text) COLLATE "C") FILTER (
                   WHERE b.span = 'quarter' AND b.metric = 'short_term_investments'
                     AND b.value > 0)
                   OVER (PARTITION BY b.company_id ORDER BY b.period_end
                         RANGE BETWEEN '730 days' PRECEDING AND '1 day' PRECEDING)
                   AS investments_mark,
               max(b.value) FILTER (WHERE b.span = 'ttm' AND b.metric = 'interest_expense')
                   OVER (PARTITION BY b.company_id, b.period_end) AS interest_mark
        FROM (
            SELECT f.*, false AS mark_only FROM base f
            UNION ALL
            SELECT f.*, true FROM facts f WHERE f.span = 'ttm' AND f.metric = 'interest_expense'
        ) b
        WINDOW ya AS (PARTITION BY span, company_id, metric ORDER BY period_end
                      RANGE BETWEEN '380 days' PRECEDING AND '350 days' PRECEDING)
    ),
    periods AS (  -- one row per (span, company, period end), with each input metric's value
        SELECT span, company_id, period_end,
               max(value) FILTER (WHERE metric = 'revenue') AS revenue,
               max(value) FILTER (WHERE metric = 'gross_profit') AS gross_profit,
               max(value) FILTER (WHERE metric = 'operating_income') AS operating_income,
               max(value) FILTER (WHERE metric = 'net_income') AS net_income,
               coalesce(max(pair_now), max(value) FILTER (WHERE metric = 'eps_diluted'))
                   AS eps_diluted,  -- 176
               max(value) FILTER (WHERE metric = 'operating_cash_flow') AS operating_cash_flow,
               max(value) FILTER (WHERE metric = 'capex') AS capex,
               max(value) FILTER (WHERE metric = 'dividends_paid') AS dividends_paid,
               max(value) FILTER (WHERE metric = 'long_term_debt') AS long_term_debt,
               max(value) FILTER (WHERE metric = 'long_term_debt_current')
                   AS long_term_debt_current,
               max(value) FILTER (WHERE metric = 'cash') AS cash,
               max(value) FILTER (WHERE metric = 'short_term_investments')
                   AS short_term_investments,
               max(value) FILTER (WHERE metric = 'current_assets') AS current_assets,
               max(value) FILTER (WHERE metric = 'current_liabilities') AS current_liabilities,
               max(value) FILTER (WHERE metric = 'stockholders_equity') AS stockholders_equity,
               max(value) FILTER (WHERE metric = 'total_assets') AS total_assets,
               max(value) FILTER (WHERE metric = 'receivables') AS receivables,
               max(value) FILTER (WHERE metric = 'inventory') AS inventory,
               -- 048
               max(value) FILTER (WHERE metric = 'net_interest_income') AS net_interest_income,
               max(value) FILTER (WHERE metric = 'noninterest_income') AS noninterest_income,
               max(value) FILTER (WHERE metric = 'noninterest_expense') AS noninterest_expense,
               -- 084
               max(value) FILTER (WHERE metric = 'net_sales') AS net_sales,
               max(value) FILTER (WHERE metric = 'cost_of_revenue') AS cost_of_revenue,
               max(ya_value) FILTER (WHERE metric = 'revenue') AS revenue_year_ago,
               max(ya_value) FILTER (WHERE metric = 'net_income') AS net_income_year_ago,
               CASE WHEN max(pair_accession) IS NOT NULL THEN max(pair_ya)  -- 176
                    ELSE max(ya_value) FILTER (WHERE metric = 'eps_diluted') END
                   AS eps_diluted_year_ago,
               max(ya_value) FILTER (WHERE metric = 'stockholders_equity')
                   AS stockholders_equity_year_ago,
               max(ya_value) FILTER (WHERE metric = 'long_term_debt') AS long_term_debt_year_ago,
               jsonb_object_agg(metric, jsonb_build_object(
                   'period_start', period_start,
                   'accession_no', coalesce(pair_accession, accession_no),  -- 176
                   'form', CASE WHEN pair_accession IS NULL THEN form ELSE pair_form END,
                   'filed', coalesce(pair_filed, filed),
                   'accessions', CASE WHEN pair_accession IS NULL THEN source_accessions
                                      ELSE ARRAY[pair_accession] END,
                   'ingested_at', coalesce(pair_ingested_at, ingested_at),
                   'year_ago_accessions', CASE WHEN pair_accession IS NULL THEN ya_accessions
                                              ELSE ARRAY[pair_accession] END)) AS prov,
               max(investments_mark) AS investments_mark,  -- 085: one value per period
               max(interest_mark) AS interest_mark
        FROM year_ago
        LEFT JOIN eps_pairs ON span = 'quarter' AND metric = 'eps_diluted'  -- 176
                           AND pair_company = company_id AND pair_end = period_end
        WHERE NOT mark_only  -- 085
        GROUP BY span, company_id, period_end
    ),
    debt AS (  -- the net debt rule's reading of each balance sheet (header)
        SELECT p.*,
               coalesce(p.short_term_investments, 0) AS investments_now,
               p.current_assets - p.cash - coalesce(p.receivables, 0) - coalesce(p.inventory, 0)
                   AS room,
               -- 049: also where there is cash and no debt, for cash_and_investments (header);
               -- net_debt reads it only with debt, so it doesn't change (085: year_ago's marks)
               CASE WHEN p.short_term_investments IS NULL
                         AND (p.long_term_debt IS NOT NULL OR p.cash IS NOT NULL)
                    THEN substr(p.investments_mark, 9)::numeric END AS last_investments,
               CASE WHEN p.short_term_investments IS NULL
                         AND (p.long_term_debt IS NOT NULL OR p.cash IS NOT NULL)
                    THEN to_date(left(p.investments_mark, 8), 'YYYYMMDD') END
                   AS last_investments_end,
               CASE WHEN p.long_term_debt IS NOT NULL THEN p.interest_mark END AS interest
        FROM periods p
    ),
    derived AS (
        SELECT p.span, p.company_id, p.period_end, p.prov, d.metric,
               CASE WHEN dm.unit = 'ratio' THEN round(d.value, 6) ELSE d.value END AS value,
               dm.unit, jsonb_strip_nulls(d.inputs) AS inputs
        FROM debt p
        CROSS JOIN LATERAL (
            SELECT p.long_term_debt + coalesce(p.long_term_debt_current, 0) AS total,
                   p.long_term_debt + coalesce(p.long_term_debt_current, 0) > 0
                   AND p.interest > 2 * (p.long_term_debt + coalesce(p.long_term_debt_current, 0))
                   AND coalesce(p.long_term_debt_year_ago <= 2 * (p.long_term_debt
                                + coalesce(p.long_term_debt_current, 0)), true) AS sliver,
                   p.short_term_investments > p.room * 1.01 AS in_cash,
                   p.last_investments >= 0.01 * p.total_assets
                   AND p.last_investments >= 0.10 * abs(p.long_term_debt
                                                        + coalesce(p.long_term_debt_current, 0) - p.cash)
                   AND (p.room IS NULL OR p.last_investments <= p.room) AS unknown,
                   -- 049: investments missing here but reported lately: unknown, not zero
                   -- (unknown's test without the part about net debt's size)
                   p.last_investments >= 0.01 * p.total_assets
                   AND (p.room IS NULL OR p.last_investments <= p.room) AS investments_unknown
        ) r
        CROSS JOIN LATERAL (VALUES
            -- 084: on net sales where gold reads a company's net sales apart from its revenue
            -- (membership and other income: Walmart, Costco), for every period that has both
            ('gross_margin',
             CASE WHEN p.net_sales > 0 AND p.cost_of_revenue IS NOT NULL
                  THEN (p.net_sales - p.cost_of_revenue) / p.net_sales
                  WHEN p.revenue > 0 THEN p.gross_profit / p.revenue END,
             CASE WHEN p.net_sales > 0 AND p.cost_of_revenue IS NOT NULL
                  THEN jsonb_build_object('net_sales', p.net_sales,
                                          'cost_of_revenue', p.cost_of_revenue)
                  ELSE jsonb_build_object('gross_profit', p.gross_profit, 'revenue', p.revenue)
             END),
            ('operating_margin',
             CASE WHEN p.revenue > 0 THEN p.operating_income / p.revenue END,
             jsonb_build_object('operating_income', p.operating_income, 'revenue', p.revenue)),
            ('net_margin',
             CASE WHEN p.revenue > 0 THEN p.net_income / p.revenue END,
             jsonb_build_object('net_income', p.net_income, 'revenue', p.revenue)),
            ('free_cash_flow',
             p.operating_cash_flow - p.capex,
             jsonb_build_object('operating_cash_flow', p.operating_cash_flow,
                                'capex', p.capex)),
            ('fcf_margin',
             CASE WHEN p.revenue > 0 THEN (p.operating_cash_flow - p.capex) / p.revenue END,
             jsonb_build_object('operating_cash_flow', p.operating_cash_flow,
                                'capex', p.capex, 'revenue', p.revenue)),
            ('revenue_growth',
             CASE WHEN p.revenue_year_ago > 0 THEN p.revenue / p.revenue_year_ago - 1 END,
             jsonb_build_object('revenue', p.revenue,
                                'revenue_year_ago', p.revenue_year_ago)),
            ('net_income_growth',
             CASE WHEN p.net_income_year_ago > 0
                  THEN p.net_income / p.net_income_year_ago - 1 END,
             jsonb_build_object('net_income', p.net_income,
                                'net_income_year_ago', p.net_income_year_ago)),
            ('eps_growth',
             CASE WHEN p.eps_diluted_year_ago > 0
                  THEN p.eps_diluted / p.eps_diluted_year_ago - 1 END,
             jsonb_build_object('eps_diluted', p.eps_diluted,
                                'eps_diluted_year_ago', p.eps_diluted_year_ago)),
            ('payout_ratio',
             CASE WHEN p.net_income > 0 THEN p.dividends_paid / p.net_income END,
             jsonb_build_object('dividends_paid', p.dividends_paid,
                                'net_income', p.net_income)),
            ('debt_to_equity',
             CASE WHEN p.stockholders_equity > 0 AND r.sliver IS NOT TRUE
                  THEN r.total / p.stockholders_equity END,
             jsonb_build_object('long_term_debt', p.long_term_debt,
                                'long_term_debt_current', p.long_term_debt_current,
                                'stockholders_equity', p.stockholders_equity)),
            ('net_debt',
             CASE WHEN r.sliver IS NOT TRUE AND r.unknown IS NOT TRUE
                  THEN r.total - p.cash
                       - CASE WHEN r.in_cash THEN 0 ELSE p.investments_now END END,
             jsonb_build_object('long_term_debt', p.long_term_debt,
                                'long_term_debt_current', p.long_term_debt_current,
                                'cash', p.cash,
                                'short_term_investments',
                                CASE WHEN r.in_cash IS NOT TRUE THEN p.short_term_investments END)),
            ('current_ratio',
             CASE WHEN p.current_liabilities > 0
                  THEN p.current_assets / p.current_liabilities END,
             jsonb_build_object('current_assets', p.current_assets,
                                'current_liabilities', p.current_liabilities)),
            ('roe',
             CASE WHEN p.span = 'ttm'
                       AND p.stockholders_equity + p.stockholders_equity_year_ago > 0
                  THEN p.net_income
                       / ((p.stockholders_equity + p.stockholders_equity_year_ago) / 2) END,
             jsonb_build_object('net_income', p.net_income,
                                'stockholders_equity', p.stockholders_equity,
                                'stockholders_equity_year_ago',
                                p.stockholders_equity_year_ago)),
            -- 048: a bank's cost per dollar of revenue (header)
            ('efficiency_ratio',
             CASE WHEN p.net_interest_income + p.noninterest_income > 0
                  THEN p.noninterest_expense / (p.net_interest_income + p.noninterest_income) END,
             jsonb_build_object('noninterest_expense', p.noninterest_expense,
                                'net_interest_income', p.net_interest_income,
                                'noninterest_income', p.noninterest_income)),
            -- 049: cash and short-term investments, by net debt's reading of them (header)
            ('cash_and_investments',
             CASE WHEN r.investments_unknown IS NOT TRUE
                  THEN p.cash + CASE WHEN r.in_cash THEN 0 ELSE p.investments_now END END,
             jsonb_build_object('cash', p.cash,
                                'short_term_investments',
                                CASE WHEN r.in_cash IS NOT TRUE THEN p.short_term_investments END))
        ) d(metric, value, inputs)
        JOIN gold.derived_metrics dm ON dm.metric = d.metric
        WHERE d.value IS NOT NULL
    )
    SELECT t.company_id, t.span, t.metric, t.period_start, t.period_end, t.value, t.unit,
           t.value_source, t.source_tag, t.inputs, t.accession_no, t.form, t.filed,
           t.source_accessions, t.ingested_at
    FROM ttm t
    -- 243: no TTM sum of quarters from more than one filing in a currency of
    -- gold.measuring_units (gold.quarterly_rows' test; a stated year is one filing's)
    WHERE NOT EXISTS (
        SELECT 1 FROM gold.measuring_units u
        WHERE u.currency = t.unit
          AND (SELECT count(DISTINCT a) FROM unnest(t.source_accessions) a) > 1
          AND (t.filed >= u.applies_from
               OR EXISTS (SELECT 1 FROM silver.filings f
                          WHERE f.accession_no = ANY(t.source_accessions)
                            AND f.filing_date >= u.applies_from)))
    UNION ALL
    -- the computed metrics (the third INSERT)
    SELECT d.company_id, d.span, d.metric, c.period_start, d.period_end, d.value,
           CASE WHEN d.unit = 'USD' THEN coalesce(cu.unit, 'USD') ELSE d.unit END,  -- 056
           'computed', NULL, d.inputs, c.accession_no, c.form, c.filed, s.accessions, c.ingested_at
    FROM derived d
    LEFT JOIN currency cu ON cu.company_id = d.company_id  -- 056
    -- provenance of the inputs at this period end: latest filing, and the earliest start
    -- (NULL when all are instants)
    CROSS JOIN LATERAL (
        SELECT (array_agg(j->>'accession_no' ORDER BY j->>'filed' DESC,
                          j->>'accession_no' DESC))[1] AS accession_no,
               (array_agg(j->>'form' ORDER BY j->>'filed' DESC,
                          j->>'accession_no' DESC))[1] AS form,
               max((j->>'filed')::date) AS filed,
               min((j->>'period_start')::date) AS period_start,
               max((j->>'ingested_at')::timestamptz) AS ingested_at
        FROM jsonb_object_keys(d.inputs) k
        CROSS JOIN LATERAL (SELECT d.prov->k) x(j)
        WHERE k NOT LIKE '%\_year\_ago'
    ) c
    -- every filing behind the inputs, year-ago ones included
    CROSS JOIN LATERAL (
        SELECT array_agg(DISTINCT a ORDER BY a) AS accessions
        FROM jsonb_object_keys(d.inputs) k
        CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE WHEN k LIKE '%\_year\_ago' THEN d.prov->left(k, -9)->'year_ago_accessions'
                 ELSE d.prov->k->'accessions' END) a
    ) s
    -- 243: nor a ratio, growth rate or amount computed from more than one filing's figures where
    -- the company's currency is in gold.measuring_units (the same test; 176's EPS pair is one
    -- filing's, so its growth stays)
    WHERE NOT EXISTS (
        SELECT 1 FROM gold.measuring_units u
        WHERE u.currency = cu.unit
          AND (SELECT count(DISTINCT a) FROM unnest(s.accessions) a) > 1
          AND (c.filed >= u.applies_from
               OR EXISTS (SELECT 1 FROM silver.filings f
                          WHERE f.accession_no = ANY(s.accessions)
                            AND f.filing_date >= u.applies_from)))
$$;

-- 253's ops.check_financials
CREATE OR REPLACE FUNCTION ops.check_financials(p_company_ids text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    run bigint;
    n integer;
BEGIN
    INSERT INTO ops.quality_runs (companies)
    SELECT count(DISTINCT id) FROM unnest(p_company_ids) id
    RETURNING run_id INTO run;

    DELETE FROM ops.quality_findings
    WHERE company_id = ANY(p_company_ids) AND check_name NOT LIKE 'segment\_%';

    WITH q AS (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, m.kind,
               m.additive, g.accession_no, g.source_tag,  -- 194: the tag, for the cash pair
               g.filed,  -- 203: which of an EPS pair is the earlier filing's
               g.period_start - lag(g.period_end) OVER w AS gap,
               lag(g.value) OVER w AS prev_value,
               lag(g.value, 2) OVER w AS prev2_value,  -- 203: the newest quarter's two before
               lead(g.value) OVER w AS next_value
        FROM gold.quarterly_financials g
        JOIN silver.metrics m ON m.metric = g.metric
        WHERE g.company_id = ANY(p_company_ids)
        WINDOW w AS (PARTITION BY g.company_id, g.metric ORDER BY g.period_end)
    ),
    runs AS (  -- durations: are the three quarters before this one contiguous?
        SELECT q.*,
               count(*) FILTER (WHERE gap BETWEEN 0 AND 7) OVER (
                   PARTITION BY company_id, metric ORDER BY period_end
                   ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS contiguous_before,
               -- 196: did the quarter before this one follow its own predecessor?
               lag(gap) OVER (PARTITION BY company_id, metric ORDER BY period_end) AS prev_gap
        FROM q
        WHERE kind = 'duration'
    ),
    pairs AS (
        SELECT company_id, period_end,
               max(value) FILTER (WHERE metric = 'revenue') AS revenue,
               max(value) FILTER (WHERE metric = 'gross_profit') AS gross_profit,
               max(value) FILTER (WHERE metric = 'current_assets') AS current_assets,
               max(value) FILTER (WHERE metric = 'total_assets') AS total_assets,
               max(value) FILTER (WHERE metric = 'current_liabilities') AS current_liabilities,
               max(value) FILTER (WHERE metric = 'total_liabilities') AS total_liabilities,
               -- 191: the quarter's net income, EPS and counts, and its debt (header, 1-2)
               max(value) FILTER (WHERE metric = 'net_income') AS net_income,
               max(value) FILTER (WHERE metric = 'eps_basic') AS eps_basic,
               max(value) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted,
               max(value) FILTER (WHERE metric = 'weighted_shares_basic') AS shares_basic,
               max(value) FILTER (WHERE metric = 'weighted_shares_diluted') AS shares_diluted,
               max(value) FILTER (WHERE metric = 'long_term_debt') AS long_term_debt,
               max(value) FILTER (WHERE metric = 'long_term_debt_current')
                   AS long_term_debt_current,
               -- 194: cash, and cash with restricted cash, each one's filing, and the total's tag
               max(value) FILTER (WHERE metric = 'cash') AS cash,
               max(accession_no) FILTER (WHERE metric = 'cash') AS cash_accession,
               max(value) FILTER (WHERE metric = 'cash_and_restricted_cash') AS cash_restricted,
               max(accession_no) FILTER (WHERE metric = 'cash_and_restricted_cash')
                   AS cash_restricted_accession,
               max(source_tag) FILTER (WHERE metric = 'cash_and_restricted_cash')
                   AS cash_restricted_tag,
               -- 195: shares outstanding at the quarter's end, and the filing of each figure
               max(value) FILTER (WHERE metric = 'shares_outstanding') AS shares_outstanding,
               max(accession_no) FILTER (WHERE metric = 'shares_outstanding')
                   AS shares_outstanding_accession,
               max(accession_no) FILTER (WHERE metric = 'eps_basic') AS eps_basic_accession,
               max(accession_no) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted_accession,
               -- 203: each EPS figure's filing date, and gross profit's identity in one filing
               max(filed) FILTER (WHERE metric = 'eps_basic') AS eps_basic_filed,
               max(filed) FILTER (WHERE metric = 'eps_diluted') AS eps_diluted_filed,
               max(value) FILTER (WHERE metric = 'cost_of_revenue') AS cost_of_revenue,
               max(accession_no) FILTER (WHERE metric = 'revenue') AS revenue_accession,
               max(accession_no) FILTER (WHERE metric = 'cost_of_revenue')
                   AS cost_of_revenue_accession,
               max(accession_no) FILTER (WHERE metric = 'gross_profit') AS gross_profit_accession,
               -- 253: net income's and the weighted counts' filings
               max(accession_no) FILTER (WHERE metric = 'net_income') AS net_income_accession,
               max(accession_no) FILTER (WHERE metric = 'weighted_shares_basic')
                   AS shares_basic_accession,
               max(accession_no) FILTER (WHERE metric = 'weighted_shares_diluted')
                   AS shares_diluted_accession,
               -- 254: operating income and its filing
               max(value) FILTER (WHERE metric = 'operating_income') AS operating_income,
               max(accession_no) FILTER (WHERE metric = 'operating_income')
                   AS operating_income_accession
        FROM q
        GROUP BY company_id, period_end
    ),
    -- 072: what gold believes, once: the annual comparison and the tag check read it
    best AS MATERIALIZED (
        SELECT * FROM gold.best_facts(p_company_ids)
    ),
    -- 239 (3): the fiscal Q4s gold.quarterly_rows leaves out because a release of the company's
    -- proves their nine months on another basis than the year, found as it finds them: the same
    -- release tables (gold.release_years) and rule (gold.release_basis_ratio) over the year it
    -- subtracts from (221's version of best's year) less the year-to-date before it, or, where
    -- there is none, the year (its one pick per end) less the three quarters gold serves (172's
    -- path); with its tests, so a quarter another rule leaves out (one that can't be negative, a
    -- year and nine months of opposite signs) is never named here
    basis_releases AS MATERIALIZED (
        SELECT * FROM gold.release_years(p_company_ids)
    ),
    basis_flows AS MATERIALIZED (  -- quarterly_rows' year_to_date at the companies with one
        SELECT b.company_id, b.metric, b.period_start, b.period_end, b.period_type, b.additive,
               b.value, b.taxonomy, b.tag, b.accession_no, b.year_versions,
               lag(b.period_end) OVER w AS prev_end,
               lag(b.taxonomy) OVER w AS prev_taxonomy,
               coalesce(lag(b.basis_value) OVER w, lag(b.value) OVER w) AS prior,
               coalesce(lag(b.basis_accession) OVER w, lag(b.accession_no) OVER w)
                   AS prior_accession,
               lag(b.basis_value) OVER w AS prev_basis_value,
               lag(b.original_value) OVER w AS prev_original_value,
               lag(b.filed) OVER w AS prev_filed
        FROM best b
        WHERE b.period_type <> 'instant'
          AND b.company_id IN (SELECT r.company_id FROM basis_releases r)
        WINDOW w AS (PARTITION BY b.company_id, b.metric, b.period_start ORDER BY b.period_end)
    ),
    basis_ytd AS MATERIALIZED (  -- its derived path: the year less the year-to-date before it
        SELECT t.company_id, t.metric, t.prev_end + 1 AS period_start, t.period_end,
               coalesce(y.value, t.value) AS year_value, t.prior AS nine,
               t.prior_accession AS nine_accession,
               coalesce(t.prev_taxonomy = 'release', false) AS from_release,
               coalesce(y.source_tag, t.taxonomy || ':' || t.tag) AS tag,  -- 247
               coalesce(y.accession_no, t.accession_no) AS annual_accession, 'ytd' AS path
        FROM basis_flows t
        CROSS JOIN LATERAL (
            SELECT t.metric IN ('revenue', 'cost_of_revenue', 'research_and_development', 'sga',
                                'capex', 'depreciation_amortization', 'stock_based_compensation',
                                'share_buybacks', 'dividends_paid', 'interest_expense',
                                'noninterest_expense') AS never_negative
        ) p
        LEFT JOIN LATERAL (  -- 221's version of the year, as quarterly_rows picks it
            SELECT (v.e->>1)::numeric AS value, v.e->>2 AS accession_no,
                   (v.e->>5) || ':' || (v.e->>6) AS source_tag  -- 247: another tag's version
            FROM jsonb_array_elements(t.year_versions) WITH ORDINALITY v(e, i)
            WHERE t.prev_basis_value IS NULL
              -- 247: as gold.quarterly_candidates: on 172's path the year first filed on or
              -- after the nine months' last day
              AND (t.prev_original_value IS NULL OR (v.e->>4)::date >= t.prev_filed)
              -- another tag's year only with nine months that tag gave, agreeing (a release's: any)
              AND ((v.e->>6) IS NULL OR coalesce(t.prev_taxonomy = 'release', false)
                   OR ((v.e->>7)::date >= t.prev_end - 7
                       AND (abs((v.e->>8)::numeric - t.prior) <= 0.005 * abs(t.prior)
                            OR abs((v.e->>9)::numeric - t.prior) <= 0.005 * abs(t.prior))))
              AND (v.e->>1)::numeric NOT IN (0, -t.value)
              AND NOT (p.never_negative AND (v.e->>1)::numeric - t.prior < 0
                       AND t.value - t.prior >= 0)
            -- 247: of nine months a filing changed, the first filed on or after their last day
            ORDER BY CASE WHEN t.prev_original_value IS NOT NULL THEN (v.e->>4)::date END,
                     CASE WHEN (v.e->>0)::date <= t.prev_filed THEN (v.e->>0)::date END
                         DESC NULLS LAST,
                     (v.e->>3) !~ '^(10-K|20-F|40-F)', v.i
            LIMIT 1
        ) y ON y.value <> t.value
        WHERE t.period_type = 'annual' AND t.additive
          AND t.period_end - t.prev_end BETWEEN 80 AND 120
          -- quarterly_rows' tests: none that can't be negative below zero, none from a year and
          -- nine months of opposite signs
          AND NOT (coalesce(y.value, t.value) - t.prior < 0 AND p.never_negative)
          AND NOT coalesce(p.never_negative AND t.metric <> 'stock_based_compensation'
                           AND t.tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
                           AND sign(coalesce(y.value, t.value)) * sign(t.prior) < 0, false)
    ),
    basis_q4s AS MATERIALIZED (  -- the fiscal Q4s quarterly_rows derives there
        SELECT * FROM basis_ytd
        UNION ALL
        -- 172's, where the derived path has none: the year (its one pick per end) less the three
        -- quarters of the series gold serves (not a computed gross profit) from the year's start,
        -- the last 80-120 days before its end, with q4_rows' tests
        SELECT y.company_id, y.metric, max(s.period_end) + 1, y.period_end, y.value,
               sum(s.value), (array_agg(s.accession_no ORDER BY s.period_end DESC))[1],
               bool_and(s.source_tag LIKE 'release:%'), y.taxonomy || ':' || y.tag,
               y.accession_no, 'quarters'
        FROM (
            SELECT DISTINCT ON (b.company_id, b.metric, b.period_end) b.*
            FROM best b
            WHERE b.period_type = 'annual' AND b.additive
              AND b.company_id IN (SELECT r.company_id FROM basis_releases r)
            ORDER BY b.company_id, b.metric, b.period_end, b.priority, b.filed DESC,
                     b.accession_no DESC, b.period_start DESC
        ) y
        JOIN gold.quarterly_financials s
          ON s.company_id = y.company_id AND s.metric = y.metric
         AND s.period_end > y.period_start AND s.period_end <= y.period_end - 80
         AND s.period_start >= y.period_start - 7 AND s.source_tag NOT LIKE 'derived:%'
        WHERE NOT EXISTS (SELECT 1 FROM basis_ytd t
                          WHERE t.company_id = y.company_id AND t.metric = y.metric
                            AND t.period_end = y.period_end)
          -- nothing of the series in the quarter's 80 days
          AND NOT EXISTS (SELECT 1 FROM gold.quarterly_financials l
                          WHERE l.company_id = y.company_id AND l.metric = y.metric
                            AND l.period_start IS NOT NULL AND l.source_tag NOT LIKE 'derived:%'
                            AND l.period_end BETWEEN y.period_end - 79 AND y.period_end + 7)
        GROUP BY y.company_id, y.metric, y.period_start, y.period_end, y.value, y.unit,
                 y.taxonomy, y.tag, y.accession_no
        HAVING count(*) = 3 AND y.period_end - max(s.period_end) BETWEEN 80 AND 120
           AND min(s.period_start) <= y.period_start + 7
           AND sum(s.period_end - s.period_start + 1)
               >= max(s.period_end) - min(s.period_start) + 1 - 7
           AND count(DISTINCT s.unit) = 1 AND min(s.unit) = y.unit
           AND NOT (y.value - sum(s.value) < 0 AND y.metric IN (
                   'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
                   'depreciation_amortization', 'stock_based_compensation', 'share_buybacks',
                   'dividends_paid', 'interest_expense', 'noninterest_expense'))
           AND NOT coalesce(y.metric IN (
                   'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
                   'depreciation_amortization', 'share_buybacks', 'dividends_paid',
                   'interest_expense', 'noninterest_expense')
                   AND y.tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
                   AND ((y.value > 0 AND min(s.value) < 0)
                        OR (y.value < 0 AND max(s.value) > 0)), false)
    ),
    -- 244: or the year changed after the release (gold.release_year_change), which proves the
    -- metric's own quarter only (spreads: 239's test fired; a release that fires it first)
    basis_fired AS MATERIALIZED (  -- each metric's Q4 a release's table proves, its ratio
        SELECT DISTINCT ON (c.company_id, c.metric, c.period_end, c.nine_accession)
               c.company_id, c.metric, c.period_end, c.nine_accession, c.path,
               CASE WHEN abs(x.ratio - 1) > 0.02 THEN x.ratio END AS ratio,
               CASE WHEN abs(x.change) > 0.02 THEN x.change END AS change,
               coalesce(abs(x.ratio - 1) > 0.02, false) AS spreads,
               x.accession_no AS release_accession
        FROM basis_q4s c
        CROSS JOIN LATERAL (
            SELECT r.accession_no, r.filed,
                   gold.release_basis_ratio(c.year_value, c.nine, r.year_value, r.year_scale,
                                            r.year_named, r.quarter_value, r.quarter_scale,
                                            r.quarter_named) AS ratio,
                   gold.release_year_change(c.year_value, c.nine, r.year_value, r.year_scale,
                                            r.year_named, r.quarter_value, r.quarter_scale,
                                            r.quarter_named) AS change
            FROM basis_releases r
            WHERE r.company_id = c.company_id AND r.metric = c.metric
              AND abs(r.quarter_end - c.period_end) <= 7 AND abs(r.year_end - c.period_end) <= 7
        ) x
        WHERE c.from_release AND (abs(x.ratio - 1) > 0.02 OR abs(x.change) > 0.02)
        ORDER BY c.company_id, c.metric, c.period_end, c.nine_accession,
                 coalesce(abs(x.ratio - 1) > 0.02, false) DESC, x.filed, x.accession_no
    ),
    -- each such Q4 gold doesn't serve, and every other metric's of the company-year whose nine
    -- months are the same release's and of which no release table gives a year and fourth
    -- quarter (a derived path's by a derived path's only, as quarterly_rows): one finding, the
    -- metric's own ratio where it has one
    basis_gaps AS MATERIALIZED (
        SELECT DISTINCT ON (c.company_id, c.metric, c.period_end)
               c.company_id, c.metric, c.period_start, c.period_end, c.tag, c.annual_accession,
               f.metric AS basis_metric, f.ratio, f.change, f.release_accession
        FROM basis_q4s c
        JOIN basis_fired f ON f.company_id = c.company_id AND f.period_end = c.period_end
                          AND f.nine_accession = c.nine_accession
                          AND (c.path = 'quarters' OR f.path = 'ytd')
        WHERE (f.metric = c.metric
               OR (f.spreads  -- 244
                   AND NOT EXISTS (SELECT 1 FROM basis_releases r
                                   WHERE r.company_id = c.company_id AND r.metric = c.metric
                                     AND abs(r.quarter_end - c.period_end) <= 7
                                     AND abs(r.year_end - c.period_end) <= 7)))
          AND NOT EXISTS (SELECT 1 FROM gold.quarterly_financials g
                          WHERE g.company_id = c.company_id AND g.metric = c.metric
                            AND g.period_end BETWEEN c.period_end - 7 AND c.period_end + 7)
        ORDER BY c.company_id, c.metric, c.period_end, f.metric = c.metric DESC,
                 f.metric = 'revenue' DESC, f.metric, c.period_start DESC
    ),
    -- 240 (3): the release net income figures gold.best_facts leaves out because they are on
    -- another basis than the company's year and its non-controlling interests are material, found
    -- as it finds them: gold.usable_facts' release net income rows at the companies with one (none
    -- for a period ending after its release: 215, best_facts' rule) that best doesn't serve, their
    -- lines, the year best picks holding each (else the nearest), the evidence
    -- (gold.minority_shares), the lines the releases prove on the year's basis
    income_releases AS MATERIALIZED (
        SELECT u.company_id, u.period_start, u.period_end, u.accession_no, u.filed,
               f.attributable, f.months, lower(btrim(f.label)) AS label
        FROM gold.usable_facts(ARRAY(SELECT DISTINCT k.company_id  -- 253 (header, 2)
                                     FROM gold.release_owners(p_company_ids) k
                                     JOIN silver.release_figures g
                                       ON g.accession_no = k.accession_no
                                      AND g.metric = 'net_income'), NULL) u
        JOIN silver.release_figures f
          ON f.accession_no = u.accession_no AND f.metric = 'net_income'
         AND f.period_start = u.period_start AND f.period_end = u.period_end
         AND f.section_key || '/' || f.table_no || '/' || f.row_no || '/' || f.col_no = u.tag
        WHERE u.metric = 'net_income' AND u.taxonomy = 'release' AND u.period_end <= u.filed
          AND NOT EXISTS (SELECT 1 FROM best b
                          WHERE b.company_id = u.company_id AND b.metric = 'net_income'
                            AND b.period_start = u.period_start AND b.period_end = u.period_end)
    ),
    income_minority AS MATERIALIZED (
        SELECT * FROM gold.minority_shares(ARRAY(SELECT DISTINCT r.company_id
                                                 FROM income_releases r))
    ),
    income_years AS MATERIALIZED (
        SELECT y.company_id, y.taxonomy, y.tag, y.period_start, y.period_end, y.priority,
               y.filed, y.accession_no, y.value, coalesce(i.share, q.share) AS share,
               CASE WHEN i.share IS NOT NULL THEN 'net_income' ELSE 'equity' END AS kind,
               CASE WHEN i.is_total AND NOT i.is_owners THEN 'total'
                    WHEN i.is_owners AND NOT i.is_total THEN 'owners'
                    WHEN y.tag = 'ProfitLoss' THEN 'total'
                    WHEN y.tag IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent',
                                   'NetIncomeLossAvailableToCommonStockholdersBasic')
                         THEN 'owners' END AS basis
        FROM best y
        CROSS JOIN LATERAL (SELECT max(m.share) AS share,
                                   bool_or(abs(y.value - m.total) <= 0.005 * abs(m.total))
                                       AS is_total,
                                   bool_or(abs(y.value - m.owners) <= 0.005 * abs(m.owners))
                                       AS is_owners
                            FROM income_minority m
                            WHERE m.company_id = y.company_id AND m.kind = 'net_income'
                              AND abs(m.period_start - y.period_start) <= 7
                              AND abs(m.period_end - y.period_end) <= 7) i
        CROSS JOIN LATERAL (SELECT max(m.share) AS share FROM income_minority m
                            WHERE m.company_id = y.company_id AND m.kind = 'equity'
                              AND abs(m.period_end - y.period_end) <= 7) q
        WHERE y.metric = 'net_income' AND y.taxonomy <> 'release'
          AND y.period_end - y.period_start BETWEEN 350 AND 380
          AND y.company_id IN (SELECT r.company_id FROM income_releases r)
    ),
    income_proven AS MATERIALIZED (
        SELECT k.company_id, lower(btrim(f.label)) AS label, f.attributable
        FROM gold.release_owners(p_company_ids) k  -- 253 (header, 2)
        JOIN silver.release_figures f ON f.accession_no = k.accession_no
        JOIN income_years y ON y.company_id = k.company_id
                           AND abs(y.period_end - f.period_end) <= 7 AND y.share > 0.02
        WHERE k.company_id IN (SELECT r.company_id FROM income_releases r)
          AND f.metric = 'net_income' AND f.months = 12
        GROUP BY k.company_id, lower(btrim(f.label)), f.attributable
        HAVING bool_and(abs(f.value - y.value) <= 0.005 * abs(y.value))
    ),
    income_withheld AS MATERIALIZED (
        SELECT r.company_id, r.period_start, r.period_end, r.accession_no, r.filed,
               r.attributable, r.months, y.taxonomy || ':' || y.tag AS tag,
               y.accession_no AS annual_accession, y.kind, y.share
        FROM income_releases r
        CROSS JOIN LATERAL (
            SELECT y.taxonomy, y.tag, y.accession_no, y.kind, y.share, y.basis
            FROM income_years y
            WHERE y.company_id = r.company_id
            ORDER BY CASE WHEN r.period_end BETWEEN y.period_start AND y.period_end + 7 THEN 0
                          ELSE least(abs(r.period_end - y.period_end),
                                     abs(r.period_end - y.period_start)) END,
                     y.period_end DESC, y.priority, y.filed DESC, y.accession_no DESC,
                     y.period_start DESC
            LIMIT 1
        ) y
        WHERE y.basis = CASE WHEN r.attributable THEN 'total' ELSE 'owners' END
          AND y.share > 0.02
          AND NOT EXISTS (SELECT 1 FROM income_proven l
                          WHERE l.company_id = r.company_id AND l.label = r.label
                            AND l.attributable = r.attributable)
    ),
    -- one finding per period end the figures left out end on (the shortest's start, the latest
    -- release's), and one per quarter gold doesn't serve that was a longer figure best keeps less
    -- one of them: a fiscal Q4 the year less nine months, a Q2 the half-year less a first quarter
    -- (a figure starting with the longer one, ending 80-120 days before it), or 172's fiscal Q4
    -- the year less its three quarters, one of them left out and the other two served or left out
    income_gaps AS MATERIALIZED (
        SELECT w.company_id, max(w.period_start) AS missing_from, w.period_end AS missing_to,
               (array_agg(w.accession_no ORDER BY w.filed DESC, w.accession_no DESC))[1]
                   AS accession_no,
               array_agg(DISTINCT w.months) AS months,
               (array_agg(w.attributable ORDER BY w.months))[1] AS attributable,
               (array_agg(w.tag ORDER BY w.months))[1] AS tag,
               (array_agg(w.annual_accession ORDER BY w.months))[1] AS annual_accession,
               (array_agg(w.kind ORDER BY w.months))[1] AS kind,
               (array_agg(w.share ORDER BY w.months))[1] AS share,
               NULL::integer AS of_months
        FROM income_withheld w
        GROUP BY w.company_id, w.period_end
        UNION ALL
        (SELECT DISTINCT ON (y.company_id, y.period_end)
                y.company_id, greatest(w.period_end, s.last_end) + 1, y.period_end, w.accession_no,
                ARRAY[w.months], w.attributable, y.taxonomy || ':' || y.tag, y.accession_no,
                w.kind, w.share, round((y.period_end - y.period_start) / 30.4)::integer
         FROM best y
         JOIN income_withheld w
           ON w.company_id = y.company_id AND w.period_start >= y.period_start - 7
          AND w.period_end <= y.period_end - 80
         CROSS JOIN LATERAL (  -- the year's other quarters: served, or left out too
             SELECT count(DISTINCT q.period_end) AS n, max(q.period_end) AS last_end
             FROM (SELECT g.period_start, g.period_end FROM gold.quarterly_financials g
                   WHERE g.company_id = y.company_id AND g.metric = 'net_income'
                   UNION ALL
                   SELECT o.period_start, o.period_end FROM income_withheld o
                   WHERE o.company_id = y.company_id AND o.months = 3) q
             WHERE q.period_start >= y.period_start - 7 AND q.period_end <= y.period_end - 80
               AND abs(q.period_end - w.period_end) > 7
         ) s
         WHERE y.metric = 'net_income' AND y.period_end - y.period_start BETWEEN 170 AND 380
           AND ((w.period_start <= y.period_start + 7
                 AND y.period_end - w.period_end BETWEEN 80 AND 120)
                OR (y.period_end - y.period_start BETWEEN 350 AND 380
                    AND w.period_end - w.period_start BETWEEN 80 AND 100 AND s.n = 2
                    AND y.period_end - greatest(w.period_end, s.last_end) BETWEEN 80 AND 120))
           AND NOT EXISTS (SELECT 1 FROM gold.quarterly_financials g
                           WHERE g.company_id = y.company_id AND g.metric = 'net_income'
                             AND g.period_end BETWEEN y.period_end - 7 AND y.period_end + 7)
         ORDER BY y.company_id, y.period_end, y.period_end - y.period_start DESC,
                  w.months DESC, w.filed DESC, w.accession_no DESC)
    ),
    -- 245 (2): the periods gold.best_facts leaves out for their sign: a figure with a twin of the
    -- other sign at its size its own filing's word goes against, or one from a filing that slipped
    -- the tag's sign for another period. The words are best's alone; the figures are its own
    -- input, gold.usable_facts' (a loss's basic EPS as its diluted too), of the rule's metrics
    -- (none from a results release, none zero, none an annual report's quarter it gives as its
    -- year: best's input drops it, Powerfleet's Q4 2019) at the companies whose silver facts give
    -- one a figure of the other sign at its size (a superset: any tag, EPS basic and diluted as
    -- one, within 2%), each with whether its period gives such a twin (within 0.5%; an owners'
    -- line and the total of one filing within 2%, rule c's pair). The filings and tags that gave a
    -- twinned figure best reads with the other sign or not at all slipped there (best's own
    -- exclusion as far as the check can see it: it never sees a word); the periods best has
    -- nothing for where a figure has a twin or comes from such a filing and tag are the holes.
    -- Where gold serves nothing for the period: the latest figure's filing and tag, how many
    -- figures, whether they give both signs
    sign_cos AS MATERIALIZED (
        SELECT DISTINCT x.company_id
        FROM (
            SELECT k.company_id, f.unit, f.period_start, f.period_end,
                   CASE WHEN t.metric = 'eps_diluted' THEN 'eps_basic' ELSE t.metric END AS metric,
                   array_agg(f.value) FILTER (WHERE f.value > 0) AS ups,
                   array_agg(f.value) FILTER (WHERE f.value < 0) AS downs
            FROM silver.company_ciks k
            JOIN silver.financial_facts f ON f.cik = k.cik
            JOIN silver.metric_tags t ON t.taxonomy = f.taxonomy AND t.tag = f.tag
            WHERE k.company_id = ANY(p_company_ids) AND f.value <> 0
              AND t.metric IN ('net_income', 'eps_basic', 'eps_diluted', 'pretax_income',
                                   'income_tax', 'operating_cash_flow', 'investing_cash_flow',
                                   'financing_cash_flow', 'change_in_cash', 'stockholders_equity')
            GROUP BY 1, 2, 3, 4, 5
        ) x
        WHERE EXISTS (SELECT 1 FROM unnest(x.ups) p(v), unnest(x.downs) n(v)
                      WHERE p.v + n.v BETWEEN -0.02 * greatest(p.v, -n.v)
                                          AND 0.02 * greatest(p.v, -n.v))
    ),
    sign_facts AS MATERIALIZED (
        SELECT u.company_id, u.metric, u.period_start, u.period_end, u.value, u.accession_no,
               u.filed, u.tag, u.taxonomy || ':' || u.tag AS tag_name,
               EXISTS (SELECT 1 FROM unnest(u.period_values) t(v)
                       WHERE sign(t.v) = -sign(u.value)
                         AND abs(abs(t.v) - abs(u.value))
                             <= 0.005 * greatest(abs(t.v), abs(u.value)))
               OR (u.metric = 'net_income'
                   AND EXISTS (SELECT 1
                               FROM unnest(CASE WHEN u.tag = 'ProfitLoss' THEN u.owners_values
                                                WHEN u.tag IN ('NetIncomeLoss',
                                                       'ProfitLossAttributableToOwnersOfParent')
                                                THEN u.total_values END) t(v)
                               WHERE sign(t.v) = -sign(u.value)
                                 AND abs(abs(t.v) - abs(u.value))
                                     <= 0.02 * greatest(abs(t.v), abs(u.value)))) AS twinned
        FROM (
            SELECT u.*,
                   array_agg(u.value) OVER (PARTITION BY u.company_id, u.metric, u.unit,
                                                         u.period_start, u.period_end)
                       AS period_values,
                   array_agg(u.value) FILTER (WHERE u.tag IN (
                       'NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent')) OVER fp
                       AS owners_values,
                   array_agg(u.value) FILTER (WHERE u.tag = 'ProfitLoss') OVER fp AS total_values
            FROM (
                -- best's input: an annual report's quarter that the report gives as the year
                -- (same tag, unit, end and value) is the year, and best never reads it
                SELECT u.*,
                       u.additive AND u.period_type = 'quarter' AND u.value <> 0
                       AND coalesce(u.form, '') ~ '^(10-K|20-F|40-F)'
                       AND bool_or(u.period_type = 'annual') OVER (
                           PARTITION BY u.company_id, u.metric, u.tag, u.unit, u.accession_no,
                                        u.period_end, u.value) AS year_as_quarter
                FROM gold.usable_facts(ARRAY(SELECT c.company_id FROM sign_cos c), NULL) u
            ) u
            WHERE u.metric IN ('net_income', 'eps_basic', 'eps_diluted', 'pretax_income',
                                   'income_tax', 'operating_cash_flow', 'investing_cash_flow',
                                   'financing_cash_flow', 'change_in_cash', 'stockholders_equity')
              AND u.taxonomy <> 'release' AND u.value <> 0 AND NOT u.year_as_quarter
            WINDOW fp AS (PARTITION BY u.company_id, u.accession_no, u.metric, u.unit,
                                       u.period_start, u.period_end)
        ) u
    ),
    sign_holes AS MATERIALIZED (
        SELECT DISTINCT s.company_id, s.metric, s.period_start, s.period_end
        FROM sign_facts s
        WHERE (s.twinned
               OR (s.company_id, s.accession_no, s.tag) IN (
                      SELECT o.company_id, o.accession_no, o.tag FROM sign_facts o
                      WHERE o.twinned
                        AND NOT EXISTS (SELECT 1 FROM best b
                                        WHERE b.company_id = o.company_id
                                          AND b.metric = o.metric
                                          AND coalesce(b.period_start, '-infinity')
                                              = coalesce(o.period_start, '-infinity')
                                          AND b.period_end = o.period_end
                                          AND sign(b.value) = sign(o.value))))
          AND NOT EXISTS (SELECT 1 FROM best b
                          WHERE b.company_id = s.company_id AND b.metric = s.metric
                            AND coalesce(b.period_start, '-infinity')
                                = coalesce(s.period_start, '-infinity')
                            AND b.period_end = s.period_end)
    ),
    sign_gaps AS MATERIALIZED (
        SELECT DISTINCT ON (s.company_id, s.metric, s.period_start, s.period_end)
               s.company_id, s.metric, s.period_start, s.period_end, s.accession_no,
               s.tag_name AS tag, count(*) OVER p AS figures, bool_or(s.twinned) OVER p AS twinned
        FROM sign_facts s
        WHERE EXISTS (SELECT 1 FROM sign_holes h
                      WHERE h.company_id = s.company_id AND h.metric = s.metric
                        AND coalesce(h.period_start, '-infinity')
                            = coalesce(s.period_start, '-infinity')
                        AND h.period_end = s.period_end)
          -- a period gold serves all the same isn't named: a quarter or a balance sheet date
          -- gold.quarterly_financials holds (a fiscal Q4 the year less nine months: Covenant's
          -- 2011), a year its TTM (derived_financials holds no EPS TTM: per share is derived at
          -- read time, so an EPS year is always named); a half-year or nine months is never
          -- served itself (a quarter it costs is 196's contiguity gap)
          AND CASE WHEN s.period_start IS NULL OR s.period_end - s.period_start <= 100
                   THEN NOT EXISTS (SELECT 1 FROM gold.quarterly_financials g
                                    WHERE g.company_id = s.company_id AND g.metric = s.metric
                                      AND abs(g.period_end - s.period_end) <= 7)
                   WHEN s.period_end - s.period_start >= 350
                   THEN NOT EXISTS (SELECT 1 FROM gold.derived_financials d
                                    WHERE d.company_id = s.company_id AND d.span = 'ttm'
                                      AND d.metric = s.metric
                                      AND abs(d.period_end - s.period_end) <= 7)
                   ELSE false END
        WINDOW p AS (PARTITION BY s.company_id, s.metric, s.period_start, s.period_end)
        ORDER BY s.company_id, s.metric, s.period_start, s.period_end, s.filed DESC,
                 s.accession_no DESC, s.tag_name
    ),
    annual AS (  -- each reported fiscal year, picked as gold picks its facts
        SELECT b.company_id, b.metric, b.period_start, b.period_end, b.value, b.accession_no,
               b.tag, b.unit, b.filed,
               b.original_value  -- 247
        FROM best b
        WHERE b.period_type = 'annual' AND b.additive
    ),
    -- 181: what annual_sum compares with each year: the derived TTM rows, as before, and where 172
    -- lets the year the 10-K states stand for a sum its quarters no longer make (one of them
    -- restated after the year), the derived row is that year itself (one input) and finds nothing
    -- against it: there the four quarters gold serves are compared too, summed by the TTM sum's own
    -- rule (four, each starting within 7 days of the one before, 350-380 days in all), under the
    -- stated year's dates. The derived row's own comparison comes first (pref 0). Materialized and
    -- read through a LATERAL beside the derived row (below), so the year is joined to the derived
    -- table as before 181: a UNION in its place cost the branch 4x on hermes, and 26x with nested
    -- loops (a planner without statistics, as in CI's golden suite).
    quarter_sums AS MATERIALIZED (
        SELECT s.company_id, s.metric, s.period_start, s.period_end, s.value, s.source_accessions
        FROM (
            SELECT r.company_id, r.metric, r.period_end,
                   first_value(r.period_start) OVER w4 AS period_start,
                   sum(r.value) OVER w4 AS value,
                   count(*) OVER w4 AS n,
                   count(*) FILTER (WHERE r.gap BETWEEN 0 AND 7) OVER w3 AS contiguous,
                   array_agg(r.accession_no) OVER w4 AS source_accessions
            FROM runs r
            WHERE r.additive
            WINDOW w AS (PARTITION BY r.company_id, r.metric ORDER BY r.period_end),
                   w4 AS (w ROWS 3 PRECEDING), w3 AS (w ROWS 2 PRECEDING)
        ) s
        WHERE s.n = 4 AND s.contiguous = 3
          AND s.period_end - s.period_start + 1 BETWEEN 350 AND 380
    ),
    -- 072: the metric's other gold tags in the believed fact's own filing and period, positive
    -- (interest expense and debt without their sign, as gold reads them)
    tag_facts AS MATERIALIZED (
        SELECT k.company_id, t.metric, f.tag, f.unit, f.period_start, f.period_end,
               f.accession_no,
               CASE WHEN t.metric IN ('interest_expense', 'long_term_debt',
                                      'long_term_debt_current')
                    THEN abs(f.value) ELSE f.value END AS value
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.taxonomy = f.taxonomy AND t.tag = f.tag AND t.gold_line
                                 AND (t.company_id IS NULL OR t.company_id = k.company_id)
        WHERE k.company_id = ANY(p_company_ids) AND f.value <> 0
    ),
    -- 072: two tags of one line in one filing and period that can't both be right: the figure gold
    -- reads under a fifth of a part of it (ops.tag_relations 'part'), two names of one line 5x
    -- apart ('same'), or any two 1,000 or 1,000,000 times apart (one figure in two scales; revenue's
    -- 064 resolves in best_facts, so a revenue pair that far apart is no finding at all). One per
    -- company, metric and period end: the shortest period, then the largest gap.
    disagree AS (
        SELECT DISTINCT ON (b.company_id, b.metric, b.period_end)
               b.company_id, b.metric, b.period_start, b.period_end, b.tag, b.accession_no,
               b.form, b.filed, o.tag AS other_tag, o.value / b.value AS factor,
               CASE WHEN x.scale THEN 'scale'
                    WHEN r.relation = 'same' THEN 'same_line'
                    ELSE 'total_below_part' END AS rule
        FROM best b
        JOIN tag_facts o ON o.company_id = b.company_id AND o.metric = b.metric
                        AND o.accession_no = b.accession_no AND o.unit = b.unit
                        AND o.period_start IS NOT DISTINCT FROM b.period_start
                        AND o.period_end = b.period_end AND o.tag <> b.tag
        LEFT JOIN ops.tag_relations r
          ON r.metric = b.metric
         AND ((r.tag = b.tag AND r.other = o.tag)
              OR (r.relation = 'same' AND r.tag = o.tag AND r.other = b.tag))
        CROSS JOIN LATERAL (
            SELECT greatest(o.value, b.value) / least(o.value, b.value) AS gap
        ) g
        CROSS JOIN LATERAL (
            SELECT abs(g.gap - 1000) <= 5 OR abs(g.gap - 1000000) <= 5000 AS scale
        ) x
        WHERE b.value > 0 AND o.value > 0
          AND CASE WHEN x.scale THEN b.metric <> 'revenue'
                   ELSE (r.relation = 'same' AND g.gap > 5)
                        OR (r.relation = 'part' AND r.tag = b.tag AND b.value * 5 < o.value) END
        ORDER BY b.company_id, b.metric, b.period_end,
                 b.period_end - coalesce(b.period_start, b.period_end), g.gap DESC, o.tag
    ),
    -- 072: quarters whose first filing (same tag, unit, dates) said something else; the
    -- restatement finding, and what explains a year whose quarters don't add up
    restated AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.accession_no, g.filed,
               g.unit,  -- 243
               o.accession_no AS original_accession, o.filed AS original_filed,
               round((g.value - o.value) / abs(o.value), 4) AS change,
               g.value / o.value AS factor, g.value AS served  -- 251: never in detail (014)
        FROM gold.quarterly_financials g
        CROSS JOIN LATERAL (
            -- 050: the metrics gold reads without their sign are compared without it
            SELECT f.accession_no, f.filed,
                   CASE WHEN g.metric IN ('interest_expense', 'long_term_debt',
                                          'long_term_debt_current')
                        THEN abs(f.value) ELSE f.value END AS value
            FROM silver.company_ciks k
            JOIN silver.financial_facts f ON f.cik = k.cik
            WHERE k.company_id = g.company_id AND f.metric = g.metric
              AND f.period_end = g.period_end
              AND f.period_start IS NOT DISTINCT FROM g.period_start
              AND f.tag = split_part(g.source_tag, ':', 2) AND f.unit = g.unit
            ORDER BY f.filed, f.accession_no
            LIMIT 1
        ) o
        WHERE g.company_id = ANY(p_company_ids) AND g.value_source = 'reported'
          AND o.filed < g.filed AND o.value <> 0
          AND abs(g.value - o.value) > 0.005 * abs(o.value)
    ),
    -- what gold drops, for the reader: facts of mapped tags that can't be a figure of the period.
    -- Never the value (014's rule for detail).
    mistagged AS (  -- one per company and metric, its latest, with how many periods
        SELECT DISTINCT ON (x.company_id, x.metric) x.*, count(*) OVER (PARTITION BY x.company_id, x.metric) AS periods
        FROM (
            SELECT DISTINCT ON (k.company_id, t.metric, f.period_end)
                   k.company_id, t.metric, f.period_end, f.tag, f.accession_no, f.form, f.filed
            FROM silver.company_ciks k
            JOIN silver.financial_facts f ON f.cik = k.cik
            JOIN silver.metric_tags t ON t.tag = f.tag AND t.gold_line
            WHERE k.company_id = ANY(p_company_ids)
              -- 215: any day after its filing (gold.best_facts reads none; usable_facts' and this
              -- check's 7 days let Bravo's 10-Q of 2023-07-28 date its balance sheet 2023-07-30)
              AND f.period_end > f.filed
              AND coalesce(f.form, '') !~ '^(DEF|PRE)'
            ORDER BY k.company_id, t.metric, f.period_end, f.filed DESC, f.accession_no DESC
        ) x
        ORDER BY x.company_id, x.metric, x.period_end DESC
    ),
    debt_scale AS (  -- a debt fact over five times the same date's total liabilities and total assets
        SELECT DISTINCT ON (k.company_id, t.metric, f.period_end)
               k.company_id, t.metric, f.period_end, f.tag, f.accession_no, f.form, f.filed
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.tag = f.tag AND t.metric IN ('long_term_debt', 'long_term_debt_current')
        JOIN LATERAL (
            SELECT x.value FROM silver.financial_facts x
            WHERE x.cik = f.cik AND x.metric = 'total_liabilities' AND x.tag = 'Liabilities'
              AND x.period_end = f.period_end AND x.period_start IS NULL
              AND x.unit = f.unit  -- 057: in the debt's own currency (header, 4)
            ORDER BY x.filed DESC, x.accession_no DESC LIMIT 1
        ) l ON f.value > l.value * 5
        JOIN LATERAL (
            SELECT x.value FROM silver.financial_facts x
            WHERE x.cik = f.cik AND x.metric = 'total_assets' AND x.tag = 'Assets'
              AND x.period_end = f.period_end AND x.period_start IS NULL
              AND x.unit = f.unit  -- 057
            ORDER BY x.filed DESC, x.accession_no DESC LIMIT 1
        ) a ON f.value > a.value * 5
        WHERE k.company_id = ANY(p_company_ids) AND f.period_start IS NULL
        ORDER BY k.company_id, t.metric, f.period_end, f.filed DESC, f.accession_no DESC
    ),
    -- 050: debt parts adding up to 1,000 or 1,000,000 times the same filing's total for the date
    -- (gold.usable_facts leaves them out); one per company and date, its latest filing
    parts_scale AS (
        SELECT DISTINCT ON (k.company_id, p.period_end)
               k.company_id, p.period_end, p.accession_no, p.form, p.filed,
               round(p.parts / p.total) AS factor
        FROM silver.company_ciks k
        CROSS JOIN LATERAL (
            SELECT f.period_end, f.accession_no, max(f.form) AS form, max(f.filed) AS filed,
                   sum(abs(f.value)) FILTER (WHERE f.tag IN ('LongTermDebtCurrent',
                                                             'LongTermDebtNoncurrent')) AS parts,
                   max(abs(f.value)) FILTER (WHERE f.tag = 'LongTermDebt') AS total
            FROM silver.financial_facts f
            WHERE f.cik = k.cik AND f.metric IN ('long_term_debt', 'long_term_debt_current')
              AND f.period_start IS NULL
              AND f.tag IN ('LongTermDebtCurrent', 'LongTermDebtNoncurrent', 'LongTermDebt')
            GROUP BY f.period_end, f.accession_no, f.unit  -- 057: parts and total in one unit
        ) p
        WHERE k.company_id = ANY(p_company_ids) AND p.total > 0
          AND (abs(p.parts / p.total - 1000) <= 5 OR abs(p.parts / p.total - 1000000) <= 5000)
        ORDER BY k.company_id, p.period_end, p.filed DESC, p.accession_no DESC
    ),
    -- 193: a CET1 ratio at a regulatory threshold, the requirement's column tagged as the bank's
    -- ratio (gold.usable_facts leaves it out: gold.cet1_ratio); one per company and date, its
    -- latest filing
    cet1_threshold AS (
        SELECT DISTINCT ON (k.company_id, f.period_end)
               k.company_id, f.period_end, f.tag, f.accession_no, f.form, f.filed
        FROM silver.company_ciks k
        JOIN silver.financial_facts f ON f.cik = k.cik
        JOIN silver.metric_tags t ON t.tag = f.tag AND t.taxonomy = f.taxonomy
                                 AND t.metric = 'cet1_ratio'
                                 AND (t.company_id IS NULL OR t.company_id = k.company_id)
        WHERE k.company_id = ANY(p_company_ids) AND f.period_start IS NULL
          AND gold.cet1_ratio(f.value) IS NULL
        ORDER BY k.company_id, f.period_end, f.filed DESC, f.accession_no DESC
    ),
    -- net debt left out: the latest balance sheet with debt and cash has no figure (040's rule)
    net_debt_gap AS (
        SELECT b.company_id, b.period_end,
               (SELECT max(s.period_end) FROM q s
                WHERE s.company_id = b.company_id AND s.metric = 'short_term_investments'
                  AND s.period_end < b.period_end AND s.value > 0
                  AND s.period_end >= b.period_end - 730
                  AND NOT EXISTS (SELECT 1 FROM q x
                                  WHERE x.company_id = b.company_id AND x.period_end = b.period_end
                                    AND x.metric = 'short_term_investments')) AS investments_end
        FROM (
            SELECT DISTINCT ON (d.company_id) d.company_id, d.period_end
            FROM q d
            JOIN q c ON c.company_id = d.company_id AND c.metric = 'cash' AND c.period_end = d.period_end
            WHERE d.metric = 'long_term_debt'
            ORDER BY d.company_id, d.period_end DESC
        ) b
        WHERE NOT EXISTS (SELECT 1 FROM gold.derived_financials n
                          WHERE n.company_id = b.company_id AND n.span = 'quarter'
                            AND n.metric = 'net_debt' AND n.period_end = b.period_end)
    ),
    -- the same quarter missing year after year: the 10-K tags the year in a way the 10-Qs don't, so
    -- no fourth quarter and no annual total (NVIDIA's capex, FY2017-21). series_gap needs four contiguous
    -- quarters first, which a hole every fourth quarter never has. One finding, the latest.
    -- 243 (3): the quarters gold.quarterly_rows leaves out because they would be made from
    -- filings in different measuring units, found as it finds them: its candidates at the
    -- companies with a quarter in a currency of gold.measuring_units, by its test
    unit_gaps AS MATERIALIZED (
        SELECT c.company_id, c.metric, c.period_start, c.period_end, c.accession_no,
               ARRAY(SELECT DISTINCT a FROM unnest(c.source_accessions) a
                     WHERE a <> c.accession_no ORDER BY 1) AS other_accessions,
               split_part(c.unit, '/', 1) AS currency
        FROM gold.quarterly_candidates(ARRAY(
                 SELECT DISTINCT g.company_id
                 FROM gold.quarterly_financials g
                 JOIN gold.measuring_units u ON u.currency = g.unit
                 WHERE g.company_id = ANY(p_company_ids)), NULL) c
        WHERE EXISTS (
            SELECT 1 FROM gold.measuring_units u
            WHERE u.currency = split_part(c.unit, '/', 1)
              AND (SELECT count(DISTINCT a) FROM unnest(c.source_accessions) a) > 1
              AND (c.filed >= u.applies_from
                   OR EXISTS (SELECT 1 FROM silver.filings f
                              WHERE f.accession_no = ANY(c.source_accessions)
                                AND f.filing_date >= u.applies_from)))
    ),
    repeated_gap AS (
        SELECT DISTINCT ON (company_id, metric) company_id, metric, period_end, period_start, gap,
               count(*) OVER (PARTITION BY company_id, metric) AS years
        FROM runs
        WHERE additive AND gap > 7 AND contiguous_before = 2
        ORDER BY company_id, metric, period_end DESC
    ),
    -- 074: each filing's statement lines against the figure gold holds for the period
    stmt AS MATERIALIZED (
        SELECT * FROM ops.statement_comparisons(p_company_ids)
    ),
    -- 167: a fact whose filing prints another number at its line (silver.fact_disagreements), one
    -- per metric and period: the latest filing's, with how many filings and tags disagree
    misprinted AS (
        SELECT DISTINCT ON (k.company_id, x.metric, x.period_end)
               k.company_id, x.metric, x.period_end, x.period_start, x.tag, x.accession_no,
               x.section_key, x.value / nullif(x.printed, 0) AS factor, d.form, d.filed,
               count(*) OVER (PARTITION BY k.company_id, x.metric, x.period_end) AS facts
        FROM silver.company_ciks k
        JOIN silver.fact_disagreements x ON x.cik = k.cik
        JOIN bronze.filing_documents d ON d.accession_no = x.accession_no
        WHERE k.company_id = ANY(p_company_ids)
        ORDER BY k.company_id, x.metric, x.period_end, d.filed DESC, x.accession_no DESC, x.tag
    ),
    -- 203 (header, 2): one quarter's EPS pair, which is the earlier filing's, and whether the two
    -- are from two filings on two share bases: 1.5 times or more apart, of one sign, at 10 cents
    -- or more (under that, rounding to the cent moves a ratio that far)
    eps_pair AS (
        SELECT company_id, period_end, eps_basic, eps_diluted, eps_basic_accession,
               eps_diluted_accession,
               (eps_basic_filed, eps_basic_accession)
                   < (eps_diluted_filed, eps_diluted_accession) AS basic_first,
               eps_basic_accession <> eps_diluted_accession AND eps_basic * eps_diluted > 0
               AND greatest(abs(eps_basic), abs(eps_diluted)) >= 0.1
               AND greatest(abs(eps_basic), abs(eps_diluted))
                   >= 1.5 * least(abs(eps_basic), abs(eps_diluted)) AS two_bases
        FROM pairs
        WHERE eps_basic IS NOT NULL AND eps_diluted IS NOT NULL
    ),
    -- 248 (header, 1): each derived quarter (gold's year less its nine months, or a year-to-date
    -- less the quarters before it) beside the quarter the company's own results release prints
    -- (silver.release_figures, three months ending within 7 days of it): in gold's currency (or
    -- none named, or a bare dollar at a dollar company) and, for net income, on gold's basis (each
    -- side's as 246 reads it: ProfitLoss the total, the owners' tags and a release's line read as
    -- attributable to them the owners'; else unsaid), or at a company whose year gives the two
    -- within 2% (240's gold.minority_shares, 246's rule). A figure printed with no scale named is
    -- read at the power of 1,000 nearest gold's (as gold reads one only where its size checks out,
    -- 165: Magna's "Sales 10,391" is 10,391 million)
    release_quarter_gold AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, g.source_tag,
               g.value_source, g.unit
        FROM gold.quarterly_financials g
        WHERE g.company_id = ANY(p_company_ids)
          AND g.metric IN ('revenue', 'operating_income', 'net_income')
          AND g.company_id IN (SELECT k.company_id  -- 253 (header, 2)
                               FROM gold.release_owners(p_company_ids) k)
    ),
    -- a release witnesses a quarter as it ties to its own year or year-to-date ending with the
    -- quarter (the longest it prints) against gold's quarters over the same months: 'year' where
    -- the two agree within 0.5% (QIAGEN's Q4 2016, Costamare's Q2 2025); 'months_before' where they
    -- differ but the release's months before the quarter are gold's within 0.5% (the year changed
    -- after the release, as 244 reads a release's year: named as info within 244's 2% of those
    -- months, Gogoro's audited years); none where neither (the release was restated later or is
    -- on another basis, and gold is consistent on its own: ICON's 6-K/A, Teekay Tankers',
    -- Atlassian's IFRS releases). A release printing no such figure witnesses as it is ('quarter')
    release_quarter_pairs AS MATERIALIZED (
        SELECT g.company_id, g.metric, g.period_start, g.period_end, g.value, g.source_tag,
               CASE WHEN split_part(g.source_tag, ':', 2) = 'ProfitLoss' THEN 'total'
                    WHEN split_part(g.source_tag, ':', 2)
                         IN ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent',
                             'NetIncomeLossAvailableToCommonStockholdersBasic') THEN 'owners'
               END AS basis,
               CASE WHEN f.attributable THEN 'owners' END AS printed_basis,
               CASE WHEN f.scale_named OR f.value = 0 OR g.value = 0 THEN f.value
                    ELSE f.value * power(1000::numeric, least(3, greatest(0,
                             round(log(1000::numeric, abs(g.value / f.value))))))
               END AS printed, f.scale, r.accession_no, r.form, r.filed,
               f.section_key || '/' || f.table_no || '/' || f.row_no AS printed_at,
               y.long_printed, y.long_scale, y.gold_long
        FROM release_quarter_gold g
        JOIN gold.release_owners(p_company_ids) k ON k.company_id = g.company_id  -- 253
        JOIN silver.release_reads r ON r.accession_no = k.accession_no
        JOIN silver.release_figures f ON f.accession_no = r.accession_no
         AND f.metric = g.metric AND f.months = 3
         AND abs(f.period_end - g.period_end) <= 7 AND abs(f.period_start - g.period_start) <= 7
        LEFT JOIN LATERAL (
            SELECT CASE WHEN l.scale_named OR l.value = 0 OR s.total = 0 THEN l.value
                        ELSE l.value * power(1000::numeric, least(3, greatest(0,
                                 round(log(1000::numeric, abs(s.total / l.value))))))
                   END AS long_printed, l.scale AS long_scale, s.total AS gold_long
            FROM silver.release_figures l
            CROSS JOIN LATERAL (
                SELECT sum(q.value) AS total, count(*) AS n FROM release_quarter_gold q
                WHERE q.company_id = g.company_id AND q.metric = g.metric
                  AND q.period_start >= l.period_start - 7 AND q.period_end <= g.period_end + 7
            ) s
            WHERE l.accession_no = r.accession_no AND l.metric = g.metric
              AND l.months IN (6, 9, 12) AND abs(l.period_end - g.period_end) <= 7
              AND s.n = l.months / 3 AND l.currency IS NOT DISTINCT FROM f.currency
            ORDER BY l.months DESC LIMIT 1
        ) y ON true
        WHERE g.value_source = 'derived'
          AND (f.currency = g.unit OR f.currency IS NULL
               OR (f.currency = '$'
                   AND g.unit IN ('USD', 'CAD', 'AUD', 'NZD', 'HKD', 'SGD', 'TWD')))
    ),
    release_quarter_shares AS MATERIALIZED (
        SELECT m.* FROM gold.minority_shares(ARRAY(
                   SELECT DISTINCT p.company_id FROM release_quarter_pairs p
                   WHERE p.metric = 'net_income'
                     AND p.basis IS DISTINCT FROM p.printed_basis)) m
        WHERE m.kind = 'equity' OR m.period_end - m.period_start BETWEEN 350 AND 380
    ),
    -- named where no release printing the quarter agrees within 2% (or one unit of its table's
    -- scale: a release rounds); the earliest release's factor (gold's over the printed)
    release_quarter AS (
        SELECT DISTINCT ON (x.company_id, x.metric, x.period_end) x.*,
               x.value / x.printed AS factor
        FROM (
            SELECT p.*, bool_or(p.agrees) OVER w AS any_agrees, count(*) OVER w AS printed_in
            FROM (
                SELECT p.*,
                       abs(p.value - p.printed)
                           <= greatest(0.02 * abs(p.printed), coalesce(p.scale, 0)) AS agrees
                FROM (
                    SELECT p.*,
                           CASE WHEN p.long_printed IS NULL THEN 'quarter'
                                WHEN abs(p.gold_long - p.long_printed)
                                     <= greatest(0.005 * abs(p.gold_long),
                                                 coalesce(p.long_scale, 0))
                                THEN 'year'
                                WHEN abs((p.gold_long - p.value) - (p.long_printed - p.printed))
                                     <= greatest(0.005 * abs(p.gold_long - p.value),
                                                 coalesce(p.long_scale, 0))
                                THEN 'months_before'
                           END AS witness,
                           p.long_printed IS NOT NULL
                               AND abs(p.gold_long - p.long_printed)
                                   <= 0.02 * abs(p.gold_long - p.value) AS within_244
                    FROM release_quarter_pairs p
                ) p
                WHERE p.witness IS NOT NULL
                  AND (p.metric <> 'net_income' OR p.basis = p.printed_basis
                   OR NOT coalesce(
                       EXISTS (SELECT 1 FROM release_quarter_shares n
                               WHERE n.company_id = p.company_id AND n.kind = 'net_income'
                                 AND p.period_end BETWEEN n.period_start AND n.period_end + 7
                                 AND n.share > 0.02)
                       OR (NOT EXISTS (SELECT 1 FROM release_quarter_shares n
                                       WHERE n.company_id = p.company_id
                                         AND n.kind = 'net_income'
                                         AND p.period_end
                                             BETWEEN n.period_start AND n.period_end + 7)
                           AND (SELECT n.share > 0.02 FROM release_quarter_shares n
                                WHERE n.company_id = p.company_id AND n.kind = 'equity'
                                  AND n.period_end BETWEEN p.period_end AND p.period_end + 380
                                ORDER BY n.period_end LIMIT 1)), false))
            ) p
            WINDOW w AS (PARTITION BY p.company_id, p.metric, p.period_end)
        ) x
        WHERE NOT x.any_agrees AND x.printed <> 0
        ORDER BY x.company_id, x.metric, x.period_end, x.filed, x.accession_no
    ),
    -- 251 (header, 1): a quarter a later filing restated by a factor of 1,000 or 1,000,000 (to
    -- within 0.1%, the same sign) that sits that way off the company's other quarters of the
    -- metric within three years: their median 100 to 10,000 times it (100,000 to 10,000,000), or
    -- it as many times their median. Gold serves the later filing's scale slip (Glen Burnie's
    -- 2012 and 2013 quarters at a thousandth: net income 730 for 730,000), a run of them included,
    -- which 191's rule (two agreeing neighbours) never names
    scale_restated AS MATERIALIZED (
        SELECT r.company_id, r.metric, r.period_start, r.period_end, r.accession_no, m.vs_median
        FROM (
            SELECT r.*, CASE WHEN abs(r.factor * 1000 - 1) <= 0.001 THEN 1000
                             WHEN abs(r.factor * 1000000 - 1) <= 0.001 THEN 1000000
                             WHEN abs(r.factor / 1000 - 1) <= 0.001 THEN 0.001
                             WHEN abs(r.factor / 1000000 - 1) <= 0.001 THEN 0.000001
                        END AS original_scale
            FROM restated r
        ) r
        CROSS JOIN LATERAL (
            SELECT abs(g.value) / percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(n.value))
                       AS vs_median
            FROM gold.quarterly_financials g
            JOIN gold.quarterly_financials n
              ON n.company_id = g.company_id AND n.metric = g.metric
             AND n.period_end BETWEEN g.period_end - 1100 AND g.period_end + 1100
             AND n.period_end <> g.period_end AND n.value <> 0
            WHERE g.company_id = r.company_id AND g.metric = r.metric
              AND g.period_end = r.period_end AND g.value <> 0
            GROUP BY g.value
        ) m
        WHERE r.original_scale IS NOT NULL
          -- the first filing's figure sits within 10 times the median, gold's 100 times off it
          AND m.vs_median * r.original_scale BETWEEN 0.1 AND 10
    ),
    -- 251 (header, 7): a quarter of operating income or gross profit a later filing restated
    -- to the other sign at its size (gold's over the first filing's -1, to within 0.5%) whose
    -- served sign the quarter's own figures deny: pretax income (else net income) of the other
    -- sign (operating income), revenue less cost of revenue of the other sign (gross profit).
    -- 245 judges neither (no one figure of a filing witnesses their sign), so gold reads a later
    -- filing's slip:
    -- Axsome's 10-Ks give 2015-2017's quarters' total operating expenses as operating income
    -- (Q1 2015 1,933,123 beside net income of -2,140,134; its 10-Qs -1,933,123)
    sign_restated AS MATERIALIZED (
        SELECT r.company_id, r.metric, r.period_end
        FROM restated r
        WHERE r.metric IN ('operating_income', 'gross_profit') AND abs(r.factor + 1) <= 0.005
          AND CASE WHEN r.metric = 'operating_income'
                   THEN r.served * coalesce(
                            (SELECT p.value FROM gold.quarterly_financials p
                             WHERE p.company_id = r.company_id AND p.metric = 'pretax_income'
                               AND p.period_start = r.period_start
                               AND p.period_end = r.period_end),
                            (SELECT p.value FROM gold.quarterly_financials p
                             WHERE p.company_id = r.company_id AND p.metric = 'net_income'
                               AND p.period_start = r.period_start
                               AND p.period_end = r.period_end)) < 0
                   ELSE (SELECT r.served * (v.value - c.value) < 0
                         FROM gold.quarterly_financials v
                         JOIN gold.quarterly_financials c
                           ON c.company_id = v.company_id AND c.metric = 'cost_of_revenue'
                          AND c.period_start = v.period_start AND c.period_end = v.period_end
                         WHERE v.company_id = r.company_id AND v.metric = 'revenue'
                           AND v.period_start = r.period_start AND v.period_end = r.period_end)
              END
    ),
    -- 251 (header, 2): a derived quarter of the metric made from the filing that gave such a
    -- quarter (its source_accessions), an earlier quarter of its year (within 280 days before its
    -- start), that sits more than 1.5 times off (either way) the median of its own quarters within
    -- three years: it subtracted the slip (BK Technologies' Q2 2023 capex, 917,408: H1's 918,000
    -- less Q1's 592; H.B. Fuller's Q4 of fiscal 2013, the year less nine months its 10-Q gave in
    -- thousands)
    scale_absorbed AS MATERIALIZED (
        SELECT DISTINCT ON (d.company_id, d.metric, d.period_end)
               d.company_id, d.metric, d.period_end, d.accession_no, s.period_end AS slipped,
               m.vs_median
        FROM gold.quarterly_financials d
        JOIN scale_restated s ON s.company_id = d.company_id AND s.metric = d.metric
         AND s.period_end < d.period_start AND s.period_end >= d.period_start - 280
         AND s.accession_no = ANY(d.source_accessions)
        CROSS JOIN LATERAL (
            SELECT abs(d.value) / percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(n.value))
                       AS vs_median
            FROM gold.quarterly_financials n
            WHERE n.company_id = d.company_id AND n.metric = d.metric
              AND n.period_end BETWEEN d.period_end - 1100 AND d.period_end + 1100
              AND n.period_end <> d.period_end AND n.value <> 0
        ) m
        WHERE d.company_id = ANY(p_company_ids) AND d.value_source = 'derived'
          AND d.value <> 0 AND (m.vs_median > 1.5 OR m.vs_median < 1 / 1.5)
        ORDER BY d.company_id, d.metric, d.period_end, s.period_end DESC
    ),
    findings AS (
        SELECT company_id, 'impossible_value' AS check_name, metric, period_end,
               'error' AS severity, jsonb_build_object('rule', 'negative',
                                                       'accession_no', accession_no) AS detail
        FROM q
        WHERE value < 0 AND metric IN (
            'revenue', 'total_assets', 'current_assets', 'total_liabilities',
            'current_liabilities', 'cash', 'short_term_investments', 'inventory',
            'receivables', 'shares_outstanding', 'weighted_shares_basic',
            'weighted_shares_diluted', 'long_term_debt', 'long_term_debt_current')
        UNION ALL
        SELECT company_id, 'impossible_value', r.metric, period_end, 'error',
               jsonb_build_object('rule', r.rule)
        FROM pairs
        CROSS JOIN LATERAL (VALUES
            ('current_assets', 'current_assets > total_assets', current_assets > total_assets),
            ('current_liabilities', 'current_liabilities > total_liabilities',
             current_liabilities > total_liabilities),
            ('gross_profit', 'gross_profit > revenue', revenue > 0 AND gross_profit > revenue),
            -- 191 (header, 1): EPS times the quarter's count is net income to within 5%, but of
            -- the other sign: a loss per share tagged as a profit (DarioHealth's Q3 2026: 0.73 on
            -- a net loss of 8,849,000 and 12,060,332 shares) or the reverse. Not under 10 cents,
            -- where rounding to the cent moves the product more than that.
            ('eps_basic', 'sign',
             eps_basic * net_income < 0 AND abs(eps_basic) >= 0.1 AND shares_basic > 0
             AND abs(eps_basic * shares_basic / net_income) BETWEEN 0.95 AND 1.05),
            ('eps_diluted', 'sign',
             eps_diluted * net_income < 0 AND abs(eps_diluted) >= 0.1 AND shares_diluted > 0
             AND abs(eps_diluted * shares_diluted / net_income) BETWEEN 0.95 AND 1.05),
            -- 195: EPS a scale apart from net income over the share count: EPS times the
            -- quarter's weighted count, or times the shares outstanding its own filing gives for
            -- the date, is 1,000 or 1,000,000 times net income (to within 10%). One of the three
            -- is a scale slip: BridgeBio Oncology's Q2 2026 10-Q prints a loss per share of
            -- 705.20 on a net loss of 56,454 thousand and 80,054 thousand shares. 251 (header,
            -- 5): or a thousandth or a millionth of it, the count tagged in thousands where
            -- 176's share_scales can't scale it (Park Aerospace's 10-K for fiscal 2024: Q3 of
            -- fiscal 2023 20,471 shares beside net income of 2,230,000 and 0.11)
            ('eps_basic', 'scale',
             (SELECT bool_or(abs(x) BETWEEN 900 AND 1100 OR abs(x) BETWEEN 900000 AND 1100000
                           OR abs(x) BETWEEN 0.0009 AND 0.0011
                           OR abs(x) BETWEEN 0.0000009 AND 0.0000011)
              FROM (VALUES (eps_basic * shares_basic / nullif(net_income, 0)),
                           (CASE WHEN eps_basic_accession = shares_outstanding_accession
                                 THEN eps_basic * shares_outstanding / nullif(net_income, 0)
                            END)) v(x))),
            ('eps_diluted', 'scale',
             (SELECT bool_or(abs(x) BETWEEN 900 AND 1100 OR abs(x) BETWEEN 900000 AND 1100000
                           OR abs(x) BETWEEN 0.0009 AND 0.0011
                           OR abs(x) BETWEEN 0.0000009 AND 0.0000011)
              FROM (VALUES (eps_diluted * shares_diluted / nullif(net_income, 0)),
                           (CASE WHEN eps_diluted_accession = shares_outstanding_accession
                                 THEN eps_diluted * shares_outstanding / nullif(net_income, 0)
                            END)) v(x))),
            -- 191 (header, 2): debt can't be more than every liability of the date
            ('long_term_debt', 'debt > total_liabilities',
             total_liabilities > 0
             AND coalesce(long_term_debt, 0) + coalesce(long_term_debt_current, 0)
                 > total_liabilities * 1.01)
        ) r(metric, rule, failed)
        WHERE r.failed
        UNION ALL
        -- 251 (header, 4): EPS above net income over the quarter's weighted count by more than 10%
        -- of that and 5 cents, all three as one filing gives them: what lowers EPS beside net
        -- income (preferred dividends, the two-class method) never raises it, so the filing tags
        -- another line as EPS or another figure as net income or the count. Business development
        -- companies that tag net investment income per share as EPS: Main Street's Q1 2026 0.93
        -- beside its net increase in net assets of 0.54 a share (net income 48,981,000 on
        -- 90,654,821 shares), Crescent Capital's 0.42 beside a loss of 15,513,000. A warning, rule
        -- 'eps_above'; factor is EPS over net income per share. Not where 191's sign rule or
        -- 195's scale rule (item 5 too) says why
        SELECT company_id, 'impossible_value', r.metric, period_end, 'warning',
               jsonb_build_object('rule', 'eps_above', 'accession_no', r.accession,
                                  'factor', round(r.eps / (net_income / r.shares), 4))
        FROM pairs
        CROSS JOIN LATERAL (VALUES
            ('eps_basic', eps_basic, shares_basic, eps_basic_accession, shares_basic_accession,
             'weighted_shares_basic'),
            ('eps_diluted', eps_diluted, shares_diluted, eps_diluted_accession,
             shares_diluted_accession, 'weighted_shares_diluted')
        ) r(metric, eps, shares, accession, shares_accession, shares_metric)
        WHERE r.shares > 0 AND net_income <> 0 AND r.eps IS NOT NULL
          -- the EPS's own filing gives net income and the count as gold serves them (within
          -- 0.5%): gold reads each tag from its latest filing, often three filings alike
          AND (SELECT bool_and(x.same) FROM (
                   SELECT r.accession = net_income_accession OR EXISTS (
                              SELECT 1 FROM silver.company_ciks k
                              JOIN silver.financial_facts f ON f.cik = k.cik
                              WHERE k.company_id = pairs.company_id
                                AND f.accession_no = r.accession AND f.metric = 'net_income'
                                AND f.period_end = pairs.period_end
                                AND abs(f.value - net_income) <= 0.005 * abs(net_income))
                   UNION ALL
                   SELECT r.accession = r.shares_accession OR EXISTS (
                              SELECT 1 FROM silver.company_ciks k
                              JOIN silver.financial_facts f ON f.cik = k.cik
                              WHERE k.company_id = pairs.company_id
                                AND f.accession_no = r.accession AND f.metric = r.shares_metric
                                AND f.period_end = pairs.period_end
                                AND abs(f.value - r.shares) <= 0.005 * r.shares)
               ) x(same))
          AND r.eps - net_income / r.shares
              >= greatest(0.05, 0.1 * abs(net_income / r.shares))
          AND NOT (r.eps * net_income < 0
                   AND abs(r.eps * r.shares / net_income) BETWEEN 0.95 AND 1.05)
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 900 AND 1100
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 900000 AND 1100000
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 0.0009 AND 0.0011
          AND abs(r.eps * r.shares / net_income) NOT BETWEEN 0.0000009 AND 0.0000011
        UNION ALL
        -- 251 (header, 6): operating income above revenue, both positive and from one filing:
        -- revenue less operating costs can't exceed revenue, so the figure gold reads as revenue
        -- is one of its parts (Triton's equipment trading revenues, 13,971,000 in Q2 2024 beside
        -- operating income of 152,030,000: its leasing revenues are custom-tagged), the operating
        -- income a loss tagged as a profit, or it counts gains a reader should know of (Clearway's
        -- Q2 2022 sale of its thermal business). A warning, rule 'operating_income > revenue';
        -- factor is operating income over revenue
        SELECT company_id, 'impossible_value', 'operating_income', period_end, 'warning',
               jsonb_build_object('rule', 'operating_income > revenue',
                                  'accession_no', operating_income_accession,
                                  'factor', round(operating_income / revenue, 4))
        FROM pairs
        WHERE revenue > 0 AND operating_income > revenue
          AND operating_income_accession = revenue_accession
        UNION ALL
        -- 194: cash with restricted cash below the cash it holds (by 1%). An error within one
        -- filing or at a scale (1,000 or 1,000,000 times: Zura Bio's 10-Qs tag the total in
        -- thousands beside cash in dollars), else a warning: the two from filings on different
        -- bases (the total from a later filing's comparative). Not an IFRS total, which may net
        -- bank overdrafts
        SELECT company_id, 'impossible_value', 'cash_and_restricted_cash', period_end,
               CASE WHEN cash_restricted_accession = cash_accession
                         OR cash / cash_restricted BETWEEN 900 AND 1100
                         OR cash / cash_restricted BETWEEN 900000 AND 1100000
                    THEN 'error' ELSE 'warning' END,
               jsonb_build_object('rule', 'cash > cash_and_restricted_cash',
                                  'accession_no', cash_restricted_accession,
                                  'cash_accession_no', cash_accession)
        FROM pairs
        WHERE cash_restricted > 0 AND cash > cash_restricted * 1.01
          AND cash_restricted_tag NOT LIKE 'ifrs-full:%'
        UNION ALL
        -- 203 (header, 2): basic and diluted EPS of one quarter from two filings, on two share
        -- bases: a later filing restated the quarter (a reverse split's comparative, a 10-Q/A) and tagged
        -- only one of them (PAVmed's Q3 2025: basic -8.81 from the Q3 2026 10-Q, diluted -0.29 from
        -- the quarter's own). A warning on the earlier filing's figure, rule 'basis'; factor is it
        -- over the other, other_accession_no the later filing.
        SELECT company_id, 'impossible_value',
               CASE WHEN basic_first THEN 'eps_basic' ELSE 'eps_diluted' END, period_end, 'warning',
               jsonb_build_object(
                   'rule', 'basis',
                   'accession_no', CASE WHEN basic_first THEN eps_basic_accession
                                        ELSE eps_diluted_accession END,
                   'other_accession_no', CASE WHEN basic_first THEN eps_diluted_accession
                                              ELSE eps_basic_accession END,
                   'factor', round(CASE WHEN basic_first THEN eps_basic / eps_diluted
                                        ELSE eps_diluted / eps_basic END, 4))
        FROM eps_pair
        WHERE two_bases
        UNION ALL
        -- 203 (header, 2): diluted EPS above basic by more than rounding (1.5 cents): anti-dilution
        -- (ASC 260) keeps diluted at or below basic, save where continuing operations and net
        -- income differ in sign (the control number). Info where one filing prints both (Etsy's
        -- Q2 2026 10-Q: -0.49 and -0.36, the filing's own), a warning from two filings (Optimum's
        -- Q1 2026: basic -6.10 from the 10-Q, diluted -4.57 from its 10-Q/A). Each one's filing,
        -- basic's as other_accession_no. Not where the basis rule says why.
        SELECT company_id, 'impossible_value', 'eps_diluted', period_end,
               CASE WHEN eps_basic_accession = eps_diluted_accession THEN 'info' ELSE 'warning' END,
               jsonb_build_object('rule', 'eps_diluted > eps_basic',
                                  'accession_no', eps_diluted_accession,
                                  'other_accession_no', eps_basic_accession)
        FROM eps_pair
        WHERE eps_diluted > eps_basic + 0.015 AND NOT two_bases
        UNION ALL
        -- 203 (header, 3): gross profit is revenue less cost of revenue: all three from one filing,
        -- more than 5% of revenue apart, gross profit within revenue (014's rule says the rest).
        -- A warning over 20% (LendingTree's segment profit tagged GrossProfit: 96M beside revenue
        -- 344M less cost of revenue 12M), else info (a cost of revenue before depreciation, or one
        -- of its parts). Rule 'gross_identity'; factor is gross profit over revenue less cost.
        SELECT company_id, 'impossible_value', 'gross_profit', period_end,
               CASE WHEN abs(revenue - cost_of_revenue - gross_profit) > 0.2 * revenue
                    THEN 'warning' ELSE 'info' END,
               jsonb_build_object('rule', 'gross_identity', 'accession_no', gross_profit_accession,
                                  'factor', round(gross_profit
                                                  / nullif(revenue - cost_of_revenue, 0), 4))
        FROM pairs
        WHERE revenue > 0 AND gross_profit <= revenue
          AND gross_profit_accession = revenue_accession
          AND cost_of_revenue_accession = revenue_accession
          AND abs(revenue - cost_of_revenue - gross_profit) > 0.05 * revenue
        UNION ALL
        SELECT company_id, 'overlapping_quarters', metric, period_end, 'error',
               jsonb_build_object('overlap_days', -gap, 'accession_no', accession_no)
        FROM runs
        WHERE gap < 0
        UNION ALL
        SELECT company_id, 'calendar_collision', metric, max(period_end), 'warning',
               jsonb_build_object('calendar_quarter', to_char(cq, 'YYYY"Q"Q'),
                                  'period_ends', array_agg(period_end ORDER BY period_end))
        FROM (SELECT r.*, gold.calendar_quarter(period_end) AS cq FROM runs r) c
        GROUP BY company_id, metric, cq
        HAVING count(*) > 1
        UNION ALL
        -- 072: a year whose own figure a later filing changed, or with a restated quarter, is
        -- info and says which (restated: year | quarter); otherwise a warning as before. 181: one
        -- per year end, the derived row's own first (v.pref)
        SELECT x.company_id, x.check_name, x.metric, x.period_end, x.severity, x.detail
        FROM (
        SELECT DISTINCT ON (d.company_id, d.metric, d.period_end)
               d.company_id, 'annual_sum' AS check_name, d.metric, d.period_end,
               CASE WHEN y.restated IS NOT NULL THEN 'info' ELSE 'warning' END AS severity,
               jsonb_build_object('deviation', round((v.value - a.value) / abs(a.value), 4),
                                  'annual_accession', a.accession_no,
                                  'quarter_accessions', v.source_accessions)
               || CASE WHEN y.restated IS NOT NULL
                       THEN jsonb_build_object('restated', y.restated) ELSE '{}'::jsonb END
                   AS detail
        FROM gold.derived_financials d
        JOIN annual a ON a.company_id = d.company_id AND a.metric = d.metric
                     AND a.period_end = d.period_end
                     AND abs(a.period_start - d.period_start) <= 7
        CROSS JOIN LATERAL (  -- 181: the derived row, and where it is a stated year its quarters
            SELECT d.value, d.source_accessions, 0 AS pref
            UNION ALL
            SELECT s.value, s.source_accessions, 1
            FROM quarter_sums s
            WHERE jsonb_array_length(d.inputs -> 'quarters') = 1
              AND s.company_id = d.company_id AND s.metric = d.metric
              AND abs(s.period_end - d.period_end) <= 7
        ) v
        CROSS JOIN LATERAL (
            SELECT CASE
                WHEN EXISTS (
                    SELECT 1 FROM (
                        SELECT f.filed,
                               CASE WHEN a.metric IN ('interest_expense', 'long_term_debt',
                                                      'long_term_debt_current')
                                    THEN abs(f.value) ELSE f.value END AS value
                        FROM silver.company_ciks k
                        JOIN silver.financial_facts f ON f.cik = k.cik
                        WHERE k.company_id = a.company_id AND f.tag = a.tag
                          AND f.unit = a.unit AND f.period_start = a.period_start
                          AND f.period_end = a.period_end
                        ORDER BY f.filed, f.accession_no
                        LIMIT 1) o
                    WHERE o.filed < a.filed AND o.value <> 0
                      AND abs(a.value - o.value) > 0.005 * abs(o.value)) THEN 'year'
                -- 247: or first filed under another of the metric's tags: the year as first
                -- filed as gold reads it (gold.best_facts' original_value)
                WHEN a.original_value <> 0
                     AND abs(a.value - a.original_value) > 0.005 * abs(a.original_value)
                    THEN 'year'
                WHEN EXISTS (SELECT 1 FROM restated r
                             WHERE r.company_id = d.company_id AND r.metric = d.metric
                               AND r.period_end > d.period_start
                               AND r.period_end <= d.period_end) THEN 'quarter'
                END AS restated
        ) y
        WHERE d.company_id = ANY(p_company_ids) AND d.span = 'ttm' AND d.value_source = 'ttm'
          AND a.value <> 0
          AND abs(v.value - a.value) > 0.01 * abs(a.value)
        ORDER BY d.company_id, d.metric, d.period_end, v.pref
        ) x
        UNION ALL
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('missing_from', period_start - gap + 1,
                                  'missing_to', period_start - 1)
        FROM runs r
        WHERE additive AND gap > 7
          -- 196: after four contiguous quarters, or after two or three (the quarter before the
          -- hole followed its own), unless the hole is the yearly one repeated_gap reports once
          AND (contiguous_before = 3
               OR (prev_gap BETWEEN 0 AND 7
                   AND NOT (contiguous_before = 2
                            AND EXISTS (SELECT 1 FROM repeated_gap g
                                        WHERE g.company_id = r.company_id
                                          AND g.metric = r.metric AND g.years >= 3))))
          -- 239: nor a hole that is a fiscal Q4 basis_gaps explains (its own finding, below)
          AND NOT EXISTS (SELECT 1 FROM basis_gaps g
                          WHERE g.company_id = r.company_id AND g.metric = r.metric
                            AND r.period_start - r.gap + 1 >= g.period_start - 7
                            AND r.period_start - 1 <= g.period_end + 7)
          -- 240: nor a hole that release net income figures left out (or the fiscal Q4 they
          -- leave underivable) span, from the first's start to the last's end (below)
          AND NOT (r.metric = 'net_income'
                   AND EXISTS (SELECT 1 FROM income_gaps g
                               WHERE g.company_id = r.company_id
                                 AND abs(g.missing_from - (r.period_start - r.gap + 1)) <= 7)
                   AND EXISTS (SELECT 1 FROM income_gaps g
                               WHERE g.company_id = r.company_id
                                 AND abs(g.missing_to - (r.period_start - 1)) <= 7))
          -- 245: nor a hole inside a period left out for its sign (named below)
          AND NOT EXISTS (SELECT 1 FROM sign_gaps g
                          WHERE g.company_id = r.company_id AND g.metric = r.metric
                            AND g.period_start <= r.period_start - r.gap + 1 + 7
                            AND g.period_end >= r.period_start - 1 - 7)
          -- 243: nor a hole that quarters of two measuring units' figures leave (below)
          AND NOT EXISTS (SELECT 1 FROM unit_gaps g
                          WHERE g.company_id = r.company_id AND g.metric = r.metric
                            AND r.period_start - r.gap + 1 >= g.period_start - 7
                            AND r.period_start - 1 <= g.period_end + 7)
        UNION ALL
        -- 239 (3): a fiscal Q4 gold leaves out because a release of the company's proves its nine
        -- months on another basis than the year: the quarter, the year's tag and the report gold
        -- would subtract from, the release, the nine months the release implies over those gold
        -- would subtract, and, where the metric's own release gives no year, the metric whose
        -- release table proved it (never values: 014's rule). 244: or its year changed after the
        -- release: year_change (gold.release_year_change) in place of the ratio
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_strip_nulls(jsonb_build_object(
                   'reason', 'release_basis', 'missing_from', period_start,
                   'missing_to', period_end, 'tag', tag, 'accession_no', release_accession,
                   'annual_accession', annual_accession, 'ratio', round(ratio, 4)::float8,
                   'year_change', round(change, 4)::float8))
               || CASE WHEN basis_metric <> metric
                       THEN jsonb_build_object('basis_metric', basis_metric)
                       ELSE '{}'::jsonb END
        FROM basis_gaps
        UNION ALL
        -- 240 (3): release net income left out, on another basis than the company's year: the
        -- period, the release, the months its figures there give, its line (the owners' share or
        -- a total), the year's tag and report, the evidence of non-controlling interests (which
        -- pair, their part; never values); or the quarter it leaves underivable, the longer
        -- figure's tag and report, its months and those it would have been less
        SELECT company_id, 'series_gap', 'net_income', missing_to, 'info',  -- 072: coverage
               jsonb_build_object('reason', 'release_net_income', 'missing_from', missing_from,
                                  'missing_to', missing_to, 'accession_no', accession_no,
                                  'line', CASE WHEN attributable THEN 'owners' ELSE 'total' END,
                                  'tag', tag, 'annual_accession', annual_accession,
                                  'evidence', kind, 'share', round(share, 4)::float8)
               || CASE WHEN of_months IS NULL THEN jsonb_build_object('months', to_jsonb(months))
                       ELSE jsonb_build_object('derived', true, 'of_months', of_months,
                                               'less_months', months[1]) END
        FROM income_gaps
        UNION ALL
        -- 245 (2): a period left out for its sign: each figure the filings give it has a twin of
        -- the other sign and its own filing's word against it, or comes from a filing that
        -- slipped the tag's sign for another period. The period, the latest filing and tag, how
        -- many figures, whether the period's own figures give both signs (never values)
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('reason', 'sign_slip',
                                  'missing_from', coalesce(period_start, period_end),
                                  'missing_to', period_end, 'accession_no', accession_no,
                                  'tag', tag, 'figures', figures, 'twinned', twinned)
        FROM sign_gaps
        UNION ALL
        -- 243 (3): a quarter left out because it would be made from filings in different
        -- measuring units (IAS 29): the quarter, its currency, the filing gold would cite and the
        -- others its figures come from (never values: 014's rule)
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('reason', 'measuring_unit', 'missing_from', period_start,
                                  'missing_to', period_end, 'currency', currency,
                                  'accession_no', accession_no,
                                  'quarter_accessions', to_jsonb(other_accessions))
        FROM unit_gaps
        UNION ALL
        -- 251 (header, 3): income tax whose sign the quarter's own arithmetic denies: pretax income
        -- less the tax misses net income by more than 0.5% where pretax income plus it gives it
        -- to within 1% of the tax (a slip ties exactly; discontinued operations or minority
        -- interests near twice the tax tie only roughly: Baxter's Q2 2022), the tax over 2% of
        -- pretax income. The filer tags the tax with the other sign in every filing, so 245's word
        -- (pretax less tax is net income) never acts: it chooses only between filings that give
        -- both signs (Eastern Co's Q3 2023 tax -984,289 in its one filing: pretax 4,046,248,
        -- net income 3,061,959; Avino's 2022-2025). Rule 'arithmetic'; never values
        SELECT t.company_id, 'sign_flip', 'income_tax', t.period_end, 'warning',
               jsonb_build_object('rule', 'arithmetic', 'accession_no', t.accession_no,
                                  'tag', t.source_tag)
        FROM gold.quarterly_financials t
        JOIN gold.quarterly_financials p
          ON p.company_id = t.company_id AND p.metric = 'pretax_income'
         AND p.period_start = t.period_start AND p.period_end = t.period_end
        JOIN gold.quarterly_financials n
          ON n.company_id = t.company_id AND n.metric = 'net_income'
         AND n.period_start = t.period_start AND n.period_end = t.period_end
        WHERE t.company_id = ANY(p_company_ids) AND t.metric = 'income_tax' AND t.value <> 0
          AND abs(t.value) > 0.02 * abs(p.value)
          AND abs(p.value + t.value - n.value)
              <= greatest(0.01 * abs(t.value), 0.0002 * greatest(abs(n.value), abs(p.value)))
          AND abs(p.value - t.value - n.value) > 0.005 * greatest(abs(n.value), abs(p.value))
        UNION ALL
        -- 050: a negative stock-based compensation quarter is a benefit as filed (forfeitures
        -- reversing earlier expense, liability awards remeasured), not a slip, unless another filing
        -- reports the same quarter positive: info, rule 'benefit'
        -- 226: and any other line that can't be negative read negative, not only one between two
        -- of the other sign (Southwest's first quarter of 2008 buybacks, -54M between quarters of
        -- none), rule 'negative'; noninterest expense too
        SELECT company_id, 'sign_flip', metric, period_end, s.severity,
               jsonb_build_object('accession_no', accession_no)
               || CASE WHEN s.severity = 'info' THEN '{"rule": "benefit"}'::jsonb
                       WHEN NOT s.flanked THEN '{"rule": "negative"}'::jsonb
                       ELSE '{}'::jsonb END
        FROM q
        CROSS JOIN LATERAL (
            SELECT CASE WHEN q.metric = 'stock_based_compensation' AND q.value < 0
                             AND NOT EXISTS (
                                 SELECT 1 FROM silver.company_ciks k
                                 JOIN silver.financial_facts f ON f.cik = k.cik
                                 WHERE k.company_id = q.company_id
                                   AND f.metric = 'stock_based_compensation'
                                   AND f.period_end = q.period_end
                                   AND f.period_start = q.period_start AND f.value > 0)
                        THEN 'info' ELSE 'warning' END AS severity,
                   coalesce(q.value <> 0 AND q.prev_value <> 0 AND q.next_value <> 0
                            AND sign(q.value) <> sign(q.prev_value)
                            AND sign(q.prev_value) = sign(q.next_value), false) AS flanked
        ) s
        WHERE metric IN ('cost_of_revenue', 'research_and_development', 'sga',
                         'interest_expense', 'capex', 'depreciation_amortization',
                         'stock_based_compensation', 'dividends_paid', 'share_buybacks',
                         'noninterest_expense')  -- 226
          -- 226: D&A net of accretion can be negative (a bank's accretion above its depreciation)
          AND (s.flanked
               OR (value < 0 AND metric <> 'stock_based_compensation'
                   AND source_tag IS DISTINCT FROM
                       'us-gaap:DepreciationAmortizationAndAccretionNet'))
        UNION ALL
        -- 072: a spike on a line that swings by nature (cash flow subtotals, the change in cash,
        -- buybacks, dividends, income tax) is info, rule 'lumpy'; the test is 041's
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('vs_neighbours',
                                  round(value / greatest(abs(prev_value), abs(next_value)), 1),
                                  'accession_no', accession_no)
               || CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow',
                                       'change_in_cash', 'share_buybacks', 'dividends_paid',
                                       'income_tax')
                       THEN '{"rule": "lumpy"}'::jsonb ELSE '{}'::jsonb END
        FROM q
        WHERE prev_value <> 0 AND next_value <> 0 AND sign(prev_value) = sign(next_value)
          AND greatest(abs(prev_value), abs(next_value))
              <= 2 * least(abs(prev_value), abs(next_value))
          AND abs(value) >= 10 * greatest(abs(prev_value), abs(next_value))
        UNION ALL
        -- 191 (header, 3): the other way, a quarter a thousandth (or a millionth) of the two
        -- around it to within 10%: a scale slip, not a one-off (Digital Realty's shares
        -- outstanding at 2024-12-31: 336,637 between 331,347,000 and 336,743,000). Rule 'scale';
        -- vs_neighbours is the quarter over the smaller neighbour.
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('vs_neighbours',
                                  round(value / least(abs(prev_value), abs(next_value)), 7),
                                  'rule', 'scale', 'accession_no', accession_no)
        FROM q
        WHERE prev_value <> 0 AND next_value <> 0 AND value <> 0
          AND sign(prev_value) = sign(next_value)
          AND greatest(abs(prev_value), abs(next_value))
              <= 2 * least(abs(prev_value), abs(next_value))
          AND (least(abs(prev_value), abs(next_value)) / abs(value) BETWEEN 900 AND 1100
               OR least(abs(prev_value), abs(next_value)) / abs(value) BETWEEN 900000 AND 1100000)
        UNION ALL
        -- 203 (header, 1): the newest quarter (none after it) a thousandth or a millionth of the
        -- two before it, or 1,000 or 1,000,000 times them, those two agreeing within 2x: the same slip
        -- with one side to compare (Guided Therapeutics' shares outstanding at 2026-09-30: 98,188
        -- after 96,537,000 and 96,508,000). Up, it may be the two before that slipped. Rule
        -- 'scale', side 'before'; vs_neighbours is the quarter over the one before it.
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('vs_neighbours', round(value / prev_value, 7),
                                  'rule', 'scale', 'side', 'before', 'accession_no', accession_no)
        FROM q
        WHERE next_value IS NULL AND value <> 0 AND prev_value <> 0 AND prev2_value <> 0
          AND sign(prev_value) = sign(prev2_value)
          AND greatest(abs(prev_value), abs(prev2_value))
              <= 2 * least(abs(prev_value), abs(prev2_value))
          AND (least(abs(prev_value), abs(prev2_value)) / abs(value) BETWEEN 900 AND 1100
               OR least(abs(prev_value), abs(prev2_value)) / abs(value) BETWEEN 900000 AND 1100000
               OR abs(value) / greatest(abs(prev_value), abs(prev2_value)) BETWEEN 900 AND 1100
               OR abs(value) / greatest(abs(prev_value), abs(prev2_value))
                  BETWEEN 900000 AND 1100000)
        UNION ALL
        -- restatement: the period's first filing (same tag, unit, dates) said something else
        -- 251 (header, 1): a warning where it is a scale slip the series shows (scale_restated),
        -- rule 'scale', vs_median the quarter over its neighbours' median; (header, 7) or a sign
        -- slip the quarter's own figures deny (sign_restated), rule 'sign'; info otherwise
        SELECT restated.company_id, 'restatement', restated.metric, restated.period_end,
               CASE WHEN s.company_id IS NULL AND z.company_id IS NULL THEN 'info'
                    ELSE 'warning' END,  -- 072, 251
               jsonb_build_object('original_accession', original_accession,
                                  'original_filed', original_filed,
                                  'restated_accession', restated.accession_no,
                                  'restated_filed', filed,
                                  'change', change)
               || CASE WHEN s.company_id IS NOT NULL
                       THEN jsonb_build_object('rule', 'scale',
                                               'vs_median', round(s.vs_median::numeric, 7))
                       WHEN z.company_id IS NOT NULL THEN '{"rule": "sign"}'::jsonb
                       ELSE '{}'::jsonb
                  END
               -- 243: restated into a later measuring unit (IAS 29): the currency
               || coalesce((SELECT jsonb_build_object('measuring_unit', u.currency)
                            FROM gold.measuring_units u
                            WHERE u.currency = split_part(restated.unit, '/', 1)
                              AND restated.filed >= u.applies_from), '{}'::jsonb)
        FROM restated
        LEFT JOIN scale_restated s ON s.company_id = restated.company_id
         AND s.metric = restated.metric AND s.period_end = restated.period_end
        LEFT JOIN sign_restated z ON z.company_id = restated.company_id
         AND z.metric = restated.metric AND z.period_end = restated.period_end
        UNION ALL
        -- 251 (header, 2): a derived quarter that subtracted a scale slip: rule 'scale', side
        -- 'absorbed', the slipped quarter's end and vs_median (never values); info on the lines
        -- that swing by nature, as the outliers'
        SELECT company_id, 'outlier', metric, period_end,
               CASE WHEN metric IN ('financing_cash_flow', 'investing_cash_flow', 'change_in_cash',
                                    'share_buybacks', 'dividends_paid', 'income_tax')
                    THEN 'info' ELSE 'warning' END,
               jsonb_build_object('rule', 'scale', 'side', 'absorbed', 'slipped', slipped,
                                  'vs_median', round(vs_median::numeric, 4),
                                  'accession_no', accession_no)
        FROM scale_absorbed
        UNION ALL
        SELECT company_id, 'mistagged_fact', metric, period_end, 'info',  -- 072: kept out
               jsonb_build_object('rule', 'period_after_filing', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'tag', tag, 'periods', periods)
        FROM mistagged
        UNION ALL
        SELECT company_id, 'mistagged_fact', metric, period_end, 'info',  -- 072: kept out
               jsonb_build_object('rule', 'debt_above_liabilities', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'tag', tag)
        FROM debt_scale
        UNION ALL
        SELECT company_id, 'mistagged_fact', 'long_term_debt_current', period_end, 'info',
               jsonb_build_object('rule', 'debt_parts_scale', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'factor', factor)
        FROM parts_scale
        UNION ALL
        SELECT company_id, 'mistagged_fact', 'cet1_ratio', period_end, 'info',  -- 193: kept out
               jsonb_build_object('rule', 'regulatory_threshold', 'filed', filed, 'form', form,
                                  'accession_no', accession_no, 'tag', tag)
        FROM cet1_threshold
        UNION ALL
        SELECT company_id, 'series_gap', metric, period_end, 'info',  -- 072: coverage
               jsonb_build_object('missing_from', period_start - gap + 1,
                                  'missing_to', period_start - 1, 'repeated', years)
        FROM repeated_gap
        WHERE years >= 3
        UNION ALL
        SELECT company_id, 'net_debt_gap', 'net_debt', period_end, 'info',  -- 072: coverage
               jsonb_build_object('investments_end', investments_end)
        FROM net_debt_gap
        UNION ALL
        -- 072: the tags, the factor (the other tag's figure over gold's) and the filing; never the
        -- values (014's rule for detail)
        SELECT company_id, 'tag_disagreement', metric, period_end, 'warning',
               jsonb_build_object('rule', rule, 'tag', tag, 'other_tag', other_tag,
                                  'factor', round(factor, 6)::float8, 'accession_no', accession_no,
                                  'form', form, 'filed', filed, 'period_start', period_start)
        FROM disagree
        UNION ALL
        -- 074: the filing's own statement prints, unambiguously, another figure than the one gold
        -- holds and the filing states (ops.statement_comparisons: own, clear). The line, the
        -- factor (gold's over the printed), the filing; never the values (014's rule).
        SELECT company_id, 'statement_mismatch',
               CASE WHEN line = 'liabilities_and_equity' THEN 'total_assets' ELSE line END,
               gold_end, 'warning',
               jsonb_build_object('rule', rule, 'line', line,
                                  'factor', round(gold / printed, 6)::float8,
                                  'accession_no', accession_no, 'form', form, 'filed', filed)
        FROM stmt
        WHERE NOT agree AND own AND clear AND printed <> 0
        UNION ALL
        -- 167: the filing's inline XBRL prints, at the fact's own line, a number the fact doesn't
        -- equal (to the printed precision). The tag, the factor (the fact over the printed), the
        -- filing and the section; never the values (014's rule).
        SELECT company_id, 'printed_mismatch', metric, period_end, 'warning',
               jsonb_build_object('tag', tag, 'factor', round(factor, 6)::float8,
                                  'accession_no', accession_no, 'form', form, 'filed', filed,
                                  'section_key', section_key, 'period_start', period_start,
                                  'facts', facts)
        FROM misprinted
        UNION ALL
        -- 248: a derived quarter its company's results release prints as another figure. The
        -- tag, the factor (gold's over the printed) and its change, the release and the table it
        -- prints the quarter in (section/table/row: a reader's misread shows there), the witness;
        -- never the values. Info where the release's months before the quarter are gold's and its
        -- year changed after it within 244's margin (gold serves the audited year by design)
        SELECT company_id, 'release_quarter', metric, period_end,
               CASE WHEN witness = 'months_before' AND within_244 THEN 'info' ELSE 'warning' END,
               jsonb_build_object('tag', source_tag, 'factor', round(factor, 6)::float8,
                                  'witness', witness,
                                  'deviation', round(factor - 1, 4)::float8,
                                  'accession_no', accession_no, 'form', form, 'filed', filed,
                                  'printed_at', printed_at,
                                  'period_start', period_start, 'releases', printed_in)
        FROM release_quarter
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

    -- 072: and the gold figures checked (quarters, TTM and computed), for findings per 1,000
    -- 074: and the confidence mark's inputs (gold.company_confidence): statement lines compared
    -- and agreeing, the core figures at the latest period, what kind of entity it is
    INSERT INTO ops.quality_companies (company_id, run_id, checked_at, errors, warnings, figures,
                                       statements_checked, statements_agreed,
                                       statements_differ_at, core_figures, entity)
    SELECT c.company_id, run, now(),
           count(f.*) FILTER (WHERE f.severity = 'error'),
           count(f.*) FILTER (WHERE f.severity = 'warning'),
           (SELECT count(*) FROM gold.quarterly_financials g WHERE g.company_id = c.company_id)
           + (SELECT count(*) FROM gold.derived_financials g WHERE g.company_id = c.company_id),
           s.checked, s.agreed,
           max(f.period_end) FILTER (WHERE f.check_name = 'statement_mismatch'),
           ops.core_figures(c.company_id),
           ops.entity_kind(c.company_id, c.sic)
    FROM silver.companies c
    CROSS JOIN LATERAL (
        SELECT count(*) FILTER (WHERE x.agree OR (x.own AND x.clear)) AS checked,
               count(*) FILTER (WHERE x.agree) AS agreed
        FROM ops.statement_comparisons(ARRAY[c.company_id]) x
    ) s
    LEFT JOIN ops.quality_findings f ON f.company_id = c.company_id
    WHERE c.company_id = ANY(p_company_ids)
    GROUP BY c.company_id, c.sic, s.checked, s.agreed
    ON CONFLICT (company_id) DO UPDATE SET run_id = EXCLUDED.run_id,
        checked_at = EXCLUDED.checked_at, errors = EXCLUDED.errors,
        warnings = EXCLUDED.warnings, figures = EXCLUDED.figures,
        statements_checked = EXCLUDED.statements_checked,
        statements_agreed = EXCLUDED.statements_agreed,
        statements_differ_at = EXCLUDED.statements_differ_at,
        core_figures = EXCLUDED.core_figures, entity = EXCLUDED.entity;

    RETURN n;
END
$$;

DROP FUNCTION gold.basis_breaks(gold.quarter_row[]);

COMMIT;
