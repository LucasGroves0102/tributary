-- Parser version 12 and its re-parse, scoped to what it changes (db/DESIGN.md "262"): findings
-- 200 (a 20-F's 3.D heading after an en space), 203 (Item 7 started at the contents' MD&A line)
-- and 204 (a sentence wrapped onto an "Item N" line kept as the item's heading). Found and
-- measured on hermes 2026-12-07, read-only.
--
-- Version 12 (services/parser/src/filing_parser/sections.py, the Rust parser the same):
-- 1. Rule 12: a 20-F's 3.D heading after an en or em space ("Item 3.D. Risk Factors",
--    POSCO's) or run in ("Item 3.DRisk Factors", "3.DRISK FACTORS"; "DR" as written, never
--    "dRisk" or "(D)RISK") is read; a sub-item run into its title ("Item 4.BBusiness Overview",
--    Coincheck's contents' "Item 4AUnresolved") is a sub-item (rule 12a), no item heading.
-- 2. Rule 7: with a line of the table of contents in the stretch, Item 7 no longer starts at the
--    contents' "Management's Discussion and Analysis" and runs over Items 1-6 (Deere's FY2025
--    10-K: 129,230 characters; JPMorgan). The contents' line still counts toward the stretch (a
--    10-K whose MD&A follows in its annual report has one line of its own there); Item 7 starts
--    at the first line outside it from its own start on, from its end on when it is stopped (the
--    section after it, starting where it ends, has a heading titled for its item and under 2,000
--    characters or no "discussion and analysis": its MD&A is elsewhere); none, or a text under
--    2,000 characters (FedEx's financial section's own contents), and Item 7 stays its own. Not
--    stopped, it starts at its own start (Lifetime Brands' MD&A after its "Item 7A"), and with
--    its own title line the only one runs to the first stop after it (Southern's, AmBase's MD&A).
-- 3. Rule 24: an Item heading that reads as a sentence going on: 24-1, its text after the number
--    starts lower-case with a word that is no item's title's first word, no label ("a.") or
--    answer ("none"; "Item 1A of this Report", "Item 10 is incorporated"), a quoted title then
--    lower-case text or a list (Capital City's "Item 1. “Business”; (b)"), or closes a quotation
--    and goes on; 24-2, the item's whole title (or nothing) then a line going on, after a line
--    ending in "," or a lower-case word or "See" (never "Table of Contents" or "None": lululemon's,
--    Dover's, KeyCorp's real headings), and not right after a heading's own line (Madison's
--    "part" / "I – financial information" / "Item" / "1. Financial Statements."). So is the Part
--    line right before one ("Refer to" / "Part II," / "Item 5,"). Rule 4 leaves one out of the body
--    when its key is no key of the form or the body heads that key with a title of its item, and
--    keeps it while rule 5 would otherwise keep a sentence or an untitled heading for the key
--    (Morgan Stanley's FY2015 "Item 1." inside its Risk Factors; a 10-Q's by the item of its
--    key's Part, First BanCorp's "ITEM 2. MANAGEMENT'S" in Part I), when the last heading of the
--    body so far is a Part heading, another of rule 24's or none (its text never joins a kept
--    one's: First BanCorp's MD&A after "Part II" / "presents,"), and when its text would be in no
--    section and rule 5 keeps no heading of its key (Pure Cycle's 10-Q's "Item 8"); with no Item
--    heading left all stay. Left out, it still ends the item before (no running header of it
--    after) and every span (rule 5), so which heading a key keeps is version 11's unless that was
--    the sentence; kept, it opens no item. Rule 3 counts it as any other heading unless only such
--    headings repeat a key (InnSuites' "See" / "Item 1 for related discussion"), and then leaves
--    out of the body an untitled heading before version 11's start whose key a later heading
--    titles (InnSuites' "Item 7A" / "GENERAL" over its MD&A); rule 15 takes it for no contents
--    entry.
--    Geron's FY2025 10-K: Item 1 and 1A started at "ITEM 1.BUSINESS" and "ITEM 1A. RISK FACTORS"
--    again (General Mills, Alexandria, Carlyle, GE Vernova, Popular, Coronado, Cal-Maine alike).
-- Measured (old 11 and new 12 Python parsers on stored documents read from hermes, 2026-12-07):
-- the whole scope below as listed on hermes at 23:24 UTC (3,176 documents) and 4,607 outside it
-- (the findings', the reviews' and random samples): 2,125 change, all in the scope; none
-- outside. No document loses a key its form has; text moved and where it went:
-- services/parser/DESIGN.md "parser v12".
--
-- The catch-up (ops.parser_catchup): below 12 a document is due when version 12 changes it,
-- scope_12: (a) a 20-F whose section 3 holds such a 3.D line, or a section titled by a sub-item
-- run in ("BBusiness"); (b) a 10-K whose Item 7 starts with the MD&A line before every other
-- section (rule 7 took a line before the body: every document rule 7's change reaches); (c) a
-- 10-K or 10-Q section whose first 400 characters read as rule 24's 24-1 (c1), or as 24-2 (c2)
-- unless the section ending where it starts ends on a line that ends no sentence (a page
-- header: stored sections don't hold a Part line or the contents before a document's first
-- item, so those stay in). Rules 3, 4 and 5 act on rule 24's headings only, so they need no
-- clause of their own. The SQL copies sections.py's TITLES_10K and TITLES_10Q titles and rule
-- 24's skipped run and reading-on tests: a change to either changes both (a new version's
-- migration). On hermes (2026-12-07 23:23 UTC): 3,176 documents at 827 CIKs (1,272 10-K, 1,884
-- 10-Q, 20 20-F; 7.35 GB of HTML, 44,665 section rows): (a) 20, (b) only 217, c1 only 2,215, c2
-- only 666, the rest 58 in two or three. Parsed old and new, 2,125 of them change and 1,051
-- don't (the scope reads section heads, not the parse: a superset).
-- (c) shares one read of the section heads (2,228,567) with 185's (o), a parallel scan: 54 s
-- with each of r and l2 tested once (two r and three l2 tests took 86 s: Postgres inlines the
-- lateral subqueries and computes r again for each), 185's (o) alone 32 s (22:55-23:04 UTC).
-- The whole selection 135 s at 12 (228's at 11 the same hour: 106 s); with hash and merge joins
-- off 141 s (228's: 117 s; 23:14-23:22 UTC).
-- The version 11 catch-up has drained (0 behind, 90 in flight, 2026-12-07 22:44 UTC). Of the
-- 3,176: 971 are at 11 (the 11 run re-parsed them) and 2,205 below 11 that 11 leaves (parsed
-- once, at 12); none is due at 11 too. The 90 never land: they are 8-Ks version 11 finds no Item
-- heading in (the parser skips them and leaves what was stored: 78 without sections, 12 at
-- version 8), so they stay below 11. A request made before the catch-up first sees 12 counts as
-- not made, so at the switch those 90 are queued once more (as version 11's are): harmless.
-- Budget: 3,176 documents at the catch-up's 3,000 an hour, about 1.1 hours (two hourly runs).
-- Every one rewrites its tables (0.21 GB) and printed facts (0.03 GB), dead until autovacuum;
-- the changed ones (2,125) their section rows (0.32 GB for all 3,176). Section-index and
-- passages re-index only the changed (new parsed_at). 262 sets no pause and keeps the kind's
-- flag (ops.catchup_begin changes only the version): a running kind takes scope_12 by itself
-- after the deploy, a paused one when the owner unpauses it. New filings are parsed at 12 as
-- they arrive.
--
-- Locks on hermes: CREATE OR REPLACE of ops.parser_catchup (catalog only).
-- Undo: 228's body of ops.parser_catchup (the function only; nothing else changes).

SET LOCAL lock_timeout = '3s';

-- 228's body, the edits marked 262; a document below p_version is due only when that version
-- changes it: below 8 always, version 9's scope (166), version 10's (185), version 11's (228) and
-- version 12's (262), any document for a later version unless it scopes itself.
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
    ), heads AS MATERIALIZED (  -- 262: one parallel scan of the 10-K and 10-Q sections headed
                                -- "Item", their first 400 characters read for 185's rule 4 test
                                -- (o) and 262's rule 24 tests (c1, c2)
        SELECT h.accession_no, h.parser, h.char_start,
               substring(left(h.head, 300) FROM '^[^\n]*') ~* ('^items?\s*[0-9]{1,2}[a-z]?[ .:–—-]*'
                   '([|/]|[^ .:–—|/-].*(\s[–—-]\s\S|\(cont|\s[0-9]+$))') AS o,
               -- rule 24, 1: the text after the Item number (r), past what may come before a
               -- cross-reference's words, reads on: a quotation mark, a quotation closed on the
               -- line, or a lower-case word, no label ("a."), name ("eBay") or answer ("none").
               -- One test, so r is computed once: the lateral subqueries are inlined, and each
               -- reference to r recomputes it (two r and three l2 tests took 86 s on hermes,
               -- 2026-12-07 22:55 UTC, one each 54 s; 185's (o) alone 32 s)
               h.r ~ ('^(?:[“"]|[^“]*”|(?!(?:[a-z][.)]|(?:none|not|reserved)s?(?:[^A-Za-z]|$)))'
                       '[a-z]+(?:[^A-Za-z]|$))') AS c1,
               -- rule 24, 2: the next line reads on as in 1 (tested first: r's title test then
               -- runs for few rows), and r is nothing or a title of the forms' tables (any item;
               -- the line before: scope_12)
               h.l2 ~ ('^(?:[“"]|[^“]*”|(?!(?:[a-z][.)]|(?:none|not|reserved)s?(?:[^A-Za-z]|$)))'
                       '[a-z]+(?:[^A-Za-z]|$))')
               AND (h.r = '' OR rtrim(regexp_replace(rtrim(regexp_replace(
                                lower(replace(h.r, '’', '''')), '\s+', ' ', 'g'), '.: '),
                            ' ?\([^()]{1,20}\)$', ''), '.: ')
                   IN (VALUES  -- sections.py TITLES_10K and TITLES_10Q
                     ('business'),
                     ('certain relationships and related transactions, and director independence'),
                     ('changes in and disagreements with accountants on accounting and financial disclosure'),
                     ('condensed consolidated financial statements'),
                     ('consolidated financial statements'), ('controls and procedures'),
                     ('cybersecurity'), ('defaults upon senior securities'),
                     ('directors, executive officers and corporate governance'),
                     ('disclosure regarding foreign jurisdictions that prevent inspections'),
                     ('executive compensation'), ('exhibit and financial statement schedules'),
                     ('exhibits'), ('exhibits and financial statement schedules'),
                     ('exhibits, financial statement schedules'), ('financial statements'),
                     ('financial statements and supplementary data'), ('form 10-k summary'),
                     ('legal proceedings'),
                     ('management''s discussion and analysis of financial condition and results of operations'),
                     ('management''s discussion and analysis of results of operations and financial condition'),
                     ('market for registrant''s common equity, related stockholder matters and issuer purchases of equity securities'),
                     ('mine safety disclosures'), ('other information'),
                     ('principal accountant fees and services'), ('properties'),
                     ('quantitative and qualitative disclosure about market risk'),
                     ('quantitative and qualitative disclosures about market risk'),
                     ('risk factors'),
                     ('security ownership of certain beneficial owners and management and related stockholder matters'),
                     ('selected financial data'),
                     ('unaudited condensed consolidated financial statements'),
                     ('unaudited consolidated financial statements'),
                     ('unregistered sales of equity securities and use of proceeds'),
                     ('unresolved staff comments'))) AS c2
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        CROSS JOIN LATERAL (SELECT left(s.text, 400) AS head) h0  -- no fence: a parallel scan
        CROSS JOIN LATERAL (  -- from the Item number on (rule 2's "Item\s+" may span lines)
            SELECT substr(h0.head, length(substring(h0.head
                       FROM '^[Ii][Tt][Ee][Mm][Ss]?\s*[0-9]{1,2}[A-Za-z]?')) + 1) AS after) h1
        CROSS JOIN LATERAL (  -- its line past rule 24's skipped run (r), and the next line (l2)
            SELECT s.accession_no, s.parser, s.char_start, h0.head,
                   split_part(h1.after, E'\n', 2) AS l2,
                   regexp_replace(split_part(h1.after, E'\n', 1), ('^(\s|[,;&.:–—”’-]'
                       '|([Aa][Nn][Dd]|[Oo][Rr]|[Ii][Tt][Ee][Mm][Ss]?)(?![A-Za-z])'
                       '|[0-9]{1,2}[A-Za-z]?(?![A-Za-z0-9])|\([A-Za-z0-9]{1,3}\)|[A-Za-z][.)])*'),
                       '') AS r) h
        WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%') AND s.section_key NOT LIKE 'EX-%'
          AND left(s.text, 10) ~* '^items?'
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
        -- (262: read from heads, the same test)
        SELECT accession_no FROM heads WHERE o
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
    ), scope_12 AS MATERIALIZED (  -- what 12 changes (262): rules 12, 7 and 24
        SELECT s.accession_no  -- (a) rule 12b: a 20-F's 3.D heading after an en or em space (any
                               -- whitespace rule 1 keeps), or run in ("3.DRisk Factors")
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '20-F%' AND s.section_key = '3'
          AND (s.text ~* ('(^|\n)[^\n]{0,30}[\u2000-\u200a\u205f\u3000\u1680]'
                          '[^\n]{0,6}risk\s+factors')
               OR s.text ~ '(^|\n)[^\n]{0,30}DR(isk|ISK)\s+(F|f)(actors|ACTORS)')
        UNION
        SELECT s.accession_no  -- (a) rule 12a: a 20-F section headed by a sub-item run into its
                               -- title ("Item 4.BBusiness Overview" was Item 4)
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '20-F%' AND s.section_key NOT LIKE 'EX-%' AND s.title ~ '^[A-Z][A-Z][a-z]'
        UNION
        SELECT s.accession_no  -- (b) rule 7: a 10-K whose Item 7 rule 7 moved to an MD&A line
                               -- before every other section (a contents' line among its lines)
        FROM silver.filing_sections s
        JOIN bronze.filing_documents d ON d.accession_no = s.accession_no
        WHERE d.form LIKE '10-K%' AND s.section_key = '7'
          AND left(s.text, 60) ~* '^management[’'']s discussion and analysis'
          AND NOT EXISTS (SELECT 1 FROM silver.filing_sections o
                          WHERE o.accession_no = s.accession_no AND o.parser = s.parser
                            AND o.section_key <> '7' AND o.section_key NOT LIKE 'EX-%'
                            AND o.char_start <= s.char_start)
        UNION
        SELECT accession_no FROM heads WHERE c1  -- (c) rules 24 and 3: a 10-K or 10-Q section
                                                 -- headed by a sentence wrapped onto an Item line
        UNION
        SELECT h.accession_no FROM heads h  -- (c) rule 24, 2, unless the section ending where it
        WHERE h.c2 AND NOT EXISTS (         -- starts has a last line that ends no sentence
            SELECT 1 FROM silver.filing_sections p
            WHERE p.accession_no = h.accession_no AND p.parser = h.parser
              AND p.char_end = h.char_start AND p.section_key NOT LIKE 'EX-%'
              AND substring(right(p.text, 300) FROM '[^\n]*$') !~ '(,|(^|[^A-Za-z])([a-z]+|See))$')
    ), due AS MATERIALIZED (
        SELECT o.accession_no FROM old o
        WHERE o.version < 8 OR p_version > 12  -- 262: 12 scopes itself
           OR (o.version < 9 AND o.accession_no IN (SELECT accession_no FROM scope_9))
           OR (o.version < 10 AND o.accession_no IN (SELECT accession_no FROM scope_10))
           OR (p_version >= 11 AND o.version < 11  -- 228 (the tests of 9 and 10 call it at theirs)
               AND o.accession_no IN (SELECT accession_no FROM scope_11))
           OR (p_version >= 12 AND o.version < 12  -- 262
               AND o.accession_no IN (SELECT accession_no FROM scope_12))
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

