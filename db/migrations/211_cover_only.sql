-- cover_only (warning; the third re-survey, 2026-12-03): a 40-F stored as its cover. A 40-F's own
-- document is a cover; its annual information form, MD&A and statements are exhibits (095),
-- numbered as the filer likes, and doc-fetcher kept only EX-99.x until 2026-12-03 (index.FORTY_F
-- now: EX-1 and EX-2 at Royal Bank of Canada and FirstService, EX-1.1 to 1.3 at Pan American
-- Silver, EX-13.1 to 13.3 at TransCanada PipeLines). Nothing reported it: the 40-F's core-key rule
-- (095) is met by the cover alone. A 40-F (not an amendment, which may carry one consent) with
-- sections of its own whose sections, its exhibits' included, hold under 50,000 characters on the
-- served parser's rows. Detail: the characters and the exhibit sections, no text. On hermes it
-- fires on 121 of 1,199 stored 40-Fs (22 filers; 96 with no exhibit; 12 filed since 2025), all
-- under 35,000 characters; the next stored 40-F holds 96,835. Of the 22 filers' latest such 40-F
-- indexes (read 2026-12-03) 21 list exhibits doc-fetcher now keeps (CAE's Type column adds a word,
-- "EX-99.1 AIF": the type is its first word); CIBC's "EX-99.B3(A)" types are no section key.
-- Precision Drilling, Descartes, Baytex, Quarterhill and Flutter type several exhibits plain
-- "EX-99", of which only the first is stored (bronze.filing_exhibits is keyed by type: the owner's
-- call, write-up). Orion Digital's and BriaCell's 2021 40-Fs hold only certifications and consents,
-- their annual report incorporated from earlier 6-Ks: as the filing says, they stay findings.
--
-- figures_outside (210) reads 20-Fs too (the fourth re-survey, 2026-12-03): a 20-F laid out as the
-- annual report with a cross-reference index to the form's items (Stellantis, Unilever, HSBC, ING,
-- BP, ASML, Ecopetrol) has its items read from the index, so its text and every printed figure lie
-- in no section, and 210 looked at 10-Ks and 10-Qs alone. On hermes 92 stored 20-Fs (31 filers)
-- and 4 20-F/As (3) fire, 18 filed since 2025-06; 30 had no finding of any kind (missing_core_item
-- spares a cross-reference index layout); in each at least 99.9% of its printed facts (339 or
-- more) lie outside its sections, and in every other 20-F with 50 or more at most 3.3% (4,860;
-- 4,691 20-Fs and 458 20-F/As with printed facts, their reads 3.5 s).
--
-- ops.check_sections_version() stays 95, as in 199 and 210. The owner checks the stored 40-Fs once
-- after the deploy (write-up: one statement over the 1,335 40-Fs and 40-F/As, its reads 2.2 s on
-- hermes, 129 finding rows), then runs `doc-fetcher-exhibits --form 40-F --cover-only` (121 index
-- requests plus one per exhibit, about 700; about 0.2 GB stored and parsed); the re-parse re-checks
-- each 40-F that gained exhibits.
--
-- Locks on hermes: CREATE OR REPLACE of a function and a view (catalog only). No backout guards
-- ops.check_sections. Undo: 210's ops.check_sections and view.

SET LOCAL lock_timeout = '3s';

-- 210's body, the edits marked 211.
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
        WHERE d.form LIKE '8-K%' AND m.missing IS NOT NULL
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


CREATE OR REPLACE VIEW ops.parser_quality_summary AS
SELECT ch.check_name, ch.severity, count(f.accession_no) AS documents,
       (SELECT count(*) FROM ops.section_checks) AS documents_checked,
       (SELECT max(checked_at) FROM ops.section_checks) AS last_checked_at
FROM (VALUES ('invalid_key', 'error'), ('no_sections', 'error'), ('exhibit_unread', 'error'),
             ('missing_core_item', 'warning'), ('missing_listed_item', 'warning'),
             ('text_between', 'warning'), ('figures_outside', 'warning'),
             ('cover_only', 'warning'), ('duplicate_section', 'warning'),
             ('empty_section', 'info')) ch(check_name, severity)
LEFT JOIN ops.section_findings f ON f.check_name = ch.check_name
GROUP BY ch.check_name, ch.severity;
