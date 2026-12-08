# parser: design notes

Why the parser's rules are what they are, what each change measured on production's stored
filings, and the runbooks. [README.md](README.md) is the entry point; the section algorithm is
specified in `src/filing_parser/sections.py`'s docstring.

## Items titled but not numbered (rule 9)

Rule 9 only runs when a 10-K or 10-Q has no "Item N"
heading at all, so every filing with numbered items parses exactly as before; it matches whole
lines against the official Form 10-K / 10-Q item titles (`TITLES_10K`, `TITLES_10Q`), takes the
item and Part from the title, and skips a title outside its Part ("Legal Proceedings" inside
Part I's financial statements). About 150 of 94,000 stored 10-K/10-Q documents had no sections
before it.

## A decimal item run into its title (rule 2, `python-6` / `rust-6`)

An 8-K heading written without a space after its number ("Item 7.01Regulation FD Disclosure") failed
the word boundary after "7.01", so the heading fell back to item 7 with the title "01Regulation FD
Disclosure". A decimal item now ends before anything but a digit ("Item 7.012" is still item 7). On
production (2026-11-10) the rule had keyed 6,233 8-K sections by their first digit instead: 9.01 as 9
(2,497), 2.02 as 2 (1,340), 7.01 as 7 (899), 8.01 as 8 (623), 5.0x as 5 (451), 1.01 as 1 (275), 3.0x
as 3 (120), 4.0x as 4 (28), nearly all of documents in the crawl queue. Stored rows change only when
re-parsed: re-queue just those 8-Ks through the crawl outbox (the runbook has the SQL; about 13 rounds
of 500, a few hours of trickle, then `section-index` re-indexes them) rather than `make reparse`, which
reads all ~396,000 documents and ~217,000 exhibits, rewrites ~2.2M section rows and makes `parser-index`
rebuild every passage and diff (hours on hermes). Both parsers must be deployed first: production
serves parser-rs rows.

## Section titles (rule 10)

`python-5` / `rust-5` clean the stored `title` and nothing else (text, offsets, keys and which
heading is kept are rules 1-9's; the audit's M4): leading separators and invisible marks go ("‑
Exhibits", "| Risk Factors", an LRM, ", “Regulation FD Disclosure”"), a quoted or cross-referencing
title keeps what's between its quotes (Deckers' Item 7, ', “Management’s Discussion …,” of our
Annual' → the title), dot leaders go, and on a 10-K or 10-Q a title cut where its line wrapped
("MANAGEMENT’S") takes the following lines while they continue one of the standard item titles of
`TITLES_10K` / `TITLES_10Q` (at most 3 lines of at most 120 characters). Measured on production's
stored titles (2026-11-09; the rule re-derived from each section's own first lines): a 0.5%
random sample changes 181 of 8,106 titles (2.2%; about 44,000 of 1.97M), all wrapped titles
completed; of the 1,980 titles starting with punctuation other than "[", "(" or "{", 1,968 change
and 109 that were only punctuation become empty (the web app then names the section from its key).
"[Reserved]" (13,878 titles) is a real title and stays. An 8-K whose kept heading is a sentence
(", including Exhibit 99.1, is furnished …") keeps the sentence without its comma: the heading
itself is in the text, which rule 10 doesn't change.

Existing rows change only when re-parsed (`make reparse`, or the crawl outbox for some documents);
a reparse rewrites the sections' rows and so their `parsed_at`, which makes `parser-index` recompute
their search passages and diffs. New filings get clean titles as soon as both parsers are deployed.

## Tables beside the text (rule 11, `python-7` / `rust-7`)

Beside each section the parser records the HTML tables whose rows lie in it, in
`silver.filing_tables` (migration 067): one row per table with its `[char_start, char_end)` in the
section's text and `rows` as jsonb, each row with its own offsets, its cells' text in order (empty
spacer cells kept, so columns line up: a row's columns are its cells' colspans summed), `spans` when a
cell spans columns, `head` on a `<thead>` row or a row of `<th>` cells. A cell's text is the text's
own characters (rule 11b maps each cell of the HTML tree onto rule 1's text: collapsed spaces,
stripped lines and dropped empty lines included), so `text[row.start:row.end]` is that row's line(s)
and a reader can find the table a quoted passage comes from by offsets. A table needs two rows with
text in the section (single-row tables are bullets and layout: 42% of tables in the sample below);
a table that straddles an Item heading gives each section its own rows.

The text, keys, titles and offsets are rule 1-10's, unchanged (`test_tables_on_real_filings` checks
it on the fixtures), so nothing that reads stored text or offsets changes. A document parsed before
v7 has no table rows until it is parsed again; readers fall back to the text (the Query API's
earnings releases do). The writer (`db.write_sections`, parser-rs `db.rs`) keeps a document's
section rows and their `parsed_at` when a re-parse produces exactly the stored sections (it updates
`parser_version` and replaces the tables only): `parser-index` keys on `parsed_at`, so a re-parse
for tables re-indexes and re-diffs nothing, and What changed never goes stale during it. A section
row deleted (a re-parse with other text, the other parser's rows) deletes its tables (the foreign
key cascades).

Measured on 205 documents and 130 exhibits sampled from hermes' `bronze.filing_documents` and
`filing_exhibits` (2026-11-15): 4,030 tables (42% of them single-row), 29,575 rows; the tables' JSON
is 37% of 10-K and 10-Q section text, 28% of 8-K items' and 54% of exhibits', about 15 GB for every
stored filing before TOAST compression. The walk rebuilt `text_content()` exactly on every sampled
document and on 20,000 fuzzed ones. Python parse time went from 46 ms to 100 ms on NVIDIA's 10-K
(parser-rs does the same walk in the pass that already builds the text).

## Printed facts and contents-placed items (parser v9)

Why (the owner, 2026-11-27): every audit's top finding was trust; the numbers were right (12 of 12
traced) but unprovable, because figures (XBRL facts) and documents (sections) were never linked at
the line. Inline XBRL already holds the link in bronze: rule 14 records it at parse time, in the same
walk that builds the text, so its offsets are the text's by construction (both parsers, compared by
`test_rust_service.py`, `scripts/fuzz.py` and `tests/sections.rs`).

- What is kept: undimensioned `ix:nonFraction` facts with a period (62-71% of printed facts are
  dimensioned: segments, members; gold reads undimensioned facts). Keeping them all would cost ~8 GB
  instead of ~2.6 GB (budget in docs/test-people/reports/proof-layer/budget.md). `ix:nonNumeric`
  holds text blocks, not figures: not kept.
- Contexts and units are read on the tree before rule 1's drops (`ix:header` sits in a
  display:none `div`); a fact whose context is unknown, dimensioned or without a period isn't kept.
  Values are not computed here: the attributes are stored as written and SQL reads them (167), so a
  format rule changes without a re-parse.
- One row per document (not per section): a fact outside every section (a cover page's shares, a
  10-Q whose statements no rule finds) is kept with no section, so the gate can tell "printed, not in
  the reader" from "not printed".
- Measured on 173 stored documents (md5-sampled per form and year, 2019-2026): 1,245 `ix:nonFraction`
  a 10-Q (437 kept), 1,737 a 10-K (654), 2,351 a 20-F (679); 13% of a 10-Q's kept facts sat outside
  every section before rule 15 (statements outside I-1). Prototype gate on the same sample: 13,721 of
  13,738 matched silver facts agree with their printed value, 17 disagreed, all a reading problem
  (`ixt-sec:numwordsen` "no"/"zero"/"nil", ".00"), which 167's reader handles.

Rule 15 (contents-placed Part I items): a contents heading's entries are the lines after its title up
to the next contents heading, page numbers and "Page" left out; the gap is the text between the
contents and the body's first heading. Matching by rule 9's core and fold keeps "Consolidated
financial highlights (unaudited)" equal to the entry "Consolidated Financial Highlights"; a line of
two words or more may start an entry ("CONSOLIDATED BALANCE SHEETS" starts "Consolidated Balance
Sheets as of March 31, 2025 and December 31, 2024"; three words missed AEI's statements). The rule
runs only when the body lacks I-1 or I-2, so every other document parses as before: on the sample,
167 of 174 byte for byte, 7 gain I-1 (6 BRT-style, JPMorgan also I-2). On hermes 13,600 10-Qs miss
I-1 or I-2 (`ops.section_findings`), all inside 166's re-parse scope; their sections change, so
section-index re-indexes them (hours).

Scoped re-parse (migration 166): a document below 9 is due only when version 9 changes it: inline
XBRL (`bronze.filing_xbrl` ok), a 20-F (no extract says which carry it), a 10-Q with a
`missing_core_item` finding. Every other stored document (8-K, 6-K, 40-F, pre-iXBRL 10-K/10-Q) keeps
`rust-8`: its v9 output is v8's. 135,135 documents, 335 GB of HTML; parser-backfill's measured peak
(192-224 documents, 500-900 MB a minute) makes ~8 hours parser-bound, ~45 hours at the catch-up's
3,000 an hour. A version after 9 scopes nothing unless it adds its own rule.

## Item 7 by reference and sentences on an Item line (parser v12)

Why: findings 203 and 204 (rule 7 started Item 7 at the contents' MD&A line; rule 5 kept a sentence
wrapped onto an "Item N" line as the item's heading) and 200 (a 20-F's 3.D after an en space).

- Rule 7 counts the contents' MD&A line toward the stretch but starts Item 7 at no line of the
  contents. Leaving the contents' lines out of the count (the first draft) cost 14 10-Ks their real
  MD&A (a 10-K whose MD&A follows in its annual report states it once there: the stretch fell
  below two lines and Item 7 stayed a stub). Item 7 starts at the first line outside the contents
  from its own start on, or from its end on when it is stopped: the section after it starts where
  it ends, is headed by a title of its item and is under 2,000 characters or never says
  "discussion and analysis" (a reference such as "Item 7A ... Not applicable."), so Item 7's text
  ends there and its own lines are its reference. Not stopped, Item 7 starts at its own start (the
  MD&A goes on under the item after: Lifetime Brands' "Item 7A" sentence), and with its own title
  line the only one it runs to the first stop after it (Southern's MD&A after its "Item 7A"
  reference, AmBase's after "Item 8 – Note 7 to ..."). With no line left, or under 2,000
  characters to take, Item 7 stays its own. Each guard came from the review: Item 7 its own
  whenever its title line was the only one left Southern's MD&A under 7A and AmBase's under 8;
  any line outside the contents started Item 7 at another item's cross-reference wrapped onto a
  line (First Horizon's FY2015 10-K: in its Item 1, 165,582 characters from there), at its own
  title over the items after it (0001437749-16-027847, 17,435), or at a line of FedEx's financial
  section's own contents (697-783 characters, its reference lost). Item 7's own lines count (Citigroup's,
  Synchrony's MD&A starts at its title line). Halliburton's MD&A after Item 8 (one line) stays in
  no Item 7, as before: a bar of one line would also take an index line of an annual report's
  pages (Unum's), not measured.
- Rule 24 reads the sentence, not a list of phrases. 24-1: the text after the number starts
  lower-case with a word that isn't the first word of any item's title (a title written
  lower-case still heads, "Item 17. form 10-k summary" too), or a quoted title then lower-case text
  or ";" (a list), or closes a quotation anywhere on the line. 24-2: the whole title (or nothing)
  then a line going on, after a line that ends in ",", a lower-case word or "See", and not right
  after a heading's own line. Each guard came from a regression: a label ("a. Disclosure
  Controls"), an answer ("Item 1B. none"), a name ("theMaven, Inc."), a Part heading wrapped over
  two lines ("Part" / "II,"), a page header (lululemon's and agilon's Item 8, Dover's and
  KeyCorp's Item 6, three 10-Qs' "None" / "Item 6. Exhibits" / "and Reports"), a lower-case Part
  heading (Madison's "part" / "I – financial information" / "Item" / "1. Financial Statements.").
- What rule 24's headings do (the review's second and third rounds: the first draft took every one
  out of the body and out of rule 3's repeats, and lost what version 11 had right). They stay in
  the heading list, so no offset moves. Rule 4 leaves one out where the body heads its key with a
  title of the item, or the key is none of the form's. It keeps one while rule 5 would otherwise
  keep a sentence or an untitled heading for the key (without that, Morgan Stanley's FY2015 "in
  Part I," / "Item 1." / "Further, ..." inside its Risk Factors became Item 1 and cut 1A 22,356
  characters short), in a 10-Q one not titled for the item of its key's Part (First BanCorp's Part
  I "ITEM 2. MANAGEMENT'S", read as II-2, took II-2 from its "ITEM 2. UNREGISTERED SALES"); while
  the last heading of the body so far is a Part heading, another of rule 24's or none (its text
  would join no kept item: First BanCorp's "Part II" / "presents," before "Part II," / "Item 7, ..."
  left 121,326 characters of MD&A in no section); and while its text would be in no section and
  rule 5 keeps no heading of its key (Pure Cycle's 10-Q's "Item 8" sentence after its contents,
  34,276 characters, I-8 as in version 11). All stay when no Item heading would be left. Left out,
  one still ends every heading's span (rule 5: a 10-K/A's contents entry "Item 15" outran its own
  "Item 15(a)(3)" once the sentence after the entry left) and the item before (rule 4: a 10-Q's
  "Item 2 - Management's Discussion" on every page after "Item 1A in this Form 10-Q." became a
  running header and I-2 was lost). So which heading a key keeps is version 11's unless that one
  was the sentence, and a sentence's text joins the section before. Kept, it opens no item
  (Capital City's statements' own "Item 1." was a running header of the sentence's). Rule 3
  counts one as any heading unless only such headings repeat a key (InnSuites); passing over
  every seen key cost Saker its I-2 (its "Item 2 contains forward-looking statements" right after
  its MD&A heading starts its body). With no contents for that reason, an untitled heading before
  version 11's start whose key a later heading titles leaves the body (InnSuites' "Item 7A" /
  "GENERAL" over its MD&A: kept, 7A took the MD&A, as in version 11).
- Measured, Python old 11 against new 12, 2026-12-07, on stored documents read from hermes: the
  whole of migration 262's scope as listed at 23:24 UTC (3,176) and 4,607 outside it (the
  findings', the reviews' and random samples). 2,125 change, all in the scope; none outside. No
  document loses a key its form has: 666 keys go from 611 documents, every one a key the form
  lacks (a 10-Q's I-1A 238, I-7 165, I-9A 55, I-7A 52, ...: cross-references to the annual
  report); 447 keys of the form are gained, and one it lacks (a 10-Q's II-7 read as I-7, the same
  span). Right text (in a version 11 section of the form's key, from a heading titled for its
  Part and item, not one of rule 24's, to the next such heading of another item) leaves its key in
  30 documents: Item 7's own reference (240-416 characters) in 24 10-Ks whose rule 7 Item 7 now
  starts at the MD&A after it (JPMorgan's, Exxon Mobil's), as version 11 does in 10-Ks with no
  contents line in the stretch (34 of 66 sampled), and Blackstone's six 10-Qs' I-1, 4,253-4,499
  characters each, to I-1A at their own "ITEM 1A. UNAUDITED SUPPLEMENTAL PRESENTATION".
- Where the text went (characters in the 3,176 documents: each character's section is the one
  starting latest that holds it, as rule 7's Item 7 overlaps others; documents: those moving over
  500 characters that way). T a section a heading titled for its key starts: its start is right,
  its end is rule 6's (the next kept heading), so it may still hold text after its item; U
  another (an untitled heading, or a key the form lacks); M Item 7 at an MD&A line; - no section:

  | from > to | characters | documents |
  |---|---|---|
  | U > T | 21,739,976 | 741 |
  | T > T | 9,328,336 | 278 |
  | - > T | 8,576,214 | 176 |
  | T > M | 3,233,500 | 23 |
  | U > U | 1,830,351 | 28 |
  | M > - | 609,272 | 173 |
  | - > U | 554,807 | 9 |
  | U > - | 82,760 | 2 |
  | T > - | 28,119 | 2 |
  | T > U | 27,770 | 7 |
  | M > T | 5,116 | 2 |

  Into T but not the item's: 1,487,560 characters in 7 10-Ks now under Item 16, the last heading
  before them (Popular's FY2024 and FY2025 annual reports, 574,680 and 555,737; five others'
  statements), and 799,322 in 15 under Item 15 (over 10,000 each; version 11 held both under a
  sentence or another wrong key). T > M (3,233,500 in 23): all but 24 characters still in their
  titled section; rule 7's Item 7 now starts inside it, at the MD&A (JPMorgan's Item 15, Exxon
  Mobil's 15 and 16). Out of every section (the bar allows it only for text under a wrong key,
  each counted here): M > -, 609,272 in 173: 514,686 before the document's first section (cover
  and contents version 11's Item 7 started on) and 94,586 after (First Horizon's FY2017 Item 1
  after a sentence's "Part II." line, which ends Item 1 in both versions, 60,542; JPMorgan's
  FY2021 exhibit list after a running "Part IV" and its annual report's contents, 13,554;
  Popular's FY2016 Item 5 under a heading split "IT" / "EM 5.", 5,892; the rest under 1,000 a
  document). U > -, 82,760 in 2: Capital City's FY2024 Business under a sentence keyed 6
  (76,438; rule 5 keeps its real Item 6 now) and Quaker's FY2015 7A sentence (3,966; its Items
  1-7 are in no section in both versions, rule 3's contents ending there). T > -, 28,119 in 2:
  contents entries version 11 started sections at (Coincheck's 20-F, 25,852; 0001193125-16-504671's
  Item 1, 1,916). Between keys: T > U, Blackstone's six (above) and 0000042888-21-000023's I-4 to
  I-1A (1,475); U > U, mostly a 10-Q's I-1A cross-reference to I-1 (1,627,244 in six) or I-2
  (98,775); - > U, CEL-SCI's five 10-Ks' own "ITEM 1B. RISK FACTORS" (451,836, the filer's
  number), Lineage's three 10-Qs' MD&A under "Item 1A. Risk Factors of our 2021 10-K," (86,332;
  version 11 left their Part I in no section) and 14,803 under a 10-K's Item 1.
  Rule 7's 173 10-Ks: Item 7 its own reference in 136 (the text it had run over goes back to
  Items 1-6 or none), its own start running on into its MD&A in 13 (Southern, AmBase, Capital
  City's six, Lifetime Brands'), and the MD&A after it in 24, each ending where version 11's did.
  Known limits, as in version 11: Morgan Stanley's FY2015 split; AmBase's Item 8 starting at its
  "Item 8 – Note 7" sentence (Item 7 now holds its MD&A too); Southern's 7A over its MD&A.
- Scope (migration 262): the SQL reads each section's first 400 characters with rule 24's tests,
  and 24-2's line before from the section ending where it starts (a page header there leaves it
  out; with no such section, a document's first item or one after a Part line, it stays in). Rules
  3, 4 and 5 act on rule 24's headings only, so they need no clause of their own: none of the
  4,607 documents outside the scope changes. One parallel scan of the heads (2,228,567) serves
  185's running-header test too: 54 s, 185's test alone 32 s; testing r and l2 with one regular
  expression each took it from 86 s (Postgres inlines the lateral subqueries and computes r
  again for each reference). The whole selection 135 s against 228's 106 s the same hour, 141 s
  and 117 s with hash and merge joins off (hermes, 2026-12-07 22:55-23:22 UTC).

## Page furniture: left out where the text is read, not stripped (parser v7 decision)

The printed filing's page furniture stays in the stored text: page numbers, "Table of Contents"
back-links and running headers ("Alphabet Inc.", "Notes to Consolidated Financial Statements
(Continued)", "NVIDIA Corporation | 2026 Form 10-K | 29") sit between two halves of a sentence
wherever the page turned. Analyst test 4 found it in a pinned quote ("6 Table of contents Backlog
—", finding 19) and in search (debris in snippets; a phrase across a page break not found).

Measured on hermes (2026-11-15, read-only): a 0.2% sample of stored sections (6,406 sections,
74M characters): page-number lines in 56% of 10-K and 53% of 10-Q sections, "Table of Contents"
lines in 25% and 22% (0.4% of their characters); running headers (rule 3 below) in 6.5% of all
sections. A full reparse means 634,653 documents (433 GB of HTML, 27.7 GB stored gzip) and
346,952 exhibits (84 GB, 4.3 GB) into 3.57M section rows (20 GB with TOAST).

Two ways to fix it: (a) strip the furniture at parse time (rule 1): every section with a page break
after its first one moves its offsets, so every citation, thesis pin `?at=`, search passage
(~12M), What changed diff (14.6M rows) and peers' mention would have to be rebuilt, and pins
already saved in theses would point a few hundred characters off; (b) leave the text and its
offsets alone and leave furniture out where text is read. Chosen: (b). It fixes what the tester saw
with no reparse, no offset moves and no stale diffs: the reader already dropped page numbers and
contents links (web `reader/blocks.ts`), and now one rule, in two copies checked against the same
cases (`services/web/src/reader/furniture.cases.json`), runs where text is read:

- web `reader/furniture.ts`: the reader (`blocks.ts` rule 1), the Business step's paragraphs and
  every pinned quote (`quoteBlock`, `quoteLines`, `quoteTable`);
- SQL `gold.page_furniture_lines` (migration 068): search passages and snippets (next section).

What Changed already skips furniture its own way (`diff.py` rule 1, the Query API's `changes.py`),
and so do the earnings release rules (`releases.py` rule 1, page numbers).

The rule, over a text's non-blank lines: 1. a contents link ("Table of Contents", "Contents",
"Index", optionally "Return to"/"Back to" and "the", optionally a final "."; any case); 2. a page
number ("12", "- 12 -", "Page 12", "F-12", or i-xxxxx in lower case) when the next line is a contents
link, it is the first line, or the line before ends a sentence; 3. a running header: a line of
3-100 characters with a letter whose digits-as-"#" form occurs at least 3 times, at least twice and at
least half the time within two lines of a kind 1-2 line. Without the page-break condition a repeat rule
would take table labels ("Total", "Three Months Ended", "December 31,") six times as often as headers
(same sample). A statement's footer on every page ("See accompanying notes ...") counts as a
running footer.

## Search without page furniture (migration 068)

`gold.refresh_section_search` blanks each section's page furniture (the rule above, over the whole
section, so a running header counts all its pages) before `to_tsvector`: the lines become spaces,
one for one, so offsets stay and "procure sufficient" / "14" / "Table of Contents" / "foundry
capacity" is the phrase "sufficient foundry capacity" again. Each passage stores its blanked lines
(`gold.section_search.furniture`, [start, end) pairs relative to the passage); the snippet and 065's
exact-phrase check read the passage through `gold.blank` with them, or, for a passage built before
068 (`furniture` NULL), with the rule run on the passage alone, so snippets are clean at once.
`ops.section_index.passages_rule` = `furniture-1` marks filings whose passages were built this way.
Cost, NVIDIA's five fixture filings (1.07M characters, 568 passages, 647 furniture lines): 0.19 s
against 021's 0.22-0.27 s (fewer tokens to index).

Old passages keep their debris tokens (and miss phrases across page breaks) until rebuilt:
The hourly `section-index` catch-up (071) and `parser-index --passages` (Helm CronJob
`section-passages`, emergency only) rebuild the passages of filings whose `passages_rule` isn't the
current one, `--limit` filings per run in `--batch` transactions,
under the same advisory lock as `section-index`. It leaves `indexed_at`, `diffed_at` and the diffs
alone, so nothing is diffed again and What changed never goes stale. Then `REINDEX INDEX
CONCURRENTLY gold.section_search_tsv` (the bulk rewrite bloats the GIN index).

## Section diffs and search index: cost

Cost on a sample of 78 real filings (10 companies, 12.8 MB of section text): 3 s of
`to_tsvector` for passages, ~35 ms per section diff. Search table + indexes: ~1.3x the raw
section text when the GIN index is freshly built (tsvectors ~1x, GIN 0.25x, b-trees 0.04x); the
GIN index grows to ~0.5-0.7x under incremental inserts, so REINDEX it after a bulk load.

## Peers by business

`parser-peers`, a weekly batch job in the same image (`filing_parser/business.py`, its docstring is
the spec; `ALGORITHM` stored with each profile; migrations 047, 160), compares what companies say
they do. For every company with financials it
reads Item 1 (Business) of its latest 10-K, or Item 4 of its latest 20-F (business-2), from the last
three years that has a usable one (at
least 3,000 characters and not mis-parsed: Intel's, GE's and McDonald's are cross-references, so no profile),
turns the first 80,000 characters into words and two-word phrases (stop words, places and
human-capital words removed, simple singulars), and weights them TF-IDF: terms in 20 to 25% of the
documents, the company's own name and corporate-structure phrases (SPAC mergers, share classes)
dropped, the 400 heaviest kept and normalised. Then:

- `gold.business_profiles`: the filing and section each profile came from, its most distinctive terms;
- `gold.business_peers`: each company's 60 most similar companies (cosine), with the shared terms
  that add the most, so the [Query API](../query-api/README.md#peers) can say why;
- `gold.business_mentions`: other companies its Item 1 names in a sentence about competition (SEC
  names and former names, normalised like `silver.normalize_name`; a one-word name counts only
  capitalised and when it isn't an ordinary word), with the sentence's offsets to cite. Vertiv's
  names Eaton and Johnson Controls.

Everything is replaced in one transaction per run (readers see old or new); one run at a time
(advisory lock). Cost on hermes' 4,888 usable Item 1s of 2026-11-09, run locally: 79 s, 406 MB
peak, 293,280 peer rows and 4,166 mentions, 60 MB with indexes; the read itself took 6 s on hermes.
No TF-IDF library: the standard library only, no paid embeddings, no external calls.

How the settings were chosen: precision at 10 against hand-written peer lists for nine companies
(VRT, DECK, NVDA, JPM, RCKY, KO, UNH, HD, XOM), on the full corpus, through the Query API's ranking.
A minimum document frequency of 20 scored 47 of 90, 10 scored 45, 5 scored 44; 250 vs 400 terms and
40,000 vs 80,000 characters moved it by at most one. XOM scores 1: Exxon's Item 1 is 6,600
characters, mostly pointers to the rest of its 10-K.

**business-2** (Morgan, test 11, findings 11-14: customers, suppliers and subsidiaries as peers;
no 20-F filer ever a peer). Measured on hermes' texts of 2026-11-18 (4,900 10-K Item 1s and 1,015
20-F Item 4s, dumped once, read-only) run locally through the Query API's ranking, 45 targets;
hits at 10 against hand-written competitor sets for 18 of them: 82 of 180 before, 106 after.
- 20-F Item 4 (stopping at its regulation part): TSMC, Trip.com, Eni, YPF, MakeMyTrip, AB InBev
  join lists; without the cut Trip.com's peers were Chinese issuers sharing PRC regulation words.
- Competitor lists and runs (bullets, ";", page breaks, abbreviations): mentions 4,431 -> 6,260.
  NVIDIA named none before (its competitors are all in bullets); now AMD, Intel, Broadcom, Qualcomm,
  Marvell, Arista, Cisco, HPE and more. Capitalised names: "natural gas services" no longer names
  Natural Gas Services Group.
- Relations (32,456): in the 45 top 10s they drop 17 candidates, each a relation the filings state:
  Super Micro (NVIDIA), Imperial Oil (69.6% Exxon's) and Sasol (an ExxonMobil joint venture's buyer),
  Southwest (Booking: sells through "Expedia, Priceline"), Coca-Cola FEMSA, Andina and Monster (Coca-
  Cola's bottlers and distribution partner), Micron and GlobalFoundries (Qualcomm's suppliers),
  Gilead (J&J's partner), DaVita (sold a unit to UnitedHealth), RTX and Hexcel (Boeing's
  suppliers), Titan (Deere's), Comcast (Disney's distributor), PVH (Nike's licensee). The precision
  rules came from reading the first pass's 33 drops: executive biographies, deals (acquisitions,
  mergers, proxies, repurchases), bare names in tables and the competitor runs above were false.
- Cost: 142 s, peak 382 MB (79 s, 406 MB before), 5,915 profiles, 354,900 peer rows.
Lists before and after (top 10, then the size fallback; * named by the target, ~ names it):
NVDA AMD~ QCOM SMCI AVGO MU MRVL HPE~ ANET~ CRWV MSFT -> AMD* QCOM* MRVL* HPE* AVGO* ANET* CSCO*
MU IBM INTC*. XOM IMO CVX MPC PBF APD PARR~ CVI SUNC ENB LIN +BP PSX VLO EQNR -> CVX YPF MPC E APD
PBF CVI LIN SLB OKE +BP PSX VLO. BKNG LUV MAR ALK TRIP JBLU ABNB LIND SABR NAVN H +EXPE -> MMYT MAR~
TCOM TOUR YTRA ALK TRVG~ SABR TRIP VIK +EXPE. KO KDP* PEP~ COKE~ MNST FIZZ~ PRMB CELH~ BALL SAM TAP
+DEO -> PEP* KDP* COKE~ FMX~ BUD* ABEV~ FIZZ~ CCU PRMB CELH~ +DEO. JPM unchanged: PNC BAC MS USB COF
HBAN WFC TFC KEY CFG +C. TSM (no profile before) -> UMC TSEM ATOM ASX GSIT NXPI AMKR QUIK AMBQ STM.

**business-3** (the owner's decisions 45 and 33, findings 209 and 117: companies that stopped
reporting, minority stakes). Measured as business-2 was, on hermes' texts of 2026-12-07 (4,904 10-K
Item 1s and 1,036 20-F Item 4s, the documents business-2 profiled that day, dumped once,
read-only), run locally through the Query API's ranking and size fallback, business-2's code and
business-3's over the same texts.
- Stopped reporting (spec 1, `silver.stopped_reporting`, migration 260): 117 of the 5,940 (102
  10-Ks, 15 20-Fs; 71 with no periodic report in 400 days, 5 of them also a Form 15, and 46 with
  no ticker and a Form 15 after a report in them). The job drops what names any company the
  function names among those with financials (218, `STOPPED_SQL`), a profile or not: 28 of the
  101 without one are named in other texts. The test's first draft, the 400 days alone, also took
  14 profiled companies the refinement keeps: 13 from a 20-F (late-filing notices, 6-Ks or a new
  registration: Endava, First Phosphate, Gauzy among them) and Vestand (an NT 10-K). Four of the
  14 have no ticker or a 25-NSE after the filing that keeps them (Maxeon, Vestand, Ambipar
  Emergency Response, Blue Hat): profiled as in business-2 until the owner decides (db/DESIGN.md
  260). The stopped companies' texts still count in pass 1 and their names stay in `Names`: no
  other pair's similarity moves, and no mention or relation appears. The job's first draft did
  neither: without their texts every document frequency moved (Par Pacific fell out of Exxon's
  60); without their names, names they shared became one company's ("Cosmos" read as Cosmos Health
  in NVIDIA's "Cosmos for physical AI" and Coinbase's staking assets: 14 new relations, 7
  mentions).
- Over all 5,823 profiled companies 674 top 10s change (338 top 5s): 753 entries leave, 745 of
  them companies that stopped reporting (361 from a top 5), 7 tenth places pushed out where a
  stopped company freed a place in the stored 60 (Microsoft: Magic Software was 3rd there by
  similarity, outside the top 10; Accenture, 0.058, enters the 60 and ranks 8th, HP leaves 10th)
  and 1 by a stake (below). Profiles 5,823 (4,802 10-Ks, 1,021 20-Fs), peer rows 349,380 (356,400
  before), mentions 6,109 (6,275: 166 rows, 58 in a stopped company's text, 110 naming one, 2
  both), relations 31,701 (32,777: 1,076 rows, 425 in a stopped company's text, 688 naming one, 37
  both), ownership 248 pairs (352 rows; 251 and 354 before).
- Minority stakes (spec 6, `stakes`), on all 5,940 texts: relations 32,777 before and after,
  ownership 251 -> 260 pairs (354 -> 368 rows). The nine new: Liberty Live and Live Nation (30%),
  MUFG and Morgan Stanley (23.9% of the voting rights), Kestrel and Maiden (22.4%), AMTD Digital
  and AMTD IDEA (37.2%), Atlas Lithium and Atlas Critical Minerals (28.06%), Versamet and B2Gold,
  Bunker Hill and Teck (each "for as long as ... holds 10% or more"), and two false, each already a
  relation of another 4-digit SIC that ranks nothing: Vinci Compass ("the existing Compass
  partners came to hold approximately 18% of our total share capital": another Compass than
  Compass, Inc.) and Nuburu's 10.7% of "Orbit" (Orbit S.r.l., an Italian software company, not
  Orbit International, which stopped reporting: the row goes with business-3's stopped rule, as
  Kestrel's of Maiden). A review's two fixes (a stake read at an earlier percent stands when a later
  one measures revenue; "The Company" opening a sentence holds, as "the Company" inside one) add
  none on these texts. Left out by the rules (each one a draft read as a stake): Chevron's 50%
  working interest in Bunge Chevron Ag Renewables, Par Pacific's 40% of the Yellowstone pipeline,
  Rush's joint venture 50% "owned by a subsidiary of Cummins", Mercer Bancorp's "50.0% of the net
  proceeds", Brookfield Infrastructure's 21% of its Brazilian rail business, and every stake
  inside a deal (Patria's 10% "beneficially owned by Blackstone", long sold; Chevron's 38% of Hess
  Midstream "following the acquisition of Hess" goes with it). Top 10s the stake rule changes: one
  (Liberty Live loses Live Nation, first at 0.665); Kestrel's loses Maiden (0.788) too, but Maiden
  also stopped reporting.
- The 45 targets: eight top 10s change. Seven lose a company that stopped reporting: Kenvue first
  at Colgate-Palmolive, Church & Dwight, Perrigo and Prestige Consumer Healthcare, Warner Bros.
  Discovery first at Sony and third at Disney, Cumulus Media first at Townsquare. Microsoft's
  changes by one leaving its stored 60 (Magic Software: Accenture enters 8th, HP leaves 10th).
  Against the 18 competitor sets (rewritten for this run, below: business-2's weren't kept) 102 of
  180 before and after. Live Nation's list doesn't change for a reader of both companies' figures
  (Liberty Live's revenue is 1.6% of Live Nation's, under peers.py's 2% floor); for one who can't
  read Liberty Live's it was first (0.592) and is gone.
- Cost, the same machine: 136 s business-2, 137-138 s business-3.
The harness, for the next rule change (its stopped set is silver.stopped_reporting's whole answer
over the companies with financials, as `STOPPED_SQL` asks, never the profiled ones alone: a first
count from the 117 profiled missed 238 relation rows and 58 mentions naming the other 101):
targets NVDA XOM BKNG KO JPM TSM VRT DECK RCKY UNH HD QCOM
JNJ BA DE DIS NKE AAPL TSLA AMD LLY NEE DUK AMT PLD BAC QSR ESRT LYV CL CHD PRGO PBH SONY TSQ KMB
MSFT WMT PEP MAR CAT COST NFLX CVX FDX; competitor sets (hits: a set's company in the top 10 by
business): NVDA AMD INTC AVGO QCOM MRVL ARM CSCO ANET GOOGL AMZN MSFT AMBA CRDO ALAB LSCC MCHP. XOM
CVX SHEL BP TTE COP E EQNR OXY PSX VLO MPC SU CVE PBR DOW LYB. BKNG EXPE ABNB TRIP TCOM MMYT TRVG
DESP YTRA GOOGL MAR HLT H. KO PEP KDP CELH FIZZ PRMB BUD TAP STZ DEO SAM ZVIA. JPM BAC C WFC GS MS
USB PNC TFC COF SCHW BK STT. VRT ETN JCI HUBB NVT AAON MOD TT CARR LII GNRC AYI POWL. DECK NKE CROX
SKX ONON BIRK WWW SHOO COLM UAA VFC LULU CAL RCKY AS. HD LOW FND TSCO FERG SITE WSO POOL BLDR GWW
FAST. UNH CVS CI ELV HUM CNC MOH OSCR ALHC CLOV AGL PRVA EVH. CL PG KMB CHD CLX EL UL HLN EPC COTY
PBH SPB ENR HELE IPAR ELF. LYV MSGE SPHR TKO SEAT EB STUB MSGS FUN PRKS BOWL IMAX CNK. NKE UAA LULU
DECK ONON SKX CROX VFC COLM BIRK AS WWW SHOO. BA LMT NOC GD RTX LHX TXT ERJ HII KTOS AVAV LDOS. DE
CAT CNH AGCO TTC LNN ALG TEX OSK ASTE MTW. DIS CMCSA NFLX PSKY FOXA SONY AMZN AAPL GOOGL ROKU LION
AMCX FUN PRKS. QCOM AVGO INTC AMD NVDA SWKS QRVO MRVL NXPI ARM TXN MCHP SLAB SYNA. MAR HLT H IHG WH
CHH ABNB VAC HGV TNL ATAT HTHT. FDX UPS XPO ODFL SAIA CHRW EXPD GXO ZTO RXO KNX JBHT ARCB LSTR TFII
HUBG.

## Catch-up (migration 071)

Why it is built this way (rules in the README, "Catch-up"):

- **The version lives with the rule.** The catch-up reads `PARSER_VERSION`'s number in the parser
  image that runs `section-index`; parser-rs ships from the same commit with the same number, and a
  document is behind when any of its section rows has a lower one (`ops.parser_version_number`). A
  rolled-back image has a lower number, so it re-queues nothing a newer parser wrote.
- **The backfill route only.** Re-queued documents go through the crawl's outbox: `doc-crawler` is
  already the only producer of `documents.backfill` (no new Kafka client, user or ACL), and
  `parser-backfill` is its own consumer group, so the live parser (`documents.fetched`) never sees
  them. A live-fetched document had no crawl target (020's plan skips stored filings: 2,715 of the
  documents behind on 2026-11-16); it gets the row the crawl itself writes for a filing it finds
  already stored ('done', files 0, 'already stored'), so every stored document has a way back.
- **Once per version, with backpressure.** A target published since the catch-up first saw the
  version (`ops.catchup.started_at`) counts as requested, so a document isn't sent twice while it
  waits in Kafka. Nothing is added while the crawl has its own work (1,000 pending), its outbox is
  full (3,000) or 6,000 of the last day's requests are unparsed (parser-backfill down or slow); a
  requested document still old after a day is counted `failed` (the parser skipped it). Requests
  come only after a `section-index` run that finished its own work, and that run re-indexes new
  filings before re-parsed history (071's `ops.section_index_pending` order), so a re-parse wave
  never delays a new filing's passages or diffs.
- **Paused at first.** 071 ships the parser kind paused: re-parsing every older document (eight
  days of database load, ~380,000 documents re-indexed as their titles change) is the owner's call.
  Paused, it is still measured each hour (the status view shows `paused`, the alert ignores it);
  `UPDATE ops.catchup SET paused = false WHERE kind = 'parser'` starts it.
- **Pace.** 3,000 an hour: `doc-crawler` publishes 500 per round and an idle round is 5 minutes
  (`CRAWL_IDLE_SECONDS`, 15 before), parser-backfill sustained ~11,000 an hour on hermes, and the
  documents whose sections change (rust-3/4/5's titles) are re-indexed by the next hourly runs. On
  2026-11-16: 595,775 documents behind, about 8 days. The selection (every document's version,
  grouped) took 5.4 s on hermes.

## Re-parsing only some documents (production)

Since migration 071 a `PARSER_VERSION` bump re-queues every older document by itself (above). This
is for re-parsing a subset without a bump. `--reparse-all` reads every stored document. When a rule change only affects documents that
currently have no sections (rule 9), re-queue just those through the document crawl's outbox
instead: `doc-crawler` publishes `documents.backfill` for every `done` target whose
`published_at` is NULL, 500 per round (every 5 minutes on hermes even when idle), and `parser-backfill`
re-parses them. After the new parser image is deployed (both `parser` and `parser-backfill`):

```sql
-- 1. what will be re-parsed: 10-K/10-Q documents without sections (incl. ones that errored)
SELECT d.form, count(*), count(t.accession_no) AS in_crawl_queue
FROM bronze.filing_documents d
LEFT JOIN ops.doc_crawl_targets t ON t.accession_no = d.accession_no AND t.status = 'done'
WHERE d.form ~ '^10-[KQ]'
  AND NOT EXISTS (SELECT 1 FROM silver.filing_sections s WHERE s.accession_no = d.accession_no)
GROUP BY d.form;

-- 2. republish them (the crawler sends them on its next round)
UPDATE ops.doc_crawl_targets t SET published_at = NULL
FROM bronze.filing_documents d
WHERE d.accession_no = t.accession_no AND t.status = 'done' AND d.form ~ '^10-[KQ]'
  AND NOT EXISTS (SELECT 1 FROM silver.filing_sections s WHERE s.accession_no = d.accession_no);

-- 3. progress: unpublished goes to 0, then the parser-backfill lag drains
SELECT unpublished FROM ops.doc_crawl_status;
SELECT parser_version, count(DISTINCT accession_no) FROM silver.filing_sections
WHERE parser_version IN ('python-7', 'rust-7') GROUP BY 1;   -- the current PARSER_VERSION
```

Re-running step 1 afterwards lists the documents rule 9 could not split (no Item headings and no
standard titles). Documents outside the crawl queue (`in_crawl_queue` lower than `count`:
stored by the live doc-fetcher outside the crawl's plan) need a target row first: insert the one
`ops.parser_catchup` writes (071), or use `--reparse-all`.
The hourly `section-index` job picks the new sections up by itself (`ops.section_index_pending`
sees re-parsed filings). Nothing here calls the SEC.

## Parser v7 rollout (runbook)

For the owner (`sudo kubectl` on hermes, SQL as the DB owner); measured on hermes 2026-11-15, read-only.
Since migration 071, step 4 happens by itself after the deploy and steps 2-3 once the owner unpauses
the parser kind ([Catch-up](#catch-up-migration-071)); the steps stay as the record and the emergency
path.

### What ships

| Piece | Change | Needs |
|---|---|---|
| migration 067 | `silver.filing_tables` (+ RLS, GRANT, FK to `silver.filing_sections` ON DELETE CASCADE) | nothing; additive |
| migration 068 | `gold.section_search.furniture`, `ops.section_index.passages_rule`, `gold.page_furniture_lines` / `page_furniture` / `blank`, `gold.refresh_section_search` and the 10-argument `gold.search_page` redefined | a moment's ACCESS EXCLUSIVE on `gold.section_search` and `ops.section_index` (lock_timeout 3 s) |
| parser-rs `rust-7` (`parser`, `parser-backfill`, new `parser-reparse`) | records tables; keeps unchanged section rows and their `parsed_at` on a re-parse | both Deployments roll with the image |
| parser image `python-7` (`section-index`, `business-peers`, new `section-passages`) | passages built without furniture; `--passages` | nothing else |
| query-api | `/earnings?tables=true` → `parts` (grids); search snippets blanked | after the migrations (the deploy hook runs them first) |
| web | Earnings tab tables; pins and Business paragraphs without furniture | the new query-api (an older one ignores `tables`) |

The stored text, keys, titles and offsets do not change: no pin, citation, passage offset or diff
moves, and a re-parse that changes nothing keeps `parsed_at`, so `section-index` re-indexes
nothing for it.

### 0. Before (read-only)

```sql
SELECT parser_version, count(DISTINCT accession_no) FROM silver.filing_sections GROUP BY 1 ORDER BY 1;
-- 2026-11-15: rust-3 267,972 documents, rust-4 87,983, rust-5 58,691, rust-6 219,246
SELECT pg_size_pretty(pg_database_size('tributary'));   -- 155 GB; / had 168 GB free
SELECT * FROM ops.section_index_status;                 -- section-index caught up?
```

### 1. Deploy (merge, Flux) - minutes

Merge when no `section-index` Job is running (it runs hourly at :40; its long transactions hold
`gold.section_search`): `sudo kubectl -n tributary get jobs | grep section-index`. If 068's hook
fails on `lock_timeout`, re-run the release (`flux reconcile helmrelease tributary -n flux-system`
or the usual way); nothing is half-applied (each migration is one transaction).

Check:

```sql
SELECT version FROM public.schema_migrations ORDER BY 1 DESC LIMIT 2;  -- 068, 067
SELECT parser_version, count(*) FROM silver.filing_sections
WHERE parsed_at > now() - interval '1 hour' GROUP BY 1;            -- rust-7 appears as filings arrive
SELECT count(*) AS tables, count(DISTINCT accession_no) AS documents FROM silver.filing_tables;
```

From here every new filing has its tables; the Earnings tab shows a release's outlook and
reconciliation tables as tables once its release is parsed with v7, and the text as before until
then. Pinned quotes and the Business step lose page furniture at once (web only). Search snippets
lose it at once (068 blanks old passages at query time); phrases across page breaks need step 4.

### 2. Earnings releases since July 2024 (recommended) - ~20 h of background trickle

Re-queues the 2.02 8-Ks through the crawl outbox (`doc-crawler` publishes `documents.backfill` 500
per round, about every 15 minutes once the crawl is idle; `parser-backfill` parses them). 38,851 such
8-Ks were stored on 2026-11-15, 38,154 of them in the crawl queue (1.4 GB documents + 18.7 GB
exhibits): ~78 rounds, ~20 hours. Unchanged sections keep their rows (no re-index); every one gains
its tables.

```sql
-- 1. how many (expect ~38,000)
SELECT count(*) FROM ops.doc_crawl_targets
WHERE status = 'done' AND form = '8-K' AND filing_date >= '2024-07-01'
  AND '2.02' = ANY(string_to_array(items, ','));
-- 2. queue them
UPDATE ops.doc_crawl_targets SET published_at = NULL
WHERE status = 'done' AND form = '8-K' AND filing_date >= '2024-07-01'
  AND '2.02' = ANY(string_to_array(items, ','));
-- 3. progress: unpublished goes to 0, then parser-backfill's lag drains
SELECT unpublished FROM ops.doc_crawl_status;
SELECT count(DISTINCT t.accession_no) FROM silver.filing_tables t
JOIN ops.doc_crawl_targets c USING (accession_no)
WHERE c.form = '8-K' AND '2.02' = ANY(string_to_array(c.items, ','));
```

Same route, same SQL shape, for the 8-Ks still keyed by their item's first digit ("Item
7.01Regulation": fixed in python-6/rust-6, stored rows still old): 6,064 sections in 3,465 documents
on 2026-11-15 (rust-3 3,779, rust-4 1,257, rust-5 1,028), ~7 rounds, ~2 hours. These do change, so
`section-index` re-indexes them by itself.

```sql
UPDATE ops.doc_crawl_targets t SET published_at = NULL
WHERE t.status = 'done' AND t.accession_no IN (
    SELECT s.accession_no FROM silver.filing_sections s
    JOIN bronze.filing_documents d USING (accession_no)
    WHERE d.form LIKE '8-K%' AND s.section_key ~ '^[1-9]$'
      AND s.text ~* '^item [0-9]\.[0-9]{2}[a-z]');          -- the SELECT takes ~1-2 min
```

Skip step 2 if step 3 is run soon: it covers both.

### 3. Everything (optional) - roughly 15 hours to 2.5 days

`parser-reparse` (`parser --reparse-all`, parser-rs, one process, oldest filing first, no Kafka)
re-parses all 634,653 documents and their 346,952 exhibits (517 GB of HTML). Measured throughput of
the Rust service on hermes: its busiest minute 273 documents and 602 MB of HTML (parser-backfill,
2026-11-09 21:08 UTC), ~11,000 documents an hour sustained while the crawl fed it: 517 GB at ~10
MB/s is ~15 hours, 634,653 documents at ~11,000 an hour ~58 hours. It does more per document than
before (it reads back the stored sections to compare). Plan on a weekend. A document it can't
split (no headings; 761 stored documents had no sections on 2026-11-15) is logged as `skipping
<accession>: ...` and passed; any other error stops the Job (re-run it: it starts again from the
oldest filing, and unchanged documents cost only the read and compare).

```bash
sudo kubectl -n tributary create job --from=cronjob/parser-reparse parser-reparse-1
sudo kubectl -n tributary logs job/parser-reparse-1 -f | head   # one JSON line per document
```

```sql
SELECT parser_version, count(DISTINCT accession_no) FROM silver.filing_sections GROUP BY 1 ORDER BY 1;
-- rust-7 grows towards ~634,000; documents whose sections change (rules 2, 9, 10 since their last
-- parse: most rust-3/4/5 rows' titles) get a new parsed_at and section-index re-indexes them
SELECT count(*) FILTER (WHERE parsed_at < '<deploy time>') AS kept,
       count(*) FILTER (WHERE parsed_at >= '<deploy time>') AS rewritten
FROM silver.filing_sections WHERE parser_version = 'rust-7';
```

Effects while it runs: the DB is busy (reads 32 GB of gzip, writes ~15 GB of table JSON before TOAST
compression, ~4-6 GB stored; WAL); readers are unaffected. Rewritten documents are re-indexed by the
hourly `section-index` (their What changed diffs show `stale` until then: only those). The weekly full
backup grows by the tables (the nightly slim one dumps `silver.filing_tables` schema-only). Stop it
any time (`sudo kubectl -n tributary delete job parser-reparse-1`): a document is written in one
transaction, and a re-run redoes everything from the oldest (it has no resume point).

### 4. Search passages without page furniture - ~3-5 hours

```bash
sudo kubectl -n tributary create job --from=cronjob/section-passages section-passages-1
# repeat (section-passages-2, ...) until its last line says "complete"; 100,000 filings per run
```

```sql
SELECT passages_rule, count(*) FROM ops.section_index GROUP BY 1;   -- NULL goes to 0
-- then, as the owner, outside the :40 run
REINDEX INDEX CONCURRENTLY gold.section_search_tsv;
```

Estimate: 021's first load indexed ~265,000 filings in about an hour; 068's refresh costs the same
per passage (measured locally: 0.19 s vs 0.22-0.27 s for NVIDIA's five filings), for ~634,000
filings: ~3 hours, plus the REINDEX (~1 hour). It never touches diffs or the checkpoint's
`indexed_at`/`diffed_at`. It shares `section-index`'s advisory lock: one waits for the other.

### 5. Verify

```sql
-- tables for an earnings release (Vertiv Q3 2026: 20 tables)
SELECT table_no, char_start, char_end, jsonb_array_length(rows) AS rows
FROM silver.filing_tables WHERE accession_no = '0001628280-26-067707' AND section_key = 'EX-99.1'
ORDER BY 1 LIMIT 5;
-- What changed not stale beyond what is waiting for section-index
SELECT count(*) FROM gold.section_diffs d
JOIN silver.filing_sections s ON s.accession_no = d.accession_no
 AND s.section_key = d.section_key AND s.parser = d.parser
WHERE s.parsed_at <> d.parsed_at;
-- a phrase across a page break (NVIDIA FY2026 10-K Item 1A), once step 4 has rebuilt it: 1
SELECT count(*) FROM gold.section_search
WHERE accession_no = '0001045810-26-000021' AND section_key = '1A'
  AND tsv @@ phraseto_tsquery('english', 'procure sufficient foundry capacity');
-- the decimal items: 0 once step 2's second part (or step 3) is through
SELECT count(*) FROM silver.filing_sections s JOIN bronze.filing_documents d USING (accession_no)
WHERE d.form LIKE '8-K%' AND s.section_key ~ '^[1-9]$' AND s.text ~* '^item [0-9]\.[0-9]{2}[a-z]';
```

In the app: Vertiv's Earnings tab (Q3 2026): the Q4 and full-year guidance and the reconciliations
are tables; search `"sufficient foundry capacity"` (NVIDIA) finds Item 1A; pin a paragraph from
Vertiv's Business step: no "6 Table of contents".

### Rollback

Images: set the parser images back (`parser-rs` at the previous tag, or `parser`) in the Flux release.
An older parser deletes and rewrites a document's sections when it parses it (its tables go with them
by the cascade); stored rows are otherwise untouched. An older query-api ignores the new columns and
tables; an older web never sends `tables`. Migrations 067/068 are additive and can stay; to drop them
by hand: `DROP TABLE silver.filing_tables`; re-create 021's `gold.refresh_section_search` and 065's
`gold.search_page` from those files, then drop `gold.blank`, `gold.page_furniture`,
`gold.page_furniture_lines` and the two columns.
