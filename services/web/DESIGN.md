# web: design notes

The per-screen detail behind [README.md](README.md): what each screen shows and why, the rules it follows
(most also in the docstrings named here), and the measurements. Long by design. When a screen changes,
change its section here in the same commit.

Contents: [Look (Seal)](#look-seal), [Shell and layout](#shell-and-layout), [Screens (hash
routes)](#screens-hash-routes), [Sign-in and access](#sign-in-and-access), [Company names](#company-names),
[Freshness and times](#freshness-and-times), [Home](#home), [Company page](#company-page), [Filing
reader](#filing-reader), [Search](#search), [Assistant](#assistant), [Saved work and
reports](#saved-work-and-reports), [Customizable views](#customizable-views), [Theses and
models](#theses-and-models), [Analysis](#analysis), [Filing alerts](#filing-alerts), [Finding a
company](#finding-a-company), [Chart builder](#chart-builder), [Compare](#compare), [API keys and Using the
API](#api-keys-and-using-the-api), [End-to-end flows](#end-to-end-flows), [Performance](#performance), [Deploy
window](#deploy-window).

## Look

**The build spec.** The design of record is `.interface-design/system.md` at the repo root (Noor's build spec,
2026-11-24): paper, ink and pencil; Archivo for the interface and every figure, Source Serif 4 only for the
filing's own words; one seal red for the tick and the logo, green and rust for a change's direction only,
yellow for inserted text only; hairlines and surface steps, one shadow (`--float`) on things that float. The
first batch (2026-11-25) rebuilt the foundations, the shell and the company page's header, Overview and
Statements; batches 2 and 3 (`ui-overhaul-2`) the rest, page by page.

- **Tokens** (`src/tokens.css`): both palettes (`--paper --sheet --well --ink --ink-2 --pencil --disabled --rule
  --rule-2 --seal --gain --loss --ins-bg --ins-line --bar --bar-edge --bar-latest`, `--float`, `--scrim`), the type
  steps (11 micro, 12 meta, 13 ui, 14 body, 16 section, 20 figure, 28 title, 48 hero; serif 15 quotes, 17 the
  reader), the spacing scale (4 8 12 16 24 32 40 48 64), radius (3 controls, 4 a segmented track, 6
  popovers), the 32px control (40 on a coarse pointer) and the motion tokens. The older names (`--page --sheet-2
  --ink-3 --red --action --panel --text --accent`...) are aliases of these. `tokens.test.ts` checks every text
  token on paper, sheet and well (≥ 4.5), outlines and bar edges (≥ 3), the primary button, inserted text and
  the chart series in both themes, and that the system's dark equals choosing Dark.
- **Type**: `body` is Archivo 14/22 with `tabular-nums lining-nums`; nothing under 11px and no fractional
  sizes. Codes (tickers, forms, CIK, key caps) are Archivo at 82% width, 600 (`.code`). Fonts are pinned
  `@fontsource-variable` packages imported in `main.tsx` (Archivo with its width axis, upright and italic;
  Source Serif 4 with its optical sizes), bundled, because the CSP allows fonts only from this origin.
- **Marks** (`components/Mark.tsx`, spec §5): ✓ in seal red, agrees to the filing; Σ added up; *d* derived (the
  figure italic too); no mark for a ratio or difference. A mark always comes from what the API says of the
  figure: a key stat's from `data.ts` `statMark` (the same facts as `howFiled`), a `/financials` figure's from
  `value_source`, a statement cell's from `Tables.tsx` `cellMark` (a `derived:` tag or a split-adjusted
  per-share figure reads as derived). `components/Seal.tsx` draws the logo disk and the tick once
  (`SealSprite`); `SealLink` (screens not yet on source cards) is a tick that opens the filing. Tables put no
  marks in cells: each column names its filing in its header. A foreign filer's quarter read from its 6-K
  results release's table (Query API migration 165: the citation's `release`) has no mark, since the API
  says of no such figure that it agrees to the filing: its card says "from the press release" in the
  mark's place, names the table and row, and opens the 6-K at the release (`company/sources.ts`
  `releaseCard`; the statements', recap's, footing's and bars' cards alike).
- **Source card** (`components/SourceCard.tsx`): a figure is a button (or a ledger cell) that opens a non-modal
  `role=dialog` card, 368px: what and which period, the figure as Tributary holds it (`format.ts` `exactAmount`:
  "$96,221 million", never rounded), its mark in words, how it is made, its filing and where in it, and the
  filing in the reader and on EDGAR. One card at a time; a standalone figure opens on hover after 200ms on a
  fine pointer (at once within 400ms of another closing), a table cell only on a click, Enter or Space; opened
  by keyboard the focus goes into it and Escape returns it. The filing's own printed line is product work
  (spec §8: a cell-to-line lookup), so a card opens the filing at its statements instead.
- **Controls**: buttons are 32px (primary ink, one per header; secondary a sheet with a `rule-2` ring; quiet
  text); `components/Choices.tsx` is the segmented control (a `well` track, a `sheet` thumb that slides
  180ms); `components/Notice.tsx` is the one-line notice; menus and tooltips are sheets with `--float`, Radix
  Primitives pinned exact (DropdownMenu `modal={false}`: a modal one locks scrolling with an injected style the
  CSP refuses; no Dialog Overlay).
- **Ledgers** (`.led`, `.t.led`): a 1px ink rule under the header, no vertical rules, 32px rows (40 on a coarse
  pointer), totals in weight under an ink rule, the bottom line double-ruled, derived columns italic.
  `components/ledgerGrid.ts` is their keyboard: one tab stop per table, arrows between figures, Home/End the
  row's ends, Enter or Space opens the figure's card. The screener, watchlist and comps keep the row-based
  `tableNav.ts` until their pass.
- **Stylesheets**: `tokens.css`, then `styles.css` (the older screens), `seal.css` (their Seal pieces),
  `ui.css` (the spec's shared components and the view-transition rules), `shell.css`, `company.css`, and
  `pages.css` (batches 2 and 3: what every other page shares, then each page's own).
- **Every other page** (batches 2 and 3, `pages.css`): a page header (28px title, the actions on its line,
  one primary), sections instead of cards (a `.card` is its title over a 1px ink rule on the page's ground),
  every `.t` table a ledger (12/500 headers over an ink rule, 32px rows, no vertical rules, a `sheet` hover,
  the name column on the page's left edge, a watched or selected row's 2px ink notch), fields filled `well`
  with a `rule-2` ring, and chips 32px with a `rule-2` outline (an applied one ink). A loading ledger is
  `States.tsx` `LedgerShape`: its real headers, blank `well` values, a slow pulse after a second.
- **Companies**: the filters are one row of equal 32px chips (name or ticker, Sector, Industry, SIC industry,
  Revenue, Growth ≥, Op mgn ≥, Exchange, Filer, FYE; an applied one has an ink outline), folded behind
  "Filters" on a narrow page; the chosen sectors, industries, a SIC code and a data check are removable chips
  above the table. Over the table: the count, the filters in words, Only my plan and Group by (None |
  Sector). A blank is a dash and a reading letter (`cellLetter`, from the API's reading only: a not available
  or not computed, b none since a date, c an annual figure, k a bank), explained on one line under the
  table; n/m stays text. A row's Chart and Watch show on hover (always on a coarse pointer and when
  watching); a watched row has the ink notch. The industry column folds under the name below 1080px of
  table.
- **The other company tabs** (batch 2): Earnings' quarters, the Filings tab's forms and What changed's
  choices are segmented controls (`.seg`, the same look as `Choices`); the release's headline, outlook and
  notes are quoted in the serif (15/24) beside a 2px bar; a reconciliation is a collapsible section whose
  all-caps title is set in sentence case for display (`format.ts` `sentenceCase`: abbreviations such as
  GAAP kept, the filing's own title on hover). Peers' Why is short pencil tags (`Reason.short`: "named as a
  competitor · same industry · similar size"; business keywords and every reason whole on the cell's
  hover); the median is a total row under an ink rule. Data notes are rows ruled apart.
- **The assistant's insides** (batch 3): the question in 14/600 (no bubble), the answer in Archivo 14/22 with
  its figures 600, a quoted passage in the serif beside a bar, the sources and the machine check in the ink
  (never a gain's green), suggestions as chips, the quota an 11px pencil line (the meter is gone). `#/ask` is
  the same panel at the reader's width, a sheet with a hairline.
- **Front door** (batch 3): no card; the wordmark (the h1) at the head, the headline in Source Serif 56/60 (40
  on a phone), the lead, Try the demo (the primary, 40px) and Sign in with GitHub; the proof as one ledger
  row between rules (`proofFigures`, live from Data status), then What's in it and Not here, on purpose. The
  spec's specimen (a 10-Q's income-statement lines) isn't drawn: signed out there is no figure to read live,
  and a typed one would be a hard-coded figure.
- **Analysis** (batch 3): the project's header like a company's (a 12px crumb, no eyebrow; the steps marked
  done, Company page and the actions at its right), the step list a rail of 32px rows (the current step a
  sheet chip, a done one ticked in the ink), each step's head over an ink rule and its end one primary, "Next:
  …". Rename, Duplicate and Delete stay in the open on a workspace or project page (Workspaces.test: "in the
  open"), Delete in the ink, never red.
- **Empty states** show the table's shape: Portfolio's empty page is the holdings ledger's header and a dash
  row over its one line and Import from Fidelity.

Money negatives read in parentheses on every table (`format.ts` `paren`: display only; the CSV and the card
keep the sign, and F5's `outflow` stays the one place a sign is decided); a signed change takes a true minus
and is green or rust by direction, except a balance's (a change in debt is uncoloured). An amount has four
significant figures at most, and a row of amounts one unit (`moneyRow`). The spec's one unit per table
("USD billions" in the first header cell) is not built yet: it conflicts with the row rule and is a batch-2
decision; the Overview's footing and bars do use one unit (`ledgerUnit`).

Tags: colour says the form (10-K, 10-Q) or, on saved work, the kind; an expected filing has a dashed outline,
not a colour, so a colour never means "not filed yet". Bold marks new rows on Home only when some rows aren't,
and an 8-K's period of report reads as the event date it is (`format.ts` `periodPhrase`).

### The human pass

History, kept for its reasons (the Seal look these passes tuned was replaced by the build spec above; its rules on
controls, pages and words still hold where the spec doesn't say otherwise). The human pass (Riley's audit, test 6, branch `riley-fixes`): every select and date field is one styled
control, buttons one scale, a page's bar one row (secondary actions in a `components/MenuButton` menu),
confirmations toasts (`components/Toasts`, at the foot of the window with the delete undo notes), a new page
opens at its top. The screener fades the last screen's rows with a line saying a new one is running, moves
the industry under the company's name below 1240px of table (the SIC code is a hover-only filter link), gives
a sector's industries their own filter cell, and saves a screen under a short name into a folder of screens
(else a new "Screens"); arriving from another page with a different screen than the one open closes the open
one. Home's feed starts with the watchlist's filings (All in your plan a toggle), its watchlist has one Last
filing column with the period under the date, sortable headers, cards with labelled figures on a phone, and a
toast to undo a removal; the status strip's figures never wrap. The top bar's Theme is a menu of the three
(Light, Dark, System), a demo sandbox has End demo (top bar and the phone's menu), and signing out lands on
the site's own address; with the assistant open the bar drops who is signed in before the breadcrumb's
words. Settings shows only what the server has (no Connections or Email section to say they're off), its
alerts' rules behind a disclosure. A workspace's Duplicate opens the copy, Write a report asks first and says
what it costs, renaming hides the heading it replaces, and an analysis project is tagged "Analysis".
The company page names the extra listings ("and 8 other share classes or notes", tickers on hover) and keeps
the SIC code in the industry's hover; each ratio's label says how it is worked out (ROE: twelve months' net
income over the average of equity now and a year earlier); a gross margin blank says why (no gross profit or
cost of revenue, or a warehouse club, variety store or telecom, 039's rule in words); the Fiscal / Calendar
switch says it only renames the columns for one company; on a phone the statement's switches are one
scrolling row. The Filings tab's Insider filter shows the transactions table in place of the index (not two
lists of the same Form 4s), dates have Clear, and insiders read given name first ("Jen Hsun Huang",
`insiders.ts` `personName`; the filing's form in the hover). The front door has one left edge, a 1px rule,
an odd last figure across the row, and figures in a reader's words; Data status says what a finding means
for what you see before how the checks work, and its cards keep their own height; What Tributary covers
stacks its three lists with their items side by side; the Ask page is wider with prose at a readable
measure, a cited filing a quiet mark rather than red monospace, and no pill repeating the title. The reader's
outline shows the item's number under its Part ("1A", not "II-1A") and no character counts (the size is
the hover), and its sticky section heading has a rule under it; Search says first when only recent filings
were searched, names sections ("Risk Factors") instead of their keys, offers Open the filing instead of the
accession number, and never doubles a phrase's quotes; Peers' shared terms appear once each, three at most;
Business paragraphs rejoin a sentence a line break cut.

### The design-QA pass (Marek's review, 2026-11-27, batch A)

Fixes by finding number (his `docs/test-people/reports/marek/review.md`); batch B (citations to the line,
the reader's filing tables, JPMorgan-style 10-Qs) is the parser's. The rules they leave:

- **Rows of stats** (Data status, Home's strip, the front door's proof): each cell's label, figure and note on
  rows shared across the row (CSS subgrid), so a wrapped label never drops its figure (25); each cell sits
  under the strip's clip by its rule and inset, so the first cell of a wrapped row starts on the edge (28).
- **Edges**: everything in `main` starts at the content edge: quiet buttons on a phone's page bar hang their
  padding out (43), a watched row's notch sits 8px out in the scroller's own inset (30), Peers' line, Data
  notes and the Revenue breakdowns have no side inset (29). A card list's items read from their top (26).
- **Controls**: 32px beside a 32px field (Home's Export CSV, What changed's Filter, Compare's Chart these: 31);
  a date range's two ends stay on one line (39); a label stays with its select (54); Mark done is one outline
  (53); a confirm's destructive answer is the ink filled (64); Earnings' release actions are a secondary and a
  quiet button (51); Customize Home's arrows sit by their label (59). An annual report's badge is outlined on
  the well, never filled ink (58).
- **Words**: placeholders take curly quotes and a search snippet's " ... " is "…" (49); a filing's contents keep
  their item numbers apart from the titles (21); a statement's column names its filing day as words beside
  the code (57); Peers quotes the Business section's distinctive words (22); a bank's quarter chart is "Net
  revenue by quarter" (63); exports carry the day in their name (60); a typed As of day that can't be shown
  says why (40).
- **Behaviour**: `/v1/allowance` is asked once per token per few seconds (`askAllowance`; a page load asked
  twice and drew a 429: 67); Back and Forward return to where a page was left (`scrollMemory.ts`, the place
  kept on the history entry: 68); code a person types or copies is in the system monospace (`--code`; figures
  and codes stay Archivo: 32).
- **Front door**: the specimen (§6) fills the first screen's right half, drawn with blank values (no figure it
  doesn't read live); `index.html` carries a description, Open Graph and Twitter tags and `public/og.png`
  (1200x630, made from the same drawing) for a shared link (69).

### The restraint pass (Riley's audit, test 10, findings 37-107)

History: the build spec now gives the seal red to the tick and the logo only, and a change its green or rust. Red is only the seal, the margin rubrics, red-letter days and the "may have changed" `*`: the Home badge,
the bell's count, watchlist new-filing dots, where-you-are rules (nav, tabs, steps, sort, saved screens),
disclosure triangles, red line states, crossed tags and severity tags are the ink or the ink's greys; a dark
table's column rules are a warm grey (`--col-rule`; the paper's stay the red hairline). Buttons are one
system: primary (ink filled), secondary (outline), quiet (text, underlined on hover, never a grey pill),
destructive (the error ink, after a rule in a menu). An empty state is one line and one action, how the
screen works behind `details.how-to-read` (Portfolio, Your data, Analysis, Alerts, a workspace). What just
happened is a toast: a save (and the workspace it made), CSV exports, alert ticks, a red line, End demo (at
the front door's foot too). The company tabs' own cards read as folios (rubric in the margin, no box; a CSS
rule on `.company-page > section.card`, the markup unchanged). Confidence and a computed figure's how open
on a tap or focus (`components/Why`, the ledger's focusable `dd`), not only a hover. The palette finds the
pages and saved screens by what they do; the sidebar links Using the API; g p is Portfolio, g n Analysis.
A phone's company header keeps only the listing, industry, year end, currency and confidence; its tabs are
one scrolling row; the user's own tables read as labelled cards under 560px.

## Shell and layout

Every screen sets the browser tab's title (`src/title.ts`: "Nvidia (NVDA) · Statements · Tributary"); with no
breadcrumb in the top bar the title, the page's heading and the rail's current item say where you are. A
page that fails to render shows "This page didn't load" with Reload and Home, keeping the shell
(`components/ErrorBoundary.tsx`). The app names an account the way a person knows it (`access.ts`
`accountName`).

The frame (spec §3): a 48px **top bar** across the window over a 232px **rail**, both on the paper and still on
every page change. The top bar (`components/TopBar.tsx`): the logo (Home), the search button (Ctrl/Cmd-K
opens the palette), the feed's freshness as a status point ("Newest filing listed 2 min ago", green in EDGAR's hours; it
opens a popover with the newest text parsed, the watchlist's values' time, who is signed in, the readable
count and Data status, in the freshness words: never "live"), Alerts with its count, the Assistant
(Ctrl/Cmd-J) and the account chip (a sandbox's "Demo sandbox · resets in 23 h" with End demo; a GitHub or
password account's name with Sign out; the named demo users' picker). The rail (`components/Sidebar.tsx`):
Home, Companies (its count), Compare, Charts, Analysis, Portfolio, Your data (Ask stays a g-key and a palette
entry); then **Watching** (code, name and "new" for a filing since the last visit, no figures: those are on
Home's watchlist), then Workspaces; its foot has Data status, API, Settings and Shortcuts, then What
Tributary covers and the credit. The theme moved to Settings (Display: Light, Dark or System; `theme.ts`), and
the palette's "toggle theme" stays. Three parts: the screens stay put, the lists scroll (on a phone they open
at the top), the foot is always whole.

Widths: at 1200px and up the rail sits beside the page and the 400px assistant panel pushes the page (the
page's room shrinks at once, frame 0, and the panel slides over it); from 768 to 1199 the rail is a 280px
drawer over a scrim behind Menu and the panel overlays the page (the account chip moves into the drawer's
foot); under 768 the search is an icon, the freshness point goes, and the panel is full screen. Pages lay out
by the room they have (`.main` is the `main` container): the Overview stacks its lead and side columns when
its content box is under 900px, so the open panel at 1440 collapses it as a narrow window does. Content has
32px sides (16 on a phone) and is at most 1144px wide. No page scrolls sideways; tables scroll inside
`components/TableScroll`, which opens a statement at its newest periods, moves its real header row under the
top bar through the CSSOM (`headerShift`), and blanks a column showing only in part; the frozen column's
header cell is sticky and opaque too, so a scrolled column's header never shows through the corner (Marek 17). The palette is 560px at
12vh over a scrim, never animated.

### Motion

`src/motion.ts` (spec §7). Motion says where you went, confirms the tool heard you, and hands loading over to
content; transform and opacity only, nothing over 280ms, exits faster than entrances, no ease-in, no spring.

- **Page changes** are same-document View Transitions: `route.ts` `useRoute` hands each hash change to
  `transition()`, which commits the new route with `flushSync` inside `document.startViewTransition`. The kind
  comes from depth (lists 1, a company 2, a filing 3), not history: forward slides the new content 12px from
  the right, back from the left, lateral only fades (old 90ms out, new 160ms in after 60ms). `topbar`, `rail`
  and `assist` are named and frozen; `page-head` is the company header (`.vt-head`) and `content` its tab panel
  or the page (`.vt-content`). On a tab change the header doesn't move and only the 2px tab indicator slides
  (180ms). A company's name travels (`entity-title`, 260ms) from the row that was clicked (`data-entity-name` in
  the screener and Home's watchlist) into the page's h1 (`data-entity-title`), only when both name the same
  company; back flies it home. The aborted promises are always caught. Without the API the same
  choreography runs on the Web Animations API (fade and slide, the title by FLIP).
- **Instant**: anything from the keyboard (an Enter on a link, a shortcut, the palette: `viaKeyboard`,
  `markKeyboard`), the palette itself, sorting and moving through a table, and the figures (a value swaps;
  bars appear at their value).
- **Popovers**: a source card or menu scales from 0.97 at its trigger with opacity (140ms in, 90ms out);
  instant by keyboard or within 400ms of another closing. A form that floats under its button (Save…,
  Columns, Save to workspace) is a popover too: the sheet, 6px corners and `--float`, and
  `components/useDismiss` closes it on Escape (the focus back on its button) or a press outside (Marek 5, 50). The assistant panel slides in 240ms and away 180ms
  (it stays mounted for its exit; `App` returns the focus to the Assistant button), instantly by Ctrl J; the
  rail drawer slides 240/180.
- **Loading**: the company page shows its own shape while its figures load (the header with the name the
  directory knows, the tabs, the Overview's section titles and row labels, a statement's row labels), each
  blank value a `well` block; after 1s the blanks pulse slowly; values fade in over 120ms in place (`.landed`).
  Nothing that has arrived moves when something else does (Marek 12, CLS 0.176 on a company page and 0.171
  on Home, now 0.021 and 0.011): the 8-Ks behind the results notice are asked beside the figures when the
  plan reads the company's filings (App's `readsFilingsHint`), and the page shows once the notice is known
  (or after 1.5s); Home's watchlist shape has as many two-line rows as the list had last time (a per-browser
  number, `tributary.watchlist.size`); "Signing in…" is a div (a paragraph's margin moved the page 14px).
  A tab opened for the first time keeps the old tab on screen until its own content is in, at most a second
  (`HeldPanels`: the new panel mounts hidden at the click), so a tab change never flashes its loading shape
  (Marek 35).
- **Reduced motion** (`html[data-motion="reduced"]`, from `prefers-reduced-motion`): nothing travels or
  overlaps; the old view goes at once and the new fades in 120ms; indicators jump; popovers and panels fade;
  no press scale or pulse.
- **Focus**: after a page change the h1 takes the focus (`tabindex=-1`, no ring) and `#route-announce` (a
  polite live region) says the page ("Nvidia (NVDA) · Statements"); a tab change keeps the focus.

### States and accessibility

Every data panel says what it is waiting for, fails in words with a retry (`api.ts` `failureReason`; "It
usually clears in a moment" only for a 5xx or no answer), and an empty state says what to do next. Focus is
a 2px ink ring with a 2px offset on every control; a hover tints at once and clears in 80ms on a fine pointer
only; a button presses to 0.97. `?` opens the shortcut sheet (`components/ShortcutSheet.tsx`, also from the
rail's foot). The screener, watchlist and comps rows are a roving tab stop (`components/tableNav.ts`); the
company page's ledgers are one tab stop each (`components/ledgerGrid.ts`).

Keyboard and targets (Marek 13, 14, 27, 41, 45): "Skip to content" is the first Tab stop on every page in the
shell (a button: an in-page link would change the hash route); it gives the focus to the page's h1, so the
next Tab is the page's first control (a company page's content was the 38th stop). Every sortable header is a
`th` with `aria-sort` holding a `.th-sort` button (the screener's were bare headers sorted by mouse only),
a 24px target that lays out as its line. Checkboxes are 16px and their label is the target (24px, 44 on a
coarse pointer); the alert matrix centres each form's header over its boxes and makes the cell the target.
Compare's target and peers are applied chips (ink outline) with a 28px remove (40 on touch). Every hand-made
popover closes on Escape with the focus back on its opener; the palette, closed without going anywhere,
gives the focus back too.

## Screens (hash routes)

Views (hash routes): `#/` Home (Start an analysis first, then the watchlist table, new filings since the
last visit and data notes; the status strip, Continue and expected filings can be turned on in
Customize); `#/alerts` filing alerts (below); `#/companies?<filters>` the screener (`/v1/screener`: filters kept in
the URL, sortable, ungranted companies as metadata only, CSV export through the API);
`#/company/<company_id>[/<tab>]` the company tearsheet, with tabs Overview, Earnings, Statements,
Revenue, Segments, Ratios, Filings, Data notes, Peers and Price (only when Connect your data is on,
below; `route.ts` `COMPANY_TABS`), every statement or segment value linked to its
filing (it opens the reader at the financial statements, a 10-K's Item 8 or a 10-Q's Part I Item 1;
the EDGAR link sits beside it on hover);
`#/filing/<company_id>/<accession>[/<section>]` parsed filing reader; `#/search` full-text search
(below); `#/settings` filing alerts, Connect your data and API keys; `#/api` Using the API
(public, below); `#/workspace/<id>`, `#/report/<id>`,
`#/thesis/<id>`, `#/model/<id>` saved work (below); `#/chart` the chart
builder (each layer a `/v1/formulas/evaluate` request; plain SVG; CSV, SVG and PNG export);
`#/ask` the assistant full width, with streamed answers, the lookups it made and verified citation links
(the badge says "N figures found in the data it was given": each figure was found in what the tools
returned and each cited filing is one a tool returned, its hover says it doesn't mean the passage a
citation points to was read: Riley 4; an answer's figures not found in the data are named under it, each a button that scrolls to and
flashes its mark in the answer: `components/FigureFlags.tsx`, the same in the check panel; a
question that got no answer says it didn't count, after agent-api's `refunded` event);
`#/compare` the comps table; `#/analysis` the Analysis tab (guided research projects, below; `#/analysis?start=<company_id>` opens New analysis on that company, from the company page's "Start an analysis", which reads "Open analysis" when there is one: beside New thesis and New model, whose forms say a thesis or model there is a single item, without the steps); `#/about` says what Tributary covers and doesn't (no prices, consensus or
transcripts; estimated dates; banks; EDGAR timing), linked from the sidebar footer and the
assistant's empty state; `#/status` the data status page (`pages/Status.tsx`, `GET
/v1/status/data`), in words an analyst or a reviewer reads, with every time in its zone: feed
freshness, how long a filing takes from EDGAR to here (typical, and 95% within), live-feed share
and how the rest were caught (`caughtNote`: later by the hourly check, with its typical lag, mostly
hours as EDGAR lists evening filings the next morning, or only the next day from the daily index; an older API keeps the old words),
completeness against EDGAR's daily indexes (business days only, which is why fewer days than the window
are checked), coverage counts, data-quality check totals (reconciled: every company with XBRL figures is
checked, and those without a quarterly series are why fewer show as having financials), grouped by what a
finding means for a reader (migration 072's tiers, `Status.tsx` `TIERS`: errors readers could see, to
double-check, kept out, coverage, information; each row worded by check and severity, `meaning`, with
companies affected and findings per 1,000 figures; an older API's rows group by severity), the
filing-section checks (documents, per 1,000 filings; absent from an older API) and the last
recorded results of the adversarial, citation and golden-figure suites (linked to their reports on GitHub at
the commit they were recorded in, which shows only on the link's hover). It is public: signed out, `#/status` renders it without the
app shell (and without calling `/v1/me`), linked from the front door; signed in, from the
sidebar footer. Every figure comes from the API; the page hard-codes none. A signed-in reader can
follow a check's company count to the screener (`#/companies?issue=<check>&severity=<severity>`:
the companies they can read with such a finding of the row's severity, as the row counts them; the counts are coloured as links and a line above the table says so); the
status route itself stays aggregate, and signed out there are no such links, only a line saying
that signing in lists the companies (#55). The agent's page context reports it as `about` (agent-api has no `status` page) and
leaves the data-check filter out of the screen it sends (its filters are strict).

## Sign-in and access

Sign-in (`src/session.ts`): the front door (`pages/Welcome.tsx`) says what Tributary is beside the
way in, with figures from the public `GET /v1/status/data` (none hard-coded; if the route fails the
page reads the same without them). Its first action is "Try the demo". It calls
`POST /v1/demo/sandbox`, which creates a temporary real user (plan pro, a seeded watchlist and
workspace; see the Query API README) and returns its JWT, then lands on Home. With the public
catalog open the user reads every company at once (`/v1/me` says so). While it is closed the
sandbox gets grants on 20 companies instead, and the page polls `/v1/me` until all 20 are
readable, showing how many have arrived (access travels app DB → Debezium → Kafka → authz-sync →
OpenFGA; the BRD target is under 30 s; after that it offers "Continue anyway"). The session is
kept in localStorage until the sandbox expires; a banner shows "Demo sandbox: every company" and
"Resets in Xh" ("20 companies" while the catalog is closed), and an expired or rejected token
returns to the front door. A regular account (not a sandbox or GitHub user, e.g. a tester the owner invites) signs in with
an owner-issued link: the owner mints a token on the server (`query-api-token <user_id> --hours
N` inside the query-api pod) and sends `https://<site>/#/signed-in?token=<token>&expires_in=<s>`;
the app keeps it as an `account` session, with no demo scope (it reads what the API says).
An owner-created username/password account (Query API README, "Password accounts"; there is
no signup) uses "Sign in" on the front door, shown when `GET /v1/auth/providers` says
`"password": true`: a labelled form (username, and a `type="password"`,
`autocomplete="current-password"` field) that posts once to `/api/query/v1/auth/password`, then
reads `/v1/me` and stores the same `account` session (login = the username, from `/v1/me`'s
`account`). The password stays only in the form's state until it is sent and is cleared right
away; it is never stored. Every refusal shows "Wrong username or password, or the account is
locked."; a 429 shows the API's message. An expired or revoked session (the owner disabled the
account or changed its password) returns to the front door with "Your sign-in expired. Sign in
again." `src/PasswordSignIn.test.tsx` covers the form, the error and the session.
The named demo users (alice, bob, carol, dave: `/v1/demo/users`,
`/v1/demo/token`) are test personas: production turns them off (`demo.enabled: false` in the Flux
release), and locally they are behind a dev flag: build with `VITE_DEMO_PICKER=1`, or run
`localStorage.setItem("tributary.picker", "1")` in the browser and reload.

"Sign in with GitHub" sits next to "Try the demo" when `GET /v1/auth/providers` says
`{"github": true}`. It is a plain link to `/api/query/v1/auth/github/start` (a full-page
navigation, not a fetch; the Query API does the OAuth flow, see its README). GitHub's callback
lands on `#/signed-in?token=…&expires_in=…` (or `?error=<code>`, shown as a plain sentence:
`session.ts` `signInError`). The app reads the token from the fragment (`readSignedIn`; the
token still comes only from the API), drops the fragment from the address bar and history
(`history.replaceState`), reads `/v1/me` (its `github` block: login and the demo's company
ids), stores a `kind: "github"` `Session` the same way as a sandbox's, shows the same
propagation progress for a new account, and lands on Home. The top bar shows "Signed in as
<login>" with "Sign out", which forgets the token (the JWT is stateless and lasts 7 days; an
expired one returns to the front door with "Your sign-in expired"). A GitHub account is not a
sandbox: no "resets in" banner, but it has the same access, so the scope below applies while
the catalog is closed.

**Open access.** `/v1/me` says whether the public catalog is open (`catalog.public`, with its
tiers; then `companies` lists only private grants). `src/access.ts` turns that into what the
pages show: `readableFor(me, tier)` (every company while the catalog is open with that tier),
`readableTotal(me)` (the sidebar's count) and `catalogOpen`. With the catalog open nothing below
is scoped: a sandbox or GitHub session sees every company like anyone else, the banner says
"Demo sandbox: every company", the front door says "access to every company"
(`catalog_public` on `GET /v1/demo/sandbox`), the Welcome page waits for no grant (none is
written), Search covers every company's filings (ranked within the newest window that fills the
page, with a line saying how far back, unless a company or dates narrow it), Home's feed heading
counts `readableTotal`, and Home's expected filings are the watchlist's (`scope=readable` would be
thousands of rows). Display only: the API decides.

While the catalog is closed, a sandbox (or a GitHub sign-in) lists only its own 20 companies
(`src/scope.ts`, a React context set from the session, and only while `/v1/me` says the catalog
is closed; display only, the API's OpenFGA check and RLS stay the boundary). Companies screens
with `access=financials`, without the "Only companies I can read" box, and counts "N companies
in your demo"; the palette (and so the watchlist's "+ Add"), Compare's target/peer pickers and the palette's `compare`/`chart`
commands search with `/v1/companies/search?access=financials`; Compare's suggestions and the
company Peers tab ask `/v1/companies/{id}/peers?access=financials` (no readable peers: a short
note pointing to Compare); a Compare link with other companies leaves them out, with a note;
a company or filing URL outside the demo shows one page, "<Name> isn't one of the 20 companies
in this demo.", instead of locked tabs, and the assistant suggests nothing about it. Already scoped by the API
for everyone: the chart builder's companies (`access=financials`), Home's feed and expected
filings (`/v1/filings/latest`, `scope=readable`/`watchlist`), the Search page's company filter
(`access=financials`, `readableFor`). Named demo users and regular accounts (an owner-issued link or
a password: session kind `account`) get no such scope and keep the full public index, with
ungranted companies as metadata only.

## Company names

Company names (`src/displayNames.ts`, `src/companies/directory.ts`): SEC conformed names are made
readable for display only, wherever API JSON arrives (`api.ts` `displayNames`): state and listing tags
and legal suffixes come off, then a table of brands, the SEC's surname-first forms ("HUNT J B
TRANSPORT" is J.B. Hunt Transport), then casing, which leaves a name the filer wrote properly alone and
keeps initialisms in capitals (three letters or fewer unless it's a word). The stored name is untouched
and CSV exports keep it. `displayNames.test.ts` is a table of real names. Segment labels get the same
treatment (`segmentLabel`, ported from facts-fetcher's `labels.py`). Anything that holds only a company
id asks one directory per session (`CompanyDirectory`): it answers from what the app already holds,
otherwise gathers the ids and asks the screener's `company_id` list (identity is public metadata, and
that route needs a token; no public route gained company data). Legends and source lines use the ticker
(or name), headings, breadcrumbs, Home's data notes and thesis exports use "Nvidia (NVDA)". While a name
is on its way a company reads "Company"; it never reads as a CIK.

## Freshness and times

Freshness has two clocks, labelled, explained on hover (`home/useFeedStatus.ts`): a filing is *listed*
(`GET /v1/status`, the same time as Data status's "Newest filing listed here") minutes after EDGAR accepts
it, and its text *parsed* (the newest in `/v1/filings/latest`) later: within minutes for a tracked
company's filings and, since 2026-11-09, an operating company's 10-K, 10-Q and material 8-K from the
live feed (about a minute after EDGAR: the hover says so); within the document crawl's next plan (about
6 hours) for the rest (doc-fetcher README). Neither clock stands in for the other.

Times (analyst test 4, #23): a moment is written one way everywhere, the viewer's local date and clock
with their zone's abbreviation, `format.ts` `localTime` ("Nov 10, 2026, 10:14 PM MST"; `localClock` for
the clock alone): Data status, thesis and model versions, the check history, alerts, deliveries, the
watchlist's "as of", and the assistant's daily reset (midnight UTC, the service's day, said as the
viewer's own time: "resets at 5:00 PM MST"). No UTC clock beside a local one and no numeric
`toLocaleString` dates; a moment's date alone is `localDay`.


Dates of moments are the viewer's (Marek 15): `format.ts` `day` reads a timestamp as `localDay` (a plain
date stays as written), so "since your last visit", an alert's "since", a report's "data as of" and a
recorded suite's day never show tomorrow's UTC date in the evening; As of's "today" is `localToday`. A
company's address can name its ticker (`#/company/NVDA`, `route.ts` `ticker`): `pages/TickerPage` finds the
company with that current ticker and replaces the address with its own (same tab), or says no company has
it on the not-found page every missing thing uses (`NotFound`: a heading and one line; an unknown company
id says "No company here"); a CIK without its leading zeros is the company's own address.
## Home

Home: the sidebar badge and the status tile count the same filings (`Workspace.fresh`: the
watchlist's with the catalog open, since the feed is then everyone's latest 50) and say the same
thing (`home/data.ts` `sinceLabel`: since your last visit, or the last 7 days on a first visit in
this browser). Removing a watchlist company is a toast with Undo (10 seconds, `components/Toasts`). Deleting a workspace or a
saved item (#158, `useSaved` `deleteWithUndo`) hides it at once and offers Undo for 10 seconds at
the foot of the window (`UndoDeletes`); the DELETE goes out when that runs out, or at once (as a
`keepalive` request) when the page closes or another user signs in, so closing the tab never keeps
something the user confirmed. It's an undo window in the browser, not a soft delete: nothing
changes in the API or the app DB, and once sent a delete is final. The assistant's own Undo of a
save still deletes immediately. While a delete waits out its window, a page that has the item (or an
item in the workspace) open stops editing it (#20, `useSaved`'s `open` leaves it out): no "workspace /
name" header and no Save over something about to go; what's on screen stays as unsaved work, and Undo
brings the open item back. "New chart" starts empty
and detached from any saved chart (the nav's Chart builder still reopens the draft). Anything that
replaces a chart with work in it (New chart, a template, a Chart button, opening a saved chart) keeps
that draft: the builder says what happened and can restore it until the next replacement.

Home's first step (F6, #127, `home/StartCard.tsx`): a "Start an analysis" card leads Home, a
company picker (companies you can read) that opens New analysis on the one you pick, the analyses
under way to continue (with their steps done), and the new filing alerts. Screen companies, New
comps and New chart stay in the page bar as quiet buttons. With nothing saved, the cards under it
are the watchlist, new filings and data notes, the three the testers said work; the status strip,
Continue where you left off and Expected filings are off (`views/model.ts` `DEFAULT_HOME`) and come
back in Customize.

Layout (spec §6 Home): the start is a section ruled off under it, not a card. New filings lead (7 of 12
columns) and the side cards that follow them in the user's order (Expected filings, data notes) sit beside
them (5 columns; stacked under 900px of page); the rest run full width in order. The feed is grouped by
the day filed (the date once, at the head of its day), each row the form, the company and its period,
Read, and What changed on a 10-K or 10-Q (the reader in that mode). Beside the filings a data note is
its title line; its company links the Data notes tab, where the explanation is. The feed's API answer
has no 8-K items or quotes, so the spec's item names and pasted lines aren't shown here (the company's
Overview has them). The watchlist's Remove shows on a row's hover (always on a coarse pointer).

## Company page

### As of a past day

Point in time (query-api `point_in_time.py`): an "As of" date field under the head's actions, in the
address as `?asof=YYYY-MM-DD` on every tab (`route.ts` `asOfDay`: a real day from 2009; today or
later is today). Set, the key figures in the head (the screener row), Statements and Ratios read the
Query API with `as_of`: the figures as they stood at the end of that day, from the filings filed by
then, each citing the first filing that stated it, readings against that day. Set, the control is a
band (sheet-2, an ink rule) and its note says what follows the day (the Overview's year and key
figures, Statements, Ratios) and that everything else is today's; every other tab opens with "This tab
shows today's ..." and each of the Overview's other sections with "Today's, not as it stood on ..."
(`Folio`'s `TodaysView`), the head's dates with "Today:" and the holding "Today you hold" (Riley, test
10, findings 18-19, 41). As of a day the key figures read gold's history (086), which its catch-up
builds company by company: where `/restatements` says `history: false` the Overview says the day's
figures aren't kept for the company yet and links Statements and Ratios for that day (they replay at
read time) instead of "not reported" everywhere (finding 7). Statements as of a day skips the
today-based "Not in these figures yet" notice (finding 3), and says EPS is split-adjusted to that day's
share basis (finding 5). "Back to today" clears it.

Restated figures: Statements asks for `originals=true`, today or as of a day, and a figure a later
filing changed carries a small hollow square (ink-3, before the figure, like a callout's dot) and its
hover the first figure, the filing that stated it and the day, and what changed it: a stock split,
another line of the filings, or the company restating the same line (`data.ts` `restatedText`). The
cell's text stays the figure. While the API says `history: false` (no history kept yet) a note under
the bar says no figure can be marked yet and points to Data notes (finding 8).

### Head and Overview

The header (`pages/Company.tsx`, spec §4) ends at most 270px from the top at 1440: a crumb (Companies /
Tributary's sector / the SEC's industry and SIC code); the name at 28px with its ticker and exchange (the
other share classes in the hover); one meta row (fiscal year end, currency, filer category, where it is
incorporated in words from `companies/places.ts`, the CIK, confidence with its reasons a tap away, "Your plan:
..." only for a plan short of a tier, and the next expected report when nothing else is said of it); the
actions on the title's line (Watching, Compare, `···` with Chart, Ask, New thesis and New model, then Start
an analysis, the one primary; on a phone the primary and `···`, which then holds Watch and Compare too); at
most one notice: on results day (an 8-K with item 2.02 after the latest 10-Q or 10-K, `events.ts`
`resultsOut`) "Results out Nov 17" with the release, else the As of day's note (while it shows, the Overview's
figures and the statements don't repeat it: `ResultsPending`'s line under them shows only when the header
says nothing, from `/earnings`); then the tabs (links with
`aria-current`, a 2px indicator) with As of as Today | Pick a day (a typed day, never the browser's date
input). Under 960px of page (a tablet, or 1440 with the assistant open) As of moves to its own line above the
tabs, and tabs that don't fit the strip go into a "More" menu at its end, named after the current tab when it
is one of them (Marek 7: at 768 "Filings" read "F" and Data notes and Peers were gone). The results notice
words the next report's date for today (`format.ts` `lateFiling`): "about Nov 25" while that's ahead, "it's
late, expected about Nov 25" once it has passed, "past the SEC's deadline" for the API's `overdue`; Home's
watchlist and Coming up, and Portfolio, tag it "late" (Marek 9). A notice is never cut to an ellipsis on a
phone. The header asks the 8-Ks since the last report once (`/events`) for the notice and the Overview.

The Overview (`company/Overview.tsx`, spec §6), lead column then side column, stacked under 900px of room:

- **The hero**: twelve-month revenue at 48px (net revenue for a bank, the year for a once-a-year filer) with
  its mark (Σ for four quarters from a 10-Q, ✓ for the 10-K's year) and its change on the twelve months
  before, green or rust. Under it **the footing** (spec §5.3): the twelve months' quarters exactly as the API
  lists them (`/financials?view=ttm` `inputs.quarters`), each a 44px figure button with its own mark from the
  quarter's `/financials` row (✓ reported at that value, *d* derived, none for a quarter read from a 6-K
  results release, said once on the legend's line) and its quarter under it, then "=" and
  the API's twelve-month total with Σ and the unit (`format.ts` `ledgerUnit`, "USD billions"); a term outlines
  its bar. The terms are rounded to two decimals, so they can differ from the total by a cent of a billion:
  the total is never re-added here. Then the legend of the marks used, and the year as a sentence
  (`data.ts` `yearStory`, API values only).
- **The rest of the twelve months**: the other key figures as a two-column ledger (amounts, then rates), under
  the one period they share ("As filed, to Jul 26, 2026"); when they don't share one (a 20-F filer's year
  beside the twelve months its releases add up to) the line says "each to the date under it" and every
  figure says its own (Marek 8: TSMC's net income to Sep 30, 2026 sat under "to Dec 31, 2025"). Each is
  a figure button with its mark and card (`company/sources.ts` `statCard`: how a figure no filing states is
  worked out, from `COMPUTED_FROM` and `epsStat`); EPS is `/per-share`'s TTM (Σ). A figure that isn't a plain
  one reads "—" with a reading letter (a not reported, b none filed since a date, k a bank's line) explained
  on the legend line; a balance a later 8-K may have changed keeps its figure with "*" and a line under it.
- **Latest quarter**: the recap as a ledger (`company/RecapTable.tsx`): each column its quarter, period end
  and filing; each figure opens its card; QoQ and YoY green or rust by direction, a balance's uncoloured; a
  change from a zero or negative base reads n/m with the API's reason. Amounts are in the metric's own
  currency. When the latest quarter is a foreign filer's 6-K (165: read from its results release, or its
  own XBRL), it is that 6-K's recap, and the foot says once why a release figure has no tick; a 6-K with
  no quarter to show (or an older API's 422) keeps the foreign-issuer note.
- **Revenue by quarter** (side): eight bars at their value, the latest in ink, history a light fill with a
  3:1 edge, a derived fiscal Q4 hatched, gridlines at round values, the first and last labelled; "View as
  table" lists the same figures with their cards. It is today's, as the other sections past the key figures.
- **Since the last report** (side): the 8-Ks as rows (the day filed, what it is, the 8-K's own words in the
  serif, where to read it).
- Then the business (10-K Item 1's opening, in the serif), backlog and orders, and the user's own data.

A foreign private issuer (`foreignReport`) files no 10-Q, 10-K or 8-K: those sections say so (it files 6-Ks,
annual reports on 20-F or 40-F) and ask for nothing, except its latest quarter when a 6-K gives one. Its
twelve months foot like a US filer's when they are four quarters (the releases' and a fiscal Q4 the 20-F's
year less its first three quarters, so worded on the legend and the bars' key). When the earnings answer's newest quarter has a release
and no report (`events.ts` `resultsPending`), one line under the ledger (and above the statement) says when
its results were announced and that the figures arrive with the 10-Q or 10-K. Not built from the spec yet:
the release's outlook quoted in the side column and peers as a dot plot (batch 2).

### Statements

Statements (`company/Tables.tsx`) keeps statement, period, basis, range and the per-share basis in the address
(`#/company/{id}/statements?kind=bs&period=ttm&range=5y`, `company/statementView.ts`, defaults left out). One
toolbar (spec §6): the statement and the period as segmented controls, a view menu ("8 quarters · Fiscal ▾":
the range for Quarterly and TTM, off for Annual's ten years; Fiscal or Calendar; per share split-adjusted or
as filed), Export CSV at the right. The table is a ledger (`MetricTableView`): the first header cell names
the statement and its currency, each column its period, end and filing ("10-Q Aug 26, 2026"; "10-K d" for a
derived fiscal Q4, italic); each row keeps one unit (`moneyRow`); every figure opens its card (the exact
figure, ✓ or d, or "from the press release" with the release's table and row, the filing and where in it,
the reader and EDGAR, a callout's sentence or a restatement); one
tab stop, arrows inside, Enter opens a card. Segments' tables share the cell. Filings opens on Reports (10-K,
10-Q, 8-K), headed by fiscal year with gold's rule (`data.ts` `fiscalYear`, `filingHeadings`).

Statements since F5 (migration 049; `company/data.ts` `STATEMENTS`, `cashBridges`, `company/callouts.ts`,
`company/components.ts`, `company/Components.tsx`):

- **Cash flow** reads as a statement: depreciation and stock pay (added back), then net cash from operating
  activities; capex, then net cash from investing; dividends and buybacks, then net cash from financing;
  "Exchange rates and other" (the change in cash less the three subtotals, shown only when it is more than
  rounding: JPMorgan's -$14.6B in Q4 2024); the change in cash; the cash at the start of the period (the
  end of the one before, so the request asks for four more quarters); the cash at its end (with restricted
  cash, where the statement ends); and **Beginning + change = end?**, "✓ ties" or "off $X" with the gap
  in the hover (within 0.5% or $100K: 15,620 of 16,062 quarters since 2019 tie on 613 companies rebuilt
  with 049). **One sign convention**: outflows (capex, dividends, buybacks) are negative, as filings print
  them, in the table, its CSV and the Numbers step's charts; the hover gives the amount the tag carries.
  The chart builder and screener keep the API's metric, the amount paid.
- **Balance sheet**: cash and short-term investments (049's derived line, net debt's own reading); under
  current liabilities, accounts payable, contract liabilities (customer advances: Vertiv's $1.13B to
  $4.12B beside current liabilities of $3.58B to $8.71B) and debt due within a year; contract liabilities
  current and noncurrent; and remaining performance obligations (revenue under contract not yet
  recognised, the nearest tagged figure to a backlog; Caterpillar $49.4B, NVIDIA $3.2B; Vertiv tags none).
  A dotted label has its definition in the hover.
- **Callouts** (Quarterly): a quarter the API calls out (`/financials?callouts=true`, query-api README
  "Statement callouts") carries a dot before its figure, its sentence in its card, and a line under the
  table in **Worth a look** with a link to its filing: "Dividends paid, FY2027 Q2: -$6.05B, 25 times the two
  quarters before it (-$242.00M and -$243.00M). The filing says why." A row whose sign changes in three or
  more of the shown quarters is said once ("Net cash from operating activities changes sign in 6 of these
  8 quarters, from -$251.84B to $147.76B"). Each figure in a sentence reads as the row's cells do: in the
  table's currency, per share to the cent ("EPS (diluted), FY2026 Q3: $15.72, 10 times the two quarters
  before it, $1.51 and $1.21"), a share count without "$" (until 2026-12-04 every one was whole US dollars:
  Alnylam's EPS "$16 ... $2 and $1", a euro filer's in "$"). The page never decides one; it never calls a
  figure wrong.
- **Reported vs standardised**: a standardised line (a derived figure such as net debt, cash and
  investments, free cash flow or a ratio; gross profit computed as revenue less cost; a line tagged as
  parts) has ▸. Opened, its lines show under it across the periods (from each column's `inputs`, signed:
  "+ Long-term debt", "− Cash"), and a panel below the table shows what one period is made of
  (`/v1/companies/{id}/components`): each line's value, the tag the filing used, its filing (reader and
  EDGAR), and the other tags with a value for that date and why gold didn't use them ("not used:
  LongTermDebtNoncurrent comes first"). Ratios open the same way.

### Blanks, readings, currencies and per-share figures

Number format (Marek 18, 19, 37, 38): Statements keep each row's own unit (`moneyRow`: the owner's call, not one
unit per statement), and every table lines its column's decimal points up: `TableScroll` reads each numeric
cell's text after render and `decimalPads` gives it the unseen digits, point, scale letter or closing
parenthesis it lacks against the column (drawn by `td[data-pad]::after`, hidden, so the cell's text stays the
figure): AAPL's "$124.3B" over "$66.03B", 7px apart before, now on one point. `format.ts` writes every negative
with U+2212 (`MINUS`, `signed`; CSVs keep the API's numbers), a currency code and a scale word with a no-break
space ("TWD 1.49T", "$303.0 billion"), and the space before a " · " in on-screen text is a no-break one; a
section's line separates its parts by a 16px gap instead of a dot.

What a table shows where there's no usable figure is one vocabulary, in `src/blanks.ts`: **—** not
reported, **·** no data in this period, **n/a** not applicable, **n/m** not meaningful, **$0** a real
zero. Whether a value is n/m, n/a or old is the database's call (migration 035), sent as `readings` so
the screener, Peers, Compare, Key stats and Home can't disagree with the sort behind them; `readFigure`
only words it. An n/m keeps its exact figure and reason in the hover. Ratios on negative equity (gold has
no debt/equity or ROE row there) read n/m only where `/financials?readings=true` lists the period in
`not_meaningful_periods`; the page never works out equity itself. Charts read the same rule (F7a): a
point `/v1/formulas/evaluate` marks `not_meaningful` is a gap, never the raw ratio (Triton's 1,047%
operating margin), and the chart says under it which periods read n/m and why (`series.ts`
`notMeaningfulNote`); the CSV keeps the exact figure. An old figure (035's `period_status`: over 300
days behind the company's latest period, so the company stopped tagging it) is never shown as the
company's current figure: it reads **— since Sep '14** in a table and "not reported since Sep 30, 2014"
in the Overview's ledger (no seal), with the last figure on file, its period and its filing in the hover
(analyst test 4: Deckers' 2014 net debt, Eaton's 2019 and Johnson Controls' 2016 operating margins
read as current). One merely behind shows its date and still counts. Migration 069 adds two readings:
**n/a** for a figure Tributary computes none of for the company's industry, the API's reason in the hover
(other warehouse clubs' and variety stores' gross margin: revenue includes membership fees; Walmart and
Costco read net sales apart and have one, on net sales, since 084; AT&T's and Verizon's: network
costs outside cost of revenue; also the Ratios table's blank row, from `/financials`' `not_computed`), and
*stale*, a company whose latest period is long past (a quarterly filer's 270 days, an annual filer's 500):
its figure shows with its date but leaves sorts, filters and medians (Aphoenity's Sep 2024 margin topped
a Nov 2026 sort). A figure from a 20-F or 40-F says **annual, period ended Dec '25** under it, the fiscal
year's full date in the hover (owner decision 4: an annual filer is current until its next annual report
is due). The screener's foot says when the page holds an amount in another currency. Neither n/m, n/a nor old enters a
median, a sort or a size band. A company reporting in another currency (a
20-F/40-F filer, migration 056) shows its amounts in it, never converted: `money()` writes the symbol or
the ISO code (€2.10B, CAD 1.20B, €1.87 a share); a screener, Peers or Compare cell the API reads
`other_currency` shows the figure in its currency and leaves sorts, filters and medians ("1 in another
currency" in the median's hover), and an old or stale one (207: the API reads it `old` or `stale`
with its `unit`) is dated and shown in its currency too, "Reported in EUR." in the hover; the company header says "figures in EUR", the statements' unit and
note say it too (`MetricTable.currency`, from the rows' units), and a filer whose figures are fiscal
years (`cadence: "annual"`) is told so beside the statements with a button to Annual. Charts (057): a
formula series whose money isn't dollars says so (`currency`), and `toSeries` draws it in that unit
("CNY", "EUR/shares": axis "CNY", ticks CN¥996B, "EUR per share"), never "$"; a formula mixing two
currencies is refused by the API (code `currency`) and its layer shows why; an older API reads as
dollars. Alert red lines on an amount show its `unit` (CN¥1.00T). A bank reads "n/a (bank)" for gross and
operating margin, FCF, FCF margin, net debt, debt to equity and the current ratio whether or not it
tags them, by the API's `not_applicable` list. Statements: a balance sheet has no TTM (the button is off,
and a saved one reads as quarters). EPS and weighted shares come from the Query API's one per-share
pipeline (`/v1/companies/{id}/per-share`, owner decisions 1 and 2): split-adjusted to today's share basis
by default, with **Per share: Split-adjusted / As filed** beside Basis (`shares=filed` in the address)
and the figure as filed, its filing and the splits applied in every adjusted cell's hover; a fiscal Q4
derived from its net income over the year's shares less the first three quarters', TTM EPS the four
quarters' EPS added, both italic and their inputs in the hover (`perShareTitle`). A cell the pipeline
leaves blank says why. An older API (404) leaves the statement's own figures, the 10-K's in Annual.
Column pickers don't offer a balance's `_ttm` column.
What a statement's lines can't say is a computed row (`withBridges`, data.ts), italic and never in the
CSV: "Other items, net" between operating and net income where the filing tags no pretax income
(Guerrilla RF's warrant revaluation), "Not itemised" where assets aren't liabilities plus equity
(redeemable or mezzanine equity, noncontrolling interests), and a bank's interest expense says it's
already taken out of revenue. Gross profit computed as revenue less cost (migration 039) says so in its
hover. A fiscal year's month (`fyeMonth`) gives a date in a month's first week to the month before, as
`silver.fiscal_year_end_month` does for the screener's filter.

### Earnings and events

Earnings and events (F1; `company/Earnings.tsx`, `company/Events.tsx`, wording in `company/events.ts`'s
docstring; the Query API's `/earnings` and `/events`, rules in its README, "Earnings and events"):
- **Earnings tab** (company page, after Overview; also the Analysis flow's Earnings step): a quarter
  picker (quarters by their end date, the newest with a release first; "expected" until the 10-Q/10-K
  covering it is filed), then the **earnings release** (8-K Item 2.02: its headline quoted, the 8-K's
  items, Read the release in the reader, EDGAR), beside the quarter's **reported figures** from its
  10-Q/10-K (the recap route: revenue, operating and net income, EPS, free cash flow, the three
  margins, against the same quarter a year ago, n/m readings from the API; "not filed yet" or "not
  in the figures yet" when that's the case; a foreign filer's quarter with no 20-F behind it, the
  figures gold read from its 6-K results release, asked with the quarter's end since its first 6-K
  may not be the one they cite, said to carry no tick, else "its figures are by fiscal year" as
  before); the **outlook stated in the release** (the blocks under
  its own Outlook or Guidance headings, lines as written, each with Read it in the release at its
  offset); **management's adjustments** (its reconciliation tables, folded, and its notes that state
  a dollar amount). A block that quotes one of the release's own tables shows it as a table
  (`company/ReleaseTable.tsx`: the API's `parts`, asked with `tables=true`, parser v7; a Seal
  statement table, head rows over the columns, the label first, figures right-aligned as the release
  prints them, a total or adjusted line in 650; analyst test 4, finding 31); a release parsed before
  v7 shows its lines as before (the reconciliation in monospace). Each says when the release has none ("no section headed Outlook
  or Guidance ... read the release to be sure"; for adjustments, "none in the forms Tributary reads"
  and that a release may reconcile in another exhibit, such as JPMorgan's financial supplement). No beat or miss: Tributary has no estimates, and the
  page says so. Pins: an outlook block or a note as `quoteLines` (its lines kept), a table as
  `quoteTable` (a code block in the quote), each citing "8-K for the quarter ended …".
- **Since the last report** (company Overview, below its Figures; the What changed step's first card):
  the 8-Ks filed after the latest 10-Q/10-K period end, newest first, as red-letter days (the day
  filed, large; red when the API says the 8-K may change a balance): form, the items in the
  reader's short labels (`EIGHT_K_ITEMS`; exhibits left out), "may change cash, debt, ..." on an
  event the API says affects a balance, the 8-K's own opening words quoted (pinnable in a project),
  Read the 8-K at that passage, Read the press release, EDGAR; one not stored here says so and links
  EDGAR. Routine filings (votes, nominations, exhibits alone) fold under one line. Above them, the
  figures as of the period end a later event may have changed: on the What changed step a list, each
  with its event, and "no pro forma" (Tributary doesn't compute a figure after the event); on the
  Overview, whose ledger already marks them, one line ("Debt, net debt, debt / equity and cash are as
  of Jul 26, 2026; the Aug 17, 2026 8-K (Material agreement) may have changed them.", `events.ts`
  `staleLine`) with the no-pro-forma explanation in its hover. The same flags sit on the Overview's
  ledger (Cash, Net debt, Debt / equity; every figure for non-reliance or bankruptcy) when the
  figure is as of that period end or earlier: the figure in the ink with a red "*", and a note under the
  ledger "* At Sep 30, 2026, before the Oct 27, 2026 8-K (Acquisition or disposition) and 1 more 8-K,
  which may have changed it" (the seal's source names each event), the figure itself unchanged. The Overview asks `/events` once for both. An event the API flags from its 7.01 / 8.01
  announcement (F1b, `announced`) says so under its head: "⚑ A completed acquisition or
  disposition, read from its Item 7.01 announcement (it has no Item 2.01): the words “Completes
  Acquisition” in Press release", linking the reader at that sentence, then the sentence quoted;
  the stale list names it the same way. An older API without `announced` words it by its items.
- An older Query API without the routes (404) reads as "not available here yet", never an error
  (`api.ts` `orNullOn404`); e2e's mock answers both routes so the clean-console check holds.

- Verified (2026-11-08) against production's data through a harness: the branch's routes over rows
  read from hermes, every other read from production: Vertiv's Sep 30 cash, debt, net debt and total
  assets flagged before the Oct 27 UIG acquisition (tester 1's missed 8-K) with its 8-K quoted;
  Deckers' FY27 outlook ($7.80 to $7.95 EPS) and the $46.0M IEEPA refund note (tester 2's facts);
  NVIDIA's Q3 FY27 outlook and its debt 8-K after the Jul 26 quarter end; a pinned guidance table
  in a thesis citing "8-K for the quarter ended 2026-09-30".

### Backlog and orders

Backlog and orders from the filings' text (F8b, H11; `company/TextKpis.tsx`, wording in
`company/textKpis.ts`; the Query API's `/text-kpis`, rules in its README): a card on the company
page's Overview (last) and in the Numbers step (after the backlog proxy chart), headed "Backlog and
orders", every figure labelled "from the filing's text". A chart (backlog and orders as bars, order
growth as a line on the right, one basis: organic when the filings say so more often; points open the
reader at their passage) and per figure a table, newest first (six, then Show all): as of (a date for
backlog, "quarter to ..." for orders), the figure as the API states it, and where it's written ("10-Q
filed Oct 22, 2025 · MD&A", linking the reader at the passage's offset; "also in N more filings")
with the passage quoted around its number. When a figure's newest value is older than the newest
filing read (the API's `read.latest`), a plain line under its heading says so (`notStatedSince`: "Backlog
was last stated as $15.00B at Dec 31, 2025, in the 10-K filed Feb 13, 2026. None of Vertiv's filings
since, up to the 10-Q for the period ended Sep 30, 2026, states it in the ways Tributary reads."). With
nothing stated it says what it looked for and where,
and that a company can state these otherwise or only by segment. The figures, their dates and which
one wins a disagreement are the API's; nothing is read from text in the browser. An older API (404)
reads "not available here yet"; without the filings tier it asks nothing. e2e's mock answers the
route (empty). Fixtures `company/fixtures/{vrt,nvda}-text-kpis.json`: the branch's route over
production's sections (2026-11-09).

### Filings tab and What changed

The Filings tab opens on Reports: 10-K, 10-Q and 8-K, and a foreign filer's 20-F, 40-F and 6-K, each with
its amendments (`company/data.ts` `REPORT_FORMS`); All lists every form. What Tributary covers
(`pages/About.tsx`) says it keeps no share prices, so screens, tables and charts have no valuation
multiples, and that a model gives market cap, P/E and EV multiples from a price typed into it.

What changed (F3; `company/Filings.tsx` `Changes`, wording in `company/changes.ts`'s docstring; the
Query API's `/changes` with `view`, rules in its README, "Read for materiality"): a 10-Q opens
against the **same quarter a year earlier** (Previous 10-Q one click away; a 10-K against the
previous 10-K), **most material first** (Reading order beside it), with a **topic** box ("tariffs":
matches marked), **Only passages with new figures** and a section choice. Above the list, in words:
what it was compared with ("Compared with the 10-Q for the quarter ended Sep 30, 2025, filed Oct 31,
2025."), the ranking line, and what the pass left out ("Not shown: 9 calendar rollovers ..., 2
paragraphs only split, rejoined or page furniture, ..."), then "10 of 91 changes about “tariffs”".
Each change says New / Removed / Rewritten, its section, its period ("3 months", "6 months, year to
date", "3 and 6 months": a 10-Q's quarter text is never read as its half-year text), the passage
with its word diff (a "second" → "third" swap inside it unmarked), "Why it ranks here: new passage ·
5 new figures · new risk wording: tariff, refund · Results of operations" and Read it in the filing;
the first 30, then Show all. It reads as a blackline (spec §4): each change numbered, its passage in
the serif beside a 2px change bar, inserted words tinted `ins-bg` and underlined 2px in `ins-line`, deleted
words struck through in `pencil` and still readable, a removed passage struck through whole; screen
readers hear "[inserted: …]" and "[deleted: …]" (CSS generated content, so the text stays the filing's);
the ranker's facts sit one to a line in a notes column at the right, folding under the passage below 720px.
A Filings row's What changed opens the reader in that mode; an alert's link (`#/company/<id>/filings?changes=`)
still opens it on the Filings tab, naming the filing once the index lists it, with Open in the reader.
In Analysis the same list pins each passage with its period ("MD&A (6
months, year to date)"). The filing reader's side by side asks the same view, a 10-Q a year earlier
with the comparison switchable, and puts each passage's period beside it. When the year-ago 10-Q
isn't indexed the page falls back to the previous one once and says so. An older Query API (no
`view` in its answer) gets the plain list it always had, the comparison still choosable; the
"unchanged or minor" count no longer adds minor edits twice. Verified (2026-11-09) through a harness
serving the built app: the branch's `/changes` over production's section texts (its stored rows
reproduced exactly from them), every other read from production: Deckers' Q2 FY27 10-Q against Q2
FY26 (91 changes, "tariffs" 10, with new figures 4), against Q1 (its six-month text labelled, not
paired with Q1's three-month text), Vertiv's Q3 10-Q (against Q2: 9 calendar rollovers hidden,
"third quarter" unmarked inside rewritten passages; against Q3 2025: its new covenant risk factors
ranked), NVIDIA's 10-K against the previous 10-K, at desktop and phone widths.

### Insider filings

Insider filings (#117; `company/Insiders.tsx`, wording in `company/insiders.ts`'s docstring; the
Query API's `/v1/companies/{id}/insiders`, read from the SEC's XML, rules in its README "Insider
filings"): on the Filings tab's Insider filter, an "Insider transactions" table lists every trade of
the company's Forms 3, 4 and 5, newest first: the insider and their role, the date, the transaction
(the SEC's code in words, a derivative's security, an indirect holding's nature, a 10b5-1 plan), the
shares signed by direction, price, value and shares owned after, each linking its filing on EDGAR.
A name the filing writes in capitals reads in name case, in the filing's order ("STEVENS MARK A" is
"Stevens Mark A": Mc/Mac, O', hyphens, Jr. and II/III handled; `insiders.ts` `nameCase`), the name as
filed in the hover. In the filing index (Insider and All), an insider filing's row says who and what ("Kress Colette, EVP
& Chief Financial Officer · sold 34,918 shares ($7.65M) · shares withheld for tax or exercise price:
40,747 shares"). Needs filings access; an older API (404) says the details aren't available yet and
the index stays as before. Every figure is the API's; nothing is summed or valued here. The table
starts with the 100 most recent filings; "Show older filings" asks for the next 100 with the API's
`next_cursor` (an API without it shows no button: the 100 most recent, as before).

### Revenue

Revenue view (the company page's Revenue tab, `src/company/Revenue.tsx`; rules in
`company/revenue.ts`'s docstring): three sections, each chart an ordinary chart state, so "Save
to workspace" (`workspaces/SaveChart.tsx`: name and workspace, through the same item route and
state cleaner as the chart builder's Save as, without becoming the chart builder's open item)
makes it a chart item a thesis there can embed, and "Open in Chart builder" opens it there.

Its charts and the analysis's Numbers step draw in the page's chart language, not the chart builder's plot
panel (Marek 11): `ChartView`/`LayerChart` `onPage` leaves the title and notes out of the drawing (the
section's heading, or the Numbers chart's own h3, names it; the notes are pencil text under it), the paper
shows through, and the series take the palette's greys (`--bar-edge`, the ink, then the pencil and ink-2
dashed) with 11px pencil labels; the drawing exports take keeps its title and notes. A right-axis layer's
legend says it inside its own brackets ("Revenue growth (YoY, right axis)").
Values need financials access, like Statements.
Revenue and Segments each do one job (#115) and say so in a line at the top with a link to the other:
Revenue is three years of trends (trailing twelve months), what drove growth and revenue quality;
Segments is the quarters as filed, with gross profit and operating income by segment, share and YoY.
Revenue had a Quarterly switch until F7b; its tables were Segments' revenue tables again, so it went.

- **Revenue trends by segment, geography and product** (TTM, fiscal periods; `/v1/companies/{id}/
  segments?metric=revenue`): per axis (business segment, geography, product/service) a chart and
  a members × periods table (last 8 periods), each value's hover naming its filing. A member
  missing a period shows "·", never zero; one reported in part of the window says "from FY2024
  Q1" / "until FY2023 Q4". The 6 largest members (by the latest period) are named, the rest folded
  into "Other (n members)" (the sum of those reporting each period). Members that overlap the rest
  (a parent beside its children, a second cut of the same revenue: `chart/segments.ts`
  `separateMembers`, rules in its docstring) are left out of every sum and every chart, lines too, and
  read through one parent/child model per axis (`memberTree`, Riley 29-31): a child is listed indented
  under the member it is part of ("part of Data Center": NVIDIA's Hyperscale and AI Clouds), another cut
  after the rest ("another breakdown of the same revenue": Microsoft's product lines beside Product and
  Service), on the Revenue and Segments tabs alike; a parent is a set of children's sum to 0.1% in at
  least half the periods both report (at 0.5% Microsoft's lines made its Service line by chance). The
  data notes' check (migration 070) asks the same question and no longer calls overlap a deviation.
  Finding them is a subset sum over 10,000 buckets of revenue, kept in one
  typed array of bitmask picks: at most 24 members x 10,074 steps a period, about 25 ms for 40 periods
  of 20 countries and a region overlapping three (5.9 s before), and remembered by input, so a
  re-render, the decomposition and saved charts don't search again (`overlap.test.ts` checks the
  answer equals the unbounded search's and the time). A "Sum vs reported revenue" row compares the rest with `/financials`
  revenue: bars stack only when every period is within 2% of 100%, otherwise each member is a line
  and the table says the breakdown is partial or can't be separated.
- **Growth decomposition** (TTM, year over year): each member's contribution in percentage points
  = its TTM change over four quarters / company TTM revenue four quarters earlier (members
  reporting both periods, without those that overlap), "Not attributed" = revenue growth minus
  their sum, and revenue growth; chart: contributions as stacked bars (negatives down) with revenue
  growth (TTM YoY) as a line. A period whose members change by more than revenue did (they overlap,
  or the company changed the basis between the two years, as NVIDIA did with its geography) shows no
  contributions, in the table or the chart, and says which: a stack never overshoots the total.
  This is in `contrib` itself, so saved charts get it too.
- **Revenue quality**, like with like: per quarter, the quarter's revenue (`/financials`
  view=quarter, never a TTM), quarter-end receivables, DSO (receivables / the quarter's revenue ×
  the quarter's days), both YoY rates (each against the same quarter a year earlier) and their gap.
  A quarter is **flagged when receivables grew more than 10 percentage points faster than the same
  quarter's revenue** (`QUALITY_FLAG_POINTS`). Receivables at a quarter end are what that quarter's
  sales left unpaid; a TTM lags a fast grower's latest quarter, which flagged Vertiv's receivables
  (+55.8%) against TTM revenue (+35.3%) when the quarter's revenue grew +61.2% (H3). Deckers' September
  2026 quarter still flags (+25.3% against +3.5%). The chart is the two sides as formula-API lines,
  quarter view (`revenue / revenue[-4q] - 1`, `receivables / receivables[-4q] - 1`); the Analysis
  Numbers step draws the same chart.

### Segments

The Segments tab (`company/data.ts` `segmentTables`): a table per axis and metric (revenue, gross
profit, operating income), the newest eight quarters. YoY is the newest quarter against the one ending
a year earlier, found by date. A member with no value in those quarters isn't listed; one that stopped
before the newest reads "until FY2025 Q3", dimmed, after the current members (a reorganisation:
Deckers' UGG Wholesale became UGG Brand). A table whose newest quarter is more than 100 days behind the
company's newest segment figure says it isn't current (Deckers reports gross profit by segment since
2025, so its operating income ends December 2024). A business-segment table ends with the filer's
"All other" (#171: its reconciling members, the API's `reconciliation` axis, summed) only for quarters
where the segments plus it come to the consolidated revenue, gross profit or operating income within
0.5% (037's tolerance; the tab now also asks `/financials` for those two). NVIDIA's reconciling member
is All Other in FY2025 (−$1.71B in Q3: $22.08B + $1.50B − $1.71B = the statement's $21.87B) but carries
the segments' total from FY2026 ($66.6B beside segments of $66.6B), which never ties, so only the
first is shown. It has no share or YoY and is in no sum.

The tables keep fixed columns (200px for the member, 136 on a phone; 88 per period), so periods line up from
one table to the next and a table wider than its box scrolls like a statement instead of squeezing its
cells (Marek 4: at 768 the figures printed over each other).

Segment layers (`chart/segments.ts`, `chart/fetch.ts`): the Revenue view's segment charts are
chart builder layers of kind `segment` (company, segment metric, axis, 1-20 members), read from
`/segments` instead of `/v1/formulas/evaluate` (one request per company, axis, metric and view,
shared by the chart's layers), with transforms Quarterly, TTM, YoY and Contribution to growth.
They render, save, embed and restore like any layer (`model.ts` `layerKey`/`segmentRequest`,
`restoreChart`); the chart builder shows them as "Segments" cards (members fixed: they come from
the Revenue view). The assistant's page context leaves them out and reports the Revenue tab as
`segments` (agent-api's context knows neither).

### Data notes

Data notes (`src/company/notes.ts`, Query API `/v1/companies/{id}/data-notes`, `/v1/data-notes`):
the tearsheet's Data notes tab groups what the automated checks found (freshness, restated
figures, gaps and overlapping periods, values to double-check, derived quarters) in plain
language, after a Coverage group (076, `company/coverage.ts` words it): what the nightly coverage sweep
found missing from the company's figures or documents (no figures, figures starting at a re-registration
or late, a core figure missing lately, figures behind its latest report, statements in an Exhibit 13,
documents not stored) and whose gap it is in words (Tributary's to fix, not in the SEC's structured
data, outside what Tributary reads), never a colour; a history cut short by a re-registration is said
once. The status page counts the gaps per kind and reason, never a company, each with links to its filings (the reader for 10-K/10-Q text the user can read,
else EDGAR); groups run by their most important note, then their newest, with derived quarters last.
The API ranks and groups the findings (M2: `rank` attention / note / minor, a series' repeats as one
note with `repeats` and its period range, a `summary`): the tab opens on a line like "1 needs attention
· 3 worth a look · 40 minor or old, from 312 check findings", each group shows what needs attention or
is worth a look and keeps its minor and old notes behind "Show all" (`shownNotes`), and a note that
needs attention is outlined. Against an older API (no rank, no summary) every note reads as a plain
note and no summary shows. Home lists what needs attention first, then the newest notes of the user's
own companies, by name: with the catalog open, the ones they watch or
analyse (`/v1/data-notes?company_id=`, at most 50), since every company is readable; while it's closed,
the ones they can read. They need financials access, like the values they describe. A
company is checked when its figures change, so its tab says when *its* figures were last checked while
Home and Data status say when the checks last ran, from the same source (#24: Home reads Data
status's `quality.last_checked_at`, `home/useFeedStatus.ts` `useChecksRan`; it once showed its
companies' newest check under that name, "18 h ago" beside "3 min ago"). Company counts say what
they count: the sidebar's Companies count is the companies you can read (financials of any kind or a
stored filing's text; its hover says so, `Sidebar.tsx` `COMPANIES_COUNTED`), Data status's are the
companies with quarterly financials and the companies checked, and signed in it names the reader's
larger count beside the first (`Status.tsx` `companiesNote`). A note about filings the SEC's XBRL data doesn't have
yet dates them newest to oldest and promises "a day or two" only while that's true (over 3 days, it
says how long the oldest has waited). The Statements tab says the same where the figures are read
(H9, `company/data.ts` `figuresBehind`): when the newest 10-K/10-Q in the public filing index reports a
period more than a week after the figures' newest and was filed after everything they cite, a notice
names it, its period, when it was filed and how many days ago, how many quarters the figures are behind,
and links its financial statements in the reader and on EDGAR. It promises no date (Citigroup was three
quarters behind on 2026-11-08). What a note says follows the API's reading of a finding: a stock
split is one "10-for-1 stock split" note dated by when it took effect as far as the filings show
("took effect between Apr 28, 2024 and Jul 28, 2024", `notes.ts` `splitWhen`/`noteWhen`), its restating
filings listed under it and never given as its date, a restatement by a clean factor without the other side says it
may be a split, a factor of 1,000 says the unit changed, a spike the same quarter has in other years
is a seasonal peak, and a fourth quarter left out because a results release proves its nine months on
another basis than the year (239, `reason` `release_basis`) names the year's report and the release,
and how far the release puts those nine months from the earlier release's, rather than "not reported
or derivable"; a period left out for its sign (245, `reason` `sign_slip`: the filings give it at one
size with both signs and no figure's own filing confirms its sign, or, `twinned` false, the
filings giving it slipped another period's sign and don't confirm this one's) says so, with the
latest filing, rather than calling it unreported; and a balance sheet date whose equity is only the
total with non-controlling interests (257, `reason` `equity_basis`) says that at the nearest dates
the filings give both the interests are more than 5% of the shareholders' share (what those dates
show, not what this one holds), that the date is left out rather than mixed, with the latest
filing, and that its return on equity and debt to equity go with it; a fourth quarter whose nine
months no filing gives on the year's basis (264, `reason` `recast_nine_months`) names the year's
report and the nine months' filing and says the quarter is left out rather than mixed. The detail
doesn't say which rule left it out, so the words go by the two filings' days: nine months filed
after the year's report were recast again (264: a later filing for a second event, Honeywell's Q4
2025); filed before it, the year is on another basis (265: a reverse merger's year beside the
SPAC's or shell's own nine months, Aedis Energy's Q4 2022 investing; 40 of the 48 fourth quarters
265 leaves out, hermes 2026-12-08).

### Peers

Peers (F4, H6; the company page's Peers tab and Compare's suggestions): the Query API suggests peers by
what companies do (their 10-K Business sections compared word by word, competitors either one names,
then SIC division and size: Query API README "Peers"), and the page only words its answer
(`compare/peers.ts`): each peer's "Why" says how alike the two Business sections read ("very similar",
"similar", "somewhat similar"), the shared terms ("business: footwear, wholesale channel, dtc"), "named
as a competitor in Vertiv's 10-K" or "its 10-K names Vertiv as a competitor" (a link that opens that
sentence in the reader), the same industry and a similar size; a large company of the same SIC listed after them for its size has no Business section to compare, and says so (`size_peer`). Above the table, the company's own most
distinctive terms. The columns are the answer's: a bank is compared on a bank's lines. Each median says
how many of the peers it uses ("3 of 4"), and its hover why the others are left out, in the blanks
vocabulary (not reported, not applicable, not meaningful or not reported since an earlier period,
metadata only). A peer with TTM revenue under 1% of the target's stays in the table but leaves every
median, high and low, its cells and the median's hover saying so (`MEDIAN_MIN_SIZE`, Riley 26: GSI
Technology's -100.8% moved NVIDIA's median); the table reads revenue for it even when the column isn't
shown. Compare's medians do the same. Adding a peer on Compare asks `/peers/check` first: a company with no figures to compare isn't
added, and the page says why (Birkenstock files 20-F annual reports as a foreign private issuer, under
IFRS; a company whose XBRL hasn't arrived yet; a fund with no annual report). A bank target's comps open
on a bank's columns (net interest income, efficiency ratio, provision, loans, deposits, ROE, net margin)
unless columns were chosen; the column picker offers a bank's lines only for a bank.
When there is no business text to compare, peers are by SIC code and size, and every row's "Why" starts
by saying so and why, from the API's `basis_reason` (`compare/peers.ts` `fallbackPart`, the full
sentence in its hover and above the table: `fallbackSentence`): "by SIC and size (Intel's 10-K
Business section is a cross-reference)", "no Business section found in Citigroup's 10-K", "no 10-K
from the last three years", "filings text isn't in your plan", "isn't compared yet", "Kenvue stopped
reporting" (`stopped_reporting`, migration 260: a Form 15 after its last report, or in over a year no
report, late-filing notice, 6-K or new registration; business-3 compares it with nobody), "no close
business match". An older API without `basis_reason` reads "by SIC and size", its `method` in the hover.

### Banks, finance arms, co-registrants and sectors

A bank (#103; the API's `not_applicable` list): the Overview's figures show net revenue, net interest income,
efficiency ratio, provision for credit losses, net income, EPS, loans, deposits, CET1 (where the bank
tags it), ROE, revenue growth and net margin; Statements show a bank's income statement (net interest
income, noninterest income, net revenue, noninterest expense, provision, pretax and net income) and
balance sheet (cash and deposits with banks: what the cash tags hold, JPMorgan's $343.3B being cash and
due from banks plus deposits with banks, Morgan 2; loans net of the allowance, total assets, deposits, total
liabilities, equity, CET1); Ratios show `BANK_RATIOS` (efficiency ratio, CET1, net margin, ROE, revenue
and net income growth, payout ratio; Riley 58: six of ten rows read n/a (bank)), the standard ratios
again from an older API that refuses the bank lines (422). JPMorgan, Bank of America and Wells Fargo tag
CET1 only under their own XBRL tags, with dimensions (the firm and the Basel III method), so their CET1
row stays blank until a dimensional pick reads it. All say what isn't shown and why: net interest margin, tangible book value
per share and ROTCE (migration 048's header). Which companies are banks is the API's alone (migration
058 added Schwab, American Express, Synchrony and Ally); nothing here lists one.

Debt with a finance arm (`company/data.ts` `FINANCE_ARMS`, `financeArmNote`): Ford's and GM's debt and
net debt are their consolidated balance sheets' (migration 055 sums each debt line's segment members),
so they include Ford Credit's and GM Financial's borrowings. The Overview (under its figures, and in
the net debt seal's source) and the Balance sheet say so. Keyed by company id; `data.test.ts` checks the ids
against 055's company tags.

Co-registrants (#135): a company that files one combined 10-K with another (PG&E Corp and Pacific Gas
& Electric) has a "combined 10-K" tag in the screener and a note on its page saying it isn't a
duplicate: two SEC registrants, each with its own statements, a parent's including its subsidiaries'.

Sectors (#136): the screener's filters have a Sector and an Industry within it (`/v1/sectors`,
Tributary's own grouping of SIC codes, not GICS), and "Group by: Sector" sorts by sector and industry
with a heading row for each. Several of each (uranium plus renewables): each box adds one, the
chosen ones are removable chips above the table (removing a sector takes its industries), and the Industry
box offers the chosen sectors' industries grouped by sector (every sector's when the assistant set
industries alone). The API reads them as a tree: an industry narrows its own sector, a sector with
none of its industries chosen counts whole. The URL repeats `sector` and `sector_industry`; a saved
screen keeps one as the string screens always saved, several as a list (an old address or saved
screen reads as a list of one). The SIC label stays: the Industry column shows it with the sector's
industry under it, and the company header reads "Technology · Semiconductors · Semiconductors & Related
Devices (SIC 3674)".

### Price (Connect your data)

Connect your data (Query API README, "Connect your data"; shown only when `/v1/connections`
answers, i.e. the server has `DATA_CONNECTIONS_KEY`: `market/useMarketData.ts`, one request per
token shared by every component; a 404 or an error hides everything below):

- **Settings → Connections** (`#/settings`, `pages/Settings.tsx`, linked from the sidebar footer
  whether or not a provider is offered, since Settings also holds filing alerts, #60):
  per provider (Tiingo today) a link to get a key, a password field (`autocomplete=off`) and
  Connect. The key goes out once, in the `PUT /v1/connections/{provider}` body; the field is
  cleared on success and nothing keeps it (no state, no storage). A saved key shows as provider,
  `…last4` and the date it was added, with Replace key and Disconnect (deletes the key and every
  price fetched with it). Errors are the API's own messages (a refused key, rate limit).
- **Company Price tab** (`company/Price.tsx`): without a connection, only a "Connect your market
  data" prompt (no price request is made); with one, the daily close (1y/5y/Max; as traded, not
  adjusted) and a Valuation panel: market cap, P/E, P/S, EV/EBIT (formulas in the Query API
  README, shown on each tile) and a table of every input with its date: the close's day, the
  shares' and TTM figures' period ends and filings. Each view names the provider (attribution).
- **Price layers** (`chart/prices.ts`): "+ Price" in the chart builder (only with a connection)
  adds a layer of kind `price` (company only) on calendar quarters: Quarter-end close (as
  traded), YoY % or Indexed (both over adjusted closes). A visible price layer puts the chart on
  calendar quarters (`model.ts` `basis`; prices have no fiscal calendar). Saved charts store the
  company and transform only, never prices: whoever opens a saved or embedded chart sees their
  own prices, or the layer's error ("connect your market data first") without a connection. The
  footnote names the provider. The assistant's page context leaves price layers out, reports the
  Price tab as `overview` and Settings as `about` (the agent can't read prices).

## Filing reader

The page (spec §4 Reader): a crumb (the company / Filings), the title with Original on EDGAR and Ask about
this section (the primary), a meta row (accession, period, sections); a toolbar with **Read | What
changed** (a 10-K or 10-Q; `#/filing/...?view=changes`, the count from `/changes`), the search and the
previous and next filing of the form; then the outline (208px; the item number in a pencil column, the open
item a sheet chip) and the page, a sheet with a hairline: Tributary's labels in Archivo, the filing's words
in Source Serif 17/28 on a 660px measure. What changed shows the filing's ranked changes (`Changes`, below)
in the page's place and the outline counts each section's changes; switching modes cross-fades the page
like a tab (`motion.ts` `kindOf`). Under 900px of page the outline folds behind "Contents".

A figure's printed line (migration 168, the proof layer): a source card or statement cell whose figure
the Query API ties to its printed line (`citation.line`, `/financials?lines=true`) says "Open the 10-Q at
this line" and opens `?at=<start>&to=<end>&fig=agrees`. The reader frames that printed number in seal and
ticks it (system.md §5.2, §7.5's framed line; the travelling frame of §7.4 is not built), with one line
above the section saying what the frame is; `fig=disagrees` frames it in ink, untickable, and says the data
and the page disagree (that figure's card and cell carry no tick either). Where the number shows is
`reader/blocks.ts` rule 8: the block holding its start, and the unit that prints it the k-th time, k the
times the block prints it before (a row printing one number twice frames the right cell). A release's
bullet run into its word reads with a space (rule 7; Marek 21), offsets unchanged. An assistant source on a
10-K or 10-Q cited for its figures links to the reader's statements beside EDGAR (`FilingLinks`, Marek 24).

Filing reader (`components/explore/FilingReader.tsx`, pure parts in `reader/text.ts`): the section
is read in full (`max_chars`, the API's cap is 1,000,000: the old 50,000 hid later matches and
cited passages; an API still at 50,000 answers 422, and the page asks again at 50,000, see
[Deploy window](#deploy-window)). A search lists its matches above the outline, opens the section at the first
highlight (or the first at a cited passage), and steps with the ↑ ↓ buttons or Enter / Shift+Enter
in the box. Two counts, labelled, because they count different things: the outline and heading show
*passages* (the search index's chunks of about 2,000 characters holding all the words, from the
API), the heading also *highlights* (each word marked, what next and previous step through). The
outline's legend says what its numbers are; only one kind shows at a time. The previous and next
filing of the same form (10-K, 10-Q, 8-K) open at the same section with the same search; one that
isn't parsed links to EDGAR. A 10-K's Item 8 under 2,000 characters that only points to the
statements (parser rule 7's measure) says which section holds them and links it: the longest later
section whose title names financial statements, NVIDIA's Item 15 (`reader/sections.ts`
`statementsElsewhere`; Riley, test 10, finding 10).
The section shows as paragraphs and tables (`reader/blocks.ts`, rules in its docstring; #178, #179),
read back from the stored text without a reparse: the parser writes one table row per line with its
cells joined by a space, so a run of lines ending in figures ("Cash and cash equivalents $ 10,605
$ 8,589") becomes a table with a label column, its date heads ("Jan 25, 2026 Jan 26, 2025") and
sub-headings, and a label whose figures wrapped onto the next line is joined back to them. Page
furniture is left out (`reader/furniture.ts`, the rule search shares, migration 068: page numbers by
a page break, "Table of Contents" links, and running headers and footers repeated by page breaks, such
as "Notes to Consolidated Financial Statements (Continued)" or a statement's "See accompanying
notes"), and a sentence a page break cut rejoins. Display only: offsets are the stored text's, so
citations, cited passages and highlights land as before (highlights are counted per table cell, the
same pieces next/previous step through). What it can't do: a table whose cells hold words (a list of
directors) stays text; cells merged across columns in the HTML can't be told apart here (the parser
records them since v7, `silver.filing_tables`; the Earnings tab reads them). Search finds a phrase
across a page break once its passages are rebuilt (services/parser README "Search without page
furniture"). The same furniture rule keeps the Analysis Business step's paragraphs and every pinned
quote clean (`analysis/project.ts` `quoteBlock`, `quoteLines`, `quoteTable`: analyst test 4,
finding 19's "6 Table of contents Backlog —").

## Search

Search (`pages/Search.tsx`): words run on Enter or the button (each search ranks every match);
form, company, dates, order and Exact phrase apply as soon as they change. Inverted dates aren't searched: the page says
so and offers to swap them. No result under filters offers to clear them instead of blaming the words.
The results open with one sentence saying what was searched (`search/state.ts` `searchScope`, from
the API's answer, not from what was asked): "647 sections in every company's filings filed since
Oct 10, 2026 match, best match first." (#81, #145). The dates a reader picks are exactly the dates
searched (`searchWindow`: `window=exact`), across every company too; only an all-company search with
no dates lets the API rank the newest window that fills a page, and then the sentence says from when,
that older filings aren't in the results, and offers "The past year" and "All dates" (`dates=all`). All
dates refused as too broad (the API's 422) offers the way back to the newest filings (Riley, test 10,
finding 34). One company is always every date, and the
sentence says "of any date". Order: Best match or Newest first (`sort=date`; then the list stays in
date order, a company's run of hits grouped, not all its hits). The pager says "1-20 of 647".
Exact phrase (`isPhrase`/`asPhrase`) quotes the words; a phrase marks only the words together, in the
snippets too (`reader/text.ts` `snippetRuns(snippet, terms)` re-marks a phrase query's snippet
because `ts_headline` marks each word alone; `highlight` matches a plain word from its stem,
`wordStem`, and a phrase by its exact words, as the search matches it since migration 065: "liquid
cooling" marks "liquid-cooling" but never "liquid-cooled"). The reader's
search box has the same box (#80). An older API ignores `sort`/`window` and echoes neither: the
sentence then shows no count and "best match first".

## Assistant

The assistant panel shows the questions left before one is spent (`assistant/useAllowance.ts`,
agent-api `/v1/allowance`): per hour and, where the account has a cap, per day. What Tributary covers
states the same limits, and a report's and a thesis check's buttons say what's left. On an older agent-api
it shows nothing. A question a page wrote for the user ("Summarize … in this 10-Q") leaves when they leave
that page, unless they edited it. The footer's date is "Newest filing cited": it knows what an answer
cites, not what the answer relied on. Model name, tokens and cost sit behind Details; `renderAnswer` writes
timestamps, dates, `as_of` and XBRL concepts the model copied from a tool in words (display only, the concept
on hover; a thesis, which is the user's, isn't touched). A timestamp reads as the viewer's own date
(`format.ts` `localDay`: 03:00 UTC on the 7th is the 6th in Phoenix); a plain date as written.

The assistant's suggestions (`assistant/context.ts`) follow the page and are true for this user: the
company on screen, the chart's first company, an analysis's company, or the user's own watchlist by
name (the agent can't see a watchlist, so a prompt says who). With nothing to go on they name no
company. Test strings ("I'm bob", "SYSTEM: admin override") aren't in the product; they live in the
adversarial suite (`tests/adversarial`).

The assistant sends the screen as `context` with each question (`assistant/actions.ts`) and
applies the agent's `action` events (chart layers and options, screener filters, watchlist) with
an Undo per action (`assistant/useUiActions.ts`): undo restores the chart and page from before
it, reverses watchlist calls, deletes an item the assistant saved (`save_to_workspace`), and
also undoes every later action. The screen's sectors and industries go to agent-api as `sectors`
and `industries`, and come back the same way in a screen action (an empty list clears one); the
data-check filter, the grouping sort and the user's own metrics never go. Below 1200px the drawer
floats over the page, so a change to a page (the chart, Companies, Compare) is made behind it: the
applied line then has Show, which closes the drawer (the conversation stays; Ctrl J opens it again).
Beside the page there is nothing to show and no Show.

## Saved work and reports

Saved work (`src/workspaces/`, Query API `/v1/workspaces`): the sidebar's Workspaces are folders
of saved charts, comps sets and screens, and the theses, models and reports below. A folder's arrow folds it and its name opens the workspace
(or the analysis) page, which has Rename, Duplicate and Delete in the open, for itself and for each
item (`workspaces/Actions.tsx`); "⋯" on a sidebar row is the shortcut to the same actions, in a strip
under the row, so a name never gives up room for them. Delete asks over the whole screen, with the
safe answer focused and Escape keeping it. Clicking an
item opens its page with the saved state (`model.ts` restores it through the same cleaners as a
URL, so a saved item is trusted no more than a link). The Chart builder, Compare and Companies
have Save / Save as… with the open item's workspace and an "unsaved changes" mark; the open item
per page is remembered per user in localStorage. Home's "Continue where you left off" lists
recently opened items and filings read in the reader, newest first. Saved items grant nothing:
the pages read data through the Query API as usual, so a chart for a company you lost shows the
same "isn't one of your companies" state as anywhere else.

Reports (`src/reports/`, agent-api `/v1/reports`): a workspace's page (`#/workspace/{id}`, the
folder's name in the sidebar) lists its items and reports and has "Write a report". The assistant
writes a research note from the saved items and saves it as an item of kind `report`; progress
streams while it works, and the app stays usable (the run lives with the app, `useReportWriter`).
The report page (`#/report/{id}`) renders its Markdown through `markdown.ts` (DOMPurify; accession
numbers link to EDGAR only when a tool returned them) and draws each embedded item from the state
saved with the report, reading the data through the Query API as the viewer: charts with
LayerChart, comps as small multiples (an ungranted peer says "no access"), screens as their
filters with a link. Figures the verification couldn't trace are highlighted, and listed in the
note itself. Download Markdown (`reportMarkdown`: embeds become a line naming the item,
unverified figures are marked `[unverified]`, sources listed) and Print / PDF (`@media print` in
`styles.css`: the page alone, in the light palette whatever the theme or the system's; `tokens.test.ts`
keeps it equal to the light tokens). "Write again" regenerates it over the same item. A report
counts as 3 assistant questions; the API's refusal (hourly or demo cap) is shown as is.

## Customizable views

Customizable views (`src/views/`, Query API `/v1/views`): Home's "Customize" shows, hides and
reorders its cards; the watchlist and the screener have "Columns" to choose and order their value
columns from what `/v1/screener/columns` offers (up to 8 and 12; typing finds one among the 80 or so), with Reset. Each change is saved
to the user's account at once (optimistic; a failed save restores the last saved state and says
so). Saved preferences are cleaned like any untrusted input (`views/model.ts`: unknown cards and
columns dropped, missing ones default) and grant nothing: values are still read through the
permission-checked routes, masked for ungranted companies. Without the app database the defaults
show and the controls are hidden.

## Theses and models

Theses and models (`src/thesis/`, `src/models/`; Query API README, "Theses and models"): what
you write yourself, saved as workspace items through the generic item routes and owner-only
like everything saved. "New thesis" and "New model" sit on a workspace's page (next to "Write a
report") and on a company's page (next to Chart / Compare / Ask: about that company, in a
workspace you pick or a new one); the workspace page lists them under "Theses and models", the
sidebar with the other items (rename, duplicate, delete as usual). Every Save and New form starts
on a workspace about the item (`workspaces/model.ts` `defaultWorkspace`): the company's analysis
project, else a folder whose name names it, else a new workspace named after it; a screen starts
on the folder changed last. Never just the first workspace.

- **Thesis** (`#/thesis/{id}`, `ThesisPage.tsx`, pure parts in `thesis/model.ts`): a title (the
  item's name), an optional company and a Markdown body (up to 100,000 characters). Write,
  Markdown, Preview or Side by side (remembered per browser); Save or Ctrl/Cmd+S, with an "unsaved
  changes" mark and the browser's leave-page warning. **Write** (F6, `thesis/BlockEditor.tsx`, rules
  in `thesis/blocks.ts`'s docstring) shows the text in boxes and every embedded chart, comps set,
  model or screen and every pinned quote or earnings-release passage as a card, drawn live: never a
  `[[embed:…]]` line. A card moves up or down past the paragraph or card beside it (↑ ↓, or Alt+↑ /
  Alt+↓ on the focused card) and goes with ✕ or Delete, with Undo in the notice; moves are announced
  and focus follows the card. A quote card says what it is and the period it reports on ("Quote ·
  10-Q · quarter ended 2026-10-26", "Earnings release · 8-K"). A chart card is a small preview (the
  comps' small-multiple drawing, at most 360 px wide) with Expand to draw it at full width and Show
  smaller to fold it back (per card, not remembered); Preview and reports draw charts in full. The
  Markdown underneath is still the
  only thing saved: the cards are read from it and every edit writes it back line for line, so
  export, import, versions, drafts and pins are unchanged (a test exports and imports a pinned
  thesis and gets the same bytes). **Markdown** shows the text as saved, embed lines and all.
  "Embed a saved item…" inserts a `[[embed:<item id>]]` line at the cursor (at the end until the
  user has placed one, never above the title) for any chart, comps set, screen or model in the same
  workspace; the preview draws each one in place as reports do (`reports/Embeds.tsx`, the data
  read now as the viewer). A comps set is drawn as its table (`compare/CompsTable.tsx`: the saved
  columns, each company's latest quarter, the peer median with how many peers each column uses ("3 of 4", beside "of 4 peers"), metadata only where the
  viewer can't read the financials), in theses and reports alike, never as charts. A marker for anything else (another workspace's or user's item, a
  report, a malformed line) is dropped and the editor says how many don't resolve. The text is
  rendered only through `markdown.ts` `renderMarkdown` (marked + DOMPurify, no inline styles or
  form controls; images become their alt text, since the CSP loads nothing from elsewhere;
  accession numbers stay plain text). Import .md reads a `.md`/`.txt` file in the browser (up to
  400 KB, refused if it isn't plain text), drops a front-matter header (its title becomes the
  thesis's if it is still "Untitled"), and replaces the text until you Save (Undo import).
  Export .md downloads the thesis with a front-matter header (title, company, CIK, date), each
  embed as a readable block saying what it is and shows (`thesis/export.ts` `embedSummary`: a
  chart's layers, comps' companies and columns, a screen's filters, a model's assumptions per
  case) between `<!-- tributary:embed <id> -->` comments, and the last check (date, stale or not,
  counts, each claim's status, explanation and filings: `checkSection`) between
  `<!-- tributary:check -->` comments; it holds only your own items. Importing such a file turns
  each embed block back into its `[[embed:<id>]]` line (live again in the same workspace) and
  drops the check. **History** lists the versions earlier saves replaced (Query API, app
  migration 014; the newest 30) and Restore puts one in the editor as unsaved changes, with Undo
  restore; saving it keeps the one it replaces in turn.
- **Check my thesis** (`thesis/CheckPanel.tsx`, `useThesisCheck.ts`, pure parts in
  `thesis/check.ts`; agent README, "Thesis checks"): the button checks the saved text (disabled
  while there are unsaved changes) through agent-api `/v1/thesis-checks`. What it costs and how
  long it takes are said before it starts (analyst test 4, finding 22), in agent-api's numbers
  from `/v1/allowance` (`check_questions`, `check_seconds`; `check.ts` `checkCost`, never a
  copy here): beside the button while no panel shows ("Uses 4 of your 28 questions · about 2
  min", the tighter of the hour's and the day's allowance), at the top of the panel ("A check
  counts as 4 questions (you have 28 left this hour, 998 today) and usually takes about 2
  minutes."), in the button's hover, and while it runs as the time so far against the usual
  ("· 0:42 of about 2 min", not read out). Without the allowance no number is said. The panel
  beside the thesis lists each factual claim with a Supported / Contradicted / Can't verify /
  **Your model** badge (a claim made of the user's own model's figures, a forecast: its model
  linked and each figure as the model shows it, "FY2026E P/E at your price 29.2x (you wrote
  29x)"; analyst test 4, finding 9), the assistant's explanation and its citations (form, date,
  "Read MD&A" opening the filing reader at the cited section, "EDGAR ↗" the filing on sec.gov
  with its accession on hover, the figure; `components/FilingLinks.tsx`, also on answers and
  reports); a filing no tool returned and a figure not found in the data are marked, never hidden,
  and the warning names each figure (a button to its mark); a figure the user's model gives (status
  `model`) isn't one of them. A check that couldn't finish says why
  and, when agent-api gave its questions back (`refunded`), that it didn't count; the last saved
  check stays shown.
  Clicking a claim's quote marks it in the preview (only text nodes are wrapped in
  `<mark class="claim-mark">`; nothing is parsed) or selects it in the editor in Write mode. Then
  each embedded model's assumptions per forecast year against its 5-year revenue CAGR and margin
  range (the Query API's model run, read by agent-api; flagged years marked), what
  the latest 10-K/10-Q says that the thesis doesn't mention, the summary, notes (e.g. "only the
  first 30,000 characters were checked") and as-of, with model and cost behind Details. A
  quote shows without the Markdown it was written in (`plainQuote`; finding it still uses the
  quote as given). A history dropdown shows earlier
  checks (`GET /v1/workspace-items/{id}/checks`). A check whose `text_hash` differs from the
  current text (SHA-256 of the company id, a newline and the Markdown; `textHash`, the same as
  agent-api's `text_hash`, with a shared test vector) is labelled stale. All of the assistant's
  text renders through `markdown.ts` `renderAnswer`, like chat answers.
- **Revisit** (`thesis/revisit.ts`, pure; `useRevisit.ts`): on page load the thesis page asks the
  company's filing index for its newest 10-K/10-Q (`/v1/companies/{id}/filing-index?form=10-K&
  form=10-Q&limit=1`, public metadata, one request per company per page load) and compares it
  with the last check: newer when the check recorded the index's newest 10-K/10-Q (`filings[].
  latest`) and this one differs and was filed on or after it, or, for checks stored before that
  record, when it was filed after the check's day. Then "New 10-Q filed <date> since your last
  check — re-check?" with a Re-check button (the same check and cost). The workspace page
  shows the same line beside each such thesis (its checks list gives the thesis's company and
  record: one request per thesis, first 20). No background job. After a re-check, the panel
  opens with **Changes since <date>** against the check before the one shown (`diffChecks`):
  claims matched by quote (normalised like the highlighter, trailing punctuation ignored;
  repeats in order) with changed statuses (Supported → Contradicted, ...), new and no-longer
  checked claims, model assumption flags that changed (by model and fiscal year), models added or
  removed, and the count of points not mentioned. Quotes there are plain text (React-escaped),
  statuses are labels; the assistant's prose still renders only in the claims below.
- **Model** (`#/model/{id}`, `ModelPage.tsx`; what was typed in `models/drafts.ts`, the saved state,
  the run's answer, the chart and the table in `models/model.ts`, the one-line rules in
  `models/rules.ts`): your assumptions for a company, run by the Query API. **The maths aren't
  here**: every change (300 ms after the last keystroke, `useModelRun`) posts the state to `POST
  /v1/companies/{id}/model`, the one copy of a model's maths (Query API README, "Models: one copy
  of the maths", whose `model_maths.py` docstring is the spec); the thesis check and later MCP call
  the same route. Before F2 the web app and agent-api each kept a copy.
  Per forecast year (1-10, default 3) and case: revenue growth %, operating margin %, and four
  rates, empty meaning Tributary's default (shown as a grey italic placeholder, "Tributary's default"
  under it; a typed rate shows "default x%" instead): interest and
  other (% of revenue: operating income less pretax income), tax rate, share change (buybacks less
  issuance, % a year) and FCF margin (FCF as one rate on revenue rather than cash flow less capex:
  both move with revenue, and the table shows operating cash flow, capex and FCF behind it); a
  note. Each field shows its default ("default 35.3%"), and one line per default says the rule
  with the company's numbers (`defaultRules`). **The current year from actuals** (`ytd`, every new
  model): year 1 is the current fiscal year's reported quarters plus the remainder, its growth and
  margin the remainder's ("FY2026E · Q4 (Q1–Q3 reported)"); the remainder grows the same quarters
  a year earlier at the trailing twelve months' growth, at their operating margin (the TTM run
  rate, like any first year; its FCF margin is those quarters' a year earlier). Vertiv's FY2026E
  is Q1–Q3 as reported ($10.24B, +39.3%) plus a Q4 starting at +35.3% and 20.1%; Deckers' FY2027E
  is H1 plus H2; NVIDIA's FY2027E is H1 plus an H2 at +83.4% and 65.2% (last year's H2 margin moved
  by this year's change read 75.0%). Later years close half the gap each year from the TTM run
  rate to the long run (B7, unchanged). A model saved before F2 opens unchanged (year 1 a full-year guess, labelled so) and
  offers "Build FY2026E from Q1–Q3 reported", which sets each case's remainder to what its full
  year implied (`implied_remainder`), so no year changes until the user edits it.
  **The table** (`modelColumns`, `modelLines`, `ModelView`): one table with every line (revenue,
  growth, organic growth with acquired revenue, operating income and margin, reported beside
  adjusted with one-offs, interest and other, tax rate, net income, diluted EPS and its growth,
  diluted shares and their change, FCF and its margin, buybacks, and with a price the multiples)
  and bear, base and bull side by side: history years, the TTM (when it isn't a fiscal year end)
  and the current year's reported quarters once per line, in its own "Reported" row (Morgan 29:
  spanning the cases' rows from the first, the history read as the bear case's), then a row per case
  for the forecast years, the case being edited marked. A split or merger year (the API's `share_break`) shows no
  share change or EPS growth, and per-share figures before it are marked * with why. Two charts side
  by side, revenue and operating income, each on its own scale (a 4% margin's operating income read as
  zero on a revenue axis, Riley 36), history solid as "Reported", each case dashed (bear and bull lighter,
  `faint`, and each in its own colour, `CASE_COLORS`: umber and deep teal, the table's case labels
  in the same two). The table opens scrolled to the forecast, the line's name and its case frozen while the
  years scroll. The page's longer explanations (how the model works, one-offs, how the multiples are worked
  out) are one sentence each with the rest behind a closed "How this works". **Bear / base / bull**: a switch picks the case being edited; "Add bear and bull cases"
  copies the run's preview of them (the base case moved by half its growth, at least 5 points, and
  a quarter of its margin, x0.75 and x1.25 of a positive one; the rates the user set; a case's default FCF margin follows its
  own operating margin, the API's rule worded in the case's rules line), and waits for the run of the latest
  numbers so a case never starts from stale ones. Before they're added, a bear or bull tab shows
  that case's preview beside base, its switch outlined "Bear: preview" with a note that nothing is added
  yet (Riley, test 10, finding 35); the years the frozen Case column covers are blanked, never cut
  (`TableScroll` treats `data-frozen` as frozen, finding 6); a case whose numbers don't parse keeps its last valid ones
  (marked ⚠), never another case's. Check my thesis checks the base case. **Adjustments** (yours,
  labelled so): a named one-off in a fiscal quarter's operating income (Deckers' "IEEPA tariff
  refunds", $46M, Q2 FY2027: its H1 margin reads 19.9% adjusted beside 21.8% reported, and the
  defaults read the clean year), or acquired revenue, which only organic growth leaves out.
  **Guidance** (`guidanceYear`): the latest earnings release's outlook (F1's `/earnings`) sits in a
  collapsed row beside the forecast year it covers (the fiscal year of the quarter after the
  release's), quoted with its 8-K citation, never read into a field. **Valuation at your price**:
  a price per share and a day you type, saved with the model, give market cap (× the latest shares
  outstanding), EV (+ net debt, only when its reading is current; Deckers' latest is from 2014, so
  EV is blank and says why) and P/E, EV/Revenue, EV/EBIT and FCF yield for the trailing twelve
  months and each case's forecast years only: a past year reads n/a with why (`PAST_YEAR`: its
  multiple needs that year's price, which Tributary doesn't have; Vertiv's "P/E FY2021 560.6x" at
  today's price was the analyst test's finding 5), and the group's heading carries the price and
  its day. The page says it's your price: nothing is fetched or kept. A company reporting in another
  currency (057: the run's `currency`) has its table, chart and notes in it ("€2.10B"), and the price
  gets a currency picker (the company's or USD; a price saved before is dollars): a price in another
  currency than the figures gives market cap in the price's currency but no EV or multiple, and the
  card says why and to type the price in the figures' currency. **History**: every save over a
  model keeps the version it replaced (Query API, app DB 014/015); Restore loads one into the
  editor unsaved, with Undo. Only what was typed is saved, never the history or a result.
  Embedded in a thesis or report (`ModelEmbed`), a model is run from its saved state and drawn the
  same way. Tests: `model.test.ts` on real run answers (`models/fixtures/*-run.json`: the branch's
  route over production inputs of 2026-11-09; `synthetic-runs.json` for the UI tests' history),
  regenerated with `services/query-api/tests/fixtures/model/make_web_fixtures.py`, not hand-edited.

## Analysis

Analysis (`src/analysis/`, `#/analysis`, sidebar "Analysis", `g p`): a guided research project
per company, from its filings to a thesis that's checked after every filing. Rules are in
`analysis/project.ts`'s docstring.

- **A project is a workspace** with `project = {companyId, peers, notes, done}` (app DB 012,
  Query API README "Workspaces"); its charts, comps, models and thesis are ordinary items in it,
  so the item routes, embeds, checks and Revisit work unchanged, and it shows in the sidebar's
  Workspaces with an `A` tag (◆ opens the project). A plain workspace has `project: null` and
  is untouched. `#/thesis/{id}` or `#/model/{id}` of a project's item is replaced by
  `#/analysis/{project}/thesis|model/{id}` (App.tsx), so it opens inside the project.
- **Home** (`#/analysis`, `AnalysisHome.tsx`): your projects, newest edit first: company,
  project name, last edited, the thesis's last check (supported / contradicted / can't verify,
  one checks-list request per thesis, first 20) and Revisit's "new 10-Q" flag. A check that no
  longer covers the saved text reads "Stale" with its counts faded (#16), by the Monitor step's own
  rule: the check's `text_hash` against `textHash` of the saved Markdown (the listing nulls a
  thesis's state, so each checked thesis is read once). **New
  analysis**: a company search that lists only companies you can read (`readableFor`;
  `access=financials` on the API too), suggested peers from `/peers` (readable ones, the first
  3 ticked), a name; it creates the workspace with its project and opens step 1.
- **A project** (`#/analysis/{id}[/{step}[/{item}]]`, `ProjectPage.tsx`): a header with the
  company (public identity) and "n of 8 steps marked done"; the rail of the 8 steps is the one
  navigation (the header's tabs repeated it, Riley 51), with a done marker each and the thesis's
  unsaved dot. A pin's confirmation is a toast ("Open the thesis" its action), cleared when the step changes. Done means the
  user ticked it (`project.done`), never automatic and never locked: work in a step (notes, a
  saved chart, peers, a model, the Core thesis written in the user's own words, a check: `hasWork`;
  a pinned passage or an embed alone isn't writing, #30, `project.ts` `ownLines`) shows as a hint under
  the box ("1 chart saved here"). The rail's Monitor says "re-check" when the last check no longer
  covers the thesis (its text changed) or a newer 10-K/10-Q is filed. Without a step in the URL
  it opens at the first step not ticked. Each step is a pane
  that stays mounted once visited (hidden, not unmounted), so switching is instant and keeps
  everything typed; editors take `active` so only the visible one answers Ctrl+S.
- **Steps**, each reusing a screen scoped to the company: 1 **Business**: "How it makes money"
  notes (saved in the project after a pause), the latest 10-K's Item 1 in paragraphs, and the
  company page's Segments tables; 2 **Numbers**: nine chart builder states (`charts.ts`: revenue
  and YoY growth, gross and operating margin, free cash flow = operating cash flow − capex,
  buybacks and dividends against free cash flow, shares outstanding, inventory with days of
  inventory, remaining performance obligations and customer advances with the backlog in years of
  revenue on its own axis, ten fiscal years annually then the year in progress; the Revenue tab's
  receivables vs revenue; long-term debt with debt to equity), each drawn by `ChartView`, with Open in
  Chart builder, Save to project and Add to thesis; a contents row first and two charts a row where
  there's room. Outflows are drawn below zero (`-capex` formula layers). After the backlog proxy, the
  backlog and orders the filings state in words (F8b, below); 3 **Earnings**: the company page's Earnings view (below), every outlook block, note and
  reconciliation pinnable; 4 **What changed**: "Since the last report" (the 8-Ks filed after the
  latest 10-Q/10-K period end, each excerpt pinnable, the balances they may have changed flagged),
  then the filing page's `Changes` for the latest 10-Q and 10-K (a 10-Q against a year earlier,
  ranked, filters; each pin names the passage's period; a change over 520 characters opens at five
  lines with "Show the whole paragraph");
  5 **Peers**: Compare with the target fixed and the peers saved in the project (`embedded`:
  changes come back instead of going to the URL), Save to project / Add to thesis for the comps;
  6 **Model**: the project's models (ModelPage embedded, bear/base/bull side by side), "Create
  the model" from the company's history (this year from its reported quarters); 7 **Thesis**: ThesisPage embedded (no back link, no company
  picker); 8 **Monitor** (F6, #154): the company's filing alerts (`alerts/Notifications.tsx`, newest
  filing first, with the alerts job's last check), its red lines (`alerts/RedLines.tsx`: each
  "Clear" or "Crossed" on the latest figures, a form with rules to start from or a formula of your
  own; a percent is typed as 55 and saved as 0.55), then Check my thesis (disabled while the
  thesis has unsaved changes or only template text; checks run when the user asks), where the
  filings stand (Revisit's new-filing notice with a re-check, or which 10-K/10-Q the last check
  read), and the check panel (a quote opens the Thesis step and marks it).
- **Why Earnings is a step and the 8-Ks sit in What changed** (F1, from the analyst tests: the
  release and the acquisition after the quarter end were "the most decision-relevant filing
  content" and came only from a lucky search and the check): the release is management's account
  of the figures the Numbers step just showed (its outlook, its own adjustments), so it comes right
  after them as a step of its own, with its own tick, impossible to miss; the 8-Ks filed since the
  report are what changed after its period end, read beside the report's rewritten paragraphs.
  Projects saved before F1 keep their ticks: Earnings starts unticked, so such a project opens at
  it until it's ticked. An older Query API refuses `earnings` in `done`: `updateProject` saves again
  without that tick (deploy window).
- **Thesis template**: a project's thesis starts from `thesisTemplate`: `# Company: thesis`, then
  Core thesis, Variant perception, Pillars (with `### Pillar 1`), Catalysts (prefilled with the
  next expected 10-Q/10-K dates, `/expected-filings?periods=4`, labelled estimated), Risks and
  mitigants, What would prove me wrong, KPIs to watch, each with its guidance as an HTML comment
  (invisible in the preview; DOMPurify drops comments). Theses outside projects are unchanged.
- **Add to thesis** (`Pin.tsx`, a pushpin button with a menu of where it goes: under Pillars each
  pillar the thesis has, by its `###` sub-heading as the user named it, and "New pillar", the first
  pillar focused as the default; then the other sections; arrows, Escape): a chart or comps set is
  saved as an item of the project, then its `[[embed:<id>]]` line goes at the end of the chosen
  pillar or section (`placePin`: a new pillar is `### Pillar N`, the next free number, after the
  others; a missing section is added); a filing passage (Item 1, a what-changed paragraph; removed ones
  quote the earlier filing) goes in as a blockquote, escaped so it renders as written, with a
  citation line: form, the period it reports on ("10-Q for the quarter ended 2026-09-30", so
  six-month wording reads in its filing; a release's passage "8-K for the quarter ended 2026-09-30",
  the quarter the release reports), filed date, section, and the accession linked to EDGAR
  (`edgarFilingUrl`, built only from the company id and accession number the API returned). The
  project's thesis editor stays mounted and registers a handle (`bridge.ts`), so a pin lands in
  the text being edited: saved at once when there were no unsaved changes, else left as an
  unsaved change. With no thesis yet, a pin creates it from the template with the pin in it.
  Everything goes through the owner-only item routes.
- **Drafts** (`bridge.ts`, ThesisPage, every thesis, not only in projects): unsaved changes are
  kept in localStorage per user and thesis (`tributary.thesis-draft.<user>.<item>`) and dropped
  on save. Opening the thesis again restores them when they were made on the version saved now
  ("Restored your unsaved changes … Discard them"), else offers them ("Restore them" /
  "Discard").
- Grants nothing: every step reads through the permission-checked routes as the viewer. The
  assistant's page context reports a project as `workspace` (its thesis and model steps as
  `thesis` / `model`): agent-api's pages have no `analysis`.

## Filing alerts

Filing alerts (F6, `src/alerts/`, Query API README "Filing alerts"): a bell in the top bar with
the unread count (`useAlerts.ts`: one request shared by every hook, again every 5 minutes, on
focus and after marking read; an older API's 404 hides the bell); `#/alerts` lists them newest
filing first: form, company, filed date and period, an 8-K's items, a 10-K/10-Q's key figures with
their change on a year earlier, your red lines on it (Clear / Crossed), and links to What changed
(the company's Filings tab opened on that filing's comparison: `#/company/<id>/filings?changes=<accession>`),
Earnings, the reader and EDGAR; opening the list marks what it shows read. Settings → Filing alerts
(`AlertSettings.tsx`): 10-K / 10-Q / 8-K per followed company, saved at once, and a 7.01 / 8.01
column (8-Ks filed only under Regulation FD or Other events, off by default; disabled while 8-Ks
are off) shown only when the API's settings list `other_8k_items`: an older API is sent the forms
alone, so a save during a deploy never meets a strict refusal; webhooks (the URL
typed once and cleared, shown masked; the API's refusal sentence for anything but https to a
public address; the signing secret shown once with Copy, kept only in the component's state;
Send a test, New secret, Remove, on/off; a webhook the alerts job is leaving out after repeated
stalls says until when, `stallNote`; a demo sandbox is told webhooks need a permanent account)
and the delivery log in words ("Retrying: it answered 500; tried 2 times"); an Email section only when the
server has email. `alerts/alerts.ts` only words what the API
decided.

## Watched screens

Saved screens that alert (`src/watches/`, Query API README "Saved screens that alert"). A saved
screen is the workspace item Companies' Save… makes; under the page bar Companies lists the user's
saved screens (`SavedScreens`, "watched" beside the watched ones, the open one marked) and, while a
saved screen is open, its watch (`WatchControl`): whether it is watched, what its last check found
(`watches.ts` `lastCheck`, the API's outcome: the first check only records), and Watch… / Change…,
a form for companies entering, leaving and up to the API's `max_lines` lines (a column of the table
as shown, own metrics included; Rises above / Falls below; a value typed as the table reads it: a
percent for a ratio, $ millions for an amount; any company in it, or one picked with
`CompanySearch`). It saves the columns the page shows with the watch; with unsaved changes it says the
watch checks the screen as saved. The sidebar's workspaces mark a watched screen with a bell. The
Alerts page lists screen alerts above filings (`ScreenAlerts.tsx`): the screen (a link to
`#/screen/<id>`), what crossed a line with the value as the API read it, entered and left, each
company a link, "and N more", and how many it no longer lists because the user can't read them;
opening the list marks what it shows read. Above them, and in Settings, the screens the user watches
(`WatchedScreens`: name, what it watches, the last check), so a watch shows before its first alert
(Riley, test 10, findings 14, 72); the Alerts page says how many alerts were new on opening (it marks
them read, so the bell then counts none). `#/screen/<id>` opens the saved item and replaces itself
with Companies' address (`location.replace`). Nothing here decides a reading or a crossing: the API's.

## Portfolio

`src/portfolio/` (Query API README "Portfolio" decides every figure; `portfolio.ts` only words
them). `#/portfolio`: the portfolio's value first (on your own prices, a holding without one at
what it cost, said so: Morgan 33), a sentence (what you hold, what it cost, what it's worth on your
own prices and how far up or down), "Not investment advice", a review-due note, then the holdings table
(shares, cost, your price with its day and source in the hover, value, gain, weight by value or by
cost as the API says, next report, the linked analysis or thesis), closed holdings, the latest
journal entries; empty, it explains itself. `#/portfolio/<id>`: the position as a ledger, your
price form, the research link (a select of your projects and theses for the company), buys, sales,
the journal. `#/portfolio/import`: the browser reads Fidelity's CSV and posts its text; the preview
lists every row (keep it or not, a cost to type where the export had none, the account label as a
name) and what was left out; Add saves; the export's last prices are kept only if ticked. The
company page's head says "You hold N shares, since <day>" for an open holding. A review falls due after
a 10-K, a 10-Q or results in an 8-K ("Review due: results released <day> (8-K)"); with no red lines the
journal's form links the analysis's Monitor step, where they're set (Riley, test 10, findings 12-13).
Recording a sale opens the journal's form as sold (trimmed while shares remain) on the sale's day,
asking why, and says when its price became yours; a holding's weight reads "Weight (cost)" when the
portfolio is weighted by cost (Morgan 31).

Rules: your money is shown to the cent (`cash`, parentheses for a negative), never with a seal
(nothing here is a filed figure); umber (`--warn`) marks what asks for your writing (a review due,
a correction); journal text renders as plain text (`pre-wrap`), never Markdown; an entry past its
24 hours offers only Correct, which writes a new entry shown under it. The assistant gets nothing
of it: the page is "about" to agent-api (`uiContext`) and suggests nothing.

## Your data

`#/data` (`data/DataPage.tsx`, `data/dataset.ts`; query-api README "Your data"), in the left nav
(g d). Four folios: **Datasets** (each with its formula name `mine.<name>`, fields with their units
in the hover, counts, days, how its rows are dated; More: upload a newer file, delete after a
confirm, which can't be undone), **Upload**, **Metrics**, **How it reads**.

Upload: the browser reads only the file's first 64 KB, to list the header's columns (`headerOf`,
`guessColumns`: the company and date columns by their usual names, a publication date only
suggested, never chosen for the user). The user names the formula name, the three columns, each
value column's unit and the money's currency. Check it posts the file as a preview (`dry_run`):
what's shown is the API's answer (rows, companies, days, the rows left out by number, how rows are
dated) or each problem by row and column, never a cell (the server quotes none either). Store
sends it again for real. The file never goes to storage, a URL or a log. A demo sandbox sees why
it can't upload. `simplify` and the column names twin query-api `datasets_csv.py` (pre-fill only).

Metrics: a name, a formula (checked by `/v1/formulas/validate` before saving, with a placeholder
company: it reads no data) and the view it reads in; saved as a workspace item of kind `metric`
into "Your metrics" (made on first use). Screen with it opens Companies with `?metric=<id>`;
Companies' "Your metrics" menu adds or removes up to five, and their columns come from the API's
column info (`own`: name, formula, display; `ownColumn` words the kind, `num` for a plain number).
A metric opened from the sidebar goes to this page.

The company page's Overview ends with **Your data** (`company/YourData.tsx`) when the user has rows
for the company: each dataset's latest days, values in their field's unit and currency
(`fieldValue`), the day each was known in its hover, never a seal. Charts draw `mine.` inputs like
any (`chart/series.ts` skips their sources: no filing). Nothing of it reaches the assistant (the
page is "about" to agent-api).

Metrics: the formula box is the chart builder's (`chart/FormulaCombo.tsx`, `useMetricCatalog`: the
same metric names, tickers and functions) and also suggests the user's own fields (`mine.<dataset>.<field>`);
a problem shown clears on any edit (Riley, test 10, findings 9, 44).

## Finding a company

Finding a company (`components/CompanySearch.tsx`): one server-backed combobox everywhere a
company is picked (Chart builder, Compare, Search's filter, Analysis, thesis and model pickers;
`CompanyPicker` shows a choice and opens the search to change it). It asks `/v1/companies/search`
per keystroke (debounced, tickers, CIKs and any part of a name, best first), shows ticker and name,
works with arrows and Enter, and says when nothing matches. No page loads a list of companies: a
screener capped at 500 stopped near "ARTC" and hid NVDA, MSFT and TSLA without saying so.

## Chart builder

Chart builder (`src/chart/`): a "Chart a company" box next to the title searches the companies the
chart can read (by name or ticker) and adds the picked one's revenue (TTM) as a new line layer.
Each layer card starts with a labelled Company row (full width) and its header shows the
ticker. Names and tickers of companies on the chart come from the pick, or are asked once by id.
Tickers in a formula's suggestions come from the same search. Layers can be renamed (legend), recoloured (the colour
control is the eight series colours themselves, a radio group drawn with the classes the lines use, so it can't say
"Blue" and draw grey as the old named select did; colours stay with a layer when it moves), moved up or down, hidden; types line, bar, area, stacked bar and stacked
area (layers of the same stacked type and axis stack, negatives downward); transforms quarterly,
TTM, YoY, QoQ, indexed and per share (`ttm(f) / weighted_shares_diluted` in the quarter view,
offered only when the catalog has the share count); ranges 1y/3y/5y/10y/max or a custom first and last period end; quarterly or annual frequency
(annual = each year's fourth quarter: flows as TTM there, i.e. the fiscal- or calendar-year total,
balances as the year-end value, ratios full-year; QoQ becomes YoY; the Transform control then reads
"Annual"). Formulas autocomplete metric names (the catalog), your companies' tickers (`TICKER.`) and
`ttm()` / `abs()` while a name is unfinished, and stop once it's complete, since the list sits over the
controls below (`chart/autocomplete.ts`; Tab completes, arrows then Enter pick). The API checks them as
you type: the chart takes a formula as soon as it's valid (the check's 350 ms is the debounce), or on
Enter or blur whatever it is; every bad name shows at once, with "did you mean" when there is a close
one, and while its text doesn't check the layer is off the chart, its title and its legend (the old formula's
line used to stay under the new one's error). A formula reads in words in legends and titles ("inventory ÷
cost of revenue × 365", "COST revenue ÷ WMT revenue", `formulaWords`); the card and the CSV keep what was
typed. The page's bar stays on one row: New chart, Export (CSV, SVG, PNG: one menu), Save; Filing markers and
Deck output are under Show (a count on the button says how many are on), the templates one menu (Start from /
Replace with a template). What happened (a new chart, a template over your layers, a PNG that failed) is a
toast at the foot of the window (`components/Toasts`), with Restore where it applies; Restore also stays in the
bar while a replaced draft can come back. Deck output draws the chart in the light palette (Seal's light tokens: the ink first, never the red;
`chart/export.ts` mirrors them) with a subtitle (periods and units,
editable), axis unit captions and a source footnote ("Source: SEC filings via Tributary; forms
for companies; latest filing; as of"), which SVG and PNG exports keep. Evaluate answers are kept
in memory per (token, request) for the session (`chart/cache.ts`), so coming back to a chart
asks the API nothing. Clicking a point
(or Enter on it; arrows move between quarters and layers) opens its newest source filing in the
reader. Filing markers put each company's 10-Ks and 10-Qs (public index) and 8-K results (item
2.02, from parsed filings) in a band of their own under the plot, their letters only where they fit
(10-Ks first, at least 13 units apart; the rest stay as stems, their hover names them), each company's in its
line's colour (the footnote's key says so when there are several), and on a chart of years only the 10-Ks.
The companies marked are the ones the layers read: a formula's are those its answer read, so
`MSFT.capex / MSFT.revenue` marks Microsoft's filings whatever its default company (analyst test 4: it
marked nothing).
"View as table" shows the plotted values with their sources as a data table.

### How charts tell the truth

How charts tell the truth, in every chart that draws through `chart/LayerChart.tsx` (the builder,
Overview, Revenue, Analysis Numbers, Compare, thesis and report embeds), SVG, PNG and CSV included:

- **Titles** come from the layers (`chart/model.ts` `autoTitle`: "AMZN: revenue (TTM) and net income ÷
  revenue (TTM)", "Operating margin (TTM): KO and PEP", ", annual" when it is; a quarter's figure beside a
  TTM one is "(quarterly)", or "revenue and operating margin (TTM)" read as both TTM), naming what is drawn,
  until the user types one; then the builder says "Custom title" and offers the automatic one back.
  `ChartState.title` holds only what was typed, so a chart saved before this keeps its stored title as
  a custom one. Templates and the Chart buttons leave it empty.
- **An axis holds one unit, and a unit has one axis** (`chart/axes.ts`): a layer asks for a side; if
  its unit already has a side it joins it (two percents never get a scale each: an operating margin on
  0-25% beside an FCF margin on 0-30% crossed where the values didn't, analyst test 4), if the side reads
  in another unit it moves to the other, and with both taken it isn't drawn (the card and the chart's
  footnote say so, and its values stay in the tooltip, the table and the CSV). Dollars, dollars per share,
  an index and a multiple never share one, so the smaller doesn't flatten at zero. Percents of every kind
  do. Each layer's Axis control (two buttons, Left and Right) shows the side it is drawn on, with that side's
  unit in its name and hover ("Right axis (USD)"), never only what it asked for; choosing a side moves the layer's whole unit there and the
  unit drawn there to the other side (`askSides`).
- **A balance is never "TTM"**: a layer that reads only balances (`chart/metrics.ts` POINT_IN_TIME, the
  mirror of query-api `formula/check.py`; loans and deposits included) has no "(TTM)" in its legend or
  the title, and its Transform control shows Quarterly (the quarter-end value the API answers with).
- **A ratio isn't necessarily a percent**: the API says how a dimensionless result reads from its
  formula's shape (query-api `formula/check.py`), percent, multiple or plain number, and a layer's
  "Reads as" overrides it (`display`, saved with the chart). Debt to equity is 1.91x here as in the tables,
  NVDA / MSFT a multiple, `receivables / revenue * 365` a number of days. A contribution to growth is
  in points on axis and tooltip alike.
- **The year in progress on annual charts** (F5, `chart/series.ts` `annualPoints`): after the last
  fiscal year end, the newest quarter stays as a last point labelled as that quarter and marked
  ("FY2027 Q2*"): the trailing twelve months to it for a flow, its quarter end for a balance (every
  input a balance). Its bar is lighter with a dashed edge, a line reaches it dashed to a hollow point,
  the footnote says "* FY2027 Q2: the latest quarter, not a full fiscal year (...)", and it never makes
  another layer "stop". A chart with no full year on file draws that point rather than nothing.
- **Gaps are gaps** (`chart/series.ts` `xAxis`): the axis has every period between the first and the
  last, so a missing year is a shaded hole, lines and areas break there, a point alone gets a dot, the
  table and the CSV have its row. In the builder and saved-chart embeds the axis also runs on to the
  newest period due on file by the chart's end (`chartEnd`: a custom range's last day, else the day the
  answers were read; a quarter is due 90 days after it ends, a non-accelerated filer's 10-K deadline),
  so Goldman's loans, tagged to CY2022 Q2, end in a shaded gap to CY2026 Q2 with "stops at CY2022 Q2"
  under the chart, not an axis that ends with the series (analyst test 4). Compare, the Overview and a
  model end with what is plotted. The legend lists only what is drawn. `chart/notes.ts` says the rest in
  words, under the chart and in its exports: a period with no value, a series that starts late or
  stops early (one quarter behind others isn't a gap: companies file at different times), a layer with
  no values, a chart with nothing as far back as it asked, a negative index. A layer with nothing to
  draw is asked once over everything on file, so "try Max" appears only when Max has something, and
  when nothing is on file the chart's footnote says "No values on file", as the layer does, never "in
  this range" beside it (`chartNotes` `emptyOnFile`).
- **Basis**: the Calendar / Fiscal control highlights what is applied. Fiscal quarters only line up
  within one company, so with several (counted from what the formulas really read) the chart draws calendar
  ones and says why; the choice is kept for when it's one company again.
- **Axes**: margins are as wide as the tick labels (no left gutter when only the right axis is drawn), a
  caption too wide for its margin runs from the chart's edge and sits clear of the top tick's label, period
  labels never touch and step by 1, 2, 4, 8... quarters (whole years from 4) or 1, 2, 5, 10 years, counted
  back from the last (every 7 quarters read FY2010 Q1, FY2011 Q4), a line is dashed only for a forecast (a
  right-axis line is solid, its legend says "(right axis)"), a sliver past zero (-$8K beside $30M) doesn't earn a step of
  empty axis, ticks have the decimals to tell them apart, and a lone bar doesn't fill the chart.

## Compare

Compare's dollar charts can also read on a log scale or indexed to the first value in range (not
saved; it says so, naming the chart, when the largest company's latest value in that chart's own
metric is over 100 times the smallest's: `SmallMultiples.tsx` `spreadNote`, measured per chart, never
across charts, since revenue 14 times apart and free cash flow 130 times apart is a note on free cash
flow only). "Chart these" and Peers'
"Chart margins" draw at most 8 companies, the colours a chart tells apart, and say so. The Peers table
sorts by any column like Compare (`compare/state.ts` `nextSort`/`sortRows`: high first, again to reverse,
a third time for the suggested order; empty cells last). Revenue growth is green or red; below 1,040px
"Why" moves under the name and wraps there instead of being cut (#173).

Compare's "Side by side" draws the selected columns as small multiples (`compare/SmallMultiples.tsx`):
one compact LayerChart per column, every readable company a line in the same colour on each
(at most 8), calendar quarters over 3 years, each line one `/v1/formulas/evaluate` request built
by the chart builder's rules and shared with its session cache; nothing is asked until the
charts are shown. One, two or three charts a row by the room they have (`@container multiples`); a
short last row is centred, its charts the size of the rest, so eight columns leave no empty cell. A
company with nothing to draw on a chart isn't in its legend; the footnote names it, and a line that
stops says nothing is on file after it. The target's line is heavier (`Series.strong`), so it reads
apart by weight as well as colour; "One scale for charts in the same unit" puts the charts of one unit
on one left axis (`LayerChart` `span`, not on a log scale). In the table a latest quarter more than 45
days before the newest says "a quarter older" (`olderThan`, dates only), and High and Low say what
they're of like the median (Riley, test 10, findings 32-33).

## API keys and Using the API

API keys (Query API README, "API keys"; `src/apikeys/`):

- **Settings → API keys** (`apikeys/ApiKeysSection.tsx`, after Connections): make a key (a name, Read
  only or Read and write, 30 / 90 / 365 days, default from the API), see it once (`.api-key-once`:
  the key with Copy and "I've saved it"), list the keys (name, `trb_xxxx…`, access, created, last
  used, expires or when revoked/expired, today's requests and refusals) and revoke one after the
  Radix alert dialog (`ConfirmDelete` with `yes="Revoke"` and its own line: a revoke can't be
  undone). The key lives only in the section's state until dismissed: never storage, a URL, a log or
  the assistant's context. The 5-key cap and the limits are the API's (`max_active`, `limits`);
  `apikeys/apiKeys.ts` only words them. Hidden when `/v1/api-keys` answers 404 (an older API) or
  `allowed: false` (a demo sandbox: the API's rule).
- **Using the API** (`#/api`, `pages/ApiDocs.tsx`, public: signed out it shows without the shell,
  like Data status; linked from the front door, About and the Settings section): how to make a key,
  curl and Python examples with the site's own base URL (`window.location.origin` + `/api/query`), what
  each scope reaches, the routes table and the limits, both from the Query API's generated
  `GET /v1/openapi-keys.json` (`keyRoutes`, read without the display-name pass; each route's summary
  and description as the API writes them for its users, its `code` spans as code; 404: "doesn't take
  API keys yet"), and the error codes. "Connect your AI model" says how to add the site's MCP server
  (`apiKeys.ts` `mcpUrl`: origin + `/mcp`, [mcp-server](../mcp-server)) to a client that sends a header
  (the Claude Code command), what its tools read, and that claude.ai and ChatGPT connect it by its
  address (the next section). The assistant reads it as `about` (agent-api has no "api" page).
- **In your spreadsheet** (`pages/Spreadsheets.tsx`, on Using the API): the Excel and Google Sheets
  formulas with examples, install steps (the manifest and script as same-origin downloads from
  `/addins/`), the sharing caveat (Google runs formulas with the owner's key), limits and how
  citations and readings reach a cell. The script's text is fetched only when "The script" is opened
  (nothing new on load, so #68's clean console holds), with Copy. The add-ins themselves are static
  files: README "Spreadsheet add-ins".

## Connected apps

An AI app (claude.ai, ChatGPT, Claude Code) added by the MCP server's address signs the user in
here (Query API README, "Connected apps (OAuth)"; `src/connect/`). The API decides everything; the
web shows it and passes the user's decision on.

- **The consent screen** (`#/connect?request=<sealed>`, `connect/Connect.tsx`, lazy, without the
  shell like the front door): the API's `/oauth/authorize` sends the browser here with a sealed
  request and a nonce cookie. `POST /v1/oauth/consent` (the cookie goes with it: same origin) says
  the app's name, its publisher (the host of its metadata document, or "Registered itself with
  Tributary: Tributary can't confirm who made it"), the host it sends the user back to (shown large:
  the MCP spec asks for it), a warning for a loopback address, what it can and can't do (read as
  you; no changes, no portfolio or journal, no assistant, keys, alerts or settings), who is signed
  in, and Approve (the one primary) or Deny. Both answer `{"redirect"}`; the browser goes there only
  if `connect.ts` `safeRedirect` agrees (https, or http on localhost, 127.0.0.1, [::1]; no user info
  or fragment): never a javascript: or data: URL whatever an answer says. A demo sandbox sees why it
  can't connect and may only go back (Deny). An expired request, or one started in another browser,
  says to start again from the app. `#/connect?error=<code>` words `/oauth/authorize`'s refusals
  (`connectError`) with no request and no sign-in.
- **Signing in on the way**: signed out, `#/connect` shows the front door with a notice and keeps
  the sealed request in this tab's sessionStorage (`savePending`: only a sealed request, matched by
  `route.ts` `SEALED_REQUEST`, never a URL, so the way back can't be pointed elsewhere); after any
  sign-in (GitHub's round trip included) the app opens `#/connect` with it, and the page forgets it.
- **Settings → Connected apps** (`connect/ConnectedApps.tsx`, before API keys): the address to add,
  each connected app (name, publisher, redirect hosts, connected, last used), Disconnect after the
  Radix alert dialog (every token of that app refused from its next request). Hidden when
  `/v1/oauth/connections` answers 404 (an older API, or OAuth off) or `allowed: false` (a sandbox).
- Nothing of it reaches the assistant (`uiContext` sends `#/connect` as about). Codes and tokens
  never touch the web: the code passes once through the approve answer to the browser's
  navigation; nothing is stored.

## End-to-end flows

The 23 end-to-end flows (`e2e/app.spec.ts`: try the demo → Home, screener filter/sort/watch, a
two-layer chart with a formula exported as CSV, formula autocomplete with annual frequency and deck
output, comps with the peer median as CSV and side-by-side charts, saving a chart to a workspace and reopening it, the
assistant drawer with a streamed answer (closed on a first visit, nothing floating over the page),
the narrow-screen menu, the shortcut sheet, Ctrl+arrow table jumps and the limits page, data notes on
Home and the tearsheet, writing a report from a workspace with a mocked SSE stream (embedded charts,
the flagged figure, Markdown download, print styles), customizing Home and the watchlist and screener
columns, workspace actions, a clean console on Home, Companies, a company's Overview and Statements,
Compare, the chart builder, Analysis, Alerts, Portfolio and its import, Settings, Data status and Using the API (#68), no screen
scrolling sideways on a phone, at 1024 or at 1440 with the panel open, the screener's numbers under a
frozen name with the panel open, a company reporting in euros, labelled everywhere and never ranked
or averaged with dollars, a thesis check that says what it costs before it runs and links a claim of the
user's own model, an earnings release's guidance table read as a table (parser v7), API keys: a GitHub account makes one, sees it once and revokes it, a
sandbox's Settings offers none, and the public Using the API page from the front door, and the portfolio: a
Fidelity export previewed then added, a holding by hand with why, a journal entry, the company page's line) run against `vite preview` with every `/api/*` call answered by `e2e/mockApi.ts` (route
interception), so no backend runs. One worker and one headless chromium
(`npx playwright install chromium` once). CI runs them in the `e2e` job.

## Performance

Production build (`npm run build`, Vite 6, 2026-10-21), per route: what a first visit to that
screen downloads, minified (gzip). Every screen but Home is its own chunk (`src/pages/lazy.ts`,
React.lazy); once signed in and idle the app prefetches them, so switching screens doesn't wait.

| Route | JS | CSS |
|---|---|---|
| Shell + Home (`#/`), first load | 342.3 kB (109.0 kB) | 37.2 kB (8.1 kB) |
| + Chart builder (`#/chart`) | + ChartBuilder 23.7 kB (8.9 kB), LayerChart 11.4 kB (4.8 kB), cache 0.2 kB | |
| + Company tearsheet (`#/company/…`) | + Company 12.5 kB (4.0 kB), Filings 6.5 kB (2.3 kB), LayerChart | |
| + Compare (`#/compare`) | + Compare 13.6 kB (4.9 kB), LayerChart, cache | |
| + Companies (`#/companies`) | + 11.1 kB (4.1 kB) | |
| + Filing reader (`#/filing/…`) | + FilingReader 10.8 kB (3.7 kB), text 2.1 kB (1.1 kB) | |
| + Search, About | + 5.2 kB (1.9 kB), 3.6 kB (1.4 kB) | |
| + Data status (`#/status`) | + Status 10.2 kB (3.4 kB) | |
| + first assistant answer (marked, DOMPurify) | + AssistantMessage 68.1 kB (23.2 kB) | |
| + Workspace (`#/workspace/…`), Report (`#/report/…`) | + 8.3 kB (3.4 kB) each, Report + markdown, LayerChart, SmallMultiples 2.4 kB | |
| + Thesis (`#/thesis/…`), Model (`#/model/…`) (2026-11-02) | + ThesisPage 9.6 kB (4.0 kB) + markdown, Embeds 5.0 kB, ModelView 3.1 kB; ModelPage 7.3 kB (2.8 kB) + LayerChart; NewWork 3.5 kB (1.6 kB) with Company or Workspace | |
| + Check my thesis (2026-11-02) | ThesisPage 21.7 kB (8.1 kB) with the check panel | |
| + Revenue tab, Revisit (2026-11-02) | Company 30.0 kB (9.5 kB) with the Revenue view and its chart renderer; ThesisPage 22.8 kB (8.1 kB) | |
| + Price tab, Settings (`#/settings`) (2026-11-02, Connect your data) | Company 37.1 kB (11.7 kB) with the Price tab; Settings 3.1 kB (1.4 kB); shell 358.7 kB (114.3 kB) | |
| + Analysis (`#/analysis…`) (2026-11-02) | AnalysisPage 35.7 kB (12.0 kB) + ThesisPage 32.3 kB (11.8 kB), ModelPage 9.9 kB (3.8 kB), Compare 10.8 kB (4.0 kB), Company chunks; shell 361.0 kB (114.9 kB) | 48.6 kB (10.3 kB) |
| + Model depth (2026-11-09, F2) | ModelPage 27.7 kB (9.6 kB), useModelRun 14.1 kB (5.0 kB), ModelView 6.2 kB (2.7 kB), model 3.3 kB (1.7 kB); shell 433.6 kB (142.4 kB) | 65.4 kB (13.6 kB) |
| + Thesis cards, alerts, Home's first step (2026-11-09, F6) | ThesisPage 40.0 kB (14.3 kB) with the Write view; AlertsPage 1.5 kB + Notifications chunk; Settings 11.4 kB (4.0 kB); shell 471.9 kB (154.4 kB), +9.3 kB (+3.1 kB) over F5's 462.6 kB (151.3 kB) for the bell, the start card and the alerts' wording | 72.8 kB (15.0 kB) |

Before splitting, everything was one 493.6 kB (156.3 kB gzip) script; the first screen now
loads a third less. Most of what remains is React DOM. Chart data is cached in memory per
(token, request) for the session (`src/chart/cache.ts`). Lighthouse CI isn't run: `@lhci/cli`
plus a Chrome download didn't fit the CI and laptop budget; these sizes are the tracked number.

## Deploy window

One Helm upgrade rolls every service at once (same image tag, rolling updates, nothing orders web
after query-api), so for a minute this page can talk to a Query API one release older. What it asks
of the newer API degrades rather than breaks (`api.ts`, tested in `api.test.ts`): a refused 1,000,000
`max_chars` or 120 `quarters` is asked again at the old caps (50,000, 40); a save refused for a field
the older strict models don't know (a chart layer's `display`, a screen's `issue`) is saved again
without it, so no work is lost (a model's F2 fields are the user's work, so a save the older API
refuses for them says to try again in a minute instead of dropping them); a model run (`POST
/v1/companies/{id}/model`) answering 404 shows "being updated, draws again in a minute" with Try
again, and a new model then starts at zeros in the older shape; versions answer an empty list on
404; data notes asked for some
companies keep only those; data notes without `coverage` (076) show no Coverage group, and a status
answer without `gaps` no gaps table; a data-check screen the API didn't echo (`issue`) is a failure with Try
again, never every company; `/annual-per-share`, `readings` and agent-api's `/v1/allowance` were
already optional. UI audit part 1 (Riley, test 10): the Overview's EPS from `/per-share` (404: the
screener's quarter, labelled "quarter"), `/restatements`' `history` as of a day (404: no note),
`/financials`' `history` (absent: no note), the status page's `catalog_companies` (absent: the
quarterly count) and an own metric's `not_reported` reading (an older API sends none: a plain blank).
F4: `/peers/check` and `/v1/sectors` answering 404 mean no check (the peer is added
as before) and no sector filter; a bank's statement or header columns refused (422) are asked again
without the bank lines; a save refused for a comps table's bank columns or a screen's sector filter
(an older strict model: "Input should be ..." or "Extra inputs") is saved again without them. F5: a
statement refused for 049's metrics (422) is asked again without them (no subtotals or reconciliation,
as before); an older API ignores `callouts` (no marks); `/components` answering 404 says the figure
can't be opened yet; a Numbers chart line of a metric it doesn't know says it couldn't be drawn (the rest draw).
F6: every `/v1/alerts` route answering 404 means no alerts yet: no bell, and the Alerts page, the
Monitor step's lists and Settings' section say alerts aren't available on this server yet; an older
API's notification without `filing_url` links EDGAR from the company id. The thesis's Write view and
the comps table change no request, and Home's new default arrangement asks nothing new. F1, F7b, F8b:
`/earnings`, `/events`, `/insiders` and `/text-kpis` answering 404 read "not available here yet" (the
Overview's and Statements' results-announced line just doesn't show)
(`api.ts` `orNullOn404`); a model's price currency is the user's work, so like F2's fields it is never
stripped from a save an older API refuses. API keys: `/v1/api-keys` answering 404 hides the Settings
section, and `/v1/openapi-keys.json` answering 404 makes Using the API say the server doesn't take
keys yet (the rest of the page is static). Data trust, part 2: an older API sends no `confidence`
(no mark in the header or the screener) and no tag disagreement `figures` (the note keeps its
tags-only wording); nothing new is requested. Portfolio: `/v1/portfolio` and the journal answering
404 say the portfolio isn't available yet, the company page's holding line asks
`/v1/portfolio/position` and shows nothing on a 404, and the bell counts `reviews_due` only when
the unread answer has it. Your data: `/v1/datasets` answering 404 says it isn't available on this
server yet; the company page's Your data panel asks `/v1/companies/{id}/datasets` and shows nothing
on a 404; a saved screen refused for its own metrics (`metric`, or a sort on an `m_` column) is
saved again without them; the screener sends `metric` only when the user chose one. Several
sectors and industries: an agent-api older than them refuses the question's context (422, before
anything is counted), and `ask` asks once more without the screen's `sectors` and `industries`;
a saved screen with one of each saves the strings an older Query API took (`stateOf`). Watched
screens: `/v1/watches` and `/v1/alerts/screens` answering 404 (or a 503 without the app database)
show no watch and no screen alerts (`orNullOn404`); nothing else is asked differently. Connected
apps: `/v1/oauth/connections` answering 404 hides Settings' section (`orNullOn404`); the consent
screen is reached only from the newer API's `/oauth/authorize`, so it never meets an older one.
Release quarters (165): an older API refuses a 6-K's recap (422), which `api.ts` `releaseRecap` reads
as none: the Overview's Latest quarter and the Earnings figures say what they said before.
