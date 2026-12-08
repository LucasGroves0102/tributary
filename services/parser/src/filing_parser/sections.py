"""Split a filing's primary document into Part/Item sections. Pure, no I/O.

The algorithm is specified precisely so the Rust rewrite (week 4) can match it exactly:

1. html_to_text: remove a leading EDGAR SGML envelope (everything up to and including the
   first <TEXT> tag, when the document starts with <DOCUMENT>); drop <title>, <script>,
   <style>, inline-XBRL <ix:header> and display:none elements;
   a newline after every block element, a space after every table cell; collapse runs of
   spaces/tabs/nbsp/zero-width to one space, trim each line, drop empty lines.
2. Headings are lines starting with "Part <roman>" or "Item <n>[letter]" / "Item <n>.<nn>".
   "Part <roman>" and "Item <n>[letter]" end at a word boundary; "Item <n>.<nn>" only before
   anything but a digit, so a title run on without a space still makes the 8-K item
   ("Item 7.01Regulation FD Disclosure" is 7.01, not 7), and "Item 7.012" is still item 7.
3. Table of contents: tracking the current Part across all headings (a 10-Q's Item headings before
   any Part heading are Part I, as in rule 4), if any section key occurs twice the body starts at
   the second occurrence of the first key to repeat (moved back to a Part heading at most 50
   characters before it). In a 10-K (forms starting "10-K") an Item heading whose key is the
   previous Item heading's is no repeat (Avis's "ITEM 15. EXHIBITS" then "ITEM 15(A)(1)"; a 10-Q's
   contents may end with the item its body starts with), unless a Part heading between them, not a
   cross-reference, names another Part than that item's number does (1-4 I, 5-9 II, 10-14 III,
   15-16 IV, as in rule 4: a 10-K/A's contents line "Item 8.", its "PART IV", then its body's
   "Item 8."); when the first two Item headings share their key so and it repeats after another
   key's, the body starts at the second of the two (Lifetime Brands' 10-K/A heads "Item 15.", a
   page's "Item 15", Item 8's statements, then their schedule "Item 15(a)": starting there left
   Item 8's 99,892 characters in no section). In a 10-K or 10-Q, when the heading right before that
   start (before the move back) is an Item heading of the form's first item (key "1", a 10-Q's
   "I-1") and the only heading before the start with its key, the body starts there instead, then
   moved back as above; not when the start has that key too (it is then that item's body heading
   after its contents entry: the first two Item headings above, a 10-Q contents listing Item 1
   alone). Procter & Gamble's contents list "PART I Item 1. Business" (a Part heading: rule 21
   reads its item only without contents), Valaris' "PART I ITEM 1." over "BUSINESS", River
   Financial's "PART I." over "Business", so the body's "Item 1. Business." was no repeat, its 1A
   was the first, and Item 1 (14,285 characters of P&G's FY2026 10-K) was in no section: 41 of the
   84 10-Ks of 2024-2026 that version 10 left without Item 1 (with rules 15 and 18c all but one:
   Western New England's cross-reference), and 10-Qs' Item 1 alike.
   Rule 24's headings count as any other, unless they alone repeat a key: when, with each of them
   whose key was already seen passed over, no heading repeats one, there is no table of contents
   (12: InnSuites' "See" / "Item 1 for related discussion of seasonality." inside Item 7 was the
   only repeat, and Items 1-7 were taken for contents; Saker's "Item 2 contains forward-looking
   statements ..." right after its MD&A heading still starts its body, as in version 11: passed
   over, the contents ran to its Part II and I-2 was lost). With no table of contents for that
   reason, an Item heading before the start rule 3 finds counting rule 24's headings as any
   other (version 11's), not titled for its key (rule 18's test; a 10-Q's by the item of its
   key's Part), is left out of rule 4's body when a heading of that key at or after that start,
   not one of rule 24's, is titled for it (InnSuites' "Item 7A" / "GENERAL" over its MD&A,
   version 11's contents, before its "Item 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT
   MARKET RISK": kept, rule 5 gave 7A the MD&A and Item 7 its heading line). Headings before the
   start are ignored. No repeat means no table of contents: the body is the whole document. An
   8-K (forms starting "8-K") has none: its body is the whole document, and rule 5 keeps each
   item's longest heading (a contents entry's span is a line). Its repeats were
   cross-references ("See" / "Item 1.01. The issuance of ..."), and rule 3 left every item before
   one in no section: 11 of 768 recorded 8-Ks (2026-12-03) gain an item EDGAR lists for them, none
   loses one; one of 500 random 8-Ks has an index (Peoples Bancorp's), split as before.
4. Body pass, Part reset to none: a Part heading equal to the current Part is a running
   page header and is skipped; so is a cross-reference (rule 9's: the text after the numeral and
   any of " .:-–—" starts with ",") naming an earlier Part than the current one, when one is
   set (Parts run I, II, III, IV: "Part I, Item 1A of our Annual Report" inside Part II); so is
   an Item heading equal to the current section key whose same-line title is empty or identical
   to the current heading's. In forms starting "10-K" or "10-Q" so is a running page header of
   the current item, unless a Part heading has been kept since the current heading: an Item
   heading equal to the current section key when (same-line titles are rule 2's rest, stripped;
   a heading's title is rule 2's, the rest stripped else the next line; "titled" is rule 18's
   first-word test of a title for its item, the form's table):
   a. the current heading's same-line title starts with "|" or "/" and the heading's title is not
      titled ("ITEM 7 | Executive Summary" under "ITEM 7 | Management's Discussion and Analysis
      ..."; "Item 7. Management's Discussion and Analysis" after it is kept);
   b. otherwise, its same-line title starts with "|" or "/" and the current heading's title is
      titled (Halliburton's "Item 1 | Business" pages under "Item 1. Business.");
   c. otherwise, its same-line title, folded (rule 9), starts with the folded same-line title, not
      empty, of an Item heading kept since the last kept Item heading with another key (the
      current heading or an earlier one with its key), followed either by " (", " - ", " – " or
      " — " and at least one more character, or by one space and only ASCII digits to the end
      ("Item 7. MD&A - Critical Accounting Estimates" under "Item 7. MD&A", "ITEM 7. ... RESULTS
      OF OPERATIONS (Continued)", "ITEM 2. PROPERTIES – continued").
   Kept, such a header started a span that rule 5 could keep: AIG's, Corebridge's and Delta's
   10-Ks and AIG's and Jackson's 10-Qs stored MD&A (and AIG's statements) from a page deep inside
   it, the pages before in the item before (Accenture's, Halliburton's Business), until 2026-12-03.
   After a kept Part heading the item's own heading may follow its page's header: AIG's "ITEM
   15 | Exhibits," / "Financial Statement Schedules | AIG", "Part IV", "ITEM 15 | Exhibits,
   Financial" (a title starting with "|" is not titled: under test a the heading was skipped,
   Item 15 was the page header alone and its text in no section; rule 5 now picks).
   10-Q items seen before any Part heading in the body belong to Part I. Until the body's first
   kept Part heading, the last Item heading implies a Part (a 10-Q's: Part I; a 10-K's: the Part
   of its number, items 1-4 I, 5-9 II, 10-14 III, 15-16 IV): a Part heading equal to it is a
   running page header, skipped, and becomes the current Part (ServiceNow's body starts at "Item
   1. Business" and each page repeats "Part I"; kept, the first ended Item 1).
   In a 10-K or 10-Q, rule 24 says which of its headings this pass skips. One skipped still ends
   the current heading here: the next Item heading with the current key is no running header (12:
   as when version 11 kept it, so rule 5 keeps the heading version 11 kept; a 10-Q's "Item 2 -
   Management's Discussion" on every page after "Item 1A in this Form 10-Q."). One kept opens no
   item: it is never the current heading, so no later heading is its running header (12: Capital
   City's "Item 1." inside a sentence took the statements' own "Item 1." for one).
5. For each section key keep the occurrence with the longest span (distance to the next
   kept heading of any kind), which skips line-leading cross-references like "Item 7 of" (in a
   10-K or 10-Q rule 24 takes them out of rule 4's body first: a cross-reference with the longer
   span won here until version 12, Geron's "Item 1A" inside its 1A). A heading's span also ends
   at the first of rule 24's headings (kept by rule 4 or not) that starts after it and before that
   next kept heading (12: which heading a key keeps stays version 11's unless that one was rule
   24's; a 10-K/A's contents entry "Item 15" after its body's start outran its own "Item
   15(a)(3)" once the sentence after the entry left the body). In
   forms starting "10-K" or "10-Q", when an Item heading's title (the rest of its line after rule
   2's match, stripped, else the next line), without leading "|", "/" and spaces, is not titled
   for its item (rule 18's test, the form's table), its span ends instead at the first heading
   rule 22 dropped that starts after the heading and before that next kept heading. Iron Mountain's
   exhibit index heads its columns "Exhibit" / "Item" over "2.1" (read as Item 2, titled "1")
   and again over "4.10" on the next page; Next Group's "ITEM 2. BUSINESS DESCRIPTION" is
   followed by "Item 2.01. Business Description" inside its Item 1. Ended at those, they lose to
   the item's own heading ("Item 2. Properties."); ended at the next kept heading, as with rule
   22 alone, they won and Properties went into Item 1B (6 10-Ks and a 10-Q of 4,426 sampled).
   A titled heading's span is not cut: RBI's "Item 9B. Other Information" before "Item 5.02.".
6. A section runs from its heading to the next kept section or the next kept Part heading.
7. 10-K MD&A incorporated by reference: when Item 7 is under 2,000 characters and mentions
   "discussion and analysis", MD&A lines are lines of at most 120 characters starting with
   "Management's discussion and analysis", and end lines start with "Management's report on
   internal control" or "Report of independent registered public accounting firm" (case
   insensitive; either apostrophe). Splitting the text at end lines, the stretch with the most
   MD&A lines (at least 2; the earliest on a tie) becomes Item 7: from its first MD&A line to the
   end line that closes the stretch (its end), or the end of the text. Key and title are
   unchanged. 12: when rule 3 found a table of contents (from the first of the headings it read
   to the heading its body starts at, or to the first rule 24 heading before that) and a line of
   the stretch lies in it, no such line starts Item 7 (Deere's, JPMorgan's and Capital City's
   Item 7 started at the contents' MD&A line and ran over Items 1-6, 129,230 characters of Deere's
   FY2025 10-K; the line still counts toward the stretch: a 10-K whose MD&A follows in its annual
   report has one line of its own there), nor does a line before Item 7's start (another item's
   cross-reference wrapped onto a line, "Management's Discussion and Analysis ... section of our
   2015 Annual Report, which is part of the material ..."), nor, when Item 7 is stopped, a line of
   Item 7's own (its reference: its MD&A is elsewhere). A stop is a section (rule 6, in text
   order) whose heading's title, without leading "|", "/" and spaces, is titled for its item
   (rule 18's test) and whose text is under 2,000 characters or does not hold "discussion and
   analysis" (case insensitive); Item 7 is stopped when the section after it starts where it
   ends and is a stop. With no line left, Item 7 is unchanged. Item 7 then runs from the first
   line left to the stretch's end, except: when that line starts at or after Item 7's end and
   Item 7 is not stopped, from Item 7's own start (Lifetime Brands' MD&A went on under 'Item 7A
   “Quantitative and Qualitative Disclosures Regarding Market Risk.” The Company undertakes
   ...'); when it is the only one and lies inside Item 7 (Item 7's own title line), from its own
   start to the first start of a stop at or after its end, or the stretch's end when that comes
   first (Southern Company's MD&A after its "Item 7A" reference "See MANAGEMENT'S DISCUSSION AND
   ANALYSIS ...", AmBase's after "Item 8 – Note 7 to the Company's consolidated financial
   statements."). Item 7 is unchanged, too, when the text it would become is under 2,000
   characters once stripped (FedEx's MD&A line in its financial section's own table of
   contents). Item 7's own lines count (Citigroup's and Synchrony's MD&A starts at theirs).
8. Exhibits (8-K EX-99.x, a 10-K's EX-13, a 6-K's or 40-F's EX-99.x: whatever doc-fetcher
   stores) are parsed on their own: one section per exhibit, key the exhibit type ("EX-99.1"),
   item its number, title the index description or "Exhibit 99.1", text html_to_text of the
   exhibit, offsets into that text. A part that can't be split or read (the document without a
   Part or Item heading, a part holding a character lxml refuses) is left out and the others
   kept; the filing is skipped only when no part is left (main.parse_one, the Rust service's
   twin). Until 2026-12-03 one such part lost the whole filing: 208 stored 8-Ks had none of their
   press releases' text.
9. Title headings, for filings that title their items without numbering them ("RISK
   FACTORS"): only when the form starts with "10-K" or "10-Q" and rule 2 finds no Item
   heading. A title heading is a line (the text split at "\n"; it starts at the line's first
   character) of at most 120 characters whose core, folded, is a key of TITLES_10K or
   TITLES_10Q (by form). Core: drop one trailing "." or ":"; then, if what is left ends with
   ")", drop its last "(" through the end when 1-20 characters lie between the two and none
   is ")", plus one space before the "(" if there is one ("... OF OPERATIONS (“MD&A”)").
   Fold: A-Z to a-z, U+0130 and U+0131 to "i", U+017F to "s", U+212A to "k", U+2019 to "'";
   nothing else changes. The title gives the item and its Part (10-Q titles are unique across
   Parts: "Legal Proceedings" is always Part II, item 1).
   Headings: the rule 2 Part headings, except cross-references (the text after the numeral
   and any of " .:-–—" starts with ",", as in "Part I, Item 2"), plus the title headings, in
   text order. Rules 3-6 then apply with these changes for title headings. In rules 3 and 4,
   a title heading whose Part differs from the current Part, when one is set, is skipped: in
   rule 3 it is neither seen nor a repeat, in rule 4 it is not kept (a "Legal Proceedings"
   note inside Part I). Otherwise its key is _key(form, title's Part, item) and its part the
   title's Part, whatever the current Part; its same-line title is empty, so rule 4 skips it
   when its key is the current section's. Its title is the line as written. Rule 7 applies.
   If no title heading is kept in rule 4, the result of rules 2-6 without rule 9 stands
   (no sections, or the error of a text without Part or Item headings).
10. Titles. Only a section's `title` changes here: text, offsets, keys and rules 2-9 (rule 4
   still compares the raw same-line titles) are as above; exhibits (rule 8) keep theirs. A
   section's title starts as its kept heading's: the same-line title, else the next line (rule 2),
   or the line (rule 9); the title's line is the line it was taken from. Then, in order:
   a. Leading characters are dropped while the first is whitespace (str.isspace) or one of
      . , : ; | - * · ) ” ’ ‘ U+005C (backslash) U+2010-U+2015 U+2026 U+200B-U+200F U+FEFF
      ("‑ Exhibits", "… CONTROLS", ", Item", "| Risk Factors", an en space).
   b. Quotes: if it then starts with " or “ and the same quote's closing " or ” occurs later, the
      title is what lies between them, without trailing commas and spaces (“Risk Factors”, and the
      cross-reference ', “Management’s Discussion and Analysis ...,” of our Annual Report'); a
      starting quote with no closing one is dropped.
   c. A title ending in "…" or ".." loses its trailing dots and ellipses, then trailing spaces
      ("CONTROLS AND PROCEDURES….." is a dot leader).
   d. Wrapped titles, forms starting "10-K", "10-Q" or "20-F": the title's words are rule 9's core
      of the title, folded, split on whitespace. While they are at least one, fewer than, and the
      start of, the words of a title in TITLES_10K (any with this item), TITLES_10Q (this Part and
      item) or TITLES_20F (this item's: the Form 20-F's item titles and common wordings;
      "INFORMATION ON THE" + "COMPANY": hard-wrapped HTML cut a title in 2,378 stored 20-Fs until
      2026-12-03), the next line after the title's line, if it exists, isn't empty and has at most
      120 characters (as written: rule 1 already trimmed it), is appended with one space between,
      when the result has more words and they are still the start of (or all of) such a title;
      otherwise, or after 3 lines, stop ("MANAGEMENT’S" + "DISCUSSION AND ANALYSIS OF FINANCIAL
      CONDITION AND RESULTS OF OPERATIONS").
   e. The first 200 characters are the title ("" when nothing is left).
11. Tables, beside the text: nothing above changes. On rule 1's tree (after its drops) a table is
   a "table" element, a row a "tr", a cell a "td" or "th" (names read as rule 1 reads them).
   Walking the tree in document order, an element's text, then for each child the child (an
   element: walked the same way) and the child's tail, rebuilds text_content()'s string, the
   content; an element's range in it runs from its text to the end of its last descendant's
   tail (its own tail, rule 1's "\n" or " ", is outside it).
   a. A row belongs to its nearest table ancestor. A cell belongs to its nearest tr ancestor when
      that row's table is also the cell's nearest table ancestor, else to no row. A row is a
      head row when a "thead" element lies between it and its table, or every non-empty cell of
      it is a "th". A cell's span is its colspan attribute's ASCII digits that follow any of
      " \t\n\r\f" at its start, as a number capped to 1-100; 1 without such digits.
   b. Where content lands in the text: each text character comes from one content character,
      a space that replaced a run of rule 1's collapsed characters from the run's first, any
      other character from itself; a "\n" joining two lines comes from none. A cell's
      characters are those that come from its range. Without spaces (U+0020) at either end
      they run from a to b; its text is text[a:b] with every "\n" read as " ", and "" when
      none are left (an empty cell). A row's range runs from the smallest a to the largest b of
      its non-empty cells; a row without one is dropped.
   c. A section's tables: for each table, in document order, its rows whose range lies within
      the section's text (char_start to char_start + len(text)), offsets made relative to that
      text; a table with at least 2 such rows is kept, from its rows' smallest start to their
      largest end. Each keeps all its rows' cells (empty ones and spans too) in order. An
      exhibit's (rule 8) are those of its own text.
12. Form 20-F (forms starting "20-F"). Its items are numbered like a 10-K's (1-19, 4A, 16A-16K,
   unique across Parts), with lettered sub-items ("3.D Risk Factors", "Item 5.A Operating
   Results"):
   a. Sub-item headings are dropped from rule 2's headings before rule 3: they stay in their
      item's text, and a table of contents listing sub-items isn't taken for a repeat. A sub-item
      heading is an Item heading whose item number (the `\\d{1,2}[a-z]?` branch) is followed
      directly by "." and one ASCII letter that is not followed by a word character ("Item 3.D",
      "ITEM 5.A."), or by "." and an ASCII upper-case letter followed by an ASCII upper-case and
      an ASCII lower-case letter (12: a title run on, "Item 3.DRisk Factors", "Item 5.AOperating
      Results"), or whose item number, upper-cased, ends in something other than a decimal
      digit and isn't 4A or 16A-16K ("Item 5A", "Item 3D").
   b. Item 3.D, Risk Factors: when a section "3" is kept, the first line of it after its first line
      (the text split at "\\n") that is a 3.D heading ends section "3" there and starts section
      "3.D" (key and item "3.D", section 3's part), which runs to section 3's old end; section 3's
      text and 3.D's are their stretches stripped, as in rule 6. A 3.D heading is a line of at most
      120 characters whose rule 9 core, folded, ends with "risk factors" and before it has either
      nothing, or a prefix that, without its trailing characters of " .:-–—" and whitespace
      (str.isspace) and without whitespace, is "d", "3d", "3.d", "item3d", "item3.d" or "(d)",
      when it loses at least one such character or else its last character and the line's next
      are "D" and "R" as written ("D. Risk Factors", "3.D RISK FACTORS", "Item 3.D. Risk
      factors", "Risk Factors", "(D) RISK FACTORS": 22 stored 20-Fs had no 3.D for "(d)" until
      2026-12-03; 12: "Item 3.D.<en space>Risk Factors", "Item 3.DRisk Factors", never "dRisk"
      or "(D)RISK"). A line is
      also a 3.D heading's first when it and the next one, two or three lines (the text split at
      "\n", all inside section 3), each of at most 20 characters, joined with one space between,
      are a 3.D heading and the last of them alone is not (that line is one, as before), the
      fewest lines first: hard-wrapped HTML sets "D.", "RISK" and "FACTORS" on lines of their
      own (about 400 stored 20-Fs had no 3.D until 2026-12-03). Its title is the line, or the
      joined lines, through rule 10 (a-c, e).
   c. A 20-F with no Item heading left after (a) (an annual report laid out by a cross-reference
      index) is one section, as rule 13.
13. Whole documents. A 6-K's or 40-F's primary document (forms starting "6-K" or "40-F": a
   results release or cover page; a 40-F's annual information form, MD&A and statements are
   exhibits, rule 8), and a 20-F's under rule 12c, is one section: key and item the form without
   "/A" ("6-K", "40-F", "20-F"), no part, title "Form 6-K" (the key after "Form "), text the whole
   text, offsets 0 to its length. Rules 2-10 don't apply; rule 11's tables do. A document with no
   text raises, as one without headings does.
14. Printed facts (inline XBRL), beside the text: nothing above changes. A primary document's
   (not an exhibit's) numeric facts where the text prints them. An element's name is rule 11's
   (rule 1's reading, lower case); "*:x" is a name ending in ":x" ("ix:nonfraction").
   a. On rule 1's tree before its drops (lxml.html.fromstring's element and its descendants, in
      document order), a context is a "*:context" element with an "id" attribute, the first of each
      id: its start, end and instant are the text_content(), stripped (str.strip), of its first
      descendant named "*:startdate", "*:enddate" and "*:instant"; it is dimensioned when a
      descendant is named "*:explicitmember" or "*:typedmember". A unit is a "*:unit" element with
      an "id", the first of each id: its measures are the stripped text_content() of its
      descendants named "*:measure", in order, each without what precedes its last ":"
      ("iso4217:USD" is "USD"); the unit is "<first>/<second>" when a descendant is named "*:divide"
      and it has exactly two measures, the measure when it has exactly one, else none.
   b. After the drops, walking the tree as rule 11 does, each "*:nonfraction" element has a range
      in the content and, as a cell's (rule 11b), characters in the text, without spaces at either
      end; its text is them with "\\n" read as " ". It is a printed fact when that text isn't
      empty, its "name" attribute isn't empty, and its "contextref" attribute names a context
      that isn't dimensioned and has a non-empty end (then its period runs from its start, which
      may be absent, to its end) or else a non-empty instant (no start, the instant its end).
   c. Each, in document order: the key of the first section (in the sections' order) whose text
      holds its characters (char_start <= its start and its end <= char_start + len(text)), or
      none; its name (the concept), contextref, unitref and that unit's measure (none when absent
      or unknown); the period's start and end; its scale, sign, decimals and format attributes as
      written (none when absent); its text; and its [start, end) in the document's text.
15. Part I items 1 and 2 of a 10-Q placed by the table of contents (forms starting "10-Q", rules
   2-6's headings, not rule 9's; a 10-K's item 1 at the end): when rule 3 found a table of contents
   (the body starts at heading index s > 0) and rule 4's body has an Item heading. The contents are
   rule 2's headings before s, each Item heading with the Part tracked as in rule 3 (a Part heading
   sets it; none before the first). The gap runs from the end of the contents' last Item heading's
   (not one of rule 24's) title line (its title_end, rule 10; a Part heading after it is the body's)
   to the body's first heading. Lines are the text split at "\\n"; a line "after p" starts after
   offset p. For item "1", then "2", when no body Item heading has key "I-<n>": its contents heading
   is the first contents Item heading of that item whose Part is "I" or none. Its entries are the
   lines after its title_end that start before the next contents heading (or the gap's start, when
   it is the last), except a line of only ASCII digits and spaces, and a line whose rule 9 core,
   folded, is "page". A gap line (one that starts after the gap's start and before its end) of at
   most 120 characters matches when its core, folded (rule 9), is not empty and equals an entry's,
   or has at least 2 words (split on whitespace, str.split) and, followed by one space, starts an
   entry's.
   The first matching gap line, unless the other item took it, starts a body heading for the item;
   with none, item 1's starts at the first Part I heading after the contents' last Item heading
   that is not a cross-reference, and then an item without entries takes its title's core, folded
   (rule 9), when not empty, as its one entry: key "I-<n>", Part "I", its title (and the line its
   title ends) the contents heading's. Rules 5-7 then apply to the body with these headings in text
   order (JPMorgan's 10-Q lists Item 1's statements and Item 2's "Consolidated Financial
   Highlights" in its contents and heads neither with an Item line; Arrow Financial's lists "Item
   1. Financial Statements" and "Item 2. Management's Discussion and Analysis ..." with page
   numbers only, heads its statements "PART I - Financial Information" and its MD&A with that
   title, and its statements and MD&A, 168,333 characters, were in no section). A 10-K (forms
   starting "10-K") the same way for item "1" only (key "1"), by the Part I heading alone: no
   entries (its contents' lines under Item 1, "Information about our Executive Officers", lie
   inside the body's Item 1) and no title as one. Hamilton Insurance heads its Business "Part I" /
   "BUSINESS", BioCardia "PART I. BUSINESS", Horizon Bancorp (FY2024) "fITEM1. BUSINESS": the
   Business text (186,431 characters of Hamilton's FY2025 10-K) was in no section (14 of the 84
   10-Ks above).
16. 8-K item headings written otherwise (forms starting "8-K"), only when rule 2 finds no Item
   heading: a line that is, case-insensitively, an optional "Item" or "Items" with any whitespace,
   one optional "." or ":" and any whitespace after it, then an 8-K item number (1.01-1.05,
   2.01-2.06, 3.01-3.03, 4.01-4.02, 5.01-5.08, 6.01-6.10, 7.01, 8.01, 9.01: invariants.py's)
   not followed by a digit, then any of " .:-–—" and the rest of the line ("Item. 2.02 Results",
   "Item2.02", "Items 5.02 Departure", "5.02. Departure"). Its title is rule 2's (the rest
   stripped, else the next line). Without "Item" (a bare number) it is a heading only when the
   number is followed by one of " .:-–—" or the line's end, and that title starts with an ASCII
   letter: "9.01" above "8.02" in a table is not, nor a sentence's "1.05x as required". These Item
   headings join rule 2's Part headings in text order and rules 3-6 apply. Until 2026-12-03 such
   8-Ks had no sections (477 stored; 372 read by this rule).
17. A 10-K's statements headed as a 10-Q's (forms starting "10-K"): an Item 1 heading whose title
   (rule 2's), after any leading characters other than ASCII letters and digits, starts with any
   number of "consolidated ", "condensed " or "interim " and then "financial statements" (ASCII
   letters compared case-insensitively) is dropped from rule 2's headings before rule 3, and so is
   a Part I heading right before it, at most 50 characters before it or after a Part IV heading
   that is not a cross-reference. Blue Line's 10-K heads the statements inside Item 8 "PART I /
   Item 1 Financial Statements": rule 5 kept that, the longest, as Item 1, and the Business
   section was in no section (356 stored 10-Ks until 2026-12-03). Aditxt's 10-Ks head them after
   Item 15 "PART I - FINANCIAL INFORMATION", the auditor's report, then "Item 1. Financial
   Statements": that Part heading ended Item 15, and the statements (235,959 characters) were in
   no section.
18. Item headings rule 2 does not read (forms starting "10-K" or "10-Q"), each kept only when its
   title's first word (rule 9's core of the stripped title, folded, split on whitespace, without
   trailing "." or ":") is the first word of a rule 9 title of its item (the form's table, any
   Part), or is "reserved" or "[reserved]" and the table has the item:
   a. A number run into its title: a line starting "item", whitespace, one or two digits and an
      ASCII letter, that rule 2 does not read ("ITEM 8FINANCIAL STATEMENTS", "Item
      2Management's Discussion": the number and title were adjacent spans). The rest of the line
      after the digits is read as the number's letter and a title, else as a title: "ITEM
      9ACONTROLS AND PROCEDURES" is 9A, "ITEM 1BUSINESS" is 1 ("usiness" starts no title of 1B),
      "ITEM 6RESERVED" is 6. Its title is that title stripped; its line's end, the title's end.
   b. Combined items: a line starting "items", whitespace, an item number (one or two digits and
      an optional letter), an optional "." or ":", optional whitespace, ",", "and" or "&", optional
      whitespace, a second item number followed by a word boundary, any of " .:-–—" and the rest
      of the line ("Items 1 and 2. Business and Properties", "ITEMS 1 & 2 BUSINESS AND
      PROPERTIES", "Items 1. and 2. Business and Properties", "Items 7. and 7A."): a heading of
      the first item, its title rule 2's. "Items 10, 11, 12, 13 and 14 of Part III" is none.
      Freeport-McMoRan's 10-Ks stored no Business and no MD&A until 2026-12-03 ("." after the
      first number: 28 of the 331 10-Ks filed 2025-26 with a missing core item, 9 of 651 such
      10-Qs of 2026).
   c. Item 1 written otherwise, only when rule 2's headings (as rules 22, 23 and 20 leave them),
      a's or b's hold an Item heading (a document heading every item "ITEM II." keeps rule 9's
      reading): a line starting "item" or "items" (case-insensitively), then any run of whitespace
      and ".:-–—", then "1", "I", "i" or "l" as written (a digit, a Roman numeral, a lower-case L)
      not followed by an ASCII letter or digit, then any run of " .:-–—" and the rest of the line,
      that rule 2 does not read ("ITEM I. BUSINESS", "ITEM l. BUSINESS", "ITEM1. BUSINESS", "Items
      1.Business", "ITEM. 1 BUSINESS", "ITEM - 1. Business", "Item" / "I. Financial Statements"),
      and whose rest holds no "," followed by any whitespace, one or two ASCII digits, an optional
      ASCII letter and "." (a list of items: Interparfums' 10-Qs give "Items 1. Legal Proceedings,
      3. Defaults Upon Senior Securities and 4. Mine Safety Disclosures" in Part II, read as Item 1
      it cut Item 5 short): a heading of item 1, its title rule 2's. PulteGroup's, Columbia
      Financial's, Healthcare Services', Herc's, Eos's and FB Financial's 10-Ks had no Item 1 (28
      of the 84 10-Ks above), nor Cencora's 10-Q (2024) its own heading for it.
   These headings join rule 2's in text order before rule 17. California Resources' 10-Ks and
   10-Qs (since 2024) stored their contents' items only, and Norfolk Southern's 10-Ks no Business.
19. 8-K item cross-references (forms starting "8-K"): an Item heading (rule 2's or rule 16's) is
   a sentence wrapped onto a line starting "Item", not a heading, when its same-line text (rule
   2's rest, stripped), once any combined items, then a label and then any of ",", ";", "(" and
   " " are skipped, starts with an ASCII lower-case letter and the run of ASCII letters it starts,
   lower-cased, is not the first word of the item's title (FIRST_WORDS_8K, Form 8-K's titles; an
   item not in it has none), ignoring one trailing "s" on either ("Item 2.02 results of
   operations" is a heading). A combined item, case-insensitively: ",", ";", "and" or "&", any
   whitespace, optionally "Item" or "Items" with rule 16's whitespace and "." or ":", an
   "<n>.<nn>" number not followed by a digit, and any of " .:-–—"; any number of them ("Item 2.02
   and 7.01. Results of Operations" is a heading of 2.02, "Item 2.01, Item 3.01 and Item 5.03 of
   this Current Report" is none). A label: "(", one to three ASCII letters or digits, ")" ("Item
   2.01(f) of Form 8-K states" is none, "Item 9.01(d) Exhibits" a heading; "Item 3.02,
   Unregistered Sales" is a heading, "Item 7.01, including Exhibit 99.1" and "Item 7.01
   (including Exhibits 99.1 and 99.2), shall not be deemed" are none). Such headings are dropped
   from rule 2's headings before rule 3 (rule 16 then applies when no Item heading is left) and
   from rule 16's. ESCO's 8-K wraps "... furnished pursuant to Item 2.02 and" / "Item 7.01,
   including Exhibit 99.1, ...": rule 3 took the line for a contents repeat and the body began
   there, so its items 2.02, 5.02, 7.01 and 9.01 were stored as one 7.01 from that line; elsewhere
   rule 5 kept such a line over the item's own heading (7 of 500 random 8-Ks of June-November 2026).
20. Part lines that read as a sentence (forms starting "10-K" or "10-Q"): a Part heading whose
   rest (rule 2's, after the numeral and any of " .:-–—") starts with "of" not followed by an ASCII
   letter or digit, holds "this" or "our" (ASCII letters in any case, not between ASCII letters
   or digits) or holds one of the quotation marks “ ” " is a cross-reference or prose, not a
   heading, and is dropped from rule 2's headings before rule 3. "Part II, Item 1A of this
   Quarterly Report" inside MD&A set Part II: MD&A ended there and Items 3 and 4 read II-3 and
   II-4 (the real ones lost to rule 5); "Part II of the SERENITY III study" ended a Business item.
21. An Item after a Part heading's numeral (forms starting "10-K" or "10-Q"), only when rule 3
   finds no table of contents in the headings rules 2, 20, 18 and 17 leave: a Part heading among
   them, not a cross-reference, whose rest (rule 2's) starts with rule 2's Item number ("item",
   whitespace, "<n>[letter]" at a word boundary; never "<n>.<nn>") followed on the line, after any
   of " .:-–—", by an ASCII capital letter (A-Z), is also that Item's heading, starting at the
   rest: its number, and the rest of the line its title; rule 23 then reads it ("Part II: Item
   9.A – CONTROLS AND PROCEDURES" is 9A's, as the body's "Item 9A." is: read as 9, it left 15 the
   first key to repeat, and a 10-K/A's Item 9A, 4,355 characters, was in no section). They join
   those headings in text order; rule 3 and the rest then apply to all. Expedia's 10-Ks and 10-Qs
   head every body item "Part I. Item 1. Consolidated Financial Statements": rule 2 read Part
   headings only, its contents' lines were the sections (1,069 of a 10-Q's 130,851 characters) and
   the rest was in no section. With a table of contents found nothing changes (an amendment's note
   listing "Part I - Item 1. Financial Statements" among the items it restates would make a
   contents before the real one), nor without a capital: a cross-reference index's entry ("Part II
   Item 5" then the next entry's "EXHIBITS", Edison International's; "Part II. Item 7. 1", a page
   number, Entergy's) or a running page header ("Part I Item 1A and 1B", Entergy's).
22. 8-K item numbers outside 8-Ks (forms starting "10-K", "10-Q" or "20-F"): when rule 2's
   headings hold an Item heading whose item is not "<n>.<nn>", its "<n>.<nn>" Item headings are
   dropped before any other rule reads them, rule 5 aside (they still end the span of a heading
   not titled for its item); their lines stay in the text of the item before them. ICE's FY2025
   10-K reports "Item 5.02." between "ITEM 9 (B)." and "ITEM 9 (C).", both read 9 by rule 2
   alone: in a 10-K an Item heading whose key is the previous one's is no repeat (rule 3), but
   "5.02" (a new key) between them made the second 9 one, and Items 1-9B were in no section. A
   document whose Item headings are all "<n>.<nn>" (a 10-K/A that is an 8-K's report, "Item
   9.01") keeps them.
23. Lettered items written with a mark (forms starting "10-K" or "10-Q"), right after rule 22: an
   Item heading of rule 2 whose item is digits only and whose line, from its start, is "item",
   whitespace, those digits, then either at most one space, "(", one ASCII letter and ")", or
   "." and one ASCII letter, then the line's end, whitespace or one of ".:|" (not taken), then
   any of " .:-–—" and the rest of the line, is read as that lettered item (the digits and the
   letter upper-cased), its rest and title rule 2's from there, when (1) the lettered item is
   the form's (10-K: 1A, 1B, 1C, 4A, 7A, 9A, 9B, 9C; 10-Q: 1A) and (2) its title, without
   leading "|", is titled (rule 18's test) for it or, for 4A, its first word (the same reading)
   is "executive" or "information". Otherwise it stays as it was. "ITEM 1 (A). RISK FACTORS"
   (ICE), "Item 1(a) | Risk Factors" (Halliburton), "Item 1.A. Risk Factors", "Item 4.A.
   Executive Officers of the Registrant" are lettered; "Item 1(b) Financial Information About
   Operating Segments" (Ecolab's Regulation S-K 101(b)), "Item 1.Business", "ITEM 15(A)(1)" and
   "Item 12(a)" are not. Read as their number, such headings were each a new heading of the
   item before (rule 4 skips only an empty or identical title): rule 5 kept one span of them, and
   the rest, the risk factors among them, went into another item (87 of 107 recorded 10-Ks with
   such headings, until 2026-12-03).
24. Sentences wrapped onto an Item line (forms starting "10-K" or "10-Q"), after rule 20: an Item
   heading of rule 2 that reads as a sentence going on is no heading of rule 4's body (rule 4 skips
   it; rule 18 still reads it, rule 3 as above, rule 15 takes it for no contents entry and rule 7's
   contents end at it; its line stays in the text of the section before it), nor is a rule 2 Part
   heading that is a cross-reference (its text after the numeral starts with ",", rule 9) whose
   line (rule 2's match, to the end of its rest) ends right before such an Item heading
   (Popular's "Refer to" / "Part II," / "Item 5," / "“Market for" / ... / "Equity Securities” for
   further information"; First BanCorp's and Cato's "Part" / "II," / "Item" / "5,"). An Item
   heading's same-line title (rule 2's rest, stripped; after rule 23) loses, from its start, the
   longest run of: whitespace (str.isspace); one of , ; & . : - – — ” ’; "and", "or", "item" or
   "items" (ASCII letters in any case) not followed by an ASCII letter; one or two ASCII digits and
   at most one ASCII letter, not followed by an ASCII letter or digit; "(", 1-3 ASCII letters or
   digits and ")"; an ASCII letter then "." or ")". What is left is the read text.
   A line's text, with the text after the line (the 200 characters after its "\n", each "\n"
   read as " "), reads on when:
   (a) the text starts with an ASCII lower-case letter not followed by "." or ")" (a label), its
       first word (its run of ASCII letters) holds no ASCII upper-case letter (a name: "eBay",
       "theMaven"), and that word, without one trailing "s", is neither the first word, so read,
       of a title in the form's rule 9 table (TITLES_10Q for forms starting "10-Q", else
       TITLES_10K; any item: 12, a misnumbered "Item 17. form 10-k summary") nor "none", "not" or
       "reserved";
   (b) or it starts with " or “ and, after the closing " or ” (in the text after its first
       character, else in the text after the line), past any of ",", ";" and " ", comes an ASCII
       lower-case letter; when nothing but those follows the closing quote on the line, the text
       after the line, past them, starts with one; or the closing quote on the line is followed,
       past any of "," and " ", by ";" (a list going on: Capital City's "Item 1. “Business”; (b)
       “Risk Factors”");
   (c) or it holds a ” with no “ before it (it closes a quotation opened before the line) that is
       followed, past any of "," and " ", by ";", or, past any of ",", ";" and " ", by an ASCII
       lower-case letter; when nothing but ",", ";", "." and " " follows that ”, the text after
       the line, past any of ",", ";" and " ", starts with one ('Item 3.' / 'Legal
       Proceedings,”' / "is uncertain", Capital City's "Item 1. Business” above.").
   The Item heading reads on when:
   1. its read text, not empty, reads on as its line's: "Item 1A of this Report" and "Item 10 is
      incorporated by reference" (a), Deckers' 'Item 7, “Management’s Discussion and Analysis
      ...,” of our Annual' (b); not "Item 1A. Risk Factors", "Items 1 and 2. Business and
      Properties", "Item 1B. None", "Item 9B. a. Not applicable", 'Item 7. “Management’s
      Discussion ...”'.
   2. or its read text is empty or is a title of the item (rule 9's core, folded, a key of the
      table above with this item), the line before the heading's (from the "\n" before it, or the
      text's start, to the character before the heading's start) ends with "," or with a run of
      ASCII letters that holds no ASCII upper-case letter or is "See", and the next line reads
      on: Capital City Bank Group's "see the Introductory Note and" / "Item 1A Risk Factors" /
      "of ...", Cal-Maine's "See" / "Item 1A. Risk Factors" / "for"; not "Table of Contents" /
      "Item 2. Unregistered Sales of Equity Securities and Use of Proceeds" / "Items 2(a) and 2(b)
      are not applicable." (the next line starts upper-case), lululemon's "Table of Contents" /
      "ITEM 8. FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA" / "lululemon athletica inc.", Dover's
      "Table of Contents" / "ITEM 6. SELECTED FINANCIAL DATA" / "in thousands except per share
      data" or a 10-Q's "None" / "Item 6. Exhibits" / "and Reports" (a page header or an answer
      ends the line before; 19 of 2,396 sampled documents head an item so); nor when the heading
      before it (rule 2's, after rule 20) is not one of rule 24's (a Part heading: not a
      cross-reference, rule 9) and its line ends right before the heading's start ("\n" between:
      a Part heading's rule 2 match, an Item heading's title line to its title_end), Madison's
      "part" / "I – financial information" / "Item" / "1. Financial Statements." / "interim".
      The next line is rule 2's title when the same-line title is empty (its line is the
      title's), else the line after the heading's (from one after its title_end, rule 10, to the
      next "\n" or the text's end).
   A cross-reference's span (to the next heading) was often the longer, so rule 5 kept it: Geron's
   "Item 1A" inside its 1A, Deckers' Item 7 cross-reference, UMB Financial's two (its Item 1 began
   on "Item 1 of this report beginning on page 4"), and its text went to the item before.
   Which of them rule 4 skips (the form's keys: TITLES_10K's items for forms starting "10-K",
   TITLES_10Q's "<Part>-<item>" for "10-Q"): a heading of rule 24 is skipped when its key is none
   of the form's, or rule 4's body with all of them skipped has a heading of that key titled for
   its item (rule 18's test); a Part line of rule 24 goes with its Item heading, by the key that
   heading has with the line read as no Part. While rule 5 would then keep for such a key one of
   rule 24's headings, or for a key of the form's a heading not titled for its item, or in a 10-Q
   one not titled for the item of its key's Part while a heading of the key that is not one of
   rule 24's is (12), that key's are kept instead (Morgan Stanley's FY2015 10-K: with its
   sentences keyed 1 skipped, "in Part I," / "Item 1." / "Further, ...", untitled, inside its Risk
   Factors became Item 1 and cut them 22,356 characters short; First BanCorp's 10-Q's Part I
   "ITEM 2. MANAGEMENT'S", read as II-2, took II-2 from its "ITEM 2. UNREGISTERED SALES"). When
   no Item heading would be left, all are kept. A heading of rule 24 is kept when the last
   heading of the body so far is one kept, a Part heading or none: its text never joins a kept
   one's, nor goes in no section (First BanCorp's 10-Qs' "Part II" / "presents," before "Part
   II," / "Item 7, “Management’s ..." left 121,326 characters of MD&A in none). So is one skipped
   whose text rule 6 would leave in no section: the last heading of the body before it that is a
   Part heading or the one rule 5 keeps for its key is a Part heading, or there is none, and rule
   5 keeps no heading of its key (Pure Cycle's 10-Q's "Item 8" sentence after its contents,
   34,276 characters, keyed I-8 as in version 11); rules 4 and 5 then run again with it kept.
"""

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace

from lxml import html

# 12: a 20-F's 3.D heading after an en or em space, or run in ("3.DRisk Factors"), read (rule 12),
# Item 7 by reference from no MD&A line of the contents (rule 7), a sentence wrapped onto an Item
# line no heading of the body (rule 24);
# 11: the form's first item, unlisted in the contents, right before rule 3's first repeat starts the
# body (rule 3: "PART I Item 1. Business" contents lines), Item 1 written "ITEM I.", "ITEM l.",
# "ITEM1." read (rule 18c), a 10-K's Item 1 placed by its body's Part I heading (rule 15);
# 10: 8-K item numbers outside 8-Ks dropped (rule 22; they still end an untitled heading's span,
# rule 5), lettered items "Item 1(a)" read (rule 23), running page headers of an item skipped (rule
# 4), "Items 1. and 2." read (rule 18b), 8-K item headings without "Item " (rule 16), 8-K
# cross-references read as none (rule 19), a backward cross-reference Part heading skipped and a
# page header naming the items' Part (rule 4), a Part line reading as a sentence dropped (rule 20),
# no repeat for an item's own next heading in its Part (the body starts there when the first item's
# repeats later), a 10-Q's Part-less contents items as Part I and no 8-K contents (rule 3), a 10-K's
# statements headed "Item 1" dropped with their Part I heading (rule 17), Item headings run into
# their title or combined ("Items 1 and 2") read (rule 18), an Item after a Part heading's numeral
# read (rule 21, then rule 23), Part I items 1 and 2 placed by the body's Part I heading or their
# titles too (rule 15); 9: printed facts beside the text (rule 14; the text is 8's), a 10-Q's Part I
# items 1 and 2 placed by its contents (rule 15); 8: 20-F items with 3.D and sub-item headings
# dropped (rule 12), 6-K / 40-F whole documents (rule 13); 7: tables beside the text (rule 11; the
# text is 6's); 6: "Item 7.01Regulation" is 7.01 (rule 2); 5: clean titles (rule 10); 4: title
# headings (rule 9); 3: MD&A by reference, exhibits, SGML
PARSER_VERSION = "python-12"

_BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
_CELL = {"td", "th"}
_ENVELOPE = re.compile(rb"^\s*<DOCUMENT>.*?<TEXT>", re.I | re.S)
_DROP = (
    "//title | //script | //style | //*[local-name()='header']"
    " | //*[contains(translate(@style, ' ', ''), 'display:none')]"
)
_MDNA = re.compile(r"^management[’']s discussion and analysis\b.*$", re.I | re.M)
_MDNA_END = re.compile(
    r"^(?:management[’']s report on internal control"
    r"|report of independent registered public accounting firm)\b",
    re.I | re.M,
)
_SPACES = re.compile(r"[ \t\xa0​  ]+")
_HEADING = re.compile(
    r"^(?:part\s+(?P<part>iv|i{1,3})\b|item\s+(?P<item>\d{1,2}\.\d{2}(?!\d)|\d{1,2}[a-z]?\b))"
    r"[ .:\-–—]*(?P<rest>.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_ITEM_8K = re.compile(  # rule 16
    r"^(?P<word>items?\s*[.:]?\s*)?"
    r"(?P<item>1\.0[1-5]|2\.0[1-6]|3\.0[1-3]|4\.0[12]|5\.0[1-8]|6\.0[1-9]|6\.10|7\.01|8\.01"
    r"|9\.01)(?!\d)[ .:\-–—]*(?P<rest>.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_PARTS = ("I", "II", "III", "IV")
_JOINED_3D = 20  # rule 12b: a line of a 3.D heading split over lines has at most this many
_MDNA_LINES = 2  # rule 7: the fewest MD&A lines of the stretch Item 7 becomes
_REFERENCE = 2000  # rule 7: an Item 7 shorter than this is a reference (a stop's text too, 12)
_MDNA_WORDS = "discussion and analysis"  # rule 7: what a reference to the MD&A holds


_MDNA_TITLES = (
    "management's discussion and analysis of financial condition and results of operations",
    "management's discussion and analysis of results of operations and financial condition",
)
_MARKET_RISK = (
    "quantitative and qualitative disclosures about market risk",
    "quantitative and qualitative disclosure about market risk",
)
# rule 9: folded title -> (Part, item). Official Form 10-K / 10-Q item titles plus a few
# common spellings.
TITLES_10K = {
    "business": ("I", "1"),
    "risk factors": ("I", "1A"),
    "unresolved staff comments": ("I", "1B"),
    "cybersecurity": ("I", "1C"),
    "properties": ("I", "2"),
    "legal proceedings": ("I", "3"),
    "mine safety disclosures": ("I", "4"),
    "market for registrant's common equity, related stockholder matters and issuer purchases"
    " of equity securities": ("II", "5"),
    "selected financial data": ("II", "6"),
    **dict.fromkeys(_MDNA_TITLES, ("II", "7")),
    **dict.fromkeys(_MARKET_RISK, ("II", "7A")),
    "financial statements and supplementary data": ("II", "8"),
    "changes in and disagreements with accountants on accounting and financial disclosure":
        ("II", "9"),
    "controls and procedures": ("II", "9A"),
    "other information": ("II", "9B"),
    "disclosure regarding foreign jurisdictions that prevent inspections": ("II", "9C"),
    "directors, executive officers and corporate governance": ("III", "10"),
    "executive compensation": ("III", "11"),
    "security ownership of certain beneficial owners and management and related stockholder"
    " matters": ("III", "12"),
    "certain relationships and related transactions, and director independence": ("III", "13"),
    "principal accountant fees and services": ("III", "14"),
    "exhibits and financial statement schedules": ("IV", "15"),
    "exhibit and financial statement schedules": ("IV", "15"),
    "exhibits, financial statement schedules": ("IV", "15"),
    "form 10-k summary": ("IV", "16"),
}
TITLES_10Q = {
    "financial statements": ("I", "1"),
    "consolidated financial statements": ("I", "1"),
    "condensed consolidated financial statements": ("I", "1"),
    "unaudited condensed consolidated financial statements": ("I", "1"),
    "unaudited consolidated financial statements": ("I", "1"),
    **dict.fromkeys(_MDNA_TITLES, ("I", "2")),
    **dict.fromkeys(_MARKET_RISK, ("I", "3")),
    "controls and procedures": ("I", "4"),
    "legal proceedings": ("II", "1"),
    "risk factors": ("II", "1A"),
    "unregistered sales of equity securities and use of proceeds": ("II", "2"),
    "defaults upon senior securities": ("II", "3"),
    "mine safety disclosures": ("II", "4"),
    "other information": ("II", "5"),
    "exhibits": ("II", "6"),
}
# rule 10d: the Form 20-F's item titles, folded (16 is "[Reserved]"), and their wordings over 100
# times in hermes' 20-Fs (2026-12-03); migration 185's scope lists the same
TITLES_20F = (
    ("1", "identity of directors, senior management and advisers"),
    ("1", "identity of directors, senior management and advisors"),
    ("2", "offer statistics and expected timetable"),
    ("3", "key information"),
    ("4", "information on the company"),
    ("4A", "unresolved staff comments"),
    ("5", "operating and financial review and prospects"),
    ("6", "directors, senior management and employees"),
    ("7", "major shareholders and related party transactions"),
    ("8", "financial information"),
    ("9", "the offer and listing"),
    ("10", "additional information"),
    ("11", "quantitative and qualitative disclosures about market risk"),
    ("11", "quantitative and qualitative disclosure about market risk"),
    ("11", "quantitative and qualitative disclosures about market risks"),
    ("12", "description of securities other than equity securities"),
    ("13", "defaults, dividend arrearages and delinquencies"),
    ("13", "defaults, dividends arrearages and delinquencies"),
    ("14", "material modifications to the rights of security holders and use of proceeds"),
    ("14", "material modifications to the rights of securities holders and use of proceeds"),
    ("15", "controls and procedures"),
    ("16A", "audit committee financial expert"),
    ("16B", "code of ethics"),
    ("16C", "principal accountant fees and services"),
    ("16C", "principal accounting fees and services"),
    ("16D", "exemptions from the listing standards for audit committees"),
    ("16E", "purchases of equity securities by the issuer and affiliated purchasers"),
    ("16E", "purchase of equity securities by the issuer and affiliated purchasers"),
    ("16F", "change in registrant's certifying accountant"),
    ("16F", "changes in registrant's certifying accountant"),
    ("16G", "corporate governance"),
    ("16H", "mine safety disclosure"),
    ("16H", "mine safety disclosures"),
    ("16I", "disclosure regarding foreign jurisdictions that prevent inspections"),
    ("16J", "insider trading policies"),
    ("16J", "insider trading policy"),
    ("16K", "cybersecurity"),
    ("17", "financial statements"),
    ("18", "financial statements"),
    ("19", "exhibits"),
)
# rule 12a: a sub-item letter right after an item number ("Item 3.D", "ITEM 5.A."), or run into
# its title ("Item 3.DRisk Factors")
_SUB_ITEM = re.compile(r"\.(?:[A-Za-z](?!\w)|[A-Z](?=[A-Z][a-z]))")
# rule 12a: the lettered items of a 20-F (any other letter makes a sub-item: "Item 5A")
_LETTERED_20F = frozenset({"4A"} | {f"16{c}" for c in "ABCDEFGHIJK"})
# rule 12b: what may come before "risk factors" on a 3.D heading line, its separators and
# whitespace taken out
_RISK_PREFIXES = frozenset({"d", "3d", "3.d", "item3d", "item3.d", "(d)"})
_SEPARATORS = " .:-\u2013\u2014"
_FOLD = str.maketrans({**{chr(c): chr(c + 32) for c in range(ord("A"), ord("Z") + 1)},
                       "\u0130": "i", "\u0131": "i", "\u017f": "s", "\u212a": "k",
                       "\u2019": "'"})


@dataclass(frozen=True)
class Cell:
    """Rule 11: one <td> or <th>."""
    text: str      # its characters in the text, "\n" read as " "; "" when it has none
    span: int = 1  # its colspan, 1-100


@dataclass(frozen=True)
class Row:
    """Rule 11: one <tr> with at least one non-empty cell."""
    start: int     # [start, end) in the section's text: its first to last non-empty cell
    end: int
    head: bool     # inside a <thead> of its table, or every non-empty cell a <th>
    cells: list[Cell]


@dataclass(frozen=True)
class Table:
    """Rule 11: one <table>'s rows that lie in a section."""
    start: int     # [start, end) in the section's text: its first row's start to last row's end
    end: int
    rows: list[Row]


@dataclass(frozen=True)
class Section:
    key: str          # 10-K: "1A"; 10-Q: "II-1A"; 8-K: "2.02"
    part: str | None  # "I", "II", ... when known
    item: str
    title: str
    text: str
    char_start: int   # offsets into html_to_text(document)
    char_end: int
    tables: list[Table] = field(default_factory=list)  # rule 11


@dataclass(frozen=True)
class PrintedFact:
    """Rule 14: an inline XBRL numeric fact (ix:nonFraction) where the text prints it."""
    section: str | None  # the key of the section whose text holds it
    concept: str         # its name attribute: "us-gaap:Revenues"
    context: str         # contextref
    unit_ref: str | None  # unitref
    unit: str | None     # the unit's measure: "USD", "USD/shares", "shares"
    start: str | None    # the period's start (a duration), none for an instant
    end: str             # the period's end, or the instant
    scale: str | None    # attributes as written
    sign: str | None
    decimals: str | None
    format: str | None
    text: str            # its characters in the text, "\n" read as " "
    char_start: int      # [char_start, char_end) in html_to_text(document)
    char_end: int


def _name(el) -> str:
    return el.tag.rsplit("}", 1)[-1].lower()


def _tree(raw: bytes, header: list | None = None):
    """Rule 1's tree: the document without its envelope and dropped elements, a "\\n" tail on
    every block and a " " tail on every cell. With `header`, rule 14a's contexts and units read
    before the drops are appended to it."""
    doc = html.fromstring(_ENVELOPE.sub(b"", raw, count=1))
    if header is not None:
        header.extend(_header(doc))
    for el in doc.xpath(_DROP):
        el.drop_tree()
    for el in doc.iter():
        if not isinstance(el.tag, str):
            continue
        tag = el.tag.rsplit("}", 1)[-1].lower()
        if tag in _BLOCK:
            el.tail = "\n" + (el.tail or "")
        elif tag in _CELL:
            el.tail = " " + (el.tail or "")
    return doc


def _lines(content: str) -> str:
    lines = (_SPACES.sub(" ", line).strip() for line in content.split("\n"))
    return "\n".join(line for line in lines if line)


def html_to_text(raw: bytes) -> str:
    return _lines(_tree(raw).text_content())


def extract(raw: bytes) -> tuple[str, list[Table]]:
    """Rule 1's text and rule 11's tables, row and table offsets into that text."""
    text, tables, _ = _extract(raw)
    return text, tables


def _extract(raw: bytes) -> tuple[str, list[Table], list[PrintedFact]]:
    """Rule 1's text, rule 11's tables and rule 14's printed facts (sections not yet assigned)."""
    header: list = []
    doc = _tree(raw, header)
    contexts, units = header
    content = doc.text_content()
    text = _lines(content)
    walked, tables, marks = _walk(doc)
    if walked != content:  # never seen; the text is text_content()'s whatever happens
        return text, [], []
    where = _Where(content, text)

    def land(cs: int, ce: int) -> tuple[int, int]:
        a, b = where.first(cs), where.end(ce)
        while a < b and text[a] == " ":
            a += 1
        while b > a and text[b - 1] == " ":
            b -= 1
        return a, b

    out = []
    for rows in tables:
        kept = []
        for head, cells in rows:
            spans, row_cells = [], []
            for cs, ce, span, th in cells:
                a, b = land(cs, ce)
                row_cells.append(Cell(text[a:b].replace("\n", " ") if a < b else "", span))
                if a < b:
                    spans.append((a, b, th))
            if spans:
                kept.append(Row(min(a for a, _, _ in spans), max(b for _, b, _ in spans),
                                head or all(th for _, _, th in spans), row_cells))
        if kept:
            out.append(Table(min(r.start for r in kept), max(r.end for r in kept), kept))
    facts = []
    for cs, ce, el in marks:  # rule 14b
        name, ref = el.get("name"), el.get("contextref")
        context = contexts.get(ref) if ref is not None else None
        if not name or context is None or context[3]:
            continue
        start, end, instant, _ = context
        if not end:
            if not instant:
                continue
            start, end = None, instant
        a, b = land(cs, ce)
        if a >= b:
            continue
        unit_ref = el.get("unitref")
        facts.append(PrintedFact(
            None, name, ref, unit_ref, units.get(unit_ref) if unit_ref is not None else None,
            start, end, el.get("scale"), el.get("sign"), el.get("decimals"), el.get("format"),
            text[a:b].replace("\n", " "), a, b))
    return text, out, facts


def _header(doc) -> tuple[dict, dict]:
    """Rule 14a: contexts (id -> (start, end, instant, dimensioned)) and units (id -> measure)."""
    contexts: dict[str, tuple] = {}
    units: dict[str, str | None] = {}
    for el in doc.iter():
        if not isinstance(el.tag, str):
            continue
        name = _name(el)
        if name.endswith(":context"):
            ref = el.get("id")
            if ref is not None and ref not in contexts:
                contexts[ref] = _context(el)
        elif name.endswith(":unit"):
            ref = el.get("id")
            if ref is not None and ref not in units:
                units[ref] = _unit(el)
    return contexts, units


def _context(el) -> tuple:
    found: dict[str, str] = {}
    dimensioned = False
    for d in el.iterdescendants():
        if not isinstance(d.tag, str):
            continue
        name = _name(d)
        for part in ("startdate", "enddate", "instant"):
            if name.endswith(":" + part) and part not in found:
                found[part] = d.text_content().strip()
        if name.endswith((":explicitmember", ":typedmember")):
            dimensioned = True
    return found.get("startdate"), found.get("enddate"), found.get("instant"), dimensioned


def _unit(el) -> str | None:
    measures, divide = [], False
    for d in el.iterdescendants():
        if not isinstance(d.tag, str):
            continue
        name = _name(d)
        if name.endswith(":measure"):
            measures.append(d.text_content().strip().rsplit(":", 1)[-1])
        elif name.endswith(":divide"):
            divide = True
    if divide and len(measures) == 2:
        return f"{measures[0]}/{measures[1]}"
    return measures[0] if len(measures) == 1 else None


def _colspan(el) -> int:
    m = _COLSPAN.match(el.get("colspan") or "")
    return min(max(int(m.group(1)), 1), 100) if m else 1


_COLSPAN = re.compile(r"[ \t\n\r\f]*([0-9]+)")


def _walk(root) -> tuple[str, list, list]:
    """text_content() rebuilt by walking the tree, rule 11's tables in document order: each
    its rows, (thead, [(start, end, colspan, is_th)]) with [start, end) ranges in that text, and
    rule 14b's "*:nonfraction" elements, [start, end, element], in document order."""
    parts: list[str] = []
    n = 0
    tables: list = []
    facts: list[list] = []
    open_tables: list[list] = []  # per open <table>: [its rows, the open row, open <thead>s]

    def visit(el) -> None:
        nonlocal n
        tag = el.tag.rsplit("}", 1)[-1].lower()
        mark = top = saved = None
        fact = [n, n, el] if tag.endswith(":nonfraction") else None
        if fact is not None:
            facts.append(fact)
        if tag == "table":
            top = [[], None, 0]
            tables.append(top[0])
            open_tables.append(top)
        elif open_tables:
            top = open_tables[-1]
            if tag == "thead":
                top[2] += 1
            elif tag == "tr":
                saved = top[1]
                top[1] = (top[2] > 0, [])
                top[0].append(top[1])
            elif tag in _CELL and top[1] is not None:
                mark = [n, n, _colspan(el), tag == "th"]
                top[1][1].append(mark)
        if el.text:
            parts.append(el.text)
            n += len(el.text)
        for child in el:
            if isinstance(child.tag, str):
                visit(child)
            if child.tail:
                parts.append(child.tail)
                n += len(child.tail)
        if mark is not None:
            mark[1] = n
        if fact is not None:
            fact[1] = n
        if tag == "table":
            open_tables.pop()
        elif top is not None and tag == "thead":
            top[2] -= 1
        elif top is not None and tag == "tr":
            top[1] = saved

    visit(root)
    return "".join(parts), [[(head, [tuple(c) for c in cells]) for head, cells in rows]
                            for rows in tables], facts


class _Where:
    """Rule 11's offsets: where characters of the content (text_content()) land in the text.
    A text character comes from one content character: a collapsed space from the first of its
    run, any other character from itself; the "\\n" joining two lines from none."""

    def __init__(self, content: str, text: str):
        self.content, self.text = content, text
        self.raw: list[int] = []      # each content line's start
        self.at: list[int] = []       # its text line's start in the text, -1 when dropped
        self.lead: list[int] = []     # characters strip() took from the collapsed line's start
        self.size: list[int] = []     # its text line's length
        self.runs: dict[int, tuple[list[int], list[int], list[int]]] = {}
        raw = at = 0
        first = True
        for line in content.split("\n"):
            collapsed = _SPACES.sub(" ", line)
            kept = collapsed.strip()
            self.raw.append(raw)
            if kept:
                if not first:
                    at += 1  # the "\n" joining it to the line before
                first = False
                self.at.append(at)
                self.lead.append(len(collapsed) - len(collapsed.lstrip()))
                self.size.append(len(kept))
                at += len(kept)
            else:
                self.at.append(-1)
                self.lead.append(0)
                self.size.append(0)
            raw += len(line) + 1
        # the next kept line's start from each line on, the previous kept line's end before it
        self.next = [len(text)] * (len(self.raw) + 1)
        for i in range(len(self.raw) - 1, -1, -1):
            self.next[i] = self.at[i] if self.at[i] >= 0 else self.next[i + 1]
        self.prev = [0] * len(self.raw)
        end = 0
        for i in range(len(self.raw)):
            self.prev[i] = end
            if self.at[i] >= 0:
                end = self.at[i] + self.size[i]

    def _collapsed(self, i: int, r: int) -> int:
        """Characters of line i's collapsed form that come from its first r characters."""
        if i not in self.runs:
            line = self.content[self.raw[i]:self.raw[i + 1] - 1 if i + 1 < len(self.raw)
                                else len(self.content)]
            starts, ends, before = [], [], [0]
            for m in _SPACES.finditer(line):
                starts.append(m.start())
                ends.append(m.end())
                before.append(before[-1] + m.end() - m.start())
            self.runs[i] = (starts, ends, before)
        starts, ends, before = self.runs[i]
        k = bisect_left(starts, r)  # runs starting before r
        in_runs = before[k] - (max(0, ends[k - 1] - r) if k else 0)
        return r - in_runs + k

    def first(self, p: int) -> int:
        """The text index of the first character that comes from content position p or later
        (len(text) when none)."""
        i = bisect_right(self.raw, p) - 1
        if self.at[i] >= 0:
            c = self._collapsed(i, p - self.raw[i]) - self.lead[i]
            if c < self.size[i]:
                return self.at[i] + max(c, 0)
        return self.next[i + 1]

    def end(self, q: int) -> int:
        """One past the text index of the last character that comes from before content
        position q (0 when none)."""
        i = bisect_right(self.raw, q) - 1
        if self.at[i] >= 0:
            c = min(self._collapsed(i, q - self.raw[i]) - self.lead[i], self.size[i])
            if c > 0:
                return self.at[i] + c
        return self.prev[i]


@dataclass
class _Heading:
    start: int
    part: str | None   # Part heading: its numeral; Item heading: unused until the body pass
    item: str | None   # None for a Part heading
    title: str
    inline_title: str = ""  # text after the item number on the heading's own line
    key: str = ""
    span: int = 0
    title_part: str | None = None  # rule 9 title heading: the Part its title belongs to
    xref: bool = False  # Part heading followed by ",": "Part I, Item 2" (rule 9 ignores it)
    sentence: bool = False  # rule 20: a Part line that reads as a sentence
    title_end: int = 0  # rule 10: where the title's line ends (its "\n", or the text's end)
    sub: bool = False  # rule 12a: an item number followed by ".<letter>" ("Item 3.D")
    cross: bool = False  # rule 24: a sentence wrapped onto a line starting "Item"


def find_sections(text: str, form: str) -> list[Section]:
    if form.startswith(("6-K", "40-F")):
        return [_whole(text, form)]  # rule 13
    headings = list(_headings(text))
    dropped: list[int] = []  # rule 22's headings' starts: they still end rule 5's spans
    if form.startswith(("10-K", "10-Q", "20-F")) and any(
            h.item is not None and "." not in h.item for h in headings):
        dropped = [h.start for h in headings if h.item is not None and "." in h.item]
        headings = [h for h in headings if h.item is None or "." not in h.item]  # rule 22
    if form.startswith(("10-K", "10-Q")):
        headings = [_lettered(text, h, form) for h in headings]  # rule 23
        headings = [h for h in headings if not h.sentence]  # rule 20
        for i, h in enumerate(headings):  # rule 24: no heading of the body (rule 4)
            h.cross = _xref_item(text, h, form, headings[i - 1] if i else None)
        for h, nxt in zip(headings, headings[1:], strict=False):
            # rule 24: its Part line ("Refer to" / "Part II," / "Item 5,"; "Part" / "II," too)
            m = _HEADING.match(text, h.start) if h.xref and nxt.cross else None
            if m is not None and m.end() + 1 == nxt.start:
                h.cross = True
    if form.startswith("8-K"):
        headings = [h for h in headings if not _xref_8k(h)]  # rule 19
    if form.startswith(("10-K", "10-Q")):
        read = any(h.item is not None for h in headings)
        unread = _unread_headings(text, form, read)  # rule 18
        if unread:
            headings = sorted(headings + unread, key=lambda h: h.start)
    if form.startswith("10-K"):
        headings = _without_statements_item_1(headings)  # rule 17
    if form.startswith(("10-K", "10-Q")) and _contents_end(headings, form) == 0:
        items = [_lettered(text, h, form)  # rule 21's items, read by rule 23 too
                 for h in _part_line_items(text, headings)]
        if items:
            headings = sorted(headings + items, key=lambda h: h.start)
    if form.startswith("20-F"):
        headings = [h for h in headings if not _sub_item_20f(h)]  # rule 12a
        if all(h.item is None for h in headings):
            return [_whole(text, form)]  # rule 12c
    if form.startswith("8-K") and all(h.item is None for h in headings):
        items = [h for h in _items_8k(text) if not _xref_8k(h)]  # rules 16, 19
        if items:
            headings = sorted(headings + items, key=lambda h: h.start)
    if form.startswith(("10-K", "10-Q")) and all(h.item is None for h in headings):
        titles = list(_title_headings(text, form))  # rule 9
        if titles:
            merged = sorted([h for h in headings if not h.xref] + titles, key=lambda h: h.start)
            body = _body(merged, form)
            if any(h.item is not None for h in body):
                return _sections(text, body, form, dropped)
    start = _contents_end(headings, form)
    cuts = [h.start for h in headings if h.cross]  # rule 5: they still end a heading's span
    body = _body(headings, form, start, text, dropped, cuts)
    if start == 0 and cuts and (first := _repeat(headings, form, True)):
        body = _titled_body(body, form, headings[first].start)  # rule 3: no contents (rule 24)
    if form.startswith(("10-K", "10-Q")):
        body = _contents_items(text, headings, start, body, form)  # rule 15
    # rule 7: the contents, to the body's start or a rule 24 heading before it
    contents = (headings[0].start, next((h.start for h in headings[:start] if h.cross),
                                        headings[start].start)) if start else None
    return _sections(text, body, form, dropped, contents, cuts)


def _contents_items(text: str, headings: list[_Heading], start: int,
                    body: list[_Heading], form: str) -> list[_Heading]:
    """Rule 15: Part I items 1 and 2 the body has no heading for, placed by their entries in the
    table of contents, else item 1 by the body's Part I heading and an item without entries by
    its title; a 10-K's item 1 by the body's Part I heading only."""
    if start == 0 or not any(h.item is not None for h in body):
        return body
    ten_k = form.startswith("10-K")
    keys = {h.key for h in body if h.item is not None}
    missing = [n for n in (("1",) if ten_k else ("1", "2")) if _key(form, "I", n) not in keys]
    if not missing:
        return body
    contents = headings[:start]
    parts, part = [], None  # each contents heading's Part, as rule 3 tracks it
    for h in contents:
        if h.item is None:
            part = h.part
        parts.append(part)
    items = [i for i, h in enumerate(contents) if h.item is not None and not h.cross]  # rule 24
    if not items:
        return body
    last = items[-1]  # a Part heading after the contents' last Item heading is the body's
    gap = contents[last].title_end
    if gap >= body[0].start:
        return body
    added: list[_Heading] = []
    for n in missing:
        i = next((i for i, h in enumerate(contents)
                  if h.item == n and parts[i] in (None, "I")), None)
        if i is None:
            continue
        toc = contents[i]
        entries = [] if ten_k else _entries(
            text, toc.title_end, contents[i + 1].start if i + 1 < start else gap)
        taken = {h.start for h in added}
        at = _entry_line(text, gap, body[0].start, entries, taken)
        if at is None and n == "1":  # the body's Part I heading over its statements (Arrow's)
            at = next((h.start for h in contents[last + 1:]
                       if h.item is None and h.part == "I" and not h.xref), None)
        if at is None and not entries and not ten_k:  # its title as its entry (Arrow's MD&A)
            title = _title_core(toc.title).translate(_FOLD)
            at = _entry_line(text, gap, body[0].start, [title] if title else [], taken)
        if at is not None:
            added.append(replace(toc, start=at, part="I", key=_key(form, "I", n), span=0))
    return sorted(body + added, key=lambda h: h.start) if added else body


def _line_end(text: str, p: int) -> int:
    nl = text.find("\n", p)
    return len(text) if nl == -1 else nl


def _lines_after(text: str, p: int, stop: int):
    """Rule 15: (start, line) for each line that starts after p and before stop."""
    q = p + 1
    while q < stop:
        end = _line_end(text, q)
        yield q, text[q:end]
        q = end + 1


def _entries(text: str, title_end: int, stop: int) -> list[str]:
    """Rule 15: a contents heading's entries, as rule 9 cores, folded."""
    out = []
    for _, line in _lines_after(text, title_end, stop):
        core = _title_core(line).translate(_FOLD)
        if all(c in "0123456789 " for c in line) or core == "page":
            continue
        out.append(core)
    return out


def _entry_line(text: str, gap: int, stop: int, entries: list[str],
                taken: set[int]) -> int | None:
    """Rule 15: where the first gap line that matches an entry starts."""
    if not entries:
        return None
    exact = set(entries)
    for at, line in _lines_after(text, gap, stop):
        if len(line) > 120 or at in taken:
            continue
        core = _title_core(line).translate(_FOLD)
        if core and (core in exact or len(core.split()) >= 2
                     and any(e.startswith(core + " ") for e in entries)):
            return at
    return None


def _sections(text: str, body: list[_Heading], form: str, dropped: list[int],
              contents: tuple[int, int] | None = None, cuts: list[int] | None = None
              ) -> list[Section]:
    """Rules 5-7 on the body's headings (dropped: the starts of the headings rule 22 dropped;
    contents: where rule 3's table of contents runs, rule 7)."""
    if not body:
        raise ValueError("no Part or Item headings")
    kept = sorted(_best(text, body, form, dropped, cuts or []).values(), key=lambda h: h.start)
    part_starts = [h.start for h in body if h.item is None]
    sections = []
    for i, h in enumerate(kept):
        end = kept[i + 1].start if i + 1 < len(kept) else len(text)
        end = min([end] + [p for p in part_starts if h.start < p < end])
        sections.append(Section(h.key, h.part, h.item, _title(h, text, form),
                                text[h.start:end].strip(), h.start, end))
    if form.startswith("10-K"):
        # rule 7: a section that ends Item 7's text, its heading titled for its item and itself a
        # reference (under 2,000 characters) or no MD&A
        stops = [_titled(h.title.lstrip("|/ "), h.item or "", TITLES_10K)
                 and (len(s.text) < _REFERENCE or _MDNA_WORDS not in s.text.lower())
                 for h, s in zip(kept, sections, strict=True)]
        sections = [_mdna_by_reference(text, sections, i, stops, contents) if s.key == "7" else s
                    for i, s in enumerate(sections)]
    if form.startswith("20-F"):
        sections = _risk_factors_3d(text, sections, form)
    return sections


def _best(text: str, body: list[_Heading], form: str, dropped: list[int],
          cuts: list[int]) -> dict[str, _Heading]:
    """Rule 5: for each key the heading with the longest span (`cuts`: rule 24's headings,
    which end any heading's span)."""
    titles = (TITLES_10Q if form.startswith("10-Q") else TITLES_10K
              if form.startswith("10-K") else None)
    for h, nxt in zip(body, body[1:] + [None], strict=True):
        h.span = (nxt.start if nxt else len(text)) - h.start
        i = bisect_right(dropped, h.start)  # rule 5: the first heading rule 22 dropped after h
        if (titles is not None and h.item is not None and i < len(dropped)
                and dropped[i] < h.start + h.span
                and not _titled(h.title.lstrip("|/ "), h.item, titles)):
            h.span = dropped[i] - h.start
        i = bisect_right(cuts, h.start)  # rule 5: the first rule 24 heading after h
        if i < len(cuts) and cuts[i] < h.start + h.span:
            h.span = cuts[i] - h.start
    best: dict[str, _Heading] = {}
    for h in body:
        if h.item is not None and (h.key not in best or h.span > best[h.key].span):
            best[h.key] = h
    return best


def _starts_folded(t: str, word: str) -> bool:
    """Whether t starts with word (lower-case ASCII), ASCII letters compared case-insensitively."""
    head = t[:len(word)]
    return head.isascii() and head.lower() == word


def _statements_title(title: str) -> bool:
    """Rule 17: a title that is the financial statements'."""
    i = 0
    while i < len(title) and not (title[i].isascii() and title[i].isalnum()):
        i += 1
    t = title[i:]
    while True:
        word = next((w for w in ("consolidated ", "condensed ", "interim ")
                     if _starts_folded(t, w)), None)
        if word is None:
            return _starts_folded(t, "financial statements")
        t = t[len(word):]


def _without_statements_item_1(headings: list[_Heading]) -> list[_Heading]:
    """Rule 17: rule 2's headings without a 10-K's Item 1 titled as the financial statements, or a
    Part I heading right before one, at most 50 characters before it or after a Part IV heading."""
    drop, part_iv = set(), False
    for i, h in enumerate(headings):
        if h.item is None and h.part == "IV" and not h.xref:
            part_iv = True
        if h.item == "1" and _statements_title(h.title):
            drop.add(i)
            before = headings[i - 1] if i > 0 else None
            if (before is not None and before.item is None and before.part == "I"
                    and (h.start - before.start <= 50 or part_iv)):
                drop.add(i - 1)
    return [h for i, h in enumerate(headings) if i not in drop]


def _sub_item_20f(h: _Heading) -> bool:
    """Rule 12a."""
    if h.item is None:
        return False
    return h.sub or not (h.item[-1].isdecimal() or h.item in _LETTERED_20F)


def _whole(text: str, form: str) -> Section:
    """Rule 13."""
    if not text:
        raise ValueError("document has no text")
    key = form.split("/", 1)[0]
    return Section(key, None, key, f"Form {key}", text, 0, len(text))


def _risk_factors_3d(text: str, sections: list[Section], form: str) -> list[Section]:
    """Rule 12b."""
    at = next((i for i, s in enumerate(sections) if s.key == "3"), None)
    if at is None:
        return sections
    item3 = sections[at]
    first = text.find("\n", item3.char_start)
    p = first + 1 if first != -1 else item3.char_end
    while p < item3.char_end:
        nl = text.find("\n", p)
        line = text[p:nl if nl != -1 else len(text)]
        heading = _heading_3d(text, p, line, item3.char_end)
        if heading is not None:
            h = _Heading(p, item3.part, "3.D", heading, title_end=p + len(line))
            risk = Section("3.D", item3.part, "3.D", _title(h, text, form),
                           text[p:item3.char_end].strip(), p, item3.char_end)
            item3 = replace(item3, text=text[item3.char_start:p].strip(), char_end=p)
            return sections[:at] + [item3, risk] + sections[at + 1:]
        p += len(line) + 1
    return sections


def _heading_3d(text: str, p: int, line: str, end: int) -> str | None:
    """Rule 12b: the 3.D heading whose first line is the line at p: the line, or it joined with
    the next one, two or three short lines before `end`."""
    if _is_3d_heading(line):
        return line
    if len(line) > _JOINED_3D:
        return None
    joined, q = line, p + len(line) + 1
    for _ in range(3):
        if q >= end:
            return None
        nl = text.find("\n", q)
        nxt = text[q:nl if nl != -1 else len(text)]
        if len(nxt) > _JOINED_3D or q + len(nxt) > end:
            return None
        joined, q = joined + " " + nxt, q + len(nxt) + 1
        if _is_3d_heading(joined):
            return None if _is_3d_heading(nxt) else joined
    return None


def _is_3d_heading(line: str) -> bool:
    """Rule 12b: "D. Risk Factors", "3.D RISK FACTORS", "Item 3.D. Risk factors", "Risk Factors"."""
    if len(line) > 120:
        return False
    core = _title_core(line).translate(_FOLD)
    if not core.endswith("risk factors"):
        return False
    head = core[:-len("risk factors")]
    if not head:
        return True
    i = len(head)
    while i and (head[i - 1] in _SEPARATORS or head[i - 1].isspace()):
        i -= 1  # 12: an en or em space too ("Item 3.D.\u2002Risk Factors")
    if i == len(head) and line[i - 1:i + 1] != "DR":
        return False  # run in only as "DR" (12: "Item 3.DRisk Factors"), never "dRisk", "(D)RISK"
    return "".join(head[:i].split()) in _RISK_PREFIXES


def _mdna_by_reference(text: str, sections: list[Section], i: int, stops: list[bool],
                       contents: tuple[int, int] | None) -> Section:
    """Rule 7 on section `i`, Item 7 (`stops`: whether each section ends Item 7's text;
    `contents`: from rule 3's first heading to its body's, when it found contents)."""
    item7 = sections[i]
    if len(item7.text) >= _REFERENCE or _MDNA_WORDS not in item7.text.lower():
        return item7
    ends = [m.start() for m in _MDNA_END.finditer(text)]
    stretches: dict[int, list[int]] = {}  # closing end line (or len(text)) -> MD&A lines
    for m in _MDNA.finditer(text):
        if len(m.group(0)) > 120:
            continue
        close = next((e for e in ends if e > m.start()), len(text))
        stretches.setdefault(close, []).append(m.start())
    if not stretches:
        return item7
    close, lines = max(stretches.items(), key=lambda kv: (len(kv[1]), -kv[0]))
    if len(lines) < _MDNA_LINES:
        return item7
    start, end = lines[0], close
    # 12: with a line of the table of contents in the stretch, Item 7 starts at the first line
    # outside it from Item 7's start on (a line before is another item's cross-reference), from
    # its end on when stopped (its own lines are its reference; its MD&A is elsewhere); none:
    # Item 7 stays its own. At its own start while its text goes on past its end (no stop starts
    # right there: Lifetime Brands' MD&A under a cross-reference "Item 7A"), and with its own line
    # the only one, from its start to the first stop after it (AmBase's, Southern's MD&A). Under
    # 2,000 characters it is no MD&A (FedEx's financial section's contents): Item 7 stays its own
    outside = [p for p in lines if not (contents and contents[0] <= p < contents[1])]
    if len(outside) < len(lines):
        stopped = (i + 1 < len(sections) and sections[i + 1].char_start == item7.char_end
                   and stops[i + 1])
        outside = [p for p in outside if p >= (item7.char_end if stopped else item7.char_start)]
        if not outside:
            return item7
        start = outside[0]
        if start >= item7.char_end and not stopped:
            start = item7.char_start
        elif len(outside) == 1 and start < item7.char_end:
            start = item7.char_start
            end = min([close] + [s.char_start for j, s in enumerate(sections)
                                 if j > i and stops[j] and s.char_start >= item7.char_end])
        if len(text[start:end].strip()) < _REFERENCE:
            return item7
    return Section(item7.key, item7.part, item7.item, item7.title, text[start:end].strip(),
                   start, end)


def exhibit_section(exhibit_type: str, description: str | None, raw: bytes) -> Section:
    """Rule 8 (and rule 11's tables)."""
    text, tables = extract(raw)
    item = exhibit_type.removeprefix("EX-")
    section = Section(exhibit_type, None, item, description or f"Exhibit {item}", text, 0,
                      len(text))
    return _with_tables(section, tables)


def _headings(text: str):
    for m in _HEADING.finditer(text):
        if m.group("part"):
            yield _Heading(m.start(), m.group("part").upper(), None, "",
                           xref=m.group("rest").startswith(","),
                           sentence=_sentence(m.group("rest")))
            continue
        sub = "." not in m.group("item") and _SUB_ITEM.match(text, m.end("item")) is not None
        yield _item_heading(text, m, sub)


# rule 20: "this" or "our", a word of its own (ASCII letters and digits only)
_SENTENCE_WORD = re.compile(r"(?<![A-Za-z0-9])(?:this|our)(?![A-Za-z0-9])", re.I | re.A)
_OF = re.compile(r"of(?![A-Za-z0-9])")


def _sentence(rest: str) -> bool:
    """Rule 20: a Part line's text after its numeral reads as a sentence."""
    return (_OF.match(rest) is not None or any(q in rest for q in '“”"')
            or _SENTENCE_WORD.search(rest) is not None)


# rule 23: an item number followed by a letter mark, "(a)", " (B)" or ".A", then the text's end,
# whitespace or one of ".:|"
_LETTERED_HEADING = re.compile(
    r"item\s+(?P<item>\d{1,2})(?: ?\((?P<a>(?-i:[A-Za-z]))\)|\.(?P<b>(?-i:[A-Za-z])))"
    r"(?=[.:|\s]|\Z)[ .:\-–—]*(?P<rest>.*)$",
    re.IGNORECASE | re.MULTILINE,
)
# rule 23: the lettered items of a 10-K and a 10-Q
_LETTERED_ITEMS = {"10-K": frozenset({"1A", "1B", "1C", "4A", "7A", "9A", "9B", "9C"}),
                   "10-Q": frozenset({"1A"})}


def _lettered(text: str, h: _Heading, form: str) -> _Heading:
    """Rule 23: "Item 1(a).", "ITEM 1 (B).", "Item 1.A." as the form's lettered item."""
    if h.item is None or not h.item.isdecimal():
        return h
    m = _LETTERED_HEADING.match(text, h.start)
    if m is None:
        return h
    item = h.item + (m.group("a") or m.group("b")).upper()
    if item not in _LETTERED_ITEMS[form[:4]]:
        return h
    lettered = replace(_item_heading(text, m, h.sub), item=item)
    titles = TITLES_10Q if form.startswith("10-Q") else TITLES_10K
    title = lettered.title.lstrip("|")  # "Item 1(a) | Risk Factors"
    words = _title_words(title.strip())
    if not (_titled(title, item, titles)  # "Item 1(b) Financial Information..." stays 1
            or item == "4A" and words[:1] in (["executive"], ["information"])):
        return h
    return lettered


# rule 18a: "item", whitespace, one or two digits, an ASCII letter: rule 2's \b fails there
_RUN_ON = re.compile(r"^item\s+(?P<num>\d{1,2})(?P<rest>(?-i:[A-Za-z]).*)$",
                     re.IGNORECASE | re.MULTILINE)
# rule 18b: combined items, "Items 1 and 2. Business and Properties", "Items 1. and 2. Business"
_COMBINED = re.compile(
    r"^items\s+(?P<item>\d{1,2}[a-z]?)[.:]?\s*(?:,|and|&)\s*\d{1,2}[a-z]?\b[ .:\-–—]*"
    r"(?P<rest>.*)$",
    re.IGNORECASE | re.MULTILINE,
)
# rule 18c: Item 1 written otherwise: "ITEM I. BUSINESS", "ITEM l.", "ITEM1.", "ITEM. 1",
# "ITEM - 1."
_ITEM_ONE = re.compile(
    r"^items?[\s.:\-–—]*(?P<item>(?-i:[1Iil]))(?!(?-i:[A-Za-z0-9]))[ .:\-–—]*(?P<rest>.*)$",
    re.IGNORECASE | re.MULTILINE,
)
# rule 18c: another item number after a comma in the rest of the line
_ITEM_LISTED = re.compile(r",\s*[0-9]{1,2}[A-Za-z]?\.")


# rule 21: an Item heading after a Part heading's numeral, on its line
_PART_ITEM = re.compile(
    r"item\s+(?P<item>\d{1,2}\.\d{2}(?!\d)|\d{1,2}[a-z]?\b)[ .:\-–—]*(?P<rest>.*)$",
    re.IGNORECASE | re.MULTILINE,
)


def _part_line_items(text: str, headings: list[_Heading]) -> list[_Heading]:
    """Rule 21: "Part I. Item 1. Business" is Part I's heading and Item 1's."""
    out = []
    for h in headings:
        if h.item is not None or h.xref:
            continue
        m = _HEADING.match(text, h.start)
        i = _PART_ITEM.match(text, m.start("rest")) if m else None
        if i and "." not in i.group("item") and "A" <= i.group("rest")[:1] <= "Z":
            out.append(_item_heading(text, i, False))
    return out


def _titled(title: str, item: str, titles: dict[str, tuple[str, str]]) -> bool:
    """Rule 18: whether a title's first word is the first word of a rule 9 title of the item."""
    words = _title_words(title.strip())
    firsts = {t.split()[0] for t, (_, i) in titles.items() if i == item}
    if not words or not firsts:
        return False
    first = words[0].rstrip(".:")
    return first in firsts or first in ("reserved", "[reserved]")


def _unread_headings(text: str, form: str, read: bool) -> list[_Heading]:
    """Rule 18: Item headings rule 2 doesn't read ("ITEM 8FINANCIAL STATEMENTS", "Items 1 and 2.
    Business and Properties", "ITEM I. BUSINESS"), when titled as their item (`read`: rule 2's
    headings hold an Item heading)."""
    titles = TITLES_10Q if form.startswith("10-Q") else TITLES_10K
    out = []
    for m in _RUN_ON.finditer(text):
        if _HEADING.match(text, m.start()):
            continue  # rule 2's ("Item 1A Risk Factors")
        num, rest = m.group("num"), m.group("rest")
        for item, title in ((num + rest[0].upper(), rest[1:]), (num, rest)):
            if _titled(title, item, titles):
                title = title.strip()
                out.append(_Heading(m.start(), None, item, title[:200], title,
                                    title_end=m.end()))
                break
    for m in _COMBINED.finditer(text):
        h = _item_heading(text, m, False)
        if h.item is not None and _titled(h.title, h.item, titles):
            out.append(h)
    for m in _ITEM_ONE.finditer(text) if read or out else ():
        if _HEADING.match(text, m.start()):
            continue  # rule 2's ("Item 1. Business")
        if _ITEM_LISTED.search(m.group("rest")):
            continue  # a list of items ("Items 1. Legal Proceedings, 3. Defaults ...")
        h = replace(_item_heading(text, m, False), item="1")
        if _titled(h.title, "1", titles):
            out.append(h)
    return out


def _items_8k(text: str):
    """Rule 16: 8-K item headings without "Item " ("Item. 2.02", "Item2.02", "5.02. Departure")."""
    for m in _ITEM_8K.finditer(text):
        h = _item_heading(text, m, False)
        if m.group("word") or (m.end("item") < m.start("rest") or not m.group("rest")) \
                and h.title[:1].isascii() and h.title[:1].isalpha():
            yield h


# rule 19: combined items before the same-line text ("and Item 7.01. ", ", 3.01 and 5.03 "), then
# a label ("(f)")
_COMBINED_8K = re.compile(
    r"(?:(?:,|;|and|&)\s*(?:items?\s*[.:]?\s*)?\d{1,2}\.\d{2}(?!\d)[ .:\-–—]*)*", re.IGNORECASE)
_LABEL = re.compile(r"\([A-Za-z0-9]{1,3}\)")
# rule 19: the first word of each 8-K item's title (Form 8-K)
FIRST_WORDS_8K = {
    "1.01": "entry", "1.02": "termination", "1.03": "bankruptcy", "1.04": "mine",
    "1.05": "material", "2.01": "completion", "2.02": "results", "2.03": "creation",
    "2.04": "triggering", "2.05": "costs", "2.06": "material", "3.01": "notice",
    "3.02": "unregistered", "3.03": "material", "4.01": "changes", "4.02": "non",
    "5.01": "changes", "5.02": "departure", "5.03": "amendments", "5.04": "temporary",
    "5.05": "amendments", "5.06": "change", "5.07": "submission", "5.08": "shareholder",
    "6.01": "abs", "6.02": "change", "6.03": "change", "6.04": "failure", "6.05": "securities",
    "6.06": "static", "6.10": "alternative", "7.01": "regulation", "8.01": "other",
    "9.01": "financial",
}
_LETTERS = re.compile(r"[A-Za-z]+")


def _xref_8k(h: _Heading) -> bool:
    """Rule 19: an 8-K Item heading that is a sentence's cross-reference ("Item 7.01, including
    Exhibit 99.1, shall not be deemed", "Item 2.05 of this Current Report")."""
    if h.item is None:
        return False
    rest = h.inline_title
    combined = _COMBINED_8K.match(rest)  # always matches, maybe ""
    if combined:
        rest = rest[combined.end():]
    label = _LABEL.match(rest)
    if label:
        rest = rest[label.end():]
    rest = rest.lstrip(",;( ")
    if not "a" <= rest[:1] <= "z":
        return False
    word, title = _LETTERS.match(rest).group().lower(), FIRST_WORDS_8K.get(h.item)
    return title is None or word.removesuffix("s") != title.removesuffix("s")


# rule 24: what may come before a cross-reference's words: whitespace, separators, closing quotes,
# "and", "or", "Item(s)" (ASCII letters in any case), item numbers, labels ("(a)", "a.")
_XREF_SKIP = re.compile(
    r"(?:\s|[,;&.:\-–—”’]|(?:[Aa][Nn][Dd]|[Oo][Rr]|[Ii][Tt][Ee][Mm][Ss]?)(?![A-Za-z])"
    r"|[0-9]{1,2}[A-Za-z]?(?![A-Za-z0-9])|\([A-Za-z0-9]{1,3}\)|[A-Za-z][.)])*")
_ANSWERS = frozenset({"none", "not", "reserved"})  # rule 24: "Item 1B. none", "not applicable"
_MORE = 200  # rule 24: the characters after a line read for a sentence going on
_LAST_LETTERS = re.compile(r"[A-Za-z]+\Z")  # rule 24: the run of ASCII letters a line ends with


def _xref_item(text: str, h: _Heading, form: str, prev: _Heading | None = None) -> bool:
    """Rule 24: a 10-K's or 10-Q's Item heading that is a sentence wrapped onto a line starting
    "Item" ("Item 1A of this Report.", "Item 1 “Business” in this Report."; `prev`: the heading
    before it)."""
    if h.item is None:
        return False
    titles = TITLES_10Q if form.startswith("10-Q") else TITLES_10K
    rest, at = h.inline_title, h.title_end + 1  # `at`: where the text after the title's line starts
    if rest:
        nl = text.find("\n", at)
        nl = len(text) if nl == -1 else nl
        nxt, after = text[at:nl], nl + 1  # the next line, and where the text after it starts
    else:
        nxt, after = h.title, at  # rule 2's title: the next line
    skip = _XREF_SKIP.match(rest)
    read = rest[skip.end() if skip else 0:]
    if read:
        if _reads_on(read, _more(text, at), h.item, titles):
            return True  # 24-1
        if titles.get(_title_core(read).translate(_FOLD), ("", ""))[1] != h.item:
            return False  # a heading: 24-2 reads on only after the item's own whole title
    before = text[text.rfind("\n", 0, max(h.start - 1, 0)) + 1:max(h.start - 1, 0)]
    word = _LAST_LETTERS.search(before)
    word = word.group() if word else ""
    if not (before[-1:] == "," or word and (word.lower() == word or word == "See")):
        return False  # 24-2: the line before ends no sentence ("Table of Contents", "None")
    if prev is not None and _line_of(text, prev) + 1 == h.start and not (
            prev.xref if prev.item is None else prev.cross):
        return False  # 24-2: the line before is a heading's ("part" / "I – financial information")
    return _reads_on(nxt, _more(text, after), h.item, titles)  # 24-2: the next line goes on


def _line_of(text: str, h: _Heading) -> int:
    """Where a heading's line ends: a Part heading's rule 2 match, an Item heading's title line
    (rule 10's title_end)."""
    if h.item is None:
        m = _HEADING.match(text, h.start)
        return m.end() if m is not None else h.start
    return h.title_end


def _letters(s: str) -> str:
    """The run of ASCII letters `s` starts with."""
    m = _LETTERS.match(s)
    return m.group() if m else ""


def _more(text: str, at: int) -> str:
    """Rule 24: the text after a line, _MORE characters from `at`, each "\n" read as " "."""
    return text[at:at + _MORE].replace("\n", " ")


def _reads_on(read: str, more: str, item: str, titles: dict[str, tuple[str, str]]) -> bool:
    """Rule 24a-c: whether a line's text read after an Item number goes on as a sentence (`more`:
    the text after the line, where a quotation may close and the sentence go on)."""
    if "a" <= read[:1] <= "z":
        if read[1:2] in (".", ")"):
            return False  # a label ("a. Disclosure Controls", "a) General")
        word = _letters(read)
        if word.lower() != word:
            return False  # a name ("eBay", "theMaven"), no word of a sentence
        word = word.removesuffix("s")
        firsts = {_letters(t).removesuffix("s") for t in titles}  # 12: any item's (a misnumbered
        return word not in firsts and word not in _ANSWERS          # "Item 17. form 10-k summary")
    if read[:1] in _CLOSE_QUOTE:  # (b) a quoted title, then the sentence goes on
        quote = _CLOSE_QUOTE[read[0]]
        close = read.find(quote, 1)
        if close != -1:
            if read[close + 1:].lstrip(", ")[:1] == ";":
                return True  # 12: a list going on ("“Business”; (b) “Risk Factors”")
            tail = read[close + 1:].lstrip(",; ") or more.lstrip(",; ")
        else:
            tail = more[more.find(quote) + 1:].lstrip(",; ") if quote in more else ""
        return "a" <= tail[:1] <= "z"
    close = read.find("”")
    if close != -1 and "“" not in read[:close]:  # (c) it closes a quotation opened before
        tail = read[close + 1:]  # 12: anywhere on the line ("Item 1. Business” above.")
        if tail.lstrip(", ")[:1] == ";":
            return True
        tail = tail.lstrip(",; ") if tail.strip(",;. ") else more.lstrip(",; ")
        return "a" <= tail[:1] <= "z"
    return False


def _item_heading(text: str, m: re.Match, sub: bool) -> _Heading:
    """An Item heading's title: the rest of its line, else the next line (rule 2)."""
    inline = title = m.group("rest").strip()
    title_end = m.end()
    if not title:  # title on the next line, as in many tables of contents
        nxt = text.find("\n", m.end() + 1)
        title_end = nxt if nxt != -1 else len(text)
        title = text[m.end() + 1 : title_end].strip()
    return _Heading(m.start(), None, m.group("item").upper(), title[:200], inline,
                    title_end=title_end, sub=sub)


def _title_headings(text: str, form: str):
    """Rule 9: lines that are a standard item title."""
    titles = TITLES_10Q if form.startswith("10-Q") else TITLES_10K
    pos = 0
    for line in text.split("\n"):
        if len(line) <= 120 and (hit := titles.get(_title_core(line).translate(_FOLD))):
            yield _Heading(pos, None, hit[1], line, title_part=hit[0], title_end=pos + len(line))
        pos += len(line) + 1


# rule 10a: what a title may not start with (besides whitespace)
_TITLE_LEAD = frozenset(".,:;|-*·)\\”’‘…​‌‍‎‏﻿"
                        + "".join(map(chr, range(0x2010, 0x2016))))
_CLOSE_QUOTE = {'"': '"', "“": "”"}


def _title(h: _Heading, text: str, form: str) -> str:
    """Rule 10."""
    t, i = h.title, 0
    while i < len(t) and (t[i] in _TITLE_LEAD or t[i].isspace()):
        i += 1
    t = t[i:]
    if t[:1] in _CLOSE_QUOTE:
        close = t.find(_CLOSE_QUOTE[t[0]], 1)
        t = t[1:close].rstrip(", ") if close != -1 else t[1:]
    if t.endswith(("…", "..")):
        t = t.rstrip(".…").rstrip(" ")
    if form.startswith(("10-K", "10-Q", "20-F")) and h.item is not None:
        wanted = _wanted_titles(h, form)
        words, end = _title_words(t), h.title_end
        for _ in range(3):
            if not words or end >= len(text) or not any(
                    len(words) < len(w) and w[:len(words)] == words for w in wanted):
                break
            nxt = text.find("\n", end + 1)
            nxt = len(text) if nxt == -1 else nxt
            line = text[end + 1:nxt]
            more = _title_words(t + " " + line)
            if (not line or len(line) > 120 or len(more) <= len(words)
                    or not any(w[:len(more)] == more for w in wanted)):
                break
            t, words, end = t + " " + line, more, nxt
    return t[:200]


def _wanted_titles(h: _Heading, form: str) -> list[list[str]]:
    """Rule 10d: the words of the titles a wrapped title may be the start of."""
    if form.startswith("20-F"):
        return [title.split() for item, title in TITLES_20F if item == h.item]
    q = form.startswith("10-Q")
    return [title.split() for title, (part, item) in (TITLES_10Q if q else TITLES_10K).items()
            if item == h.item and (not q or part == h.part)]


def _title_words(title: str) -> list[str]:
    return _title_core(title).translate(_FOLD).split()


def _title_core(line: str) -> str:
    if line.endswith((".", ":")):
        line = line[:-1]
    if line.endswith(")"):
        i = line.rfind("(")
        if i != -1 and 1 <= len(line) - i - 2 <= 20 and ")" not in line[i + 1:-1]:
            line = line[:i].removesuffix(" ")
    return line


def _contents_end(headings: list[_Heading], form: str) -> int:
    """Rule 3: the index of the heading the body starts at (0: no table of contents)."""
    if form.startswith("8-K"):
        return 0  # an 8-K has none
    if any(h.cross for h in headings) and _repeat(headings, form, False) == 0:
        return 0  # rule 24: only a sentence on an Item line repeats a key (InnSuites)
    return _repeat(headings, form, True)


def _titled_body(body: list[_Heading], form: str, repeat: int) -> list[_Heading]:
    """Rule 3, 12: with no table of contents only because rule 24's headings alone repeat a key
    (`repeat`: where the first of them starts, version 11's body), an Item heading before it not
    titled for its key (rule 18's test, a 10-Q's by its Part) leaves the body when one after it is
    (InnSuites' "Item 7A" / "GENERAL" over its MD&A, before its "Item 7A. Quantitative and
    Qualitative Disclosures About Market Risk")."""
    titled = {h.key for h in body if h.item is not None and not h.cross and h.start >= repeat
              and _key_titled(h, form)}
    return [h for h in body if h.item is None or h.cross or h.start >= repeat
            or h.key not in titled or _key_titled(h, form)]


def _key_titled(h: _Heading, form: str) -> bool:
    """Rule 18's test of a heading's title for its key, a 10-Q's item of its Part (12: rules 3
    and 24; First BanCorp's Part I "ITEM 2. MANAGEMENT'S" read as II-2 is not)."""
    if form.startswith("10-Q"):
        part, _, item = h.key.partition("-")
        return _titled(h.title, item, _TITLES_10Q_PART.get(part, {}))
    return _titled(h.title, h.item or "", TITLES_10K)


def _repeat(headings: list[_Heading], form: str, cross: bool) -> int:
    """Rule 3's first repeat (`cross`: rule 24's headings count, as any other)."""
    seen, part, start, last = set(), None, 0, None
    ten_q, ten_k = form.startswith("10-Q"), form.startswith("10-K")
    crossed = False  # a Part heading of another Part than the last Item heading's since it
    first = None  # the first two Item headings' index and key, when they share it (a 10-K's)
    keys: list[str | None] = []  # each heading's key as read here (None: Part or skipped)
    for i, h in enumerate(headings):
        if h.item is None:
            if last is not None and not h.xref and h.part != _part_of_10k_item(form, last):
                crossed = True
            part = h.part
            keys.append(None)
            continue
        if h.title_part and part and part != h.title_part:
            keys.append(None)
            continue
        key = _key(form, h.title_part or part or ("I" if ten_q else None), h.item)
        if h.cross and not cross and key in seen:
            keys.append(None)
            continue  # rule 24: a sentence wrapped onto an Item line repeats no key
        keys.append(key)
        if key in seen and ten_k and key == last and not crossed:
            if len(seen) == 1 and first is None:
                first = (i, key)
        elif key in seen:
            start = first[0] if first is not None and key == first[1] else i
            before = keys[start - 1] if start > 0 else None
            if (ten_k or ten_q) and before in ("1", "I-1") and keys[start] != before \
                    and keys[:start].count(before) == 1:
                start -= 1  # the form's first item, unlisted in the contents
            if start > 0 and headings[start - 1].item is None \
                    and headings[start].start - headings[start - 1].start <= 50:
                start -= 1
            break
        seen.add(key)
        last = key
        crossed = False
    return start


def _body(headings: list[_Heading], form: str, start: int | None = None,
          text: str = "", dropped: list[int] | None = None,
          cuts: list[int] | None = None) -> list[_Heading]:
    """Headings after the table of contents (rule 3), with page headers dropped and keys
    assigned (rule 4); rule 24's headings left out where its rule says (`text`, `dropped`: rule
    5's spans)."""
    if start is None:
        start = _contents_end(headings, form)
    if not any(h.cross for h in headings[start:]):
        return _body_keys(headings, form, start, None)
    # rule 24: a sentence on an Item line leaves the body when a heading of the body titled for
    # its item has its key, or its key is none of the form's; and stays while rule 5 would then
    # keep for its key a heading not titled for it, or one of rule 24's
    titles = TITLES_10Q if form.startswith("10-Q") else TITLES_10K
    keys = {h.key for h in _body_keys(headings, form, start, None)
            if h.item is not None and _titled(h.title, h.item, titles)}
    asked: list[str] = []
    _body_keys(headings, form, start, set(), asked)
    form_keys = _FORM_KEYS[form[:4]]
    keys |= {k for k in asked if k not in form_keys}
    stay: set[int] = set()  # rule 24's headings kept as their text would be in no section
    while True:
        body = _body_keys(headings, form, start, keys, stay=stay)
        if not any(h.item is not None for h in body):
            return _body_keys(headings, form, start, set())  # none left: rule 24's all stay
        best = _best(text, body, form, dropped or [], cuts or [])
        orphans = _orphans(headings[start:], body, best) - stay
        if orphans:
            stay |= orphans
            continue
        bad = {k for k in keys if k in best and (best[k].cross or k in form_keys and (
            not _titled(best[k].title, best[k].item or "", titles)
            or not _key_titled(best[k], form) and any(  # 12: a 10-Q's item of another Part
                h.key == k and not h.cross and _key_titled(h, form) for h in body)))}
        if not bad:
            return body
        keys -= bad


def _orphans(headings: list[_Heading], body: list[_Heading],
             best: dict[str, _Heading]) -> set[int]:
    """Rule 24: the starts of rule 24's headings left out of `body` whose text would be in no
    section (rule 6: after a Part heading or none, the Item headings between not kept by rule 5)
    and whose key rule 5 keeps no heading for (kept, it would take that key from the heading)."""
    inside = {h.start for h in body}
    sections = {h.start for h in best.values()}
    open_, out = False, set()
    for h in headings:
        if h.start in inside:
            if h.item is None:
                open_ = False
            elif h.start in sections:
                open_ = True
        elif h.cross and h.item is not None and not open_ and h.key not in best:
            out.add(h.start)
    return out


def _body_keys(headings: list[_Heading], form: str, start: int, keys: set[str] | None,
               asked: list[str] | None = None, stay: set[int] | None = None) -> list[_Heading]:
    """Rule 4 from heading `start` on. Rule 24's headings: all left out (`keys` None), else those
    whose key is in `keys` (a Part line with its Item heading, by the key that heading has with
    the line read as no Part) and whose start is not in `stay`; `asked` collects the keys
    asked."""
    body: list[_Heading] = []
    part, current, implied = None, None, None
    ten_q = form.startswith("10-Q")
    titles = (TITLES_10Q if ten_q else TITLES_10K
              if form.startswith("10-K") else None)  # rule 4's running headers: these forms only
    kept: list[str] = []  # the folded same-line titles of the Item headings kept with current's key
    part_since = False  # a Part heading kept since the current heading: no running header tests
    keep = False  # rule 24: a Part line was kept, so is its Item heading
    for i in range(start, len(headings)):
        h = headings[i]
        if h.cross and keys is None:
            if h.item is not None:
                current = None  # rule 24: it still ends the item before for running headers
            continue  # rule 24
        if h.cross and keys is not None and h.item is None and i + 1 < len(headings):
            nxt = headings[i + 1]
            key = _key(form, nxt.title_part or part or ("I" if ten_q else None), nxt.item or "")
            if asked is not None:
                asked.append(key)
            if key in keys and _joins(body) and nxt.start not in (stay or ()):
                continue  # rule 24, with its Item heading
            keep = True
        if h.item is None:
            if part is None and h.part == implied:  # a page header naming the items' Part
                part = h.part
                continue
            if h.part == part or (h.xref and part
                                  and _PARTS.index(h.part) < _PARTS.index(part)):
                continue
            part = h.part
            body.append(h)
            part_since = True
            continue
        if h.title_part:
            if part and part != h.title_part:
                continue
            h.part = h.title_part
        else:
            h.part = part or ("I" if ten_q else None)
        h.key = _key(form, h.part, h.item)
        if h.cross and not keep and keys is not None:
            if asked is not None:
                asked.append(h.key)
            if h.key in keys and _joins(body) and h.start not in (stay or ()):
                current = None  # it still ends the item before for running headers
                continue  # rule 24 (its text joins the Item heading's before)
        keep = False
        if current and h.key == current.key and (
                h.inline_title in ("", current.inline_title)
                or titles is not None and not part_since
                and _running_header(h, current, kept, titles)):
            continue
        if h.cross:  # rule 24, kept: it opens no item, so no later heading repeats it
            body.append(h)
            continue
        if not current or h.key != current.key:
            kept = []
        kept.append(h.inline_title.translate(_FOLD))
        current = h
        part_since = False
        if part is None:
            implied = h.part or _part_of_10k_item(form, h.item)
        body.append(h)
    return body


def _joins(body: list[_Heading]) -> bool:
    """Rule 24: whether a heading left out after the body so far gives its text to an item: the
    last heading kept is an Item heading, not one of rule 24's (after a Part heading, or none, its
    text would be in no section: First BanCorp's "Part II" / "presents," before "Part II," /
    "Item 7, “Management’s ...” in the 2021 Annual Report", 121,326 characters of MD&A)."""
    return bool(body) and body[-1].item is not None and not body[-1].cross


# 12: a 10-Q's titles by Part (rule 18's test of a key)
_TITLES_10Q_PART = {p: {t: v for t, v in TITLES_10Q.items() if v[0] == p} for p in _PARTS}
# rule 24: the keys of a 10-K's and a 10-Q's items
_FORM_KEYS = {"10-K": frozenset(i for _, i in TITLES_10K.values()),
              "10-Q": frozenset(f"{p}-{i}" for p, i in TITLES_10Q.values())}
_PAGE_NUMBER = re.compile(r" [0-9]+")
_CONTINUED = (" (", " - ", " \u2013 ", " \u2014 ")


def _running_header(h: _Heading, current: _Heading, kept: list[str],
                    titles: dict[str, tuple[str, str]]) -> bool:
    """Rule 4: an Item heading with the current key that is a running page header of the item
    ("ITEM 7 | Executive Summary", "Item 7. MD&A - Results of Operations", "Risk Factors 12")."""
    if current.inline_title[:1] in ("|", "/"):
        return not _titled(h.title, h.item or "", titles)  # an Item heading's: never None
    if h.inline_title[:1] in ("|", "/"):
        return _titled(current.title, current.item or "", titles)
    folded = h.inline_title.translate(_FOLD)
    for base in kept:
        rest = folded[len(base):]
        if base and folded.startswith(base) and (
                any(rest.startswith(c) and len(rest) > len(c) for c in _CONTINUED)
                or _PAGE_NUMBER.fullmatch(rest)):
            return True
    return False


def _part_of_10k_item(form: str, item: str) -> str | None:
    """Rule 4: the Part a 10-K's item number belongs to (1-4 I, 5-9 II, 10-14 III, 15-16 IV)."""
    m = re.match(r"[0-9]+", item)
    if not form.startswith("10-K") or not m:
        return None
    n = int(m.group())
    return next((p for p, last in (("I", 4), ("II", 9), ("III", 14), ("IV", 16)) if n <= last),
                None) if n >= 1 else None


def parse(raw: bytes, form: str) -> list[Section]:
    return parse_document(raw, form)[0]


def parse_document(raw: bytes, form: str) -> tuple[list[Section], list[PrintedFact]]:
    """A primary document's sections (rules 1-13, 15, with rule 11's tables) and printed facts
    (rule 14)."""
    text, tables, facts = _extract(raw)
    sections = [_with_tables(s, tables) for s in find_sections(text, form)]
    return sections, [replace(f, section=_section_of(sections, f)) for f in facts]


def _section_of(sections: list[Section], fact: PrintedFact) -> str | None:
    """Rule 14c: the first section whose text holds the fact's characters."""
    return next((s.key for s in sections if s.char_start <= fact.char_start
                 and fact.char_end <= s.char_start + len(s.text)), None)


def _with_tables(section: Section, tables: list[Table]) -> Section:
    """Rule 11: the rows of each table that lie within the section's text, offsets into it."""
    lo, hi = section.char_start, section.char_start + len(section.text)
    out = []
    for t in tables:
        rows = [replace(r, start=r.start - lo, end=r.end - lo) for r in t.rows
                if r.start >= lo and r.end <= hi]
        if len(rows) >= 2:
            out.append(Table(min(r.start for r in rows),
                             max(r.end for r in rows), rows))
    return replace(section, tables=out)


def _key(form: str, part: str | None, item: str) -> str:
    # 10-Q item numbers restart in each Part; 10-K and 8-K item numbers are unique
    if form.startswith("10-Q"):
        return f"{part or '?'}-{item}"
    return item
