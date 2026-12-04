-- A filing keeps the parts the parser can read (db/DESIGN.md "182"). Found and measured on hermes
-- 2026-12-03, read-only.
--
-- 1. Both parser services parsed a filing's document and exhibits in one go: one part that raised
--    lost them all. 208 stored 8-Ks had no sections, their 246 press releases (2.7 MB) included:
--    196 whose 8-K heads its items in a way rule 2 doesn't read (Red River Bancshares'
--    "Item. 8.01", 81; a bare "2.02" or "2.02: Results of Operations..." line, Business First,
--    Farmers National Banc), 12 whose release holds a character lxml refuses ("&#11;", Intellia's
--    Q3 2026 release). Parser rule 8 now parses each part on its own (filing_parser.main.parts and
--    the Rust service's twin): a part that can't be split or read is left out with a warning.
-- 2. So a filing can now have its exhibits' sections and none of its own, or its own and not an
--    exhibit's. Two rules keep both in sight:
--    - no_sections: none of the document's OWN sections (an exhibit's don't count), the exhibits'
--      count in the detail; missing_core_item stays quiet where no_sections speaks;
--    - exhibit_unread (error): a stored exhibit with no section, in a filing that has sections
--      (none at all: no_sections says it). Detail: the exhibit types.
--    ops.parser_quality_summary (and the status page through ops.public_parser_quality) lists it.
--
-- ops.check_sections_version() stays 95: neither rule changes a stored document's result. On
-- hermes no filing has only exhibit sections and no parsed filing has an exhibit without a section
-- (both 0, 2026-12-03: today a part's failure loses the whole filing), so re-checking the 667,605
-- documents 95 checked (~90 hours, 095's run) would change nothing. The filings the rules are for
-- get sections only by being parsed again, and section-index checks every filing whose sections
-- change with the body below. The 208 are parsed again by the owner's one statement (write-up):
-- no SEC request, a few minutes of parser-backfill.
--
-- Locks on hermes: CREATE OR REPLACE of a function and a view (catalog only). No backout guards
-- ops.check_sections. Undo: 095's ops.check_sections and 072's view.

SET LOCAL lock_timeout = '3s';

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
             ('missing_core_item', 'warning'), ('duplicate_section', 'warning'),
             ('empty_section', 'info')) ch(check_name, severity)
LEFT JOIN ops.section_findings f ON f.check_name = ch.check_name
GROUP BY ch.check_name, ch.severity;
