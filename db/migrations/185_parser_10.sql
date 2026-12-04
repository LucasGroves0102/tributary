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
-- 6. Rules 12b and 10d, hard-wrapped 20-Fs (filing agents wrap their HTML source at about 130
--    columns and rule 1 keeps each source newline): a 3.D heading split over up to four short
--    lines ("D." / "Risk" / "Factors") or headed "(D) Risk Factors" is read (about 400 stored
--    20-Fs had no 3.D, Karooooo's and Tian'an's risk factors in section 3), and a 20-F's titles
--    are joined over lines as a 10-K's are (2,378 stored 20-Fs had a title cut at a line's end:
--    "INFORMATION ON THE", "KEY"). On 210 stored 20-Fs (80 random) 106 change: 74 in titles only,
--    30 gain their 3.D, 2 move it to the real heading from a later "Risk Factors" line; every
--    gained 3.D read is the risk factors.
-- 7. Rules 19 and 3, 8-Ks: a sentence wrapped onto a line starting "Item" ("Item 7.01, including
--    Exhibit 99.1, shall not be deemed ...", "Item 2.01, Item 3.01 and Item 5.03 of this Current
--    Report", "Item 9.01(a) will be filed") is no item heading (rule 19), and an 8-K has no table
--    of contents (rule 3). Rule 3 took such a line, or "See" / "Item 1.01. The issuance ...", for
--    a contents repeat and left every item before it in no section: ESCO's 8-K was one 7.01
--    section, Kenvue's merger 8-K lost 1.02, 3.01 and 3.03, Katapult's all but 9.01; elsewhere
--    rule 5 kept such a line over the item's own heading. On 768 recorded 8-Ks (500 random of
--    June-November 2026, the 238 whose section text starts with such a line, 40 missing an item
--    EDGAR lists) 2,100 of the 2,133 items EDGAR lists have a section, against 1,902 before, and
--    none loses one; the only keys lost are 10-K items an 8-K names ("Item 1A of our Annual
--    Report"). Since June 2026 315 of 26,955 8-Ks lacked an item EDGAR lists (9.01 aside).
--
-- 8. Rule 4 (the second re-survey, 2026-12-03): until the body's first kept Part heading the
--    last Item heading implies its Part (a 10-Q's I, a 10-K's by number) and a Part heading equal
--    to it is a running page header. ServiceNow's 10-K body starts at "Item 1. Business" and each
--    page repeats "Part I": the first, kept as Part I's heading, ended Item 1 after 2,336
--    characters and 48,525 were in no section (ResMed, Con Edison, Corebridge every year;
--    Donegal's and Gain's 10-Q statements, "Item 1." then "PART I. FINANCIAL INFORMATION"). On
--    100 random 10-Ks none changes, on 200 random 10-Qs 2 (a 30-character Part line joins the item
--    before it); 7 of the 8 cited documents gain their text.
-- 9. Rule 20 (the same survey): in a 10-K or 10-Q a Part line whose text after the numeral starts
--    with "of", or holds "this", "our" or a double quotation mark, is a cross-reference or prose,
--    no heading. Mosaic ImmunoEngineering's MD&A line "Part II, Item 1A. Risk Factors for a
--    discussion of ... our business" ended MD&A after 1,650 characters and keyed Items 3 and 4
--    II-3 and II-4 (Part II's own lost); "Part II of the SERENITY III study" ended BioXcel's
--    Business. Of 30 sampled 10-Ks and 10-Qs with a core item cut short, 15 are whole after it
--    (the others are other shapes, 9 already whole in version 10); one 10-K set one word a line
--    (FirstBank, 0001057706-26-000007) keeps a cross-reference's span as Item 1. On 250 random
--    10-Ks it changes one (a "Part III of this Annual Report" line no longer ends Item 5), on 470
--    random 10-Qs none.
-- 10. Rule 21 (the third re-survey): when rule 3 finds no table of contents in a 10-K or 10-Q, a
--    Part line whose numeral is followed by an Item and a capitalised title ("Part I. Item 1.
--    Consolidated Financial Statements") is that Item's heading too. Expedia heads every body
--    item so: its contents' lines were the sections (1,069 of a 10-Q's 130,851 characters, 3,723
--    of a 10-K's 388,093) and the rest was in no section, with no finding. On 500 random 10-Ks and
--    10-Qs since 2024 and 120 with most printed facts in no section none changes; on 150 of (k)
--    below 3 change, all Expedia's.
-- 11. Rule 18b (the fourth re-survey, 2026-12-03): "Items 1. and 2. Business and Properties",
--    "Items 7. and 7A." (a "." or ":" after the first number) read: Freeport-McMoRan's 10-Ks had
--    no Business and no MD&A (28 of the 331 10-Ks filed 2025-26 with a missing_core_item finding,
--    at 14 companies; 9 of 651 such 10-Qs of 2026). It needs no clause of its own: what it
--    changes misses a core item, (c).
-- 12. Rule 22 (the same survey): in a 10-K, 10-Q or 20-F with another Item heading, an 8-K item
--    number ("Item 5.02." inside ICE's Item 9B) is no heading: it stays in the item before. It
--    split ICE's "ITEM 9 (B)." and "ITEM 9 (C)." (both read 9), so item 3's exemption no longer
--    held, 9 was the first key to repeat and version 10 left items 1-9B in no section (540,293 of
--    the 596,436 characters it now keeps). A document whose Item headings are all "<n>.<nn>" (a
--    10-K/A that is an 8-K's report) keeps them. A heading it drops still ends the span of one not
--    titled as its item (rule 5): Iron Mountain's exhibit index ("Item" over "2.1", read as Item 2
--    titled "1") and Next Group's "ITEM 2. BUSINESS DESCRIPTION" (then "Item 2.01.") otherwise
--    outspanned "Item 2. Properties." (7 of 4,426 sampled documents).
-- 13. Rule 23 (the same survey): "ITEM 1 (A).", "Item 1(a) | Risk Factors", "Item 1.A." are the
--    form's lettered item (10-K 1A-1C, 4A, 7A, 9A-9C; 10-Q 1A) when titled as it (rule 18's test;
--    4A "Executive ..." or "Information ..."): read as their number, each was a new heading of the
--    item before, rule 5 kept one span and the risk factors went into another item (ICE's,
--    Halliburton's); with item 3's exemption ICE's FY2015 10-K kept 285,214 characters in
--    sections, 597,327 now. "Item 1(b) Financial Information About Operating Segments" (Ecolab's
--    Regulation S-K 101(b)) stays Item 1. 87 of 107 recorded 10-Ks with such headings change.
-- 14. Rule 4 (the same survey): a running page header of the current item is skipped in a 10-K or
--    10-Q: under a heading whose title starts "|" or "/", any not titled as the item ("ITEM 7 |
--    Executive Summary"); one starting "|" or "/" under a titled heading (Halliburton's "Item 1 |
--    Business"); and one whose title is a kept one's followed by " (", " - ", " – ", " — " and
--    more, or a page number ("Item 7. MD&A - Critical Accounting Estimates", "(Continued)"). Each
--    was a new heading of the item and rule 5 kept a page deep inside it: AIG's, Corebridge's and
--    Delta's MD&A, AIG's and Jackson's 10-Q statements, Accenture's and Halliburton's Business.
--    Not after a Part heading kept since the current heading: AIG's 10-K/A heads "ITEM 15 |
--    Exhibits," atop a page, then "Part IV" and Item 15's own heading (2 of 4,426).
--    Items 11-14 on recorded documents (2,514 in 18 samples) change 5 of 100 random 10-Ks, 3 of
--    200 random 10-Qs, none of 400 8-Ks, 1 of another 150 random 10-Ks and 1 of 150 10-Qs, 1 of
--    210 20-Fs, 15 of 120 10-Qs with an invalid_key finding, 61 of those 331 10-Ks and 10 of the
--    651 10-Qs; each change gains or moves an item to its own heading or drops an "<n>.<nn>" or
--    contents line's section (one, Arrow's 10-Q, then left 168,370 characters in no section, as
--    version 9 does, until item 15).
-- 15. Version 10's regressions (a sweep, 2026-12-04: 3,300 random stored 10-Ks, 10-Qs and 20-Fs,
--    300 a year 2016-2026, version 9 against version 10; 5 flagged: 3 version 10 wrong, 1 both
--    wrong, 1 version 10 right): rule 3's own-next-heading exemption ends at a Part heading, not a
--    cross-reference, naming another Part than the item's number does (Cyanotech's 10-K/A "Item 8."
--    / "PART IV 15." / "Item 8."), and when the first two Item headings share a key that repeats
--    after another key's, the body starts at the second (Lifetime Brands' 10-K/A "Item 15." / "Item
--    15" / Item 8 / "Item 15(a)": Item 8's 99,892 characters were in no section; Caesars' 9A); rule
--    23 reads rule 21's items (AVITA Medical's "Part II: Item 9.A –", read as 9, left its 9A in no
--    section); rule 15's gap starts after the contents' last Item heading, a missing item 1 starts
--    at the first Part I heading there that is not a cross-reference, and an item without entries
--    matches its title (Arrow Financial's 10-Q: statements and MD&A, 168,333 characters, in no
--    section; RTB Digital's statements, 93,105). The four 10-K/As split as version 9 did (outside
--    the scope: nothing to re-parse). On 8,059 recorded 10-Ks, 10-Qs and 20-Fs 104 change: those 4
--    and 100 10-Qs gaining I-1 (88) or I-2 (13), none losing a section, every one inside the scope
--    (96 in (c)): no clause. A second sample (3,232, 2026-12-04) flagged 2: one version 10 right,
--    and Aditxt's 10-K (both wrong: its statements, after Item 15 under "PART I - FINANCIAL
--    INFORMATION" and the auditor's report, were version 9's Item 1, and version 10 left their
--    235,959 characters in no section): rule 17 drops a Part I heading right before a statements
--    Item 1 after a Part IV heading too, so Item 15 holds them. Of 3,365 recorded 10-Ks and (d)'s
--    367 only Aditxt's two change, both in (d).
--
-- The re-parse: ops.parser_catchup (166's body, the edits marked 185) re-queues below version 10
-- only what 10 changes: (a) an 8-K with a no_sections finding and no sections (the catch-up never
-- listed a document without section rows: now one counts as parsed by the version before this one,
-- so a later unscoped version re-queues it, whatever its form); (b) a 10-Q with a Part I section
-- after a Part II section (on the 320 recorded 10-Qs it held all 26 that change, and 2 that don't);
-- (c) a 10-K or 10-Q with a missing_core_item finding (rules 3 and 18 change documents that lose
-- core items: 15 of 100 sampled from (c) change; the 8 rule-18 documents found are all in it); (d)
-- a 10-K whose section 1 is titled as the financial statements (rule 17); (e) a 20-F whose section
-- 3 holds "Risk" and "Factors" on two lines or "(D) Risk Factors" (rule 12b) and (f) a 20-F with a
-- title that is the start of one of TITLES_20F's (rule 10d): on the 210 20-Fs every one that
-- changes is in (e) or (f), and 106 of the 109 in them change; (g) an 8-K with a section (not an
-- exhibit) whose title starts with a lower-case letter, "&", "(" or "Item" (rule 19: rule 10 drops
-- the ", " of "Item 7.01, including"), or without a section for an item EDGAR lists for it
-- (bronze.submission_filings.items, 9.01 aside: rules 3 and 19): all 243 of the 768 recorded 8-Ks
-- that change are in it, and 243 of the 275 in it change. Version 9's scope and anything below 8 as
-- before; a later version scopes nothing unless its migration adds its own rule. On hermes: (a) and
-- (b) 1,136 documents (477 8-Ks, 659 of 133,757 10-Qs; 1.6 GB of HTML read), the selection 7 s; (c)
-- and (d) 8,970 more (1,993 10-Ks and 6,667 10-Qs with a missing core item, 367 10-Ks; 1.1 GB of
-- stored HTML), their selection 2.3 s; (e) and (f) 2,604 20-Fs (8.8 GB of HTML), their selection
-- 0.6 s; (g) 10,927 8-Ks (469 MB of HTML), its selection 7.7 s; (h), rule 4: a 10-Q with text
-- between two Part I sections, or a 10-K between a Part-less section and the next of its item's
-- Part (1,346); (i) and (j), rule 20: over 2,000 characters between two sections (2,211), a 10-Q
-- whose II-3 or II-4 comes before its II-1 (381): together 3,327 (1,274 10-Ks, 2,053 10-Qs; 9.9
-- GB of HTML), their selection 14 s, with every changed document of the samples; (k), rule 21: a
-- 10-K or 10-Q whose sections hold under 20,000 characters while more than half its printed facts
-- (at least 50, dei aside) lie in none (2,219: 69 10-Ks; 4.6 GB of HTML; selection 20 s), with
-- Expedia's 30 stored reports. The fourth re-survey's: (l), rule 22: a 10-K, 10-Q or 20-F with a
-- section keyed an 8-K item number (753: 302 10-Ks, 418 10-Qs, 33 20-Fs; 1.9 GB of HTML;
-- selection 2.4 s); (m), rule 23: a 10-K's section 1, 4, 7 or 9 or a 10-Q's II-1 titled with a
-- letter mark, "(a). Risk Factors", or a letter and a space, "A Risk Factors" (459: 177 10-Ks,
-- 282 10-Qs; 1.2 GB; 2.4 s; of the 81 the letter and space add, 33 outside the other clauses, 27
-- change); (n), rule 23 again: the 10-Ks and 10-Qs outside the other clauses with a lettered item
-- line ("Item 1(a)", "ITEM 1.A") in their sections' text that version 10 changes for the better,
-- listed (181: 33 10-Ks, 12 10-K/As, 133 10-Qs, 3 10-Q/As; 0.6 GB of HTML): 1,290 stored 10-Ks
-- and 10-Qs have such a line (a 3.7-minute text search, too slow for every run), 556 of them
-- outside the other clauses, and 183 of those change, 166 by this survey's rules (mostly gaining
-- their II-1A, 1B, 7A or 9A) and 17 by version 10's earlier rules. Two are left out:
-- 0001144204-18-008682 (its Part II items, stored keyed I-1 to I-6, give way to exhibit numbers:
-- both wrong) and Lifetime Brands' 10-K/A 0001193125-16-721708 (rule 3 ended its contents at
-- "Item 15(a)", Item 8's 99,892 characters in no section; since item 15 split as version 9 did);
-- (o), rule 4: a 10-K's or 10-Q's section whose first line is an Item heading then "|" or "/", or
-- a title then " - " (any dash) and more, "(cont" or a page number (6,932: 1,885 10-Ks, 5,047
-- 10-Qs; 19 GB; 30.9 s; 20 of 80 sampled from it change, all to the item's own heading). With
-- (a)-(k) they hold all 181 recorded documents items 11-14 change (0001558370-22-007218, "Item
-- 1.A. Risk Factors" inside II-1's text, by (n)). (l)-(n) add 1,121 documents to the 26,678
-- (a)-(k) hold (their counts above overlap) and (o) 6,034 more: 33,833 documents, 11.3 hours at
-- the catch-up's 3,000 an hour; the whole selection 92-100 s (two runs, 2026-12-03), (a)-(k) 48.5
-- s (every run: documents outside the scope stay below 10). Recounted after item 15, clause by
-- clause (2026-12-04): 33,833, the same ids.
-- Storage, against the parser hermes runs: 15% of (c) change (9 of 40 10-Ks, +30,000 characters a
-- scoped 10-K; 6 of 60 10-Qs, +9,400 a scoped 10-Q) and all of (d) (+40,000): about 140M characters
-- of new section text, at hermes' 2.2 bytes a character of sections, search passages and tables
-- about 0.3 GB more, with about 1 GB of rows rewritten (dead until autovacuum) for the ~1,500 that
-- change and 0.17 GB of printed-facts rows rewritten for every one; (e) and (f) move no text
-- (titles, and section 3 split at its 3.D), so about nothing more, but their 1.57G characters' rows
-- rewritten, about 3.4 GB, and 0.05 GB of printed facts; plus (a)'s 372 8-Ks' new sections (0.9 MB
-- of text on the recorded copies) and their search passages; (g) rewrites its 8-Ks' section rows
-- (265M characters, about 0.6 GB) and adds about 3,200 characters an 8-K that changes (the items
-- rule 3 left out: about 31M characters, 0.07 GB); (h)-(j) add at most the 114M characters their
-- documents leave between sections (0.25 GB) and rewrite those documents' section rows (755M
-- characters, about 1.7 GB, dead until autovacuum); (k) adds Expedia's text (7 10-Ks and 23
-- 10-Qs: about 6.9M characters, 0.015 GB) and rewrites its documents' printed facts (0.03 GB);
-- (l)-(n)'s 1,121 more hold 263M characters of sections (3.1 GB of HTML read), most of them
-- rewritten (at most 0.6 GB, dead until autovacuum; (n)'s 181 and 27 of (m)'s 33 new ones gain
-- 0.76M characters), with 0.014 GB of printed facts; (o)'s 6,034 more hold 1.21G characters (17
-- GB of HTML): on the 80 sampled from it the 20 that change hold 30% of the characters (4.5M of
-- 15.3M), so about 360M characters' rows rewritten (0.8 GB, dead until autovacuum), and gain
-- 2,700 characters a document (about 16M, 0.04 GB), with 0.08 GB of printed facts rewritten.
-- Item 15 changes 10-13% of (c)'s 6,668 10-Qs more (96 of 914 recorded, 17 of 132 random), about
-- 800, 91 of 96 unchanged before it: about 40M characters gained (57,000 a document, 0.09 GB) and
-- 37M rewritten (0.08 GB, dead until autovacuum); (d)'s two Aditxt 10-Ks about 0.4M characters.
-- An 8-K that still yields none is `failed` in ops.catchup_status (requested over a day ago, still
-- behind), not `behind`: no alert.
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
