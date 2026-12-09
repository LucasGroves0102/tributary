-- Backout of 241_q4_as_filed.sql (never a migration: README.md): gold.quarterly_rows back to
-- 239's body (a fiscal Q4 from three quarters the latest year less them, whatever filing changed
-- the year after them: GSK's Q4 2021 revenue 109M again, its release prints 9,527M). The version
-- stays 241 (db/CLAUDE.md: a backout leaves the versions), so the catch-up rebuilds nothing by
-- itself: list the companies built at 241 first, then run this, then rebuild them (facts-fetcher
-- --rebuild --ciks, their CIKs; or the financials-rebuild job), replay their history
-- (gold.rebuild_known of the same list) and re-check them (ops.check_financials):
--
--   SELECT company_id FROM ops.company_builds WHERE kind = 'gold' AND version = 241;
--
-- Same signature: no other image needed. Run it as the migration owner, the migrate login
-- `tributary` (SET ROLE as below): run as postgres, a function it re-creates would belong to
-- postgres, and the non-superuser migrate login could never replace it again. The guard below
-- refuses any login that doesn't own the functions, and any database where a newer backout hasn't
-- run yet (README.md, Order).
--
--   sudo -u postgres psql -d tributary -v ON_ERROR_STOP=1 -1 -c 'SET ROLE tributary' -f q4_as_filed_241.sql

BEGIN;
SET LOCAL lock_timeout = '10s';

-- guard (scripts/backout_guards.py writes it; db/backout/README.md, Order). It refuses, changing
-- nothing, unless every newer backout has run (newest first: company_tags_272.sql,
-- shell_history_265.sql, q4_recast_264.sql, copied_instants_263.sql, equity_basis_257.sql,
-- annual_per_share_256.sql, basis_breaks_255.sql, after_quarter_instants_254.sql,
-- release_owners_253.sql, check_rules_3_251.sql, release_quarter_248.sql,
-- versions_across_tags_247.sql, coverage_successors_250.sql, ifrs_bases_246.sql,
-- sign_slips_245.sql, release_year_change_244.sql, measuring_units_243.sql) and this one hasn't,
-- and unless the login owns the functions (the migrate login; header).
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
        ('gold.basis_breaks(gold.quarter_row[])', NULL),
        ('gold.best_facts(text[])', NULL),
        ('gold.best_facts(text[],date)', '9251c9491068dbd6dd5c52df2bb8bb5d'),
        ('gold.companies_for_ciks(text[])', '5f02b9f1e395d7f743635d0a399f8f6c'),
        ('gold.company_confidence(text,text,date)', '41c7e0fdee366021092db7988acda051'),
        ('gold.company_financials_at(text,date,text,text[])', '63de4900f9b4285f61d220d0141ceda7'),
        ('gold.derived_rows(text[],date,gold.quarter_row[])', 'e16d05dd899a3275ef9cc58102620a24'),
        ('gold.figure_facts(text,text,date)', '6789892e97611dd6c0260a25f695d7fc'),
        ('gold.filing_figures(text,text)', '51376508ac8a1a66d7e42cc92852346f'),
        ('gold.financial_rows(text[],date)', '341a1dec1ff52a3b51a05312c7e0de16'),
        ('gold.financials_at(date)', '9bdd938e555828de0b4eed294e0dad5d'),
        ('gold.input_values(jsonb)', '06de5fab08b2d846d578a006a9efc859'),
        ('gold.knowledge_facts(text)', '77bde9b91cee42391a816961876d855c'),
        ('gold.known_changed_from(text)', '61c37386d5747694eadbb421824e579f'),
        ('gold.latest_equity(text)', NULL),
        ('gold.latest_equity(text,date)', '1890ba1959496c3ea2c74996620e23c1'),
        ('gold.latest_period(text)', NULL),
        ('gold.latest_period(text,date)', 'a666140990b5da7e3a53846f08a39bf6'),
        ('gold.latest_reading(text,text,text,text,date)', NULL),
        ('gold.latest_reading(text,text,text,text,date,date)', '57d405f2fb1fd44c33a77abaa962cd08'),
        ('gold.latest_row(text,text,text)', NULL),
        ('gold.latest_row(text,text,text,date)', '78b74abf479901f860df8e016ef725fb'),
        ('gold.measuring_unit_companies(text[])', NULL),
        ('gold.minority_shares(text[],date)', '5cf4f8e92069f7c629fff3ff245a2317'),
        ('gold.not_applicable_metrics(text,text)', '31aa1cba6092282684aaf6b699539359'),
        ('gold.not_computed(text,text)', 'a1d6b45f36a10d029335de6f30893f96'),
        ('gold.not_meaningful(text,numeric,jsonb,numeric)', '472cb5abb2f6cb3ad0cbf64734468ee4'),
        ('gold.not_meaningful(text,numeric,jsonb,numeric,text)', '8a229e473bcb54c359796561d8fd2075'),
        ('gold.not_meaningful_for(text,text)', '11783b17a8285b739857e203ff81704e'),
        ('gold.per_share_originals(text,date)', '9316498f7d978e648a2c0c33e2779aae'),
        ('gold.quarterly_candidates(text[],date)', NULL),
        ('gold.quarterly_recent(text,date)', NULL),
        ('gold.quarterly_recent(text,date,date)', 'b7e20593a6dc7b936c9a138a15fb0951'),
        ('gold.quarterly_rows(text[],date)', '44e140a48f297005d5c32635ed566d6c'),
        ('gold.reading(text,text,text,date,date,numeric,jsonb,text,text,numeric,text,boolean)', '6a7f45b48ce2b53228f83bf5a1d63293'),
        ('gold.rebuild_known(text[])', '7c0e1472047486fb812194cfe5b5919b'),
        ('gold.refresh_derived_financials(text[])', '6e9debd1c4fec0936d3498b7a9e4c147'),
        ('gold.refresh_financials(text[])', 'b3f53c9f634d1d1383ec72d363982a61'),
        ('gold.refresh_known(text[])', '4e601c1d2eab3b6f283829ea2c4774fc'),
        ('gold.refresh_quarterly_financials(text[])', '4cf929c3db5e1b7830220b9b3574bfe2'),
        ('gold.release_basis_ratio(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)', '9d983daa6e440aa3d8ac1fa96f1698bc'),
        ('gold.release_owners(text[],date)', NULL),
        ('gold.release_year_change(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)', NULL),
        ('gold.release_years(text[],date)', '752926a5b5d2530860fe8b1b446420ff'),
        ('gold.replay_companies(text[],boolean)', 'a88eba6b35d5504daf597ad643fe35a0'),
        ('gold.replay_known(text,date)', '39c0339c527f6718a084b2bc4c656f29'),
        ('gold.restatements(text,date)', '7097e219996f52c772e678e98917ef29'),
        ('gold.screen_backlog()', '972441f449f03e3d8fa36a9748610e85'),
        ('gold.screen_company(text)', 'd0ab770fb304683145115aeb8dcee30d'),
        ('gold.screen_reading(text,text,text,text,date,boolean,numeric,text,boolean)', 'f110e0894f0dff22b6fb8fe0423313fe'),
        ('gold.share_scales(text[])', '219096518e7bde2301c78c953392503f'),
        ('gold.usable_facts(text[])', NULL),
        ('gold.usable_facts(text[],date)', '32036f83196a786af4579f688bc77360'),
        ('ops.check_financials(text[])', '29e2220a370f643b2f583c4e5d987924'),
        ('ops.company_backlog(text)', '1d6d5583356cff2d3a35413896f22ab7'),
        ('ops.company_rule_version(text)', 'c42c4ab6b3199df8659901cfcff470c4'),
        ('ops.coverage_found()', '4132b47d31f4cdcd4a1fa2fe57a0b805'),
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
                'changed.', w.fn, 'company_tags_272.sql, shell_history_265.sql, q4_recast_264.sql, copied_instants_263.sql, equity_basis_257.sql, annual_per_share_256.sql, basis_breaks_255.sql, after_quarter_instants_254.sql, release_owners_253.sql, check_rules_3_251.sql, release_quarter_248.sql, versions_across_tags_247.sql, coverage_successors_250.sql, ifrs_bases_246.sql, sign_slips_245.sql, release_year_change_244.sql, measuring_units_243.sql');
        END IF;
    END LOOP;
END
$guard$;
-- end guard

-- 239's body (239_release_bases.sql) -------------------------------------------------------------
CREATE OR REPLACE FUNCTION gold.quarterly_rows(p_company_ids text[], p_as_of date DEFAULT NULL)
RETURNS SETOF gold.quarter_row
LANGUAGE sql STABLE AS $$
    WITH RECURSIVE best AS MATERIALIZED (
        SELECT * FROM gold.best_facts(p_company_ids, p_as_of)  -- 085
    ),
    -- 239 (2): each release table of the company's giving a metric's year and fourth quarter
    release_years AS MATERIALIZED (
        SELECT * FROM gold.release_years(p_company_ids, p_as_of)
    ),
    year_to_date AS (
        SELECT b.*,
               lag(value)        OVER w AS prev_value,
               lag(period_end)   OVER w AS prev_end,
               lag(accession_no) OVER w AS prev_accession,
               lag(ingested_at)  OVER w AS prev_ingested_at,
               lag(priority)     OVER w AS prev_priority,
               -- 172: a fiscal Q4 is the year less the nine months on the year's basis: as filed
               -- by the day the year was, where a later filing restated them (gold.best_facts)
               CASE WHEN period_type = 'annual' THEN lag(basis_value) OVER w END
                   AS prev_basis_value,
               CASE WHEN period_type = 'annual' THEN lag(basis_accession) OVER w END
                   AS prev_basis_accession,
               -- 221: the nine months as first filed where a later filing changed them, and the
               -- last day a filing gave them (the latest periodic report's)
               CASE WHEN period_type = 'annual' THEN lag(original_value) OVER w END
                   AS prev_original_value,
               CASE WHEN period_type = 'annual' THEN lag(filed) OVER w END AS prev_filed,
               -- 239: whether the year-to-date is a release's figure
               CASE WHEN period_type = 'annual' THEN lag(taxonomy) OVER w END AS prev_taxonomy
        FROM best b
        WHERE period_type <> 'instant'
        WINDOW w AS (PARTITION BY company_id, metric, period_start ORDER BY period_end)
    ),
    reported AS (
        SELECT company_id, metric, period_start, period_end, value, unit,
               'reported' AS value_source, taxonomy || ':' || tag AS source_tag, accession_no,
               form, filed, ARRAY[accession_no] AS source_accessions, ingested_at, priority
        FROM best
        -- instants are balance-sheet values; a flow metric tagged at an instant (UnitedHealth
        -- tags each dividend payment on its payment date) is not a quarter
        WHERE period_type = 'quarter' OR (period_type = 'instant' AND NOT additive)
    ),
    derived_all AS (
        SELECT company_id, metric, prev_end + 1 AS period_start, period_end,
               coalesce(y.value, t.value) - prior AS value, unit, 'derived' AS value_source,
               taxonomy || ':' || tag AS source_tag,
               coalesce(y.accession_no, t.accession_no) AS accession_no,  -- 239: named
               coalesce(y.form, t.form) AS form, coalesce(y.filed, t.filed) AS filed,
               ARRAY[prior_accession, coalesce(y.accession_no, t.accession_no)]
                   AS source_accessions,
               greatest(ingested_at, prev_ingested_at) AS ingested_at,
               greatest(priority, prev_priority) AS priority,
               -- 239: the year and the year-to-date subtracted, the latter's filing, and whether
               -- it is a release's figure
               coalesce(y.value, t.value) AS year_value, prior, prior_accession,
               coalesce(prev_taxonomy = 'release', false) AS release_ytd
        FROM year_to_date t
        CROSS JOIN LATERAL (  -- 172
            SELECT coalesce(prev_basis_value, prev_value) AS prior,
                   coalesce(prev_basis_accession, prev_accession) AS prior_accession,
                   -- a metric that can't be negative (221: named once, for both tests below)
                   metric IN ('revenue', 'cost_of_revenue', 'research_and_development', 'sga',
                              'capex', 'depreciation_amortization', 'stock_based_compensation',
                              'share_buybacks', 'dividends_paid',
                              'interest_expense',  -- since 043
                              'noninterest_expense') AS never_negative  -- 225
        ) p
        -- 221: a year a later filing changed (a restatement, a later annual report's comparative
        -- on a new basis, an 8-K recast), less nine months no filing changed: the year as filed
        -- by the last day a filing gave the nine months (none by then: as its first annual report
        -- gave it), so both are on one basis; of the filings giving that figure, the year's own
        -- annual report, then the first. Nine months a filing changed keep 172's rule. Becton
        -- Dickinson's FY2024 revenue: 20,178M in its FY2024 and FY2025 10-Ks, 16,820M in its
        -- FY2026 10-K; the nine months 14,741M, last given in August 2025: Q4 read 2,079M, now
        -- 5,437M. A 10-K/A whose year a later 10-Q's nine months confirm stands.
        LEFT JOIN LATERAL (
            SELECT (v.e->>1)::numeric AS value, v.e->>2 AS accession_no, v.e->>3 AS form,
                   (v.e->>4)::date AS filed
            FROM jsonb_array_elements(t.year_versions) WITH ORDINALITY v(e, i)
            WHERE t.period_type = 'annual'
              AND t.prev_original_value IS NULL AND t.prev_basis_value IS NULL
              -- no basis: a year filed as zero or as the latest figure with the other sign (one
              -- of the two filings slipped: Omnicom's 2008 capex, -212.2M in its 10-K of 2010,
              -- 212.2M in its 10-K/A), nor one that leaves a quarter that can't be negative
              -- negative where the latest year doesn't (a year filed without its stock-based
              -- compensation, 0, beside nine months of 222K)
              AND (v.e->>1)::numeric NOT IN (0, -t.value)
              AND NOT (p.never_negative AND (v.e->>1)::numeric - p.prior < 0
                       AND t.value - p.prior >= 0)
            ORDER BY CASE WHEN (v.e->>0)::date <= t.prev_filed THEN (v.e->>0)::date END
                         DESC NULLS LAST,
                     (v.e->>3) !~ '^(10-K|20-F|40-F)', v.i
            LIMIT 1
        ) y ON y.value <> t.value
        WHERE additive AND period_end - prev_end BETWEEN 80 AND 120
          -- a derived quarter of a metric that can't be negative came out negative: one of its
          -- two inputs is wrong (Cytek's 2024 10-K re-tagged 2022 Revenues as 2,963,000 against
          -- 164,036,000 everywhere else). Leave the quarter missing rather than publish it.
          AND NOT (coalesce(y.value, t.value) - prior < 0 AND never_negative)
          -- 225: nor from a period and its shorter one of opposite signs: one of them slipped
          -- (Southwest's 2009 capex: the year 585M in its 10-K of 2010, the nine months -471M in
          -- its 10-Qs: Q4 read 1,056M)
          -- (stock-based compensation can be a benefit for part of a year: 050; D&A net of
          -- accretion can be negative)
          AND NOT coalesce(never_negative AND metric <> 'stock_based_compensation'
                           AND tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
                           AND sign(coalesce(y.value, t.value)) * sign(prior) < 0, false)
    ),
    -- 239 (2): a fiscal Q4 whose nine months are a release's figure isn't the year less them
    -- where a release of the company's prints the metric's year and fourth quarter in one table,
    -- that year the one gold subtracts from (within 0.5%, at the table's scale) and the nine
    -- months it leaves more than 2% from those gold subtracts: the release proves them on another
    -- basis than the year (Equinox Gold's 40-F states 2025 for its continuing operations, 1,817.2M;
    -- its third quarter release's nine months, 1,721.4M, hold operations it sold since: Q4 read
    -- 95.8M, its release prints 681.4M). Nor is another metric's of that company-year whose nine
    -- months are the same release's and of which no release table gives a year and fourth
    -- quarter, nothing of its own to be tested by (Equinox's 2025 operating income read 127.8M,
    -- its 40-F prints 292.5M); one a table gives is tested by it alone (Jumia's 2023 net income
    -- stays). The metrics, company-years and releases: a small set
    basis_years AS MATERIALIZED (
        SELECT DISTINCT d.company_id, d.metric, d.period_end,
               d.prior_accession AS nine_accession
        FROM derived_all d
        WHERE d.release_ytd
          AND EXISTS (SELECT 1 FROM release_years r
                      WHERE r.company_id = d.company_id AND r.metric = d.metric
                        AND abs(r.quarter_end - d.period_end) <= 7
                        AND abs(r.year_end - d.period_end) <= 7
                        AND abs(gold.release_basis_ratio(d.year_value, d.prior, r.year_value,
                                                         r.year_scale, r.year_named,
                                                         r.quarter_value, r.quarter_scale,
                                                         r.quarter_named) - 1)
                            > 0.02)
    ),
    derived AS (
        SELECT d.company_id, d.metric, d.period_start, d.period_end, d.value, d.unit,
               d.value_source, d.source_tag, d.accession_no, d.form, d.filed,
               d.source_accessions, d.ingested_at, d.priority
        FROM derived_all d
        WHERE NOT EXISTS (  -- 239
            SELECT 1 FROM basis_years b
            WHERE b.company_id = d.company_id AND b.period_end = d.period_end
              AND b.nine_accession = d.prior_accession
              AND (b.metric = d.metric
                   OR NOT EXISTS (SELECT 1 FROM release_years r
                                  WHERE r.company_id = d.company_id AND r.metric = d.metric
                                    AND abs(r.quarter_end - d.period_end) <= 7
                                    AND abs(r.year_end - d.period_end) <= 7)))
    ),
    both_kinds AS (
        SELECT * FROM reported UNION ALL SELECT * FROM derived
    ),
    compared AS (
        SELECT b.*, max(b.value) FILTER (WHERE b.value_source = 'derived') OVER (
                   PARTITION BY b.company_id, b.metric, b.period_end, b.accession_no, b.source_tag
               ) AS difference
        FROM both_kinds b
    ),
    candidates AS (
        SELECT company_id, metric, period_start, period_end, value, unit, value_source, source_tag,
               accession_no, form, filed, source_accessions, ingested_at, priority
        FROM compared c
        -- a figure rounded for a sentence ("we paid $6.0 billion"), tagged in the same filing as an
        -- exact year to date: the difference is the exact quarter (NVIDIA's Q2 FY2027 dividends,
        -- 6,290 - 243 = 6,047, not 6,000; Cisco's "$1.5 billion" against 1,486; American Eagle's
        -- "$9.3 million" of stock compensation against 9.257). The reported figure has at most two
        -- significant digits, the difference at least three that aren't zero, and they're 0.2-2%
        -- apart. Tried on the sample and narrowed: three digits also took IBM's 5,260 of SG&A, which a
        -- filer in millions can state exactly while an earlier quarter was restated; and a difference
        -- like Lowe's 449 against 450 is that filer's own rounding of each year-to-date figure.
        WHERE NOT (c.value_source = 'reported' AND c.difference IS NOT NULL AND c.value <> 0
                   AND abs(c.value - c.difference) BETWEEN 0.002 * abs(c.difference)
                                                       AND 0.02 * abs(c.difference)
                   AND mod(c.value, power(10::numeric, floor(log(nullif(abs(c.value), 0))) - 1)) = 0
                   AND mod(c.difference, power(10::numeric, floor(log(nullif(abs(c.value), 0))) - 2)) <> 0)
    ),
    -- calendar votes per company and date: metrics with a balance-sheet value on it, and
    -- metrics with any fact ending on it
    votes AS (
        SELECT company_id, period_end AS day,
               count(DISTINCT metric) FILTER (WHERE period_type = 'instant') AS instants,
               count(DISTINCT metric) AS metrics
        FROM best
        GROUP BY company_id, period_end
    ),
    scored AS (  -- a quarter's votes: its last day's plus the day before its first day's
        SELECT c.*,
               coalesce(e.instants, 0) + coalesce(s.instants, 0) AS calendar_instants,
               coalesce(e.metrics, 0) + coalesce(s.metrics, 0) AS calendar_metrics
        FROM candidates c
        LEFT JOIN votes e ON e.company_id = c.company_id AND e.day = c.period_end
        LEFT JOIN votes s ON s.company_id = c.company_id AND s.day = c.period_start - 1
    ),
    per_end AS (  -- one row per period end
        SELECT DISTINCT ON (company_id, metric, period_end) *
        FROM scored
        ORDER BY company_id, metric, period_end, calendar_instants DESC, calendar_metrics DESC,
                 priority, value_source = 'reported' DESC, filed DESC, accession_no DESC,
                 source_accessions DESC, period_start DESC, source_tag, value,
                 ingested_at DESC
    ),
    ranked AS MATERIALIZED (  -- the same order across period ends: rnk 1 is the best row
        SELECT p.*, daterange(period_start, period_end, '[]') AS span,
               row_number() OVER (
                   PARTITION BY company_id, metric
                   ORDER BY calendar_instants DESC, calendar_metrics DESC, priority,
                            value_source = 'reported' DESC, filed DESC, accession_no DESC,
                            source_accessions DESC, period_start DESC, source_tag, value,
                            ingested_at DESC, period_end DESC) AS rnk
        FROM per_end p
    ),
    clashing AS (  -- duration rows overlapping another of their metric by more than 7 days
        SELECT DISTINCT a.company_id, a.metric, a.rnk, a.span
        FROM ranked a
        JOIN ranked b ON b.company_id = a.company_id AND b.metric = a.metric AND b.rnk <> a.rnk
        WHERE a.period_start IS NOT NULL AND b.period_start IS NOT NULL
          AND upper(a.span * b.span) - lower(a.span * b.span) > 7
    ),
    queue AS MATERIALIZED (
        SELECT c.*, row_number() OVER (PARTITION BY company_id, metric ORDER BY rnk) AS i
        FROM clashing c
    ),
    greedy AS (  -- best first: keep a row unless it overlaps one already kept by > 7 days
        SELECT company_id, metric, i, ARRAY[span] AS kept, ARRAY[rnk] AS kept_ranks
        FROM queue
        WHERE i = 1
        UNION ALL
        SELECT q.company_id, q.metric, q.i,
               CASE WHEN x.clash THEN g.kept ELSE g.kept || q.span END,
               CASE WHEN x.clash THEN g.kept_ranks ELSE g.kept_ranks || q.rnk END
        FROM greedy g
        JOIN queue q ON q.company_id = g.company_id AND q.metric = g.metric AND q.i = g.i + 1
        CROSS JOIN LATERAL (
            SELECT EXISTS (SELECT 1 FROM unnest(g.kept) k
                           WHERE upper(k * q.span) - lower(k * q.span) > 7) AS clash
        ) x
    ),
    dropped AS (
        SELECT q.company_id, q.metric, q.rnk
        FROM queue q
        JOIN (SELECT DISTINCT ON (company_id, metric) company_id, metric, kept_ranks
              FROM greedy
              ORDER BY company_id, metric, i DESC) g
          ON g.company_id = q.company_id AND g.metric = q.metric
        WHERE q.rnk <> ALL (g.kept_ranks)
    ),
    -- 043's first INSERT: the series' rows
    kept AS MATERIALIZED (
        SELECT r.company_id, r.metric, r.period_start, r.period_end, r.value, r.unit,
               r.value_source, r.source_tag, r.accession_no, r.form, r.filed, r.source_accessions,
               r.ingested_at
        FROM ranked r
        LEFT JOIN dropped d
          ON d.company_id = r.company_id AND d.metric = r.metric AND d.rnk = r.rnk
        WHERE d.rnk IS NULL
    ),
    -- 172: a fiscal Q4 where no nine months give it: the year less its three quarters, where the
    -- series holds them, one after another from the year's start, and nothing ending at the year's
    -- end (ASML: its 6-K releases print quarters only, so its 20-F year never had a Q4 nor a TTM
    -- after it). One year per end: the best_facts order derived_rows' stated years use.
    q4_years AS (
        SELECT DISTINCT ON (b.company_id, b.metric, b.period_end) b.*
        FROM best b
        WHERE b.period_type = 'annual' AND b.additive
        ORDER BY b.company_id, b.metric, b.period_end, b.priority, b.filed DESC,
                 b.accession_no DESC, b.period_start DESC
    ),
    -- Without joins (the planner's estimates here are a few rows, and a join of these sets runs as
    -- a nested loop): the series' quarters and these years in one order by end. A quarter belongs
    -- to the first year whose last 80 days begin after it ends (a running min from the latest
    -- back), if it starts by the year's start - 7.
    q4_marks AS (
        SELECT x.*,
               min(x.year_key) OVER (PARTITION BY x.company_id, x.metric
                                     ORDER BY x.k DESC) AS year_of,
               -- for a year: the series' rows ending after its last 80 days begin, to its end + 7
               count(*) FILTER (WHERE x.year_key IS NULL) OVER (
                   PARTITION BY x.company_id, x.metric ORDER BY x.k
                   RANGE BETWEEN interval '1 day' FOLLOWING AND interval '87 days' FOLLOWING)
                   AS later
        FROM (
            SELECT k.company_id, k.metric, k.period_end AS k, NULL::text AS year_key,
                   k.period_start, k.period_end, k.value, k.unit, k.ingested_at,
                   array_to_string(k.source_accessions, ',') AS accessions,
                   NULL::text AS taxonomy, NULL::text AS tag, NULL::text AS accession_no,
                   NULL::text AS form, NULL::date AS filed,
                   -- 239: each quarter's filing, and whether it is a release's figure
                   k.accession_no AS part_accession, k.source_tag LIKE 'release:%' AS part_release
            FROM kept k
            WHERE k.period_start IS NOT NULL
            UNION ALL
            SELECT y.company_id, y.metric, y.period_end - 80,
                   to_char(y.period_end, 'YYYYMMDD') || to_char(y.period_start, 'YYYYMMDD'),
                   y.period_start, y.period_end, y.value, y.unit, y.ingested_at, NULL,
                   y.taxonomy, y.tag, y.accession_no, y.form, y.filed, NULL, NULL  -- 239
            FROM q4_years y
        ) x
    ),
    q4_parts AS (  -- each such year and the quarters inside it, which the series holds three of
        SELECT m.company_id, m.metric,
               max(m.period_start) FILTER (WHERE m.year_key IS NOT NULL) AS year_start,
               max(m.period_end) FILTER (WHERE m.year_key IS NOT NULL) AS period_end,
               max(m.value) FILTER (WHERE m.year_key IS NOT NULL) AS year_value,
               max(m.unit) FILTER (WHERE m.year_key IS NOT NULL) AS year_unit,
               max(m.taxonomy) AS taxonomy, max(m.tag) AS tag,
               max(m.accession_no) AS accession_no, max(m.form) AS form, max(m.filed) AS filed,
               max(m.ingested_at) FILTER (WHERE m.year_key IS NOT NULL) AS ingested_at,
               max(m.later) FILTER (WHERE m.year_key IS NOT NULL) AS later,
               count(*) FILTER (WHERE m.year_key IS NULL) AS n,
               sum(m.value) FILTER (WHERE m.year_key IS NULL) AS nine_months,
               -- 225: the quarters' smallest and largest, for their signs
               min(m.value) FILTER (WHERE m.year_key IS NULL) AS parts_min,
               max(m.value) FILTER (WHERE m.year_key IS NULL) AS parts_max,
               min(m.period_start) FILTER (WHERE m.year_key IS NULL) AS first_start,
               max(m.period_end) FILTER (WHERE m.year_key IS NULL) AS last_end,
               count(DISTINCT m.unit) = 1 AS one_unit,
               sum(m.period_end - m.period_start + 1) FILTER (WHERE m.year_key IS NULL) AS days,
               max(m.ingested_at) FILTER (WHERE m.year_key IS NULL) AS parts_ingested_at,
               string_agg(m.accessions, ',') FILTER (WHERE m.year_key IS NULL) AS accessions,
               -- 239: the last quarter's filing, and whether every quarter is a release's
               (array_agg(m.part_accession ORDER BY m.period_end DESC)
                    FILTER (WHERE m.year_key IS NULL))[1] AS last_accession,
               coalesce(bool_and(m.part_release) FILTER (WHERE m.year_key IS NULL), false)
                   AS release_parts
        FROM q4_marks m
        WHERE m.year_of IS NOT NULL
          AND (m.year_key IS NOT NULL
               OR m.period_start >= to_date(substr(m.year_of, 9, 8), 'YYYYMMDD') - 7)
        GROUP BY m.company_id, m.metric, m.year_of
    ),
    q4_rows_all AS (
        SELECT p.company_id, p.metric, p.last_end + 1 AS period_start, p.period_end,
               p.year_value - p.nine_months AS value, p.year_unit AS unit,
               'derived' AS value_source, p.taxonomy || ':' || p.tag AS source_tag,
               p.accession_no, p.form, p.filed,
               ARRAY(SELECT DISTINCT a
                     FROM unnest(string_to_array(p.accessions, ',') || p.accession_no) a
                     ORDER BY 1) AS source_accessions,
               greatest(p.ingested_at, p.parts_ingested_at) AS ingested_at,
               p.year_value, p.nine_months, p.last_accession, p.release_parts  -- 239
        FROM q4_parts p
        -- three quarters one after another from the year's start (gaps of 7 days at most in all),
        -- and a fourth of 80-120 days left with nothing of the series in it
        WHERE p.n = 3 AND p.one_unit AND p.first_start <= p.year_start + 7
          AND p.days >= p.last_end - p.first_start + 1 - 7
          AND p.period_end - p.last_end BETWEEN 80 AND 120
          AND p.later = 0
          -- 039's rule for a derived quarter that can't be negative (225: noninterest expense too)
          AND NOT (p.year_value - p.nine_months < 0 AND p.metric IN (
              'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
              'depreciation_amortization', 'stock_based_compensation', 'share_buybacks',
              'dividends_paid', 'interest_expense', 'noninterest_expense'))
          -- 225: nor from a year and quarters of opposite signs (Southwest's 2009 capex: the year
          -- 585M, its quarters 85M, -187M and -198M: Q4 read 885M); stock-based compensation can
          -- be a benefit for a quarter (050), D&A net of accretion negative
          AND NOT coalesce(p.metric IN (
              'revenue', 'cost_of_revenue', 'research_and_development', 'sga', 'capex',
              'depreciation_amortization', 'share_buybacks', 'dividends_paid',
              'interest_expense', 'noninterest_expense')
              AND p.tag IS DISTINCT FROM 'DepreciationAmortizationAndAccretionNet'
              AND ((p.year_value > 0 AND p.parts_min < 0)
                   OR (p.year_value < 0 AND p.parts_max > 0)), false)
    ),
    -- 239 (2): nor a Q4 from three release quarters a release proves on another basis than the
    -- year, the same test with the quarters' sum for the nine months; nor one of a metric,
    -- company-year and release (its last quarter's) a fiscal Q4 above was left out for, the same
    -- way (another metric's only where no release table gives this one's year and fourth quarter)
    basis_quarters AS MATERIALIZED (
        SELECT p.company_id, p.metric, p.period_end, p.last_accession AS nine_accession
        FROM q4_rows_all p
        WHERE p.release_parts
          AND EXISTS (SELECT 1 FROM release_years r
                      WHERE r.company_id = p.company_id AND r.metric = p.metric
                        AND abs(r.quarter_end - p.period_end) <= 7
                        AND abs(r.year_end - p.period_end) <= 7
                        AND abs(gold.release_basis_ratio(p.year_value, p.nine_months,
                                                         r.year_value, r.year_scale,
                                                         r.year_named, r.quarter_value,
                                                         r.quarter_scale,
                                                         r.quarter_named) - 1) > 0.02)
        UNION
        SELECT b.company_id, b.metric, b.period_end, b.nine_accession FROM basis_years b
    ),
    q4_rows AS (
        SELECT p.company_id, p.metric, p.period_start, p.period_end, p.value, p.unit,
               p.value_source, p.source_tag, p.accession_no, p.form, p.filed,
               p.source_accessions, p.ingested_at
        FROM q4_rows_all p
        WHERE NOT EXISTS (  -- 239
            SELECT 1 FROM basis_quarters b
            WHERE b.company_id = p.company_id AND b.period_end = p.period_end
              AND b.nine_accession = p.last_accession
              AND (b.metric = p.metric
                   OR NOT EXISTS (SELECT 1 FROM release_years r
                                  WHERE r.company_id = p.company_id AND r.metric = p.metric
                                    AND abs(r.quarter_end - p.period_end) <= 7
                                    AND abs(r.year_end - p.period_end) <= 7)))
    ),
    series AS MATERIALIZED (
        SELECT * FROM kept
        UNION ALL
        SELECT * FROM q4_rows
    ),
    -- revenue less cost, where the filing prints no gross profit (043's second INSERT, over the
    -- series' rows above instead of the table it read them back from). 085: its keyed reads of
    -- that table as one pass: each quarter's revenue, cost, operating income, SG&A and R&D side by
    -- side (one row per metric and end in the series)
    lines AS (
        SELECT s.company_id, s.period_end,
               max(s.value) FILTER (WHERE s.metric = 'revenue') AS revenue,
               max(s.period_start) FILTER (WHERE s.metric = 'revenue') AS revenue_start,
               max(s.unit) FILTER (WHERE s.metric = 'revenue') AS unit,
               max(s.accession_no) FILTER (WHERE s.metric = 'revenue') AS revenue_accession,
               max(s.form) FILTER (WHERE s.metric = 'revenue') AS revenue_form,
               max(s.filed) FILTER (WHERE s.metric = 'revenue') AS revenue_filed,
               max(s.source_accessions) FILTER (WHERE s.metric = 'revenue') AS revenue_accessions,
               max(s.ingested_at) FILTER (WHERE s.metric = 'revenue') AS revenue_ingested_at,
               max(s.value) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost,
               max(s.period_start) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_start,
               max(s.accession_no) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_accession,
               max(s.form) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_form,
               max(s.filed) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_filed,
               max(s.source_accessions) FILTER (WHERE s.metric = 'cost_of_revenue')
                   AS cost_accessions,
               max(s.ingested_at) FILTER (WHERE s.metric = 'cost_of_revenue') AS cost_ingested_at,
               max(s.value) FILTER (WHERE s.metric = 'operating_income') AS operating_income,
               max(s.value) FILTER (WHERE s.metric = 'sga') AS sga,
               max(s.value) FILTER (WHERE s.metric = 'research_and_development') AS rnd,
               -- 155: net sales (084: Walmart's and Costco's), with their provenance
               max(s.value) FILTER (WHERE s.metric = 'net_sales') AS net_sales,
               max(s.period_start) FILTER (WHERE s.metric = 'net_sales') AS net_sales_start,
               max(s.accession_no) FILTER (WHERE s.metric = 'net_sales') AS net_sales_accession,
               max(s.form) FILTER (WHERE s.metric = 'net_sales') AS net_sales_form,
               max(s.filed) FILTER (WHERE s.metric = 'net_sales') AS net_sales_filed,
               max(s.source_accessions) FILTER (WHERE s.metric = 'net_sales')
                   AS net_sales_accessions,
               max(s.ingested_at) FILTER (WHERE s.metric = 'net_sales') AS net_sales_ingested_at
        FROM series s
        WHERE s.metric IN ('revenue', 'cost_of_revenue', 'operating_income', 'sga',
                           'research_and_development', 'net_sales')
        GROUP BY s.company_id, s.period_end
    ),
    -- 155: a warehouse club's or variety store's gross profit is on its net sales where gold reads
    -- them (084: Walmart, Costco): the quarter's net sales stand in for revenue, provenance too
    based AS (
        SELECT l.company_id, l.period_end, l.unit, l.cost, l.cost_start, l.cost_accession,
               l.cost_form, l.cost_filed, l.cost_accessions, l.cost_ingested_at,
               l.operating_income, l.sga, l.rnd, co.sic, n.on_net_sales,
               CASE WHEN n.on_net_sales THEN l.net_sales ELSE l.revenue END AS revenue,
               CASE WHEN n.on_net_sales THEN l.net_sales_start ELSE l.revenue_start END
                   AS revenue_start,
               CASE WHEN n.on_net_sales THEN l.net_sales_accession ELSE l.revenue_accession END
                   AS revenue_accession,
               CASE WHEN n.on_net_sales THEN l.net_sales_form ELSE l.revenue_form END
                   AS revenue_form,
               CASE WHEN n.on_net_sales THEN l.net_sales_filed ELSE l.revenue_filed END
                   AS revenue_filed,
               CASE WHEN n.on_net_sales THEN l.net_sales_accessions ELSE l.revenue_accessions END
                   AS revenue_accessions,
               CASE WHEN n.on_net_sales THEN l.net_sales_ingested_at ELSE l.revenue_ingested_at END
                   AS revenue_ingested_at
        FROM lines l
        JOIN silver.companies co ON co.company_id = l.company_id
        CROSS JOIN LATERAL (
            SELECT coalesce(co.sic = '5331' AND l.net_sales > 0, false) AS on_net_sales
        ) n
    ),
    computable AS (  -- 043's tests of a quarter's revenue and cost
        SELECT l.*, (l.revenue - l.cost) / l.revenue AS margin
        FROM based l  -- 155
        WHERE l.revenue > 0 AND abs(l.cost_start - l.revenue_start) <= 7
          AND l.period_end >= DATE '2019-01-01'
          AND l.sic IS NOT NULL
          AND l.sic !~ '^(6[0-7]|13|48|58)'
          AND (l.sic !~ '^(4911|493.|2911|5331|5912)$' OR l.on_net_sales)  -- 155
          AND l.cost >= 0.15 * l.revenue
          AND (l.operating_income IS NULL OR l.revenue - l.cost >= l.operating_income)
          AND NOT (l.operating_income IS NOT NULL AND l.sga IS NOT NULL
                   AND l.revenue - l.cost - l.operating_income - l.sga - coalesce(l.rnd, 0)
                       > 0.25 * l.revenue)
    ),
    -- 085: no gross profit line of the series overlapping the quarter by more than 7 days (043's NOT
    -- EXISTS). A series' lines overlap each other by 7 days at most and last 79-120 days, so none
    -- lies inside another: the first one ending on or after the quarter's start + 7 is the only one
    -- to test (it overlaps when it starts by the quarter's end - 7). Found in one pass: the lines'
    -- ends and the quarters' starts + 7 in one order, the first line at or after each quarter.
    overlap AS (
        SELECT x.*,
               min(x.line COLLATE "C") OVER (PARTITION BY x.company_id ORDER BY x.k
                                             RANGE BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING)
                   AS next_line
        FROM (
            SELECT c.company_id, c.revenue_start + 7 AS k, NULL::text AS line, c.period_end,
                   c.revenue, c.cost, c.unit, c.margin, c.revenue_accession, c.revenue_form,
                   c.revenue_filed, c.revenue_accessions, c.revenue_ingested_at, c.cost_accession,
                   c.cost_form, c.cost_filed, c.cost_accessions, c.cost_ingested_at,
                   c.revenue_start AS period_start, c.on_net_sales  -- 155
            FROM computable c
            UNION ALL
            SELECT s.company_id, s.period_end,
                   to_char(s.period_end, 'YYYYMMDD') || to_char(s.period_start, 'YYYYMMDD'), NULL,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
                   NULL, NULL, NULL
            FROM series s
            WHERE s.metric = 'gross_profit'
        ) x
    ),
    pairs AS (
        SELECT o.company_id, o.period_start, o.period_end, o.revenue, o.cost, o.unit, o.margin,
               CASE WHEN o.cost_filed > o.revenue_filed THEN o.cost_accession
                    ELSE o.revenue_accession END AS accession_no,
               CASE WHEN o.cost_filed > o.revenue_filed THEN o.cost_form
                    ELSE o.revenue_form END AS form,
               greatest(o.cost_filed, o.revenue_filed) AS filed,
               ARRAY(SELECT DISTINCT a FROM unnest(o.revenue_accessions || o.cost_accessions) a
                     ORDER BY 1) AS source_accessions,
               greatest(o.cost_ingested_at, o.revenue_ingested_at) AS ingested_at,
               o.on_net_sales  -- 155
        FROM overlap o
        WHERE o.line IS NULL
          AND NOT (o.next_line IS NOT NULL
                   AND to_date(substr(o.next_line, 9, 8), 'YYYYMMDD') <= o.period_end - 7)
    ),
    usual AS (
        SELECT company_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY margin)::numeric AS margin
        FROM pairs GROUP BY company_id
    )
    SELECT s.company_id, s.metric, s.period_start, s.period_end, s.value, s.unit, s.value_source,
           s.source_tag, s.accession_no, s.form, s.filed, s.source_accessions, s.ingested_at
    FROM series s
    UNION ALL
    SELECT p.company_id, 'gross_profit', p.period_start, p.period_end, p.revenue - p.cost, p.unit,
           'derived',
           CASE WHEN p.on_net_sales THEN 'derived:net_sales-cost_of_revenue'  -- 155
                ELSE 'derived:revenue-cost_of_revenue' END,
           p.accession_no, p.form, p.filed, p.source_accessions, p.ingested_at
    FROM pairs p
    JOIN usual u USING (company_id)
    WHERE abs(p.margin - u.margin) <= 0.08
$$;

COMMIT;
