-- Parser version 10 and its re-parse, scoped to what it changes (db/DESIGN.md "185"). Found and
-- measured on hermes 2026-12-03, read-only.
--
-- Version 10 (services/parser/src/filing_parser/sections.py, the Rust parser the same):
-- 1. Rule 16: an 8-K whose items are headed "Item. 2.02", "Item:", "Item2.02", "Items 5.02" or a
--    bare "5.02." had no sections when rule 2 found no Item heading in it: 477 stored 8-Ks (a
--    no_sections finding each), about 45 a year. Run through version 10, 372 are read (every key
--    a valid 8-K item); 105
--    stay without (72 forms whose items are still unread, "Item 502"; 28 whose filer typed the
--    release as the 8-K document; 5 empty).
-- 2. Rule 4: a cross-reference that begins a line ("Part I, Item 1A of our Annual Report") no
--    longer sets an earlier Part: in Stereotaxis' 10-Q that line cut Part II Item 1's last
--    sentence, its risk factors read I-1A and took in items 2-4 (I-2 to I-4 being Part I's), its
--    items 5 and 6 read I-5 and I-6. On 120 10-Qs with an invalid_key finding 23 change; on 200
--    random 10-Qs 3; on 100 random 10-Ks and 400 8-Ks with sections none.
--
-- The re-parse: ops.parser_catchup (166's body, the edits marked 185) re-queues below version 10
-- only what 10 changes: (a) an 8-K with a no_sections finding and no sections (the catch-up never
-- listed a document without section rows: now one counts as parsed by the version before this
-- one, so a later unscoped version re-queues it, whatever its form); (b) a 10-Q with a Part I
-- section after a Part II section (on the 320 recorded 10-Qs it held all 26 that change, and 2 that
-- don't). Version 9's scope and anything below 8 as before; a later version scopes nothing unless
-- its migration adds its own rule. On hermes: 1,136 documents (477 8-Ks, 659 of 133,757 10-Qs;
-- 1.6 GB of HTML read), the selection 7 s; under an hour at the catch-up's 3,000 an hour; storage
-- about that of the sections the 10-Qs have now plus the 372 8-Ks' new ones (0.9 MB of text on
-- the recorded copies) and their search passages. An 8-K that still yields none is `failed` in
-- ops.catchup_status (requested over a day ago, still behind), not `behind`: no alert.
-- The parser kind is PAUSED here: the owner unpauses it once the budget is OK'd
--   UPDATE ops.catchup SET paused = false WHERE kind = 'parser';
-- New filings are parsed at 10 as they arrive either way.
--
-- Locks on hermes: CREATE OR REPLACE of ops.parser_catchup (catalog only); one ops.catchup row.
-- Undo: 166's body of ops.parser_catchup (the function only; nothing else changes).

SET LOCAL lock_timeout = '3s';

-- 166's body, the edits marked 185; a document below p_version is due only when that version
-- changes it: below 8 always, version 9's scope (166) and version 10's (185), any document for a
-- later version unless it scopes itself.
CREATE OR REPLACE FUNCTION ops.parser_catchup(p_version integer, p_since timestamptz,
                                              p_limit integer, p_outbox integer,
                                              p_in_flight integer, p_crawl_busy integer)
RETURNS TABLE (behind bigint, in_flight bigint, failed bigint, oldest date, queued bigint)
LANGUAGE sql AS $$
    WITH old AS MATERIALIZED (
        SELECT s.accession_no, min(ops.parser_version_number(s.parser_version)) AS version
        FROM silver.filing_sections s
        GROUP BY s.accession_no
        HAVING min(ops.parser_version_number(s.parser_version)) < p_version
        UNION ALL
        -- 185: a document no version gave sections, as if the version before this one had
        -- parsed it
        SELECT f.accession_no, p_version - 1
        FROM ops.section_findings f
        WHERE f.check_name = 'no_sections'
          AND NOT EXISTS (SELECT 1 FROM silver.filing_sections s
                          WHERE s.accession_no = f.accession_no)
    ), scope_9 AS MATERIALIZED (  -- what version 9 changes (166): printed facts and rule 15
        SELECT x.accession_no FROM bronze.filing_xbrl x WHERE x.status = 'ok'
        UNION
        SELECT d.accession_no FROM bronze.filing_documents d WHERE d.form IN ('20-F', '20-F/A')
        UNION
        SELECT f.accession_no
        FROM ops.section_findings f
        JOIN bronze.filing_documents d ON d.accession_no = f.accession_no
        WHERE f.check_name = 'missing_core_item' AND d.form LIKE '10-Q%'
    ), scope_10 AS MATERIALIZED (  -- what version 10 changes (185): rules 16 and 4
        SELECT f.accession_no
        FROM ops.section_findings f
        JOIN bronze.filing_documents d ON d.accession_no = f.accession_no
        WHERE f.check_name = 'no_sections' AND d.form LIKE '8-K%'
        UNION
        SELECT s.accession_no  -- a 10-Q with a Part I section after a Part II section
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-Q%'
        GROUP BY s.accession_no
        HAVING max(s.char_start) FILTER (WHERE s.part = 'I')
               > min(s.char_start) FILTER (WHERE s.part = 'II')
    ), due AS MATERIALIZED (
        SELECT o.accession_no FROM old o
        WHERE o.version < 8 OR p_version > 10
           OR (o.version < 9 AND o.accession_no IN (SELECT accession_no FROM scope_9))
           OR (o.version < 10 AND o.accession_no IN (SELECT accession_no FROM scope_10))
    ), docs AS MATERIALIZED (
        SELECT d.accession_no, d.filed, t.status, t.published_at,
               t.accession_no IS NOT NULL AS targeted,
               coalesce(t.status = 'done' AND (t.published_at IS NULL
                                               OR t.published_at >= p_since), false) AS requested
        FROM due o
        JOIN bronze.filing_documents d ON d.accession_no = o.accession_no
        LEFT JOIN ops.doc_crawl_targets t ON t.accession_no = o.accession_no
        WHERE EXISTS (SELECT 1 FROM silver.company_ciks k WHERE k.cik = d.cik)
    ), room AS (
        SELECT CASE
            WHEN (SELECT count(*) FROM ops.doc_crawl_targets
                  WHERE status IN ('pending', 'claimed')) >= p_crawl_busy THEN 0
            ELSE greatest(0, least(
                p_limit,
                p_outbox - (SELECT count(*) FROM ops.doc_crawl_targets
                            WHERE status = 'done' AND published_at IS NULL),
                p_in_flight - (SELECT count(*) FROM docs WHERE requested
                               AND published_at > now() - interval '1 day')))
            END AS n
    ), pick AS MATERIALIZED (
        SELECT accession_no, targeted FROM docs
        WHERE NOT requested AND coalesce(status, 'done') NOT IN ('pending', 'claimed')
        ORDER BY filed, accession_no
        LIMIT (SELECT n FROM room)
    ), requeued AS (
        UPDATE ops.doc_crawl_targets t SET status = 'done', published_at = NULL
        FROM pick p WHERE p.targeted AND t.accession_no = p.accession_no
        RETURNING t.accession_no
    ), added AS (
        INSERT INTO ops.doc_crawl_targets AS t
            (accession_no, cik, company_id, form, filing_date, report_date, primary_document, items,
             priority, status, finished_at, published_at, last_error, files)
        SELECT d.accession_no, d.cik, k.company_id, d.form, d.filed, d.period_of_report,
               d.document_name, h.items, CASE WHEN c.tracked THEN 0 ELSE 1 END, 'done',
               d.fetched_at, NULL, 'already stored', 0
        FROM pick p
        JOIN bronze.filing_documents d ON d.accession_no = p.accession_no
        JOIN silver.company_ciks k ON k.cik = d.cik
        JOIN silver.companies c ON c.company_id = k.company_id
        LEFT JOIN bronze.submission_filings h ON h.accession_no = d.accession_no AND h.cik = d.cik
        WHERE NOT p.targeted
        ON CONFLICT (accession_no) DO NOTHING
        RETURNING t.accession_no
    ), queued AS (
        SELECT (SELECT count(*) FROM requeued) + (SELECT count(*) FROM added) AS n
    )
    SELECT count(*) FILTER (WHERE NOT d.requested AND p.accession_no IS NULL),
           count(*) FILTER (WHERE d.requested AND (d.published_at IS NULL
                                                   OR d.published_at > now() - interval '1 day'))
               + (SELECT n FROM queued),
           count(*) FILTER (WHERE d.requested AND d.published_at <= now() - interval '1 day'),
           min(d.filed) FILTER (WHERE NOT d.requested AND p.accession_no IS NULL),
           (SELECT n FROM queued)
    FROM docs d
    LEFT JOIN pick p ON p.accession_no = d.accession_no
$$;

-- The owner's OK of the measured budget comes first (header).
UPDATE ops.catchup SET paused = true WHERE kind = 'parser';
