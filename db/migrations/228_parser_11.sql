-- Parser version 11 and its re-parse, scoped to what it changes (db/DESIGN.md "228"): finding 142,
-- 10-Ks whose Item 1 (Business) the parser lost, so the company had no business profile and no
-- peers by business. Found and measured on hermes 2026-12-04, read-only.
--
-- Version 11 (services/parser/src/filing_parser/sections.py, the Rust parser the same). Of the 239
-- 10-Ks filed 2024-2026 whose missing_core_item finding names Item 1 alone, version 10 still
-- leaves 84 without it (30, 29, 25 a year); version 11 leaves one. (Of the 59 whose finding names
-- other items too, version 10 gives 36 their Item 1 and version 11 changes none.)
-- 1. Rule 3: when the heading right before the first repeat's start is the form's first item (key
--    "1", a 10-Q's "I-1") and the only heading before it with that key, the body starts there; not
--    when the start has that key too (it is then that item's own body heading after its contents
--    entry: a 10-K's first two Item headings, a 10-Q contents listing Item 1 alone; a review's
--    case, none measured). Procter & Gamble's contents list "PART I Item 1. Business" (a Part
--    heading), Valaris' "PART I ITEM 1." over "BUSINESS", River Financial's "PART I." over
--    "Business": the body's "Item 1. Business." was no repeat, 1A was the first, and Item 1 (14,285
--    characters of P&G's FY2026 10-K) was in no section. 37 of the 84 (and 4 that rule 18c fixes
--    too): Trane, Prudential, Allegion, IDEX, Casey's, First Citizens, Rexford, Gladstone Land,
--    Capitol Federal.
-- 2. Rule 18c: Item 1 written "ITEM I. BUSINESS", "ITEM l.", "ITEM1.", "Items 1.Business", "ITEM.
--    1", "ITEM - 1." read when titled as Item 1, only in a document where rule 2 or 18a/b read an
--    Item heading (rule 9's documents keep their reading), never a line naming another item number
--    after a comma (Interparfums' 10-Qs: "Items 1. Legal Proceedings, 3. Defaults ..." in Part II,
--    read as Item 1, cut Item 5 short; 14 stored, outside the scope). 28 of the 84: PulteGroup,
--    Village Super Market, Columbia Financial, Healthcare Services, HubSpot, Herc, Horizon, Gevo,
--    Eos, FB Financial.
-- 3. Rule 15 for a 10-K's Item 1: placed by the body's Part I heading when the contents list Item
--    1 and the body heads none (Hamilton Insurance's "Part I" / "BUSINESS", BioCardia's "PART I.
--    BUSINESS", Horizon's "fITEM1."; 186,431 characters of Hamilton's FY2025 10-K). 14 of the 84.
--    Left: Western New England Bancorp's FY2024 10-K (a cross-reference "Item 1A. Risk Factors -
--    ..." inside 1C is rule 3's first repeat: another shape).
-- The twelve companies the finding named (P&G, Prudential, PulteGroup, Trane, Casey's, Allegion,
-- IDEX, Herc, First Citizens, Rexford, Valaris, Healthcare Services): 71 of their 72 10-Ks since
-- 2021 gain Item 1 (IDEX's FY2020 one had it), nothing else changes. 24 companies without a
-- gold.business_profiles row gain the 10-K a profile reads (filed within 1,100 days, Item 1 of
-- 3,000 characters or more), all with gold financials. No regression: on 150 random 10-Ks and
-- 10-K/As filed since 2021 (md5 order) one changes (Eos 2024, gains Item 1); on 100 random 10-Qs
-- and 10-Q/As four, all right (Waterstone's "Item l." gains I-1, 94,819 characters; Tarsus', ICU
-- Medical's and Weis's I-1 start at their own "Item I." / "Item1." / "ITEM I -" heading, not the
-- Part I line or the balance sheet's title). Nothing else changed in any document run (the 239, the
-- 72, the 250 random, 300 from the scope below: every one of the 142 that changed gains or moves
-- Item 1 / I-1). Re-run with the two guards above (2026-12-04, all 838 documents of these runs):
-- the same 142 change, identically.
--
-- The catch-up (ops.parser_catchup): below 11 a document is due when version 11 changes it,
-- scope_11: (a) a 10-K or 10-K/A without section 1 but with section 1A, 1B, 1C, 2, 3 or 4 (1,060);
-- (b) a 10-Q or 10-Q/A without I-1 (6,863); (c) a 10-Q or 10-Q/A whose I-1 text starts on no Item
-- line (rule 15 placed it: 9,402). Union 17,325 (39.1 GB of HTML, 153,313 section rows), 7,775 of
-- them in 185's scope already: 9,550 more (123 by (a) only, 1,022 (b), 8,405 (c); 21.85 GB of
-- HTML), the scope's selection 10.6 s. Every one of the 142 changed documents above is in it. On
-- 100 sampled from each clause 13, 10 and 7 change (a 10-K +53,600 characters, a 10-Q without I-1
-- +69,200, (c) +1,400 a document).
-- 185 counted a document no version gave sections as version p_version - 1: at 11 its 477 8-Ks
-- (rule 16) would never be due. Here it is never above 9.
-- Budget: with 185 (hermes runs 9; both deploy together), 43,385 documents due (185's 33,835 at 10
-- plus 9,550; 82.8 GB of HTML read), 14.5 hours at the catch-up's 3,000 an hour; 228 alone 3.2
-- hours. The whole selection 103.7 s (185's at 10: 91.7 s, same day). Storage, against hermes:
-- about 1,500 of the 17,325 change (13%, 10%, 7% by clause; about 700 of the 9,550 outside 185's
-- scope, 8.8M characters), about 56M characters of new section text (0.12 GB at 2.2 bytes a
-- character of sections, passages and tables) and their section rows rewritten (dead until
-- autovacuum); every one rewrites its tables (0.50 GB) and printed facts (0.09 GB), dead until
-- autovacuum. Section-index and passages re-index only the changed (new parsed_at): about 1,500
-- documents' sections.
-- The parser kind is PAUSED here: the owner unpauses it once the budget is OK'd
--   UPDATE ops.catchup SET paused = false WHERE kind = 'parser';
-- New filings are parsed at 11 as they arrive either way.
--
-- Locks on hermes: CREATE OR REPLACE of ops.parser_catchup (catalog only); one ops.catchup row.
-- Undo: 185's body of ops.parser_catchup (the function only; nothing else changes).

SET LOCAL lock_timeout = '3s';

-- 185's body, the edits marked 228; a document below p_version is due only when that version
-- changes it: below 8 always, version 9's scope (166), version 10's (185) and version 11's (228),
-- any document for a later version unless it scopes itself.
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
        -- parsed it; 228: never above 9, so version 10's 8-Ks (185's rule 16) stay due at 11
        SELECT f.accession_no, least(p_version - 1, 9)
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
    ), scope_10 AS MATERIALIZED (  -- what 10 changes (185): rules 16, 4, 3, 17, 18, 12, 10d, 19,
                                   -- 4 again, 20, 21, 22, 23, 4's running page headers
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
        SELECT s.accession_no  -- rule 12b: a 20-F's section 3 holding "Risk" "Factors" or "(D)"
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '20-F%' AND s.section_key = '3'
          AND s.text ~* '(risk[^\n]{0,3}\n[^\n]{0,3}factors|\(\s*d\s*\)\s*risk\s+factors)'
        UNION
        SELECT s.accession_no  -- rule 10d: a 20-F title that is the start of its item's
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        JOIN (VALUES  -- sections.py TITLES_20F
                ('1', 'identity of directors, senior management and advisers'),
                ('1', 'identity of directors, senior management and advisors'),
                ('2', 'offer statistics and expected timetable'), ('3', 'key information'),
                ('4', 'information on the company'), ('4A', 'unresolved staff comments'),
                ('5', 'operating and financial review and prospects'),
                ('6', 'directors, senior management and employees'),
                ('7', 'major shareholders and related party transactions'),
                ('8', 'financial information'), ('9', 'the offer and listing'),
                ('10', 'additional information'),
                ('11', 'quantitative and qualitative disclosures about market risk'),
                ('11', 'quantitative and qualitative disclosure about market risk'),
                ('11', 'quantitative and qualitative disclosures about market risks'),
                ('12', 'description of securities other than equity securities'),
                ('13', 'defaults, dividend arrearages and delinquencies'),
                ('13', 'defaults, dividends arrearages and delinquencies'),
                ('14', 'material modifications to the rights of security holders and use of proceeds'),
                ('14', 'material modifications to the rights of securities holders and use of proceeds'),
                ('15', 'controls and procedures'), ('16A', 'audit committee financial expert'),
                ('16B', 'code of ethics'), ('16C', 'principal accountant fees and services'),
                ('16C', 'principal accounting fees and services'),
                ('16D', 'exemptions from the listing standards for audit committees'),
                ('16E', 'purchases of equity securities by the issuer and affiliated purchasers'),
                ('16E', 'purchase of equity securities by the issuer and affiliated purchasers'),
                ('16F', 'change in registrant''s certifying accountant'),
                ('16F', 'changes in registrant''s certifying accountant'),
                ('16G', 'corporate governance'), ('16H', 'mine safety disclosure'),
                ('16H', 'mine safety disclosures'),
                ('16I', 'disclosure regarding foreign jurisdictions that prevent inspections'),
                ('16J', 'insider trading policies'), ('16J', 'insider trading policy'),
                ('16K', 'cybersecurity'), ('17', 'financial statements'),
                ('18', 'financial statements'), ('19', 'exhibits')
             ) t (item, title) ON t.item = s.section_key
        WHERE d.form LIKE '20-F%'
          AND t.title LIKE regexp_replace(lower(translate(s.title, '’‘', '''''')), '\s+', ' ', 'g')
                           || ' %'
        UNION
        -- rules 19 and 3: an 8-K with a section headed by a cross-reference (its title starts
        -- lower-case, "&", "(" or "Item": "including Exhibit 99.1, shall not ..."), or without a
        -- section for an item EDGAR lists for it (9.01 aside)
        SELECT k.accession_no
        FROM (SELECT s.accession_no, array_agg(s.section_key) AS keys,
                     bool_or(s.section_key NOT LIKE 'EX-%'
                             AND s.title ~ '^([a-z&(]|[Ii][Tt][Ee][Mm])') AS xref
              FROM silver.filing_sections s
              JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
              WHERE d.form LIKE '8-K%'
              GROUP BY s.accession_no) k
        WHERE k.xref OR EXISTS (
            SELECT 1 FROM bronze.submission_filings f
            WHERE f.accession_no = k.accession_no AND f.items IS NOT NULL
              AND NOT array_remove(array_remove(
                      regexp_split_to_array(btrim(f.items), '\s*,\s*'), '9.01'), '') <@ k.keys)
        UNION
        SELECT s.accession_no  -- a 10-Q with a Part I section after a Part II section
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-Q%'
        GROUP BY s.accession_no
        HAVING max(s.char_start) FILTER (WHERE s.part = 'I')
               > min(s.char_start) FILTER (WHERE s.part = 'II')
        UNION
        -- rule 4: a page header naming the Part of the items before any Part heading ended an
        -- item: text between two Part I sections of a 10-Q, or between a 10-K's Part-less section
        -- and the next, of its item's Part
        SELECT x.accession_no
        FROM (SELECT s.accession_no, d.form, s.part, s.item, s.char_end,
                     lead(s.part) OVER w AS next_part, lead(s.char_start) OVER w AS next_start
              FROM silver.filing_sections s
              JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
              WHERE d.form LIKE '10-K%' OR d.form LIKE '10-Q%'
              WINDOW w AS (PARTITION BY s.accession_no, s.parser ORDER BY s.char_start)) x
        WHERE x.next_start > x.char_end
          AND ((x.form LIKE '10-Q%' AND x.part = 'I' AND x.next_part = 'I')
            OR (x.form LIKE '10-K%' AND x.part IS NULL
                AND x.next_part = CASE
                    WHEN substring(x.item FROM '^[0-9]+')::int BETWEEN 1 AND 4 THEN 'I'
                    WHEN substring(x.item FROM '^[0-9]+')::int BETWEEN 5 AND 9 THEN 'II'
                    WHEN substring(x.item FROM '^[0-9]+')::int BETWEEN 10 AND 14 THEN 'III'
                    WHEN substring(x.item FROM '^[0-9]+')::int BETWEEN 15 AND 16 THEN 'IV' END))
        UNION
        -- rule 20: a Part line that reads as a sentence ended an item: over 2,000 characters
        -- between two of a 10-K's or 10-Q's sections, or a 10-Q's Items 3 or 4 keyed Part II
        -- before its II-1
        SELECT x.accession_no
        FROM (SELECT s.accession_no, s.char_end,
                     lead(s.char_start) OVER w AS next_start
              FROM silver.filing_sections s
              JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
              WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%') AND s.section_key NOT LIKE 'EX-%'
              WINDOW w AS (PARTITION BY s.accession_no, s.parser ORDER BY s.char_start)) x
        WHERE x.next_start - x.char_end > 2000
        UNION
        SELECT s.accession_no
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-Q%'
        GROUP BY s.accession_no, s.parser
        HAVING min(s.char_start) FILTER (WHERE s.section_key IN ('II-3', 'II-4'))
               < min(s.char_start) FILTER (WHERE s.section_key IN ('II-1', 'II-1A', 'II-2'))
        UNION
        -- rule 21: a 10-K or 10-Q whose sections (exhibits aside) hold under 20,000 characters
        -- while more than half its printed facts (at least 50, dei aside) lie in none
        SELECT p.accession_no
        FROM silver.printed_facts p
        JOIN bronze.filing_documents d ON d.accession_no = p.accession_no
        WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%')
          AND (SELECT count(*) >= 50 AND count(*) FILTER (WHERE NOT f ? 'k') * 2 > count(*)
               FROM jsonb_array_elements(p.facts) f
               WHERE f->>'c' NOT LIKE 'dei:%')
          AND coalesce((SELECT sum(s.char_end - s.char_start) FROM silver.filing_sections s
                        WHERE s.accession_no = p.accession_no AND s.parser = p.parser
                          AND s.section_key NOT LIKE 'EX-%'), 0) < 20000
        UNION
        SELECT s.accession_no  -- rule 22: an 8-K item number keyed in a 10-K, 10-Q or 20-F
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%' OR d.form LIKE '20-F%')
          AND s.item ~ '^[0-9]{1,2}\.[0-9]{2}$'
        UNION
        SELECT s.accession_no  -- rule 23: a lettered item kept as its number, "(a). Risk Factors",
                               -- "A Risk Factors"
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE ((d.form LIKE '10-K%' AND s.section_key IN ('1', '4', '7', '9'))
               OR (d.form LIKE '10-Q%' AND s.section_key = 'II-1'))
          AND s.title ~ '^(\( ?[A-Ca-c]\)|[A-Ca-c][.\s])'
        UNION
        -- (n), rule 23 outside the other clauses: the stored 10-Ks and 10-Qs with a lettered item
        -- line ("Item 1(a)", "ITEM 1.A") in their sections' text that version 10 changes for the
        -- better (165 by this survey's rules, 16 by version 10's earlier ones), listed: the text
        -- search takes 3.7 minutes, and new filings are parsed at 10 as they arrive
        SELECT v.accession_no FROM (VALUES
            ('0000063754-16-000071'), ('0000063754-16-000089'), ('0000063754-16-000095'),
            ('0000063754-17-000020'), ('0000063754-17-000042'), ('0000063754-17-000057'),
            ('0000063754-18-000014'), ('0000063754-18-000044'), ('0000063754-18-000087'),
            ('0000063754-19-000066'), ('0000063754-19-000127'), ('0000063754-19-000170'),
            ('0000109380-21-000236'), ('0000776867-20-000011'), ('0000776867-21-000006'),
            ('0000950170-22-002524'), ('0000950170-22-008947'), ('0000950170-22-016034'),
            ('0000950170-23-005522'), ('0000950170-24-023841'), ('0000950170-25-035151'),
            ('0001047469-15-009397'), ('0001079973-23-000671'), ('0001079973-24-000220'),
            ('0001079973-26-000196'), ('0001104659-25-104003'), ('0001104659-26-019178'),
            ('0001104659-26-052124'), ('0001171843-15-006374'), ('0001171843-26-001908'),
            ('0001185185-25-001886'), ('0001185185-26-000047'), ('0001185185-26-001198'),
            ('0001185185-26-005398'), ('0001193125-16-473754'), ('0001193125-16-585806'),
            ('0001193125-16-619107'), ('0001193125-23-060052'), ('0001193125-23-105143'),
            ('0001193125-26-258284'), ('0001213900-19-014875'), ('0001213900-19-022270'),
            ('0001213900-22-011347'), ('0001213900-25-022387'), ('0001213900-26-034000'),
            ('0001213900-26-035526'), ('0001228454-16-000018'), ('0001228454-16-000020'),
            ('0001228454-16-000022'), ('0001228454-17-000005'), ('0001228454-17-000007'),
            ('0001228454-17-000009'), ('0001228454-18-000006'), ('0001228454-18-000012'),
            ('0001228454-19-000002'), ('0001228454-19-000010'), ('0001228454-19-000013'),
            ('0001228454-20-000010'), ('0001228454-21-000028'), ('0001228454-21-000036'),
            ('0001228454-21-000053'), ('0001228454-22-000024'), ('0001228454-22-000029'),
            ('0001228454-22-000034'), ('0001228454-24-000006'), ('0001228454-24-000009'),
            ('0001228454-24-000012'), ('0001228454-25-000007'), ('0001228454-25-000011'),
            ('0001228454-25-000015'), ('0001228454-26-000006'), ('0001387131-16-004992'),
            ('0001387131-17-002072'), ('0001387131-18-001267'), ('0001387131-19-002804'),
            ('0001437749-16-031113'), ('0001437749-16-041398'), ('0001437749-17-008438'),
            ('0001437749-17-014109'), ('0001437749-17-018695'), ('0001437749-18-009033'),
            ('0001437749-18-019676'), ('0001437749-19-008995'), ('0001437749-19-015814'),
            ('0001437749-19-021747'), ('0001477932-26-006614'), ('0001493152-21-032028'),
            ('0001493152-24-042532'), ('0001493152-26-004338'), ('0001516912-18-000021'),
            ('0001516912-18-000026'), ('0001553350-21-000524'), ('0001553350-21-001030'),
            ('0001553350-22-000161'), ('0001553350-22-000444'), ('0001553350-22-000900'),
            ('0001553350-23-000125'), ('0001553350-23-000419'), ('0001553350-24-000019'),
            ('0001558370-18-004577'), ('0001558370-18-006833'), ('0001558370-18-008897'),
            ('0001558370-19-004561'), ('0001558370-19-007581'), ('0001558370-19-010275'),
            ('0001558370-21-002771'), ('0001558370-21-006066'), ('0001558370-21-009716'),
            ('0001558370-21-014431'), ('0001558370-22-001362'), ('0001558370-22-002452'),
            ('0001558370-22-007218'), ('0001558370-22-012043'), ('0001558370-22-016134'),
            ('0001558370-22-016916'), ('0001558370-23-000986'), ('0001558370-23-001423'),
            ('0001558370-23-003241'), ('0001558370-23-007974'), ('0001558370-23-013059'),
            ('0001558370-23-017315'), ('0001558370-24-001256'), ('0001558370-24-006454'),
            ('0001558370-24-010523'), ('0001558370-25-001395'), ('0001558370-25-006048'),
            ('0001558370-25-009841'), ('0001562762-18-000327'), ('0001562762-24-000069'),
            ('0001562762-25-000054'), ('0001571949-16-000029'), ('0001571949-17-000006'),
            ('0001571949-17-000009'), ('0001571949-17-000011'), ('0001571949-18-000007'),
            ('0001571949-18-000011'), ('0001571949-18-000014'), ('0001571949-19-000006'),
            ('0001571949-19-000008'), ('0001571949-19-000012'), ('0001571949-19-000015'),
            ('0001609253-16-000213'), ('0001609253-16-000305'), ('0001609253-16-000354'),
            ('0001609253-17-000065'), ('0001609253-17-000128'), ('0001609253-18-000058'),
            ('0001609253-18-000111'), ('0001609253-18-000162'), ('0001609253-19-000066'),
            ('0001609253-19-000122'), ('0001609253-19-000154'), ('0001615774-16-008159'),
            ('0001615774-17-004181'), ('0001615774-17-006346'), ('0001615774-18-007796'),
            ('0001615774-18-012306'), ('0001615774-19-007328'), ('0001628280-19-013190'),
            ('0001628280-24-012902'), ('0001628280-25-014738'), ('0001628280-26-017346'),
            ('0001641172-25-011165'), ('0001641172-25-024669'), ('0001654954-25-004836'),
            ('0001701756-25-000103'), ('0001701756-25-000158'), ('0001787306-22-000014'),
            ('0001789940-21-000007'), ('0001829126-21-007909'), ('0001829126-21-014180'),
            ('0001834376-23-000008'), ('0001834376-24-000086'), ('0001834376-25-000003'),
            ('0001834376-25-000010'), ('0001834376-25-000074'), ('0001834376-26-000013'),
            ('0001834376-26-000022'), ('0001834376-26-000054'), ('0001903596-26-000024'),
            ('0001903596-26-000081')
        ) v (accession_no)
        UNION
        -- (o), rule 4: a section headed by a running page header, its first line an Item heading
        -- and "|" or "/", or a title then " - ", " – ", " — " and more, "(cont" or a page number
        SELECT s.accession_no
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%') AND s.section_key NOT LIKE 'EX-%'
          AND substring(left(s.text, 300) FROM '^[^\n]*') ~* ('^items?\s*[0-9]{1,2}[a-z]?[ .:–—-]*'
                  '([|/]|[^ .:–—|/-].*(\s[–—-]\s\S|\(cont|\s[0-9]+$))')
    ), scope_11 AS MATERIALIZED (  -- what 11 changes (228): rules 3, 18c and 15 (a 10-K's item 1)
        SELECT s.accession_no  -- (a) a 10-K without section 1 but with another Part I item
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-K%'
        GROUP BY s.accession_no
        HAVING NOT bool_or(s.section_key = '1')
           AND bool_or(s.section_key IN ('1A', '1B', '1C', '2', '3', '4'))
        UNION
        SELECT s.accession_no  -- (b) a 10-Q without section I-1
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-Q%'
        GROUP BY s.accession_no
        HAVING NOT bool_or(s.section_key = 'I-1')
        UNION
        SELECT s.accession_no  -- (c) a 10-Q whose I-1 starts on no Item line: rule 15 placed it
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-Q%' AND s.section_key = 'I-1'
          AND left(s.text, 40) !~* '^items?[\s.:–—-]*(1|i|l)([^a-z0-9]|$)'
    ), due AS MATERIALIZED (
        SELECT o.accession_no FROM old o
        WHERE o.version < 8 OR p_version > 11  -- 228: 11 scopes itself
           OR (o.version < 9 AND o.accession_no IN (SELECT accession_no FROM scope_9))
           OR (o.version < 10 AND o.accession_no IN (SELECT accession_no FROM scope_10))
           OR (p_version >= 11 AND o.version < 11  -- 228 (the tests of 9 and 10 call it at theirs)
               AND o.accession_no IN (SELECT accession_no FROM scope_11))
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
