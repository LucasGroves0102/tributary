# facts-fetcher

FR2a. XBRL company facts → `bronze.company_facts` → `silver.financial_facts` →
`gold.quarterly_financials`. The companyfacts jobs share the bronze format and the set-based SQL
refreshes (`silver.refresh_financial_facts(text[])`, then `gold.refresh_financials(text[])`:
quarters, derived and TTM metrics, the quality check). The rules live in those SQL functions, and
[db/transforms](../../db/transforms/README.md) lists the migration that holds each one's latest
definition (one non-overlapping series of quarters per company and metric since 031, which fact
gold believes since 039, currencies since 056; see [db](../../db/README.md)). The tracked-company
list and CIK mapping come from [company-loader](../company-loader); the
[Query API](../query-api) serves the gold rows.

**`facts-fetcher`**: the companyfacts API for every CIK of every tracked company, one
transaction per company. Unchanged payloads (same SHA-256) only bump `last_checked_at`.

**`facts-fetcher-bulk`**: every SEC filer, from the nightly `companyfacts.zip` (one request,
streamed to `$BULK_DIR`; `If-Modified-Since` skips an unchanged file, which the SEC serves on
Sunday and Monday mornings: it rebuilds the zip on weeknights only). Every run records its check
in `bronze.bulk_loads.checked_at`, an unchanged file included: the job's output in
`ops.pipeline_outputs`. Entries are read one at
a time; only those whose hash differs from the stored payload are parsed and written, in
transactions of 50 (or fewer, once their compressed payloads reach 32 MB) that also advance the
checkpoint in `bronze.bulk_loads`. A run stops after
`--limit` changed entries (`$BULK_LIMIT`, default 500) and the next run resumes after the last
committed entry, so the first load is a series of short runs and a crash loses one batch at
most. When a run reaches the end it also builds gold for companies that have silver facts but
no gold rows (a CIK mapped after its facts were loaded). `--zip PATH` loads a local file;
`--dir` sets the download directory. `--rounds N --pause-seconds S` (`$BULK_ROUNDS`,
`$BULK_PAUSE_SECONDS`) runs up to N batches from one download with a pause between them,
stopping once the file is fully loaded. Last (an unchanged zip too) it refreshes the
[extremes report](#extremes-report), the [coverage report](#coverage-report) and the trust numbers
(`trust.py`, migration 168: `ops.refresh_trust`, the status page's figures linked to their printed
line and agreeing; `python -m facts_fetcher.trust` refreshes now). The count takes about a minute
(62 s on hermes, 2026-12-02: 6.8 million gold rows against 12.8 million printed lines). Until
2026-12-02 it never ran: the query called `ops.refresh_trust()` in a WHERE clause, where Postgres
calls a volatile function once per row scanned, so on the empty `ops.trust_runs` never, and the
status page's trust stayed null; `tests/test_trust_db.py` runs it as the nightly job does.

Bronze keeps, per distinct payload, only the facts of tags in `silver.metric_tags`
(`payload`, what SQL reads) plus the full payload gzip-compressed (`raw_gzip`) for the latest
payload of each CIK. Measured on a 400-company sample of the bulk file, extrapolated to all
~20k entries: full payloads as jsonb ≈ 4 GB, gzip ≈ 1.4 GB, mapped facts ≈ 0.26 GB.

`facts-fetcher --rebuild` skips the SEC: it re-projects each CIK's stored raw payload with the
current `silver.metric_tags`, then re-derives silver and gold, all at once. `--ciks
0001045810,0000320187` limits it to those CIKs, to look at a few companies first. On k3s it's the
suspended `financials-rebuild` CronJob ([helm chart](../../deploy/helm/tributary/README.md)), an
emergency tool since the catch-up below.

### Catch-up

A migration that changes the tags or gold's rules replaces `gold.rules_version()` with its own
number (a company's own tag row changes only that company, which is rebuilt by hand instead: 084,
272); one that changes `ops.check_financials` or `ops.check_segments` bumps that check's version
(migration 071, [db](../../db/README.md#versions-and-catch-up)). Every refresh stamps the companies
it built in `ops.company_builds`, and the hourly `segments` job, once its own work is done, spends up
to `CATCHUP_SECONDS` (1,200; never past 50 minutes into the job) on `catchup.py`: first the
screener's stored figures (078) for companies with none (all of them after that deploy, then new
companies), 200 a transaction under their gold locks; then companies an older version built, those whose CIKs changed first (`ops.rebuild_soon`, 076: a re-registration linked), then oldest build first,
the checks re-run 100 at a time (nothing re-derived; a check waits while the company's gold is due;
since 232 a company's segment check is also due once its gold financials are built after it),
then gold rebuilt 25 at a time by the `--rebuild` path (no SEC requests; `gold.companies_for_ciks`
borrowers included), then gold's history (086, kind `known`) replayed 5 companies a transaction
(`gold.rebuild_known`: one view per filing date; only companies whose gold is current; with jit
off since migration 273: each date's view had planned above Postgres's JIT threshold and compiled
for 5-6 s, so Apple's date took 7.72 s, 2.01 s without, measured 2026-12-10). Each batch commits alone and takes the companies' gold locks, so a stopped run
leaves whole companies and the nightly jobs wait for a batch rather than interleave with it. A batch
that raises is retried a company at a time; one that still raises is recorded
(`ops.company_builds.failed_version`, `error`) and left until the next version. Progress:
`ops.catchup_status` (a new version's backlog is recorded when its first run starts). A full gold
catch-up of hermes' ~8,100 companies took 3.6 s a company at 165's rules (8 hours) and about
1.1-1.4x that at 172's; the checks are done within the first run. A kind with `paused` set in
`ops.catchup` rebuilds nothing: 172 shipped `gold` and `known` paused, 176, 177, 179 and 184 pause
them again, and 178 and 181 pause `check_financials` (one rebuild for the five gold rules, about 9-11
hours and 4-5 days of history, and one re-check of every company, about 0.5 s each, wait for the
owner:
`UPDATE ops.catchup SET paused = false WHERE kind IN ('gold', 'known', 'check_financials');`). A
company's gold is also due when parser-index reads one of its 6-K results releases after its last
build (migration 165: gold reads the release's figures where no XBRL figure covers the period), and
a rules bump may be scoped: 165 stamped every company its rules don't touch as built at 165.

Which fact gold believes is one SQL function, `gold.best_facts` (migration 039, latest body 080,
over `gold.usable_facts`): the quarters, the annual fallback for TTM (040) and the checks' annual
comparison (041) all read it. For revenue, a zero loses to another tag's value, and a figure under
20% of the period's gross line is a part, not the total: `Revenues` under contract revenue (039),
`RevenuesNetOfInterestExpense` under the larger of `Revenues` and contract revenue (064: Rectitude
Holdings' S$74,328 beside S$43.8M; a broker's real net revenue, 20-80% of gross, stays). Two revenue
tags of a period 1,000 or 1,000,000 times apart are one figure in two scales (064): the larger is the
slip when it is over 100 times every other money figure of the period, else the smaller is, and a slip
sorts last (Tigo Energy's contract tag 1,000x too large, Plexus' in thousands). A line a
filing reports as two tags (a bank's net interest plus noninterest income; NVIDIA's debt plus equity
securities) is a `silver.metric_sums` row whose parts are `silver.metric_tags` rows with
`gold_line = false` (038). Net income is one line a year (077): inside a year whose own filings tag it
`ProfitLoss` only (`NetIncomeLoss` only in later comparatives), `ProfitLoss` reads first (PNC); its last fallback is
`NetIncomeLossAvailableToCommonStockholdersBasic` (Booking since 2016). Revenue's industry totals
(080: `RealEstateRevenueNet`, `SalesRevenueGoodsNet`, `SalesRevenueServicesNet`, most filers' total
before 2018) are read only where no other revenue tag gives the period, never at a company whose
filings give one under 80% of another revenue tag (a part there), never two in one period; another
revenue tag under 20% of one is a part (Conagra's FY2012-2016 `Revenues`). Total assets falls back
to `LiabilitiesAndStockholdersEquity`.

A filing's facts are the company's whose CIK the filing's own XBRL names (migration 050): since July
2026 the SEC files some multi-registrant 10-K/10-Qs only under a co-registrant's CIK (DTE Energy's under
DTE Electric), so `gold.usable_facts` moves them to the named filer when that CIK filed it, and after a
payload changes both jobs refresh `gold.companies_for_ciks` of the changed CIKs (`db.company_ids`): the
CIKs' own companies plus any whose filing the SEC put under them. The named entity comes from the stored
document's extract (`bronze.filing_xbrl.entity_cik`, the segments job), so it applies to filings the
document crawl and doc-fetcher store.

### Extremes report

`extremes.py` (migration 072): for every screener value column (`ops.extreme_columns`, the formula
CATALOG's), the top and bottom 20 companies as the screener sorts them (`gold.latest_reading`, readings
applied), each with what explains it: the checks that have a finding on its metric or inputs in the
year to its period, `derived_quarter` (a quarter derived from year-to-date figures), or `in_line` (the
company's figure a period earlier, a year for TTM, has its sign and is within 3x: Amazon's revenue is
large, not wrong). A row nothing explains is flagged `review`: an extreme nothing accounts for is the
likeliest wrong figure a reader meets first (on hermes 1,036 of 4,720 rows, e.g. a quarterly EPS of
$155M). A figure wrong the same way every period reads `in_line`: the checks catch those. `ops.refresh_extremes` rebuilds `ops.extremes` at the end of the nightly `financials-bulk`
run (a failure is logged, never the job's); `ops.extremes_report` adds names for ops_reader. Never
public: it names companies.

```bash
make extremes            # rows to review: column, side, rank, company, figure, period, filing
make extremes ALL=1      # every row, with what explains each
make extremes REFRESH=1  # recompute first
```

On hermes, read-only: `SELECT * FROM ops.extremes_report WHERE review ORDER BY column_key, side, rank;`

### Coverage report

`coverage.py` (migration 076): every exchange-listed company measured for each kind of gap (no
figures, figures behind its latest report, history cut short, a core metric missing lately, an
unlinked re-registration, documents missing, statements in an unstored Exhibit 13), each with its cause
and a reason: `fixable`, `not_in_sec_data` or `out_of_scope` (the kinds and causes: migration 076's
header). `ops.refresh_coverage` rebuilds `ops.coverage` after the extremes report (36 s on hermes; a
failure is logged, never the job's); a gap keeps its `first_seen` while it lasts. Readers: the company's
data notes (`coverage`), the status page (counts per kind and reason), `ops.coverage_report` for
ops_reader (names companies: never public). Documents count as stored for a company only under one of
its own CIKs (201): a combined filing stored under a co-registrant's (Corteva's 10-Ks under EIDP's)
is a documents gap for the other, `elsewhere` in its detail. A listed company without figures that
took over another's registration (8-K12B, 8-K12G3) in the last 18 months is a `successor` gap,
fixable: its business's reports are under the registration it succeeded, unlinked. Such a successor
counts as listed before its own submissions name its exchange (250: a ticker, no exchange named, an
8-K12B or 8-K12G3 within the year; the SEC moves the ticker first, and OTC is named). A 10-KT or
10-QT counts as the report it stands for, and a company whose latest annual report (10-K or 10-KT)
isn't stored under its own CIKs is a `latest_annual` documents gap (6 listed on hermes: five
transition reports, Ferguson's and Starz's among them, and Consumers Energy's combined 10-K). A
company that changed its reporting currency is a `history_short` gap, cause `currency_change`,
fixable (212): gold reads one currency, the latest report's, so its earlier reports in another are
left out (43 listed on hermes, 20-F filers included: EDAP TMS's euros from 2009, Diageo's pounds,
Fresenius Medical Care's dollars from 2007). An unlinked re-registration (213) is an 8-K12B or
8-K12G3 whose registration filed no 10-K, 10-Q, 20-F or 40-F before it, with the company's figures
(quarter or TTM) starting between 1,100 days before it and 400 days after: its own first reports.
A predecessor that moved without an 8-K12 is cause `predecessor`: a CIK that is no company here
whose figures equal those of the company's own reports in its first three years and that stopped
reporting as the company began (25 listed on hermes on 2026-12-03: Texas Pacific Land Trust,
STERIS Ltd, Alkermes Inc., savings banks' second-step conversions). company-loader's
`re_registrations.csv` links 23 of them (rows added 2026-12-07; Inhibrx Biosciences and JBS N.V.
left out). The companies load that links a CIK makes it the company's, so the row goes; the years
reach gold only when the company is rebuilt (the catch-up takes it first; while `gold` is paused,
by hand: company-loader README). Until then the missing years read as `history_short`, cause
`companyfacts_gold`, where coverage's late-start test fires, else as no gap.

```bash
make coverage                      # counts per kind, cause and reason
make coverage KIND=history_short   # that kind's companies (REASON=fixable narrows)
make coverage REFRESH=1            # recompute first
make coverage-sample               # the monthly audit: 25 random listed companies (seeded by month)
```

`make coverage-sample` writes a Markdown checklist (`OUT=file`, `MONTH=2026-12`): per company, what
Tributary shows (TTM revenue, net income and operating cash flow, the latest assets and equity, each with
its period and filing), its latest filings' EDGAR links and its coverage notes, each a box to tick against
the filings, for a person or a tester agent. No model or SEC call.

## Foreign filers and currencies

Migration 056 maps the core IFRS tags (`ifrs-full:Revenue`, `ProfitLossFromOperatingActivities`,
`ProfitLoss`, `Assets`, `Equity`, `CashAndCashEquivalents`, `LongtermBorrowings`,
`CashFlowsFromUsedInOperatingActivities`, `PurchaseOfPropertyPlantAndEquipment...`, EPS and the rest)
and lets silver keep amounts in any currency, so a 20-F or 40-F filer's companyfacts reach gold: the
`financials-rebuild` job re-projected every stored payload with the new tags (`payload.project` keeps
the (taxonomy, tag) pairs of `silver.metric_tags`; no SEC request). Each company is read in its
reporting currency only (`gold.usable_facts`), and gold never splits a year or a half into quarters,
so a filer of annual reports has fiscal years and year-end balances, and one whose 6-Ks tag quarters
has those (companyfacts stopped carrying 6-Ks in April 2026: since then from the 6-K's own XBRL,
below). Rebuilt from production's payloads of the 517 listed 20-F/40-F filers without gold: 490
get figures (74 s locally), Birkenstock's FY2025 revenue €2,097.4M and its December 2025 quarter's
€401.9M among them.

companyfacts stopped carrying most foreign annual reports in 2026 (of the XBRL 20-Fs filed in its
second quarter it has 330 of 517); the coverage sweep (076) found 215 listed foreign filers whose
figures stop before their latest 20-F or 40-F, 212 of them because companyfacts lacks it (TSMC's
FY2025 20-F, filed 2026-04-16: its figures ended at FY2024). Since migration 095 the filing-facts
job reads those from the filing's own XBRL ([below](#filings-companyfacts-lacks)): all 212 are in
its 400-day window (210 with an earlier 20-F or 40-F whose tags gold already reads), so they
become current on its first run; the other 3 are two 20-Fs without XBRL and a 40-F companyfacts
has. 28 of the 29 listed foreign filers with no figures have an XBRL 20-F or 40-F in the window too.

Nothing here converts currencies. Every gold row keeps its `unit`, and where a reading needs a
company's currency it asks `gold.amount_currency` (migration 057: its latest quarterly revenue or net
income row, and since 060 an annual-only filer's stated-year TTM rows). 035's dollar bases (revenue
under $100K, growth from under $10M) apply to dollar amounts only. Details in [db](../../db/README.md).

## Filings companyfacts lacks

**`facts-fetcher-filings`** (`filings.py`, `instance.py`; migration `055_filing_xbrl_facts.sql`):
reads a filing's own XBRL where SEC companyfacts doesn't carry it. companyfacts never received 52 of
the 12,006 10-K/10-Qs filed in the 200 days to 2026-11-02 (Citigroup's 2026 10-Qs, Clorox's FY2026
10-K, Cardinal Health's, Molson Coors'...), and it never carries a company's own tags or dimensional
facts. A run:

1. **Caught up**: filings read here that companyfacts now has (a filer's latest payload carries one
   of their facts) leave silver: `silver.supersede_filing_facts`, then those CIKs' companyfacts
   payloads are refreshed into silver again and the companies' gold rebuilt. A filing's facts are in
   silver once, from one source.
2. **Gaps**: 10-K, 10-Q, 20-F and 40-F filings with XBRL (and 20-F/A, 40-F/A: companyfacts carries
   foreign amendments, and one with only a cover page maps no fact), filed from `--since` (default
   400 days back) to `--after-days` ago (default 3; companyfacts normally has a filing within a day),
   at a company here, with no fact in silver under any CIK (367 foreign ones on the first run, 2
   SEC requests each: no 20-F has a stored extract). Not 10-K/10-Q amendments: 1,830 of the 2,051
   filings since 2019 companyfacts lacks are 10-K/As and 10-Q/As, nearly all Part III alone (name
   one with `--accessions` if it restates the statements). The stored document's extract (`bronze.filing_xbrl.raw_gzip`,
   every numeric fact, from the segments job) when it has at least 10 undimensioned facts of mapped
   tags, else the filing's **instance**: the folder's `index.json`, then `<document>_htm.xml` (EDGAR's
   extract of an inline filing, which holds every document's facts: Clorox's statements are in its
   annual-report exhibit) or, before inline XBRL, the dated `.xml`. Two SEC requests, through
   `libs/sec`'s shared limit (`SEC_CALLER_CLASS`, batch); the instance is stored gzip-compressed in
   `bronze.filing_instances` and never fetched again.
3. **Extras**: the stored documents of companies with their own tags (`silver.metric_tags.company_id`:
   NVIDIA's capex extension tag, Walmart's net sales, 084), member sums (`silver.member_sums`: Ford's
   and GM's debt filed only by segment) or member picks (`silver.member_picks`, migration 073:
   JPMorgan's, Bank of America's and Wells Fargo's CET1 ratio, filed only per approach and entity;
   084: Costco's net sales, filed only by product), not read yet, or projected
   before the company's newest pick (`added_at`): a new pick reads the history on the next daily run.
   A company's own row on a standard tag (217: ONE Gas's regulated revenue, Volaris' transport
   services) is read from its companyfacts too (`silver.refresh_financial_facts`); the extras add
   what companyfacts lacks (one fact once in silver). Two companies may each have their own row of
   one tag (272: Telefonica Brasil's and Telkom Indonesia's telecommunication services); every
   reader takes a tag as the every-company row or the company's own, never another's. A filing
   projected before its company's row was added keeps none of the tag until `--accessions` names it
   (the extras skip a filing read at the current extractor version). And registrant members
   (`silver.registrant_members`, migration 236): the legal-entity member under which a combined
   filing states the company itself (Cinemark Holdings' `cnk:CnkMember`, beside Cinemark USA's).
   Its facts of mapped tags are read as the company's own (`silver.refresh_registrant_facts`, after
   `refresh_filing_facts`) where the filing states no undimensioned fact of the concept for the
   period: Cinemark's balance sheet, cash flows and operating income had stopped at 2022.
   **6-Ks** (and 6-K/As) with XBRL filed from `--six-k-since` (default `SIX_K_SINCE`, 2026-12-04):
   companyfacts stopped carrying them in April 2026 (59 of the 652 XBRL 6-Ks filed April-November
   reached silver, all US GAAP filers'), so foreign filers' quarters stopped in gold (Shell's revenue
   at Q2 2025, TotalEnergies', Novartis', UBS's; RBC's EPS and balance sheet at January 2026, only
   release tables after). A 6-K's XBRL is usually an exhibit (Shell's EX-99.2): the one stored
   document of the filing, its own or an exhibit, that holds inline XBRL is read in place (no SEC
   request; 17 of 25 sampled stored 6-Ks), else the instance as above (a 6-K doc-fetcher didn't
   store, or several stored documents with XBRL). The 6-Ks filed before 2026-12-04 are a one-time
   backfill (below).
4. `--accessions A,B`: these filings whatever they are, fetching the instance when no document is
   stored (history before the document crawl: NVIDIA's FY2018 and FY2020 10-Ks).

Each filing becomes one `bronze.filing_facts` row: its undimensioned facts of mapped tags (only the
company's own tags when companyfacts has the filing), the member facts a sum needs and the facts a
pick names, with `source`
(`ixbrl` or `instance`) and `document` (where they were read). `silver.refresh_filing_facts` maps them
into `silver.financial_facts` with `source = 'filing'` (a filing companyfacts lacks) or `'filing_extra'`
(what companyfacts never carries), and `gold.refresh_financials` rebuilds the companies; one
transaction per batch of 25 filings. Re-running changes nothing (delete-then-insert on the accession).
`--rebuild` re-projects every stored row from its source after a change to the tags or sums, without
the SEC, committing each batch as it goes (nothing may open a transaction before the first batch, or
every batch becomes a savepoint of one transaction as long as the job).

What the extract reads is what companyfacts carries: on 705 filings both have (the 46 companies the
gaps touch, 2019-2026), 59,054 of 59,097 shared values are identical; the 43 others are a figure
stated twice, rounded in the text and exact in a table, where `ixbrl.py` keeps the first and
companyfacts the more precise (`instance.py` keeps the more precise). companyfacts has 146 facts the
extracts lack (0.25%, mostly EPS), the extracts 15 it lacks.

A member pick (073) reads one fact whose dimensions are exactly the pick's (every axis listed, no
other: the parent company's standardized CET1 ratio, never the advanced approach or the bank
subsidiary's), as silver tag `Concept[member+member]`, `filing_extra`.

A member sum is made only when every listed member is in the filing for the date, no other member of
the axis is, and the filing has no undimensioned fact of the concept for that date (that would be the
consolidated figure itself, which companyfacts carries). Why each sum is the consolidated figure is in
migration 055's header (each member is itself a line of the consolidated balance sheet: current
liabilities add up with them in all 42 of Ford's and GM's stored 10-K/10-Qs).

On k3s: the `filing-facts` CronJob (daily 09:30 New York, after the nightly companyfacts loads; ships
suspended). The first run, by hand after the deploy, goes back to 2019 and reads NVIDIA's two
pre-crawl 10-Ks:

```bash
kubectl -n tributary create job --from=cronjob/filing-facts filing-facts-1 \
  --dry-run=client -o json \
  | jq '.spec.template.spec.containers[0].command += ["--since", "2019-01-01",
        "--accessions", "0001045810-18-000010,0001045810-20-000010"]' \
  | kubectl apply -f -
```

Measured for that run on hermes (2026-11-09): 221 original 10-K/10-Qs since 2019 at companies here
with no fact in silver, 183 of them with a stored extract (a handful of which, like Clorox's, lack
the statements); about 45 instance fetches (about 90 requests) plus NVIDIA's 2 (4 requests). Then a day's run reads a handful of new gaps.

The 6-K backfill (finding 147), once, by hand: the XBRL 6-Ks filed from November 2025 that silver
lacks.

```bash
kubectl -n tributary create job --from=cronjob/filing-facts filing-facts-6k \
  --dry-run=client -o json \
  | jq '.spec.template.spec.containers[0].command += ["--six-k-since", "2025-11-01",
        "--limit", "800"]' \
  | kubectl apply -f -
```

Measured on hermes (2026-12-04, read-only): 641 filings (20 of them 6-K/As) at 459 companies (444
listed), 461 with a stored document; about 300 instance fetches (about 600 requests, at the 10-K
backfill's pace about 15 minutes) and some 50 MB of instances; their gold rebuilt as each batch
lands.

The foreign annual backfill (finding 157), once, by hand: the XBRL 20-F and 40-F filings (and their
amendments) filed before the 400-day window. 095 added them to the gaps after the first run back to
2019, so the job never read any filed before October 2025: 25 original 20-Fs, 15 40-Fs and 178
amendments at 164 companies. Silver has no annual fact for the years nothing else carries (Centerra Gold's 2024,
Canadian National Railway's 2021, Waldencast's fiscal 2022, XORTX's 2022) or has them only from the
next report's comparatives, restated and known a year late.

```bash
kubectl -n tributary create job --from=cronjob/filing-facts filing-facts-foreign \
  --dry-run=client -o json \
  | jq '.spec.template.spec.containers[0].command += ["--since", "2019-01-01",
        "--limit", "800"]' \
  | kubectl apply -f -
```

Measured on hermes (2026-12-05, read-only): 219 filings (with one 10-K) at 164 companies, none with a
stored extract: about 440 requests (about 11 minutes at the 10-K backfill's pace) and some 18 MB of
instances (stored 20-F instances average 325 KB gzip, 40-Fs 111 KB, amendments 45 KB); their gold
rebuilt as each batch lands. Some 40-Fs' XBRL holds only the cover page (Centerra's FY2025 40-F is
6.8 KB: its statements are untagged), so a filing can be read to no fact; it is not fetched again.

Config (env): `FILING_FACTS_SINCE`, `FILING_FACTS_SIX_K_SINCE`, `FILING_FACTS_AFTER_DAYS`, `FILING_FACTS_LIMIT` (500 gaps and 500 extras per
run), `FILING_FACTS_ACCESSIONS`.

## Segments and KPIs

**`facts-fetcher-segments`** (`segments.py`, `ixbrl.py`, `labels.py`; migration
`018_segments.sql`): revenue, operating income, gross profit, D&A and capex per business
segment, geography and product/service. companyfacts drops every dimensional fact, so these
come from the inline XBRL (iXBRL) of the 10-K/10-Q primary documents that doc-fetcher and the
document crawl already store in `bronze.filing_documents`. **No SEC requests**: the job reads
Postgres only.

| | |
|---|---|
| Input | `bronze.filing_documents` (10-K, 10-K/A, 10-Q, 10-Q/A) |
| Output | `bronze.filing_xbrl` → `silver.segment_facts` → `gold.segment_financials` (view `gold.segments`), `ops.quality_findings` (`segment_sum_*`) |
| Ops | `ops.segment_load_status` (per form: documents, extracted, pending, ok / no_ixbrl / errors) |

Why the documents and not the SEC's Financial Statement and Notes data sets (checked
2026-10-20 against the data set page and its PDF documentation): both carry the dimensional
facts, but the data sets round `ddate` to the month end and `qtrs` to whole quarters (exact dates
only via float offsets `durp`/`datp`, which breaks our start/end and 80-120-day quarter rules),
strip prefixes and the `Member`/`Axis` suffixes from members (`ProductOrService=DataCenter;`)
and truncate them at 1,024 characters, round values to 4 decimals, and arrive monthly (a filing
shows up 1-5 weeks later). Their size: September 2026, a light month, is a 53 MB zip with
`num.tsv` 108 MB and `txt.tsv` 142 MB uncompressed; quarterly zips run to 630 MB, ~35 GB for
the history. The documents give exact dates, full QNames and exact decimals per filing as soon
as the document is stored, at zero extra SEC traffic. Their limit: inline XBRL started in
2019-2021 (phase-in), so the older documents the crawl stores (`CRAWL_YEARS` is 11 on hermes since
2026-11-09, back to late 2015) are extracted as `no_ixbrl`; their segments would need the data sets
or each filing's separate instance file.

How it runs (module docstrings hold the exact rules):

- **Extraction** (`ixbrl.py`, `EXTRACTOR_VERSION`): the gzip body is decompressed and fed to
  an HTML tokenizer in 1 MB chunks; contexts (period, explicit/typed members), units and every
  `ix:nonFraction` are collected and resolved at the end (header anywhere). Values: `format`
  (num-dot-decimal, num-comma-decimal, zero dash), `scale`, `sign`, kept as exact decimals.
  Duplicates (statement + note) keep the first value. Documents without `ix:header` are stored
  as `no_ixbrl`, broken ones as `error` (not retried until the version changes).
- **Bronze** (`bronze.filing_xbrl`, one row per document): `raw_gzip` holds every numeric
  fact; `facts` (what SQL reads) only those dimensioned by `silver.segment_axes` (at most two
  dimensions) plus the undimensioned facts of the same concepts; `labels` maps each member to a
  readable label. NVIDIA's 10-K: 1,028 facts, 13 KB gzip raw, ~110 KB projected JSON.
- **Batches and checkpoint**: pending = documents with no extract for their current
  `content_sha256` and extractor version, in (CIK, accession) order. Batches of
  `SEGMENTS_BATCH` (25) commit the extracts with their silver rows, gold rows and quality
  check (since 230 for the companies of the filer's CIK and of the CIK the XBRL names, which gold
  reads the filing as); a run stops after `SEGMENTS_LIMIT` (2000) documents; `SEGMENTS_ROUNDS` /
  `SEGMENTS_PAUSE_SECONDS` run several per process. One document is in memory at a time. A
  completed run then builds the companies with segment facts but no gold rows, unless built
  (`ops.company_builds` `check_segments`) since their latest fact: facts for years only make no
  gold rows, and 76 such companies were rebuilt every run until 2026-12-03.
- **Labels** (`labels.py`): curated `data/member_labels.csv` first (standard members,
  `aapl:WearablesHomeandAccessoriesMember`), then `country:`/`stpr:` codes, then the local name
  without `Member` and a trailing `Segment`, CamelCase split with acronyms kept
  (`nvda:OEMAndOtherMember` → "OEM and Other", `aapl:IPhoneMember` → "iPhone").
- **Silver** (`silver.refresh_segment_facts`): one row per fact on one axis (a second dimension
  only when it is `ConsolidationItemsAxis = OperatingSegmentsMember`, which filers add to segment
  figures), axis `total` for the consolidated value; metrics from `silver.segment_metric_tags`.
- **Gold** (`gold.refresh_segment_financials`): members matched across filings (same folded
  label, or a member that disappears before another appears with the same restated value),
  then the main pipeline's quarter rules (tag priority, latest filing, Q4 = FY - 9 months when
  80-120 days, so 16-week quarters fit; since 053 a year restated after it was first reported is
  paired with the nine months of its own reporting cycle, so a recast never makes one inflated
  quarter: JPMorgan's FY2022 Q4 CIB; since 200 a 10-Q's figure dated as a whole year ranks after
  an annual report's, as gold's does: Comfort Systems' Q1 2026 10-Q dates Q1 2025 as the year;
  since 230 a filing is read as the company its XBRL names, as gold's are (Entergy Corp's 10-Qs
  stored under Entergy Arkansas), an annual report's year under Q4's dates ranks after the derived
  quarter (L3Harris' Communication Systems), and two QNames with one label are two members when
  every filing giving both puts them more than half apart: CarMax's two "Other" lines),
  then TTM over four contiguous quarters. `gold.segments`
  adds fiscal and calendar labels with 014's rules. Since 062 it works one company at a time, so a
  call's cost grows with its companies, not with the square of their facts (053's body took 83 s for
  25 companies and over 11 minutes for 50; 062 takes 5.8 s for 222).
- **Quality** (`ops.check_segments`): the members of each axis vs `gold.quarterly_financials`
  for the same period end, within 1% (one overlapping subtotal allowed); warnings
  `segment_sum_<axis>`. Since 200, `segment_negative_quarter` (warning): a derived quarter of
  revenue, capex or depreciation below zero by more than a tenth of the member's largest reported
  quarter, where its reported quarters (two at least) are all above zero; the detail names the
  year's filing and the nine months' (the two are on different bases: a recast the other never
  made, or a filer's mistagged row, Zoetis' Dogs and Cats). Since 231, `segment_over_revenue`
  (warning): a member of revenue above three times the quarter's revenue, which the cover rule
  passes when another set of members makes the total (Kopin's Medical); and
  `segment_high_quarter` (warning): a derived quarter of revenue, capex or depreciation above five
  times the member's largest quarter reported within 400 days (three at least, all above zero:
  Tigo's EMEA in another scale).
- `--rebuild` re-projects `raw_gzip` with the current axes and labels and re-derives silver
  and gold, without reading a document (after changing `segment_axes`, `segment_metric_tags`
  or label rules; label rule changes need it). The web app repairs labels stored before the
  run-on rule (`Assetand Wealth Management`) as it displays them (`displayNames.ts`
  `segmentLabel`, the same rule: change both), so a rebuild for labels alone can wait.

## Run

```bash
make financials                                    # facts-fetcher for tracked companies
make financials-rebuild                            # facts-fetcher --rebuild
make financials-bulk ZIP=/path/to/companyfacts.zip LIMIT=500   # facts-fetcher-bulk, local zip
.venv/bin/facts-fetcher-filings --since 2019-01-01  # filings companyfacts lacks (SEC for instances)
make segments LIMIT=2000                           # facts-fetcher-segments
make segments-rebuild                              # facts-fetcher-segments --rebuild
```

CronJobs on k3s (New York time; [helm chart](../../deploy/helm/tributary/README.md)):

| Job | Command | When |
|---|---|---|
| `financials` | `facts-fetcher` | nightly 04:00 |
| `financials-bulk` | `facts-fetcher-bulk` | nightly 05:00, up to 60 rounds of 500 changed companies, no pause; then the extremes and coverage reports |
| `filing-facts` | `facts-fetcher-filings` | daily 09:30; ships suspended until its first run by hand |
| `segments` | `facts-fetcher-segments` | hourly at :20, then the catch-up (above); ships suspended, unsuspended in the Flux release; no SEC access |
| `financials-rebuild` | `facts-fetcher --rebuild` | suspended: an emergency rebuild of everything at once; no SEC access |

Config (env): `DATABASE_URL`, `SEC_USER_AGENT` (both required; the bulk job needs no
`SEC_USER_AGENT` with `--zip`, the segments job and `--rebuild` none at all), `BULK_DIR` (default
the system temp dir), `BULK_LIMIT` (default 500), `BULK_ROUNDS` (default 1), `BULK_PAUSE_SECONDS`
(default 0), `SEGMENTS_LIMIT` (2000), `SEGMENTS_BATCH` (25), `SEGMENTS_ROUNDS` (1),
`SEGMENTS_PAUSE_SECONDS` (0), `CATCHUP_SECONDS` (1200; 0: no catch-up), the `FILING_FACTS_*`
settings above, `LOG_LEVEL`.
SEC requests share one rate limit with every other service (`libs/sec`): `SEC_CALLER_CLASS`
(`batch` for every job here) and `SEC_LIMITER_DATABASE_URL` (default `DATABASE_URL`).

## Tests

`pytest services/facts-fetcher`: `test_ixbrl.py` (extraction, labels, projection) on NVIDIA's
full 10-K/10-Q (the parser's fixtures) and trimmed Apple, Coca-Cola and PepsiCo documents in
`tests/fixtures/ixbrl/` (made with `tests/trim_ixbrl.py`, which streams a filing and keeps only
the segment metric facts and their contexts); `test_segments_db.py` (loader, renames, Q4, TTM,
quality check, rebuild; 200's rule and check on Comfort Systems' and Zoetis' extracts as stored on
hermes, trimmed to revenue, in `tests/fixtures/segments/`) with `TEST_DATABASE_URL`. `test_gold_selection.py` holds one case per rule of
migrations 038-043, 050 and 057's debt check, each shaped like the filing it came from (Flowserve's zero
revenue, M&T's bank revenue, NVIDIA's securities and dividends, Ford's debt, Legacy Housing's 2033 date,
DTE Energy's 10-Qs under DTE Electric, ...); `test_bank_metrics.py` a bank's own lines (048). Also the full bronze → silver → gold path against trimmed real
companyfacts payloads in `tests/fixtures/` (`test_pipeline.py`; shared `conn` / `loaded`
fixtures in `conftest.py`), and the bulk loader on small zips. `test_filings.py`: instances (trimmed real
ones in `tests/fixtures/instance/`, made with `tests/trim_instance.py`), projection, and with a database the
gap, catch-up, instance, extension-tag and member-sum paths; `test_ifrs.py`: IFRS filers, currencies, half years and
borrowings (056). `test_extremes_db.py`: the extremes report's ranks, explanations and CLI (072).
`test_coverage_db.py`: each kind of coverage gap, its cause and reason, first_seen, the readers and the
monthly sample (076).
`test_golden_10k.py` checks gold
against 149 figures printed in five companies' 10-Ks, loading their companyfacts from
`tests/fixtures/golden/` ([tests/golden](../../tests/golden/README.md)). Database tests
need `TEST_DATABASE_URL`.
