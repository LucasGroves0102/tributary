# parser

FR3, week 1. Consumes `documents.fetched` (from [doc-fetcher](../doc-fetcher)), reads the
document from `bronze.filing_documents` and its exhibits from `bronze.filing_exhibits`,
splits it into Part/Item sections and writes `silver.filing_sections` (`parser = python`,
`parser_version` = `PARSER_VERSION`). The [Query API](../query-api) reads sections with
citations from the `gold.filing_sections` view.

| | |
|---|---|
| Input | `documents.fetched` (consumer group `parser-python`), `bronze.filing_documents`, `bronze.filing_exhibits` |
| Output | `silver.filing_sections`: key, part, item, title, text, character offsets into the document text; `silver.filing_tables`: each section's HTML tables, rows and cells with offsets into its text (rule 11, migration 067); `silver.printed_facts`: where each inline XBRL fact is printed (rule 14, migration 166) |
| Metrics | `tributary_documents_parsed_total{form}`, `tributary_parse_failures_total{form}`, `tributary_parse_duration_seconds{form}` |

Section keys: 10-K `1A`, 10-Q `II-1A`, 8-K `2.02`, 20-F `3.D` (its items 1-19 like a 10-K's),
6-K and 40-F `6-K` / `40-F` (the whole primary document), exhibits their type: `EX-99.1`, a 40-F's
`EX-1` or `EX-13.1`, CIBC's 40-F `EX-99.B3(A)` (typed by its Form 40-F General Instruction: a key
since migration 261, no parser version; its 2015-2021 `EX-99.B.3(A)`, a dot after the letter, since
270). Re-parsing an
accession replaces its rows from either parser, so a document always has one parser's sections
([parser-rs](../parser-rs) is the Rust build of this service). Production runs the Rust build
(`services.parser.image: parser-rs` in the Helm values, since 2026-10-20); this service is the
reference it must match, the image one value away for a rollback, and what docker-compose runs.
The same image holds the batch jobs below (`parser-index`, `parser-peers`).

The algorithm is specified in the docstring of `src/filing_parser/sections.py` so the Rust
rewrite ([parser-rs](../parser-rs), week 4) can produce identical output for benchmarking. It
handles tables of contents, running page headers, 10-Qs without a "Part I" heading, MD&A
incorporated by reference (JPMorgan, Exxon: rule 7), SGML exhibit envelopes, and 10-K/10-Qs
that title their items without numbering them (rule 9: Molina, Edison International, TriNet
write "RISK FACTORS", never "Item 1A"). Rule 9 runs only when a document has no "Item N"
heading at all ([DESIGN.md](DESIGN.md#items-titled-but-not-numbered-rule-9)). Foreign filers
(migration 095, [below](#foreign-filers-rules-12-and-13)): a 20-F's items with Item 3.D, its risk
factors (rule 12), and a 6-K's or 40-F's primary document as one section beside its exhibits (rule 13).

Why each rule is what it is, what each version measured on production's stored filings, and the
runbooks: [DESIGN.md](DESIGN.md).

| Version | Change (stored rows change only when re-parsed) |
|---|---|
| `python-5` / `rust-5` | section titles cleaned (rule 10: separators, quotes, dot leaders, wrapped titles); [DESIGN.md](DESIGN.md#section-titles-rule-10) |
| `python-6` / `rust-6` | a decimal item run into its title ("Item 7.01Regulation") keeps its number (rule 2); [DESIGN.md](DESIGN.md#a-decimal-item-run-into-its-title-rule-2-python-6--rust-6) |
| `python-7` / `rust-7` | tables recorded beside the text (rule 11, migration 067); text, keys, titles and offsets unchanged |
| `python-8` / `rust-8` | Form 20-F items and 3.D (rule 12), 6-K and 40-F documents whole (rule 13); 10-K, 10-Q and 8-K output unchanged |
| `python-9` / `rust-9` | printed facts beside the text (rule 14, migration 166; text, keys and offsets unchanged); a 10-Q's Part I items 1 and 2 placed by its contents when the body heads neither (rule 15: JPMorgan, BRT); [below](#printed-facts-rule-14-python-9--rust-9) |
| `python-10` / `rust-10` | an 8-K's items headed "Item. 2.02", "Item2.02", "Items 5.02" or a bare "5.02." when rule 2 finds no Item heading (rule 16); a cross-reference line naming an earlier Part ("Part I, Item 1A of our Annual Report" inside Part II) no longer sets it (rule 4); a 10-K item's own next heading ends no contents and a 10-Q's Part-less contents items are Part I (rule 3); a 10-K's statements headed "Item 1. Financial Statements" are no Item 1, nor a Part I heading over them after Part IV (rule 17); "ITEM 8FINANCIAL STATEMENTS" and "Items 1 and 2. Business and Properties" read as items when titled as theirs (rule 18); an 8-K line "Item 7.01, including Exhibit 99.1, shall not ..." is no item heading (rule 19) and an 8-K has no table of contents (rule 3); a 20-F's "D." / "Risk" / "Factors" and titles over lines read whole (rules 12b, 10d); a page header naming the Part of the items before any Part heading ("Part I" inside ServiceNow's Item 1) ends no item (rule 4), nor a Part line that reads as a sentence ("Part II, Item 1A of this Quarterly Report": rule 20); "Part I. Item 1. Consolidated Financial Statements" is Item 1's heading too when no contents is found (rule 21, Expedia); an 8-K item number inside a 10-K, 10-Q or 20-F ("Item 5.02." in ICE's Item 9B) is no heading (rule 22); "ITEM 1 (A).", "Item 1(a) \| Risk Factors" and "Item 1.A." are the lettered item (rule 23); an item's running page header ("ITEM 7 \| Executive Summary", "Item 7. MD&A - Critical Accounting Estimates", "(Continued)") is no new heading of it (rule 4); "Items 1. and 2." read (rule 18b); a 10-K item's own next heading after another Part's heading is a repeat, and the body starts at the first item's own next heading when its key repeats later (rule 3); rule 21's items read by rule 23 ("Part II: Item 9.A"); a 10-Q's items 1 and 2 placed by the body's Part I heading or their titles (rule 15); [below](#8-k-items-written-otherwise-and-backward-cross-references-python-10--rust-10), [contents and statements](#contents-a-10-ks-statements-unread-item-headings-python-10--rust-10) |
| `python-11` / `rust-11` | Item 1 the parser lost (finding 142): the form's first item, unlisted in the contents ("PART I Item 1. Business", a Part heading), right before rule 3's first repeat starts the body, never its own contents entry (rule 3: P&G, Prudential, Trane); "ITEM I. BUSINESS", "ITEM l.", "ITEM1.", "ITEM. 1", "Items 1.Business" read as Item 1 when titled as it, never a list of items (rule 18c: PulteGroup, Herc; Interparfums' list); a 10-K's Item 1 placed by its body's Part I heading (rule 15: Hamilton, BioCardia); [below](#item-1-the-parser-lost-python-11--rust-11) |
| `python-12` / `rust-12` | a 20-F's 3.D heading after an en or em space or run in ("3.DRisk Factors") read, a sub-item run into its title ("Item 4.BBusiness") no item (rule 12: POSCO, Coincheck); Item 7 by reference starts at no MD&A line of the contents, before Item 7 or, when the item after it is a short titled reference, inside it, and takes no text under 2,000 characters (rule 7: Deere, JPMorgan, First Horizon, FedEx); an Item line that is a sentence going on ("See" / "Item 1A of this Report", "Item 1. “Business”; (b)") and the Part line right before one leave the body where the item has its own titled heading or the key is none of the form's, still ending the spans and the item before (rules 4, 5), and no contents entry (rule 15); never after a page header, an answer or a heading's own line, and kept after a Part heading or where its text would be in no section (rule 24: Geron, Popular, Capital City, Coronado, Madison, First BanCorp, Pure Cycle); only such lines repeating a key make no contents, and then an untitled heading before the start leaves the body (rule 3: InnSuites); [below](#item-7-by-reference-sentences-on-an-item-line-3d-after-an-en-space-python-12--rust-12) |

## Run

```bash
make up-all     # consumer, in docker-compose
make reparse    # parser --reparse-all: re-parse every stored document without Kafka, then exit
```

Use `make reparse` after changing the parsing rules locally. A filing's document and exhibits are
parsed on their own (rule 8, `main.parts`): a part the parser can't split (no headings) or read (a
character lxml refuses) is left out with a warning (`<accession> <form>: <part> left out,
unreadable`) and the rest kept. A filing with no part left is logged (`skipping <accession>: ...`)
and passed, as the consumer does, so a run over every document doesn't end at the first one (since
v7); any other error stops the run. Until 2026-12-03 one such part lost the whole filing (208
stored 8-Ks without their releases; the owner re-queues them, migration 182). In
production nothing is run by hand: [catch-up](#catch-up) re-queues every document an older
`PARSER_VERSION` split. The Helm CronJob `parser-reparse` (parser-rs, everything at once) is the
emergency tool.

To re-parse only some documents (those without sections, or one form and item) without
`--reparse-all`, re-queue them through the document crawl's outbox:
[DESIGN.md](DESIGN.md#re-parsing-only-some-documents-production) has the SQL.

Config (env): `DATABASE_URL` (required), `KAFKA_BOOTSTRAP_SERVERS` (default `localhost:9092`),
`METRICS_PORT`, `LOG_LEVEL`, the Kafka authentication variables of [libs/kafka](../../libs/kafka)
(SASL/SCRAM on k3s), `PARSER_TOPIC` / `PARSER_GROUP` (default `documents.fetched` /
`parser-python`). The chart's `parser-backfill` sets them to `documents.backfill` /
`parser-backfill` for the [document crawl](../doc-fetcher/README.md#document-crawl), so crawled
documents are parsed by a separate consumer and never queue ahead of live filings.

## Foreign filers (rules 12 and 13)

doc-fetcher stores covered foreign filers' 20-F and 40-F (+ /A) and their results-release 6-Ks
(migration 095). A 20-F numbers its items like a 10-K (1-19, 4A, 16A-16K, keys without a Part) and
letters sub-items under them: "Item 3.D" / "D. Risk Factors", "Item 5.A Operating Results".
Rule 12 drops sub-item headings ("Item N.X", or a lettered number other than 4A and 16A-16K) before
the table of contents is found, so a sub-item stays in its item and a contents table listing them
isn't read as the body; then Item 3 is split at its first 3.D line ("D. Risk Factors", "3.D RISK
FACTORS", "Item 3.D. Risk factors", a bare "Risk Factors"), giving the `3.D` section. A 20-F with
no Item heading (an annual report with a Form 20-F cross-reference index) is one `20-F` section.
Rule 13: a 6-K's or 40-F's primary document is one section keyed by the form (a 6-K's release is
often its EX-99.1; a 40-F's annual information form, MD&A and statements are its exhibits, typed
as the filer likes, rule 8). The checks (072, replaced in 095; exhibit keys in 261 and 270) know their keys; an original 20-F's core items are 3.D, 4, 5 and
18 unless it is laid out by a cross-reference index. Not yet: Item 18 pointing to F-pages placed
after Item 19 (the statements then sit in section 19), What changed for 20-Fs, peers by business
from Item 4. The test documents are shaped like real 20-Fs, 6-Ks and 40-Fs, not copied: none was
stored on hermes when the rules were written; replace them with stored ones once the crawl has some.

## Printed facts (rule 14, `python-9` / `rust-9`)

A 10-K, 10-Q or 20-F filed since inline XBRL is its own XBRL instance: each printed number is an
`ix:nonFraction` naming its concept, context (period), unit, scale, sign and format. While extracting
a primary document's text the parser reads the contexts and units in its `ix:header` (before rule 1
drops it), then records every `ix:nonFraction` the text prints whose context has a period and no
dimensions: its document offsets (the coordinates of sections' `char_start` and the reader's `?at=`),
the section that holds it (or none), the concept, `contextref`, `unitref` and the unit's measure, the
period, the scale, sign, decimals and format as written, and the printed characters. One
`silver.printed_facts` row per document (jsonb, short keys; migration 166's header); none without
inline XBRL; exhibits have none (a 40-F's tagged statements sit in its EX-99.x: not yet). Nothing
else changes: a re-parse that yields the same sections keeps their rows and `parsed_at` and writes
only this row. Migration 167 joins these to silver's facts (the gate). Measured on 173 stored
documents (2026-11-28): 437 kept facts a 10-Q, 654 a 10-K, 679 a 20-F; ~2.6 GB for every stored
iXBRL document ([DESIGN.md](DESIGN.md#printed-facts-and-contents-placed-items-parser-v9)).

## 8-K items written otherwise, and backward cross-references (`python-10` / `rust-10`)

Rule 16: 477 stored 8-Ks had no sections because rule 2 reads only "Item <n>": Red River Bancshares
heads its items "Item. 2.02", Cullinan "Item2.02", Valvoline "Items 5.02", Hawkins a bare "5.02."
with its title on the next line. When an 8-K has no Item heading rule 2 reads, such lines are its
item headings: an 8-K item number (invariants.py's list) after an optional "Item"/"Items" and "." or
":"; a bare number only before a separator or the line's end and a title starting with a letter, so
Murphy Oil's table ("9.01" above "8.02") and Mega Matrix's wrapped "1.05x as required" stay none.
372 of the 477 are read (every key a valid item); of the 105 left, 72 head their items in still
other ways ("Item 502"), 28 filed their release as the 8-K document (its text is lost: the check's
`no_sections` says so), 5 are empty.

Rule 4: Stereotaxis' 10-Q ends Part II Item 1 "... included in" and starts the next line "Part I,
Item 1 of this report": that line set Part I, so Item 1's last sentence was in no section, Part
II's risk factors read I-1A and took in items 2-4 (I-2 to I-4 being Part I's), and items 5 and 6
read I-5 and I-6. A Part heading that is a cross-reference (rule 9's: "," after the numeral) and
names an earlier Part than the current one is skipped. Measured on recorded documents: 23 of 120 10-Qs with an `invalid_key`
finding change, 3 of 200 random 10-Qs, none of 100 random 10-Ks or 400 8-Ks with sections. The
other 10-Q `invalid_key` shapes (contents leftovers keyed I-5/I-6 before the body; a body whose
Part II heading runs into its title, "PART IIOTHER INFORMATION"; rule 3 taking Part I as contents)
are unchanged.

Re-parse (migration 185, scoped as 166 was): below 10 only the 8-Ks with a `no_sections` finding
and the 10-Qs with a Part I section after a Part II section (1,136 documents on hermes), and the
documents the later rules change: 33,833 in all (recounted 2026-12-04), 11.3 hours. Migration 228
adds version 11's (a 10-K without Item 1 but with another Part I item, a 10-Q without I-1 or whose
I-1 starts on no Item line): 9,550 more, 43,385 with 185's, 14.5 hours. The parser kind ships
paused (`UPDATE ops.catchup SET paused = false WHERE kind = 'parser';`).

## Contents, a 10-K's statements, unread Item headings (`python-10` / `rust-10`)

Found by the final survey (2026-12-03), both changing what a filing's sections hold:

- Rule 3. Avis heads its contents "1 Business", "1A Risk Factors" without "Item", so the first key
  to repeat was "ITEM 15. EXHIBITS..." then "ITEM 15(A)(1)" and items 1-14 were taken for contents:
  every Avis 10-K since 2022 stored items 15 and 16 only, with no What changed and no business
  profile (300 10-Ks at 99 filers since 2015; Charles River, PPL, Vornado). In a 10-K an item's
  own next heading is no repeat. Not in a 10-Q, whose contents may end with the item its body
  starts with (the "10-Qs without Part I" rule). And a 10-Q's items before any Part heading are
  Part I in rule 3 as in rule 4: Elanco's and NW Natural's contents list Part I's items before
  any Part heading, keyed "?-1"; the first repeat was Part II's Item 1, and Part I, the statements
  and MD&A, was stored nowhere (2,363 10-Qs with no `invalid_key` finding).
- Rule 17. Zircon and Blue Line head the statements inside Item 8 "PART I / Item 1. Financial
  Statements", as a 10-Q would; rule 5 kept that heading, the longest, as Item 1, and the Business
  text was in no section (356 10-Ks). A 10-K's Item 1 heading titled as the financial statements,
  and a Part I heading right before it, at most 50 characters before it or after a Part IV
  heading, are dropped before rule 3.

- Rule 18. California Resources sets "ITEM 8" and "FINANCIAL STATEMENTS" in adjacent spans, read
  "ITEM 8FINANCIAL STATEMENTS": rule 2's `\b` after the number fails, so its 10-Ks (since 2024)
  stored items 1A-1C and its 10-Qs Part II's contents. Norfolk Southern, Silver Bull and others head
  "Items 1 and 2. Business and Properties" (Emerson's 10-Q "Items 2 and 3." over MD&A): rule 2
  reads only "Item". In a 10-K or 10-Q such a line is an item heading (the first item for combined
  ones) when its title's first word is the first word of one of rule 9's titles of that item ("ITEM
  9ACONTROLS" is 9A, "ITEM 1BUSINESS" is 1), or "reserved"; "Items 10, 11, 12, 13 and 14 of Part
  III" is none.
- Rules 19 and 3, 8-Ks. ESCO's 8-K wraps "... furnished pursuant to Item 2.02 and" / "Item 7.01,
  including Exhibit 99.1, shall not be deemed ...": rule 3 took that line for a contents repeat, so
  the 8-K was one 7.01 section from it. Kenvue's merger 8-K repeats ", Item 3.01, Item 5.01 and Item
  5.03 of this Current Report", Katapult's "Item 9.01(a) will be filed", Oncotelic's "See" / "Item
  1.01. The issuance": each lost every item before. In an 8-K an Item heading whose same-line text
  (after combined items, a label like "(a)" and any "( , ;") starts lower-case is no heading, unless
  its first word is the item's title's (`FIRST_WORDS_8K`: "Item 2.02 results of operations" is one);
  "Item 3.02, Unregistered Sales" stays one. And an 8-K has no table of contents: rule 5 keeps the
  body's headings where one has an index (Peoples Bancorp's). On 768 recorded 8-Ks 2,100 of the
  2,133 items EDGAR lists for them have a section, against 1,902.
- Rules 12b and 10d, hard-wrapped 20-Fs. Some filing agents wrap their HTML source at about 130
  columns and rule 1 keeps each source newline, so "D.", "Risk" and "Factors" stand on lines of
  their own: about 400 stored 20-Fs had no 3.D (Karooooo's and Tian'an's risk factors were in
  section 3), and 2,378 had a title cut at a line's end ("INFORMATION ON THE", "KEY"). A 3.D
  heading may span up to four lines of at most 20 characters (not when its last line alone is
  one: that line is read, as before), "(D) Risk Factors" is one too, and a 20-F's titles join
  over lines as a 10-K's do, against `TITLES_20F` (the Form's titles and wordings seen over 100
  times: "Advisors", "Changes in..."). The newlines stay: they hold every stored offset.
- Rule 4, running Part headers (the second re-survey, 2026-12-03). ServiceNow's body starts at
  "Item 1. Business" (its Part I heading is over 50 characters before it, beyond rule 3's move back)
  and each page repeats "Part I": with no Part current, rule 4 kept the first as Part I's heading
  and it ended Item 1 after 2,336 characters, the 48,525 before Item 1A in no section, search or
  peers by business. ResMed, Con Edison, Annaly, Corebridge and SCI lost their Business every year
  (6-9 10-Ks a year since 2016); 10-Qs heading their statements "Item 1." then "PART I. FINANCIAL
  INFORMATION" (Donegal, Gain) or their MD&A cut the same way, 1,241 of them. Until the body's first
  kept Part heading the last Item heading implies its Part (a 10-Q's I; a 10-K's by number), and a
  Part heading equal to it is a page header. On hermes 1,346 stored 10-Ks and 10-Qs have the shape
  (about 22.6M characters in no section); on 100 random 10-Ks none changes, on 200 random 10-Qs 2
  (a 30-character Part line joins the item before it), and 7 of the 8 cited documents gain their
  text (AIM ImmunoTech's, cut by a cross-reference, by rule 20).
- Rule 20, Part lines that read as a sentence (the same survey). Mosaic ImmunoEngineering's MD&A
  wraps a line at "Part II, Item 1A. Risk Factors for a discussion of ... our business": kept as
  Part II's heading, it ended MD&A after 1,650 characters and keyed Items 3 and 4 II-3 and II-4,
  which rule 5 kept over Part II's own; "Part II of the SERENITY III study" ended BioXcel's
  Business. In a 10-K or 10-Q a Part line whose text after the numeral starts with "of", or holds
  "this", "our" or a double quotation mark, is no heading. Of 30 sampled documents with a core item
  cut short, 15 are whole after it (9 more already whole in version 10); one 10-K set one word a
  line (FirstBank) keeps a cross-reference's span as Item 1, by rule 5. On 250 random 10-Ks it
  changes one (a "Part III of this Annual Report" line no longer ends Item 5), on 470 random 10-Qs
  none. `text_between` (199) finds what is still cut short.
- Rule 21, an Item after a Part heading's numeral (the third re-survey, 2026-12-03). Expedia heads
  every body item "Part I. Item 1. Consolidated Financial Statements": rule 2 read Part headings
  only, so its contents' lines were the sections (1,069 of a 10-Q's 130,851 characters, 3,723 of
  a 10-K's 388,093) and the rest was in no section, search, What changed or peers, with no
  finding. When rule 3 finds no table of contents, such a line is also the Item's heading if its
  title starts with a capital: not an index entry ("Part II Item 5", "Part II. Item 7. 1") or a
  page header ("Part I Item 1A and 1B"). On 500 random 10-Ks and 10-Qs and 120 with most printed
  figures in no section none changes; 3 of 150 with under 20,000 characters in sections change,
  all Expedia's. Its 30 stored reports are in 185's re-parse scope (k).
- Rule 18b (the fourth re-survey, 2026-12-03). Freeport-McMoRan's "Items 1. and 2. Business and
  Properties" and "Items 7. and 7A." went unread (the second number had to follow the first at
  once): no Business, and MD&A inside Item 6's "Reserved.". A "." or ":" may now follow the first
  number; with a missing core item 28 of 331 10-Ks (2025-26) and 9 of 651 10-Qs (2026) change.
  Fixture `contents/fcx-10-K.htm.gz`.
- Rules 22 and 23 (the same survey). ICE's FY2025 10-K reports "Item 5.02." between "ITEM 9 (B)."
  and "ITEM 9 (C).": rule 2 read both as 9, the 5.02 between them broke rule 3's own-next-heading
  exemption, and version 10 left items 1-9B (540,293 characters) in no section. In a 10-K, 10-Q or
  20-F with another Item heading an "<n>.<nn>" one is none (rule 22), though it still ends the
  span of a heading not titled as its item (rule 5): Iron Mountain's exhibit index "Exhibit" /
  "Item" / "2.1" (Item 2, titled "1") and Next Group's "ITEM 2. BUSINESS DESCRIPTION" (its "Item
  2.01." dropped) would otherwise outspan "Item 2. Properties." and put Properties into 1B (7 of
  4,426 sampled documents); a titled one, RBI's "Item 9B. Other Information" before "Item 5.02.",
  keeps its span. ICE's "ITEM 1 (A). RISK FACTORS", Halliburton's "Item 1(a) | Risk Factors" and
  "Item 1.A." were new headings of Item 1 and rule 5 kept one span: they are the form's lettered
  item (10-K 1A-1C, 4A, 7A, 9A-9C; 10-Q 1A) when titled as it (rule 23; Ecolab's "Item 1(b)
  Financial Information About Operating Segments" stays 1); 87 of 107 10-Ks with a lettered
  heading change. Fixtures `contents/ice-10-K.htm.gz` and `contents/nxgh-10-K.htm.gz` (Next
  Group, 0001469709-16-000697). 185's scope (l), (m) (titles with a letter mark, or a letter and
  a space, "A Risk Factors") and (n), the 181 stored 10-Ks and 10-Qs outside the other clauses
  with an "Item 1(a)" or "ITEM 1.A" line in their text that version 10 changes for the better (of
  1,290 with such a line).
- Rule 4's running page headers (the same survey). AIG heads each page "ITEM 7 | Executive
  Summary", Delta "Item 7. MD&A - Critical Accounting Estimates", others "(Continued)": rule 5
  kept a page deep in the item as its heading, and the item before ("[Reserved]" Item 6) held the
  rest (AIG's 135,135 characters of MD&A, Corebridge's 97,836, Delta's 34,870; AIG's and
  Jackson's 10-Q statements started 37,000 and 110,000 characters late, Accenture's Business
  19,000). In a 10-K or 10-Q rule 4 now skips a same-key heading under a "|" or "/" heading when
  it is not titled as the item, one starting "|" or "/" under a titled heading, and one whose
  title is a kept one's then " (", " - ", " – ", " — " and more, or a page number; not after a
  Part heading kept since the current heading (AIG's 10-K/A heads "ITEM 15 | Exhibits," then
  "Part IV" then "ITEM 15 | Exhibits, Financial": without that stop the real heading was skipped,
  2 of 4,426). Fixtures `contents/hal-10-K.htm.gz`, `contents/aig-10-Q.htm.gz`,
  `contents/dal-10-K.htm.gz` and `contents/aig-10-KA.htm.gz` (AIG, 0001193125-17-143255). 185's
  scope (o).
  Rules 22, 23, 4 and 18b against version 10 before them: 5 of 100 random 10-Ks, 3 of 200 random
  10-Qs, none of 400 8-Ks, 1 of 150 more random 10-Ks, 1 of 150 10-Qs and 1 of 210 20-Fs change,
  each gaining or moving an item to its own heading or dropping an "<n>.<nn>" or contents line's
  section (Arrow's 10-Q's I-6 "Exhibits" contents line ran 168,370 characters over statements and
  MD&A its body heads with no Item: rule 15 places them since, next); with a missing core
  item 61 of 331 10-Ks (2025-26) and 10 of 651 10-Qs (2026); 20 of 80 sampled from 185's scope
  (o). Left: ICE's FY2015 7A starts at a cross-reference line (rule 5's longest span), "ITEM 9.A.
  INTERNAL CONTROL..." is not titled as 9A, and "ITEM 16.10-K SUMMARY" (read as 16.10) now joins
  15. 185's scope: 33,833 documents.
- Version 10's regressions (a sweep, 2026-12-04: 3,300 random stored 10-Ks, 10-Qs and 20-Fs, 300 a
  year 2016-2026, version 9 against version 10; 5 flagged: 3 version 10 wrong, 1 both wrong, 1
  version 10 right). Rule 3's exemption: Lifetime Brands' 10-K/A heads "Item 15.", a page's "Item
  15", its statements, then their schedule "Item 15(a)", and Caesars' "Item 9A on Form 10-K that was
  previously omitted", "Item 9A.", "ITEM 15." and a closing list: with the first item's own next
  heading no repeat the later one ended the contents, and Item 8's 99,892 characters (Caesars' 9A,
  9,784) were in no section. When the first two Item headings share a key that repeats after another
  key's, the body now starts at the second. Cyanotech's 10-K/A lists "Item 8." and "PART IV 15."
  over its body's "Item 8.": a Part heading between an item's two headings, not a cross-reference,
  naming another Part than the item's number does makes the second a repeat (Item 8 was its
  54-character contents line). Rule 21 read AVITA Medical's "Part II: Item 9.A – CONTROLS AND
  PROCEDURES" as Item 9, so 15 repeated first and its 9A was in no section: rule 23 reads rule 21's
  items too. The four split as version 9 did, outside 185's scope (as stored). Rule 15: Arrow
  Financial's 10-Q lists items 1 and 2 with page numbers only, heads its statements "PART I -
  Financial Information" (which rule 3 counts among the contents) and its MD&A with its title alone;
  RTB Digital's contents end "Item 6. Exhibits" over unheaded statements and a "Part I, Item 2."
  page header (version 9 filed them as I-6). The gap now starts after the contents' last Item
  heading, a missing item 1 starts at the first Part I heading in it that is not a cross-reference,
  and an item without entries matches its title: Arrow's statements and MD&A (168,333 characters)
  and RTB's statements (93,105) are placed. On the sample 21 change (the 3 10-K/As, 18 10-Qs gaining
  I-1 or I-2) and a re-run flags only the better one (a 10-K whose version 9 "Item 16" was a
  contents line over its forward-looking statements); on 8,059 recorded 10-Ks, 10-Qs and 20-Fs (most
  in 185's scope) 104 change: the 4 10-K/As, 100 10-Qs gaining I-1 (88) or I-2 (13), none losing a
  section, all in the scope (96 in (c)), so no clause. A second sample (3,232 more, 2026-12-04)
  flagged 2: a 10-K/A whose version 9 "Item 16" was a contents line over its explanatory note
  (version 10 right), and Aditxt's 10-K for 2024, which heads its statements after Item 15 "PART I -
  FINANCIAL INFORMATION", the auditor's report, then "Item 1. Financial Statements" (both wrong:
  version 9 kept them as Item 1 and had no Business; rule 17 dropped the Item heading and the Part
  heading ended Item 15, the statements' 235,959 characters in no section). Rule 17 drops a Part I
  heading right before such an Item 1 after a Part IV heading too: of 3,365 recorded 10-Ks and 185's
  367 in (d) only Aditxt's two change (both in (d)), and a re-run of the second sample flags only
  the version 10 right one. Fixtures `contents/lcut-10-KA.htm.gz`, `czr-10-KA`, `cyan-10-KA`,
  `rcel-10-KA`, `arow-10-Q` and `adtx-10-K` (Aditxt, 0001213900-25-026256).

Against the parser hermes runs: on 210 random stored documents 4 change, all fixed; on 100 sampled
from the scope's 10-Ks and 10-Qs with a `missing_core_item` finding 15; on 14 10-Ks with a
statements-titled Item 1, all 14 gain their Business section and 13 keep the statements in a section
(one opens them with a Part I heading and no item and leaves them out; Aditxt's, after Item 15, are
kept since: below); on 210 stored 20-Fs (80 random) 106 change (74 titles only, 30 gain their 3.D, 2
move it to the real heading), all inside the scope. Fixtures: `fixtures/contents/`.

## Item 1 the parser lost (`python-11` / `rust-11`)

Finding 142: of the 239 10-Ks filed 2024-2026 whose `missing_core_item` finding names Item 1 alone,
version 10 left 84 without it, so the company had no business profile and no peers by business.
Three shapes, each a rule (sections.py's docstring):

- Rule 3. Procter & Gamble's contents list "PART I Item 1. Business" (a Part heading: rule 21
  reads its item only without contents), Valaris' "PART I ITEM 1." over "BUSINESS", River
  Financial's "PART I." over "Business": the body's "Item 1. Business." was no repeat, 1A was the
  first, and Item 1 was in no section. When the heading right before the first repeat is the
  form's first item (a 10-Q's I-1) and its key's only heading before it, the body starts there;
  never back onto that item's own contents entry (the start of its key too: a 10-K's first two
  Item headings, a 10-Q contents listing Item 1 alone). 37 of the 84 (Trane, Prudential,
  Allegion, Casey's, First Citizens, Rexford: every 10-K).
- Rule 18c. "ITEM I. BUSINESS" (PulteGroup, Columbia Financial, HubSpot), "ITEM l." (Herc),
  "ITEM1." (Horizon), "Items 1.Business" (Gevo), "ITEM. 1" (Eos), "ITEM - 1." (FB Financial) are
  Item 1 when titled as it, only in a document where rule 2 or 18a/b read an Item heading (a
  document whose items rule 9 reads by title keeps that reading), and not when the line names
  another item number after a comma (Interparfums' 10-Qs: "Items 1. Legal Proceedings, 3. Defaults
  ..." in Part II, read as Item 1, cut Item 5 short). 28 of the 84, 4 more with rule 3.
- Rule 15. Hamilton Insurance heads its Business "Part I" / "BUSINESS", BioCardia "PART I.
  BUSINESS": a 10-K whose contents list Item 1 and whose body heads none gets it at the body's
  Part I heading (no entries, no title fallback). 14 of the 84.

83 of the 84 gain Item 1, nothing else changes in the 239; 24 companies without a business profile
gain the 10-K one reads; 71 of the twelve named companies' 72 10-Ks since 2021 gain Item 1 (the
72nd had it). Left: Western New England's FY2024 10-K (a cross-reference "Item 1A. Risk Factors
- ..." inside 1C is rule 3's first repeat). Regressions, version 10 against 11: 1 of 150 random
10-Ks and 10-K/As since 2021 changes (Eos, gains Item 1), 4 of 100 random 10-Qs (Waterstone's
"Item l." gains I-1; three I-1s move to their own "Item I." / "Item1." heading from the Part I
line or the balance sheet's title); of 100 sampled from each scope clause 13, 10 and 7 change,
all gaining or moving Item 1 / I-1. Migration 228's scope holds every changed document. The two
guards (a review's cases) change none of the 838 documents those runs parsed. Known limit, not
measured: a 10-K with an Item-numbered index and then a title-only contents with its own "PART I"
line gets Item 1 at that line (its text opens with contents lines). Fixtures
`contents/pg-10-K.htm.gz`, `phm-10-K`, `hri-10-K`, `bcda-10-K`, `wsbf-10-Q` (Waterstone,
0001437749-22-011317) and `ipar-10-Q` (Interparfums, 0001753926-26-000771).

## Item 7 by reference, sentences on an Item line, 3.D after an en space (`python-12` / `rust-12`)

Findings 200, 203 and 204 (sections.py's docstring, rules 12, 7 and 24):

- Rule 7. A 10-K whose Item 7 is a short reference to its MD&A had Item 7 replaced by the stretch
  with the most "Management's Discussion and Analysis" lines, and the contents' own line counted:
  Item 7 started there and ran over Items 1-6 (Deere's FY2025 10-K: 129,230 characters; 162
  10-Ks at 43 companies in the measurement below, JPMorgan's too). The contents' line still counts
  toward the stretch, but Item 7 starts at the first line outside the contents from its own start
  on (a line before it is another item's cross-reference: First Horizon's), from its end on when
  the section after it is a stop (a short reference titled for its item: Item 7's own lines are
  then its reference), and takes no text under 2,000 characters (FedEx's financial section's own
  contents); otherwise Item 7 stays its own short item. Not stopped, Item 7 starts at its own
  start (Lifetime Brands' MD&A after its "Item 7A"), and with its own title line the only one runs
  to the first stop (Southern's, AmBase's MD&A). Item 7's own lines count (Citigroup's and
  Synchrony's MD&A starts at theirs). 8 10-Ks at 4 companies still run Item 7 over Item 1, as they
  did (GE's index at the end, AT&T's bare-number contents: no table of contents is found).
- Rule 24. "See" / "Item 1A of this Report.", "Item 10 is incorporated by reference ...", "refer
  to" / "Item 5," / "“Market for ...” for further information", "in Part I," / "Item 1. “Business”;
  (b)" were item headings, and rule 5 kept the longest: Geron's Item 1 and 1A, Popular's Item 1 cut
  at "Part II," (the Part line right before the sentence), Coronado's Item 1 at
  "Business—Regulatory Matters—Australia", Capital City's 10-Qs' I-1 a 243-character note. A label
  ("a."), an answer ("none") or a name ("eBay") is no word of a sentence; a title followed by a
  line going on is one only after a line ending in ",", a lower-case word or "See", never "Table of
  Contents", "None" or a heading's own line (lululemon's Item 8 over "lululemon athletica inc.",
  Dover's Item 6 over "in thousands", Madison's "part" / "I – financial information" / "Item" /
  "1. Financial Statements." / "interim"). Rule 4 leaves such a line out of the body where the
  body heads its key with a title of the item, or the key is none of the form's (a 10-Q's "Item 1A
  of our Annual Report" in Part I); otherwise it stays while rule 5 would keep it or an untitled
  heading for the key (Morgan Stanley's FY2015 Risk Factors). Left out, it still ends the item
  before (no running header follows it) and every heading's span (rule 5), so a key keeps version
  11's heading unless that was the sentence; its text joins the section before. Kept, it opens no
  item. Rule 3 counts it as any heading unless only such lines repeat a key (InnSuites' "See" /
  "Item 1 for related discussion of seasonality." inside Item 7 had made Items 1-7 contents;
  Saker's "Item 2 contains forward-looking statements" still starts its body), and then leaves out
  of the body an untitled heading before version 11's start whose key a later heading titles
  (InnSuites' "Item 7A" / "GENERAL"); rule 15 takes it for no contents entry. A sentence stays in
  the body after a Part heading (First BanCorp's 10-Qs' MD&A after "Part II" / "presents,"), where
  its text would be in no section and rule 5 keeps no heading of its key (Pure Cycle's 10-Q's
  "Item 8"), and in a 10-Q while the key's other heading is not titled for its Part's item.
- Rule 12. POSCO's "Item 3.D." and "Risk Factors" an en space apart, and "Item 3.DRisk
  Factors", are 3.D; "Item 4AUnresolved" in Coincheck's contents is a sub-item, not Item 4 (it had
  ended the contents there and made Items 13-19 of the contents sections).

Old 11 against new 12 (Python, 2026-12-07) on 7,783 stored documents: the whole of migration 262's
scope as listed on hermes at 23:24 UTC (3,176) and 4,607 outside it (from the findings', the
reviews' and random samples): 2,125 change at 610 companies (1,236 10-Q, 773 10-K, 91 amendments,
20 20-F, 5 transition reports), every one in the scope; none outside it changes. No document loses
a key its form has: the 666 keys gone from 611 documents are keys no 10-K or 10-Q has (a 10-Q's
"I-1A", "I-7", "I-9A": cross-references to the annual report). Where text went and the moves out
of every section, counted and named: [DESIGN.md](DESIGN.md#item-7-by-reference-and-sentences-on-an-item-line-parser-v12).
Known limits, each as in version 11: a stopped Item 7 whose MD&A follows later starts there and
leaves its own reference (24 10-Ks, 240-416 characters: JPMorgan, Exxon Mobil); Morgan Stanley's
FY2015 split; AmBase's Item 8 starting at its "Item 8 – Note 7" sentence; a sentence's wrapped
"Part II." line ending an item (First Horizon's FY2017 Item 1); GE's and AT&T's Item 7 over Item
1; a quoted risk factor title over 200 characters is not read on. Fixtures
`contents/de-10-K.htm.gz` (Deere, 0001104659-25-122321), `gern-10-K` (Geron,
0000886744-26-000008) and `posco-20-F` (POSCO, 0001193125-24-119728). Re-parse: migration 262,
below.

## A 10-Q's Part I items placed by its contents (rule 15, `python-9` / `rust-9`)

JPMorgan's 10-Q lists "Item 1. Financial Statements" and "Item 2. MD&A" in its contents, each with its
entries ("Consolidated statements of income (unaudited) ...", "Consolidated Financial Highlights"),
and heads neither in the body, so rule 3's body started at Item 3 and the statements and MD&A were in
no section (4 of 4 JPM citations dead-ended). BRT Apartments' 10-Q loses Item 1 another way: its
contents end with Part II's items, so the body's "Item 1" counts as Part II's. Rule 15: when a 10-Q's
body has no I-1 (or I-2) and its contents list the item, the first line between the contents and the
body that is one of the item's entries (by rule 9's core and fold; or, with two words or more, the
start of one) starts it. 7 of 174 sampled documents gain I-1 (and JPM's I-2); the other 167 parse
byte for byte as before. Fixture: `jpm-10-Q.htm.gz` (whole pages of the stored 10-Q, its header's
dimensioned contexts dropped). Version 10 starts the gap after the contents' last Item heading (a
Part heading after it is the body's), places a missing item 1 at the first Part I heading there
that is not a cross-reference, and matches an item with no entries by its title (Arrow Financial's
10-Q, above).

## Tables in the text

`html_to_text` (rule 1) ends every block element, `<tr>` included, with a newline and every cell with
a space, so a table row is one line ("Total assets $ 206,803 $ 111,601"; a label whose `<td>` holds a
`<p>` puts its figures on the next line). The web reader reads tables back from that
(`services/web/src/reader/blocks.ts`), and leaves out page numbers and "Table of Contents" lines,
without a reparse. Changing how cells or rows are written changes every stored offset (citations,
the search index, diffs, peers' mentions, thesis pins' `?at=`): don't, unless all of them are rebuilt.
Parser v7 keeps the text exactly and records the tables beside it (next section).

## Tables beside the text (rule 11, `python-7` / `rust-7`)

Beside each section the parser records the HTML tables whose rows lie in it, in
`silver.filing_tables` (migration 067): one row per table with its `[char_start, char_end)` in the
section's text and `rows` as jsonb, each row with its own offsets and its cells' text in order
(spacer cells kept, `spans` for colspans, `head` for header rows). A table needs two rows with
text. The text, keys, titles and offsets are unchanged, so nothing that reads stored text moves;
a document parsed before v7 has no table rows until it is parsed again (readers fall back to the
text). A re-parse that produces exactly the stored sections keeps their rows and `parsed_at`
(only `parser_version` and the tables change), so `parser-index` re-indexes nothing for it.
Rule details and measurements: [DESIGN.md](DESIGN.md#tables-beside-the-text-rule-11-python-7--rust-7).

## Page furniture: left out where the text is read, not stripped (parser v7 decision)

Page numbers, "Table of Contents" links and running headers stay in the stored text: stripping
them would move every offset (citations, thesis pins' `?at=`, search passages, What changed
diffs, peers' mentions). One rule leaves them out where text is read, in two copies checked
against the same cases (`services/web/src/reader/furniture.cases.json`): web
`reader/furniture.ts` (the reader, the Business step, pinned quotes) and SQL
`gold.page_furniture_lines` (migration 068: search passages and snippets). What Changed
(`diff.py` rule 1, the Query API's `changes.py`) and earnings releases (`releases.py` rule 1)
skip furniture their own way. The rule, the decision and its measurements:
[DESIGN.md](DESIGN.md#page-furniture-left-out-where-the-text-is-read-not-stripped-parser-v7-decision).

## Section diffs and search index (`parser-index`)

A batch job in the same image (`filing_parser/index.py`, migration 021) that turns parsed
sections into:

- **Search passages** (`gold.section_search`): every served section cut at line boundaries into
  ~2,000-character passages (`gold.refresh_section_search`), each with its `tsvector` and offsets
  but no text. The [Query API](../query-api/README.md#search)'s `/v1/search` ranks them and cuts
  snippets from `silver.filing_sections`.
- **What changed** (`gold.section_diffs`, `gold.section_changes`): Risk Factors and MD&A (10-K
  `1A`, `7`; 10-Q `II-1A`, `I-2`) compared with the previous 10-K / 10-Q and, for a 10-Q, the
  same quarter a year earlier. A transition report is its family's (204): a 10-KT among the 10-Ks,
  a 10-QT among the 10-Qs, so the 10-K after a fiscal-year change is compared with the 10-KT. Paragraph-level, focused on substance: new, removed and rewritten
  paragraphs (with word-diff opcodes) are stored; unchanged ones, minor edits and number-only
  updates are counted. The algorithm and thresholds are specified in `filing_parser/diff.py`'s
  docstring (bump `ALGORITHM`, now `diff-1`, with any change: every diff is recomputed, oldest
  first, for hours). Diffs are Python, not SQL like the other transforms, because alignment needs
  fuzzy matching and difflib. The Query API reads the stored diff a second time on each request
  ([What changed](../query-api/README.md#what-changed): page furniture, split paragraphs, calendar
  rollovers, periods, ranking), so a noise or ranking rule belongs there and needs no recompute.

Incremental: `ops.section_index` is the checkpoint (one row per filing: when its sections were
parsed, which filings its diffs used). `ops.section_index_pending` returns filings whose sections
are new or re-parsed, and filings whose comparable filing changed (it arrived later, since the
crawl goes newest first, or was re-indexed) or whose diffs come from another algorithm version.
Each batch of filings commits with its passages, diffs and checkpoint rows, so a stopped run
resumes and a re-run is a no-op. Filings never indexed or diffed come first, then the rest oldest
first (migration 071), so re-indexing history never delays a new filing. One run at a time
(advisory lock; a run that finds it taken does nothing and logs so, never "complete").

```bash
make section-index LIMIT=5000   # parser-index --limit 5000 [--batch 25]
parser-index --passages         # only the passages built before migration 068 (below)
```

### Parser-output checks (migration 072)

The parity tests prove Python and Rust agree; these prove what they agree on is right ("Item
7.01Regulation" keyed 3,465 8-K sections "7" in both). Each filing section-index indexes goes through
`ops.check_sections`: `invalid_key` (a key the form doesn't have: 8-K items 1.01-9.01, 10-K items with
4A, 10-Q items of their Part, 20-F items with 3.D, 6-K and 40-F documents (095), exhibit keys),
`missing_core_item` (an original 10-K without 1, 1A, 7 or 8, or 20-F without 3.D, 4, 5 or 18, unless
it has a cross-reference index; a 10-Q without Part I items 1 and 2), `duplicate_section`,
`empty_section` (nothing past the heading; a 10-K's reserved Item 6 isn't one), `no_sections` (a
stored document a day old with no section of its own: its exhibits' are counted in the detail, 182)
`exhibit_unread` (a stored exhibit with no section in a filing that has sections, 182),
`missing_listed_item` (an 8-K without a section for an item EDGAR's index lists for it, 9.01 aside,
unless a section's title names it: 199; some filers' index lists an item their 8-K never names) and
`text_between` (a 10-K's or 10-Q's core item followed by over 5,000 characters in no section, over
3 times its own: a Part line ended it, rules 4 and 20; 199, `invariants.text_between` its twin) and
`figures_outside` (a 10-K, 10-Q or 20-F whose printed facts, at least 50 and dei's aside, lie
more than half in no section: a contents read as the body, statements before the first section, a
cross-reference index layout; 210, 20-Fs since 211, `invariants.figures_outside` its twin) and `cover_only` (a
40-F whose sections, its exhibits' included, hold under 50,000 characters: its annual report not
stored; 211, `invariants.cover_only` its twin).
Findings in `ops.section_findings` (keys and counts, never text), stamps in `ops.section_checks`; counts for ops_reader in
`ops.parser_quality_summary` and on the public status page. `filing_parser/invariants.py` holds the
same rules for the tests (`test_invariants.py` checks they are the migration's), run over every real
filing in `tests/fixtures`, including Chicago Rivet's "Item 7.01Regulation" 8-K (`cvr-8-K`).
Known gap, both parsers: a 10-Q whose Part I Item 1 heading isn't an Item line (Molina, TriNet; 14,882
10-Qs on hermes) has no `I-1`; the fixtures' tests mark it a strict xfail.

### Statement lines (migration 074)

For each 10-K and 10-Q it indexes, section-index reads the filing's own statement tables with
`filing_parser/statements.py` (its docstring is the spec; `READER`): revenue, net income, total
assets and total liabilities and equity as printed in the current period's column, times the table's
scale words, every candidate kept (`silver.statement_lines`, one `silver.statement_reads` row per
filing, lines or none). The current period is the filing's period of report read through
`silver.report_period` (migration 205): where the SEC gives a 10-K's or 10-Q's filing date there
(Sonic Automotive's 10-Qs), the latest end of the filing's own XBRL durations; the index rows'
period (What changed's pairing) is read the same way. `ops.check_financials` compares them with gold (`statement_mismatch`, a
warning; a 10-Q's quarter only with the shortest duration the filing states for the line, since
migration 178: a cash flow statement prints only the year to date) and the company's confidence
mark counts them; a read makes the company's check due, so
the facts-fetcher catch-up compares within the hour. Measured: the reader agrees with the filing's
own XBRL on 97-100% of the lines it finds in 97 recent 10-Ks; on hermes' first 300 parsed
10-K/10-Qs, 4 findings in 367 comparisons (two gold's side, two the reader's: migration 074's
header). A rule change bumps `READER`: the catch-up re-reads every filing.

### Release figures (migration 165)

For each 6-K it indexes, section-index reads the results release's own tables, section by section
(the 6-K's own document, then its exhibits by number, each section's tables by number:
`index.served_tables`), with `filing_parser/releases.py` (its docstring is the spec; `READER`): revenue, net income (the owners'
share first), operating income and total assets of the release's own period ("3Q26", "Three months
ended September 30, 2026", a 6-K dated by its filing reads the quarter it reports; one whose period
of report is after its filing date is read as of its filing, migration 216; a label is the
company's fiscal quarter before its calendar one, and takes the date its statements give the
quarter: CAE's "Q4-2022" is January-March 2022), times the scale the
table names (or the row's own units cell: "Revenue | M$ | 861.6"), in the currency it names (else
the head's, when it names one, else the one the nearest short line before the table states, such as
"(Expressed in Canadian Dollars)"; none named or a bare "$" beside one currency is that one, and a
bare "$" beside none named is "$"), one figure per metric and period or none. A joint venture's, a
share basis's (a proportionate one too) or another entity's figures are never the company's (an
investee's results, a note on an investment in one, its initials; its tenants' sales), nor a
convenience translation (a table titled one; a column headed one), nor a table of variances, nor the
rows below a head or heading row inside a table naming a non-GAAP or non-IFRS view (a comparative
marked restated, "(Adjusted, Note 1)", is no such view), nor a table printing what a
reconciliation's "Adjusted" column gives (its "As recorded" column is read); a revenue line followed
only by other revenue lines, then a revenue line, is a part of that total, which is read; a row
"attributable to parent company" is the owners' line, not a parent company's own statement, and so
is the common shares' where no preferred dividends are printed and the release's whole net income
less it is nothing or a non-controlling interests' figure it prints (else `common_unproven`), but
no owners' line below one naming dividends or preferred shares (`after_dividends`); a line naming a
part of the company (a segment, "our results for corporate") dates no table; a table reprinted cell
for cell in another exhibit is one witness, not two; of agreeing figures, the consolidated column's
over the parent company's; a net income or operating income with no scale named beside a revenue
read with one, or with no revenue read beside lines read with one that its table doesn't print, is
left out (`unscaled_beside_scaled`).
Figures go to `silver.release_figures` with the section, table, row and column; one `silver.release_reads` row per
6-K with what was left out and why. Gold reads them after every XBRL tag, only where no XBRL figure
of the metric ends near the period (migration 165); a read makes the company's gold due, so the
facts-fetcher catch-up rebuilds it within the hour. A re-read with the same figures keeps its rows
and `read_at`, by this reader or an earlier one (relabelled, migration 237): a re-parse or a
`READER` bump makes nothing due where no figure changed. Measured against the XBRL ~470 companies'
6-Ks carry: 99.3% of the figures gold would read equal the filing's own facts (migration 165's
header). A rule change bumps `READER`: the catch-up kind `releases` re-reads every stored 6-K (~16
minutes) and rewrites only those whose figures change (their companies' gold due, each history
replayed from its first release). 216: releases-2 (a 6-K dated after its filing); 237: releases-3
(scales, currencies, joint ventures and other entities, fiscal quarters, non-GAAP heads, revenue
totals, net income attributable to the parent company, a month's day never a year after the
release's, heads inside a table read on all their rows, Spanish months); 252: releases-4 (a year to
date is the fiscal year's months, a period line dates a head of bare years unless it names a part of
the company, Roman quarters, parentheses in cells of their own, the common shares' line where the
release proves it, restated comparatives, variance tables, initials, tenants' sales, proportionate
bases, reconciliations as recorded, no owners' line after dividends, an owners' row under a loss
heading a loss (under "Loss (profit)" the other way round), net income anchored by its whole or its
owners' lines alike, a reprint one witness, the consolidated column over the parent's, never a
per-share amount under the owners' words).

### Search without page furniture (migration 068)

`gold.refresh_section_search` blanks a section's page furniture (as spaces, so offsets stay)
before `to_tsvector`, and stores the blanked lines per passage (`gold.section_search.furniture`);
snippets and exact phrases read through `gold.blank`, so they are clean at once even for older
passages. `ops.section_index.passages_rule` = `furniture-1` marks filings rebuilt this way.
The hourly [catch-up](#catch-up) rebuilds older filings' passages without touching diffs;
`parser-index --passages` (Helm CronJob `section-passages`, emergency only) does all of them at
once. After a full rebuild, `REINDEX INDEX CONCURRENTLY gold.section_search_tsv`.
Details: [DESIGN.md](DESIGN.md#search-without-page-furniture-migration-068).

Config: `DATABASE_URL`, `SECTION_INDEX_LIMIT` (default 5000; 20,000 in the Helm values),
`SECTION_INDEX_BATCH` (25), `CATCHUP_SECONDS` (1200), `PARSER_CATCHUP_PER_RUN` (3000). Helm: CronJob
`section-index` (hourly at :40; ships suspended, the Flux release turns it on). Progress:
`ops.section_index_status`; counts per compared section: `ops.section_change_summary`.

### Catch-up

A deploy that changes the parser (`PARSER_VERSION`, both parsers), the passages (`SEARCH_RULE`) or the
diffs (`diff.ALGORITHM`) needs nothing run by hand (migration 071, `filing_parser/catchup.py`). Once a
`section-index` run has done its own work, it:

1. re-queues up to `PARSER_CATCHUP_PER_RUN` documents whose sections an older parser wrote, oldest
   filing first, through the document crawl's outbox (`ops.doc_crawl_targets.published_at`):
   `doc-crawler` publishes them to `documents.backfill` and `parser-backfill` parses them, never the
   live parser. Only while the crawl has under 1,000 targets of its own pending, its outbox under
   3,000 events and under 6,000 of the last day's requests wait for parser-backfill. A document the
   live doc-fetcher stored has no crawl target; it gets the row the crawl writes for a filing it
   finds already stored. Each document is re-queued once per version. Paused, the kind is measured
   again only 23 hours after its last measurement (the count is kept between, note "paused: last
   count kept"): its selection took 7-9 s an hourly run on hermes at version 9, 48-91 s at
   version 10's scope (185's header) and 104 s at 11's (228's), so a kind that has caught up is
   paused again;
2. runs the parser-output checks (072) on every stored document no check of
   `ops.check_sections_version()` has seen, oldest filing first, 10,000 a transaction, for up to 5 of
   those minutes (kind `check_sections`; 634,653 documents on hermes; the backlog query took 149 s
   per batch until 079 made it an anti-join, 0.2 s);
3. reads the statement lines (074) of every stored 10-K/10-Q with tables that the current
   `statements.READER` hasn't read, oldest filing first, 100 a transaction, for up to 5 minutes
   (kind `statements`, `ops.statement_backlog`);
4. reads the release figures (165) of every stored 6-K with tables that the current
   `releases.READER` hasn't read, oldest filing first, 100 a transaction, for up to 5 minutes (kind
   `releases`, `ops.release_backlog`); each read that changes figures makes its company's gold
   due; one with the same figures is relabelled (237);
5. gates every filing with printed facts (rule 14) and no current gate (migration 167:
   `ops.gate_backlog`, `silver.gate_facts`), newest filing first, 200 a transaction, for up to 5
   minutes (kind `gate`): each silver fact of the filing against the number the filing prints at
   its line (agreeing within half a unit of the printed precision, 234); a gate makes the company's
   financial check due (a disagreement is a `printed_mismatch` finding);
6. rebuilds older passages for the rest of `CATCHUP_SECONDS` (never past 50 minutes into the job, so
   the next hour's run is never skipped), oldest filing first, under the same lock as
   `section-passages` (one waits for the other; both take the same filings, so they can overlap in
   time without harm);
7. measures diffs of an older `ALGORITHM` (the run itself recomputes them).

Re-parsed documents whose sections change are re-indexed by the next runs (after new filings).
Progress: `SELECT * FROM ops.catchup_status` (`paused`, `behind`, `in_flight`, `done_last_day`,
`eta`, `note`). A new version's backlog is recorded when its first run starts; a run locked out by
a hand-run job (`section-passages` holds the lock) records every kind as `skipped: lock held` with
its last count (079). The parser kind ships paused (migration 071): it is measured every hour and re-queues
nothing until the owner runs

```sql
UPDATE ops.catchup SET paused = false WHERE kind = 'parser';   -- `true` pauses it again
```

Version 9 (rules 14 and 15) is scoped (migration 166): `ops.parser_catchup` re-queues a document
below 9 only when version 9 changes it (inline XBRL, a 20-F, or a 10-Q with a `missing_core_item`
finding); 135,135 of 666,263 on hermes (2026-11-28), ~45 hours. Migration 166 ships the parser kind
paused (the owner's OK of the measured budget first). Version 10 (rules 16, 4, 3, 17, 18, 12b, 10d
and 19) is scoped too (migration 185): an 8-K with a `no_sections` finding and no sections, a 10-Q
with a Part I section after a Part II one, a 10-K or 10-Q with a `missing_core_item` finding (rules
3 and 18), a 10-K whose section 1 is titled as the statements, a 20-F whose 3.D heading or titles
span lines (rules 12b, 10d), or an 8-K with a section titled as a cross-reference or without a
section for an item EDGAR lists (rules 19 and 3), text left between sections (rules 4 and 20), or
sections under 20,000 characters with most printed facts in none (rule 21), with a section keyed
an 8-K item number or titled with a letter mark, 181 listed with a lettered item line (rules 22 and
23), or a section headed by a running page header (rule 4); 33,833 documents, 11.3 hours
(recounted 2026-12-04). A document no version gave sections now counts as parsed by the version
before the current one (228: at most 9), so an unscoped version re-queues it. Version 11 (rules 3,
18c and 15's 10-K Item 1) is scoped too (migration 228): a 10-K or 10-K/A without section 1 but
with 1A-4, a 10-Q or 10-Q/A without I-1, or one whose I-1 starts on no Item line; 17,325 on hermes,
9,550 outside 185's (2026-12-04), 3.2 hours more. Version 12 (rules 12, 7 and 24) is scoped too
(migration 262): a 20-F whose section 3 holds a 3.D line after an en or em space or run in, or a
section titled by a sub-item run in; a 10-K whose Item 7 starts with the MD&A line before every
other section; a 10-K or 10-Q section whose head reads as a sentence on an Item line (a title then
a line going on only when the section before ends no sentence); 3,176 on hermes (2026-12-07), of
which 2,125 change, about 1.1 hours; 262 sets no pause (a paused kind starts it once unpaused).

From the next `section-index` run (hourly at :40) it re-queues 3,000 documents an hour, which
`doc-crawler` publishes within about 30 minutes and `parser-backfill` parses: on 2026-11-16, 595,775
documents predated rust-7, about 8 days. Version 8 (rules 12 and 13) restarts that count: every stored
document is re-queued once more (a 10-K, 10-Q or 8-K re-parses to the same rows, kept with their
`parsed_at`, so nothing is re-indexed), about a day more than finishing v7 would have taken; the
re-queue also waits while the crawl has over 1,000 targets pending (its first foreign plan). Passages are not paused: 433,157 filings predated
`furniture-1` (hours).
Cost and index size: [DESIGN.md](DESIGN.md#section-diffs-and-search-index-cost).

## Peers by business

`parser-peers`, a weekly batch job in the same image (`filing_parser/business.py`, its docstring is
the spec; `ALGORITHM` stored with each profile, now business-3; migrations 047, 160, 260), compares
what companies say they do: TF-IDF term vectors of each company's latest usable 10-K Item 1 or
20-F Item 4 (standard library only, no paid embeddings, no external calls). It writes
`gold.business_profiles` (the filing and section each profile came from, its most distinctive
terms), `gold.business_peers` (each company's 60 most similar companies and the shared terms, so
the [Query API](../query-api/README.md#peers) can say why), `gold.business_mentions` (companies
its text names as competitors, with offsets to cite) and `gold.business_relations` (companies it
names anywhere else: customers, suppliers, partners, owners, `ownership` for a majority or a
stake of 10 to 50 percent), replaced in one transaction per run; one run at a time (advisory
lock). A cross-reference Item 1 (Intel, GE, McDonald's) gives no profile, and neither does a
company that stopped reporting (`silver.stopped_reporting`, 260: an acquired Kenvue is no one's
peer; nothing names it). Method, cost
and how the settings were chosen: [DESIGN.md](DESIGN.md#peers-by-business).

```bash
parser-peers   # DATABASE_URL; no options
```

Helm: CronJob `business-peers` (Sundays 05:30 ET, not suspended, 1 GiB limit); run it once by hand
after the deploy that adds migration 047. Until a run has stored peers, the Query API ranks them by
SIC and size.

## Parser v7 rollout (runbook)

Deploying v7 on hermes (what ships, re-queueing earnings releases, the full `parser-reparse`,
`section-passages`, verification and rollback): [DESIGN.md](DESIGN.md#parser-v7-rollout-runbook).
Since migration 071 its step 4 happens by itself and steps 2-3 once the parser kind is unpaused
([catch-up](#catch-up)).

## Tests

`pytest services/parser`: `test_business.py` runs the peers rules on the openings of ten real 10-K
Item 1 sections (`tests/fixtures/business`, hermes 2026-11-09: Vertiv, Eaton, nVent, Deckers, Crocs,
Nike, JPMorgan, Bank of America, Intel's cross-reference, Microchip's mis-parse);
`test_business_db.py` runs `parser-peers` on them in Postgres (rerun replaces, stub skipped, RLS,
a company that stopped reporting left out); `test_sections.py` parses real NVIDIA 10-K, 10-Q and 8-K documents
(`tests/fixtures/*.htm.gz`), three real Q3 2026 10-Qs with titled but unnumbered items for rule 9
(`moh-`, `eix-`, `tnet-10-Q.htm.gz`: Molina, Edison International, TriNet; the hidden inline-XBRL
header is emptied to save space, the extracted text is unchanged), plus small synthetic cases for
the quirks above; `test_db.py` needs
`TEST_DATABASE_URL`. `test_diff.py` runs the diff rules on real NVIDIA sections (fiscal 2026 vs
2025 10-K; Q2 FY2027 10-Q vs Q1 and vs Q2 FY2026); `test_index_db.py` runs `parser-index` on
them in Postgres (incremental runs, late priors, re-parses, algorithm bumps).
`test_rust_service.py` runs both parser services on the same stored documents and expects
identical section and table rows, and the Rust service keeping `parsed_at` on an unchanged re-parse
(`PARSER_RS_BIN`, `TEST_DATABASE_URL`); `test_sections.py`'s `test_tables_*` are rule 11 (synthetic
cases, and on the fixtures each row's text equals its cells and the walk equals `text_content()`;
`services/parser-rs/tests/sections.rs` copies them); `test_db.py` the table rows and the kept
`parsed_at`; `test_index_db.py` migration 068 (the furniture rule against the web's cases, a phrase
across NVIDIA's page break, `--passages` leaving diffs alone); `test_rust_tls.py` checks that the Rust
parser connects or fails for every `sslmode` exactly where libpq does, against a TLS-only server
(CI). `test_gate_db.py` runs the gate (migration 167) on NVIDIA's 10-Q: statuses, lines, both
values of a disagreement, the backlog and the `gate` kind, the `printed_mismatch` finding, gold's
lines and the trust count (168); `test_gate_fixtures_db.py` is the proof layer's CI check: every
fixture filing with inline XBRL, parsed and gated with the silver facts hermes holds for it
(`fixtures/gate/silver-facts.json.gz`), fails when a figure stops linking to its printed line.
`test_invariants.py` checks every fixture's keys and core items (072's rules);
`test_section_checks_db.py` runs `ops.check_sections`, section-index's call and the catch-up.
