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
-- 3. Rule 3 (the final survey, 2026-12-03): in a 10-K an item's own next heading is no repeat
--    (Avis's contents name no items, so "ITEM 15. EXHIBITS" then "ITEM 15(A)(1)" ended them and
--    items 1-14 were stored nowhere, on every Avis 10-K since 2022: 300 10-Ks at 99 filers since
--    2015), and a 10-Q's items before any Part heading are Part I as in rule 4 (Elanco's and
--    NW Natural's contents list Part I's items before a Part heading, keyed "?-1"; the first repeat
--    was Part II's Item 1 and Part I, statements and MD&A, was stored nowhere: 2,363 10-Qs with no
--    invalid_key finding).
-- 4. Rule 17: a 10-K's Item 1 heading titled as the financial statements, and a Part I heading
--    at most 50 characters before it, are dropped (Zircon's and Blue Line's statements, inside
--    Item 8, headed "PART I / Item 1. Financial Statements": rule 5 kept that as Item 1 and the
--    Business text was in no section; 356 10-Ks).
-- 5. Rule 18: Item headings rule 2 doesn't read, kept when titled as their item: a number run
--    into its title ("ITEM 8FINANCIAL STATEMENTS": California Resources' 10-Ks and 10-Qs since
--    2024 stored their contents' items only) and combined items ("Items 1 and 2. Business and
--    Properties": Norfolk Southern's and Silver Bull's 10-Ks had no Business; Emerson's 10-Q
--    "Items 2 and 3." no MD&A).
--    On 210 random stored documents (60 10-Ks, 10 10-K/As, 90 10-Qs, 20 20-Fs, 30 8-Ks) 4
--    change, all fixed; on 14 10-Ks with a statements-titled Item 1, 14 (13 keep the statements
--    in a section; one, whose statements open with a Part I heading and no item, leaves them out).
--
-- The re-parse: ops.parser_catchup (166's body, the edits marked 185) re-queues below version 10
-- only what 10 changes: (a) an 8-K with a no_sections finding and no sections (the catch-up never
-- listed a document without section rows: now one counts as parsed by the version before this one,
-- so a later unscoped version re-queues it, whatever its form); (b) a 10-Q with a Part I section
-- after a Part II section (on the 320 recorded 10-Qs it held all 26 that change, and 2 that don't);
-- (c) a 10-K or 10-Q with a missing_core_item finding (rules 3 and 18 change documents that lose
-- core items: 15 of 100 sampled from (c) change; the 8 rule-18 documents found are all in it); (d)
-- a 10-K whose section 1 is titled as the financial statements (rule 17). Version 9's scope and
-- anything below 8 as before; a later version scopes nothing unless its migration adds its own
-- rule. On hermes: (a) and (b) 1,136 documents (477 8-Ks, 659 of 133,757 10-Qs; 1.6 GB of HTML
-- read), the selection 7 s; (c) and (d) 8,970 more (1,993 10-Ks and 6,667 10-Qs with a missing core
-- item, 367 10-Ks; 1.1 GB of stored HTML), their selection 2.3 s. About 10,100 documents: 3.4 hours
-- at the catch-up's 3,000 an hour. Storage, against the parser hermes runs: 15% of (c) change (9 of
-- 40 10-Ks, +30,000 characters a scoped 10-K; 6 of 60 10-Qs, +9,400 a scoped 10-Q) and all of (d)
-- (+40,000): about 140M characters of new section text, at hermes' 2.2 bytes a character of
-- sections, search passages and tables about 0.3 GB more, with about 1 GB of rows rewritten (dead
-- until autovacuum) for the ~1,500 that change and 0.17 GB of printed-facts rows rewritten for
-- every one; plus (a)'s 372 8-Ks' new sections (0.9 MB of text on the recorded copies) and their
-- search passages. An 8-K that still yields none is `failed` in ops.catchup_status (requested over
-- a day ago, still behind), not `behind`: no alert.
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
    ), scope_10 AS MATERIALIZED (  -- what version 10 changes (185): rules 16, 4, 3, 17, 18
        SELECT f.accession_no
        FROM ops.section_findings f
        JOIN bronze.filing_documents d ON d.accession_no = f.accession_no
        WHERE f.check_name = 'no_sections' AND d.form LIKE '8-K%'
        UNION
        SELECT f.accession_no  -- rules 3 and 18: a 10-K or 10-Q missing a core item
        FROM ops.section_findings f
        JOIN bronze.filing_documents d ON d.accession_no = f.accession_no
        WHERE f.check_name = 'missing_core_item' AND (d.form LIKE '10-K%' OR d.form LIKE '10-Q%')
        UNION
        SELECT s.accession_no  -- rule 17: a 10-K whose Item 1 is titled as the statements
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-K%' AND s.section_key = '1'
          AND s.title ~* '^[^A-Za-z0-9]*((consolidated|condensed|interim) )*financial statements'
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
