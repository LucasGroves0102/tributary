-- Segment gold read a filing as the company that stored it, not the one its XBRL names, read an
-- annual report's year under Q4's dates as the member's Q4, and merged two lines of one filing that
-- share a label (db/DESIGN.md "230"). Found by the segments survey, re-measured on hermes
-- 2026-12-04, read-only, by running this body inline beside 200's.
--
-- gold.refresh_segment_financials: 200's body, the edits marked 230.
-- 1. A filing's segments belong to the company its XBRL names, as gold.usable_facts reads every
--    other fact (050's lent/borrowed, gold.filed_by). Combined 10-Ks and 10-Qs stored under a
--    subsidiary's CIK put the parent's segments on the subsidiary: Entergy Arkansas served Entergy
--    Corp's Utility revenue, 4,352,903,000 for Q3 2026 (0000065984-26-000325), NSTAR Electric
--    Eversource's, EIDP Corteva's. On hermes 7 subsidiaries (Entergy Arkansas, NSTAR Electric,
--    EIDP, Union Electric, Consumers Energy, PNM, Pacific Gas & Electric) lose all 1,860 quarter
--    and 1,575 TTM rows; their parents gain 1,780 and 1,555 (the rest their own filings already
--    give; 25 and 22 of TXNM's change only labels). Southern California Edison's
--    filings carry no segment facts: Edison stays at none. The segments job (segments.py) now
--    refreshes the company each extract's XBRL names as well as the filer's.
-- 2. An annual report's figure for a quarter equal (within 0.1%) to a year of the member ending
--    within 7 days, or to the year the same filing gives the company, ranks after the derived
--    quarter (gold's year under Q4's dates, 172 and 215). L3Harris' FY2025 10-K gives Communication
--    Systems' 5,673M as the year and as Q4: Q4 reads 1,483M derived (5,673M less the nine months'
--    4,190M); FY2024's 5,459M reads 1,437M; HF Sinclair's Transportation Fuels Q4 2024 22,235M
--    reads 4,993M. With no nine months to derive from it stays (a member with revenue only in Q4
--    has its year in its Q4), unless the member has a figure above zero earlier that year of a
--    metric never below zero: then it can't be Q4. Such a figure equal to the company's year, the
--    member having no year of its own, is read as the member's year: Tractor Supply's FY2025 10-K
--    gives its one segment's year only under Q4's dates, so Q4 2025 revenue reads 3,898,320,000
--    derived, not 15,524,046,000 (depreciation 127,763,000, not 494,011,000; on hermes no other
--    figure is so). Else it isn't read. It reaches 24 companies: 73 quarters change value at 15
--    (2 more change filings only), 275 TTM change. Scored against the member's 10-Q quarters on
--    either side, 69 move closer, 4 farther (small filers' lumpy lines).
-- 3. Two QNames under one label key are two members when every filing that gives both for one
--    period and tag gives values more than half apart (CarMax's kmx:OtherDomain 10.3M and
--    kmx:OtherMember 403M for six months, both "Other", gold kept 10.3M; Dragonfly's OEM
--    7,122,000 and 2,588). 3 companies: CarMax's second line (33 quarters), Dragonfly's OEM (8
--    values: Q4 2024 -5,526,690 reads 6,236,000, its 10-Q quarters 1.6M-5.6M read 6.7M-10.7M) and
--    its stray QName as its own member (11), BWXT's Nuclear Services Group (22 added, 8 move to
--    it). Splitting at any difference above 0.1% (16 companies) made worse quarters where one line
--    is split across two QNames or segment and external revenue share a label (B. Riley's Auction
--    and Liquidation Q4 2021 5.7M to -14.5M, Martin Midstream's Transportation Q4 2020 30.1M to
--    16.3M beside 35-45M quarters; 6 derived quarters below zero became 12): not shipped.
--
-- Inline on hermes over all 3,927 companies with segment facts or a filing that names them: 34
-- change (14, 17 and 3 above), every other company's rows are identical (a random 60 among them
-- checked first). Reads take 15-35% longer per company: Rayonier (4,559 facts, the most) 149-192 ms
-- against 133-140 ms, Zoetis 141-173 against 126-133, UGI 150-188 against 124-142.
--
-- Rebuild (the owner's call): stored segment gold changes only as companies refresh (new facts).
-- The 34 companies' refresh reads in 6.1 s on hermes and rewrites their 14,024 rows in place (about
-- as many after: storage unchanged); gold.refresh_segments re-checks them in the same call:
--   SELECT gold.refresh_segments(ARRAY['0000007323', '0000008947', '0000013372', '0000030554',
--       '0000065984', '0000072741', '0000075488', '0000081023', '0000100826', '0000201533',
--       '0000202058', '0000811156', '0000916365', '0001001907', '0001002910', '0001004980',
--       '0001031308', '0001108426', '0001111711', '0001137091', '0001140102', '0001170010',
--       '0001398805', '0001419951', '0001486957', '0001527702', '0001556593', '0001577670',
--       '0001755672', '0001816581', '0001847986', '0001915657', '0002020795', '0002026478']);
--
-- Considered for #79's positive side and not shipped (DESIGN.md): taking nine months a later 10-Q
-- restated as filed by the year's day (Pentair's Flow Q4 2025 818.7M would read 394.4M). It
-- changes 2,146 derived quarters at over 700 companies; of the 1,423 revenue ones with reported
-- quarters on both sides, 879 move closer and 544 farther (DuPont's Asia Pacific Q4 2025 419M to
-- -2,380M: its 10-K had already recast the year). 231's check names such quarters instead.
--
-- Locks on hermes: one function (catalog only). Backout: db/backout/segments_entity_230.sql (200's
-- body); after it, refresh the same 34 companies.

SET LOCAL lock_timeout = '3s';

-- gold.refresh_segment_financials: 200's body, the edits marked 230 ----------------------------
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
    WITH RECURSIVE own AS (  -- 230 (1): the facts its own CIKs filed
        SELECT k.company_id, f.*, t.priority, m.additive
        FROM silver.company_ciks k
        JOIN silver.segment_facts f ON f.cik = k.cik
        JOIN silver.segment_metric_tags t ON t.metric = f.metric AND t.tag = f.concept
        JOIN silver.segment_metrics m ON m.metric = f.metric AND m.unit = f.unit
        WHERE k.company_id = v_company AND f.axis <> 'total'  -- 062
    ),
    -- 230 (1): a filing's segments belong to the company its XBRL names, as gold.usable_facts
    -- reads its other facts (050). lent: the company's own CIK stored a filing whose XBRL names
    -- another company's CIK, one of the filing's filers (Entergy Corp's 10-Qs under Entergy
    -- Arkansas); borrowed: another CIK stored a filing whose XBRL names one of the company's.
    -- Silver keeps the SEC's CIK (filer_cik, the EDGAR link).
    lent AS MATERIALIZED (
        SELECT x.accession_no
        FROM (SELECT DISTINCT o.accession_no FROM own o) a
        JOIN bronze.filing_xbrl x ON x.accession_no = a.accession_no
        JOIN silver.company_ciks e ON e.cik = x.entity_cik
        WHERE x.entity_cik <> x.cik AND e.company_id <> v_company
          AND gold.filed_by(x.accession_no, x.entity_cik)
    ),
    borrowed AS MATERIALIZED (
        SELECT v_company AS company_id, f.*, t.priority, m.additive
        FROM silver.company_ciks k
        JOIN bronze.filing_xbrl x ON x.entity_cik = k.cik AND x.cik <> k.cik
        JOIN silver.segment_facts f ON f.accession_no = x.accession_no
        JOIN silver.segment_metric_tags t ON t.metric = f.metric AND t.tag = f.concept
        JOIN silver.segment_metrics m ON m.metric = f.metric AND m.unit = f.unit
        WHERE k.company_id = v_company AND f.axis <> 'total'
          AND NOT EXISTS (SELECT 1 FROM silver.company_ciks o
                          WHERE o.cik = x.cik AND o.company_id = v_company)
          AND gold.filed_by(x.accession_no, x.entity_cik)
    ),
    read AS (
        SELECT * FROM own WHERE accession_no NOT IN (SELECT l.accession_no FROM lent l)
        UNION ALL
        SELECT * FROM borrowed
    ),
    -- 230 (2): an annual report's figure for a quarter that is a year: equal (within 0.1%) to a
    -- year some report gives the member, ending within 7 days, or to the year the same filing
    -- gives the company (gold's year under Q4's dates, 172/215). L3Harris' FY2025 10-K gives
    -- Communication Systems' 5,673M for the year and for Q4. Ranked after the derived quarter, so
    -- where the year and nine months are filed, the quarter is their difference. Where they
    -- aren't, it stays (a member with revenue only in Q4 has its year in its Q4) unless the member
    -- has a figure above zero earlier in that year, of a metric never below zero: then it can't
    -- be the quarter. Such a figure equal to the company's year, with no year of the member's
    -- own, is read as the member's year (year_start: the company's year's first day), so its Q4
    -- is the year less the nine months (Tractor Supply's FY2025 10-K gives its one segment's
    -- year, 15,524,046,000, under Q4's dates only: Q4 reads 3,898,320,000); else it isn't read.
    years_as_quarters AS MATERIALIZED (
        SELECT y.fact_id, y.impossible,
               CASE WHEN NOT y.by_member THEN y.total_start END AS year_start
        FROM (
            SELECT q.fact_id,
                   q.metric IN ('revenue', 'capex', 'depreciation_amortization') AND EXISTS (
                       SELECT 1 FROM read b
                       WHERE b.axis = q.axis AND b.member = q.member AND b.metric = q.metric
                         AND b.unit = q.unit AND b.value > 0 AND b.period_type <> 'annual'
                         AND b.period_start >= q.period_end - 371
                         AND b.period_end <= q.period_start + 6) AS impossible,
                   EXISTS (SELECT 1 FROM read a
                           WHERE a.period_type = 'annual' AND a.axis = q.axis
                             AND a.member = q.member AND a.metric = q.metric
                             AND a.unit = q.unit AND abs(a.period_end - q.period_end) <= 7
                             AND abs(a.value - q.value) <= 0.001 * abs(q.value)) AS by_member,
                   (SELECT min(c.period_start) FROM silver.segment_facts c
                    WHERE c.accession_no = q.accession_no AND c.concept = q.concept
                      AND c.unit = q.unit AND c.axis_qname = '' AND c.member = ''
                      AND c.period_end = q.period_end AND c.period_type = 'annual'
                      AND c.value = q.value) AS total_start
            FROM read q
            WHERE q.period_type = 'quarter' AND q.form LIKE '10-K%' AND q.additive
              AND q.value <> 0
        ) y
        WHERE y.by_member OR y.total_start IS NOT NULL
    ),
    facts AS (
        SELECT r.*,
               regexp_replace(lower(replace(r.member_label, '&', ' and ')), '[^a-z0-9]+', '',
                              'g') AS label_key,
               -- 200: a 10-Q's figure dated as a whole year ranks after an annual report's
               r.period_type = 'annual' AND r.form LIKE '10-Q%' AS q_year,
               r.fact_id IN (SELECT y.fact_id FROM years_as_quarters y) AS year_as_quarter  -- 230
        FROM (
            SELECT * FROM read
            WHERE fact_id NOT IN (SELECT y.fact_id FROM years_as_quarters y WHERE y.impossible)
            UNION ALL  -- 230 (2): the member's year under Q4's dates, read as its year
            SELECT r.company_id, r.fact_id, r.cik, r.accession_no, r.form, r.filed, r.metric,
                   r.concept, r.axis, r.axis_qname, r.member, r.member_label, r.unit,
                   y.year_start, r.period_end, 'annual', r.value, r.decimals, r.ingested_at,
                   r.priority, r.additive
            FROM read r
            JOIN years_as_quarters y ON y.fact_id = r.fact_id
            WHERE y.impossible AND y.year_start IS NOT NULL
        ) r
    ),
    -- 230 (3): two QNames under one label key (the label is the QName's words: "Domain" and
    -- "Segment" drop out) are two members, not one, when every filing that gives both for one
    -- period and tag gives values more than half apart: two lines, not one figure (CarMax's
    -- kmx:OtherDomain 10.3M and kmx:OtherMember 403M for six months, both "Other"; Dragonfly's
    -- OEM 7,122,000 and 2,588). Closer values stay one member, the first QName in a filing as
    -- before: a figure rounded twice (UNFI's 6,068,000,000 and 6,067,307,000), segment and
    -- external revenue (Martin Midstream), or a filer that splits one line across two QNames in
    -- one filing (B. Riley), where two members made worse quarters (header). Renames by equal
    -- values (1b) still apply.
    split AS MATERIALIZED (
        SELECT axis, label_key
        FROM (SELECT axis, label_key,
                     (max(value) - min(value))
                         / nullif(greatest(abs(max(value)), abs(min(value))), 0) AS apart
              FROM facts
              GROUP BY axis, label_key, accession_no, metric, concept, unit, period_start,
                       period_end
              HAVING count(DISTINCT member) > 1) g
        GROUP BY axis, label_key
        HAVING min(apart) > 0.5
    ),
    keyed AS (  -- 1a: one QName per label key, the one filed most recently
        -- 062: the first member in 053's DISTINCT ON order, as a window, not a join back to facts
        SELECT f.*, first_value(f.member) OVER (
                   PARTITION BY f.company_id, f.axis, f.label_key,
                                CASE WHEN s.label_key IS NOT NULL THEN f.member END  -- 230 (3)
                   ORDER BY f.filed DESC, f.accession_no DESC, f.member) AS canon
        FROM facts f
        LEFT JOIN split s ON s.axis = f.axis AND s.label_key = f.label_key  -- 230 (3)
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
                 q_year, year_as_quarter, filed DESC, accession_no DESC, cik, member  -- 200, 230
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
               ARRAY[accession_no] AS source_accessions, ingested_at, priority,
               year_as_quarter  -- 230
        FROM best
        WHERE period_type = 'quarter'
        UNION ALL
        SELECT company_id, axis, final_member, metric, prev_end + 1, period_end, value, unit,
               'derived', concept, axis_qname, accession_no, cik, form, filed,
               ARRAY[prev_accession, accession_no], ingested_at, priority, false
        FROM same_basis  -- 053
    ),
    quarters AS (
        SELECT DISTINCT ON (company_id, axis, final_member, metric, period_end) *
        FROM candidates
        ORDER BY company_id, axis, final_member, metric, period_end,
                 year_as_quarter, priority,  -- 230 (2)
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
