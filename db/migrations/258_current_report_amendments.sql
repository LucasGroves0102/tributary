-- 8-K/As and 6-K/As are stored, as their originals are (db/DESIGN.md "258"; finding 199, the
-- owner's decision 40). Measured on hermes 2026-12-07, read-only.
--
-- Neither path stored one: the crawl's plan (204) lists the periodic reports' amendments only, and
-- doc-fetcher's live FORMS the original forms, so bronze.filing_documents holds no 8-K/A or 6-K/A
-- (460,264 8-Ks and 16,903 6-Ks). A results release re-filed as an amendment was never read:
-- IAMGOLD's Q2 2024 release is its 6-K/A of 2024-08-08 (0001628280-24-036222, q220246k.htm, dated
-- 2024-06-30), which ops.results_release takes; no 6-K of that period is stored. An amended 8-K
-- had no text for the Events list, search or the reader.
--
-- 1. ops.doc_crawl_plan (204's body, the edits marked 258): an 8-K/A by the 8-K's rule (an item in
--    CRAWL_8K_ITEMS, or none known yet), a 6-K/A by the 6-K's (ops.results_release, rules A-C).
--    doc-fetcher takes both live with the same filters (FETCH_8K_ITEMS; rules A-C, then rule D on
--    the cover) and their originals' exhibits (index.EXHIBITS), and the nightly covers run reads a
--    6-K/A rules A-C reject as a 6-K's. The parsers already read them (forms starting "8-K" and
--    "6-K"), the release reader too (165: 6-K and 6-K/A).
--    In the crawl's window (11 years: filed on or after 2015-12-07) the companies with gold
--    financials filed 11,776 8-K/As and 2,509 6-K/As (since 2024: 3,611 and 924); 8,041 and 382
--    pass the filters (2,609 and 121 since 2024; production's 20 CRAWL_8K_ITEMS), at 3,139 and 177
--    companies (46 of the 8-K/As tracked companies'). The plan's SELECT with this body, inline:
--    8,423 rows in 3.5 and 7.4 s (two runs; 204's: 0, the crawl caught up). So the doc-crawler's
--    next plan, within CRAWL_PLAN_HOURS (6) of the deploy, queues 8,423 targets, none stored or
--    queued before.
--    Budget, modelled from the stored 8-Ks and 6-Ks of the same submission size (log2 buckets of
--    bronze.submission_filings.size_bytes, the window's): about 5,300 8-K/A and 590 6-K/A
--    exhibits, so about 22,800 SEC requests (an index page, the document and each exhibit); about
--    91 MB and 43 MB of gzip bronze (1.26 GB and 0.74 GB of HTML); sections, tables and search
--    rows about 0.23 GB and 0.12 GB before their indexes, scaled by HTML (a stored 8-K filed since
--    2025-06: 205 KB of HTML, 10.2, 6.3 and 20.5 KB of rows; a 6-K: 1,485 KB, 55.6, 54.4 and
--    136.9 KB). At the crawl's pace (its 24 busiest hours since 2026-11-09: 10,487 targets and
--    15,008 files an hour) about an hour for some 14,300 files, then parser-backfill (beside the
--    parser catch-up: 28,393 documents behind and 3,043 in flight, ops.catchup_status) and the
--    hourly section-index.
--    Live: 167 8-K/As and 43 6-K/As came through the feed in the 90 days to 2026-12-06 at those
--    companies (13 and 3 a week): an index request each, the documents of those taken.
--    The release reader reads each stored 6-K/A (parser-index); gold reads its figures as any
--    release's (165-253), where the company's XBRL gives the period none, and best_facts takes the
--    later filed of two releases' figures for one metric and period (their rank is equal): an
--    amended release's, where gold's rules read it. Measured on today's gold (the last of three
--    runs; it moves by a few between them): 772 quarters served from a release have another
--    stored release giving the metric and period, 246 of them another value; at 216 gold serves
--    the later filed, at 30 the earlier (the later in another currency at 8, not the company's
--    release at 5, 253; the 17 others refused by the release rules' other checks, not traced one
--    by one). The 177 companies' gold is due once their 6-K/As are read (ops.company_backlog);
--    the gold catch-up is paused (the owner's rebuild).
-- 2. ops.check_sections (211's body, the edit marked 258): missing_listed_item reads original
--    8-Ks only. EDGAR lists the items an 8-K/A amends, while its document often carries an
--    explanatory note and Item 9.01 alone (an acquisition's statements filed later under 2.01;
--    5,138 of the 8,041 list 9.01, 719 list 2.01): a finding on a listed item it doesn't repeat
--    would name no parser miss. As missing_core_item and cover_only, which read originals only.
--    Nothing stored changes: no 8-K% document but 8-Ks is stored and every missing_listed_item
--    finding is an 8-K's; ops.check_sections_version() stays 95.
--
-- Locks on hermes: CREATE OR REPLACE of two functions (catalog only). No backout guards either.
-- Undo: 204's ops.doc_crawl_plan and 211's ops.check_sections (documents stored stay, as any).

SET LOCAL lock_timeout = '3s';

-- 1. ops.doc_crawl_plan: 204's body, the edits marked 258 ----------------------------------------
CREATE OR REPLACE FUNCTION ops.doc_crawl_plan(p_since date, p_8k_items text[] DEFAULT NULL)
RETURNS int
LANGUAGE plpgsql AS $$
DECLARE
    added int;
BEGIN
    INSERT INTO ops.doc_crawl_targets
        (accession_no, cik, company_id, form, filing_date, report_date, primary_document, items,
         priority)
    SELECT DISTINCT ON (f.accession_no)
           f.accession_no, f.cik, f.company_id, f.form, f.filing_date, f.report_date,
           f.primary_document, h.items, CASE WHEN c.tracked THEN 0 ELSE 1 END
    FROM silver.filings f
    JOIN silver.companies c ON c.company_id = f.company_id
    LEFT JOIN bronze.submission_filings h
           ON h.accession_no = f.accession_no AND h.cik = f.cik
    WHERE (f.form IN ('10-K', '10-K/A', '10-Q', '10-Q/A', '8-K',
                      '20-F', '20-F/A', '40-F', '40-F/A', '6-K',  -- 095
                      '8-K/A', '6-K/A')  -- 258: by their originals' rules below
           -- 204: transition reports, once the owner turns them on (their backfill's budget)
           OR (f.form IN ('10-KT', '10-KT/A', '10-QT', '10-QT/A')
               AND (SELECT k.transition_reports FROM ops.doc_crawl_control k)))
      AND f.filing_date >= p_since
      AND EXISTS (SELECT 1 FROM gold.quarterly_financials q WHERE q.company_id = f.company_id)
      AND (f.form NOT IN ('8-K', '8-K/A') OR p_8k_items IS NULL OR h.items IS NULL  -- 258
           OR regexp_split_to_array(btrim(h.items), '\s*,\s*') && p_8k_items)
      -- 095: a 6-K only when the filing index says it is a results release; one the nightly
      -- submissions load hasn't brought yet waits for it; 258: a 6-K/A likewise
      AND (f.form NOT IN ('6-K', '6-K/A')
           OR ops.results_release(h.report_date, h.filing_date, c.fiscal_year_end,
                                  h.primary_document, h.primary_doc_description))
      AND NOT EXISTS (SELECT 1 FROM bronze.filing_documents d
                      WHERE d.accession_no = f.accession_no)
    ORDER BY f.accession_no, c.tracked DESC, f.primary_document IS NULL, f.cik
    ON CONFLICT (accession_no) DO NOTHING;
    GET DIAGNOSTICS added = ROW_COUNT;
    UPDATE ops.doc_crawl_control SET planned_at = now();
    RETURN added;
END
$$;
-- 2. ops.check_sections: 211's body, the edit marked 258 -----------------------------------------
CREATE OR REPLACE FUNCTION ops.check_sections(p_accessions text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    n integer;
    v integer := ops.check_sections_version();
BEGIN
    DELETE FROM ops.section_findings WHERE accession_no = ANY(p_accessions);

    WITH docs AS MATERIALIZED (
        SELECT d.accession_no, d.form
        FROM bronze.filing_documents d
        WHERE d.accession_no = ANY(p_accessions)
    ),
    s AS MATERIALIZED (
        SELECT DISTINCT ON (x.accession_no, x.section_key)
               x.accession_no, d.form, x.section_key, x.parser, octet_length(x.text) AS bytes,
               CASE WHEN octet_length(x.text) <= 80 THEN x.text END AS short_text
        FROM silver.filing_sections x
        JOIN docs d ON d.accession_no = x.accession_no
        ORDER BY x.accession_no, x.section_key, x.parser = 'rust' DESC, x.parsed_at DESC
    ),
    keys AS MATERIALIZED (  -- set-based per document: no lookup into s per document and key
        SELECT accession_no, array_agg(section_key) AS keys,
               count(*) FILTER (WHERE section_key NOT LIKE 'EX-%') AS own,  -- 182
               count(*) FILTER (WHERE section_key LIKE 'EX-%') AS exhibits
        FROM s GROUP BY accession_no
    ),
    findings AS (
        SELECT accession_no, 'invalid_key' AS check_name, 'error' AS severity,
               jsonb_build_object('keys', (array_agg(section_key ORDER BY section_key))[1:20],
                                  'count', count(*)) AS detail
        FROM s
        WHERE NOT ops.section_key_valid(form, section_key)
        GROUP BY accession_no
        UNION ALL
        SELECT d.accession_no, 'missing_core_item', 'warning',
               jsonb_build_object('missing', m.missing)
        FROM docs d
        JOIN keys k ON k.accession_no = d.accession_no  -- none at all: no_sections says it
                   AND k.own > 0  -- 182: none of its own either
        CROSS JOIN LATERAL (
            SELECT array_agg(c.k ORDER BY c.o) AS missing
            FROM unnest(ops.core_section_keys(d.form)) WITH ORDINALITY c(k, o)
            WHERE c.k <> ALL(k.keys)
        ) m
        WHERE m.missing IS NOT NULL
          -- a 10-K or 20-F laid out by a cross-reference index (GE, Intel) numbers no items (095:
          -- 20-F too), and a 20-F with no Item heading is one section keyed 20-F (parser rule 12c)
          AND NOT (d.form IN ('10-K', '20-F') AND EXISTS (
                       SELECT 1 FROM silver.filing_sections x
                       WHERE x.accession_no = d.accession_no
                         AND x.text ~* 'cross[- ]?reference (index|table)'))
          AND NOT (d.form = '20-F' AND '20-F' = ANY(k.keys))
        UNION ALL
        SELECT accession_no, 'empty_section', 'info',
               jsonb_build_object('keys', (array_agg(section_key ORDER BY section_key))[1:20],
                                  'count', count(*))
        FROM s
        WHERE (bytes = 0
               OR short_text ~* '^(item|part)\s+[0-9ivx]{1,4}[a-z]?(\.\s?[0-9]{1,2})?[[:space:].:\-–—]*$')
          AND NOT (form ~ '^10-K' AND section_key = '6')  -- removed in 2021: "Item 6. [Reserved]"
        GROUP BY accession_no
        UNION ALL
        SELECT accession_no, 'duplicate_section', 'warning',
               jsonb_build_object('keys', (array_agg(k ORDER BY k))[1:20])
        FROM (  -- the same text under two keys: hashed only where two sections' sizes are equal
            SELECT DISTINCT x.accession_no, unnest(array_agg(x.section_key)) AS k
            FROM (SELECT accession_no, bytes FROM s WHERE bytes > 200
                  GROUP BY accession_no, bytes HAVING count(*) > 1) g
            JOIN s a ON a.accession_no = g.accession_no AND a.bytes = g.bytes
            JOIN silver.filing_sections x ON x.accession_no = a.accession_no
                                         AND x.section_key = a.section_key AND x.parser = a.parser
            GROUP BY x.accession_no, md5(x.text)
            HAVING count(*) > 1
        ) d
        GROUP BY accession_no
        UNION ALL
        -- 182: none of the document's own; its exhibits' sections are counted in the detail
        SELECT d.accession_no, 'no_sections', 'error',
               CASE WHEN k.exhibits > 0 THEN jsonb_build_object('exhibits', k.exhibits)
                    ELSE '{}'::jsonb END
        FROM docs d
        LEFT JOIN keys k ON k.accession_no = d.accession_no
        WHERE coalesce(k.own, 0) = 0
        UNION ALL
        -- 182: a stored exhibit the parser couldn't read (parser rule 8 leaves it out alone)
        SELECT e.accession_no, 'exhibit_unread', 'error',
               jsonb_build_object('exhibits', array_agg(e.exhibit_type ORDER BY e.exhibit_type))
        FROM bronze.filing_exhibits e
        JOIN keys k ON k.accession_no = e.accession_no  -- none at all: no_sections says it
        WHERE e.exhibit_type <> ALL(k.keys)
        GROUP BY e.accession_no
        UNION ALL
        -- 199: an 8-K without a section for an item EDGAR's index lists for it (9.01 aside), when
        -- no section's title names it either (a combined heading, "Item 2.02 Results ... and Item
        -- 7.01 Regulation FD Disclosure", is one section keyed by its first item)
        SELECT d.accession_no, 'missing_listed_item', 'warning',
               jsonb_build_object('missing', m.missing, 'listed', l.listed)
        FROM docs d
        JOIN keys k ON k.accession_no = d.accession_no  -- none at all: no_sections says it
                   AND k.own > 0
        CROSS JOIN LATERAL (
            SELECT regexp_split_to_array(btrim(f.items), '\s*,\s*') AS listed
            FROM bronze.submission_filings f
            WHERE f.accession_no = d.accession_no AND f.items IS NOT NULL AND btrim(f.items) <> ''
            LIMIT 1
        ) l
        CROSS JOIN LATERAL (
            SELECT array_agg(i.item ORDER BY i.o) AS missing
            FROM unnest(l.listed) WITH ORDINALITY i(item, o)
            WHERE i.item NOT IN ('9.01', '') AND i.item <> ALL(k.keys)
              AND NOT EXISTS (SELECT 1 FROM silver.filing_sections x
                              WHERE x.accession_no = d.accession_no
                                AND x.section_key NOT LIKE 'EX-%'
                                AND strpos(x.title, i.item) > 0)
        ) m
        -- 258: an original 8-K's: an amendment carries only what it amends (EDGAR lists the
        -- items it amends; its document often heads only Item 9.01 or an explanatory note), as
        -- missing_core_item and cover_only read originals only
        WHERE d.form = '8-K' AND m.missing IS NOT NULL
        UNION ALL
        -- 199 (the second re-survey): a 10-K's or 10-Q's core item followed by text in no
        -- section, over 5,000 characters and over 3 times the item's own (a Part line ended it:
        -- parser rules 4 and 20); the served parser's rows (rust's when it has any). Detail: the
        -- items and the characters left out, no text (invariants.py text_between, its twin).
        SELECT g.accession_no, 'text_between', 'warning',
               jsonb_build_object('keys', array_agg(g.section_key ORDER BY g.char_start),
                                  'characters', sum(g.gap))
        FROM (SELECT x.accession_no, d.form, x.section_key, x.char_start,
                     x.char_end - x.char_start AS chars,
                     lead(x.char_start) OVER w - x.char_end AS gap
              FROM silver.filing_sections x
              JOIN docs d ON d.accession_no = x.accession_no
              JOIN (SELECT y.accession_no,
                           CASE WHEN bool_or(y.parser = 'rust') THEN 'rust' ELSE 'python' END
                               AS parser
                    FROM silver.filing_sections y
                    JOIN docs e ON e.accession_no = y.accession_no
                    GROUP BY y.accession_no) p ON p.accession_no = x.accession_no
                                              AND p.parser = x.parser
              WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%')
                AND x.section_key NOT LIKE 'EX-%'
              WINDOW w AS (PARTITION BY x.accession_no ORDER BY x.char_start)) g
        WHERE g.gap > 5000 AND g.gap > 3 * g.chars
          AND g.section_key = ANY(CASE WHEN g.form LIKE '10-K%' THEN ARRAY['1', '1A', '7', '8']
                                       ELSE ARRAY['I-1', 'I-2'] END)
        GROUP BY g.accession_no
        UNION ALL
        -- 210 (the third re-survey): most of a 10-K's or 10-Q's (211: or a 20-F's) printed
        -- figures in no section:
        -- more than half its printed facts (at least 50, dei aside) on the served parser's row
        -- (rust's when it has one) lie outside its own sections. Detail: the counts, and how many
        -- lie before its first section and after its last, no values (invariants.py
        -- figures_outside, its twin).
        SELECT d.accession_no, 'figures_outside', 'warning',
               jsonb_build_object('facts', c.facts, 'outside', c.outside, 'before', c.before,
                                  'after', c.after)
        FROM docs d
        JOIN keys k ON k.accession_no = d.accession_no  -- none at all: no_sections says it
                   AND k.own > 0
        CROSS JOIN LATERAL (
            SELECT y.parser, y.facts FROM silver.printed_facts y
            WHERE y.accession_no = d.accession_no
            ORDER BY y.parser = 'rust' DESC LIMIT 1
        ) p
        CROSS JOIN LATERAL (
            SELECT min(x.char_start) AS first, max(x.char_end) AS last
            FROM silver.filing_sections x
            WHERE x.accession_no = d.accession_no AND x.parser = p.parser
              AND x.section_key NOT LIKE 'EX-%'
        ) r
        CROSS JOIN LATERAL (
            SELECT count(*) AS facts, count(*) FILTER (WHERE NOT f ? 'k') AS outside,
                   count(*) FILTER (WHERE NOT f ? 'k' AND (f->>'a')::int < r.first) AS before,
                   count(*) FILTER (WHERE NOT f ? 'k' AND (f->>'a')::int >= r.last) AS after
            FROM jsonb_array_elements(p.facts) f
            WHERE f->>'c' NOT LIKE 'dei:%'
        ) c
        WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%' OR d.form LIKE '20-F%')  -- 211: 20-F
          AND c.facts >= 50 AND c.outside * 2 > c.facts
        UNION ALL
        -- 211: a 40-F stored as its cover: its sections, its exhibits' included, hold under 50,000
        -- characters on the served parser's rows ('rust' > 'python'), so its annual information
        -- form, MD&A and statements (exhibits, numbered as the filer likes: doc-fetcher's
        -- index.FORTY_F) are not stored. Detail: the characters and the exhibit sections
        -- (invariants.py cover_only, its twin).
        SELECT d.accession_no, 'cover_only', 'warning',
               jsonb_build_object('characters', c.chars, 'exhibits', k.exhibits)
        FROM docs d
        JOIN keys k ON k.accession_no = d.accession_no  -- none at all: no_sections says it
                   AND k.own > 0
        CROSS JOIN LATERAL (
            SELECT sum(length(x.text)) AS chars
            FROM silver.filing_sections x
            WHERE x.accession_no = d.accession_no
              AND x.parser = (SELECT max(y.parser) FROM silver.filing_sections y
                              WHERE y.accession_no = d.accession_no)
        ) c
        WHERE d.form = '40-F' AND c.chars < 50000
    )
    INSERT INTO ops.section_findings (accession_no, check_name, severity, detail)
    SELECT accession_no, check_name, severity, detail FROM findings
    ON CONFLICT DO NOTHING;
    GET DIAGNOSTICS n = ROW_COUNT;

    INSERT INTO ops.section_checks AS c (accession_no, form, version, checked_at, sections,
                                         findings)
    SELECT d.accession_no, d.form, v, now(),
           (SELECT count(DISTINCT x.section_key) FROM silver.filing_sections x
            WHERE x.accession_no = d.accession_no),
           (SELECT count(*) FROM ops.section_findings f WHERE f.accession_no = d.accession_no)
    FROM bronze.filing_documents d
    WHERE d.accession_no = ANY(p_accessions)
    ON CONFLICT (accession_no) DO UPDATE
    SET form = EXCLUDED.form, version = EXCLUDED.version, checked_at = EXCLUDED.checked_at,
        sections = EXCLUDED.sections, findings = EXCLUDED.findings;

    RETURN n;
END
$$;
