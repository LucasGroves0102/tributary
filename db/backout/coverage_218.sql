-- Backout of 218_revenue_coverage.sql (never a migration: README.md): ops.coverage_found back to
-- 213's body, so revenue printed under a name gold doesn't read gives no metric_missing gap when
-- gold has under four quarters of it (ONE Gas's years to 2022, the IFRS banks' interest income,
-- the 39 rows 218 adds on hermes). Nothing to rebuild: the next nightly coverage sweep (or
-- `SELECT ops.refresh_coverage()`) closes those rows. No other image needed: the same signature.
-- Run it as the migration owner, the migrate login `tributary` (SET ROLE as below): run as
-- postgres, a function it re-creates would belong to postgres, and the non-superuser migrate login
-- could never replace it again. The guard below refuses any login that doesn't own the functions,
-- and any database where a newer backout hasn't run yet (README.md, Order).
--
--   sudo -u postgres psql -d tributary -v ON_ERROR_STOP=1 -1 -c 'SET ROLE tributary' -f coverage_218.sql

BEGIN;
SET LOCAL lock_timeout = '10s';

-- guard (scripts/backout_guards.py writes it; db/backout/README.md, Order). It refuses, changing
-- nothing, unless every newer backout has run (newest first: company_tags_272.sql,
-- shell_history_265.sql, q4_recast_264.sql, copied_instants_263.sql, equity_basis_257.sql,
-- annual_per_share_256.sql, basis_breaks_255.sql, after_quarter_instants_254.sql,
-- release_owners_253.sql, check_rules_3_251.sql, release_quarter_248.sql,
-- versions_across_tags_247.sql, coverage_successors_250.sql, ifrs_bases_246.sql,
-- sign_slips_245.sql, release_year_change_244.sql, measuring_units_243.sql, q4_as_filed_241.sql,
-- release_net_income_240.sql, release_bases_239.sql, release_currency_238.sql, sign_twins_225.sql,
-- wrong_scale_224.sql, scale_pairs_222.sql, q4_basis_221.sql) and this one hasn't, and unless the
-- login owns the functions (the migrate login; header).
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
        ('gold.best_facts(text[],date)', 'ce8504ac2728b69e2237d58b3893b553'),
        ('gold.companies_for_ciks(text[])', '5f02b9f1e395d7f743635d0a399f8f6c'),
        ('gold.company_confidence(text,text,date)', '41c7e0fdee366021092db7988acda051'),
        ('gold.company_financials_at(text,date,text,text[])', '63de4900f9b4285f61d220d0141ceda7'),
        ('gold.derived_rows(text[],date,gold.quarter_row[])', 'd63e15797f6028d813c7ed0d1f086128'),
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
        ('gold.minority_shares(text[],date)', NULL),
        ('gold.not_applicable_metrics(text,text)', '31aa1cba6092282684aaf6b699539359'),
        ('gold.not_computed(text,text)', 'a1d6b45f36a10d029335de6f30893f96'),
        ('gold.not_meaningful(text,numeric,jsonb,numeric)', '472cb5abb2f6cb3ad0cbf64734468ee4'),
        ('gold.not_meaningful(text,numeric,jsonb,numeric,text)', '8a229e473bcb54c359796561d8fd2075'),
        ('gold.not_meaningful_for(text,text)', '11783b17a8285b739857e203ff81704e'),
        ('gold.per_share_originals(text,date)', '9316498f7d978e648a2c0c33e2779aae'),
        ('gold.quarterly_candidates(text[],date)', NULL),
        ('gold.quarterly_recent(text,date)', NULL),
        ('gold.quarterly_recent(text,date,date)', 'b7e20593a6dc7b936c9a138a15fb0951'),
        ('gold.quarterly_rows(text[],date)', '89c6cb4d2553dfbdda4fd0b60eecc69f'),
        ('gold.reading(text,text,text,date,date,numeric,jsonb,text,text,numeric,text,boolean)', '6a7f45b48ce2b53228f83bf5a1d63293'),
        ('gold.rebuild_known(text[])', '7c0e1472047486fb812194cfe5b5919b'),
        ('gold.refresh_derived_financials(text[])', '6e9debd1c4fec0936d3498b7a9e4c147'),
        ('gold.refresh_financials(text[])', 'b3f53c9f634d1d1383ec72d363982a61'),
        ('gold.refresh_known(text[])', '4e601c1d2eab3b6f283829ea2c4774fc'),
        ('gold.refresh_quarterly_financials(text[])', '4cf929c3db5e1b7830220b9b3574bfe2'),
        ('gold.release_basis_ratio(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)', NULL),
        ('gold.release_owners(text[],date)', NULL),
        ('gold.release_year_change(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)', NULL),
        ('gold.release_years(text[],date)', NULL),
        ('gold.replay_companies(text[],boolean)', 'a88eba6b35d5504daf597ad643fe35a0'),
        ('gold.replay_known(text,date)', '39c0339c527f6718a084b2bc4c656f29'),
        ('gold.restatements(text,date)', '7097e219996f52c772e678e98917ef29'),
        ('gold.screen_backlog()', '972441f449f03e3d8fa36a9748610e85'),
        ('gold.screen_company(text)', 'd0ab770fb304683145115aeb8dcee30d'),
        ('gold.screen_reading(text,text,text,text,date,boolean,numeric,text,boolean)', 'f110e0894f0dff22b6fb8fe0423313fe'),
        ('gold.share_scales(text[])', '219096518e7bde2301c78c953392503f'),
        ('gold.usable_facts(text[])', NULL),
        ('gold.usable_facts(text[],date)', 'c76f3f80a5eb1c023c49b2ec7fda7f7e'),
        ('ops.check_financials(text[])', 'e1247fc61d1ade04a4c97041d2eaa7a2'),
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
                'changed.', w.fn, 'company_tags_272.sql, shell_history_265.sql, q4_recast_264.sql, copied_instants_263.sql, equity_basis_257.sql, annual_per_share_256.sql, basis_breaks_255.sql, after_quarter_instants_254.sql, release_owners_253.sql, check_rules_3_251.sql, release_quarter_248.sql, versions_across_tags_247.sql, coverage_successors_250.sql, ifrs_bases_246.sql, sign_slips_245.sql, release_year_change_244.sql, measuring_units_243.sql, q4_as_filed_241.sql, release_net_income_240.sql, release_bases_239.sql, release_currency_238.sql, sign_twins_225.sql, wrong_scale_224.sql, scale_pairs_222.sql, q4_basis_221.sql');
        END IF;
    END LOOP;
END
$guard$;
-- end guard

-- 213's ops.coverage_found, copied unchanged
CREATE OR REPLACE FUNCTION ops.coverage_found()
RETURNS TABLE (company_id text, kind text, cause text, reason text, detail jsonb)
LANGUAGE sql STABLE AS $$
    WITH u AS MATERIALIZED (
        SELECT c.company_id, c.sic, c.name
        FROM silver.companies c
        WHERE c.exchanges && ARRAY['Nasdaq', 'NYSE', 'CBOE', 'TXSE']::text[]
    ),
    ck AS MATERIALIZED (
        SELECT k.cik, k.company_id FROM silver.company_ciks k
        WHERE k.company_id IN (SELECT u.company_id FROM u)
    ),
    -- the periodic reports and successor-issuer filings of every listed company's CIKs
    pf AS MATERIALIZED (
        SELECT ck.company_id, f.cik, f.accession_no,
               -- 201: a transition report as the report it stands for (204 stores them)
               CASE f.form WHEN '10-KT' THEN '10-K' WHEN '10-QT' THEN '10-Q' ELSE f.form END
                   AS form,
               f.form AS form_filed, f.filing_date, f.report_date, f.is_xbrl
        FROM ck JOIN bronze.submission_filings f ON f.cik = ck.cik
        WHERE f.form IN ('10-K', '10-Q', '10-KT', '10-QT', '20-F', '40-F', '8-K12B', '8-K12G3')
    ),
    rep AS MATERIALIZED (
        SELECT pf.company_id,
               min(pf.filing_date) FILTER (WHERE pf.form IN ('10-K', '10-Q')) AS first_10x,
               max(pf.filing_date) FILTER (WHERE pf.form IN ('10-K', '10-Q')) AS last_10x,
               min(pf.filing_date) FILTER (WHERE pf.form IN ('10-K', '10-Q') AND pf.is_xbrl)
                   AS first_10x_xbrl,
               count(*) FILTER (WHERE pf.form IN ('10-K', '10-Q') AND pf.is_xbrl
                                  AND pf.filing_date >= current_date - 730) AS n_10x_xbrl,
               max(pf.filing_date) FILTER (WHERE pf.form IN ('20-F', '40-F')) AS last_foreign,
               bool_or(pf.is_xbrl) FILTER (WHERE pf.form IN ('20-F', '40-F')) AS foreign_xbrl
        FROM pf GROUP BY pf.company_id
    ),
    -- core figures: each metric's first and last quarter and last TTM (probes on gold's keys)
    fig AS MATERIALIZED (
        SELECT u.company_id, m.metric, q.first_end, q.last_end, q.n, t.first_ttm, t.last_ttm
        FROM u
        CROSS JOIN (VALUES ('revenue'), ('net_income'), ('total_assets'),
                           ('stockholders_equity'), ('operating_cash_flow')) m(metric)
        CROSS JOIN LATERAL (
            SELECT min(g.period_end) AS first_end, max(g.period_end) AS last_end, count(*) AS n
            FROM gold.quarterly_financials g
            WHERE g.company_id = u.company_id AND g.metric = m.metric) q
        CROSS JOIN LATERAL (
            SELECT min(d.period_end) AS first_ttm, max(d.period_end) AS last_ttm  -- 081
            FROM gold.derived_financials d
            WHERE d.company_id = u.company_id AND d.span = 'ttm' AND d.metric = m.metric) t
    ),
    figs AS MATERIALIZED (
        SELECT fig.company_id,
               -- where the figures start: the first quarter of a flow (an equity statement's
               -- opening balance reaches years before the first income statement)
               min(fig.first_end) FILTER (WHERE fig.metric IN ('revenue', 'net_income',
                                                               'operating_cash_flow')) AS first_any,
               min(fig.first_end) FILTER (WHERE fig.metric = 'revenue') AS first_revenue,
               -- 081: revenue's first year (a TTM row: four quarters or a stated year)
               min(fig.first_ttm) FILTER (WHERE fig.metric = 'revenue') AS first_revenue_year,
               min(fig.first_end) FILTER (WHERE fig.metric = 'net_income') AS first_net_income,
               greatest(max(fig.last_end), max(fig.last_ttm)) AS last_any,
               -- 212: the first flow in a quarter or a TTM row (a 20-F filer's years are TTM rows)
               least(min(fig.first_end) FILTER (WHERE fig.metric IN ('revenue', 'net_income',
                                                                     'operating_cash_flow')),
                     min(fig.first_ttm) FILTER (WHERE fig.metric IN ('revenue', 'net_income',
                                                                     'operating_cash_flow')))
                   AS first_flow,
               EXISTS (SELECT 1 FROM gold.quarterly_financials g WHERE g.company_id = fig.company_id)
               OR EXISTS (SELECT 1 FROM gold.derived_financials d WHERE d.company_id = fig.company_id)
                   AS any_figures
        FROM fig GROUP BY fig.company_id
    ),

    -- no_figures -------------------------------------------------------------------------------
    nofig AS (
        SELECT u.company_id, u.sic, u.name, r.first_10x, r.last_10x, r.n_10x_xbrl,
               r.first_10x_xbrl, r.last_foreign, r.foreign_xbrl,
               (SELECT max(z.filing_date) FROM ck JOIN bronze.submission_filings z ON z.cik = ck.cik
                WHERE ck.company_id = u.company_id
                  AND z.form IN ('N-CSR', 'N-CSRS', 'NPORT-P', 'N-PORT', 'N-Q', '485BPOS', '497',
                                 'N-CEN', 'N-2', 'N-1A', '497K', '24F-2NT', 'N-30D')) AS last_fund,
               (SELECT max(z.filing_date) FROM ck JOIN bronze.submission_filings z ON z.cik = ck.cik
                WHERE ck.company_id = u.company_id AND z.form IN ('10-D', '10-D/A', 'ABS-15G'))
                   AS last_abs,
               (SELECT min(z.filing_date) FROM ck JOIN bronze.submission_filings z ON z.cik = ck.cik
                WHERE ck.company_id = u.company_id) AS first_filing,
               -- the latest 10-K/10-Q is also another company's filing (a parent's combined report)
               (SELECT o.company_id
                FROM pf p
                JOIN bronze.submission_filings z ON z.accession_no = p.accession_no AND z.cik <> p.cik
                JOIN silver.company_ciks o ON o.cik = z.cik AND o.company_id <> p.company_id
                WHERE p.company_id = u.company_id AND p.form IN ('10-K', '10-Q')
                ORDER BY p.filing_date DESC LIMIT 1) AS parent,
               -- 201: its latest move as a successor issuer
               (SELECT max(p.filing_date) FROM pf p
                WHERE p.company_id = u.company_id AND p.form IN ('8-K12B', '8-K12G3')) AS moved_on
        FROM u
        JOIN figs fg ON fg.company_id = u.company_id AND NOT fg.any_figures
        LEFT JOIN rep r ON r.company_id = u.company_id
    ),
    nofig_found AS (
        SELECT n.company_id, 'no_figures'::text AS kind, x.cause,
               CASE WHEN x.cause IN ('fund', 'abs', 'filed_with_parent') THEN 'out_of_scope'
                    WHEN x.cause IN ('foreign') AND n.foreign_xbrl THEN 'fixable'
                    WHEN x.cause IN ('awaiting', 'other', 'successor') THEN 'fixable'  -- 201
                    ELSE 'not_in_sec_data' END AS reason,
               jsonb_strip_nulls(jsonb_build_object(
                   'last_10x', n.last_10x, 'last_foreign', n.last_foreign,
                   'parent', CASE WHEN x.cause = 'filed_with_parent' THEN n.parent END,
                   'moved_on', CASE WHEN x.cause = 'successor' THEN n.moved_on END,  -- 201
                   'first_filing', n.first_filing)) AS detail
        FROM nofig n
        CROSS JOIN LATERAL (SELECT CASE
            WHEN n.last_fund IS NOT NULL THEN 'fund'
            WHEN n.last_abs IS NOT NULL OR n.sic = '6189' THEN 'abs'
            WHEN n.parent IS NOT NULL THEN 'filed_with_parent'
            WHEN n.last_foreign IS NOT NULL AND n.last_foreign >= coalesce(n.last_10x, '-infinity')
                THEN 'foreign'
            WHEN n.last_10x IS NOT NULL AND n.last_10x < current_date - 400 THEN 'stopped'
            WHEN n.last_10x IS NOT NULL AND n.n_10x_xbrl = 0 THEN 'no_xbrl'
            WHEN n.first_10x_xbrl >= current_date - 30 THEN 'awaiting'
            WHEN n.last_10x IS NOT NULL THEN 'other'
            -- 201: a successor issuer with no report of its own yet: the business's reports are
            -- in the SEC's data under the registration it succeeded, not linked here
            WHEN n.moved_on >= current_date - 548 THEN 'successor'
            WHEN n.first_filing < current_date - 365
                 AND (n.sic IN ('6021', '6022', '6029', '6035', '6036') OR n.name ~* '\mbank\M')
                THEN 'bank_regulator'
            WHEN n.first_filing >= current_date - 548 THEN 'no_reports_yet'
            ELSE 'no_sec_reports' END AS cause) x
    ),

    -- figures_behind ---------------------------------------------------------------------------
    latest AS (
        SELECT DISTINCT ON (pf.company_id) pf.company_id, pf.accession_no,
               pf.form_filed AS form,  -- 201: a 10-KT says so
               pf.filing_date, pf.report_date, pf.is_xbrl, pf.form IN ('20-F', '40-F') AS foreign_form
        FROM pf
        WHERE pf.form IN ('10-K', '10-Q', '20-F', '40-F') AND pf.report_date IS NOT NULL
          AND pf.filing_date <= current_date - 7
        ORDER BY pf.company_id, pf.filing_date DESC, pf.accession_no DESC
    ),
    behind_found AS (
        SELECT l.company_id, 'figures_behind'::text AS kind, x.cause,
               CASE WHEN x.cause = 'no_xbrl' OR (x.cause = 'foreign' AND NOT l.is_xbrl)
                    THEN 'not_in_sec_data'
                    WHEN x.cause IN ('filed_with_parent', 'trust') THEN 'out_of_scope'  -- 165
                    ELSE 'fixable' END AS reason,
               jsonb_build_object('accession_no', l.accession_no, 'form', l.form,
                                  'filed', l.filing_date, 'period_end', l.report_date,
                                  'figures_to', fg.last_any,
                                  -- the SEC's companyfacts carries the filing (silver has its facts)
                                  'in_companyfacts', EXISTS (
                                      SELECT 1 FROM silver.financial_facts s
                                      WHERE s.accession_no = l.accession_no)) AS detail
        FROM latest l
        JOIN figs fg ON fg.company_id = l.company_id AND fg.any_figures AND fg.last_any IS NOT NULL
        CROSS JOIN LATERAL (SELECT CASE
            -- 165: a commodity pool or trust (SIC 6221), as above
            WHEN EXISTS (SELECT 1 FROM u WHERE u.company_id = l.company_id AND u.sic = '6221')
                THEN 'trust'
            WHEN l.foreign_form THEN 'foreign'
            WHEN NOT l.is_xbrl THEN 'no_xbrl'
            -- the filing is also another company's (a parent's combined report): gold reads it
            -- as the company its XBRL names (050)
            WHEN EXISTS (SELECT 1 FROM bronze.submission_filings z
                         JOIN silver.company_ciks o ON o.cik = z.cik
                         WHERE z.accession_no = l.accession_no AND o.company_id <> l.company_id)
                THEN 'filed_with_parent'
            WHEN EXISTS (SELECT 1 FROM silver.financial_facts s WHERE s.accession_no = l.accession_no)
                THEN 'pipeline'
            ELSE 'companyfacts_lacks' END AS cause) x
        WHERE l.report_date > fg.last_any + 45
          AND l.filing_date >= current_date - 500
          AND (NOT l.foreign_form OR l.filing_date <= current_date - 30)
    ),

    -- re_registration --------------------------------------------------------------------------
    moves AS (
        SELECT pf.company_id, pf.cik, min(pf.filing_date) AS moved_on,
               (array_agg(pf.form ORDER BY pf.filing_date))[1] AS form
        FROM pf WHERE pf.form IN ('8-K12B', '8-K12G3')
        GROUP BY pf.company_id, pf.cik
    ),
    rereg AS (
        SELECT DISTINCT ON (m.company_id) m.company_id, m.cik, m.moved_on, m.form,
               fg.first_flow AS first_any  -- 213: a quarter or a TTM row (a 20-F filer's years)
        FROM moves m
        JOIN figs fg ON fg.company_id = m.company_id
        WHERE m.moved_on >= '2009-06-01'
          -- 213: the figures start with the successor's own first reports: their comparatives
          -- reach three years back, and the first comes within about a year of the move (180-201
          -- read quarters only and no later bound: a 40-F filer whose quarters start years after
          -- its move, Obsidian Energy's 2011, read as cut short by it)
          AND fg.first_flow BETWEEN m.moved_on - 1100 AND m.moved_on + 400
          -- 213: and the registration that moved filed no report of its own before: else its
          -- earlier reports are its own (HCA's, Seagate's, a SPAC's)
          AND NOT EXISTS (SELECT 1 FROM pf p
                          WHERE p.company_id = m.company_id AND p.cik = m.cik
                            AND p.form IN ('10-K', '10-Q', '20-F', '40-F')
                            AND p.filing_date < m.moved_on)
          AND NOT EXISTS (SELECT 1 FROM pf p
                          WHERE p.company_id = m.company_id AND p.cik <> m.cik
                            AND p.form IN ('10-K', '10-Q', '20-F', '40-F')
                            AND p.filing_date <= m.moved_on + 120)
        ORDER BY m.company_id, m.moved_on DESC
    ),
    -- 213: a predecessor that moved without an 8-K12 (a holding company's merger, a trust made a
    -- corporation, a second-step conversion): a registration that is no company here, whose
    -- figures equal the company's own in its first three years (75% of the periods both give, at
    -- least four: revenue, net income, total assets, equity), that reported over 400 days before
    -- the company's first figures, stopped within 400 days of the company's first report and
    -- reports no more. Texas Pacific Land Trust (to 2020) for Texas Pacific Land Corp, STERIS Ltd
    -- for STERIS plc, Alkermes Inc. for Alkermes plc.
    pred_first AS MATERIALIZED (
        SELECT fg.company_id, fg.first_flow FROM figs fg
        WHERE fg.any_figures AND fg.first_flow IS NOT NULL
    ),
    pred_gold AS MATERIALIZED (
        SELECT p.company_id, q.metric, q.period_end, q.value
        FROM pred_first p
        JOIN gold.quarterly_financials q ON q.company_id = p.company_id
        WHERE q.metric IN ('revenue', 'net_income', 'total_assets', 'stockholders_equity')
          AND q.period_end < p.first_flow + 1100 AND q.value <> 0
          -- the company's own reports' figures: an 8-K's may be an acquired company's statements
          -- (Kraft Foods Group's in Kraft Heinz's 8-K of 2015-08-10, 214), no predecessor's
          AND coalesce(q.form, '') ~ '^(10-K|10-Q|20-F|40-F)'
          -- read as one filed fact: a derived fiscal Q4 or a bank's net interest plus noninterest
          -- income equals no fact (Lake Shore Bancorp's second-step conversion)
          AND q.value_source = 'reported' AND q.source_tag NOT LIKE '%+%'
    ),
    pred_silver AS MATERIALIZED (
        SELECT f.cik, f.metric, f.period_end, f.value
        FROM silver.financial_facts f
        WHERE f.metric IN ('revenue', 'net_income', 'total_assets', 'stockholders_equity')
          AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F)' AND f.value <> 0
          AND NOT EXISTS (SELECT 1 FROM silver.company_ciks k WHERE k.cik = f.cik)
    ),
    pred_equal AS MATERIALIZED (
        SELECT g.company_id, s.cik, count(DISTINCT (g.metric, g.period_end)) AS equal
        FROM pred_gold g
        JOIN pred_silver s ON s.metric = g.metric AND s.period_end = g.period_end
                          AND s.value = g.value
        GROUP BY g.company_id, s.cik
        HAVING count(DISTINCT (g.metric, g.period_end)) >= 4
    ),
    pred AS (
        SELECT DISTINCT ON (e.company_id) e.company_id, e.cik, e.equal, x.shared, x.pred_from,
               x.pred_to, p.first_flow
        FROM pred_equal e
        JOIN pred_first p ON p.company_id = e.company_id
        CROSS JOIN LATERAL (SELECT
            -- probes on silver's (cik, metric, period_end) index, not the CTE
            (SELECT count(DISTINCT (g.metric, g.period_end)) FROM pred_gold g
             WHERE g.company_id = e.company_id
               AND EXISTS (SELECT 1 FROM silver.financial_facts f
                           WHERE f.cik = e.cik AND f.metric = g.metric
                             AND f.period_end = g.period_end
                             AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F)')) AS shared,
            (SELECT min(f.period_end) FROM silver.financial_facts f
             WHERE f.cik = e.cik AND f.metric IN ('revenue', 'net_income', 'total_assets',
                                                 'stockholders_equity')
               AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F)') AS pred_from,
            (SELECT max(z.filing_date) FROM bronze.submission_filings z
             WHERE z.cik = e.cik AND z.form IN ('10-K', '10-Q', '20-F', '40-F', '10-KT', '10-QT'))
                AS pred_to,
            (SELECT min(z.filing_date) FROM ck JOIN bronze.submission_filings z ON z.cik = ck.cik
             WHERE ck.company_id = e.company_id
               AND z.form IN ('10-K', '10-Q', '20-F', '40-F', '10-KT', '10-QT')) AS own_first) x
        WHERE e.equal * 4 >= x.shared * 3
          AND x.pred_from < p.first_flow - 400
          AND x.pred_to < current_date - 365
          AND x.pred_to BETWEEN x.own_first - 400 AND x.own_first + 400
        ORDER BY e.company_id, e.equal DESC, e.cik
    ),
    rereg_found AS (
        SELECT r.company_id, 're_registration'::text AS kind, 'unlinked'::text AS cause,
               'fixable'::text AS reason,
               jsonb_build_object('cik', r.cik, 'form', r.form, 'moved_on', r.moved_on,
                                  'figures_from', r.first_any) AS detail
        FROM rereg r
        UNION ALL
        -- 213: the reason fixable: re_registrations.csv links one with this evidence
        SELECT p.company_id, 're_registration', 'predecessor', 'fixable',
               jsonb_build_object('cik', p.cik, 'figures_from', p.first_flow,
                                  'predecessor_from', p.pred_from, 'predecessor_to', p.pred_to,
                                  'equal', p.equal, 'shared', p.shared)
        FROM pred p
        WHERE NOT EXISTS (SELECT 1 FROM rereg r WHERE r.company_id = p.company_id)
    ),

    -- history_short ----------------------------------------------------------------------------
    -- 212: a change of reporting currency. gold reads one currency per company, the one most of
    -- its latest report's amounts are in (056: gold.usable_facts' report and currency), so every
    -- earlier report in another currency is left out, its periods with it. A report's own currency
    -- is the same rule's: most of its amounts (a 20-F's convenience translation of a year into
    -- dollars is the minority, as Toyota's and TSMC's are). The company's currency is its latest
    -- flow's in gold; its reports whose own currency is another, with revenue, net income or total
    -- assets for a period over 400 days before gold's first flow (more than the comparatives the
    -- first report in the new currency restates), cut its history short.
    cur_base AS MATERIALIZED (
        SELECT fg.company_id, fg.first_flow,
               (SELECT q.unit FROM gold.quarterly_financials q
                WHERE q.company_id = fg.company_id
                  AND q.metric IN ('revenue', 'net_income', 'operating_cash_flow')
                ORDER BY q.period_end DESC LIMIT 1) AS unit
        FROM figs fg
        WHERE fg.any_figures AND fg.first_flow IS NOT NULL
    ),
    cur_reports AS MATERIALIZED (
        SELECT DISTINCT b.company_id, f.cik, f.accession_no
        FROM cur_base b
        JOIN ck ON ck.company_id = b.company_id
        JOIN silver.financial_facts f ON f.cik = ck.cik
        WHERE f.metric IN ('revenue', 'net_income', 'total_assets')
          AND f.unit ~ '^[A-Z]{3}$' AND f.unit <> b.unit
          AND coalesce(f.form, '') ~ '^(10-K|10-Q|20-F|40-F|6-K)'
          AND f.period_end < b.first_flow - 400
    ),
    cur_own AS (  -- each such report's own currency, and its first period in it
        SELECT DISTINCT ON (r.company_id, r.accession_no) r.company_id, x.unit, x.first_end
        FROM cur_reports r
        CROSS JOIN LATERAL (
            SELECT f.unit, count(*) AS n,
                   min(f.period_end) FILTER (WHERE f.metric IN ('revenue', 'net_income',
                                                                'total_assets')) AS first_end
            FROM silver.financial_facts f
            WHERE f.accession_no = r.accession_no AND f.cik = r.cik AND f.unit ~ '^[A-Z]{3}$'
            GROUP BY f.unit) x
        ORDER BY r.company_id, r.accession_no, x.n DESC, x.unit = 'USD' DESC, x.unit
    ),
    currency_change AS MATERIALIZED (  -- the earlier currency most such reports are in
        SELECT DISTINCT ON (o.company_id) o.company_id, b.unit AS currency,
               o.unit AS earlier_currency, b.first_flow,
               min(o.first_end) AS earlier_from, count(*) AS reports
        FROM cur_own o
        JOIN cur_base b ON b.company_id = o.company_id
        WHERE o.unit <> b.unit AND o.first_end < b.first_flow - 400
        GROUP BY o.company_id, b.unit, o.unit, b.first_flow
        ORDER BY o.company_id, count(*) DESC, o.unit
    ),
    short_found AS (
        SELECT fg.company_id, 'history_short'::text AS kind, x.cause,
               -- each is in the SEC's data (a filing's XBRL): Tributary's to read; 081: but a
               -- revenue tagged only in the 10-K, the quarters under no standard revenue tag, or
               -- net sales under the company's own tag (the standard one holds sales before excise
               -- taxes); and a predecessor's filings aren't this business's
               -- 212: a currency change's earlier reports are in the SEC's data, left out by
               -- gold's one-currency rule: fixable
               CASE WHEN x.cause IN ('revenue_yearly', 'revenue_excise') THEN 'not_in_sec_data'
                    WHEN x.cause IN ('revenue_predecessor', 'trust') THEN 'out_of_scope'  -- 165
                    ELSE 'fixable' END AS reason,
               jsonb_strip_nulls(jsonb_build_object(
                   'first_xbrl_report', r.first_10x_xbrl, 'figures_from', fg.first_any,
                   'revenue_from', fg.first_revenue,
                   'revenue_years_from', CASE WHEN x.cause = 'revenue_yearly'  -- 081
                                              THEN fg.first_revenue_year END,
                   'moved_on', (SELECT rr.moved_on FROM rereg rr
                                WHERE rr.company_id = fg.company_id),
                   -- 212: the currency change's
                   'currency', cc.currency, 'currency_from', cc.first_flow,
                   'earlier_currency', cc.earlier_currency, 'earlier_from', cc.earlier_from,
                   'earlier_reports', cc.reports))
                   AS detail
        FROM figs fg
        -- 212: a 20-F or 40-F filer (no 10-K or 10-Q) has a currency change's gap too
        LEFT JOIN rep r ON r.company_id = fg.company_id
        LEFT JOIN currency_change cc ON cc.company_id = fg.company_id
        CROSS JOIN LATERAL (SELECT
            fg.first_any > greatest(r.first_10x_xbrl, '2009-06-30'::date) + 400 AS late_figures,
            fg.first_revenue > fg.first_net_income + 400 AS late_revenue) t
        CROSS JOIN LATERAL (SELECT CASE
            -- 165: a commodity pool or trust (SIC 6221, 081's metric_missing rule): its figures
            -- are net assets and gains on what it holds, not the statements Tributary reads
            WHEN EXISTS (SELECT 1 FROM u WHERE u.company_id = fg.company_id AND u.sic = '6221')
                THEN 'trust'
            WHEN EXISTS (SELECT 1 FROM rereg rr WHERE rr.company_id = fg.company_id)
                 OR EXISTS (SELECT 1 FROM pred pp WHERE pp.company_id = fg.company_id)  -- 213
                THEN 're_registration'
            WHEN cc.company_id IS NOT NULL THEN 'currency_change'  -- 212
            -- 081: an industry total 080 never reads at this company (silver.industry_total_
            -- exclusions: sales before excise taxes, a predecessor's figures)
            WHEN NOT t.late_figures AND EXISTS (
                    SELECT 1 FROM silver.industry_total_exclusions e
                    WHERE e.company_id = fg.company_id AND e.cause = 'excise')
                THEN 'revenue_excise'
            WHEN NOT t.late_figures AND EXISTS (
                    SELECT 1 FROM silver.industry_total_exclusions e
                    WHERE e.company_id = fg.company_id AND e.cause = 'predecessor')
                THEN 'revenue_predecessor'
            -- 081: revenue read for years (stated in 10-Ks) long before its first quarter
            WHEN NOT t.late_figures AND fg.first_revenue_year <= fg.first_revenue - 400
                THEN 'revenue_yearly'
            WHEN NOT t.late_figures THEN 'revenue_tag'
            -- silver has earlier facts gold doesn't use: a gold rule, else companyfacts starts late
            WHEN EXISTS (SELECT 1 FROM ck JOIN silver.financial_facts s ON s.cik = ck.cik
                         WHERE ck.company_id = fg.company_id
                           AND s.metric IN ('revenue', 'net_income', 'total_assets')
                           AND s.period_end < fg.first_any - 200
                           AND s.form NOT LIKE 'DEF%')
                THEN 'companyfacts_gold'
            ELSE 'companyfacts' END AS cause) x
        WHERE fg.any_figures
          AND ((r.first_10x_xbrl IS NOT NULL AND (t.late_figures OR t.late_revenue))
               OR cc.company_id IS NOT NULL)  -- 212
    ),

    -- metric_missing ---------------------------------------------------------------------------
    -- 180: the names a report could give its revenue under: gold's revenue tags (a bank's sum
    -- parts too), and the industry totals 080 measured and left unmapped
    revenue_names AS MATERIALIZED (
        SELECT t.taxonomy || ':' || t.tag AS concept, t.gold_line AS line
        FROM silver.metric_tags t
        WHERE t.metric = 'revenue'
        UNION ALL
        SELECT 'us-gaap:' || x.tag, true
        FROM unnest(ARRAY['ContractsRevenue', 'LicensesRevenue', 'OilAndGasRevenue',
                          'HealthCareOrganizationRevenue', 'OilAndGasSalesRevenue',
                          'ElectricUtilityRevenue', 'RoyaltyRevenue', 'RevenueMineralSales',
                          'RevenueFromLeasedAndOwnedHotels', 'OperatingLeaseLeaseIncome']) x(tag)
    ),
    missing AS (
        SELECT f.company_id, f.metric, greatest(f.last_end, f.last_ttm) AS last_end,
               EXISTS (SELECT 1 FROM ck JOIN silver.financial_facts s ON s.cik = ck.cik
                       -- 081: under a tag gold reads as the line, not a sum's part (a biotech's
                       -- net interest income on its cash is stored under revenue for banks' sum)
                       JOIN silver.metric_tags mt ON mt.metric = s.metric AND mt.tag = s.tag
                                                 AND mt.taxonomy = s.taxonomy AND mt.gold_line
                       WHERE ck.company_id = f.company_id AND s.metric = f.metric
                         AND s.period_end > greatest(f.last_end, f.last_ttm) + 45
                         AND s.form NOT LIKE 'DEF%') AS in_silver
        FROM fig f
        JOIN figs fg ON fg.company_id = f.company_id
        WHERE f.n >= 4 AND greatest(f.last_end, f.last_ttm) < fg.last_any - 400
    ),
    missing_found AS (
        SELECT m.company_id, 'metric_missing'::text AS kind, x.cause,
               CASE WHEN x.cause = 'trust' THEN 'out_of_scope'
                    WHEN x.cause = 'none_reported' THEN 'not_in_sec_data'  -- 180
                    ELSE 'fixable' END AS reason,
               m.detail
        FROM (SELECT m.company_id, bool_or(m.in_silver) AS in_silver,
                     bool_and(m.metric = 'stockholders_equity') AS equity_only,
                     bool_and(m.metric = 'revenue') AS revenue_only,  -- 180
                     jsonb_build_object('metrics', jsonb_agg(jsonb_build_object(
                         'metric', m.metric, 'last', m.last_end) ORDER BY m.metric)) AS detail
              FROM missing m GROUP BY m.company_id) m
        JOIN u ON u.company_id = m.company_id
        CROSS JOIN LATERAL (SELECT CASE
            -- 081: a commodity pool or trust (SIC 6221) states net assets: no balance-sheet totals
            -- or cash flow statement
            WHEN u.sic = '6221' THEN 'trust'
            WHEN m.in_silver THEN 'gold_dropped'
            -- 081: a partnership's or LLC's equity, filed as partners' or members' capital
            WHEN m.equity_only
                 AND u.name ~* '(\mL\.?\s?P\.?$|\mpartners\M|\mLLC$|\mL\.L\.C\.$)'
                THEN 'partners_capital'
            -- 180: the company's latest periodic report gives no revenue: the statement reader
            -- read its net income and no revenue line, and it prints no fact under a revenue name
            -- (a bank's sum parts count at a bank only: a biotech's net interest income isn't)
            WHEN m.revenue_only AND EXISTS (
                SELECT 1
                FROM (SELECT p.accession_no, p.facts
                      FROM pf JOIN silver.printed_facts p ON p.accession_no = pf.accession_no
                      WHERE pf.company_id = m.company_id
                        AND pf.form IN ('10-K', '10-Q', '20-F', '40-F')
                      ORDER BY pf.filing_date DESC, pf.accession_no DESC LIMIT 1) l
                WHERE EXISTS (SELECT 1 FROM silver.statement_lines s
                              WHERE s.accession_no = l.accession_no AND s.line = 'net_income')
                  AND NOT EXISTS (SELECT 1 FROM silver.statement_lines s
                                  WHERE s.accession_no = l.accession_no AND s.line = 'revenue')
                  AND NOT EXISTS (
                      SELECT 1 FROM jsonb_array_elements(l.facts) e
                      JOIN revenue_names n ON n.concept = e ->> 'c'
                      WHERE n.line
                         OR cardinality(gold.not_applicable_metrics(u.company_id, u.sic)) > 0))
                THEN 'none_reported'
            ELSE 'not_read' END AS cause) x
    ),

    -- documents_missing ------------------------------------------------------------------------
    docs AS (
        SELECT pf.company_id,
               count(*) AS expected,
               -- 201: stored under one of the company's own CIKs. A combined filing is stored once,
               -- under one co-registrant's CIK, and serves only that one's pages (sections, search,
               -- What changed): Corteva's 10-Ks sit under EIDP's.
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM bronze.filing_documents d
                                              JOIN silver.company_ciks k ON k.cik = d.cik
                                              WHERE d.accession_no = pf.accession_no
                                                AND k.company_id = pf.company_id)) AS stored,
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM bronze.filing_documents d
                                              WHERE d.accession_no = pf.accession_no))
                   AS stored_any,  -- 201
               max(pf.filing_date) AS last_filed,
               -- 201: the latest annual report (a 10-K, or a 10-KT standing for one)
               (array_agg(pf.accession_no ORDER BY pf.filing_date DESC, pf.accession_no DESC)
                   FILTER (WHERE pf.form = '10-K'))[1] AS latest_annual
        FROM pf
        WHERE pf.form IN ('10-K', '10-Q') AND pf.filing_date >= '2016-01-01'
          AND pf.filing_date <= current_date - 7
        GROUP BY pf.company_id
    ),
    docs_found AS (
        SELECT d.company_id, 'documents_missing'::text AS kind,
               CASE WHEN d.stored = 0 THEN 'none'
                    WHEN d.expected >= 8 AND d.stored < d.expected / 2 THEN 'partial'
                    ELSE 'latest_annual' END AS cause,  -- 201
               CASE WHEN fg.any_figures THEN 'fixable' ELSE 'out_of_scope' END AS reason,
               jsonb_build_object('expected', d.expected, 'stored', d.stored,
                                  'elsewhere', d.stored_any - d.stored,  -- 201
                                  'last_filed', d.last_filed)
               || CASE WHEN d.stored > 0 AND NOT (d.expected >= 8 AND d.stored < d.expected / 2)
                       THEN jsonb_build_object('latest_annual', d.latest_annual)
                       ELSE '{}'::jsonb END AS detail  -- 201: the latest_annual cause's
        FROM docs d
        JOIN figs fg ON fg.company_id = d.company_id
        -- 201: is the latest annual report stored under the company's own CIKs?
        CROSS JOIN LATERAL (SELECT d.latest_annual IS NULL OR EXISTS (
                                SELECT 1 FROM bronze.filing_documents x
                                JOIN silver.company_ciks k ON k.cik = x.cik
                                WHERE x.accession_no = d.latest_annual
                                  AND k.company_id = d.company_id) AS stored) a
        WHERE d.stored = 0 OR (d.expected >= 8 AND d.stored < d.expected / 2)
           OR NOT a.stored  -- 201
    ),

    -- statements_exhibit -----------------------------------------------------------------------
    last_10k AS (
        SELECT DISTINCT ON (pf.company_id) pf.company_id, pf.accession_no, pf.filing_date
        FROM pf
        WHERE pf.form = '10-K' AND pf.filing_date >= current_date - 500
          AND EXISTS (SELECT 1 FROM bronze.filing_documents d WHERE d.accession_no = pf.accession_no)
        ORDER BY pf.company_id, pf.filing_date DESC, pf.accession_no DESC
    ),
    ex_found AS (
        SELECT l.company_id, 'statements_exhibit'::text AS kind,
               'ex13'::text AS cause,
               'fixable'::text AS reason,
               jsonb_build_object('accession_no', l.accession_no, 'filed', l.filing_date) AS detail
        FROM last_10k l
        CROSS JOIN LATERAL (
            SELECT x.text, x.char_end - x.char_start AS length
            FROM silver.filing_sections x
            WHERE x.accession_no = l.accession_no AND x.section_key = '8'
            ORDER BY x.parser = 'rust' DESC LIMIT 1) s
        WHERE s.length < 1500
          AND s.text ~* '(exhibit\s*13|annual\s+report\s+to\s+(share|stock)holders)'
          -- doc-fetcher stores a 10-K's EX-13 since 076: then the statements are here
          AND NOT EXISTS (SELECT 1 FROM bronze.filing_exhibits e
                          WHERE e.accession_no = l.accession_no AND e.exhibit_type ~ '^EX-13')
    )

    SELECT * FROM nofig_found
    UNION ALL SELECT * FROM behind_found
    UNION ALL SELECT * FROM rereg_found
    UNION ALL SELECT * FROM short_found
    UNION ALL SELECT * FROM missing_found
    UNION ALL SELECT * FROM docs_found
    UNION ALL SELECT * FROM ex_found
$$;

COMMIT;
