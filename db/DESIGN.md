# db: design notes

What each migration adds and why, with the measurements behind its thresholds. The entry point is
[README.md](README.md) (schemas, how migrations run, the list of migrations). Each migration's own header
has its lock impact on production; [transforms/](transforms/README.md) lists the latest body of each function.

## What each migration adds

### 001_bronze.sql

`001_bronze.sql`: `bronze.filings`, one row per (filing, filer) from the `filings.raw` topic, the
Kafka message untouched.

### 002_companies.sql

`002_companies.sql`: company identity (FR5): `silver.companies`, `silver.company_ciks`,
`silver.company_aliases`, `silver.normalize_name` and `silver.resolve_company`. `company_id` is the
first CIK in the company's lineage.

### 003_financials.sql

`003_financials.sql`: XBRL financials: `bronze.company_facts` (each distinct companyfacts payload per
CIK), `silver.metrics`, `silver.metric_tags`, `silver.financial_facts`, `gold.quarterly_financials`
and the first refresh functions.

### 004_documents.sql

`004_documents.sql`: `bronze.filing_documents` (each filing's primary document, gzip),
`silver.filing_sections` and the view `gold.filing_sections`.

### 005_filings_coverage.sql

`005_filings_coverage.sql`: `bronze.filings_daily_coverage`, how much of each day the live poller
caught before the daily-index backfill filled the rest.

### 006_user_access.sql

`006_user_access.sql`: the `authz` schema and `authz.user_access` (user, company, tier), written by
authz-sync.

### 007_query_api_rls.sql

`007_query_api_rls.sql`: the `query_api` role and the policies on `gold.quarterly_financials` and
`silver.filing_sections` (behind `gold.filing_sections`) ([rls/](rls/README.md)).

### 008_filing_urls.sql

`008_filing_urls.sql`: a column grant on `silver.financial_facts (cik, accession_no)`, for SEC links
in financial citations; never the values.

### 009_filing_exhibits.sql

`009_filing_exhibits.sql`: `bronze.filing_exhibits`, 8-K exhibits (EX-99.x press releases); the
parser stores each as a section keyed by its type ("EX-99.1").

### 010_ops.sql

`010_ops.sql`: the `ops` schema's first views (`ops.filing_latency`, `ops.filings_daily`,
`ops.filings_daily_coverage`, `ops.companyfacts_lag`) and the `ops_reader` group role (SELECT on
`ops` views only).

### 011_bulk_financials.sql

`011_bulk_financials.sql`: XBRL for every SEC filer from the nightly companyfacts.zip beside the
per-company API: `bronze.company_facts.raw_gzip` (the whole payload, so a tag change re-projects
without the SEC) and `source`, `bronze.bulk_loads` checkpoints, set-based refreshes over arrays of
CIKs and companies, `gold.financials_pending`.

### 012_more_metrics.sql

`012_more_metrics.sql`: the full income statement, balance sheet and cash flow lines as metrics.

### 013_submissions.sql

`013_submissions.sql`: every filer's filing history and metadata from the nightly submissions.zip:
`bronze.submissions`, `bronze.submission_filings`, `bronze.submissions_loads`,
`silver.refresh_company_metadata`, and the view `silver.filings` (live feed and history unioned).

### 014_gold_calendar.sql

`014_gold_calendar.sql`: calendar quarters, fiscal labels, TTM and derived metrics
(`gold.derived_financials`, `gold.derived_metrics`, the view `gold.financials`), and the data-quality
checks run after every gold refresh (`ops.check_financials`, `ops.quality_runs` /
`quality_companies` / `quality_findings`, `ops.quality_summary`, `ops.quality_issues`).
`gold.refresh_financials` runs both refreshes and the checks.

### 015_gold_tiebreaks.sql

`015_gold_tiebreaks.sql`: deterministic tie-breaks, so repeated gold refreshes pick the same row.

### 016_seed_source.sql

`016_seed_source.sql`: history loaded by `doc-fetcher-seed` carries `source = 'seed'` and its
corrected acceptance time; earlier seed rows are marked and corrected.

### 017_ui_data.sql

`017_ui_data.sql`: what the research UI reads: `gold.latest_financials` (security_invoker, RLS
applies), `gold.financials_coverage` (company ids with financials only; runs as its owner, so
public), `silver.filings` granted as the public SEC filing index, and the functions
`gold.expected_filings`, `gold.filing_recap`, `gold.filing_flags`, `gold.peer_candidates`.

### 018_segments.sql

`018_segments.sql`: segment and KPI data from the stored 10-K/10-Q documents' inline XBRL
(facts-fetcher's `facts-fetcher-segments`): `bronze.filing_xbrl`, `silver.segment_facts`,
`gold.segment_financials` (RLS `granted_financials`, like quarterly financials) and the view
`gold.segments` (fiscal/calendar labels), the `segment_sum_*` quality checks
(`ops.check_segments`) and `ops.segment_load_status` for `ops_reader`.

### 019_sec_rate_limit.sql

`019_sec_rate_limit.sql`: one SEC rate limit for every process: a token bucket in one locked row
(`ops.sec_rate_limit`, `ops.sec_rate_classes`), taken by `ops.sec_take_token` before every SEC
request and slowed by `ops.sec_report_throttle`, with priority classes so live traffic goes ahead of
bulk loads; `ops.sec_rate_limit_status` for `ops_reader` ([libs/sec](../libs/sec/README.md)).

### 020_doc_crawl.sql

`020_doc_crawl.sql`: the document crawl's queue and checkpoint (`ops.doc_crawl_targets`, planned by
`ops.doc_crawl_plan`), its pause switch (`ops.doc_crawl_control`) and the `ops.doc_crawl_progress` /
`ops.doc_crawl_status` views for `ops_reader`.

### 021_section_diffs_search.sql

`021_section_diffs_search.sql`: full-text search and "what changed" over parsed sections, both
built by the parser's `parser-index` job: `gold.section_search` (one row per ~2,000-character
passage: offsets + tsvector, GIN index, no text; `gold.refresh_section_search`),
`gold.section_diffs` / `gold.section_changes` (paragraph-level Risk Factors and MD&A diffs vs the
comparable earlier filing: offsets and word-diff opcodes, no text), all three under RLS
`granted_filings`; the checkpoint `ops.section_index` with `ops.section_index_priors` /
`ops.section_index_pending`, and `ops.section_change_summary` / `ops.section_index_status` (counts
only) for `ops_reader`. All three gold tables are derived: rebuild them by running the job.

### 022_sec_limiter_role.sql

`022_sec_limiter_role.sql`: the `sec_limiter` group role: EXECUTE on `ops.sec_take_token` /
`ops.sec_report_throttle` only (now SECURITY DEFINER with a fixed `search_path`, revoked from
PUBLIC), no table access. The login is created on the host
([deploy/helm/tributary](../deploy/helm/tributary/README.md), "SEC limiter login").

### 023_data_notes.sql

`023_data_notes.sql`: the `restatement` check (severity `info`) in `ops.check_financials` and
`ops.quality_summary`, and the Query API's read of `ops.quality_findings` / `ops.quality_companies`
(USAGE on `ops`, RLS `granted_financials`) for the product's data notes.

### 024_gold_ignores_proxy_statements.sql

`024_gold_ignores_proxy_statements.sql` (found by the [golden 10-K figures](../tests/golden/README.md)):
`gold.refresh_quarterly_financials` skips facts from proxy and information statements (forms
starting DEF or PRE; silver keeps them), and adds Costco's 10-Q pre-tax tag
(`IncomeLossAttributableToParent`, third `pretax_income` tag). Needs `make financials-rebuild`.

### 025_filing_sections_company_pushdown.sql

`025_filing_sections_company_pushdown.sql`: `company_id` first in `gold.filing_sections`' DISTINCT
ON key (same rows), so a company filter reaches the base tables' indexes instead of de-duplicating
every section first.

### 026_feed_status.sql

`026_feed_status.sql`: `ops.feed_status()`: when the newest filing was accepted by EDGAR and when
it reached bronze, two timestamps and nothing else. It is SECURITY DEFINER (query_api still can't
read `bronze.filings`) and backs the Query API's public `/v1/status`, which the
[outside uptime check](../deploy/uptime/README.md) reads.

### 027_filing_completeness.sql

`027_filing_completeness.sql`: `ops.filing_completeness` (per day of EDGAR's daily index:
accessions indexed, accessions missing from bronze at the last check, rows republished), written
by the nightly completeness check ([poller-backfill](../services/poller/README.md#backfill-fr1b)),
and `ops.filing_completeness_status` for ops_reader. Counts only.

### 028_public_status.sql

`028_public_status.sql`: the public status page (Query API `/v1/status/data`): four SECURITY
DEFINER functions (search_path pinned, EXECUTE only for query_api, like 026) that return
aggregates only: `ops.public_ingest()` (last 7 days of `bronze.filings`: filings, how many the live
feed caught, p50/p95 seconds from acceptance to bronze), `ops.public_completeness()` (the last 30
days of `ops.filing_completeness`), `ops.public_coverage()` (companies with gold financials by a
loose index scan of its primary key, stored documents, search-indexed filings and sections) and
`ops.public_quality()` (`ops.quality_summary`). It also indexes `bronze.filings (filed_at)` so the
7-day window is a range scan; the index is built inside the migration, so writes to
`bronze.filings` wait for it.

### 029_gold_quality_fixes.sql

`029_gold_quality_fixes.sql`: two causes of the quality checks' errors in
`gold.quarterly_financials`: flow metrics tagged at an instant (UnitedHealth's dividend payment
dates) no longer become extra quarter rows (1,838 rows on hermes), and a derived quarter that
comes out negative for a metric that can't be (revenue, costs, capex, D&A, SBC, buybacks,
dividends) is left missing instead of published (11,320 rows; e.g. Cytek's Q4 2022 revenue at
-$112.7M after a later 10-K re-tagged the year). Needs `make financials-rebuild`.

### 030_public_access.sql

`030_public_access.sql` (open access, layer 2): `authz.public_access` and `authz.user_tiers`
(written by authz-sync), the read rule `authz.readable_companies(tier)` / `authz.can_read`,
`authz.catalog_companies()` (catalog membership: companies with gold financials or a stored
document, read by authz-sync) and the nine `granted_*` policies of the time re-pointed at the rule.
Ships with `public_access` empty: no one's access changes until the catalog is opened
([app/README.md](app/README.md), "Open access").

### 031_gold_one_quarter_series.sql

`031_gold_one_quarter_series.sql`: one non-overlapping series of quarters per company and metric in
`gold.quarterly_financials`. Gold kept one row per period end, so a quarter reported with two
(start, end) pairs survived twice: an end date a day apart (NVIDIA's Q2 FY2011 ends Aug 1 in the
10-Q, Jul 31 in a later 10-K), last year's quarters re-labelled to another calendar in this
year's comparatives (ATI, Dine Brands), calendar-month quarters next to fiscal ones after a
change of fiscal year (TranSuite.org). On hermes that was 11,080 `overlapping_quarters` findings
at 620 companies. The rule, for duration rows (instants are points and keep one row per date):
(a) calendar votes: per company and date, how many metrics have a balance-sheet value on it and
how many have any fact ending on it; a quarter scores its last day plus the day before its first
day, so the series whose boundaries carry the company's own balance sheets wins (a re-labelled
comparative has none); (b) rank, best first: instant votes, metric votes, then 029's order
(tag priority, reported over derived, latest filed, accession, ...), then period end: total, so
refreshes stay byte-identical; the same order picks the one row per period end; (c) two rows
overlapping by more than 7 days conflict (quarters are 80-120 days, so they can't share a
series; up to 7 days is a start tagged a day or two early, tolerated like the TTM's 0-7 day
gaps); (d) greedy, best first: a row is dropped only for a kept row it conflicts with (no
quarter is lost to a chain), and rows without a conflict are untouched. Derived quarters never
mix series: both inputs come from one year-to-date chain (same start), and the start-day vote
keeps the Q4 of the chain whose quarters are kept. A read-only simulation on hermes' gold took
the 620 companies from 11,041 overlaps to 1,686, all of 1-7 days, dropping ~6,400 rows; the
fixture companies (Costco's 16-week Q4 included) and the golden 10-K figures are unchanged.
Trade-off: when a company re-labels and also restates last year's quarters (ATI 2022-2023),
gold keeps the original filing's dates and values. Needs `make financials-rebuild`.

### 032_open_access_speed.sql

`032_open_access_speed.sql` keeps the cross-company routes fast with the catalog open, without
changing who reads what: `gold.latest_value(company, span, metric)` (`gold.latest_financials`' rule
as one index lookup per table, security invoker, inlined), a last column `filed_on` on
`silver.filings` (the date from the row's own table, so a window reaches both UNION branches), and
`gold.search_passages` (search's first stage: `@@` isn't leakproof, so under RLS the GIN index on
`gold.section_search` is unusable; SECURITY DEFINER with `authz.readable_companies('filings')`
applied inside, search_path pinned, `query_api` only, returns offsets and ranks, no text), and
`gold.expected_filings_recent` (017's estimates for every readable company, from the last 1,500 days
of reports). No index is built; the view takes a brief lock (`lock_timeout` 30 s, the migration fails
rather than queueing readers).

### 033_filing_sections_accession_pushdown.sql

`033_filing_sections_accession_pushdown.sql`: `gold.filing_sections` outputs `s.accession_no`, the
key column, so a filter on accession reaches the base tables too. Before it, `gold.filing_flags` and
so `/v1/filings/{acc}/recap` sorted all 1.8M sections and timed out, and
`gold.refresh_section_search` sorted them once per batch (locally 3.3 s → 12 ms). Replacing the view
takes ACCESS EXCLUSIVE on it, so its `lock_timeout` is 3 s: if the hourly section-index job holds
the view, the deploy hook fails fast (re-run it) instead of queueing every filing page behind it.

### 034_company_search.sql

`034_company_search.sql`: `silver.search_companies(q)`, what a search box does with what people
type: exact ticker first (`BRK.B` = `BRK-B`), then CIK, exact name, retired ticker or former name,
then prefix, a later word, and contained (3+ characters), with spaces ignored for `JP Morgan` →
JPMorgan Chase. `silver.resolve_company` keeps its exact-match meaning for formulas and the
sandbox. Reads all 33,000 aliases per call (25-38 ms on hermes); no index was needed.

### 035_value_readings.sql

`035_value_readings.sql`: the one definition of how a figure may be read: `gold.not_meaningful`
(thresholds from the data, in its header), `gold.not_applicable_metrics` (banks),
`gold.period_status` ("stale", once: over 300 days behind the company's latest period is old, over
45 is behind), `gold.latest_period` and `gold.latest_reading` (032's `gold.latest_value` plus the
reading, inlinable, under RLS). New functions only; no table changes and nothing to rebuild.

### 036_annual_per_share.sql

`036_annual_per_share.sql`: `gold.annual_per_share`: the 10-K's own EPS and weighted shares per
fiscal year, SECURITY DEFINER because `query_api` has no grant on the facts table's values, with
`authz.readable_companies` as its only rule.

### 037_check_segments_subtotal.sql

`037_check_segments_subtotal.sql`: `ops.check_segments` no longer adds a reconciliation member that
just restates the segments' sum (NVIDIA's "109.0% more" is 4.5%). Stored findings keep their old
figure until the check runs again (`make segments-rebuild`, or `SELECT
ops.check_segments(array_agg(DISTINCT company_id)) FROM gold.segment_financials`).

### 038_metric_tags_moved.sql

`038_metric_tags_moved.sql`: tags a line moved to (Nike's investments to
`DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent`, DTE's and Xcel's revenue to
`RegulatedAndUnregulatedOperatingRevenue`, Tesla's, Adobe's, Lennar's and Oracle's debt to
`LongTermDebt` / `LongTermNotesPayable` / `LongTermNotesAndLoans` / `DebtCurrent` /
`NotesPayableCurrent`, small filers' `Cash`, VF's `PaymentsForCapitalImprovements`) and
`silver.metric_sums`: a line filed as two tags, both from one filing for one date (a bank's
`InterestIncomeExpenseNet + NoninterestIncome`; NVIDIA's `DebtSecuritiesCurrent + EquitySecuritiesFvNi`).
A sum's parts are `silver.metric_tags` rows with `gold_line = false`: stored, never a line alone.
Needs `financials-rebuild`; backout `backout/gold_rules_038_041.sql` (038-041 together).

### 039_gold_fact_selection.sql

`039_gold_fact_selection.sql`: `gold.usable_facts(ids)` (silver joined to the tags by tag, so a tag
two metrics map serves both: `EarningsPerShareBasicAndDiluted` gave no diluted EPS at 173 of the
sample's companies; the sums; a loss quarter's basic EPS as diluted; without proxy statements,
periods ending over 7 days after their filing, debt over five times both liabilities and assets, or
a fallback debt tag at a bank; a fallback debt total less its current portion, where it is one:
equal to the current portion, or above it and above all noncurrent liabilities; below the current
portion it is the noncurrent line) and `gold.best_facts(ids)` (each tag's latest filing, then for
revenue: a zero loses to another tag's later or same-filing value of $1M or more; Revenues under 20%
of contract revenue is a part; then tag priority). `gold.refresh_quarterly_financials` reads
`best_facts` (031's series rule unchanged), drops a reported quarter rounded for a sentence for the
exact year-to-date difference (NVIDIA's dividends 6,000 → 6,047), and adds gross profit as revenue
less cost where none is printed, behind the guard in the header (SIC, cost ≥ 15% of revenue, margin
≥ operating margin, no large unexplained cost, within 8 points of the company's median, quarters
since 2019). Validated on hermes where gross profit is reported: 98.5% within a point; fills 7,675
quarters at 559 companies.

### 040_gold_derived_rules.sql

`040_gold_derived_rules.sql`: `gold.refresh_derived_financials` adds a TTM from the stated year where
four quarters don't exist (not when a must-be-positive year is negative or below its own quarters;
ends within 7 days are one year, 031's rule, so ATI's FY2021 tagged ending Dec 31 and Jan 2 is in
gold once), and net debt's rules: investments inside cash aren't subtracted twice; a recent, material
investments series with no value at the date, where the balance sheet has room for it, makes net
debt absent; so does debt that can't carry its interest (Ford). Net debt counts short-term
investments only.

### 041_quality_findings.sql

`041_quality_findings.sql`: `ops.check_financials` reads `best_facts` for the annual comparison,
flags negative debt as an `impossible_value`, and adds `mistagged_fact` (error: a period after its
filing, debt over five times liabilities and assets), `net_debt_gap` (warning) and a repeated
`series_gap` (the same quarter missing three or more years); `ops.quality_summary` lists them.

### 042_fiscal_year_end_month.sql

`042_fiscal_year_end_month.sql`: `silver.fiscal_year_end_month(mmdd)`, the month a 52/53-week year
belongs to (a day of 1-7 is the month before). The screener's filter and sort; labels unchanged.

### 043_interest_expense_sign.sql

`043_interest_expense_sign.sql`: interest expense is a cost, so `gold.usable_facts` reads it as
`abs(value)` under every tag (filings flip its sign between filings and in comparatives: Disney's
FY2025 10-K -1,812M against +1,396M nine months in its 10-Qs made Q4 -3,208M; it's 416M), and a
derived interest expense quarter that is still negative is left out, like 029's other costs. On
hermes before: 2,951 negative quarters at 986 companies, 1,096 `sign_flip` findings. Silver keeps
the filing's figure. Needs `financials-rebuild`; backout `backout/interest_expense_043.sql`.

### 044_company_search_order.sql

`044_company_search_order.sql`: breaks ties within a rank by whether the company has figures here
(`gold.financials_coverage`, public ids) and the normalized name's length, so "bank of" lists Bank
of America before Bank of Chile (a 20-F filer) and isn't pushed down by an SEC suffix (`/DE/`).

### 045_filing_events.sql

`045_filing_events.sql`: lets the Query API read 8-K item numbers: a column grant on
`bronze.submission_filings (accession_no, cik, items)` (filing-index metadata, public like
`silver.filings`) and `silver.company_8ks(company, from)`, one company's 8-K and 8-K/A with their
items as an array (NULL until the nightly submissions load has the filing). The earnings and
events routes read it ([query-api](../services/query-api/README.md#earnings-and-events)).
Catalog changes only: the GRANT takes no lock on the table.

### 046_sectors.sql

`046_sectors.sql` (F4): `silver.sic_sectors`, Tributary's own open grouping of the SEC's SIC codes
into 12 sectors and 88 industries (ranges, never overlapping; the judgment calls are in its
header), and the view `silver.company_sectors`.

### 047_business_peers.sql

`047_business_peers.sql`: what the parser image's weekly `parser-peers` job derives from 10-K
Item 1 text: `gold.business_profiles`, `gold.business_peers` (cosine similarity, shared terms) and
`gold.business_mentions` (competitors named, with the sentence's offsets), all under RLS at
`filings` (a peer row needs both companies readable), and `silver.co_registrants()` (SECURITY
DEFINER: query_api still reads no `bronze.filings`), companies filing one combined 10-K (PG&E Corp
and Pacific Gas & Electric). `160_business_relations.sql` (Morgan 11-14): `gold.business_relations`,
the companies a business section names outside competition (customers, suppliers, partners,
owners, with `ownership` when one holds a majority of the other), RLS like the mentions, which
query_api/peers.py keeps out of the peers; and Exxon's industry, 2900-2999 and 5170-5179, reads
"Integrated oil, refining & marketing" (the screener maps a saved screen's old name).

### 048_bank_metrics.sql

`048_bank_metrics.sql`: a bank's own lines: `net_interest_income`, `noninterest_income`,
`noninterest_expense`, `provision_for_credit_losses`, `loans` (net of the allowance), `deposits`,
`cet1_ratio` (where tagged) and the derived `efficiency_ratio`; its header has the tags measured on
every bank's companyfacts and why net interest margin, tangible book value and ROTCE are left out.
Needs `financials-rebuild`; backout `backout/bank_metrics_048.sql`.

### 049_kpis_cash_flow.sql

`049_kpis_cash_flow.sql` (F5): maps what the analysts asked for that filings tag but gold didn't
read: the cash flow statement's `investing_cash_flow`, `financing_cash_flow`, `change_in_cash` and
its ending `cash_and_restricted_cash` (what the change reconciles to; `cash` stays the balance
sheet's line), `contract_liabilities_current` (customer advances and billings ahead of revenue),
`contract_liabilities` (the total, or current + noncurrent as a 038 sum),
`remaining_performance_obligations` (revenue under contract not yet recognised: the nearest us-gaap
element to a backlog) and `accounts_payable`; plus the derived `cash_and_investments` (cash and
short-term investments by net debt's own reading, so net debt = debt - cash and investments; n/a
for a bank, like net debt) and `gold.figure_facts`, the facts behind one figure for the Query API's
`/components` (SECURITY DEFINER under `authz.readable_companies`, like 036). Tags and coverage
measured on 599 random companies are in its header; on the 613-company sample rebuilt before and
after it, every existing gold row was identical. Needs `financials-rebuild`; backout
`backout/kpis_049.sql`.

### 050_filers_debt_signs.sql

`050_filers_debt_signs.sql` (F7a): reads a filing's facts as the company's whose CIK the filing's
own XBRL names (`bronze.filing_xbrl.entity_cik`) when that CIK filed it: since July 2026 the SEC's
companyfacts files some multi-registrant 10-K/10-Qs only under a co-registrant (DTE Energy's under
DTE Electric, Southern's under Mississippi Power; 91 filings in a year), so their gold had stopped
and nine subsidiaries with gold of their own showed the parent's figures. `gold.usable_facts` takes
those facts from the CIK's company (`lent`) and gives them to the named one (`borrowed`);
`gold.companies_for_ciks` tells the facts loaders which companies a changed payload reaches;
`gold.filed_by` is the filer test. Debt balances read as `abs(value)` like 043's interest expense;
debt parts at 1,000 or 1,000,000 times the same filing's own total are left out (`mistagged_fact`,
rule `debt_parts_scale`: Bank First's 2019 10-K). Stock-based compensation keeps its sign (its
negative quarters reconcile with the filings' year to date: forfeitures, remeasured liability
awards); its `sign_flip` is severity `info`, rule `benefit`, unless another filing reports the
quarter positive. Measurements in its header. Needs `financials-rebuild`; backout
`backout/filers_debt_050.sql`.

### 051_filing_figures.sql

`051_filing_figures.sql`: `gold.filing_figures(company, accession)`: one filing's facts as gold
reads them and the net debt, cash and investments and free cash flow computed from that filing alone
(040's rules), for the thesis check's guard against certifying the app's own figure (Query API
`/v1/companies/{id}/filings/{accession}/figures`). SECURITY DEFINER under
`authz.readable_companies('financials')`, like 036 and 049. No rebuild.

### 052_search_sort_total.sql

`052_search_sort_total.sql`: `gold.search_page`: 032's `search_passages` with an order (`relevance`
or `date`) and a `total` of the matching sections, for the search page's count and "Newest first".
Same SECURITY DEFINER read rule; `search_passages` stays for an API pod from before it. Catalog
only: no table is locked.

### 053_segment_same_basis.sql

`053_segment_same_basis.sql`: replaces `gold.refresh_segment_financials` (018's body + edits marked
"053"): a segment quarter derived as a year-to-date difference (Q4 = FY - 9 months) whose later
value was restated after it was first reported takes that value from the first filing on or after
the earlier value's filing, so both come from one reporting cycle and one segment basis (JPMorgan's
FY2022 Q4 CIB was its FY2024 10-K's recast year, with Commercial Banking, less the old nine months:
$22.13B beside $12B quarters, and the TTM fell 10% when it left the window). Measured on
production's segment facts of JPM, NVDA, DECK and VRT, both bodies run on a throwaway copy: 13 of
1,034 quarters change (and the TTMs over them), each now in line with its neighbours and the
reported totals: JPM CIB FY2022 Q4 $22.13B -> $10.60B; NVIDIA's FY2024 geography TTMs now equal its
FY2024 10-K (US $26.966B, Taiwan $13.405B, China $10.306B) and its FY2024/FY2025 Q4 "Corporate"
operating income -$1.35B/-$1.84B instead of $41.4B/$92.6B; Vertiv's FY2021 Q4 regions sum to $1,411M
against $1,410M of revenue (was $1,580M) and its FY2020 Q4 products/services to $1,020M/$285M (was
$780M/$525M); Deckers unchanged. A year reported once differently but later as first reported
(Vertiv's FY2023 10-K on FY2022) isn't "restated": the latest value, as before. Needs the segments
refresh after the deploy (`gold.refresh_segment_financials` over every company in
`gold.segment_financials`, in batches, or `make segments-rebuild`, which also re-projects the stored
extracts), then `ops.check_segments`; backout `backout/segments_same_basis_053.sql`. Catalog only.

### 054_insider_transactions.sql

`054_insider_transactions.sql`: insider filings: `bronze.ownership_documents` (each Form 3/4/5's
ownershipDocument XML as filed, from doc-fetcher), `silver.insider_filings` (issuer company, form,
period, reporting owners with their relationship as jsonb) and `silver.insider_transactions` (each
line of the non-derivative and derivative tables in document order), filled by
`silver.refresh_insider_filings(accessions)`: XMLTABLE in Postgres, delete then insert, idempotent on
the accession; a document that isn't well formed XML, or whose issuer isn't a company here, gets no
silver rows. Both silver tables: GRANT SELECT to query_api, RLS `granted_filings` on company_id
(030's form). New tables and functions only: nothing existing is locked. Volume and cost in the
doc-fetcher README ("Insider filings").

### 055_filing_xbrl_facts.sql

`055_filing_xbrl_facts.sql` (F8a): reads a filing's own XBRL where SEC companyfacts doesn't carry
it: the filings companyfacts never received (52 of 12,006 10-K/10-Qs in 200 days: Citigroup's 2026
10-Qs, Clorox's FY2026 10-K), a company's own tags proven to be a standard line (NVIDIA's 10-K capex
tag, FY2016-22) and balance sheet lines filed only by segment member (Ford's and GM's debt, summed
where the members are lines of the consolidated balance sheet). `silver.financial_facts` gains
`taxonomy` and `source` (`companyfacts`, `filing`: the filing's own XBRL while companyfacts lacks it,
`filing_extra`: what companyfacts never carries); `silver.metric_tags` gains `company_id` (a
company's own tag) and a primary key with the taxonomy; `silver.member_sums` names each sum.
`bronze.filing_instances` keeps instance documents fetched from EDGAR, `bronze.filing_facts` each
filing's facts as read (with where from), `silver.refresh_filing_facts` maps them into silver,
`silver.filing_facts_caught_up` and `silver.supersede_filing_facts` hand a filing back to
companyfacts once it has it, so a filing's facts are never in silver twice. `gold.usable_facts`
joins tags by taxonomy and company. Filled by facts-fetcher's `facts-fetcher-filings`
([README](../services/facts-fetcher/README.md), "Filings companyfacts lacks"); measurements and the
proofs in its header. Locks: two ADD COLUMNs with constant defaults and a NOT VALID CHECK on
`silver.financial_facts` in one statement (no rewrite, an instant of ACCESS EXCLUSIVE; lock_timeout
3 s), the primary key of the 122-row `silver.metric_tags` rebuilt. Backout
`backout/filing_xbrl_facts_055.sql`.

### 056_ifrs_currencies.sql

`056_ifrs_currencies.sql` (F8a): reads foreign filers: 984 of the 6,066 listed companies had no
financials, 525 of them 20-F/40-F filers whose companyfacts carry ifrs-full tags (486) or US GAAP in
their own currency, which silver never read (us-gaap only, USD only). `silver.metric_tags` gains the
core IFRS tags (revenue, operating profit, profit, EPS, assets, equity, cash, borrowings, operating
cash flow, capex...: counts and the borrowings evidence in its header), after each metric's us-gaap
ones. `silver.unit_fits` lets silver keep an amount in any ISO currency; `gold.usable_facts` reads
each company in one currency, its reporting currency (the one most of the monetary facts of its
latest report are in, so a 20-F's convenience translation drops out), and computed amounts take it
too. `gold.latest_reading` gives an amount in another currency the status `other_currency` with its
`unit` (DROP and CREATE: one more column), so the screener, size bands and the web's medians never
put it beside dollars; ratios compare as before. A year or a half-year is never split into quarters
(gold derives a quarter only from year-to-date figures 80-120 days apart): a 20-F filer has fiscal
years (040's stated-year TTM) and year-end balances; one whose 6-Ks tag quarters (Birkenstock) has
them (companyfacts stopped carrying 6-Ks in April 2026; since finding 147, 2026-12-04,
facts-fetcher-filings reads them from the 6-K's own XBRL). On the 517 such companies with a payload, rebuilt locally from production's payloads: 490 get
gold (revenue 426, net income 487, total assets 484, operating cash flow 477), 113 of them with
quarters since 2024, none with two currencies; about 200 companies with gold today (Alibaba, Toyota,
ASML, Canadian National...) move from scraps of convenience-translated dollars to their own
currency. Every gold row of the 46-company replica (all USD) was identical. Needs the
financials-rebuild job (re-projects the stored payloads with the IFRS tags, no SEC requests).
Catalog changes and small inserts only. Backout `backout/ifrs_currencies_056.sql`.

### 057_currency_readings.sql

`057_currency_readings.sql` (F8b): reads the ~700 companies in their own currency where 056 still
read dollars. `gold.amount_currency(company)`: its amounts' currency (the latest revenue row's unit,
else net income's, else USD; 060 adds annual-only filers). 035's not-meaningful rules gain a currency
(`gold.not_meaningful`'s fifth argument): the absolute bases (revenue under $100K, growth over 1,000%
from under $10M) apply only to dollar amounts, the ratio bounds to every currency; the four-argument
form reads as dollars (an older Query API). Why not per-currency equivalents: there are no exchange
rates here, a fixed table would drift unnoticed, and the bases exist for shells and pre-revenue
filers, which file in dollars. `gold.latest_reading` passes the base's currency (one PK probe, six
metrics only; still inlinable). `gold.filing_figures` (051) returns each figure's `unit` (DROP and
CREATE, 051's grants). `ops.check_financials` (050's body) compares a debt fact with liabilities and
assets in its own unit (a 20-F's convenience dollars beside yen debt read as a scale slip). Catalog
only, no rebuild; findings change at each company's next check. Backout
`backout/currency_readings_057.sql` (tested: functions equal to a database at 056).

### 058_bank_holding_companies.sql

`058_bank_holding_companies.sql` (owner's decision): adds Charles Schwab, American Express,
Synchrony and Ally to the banks by company id in `gold.not_applicable_metrics` (049's body
otherwise): bank holding companies the SEC files under brokers (6211) or finance services (6199),
SICs whose other filers aren't banks (Ally's 6022 already counted; listed so a SIC change can't drop
it). That function is the only list of banks: readings, the screener's `not_applicable`, the bank
template and peers' bank columns all read it. Their next gold refresh drops the fallback debt tag
(`LongTermDebt`) at a bank (039's rule), which is the only debt tag American Express and Synchrony
use: long-term debt leaves their gold rows, as JPMorgan's did. Catalog only (one function, nothing
locked on a table); backout `backout/banks_058.sql`.

### 059_fetch_outbox_insider_queue.sql

`059_fetch_outbox_insider_queue.sql` is doc-fetcher's: `ops.document_outbox` (a live document's
`documents.fetched` event is owed until Kafka confirms it; written in the document's own
transaction; the crawl sends no `documents.backfill` for a document the live side announces, sent or
owed), `ops.insider_queue` (feed Forms 3/4/5 waiting for an idle consumer, or kept as `failed` with
the error: the live queue leaves those, the daily catch-up retakes them once a run; a transient
error never fails one) and `ops.insider_findings` (what parsing one noticed: `bad_date`,
`several_values`, `not_well_formed`, `parse_failed`). `silver.xml_date` returns NULL for a date that
doesn't exist (it raised, and one bad Form 4 crash-looped the live consumer);
`silver.refresh_insider_filings` (054's body, edits marked "059") takes the first node of every
column path (a repeated element raised) and records both as findings. No FK to
`bronze.filing_documents` (the nightly slim dump). Locks: three new tables and two replaced
functions only (054's, used by doc-fetcher alone). Backout `backout/insider_queue_059.sql`.

### 060_annual_filer_currency.sql

`060_annual_filer_currency.sql`: `gold.amount_currency` also reads a company's latest TTM revenue,
then net income, in `gold.derived_financials` when it has no quarterly one: a 20-F or 40-F filer's
revenue and net income are only its stated years there, so 057 read Toyota's yen or a euro filer as
dollars and gave its readings the dollar bases. `gold.latest_reading` takes its base's currency from
`gold.amount_currency` (057's body otherwise). Locks: two functions replaced, a catalog change only
(no table locked or read, no rebuild); backout `backout/annual_currency_060.sql`.

### 061_screener_currency_inline.sql

`061_screener_currency_inline.sql`: the same currency rule, run so the screener can afford it. 060's
`gold.amount_currency` is a scalar SQL function of sub-selects, which Postgres never inlines, so
`gold.latest_reading` ran it as a separate query per company and column, and as `query_api` each run
rebuilt the RLS policy's subplan over the catalog's ids (1.5 ms a call, against 0.02 ms as the
owner). Production's margin and growth sorts hit the 5 s timeout; in a generic plan (the pool
prepares a statement after five runs) the metric test ran after the call, so every value sort paid
it. Now the rule is `gold.amount_currency_of(company)`, a one-row set-returning function the planner
inlines; `gold.amount_currency` returns its row and `latest_reading`'s `cu` reads it in FROM behind
`LIMIT 1` (the metric test stays a one-time filter). Measured as `query_api` with the catalog open
on a catalog-sized copy (production's 8,081 companies, each of the 6,594 with gold given one of 529
sampled companies' full gold rows: 6.62M quarterly, 7.24M derived), 126 sorts of 50 rows with the
default columns: margin and growth sorts 9.5-18 s -> 0.33-0.37 s, every other sort 0.4-0.9 s ->
0.17-0.40 s, the same with generic plans (060: 10.5 s for any value sort); rows, values, sources,
readings and order identical for all 126. Locks: one function created, two replaced, catalog only
(no rebuild); backout `backout/currency_speed_061.sql`.

### 062_segment_refresh_speed.sql

`062_segment_refresh_speed.sql`: `gold.refresh_segment_financials` (053's body, edits marked "062")
in time linear in the companies of a call. Its CTEs have no index, and hermes plans `keyed` at one
row, so 018's `matches` self-join and `members` sub-select and 053's first-reported and same-cycle
lookups were nested loops over the whole call's rows: one company of 3,865 facts 4.0 s, 25 companies
83 s, 50 over 11 minutes (the hourly segments job ran one call for 2.5+ hours on 2026-11-09). Now one
company at a time, the canonical member and the first reported value as windows, `matches` from
fact counts per value, the merged QNames from one GROUP BY, and the same-cycle row as a LATERAL that
only a restated value runs. Measured on production's segment facts of 222 companies (262,473 facts):
053 95 s one call per company, 062 5.8 s in one call (6.0 s with nested loops only), gold identical
(135,229 rows, every column). Locks: one function replaced, catalog only; no refresh needed; backout
`backout/segments_speed_062.sql` (053's body), before 053's.

### 063_rebuild_speed.sql

`063_rebuild_speed.sql`: two slow parts of the financials rebuild (2 h 05 min on 2026-11-09 against 36
minutes before 038-060). Measured on four of production's rebuild batches (200 CIKs, 73 companies,
483,143 silver facts), rebuilt step by step: 037's functions 10.7 s, 060's 32.6 s (silver 14.3,
quarters 6.6, derived 7.7, checks 4.0), 063's 24.6 s. `silver.refresh_financial_facts` read
`payload->'facts'->...` once per metric tag, detoasting each payload 174 times since 056's IFRS tags;
it now reads the facts object once per CIK (silver 14.3 -> 7.1 s). `gold.refresh_derived_financials`:
040's "of two stated years within 7 days, one" was a NOT EXISTS over the `years` CTE, a nested loop
over the batch's years; now a window over ends within 7 days (derived 7.7 -> 6.8 s). Silver, gold
quarters, derived rows and findings identical. Left, measured: `gold.best_facts` (039) runs three
times a batch (quarters, derived's stated years, the checks' annual comparison), about 1 s each for
JPMorgan's batch, so the checks went 0.24 s -> 1.5 s and derived 1.05 s -> 2.7 s; 031's overlap test
pairs every quarter of a metric within a company (1.1 s of that batch's 2.8 s of quarters); and the
planner estimates usable_facts' `tagged` at one row, so CTE joins over it are nested loops and a
plan can flip after a mass delete and insert (one batch went 0.6 s -> 7 s until ANALYZE). Locks:
two functions replaced, catalog only; no rebuild; backout `backout/rebuild_speed_063.sql`.

### 064_revenue_net_of_interest_part.sql

`064_revenue_net_of_interest_part.sql`: two revenue rules in `gold.best_facts` (039's body, edits
marked "064"). A net revenue part: `RevenuesNetOfInterestExpense` under 20% of the period's largest
`Revenues` / contract revenue is a part, sorted after the other tags like 039's Revenues part.
Revenue's first tag had no such rule, so a small line filed under it beside the total was believed:
Rectitude Holdings' FY2025 S$74,328 beside Revenues of S$43.8M put its revenue growth at the top of
the screener (+68,870%). 20% as in 039: a broker's or lender's net revenue really is a fraction of its
gross (Nomura 36-49%, Atlanticus 27-48%, Oportun 23-50%, Jefferies 42%). A scale slip: two revenue
tags of a period 1,000 or 1,000,000 times apart (within 0.5%) are one figure in two scales; the larger
is the slip when it is over 100 times every other money figure of that period, else the smaller is.
A slip is no evidence for the zero and part rules and sorts after every other tag. Either side can be
wrong (Tigo Energy's contract tag 1,000x too large; Plexus', FactSet's, CHS' second tag in thousands),
so the rest of the period decides; without it the net revenue rule handed Tigo's 2023 to its $50B
tag. Measured on hermes over the 128 companies with the net tag and the 41 with such a pair: 184
picks change at 24 companies, nothing else (StoneX 109: its net operating revenues, 0.2-4.8% of the
total revenues data vendors show, give way to them, TTM to June 2026 $2.86B -> $157.7B; Plexus 15:
quarters read in thousands since late 2023, TTM $4.03B -> $4.60B; Tigo 14: every 2022-2026 quarter its
$9-69M Revenues, TTM $103.5B -> $104.7M). Rebuilt from those companies' silver on a throwaway database
(gold at 063 equal to hermes'): only revenue rows and the margins and growth read from them change;
Rectitude's latest growth +17.1%. Left, in the header: Oportun's Q1 2023 (a real $4.8M net revenue)
now reads total revenue. best_facts' cost on hermes unchanged within noise (one more window sort).
Locks: one function replaced, catalog only; the `financials-rebuild` job for those companies' CIKs;
backout `backout/revenue_part_064.sql` (039's body).

### 065_search_exact_phrase.sql

`065_search_exact_phrase.sql`: a quoted phrase matches its exact words (analyst test 4: "liquid
cooling" in quotes matched "liquid-cooled", the english stemmer's 'liquid' <-> 'cool'). A ten-argument
`gold.search_page` (052's + `p_exact`, a 'simple' tsquery of the query's quoted phrases the Query API
builds, `store.exact_phrases`): a passage matches only when its own text, read with 'simple' (no
stemming; a hyphenated "liquid-cooling" still is the same words), matches too. NULL is 052's search;
the clause is a fixed string. Tested before DISTINCT ON and the counts, so `total` stays exact.
Cost on hermes: "liquid cooling" over every company 1,313 stemmed matches, 765 exact, 23 ms -> 651
ms (about 0.4 ms a passage, mostly to_tsvector); a common phrase over 30 days ("supply chain", 8,152
matches) adds about 4.4 s to a search already past SEARCH_TIMEOUT. Same SECURITY DEFINER read rule
and grants; the nine-argument form stays for an API pod from before it. Catalog only, no rebuild.

### 066_company_search_classified_first.sql

`066_company_search_classified_first.sql`: `silver.search_companies` = 044's body with one key before
the name's length: a company with a SIC code first (analyst test 4: "Goldman Sachs" listed Goldman
Sachs BDC, no code, above The Goldman Sachs Group, 6211, on the shorter name). Public identity only,
never a value. Measured on hermes over 2,285 queries (the first two words of every large accelerated
filer's name and the report's cases): the first result changes for "Goldman Sachs" and "Blue Owl"
(Blue Owl Capital Inc., the manager, above its BDC) only. Catalog only.

### 067_filing_tables.sql

`067_filing_tables.sql` (parser v7, rule 11): `silver.filing_tables`, one row per HTML table of a
parsed section (`rows` jsonb: each row's [start, end) in the section's text, its cells in order,
`spans` when a cell spans columns, `head` on a `<thead>`/`<th>` row), written by both parsers with
the sections; FK to `silver.filing_sections` ON DELETE CASCADE (a re-parse that changes a section
drops its tables with it); RLS as `silver.filing_sections` (030's form), GRANT to query_api; in
pg-backup.sh's slim excludes. The text is unchanged: no offset moves. About 15 GB of JSON for every
stored filing before TOAST (a sample of 335 files: 37% of 10-K/10-Q section text). Locks: the FK takes
SHARE ROW EXCLUSIVE on `silver.filing_sections` for an instant (lock_timeout 5 s).

### 068_search_page_furniture.sql

`068_search_page_furniture.sql`: search without page furniture (analyst test 4; parser README "Page
furniture" and "Search without page furniture"). `gold.page_furniture_lines(text)` (the rule, the
web's `reader/furniture.ts` copy checked on the same cases), `gold.page_furniture(text)` (spans),
`gold.blank(text, spans)` (spaces one for one: offsets stay); `gold.refresh_section_search` blanks a
section's furniture before `to_tsvector` and stores each passage's spans
(`gold.section_search.furniture`; NULL before 068), so a phrase across a page break matches; the
ten-argument `gold.search_page` checks exact phrases on the blanked passage; the Query API blanks
snippets. `ops.section_index.passages_rule` marks passages built so; `parser-index --passages`
rebuilds the others without touching diffs. Locks: two ADD COLUMNs without default (catalog only)
take ACCESS EXCLUSIVE on `gold.section_search` and `ops.section_index` for an instant (lock_timeout
3 s: deploy when no `section-index` Job runs). Nothing stored changes.

### 069_readings_not_computed_stale.sql

`069_readings_not_computed_stale.sql` (Riley, test 6): two readings beside 035's. `gold.not_computed(metric,
sic)` says why a blank is blank where Tributary computes none for the company's industry (039's
computed gross profit leaves out 5331, 48xx, 58xx, 5912, 13xx/2911, 4911/493x, 60-67 and no SIC;
test_readings_db keeps the two lists equal); `gold.latest_reading` reads `not_computed` (no value, or an
old one) and `stale`: the company's latest period more than 270 days before today for a quarterly
filer, 500 for an annual one (a 20-F, 40-F or 6-K reading, or no quarterly revenue or net income within
200 days of its latest period; owner decision 4). On hermes (2026-11-15) 501 of 6,617 companies read
stale (209 quarterly, 292 annual: most are 20-F filers whose 2025 annual report hasn't reached
companyfacts' payload, TSMC among them). The test runs only past 270 days (a one-time filter): the
same 198 ms as without it for every company's latest period on hermes. "Today" is `current_date`
unless the session sets `tributary.today` (the DB tests pin it). Function-only, no rebuild; backout
`backout/readings_069.sql`.

### 070_check_segments_overlap.sql

`070_check_segments_overlap.sql` (Riley, test 6, finding 8): `ops.check_segments` = 037's body + one edit:
a quarter whose members don't add up is flagged only when no set of them makes the consolidated figure
within 0.5% (`ops.segment_cover(parts, target, tolerance)`, a pruned depth-first search with a 200,000-step
budget; positive parts only, else NULL and 037's rule). Overlap (Microsoft's two complete cuts, 100.0%
more; NVIDIA's Data Center beside Hyperscale and AI Clouds; Costco's Product beside two categories) is
not a deviation; the web's `memberTree` (chart/segments.ts) shows it as children and other cuts. Over
hermes' 38,461 stored findings (2026-11-15): 11,430 go, 15,764 stay, 11,267 have a negative member and
keep 037's rule. Stored findings change when the check runs again (`SELECT ops.check_segments(array_agg(
DISTINCT company_id)) FROM gold.segment_financials;`). No backout file (037's body undoes it).

### 071_auto_catchup.sql

`071_auto_catchup.sql`: stored data upgrades itself after a rule change, so a deploy needs no reparse,
rebuild, passages or check Job by hand. Each kind's current version lives with its rule
(`PARSER_VERSION`, `SEARCH_RULE`, `diff.ALGORITHM` in the parser image; `gold.rules_version()` 64,
`ops.check_financials_version()` 57, `ops.check_segments_version()` 70 here) and each item records the
version that built it (`silver.filing_sections.parser_version`, `ops.section_index.passages_rule` /
`algorithm`, and the new `ops.company_builds`, stamped by `gold.refresh_financials`,
`gold.refresh_segments` and `ops.recheck`). Gold's version is a number a migration bumps, not a hash of
the function bodies: a speed-only replace (063) must not rebuild everything, and a backout's guards
already pin the bodies. A company without a stamp counts as built with `ops.catchup.baseline` (this
migration's versions), so the first deploy needs no backfill and finds nothing behind: the last full
rebuild ran 2026-11-09, 064's canary covered its companies, and 070's segment re-check had run (27,168
segment_sum findings on 2026-11-16, 070's expected ~27,000). The parser and passages kinds are behind
from the start: 595,775 documents and 433,157 filings on 2026-11-16. The parser kind ships paused
(`ops.catchup.paused`): eight days of re-parsing is the owner's call; it is measured hourly meanwhile,
shows `paused` in the status view, and the alert ignores it.

`gold.lock_companies`: the catch-up rebuilds companies while the nightly `financials`, `financials-bulk`
and `filing-facts` refresh theirs, and 014's refresh is a DELETE then INSERT per company: two
transactions refreshing one company would collide on the primary key, or leave findings computed from
the old rows. Each refresh takes an exclusive transaction lock per company (sorted, so no deadlock),
under a shared lock that a call of over 1,000 companies takes exclusively instead (the lock table holds
64 x 100 entries on hermes). ops.recheck('check_financials') takes the same locks.

`ops.parser_catchup` and `ops.section_index_pending`'s new order: services/parser DESIGN.md, "Catch-up".
The catch-up runs in the hourly `section-index` and `segments` jobs (deploy/helm/tributary DESIGN.md),
records a row per kind and run in `ops.catchup_runs` (30 days), and `ops.catchup_status` reads the
latest row, the last day's pace and an ETA; the `CatchupStalled` alert fires when a kind with work left
hasn't moved in a day. Locks: new tables and functions; three functions replaced (catalog only).

### 072_data_trust_checks.sql

`072_data_trust_checks.sql` (data trust, part 1): nightly checks that find wrong numbers before readers
do, and check results that say what they mean. Its header has the rules and the production counts.

- `tag_disagreement` (`ops.check_financials`, warning): the filing gold reads a figure from tags the same
  line another way and the two can't both be right: gold's tag a total under a fifth of a part of it
  (`ops.tag_relations` 'part'), two names of one line 5x apart ('same'), or any two tags 1,000 or
  1,000,000 times apart (revenue's are 064's). A bare "two tags 5x apart" found 84,000 pairs, almost all
  normal sub-totals; the relations keep only lines that can't exceed gold's. Detail names both tags and
  the factor, never the values (014's rule).
- Tiers (`ops.quality_tier`): error, warning, kept_out (`mistagged_fact`, now info), coverage
  (`series_gap`, `net_debt_gap`, now info), info (restatements; outliers on lumpy lines, rule `lumpy`;
  annual sums whose year or quarter was restated, `restated`). `ops.quality_companies.figures` counts
  each company's gold rows at its check, for findings per 1,000 figures in the new view
  `ops.quality_tiers` (`ops.public_quality` reads it; `ops.quality_summary` keeps its six columns, which
  the 038-041 backout replaces, one row per check and severity now).
- `ops.check_segments`: two cuts beside a zero or a negative member (NVIDIA's 2019 quarters) overlap
  too: zeros drop out and the negative members count once in every set (070's search over the
  positive members for the figure less the negative ones). 3,125 of 27,170 stored findings go; NVIDIA
  keeps 13 of 19, real (two bases mixed in derived Q4s, missing geography members, unallocated costs).
- Parser-output checks (`ops.check_sections`, `ops.section_findings`, `ops.section_checks`): keys the
  form has, core items, empty and repeated sections, stored documents with none; twins of
  services/parser `invariants.py`. Run by section-index for what it indexes and by the catch-up (kind
  `check_sections`) for every stored document once per `ops.check_sections_version()`. First counts:
  6,973 of 634,653 documents with an invalid key, 17,591 missing a core item (mostly 10-Q Part I Item 1).
- Extremes (`ops.refresh_extremes`, `ops.extremes`, `ops.extremes_report` for ops_reader): the screener's
  top and bottom 20 per column with what explains each (a finding, a derived quarter, or `in_line`: the
  company's own previous figure within 3x); 1,036 of 4,720 rows to review on hermes. The nightly
  financials-bulk job refreshes it.

Both company checks' versions go to 72, so the hourly catch-up re-checks every company; nothing runs by
hand. No backout file: 057's `ops.check_financials`, 070's `ops.check_segments` and versions 57/70 undo
the checks (the chain's guards pin 072's bodies).

### 073_member_picks_cet1.sql

Member picks: a company files a line only with dimensions where others file it undimensioned.
`silver.member_picks` names, per company, a concept and the exact set of dimensions to read (every axis
listed, no other); the filing-facts job projects those facts and `silver.refresh_filing_facts` maps them
(`filing_extra`, silver tag spelling out the members, 055's convention). First use: CET1 for JPMorgan
(its own concept; standardized, parent; the 2018-19 transitional and fully phased-in names after it),
Bank of America (10-K only) and Wells Fargo (10-Qs). A pick reaches hermes by itself: the job's extras
pass reads every stored document of a company with a pick, and again any projected before its newest
pick (`added_at`); no rules_version bump (055's precedent: only these companies' facts change).

### 074_statement_reconciliation_confidence.sql

Data trust, part 2. An independent source and a mark per company.

- Statement lines: parser-index reads each 10-K's and 10-Q's v7 tables with `filing_parser/statements.py`
  (its docstring is the spec: columns by spans and head rows, the current period, the scale words,
  four headline lines by label) into `silver.statement_reads` / `statement_lines`. Every candidate is
  kept (a line prints in the statement and in MD&A); agreement with any counts.
- `statement_mismatch` (warning, "to double-check"): gold's figure, one the filing itself states, isn't
  what its own statement prints, and the print is unambiguous (titled, in the statements' home, alone
  in its row). A later filing's restated figure is never compared with the original. On hermes'
  300 parsed 10-K/10-Qs: 4 findings in 367 comparisons, two gold's side (a ProfitLoss TTM, an XBRL net
  income unlike the print) and two the reader's; the rest agree or were restated since.
- `gold.company_confidence`: high / medium / low and its reasons in words, read time (staleness moves
  with today), from inputs the check stores in `ops.quality_companies` (statement counts, core figures,
  entity kind) and 072's errors, warnings and figures. Low for shells, commodity pools, royalty trusts,
  BDCs, errors at 2+ per 1,000 figures, warnings at 25+, no report for 500 days, at most two core
  figures; medium for any error, warnings at 10+, a statement mismatch (not low: half are the
  reader's), another currency, figures over 270 days old, three or four core figures. On hermes:
  59% high, 25% medium, 16% low.
- Catch-up: `ops.check_financials_version()` 74; a filing read after a company's last check makes the
  check due (`ops.company_backlog`); parser-index's catch-up kind `statements` reads every stored
  10-K/10-Q with tables once per `statements.READER`.

### 075_disagreeing_figures.sql

`gold.disagreeing_figures`: the two figures behind a `tag_disagreement` note, read from silver when the
note is read, as the user (DEFINER, `authz.readable_companies('financials')` its only rule:
`figure_facts`' pattern). Findings, ops views and the status page stay figure-free (014); a figure silver
no longer holds reads as "corrected since".

### 076_coverage.sql

The coverage sweep: no more unknown gaps. Every exchange-listed company (Nasdaq, NYSE, CBOE, TXSE) is
measured each night, after the financials-bulk job's extremes report, for each kind of gap; each row says
why: `fixable` (Tributary's: a link, a mapping, a pipeline step), `not_in_sec_data` (no XBRL, no reports,
a bank that files with its regulator) or `out_of_scope` (funds, asset-backed issuers, a subsidiary filed
in its parent's combined report). Kinds: no figures, figures behind the latest report (domestic and
foreign), history cut short (re-registration, revenue under a tag gold doesn't read, companyfacts
starting late), a core metric missing lately, an unlinked re-registration, documents missing, 10-K
statements in an unstored Exhibit 13. `ops.coverage_found()` is the read-only rule (the whole sweep 36 s
on hermes), `ops.refresh_coverage()` applies it (first_seen kept while a gap lasts). Readers: the
company's data notes (`coverage`, RLS financials), the status page (counts per kind and reason via
`ops.public_coverage_gaps()`), `make coverage` (ops). `ops.rebuild_soon` drops a company's gold build
stamp when the company-loader links a CIK to it, so the catch-up rebuilds it first.

### 077_net_income_one_line.sql

Net income from one line. `NetIncomeLossAvailableToCommonStockholdersBasic` is the last fallback
(Booking's 10-Ks and 10-Qs since 2016; the same figure without preferred stock), and inside a year whose
own filings tag net income ProfitLoss only (NetIncomeLoss only in later filings' comparatives), ProfitLoss
reads first, so the year's quarters, year-to-date figures and derived Q4 never mix the two (PNC's 2025:
7,015 against the printed 6,997, now 6,997; on hermes 417 periods at 129 companies hold both tags in such
years, 69 more than 10% apart). A coverage-majority rule was tried first and dropped: Kroger, Prologis and Duke tag
ProfitLoss in more periods than NetIncomeLoss and print the attributable figure. `gold.rules_version()`
77: the catch-up rebuilds every company.

### 078_screener_figures.sql

The screener's latest figures, stored by the gold build (Riley, test 6: a cold first request 2.6 s,
filter changes 5-10 s). A screen sorted or filtered on a value read, per company, its latest period
(three probes), whether it has any value (hide_blank, two or three probes), financials coverage (one
probe) and the column's latest reading (two probes into 12 GB of gold, plus currency and equity): tens
of thousands of pages from disk when cold. Measured on hermes (2026-11-17, owner login, jit off): the
default screen 4.8 s on its first run, 0.46 s the second (47,775 pages read); two filters and a growth
sort 1.7 s / 0.72 s (63,664).

`gold.screen_companies` (per company: `gold.latest_period`, the latest equity, the amounts' currency,
the recent-quarters flag, which metrics have rows, `until`) and `gold.screen_figures` (per company,
span and metric: `gold.latest_row`, with the inputs) hold only data. The readings are read time:
`gold.reading` (069's two CASEs over inputs) is now what `gold.latest_reading` calls too, so the rules
are written once; stale uses today's date when read; the SIC is the reader's; RLS is 030's policy.
What depends on the date (the `<= current_date` filters of latest period and equity) ends at
`until`, the first future period end of those metrics: from that day the company is read live until
the catch-up refreshes it. `gold.screen_company` and `gold.screen_reading` read stored inputs, or
live (`gold.latest_period`, `gold.latest_reading`) for a company without a row; both are inlined.
`screen_figures`' primary key INCLUDEs every column a screen reads: a sort over one column is an
index-only range of its ~6,600 entries, whatever the heap's order. The screener's coverage test reads
the stored metric lists first; `gold.financials_coverage` itself is unchanged (the public catalog's
membership reads it: access never depends on a cache).

Kept current: `gold.refresh_financials` calls `gold.refresh_screen` for the companies it builds, under
the same locks, in the same transaction. The tables ship empty (a build of the previous body running
at the deploy writes nothing, so nothing stored can be older than gold); the `segments` job's
catch-up fills them first (`gold.refresh_screen_backlog`, 200 companies a transaction; 6,600 synthetic
companies took 20 s). Proved equal: test_screen_figures_db.py (every column of every fixture company
at four dates, whole screens stored and live); on hermes, read-only, the stored path inlined against
`gold.latest_reading` for 564 companies x 118 columns: 0 differences in 66,552 readings (every status
present). On a catalog-sized copy (6,600 companies, 805,200 stored figures) as query_api: a cold
default screen reads 2,521 pages instead of 21,066 (149 ms against 337 ms); warm 137 ms against
242 ms. A change to what is stored (latest_row, latest_equity, quarterly_recent, amount_currency_of,
metric kinds) TRUNCATEs both tables in its migration.

### 079_catchup_status_cleanups.sql

Catch-up status: `ops.catchup_runs.note` and `ops.catchup_skipped`: a run locked out by a hand-run job
records `skipped: lock held` with the last count (measured when that count is of another version); a
skip counts as progress. The first run of a new version records its backlog at its start (both
catch-ups, Python). The parser-output checks' backlog was a LEFT JOIN with an OR, estimated at one row
from stale statistics: a nested loop over company_ciks per document, 149 s per batch on hermes, so
4,000 documents a run (6.5 days for 630,653); as NOT EXISTS 0.17 s; `ops.statement_backlog` likewise.
`gold.search_passages` and the nine-argument `gold.search_page` dropped: nothing calls them since 065.

### 080_revenue_industry_tags.sql

Revenue under industry tags (coverage, part 2). Before 2018 many filers tagged their total revenue with
an industry line: `SalesRevenueGoodsNet` (manufacturers' net sales), `SalesRevenueServicesNet`,
`RealEstateRevenueNet` (REITs); 639 listed companies' revenue started a year or more after their net
income because gold read none of them. Each candidate was measured by 038's method over the raw
companyfacts of four samples (the 639, 500 drawn at random, the 124 with a metric missing lately, 91
partnerships): where a filing without the tag gives the same period under a tag gold trusts, is the
tag that total? Goods 92.5% of 1,242 periods (a part 0.9%), services 85.9% of 562 (2.7%), real estate
90.9% of 274 (2.9%), against 89.4% of 963 (1.2%) for `SalesRevenueNet`, trusted since 003; the
printed statements read so far agree (goods 79 of 83). Contracts, licenses, oil and gas, health care,
royalties, hotels and REIT lease income measured worse or too thinly and stay out. The three are
priority 11-13, after every revenue tag, and `gold.best_facts` keeps them from being read as a part:
never at a company whose filings give one under 80% of another revenue tag of the same period, never
two in one period, never at or below zero; and another revenue tag under 20% of one is a part (039's
rule): Conagra's FY2012-2016 revenue was a $1.6-1.7B line beside $13.5B of net sales, Materion's
2012-2016 quarters $1.5-21M beside $250-300M, Camden's Q2 2018 $1.8M of contract revenue. Total
assets falls back to `LiabilitiesAndStockholdersEquity` (equal to Assets in 99.96% of 59,863 filings'
dates; SEI Investments stopped tagging Assets in 2025). Rebuilt on a throwaway database from the
samples' stored companyfacts (gold at 077 equal to hermes' for the 639): 240 of the 639 get their revenue
history back (5,979 quarters; Consumer Staples 31 of 37, Consumer Discretionary 45 of 60, Industrials 53
of 93, Real Estate 33 of 56, Health Care 16 of 191, mostly biotechs with no revenue yet); 95 existing
quarters change at 10 companies, each a zero or a part replaced (Churchill Downs' 2012-2016 quarters of
0); 2 move series (Aytu); the random 500 gain 70 quarters, none changed. `silver.industry_total_exclusions`
(the owner's call) keeps three companies out: Brown-Forman's and Constellation's pre-2017 goods tag is
sales before excise taxes (tag less ExciseAndSalesTaxes equals the later net sales; the only excise cases
among the 25 whose industry total exceeds the later total by 5%+), and Skyline Champion's is legacy
Skyline's, the registrant, not Champion, the accounting acquirer.
`gold.rules_version()` 80: the catch-up rebuilds every company.

### 081_coverage_notes.sql

The coverage sweep's notes say what is left after 080. history_short `revenue_yearly` (not in the
SEC's data): gold reads the company's revenue for years, from the 10-Ks, 400+ days before its first
quarter, because its 10-Qs tag none (70 listed companies on hermes before 080). metric_missing's
`gold_dropped` counts only silver facts under a tag gold reads as the line (a bank sum's parts aren't:
41 -> 5); `trust` (SIC 6221 commodity pools: net assets, no balance sheet totals or cash flow
statement; out of scope, 13); `partners_capital` (a partnership's or LLC's equity, 8; 080 measured
partners' capital as not safe to read as stockholders' equity). Words: web `company/coverage.ts`.

### 082_sector_hvac_controls.sql

Trane read as Technology (Riley 43): its SIC is 3822 (HVAC and building controls), inside 046's
3820-3825 instruments range; it joins 3585's Industrials, Building & office products (the one
registrant at 3822). Thermo Fisher stays in Technology: its SIC, 3829, also holds Rockwell Automation,
Trimble, Onto, Mirion, Geospace and two more instrument makers; 3826 (lab instruments) was already
Health Care. A SIC range can't hold one company apart.

### 083_gross_sales_revenue.sql

A trading venue's gross sales as revenue (Riley 42: Bullish, $244.81B against $244.73B of cost, ranked
among the largest US companies). Revenue reads `not_meaningful` when its cost of revenue at the same
period end is over 97% of it and at most 100% (a gross loss is revenue earned: 15 miners and micro-caps
at 6199), at SIC 6199 or 62xx (`gold.gross_sales_sic`; real estate's home sellers and insurance agents
measured and left out). On hermes: Bullish, SOS, eToro, The9 and Coincheck (the last two in another
currency, which reads first); 97%, the owner's, spares Cango, a miner at 95.9%. gold.reading takes inputs, not probes, so
gold.latest_reading and gold.screen_reading add the cost (live, or the stored figure of the same span)
to revenue's inputs (`gold.with_cost`) behind a one-time filter; nothing stored changes. Peers count it
as an unknown size; the statements show the revenue as filed.

### 084_net_sales_gross_margin.sql

Walmart's and Costco's gross margin on net sales (Riley 3, the owner's decision of 2026-11-15): their
revenue includes membership fees and other income that cost of sales doesn't cover (039 leaves 5331's
gross profit out). A `net_sales` metric read only for them: Walmart's own metric_tags rows of its
standard tags (RevenueFromContractWithCustomerExcludingAssessedTax, SalesRevenueNet before FY2017),
Costco's member pick (073) of the same concept by `us-gaap:ProductMember`. Gross margin is (net sales -
cost of revenue) / net sales for every period with both, its inputs saying so; gross profit stays not
computed. Walmart's quarter to Jul 2026 reads 25.4%, Costco's FY2026 11.1%. Reaches hermes like 073: the
filing-facts job's extras pass reads both companies' stored documents and rebuilds their gold; no
rules_version bump.

### 085_point_in_time_pipeline.sql

Point in time, part 1 (B1): gold's pipeline as pure functions of a knowledge date, so the rows gold
believed on any past day can be computed by the very rules that build gold today. `gold.usable_facts`
and `gold.best_facts` take `p_as_of` (facts filed by the end of that day; NULL: every fact): the
filter sits in usable_facts' `facts` CTE, so the currency, borrowing, balance and debt rules see only
what was filed by then. `filed` is the same for every fact of an accession (no exception on the
golden set), so a filing is all in or all out. The bodies of 043's quarters and 084's derived rows
became `gold.quarterly_rows(ids, p_as_of)` and `gold.derived_rows(ids, p_as_of, p_quarters)`; the
writers are DELETE + INSERT from them, and refresh_quarterly_financials still returns the series' rows.

Where a statement read back rows an earlier one had inserted, it reads a CTE of them, and the reads by
key that had used gold's primary keys became sort passes (a CTE has no index and the planner
estimates it at one row, so a join on it can turn into a scan per row: the first draft's derived step
was 2.3x slower on the golden set and quadratic in a batch):
- 043's gross profit: the quarter's revenue, cost, operating income, SG&A and R&D side by side by one
  GROUP BY; its "no gross profit line overlapping by more than 7 days" by one window: a series' lines
  overlap by 7 days at most and last 79-120 days, so none lies inside another and only the first
  ending on or after the quarter's start + 7 can overlap it.
- 040's sum of a stated year's quarters: those ending by its end + 7 less those starting before its
  start - 7 (a quarter of at most 120 days starting that early ends before the year does), two
  running sums; `in_series` a window over the same rows.
- 063's two stated years within 7 days and "no TTM sum within 7 days": one window over the years and
  the sums.
- 040's latest short-term investments in the two years before a period and the TTM interest expense
  at it: windows over the inputs `periods` is built from (end and value as text: the latest sorts last).

Equal row for row. Locally: the golden reference set (97 companies) built at 084 and at 085:
gold.quarterly_financials (24,252 rows), gold.derived_financials (22,384), ops.quality_findings (342)
and gold.screen_figures (7,811) identical, EXCEPT both ways, every column but refreshed_at. Cost: the
golden set's batches of 25 build in 0.42 s (quarters) and 0.45 s (derived) against 0.42 s and 0.42 s at
084. 077's two correlated subqueries stay: per company they scan a handful of rows (its ProfitLoss
years), and a replay runs per company (086).

On hermes, read-only (2026-11-16, before the 080 catch-up reached them): these bodies inlined as one
SELECT over hermes' own gold.best_facts, pure (the derived step over the quarters just computed, as a
replay reads them), for 500 companies drawn at random among those the current functions built (stamped
77: 080's new tags have no silver facts until a company is re-projected, so 080's best_facts reads them
as 077's did), 50 at a time outside the hourly rebuild, EXCEPT ALL both ways against
gold.quarterly_financials and gold.derived_financials: 891,221 quarterly rows and 1,016,679 derived
rows, 0 differences either way. `filed` is one date per accession there too (0 of the 29,845 accessions
of those companies).

### 086_financials_known.sql

Point in time, part 2: gold's history of itself. `gold.financials_known` holds every version of every
gold row (quarters as span `quarter`, derived rows with their span; a balance's TTM row is read from
its quarter, as in gold.financials): a run of the same (value, unit, period start, value source,
source tag, inputs' values) across the days the company's filings were filed, `known_from` the first
such day (filed by its end), `known_to` the day a filing changed it or took it away (exclusive), the
citation the one gold gave on `known_from` (the first filing to state it: the owner's call, so a
later filing restating the same value doesn't move it). Inputs are compared without their quarters'
accession numbers (`gold.input_values`). Owner's decisions (2026-11-16): a day is the filing date,
acceptance times wait for the backtests (B3).

Written only by gold's own pipeline: `gold.replay_known(company, from)` deletes the versions
starting on or after `from`, reopens those open then, and for each filing date from there runs
`gold.financial_rows(company, day)` (085's quarterly_rows, then derived_rows over those very
quarters) and diffs it against the open versions in one statement (a FULL JOIN on the key: closed,
written). The dates come from `gold.knowledge_facts`: per filing date, the count and sum of fact ids
of the company's own CIKs' facts and of filings whose XBRL names it (a superset of usable_facts' facts:
a date that changes nothing writes nothing). `gold.known_companies` keeps that list from the last
replay; `gold.refresh_known`, called by `gold.refresh_financials` under the same locks and in the same
transaction, replays a company from the first date whose pair changed (a new filing: one view; facts
that arrived late for an older filing: from that filing; a superseded fact: its date). The facts are
read before the views, so a fact committed meanwhile is found next time; ingested_at isn't used (a
concurrent load can commit an older timestamp after a build). Only companies stamped 'known' at the
current gold.rules_version() are kept this way; any other is the catch-up's.

Catch-up kind `known` (baseline 0: every company is behind at the deploy; not paused, the owner's
call): `gold.rebuild_known` replays whole histories under the gold locks, 5 companies a transaction,
after the gold kind and only for companies whose gold is current (ops.company_backlog, as
check_financials). A rules_version bump replays every company again; ops.rebuild_soon marks 'known'
with 'gold'. Not detected (until the next replay): a change of a company's SIC or a filing's XBRL
attribution with no fact added or removed.

Measured. Locally, the golden reference set (97 companies, two fiscal years each, 9-14 filing dates):
49,314 versions for 46,636 rows of gold (1.06x), 2,678 closed; 45 s for all (0.47 s a company, ~39 ms
a view); the open versions equal gold row for row, and at every filing date and the day before it
the history equals gold.financial_rows (tests/golden/test_point_in_time.py).

On hermes, read-only (2026-11-16): gold holds 6.62M quarterly and 7.23M derived rows (7.8 GB), so the
history at the golden set's 1.06x is about 14.7M versions, 8-10 GB with its covering key. Filing dates
per company over the 500 sampled above: mean 59, median 64, p90 70, max 76 (a sample of long-listed
companies; the catalog-wide count is about 225,000 company-dates, measured for the design). One view as of
2024-08-15, the bodies inlined (usable_facts computed once; a replay computes it twice, about a third
more): Apple 418 ms, JPMorgan 322 ms, CrowdStrike 127 ms. So a replay is a few seconds to about half a
minute a company, and the whole catalog about 16 hours of one core: the 'known' catch-up's 20 minutes an
hour finish it in about two days, after the gold kind's own (rules 80: 7,202 companies behind at about
900 an hour on 2026-11-16). Until a company's history is built, its as-of reads replay at read time
(087). Faster replays, later if needed: one best_facts per view (derived_rows reading the view's own
best facts), or set-based view keys.

### 087_point_in_time_reads.sql

Point in time, part 3: reading gold as of a day. `gold.financials_at(day)` is gold.financials over
the versions believed then (the same labels; inlined, RLS). `gold.company_financials_at(company,
day, span, metrics)` (SECURITY DEFINER, `authz.readable_companies('financials')` its only rule,
figure_facts' pattern) serves the single-company routes: the history when today's rules built it,
else gold's pipeline replayed at read time (the same values, citing the latest filing to state a
figure by then). The readings' probes take `p_as_of DEFAULT NULL` (gold.latest_row, latest_equity,
quarterly_recent, amount_currency_of, latest_period, latest_reading): NULL is the old probes, a day
reads the history's primary key behind one-time filters (UNION ALL / coalesce), so each stays one
inlined SELECT and gold.reading stays the one definition of the rules; stale is against
tributary.today, which the Query API sets to the day. The stored screener figures (078) are the NULL
path's, unchanged: no TRUNCATE. `gold.annual_per_share(company, years, day)`: 10-K facts filed by the
day. `gold.restatements(company, day)`: consecutive versions whose value differs (quarters and TTM
sums, not computed ratios), each side's citation and first day, and whether the tag stayed the same;
the kinds (split, another line, same line) are query_api/point_in_time.py's.

Measured on a catalog-sized local copy (the golden set's histories under 6,693 company ids, 3.40M
versions, 1.7 GB; hermes' would be about four times as deep per company), as query_api with the catalog
open: the default screen as of 2025-06-30 0.52 s after a Postgres restart (the OS cache warm: no root to
drop it), 0.36 s warm, a growth sort 0.34 s, against 0.15 s for today's stored figures; one company's
page as of the day (two statements with their originals, ratios, per-share) 0.06 s from its history,
0.20 s replayed at read time (on hermes a replay costs about a view, 0.1-0.6 s, per call, while the
company's history is behind the rules). gold.company_confidence (074) read tributary.today with a bare
cast: an as-of session sets it locally, and a pooled connection then reads '' (never NULL again), so the
next screen on that connection failed; it reads it through nullif now, as gold.is_stale does.

### 095_foreign_filers.sql

Foreign filers' documents (roadmap f). `ops.results_release` decides which 6-Ks are results releases
from the filing index alone: a 6-K carries no items, and two thirds are described just "6-K" or
"Form 6-K". Rule A: the period of report is a fiscal quarter's end (within 7 days before the end of
a quarter month: 52-53 week quarters such as ASML's September 28) and the filing came 8-120 days
after it. Rule B: the document's name or description says results and nothing a notice says. Rule
C: never a Brazilian CVM 358 insider report (monthly, so at quarter ends too), a notification or a
bought deal. Measured on hermes (2026-11-17), 6-Ks filed since November 2015 by operating
companies: 211,135; A takes 13,241, B alone 3,590, C removes 119: 16,712 at about 958 companies.
Per company and quarter A finds one 6-K 7,304 times, two 1,529 (a release and its interim
statements: TSMC's October 15 release and November 13 statements both report September 30), three
or more 702. A random 100 taken by A or B: 71 results releases, interim reports or statements by
name, description or XBRL; 23 opaque names filed when interim results are (25-90 days after a
quarter); 6 not (two CVM 358 reports, a bought-deal notice and a results-date notification, now C;
a "seq1" file name; a notice that an annual report was published). Missed: a release dated its
filing day under a generic name (Spotify's own release; its interim report of that day is taken).
Taken though not results: monthly revenue reports at a quarter end (TSMC's September revenue, filed
8 days on). doc-fetcher's live path calls the same function with the index page's period, name and
description, so both paths store the same 6-Ks.

`ops.doc_crawl_plan` adds 20-F, 20-F/A, 40-F, 40-F/A and those 6-Ks of operating companies: 9,568
annual reports since November 2015 (20-F 7,296 at 1,171 companies, 20-F/A 956, 40-F 1,184 at 187,
40-F/A 132). Expected size about 4 GB stored, about 18 GB with section text and search passages (the
10-K's and 8-K's measured ratios, doc-fetcher README "Documents before 2021"). The parser checks learn
the keys (parser rules 12 and 13): a 20-F's items and 3.D, a 6-K's and 40-F's whole-document section;
an original 20-F's core items are 3.D, 4, 5 and 18 unless it is laid out by a cross-reference index.
Not in this change: What changed for 20-Fs, quarterly figures from 6-K releases' tables.

### 100_userdata.sql

Bring your own data (B2c): the schema `userdata` beside gold, a user's own datasets (`datasets`,
`rows`: one row per company, day and `known_at`, values as a `numeric[]` in the fields' order) and
the hourly upload log (`uploads`). Forced row-level security for `query_api` keyed on `app.user_id`
(USING and WITH CHECK): a session that hasn't named the user reads and writes nothing, the owner's
included; the composite foreign key keeps a row under its own user's dataset. `field_points` labels a
day with gold.financials' fiscal and calendar rules (014) for formulas; `series` is one value a row
for a later SQL workspace. Wide rows: the densest 20 MB file allowed (180,000 rows of 48 fields) is
~100 MB stored against ~1 GB one value a row, and stores in ~7 s (measured locally). In every
backup (nothing here can be rebuilt). Query API side: services/query-api DESIGN.md "Your data".

### 110_figures_landed.sql

Saved screens that alert (app migration 024) are checked once after each night's figures, not every
ten minutes. `ops.figures_landed_at()` answers when that was: the newest `ops.coverage_runs` row, the
financials-bulk job's last step (076's coverage report runs once gold is current for the night, changed
zip or not). DEFINER because `query_api` has no grant on the table; one timestamp, nothing else
(aggregate-only like `ops.public_coverage_gaps`), search_path pinned, EXECUTE only `query_api`; `max()`
of the primary key is one index probe. NULL before any run: the alerts job then checks a watch once a
day (query-api `watches.FALLBACK`). CREATE FUNCTION only. Query API side: services/query-api DESIGN.md
"Saved screens that alert".

### 140_per_share_originals.sql

Per-share figures as first filed, for the Statements tab's "As filed" (Riley, test 10, finding 4): gold
holds the latest filing to state a quarter, so a quarter a later filing restated for a split read on the
new basis beside quarters only ever filed on the old one (NVIDIA's Jul 2023 quarter $0.25, from the Aug
2024 10-Q's comparative, beside $0.82 for Apr 2023; its own 10-Q says $2.48).
`gold.per_share_originals(company, as_of)`: each quarter's and fiscal year's EPS and weighted shares
(diluted, basic) from the first periodic filing (10-K, 10-Q, 20-F, 40-F; no amendments) to state it,
filed by the day, the metric's best tag within that filing. 036's DEFINER pattern (`query_api` has no
grant on the facts' values): `authz.readable_companies('financials')` its only rule, search_path pinned,
EXECUTE only `query_api`. One company a call (NVIDIA: 320 rows, 4 ms on hermes). Gold is unchanged;
query_api.per_share swaps these in only for `shares=as_filed`. CREATE FUNCTION only.

### 141_public_catalog_size.sql

One company count everywhere (Riley, test 10, finding 36): the front door and Data status said 6,625
(companies with quarterly financials, 028) and the sidebar 6,630 (the catalog a user reads: gold
financials, quarterly or annual, or a stored filing's text). `ops.public_catalog_size()`: the number of
companies in `authz.public_access` (0 while the catalog is closed), aggregate-only like the other
`ops.public_*`, DEFINER because public_access's policy lets query_api read it only with a user; one count,
search_path pinned, EXECUTE only `query_api`; the primary key serves it (2 ms on hermes). The status
route adds it as `coverage.catalog_companies`. CREATE FUNCTION only.

### 155_analyst_fixes_1.sql

Part 1 of the analyst audit (Morgan, test 11): the wrong numbers and the readings around them. Gold
rules (rules_version 155: the hourly catch-up rebuilds every company in about 14 hours, then the
'known' history replays):
- Debt due within a year (`long_term_debt_current`) is what the filing says is due: the filer's own
  DebtCurrent where it is larger than the current portion of long-term debt; else the portion plus
  short-term borrowings, else plus commercial paper (Apple's $1,997M of paper was left out of its debt);
  never a part equal to the portion or up to 10% above it (one line tagged twice, a total holding it).
  Convertible notes' standard tags are debt lines (Alnylam read no debt). Sample of the 410 largest
  companies: 105 change at their latest date, total debt a median 5.3%.
- No debt is evidence, not a missing tag: a long-term debt of zero (`derived:no-debt`) where a periodic
  filing's balance sheet gives no long-term debt fact (a line, or one of 12 evidence tags: notes
  payable, senior notes, lines of credit, carrying and fair values, maturities, secured or unsecured
  debt), no filing in the year before did, no debt cash flow ran in that year, its interest expense or
  interest paid is at most 0.25% of total assets a year, and the SIC is set and outside 60-67. Interest
  alone gave 10 false zeros in 25 (Caterpillar, PACCAR and Textron tag debt by segment; Lennar
  capitalises interest; insurers); the evidence and the year's window leave 13 true ones. Rapid7 and
  Alnylam (the tester's suspected false positives) tag their convertibles with the standard tags now
  read as debt; Rapid7's interest (0.6% of assets) would have kept it from a zero anyway.
- A periodic report's citation over an 8-K or 6-K stating the same value for the same tag and period
  (17,019 quarters at 806 companies); a recast with another value still wins as the latest (3,654).
- Gross profit at a SIC 5331 company with net sales (084: Walmart, Costco) is net sales less cost of
  revenue (`derived:net_sales-cost_of_revenue`), from 2019 under 043's tests: the statements show what
  Ratios' gross margin is computed from.
Readings (no bump): `gold.not_meaningful_for(metric, sic)` (a lender's gross margin: SIC 6111, 6141,
6153, 6159, 6162), read first by `gold.reading` and the Query API's statements; growth over 400% (a
year-earlier figure under a fifth of this one) is n/m for revenue, net income and EPS growth, as
`shapes.percent_change` reads any change; `gold.company_confidence`'s "no report since" names the later
report the figures lack (076's `figures_behind`) as Tributary's gap. Backout: `analyst_fixes_155.sql`.

### 165_release_figures.sql

Foreign filers' quarters (roadmap item f's last part). A company filing 20-F or 40-F reports its
quarters only in 6-K results releases (1,179 of the 1,246 with gold had under four revenue quarters in
two years); 095 stores them and the parsers split them. No parser change: parser-index reads the
stored tables with `filing_parser/releases.py` (statements.py's sibling: a pure reader, its docstring
the spec, `READER`) into `silver.release_figures`, and gold reads those.

- The reader takes revenue, net income (the owners' share first), operating income and total assets
  of the release's own period, times the scale and in the currency the table names, one figure per
  metric and period or none; it never reads a part of the company (segments, guarantors, a parent's or
  separate statements), an adjusted view or a movement, and takes net income and operating income only
  from the table that gives the period's revenue. Doubt leaves a figure out, counted by reason.
- Gold has one picker: `gold.usable_facts` adds release figures after every tag, and only where the
  company's XBRL gives the metric no figure ending within 7 days. So the 20-F/40-F year always stands
  (a fiscal Q4 is the year less the releases' nine months) and a release figure never meets an XBRL
  fact in `best_facts`' windows. Revenue and total assets must be of a size the company's own XBRL
  years and balance sheets bear out; net income and operating income need the release's revenue
  beside them. The source tag `release:<section>/<table>/<row>/<column>` keeps the cell (FR6); the
  API's citation gains `release` and the web says "from the press release".
- Measured against the XBRL 467 companies' 6-Ks carry: 99.3% of the figures gold would read equal the
  filing's own facts (revenue 727/733, net income 652/664, operating income 516/517, total assets
  793/794). On the year-ends of 152 companies without 6-K XBRL, 140 of 147 equal their 20-F/40-F, the
  rest other GAAP (STMicro's statutory IFRS report, Taiwan-IFRS releases) at dates gold never reads.
- Over every stored 6-K (16,182): 626 companies get figures, 286 quarterly revenue (2,244
  company-quarters). Known limits: half-year reporters gain no quarters (gold has none); a release in
  another GAAP than the 20-F (Taiwan-IFRS, STMicro) gives quarters whose sum can differ from the year
  by ~1-2%; a 52-53 week quarter whose start differs from the XBRL year's by a day derives no Q4.
- The rules bump is scoped: with no release figures `usable_facts` and `knowledge_facts` give 155's and
  086's rows (the reference set's test compares the bodies), so the migration stamps every company
  built at 155 as built at 165; a release read makes its company's gold due (`ops.company_backlog`)
  and its history replays from its first release's day (`gold.knowledge_facts`). Budget in the
  migration's header: a few hourly runs to read the 6-Ks, 977 gold rebuilds, 67 history replays,
  ~50 MB.
- Coverage (read time, no rebuild): a commodity pool or trust (SIC 6221) is out of scope for
  `history_short` and `figures_behind` too (cause `trust`), as 081 made it for `metric_missing`: its
  figures are net assets and gains on what it holds. 11 gaps on hermes were `fixable` (8 and 3).
  The rest of the fixable coverage gaps, measured from every company's raw companyfacts (the scan in
  the branch's report): of 362 `revenue_tag`, 164 have no revenue-like tag at all in those years
  (pre-revenue biotechs, SPAC shells) and 198 an industry or own line gold doesn't read; telling them
  apart in SQL needs revenue evidence tags in silver (silver's own evidence, no cost of revenue and no
  operating profit, is 92% right: it would hide real gaps), i.e. re-projecting the ~3,100 CIKs that
  carry such tags. Left for the owner. Backout: `release_figures_165.sql`.

### 166_printed_facts.sql

- The proof layer at silver, part 1 (Marek's review, findings 1-3, 6, 24): figures and documents
  were two pipelines never linked at the line. Parser v9's rule 14 records each undimensioned inline
  XBRL fact a primary document prints (`silver.printed_facts`, one jsonb row per document and parser,
  written with the sections; services/parser DESIGN.md "Printed facts and contents-placed items").
- Scoped re-parse (165's way): `ops.parser_catchup` re-queues a document below 9 only when version 9
  changes it (inline XBRL, a 20-F, a 10-Q with a `missing_core_item` finding); 135,135 of 666,263
  on hermes. The migration pauses the parser kind: the owner unpauses it once the budget
  (docs/test-people/reports/proof-layer/budget.md) is OK'd. ~2.6 GB; FK to bronze.filing_documents,
  so it is in pg-backup's SLIM_EXCLUDE_DATA. No query_api grant.

### 167_fact_gate.sql

- The gate (part 2 of the proof layer): `silver.gate_facts` joins each silver fact of a filing with
  166's printed facts by tag (the concept's local name; its taxonomy's prefix first), unit and
  period, and reads each occurrence's printed number from its attributes (`silver.printed_value`:
  the formats ixbrl.py reads, plus `ixt-sec:numwordsen` and a leading-dot decimal, which a
  prototype on 173 hermes documents showed were the only 17 "disagreements" of 13,738). Status per
  fact: agrees (to the printed precision), disagrees (both values in `silver.fact_disagreements`),
  not located, not applicable (member sums and picks; unreadable formats). The line: the
  occurrence in a section, disagreeing first, then the statements' section, the most precise, the
  first. One `silver.fact_gates` row per filing (counts + per-fact results as jsonb, ~3 KB).
- A filing is due when it has printed facts and no current gate (`ops.gate_backlog`: another gate
  version, printed facts rewritten, or the filer's gold rebuilt since: every loader that changes a
  company's facts rebuilds its gold). The catch-up kind `gate` runs in parser-index, newest filing
  first. A gate makes the company's financial check due (`ops.company_backlog`); the check finds
  `printed_mismatch` (warning, detail without values). Check version 167: every company re-checked.
- Filings tier (067's policy form), granted to query_api (readers' lines, 168). Backout guards for
  `ops.check_financials` and `ops.company_backlog` updated with this migration's md5(prosrc).

### 168_printed_lines.sql

- Gold inherits the line without changing what it picks (no rules_version bump): a reported gold
  figure is its source fact (filing, tag, unit, period), so `gold.printed_lines` reads the gate's
  result for it at request time (each asked filing's lines unnested once, under silver.fact_gates'
  RLS). Read time rather than a stored column: nothing to rebuild when the gate re-runs, and the
  Query API asks only for the figures a page shows. Derived quarters (FY less nine months), TTM sums
  and computed ratios have no single printed number: they keep their `d`/Σ marks and inputs.
- Trust as a number: `ops.refresh_trust` (nightly, the financials-bulk job) counts the company pages'
  quarterly figures, those filed since inline XBRL and reported, those linked to a printed line, those
  agreeing, and the figures on a fact the filing prints otherwise (the owner's input for "gold
  prefers gated facts", its own scoped budget). `ops.public_trust` returns the latest counts only.

### 169_filing_recheck.sql

Freshness (Avery's systems review, batch 3). From 2026-10-20 to 2026-11-27 the live feed caught
95,639 of 102,398 filings (93.4%); the rest waited up to a day for the nightly daily-index check.
The misses were timing, not form types: bursts deeper than one feed page between polls (2,797 of
7,869 filings on 2026-11-16, the 13F and 10-Q deadline), a stall (2026-11-19), and filings accepted
5-10 pm ET that EDGAR lists only at 6 am the next day, below entries already seen. The poller now
pages back to its last poll (services/poller README, "Paging"); `poller-recheck` walks the same
feed hourly back to the previous filing day and republishes what bronze lacks as `source: recheck`.

- `ops.filing_rechecks`: one row per run (counts only; `ops.filing_recheck_status` for
  `ops_reader`), with how far back the feed listed (`complete` false when it ended before the
  window's start: the feed's depth is EDGAR's, measured here).
- `ops.public_catch()`: per accession of `public_ingest`'s 7 days, caught live (a feed row), found
  by the recheck, or only by the nightly check; the recheck's lag is exact. Aggregate-only like the
  other `ops.public_*`; the status route adds it to `ingest`.
- `bronze.filings_daily_coverage` / `ops.filings_daily_coverage` gain `via_recheck` (last), and
  `silver.filings` trusts a recheck row's `filed_at` as acceptance time, as feed and seed rows'.
- Only `feed` rows count in `ops.filing_latency` and `public_ingest` (unchanged). No stored row is
  re-processed and no version bumped; the views are replaced under `lock_timeout` (a brief ACCESS
  EXCLUSIVE each, no rewrite).

### 170_acceptance_times.sql

`tributary_sec.acceptance_time` shifted the SEC's `acceptanceDateTime` by the US Eastern offset,
after saved responses of 2026-10 that read 4-5 hours ahead of UTC (fixtures since replaced by
values recorded 2026-12-02). Every production load got UTC, so every stored time was the offset
early: all 143,849 filer rows the live feed also caught, from every load day 10-24 to 12-02, were
4 h (EDT) or 5 h (EST) early and none exact; the initial load's rows (2026-10-20) put 10.5% of
acceptances at 01:00-05:59 ET, when EDGAR accepts nothing. Found 2026-11-28, fixed 2026-12-02.

- `bronze.submission_filings.accepted_utc`: true on rows the fixed loader writes (an ADD COLUMN
  without a default: catalog only). A reloaded CIK's rows all change (their time does), so a
  CIK is never half marked.
- `bronze.submission_accepted_at(t, utc)`: the one rule, inlinable. A shifted value holds the
  Eastern wall clock in UTC digits, so `(t AT TIME ZONE 'UTC') AT TIME ZONE 'America/New_York'`
  is the true instant (EDGAR accepts nothing near a DST change).
- `silver.filings`: 169's view through the rule; every reader is right from the migration on.
- `bronze.correct_acceptance_times(n)` and `bronze.acceptance_correction`: the optional rewrite,
  n CIKs a call in CIK order, resuming; the owner runs it (README, "Acceptance times").

### 171_pipeline_outputs.sql

A job could fail for weeks, or succeed having written nothing, without an alert. Found 2026-12-02:
`ops.trust_runs` was empty (168's trust count had never run: the bulk job's `refresh_quietly`
logged the error nightly) and the hourly recheck (169) had recorded 9 runs of ~69 (it died at the
end of EDGAR's feed). `KubeJobFailed` sees a failed Job only, and its delivery is unverified.

- `ops.pipeline_outputs`: one row per scheduled job's output, from the job's own record (run
  logs, `max()` of a written timestamp: 7 ms on hermes), with its allowed age and `stale`. The
  ages come from the schedules and the run logs (hourly jobs' largest gap 1 h 22 min over two
  weeks: 4 hours; nightly 24 h 07 min: 30 hours; the submissions load skips nights the SEC
  didn't change its file: 4 days; the recheck only weekdays from 09:00 New York).
- `ops.recheck_expected(t)` and `ops.output_stale(evidence, max_age, judged, t)`: the rules,
  pure and inlinable, tested at fixed times; the view calls them with `now()` (functions that
  read tables would run with the caller's rights, and `ops_reader` reads views only).
- `ops.company_loads`: the companies job (company identity, nightly) recorded no run: on a quiet
  night it changes no company, so `silver.companies.updated_at` can't say it ran. Its load now
  inserts one row of counts in the same transaction; its output's allowed age is 30 hours.
- The companyfacts output is the bulk job's own check (`bronze.bulk_loads.checked_at`, set by
  every run, an unchanged zip's 304 included): `bronze.company_facts.last_checked_at` is also
  written by the financials job (tracked companies, nightly), and each job updates rows the other
  inserted, so it stayed fresh with the bulk job stopped; and `updated_at` moves only with a new
  zip, which the SEC builds on weeknights only (no new zip reached hermes' Sunday and Monday runs,
  2026-11-15 to 12-01, nor Thanksgiving's): 72 hours old every Monday, a false alarm each
  weekend. Jobs that write nothing on a quiet day or write to the app database
  (financials, filing-facts, insiders-catchup, alerts, demo-cleanup) are watched by their
  CronJobs' last success instead (`CronJobNotSucceeding`).
- Read on hermes before it shipped (2026-12-02 22:02 New York): exactly two rows stale, the trust
  count (never) and the recheck (13 hours).

### 172_year_basis.sql

Gold derives a fiscal Q4 as the year less the nine months, each picked alone by `best_facts` as
the latest filing's value. When a later 10-Q recasts the nine months (a divestiture, a new
presentation) before the next 10-K, the subtraction mixes bases: IFF's FY2025 revenue 10,890M (its
10-K) less 5,838M (nine months recast by its Q3 2026 10-Q) gave Q4 5,052M; on the 10-K's basis
(8,301M) it is 2,589M. The fiscal year was then served as the sum of four quarters on two bases
(11,683M). On hermes (2026-12-03) 63 companies' revenue and 51's net income had such a Q4.

`best_facts` now also returns, for each quarter and year-to-date figure, the value filed by the day
its year was (`basis_value`, `basis_accession`) where a later filing changed it, and
`quarterly_rows` derives Q4 from it; every other reader keeps the latest value. A year has no basis
of its own when its report restated the year before it, compared by end (Bank of America's 2025
10-K presented 2024 anew, and its 2026 10-Qs recast 2025 to match; Caterpillar's FY2010 10-K gave
2009 a start of 2008-12-31). `derived_rows` lets the stated year replace a TTM sum at a year end
that its quarters, one restated after the year, miss by more than 1% (`annual_sum`'s test).

The same migration takes four more causes of wrong years and Q4s: a 10-Q's figure tagged with a
whole year's context ranks after the annual report's (Comfort Systems' Q1 2026 10-Q replaced its
FY2025 revenue with Q1 2025's 1,831M); an annual report's quarter-context fact carrying the year's
value is the year (L3Harris' 21,325M read as Q4 FY2024); commercial paper is added to the current
portion unless within 1% of it (155's 10% band read Apple's 9,923M of paper beside 9,345M as one
line); and a fiscal Q4 is the year less three consecutive quarters where no nine months exist
(ASML's releases print quarters only: no Q4 and no TTM after FY2025).

The new steps are window passes over one sorted set, never joins: the planner estimates
`usable_facts` at a few rows and ran a first draft's joins as nested loops (800M row pairs for 8
companies, 70 s). As written they take 1.1-1.4x today's time per call. The rules version is 172;
the gold and known catch-ups ship paused, for the owner to start (about 9-11 h and 4-5 days).
Backout: `db/backout/year_basis_172.sql`.

### 173_completeness_found.sql

The nightly completeness check (027) re-checks every day of its window each night and upserts the
day's row, so the night after it republishes a day's missing filings the row reads 0. The public
figure (028's `ops.public_completeness`, the status page, the README) summed those: on 2026-12-02
"131 missing, on 1 day" of 20, while bronze held the check's republished rows on all 20 (5,769
accessions by filing day; 2,812 on 2026-11-16).

- `found_missing`, `found_republished`: the most any check of the day found and republished
  (normally the first). `missing`/`republished` stay the latest check's, what is still absent.
- History from bronze: rows with source `daily-index` by the filing day the index gives them (a
  row listed in a later day's index under an older date counts on its own day), or the table's
  own count where larger (12-01: 131, SEC correspondence released under 2022-2026 dates).
- `ops.public_completeness` keeps its columns and sums the found counts.

### 174_status_counts.sql

Two public counts said more than they count (hermes, 2026-12-03): `ops.public_coverage`'s
`companies_with_financials`, worded "with quarterly financials", counted every company with a gold
row (6,666; 785 of them annual figures only), and `ops.quality_tiers.companies_checked` (the
"companies checked" and the Share column's base) every checked company (8,136; 1,470 with no
figures, none with a finding). They now count companies with a quarter (5,881) and with figures
(6,666), so the status page's reconciling sentence holds. The quarter count adds one index probe
per company to the skip scan (about 1 s; the route caches a minute).

### 175_fiscal_year_ends.sql

`silver.companies.fiscal_year_end` copied the SEC submissions' `fiscalYearEnd`, which the filer's
EDGAR profile sets and nothing keeps current. On hermes (2026-12-03) 55 of the 6,503 companies with
an annual report held a value more than 7 days from their latest report's period end, 36 of them
filers since 2025-06: CACI's and Amcor's "1231" against June 10-Ks, Brown & Brown's "0119", Gaming &
Leisure's "1207", Sun Communities' "0513" against December ones. Every fiscal label is read from it
(014's `gold.fiscal_year_end`), so CACI's quarter to 2026-09-30, its FY2027 Q1, was served as FY2026
Q3, and its April-June quarter as Q2: `query_api/per_share.py` found no fiscal Q4 and its latest TTM
EPS ended 2022-03-31. 211 more held none, 202 of them filers since 2025-06 (174 of 20-F or 40-F).

`silver.fiscal_year_end_of(sec, report)` keeps the SEC's value within 7 days of the latest annual
report's (10-K, 10-KT, 20-F, 40-F) period end, in its year or the next or last (a 52/53-week year:
Apple's "0925" against 2026-09-26, J&J's "0103" against 2025-12-28), and otherwise takes the
report's month and day; with no annual report, the SEC's. An annual report filed within 14 days of
its period end doesn't count: a shell company report (the 20-F a company files dated at its business
combination's closing: General Fusion's to 2026-07-10, filed six days later beside a 10-K for its
December year) or an old shell's. Since 2020 97 20-Fs and 12 10-Ks were filed within 14 days, none
from 15 to 21 days but 16 fast filers' 10-Ks; the first measurement (55 corrected) counted 12 such
companies, which keep the SEC's value. `silver.refresh_company_metadata` applies it on every nightly
load, and the migration to every company (254 rows: 43 corrected, 211 filled; 7.7 s). Nothing stores a
fiscal label, so nothing is rebuilt. 095's results-release rule reads the month too: a filled one
puts a foreign filer's quarters where its year has them (Black Titan's July year), where an empty
one read as December.

### 176_share_scales.sql

Some filers tag their weighted average share counts in the table's own unit, millions or thousands,
without the scale the other figures carry: McDonald's 10-Qs tag diluted shares 708.3 for the
quarter its table prints as 708.3 million, Nutanix 294,602 for 294.6 million. Gold read them as
filed, so the Statements tab showed 708 shares, a quarter tagged at another scale sat beside them
(NVIDIA's 2010 quarters: 590,997 next to 582,648,000), and `query_api/per_share.py`'s fiscal Q4 EPS,
net income over a Q4 share count made from the year's and three quarters' counts, failed its check
and was left out. On hermes (2026-12-03) 3,522 gold quarters at 418 companies were 1,000 times short
and 222 at 40 a million times.

`gold.share_scales(companies)` reads each filing's own evidence, per share tag: in every period it
gives net income, EPS (one currency) and the count, net income / EPS is 1,000 or 1,000,000 times the
count within a factor of 2 (EPS is rounded to the cent), and in none is it the count. It also needs
every value of the count in the filing within 100 times of the others (one scale fits all: Fitness
Champs tags 1 share for 2024 and 15,000,000 for 2025) and no shares outstanding in the filing at
the count's own scale (then net income or EPS is the slip: Spectral Capital's Q4 2025 net income
918,355,000 is a thousand times its year's, beside quarters whose ratio is 1). `usable_facts`,
`annual_per_share` and `per_share_originals` multiply the count by it. The tag stays the filer's:
the figure is the line the filing prints, and `gold.printed_lines` still finds it. Since 2025-07 it
scales 237 filings at 103 CIKs by 1,000 and 15 at 7 by 1,000,000.

The final survey (2026-12-03) found the other way: counts tagged 1,000 or 1,000,000 times too large.
Waters' Q2 2026 10-Q prints diluted shares 98,204 under "(In millions...)" and tags 98,204,000,000;
F&M Bank's 10-Qs tag 3,587,229 at scale 3. The same evidence reads them at 0.001 (0.000001): net
income / EPS a thousandth of the count in every period, one scale for all its values. Only where the
filing's own shares outstanding bear the corrected count out (between half the lowest and twice the
highest value, corrected), since a count too large beside a right one is as likely EPS a thousand
times small; a count too small needed no such check (the shares-outstanding guard above already
says which is wrong). Inline on hermes, every company with gold: 295 filings at 130 CIKs at 0.001
and 34 at 13 at 0.000001 (Lincoln National's 2011 diluted 318,489,182,000,000 beside 301,659,175
outstanding); since 2025-07, 23 at 16 and 2 at 2; no scale above 1 changes.

The same survey found debt counted twice. 155 reads a LongTermDebt total beside its current portion
as holding it when it is above all noncurrent liabilities; a balance sheet with no current
liabilities (REITs, insurers, some lenders) gives that test nothing to compare, so the total was
read as the noncurrent part and the portion added again. Alpine Income Property Trust's "Long-Term
Debt-Net" of 377,739 (thousands) at 2025-12-31 holds the 100,000 term loan due in 2026: net debt
read 473,150,000 for 373,150,000, debt to equity 1.71 for 1.35. CBL's Q3 2026 10-Q tags
LongTermDebtCurrent on its principal-payments schedule's total, 1,981,919 beside 2,025,450 of
indebtedness: net debt read 3,946,414,000. `usable_facts` now also reads the total as holding the
portion where the two together would be more than every liability of the date (by 1%) and the
total alone isn't: what the balance sheet itself proves. Against gold on hermes, 26 quarters at 9
companies, 14 at 5 since 2025. An unclassified balance sheet whose total and portion both
fit within its liabilities (733 quarters at 73 companies) stays as read: some insurers print
short-term debt on its own line, so "unclassified means total" would be wrong for them; that rule
is the owner's call. 191's check flags what is left above total liabilities.

The same migration reads `eps_growth` from one filing. Gold keeps each quarter as the latest filing
to state it, so a quarter restated in the next year's 10-Q after a split sat beside a year-ago
quarter last stated before it: NVIDIA's Q1 FY2025 read 0.60 (after the 10-for-1) against 0.82, -27%,
where its own 10-Q says 5.98 against 0.82, +629%; Netflix's Q3 2025 read -89%. 1,063 eps_growth
rows at 321 companies lay across a split. `derived_rows` now takes both quarters from the latest
periodic filing to state them under gold's tag (one filing presents every period on one share
basis), and gold's two quarters only where none does; the growth's inputs and citation are that
filing's. In a 400-company sample a further 4% of rows change, where a recast for other reasons
reached one quarter and not the other. A split-adjusted EPS is still only `per_share.py`'s.

Inline on hermes, 24 companies: only weighted share counts (9 companies) and eps_growth (18) change;
derived_rows for 8 companies 11.5 s against 172's 12.9 s. Rules version 176; the gold and known
catch-ups are paused again, so one owner's unpause rebuilds both migrations' rules (172's budget).
Backout: `db/backout/share_scales_176.sql`.

### 177_gold_picks.sql

Two ways gold believed a figure the company's own filing contradicts, both fixed where gold picks,
in `gold.best_facts`.

A business combination's registration statement (S-4, F-4 and amendments) presents the target's and
the combined company's figures beside the filer's, and some filers tag them as their own. Quetta
Acquisition's F-4/A, filed after its 10-Q, gave 2026-03-31's total liabilities 9,745 where the 10-Q
says 5,389,398, and gold took the later filing; SmartKem's S-4 gave its Q2 2025 operating loss as
+4,372,000 and EPS -14.87 for -0.30. Such a statement now ranks after every other filing: for a tag
and period any other filing's value first, and of the period's tags any other filing's tag first.
And where one of its figures for a period contradicts the company's own report (any 10-K, 10-Q, 20-F
or 40-F's value for the tag, unit and period, beyond rounding), none of its figures for that period
is read, even where nothing else gives one: Quetta's and Cayson Acquisition's F-4/As gave the
target's receivables, payables and deferred revenue, which no SPAC report states (10 figures, now
gaps). Otherwise its figure stays where no other filing gives the period (a new holding company's
first figures). S-1 and F-1 are left alone: a de-SPAC's predecessor and a reverse split's restated
EPS come from them. On hermes 47 gold figures at 7 companies differed from the company's own 10-K or
10-Q under the same tag, and 439 at 32 companies cited such a statement.

A filing sometimes tags a sub-line with the whole's tag: McDonald's tags
DepreciationDepletionAndAmortization 111M for the quarter its cash flow statement gives
DepreciationAndAmortization 565M (gold read 61-124M a quarter since 2019, and EBITDA with it);
Hooker's CostOfRevenue 4,269,000 beside CostOfGoodsAndServicesSold 43,151,000. 064 ranked such a
figure last for revenue alone; now any metric's figure ranks after the others of its period when
the same filing gives a part of it (`ops.tag_relations` 'part', 072) more than 5 times larger,
unless the two are one figure in two scales (1,000 or 1,000,000 times, within 0.5%). The check
already found these as `tag_disagreement`'s `total_below_part`: 1,945 findings at 501 companies. A
total of zero or less beside a positive part counts too, since no metric with parts is ever
negative: Johnson & Johnson's 10-Qs tag cash with restricted cash including its disposal group 0
at 6 period ends after the Kenvue separation, beside 19.7-25.5B, and gold read 0; SPACs tag cash
and equivalents 0 beside Cash (420 such figures in gold, at 126 companies).

Inline on hermes beside 172's body (both over 176's `usable_facts`): of the 68 companies with any
merger statement's facts 18 change (125 quarters to the company's own report, 10 to nothing); of
the 149 with a total of zero or less beside a positive part 136 change (677 figures, 420 from zero
to the part, the rest quarters derived from them or sub-lines); of 28 companies (8 citing a merger
statement, 8 with a recent `total_below_part`, 12 at random) 14 change, 53 quarters; of 21 large
companies only Johnson & Johnson (cash with restricted cash at 12 period ends: 6 the size of its
disposal group's line, 21,183M at 2023-07-02 for 1,225M, and 6 the zeros; 5 fiscal Q4s of R&D).
Batches of 7-10 companies ran both bodies in 1-20 s. Rules version 177; the gold and known
catch-ups stay paused: the owner's one unpause rebuilds 172's, 176's and 177's rules together,
within 172's budget.
Backout: `db/backout/picks_177.sql`.

### 178_statement_spans.sql

`ops.statement_comparisons` (074) compares gold's figure with the filing's statement lines, the
titled tables' first when the filing has any. The reader keeps each table's shortest duration
(statements.py rule 3), but a table that prints only the year to date keeps that: a 10-Q's cash flow
statement starts from net income for six or nine months. Where that table is titled and the income
statement isn't, the check put gold's quarter against the year to date: Gentherm's Q3 net loss of
2,590,000, printed in its income statement, against 6,048,000 for nine months, as `differs`; Apogee,
Tilray and United Parks the same against six months. A 10-Q's lines are now compared only at the
shortest duration of 3 months or more the filing states for the line, or none stated (AI Financial's
six months read as "1 month" stay out). On hermes 702 `differs` at 234 companies agree, 40 have
nothing to compare with and 67 unclear comparisons agree; none turns to `differs`; companies with any
statement finding go from 738 to 571, and the confidence mark reads them.

Left as found: a titled statement giving net income before noncontrolling interests where gold's is
the company's share (Century Casinos, WW International), and a missed title (Royal Caribbean's
income statement untitled, a note titled): gold's figure is printed in those filings' statements,
about 1,100 such comparisons. Telling them apart needs the reader's label rules.

Check version 178; the `check_financials` catch-up is paused with gold and known, so the owner's one
unpause re-checks every company (167's re-check ran about 0.5 s a company; findings are replaced).
No backout, as for 074 and 167: 074's body and version 167 undo it.

### 179_interest_revenue_tag.sql

Net interest income is a bank's headline, and gold mapped one tag for it, `InterestIncomeExpenseNet`
(048), which is also half of 038's bank revenue sum with `NoninterestIncome`. Since mid-2024 some
filers tag the line `InterestRevenueExpenseNet`: Arrow Financial and ACNB from Q3 2024, AmeriServ for
2026's quarters. Arrow's net interest income, revenue and efficiency ratio stopped at 2024-06-30
though every 10-Q since prints them; ACNB's revenue fell back to its `Revenues` tag, interest income
plus noninterest income (Q3 2026: 53,983 thousand where the bank statement's "Net revenue" row means
43,807), a break in its series at Q3 2024; AmeriServ's to its fee income.

The new name maps after the old one: net interest income priority 2, a sum part (`gold_line` false)
and the sum at priority 1.6, after 038's 1.5. Where filings give both names for a period they are
the same figure at Arrow, ACNB, PNC, Popular, Regions, Wintrust, Pathward and others, and differ at a
few non-banks and three banks (Bally's, Chicago Atlantic, Park National, RBB, Heritage): there the
old name keeps first place, so no figure the old name gives moves.

Measured on the stored companyfacts of the 101 companies whose stored documents print the tag:
988 quarter and 321 year periods of net interest income at 74 companies (71 not banks: their net
interest line, as gold already reads under the old name at 480 non-banks), bank revenue added for 9
periods at Arrow and changed for 9 at ACNB and 5 at AmeriServ. Rules 179; the gold and known
catch-ups stay paused, one rebuild with 172, 176 and 177 (172's budget). No function the backouts
guard changes: the undo (header) deletes the tag's rows and silver facts, then the rebuild.

### 180_revenue_none_reported.sql

A metric_missing gap with no later fact in silver was `not_read`, `fixable` (081), and the company
page said the metric "isn't in the figures Tributary reads". On hermes (2026-12-03) 95 companies had
one, 93 for revenue alone, and for 61 the latest 10-K or 10-Q gives no revenue: the statement
reader read its income statement (a net income line) and found no revenue line, and the document's
printed inline XBRL (parser v9) has no fact under any revenue tag gold reads, a bank's sum parts at a
bank, or the industry totals 080 measured and left unmapped. 49 are biotechs and device makers whose
collaboration or grant revenue ended (Gain Therapeutics' last in 2023), the rest exploration-stage
miners and 5 mortgage REITs whose statements stop at net interest income. Their cause is now
`none_reported`, reason `not_in_sec_data`; the web says "the latest report gives no revenue". The
other 34 stay Tributary's: revenue under a tag gold doesn't map (lease income at American Homes 4
Rent, ILPT and One Liberty; Tredegar's own tags), banks with sum parts printed, Arrow (179), and
companies with no read report to show. A biotech's net interest income on its cash is never revenue
evidence outside a bank (081's rule). The status page's metric_missing `fixable` count goes from 107
to 46 at the next nightly sweep; the rule adds 0.9 s on hermes. Backout: `db/backout/coverage_180.sql`.

### 181_annual_sum_quarters.sql

`annual_sum` (072) compares each fiscal year the 10-K states with gold's derived TTM row at its end.
172 lets the stated year stand where the quarters, one of them filed after the year, sum to more
than 1% off it (IFF's FY2025 revenue: 10,890M stated, 11,683M of quarters on two bases). The stated
year is a TTM row too, with the year as its one input, so the check compared the year with itself
and found nothing, while the quarters gold serves still miss the year. On hermes, before 172's
rebuild, 3,324 `annual_sum` findings at 1,267 companies have a quarter filed after the year: the
comparisons 172's rule takes away.

Where the derived row is a stated year, the check now also sums the four quarters gold serves by the
TTM sum's own rule (four, each starting within 7 days of the one before, 350-380 days) and compares
them with the year, under the year's dates. One finding per year end, the derived row's own first:
149 findings at 69 companies compare a stated year with a different pick of the year today, and
stay. Before the rebuild no additive stated year has four served quarters, so nothing changes until
172's rules are built. Check version 181; the `check_financials` catch-up stays paused with 178's
(one re-check of every company). No backout (a check, as 167 and 178): 167's body and version 178
undo it.

The quarter sums are read through a LATERAL beside the derived row, from a materialized CTE; the
year is still joined to `gold.derived_financials` itself. A first draft put a UNION of the derived
rows and the quarter sums in its place: the planner could no longer probe the derived table's key
from the year, and the branch cost 8.2 s instead of 1.9 s for the five golden companies on hermes,
202 s instead of 7.7 s with nested loops forced (what a planner without statistics picks: CI's
golden suite ran 9x slower). As written: 1.9 s and 9.3 s, the same rows.

### 182_filing_parts.sql

Both parser services parsed a filing's document and its exhibits in one go, so one part that raised
lost the filing: on hermes 208 stored 8-Ks had no sections and their 246 press releases (2.7 MB) were
in no search, event or diff. 196 head their items in a way rule 2 doesn't read (Red River
Bancshares' "Item. 8.01", 81; a bare "2.02" line or "2.02: Results of Operations"), 12 have a release
holding "&#11;", a character lxml refuses (Intellia's Q3 2026). Parser rule 8 now parses each part on
its own; a part that can't be split or read is left out with a warning (Python `main.parts`, the Rust
service's twin, the parity test over both recorded filings).

A filing can then have its exhibits and none of its own sections, or its own and not an exhibit's.
`no_sections` now means none of the document's own (the exhibits' count in the detail) and
`missing_core_item` stays quiet beside it; `exhibit_unread` (error) names a stored exhibit with no
section in a filing that has sections. The summary view lists it (the status page shows six checks).

The check version stays 95. Neither rule changes a stored result: on hermes (2026-12-03) no filing
has only exhibit sections and no parsed filing lacks an exhibit's section, because until now a
part's failure lost the whole filing. Re-checking the 667,605 documents would take ~90 hours (095's
run) to change nothing. The filings the rules are for get sections only by being parsed again, and
section-index checks every filing whose sections change with this body. The 208 are re-queued by the
owner (write-up; no SEC request). Undo: 095's function and 072's view.

### 183_results_cover.sql

`ops.results_release` (095) decides a 6-K from its name, description and period of report. Many
foreign filers name every 6-K alike ("tm2630263d1_6k.htm", "FORM 6-K") and date it the filing day:
since 2015-11-17, 379 of 1,358 operating foreign filers had none of their 29,543 6-Ks taken (9,440
since 2025: Alibaba, Baidu, PDD, NetEase, Trip.com, Toyota), so they have no release text and no
quarter from a release (165). Only the cover says what a 6-K carries: Alibaba's lists "Announcement
of the September Quarter 2026 Results", Toyota's "Material Contained in this Report: I. ...
Unaudited Condensed Consolidated Financial Statements".

Rule D reads that list, one item a line (doc-fetcher's `index.cover_material`), and takes a line
with rule B's results words and none of its own exclusions: notices of a date or a meeting, a
future "to report", calls, votes, proxies, grants, dividends, buy-backs, disclosure returns,
appointments, offerings. B's exclusions are not reused: they are written for a document's name and a
cover's sentences trip them (Toyota's statements are "filed with the Director of the Kanto Local
Finance Bureau"). Sixteen recorded covers are its tests (each answer checked against the 6-K's
exhibit): results at Alibaba, NetEase, PDD, Trip.com, Baidu and Toyota (whose item II of four is its
quarter), and the notices beside them (Trip.com's results date and "to Report", PDD's AGM, grants,
disclosure returns, a dividend date, a buy-back, a cover listing nothing).

The live path asks rule D of each 6-K rules A-C reject: one more request, its document (about 70 a
day). History is the owner's `doc-fetcher-covers` back-fill (two requests a candidate, ~61,000-66,000
for the silent filers' 29,543 at the bulk class, ~0.5-1.3 GB with sections), which records each cover
it reads in `ops.cover_checks` so it never reads one twice. The crawl plan is unchanged: nothing is
re-planned. Undo: drop the table and the function.


### 184_share_counts.sql

`gold.best_facts` reads each tag's figure for a date from the latest filing to give it. A later
filing's comparative column can give the count of a registrant or share class that didn't exist yet:
Wave Life Sciences' Q3 2026 10-Q prints "197,213,583 and nil shares issued and outstanding at
September 30, 2026 and December 31, 2025" for the common stock it has had since redomiciling, while
its 2025 10-K and two 10-Qs gave 187,660,263 ordinary shares at 2025-12-31. Gold served 0 shares
outstanding (every per-share and market figure at that date with it). The same at Cigna (2016 and
2017, the holding company formed for the Express Scripts merger), Sirius XM (2023), Loar, Ardent
Health, Marcus & Millichap and Chefs' Warehouse before their IPOs: 49 gold quarters at 46 companies.
The gate can't see it: the filing prints "nil" and the fact agrees with its line.

184 leaves out a `shares_outstanding` version of 0 where another version of the same tag, unit and
date (not a merger statement's, 177) is a count, so the latest filing to give a count is read. Run
inline on hermes beside 177's body (read-only), the 46 companies and a 30-company sample change in
those 49 rows alone, each a 0 that becomes a count: 33 within half and twice the next served count,
12 a count from before a merger or IPO (Virgin Galactic's 2018), 4 off from it by a
later split or scale. A 0 no other filing contradicts stays (409 rows: shells, SPACs before their
offering, trusts). As of a day, only what was filed by then: a zero filed before any count is read
until a count is filed. Rules version 184; the gold and known catch-ups stay paused (one rebuild
with 172, 176, 177 and 179; nothing measurable added). Backout: `share_counts_184.sql`.

### 185_parser_10.sql

Parser version 10 adds rule 16 (an 8-K whose items are headed "Item. 2.02", "Item2.02", "Items
5.02" or a bare "5.02.", when rule 2 reads no Item heading in it) and amends rule 4 (a
cross-reference Part heading naming an earlier Part, "Part I, Item 1A of our Annual Report" inside
Part II, no longer sets it). Each changes few stored documents, so its re-parse is scoped as 166's
was: `ops.parser_catchup` re-queues below 10 only (a) an 8-K with a `no_sections` finding and no
sections, and (b) a 10-Q with a Part I section after a Part II section. Measured on recorded
documents run through both versions: all 26 changed 10-Qs (of 320) are in (b), with 2 unchanged
ones; no 10-K (of 100) or 8-K with sections (of 400) changes; 372 of the 477 8-Ks gain sections. On
hermes the selection holds 1,136 documents (477 8-Ks, 659 of 133,757 10-Qs, 1.6 GB of HTML) and
takes 7 s; the catch-up re-queues them within an hour once the owner unpauses the parser kind.

The catch-up only ever listed documents with section rows, so a document no version split was never
retried. It now counts as parsed by the version before the current one: a scoped version re-queues
it when its scope says so, an unscoped one always. An 8-K that still yields none is `failed` in
`ops.catchup_status` (tried at this version), not `behind`, so `CatchupStalled` stays quiet.

Version 10 also carries three fixes the final survey found (rules 3, 17 and 18; services/parser
README), so the scope adds (c) a 10-K or 10-Q with a `missing_core_item` finding (rules 3 and 18
change documents that lost core items: against hermes' parser 15 of 100 sampled from (c) change, 9
of 40 10-Ks and 6 of 60 10-Qs; the 8 documents rule 18 was found on are all in (c)) and (d) a 10-K
whose section 1 is titled as the financial statements (rule 17's 356). On hermes 8,970 more
documents (1,993 10-Ks and 6,667 10-Qs, 367 10-Ks; 1.1 GB of stored HTML), their selection 2.3 s:
about 10,100 in all, 3.4 hours at 3,000 an hour. About 140M characters of new section text
(+30,000 a scoped 10-K, +9,400 a scoped 10-Q, +40,000 a statements 10-K); at hermes' 2.2 bytes a
character of sections, search passages and tables (25 + 69 + 21 GB for 52G characters), about 0.3
GB more, about 1 GB of rows rewritten for the ~1,500 documents that change and 0.17 GB of
printed-facts rows (19 kB each) for every one.

Hard-wrapped 20-Fs (rules 12b and 10d, the same survey): filing agents that wrap their HTML source
at about 130 columns leave "D." / "Risk" / "Factors" on lines of their own (rule 1 keeps source
newlines), so about 400 stored 20-Fs had no 3.D, and 2,378 had a title cut at a line's end
("INFORMATION ON THE"). The scope adds (e) a 20-F whose section 3 holds "Risk" and "Factors" on two
lines or "(D) Risk Factors", and (f) a 20-F with a title that is the start of one of TITLES_20F's
(the list is in the migration too; a test keeps the two equal). A missing_core_item finding is not
the scope: a 20-F whose 3.D was taken at a later "Risk Factors" line changes too, and one without
the finding (the check didn't run on it) does. On 210 stored 20-Fs (80 random) every document that
changes is in (e) or (f), and 106 of the 109 in them change. On hermes 2,604 20-Fs (8.8 GB of
HTML), selection 0.6 s: about 12,700 documents in all, 4.2 hours. They move no text (titles, and
section 3 split where its 3.D starts), so about nothing more stored, but 1.57G characters' rows
rewritten (about 3.4 GB at 2.2 bytes, dead until autovacuum; hermes had 183 GB free on
2026-12-03) and 0.05 GB of printed facts.

8-K cross-references and contents (rules 19 and 3, the re-survey): a sentence wrapped onto a line
"Item 7.01, including Exhibit 99.1, shall not be deemed ...", "Item 2.01, Item 3.01 and Item 5.03 of
this Current Report" or "Item 9.01(a) will be filed" read as an item heading, and rule 3 took it,
or "See" / "Item 1.01. The issuance ...", for the end of a table of contents: every item before it
was in no section (ESCO's 8-K one 7.01 section, Kenvue's merger 8-K without 1.02, 3.01 and 3.03,
Katapult's without all but 9.01). Rule 19 reads such lines as none, and an 8-K has no table of
contents (rule 5 keeps the body's headings where one has an index: Peoples Bancorp's). Since June
2026 315 of 26,955 8-Ks lacked a section for an item EDGAR lists (`bronze.submission_filings.items`,
9.01 aside). On 768 recorded 8-Ks 2,100 of the 2,133 items EDGAR lists have a section, against
1,902 before, none lost. The scope adds (g) an 8-K with a section, not an exhibit, titled
lower-case, "&", "(" or "Item" (rule 10 drops the ", " of "Item 7.01, including"), or without a
section for an item EDGAR lists: all 243 of the 768 that change are in it, 243 of the 275 in it
change. A first test on the sections' text was slower (30-80 s against 7.7 s, every hourly run
while documents are below 10) and caught "Item 9.01Financial" too. On hermes 10,927 8-Ks (469 MB
of HTML): about 23,600 documents in all, 7.9 hours. Their section rows rewritten (265M characters,
about 0.6 GB) and about 3,200 characters gained by an 8-K that changes (about 31M characters, 0.07
GB).

Rules 4 and 20 (the second re-survey, 2026-12-03): Part lines that ended an item. A running page
header naming the Part of the items before any Part heading (ServiceNow's "Part I" inside Item 1,
whose body starts at "Item 1. Business") was kept as Part I's heading; and a Part line that reads
as a sentence ("Part II, Item 1A. Risk Factors for a discussion of ... our business", "Part II of
the SERENITY III study") set a Part, so MD&A or Business ended there and a 10-Q's Items 3 and 4
read II-3 and II-4. Until the body's first kept Part heading the last item implies its Part, and
a Part line whose text starts with "of" or holds "this", "our" or a double quotation mark is no
heading (services/parser README). The scope adds (h) a 10-Q with text between two Part I sections
or a 10-K between a Part-less section and the next of its item's Part (1,346: every document the
samples change by rule 4, and 7 of the 8 cited), (i) over 2,000 characters between two of a 10-K's
or 10-Q's sections (2,211) and (j) a 10-Q whose II-3 or II-4 comes before its II-1 (381): every
rule-20 change of the samples. Together 3,327 documents (9.9 GB of HTML; selection 14 s), about
27,000 in all, 9 hours; their section rows rewritten (755M characters, about 1.7 GB) and at most
the 114M characters they now leave between sections gained (0.25 GB).

The third re-survey (2026-12-03) found Expedia's 10-Ks and 10-Qs read as their contents' lines:
every body item is headed "Part I. Item 1. Consolidated Financial Statements", which rule 2 reads
as a Part heading only, so rule 3 found no repeat and the contents lines were the sections (1,069
of a 10-Q's 130,851 characters). Rule 21: when rule 3 finds no table of contents, such a line is
the Item's heading too if its title starts with a capital (not an index entry, "Part II Item 5" or
"Part II. Item 7. 1", nor a page header, "Part I Item 1A and 1B"). No stored section can show a
document's text in no section, so the printed facts are the ruler: (k) a 10-K or 10-Q whose
sections hold under 20,000 characters while more than half its printed facts (at least 50, dei
aside) lie in none, 2,219 documents (4.6 GB of HTML, selection 20 s) with Expedia's 30; on 150 of
them 3 change, all Expedia's, and on 620 others none. About 29,200 documents in all, 9.7 hours;
Expedia's text gained (about 6.9M characters, 0.015 GB) and the scope's printed facts rewritten
(0.03 GB). Documents without inline XBRL (before 2019) have no printed facts: a later unscoped
version re-parses them.

The fourth re-survey (2026-12-03) found heading shapes that cut core items (services/parser
README). "Items 1. and 2. Business and Properties" (rule 18b, Freeport's) changes only documents
missing a core item, (c): it needs no clause.

Rules 22 and 23 (the same survey): an 8-K item number in a 10-K ("Item 5.02." between ICE's "ITEM
9 (B)." and "ITEM 9 (C).", which broke rule 3's own-next-heading exemption: version 10 left ICE's
items 1-9B in no section) is none in a 10-K, 10-Q or 20-F with another Item heading, and still
ends the span of a heading not titled as its item (rule 5); lettered items "ITEM 1 (A).", "Item
1(a) | Risk Factors", "Item 1.A." were read as their number (rule 23: the form's lettered item
when titled as it). The scope adds (l) a 10-K, 10-Q or 20-F with a section keyed an 8-K item
number (753 documents, selection 2.4 s), (m) a 10-K's section 1, 4, 7 or 9 or a 10-Q's II-1
titled with a letter mark, "(a). Risk Factors", or a letter and a space, "A Risk Factors" (459,
2.4 s), and (n) a list of 181 accessions: the 10-Ks and 10-Qs outside the other clauses whose
sections' text holds a lettered item line ("Item 1(a)", "ITEM 1.A") and that version 10 changes
for the better, found by a text search of every stored 10-K and 10-Q (1,290 have such a line, 556
outside the other clauses, 183 of those change; 3.7 minutes, too slow for every run). Two that
change are left out: one whose Part II items, stored as I-1 to I-6, give way to exhibit numbers,
and Lifetime Brands' 10-K/A 0001193125-16-721708, whose Item 8 (99,892 characters) rule 3 left
in no section (split as version 9 did since the regression sweep, below). Today (a)-(k) hold
26,678 documents and (l)-(n) add 1,121 (the counts above overlap; 263M characters of sections,
3.1 GB of HTML): 27,799, 9.3 hours at 3,000 an hour.
Most of the 1,121 are rewritten (at most 0.6 GB, dead until autovacuum, and 0.014 GB of printed
facts); (n)'s 181 and 27 of (m)'s 33 new ones gain 0.76M characters.

Rule 4's running page headers (the same survey): "ITEM 7 | Executive Summary", "Item 7. MD&A -
Critical Accounting Estimates", "(Continued)" were each kept by rule 5 as the item's heading, a
page deep in it (AIG's, Corebridge's and Delta's MD&A, mostly in "[Reserved]" Item 6); rule 4
skips them, though not after a Part heading kept since the current heading. The scope adds (o) a
10-K's or 10-Q's section whose first line is such a header (6,932, 30.9 s; 20 of 80 sampled from
it change): 6,034 documents more (1.21G characters of sections, 17 GB of HTML), 33,833, 11.3
hours at 3,000 an hour. On the 80 sampled the 20 that change hold 30% of the characters, so
about 360M characters' rows rewritten (0.8 GB, dead until autovacuum), about 2,700 characters
gained a document (16M, 0.04 GB) and 0.08 GB of printed facts rewritten. With (a)-(k) the four
rules' clauses hold all 181 recorded documents they change (the last, a 10-Q's "Item 1.A."
inside II-1's text, by (n)). The whole selection takes 92-100 s, (a)-(k) 48.5 s, on every run
while version 10 is current (documents outside the scope stay below it).

The regression sweep (2026-12-04, 185's item 15): 3,300 random stored 10-Ks, 10-Qs and 20-Fs (300
a year 2016-2026), version 9 against version 10, flagged 5 that lost an item or 20,000 covered
characters: 3 version 10 wrong, 1 both wrong, 1 version 10 right. Rule 3's own-next-heading
exemption had cut Caesars' 9A and Cyanotech's Item 8, as Lifetime Brands' Item 8 (10-K/As; it now
ends at another Part's heading and restarts at the first item's own next heading when its key
repeats later), rule 21 read AVITA Medical's "Item 9.A" as 9 (rule 23 reads it now), and rule 15
now places Arrow Financial's and RTB Digital's statements (services/parser README). The 10-K/As
split as version 9 did, outside the scope; on 8,059 recorded documents the 100 10-Qs that change
all gain I-1 or I-2 inside the scope, so no clause. A second sample (3,232) flagged one version 10
right and Aditxt's 10-K, both wrong (its statements, under a "PART I" heading after Item 15, were
version 9's Item 1 and in no section in version 10): rule 17 now drops that Part I heading too,
and of 3,365 recorded 10-Ks and (d)'s 367 only Aditxt's two change, both in (d). 33,833 documents
recounted clause by clause, the same ids, 11.3 hours. About 800 of (c)'s 6,668 10-Qs gain about
40M characters (0.09 GB) and rewrite 37M (0.08 GB, dead until autovacuum).

### 186_ingest_hours.sql

EDGAR lists a filing accepted on a weekday from 6 am to 5:30 pm New York time as it accepts it. Of
those accepted 5:30-10 pm it lists insiders' Forms 3, 4, 5 and 144 at once (810 of 810 within the
hour in the 7 days to 2026-12-03) and most others only at 6 am the next business day (87 of 751). Since the
poller's late-listing rule (2026-11-28) takes those as feed rows with their exact acceptance time,
`ops.public_ingest()`'s p95 over all hours is that hold: over the 7 days to 2026-12-03, 13,805 feed
filings, p50 51.8 s, p95 20,959 s ("95% within 5h 50m" on the sign-in page). The 12,189 accepted in
listing hours: p50 51.0 s, p95 77.8 s, none over an hour.

`ops.edgar_listing_hours(ts)` is the one rule for those hours (pure, tested at both edges in EST and
EDT). `ops.public_ingest()` keeps its columns and adds `in_hours` and its p50/p95; it is dropped and
created (its OUT columns change) with 028's REVOKE and GRANT. The sign-in page and status page time
filings within listing hours and say so; the status page gives the all-hours p95 beside it, as
EDGAR's hold. Catalog only; nothing stored changes.

### 187_live_fetch_failures.sql

doc-fetcher dropped a filing in scope whose live fetch failed (an SEC error, a page it couldn't
read, a database error on its data) after a log line; the crawl's next plan, every 6 hours, took
it. Over the 14 weekdays from 2026-11-10 to 2026-12-01, of 4,359 10-Ks, 10-Qs and material 8-Ks
accepted in EDGAR's listing hours, 201 were stored by the crawl instead, a median 2.6 hours after
acceptance: 1-3.4% a normal day, 81 of 265 on 2026-11-23 and 42 of 190 on 2026-11-24, failing one
by one between filings stored on time. The shared SEC bucket recorded no throttle, and no error
was kept, so the cause can't be read now.

doc-fetcher now retries a failed fetch itself (2, 10, 30 and 60 minutes later) and writes one row
per failed attempt to `ops.live_fetch_failures` (primary key accession and attempt: a replayed
message's first attempt is recorded once), the error at most 500 characters; `retrying` is false
on the last. About 10-100 rows a weekday, never purged at that size. Catalog only.

### 188_companyfacts_lag.sql

`CompanyFactsBehindEdgar` reads `tributary_companyfacts_behind_seconds`, which only ops-exporter
exported; hermes doesn't run it (it needs the `grafana_reader` login and secret), so the alert
had no data and could never fire. doc-crawler, which already reports `ops.catchup_status` and
`ops.pipeline_outputs` for alerts, now reports the series hourly. 010's view took 23.3 s on hermes
for its 22 rows: it ranked every company's latest 10-K/10-Q fact and grouped every company's
10-K/10-Q in `bronze.filings` before keeping the tracked ones. 188 starts from the tracked
companies' CIKs: 0.3 s, the same rows (all columns but `behind_seconds`, which reads `now()`,
compared both ways with EXCEPT ALL). Same columns; catalog only.

### 189_feed_status_live.sql

026's `ops.feed_status()` gave the newest acceptance and ingest over every bronze row. The nightly
completeness check republishes from EDGAR's daily index around 2 am New York, mostly filings EDGAR
released days or years after filing (CORRESP, UPLOAD), so every night the newest ingest moved to
2 am (2026-12-03: a daily-index row at 07:00 UTC, the feed's newest at 02:58) and the uptime
check's off-hours limit measured that job rather than the poller. Both timestamps now come from
the live paths' rows (feed, recheck; no source is a feed row). Same signature and grants; 25 ms.

### 190_seed_times.sql

016 meant to mark the first doc-fetcher-seed rows (no `source`, acceptance time the Eastern offset
late) `seed` and correct them by matching them with `bronze.submission_filings`, whose times were
themselves the offset early (fixed by 170): 8-10 hours apart, nothing matched. On hermes 185 rows
from one load (2026-10-19) have no source; 140 are exactly the offset late (NVIDIA's 10-K at 02:42
UTC for the SEC's 21:42Z, Costco's 10-K served as accepted at 1:13 am ET), 45 exact.
`bronze.correct_seed_times()` takes a row without a source whose time, read as an Eastern wall
clock, is the SEC's (`bronze.submission_accepted_at`), and sets that time (column and payload) and
source `seed`. A feed row is never the offset off the SEC's time and a corrected row has a source,
so it is idempotent; the migration calls it once (140 rows, under a second). Filing dates come from
submissions and were right; only acceptance times move. The 45 exact rows keep no source (read as
feed): their times are right and they are older than every window that counts feed rows.

### 191_check_rules.sql

Three kinds of figure `ops.check_financials` let through, found by the final survey (2026-12-03):

- EPS of the wrong sign. Filers tag a "loss per share ... $ 0.73" as 0.73: DarioHealth's Q3 2026
  10-Q beside a net loss of 8,849,000 on 12,060,332 shares, Ivanhoe Electric's 0.19 on a 30.8M
  loss. Gold keeps EPS as filed (it never flips a metric's sign), so the check says it:
  `impossible_value`, rule `sign`, an error, where EPS times the quarter's weighted count is net
  income to within 5% but of the other sign. The 5% keeps out preferred dividends and two-class
  EPS, which move the magnitude; EPS under 10 cents is left out, where rounding to the cent moves
  the product more. On hermes before the rebuild: 339 basic and 331 diluted quarters at 110
  companies, 37 and 39 since 2025-07.
- Debt above every liability: `impossible_value`, rule `debt > total_liabilities`, the quarter's
  long-term debt and its current portion more than total liabilities (by 1%). 176's debt rule reads
  the common case (a total that holds its portion, on a balance sheet without current
  liabilities); what is left is tagged wrongly: Jefferson Capital's LongTermDebt 1,753.8M beside
  liabilities of 1,611.2M. 498 quarters at 230 companies (57 at 33 since 2025-07), 26 of them
  176's.
- A quarter a thousandth of its neighbours. 041's outlier test only looked up (10 times the
  quarters beside it), and a restating filing's comparative tagged without its scale is a
  restatement finding, info: Digital Realty's 10-K for 2025 tags its 2024-12-31 shares outstanding
  336,637, which gold serves as the latest filing's. Now `outlier`, rule `scale`: the two quarters
  beside it agree within 2 times and the smaller is 1,000 or 1,000,000 times it, to within 10%
  (warning; info on the lines that swing by nature). `vs_neighbours` is the quarter over the
  smaller neighbour. 1,156 quarters at 477 companies (28 since 2025-07), 860 of them share counts,
  and 42 on lumpy lines. A band of 500-2,000 found 1,788: the wider band took real swings near
  break-even. The data notes never call a scale dip seasonal, and the statement callouts place the
  same rule on the statement's cells (`query_api/notes.py` `is_scale_dip`, its constants tested
  against this file).

Check version 191; the `check_financials` catch-up stays paused with 178's and 181's (one re-check
of every company, about 0.5 s a company). No backout (a check): 181's body and version undo it; the
backouts' guards expect this body.

### 192_insider_gaps.sql

1,150 Forms 3/4 of the last 90 days at 177 companies were never stored (TSMC 83, AXIA 59, YPF 44,
Arqit 36), and nothing said so. The one-off `insiders-backfill` (90 days) ran once, from 2026-11-09
20:05, over the companies with gold financials when it started; 595 companies got their first gold
row in the hours after (TSMC 22:59, AXIA 23:28), and up to 33 a day have since. The daily
`insiders-catchup` looked back 7 days, so an operating company's earlier filings were never taken.

The catch-up now looks back as far as the backfill (`ownership.HISTORY_DAYS`, both jobs'
`INSIDERS_DAYS`; a test keeps Helm, Python and this migration in step). Its selection, which was
`ownership.pending`'s own SQL, is `ops.insider_missing(since)`: Forms 3/4/5 in
`bronze.submission_filings` of operating companies that `bronze.ownership_documents` lacks, one row
per accession, with whether `ops.insider_queue` keeps it failed and since when its company has gold
rows (the first `ingested_at`). 0.9 s for 90 days on hermes (the old SQL, grouped, 2.7 s).

`ops.insider_gaps` counts what a run leaves: `overdue`, never tried and filed, with the company
operating, two days ago or more (in the 05:30 submissions load before an 08:45 run); `failed`, kept
failed with their error; `missing`, every one. Before the fix: 1,123 overdue at 173 CIKs (oldest
filed 2026-09-04), 0 failed, 1,150 missing. doc-crawler reports it hourly
(`tributary_insider_filings_missing{state}`); `InsiderFilingsOverdue` fires when filings stay
overdue for 26 hours, a further run having left them too. A gold rebuild that rewrote every row's
`ingested_at` would hide new gaps for two days, no more.

Fetching the 1,150: one SEC request each at the bulk class (about 4 minutes when the crawl leaves it
room; a week of outage, ~3,500, took ~10), about 2.2 kB a filing in bronze and 1 kB in silver: about
4 MB. It happens at the first 08:45 run after the deploy; nothing stored is re-processed.

### 193_cet1_ratio.sql

Two ways a bank's CET1 ratio (unit pure: 12.48% is 0.1248) was served wrong, found by the final
survey (2026-12-03):

- A hundred times too large. Filers tagged the percent printed without the scale of -2 their other
  quarters carry: Alerus' 10-K for 2019 tags 12.48 between 0.1238 and 0.1236, International
  Bancshares' five filings from 2020-09 to 2021-09 18.57 to 19.64, Catalyst Bancorp's 10-Q for
  2022-06 58.51. Gold served them as filed and the pages read 1,248%: 110 of 1,836 gold quarters at
  28 of 147 banks, 2019-12 to 2022-09. No CET1 ratio is 200% of risk-weighted assets, and none is
  under 2% (under 4.5% a bank is undercapitalized), so gold reads a value above 2 as a percent. The
  high real ratios of thrifts with few risk-weighted assets stay (Catalyst's 0.42 to 0.64,
  Magnolia's 0.73 to 1.13).
- The regulatory minimum read as the bank's ratio. First Hawaiian's 10-Qs tag their own ratio
  under an extension (`fhb:CommonEquityTierOneRiskBasedCapitalToRiskWeightedAssets`, 11.98% in Q2
  2022) and the standard tag on the capital table's 4.50% minimum; Unity and LCNB do the same, Dime
  Commercial tags 7.0% (the minimum with the conservation buffer). Gold served 4.5%. A ratio of
  exactly 4.5%, 6.5% or 7.0% is now left out, so the quarter has no CET1 ratio (or a later filing's
  real one) rather than the minimum, and the check records each (`mistagged_fact`, rule
  `regulatory_threshold`, info: kept out). 28 gold quarters at 6 banks (3 since 2025). 10% and
  10.5% stay: they are real ratios as often as thresholds (Huntington's 0.1050 at 2024-12-31).

`gold.cet1_ratio(value)` is the rule, once: `gold.usable_facts` reads every CET1 fact through it
(NULL: left out) and `ops.check_financials` finds what it leaves out. Rules version 193, check
version 193; the gold, known and check catch-ups stay paused for the one rebuild the owner starts
(nothing measurable added). Backout `backout/cet1_193.sql` (176's `usable_facts`; `cet1_ratio` stays
for the check). Test: `tests/golden/test_cet1.py` on the three banks' payloads.

### 194_cash_restricted.sql

Cash, cash equivalents and restricted cash holds cash and cash equivalents, so it is never the
smaller (under US GAAP the cash flow statement's total reconciles to the balance sheet). Gold served
it smaller in 1,217 quarters at 595 companies (142 since 2025-07), and no check said so (found by the
final survey, 2026-12-03).

- Gold's own cause: it reads `...IncludingDisposalGroupAndDiscontinuedOperations` first, and some
  filers tag another line there. Consolidated Water's 10-Qs put their discontinued operations' cash
  under it (45,947 at 2026-06-30) beside the plain total of 132,629,006. That total is never below
  the one without disposal groups, so `gold.usable_facts` leaves it out where the same filing's plain
  total for the date is more than it (by 1%), and reads the plain one: 300 of 40,662 gold quarters on
  the tag at 93 companies (41 since 2025-07); 221 of the 226 below cash agree with it after.
- The rest: `impossible_value`, rule `cash > cash_and_restricted_cash`. An error where both figures
  come from one filing or are a scale apart (Zura Bio's 10-Qs since 2026-08 tag the total in
  thousands beside cash in dollars; 30 quarters at 18 companies a thousand times apart), a warning
  where they come from two filings, the total a later filing's comparative on a basis it changed
  (Inhibikase's 2025-12-31: 178.8M of cash in the 10-K, 139.2M from a 2026 10-Q). Not an IFRS total,
  which may net bank overdrafts. Detail: the total's filing and the cash's, never values. Choosing
  the filing to read where one is a scale slip (a scale pair rule in `best_facts` for every metric)
  is the owner's call. (222 then made that rule within a filing: Zura's 2026-06-30 total is read
  from the filing's other tag, 205,134,000, and only the pair a scale apart stays an error.)

Rules version 194, check version 194; the gold, known and check catch-ups stay paused for the one
rebuild the owner starts (nothing measurable added). Backout `backout/cash_194.sql` (193's
`usable_facts`). Test: `tests/golden/test_cash_restricted.py` on the two companies' payloads.

### 195_eps_scale.sql

Gold keeps EPS as filed, and some filings print it a thousand times too large: BridgeBio Oncology's
Q2 2026 10-Q prints a loss per share of 705.20 on a net loss of 56,454 thousand and 80,054 thousand
weighted shares (net loss in dollars over shares in thousands); its Q1 10-Q prints 526.11 and tags
the count in thousands without its scale, so EPS times the count is net income and only the shares
outstanding show it; MIND Technology's 120 and Lycia Therapeutics' 3,740 the same. Every quarter of
such a filing is off alike, so 191's scale dip saw none of them (found by the final survey,
2026-12-03).

`impossible_value`, rule `scale`, an error: EPS times the quarter's weighted count, or times the
shares outstanding its own filing gives for the date, is 1,000 or 1,000,000 times net income (to
within 10%). One of the three is a slip, sometimes the count (Capital Southwest's 2025-09-30 shares
outstanding of 56,967,000,000 beside EPS of 0.46), so the finding names the three and gold serves
each as filed. Shares outstanding only from EPS's own filing: a later filing's EPS restated for a
reverse split beside the count first filed is no slip. On hermes before the rebuild: by the weighted
count 566 basic and 527 diluted quarters at 208 companies (27 basic since 2025-07), where 176 reads
some counts at their scale once rebuilt; by the same filing's shares outstanding 54 and 60 at 48.

Check version 195 (gold's rules unchanged: no rebuild); the check catch-up stays paused for the
owner's one re-check. No backout (a check): 194's body and version undo it. Test:
`tests/golden/test_check_rules.py` (BridgeBio Oncology's payload).

### 196_series_gap.sql

`series_gap` says why a quarter is blank ("No quarterly revenue is reported or derivable from ...;
TTM, growth and charts that need it are left blank rather than guessed"), but it fired only after
four contiguous quarters (014), and 041's repeated form only for the same quarter missing three or
more years. A hole after two or three quarters went unexplained: Geron's 10-Ks tag the year's
revenue only by product and royalty, so it has no fourth quarter of 2024 or 2025, and the 2025 hole
follows a first quarter that followed the 2024 one; Enviri's new registrant has no Q4 2025, its first
10-Qs giving 2025's quarters as comparatives. On hermes (2026-12-03): 12,743 such holes at 3,615
companies (5,667 of one quarter; 808 of revenue, 172 since 2025-07); 20,046 findings are stored.

The rule now also fires where the quarter before the hole followed its own predecessor (two
contiguous quarters before it), except a hole repeated_gap reports once. Same detail and tier
(info, coverage): no confidence or error count moves. Check version 196, no rebuild; no backout
(195's body and version undo it). Test: `tests/golden/test_check_rules.py` (Geron's payload).

### 197_listed_tickers.sql

A company's tickers and exchanges (013, 175) were the submissions JSON's, which the SEC rewrites
only when the company files again. A company that delists (Form 25) and deregisters (15-12B/G)
files nothing more, so it kept its last ticker and exchange for good, although the SEC's daily
company_tickers.json, which company-loader reads into `silver.company_aliases` (source
`sec_tickers`), had dropped the ticker. On hermes (2026-12-03): 23 of the 6,065 companies with an
NYSE, Nasdaq, Cboe or TXSE exchange had no open ticker (Kenvue `{KVUE}` `{NYSE}`, its ticker closed
2026-11-14 after its 25-NSE and 15-12G; Arcosa, Roku, CBIZ), and 5 kept a listed exchange only
through a ticker the snapshot had dropped (Children's Place, Karyopharm and Mercer trade as OTC "Q"
tickers after bankruptcy). Coverage counted them in its listed universe (the README's and the
status page's "exchange-listed" count); the screener and the profile showed them trading. The
other way, 60 companies held an open ticker their submissions lacked (PBT Land & Minerals after
its 8-K12B), so the screener's ticker search missed them.

`silver.trading_tickers(company, payload)` keeps the SEC's tickers the company holds open in the
snapshot, each with the exchange the SEC pairs it with (the arrays are always paired), then adds
its other open tickers (no exchange: the snapshot names none); before any snapshot is loaded (a
new database) it keeps the SEC's. `silver.refresh_company_metadata` reads it on every companies
load (after the snapshot's tickers open and close) and submissions load. Applied at once: 244
companies change (134 lose every ticker, 60 gain one, 50 some), and the listed universe goes from
6,065 to 6,037. A successor whose submissions name no exchange yet stays outside the listed
universe until they do. No version, no rebuild, no backout (175's function body undoes it). Test:
company-loader `test_bulk_db.py` (Kenvue's, Karyopharm's and PBT Land's stored payloads).

### 198_foreign_figures.sql

`gold.best_facts` reads each tag's figure for a period from the latest filing to give it. Three
kinds of filing give a period a figure that is not the company's own report of it:

- **Equity from an equity statement.** A 10-Q's or 10-K's statement of equity gives balances for
  days its balance sheet doesn't: an opening balance after a new standard (Strategy's 2026 10-Qs
  give 2024-12-31's equity after ASU 2023-08 as 30,976M, beside its 10-K's total assets of 25,844M
  and liabilities of 7,614M), the accounting acquirer's after a reverse merger (Mechanics Bancorp),
  or a mis-dated one (H&R Block). Gold served equity that no balance sheet of the day gives, and
  debt to equity and ROE read it. Equity from a filing with no total assets for the day now ranks
  after one with. On hermes (2026-12-03), 8,495 equity values at 2,398 companies change (676 at
  366 since 2025); against gold's assets less liabilities that day, 6,240 come closer and 993 move
  away, 1,797 start to balance within 2% of assets and 250 stop (where the balance sheet's own
  equity is the slip, as Guided Therapeutics' -5,028 beside -5,028,000).
- **An 8-K with another company's statements.** A merger 8-K or an 8-K/A under Item 9.01
  presents the partner's or the acquired business's statements tagged under the filer's CIK.
  Essential Utilities' 8-K of 2026-03-25 (American Water's) made its latest TTM net income 1,061M
  (about 567M from its own filings): gold derived fiscal Q4s from American Water's years. An 8-K
  whose total assets for some day are more than 5% outside every value the company's own reports
  give that day is read for no day the company's own reports give a figure for (177's rule for a
  merger statement's contradicted days), and after every other filing for any other day. 69 8-Ks at
  57 companies (Amcor's of Berry, Neuronetics' of Greenbrook TMS, Pinnacle's, Akari's); de-SPAC
  super 8-Ks and recasts are among them, and for a day the company reported its own figures are
  read, as filed then, unless a later report gives the day the target's or the recast figure.
- **A 10-Q's quarter under another date.** H&R Block's 10-Q for the quarter to 2026-09-30 tags its
  Jul-Sep losses of 2026 and 2025 as Jan-Mar, and gold read them over the Jan-Mar quarters' own
  10-Qs: its TTM net income read -325.4M instead of 710.9M. A 10-Q's figure for a quarter neither
  its own nor a year before, equal to its own (or the year before's) figure of the tag, unit and
  value, ranks after the quarter's own filing (172 (2)'s rank for a 10-Q's year). Since 2024, 40
  gold quarter rows at 24 companies.

A fourth, from the second re-survey: net_income read NetIncomeLoss, then us-gaap ProfitLoss
(priority 2), then the common holders' share (NetIncomeLossAvailableToCommonStockholdersBasic, 5),
so a filer that never tags NetIncomeLoss had its consolidated profit, noncontrolling interests
included, served as net income. Interactive Brokers' Q3 2026 read 1,348M where its own share is
314M (its EPS, 0.69 on 454M diluted shares, is the share's): a TTM of 5,058M for 1,177M and ROE of
89% on its own 6,215M of equity. Where total equity with noncontrolling interests is more than 15%
above the parent's at the period's end, and the period has the common holders' share, ProfitLoss
now ranks after that share (5.5), ahead of 077's ProfitLoss-years rule. Preferred dividends alone
don't move it: Occidental's ProfitLoss stands (noncontrolling interests 1.5% of equity), where the
common share would be lower by Berkshire's preferred dividends. On hermes' facts 737 quarters at 64
companies change, 443 by more than 20%, 183 since 2024; 155 more quarters of those companies keep
ProfitLoss because no common share is tagged for them.

Rules version 198, in the one rebuild the owner starts for 172 to 198 (no measurable cost: two more
windows over best_facts' sort, 4.5-5.2 s for 8 companies inline either way; the fourth rule reads
two small materialized sets). Backout: `db/backout/balance_sheet_198.sql`. Test:
`tests/golden/test_foreign_figures.py` (the four companies' stored companyfacts).

### 199_listed_items.sql

Parser rules 3 and 19 (version 10, 185) were found by reading 8-Ks whose sections began at a
sentence: rule 3 took a repeated item number for the end of a table of contents and left every item
before it in no section. No check said so: `invalid_key` and `missing_core_item` look at keys, and
an 8-K has no core items. EDGAR's index lists each 8-K's items (`bronze.submission_filings.items`,
from the submissions JSON), so `ops.check_sections` (182's body, the edits marked 199) adds
`missing_listed_item` (warning): an 8-K with sections of its own whose index lists an item, 9.01
aside, that no section is keyed by and no section's title names (a combined heading, "Item 2.02
Results ... and Item 7.01 Regulation FD Disclosure", is one section keyed by its first item).
Detail: the missing items and the index's list. Since June 2026 315 of 26,955 8-Ks with both
lacked a listed item; of 40 sampled after version 10, 20 have every item, 11 list an item their
document never names (the filer's index disagrees with its 8-K; nothing to read) and 9 head an item
in a way no rule reads ("Item1.01" beside "Item 2.03", a bare "1.01 Entry"). On hermes it fires on
5,313 of 459,441 stored 8-Ks with sections (283 filed since June 2026), 10.5 s over all of them.

`ops.check_sections_version()` stays 95: re-checking every stored document is about 90 hours for a
check on 8-Ks alone. 185's scope (g) holds every 8-K it fires on, so the re-parse re-checks those
whose sections change; the owner checks the stored ones once after the deploy (one statement over
the 6,135 8-Ks without a section for a listed item: 18.7 s of reads on hermes, about 5,700 finding
rows and 6,135 `ops.section_checks` rows written).

`text_between` (warning; the second re-survey): a 10-K's or 10-Q's core item (1, 1A, 7, 8; I-1,
I-2) followed by text in no section, over 5,000 characters and over 3 times the item's own, on the
served parser's rows. A Part line ended it: ServiceNow's "Part I" page header ended Item 1 after
2,336 characters and 48,525 were in no section, search or peers (parser rules 4 and 20, 185). No
check looked between sections: `missing_core_item` sees the key, and a cut item still has one.
Detail: the items and the characters, never text. On hermes it fires on 599 stored documents (254
10-Ks, 345 10-Qs; 60 filed in 2026) under the parser they were stored with, every one in 185's scope
(i). A re-parse that changes nothing keeps `parsed_at` and is not re-checked, so after the re-parse
the owner checks those still cut once, as for `missing_listed_item` (599 documents today; the
selection over the 10-K and 10-Q sections takes 6 s on hermes).

### 200_segment_year.sql

The re-survey found 338 negative derived revenue quarters at 211 companies since 2023, members whose
every reported quarter is positive (Comfort Systems' Mechanical -3,449M, Zoetis' Dogs and Cats
-4,231M, Honeywell's Energy and Sustainability Solutions -2,048M), 134 with no finding of any kind.
Each is a year from one filing less nine months from another on a different basis. Three causes:

- A 10-Q's figure dated as a whole year (Comfort Systems' Q1 2026 10-Q tags Q1 2025 with 2025's
  context), read over the 10-K's because it was filed later. Gold financials rank it last since
  172 (2); `gold.refresh_segment_financials` now does too. Inline on hermes over the 201 companies
  with such a figure: 85 quarters change at 23 companies, 47 negative ones are no longer, and of
  the revenue quarters with reported ones on either side 24 move toward them, none away.
- A recast on one side only: a 10-K recasts the year before (a spin-off's discontinued operations,
  Honeywell's FY2025 10-K for Solstice) and no later 10-Q recasts the nine months; or a 10-Q recasts
  the nine months after the year (IFF's shape in gold).
- A filer's mistagging: Zoetis' FY2025 10-K tags its Dogs and Cats row with HorsesMember contexts.

Two date rules for the second cause were run inline beside 062's body on 411 companies (the 211
and 200 others) and scored against each member's reported quarters on either side: pairing the nine
months as filed by the year's day (172's rule 1 in gold) moved 120 quarters closer and 35 farther;
pairing a restated year as known when unrestated nine months were filed moved 184 closer and 95
farther (a 1.1M quarter became 2,161M). Filers change what a member holds without a date to read it
by, so neither ships: `ops.check_segments` names such quarters instead. `segment_negative_quarter`
(warning): a derived quarter of revenue, capex or depreciation (never below zero) below zero by
more than a tenth of the member's largest reported quarter, its reported quarters (two at least) all
above zero. The detail cites the year's filing (`annual_accession`) and the nine months'
(`quarter_accessions`), so the note links both; members as QNames and a ratio, never a value. One
finding per company, metric and quarter (the table's key). 868 findings at 575 companies on
hermes, 183 since 2025. Its version, 200, re-checks every company through the unpaused catch-up
(41 s of reads for 3,848 companies). The rule change reaches stored segment gold only as companies
refresh; the owner's one statement refreshes the 201 it can change (the 200 header).

### 201_coverage_own_documents.sql

EDGAR lists a combined filing under every co-registrant's CIK. doc-fetcher keeps the first event's
filer and the crawl's plan the lowest CIK (the older subsidiary), so the filing is stored once, under
one CIK, and every reader of documents (sections, search, What changed, business profiles) keys on
that CIK's company. Corteva's 10-Ks sit under EIDP's CIK, Entergy's, Eversource's and Edison
International's under their utilities'; PNM's 2025 10-K is diffed against its 2020 one because its
2021-2024 10-Ks sit under TXNM's. Gold reads such a filing as the company its XBRL names (050);
documents don't.

Coverage didn't say so: 180's `documents_missing` asked only whether a document with the accession
was stored. Now a filing counts as stored for a company only under one of its own CIKs, and the
detail's `elsewhere` counts those stored under another company's (the company page says why). On
hermes the listed companies with a `documents_missing` row go from 20 to 32; 451 filings at 13
listed companies are stored under another company's CIK. Serving a combined filing to each filer
(one document, several companies: the readers' joins, `ops.section_index`, `gold.section_search`,
the diffs and profiles keyed by company, and their re-derivation for the companies involved) is the
owner's design call; the write-up has its measured scope.

The same migration files a listed successor issuer with no figures of its own (an 8-K12B or
8-K12G3 in the last 18 months, no report since) as a `successor` gap, fixable, where `no_figures`
read "no reports yet" or "no SEC reports", outside the SEC's data: the business's reports are in
the SEC's data under the registration it succeeded, which isn't linked. 6 on hermes (Brookfield
Infrastructure Partners Inc., Versa Bancorp, Cadeler plc, WISeQey, CBAK Energy Technology Ltd,
Goldgroup Mining). Linking each is a re_registrations.csv row with evidence, the owner's call. On
2026-12-07 none of the six had a figure of its own (no 10-K, 10-Q, 20-F or 40-F, no XBRL fact, no
6-K release figure), so none is linked: the evidence waits for each one's first report. Four of
their predecessors are companies here with gold of their own (BIP L.P., VersaBank, Cadeler A/S,
WISeKey), where a link would also retire a company id: a successions.csv decision.

### 202_roe_year_ago.sql

`gold.derived_rows` divides a TTM's net income by the average of the latest equity and the equity a
year earlier wherever their sum is above zero; `gold.not_meaningful` read ROE as not meaningful only
when the latest equity was zero or less or ROE over ten times. With the year-ago end negative the
average is smaller than either balance by an arbitrary amount: Seagate's TTM to 2026-10-02 read 259%
((3,453M - 63M) / 2; 127% on the ending equity), Boeing's 174%, Navan's -649%, and the screener
sorted them as returns. 161 of the 5,906 latest TTM ROE figures on hermes (2026-12-03) were so.
Now ROE whose inputs' year-ago equity is zero or less reads not meaningful, with the reason; the
figure stays in gold (CSV and charts show it as computed). Read time only.

### 203_check_rules_2.sql

Three checks gold's figures lacked, from the second re-survey (hermes, 2026-12-03):

- **The newest quarter.** 041's outlier test and 191's scale dip compare a quarter with the ones on
  each side, so the newest quarter, the one the Overview, TTM and screener read, was never checked
  until the next was filed. The statement callouts (query_api/notes.py `edge`) already tested it
  at read time; the stored check, the data notes, the confidence mark and the status page didn't.
  40 series end on a quarter 1,000 or 1,000,000 times off the two before it (those two within 2x
  of each other), 33 in 2026, none with a finding: Guided Therapeutics' shares outstanding at
  2026-09-30 98,188 after 96,537,000, Artelo's cash 4,198 after 4,198,000. Now `outlier` rule
  `scale`, side `before`. Only the scale, not 041's 10x: a newest quarter ten times the last two is
  as often a real step (NVIDIA's dividends). Up, the two before may be the slip (Geron's weighted
  shares 670,696 then 672,293,000); the words say one side slipped.
- **The EPS pair.** best_facts picks each metric's latest filing, so a filing that restates a
  quarter and tags only one of basic and diluted EPS leaves the two on different share bases:
  PAVmed's Q3 2025 basic -8.81 (the Q3 2026 10-Q, after its reverse split) beside diluted -0.29
  (the quarter's own 10-Q). Rule `basis`, a warning on the earlier filing's figure, where the two
  are from two filings 1.5x or more apart (one sign, 10 cents or more; under that rounding to the
  cent moves the ratio that far). Otherwise diluted above basic by over 1.5 cents is rule
  `eps_diluted > eps_basic`: a warning from two filings (Optimum's Q1 2026, basic from the 10-Q,
  diluted from its 10-Q/A), info where one filing prints both (Etsy's Q2 2026 10-Q: -0.49 and
  -0.36, which its statement prints and the gate agrees with). That one is the filing's own
  figures and may be the control-number exception (continuing operations a profit, net income a
  loss), so it is info, not a finding against Tributary's pick.
- **Gross profit.** Nothing compared gross profit with revenue less cost of revenue (014 only
  caught gross profit above revenue). Under ASU 2023-07 a single-segment company's segment profit,
  tagged GrossProfit without an axis, reads as gross profit: LendingTree's 96M beside revenue 344M
  and cost of revenue 12M from one 10-Q, a served gross margin of 28% for 97%, and the gate agrees
  because the number is printed (in the segment note). Rule `gross_identity` where all three come
  from one filing more than 5% of revenue apart: a warning over 20% (698 quarters), info under (a
  cost of revenue before depreciation, or one of its parts; 439). 1,137 quarters at about 300
  companies of 111,111 with gross profit. Gold's pick doesn't change: preferring revenue less cost,
  or refusing a GrossProfit the statement doesn't print, is a gold rule with a rebuild (the owner's).

The notes API cites both filings of a pair (`other_accession_no`, and 194's `cash_accession_no`,
which it didn't). No rebuild: the check_financials catch-up re-checks every company (paused for the
owner, as 196's).

### 204_transition_reports.sql

A 10-KT is a company's annual report for the period between two fiscal years, with a 10-K's items;
after a fiscal-year change it is the latest annual report (Ferguson's five months to 2025-12-31,
Greif's, AnaptysBio's, Starz's). doc-fetcher's live forms and the crawl's plan listed 10-K and 10-Q
only, so none was ever stored, while gold cites them for 5,057 figures at about 150 companies;
the reader, search and the gate had no latest annual report, and What changed compared the next
10-K with the one before the gap (92 of its 10-K diffs skip a 10-KT). The parser already reads them
(forms starting "10-K"/"10-Q").

- doc-fetcher takes 10-KT and 10-QT from the live feed (about a dozen a year), with a 10-KT's EX-13
  as a 10-K's.
- The crawl's backfill (125 10-KT, 16 10-KT/A, 25 10-QT, 1 10-QT/A in its 11 years on hermes; about
  37 MB of gzip documents and 48 MB of section text, minutes of requests and parsing) waits for the
  owner: `ops.doc_crawl_control.transition_reports`, false until set.
- What changed pairs within a form family (`ops.section_index_priors`, `section_index_pending`,
  index.py `DIFF_SECTIONS[form[:4]]`): once a 10-KT is stored the next 10-K's prior changes and the
  hourly job re-diffs it. Nothing moves at the deploy (no transition report is stored).
- Coverage (201) counts a transition report as the report it stands for and says when a listed
  company's latest annual report has no document (`latest_annual`).
- Not done: the statement reader (`silver.statement_reads`, the statement check) and peers by
  business still read 10-K and 10-Q only; a transition period's statements have no gold period to
  compare with, and peers' business text comes from the 10-K before.

### 205_report_period.sql

statements.py rule 3 takes as current the columns dated within 7 days of the filing's period of
report, as bronze.filing_documents holds it (the index page's "Period of Report", or the crawl
plan's report_date). For some filings the SEC gives the filing date there: Sonic Automotive's Q1
and Q3 2026 10-Qs (0001628280-26-028847, 0001628280-26-068200) say 2026-04-30 and 2026-10-29 for
the quarters to March and September. Both read 0 lines, so `statement_mismatch` and the confidence
mark compared nothing, and their index rows paired What changed by the filing date.

`silver.report_period(accession, form, period, filed)`: a periodic report's (10-K, 10-Q, 20-F,
40-F, 10-KT, 10-QT and amendments) period within 10 days of filing is the latest end of the
filing's own duration facts 20 to 190 days before it, else the period as given. Durations only: a
cover page's share count is an instant near the filing date. 8-Ks and 6-Ks keep theirs. parser-index
reads both the statement period and the index row's period through it.

Measured on hermes 2026-12-03: of 91 10-K/10-Q statement reads within 10 days of filing, 82 are
corrected (62 had no lines; Sonic's Q3 now reads 59, revenue 3,988.8M as its XBRL); 95 periodic
index rows (10-K 11, 10-Q 68, 40-F 7, 20-F 5, amendments 4) move, 81 of them a later filing's
prior. The stored history is the owner's call, two statements (minutes of the hourly
section-index job: 82 re-reads, then at most a few hundred re-diffs):

    DELETE FROM silver.statement_reads r USING bronze.filing_documents d
    WHERE d.accession_no = r.accession_no
      AND r.period <> silver.report_period(d.accession_no, d.form, d.period_of_report, d.filed);
    UPDATE ops.section_index i SET period = silver.report_period(i.accession_no, i.form,
                                                                 i.period, i.filed)
    WHERE i.period <> silver.report_period(i.accession_no, i.form, i.period, i.filed);

The first makes the 82 due for the statements catch-up (`ops.statement_backlog`); the second makes
`ops.section_index_pending` re-pair and re-diff what moves. Re-parsed filings take it by
themselves (the parser catch-up re-indexes them).

### 206_stopped_reporting.sql

The calendar's estimates (`gold.expected_filings`, 017, and `gold.expected_filings_recent`, 032,
the home page's) project a company's next two periods whenever its last 10-K or 10-Q was filed
within 400 days. A company that files a Form 15 (15-12B, 15-12G, 15-15D; a foreign issuer's 15F;
or an amendment) has ended or suspended its duty to file them, so its estimates went on falling
due: Encision's 10-Q and 10-K "overdue" ten months after its 15-12G of 2026-01-29, Stratus
Properties', Sleep Number's and Qwest's after theirs. On hermes (2026-12-03, every company as of
that day) the overdue estimates go from 281 at 191 companies to 185 at 128, the due from 475 to
470 and the upcoming from 9,876 to 9,815; the body over every company took 8.9 s against 8.2 s.
Now a Form 15 filed on or after the day of the last report ends the estimates; a company that
reports again after its Form 15 is estimated again. The Form 15s are read through `silver.filings`
by form (the submissions index's form index; about 45,000 rows). Read time.

### 207_age_before_currency.sql

`gold.reading` (078's split of 069's CASEs; last 155's body) tested "an amount in another currency"
right after "not applicable", before every rule of age, so a figure in euros or yen read
`other_currency` however old it was, and a stale company's figures never read `stale`. The readers
then showed it as the company's figure in its currency, undated (the web dates `other_currency` only
for an annual form), beside current ones: Fresenius Medical Care's TTM free cash flow to 2020-09-30,
EUR 3,337M from a 6-K, in December 2026. On hermes (2026-12-03, `gold.screen_figures` against
`gold.screen_companies`) 1,614 quarter figures at 320 companies and 1,274 TTM at 403 are old, and
464 and 932 at 37 companies stale; 5,050 and 9,836 are current and 1,999 and 3,691 behind, which stay
`other_currency`.

Now `other_currency` needs the figure to be neither old (`gold.period_status`) nor its company stale
(`gold.is_stale`, with the probe the readers already pass), so those fall through to the same rules
in the same order as a dollar figure's. The screener gives every reading the figure's `unit`, and
the web's `readFigure` shows an old or stale amount in its currency ("Reported in EUR."). Sheets
already gated currency for every status but n/a and not computed; models read `stale` as usable, as
they read a current amount in their own currency (gold keeps one currency per company, 056). Read
time: nothing stored or rebuilt. Backout: `db/backout/reading_207.sql`.

### 208_insider_numbers.sql

`silver.xml_number` (054) read a Form 3/4/5 number only as `^-?[0-9]+(\.[0-9]+)?$`, so an
xs:decimal written without a leading zero ('.0959') or with a bare point ('0.') was NULL. On hermes
(2026-12-03) 77 of 41,548 stored ownership documents hold such values: 83 prices, 8 exercise prices,
4 share counts and 4 holdings after the transaction, nearly all sub-dollar open-market purchases at
small companies (Stereotaxis' 47,750 shares at $.0959, 0001493152-26-054896; Muncy Columbia's sale of
.885 shares; DynaResource's warrants at .51). Every other value of those five fields reads under the
new rule (an optional sign, digits with an optional point and fraction, or a point and digits).
Nothing recorded the loss: `silver.refresh_insider_filings` now adds a `bad_number` finding, its
detail the line, the element and the value, for any of the five it can't read (none on hermes today).

New filings read by themselves. The 77 stored documents keep their NULLs until refreshed (the owner,
seconds; the function replaces each filing's silver rows and findings):

    SELECT silver.refresh_insider_filings(ARRAY(
        SELECT accession_no FROM bronze.ownership_documents
        WHERE xml ~ '<(transactionShares|transactionPricePerShare|sharesOwnedFollowingTransaction|conversionOrExercisePrice|underlyingSecurityShares)>\s*<value>\s*[+-]?\.'
           OR xml ~ '<(transactionShares|transactionPricePerShare|sharesOwnedFollowingTransaction|conversionOrExercisePrice|underlyingSecurityShares)>\s*<value>\s*[+-]?[0-9]+\.\s*<'));

Backout: `db/backout/insider_numbers_208.sql` (before `insider_queue_059.sql`, never after).

### 209_share_classes.sql

`silver.metric_tags` reads `shares_outstanding` from the undimensioned `CommonStockSharesOutstanding`
(012), and companyfacts drops the class dimension. A filer that tags its real share classes by class
and leaves one empty class undimensioned gives gold a count of 0, which the filing prints ("none
issued and outstanding"), so the gate agrees, 184 keeps it (no filing gives the tag and day a
count) and the check's scale and outlier rules skip it. Community West Bancshares' 10-Qs since 2026
tag its non-voting stock so (its common shares, 27,083,107 weighted over Q3 2026, by class);
Ethos Technologies, ARKO Petroleum, Standard Nuclear, BOXABL and VIDA Global's latest counts read 0
the same way, Morgan Stanley's in 2015, Kraft Heinz's in 2019, Robinhood's in 2021, and SPACs'
before their listing (the founders' class weighted, the public class "0 issued"). The readers served
0 shares outstanding and "market cap unknown".

`gold.best_facts` now leaves out a `shares_outstanding` version of 0 for a day where a filing (not a
merger statement) gives a weighted share count above 0, basic or diluted, for a period ending that
day: the filings themselves say the company had shares. The day reads the next tag
(`NumberOfSharesOutstanding`) or no count, "not reported", never 0. A 0 with nothing weighted to its
day stays (a trust or holding company before its first shares: Canary HBAR ETF at 2025-09-30). As
of a day, only the facts filed by then. On hermes' gold (2026-12-03) 141 of the 458 zero counts (90
of 300 companies, 30 since 2024) have gold's own weighted count for the day, so at least those go;
the six companies above read 0 as their latest count. The window shares 198's partition by company and day: 1.9-2.1 s for 8
companies inline, 198's body 2.1-2.2 s.

Rules version 209, in the one rebuild the owner starts for 172 to 209. Backout:
`db/backout/share_classes_209.sql`. Test: `tests/golden/test_share_counts.py` (Community West's and
Canary's stored companyfacts beside 184's two).

### 210_figures_outside.sql

`figures_outside` (warning; the third re-survey): a 10-K or 10-Q (amendments too) with sections of
its own whose printed facts (166), at least 50 and dei's aside, lie more than half outside them, on
the served parser's rows. No stored section shows text a split left out, and `text_between` (199)
measures only the gap after a core item: text before the first section, after the last, or after
another item went unmeasured. The printed facts are the ruler. Found so: Expedia's contents lines
read as its sections ("Part I. Item 1." headings, parser rule 21 in 185), AT&T's and Mastercard's
10-Q statements before a section a running header began, and reports laid out by a cross-reference
index at their end (Cardinal Health, Intel, Freddie Mac). Detail: the counts, and how many lie
before the first section and after the last, never values. On hermes it fires on 4,768 stored
documents (261 10-Ks; 2,268 filed since 2024; 190 filed 2026-10-15 to 11-20, 47 of those with no
finding of any kind); 1.59M of their facts lie before the first section, 58,000 after the last and
90,000 between. `invariants.figures_outside` is its twin. The check version stays 95 (as in 199):
185's re-parse re-checks the documents whose sections change (Expedia's, scope (k)), and the owner
checks the stored ones once after the deploy (write-up: one statement over the 4,768, 23.5 s of
reads on hermes, about 8,900 finding rows and 4,768 `ops.section_checks` rows written).

### 211_cover_only.sql

`cover_only` (warning; the third re-survey): a 40-F (not an amendment, which may carry one consent)
with sections of its own whose sections, its exhibits' included, hold under 50,000 characters on
the served parser's rows. A 40-F's own document is a cover (095); its annual information form, MD&A
and statements are exhibits, numbered as the filer likes, and doc-fetcher kept only EX-99.x until
2026-12-03: Royal Bank of Canada types them EX-1 and EX-2, FirstService EX-1 to EX-3, Pan American
Silver EX-1.1 to 1.3, TransCanada PipeLines EX-13.1 to 13.3 (`index.FORTY_F` now keeps every
exhibit typed like a section key but consents, certifications and clawback policies, and reads a
Type cell's first word: CAE's "EX-99.1 AIF"). Nothing reported it: 095's 40-F core-key rule is met
by the cover alone. On hermes it fires on 121 of 1,199 stored 40-Fs (22 filers, 96 with no exhibit,
12 filed since 2025), all under 35,000 characters; the next stored 40-F holds 96,835. Of the 22
filers' latest such indexes (read 2026-12-03) 21 list exhibits doc-fetcher now keeps. Left: CIBC's
"EX-99.B3(A)" types are no section key (the agent, MCP and report tools' key patterns too: the
owner's call); five filers (Precision Drilling, Descartes, Baytex, Quarterhill, Flutter) type
several exhibits plain "EX-99", of which only the first is stored, `bronze.filing_exhibits` being
keyed by type; Orion Digital's and BriaCell's 2021 40-Fs hold only certifications and consents,
their annual report incorporated from earlier 6-Ks, so they stay findings, as the filings say.
`invariants.cover_only` is its twin. The check version stays 95: the owner checks the stored 40-Fs
once (1,335 with the amendments, 2.2 s of reads on hermes, 129 finding rows) and runs
`doc-fetcher-exhibits --form 40-F --cover-only` (121 index requests and about 600 exhibits; at
0.35 MB stored and 0.63 MB of parsed text a 40-F's exhibits, about 0.2 GB); each 40-F that gains
exhibits is re-parsed and re-checked.

211 also has 210's `figures_outside` read 20-Fs (the fourth re-survey): a 20-F laid out as the
annual report with a cross-reference index to the form's items (Stellantis, Unilever, HSBC, ING,
BP, ASML, Ecopetrol) has its items read from the index, its text and every printed figure in no
section, and 095's missing_core_item spares that layout. On hermes 92 stored 20-Fs (31 filers) and
4 20-F/As (3) fire, 18 filed since 2025-06, 30 with no finding of any kind: in each at least 99.9% of
its printed facts (339 or more) lie outside its sections, in every other 20-F with 50 or more at most
3.3% (4,860; reads 3.5 s). The owner's once-over check of 210 takes them in (96 documents more).

### 212_currency_change.sql

A company that changed its reporting currency lost every period before the change, and coverage
said nothing. gold reads one currency per company, the one most of its latest report's amounts are
in (056, `gold.usable_facts`' report and currency CTEs): one series never mixes currencies, and
Tributary never converts. So a company's earlier reports in another currency are left out with their
periods: EDAP TMS filed 20-Fs in euros from 2009 and its first 10-K in dollars on 2026-03-25, and
its figures start at 2024-12-31. `gold.financials_known` keeps the earlier ones as closed versions
(EDAP's 737 euro rows), so as of a past day the history is there. `ops.coverage` had no row:
history_short ran only for 10-K and 10-Q filers and measured a late start against their first
10-K or 10-Q.

`ops.coverage_found` now gives such a company a history_short gap, cause `currency_change`, reason
fixable (the reports are in the SEC's data; gold's rule leaves them out), ranked after trust and
re_registration. A report's own currency is 056's rule, most of its amounts, so a 20-F's
convenience translation of a year into dollars (Toyota's, TSMC's) is no change. The company's
currency is its latest flow's in gold; a change is a report in another currency with revenue, net
income or total assets for a period over 400 days before gold's first flow, quarter or TTM (more
than the comparatives the first report in the new currency restates). Detail: `currency`,
`currency_from`, `earlier_currency`, `earlier_from`, `earlier_reports`; the web words it (company
`coverage.ts`). On hermes (2026-12-03) 43 listed companies: 42 with this cause (Mercer
International's companyfacts_gold and three revenue_tag rows among them) and Nova Minerals under
re_registration; 1,093 coverage rows become 1,132, and the function reads in 54 s inline (201's
39-49 s). Measured first over every company's other-currency facts, the rule found 79; reading
each report's own currency took out the convenience translations (Toyota, TSMC, JD.com, VNET,
America Movil), and counting TTM rows as figures the 20-F filers whose quarters start late.

Keeping each period in the currency it was filed in, never two in one comparison (a TTM, a growth
rate, a derived fiscal Q4 across the change), is a gold rule change and a rebuild of those
companies: the owner's call, with its scope in the write-up.

### 213_re_registrations.sql

A `re_registration` gap tells a reader that a company's figures start at its 8-K12B or 8-K12G3
because its earlier reports are under the registration it succeeded, which isn't linked here
(`re_registrations.csv` links them with evidence). 076 to 212 read one from any 8-K12 the company's
CIKs filed after mid-2009 whose company's first quarter came no earlier than 400 days before it. On
hermes 24 of its 49 rows were not that. In 20 the CIK that moved had filed its own 10-Ks, 10-Qs,
20-Fs or 40-Fs before: HCA, Seagate, TE Connectivity, Willis and OSI, whose figures start with
XBRL; SPACs (DraftKings, PLAYSTUDIOS, Firy, Inflection Point), whose earlier reports are the SPAC's;
Diversified Energy, Nova Minerals and Etoiles, 20-F filers that moved to 10-Ks under the same CIK.
In the rest the figures start years after the move (Obsidian Energy's 2011 move, figures from 2016:
a 40-F filer's quarters). And it missed real ones: a successor's first annual report gives two or
three years of comparatives, more than 400 days, and a 20-F or 40-F filer has no quarters at all,
so Bunge (Bunge Ltd's 8-K12G3, 2023), Restaurant Brands (Burger King Worldwide, 2014), Ovintiv
(Encana, 2020), Hess Midstream, Evergy, LivaNova, Anheuser-Busch InBev and AngloGold Ashanti had
no row.

Now the figures, quarter or TTM (`figs.first_flow`, 212), start between 1,100 days before the move
and 400 days after it (the successor's own first reports and their comparatives), and the CIK
that moved filed no 10-K, 10-Q, 20-F or 40-F before it; `figures_from` is that first flow. On
hermes 49 rows become 47: 24 go, 22 come.

A predecessor that moved without an 8-K12 had no row at all: Texas Pacific Land Trust became Texas
Pacific Land Corp in 2021 with a 25-NSE and a Form 15, STERIS Ltd became STERIS plc in 2019,
Alkermes Inc. became Alkermes plc in 2011; their earlier reports are in silver, under CIKs that are
no company here, and the companies' figures start years later. Cause `predecessor` finds them by
their figures, the evidence `re_registrations.csv` asks for: a registration that is no company
here whose revenue, net income, total assets or equity equal the company's gold figures from its
own reports (10-K, 10-Q, 20-F, 40-F), each read as one filed fact (a derived fiscal Q4 or a bank's
net interest plus noninterest income equals no fact), in its first three years (75% of the periods
both give, at least four), that reported over 400 days
before the company's first figures, stopped within 400 days of the company's own first report and
has filed none for a year (a subsidiary still reporting, Northwest Natural Gas under its holding
company, is no predecessor). Matching on equal values first and probing silver's (cik, metric,
period_end) index for the shared periods keeps it to about 14 s on hermes. 25 listed companies:
Texas Pacific Land, STERIS, DXC (CSC), Viatris (Mylan), Alkermes, Antero Resources, Hillman,
Telesat, Sibanye Stillwater, JBS N.V. (JBS S.A.'s 2025 reorganisation), seven savings banks'
second-step conversions (Kearny, Capitol Federal, Waterstone, Lake Shore, Pathfinder, Ponce, Sound
Financial: the mid-tier holding company files a Form 15 as the new one lists) and eight smaller; a
company with an 8-K12 row keeps that. A first sweep without the stop rules matched 151 pairs, mostly parents and
subsidiaries and SPAC trust balances that coincide. Gold's figures from an 8-K don't count: Kraft
Heinz's 2013-2014 quarters are Kraft Foods Group's statements from its 8-K of 2015-08-10 (214), and
read as figures they matched Kraft Foods Group, which is no predecessor (Heinz is). With both
causes coverage holds 1,155 rows (212: 1,132) and the function reads in 63-73 s (212's 54 s).

ContextLogic Holdings (OTC, so outside coverage) succeeded ContextLogic Inc. by 8-K12G3 on
2025-08-07 with 26 of 30 shared facts equal: it is linked in `re_registrations.csv`. The no-8-K12
predecessors were the owner's to link. On 2026-12-07 the file took 23 of them (24 rows, STERIS a
chain of two), its rule widened to evidence starting "no 8-K12; " and then the figures clause at
this bar. Each was re-measured on hermes that day: this rule's counts again, and the six headline
metrics (revenue, net income, total assets, operating cash flow, equity, cash) that both CIKs give
for a period ending before the move under one tag, unit and period, in any filing, equal where any
value agrees: Gyrodyne's 16 of 19 the lowest share. Over every metric, by unit and period against
the successor's own 10-K/10-Q, NewtekOne (27 of 37), Kearny (125 of 170) and Waterstone (101 of 137)
run lowest: their share counts and EPS were restated at the move, Kearny's weighted shares by 1.3804
and Waterstone's by about 1.097 (second-step conversions' exchange ratios), NewtekOne's by 0.2 (a
1-for-5 reverse split). query_api/notes.py finds no split in the banks' ratios, so EPS for the
periods only the predecessor reported stays on its share basis. Inhibrx Biosciences (a spin-off
after Sanofi bought Inhibrx Inc.: its history includes the business sold) and JBS N.V. (JBS S.A.
reported in another currency, and gold keeps one) stay out as doubtful, so their rows remain.

A link reaches gold only when the company is rebuilt. The companies load stamps its gold and
history at the epoch (076, 086) and the catch-up takes those first, but a paused kind builds
nothing; meanwhile this rule no longer sees the CIK (it is the company's now), so the missing
years read as `history_short` cause `companyfacts_gold` where coverage's late-start test fires (15
of the 23) and otherwise as no gap (Sibanye Stillwater and Telesat among the other 8). While `gold` is paused the owner rebuilds the relinked companies
by hand after the load (company-loader README). The doc crawl plans the linked CIKs' filings in
its window too: 856 for the 23 on 2026-12-07 (253 periodic reports, 592 8-Ks of the crawl's items,
11 results 6-Ks), none stored yet: about 1,900 SEC requests and 0.2 GB with sections, passages and
diffs, at the per-form rates in doc-fetcher's README ("Documents before 2021").

### 214_acquired_statements.sql

198 (2) reads an 8-K as another company's statements when its total assets for a day lie more than
5% outside every value the company's own reports (10-K, 10-Q, 20-F, 40-F) give that very day, and
then leaves out its figures for the days those reports give. Two gaps, found on hermes on
2026-12-03 by matching gold's 8-K figures against other registrants' own reports:

- A 52-53-week year ends on another day than the company's own. Kraft Heinz's 8-K of 2015-08-10
  (0001637459-15-000025) carries Kraft Foods Group's statements: total assets 22,947M at
  2014-12-27 beside Kraft Heinz's own 36,535M at 2014-12-28. No day is the same, so gold read Kraft
  Foods' quarters as Kraft Heinz's history: revenue 4,513M to 4,362M a quarter from 2013 to Q1
  2014, then Heinz's 2,729M. (213's predecessor match then read Kraft Foods Group as Kraft Heinz's
  predecessor; 213 reads only the company's own reports' figures.)
- The 8-K's other days stay. Six Flags' 8-K of 2024 (0001999001-24-000014) carries Former Six
  Flags' statements; 198 left out its figures for the company's own days, and its quarters to
  2023-04-02 and 2023-07-02 (revenue 443.7M) sat beside Cedar Fair's to 2023-03-26 and 2023-06-25.

Of gold's 6,079 quarterly rows from 480 8-Ks at 366 companies, 15 8-Ks lie outside the own reports'
total assets within 7 days of some day and agree within 7 days of none (Kraft Foods', American
Water's, Rowan's, Greenbrook's, Peak Bio's, Colonial's statements). After 198, which the owner's
rebuild applies, 92 rows of theirs remain: Kraft Heinz 58, Six Flags 20, SurgePays 14 (one of the
two businesses it bought in 2015: total assets 319,996 at 2014-12-31 beside its own 1,463,313).
`gold.best_facts` now reads none of such an 8-K's figures, whatever the day. 53 8-Ks that lie
outside on one day and agree on another keep 198's rule: a drop-down's recast (Enterprise Products,
MPLX, Clearway), a reverse merger's or de-SPAC's history (Summit Therapeutics, SoundHound, Energy
Vault), the company's own. The comparison is a window over each company's total assets ordered by
day (`RANGE` 7 days each side): 3.7 s for 8 companies inline on hermes, 209's body 3.8-4.2 s.

Not caught: Amcor's 8-K of Berry Global's statements (0001104659-25-041417). The two companies'
total assets lie within 1% (Berry 16,587M at 2023-09-30, Amcor 16,683M), so no total-assets rule
tells them apart, and gold reads Berry's balance sheet for 2023-09-30 (filed after Amcor's 10-Q) and
2024-09-28: 18 rows. Telling them apart takes the acquiree's own reports, equal values filed by
another registrant, a lookup silver has no index for (an index on its 32.8 million facts: the
owner's call).

Rules version 214, in the one rebuild the owner starts for 172 to 214. Backout:
`db/backout/acquired_statements_214.sql`. Test: `tests/golden/test_acquired_statements.py` (Kraft
Heinz's, Six Flags' and Energy Vault's stored companyfacts).

### 215_shells.sql

Four ways gold read a figure the company's own reports contradict, found on hermes on 2026-12-03
(the fourth re-survey) and measured against that day's gold:

- **A shell's balance sheet.** A newly formed registrant files its own balance sheet before the
  business is combined into it: an IPO's holding company (Jersey Mike's Subs Inc.'s $1, HMH's $10),
  a conversion's new corporation (Calumet, Inc.'s $100 at 2024-06-30 beside the partnership's
  2,731.6M), a SPAC before its IPO, a reverse merger's shell. Gold read it as the business's, and
  198 (1) made it worse: it ranks equity from a filing without a balance sheet that day after a
  balance sheet's, and the shell's is one, so 214 served HMH's equity at 2026-03-31 as 10 (709.9M
  today), Calumet's at 2024-06-30 as 100 (-566.4M) and Opendoor's at 2019-12-31 as its SPAC's
  -21,631 (-733M). A filing's total assets for a day under a thousandth of the company's own
  reports' (10-K, 10-Q, 20-F, 40-F) within 7 days of the day, or of theirs both within 200 days
  before and within 200 days after, now mark the day a shell's, and none of the filing's figures for
  it is read; when the day is the filing's own latest balance sheet, none of its figures is. Two
  figures 900-1,100 or 900,000-1,100,000 times apart are one in two scales, and a filing with any
  day's total assets a thousandth or a millionth of another filing's (within 0.5%) is a scale
  question, never a shell: Golden Sun's 2025 6-K (12,349,215 at 2024-03-31, the right scale) sits
  beside its own earlier 6-K and 20-F at 1,000 times. Without that exemption the slips of Soluna
  (2014) and Vivani (2015) filings, wholly in thousands, read as shells too. Across silver: 460
  filings at 201 companies, 251 of them a shell's own report; 4,712 rows of gold at 190 companies
  (1,641 at listed companies, 362 for days since 2025). A day no other filing gives is a gap
  (Calumet's 2024-06-30 total assets). Cipher's first balance sheet ($173,087 beside its SPAC's
  trust of 171.6M, 991 times) stays: the band reads it as one figure in two scales, and it is the
  business's own.

  Not caught: a SPAC's balance sheets after its IPO hold its trust (Opendoor's 415M at 2020-06-30),
  and no size tells them from the business's. The registrant's 8-K with item 5.06 ("change in shell
  company status") dates the combination, but leaving out every report filed before it is a
  product decision, not a rule: 658 companies filed one, 478 have gold rows from earlier reports
  (84,513 rows from 4,923 reports, 644 of them with revenue, often an old operating history the
  registrant keeps as its own). The owner's call (finding 109).
- **A year under a quarter's dates.** An annual report's quarterly data tagged with the wrong
  context: LabCorp's 10-K of 2016 gives 2014's revenue (6,011.6M) as Q1 2014's (its 10-Q:
  1,430.7M), its 10-K of 2017 2014's net income (511.2M) as Q1's (113.1M); Henry Schein's Q3 2019
  revenue 9,985.8M (2,508.8M), AMD's Q1 2017 net income -33M (-73M). A 10-K's, 20-F's or 40-F's
  figure of a flow or EPS for a quarter inside a year that some report gives the tag, unit and value,
  not ending on the year's last day, ranks after the tag's other filings (172 (2)'s flag) unless a
  10-Q gives the quarter the same value: EPS rounded to the cent often equals the year's (Titan's
  restated Q2 2018 EPS of 0.06, its year's too). 50 rows of gold, 38 of which another filing gives
  another value; 227 that equal a year and a 10-Q stay.
- **A part of revenue tagged as the whole.** GE's 10-K of 2017 gives GE Capital's revenues under
  Revenues for each quarter of 2015 (2,585M for Q4) beside sales of goods and services under
  SalesRevenueNet (30,614M); AAR's Q3 FY2020 9.8M. A whole revenue tag's figure (Revenues,
  SalesRevenueNet, the contract tags, Revenue, RevenueFromContractsWithCustomers,
  RegulatedAndUnregulatedOperatingRevenue) under a fifth of another's for the period in the same
  filing ranks after the tag's other filings and, where none gives the period, after the period's
  other tags (064's group): 107 rows at 20 companies. At a financial company (SIC 60-67) one under a
  fifth of the filing's net interest income for the period is fee income and isn't read:
  FVCBankcorp's 458K beside 17,404K (15 rows), Banner's (1). FVCB tags no noninterest income after
  2022, so its revenue is then a gap, not its fees. A quarter's own small revenue has no larger
  whole beside it and stays: Accel's Q2 2020 379K (its gaming halls closed), Clean Energy's Q2 2021
  480K (after an 83M warrant charge), Northern Oil and Gas's Q1 2026 5.0M (derivative losses).
  Regulated and investment-banking revenue tags stay unmapped: 080's bar measured on hermes (Moelis'
  InvestmentBankingRevenue is a part in 1,055 of 1,057 periods; RegulatedOperatingRevenue equal in
  197, a part in 318, above in 32).
- **A figure dated after its filing.** A filer's typo (Bravo Multinational's 10-Q filed 2023-07-28
  dates its balance sheet 2023-07-30) or the release reader's (BrasilAgro's release of 2020-05-07
  read as Jul-Sep 2020; 216 corrects the reader): 11 rows at 3 companies. No figure for a period
  ending after its filing's day is read. `gold.usable_facts` drops over 7 days and the check named
  only those, so 1-7 days were read unreported; 203's `period_after_filing` rule now names any day
  after: 20 silver facts at 9 companies on hermes, each a later event's figure (Lockheed's July
  buybacks in its 10-Q of 2010-07-29, Associated Banc-Corp's notes payable on Aug 15 in one of Aug
  8) or a misdated period.

Inline on hermes for 8 companies (Apple, JPMorgan, GE, LabCorp, HMH, FVCBankcorp, Kraft Heinz, Six
Flags): 4.6-4.7 s, 214's body 3.6 s, about 17 minutes more over the rebuild's 8,136 companies. For
Apple, NVIDIA, JPMorgan, Microsoft and Southwest Gas the output equals 214's; Banner loses its fee
lines. Rules version 215, in the one rebuild the owner starts for 172 to 215. Backout:
`db/backout/shells_215.sql`. Test: `tests/golden/test_shells.py` (stored companyfacts of HMH,
Calumet and its partnership, Opendoor, Golden Sun, LabCorp, Titan, GE, FVCBankcorp and Bravo).

### 216_release_dates.sql

The release reader (releases.py rule 3, migration 165) reads a 6-K as of its period of report, the
index page's "Period of Report". 164 stored 6-Ks at 35 filers give one after their filing date, 1
to 3,628 days later (Santander Brasil's of 2018-07-25 says 2028-06-30), and 107 were read as of a
day that hadn't come. Most then read nothing; BrasilAgro's labelled a quarter that hadn't ended: its
release of 2020-05-07 reports "3Q20" of a June year (Jan-Mar 2020, its balance sheet's column says
03/31/2020), read as calendar Jul-Sep 2020 (revenue 119.9M BRL, net income 24.6M). 11 figures of
4 releases, gold's quarters to 2018-12-31 and 2020-09-30 among them, which 215 (4) keeps out of
gold meanwhile (a figure for a period ending after its filing).

A release can't report a period that hasn't ended, so a period of report after the filing date
reads as the filing date (`releases.reading_day`), and rule 3's 135-day look-back finds the quarter
the tables state. Re-read locally from the 164's stored tables, exported from hermes: 152 read as
before, 12 change. BrasilAgro's 4 move to their own quarters and gain their balance sheets; 8 that
read nothing gain 20 figures: Azul's and Telefonica Brasil's Q4 2017, Cresud's and IRSA's 2015
balance sheets (both jump in October 2015, when they began to consolidate IDBD), BrasilAgro's
2017-12-31, and two misreads gold's checks keep out: Pampa's note on foreign-currency assets
("Total 12.30.2021", one day from the 20-F's year end, where gold reads no release) and Santander
Brasil's derivatives total (no scale named, far from its 20-F's size).

The reader is `releases-2`. Every other `releases-1` read is relabelled: both readers read the same
tables to the same figures when the period of report is no later than the filing date, so the
catch-up kind `releases` re-reads only the 164 (about 10 seconds: on 2026-11-26 it read 16,182 in
949 s of four hourly runs). It ships paused for the owner. Tests: `services/parser/tests/test_releases.py` and
`test_releases_db.py` (BrasilAgro's release as stored, `fixtures/releases`).

### 217_industry_revenue.sql

Nine companies' revenue was never read: each tags its whole revenue, its income statement's top
line, only under a tag gold doesn't map.

- ONE Gas prints "Total revenues" (Q3 2026: 391,313 thousand) and tags them
  RegulatedOperatingRevenue since 2018, equal to its 10-Ks' Revenues (which it gave for the years
  2016-2022 only: gold has those seven years and no quarter), and RegulatedOperatingRevenueGas for
  2012-2017, when gas sales were the whole (equal to Revenues for 2016 and 2017; since 2018 the gas
  line, about 99% of the total).
- Moelis prints "Revenues" (Q3 2026: 425,577 thousand) and tags them only InvestmentBankingRevenue,
  2012 to 2026.
- Werewolf Therapeutics (collaboration revenue), Aprea (grant revenue, under
  RevenueNotFromContractWithCustomer), and five 20-F filers: Volaris (transport services, the total
  of its passenger, non-passenger and cargo lines), StoneCo (RevenueAndOperatingIncome, "total
  revenue and income"), Nyxoah (sales of goods), Vinci Compass (services) and Telefonica Brasil
  (telecommunication services). Each was checked against the lines under it (Nyxoah's and
  Telefonica Brasil's less cost of sales are their gross profit).

They came from two sweeps on hermes (2026-12-03). The statement reader's revenue lines against
gold found 23 companies with none in gold: these two, 14 pre-revenue and 7 BDCs and mortgage
REITs (investment income, no revenue in gold). The printed facts of the latest 10-K, 10-Q, 20-F or
40-F of every listed company with figures and no revenue in gold found 29 printing a revenue line
under a tag gold doesn't read: Moelis, the seven above, and 21 that wait on the owner with
`ops.coverage` rows (218): Novartis and Sanofi (net sales plus other revenues, a sum
`silver.metric_sums` can't scope to a company), 12 IFRS banks (no bank revenue sum in IFRS tags),
Telkom Indonesia (the telecommunication tag is Telefonica Brasil's: a tag is keyed once), Abivax
and Oculis (income with grants), Samfine, BW LPG (its total is its own tag), Safe Bulkers and
Immatics (own tags only).

080's bar keeps every one of the tags out of the general mapping, measured on the latest annual
reports' printed facts against a mapped total of the same period (equal / a part / above):
InvestmentBankingRevenue 0 / 1,055 / 2 (2012-2026 documents), RegulatedOperatingRevenue 197 / 318
/ 32, collaboration revenue 1 / 19 / 0, RevenueNotFromContractWithCustomer 7 / 260 / 9, transport
services 0 / 5 / 0, RevenueAndOperatingIncome 20 / 22 / 41, sales of goods 25 / 86 / 10, services
8 / 101 / 0, telecommunication services 0 / 12 / 0. So each is mapped for its company only, through
`silver.metric_tags.company_id` as 084's net sales rows are, after every other revenue tag (ONE
Gas's total before its gas line).

A tag mapped for one company was read only from the company's stored filings' own XBRL
(facts-fetcher-filings' extras, 073), never from companyfacts: `silver.refresh_financial_facts`
took `company_id IS NULL` rows alone (063), and the five 20-F filers have no stored XBRL filings.
217 reads each from its own company's companyfacts too, unless the tag is mapped for every company
(Walmart's net sales are its revenue tag's facts, 084: silver keeps a fact once). No other
company-scoped row on hermes is in companyfacts (NVIDIA's own-taxonomy capex tag, the member
picks), so only these nine companies' silver changes: 735 facts (about 330 KB). Rules version 217:
the catch-up re-projects the stored companyfacts, in the one rebuild the owner starts for 172 to
217. Before it, a company takes 217 when its own refresh runs: a new companyfacts payload, or
facts-fetcher-filings' extras, which read the four US filers' 107 stored 10-K and 10-Qs (they have
their own tags now) and rebuild those four companies' gold in its next daily run. Backout
`industry_revenue_217.sql` (063's function, the rows and their facts deleted). Test:
`tests/golden/test_industry_revenue.py` (nine companies' stored companyfacts; `trim_facts.py` now
keeps mapped ifrs-full tags too).

### 218_revenue_coverage.sql

The `metric_missing` gap (076) needs four quarters of a metric before it goes quiet, so a company
whose revenue gold never read, or read only as years, never had one, though its reports print the
revenue every period: ONE Gas (years to 2022, no quarter), Moelis, the IFRS banks. 218 adds a
branch to `ops.coverage_found`: revenue gold never read, or not for over 400 days before the
company's latest figures, with under four quarters of it, at a company with net income in gold.
When the latest 10-K, 10-Q, 20-F or 40-F the parser has read (its `silver.printed_facts`) prints a
positive amount for a quarter to a year ending after gold's last revenue:

- under an industry or IFRS revenue line gold maps for no company, the cause is `revenue_tag`: the
  industry totals 080 measured and left unmapped (regulated, collaboration and grant revenue,
  royalties, ...; not lease income, a REIT's part), IFRS sales of goods, services, telecommunication
  and transport services and "revenue and operating income", investment banking revenue at SIC 62,
  and an IFRS bank's interest income at SIC 60 (the top of its income statement). Each fails 080's
  bar as the general mapping (217 measured them) and is read only where 217 maps it for a company;
- under only the company's own revenue tag (`sb:NetRevenues`), `own_tag`.

Both are `fixable`. The detail adds the printed names (`concepts`) and the report (`accession_no`),
never values. A report that also prints a line gold reads at every company has a gap of another
cause and no row, as before (Antelope Enterprise: its 20-F is a nine-month transition period). The
gap merges with 076's: one `metric_missing` row a company, revenue among its metrics, the cause
after `trust`, `gold_dropped` and `partners_capital`.

On hermes (2026-12-03, the body run as a query): 39 new rows and the other 1,155 unchanged.
`revenue_tag` 35: 18 IFRS banks' interest income (BBVA, HSBC, UBS, SMFG, KB Financial, Bradesco,
...), Novartis and Sanofi (sales of goods: their revenue adds other revenues), Telkom and
Telefonica Brasil, Volaris and BW LPG, StoneCo, argenx, Oculis, Abivax, Vinci Compass, Nyxoah,
Samfine, Aprea, Werewolf, ONE Gas, Moelis. `own_tag` 4: Aegon, Safe Bulkers, EuroDry, Immatics. 29
never read, 10 not since 2010-2023. 217's nine companies' rows close once their gold is rebuilt; the
other 30 wait on the owner. The other 619 companies the branch looks at print neither (blank checks,
BDCs and holding companies, pre-revenue biotechs); 5 print a line gold reads, for a comparative year
only. The function reads in 68-88 s (213's 76 s the same hour). Backout `coverage_218.sql`; test
`services/facts-fetcher/tests/test_coverage_db.py::test_revenue_under_a_name_gold_does_not_read`.

### 219_filing_role.sql

EDGAR lists a Schedule 13G, a Form 4 or a 425 under each company it names: the filer ("Filed by",
"Reporting") and the company the filing is about ("Subject", "Issuer"). The filing index
(`query_api/store.py` `filing_index`) keeps one row per accession and broke the tie on the lowest
CIK, so with both companies in scope (the catalog-wide index, or a list naming both) BlackRock's 13G
on Navient Holdings was listed as BlackRock's, Blackstone's Form 4 on Medline as Blackstone's,
GameStop's 425 on eBay as GameStop's. The live feed gives each row's role (`bronze.filings` payload
`role`); `silver.filings` had no column for it. 219 appends `role` to the view (170's body
otherwise) and the index prefers the Issuer or Subject row, then the old order. Measured on hermes
(2026-12-03, read-only): of November 2026's accessions with two or more company rows, 569 change
company (SCHEDULE 13G 258, 13G/A 175, 425 61, Form 4 32, 13D/A 28, F-6EF 6, 13D 3, DFAN14A 3, Form
3 2, F-6 POS 1), each from the filer to the company the filing is about; 10-Ks, 10-Qs and 8-Ks
(each co-registrant a Filer) none. Daily-index rows (role `Unknown`) and rows only the submissions
data has (NULL) keep the old pick: neither source names the subject.

### 220_facts_behind.sql

The `companyfacts_behind` data note ("Newer filings aren't in the figures yet: EDGAR has a 10-Q
... that the SEC's XBRL data (companyfacts) doesn't include yet") and `ops.companyfacts_lag` (the
`CompanyFactsBehindEdgar` alert's view) count a 10-K or 10-Q as behind when it is newer than the
company's latest figures and has no fact in silver. silver keeps only mapped tags' facts, so a
filing whose XBRL holds none (a commodity fund's, a BDC's) stayed "behind" for the note's 120
days while companyfacts carries it: United States Commodity Index Funds Trust's 10-Q of
2026-08-07 (TrusteeFees and one more tag) read "waiting 119 days". facts-fetcher-filings reads a
filing companyfacts lacks from its own XBRL after 3 days and records it in `bronze.filing_facts`
(here with no fact). 220 adds `silver.filings_read_from_xbrl` (accession numbers, granted to
query_api, which reads no bronze table) and leaves those filings out of both. Measured on hermes
(2026-12-04, read-only): 37 filings at 32 companies had the note; of the 9 older than 3 days, 8
were read so (United States Commodity Index Funds Trust, MAN AHL Diversified I, Equus Total Return,
VS Trust); the ninth (Mount Logan's 10-Q) has no inline XBRL. The view's 22 rows (tracked
companies) are unchanged, compared column by column with EXCEPT ALL both ways (0 and 0).

### 221_q4_basis.sql

Two ways gold's quarters came out of a year on another basis, found on hermes on 2026-12-04 (the
fifth re-survey) and measured with the new bodies inline beside 215's and 172's:

- **A fiscal Q4 from a year changed after its nine months.** Gold derives a fiscal Q4 as the year
  less the nine months. 172 put the nine months on the year's basis where a later filing recast
  them. Where a later filing changed the year instead (a later annual report's comparative on a
  new presentation, a restatement, an 8-K recast) and no filing recast the nine months, Q4 absorbed
  the whole change: Becton Dickinson's FY2024 revenue is 20,178M in its FY2024 and FY2025 10-Ks and
  16,820M in its FY2026 10-K, the nine months 14,741M in two 10-Qs, so Q4 read 2,079M (its release:
  5,437M); Ball's Q4 2022 revenue read 1,571M (3,548M), Dover's 1,475M (2,139M), AIG's Q4 2009 net
  income -6,286M (-8,873M), Cresud's (IAS 29, each later 20-F restating in later pesos) three times
  its own. `gold.best_facts` now carries, where a later filing changed the period's figure, a
  year-to-date figure's `original_value` (as first filed) and a year's `year_versions` (each
  version with the first day any of the metric's tags gave its value: a figure re-tagged is the same
  figure). `gold.quarterly_rows` derives Q4, where the nine months never changed, from the year as
  filed by the last day a periodic report gave the nine months, or, when none was by then, as its
  first annual report gave it, and cites that year's own report. So a 10-K/A whose year a later
  10-Q's nine months confirm stands (Sports Entertainment Gaming's 2021 revenue: the 10-K/A of
  2023-05-10, the nine months filed on 2023-05-24), and one they were given after doesn't win over
  what they were given beside (its 2020 net income: -2,548,083 on the 10-K/A's year, not -5,194,199
  on its 2021 10-K's). Nine months a filing changed keep 172's rule. A year filed as zero or as
  the latest figure with the other sign is no basis (one of the filings slipped), nor one that
  leaves a quarter that can't be negative negative where the latest year doesn't (Omnicom's 2008
  capex: -212.2M in its 10-K of 2010, 212.2M in its 10-K/A; FormFactor's 2010 D&A).

  On 400 random companies: 1,762 quarters change at 213 (832 by over 10%, at 184; 290 of revenue,
  net income or operating income at 121; 443 since 2021), 97 appear at 44 (a negative quarter
  left out before), one goes (a gross margin outside the company's usual band once its other
  quarters moved), and 187 companies are unchanged. Of the changed quarters checked against the
  companies' own Q4 earnings releases (their 8-Ks' EX-99), 19 had a release printing one of the
  two figures, all 19 the new one.

  The year itself stays the latest filing's figure, and so does the TTM at its end (below).
- **The TTM at a fiscal year end, the year as stated.** 172 let the stated year replace a TTM sum
  at a year end its quarters miss by more than 1% only where a quarter was filed after the year; a
  year restated after its quarters went into Q4 and so into the sum. With Q4 on the nine months'
  basis such a sum stays the year as first filed: CrowdStrike's FY2025 net income would read
  -19,271,000 (its FY2026 10-K revised it to -15,241,000; the quarters unrevised, "not individually
  material to any quarterly period"), Becton Dickinson's FY2024 revenue 20,178M (16,820M).
  `gold.derived_rows` now takes the stated year whichever was filed later: the year
  `gold.best_facts` believes. The quarters stay as filed, and `ops.check_financials`' `annual_sum`
  names the difference as `info`, `restated: year` (072's rule, unchanged).

  On the same 400 companies 1,589 TTMs at year ends change at 234 (786 by over 10%) against the
  new quarters with 172's rule: 677 at 176 back to production's figure (the restated years the new
  Q4 took out of the sum), 816 at 190 from a sum production serves to the year as the latest report
  states it (a Q4 an annual report gave, or quarters a later filing gave anew, kept the sum off it:
  KVH's 2013 net income is its three 10-Ks' 4,533,000, not -1,282,000 with three quarters its 10-K
  of 2016 gives under 2013's dates; XPO's 2016 69.0M, not 71.3M; Mueller Water's FY2010 operating
  income 69.7M as its FY2012 10-K restated it for a sold business, not the first 4.0M), 95 at 54 to
  a figure production gives neither. The reference set compares the latest 10-K's printed years,
  which is this rule.

  Refined after CI (2026-12-04; its Becton Dickinson pin and interleaved-calendars test failed): a
  year that can't hold its quarters is a part (029's metrics, Clover Health's revenue tag) only
  where it couldn't as first filed either, so a year a later filing recast down is the year as
  stated for those metrics as for the others (Becton Dickinson's FY2024 revenue 16,820M; XPO's
  2019 capex 379M after GXO's spin-off, 601M first); and a sum is held against the year of its own
  start (the start nearest the sum's), not one year per end, so a later 10-K's year on another
  calendar isn't the series' year. Against the body first written this changes 440 year-end TTMs
  at 117 of the 400: of the 429 traced to their facts 414 are the year as its latest filing gives
  it (11 by an 8-K recast, Hilton's 2014 after its spin-offs; 167 back to production's figure; 35
  where none was given), and 15 at five companies stay the quarters' sum where a later 10-K gave
  the year a start a day off (Edison International's and Transocean's 2010, as first filed).
- **A year in thousands under a quarter's dates.** Spectral Capital's S-1 and S-1/A of 2026 give
  Oct-Dec 2025 revenue of 21,839,868,000, its 2025 10-K's year (21,839,868) times 1,000, and every
  figure of that quarter and of Oct-Dec 2024 the same way; gold read them (TTM revenue 22.7B, 250th
  by revenue in the screener). A filing that isn't an annual report giving a flow for a quarter
  ending on a year's last day at 1,000 or 1,000,000 times the figure the company's annual reports
  give the tag and unit for that year now gives none of its figures for that quarter (its EPS and
  share counts equal the year's). Across silver: the 26 facts of those two filings, at no other
  company. Annual reports' own quarters at 1,000 times a year are share counts (3 companies) and
  stay.

Inline on hermes for 8 companies (Apple, JPMorgan, GE, LabCorp, HMH, FVCBankcorp, Kraft Heinz, Six
Flags): quarterly_rows with its best_facts 5.4-5.5 s against 5.0-5.1 s for 172's and 215's
bodies, about 7 minutes more over the rebuild's 8,136 companies. Rules version 221, in the one
rebuild the owner starts for 172 to 221. Backout: `db/backout/q4_basis_221.sql` (215's, 172's and
176's bodies). Tests: `tests/golden/test_q4_basis.py` (stored companyfacts of Becton Dickinson,
Sports Entertainment Gaming, FormFactor and Spectral Capital); `test_point_in_time.py`
(CrowdStrike's FY2025 net income as filed, then as revised, its Q4 unchanged).

### 222_scale_pairs.sql

One figure a filing gives in two scales, found on hermes on 2026-12-04 (the fifth re-survey) and
measured with the new body inline beside 221's. A filing that tags a money line under two tags, one
1,000 or 1,000,000 times the other (the filer's scale slip on one of them), gave gold whichever tag
ranks first: First Northern Community Bancorp's 10-K of 2026 gives D&A as 1,057,000,000 for 2024
and 996,000,000 for 2025 under `DepreciationDepletionAndAmortization` beside 1,057,000 and 996,000
under `DepreciationAmortizationAndAccretionNet`, and gold served the bank's Q4 2025 D&A as 995.2M;
InspireMD's 10-Ks give D&A of 476,000,000 for 2025 beside depreciation of 476,000 (nine months:
333,000); Origin Investment Corp I's 10-Qs give cash of 834,106,000 beside 834,106 on total assets
of 72.6M. `ops.check_financials` names each pair (`tag_disagreement`, rule scale, a warning) and
064 resolves revenue's in `best_facts`; nothing resolved the others.

`gold.best_facts` now leaves out the slip of such a pair (two tags of a money metric but revenue,
one filing and period, within 0.5% of 1,000 or 1,000,000 times), chosen by the first vote that
decides:

1. For a part of the balance sheet (cash, receivables, inventory, current assets, loans; payables,
   contract liabilities, deposits, current liabilities, debt), the one above every total assets (a
   liability: total liabilities or assets) the company gives within 200 days while the other isn't.
   Within 200 days, not on the day alone: a filing in thousands tagged as dollars gives its own
   total in the same scale.
2. The one fewer of the company's facts give, counted across every filing, tag and metric (the
   year again in a later report, the quarter in a 10-Q, cash again as cash and restricted cash):
   Nordicus Partners' 2019 filings, in thousands tagged as dollars, give March 2019 cash as 172 four
   times; its later filings give 172,000 nine times, six of them as cash and restricted cash.
3. For a flow that can't be negative, the one its shorter periods from the same start all disagree
   with (all under the two's geometric mean, or all over): InspireMD's 2025 D&A.
4. The tag the same filing slipped that way in another period: First Northern's 2025, by its 2024.

Neither where no vote decides; the check still names every pair. Share counts stay 176's (a filer
in thousands on one tag in every filing outvotes the units), revenue 064's.

Measured on hermes (2026-12-04, read-only, the body inline beside 221's): the check names 589
such pairs at 217 companies. With this body gold serves 77 figures differently at 27 of them (19
balance-sheet days, 11 years, 45 quarters changed; Universal Display's Q4 2021 dividends of
9,431,000 gained; RenovoRx's Q4 2025 D&A of 0 left out), each checked against the company's other
filings, totals or printed line; at 60 other companies sampled, one: Keysight's contract
liabilities of April and July 2019 (483 and 501 for 483M and 501M). CERO Therapeutics' June 2026
cash goes back to its own cash and equivalents (862,756): 177's part rule had ranked it after the
restricted total because the filing's `Cash` slipped to 937,512,000,000. A quarter a filing gives
under the slipped tag alone has no pair and stays (RenovoRx's Q2 and Q3 2025 D&A of 1,000,000;
its 10-K's note gives "$2,000 of depreciation" for the year, tagged as 2,000,000, and its cash flow
statement, in thousands, prints "Depreciation 2"): the check names the 10-Q's half-year pair.

`gold.quarterly_rows` with this `best_facts` for 8 companies, inline on hermes: 5.9 s against
5.2-5.3 s with 221's (about 11 minutes more for the rebuild). Rules version 222, in the owner's one
rebuild for 172 to 222. Backout: `db/backout/scale_pairs_222.sql` (221's body). Test:
`tests/golden/test_scale_pairs.py` (stored companyfacts of First Northern, InspireMD, Origin
Investment Corp I and Nordicus Partners).

### 223_fiscal_year_changed.sql

gold.financials (014) names every period's `fiscal_year` and `fiscal_quarter` from one year end,
the company's latest annual report's (175). After a company changes its year end, the years
before the change are cut at the new end: the web's annual table shows L3Harris' "FY2016" as the
four quarters to 2016-12-30 (5,952M) while Harris' 10-K for its fiscal year ended 2016-07-01
reports 7,467M (Harris' years ended on the Friday nearest June 30 until its 10-KT for
2019-06-29 to 2020-01-03). Relabelling history is the owner's call (a transition period makes
two "FY2019 Q4"s), so 223 changes no label: `gold.fiscal_year_changes(company ids)` finds the
changes and the Query API's `fiscal_year_changed` data note tells the reader.

**The rule** (the migration's header has it in full). Annual reports (10-K, 10-K405, 10-KT, 20-F,
40-F; one per period end, every CIK of the lineage; none filed within 14 days of its period end,
as 175) form runs, each report within 7 days of an anniversary of the one before (175's test, so
52/53-week years stay in one run). A change is the step from one run to the next. Left out:

- a one-off: a report off the year end of the reports either side, which share one, none of them a
  10-KT. A mis-dated period of report: Unum's 10-K "for" 2010-11-19, Robert Half's 2012-12-13,
  Ameren's 2011-11-23, Micron's 2008-10-08 and 2000-07-31, Encompass Health's 2010-01-20; 33
  changes on hermes. Never across a 10-KT (InspireMD's real changes stay);
- a 10-KT the next report isn't a year after: it was the transition between two ends, not an end
  of its own (Concrete Pumping's 10-KT to 2018-12-05, between its SPAC's December and its October
  years, was two changes and is one; two companies whose first annual report was such a 10-KT
  have none);
- a change today's labels already name right: the old end's last year end is a fiscal Q4 of the
  same year under today's end (Goldman Sachs' and Morgan Stanley's November years: 22 changes);
- a change gold holds no quarter of the old years of (under the caller's RLS): 130;
- a shell's years: an 8-K or 8-K/A with item 5.06 (change in shell company status) filed after the
  old end's last report and by the new end's first (77 changes). A reverse merger or de-SPAC files
  the business's own history on the new end; the shell's years before it aren't the company's
  (22nd Century's 2010 quarters are its Decembers; MARA's October years were the shell's).

Each row names the old end (its run's first and last report and their count), the new end's first
report, the transition report (the 10-KT, else the 10-QT, ending after the old end and by the new
end's first report), how many gold quarter ends fall in the old years, and the last of them the
labels make a fiscal Q4 with revenue or net income in it, with the year the label gives it (the
reader's example). The OFFSET 0 in each LATERAL keeps the CIK a parameter into both branches of
silver.filings (cik indexes); pulled up into a join the plan read every company's 10-Ks or 8-Ks
by form (L3Harris: its reports 635 ms, its shell check 146 ms; fenced, the whole function 6 ms).

**Measured on hermes** (2026-12-04, read-only; hermes runs 169, so the measurement computes 175's
year end as 175 will set it and inlines 175's 7-day test): 248 changes at 233 of the 6,668
companies with gold quarters (8,142 companies), in about 15 s; one company under 10 ms. 122 first
reports on the new end are a 10-KT; 143 changes have a transition report (123 a 10-KT, 20 a
10-QT); of the 105 without, 33 are foreign filers' (20-F and 40-F have no transition form), 66 have
an 8-K with item 5.03 (amendments to articles or bylaws; change in fiscal year) between, and the 6
left were each read: real changes, three across years without filings (Atrinsic/Protagenic
2011-2013, United KSK 2014-2020, Techlott 2020-2021). 159 changes have an example year; 30 old runs
are a single report. Checked against EDGAR's filings: L3Harris
(June to January, 10-KT 0000202058-20-000011; its 2020 10-K says "Through fiscal 2019, our fiscal
years ended on the Friday nearest June 30"), ADM (June to December, 10-KT 0000007084-13-000014),
H&R Block (April to June, 10-QT 0001838862-21-000036; its 10-K for 2022 recasts the "Two months
ended June 30, 2021 (Transition Period)"), Greif (October to September, 10-KT
0001628280-25-053146, "the transition period from November 1, 2024 to September 30, 2025"),
Jefferies (December to November, 10-KT 0000096223-19-000009, "the eleven month transition
period"), VF (December to March, 10-QT 0000103379-18-000006), Oshkosh (September to December,
10-QT 0000950123-22-000535), Best Buy (around Mar 3 to around Feb 2, 10-KT 0000764478-13-000014),
Take-Two (October to March, 10-KT 0001047469-10-010503), Deckers (December to March, 10-QT
0000910521-14-000013). A false one found: Antelope Enterprise's 20-F "for" 2009-11-20, filed 18
days later (a shell company report after its SPAC merger, which 175's 14 days don't catch), reads
as November years to 2009 (one quarter before). Foreign filers' transition 20-Fs are runs of one
report (Grown Rogue's to 2018-11-15 reads as a year end of its own).

Served years the note doesn't cover: of the last 10 fiscal Q4s per company under 175's year ends
(36,746), 1,314 at 969 companies lie more than 7 days from every annual report filed; 371 at 96
companies are in a noted change's old years, 37 elsewhere at noted companies, 787 before the
company's first annual report on file, 4 after its last, and 115 at 84 companies between annual
reports. Those 84 (classified with the body before the 10-KT rule, 251 changes; a company can be
in two): a shell's change (25), a one-off (6), labels right (2), or no change at all: no annual
report for that year (34 filed none, 10 only an NT 10-K, a late one or an amendment; 8 gave the
filing date as the period of report, which 175's 14 days drop).

Read time only: no stored rows, no rules version, no catch-up. The Query API reads it for one
company's notes (`Store.fiscal_year_changes`, `[]` before 223); the web words it
(`company/notes.ts`). Tests: services/query-api/tests/test_fiscal_year_changes_db.py (made-up
filings on L3Harris' report dates, and each rule), test_notes_api.py (rows recorded on hermes).

### 224_wrong_scale.sql

A report in the wrong scale, found on hermes on 2026-12-04 (the sixth re-survey) and measured with
the new body inline beside 222's. Some reports tag every money figure a thousand times too large or
too small: Dyadic's 10-Q for Q1 2022 gives total assets of 18,530,241,000 (its other reports: 21.3M
at the year end before, 17.2M after) and its Q1 2021 comparatives the same way, so gold's Q1 2021
operating cash flow read -1,906,513,000 and its derived Q2 2021 1,902M; Great Southern Bancorp's
10-Q for Q3 2020 gives total assets of 5,443,010 for a $5.4B bank (thousands tagged as dollars), and
its 2019 comparatives replaced the 2019 10-Q's (Q4 2019 revenue read 211,190,288 for 52,637,000);
BankUnited's March 2012 and Groupon's 2011 10-K the same way, StoneX's of December 2018 in millions.
222 resolves one figure in two scales inside one filing; a report whose figures all slipped has no
second tag, only other reports. `ops.check_financials` named the quarters (`restatement` as info,
`statement_mismatch` rule scale) and gold served them.

`gold.best_facts` now reads none of a report's money figures where the report is in the wrong
scale. Two kinds of evidence, both required:

1. Other reports: at least three of its money figures are 1,000 or 1,000,000 times (within 0.5%)
   what two or more of the company's other own reports (10-K, 10-Q, 20-F, 40-F) give the tag,
   unit and period, more than agree or go the other way.
2. Its own per-share figures: its basic EPS times its weighted share count (else its count on
   the period's last day) over its net income is a thousandth or a millionth where its figures
   are the larger (1,000 or 1,000,000 times where they are the smaller) for a period, and for no
   period does that EPS times that count, or a count on a day the company's own reports give
   within 200 days, make the figure within a factor of 2.

Counting reports alone decides wrongly: New Concept Energy's 10-Q/A for Q2 2011 is in dollars
between 10-Ks in thousands tagged as dollars, so its figures are 1,000 times theirs. Its weighted
shares are in thousands too (1,947), so its own EPS says the same; its 10-Ks' count of 1,946,935
shares makes its net income of 66,000 at 0.03 a share, and it stays. Weighted counts can't excuse
a report: Great Southern's correct 10-Qs of 2020 give them in thousands (14,084), which would
make the slipped 10-Q's net income of 13,454. The decision runs per report in its own CTEs after
`versions_raw` (`scale_reports`, then `scale_counts`, `scale_eps` and `wrong_scale` for the few
candidates). Its EPS and share counts stay; the period's figures come from the company's other
reports where they give it (a later 10-Q's comparative quarter), else gold has none for it.

Measured on hermes (2026-12-04, read-only, the body inline beside 222's). A first pass over silver
found every report with three or more money figures 1,000 or 1,000,000 times what two other reports
give (the reports the rule can touch at all): 427 reports at 126 companies. The rule leaves out 31
reports at 19 of them, and gold serves 17 differently: 341 quarterly figures take another report's
value, 288 become gaps (155 balance-sheet), 28 appear (a fiscal Q4 or a comparative quarter the
slipped report hid), 60 annual figures change and 47 become gaps. Every report left out is visibly
off by the factor (BK Technologies' 10-Q for Q2 2011: total assets of 33,018 between 34,792,000 and
33,193,000; PMGC's 10-Q for Q3 2023: its 2022 year end 1,892,183,000 for its 10-K's 1,892,183;
Southern Missouri Bancorp's 10-Q for March 2019: 2,176,447 for a $2.2B bank). The first version
required ten times as many contradicting figures as agreeing ones; reports that slipped alike in a
row then vouched for each other and stayed (Transcontinental Realty's, Southern Missouri's,
American Realty Investors', Income Opportunity Realty's, Rave Restaurant Group's, IES Holdings',
Neonode's, Soluna's: 20 reports at 8 companies), so the rule counts more contradicting than
agreeing. A report whose figures agree with its run as often as they contradict the rest still
stays (Transcontinental's 10-Q for Q1 2013, Big Digital Energy's reports of 2013-2016): the check
names those quarters.
`quarterly_rows` over 8 large companies took 7.1 s against 222's 6.2-6.7 s. Rules version 224, in
the owner's one rebuild for 172 to 224. Backout: `db/backout/wrong_scale_224.sql` (222's body).
Test: `tests/golden/test_wrong_scale.py` (stored companyfacts of Dyadic, Great Southern and New
Concept Energy).

### 225_sign_twins.sql

A line that can't be negative read negative where another filing gives the same figure positive,
found on hermes on 2026-12-04 (the sixth re-survey) and measured with the new bodies inline beside
224's `best_facts` and 221's `quarterly_rows`. Some filings give a cost or an outflow with its
sign slipped, and gold read the latest filing's: Carver Bancorp's 10-K of 2013 gives its fiscal
2012 quarters' noninterest expense negative (-7,294,000 for Apr-Jun 2011) where its 10-Qs give
them positive; Cinemark's 10-Qs of 2024 and 2025 give their comparative quarters' stock-based
compensation negative. A year given both ways derived a Q4 from the wrong one (National Rural
Utilities' fiscal 2011 noninterest expense Q4 read 137.5M), and a Q4 from a year and nine months
of opposite signs was their sum: Southwest's 2009 capex, the year 585M and the nine months
-471M, read 1,056M. 039 dropped a derived quarter below zero; nothing dropped one inflated so.

`gold.best_facts` doesn't read a figure of cost of revenue, R&D, SG&A, capex, D&A, stock-based
compensation, buybacks, dividends, interest expense or noninterest expense below zero where a
filing gives the metric, unit and period the same figure positive (a twin), nor from a filing
that gives any of that metric's figures negative beside a positive twin: its column slipped
(Carver's 10-K for its Q4, which no 10-Q gives; Kartoon Studios' 10-Q for Q2 2026, -193,000 after
Q1's 191,000). D&A under `DepreciationAmortizationAndAccretionNet` keeps its sign (a bank's
accretion can exceed its depreciation). `gold.quarterly_rows` derives no quarter of those lines
or revenue from a year and a shorter period, or a year and three quarters, of opposite signs;
noninterest expense joins 039's lines that can't be negative. Nothing is flipped (gold keeps
signs as filed): the figure comes from the twin's filing, else gold has none for the period.

Stock-based compensation can be a benefit (050), so two choices were measured. The filing rule
covers it: filings that slipped another of its figures give 276 negative figures at 62
companies with no twin of their own, 180 of them 0.5-2 times the company's usual expense (Gen
Digital's fiscal 2008 -164M; Lilly's Q1 2009 -66.1M, which made its Q2 226.5M for the 94.3M its
10-Q/A gives); a benefit a filing gives without such a slip stays (Aurinia's). The
opposite-signs rule spares it: on 124 of the 513 companies with year-to-date figures of opposite
signs, covering it would gap 67 derived quarters, 31 near the company's typical quarter
(Coca-Cola's Q2 2020, Emerson's Q2 fiscal 2019, SUNation's Q3 2013 58,465), 11 above twice it.
Left as it is: Scienjoy's 6-Ks give the column negative where its 20-Fs give it positive, so its
Q2 2022 reads 11,163,000 (the six months less Q1's -3,726,000).

Measured on hermes (2026-12-04, read-only) over every company whose gold serves such a quarter
below zero that another filing gives positive (110): 107 change; 217 negative quarters read the
twin's figure, 12 another positive one, 40 become gaps; 74 positive quarters derived across
opposite signs become gaps, 102 change value and 67 appear; 24 change and stay below zero (226
names them). Annual: 51 read the twin's figure, 26 become gaps. Of 100 other companies drawn at
random, 4 change; of the reference set's 57 companies with capex checks, 4 change, none at a
reference period. `quarterly_rows` over 8 large companies 10.6-10.8 s, as 224's and 221's.
Rules version 225, in the owner's one rebuild for 172 to 225. Backout
`db/backout/sign_twins_225.sql` (224's `best_facts`, 221's `quarterly_rows`). Tests:
`tests/golden/test_sign_twins.py` (stored companyfacts of Carver, Timberland, Southwest, Gen
Digital and Kartoon Studios) and `test_gold_selection.py` (each rule on made-up rows).

### 226_negative_lines.sql

A line that can't be negative, served negative, went unnamed unless it sat between two quarters of
the other sign (the sixth re-survey, hermes, 2026-12-04). 050's `sign_flip` names a quarter whose
sign differs from both its neighbours'. A company whose filings give a line negative quarter
after quarter (Southwest's 10-Qs of 2008-2010: capex, dividends and buybacks), or one negative
quarter beside quarters of zero (its Q1 2008 buybacks, -54M), had no finding for any of them, and
noninterest expense wasn't checked at all. Production gold serves 837 negative quarters of cost of
revenue, R&D, SG&A, interest expense, capex, D&A, dividends, buybacks and noninterest expense at
363 companies; 542 of them, at 211 companies (12 since 2024), had no finding.

`sign_flip` now names every quarter of those lines below zero, rule `negative`, a warning (a
quarter between two of the other sign keeps 050's finding without a rule); noninterest expense is
checked too. Stock-based compensation keeps 050's rules (a negative quarter can be a benefit as
filed), and D&A under `DepreciationAmortizationAndAccretionNet` (261 negative quarters at 53
companies: banks whose accretion exceeds their depreciation) is named only between two of the other
sign. 225 reads such a line positive where another filing gives the same figure so; what this check
names is as filed. The web words the rule ("below zero as filed": `company/notes.ts`, the
screener's and the status page's labels). Check version 226, in the owner's one re-check (no
backout: 203's body and version undo it; the guards expect this body). Tests:
`test_gold_selection.py` (a run of negative capex quarters, accretion-net D&A unnamed) and
`tests/golden/test_sign_twins.py` (Southwest's Q1 2008 buybacks).

### 227_insider_prices.sql

An insider line whose price is the trade's total, found on hermes on 2026-12-04 (the sixth
re-survey). Some filers type the aggregate amount into a Form 4's price: SL Science's Form 4
0001104659-26-112844 buys 4,545,306 shares "at" 2,272,653 (its footnote: "aggregate purchase price
of US$2,272,653"); InnSuites' eight Forms 4 of 2026 sell at 17,372 to 52,317 a share for a trust
with 13.7M of assets; LeonaBio's 3,149,470 shares at 3,149.47. The Query API multiplied as filed
and served a $10.3 trillion purchase in the filing index, the API and the MCP tool; nothing
checked insider prices.

`gold.insider_total_as_price(company, accessions)`, read time under the caller's RLS: the lines of
these filings that are non-derivative transactions whose shares x price is above $50M and more than
twice the company's latest total assets in dollars that gold holds. The Query API serves such a
line's value as null with `value_note` "price_looks_like_total" and its kind's summary value as
null; the price stays as filed, and the web words it "price looks like the total". A company whose
financials the caller can't read, or with no total assets in dollars (a foreign filer's), has no
lines named: values as filed.

Measured on hermes (2026-12-04, read-only, over the 54,138 priced non-derivative transactions):
16 lines in 15 filings at 7 companies (SL Science, Loop, LeonaBio, InnSuites, DeFi Capital Markets,
Advanced Biomed, Securetech), each wrong in its filing. A price against the company's other prices
(over 20 times their median within a year) named 49 lines, most of them right (First Citizens'
class A at 2,168, prices after a reverse split, option prices) and missed InnSuites, whose prices
are all wrong. One page of 100 filings reads in 3 ms. Function only (catalog). Test:
`services/query-api/tests/test_rls.py` (the Store and route under RLS) and `test_insiders.py`.

### 228_parser_11.sql

Parser version 11 fixes finding 142: 10-Ks whose Item 1 (Business) the parser lost, so the company
had no business profile (`gold.business_profiles` reads Item 1 of the latest 10-K) and no peers by
business. Of the 239 10-Ks filed 2024-2026 whose `missing_core_item` finding names Item 1 alone,
version 10 still left 84 without it, in three shapes, each a rule (services/parser README): rule 3,
the form's first item unlisted in the contents (P&G's "PART I Item 1. Business" contents line is a
Part heading, so the body's "Item 1." was no repeat and 1A started the body: 37 of the 84); rule
18c, Item 1 written "ITEM I.", "ITEM l.", "ITEM1." (PulteGroup, Herc: 28); rule 15, a 10-K whose
body heads Business with its Part I heading alone (Hamilton, BioCardia: 14). 83 of the 84 gain Item
1; 24 companies gain a business profile. A review added two guards, each a rule's limit: rule 3
never steps back onto Item 1's own contents entry (a 10-K's first two Item headings, a 10-Q
contents listing Item 1 alone), and rule 18c reads no line naming another item number after a
comma (Interparfums' 10-Qs' "Items 1. Legal Proceedings, 3. Defaults ..." cut Item 5 short: 14
stored, outside the scope). Re-run on all 838 documents of the measurements, the guarded version
changes the same 142, identically. Known limit, not measured: a 10-K with an Item-numbered index
and then a title-only contents with its own "PART I" line gets Item 1 at that line, so Item 1
opens with contents lines (version 10 had none); the last Part I heading instead would land on
running page headers.

Its re-parse is scoped as 166's and 185's were: `ops.parser_catchup` re-queues below 11 (a) a 10-K
or 10-K/A without section 1 but with section 1A, 1B, 1C, 2, 3 or 4 (1,060 on hermes), (b) a 10-Q
or 10-Q/A without I-1 (6,863) and (c) one whose I-1 text starts on no Item line, where rule 15 or a
title placed it (9,402): 17,325, 7,775 of them in 185's scope already, so 9,550 more (21.85 GB of
HTML). Every one of the 142 documents that changed in the measurements (the 239, the twelve named
companies' 72 10-Ks since 2021, 250 random, 300 sampled from the clauses) is in it; 13, 10 and 7 of
100 sampled from (a), (b) and (c) change, each gaining or moving Item 1 / I-1. The scope's selection
takes 10.6 s; the catch-up's whole selection 104 s at 11 against 92 s at 10.

185 counted a document no version gave sections as parsed by the version before the current one; at
11 that is 10, so its 477 8-Ks (rule 16) would never have been due if 185 and 228 deploy together,
as hermes (at 169) will. 228 counts them as version 9 at most: a version after 11 still re-queues
them. With 185's 33,835, 43,385 documents (82.8 GB of HTML), 14.5 hours at 3,000 an hour; 228 alone
3.2. About 1,500 of the 17,325 change (about 700 of the 9,550), gaining about 56M characters (0.12
GB at 2.2 bytes a character of sections, passages and tables) and rewriting their section rows;
every one rewrites its tables (0.50 GB) and printed facts (0.09 GB), dead until autovacuum. Test:
`services/parser/tests/test_catchup_db.py`. No backout: 185's body of the function undoes it.

### 230_segment_entity.sql

Three faults in `gold.refresh_segment_financials`, found by the segments survey and re-measured on
hermes on 2026-12-04 with the new body inline beside 200's, over every company with segment facts
(3,927): 34 change, the rest are identical.

- The filer, not the company. A combined 10-K or 10-Q stored under a subsidiary's CIK put the
  parent's segments on the subsidiary: Entergy Arkansas served Entergy Corp's Utility revenue
  (4,352,903,000 for Q3 2026, 0000065984-26-000325), NSTAR Electric Eversource's, EIDP Corteva's,
  and the parents had none. Segments now read a filing as the company its XBRL names, with
  `gold.usable_facts`' rule (050: `lent` and `borrowed`, the entity one of the filing's filers by
  `gold.filed_by`); silver keeps the SEC's CIK, so `filer_cik` still links the filing. 7
  subsidiaries lose 1,860 quarter and 1,575 TTM rows; Entergy, Eversource, Corteva, Ameren, CMS,
  TXNM and PG&E Corp gain 1,780 and 1,555 (the rest their own filings already give). The segments
  job refreshes the company the XBRL names as well as the filer's (`segments.filing_ciks`).
- A year under Q4's dates. An annual report that tags a member's year with Q4's context too
  (L3Harris' FY2025 10-K: Communication Systems 5,673M as the year and as Q4) made Q4 the year,
  marked reported: the segment twin of gold's 172/215 rule. Such a figure, equal within 0.1% to a
  year of the member ending within 7 days or to the year the same filing gives the company, now
  ranks after the derived quarter: 1,483M. Where there is no nine months to derive from it stays (a
  member with revenue only in Q4), unless the member has a figure above zero earlier that year of a
  metric never below zero: then it can't be Q4. If it equals the company's year and the member has
  no year of its own, it is read as the member's year (Tractor Supply's FY2025 10-K gives its one
  segment's year only under Q4's dates: Q4 2025 reads 3,898,320,000 derived, not 15,524,046,000;
  no other figure on hermes is so); else it isn't read. 24 companies reached, 73 quarters change
  value at 15; against the member's 10-Q quarters on either side, 69 move closer and 4 farther.
  Left: 16 quarters at 6 companies whose only other figures that year are annual (Oracle's FY2021
  country revenue in its FY2022 10-K): a member with revenue only in Q4 looks the same.
- One label, two lines. Labels are the QName's words with "Member", "Domain" and "Segment" dropped,
  so CarMax's kmx:OtherDomain (10.3M for six months) and kmx:OtherMember (403M) were one member
  keeping the first QName's figures. Two QNames are now two members when every filing that gives
  both for one period and tag gives values more than half apart (3 companies: CarMax, Dragonfly,
  BWXT). Splitting at any difference above 0.1% reached 16 companies and made quarters worse where
  a filer splits one line across two QNames in one filing (B. Riley) or segment and external
  revenue share a label (Martin Midstream): derived quarters below zero went from 6 to 12. Closer
  values stay one member, the first QName in the filing as before.

Considered for #79's positive side (derived quarters far above a member's reported ones) and not
shipped: 053's pairing the other way, taking nine months a later 10-Q restated as filed by the
year's day. It fixes Pentair's Flow Q4 2025 (818.7M, the old-basis year less the recast nine
months; 394.4M) but over all companies it changes 2,146 quarters at over 700, and of the 1,423
revenue ones with reported quarters on either side 879 move closer and 544 farther: a 10-K that
already recast the year (DuPont after Qnity's spin-off: Asia Pacific Q4 2025 419M became -2,380M)
reads the same as one that didn't. As 200 found, the date doesn't say which basis a figure is on;
231's check names those quarters instead.

Reads take 15-35% longer per company (Rayonier, the most facts: 149-192 ms against 133-140 ms).
Stored gold changes as companies refresh; the owner's statement in the header refreshes the 34 (6.1
s of reads, their 14,024 rows rewritten in place). Backout: `db/backout/segments_entity_230.sql`
(200's body). Tests: `services/facts-fetcher/tests/test_segments_db.py` (Entergy's, L3Harris',
Tractor Supply's and CarMax's extracts as stored on hermes).

### 231_segment_checks.sql

Two holes in `ops.check_segments`, found by the segments survey and counted on hermes on
2026-12-04 on today's segment gold.

- A member above the whole. The cover rule (070, 072) passes a group of members when some set of
  them makes the quarter's revenue, so nothing limited one member: Kopin's Q1 2026 10-Q gives Q1
  2025's Medical revenue as 358,920,000 (its table prints 358,920 in a whole-dollar table) against
  revenue of 10,538,492, and its "ASC 606 revenues" line alone made revenue. `segment_over_revenue`
  (warning): a member of revenue on the business segment, geography or product axis above three
  times the quarter's revenue (same unit). By factor, one finding per company and quarter: 1.5 times
  831 at 388 companies, 2 times 580 at 288, 3 times 355 at 191, 5 times 204 at 108, 10 times 135 at
  71. Below three most are another basis rather than a fault (banks' segment revenue before
  interest expense against net revenue, Bristol Myers' gross sales line at 1.8). At three, 151 of
  the 355 are at quarters with no segment finding today; 78 at 31 financial companies, whose
  revenue nets losses or leaves out investees, which a reader comparing a segment with the total
  needs to know as much. The detail names the members, the largest ratio, the member's filing
  (`accession_no`) and the total's (`total_accession`).
- A derived quarter far above. 200 named a derived segment quarter below zero; one far above the
  member's reported quarters went unnamed (finding #79's other side). The big ones are the filers':
  Tigo's FY2025 10-K gives EMEA 69,478M for the year beside 10-Q quarters of 12M to 22M,
  Medtronic's Q2 FY2027 10-Q gives Diabetes the half year's total revenue (17,620M), Broadridge's
  2026 10-Qs tag single items of Global Technology and Operations. The middle ones are often a
  recast on one side (230 measured a gold rule for it and didn't ship it). `segment_high_quarter`
  (warning), 200's rule above zero: a derived quarter of revenue, capex or depreciation above five
  times the member's largest quarter reported within 400 days, three at least, all above zero; the
  detail as 200's (`annual_accession`, `quarter_accessions`, members, ratio). By factor (revenue,
  capex, depreciation): 2.5 times 581, 61, 53; 3 times 433, 39, 39; 5 times 204, 12, 25; 10 times
  104, 6, 13. Under five many are seasonal or lumpy lines (eHealth's open-enrollment commissions at
  3.4, Invesco's performance fees at 2.6). At five: 241 findings at 175 companies, 114 at quarters
  with no segment finding today.

`ops.quality_tiers` lists both (warning tier, by severity). Check version 231: the unpaused catch-up
re-checks every company (41 s of reads for 3,848 companies, 4.3 s more for the two findings). No
backout file, as for 200: undo by hand with 200's bodies. Tests:
`services/facts-fetcher/tests/test_segments_db.py` (Kopin's and Zoetis' extracts as stored).

### 232_segment_recheck.sql

`ops.check_segments` compares each member with gold's quarter, but it ran only inside
`gold.refresh_segments`, when the segments job wrote a company's segments, and again only when its
version changed. The financials job lands a quarter's revenue later, so a company's newest quarter
was often checked before its total existed: the survey found 413 of 3,702 companies so, and the
check re-run on today's gold made 113 findings production lacks (78 companies) and dropped 31 it
still shows (20): La-Z-Boy's quarter to 2026-10-24 (Wholesale 362,192,000 and Retail 252,487,000
against revenue of 526,057,000) had none.

`ops.company_backlog('check_segments')` now also lists a company whose gold financials were built
(`ops.company_builds` 'gold') after its segment check, if it has segment gold; the hourly segments
job's catch-up re-checks it with `ops.recheck`. The gold build writes nothing more (no lock taken
on another kind's stamp, nothing for the financials job to wait on). On hermes: 3,835 of 3,848 are
due today (checks of 2026-11-16, gold of the 2026-11-20/21 rebuild), which 231's version bump
re-checks anyway; since, 19 to 99 gold builds a day of companies with segment gold, about a second
of checks (41 s for all). The backlog reads in 76 ms. Stamps carry their transaction's start, so a
gold build that started before a check and committed after the check read gold waits for the
company's next build. Test: `services/facts-fetcher/tests/test_catchup_db.py`. No backout file (no
gold); the backouts' guards expect this body, and `release_figures_165.sql` puts back 086's.

### 233_class_tickers.sql

Finding 146 (the final re-survey, 2026-12-04). The SEC's ticker file writes a share class with a
dash (BRK-B, BF-B, HEI-A) and `silver.company_aliases` keeps that form; people and market tools
write BRK.B or BRK/B. `silver.resolve_company` compared for equality only, so every exact lookup
missed the dotted form: `=TRIBUTARY("BRK.B","revenue")` answered `not_permitted` (sheets.py words a
name that matches nothing like a company the caller can't read, on purpose), an uploaded dataset's
"BF.B" rows were left out, and formulas, the portfolio and the sandbox's tickers went the same way.
Only `silver.search_companies` (034) and the Fidelity importer read BRK.B as BRK-B, and the web's
ticker address and palette then compared the search's tickers exactly (both now compare with
`sameTicker`, route.ts).

`resolve_company` also matches a ticker with its dots and slashes read as dashes, ranked after the
exact ticker and before a name: an equality on the alias index (`= ANY` of the two forms, 0.02 ms
on hermes). On hermes, 27 class tickers at 22 companies with gold financials resolved only in the
dashed form, five of them companies with no plain ticker (Berkshire, Brown-Forman, Moog, Crawford,
Embotelladora Andina). The SEC's own dotted tickers (4, all retired: ALDF.U, NONE., SHO.PRI,
ARES.PRB) still resolve as themselves first, and no dashed ticker has a dotted twin, so no name
reaches a second company. Test: `services/query-api/tests/test_sheets_db.py`. No backout file
(nothing stored).

### 234_gate_half_unit.sql

Finding 149 (the final re-survey, 2026-12-04). 167's gate agreed an occurrence when the silver value
rounded to the printed precision gave the printed number (`silver.printed_round`, a half away from
zero) and called the fact disagreeing when any occurrence didn't. The silver value is itself a
rounding, so a filer that prints a figure twice, at its tagged precision and once coarser, read as
two numbers: Adobe's 10-Q 0000796343-26-000156 tags diluted shares of 395,500,000 at decimals -5 and
prints "395.5" in the per-share note and "395" on the income statement; 395.5 rounds to 396. Both
printings are consistent (395.45-395.55 million against 394.5-395.5): the filer rounded about 395.47
million down. The fact was served as "the filing prints another number", kept out of "stated by
the filing" and counted as a `printed_mismatch` warning on the status page.

`silver.printed_agrees(value, printed, decimals)`: within half a unit of the printed precision, both
ends included (INF or none: equal). Every occurrence that agreed by rounding still agrees, so the
rule turns only disagreements into agreements; `silver.gate_facts` is 167's body with that line and
the gate version is 234. The re-gate is scoped: `ops.gate_backlog(234)` counts a gate of 167
without a disagreement as current, so the catch-up re-gates only the 104 filings holding one (and
gates new filings as before); a later version scopes nothing. On hermes: 116 disagreeing facts in
104 filings at 61 companies; under this rule 103 at 54 companies agree (each a half-way value with
an exact printing elsewhere in its filing) and 13 at 7 still disagree (EPS of 0.000178 against
0.0001779, and five older ones). The backlog reads in 1.4 s (1.1 s at 167); the 104 gate in about a
second; the re-gated filings make their companies' checks due, which drops the 70 findings at 54
companies resting on half-way rows. Tests: `services/parser/tests/test_gate_db.py`,
`test_gate_fixtures_db.py` (Adobe's 10-Q whole, its 115 silver facts from hermes). No backout
file (no db/backout file touches the gate).

### 235_cover_runs.sql

Rule D (183, `ops.results_cover`: a 6-K whose cover lists its results) ran in two places: the live
path's `handle`, and `doc-fetcher-covers`, whose only schedule was the owner's `--silent` history
Job. Every fallback decided 6-Ks with rules A-C alone: the crawl's plan (095, 204), and so a live
fetch that gave up after its retries (187), a retry a consumer restart lost, and a 6-K that reached
bronze only through the daily index. `--silent` skipped any filer with one 6-K rules A-C took, which
is the case of a filer whose naming changed: XP Inc.'s 3Q25 release `dp237481_6k-3q25.htm` was
taken, its 3Q26 ones `dp256942_6k-pr`, `dp256943_6k-er` and `dp256944_6k-fs` ("FORM 6-K", dated the
filing day, by the daily index only on 2026-11-17) were not and are stored nowhere; nor are
Suncor's 2026 `su-2026MMDDx6k` releases, dated the day before filing. XP's gold has no 2026-09-30
quarter (165 reads it from the release). XP's stored 2Q26 covers, the same template, pass rule D.

On hermes (2026-12-04, read-only): in the 60 days to 2026-12-03 rules A-C rejected 4,248 6-Ks of
1,004 operating filers, about 104 a filing day; none is stored, so no cover of theirs can be read
here. 3,247 came live, 1,001 only by the daily index, none of those since the hourly recheck began
(2026-11-30). Beyond `--silent`'s 29,596 candidates at 379 filers, 166,675 at 978 filers were never
to be read (37,165 since 2025, 18,125 since 2026).

The shape: `doc-fetcher-covers --days 7` runs nightly (Helm `covers-recent`, 07:30 New York, after
the submissions load that lists the day's 6-Ks and EDGAR's 6 am feed), every filer, over 6-Ks rules
A-C reject that aren't stored and whose cover nothing has read. The live path now records its rule
D answer in `ops.cover_checks` (a no when it passes the 6-K, a yes in the document's own
transaction), so a night reads only what the live path left: a handful a day, and on the first night
the week it decided before (about 600 covers, 1,200 requests at the batch class). A recorded yes is
always stored, so the crawl's plan needs no change and nothing is re-planned. Rejected: the crawl
reading covers (its plan spans 11 years: every unread 6-K since 2015-11-17, about 196,000, would
have been planned at the deploy, and a target the crawl reads but doesn't store breaks its "stored
iff done"); the crawl's plan taking a 6-K with a recorded yes (none can be unstored).

This migration is the run's record: `ops.cover_runs` (each finished run, its window, candidates,
covers read, results stored) and `ops.pipeline_outputs` with `6-K covers` (`covers-recent`, 30
hours like 171's daily outputs; a run that reads nothing is recorded too). The owner's history Job,
`covers-backfill`, becomes `--since 2015-11-17 --silent-before 2025-01-01`: every filer's since
2025, the silent filers' before. A cover over 8,000 characters reads as none (PagSeguro's releases
are the 6-K's own `MainDocument.htm`, 1.78 MB for 3Q25): no rule takes those. Catalog only; undo:
171's view, then drop the table.

### 236_registrant_members.sql

Finding 150 (the final re-survey, 2026-12-04). Cinemark Holdings files one 10-K/10-Q with its
subsidiary Cinemark USA and, since its Q3 2022 10-Q, tags Holdings' own statements under
`dei:LegalEntityAxis = cnk:CnkMember` and Cinemark USA's under `cnk:CusaMember`; only revenue, net
income and EPS stay undimensioned. companyfacts drops dimensioned facts and facts-fetcher-filings
read only undimensioned facts, sums (055) and picks (073), so gold's balance sheet and cash flows
stopped at 2022-09-30 and its operating income at 2022-06-30 while revenue ran on; ops.coverage
said `not_read` with no cause (080 and 081 parked it).

`silver.registrant_members` names the dimension set (an axis and a member) under which a company's
filings state the company itself. facts-fetcher-filings projects the facts of mapped tags with
exactly that set, with the undimensioned facts of the same concepts, and
`silver.refresh_registrant_facts` (a new function, called by `filings.refresh` after
`refresh_filing_facts`, so no backout guard moves) reads each as the company's own fact,
`filing_extra`, where the filing states no undimensioned fact of the concept for the period. A pick
stays the tool for one concept under a member; this is every concept of one entity.

Measured on hermes from Cinemark's 30 stored extracts: its latest 10-Q tags 120 concepts under the
member alone, 100 of them never undimensioned; of 149 member facts for a period companyfacts also
has (from its undimensioned filings before 2022), 147 equal it to the member fact's rounding, one
pretax figure is 51 thousand off and one is companyfacts' own scale slip. 1,041 silver rows from 17
filings. Among listed companies whose total assets stopped while net income runs on, Cinemark is the
only operating company. The daily job's extras pass reads its documents (no SEC request) and
rebuilds its gold. Tests: `services/facts-fetcher/tests/test_filings.py` (the 10-Q's stored extract
through `run()`: total assets 4,582.7M and Q3 operating income 206.6M in gold, Cinemark USA's
figures never). No backout file: undo is in the header.

### 237_release_scales.sql

The release reader's rule 4 (releases.py, migration 165) reads a table's money scale from its heads,
the lines before it, a units row or the row's label, and refuses a scale that names shares or tonnes
(a "Shares (thousands)" head). It refused one naming money and shares together too: "(US dollars and
shares in thousands, except per share amounts)" (Wheaton, Tower, Amdocs, Atlassian, IGT), "in
millions of U.S. dollars and shares" (Franco-Nevada). It read no units cell between a row's label
and its numbers ("Revenue | M$ | 861.6", Equinox's highlights, the titled table rule 8 prefers), and
no "(M$)" (TotalEnergies), "ThUS$", "$000s" (SNDL), "in USD and thousands" (Viking), "other than per
share amounts, in millions" (Descartes), "millions of Canadian $" (TC Energy), "in million pesos"
(PLDT), "Figures in million" (Harmony), "(in 000, ...)" (Materialise) or "(in $’000)" beside
"shareholders" (GH Research: a word naming shares). Those figures were stored as printed (scale 1,
not named), and 165's size check dropped them: on hermes, 156 three-month revenues filed since 2024
had no gold quarter, 126 of them at 32 companies the size of the XBRL year at x1,000 or x1,000,000.

releases-3 (the rules: releases.py's docstring). Rule 4 reads money's scale in a combined head (the
shares' words dropped: "$ in millions and shares in thousands" is millions; shares, tonnes, ASKs,
orders, active clients, a number of cards or a volume alone still scale nothing, nor anything after
"except", "other than" or "or on a per share basis"; a shares' scale after a semicolon is dropped
too: Enbridge's "(unaudited; millions of Canadian dollars; number of shares in millions)" is
millions), a units cell for its own row, and the forms above. "M$" is millions (French and Canadian
filers) except in a release whose tables or the text before them name Chilean pesos, where it is
thousands ("miles": Enel Chile, CCU, Andina) and reads no scale; "M€" and "M£" are millions
everywhere; "ThCh$" and "MMCh$" are thousands and millions of Chilean pesos (Andina's units row);
"MUS$" and "MCh$" are never read (SQM prints MUS$ as millions beside ThUS$ statements, so Chile's
"M" can't be told from it). Rule 5: the currency the scale's own text names, else the table's
scale's, else the one the head names (Orion's "Revenue (million)" under "In EUR (except where
noted)"), whether or not the table names a scale; a head naming two names none (Materialise's "U.S.$
| € | € | € | €": gold reads the company's own). Where the head names none or a bare "$", the
nearest short line before the table that states a currency (for "$", one written with "$") and
nothing else (finding 152, below). "Ch$" ("ThCh$", "MCh$") is Chilean pesos ahead of a bare "$":
Enel Chile's "(Figures in million Ch$)".

Rule 7, other entities. A joint venture's or a share basis's figures are never the company's: a "%
basis" in a table's head or short lines, "the results of the JV" or a share basis in the 3 lines
before it, or a heading row naming one ("Asanko Gold Mine (100% basis)") ends what is read; "JV" and
"joint venture" labels are never a line (Galiano's equity-accounted Asanko mine). Nor is another
entity's table: one whose head or 3 lines before name the results, statements or financial
information "of" an entity the release calls a joint venture, an associate, equity-accounted or
part-owned ('Cummins Westport Inc. ("CWI") Joint Venture', "our 50% interest in CWI": "a summary of
the financial results of CWI", "Selected CWI Statements of Operations Data"), unless the lines
before it name the company's own statements (Galiano's 2018 MD&A: "Statements of Operations ... of
the Company ... includes 100% of the results for the AGM", while it controlled the mine);
"summarised financial information of" another (TRX's 55%-owned Buckreef, Brookfield Renewable's
investees); and a table under a numbered note on an investment in another entity or on a joint
venture or an associate, with no statement title after it ("7. INVESTMENT IN CAUCHARI-OLAROZ
PROJECT", "8. Long-term investments"). Westport served CWI's figures as its own: revenue for four
quarters, net income for two, and the fiscal Q4s derived from them. A convenience translation is not
read: a table titled one in the 3 lines before it (Harmony's "(CONVENIENCE TRANSLATION)" US$
statements), never a footnote naming one (Ellomay's "* Convenience translation into US$" above its
income statement); a column headed one holds no figure (Dr. Reddy's U.S.$ column), and its head
names neither the table's scale nor its currency (Sify's "Convenience translation into US$ (In
thousands)" beside its rupee columns).

Rule 8, currencies and the guard. Figures that agree in value with none named or a bare "$" beside
one currency (for "$", a dollar or peso) are that currency, where two currencies were ambiguous: the
new "$000s" head would otherwise have cost NexGen its figures beside its "thousands of Canadian
dollars" statements. Two named currencies are never merged: XChange's RMB statements with a USD
column "solely for the convenience of the readers" stay left out. A net income or operating income
with no scale named, beside the period's revenue read with one, is left out (unscaled_beside_scaled)
unless its own table prints that revenue as read: SSR Mining's Q4 2015 quarterly summary printed its
net loss as (66,722) under no scale (thousands, named pages earlier), which gold served as dollars.
A bare "$" beside none named is "$" (gold reads both alike for a dollar reporter): Genius Sports'
statements "in thousands" and its results of operations "(dollars, in thousands)" print the same
figures, which were left out as two currencies.

Currencies named apart from the scale (finding 152). Rule 5 read a currency only in the scale's own
text or the head. Sigma Lithium heads its statements "(Expressed in thousands of" / "Canadian
dollars)" over two lines, Integra "(Expressed in Canadian Dollars)" over whole dollars with a "$" in
each column: stored with no currency (or "$"), gold read them as the companies' US dollars and
serves 23 total assets that are Canadian dollars (Vizsla 8, Integra 5, Standard Lithium 3, Athena 3,
New Pacific, Austin Gold, Sigma 1 each) or Swiss francs (Altamira). The line before a table now
names the currency when the head doesn't: a parenthetical holding no number, the words after
"expressed, presented, stated or reported in" or "are in", or the whole line, each naming the
currency and nothing else but amounts, figures, expressed in, unaudited, a scale or a nationality
("Israeli Shekels in thousands)"), once an "except ...", "unless ..." or "in accordance with ..."
tail is dropped. The first try read any short line naming a currency: Coca-Cola FEMSA's "into U.S.
dollars at the rate indicated" over peso statements, "The Real Brokerage Inc." as reais, "Real
estate", "CAD/USD average exchange rate", "the Canadian dollar (C$) to the United States dollar
(US$)", a definition ('dollar ("AUD"), which would'), "Conversion price (USD) $ 0.05". Against the
reader before it: 1,479 6-Ks at 296 filers; 3,461 figures newly name a currency at 284 filers, 148
of them at 20 one other than the company's XBRL currency (Canadian dollars at Oncolytics, Vizsla,
Integra, Standard Lithium, Sigma, Athena, Austin Gold, Avino, XORTX, Algonquin's tables; Swiss
francs at Altamira; reais in Vale's tables; pesos in Pampa's 2015 statements; Hong Kong dollars at
AMTD; US dollars at Prenetics and Horizon Quantum, whose years are HKD and SGD); 195 figures gained,
none lost. The line alone: 1,409 6-Ks, 3,444 figures named, 20 gained and 17 lost as "$" beside none
named, which the "$" merge reads (78 6-Ks at 20 filers, 192 gained). Gold, simulated: 96 quarters
more at 8 companies (67 reported, 25 derived, 4 fiscal Q4s from three quarters: Genius Sports 27,
SharkNinja 18, Curaleaf 18, DEFSEC 15, Granite 12, Mesoblast, Sangoma, Real 2 each), 32 total assets
(15 at ends gold has none: Curaleaf 9, Shopify, Xanadu 2 each, Bullish, New Found Gold; Shopify's
other 17 gold serves today from releases-1's reads, which releases-2 lost), and the 23 total assets
above out; no served quarter changes.

Served order (finding 153). index.served_tables ordered a 6-K's tables by their section's start,
then table number, for "document order"; every section of a 6-K is its own document starting at
character 0, so the order was table number across documents (7,853 of the 16,196 interleave). The
reader links a "(Continued)" table to the one before it only within one section (rule 8's
statement): a statement continued over two tables stood apart when another document's table fell
between. Tables are now served section by section, the 6-K's own document first, then exhibits by
number (EX-99.2 before EX-99.10), each section's by table number; the fixtures are kept in that
order (test_releases.py checks it). Read both ways by the final reader, 3 of the 16,196 differ.
TSMC's Q1 2023 and Q1 2025: the statement of comprehensive income's second page (net income, the
owners' share) joins its first (revenue), so the owners' line is read where the total was:
206,949,036K to 206,986,561K and 360,732,661K to 361,564,128K, two quarters gold serves, now on the
basis of TSMC's XBRL years (owners'). Lithium Argentina's Q2 2026 owners' net income (1,385K) is
left out: it has no revenue, and its candidates (1.3 million, 1,278K, 1,385K) agreed only measured
against the first one in the list (rule 8's agreement compared each to the first); not in gold.
Since finding 164 they disagree in any order, so 2 differ. Rejected: ordering by the section's
position in the filing, which silver doesn't store for a 6-K's documents.

Fiscal quarters (finding 163). A quarter label reads as the company's fiscal quarter or as the
calendar one (rule 3), and silver had no fiscal year end for CAE when releases-2 read its 6-Ks (on
2026-12-04, 95 release filers had none, 13 of them not December; CAE's is 0331 by 2026-12-05), so
its five-quarter tables ("Q4-2022 | Q3-2022 | Q2-2022 | Q1-2022 | Q4-2021", columns aligned by their
spans) were read as calendar quarters: gold serves Q2-2021's 704.7M (July-September 2020) as
April-June 2021, whose release prints 752.7M, and so on for 20 quarters. Read with the March year,
both readings reach the period (Q4-2022 by its fiscal quarter, Q1-2022 by its calendar one) and the
quarter is left out; a label that is the period by its fiscal quarter now rules out one that is only
by its calendar quarter. CAE's tables then go on below their rows with another head: "FY2022 |
FY2021" (the year, read as the quarter: 3,371.3M) or, under a heading row "FISCAL 2022 YEAR TO
DATE", the same "Q3-2022 | Q3-2021" (nine months): a head row inside a table naming another length
or period over a current column, or under a heading row naming one, ends the table (ORIX's "Three
months ended" under its six months, Central Puerto's last twelve months, UBS Americas' balance sheet
at another date). A label's figure, once read, could stand beside its statements' (ATS's "Q2 2026"
at September 30, its statements' three months ended September 28: two quarters a day or two apart,
already so in 54 6-Ks: ASML, Gildan, Maxeon, Luxfer, Canada Goose); a figure at a label's month end
now takes the date the release's statements give the quarter and gives way to the same metric read
there if they agree. Rejected: re-dating before rule 8 chooses (ASML's net income would join its US
GAAP and IFRS statements' two figures and be left out: 8 quarters); alignment by spans (they align).
Against the reader without it: 137 6-Ks at 22 filers, 159 figures gained, 14 moved, 78 giving way,
none otherwise lost; gold, simulated: 40 quarters gained (CAE 18, HIVE 17, BioHarvest 3, Ballard 2),
20 total assets (Algonquin 19, SSR), CAE's 20 served quarters changed to those its releases print,
ASML's 7 fiscal Q4s from three quarters by under 0.1%, 22 quarters moved to their statements' dates.
Without it, read with today's fiscal year end, CAE's 18 served quarters would leave gold.

Finding 164. Three scales were still unread: Andina's units row "ThCh$ | ThCh$" (Chile's thousands;
"MMCh$" its millions), Enbridge's "(unaudited; millions of Canadian dollars; number of shares in
millions)" (the shares' scale in a semicolon list, not after "and") and Algonquin's "In millions of
Canadian dollars or on a per share basis unless otherwise noted" (shares after "or on a per share
basis"): their figures were stored as printed. And rule 8's agreement compared each candidate with
the first, so whether a pool agreed depended on the tables' order (Lithium Argentina above); it is
now the largest less the smallest within the margin, which can only leave out more. Against the
reader before it: 11 6-Ks at 4 filers, 14 figures now scaled (Andina 7 total assets, Algonquin's Q3
2017 revenue and net income 4, Enbridge 2, CCU 1), none gained or lost; the agreement changes no
figure (Credit Suisse AG's Q4 2015 net income stays left out, unanchored rather than ambiguous).
Gold, simulated: 8 total assets gained (Andina 7, 2,834,908,825 thousand Chilean pesos at March 2023
and on; Enbridge's 163,441 million Canadian dollars at September 2017), no quarter changes
(Algonquin's are Canadian dollars beside its US-dollar years; CCU's is a note's year). Rejected, as
the currency is right in all five figures where rule 5 takes an earlier table's flattened row as its
near line (Vale's "Diluted earnings per common share (R$)", Coincheck's "(Yen)", Ads-Tec's "(in
EUR)"): never a line that is an earlier table's data row label changes only Vale's 2 6-Ks over the
16,196, its 6 figures losing their right currency (BRL); never one that is any earlier row's first
cell changes 61 at 17 filers, 126 figures losing the currency they named (Western Copper's 40
Canadian dollars, its own, to "$": its "(Expressed in Canadian dollars)" is also a row of an earlier
table; Castor's 25 US dollars, its own, to none).

Finding 159. STMicroelectronics' Q2 2026 release (0000932787-26-000052) heads its summary table
"U.S. GAAP (US$ m, except per share data) | Q2 2026 | Q1 2026 | Q2 2025 | Q/Q | Y/Y" and goes on,
inside the same table, under "Non-U.S. GAAP1 (US$ m, except per share data)" with the same columns.
Rule 7 reads no table whose head names a non-GAAP view, but this head sits inside the table, so its
rows were the table's: its U.S. GAAP operating and net income (187, 222) print "-" under Y/Y, which
reads as a number under no period (misaligned), and the non-GAAP ones (269, 291) were read as the
quarter's; gold serves them. A head or heading row inside a table naming a non-GAAP or non-IFRS view
("non-U.S. GAAP" too) now ends what is read, as a joint venture's heading row does; a heading row is
one holding only that text, a head row one naming periods, not a margin row (PagSeguro's "% Margin
(non-GAAP)", with GAAP net income below it). Against the reader before it: 8 6-Ks at 2 filers, 12
figures gained (Thomson Reuters' revenue 10, its '"Big 3" Segments' revenue below "Non-IFRS
Financial Measures" no longer beside it; STMicroelectronics' Q3 2026 U.S. GAAP operating and net
income, 367 and 291, no longer ambiguous beside the non-GAAP 429 and 344), 2 lost (the Q2 2026
non-GAAP pair), and Gold Royalty's total assets read from its liquidity table rather than its
summary, whose "Non-IFRS and Other Measures" heading now ends it above its "Statement of Financial
Position" rows (the same value, 3 6-Ks). Gold, simulated: STMicroelectronics' Q2 2026 operating and
net income leave gold with nothing in their place (its income statement was never read, its owners'
line "attributable to parent company stockholders" reading as a parent's statement until finding
165; and its summary's U.S. GAAP rows stay misaligned while "Q/Q" and "Y/Y" aren't change columns);
20 quarters gained (Thomson Reuters 18, STMicroelectronics 2). Rejected: the head's "non-U.S. GAAP"
in rule 7's short lines before a table (STMicroelectronics' outlook sentences and an earlier table's
flattened rows name it just before its U.S. GAAP tables: 6 of its revenues lost); every adjusted
word (adjusted, underlying, core, pro forma, reconciliation) as an inside heading (70 6-Ks at 16
filers, CGI's, Manulife's and Waldencast's served figures lost).

Finding 166. A table printing a revenue line, other revenue lines and their total read the first
line: STMicroelectronics' report for Q2 2026 (0000932787-26-000058) prints "Net sales" 3,481, "Other
revenues" 6 and "Net revenues" 3,487, which agree within 0.5%, so rule 8 took the earlier row;
Coca-Cola FEMSA's "Net revenues | Other operating revenues | Total revenues" read its net revenues
or, more than 0.5% apart, left the quarter's revenue ambiguous and its operating and net income
unanchored. At every filer the rule changes the 20-F's revenue is the total: STMicroelectronics'
2025 11,800 (net sales 11,754, other revenues 46), Coca-Cola FEMSA's 2023 245,088 (its release's
year: 244,264 and 824; 2024 and 2025 likewise), Alcon's "Net sales and other revenues" (2025:
10,401), Coincheck's "Total revenue" (the ifrs-full:Revenue its 6-K XBRL tags: 133,105M for
July-September 2025), EDAP's "Total revenues" (2016: 35,611; its total sales 35,579). Rule 6 now
reads a revenue line followed only by other revenue lines ("other revenue(s)", "other sales", "other
operating revenue(s)") and then by a revenue line as a part of that total, and the total in the
periods it gives; any other line between leaves both (Equinor's "Revenues" above "Net income from
equity accounted investments", "Other income" and "Total revenues and other income"; BP's earnings
from joint ventures between its "Sales and other operating revenues" and the same total). Against
the reader before it: 61 6-Ks at 5 filers, 43 figures another value (Coca-Cola FEMSA 30,
STMicroelectronics 11, EDAP 2), 39 gained (Alcon 16, Coca-Cola FEMSA 15, Coincheck 8), none lost.
Gold, simulated: 21 served quarters change to the total, Coca-Cola FEMSA's 19 reported (Q1 2016
36,969M to 37,097M ... Q3 2026 79,360M to 79,718M), its Q2 2019 derived from a year-to-date (48,423M
to 48,196M; printed 47,978M) and STMicroelectronics' Q2 2026 (3,481M to 3,487M at June 27, which the
simulation, taking the 6-K of July 23 at June 30 with the same 3,487M, doesn't show); 39 gained
(Alcon 18, Coca-Cola FEMSA 15, Coincheck 6). Two of Coca-Cola FEMSA's gained net incomes are derived
across bases (finding 154): Q2 2020, its 6-K XBRL's total half year (4,403M) less the release's
owners' Q1 (2,552M), 1,851M where the release prints 2,115M (owners') and 1,920M (total), and the Q4
2020 derived (172) from it. Coca-Cola FEMSA's Q4 2021 revenue derived (172), 48,584M (printed
53,273M), starts from a year gold takes from another line: best_facts reads us-gaap:Revenues for
2021-2023, the 20-F segment note's "External Revenues" (189,376M, 220,251M, 236,635M; its
statements' total revenues 194,804M, 226,740M, 245,088M, tagged
ifrs-full:RevenueFromContractsWithCustomers). That is gold's, not this reader's: its Q4 2023
(55,595M before, 54,997M after; printed 66,078M) is wrong either way.

Finding 165. Rule 7 reads no table naming a part of the company, "parent company" among its words,
in its rows too; but a row "attributable to parent company" is the owners' line. STMicroelectronics'
income statements ("Net income (loss) attributable to parent company stockholders") were never read,
so its quarters' U.S. GAAP operating and net income stood in no table read (finding 159); so too
Brookfield Business Partners' Q1 2016 report ("Net (loss) income attributable to parent company"),
BBVA's first half 2018 ("Profit attributable to parent company"), Eco Wave Power's statements
("Capital and reserves attributable to parent company shareholders") and MKDWELL's ("Foreign
currency translation adjustment attributable to parent company"). Such a row no longer makes a table
a parent's, and rule 6 reads net income attributable to the parent company (or a "parent company"
row under an "attributable to" heading) as the owners' line. Against the reader before it: 22 6-Ks
at 5 filers, 68 figures gained (STMicroelectronics 59, Eco Wave Power 3, Brookfield 3, MKDWELL 2,
CCU 1), STMicroelectronics' 5 summary figures giving way to its statements' 52-53 week dates, and
MKDWELL's half-year revenue its own (1,541,909 dollars, where its subsidiary LandVision's
132,102,832, an exhibit's, was read). BBVA's net income stays out: no revenue line, and its owners'
2,649M and total 3,230M, each printed alike in two tables, disagree (rule 8's unanchored test comes
before its owners' preference: releases-2's order). CCU's balance sheet ("Net equity attributable to
parent company shareholders") now reads (its total assets right since finding 167). Gold, simulated:
41 quarters gained, STMicroelectronics 37 (revenue, operating and net income for 12 quarters of
2021-2026 and the fiscal Q4s of 2024 and 2025 from three quarters: Q4 2025's 3,330M, 125M and -30M
what its release prints, revenue 3,329M; Q4 2024's 3,321M, 369M and 340M, no Q4 2024 release stored)
and Brookfield 4 (Q1 2016 revenue 1,677M and owners' net income -5M, its 2016 year's basis, and Q4
2016 from three quarters: revenue 2,232M, as its Q1 2017 release prints, and net income 9M, which no
release prints: the 20-F's owners' -35M less Q1's owners' -5M and the totals gold serves for Q2 and
Q3, -91M and 52M, whose owners' line "attributable to parent company and unitholders" isn't read;
the Q4's owners' is -5M, its total -134M. A gold finding, as KOF's Q2 2020: 172 subtracts quarters
on another basis than the year); 5 moved to the statements' dates (STMicroelectronics' 2026
quarters); 2 total assets (Brookfield's 8,055M at March 2016, Eco Wave Power's at June 2026).
Against hermes' gold, STMicroelectronics' Q2 2026 operating and net income go from the non-GAAP 269M
and 291M at June 30 to the U.S. GAAP 187M and 222M at June 27.

Finding 167. A cell of a month and two digits alone is that month in that year ("Sep 26", "Dec-21"),
and so was "December 31": December 2031. CCU's balance sheets head "December 31 | December 31" over
"2015 | 2014", the year row a cell narrower and so set one column right (rule 1's narrow row); the
month row, read as two periods like the year row and first, headed the table, its second "December
31" completed by "2015" over 2014's column: total assets 1,768,901M at December 2015 (printed
1,823,357M) and 1,872,027M at December 2017 (1,976,229M). Two digits after a month are now its day
where their year is after the release's: the year row heads, its two periods over two numbers, read
in order. 1,057 6-Ks at 170 filers read such a year after their filing ("December 31" in 469 of
them, "June 30" 327, "Dec 31" 129, "Dec-31" 45); at only CCU's two did it move a figure. The misread
had also ended tables at heads inside them: NexGen's eight quarters print a second block, "Jun 30 |
Mar 31 | Dec 31 | Sep 30" over "2024 | 2024 | 2023 | 2023", and its month row alone, read as
2030-2031, ended the table; as days, neither row alone names another period, and Q2 2024's 13,196
stood against Q2 2025's -86,693 (unanchored). So rule 3 reads a head inside a table as the table's
head is read, the row and those below it before the next data row together. Against the reader
before: 30 6-Ks at 4 filers, 42 figures gained (GreenPower 25, Gentor 16, Algonquin 1: inner heads
"June 30, | March 31," over "2019 | 2019" and "4th Quarter | ... | 3rd Quarter" over "2024 | 2025 |
..." no row alone had named), CCU's 2 another value; none lost. Gold, simulated: 6 quarters gained
(GreenPower's revenue and net income for Q1 FY2021, Q1 FY2022 and Q2 FY2023, as its releases print
them; later MD&As print June 2020's revenue restated, 2,660,188 for 2,272,255), 7 total assets
(GreenPower 6; Algonquin's 14,093.4M at September 2026, its quarters' table agreeing with the 40-F
at December 2025, 14,136.2M), none changed or lost; CCU's December 2015 now agrees with the
1,823,357M gold serves from a later 6-K, its December 2017 with the 20-F gold serves. Gentor's net
incomes reach no gold (no revenue line). Rejected: the day rule alone (NexGen's Q2 2025 net income
left out); keeping the 2030 reading for heads inside a table (a misread holding a rule up).

Finding 168. Dates name English months (statements.py's), and some releases in English write Spanish
ones: SQM's Q4 2024 (0000909037-25-000007) heads its year columns "For the twelve months ended Dic.
31," over "2024 | 2023", so its year (net income -404.4M, revenue 4,528.8M) had no period; América
Móvil's balance sheets head "Sep'16 | Dic'15", so each row's second number stood under no period and
the row was left out (misaligned). Rule 2 now reads the Spanish months English doesn't share,
abbreviated or in full ("Ene.", "Abr.", "Ago.", "Set.", "Dic."; "enero" ... "diciembre"), in the
forms it reads English ones ("Dic. 31, 2024", "31 dic 2024", a cell "Dic'15"); "31 de diciembre de
2024" is no English form and stays unread. Against the reader before: 25 6-Ks at 8 filers read a
date from a Spanish month (Coca-Cola FEMSA 7, Banco Santander 6, América Móvil 4, AXIA 3, Enel Chile
2, SQM, ...); figures move at 3 at 2 filers, 4 gained (SQM's 2024 year; América Móvil's total assets
at September 2016, 1,466,394M, and March 2018, 1,407,964M, beside its December comparatives that
equal its 20-F's years), none lost or changed. Gold, simulated: 2 total assets gained (América
Móvil's), no quarter. SQM's year never reaches gold as a fact (its 20-F's year stands), but 244
reads it: its year less the quarter (-404.4M less 120.1M) is the nine months its Q3 release ties to,
and the 20-F's year (685.1M after moving a 1,089.5M tax charge into 2023) differs, so
gold.quarterly_candidates (244's body over 240's best_facts, inlined on hermes, read-only) leaves
out SQM's Q4 2024 net income, 1,209.6M derived, and changes none of its other 153 quarters.

Dropped in review. An unscaled figure standing for a named "twin" elsewhere in the release (Avino's
earnings-per-share note, Organigram's MD&A): a figure's scale comes from its own table, and
Aeromexico's statement (revenue 1,619, net income 41, no scale named) reads as releases-2 read it,
gold's size band leaving both out. Round 3's owners' forms (net income "attributable to" the
company, the parent or the issuer by name; "Net (loss) income attributable to:" headings; a total
printed alike in two tables letting its owners' lines read): they took owners' lines from
earnings-per-share notes with no scale (GH Research, PagSeguro, Oculis, Telefonica Brasil: 1,000
times too small), one Bradesco share class, Westport's CWI table, and Colliers' and FirstService's
owners' share after the redemption increment while their gold years are ProfitLoss. Rules 6-8's
owners' logic is releases-2's. Which basis gold serves, owners' or total, is a per-company question
(finding 154): the reader is to keep both and gold to pick the basis of the company's XBRL year.
PLDT's net income stays unread: no table gives its revenue, and its owners' line (10,641M) disagrees
with the total its two statements print alike (10,708M); its total assets read, in millions of PHP.

Re-read locally, every stored 6-K (16,196, tables exported from hermes, read-only; each company's
fiscal year end as silver holds it on 2026-12-05): 2,865 change at 430 filers, 7,813 figures. 2,413
are gained; 1,486 the same cell now scaled; 3,589 the same value with its currency read; 111 another
value (36 of them CAE's quarters, finding 163; 43 a total read over its part, finding 166; MKDWELL's
half-year revenue, finding 165; CCU's Q4 2017 total assets, finding 167); 14 a total now the owners'
line releases-2 already preferred; 19 moved to the date the release's statements give the quarter
(ASML 8, Luxfer 6, STMicroelectronics 5); 78 a label's figure giving way to the same quarter's dated
one (ASML 38, Gildan 19, Maxeon 17, Canada Goose 4); 103 lost (44 another entity's, 16 convenience
translations, 10 a joint venture's, 4 unscaled beside a scaled revenue, 29 now ambiguous or
unanchored). Each of stage 1's rules (findings 148, 155, 156) against that stage's reader without
it: the currency merge 607 6-Ks at 101 filers (1,589 figures); the head's currency 135 at 32 (431;
one currency only rather than the first named, 8 at 3); this round's scale forms 133 at 14 (279);
another entity 43 at 10 (137); convenience translations 44 at 9 (133); joint ventures 33 at 6 (59);
unscaled_beside_scaled 2 at 1 (4); rule 3's fiscal quarters, heads inside a table and dated ends
(finding 163) 137 at 22 (159 gained, 14 moved, 78 giving way); finding 164's scale forms 11 at 4 (14
scaled); finding 159's non-GAAP heads 8 at 2 (12 gained, 2 lost); finding 166's totals 61 at 5 (39
gained, 43 another value); finding 165's owners' line attributable to the parent company 22 at 5 (68
gained, 5 giving way to the statements' dates, 1 another value); finding 167's day for a year and
heads inside a table read whole 30 at 4 (42 gained, 2 another value); finding 168's Spanish months 3
at 2 (4 gained). Three-month revenues filed since 2024 with no scale named go from 323 at 78 filers
to 183 at 50; the rest print no scale the reader sees on the lines it reads (Eldorado's and Agnico's
highlights and notes, XP's "(in R$ / mn)" split over two lines, Aeromexico's and Kamada's
statements).

Gold, simulated over both reads with 165's rules (the currency, an open period, the size band with
hermes' XBRL ends and references, a net income or operating income only beside the same 6-K's sized
revenue), then gold.quarterly_rows' derivations over best_facts exported from hermes (year-to-date
chains, fiscal Q4s as the year less nine months or, by 172, less three quarters; one row per end).
releases-2's simulation gives all 1,748 release facts best_facts reads for the 90 companies touched
and all 2,493 of their gold quarters; it makes 34 more, 172 Q4s gold hasn't rebuilt since its
catch-up was paused. With the 22 companies findings 159 and 163-167 add (CAE, Algonquin, Ballard,
HIVE, BioHarvest, ASML, Gildan, Maxeon; Andina, Enbridge, CCU; STMicroelectronics, Thomson Reuters;
Coca-Cola FEMSA, Alcon, Coincheck, EDAP; Brookfield Business Partners, Eco Wave Power, MKDWELL;
GreenPower, Gentor): 2,665 of 2,666 facts and 3,718 of 3,761 quarters, most of the rest ASML's and
Gildan's a day or two from gold's where a label's month end and a 52-53 week date both stand. 1,901
release facts change (stage 1). Quarters gained at 66 companies: 890 reported, 235 derived from
year-to-dates, 10 fiscal Q4s from three quarters; total assets 255 at 49. Changed: SSR's Q3 2017 net
income (1,066K, derived, to the printed 1,067K), Silvercorp's Q3 FY2022 (12.758M to the owners'
9.393M, gold's years being the owners') and so its Q4 (601K to 3.966M), NACG's Q3 2016 operating
loss (342K derived from two releases' year-to-dates to the printed "(0.3)" million), Ero's Q3 2024
net income (40.698M derived across an owners' and a total line to the printed 40.857M). Lost:
Westport's 9 CWI rows; SSR's Q4 2015 net loss and operating loss. With findings 152, 153, 159 and
163-168, against releases-2: 1,375 quarters gained at 82 companies (1,077 reported, 268 derived from
year-to-dates, 30 fiscal Q4s from three quarters), 309 total assets at 61, 56 served quarters
changed, 27 moved to their statements' dates, 11 lost (12 with 244: SQM's Q4 2024 net income), 23
total assets out.

Net income's basis (finding 154). More release net incomes now reach gold on the other basis than
the company's XBRL years (releases-2's owners-first rule, or a total beside an owners' line it
doesn't take): 19 quarters gold would derive subtract nine months on the other basis than the year
(Methanex 9: an owners' nine months from a ProfitLoss year, its Q4 2025 -23.8M where the totals give
-74.2M; IGT 5: total nine months from NetIncomeLoss years, "attributable to IGT PLC" not read; Pan
American 3; ATS 2), and 70 reported quarters are on the other basis than the company's XBRL years
(Methanex 31, IGT 22, Pan American 7, Granite, Viking 3 each, Amdocs 2, Eldorado, Tower 1). Gold
already serves the same today: 116 owners' release quarters at 13 companies whose years are
ProfitLoss (Methanex's 2020, and its Q4 2020 derived across the two).

The catch-up re-reads every 6-K whose reader isn't the current one. A text scope like 216's (the
6-Ks whose tables or text hold a new form, tried as a function) took 121 s over the 16,196 and named
7,388 of them at 635 of the 981 release filers, each rewritten with a new `read_at`: those filers'
gold due and their histories replayed. Instead parser-index keeps a read whose figures an earlier
reader read alike: relabelled, `read_at` kept, nothing due. The catch-up then reads all 16,196
(16-18 minutes over four hourly runs) and rewrites only the 2,872 whose figure rows change from
releases-2's (1,368 of them only for a currency now named): 431 filers' gold due; about 2,886 at 434
against hermes' stored rows, which still hold 164 releases-1 reads (BrasilAgro's 4Q18 and 3Q20 among
them, served at the wrong quarter until this re-read). It ships paused. On hermes gold and known are
paused at 165 while gold's rules are at 225, so every company is rebuilt anyway: the owner unpauses
`releases` before that rebuild, which then takes releases-3's figures in one pass. The budget is in
the migration's header. Tests: `services/parser/tests/test_releases.py` (fixtures/releases, as
stored on hermes: Wheaton, Tower, Equinox, Descartes, NexGen, Orion, Galiano, Aeromexico, ParaZero,
Kamada, SSR Mining, Foresight, XChange, Westport, Lithium Argentina, Harmony, Dr. Reddy's, Ellomay,
Sify, PLDT, TC Energy, Materialise, GH Research, Sigma Lithium, Integra, Genius Sports, CAE, ATS,
ASML, Andina, Enbridge, Algonquin, STMicroelectronics, Thomson Reuters, Coca-Cola FEMSA, Alcon,
Equinor, Brookfield Business Partners, BBVA, CCU, GreenPower, SQM, América Móvil) and
`test_releases_db.py` (Wheaton through the catch-up as hermes stores it under releases-2).

### 238_release_currency.sql

A results release read in a currency the company had left (finding 152, the final re-survey,
2026-12-04). 165 reads a release figure naming no currency in the company's reporting currency,
which 056 takes from its latest report, and a bare `$` at a company reporting in a dollar currency
as that dollar. A company that changed presentation currency had its earlier releases read in the
new one: Standard Lithium's 2022-23 total assets, printed in Canadian dollars, as USD; OR Royalties'
2022-24 quarters (`$`, Canadian) as USD; Fresenius Medical Care's first half of 2016, in dollars, as
EUR. `gold.usable_facts` now reads such a figure only where the company's XBRL report filed nearest
before the release's day (none before: the first after; none at all: the company's currency) is in
the company's currency, a report's currency being the most of its money facts (056's tie-breaks);
a bare `$` only where that report isn't in another dollar. Nothing is converted.

Measured on hermes (2026-12-04, read-only, the body inline beside 194's and 225's over all 836
companies with a release figure, on releases-2's figures): 55 quarters at 14 companies leave gold
and none is added or changed. By each release's own words ("expressed in ..."): no currency named,
38 at 13, 26 wrong (Vizsla Silver, Integra, TRX Gold, Standard Lithium, Profound Medical, Sigma
Lithium's 2024, Altamira (francs), Fresenius, Vision Marine) and 12 right (XORTX 7, Silver North 2,
Canagold, NovaBridge, Sigma's 2025-09-30: the release in the new currency before a report says so,
or the reports' tags in another); `$`, 17 at 2 (OR Royalties' 14 wrong, Sigma's Q1 2025 3 right).
The survey on served gold counted 25 wrong, Fresenius among them; Vision Marine's total assets of
2024-11-30 (CAD, as its 6-K reports were until July 2025) is the 26th here. The right ones are a
known cost: the rule has nothing better than the nearest report until the release itself says its
currency. 237's paused re-read (releases-3, 1,761 6-Ks) reads a figure naming no currency or a bare
`$` beside one currency as that currency, so these counts shift once its catch-up has run:
re-measure then.

Rules version 238, scoped like 165: a company built at 225 is stamped 238 unless it has an
undeclared release figure and XBRL reports in more than one currency (53 of 8,142, every changed
company among them). On hermes no company is built at 225 yet (gold and known at 165), so the
owner's one rebuild takes this too; the set alone is gold ~3 min, known ~25-30 min (1,210 replay
dates). Backout `db/backout/release_currency_238.sql` (194's `usable_facts`). Tests:
`tests/golden/test_release_currency.py` (stored companyfacts and release reads of Integra, Sigma,
OR Royalties, Aduro and Pembina through `refresh_gold`) and `test_reference_set.py` (no change
without release figures).

### 239_release_bases.sql

A fiscal Q4 across two bases (finding 151, the final re-survey, 2026-12-04). Where a company's nine
months are a release's figure, gold's fiscal Q4 was the annual report's year less them. Equinox
Gold's 40-F states 2025 revenue for its continuing operations, 1,817.2M; its Q3 release's nine
months, 1,721.4M, hold operations it sold since, so Q4 read 95.8M where its Q4 release prints
681.4M. A release that prints a metric's year and fourth quarter in one table proves which nine
months belong to that year. `gold.release_years` lists those tables (filed by the day asked; any
currency: a year in another currency or scale never matches), each figure with its scale and whether
the table names it, and `gold.release_basis_ratio` says how far the nine months they imply (year
less quarter) are from those gold subtracts, each side at its own scale: a figure whose table names
its scale is in units already, one that names none is at its pair's named scale, and where neither
names one both are at the scale that makes the table's year gold's within 0.5%. Past 2%,
`gold.quarterly_rows` derives no Q4 there, from a year-to-date or from three release quarters
(172's path). Another metric of that company-year whose nine months are the same release's has the
same problem with nothing of its own to show it, so its Q4 goes too where no release table gives
that metric's year and quarter; one a table gives is tested by that table alone. The quarter is a
gap; the year stands. Two shortcuts were refused: Q4 as the year less the release's implied nine
months (a figure no filing prints), and the release's own Q4 where XBRL has the year (it isn't on
the 40-F's basis either).

Measured on hermes (2026-12-04, read-only, the bodies inline beside 238's `usable_facts` and 225's
`quarterly_rows` over all 836 companies with a release figure, on releases-2's figures): 14
quarters at 6 companies become gaps, none is added or changed, each wrong against what the company
prints: Equinox's 2025 revenue, operating income (127.8M; its 40-F 292.5M) and net income (187.5M;
197.5M) and its 2020 net income (65.3M; 89.7M) and operating income (19.4M; 48.2M); Jumia's 2023
revenue (46.7M; 59.4M) and operating income (-0.6M; -4.5M); Riskified's 2021 net and operating
income; Teekay Tankers' 2024 net income, revenue (351.1M; 258.4M) and operating income;
MakeMyTrip's Q4 fiscal 2016 revenue (98.0M; 88.0M); Maxeon's Q4 2024 net income (-151.9M from three
quarters; -106.0M). Unchanged: Jumia's 2023 net income (its own table agrees), Equinox's 2020
revenue, Agnico, Pembina, Grab (its release's net income for the year is all holders', so no scale
makes it the 20-F's and nothing is tested; finding 10 decides that quarter's value), CAE, MindWalk,
TSMC, Nexa. Withholding every metric of such a company-year was measured and not shipped: it also
took MakeMyTrip's fiscal 2016 operating income, right as its release prints (the reader lost that
table's sign, so it proves nothing). Today all 882 same-table pairs are named alike (781 both, 101
neither) and at one scale, so reading each side at its own scale changes nothing against one scale
for the pair; it matters once 237's re-read names a scale on one side of a pair only, where trying
every scale on a figure already in units would make a wrong proof.

`ops.check_financials` names each such quarter: `series_gap`, info, detail `reason:
'release_basis'`, the quarter, the year's tag and the report gold would subtract from (221's
version of the year, as `quarterly_rows` picks it: Equinox's 2020 operating income cites its 40-F
filed in 2021, 0001193125-21-092795, and Riskified's 2021 its 20-F of 2022, 0001851112-22-000006,
not the later reports `gold.best_facts` reads), the release (`accession_no`), the ratio and, where
another metric's table proved it, `basis_metric` (never values). It finds them as `quarterly_rows`
does, with its tests (a quarter that can't be negative below zero; a year and nine months, or three
quarters, of opposite signs; 172's shape), so a hole another rule leaves is never named
`release_basis` and never silences 196's finding; 196's contiguity `series_gap` leaves the hole it
explains to it (226's named Jumia's 2023 Q4 revenue and operating income at Q1 2024). Simulated over
239's rows at the 113 companies with a same-table pair: exactly the 14 quarters, with those
accessions. query-api groups the reason apart (`notes.py`); the web words it ("fourth quarter left
out", `company/notes.ts`; the screener's `series_gap` label).

The counts are on releases-2's figures. 237's paused re-read (releases-3, 1,761 6-Ks) reads "M$"
units cells, so Equinox's tables become named, and more scales and owners' shares besides: it
shifts them; re-measure once its catch-up has run.

Rules and check version 239, scoped like 165: a company built at 238 or checked at 226 is stamped
239 unless it has a release table giving a year and a quarter (113 of 8,142, every changed company
among them). On hermes no company is built at 238 yet (gold and known at 165), so the owner's one
rebuild takes this too (gold ~8.1 h, known ~82-101 h); the set alone is gold ~7 min, known ~1.2-1.5
h (3,566 replay dates), and its check. `quarterly_rows` timed inline on hermes: 8.6-9.2 s over 8
large US filers (225's 9.3-9.4 s), 1.75 s over 8 release filers (225's 1.67 s). Backout
`db/backout/release_bases_239.sql` (225's `quarterly_rows`, 226's check; the two helpers dropped).
Tests: `tests/golden/test_release_bases.py` (stored companyfacts and release reads of Equinox,
Jumia, Pembina and Grab through `refresh_gold` and `rebuild_known`; 226's check as a temporary copy
beside 239's on Jumia's hole) and `test_reference_set.py` (no change without release figures).

### 240_release_net_income.sql

A results release's net income on another basis than the company's years (finding 154, the final
re-survey, 2026-12-05). 165 reads a release's net income whatever line it is: the reader takes the
line "attributable to" the owners where a table prints one (`silver.release_figures.attributable`),
else the table's net income, which is often the total. Gold's years are one basis. Mixed, a quarter
is on the wrong basis and a fiscal Q4 (the year less nine months) on neither: Methanex's 40-Fs give
ProfitLoss alone, its releases "Methanex Corporation shareholders", so its Q4 2020 read 4,531,000,
2020's total (-125,327,000) less nine months of the owners' share (-129,858,000). Grab and Magna go
the other way (Grab's Q4 2024 read 64,000,000, the owners' year less nine months in total; Magna's
Q3 2023 417,000,000 where its release prints 394,000,000 attributable to Magna).

Such a figure is left out, never converted or swapped for another line, where its basis differs
from its year's and the company's non-controlling interests are material. The year is best's net
income year holding the figure's end (else the nearest). The evidence is the company's own XBRL,
`gold.minority_shares`: a total and the owners' share as one filing gives them side by side (net
income for a year, else equity at the year's end), the latest such filing's. Two filings' figures
never pair (GFL's 2020 owners' share changed between its 40-Fs), and a pair of one size and opposite
signs is a sign slip, no evidence (Grupo Simec's later 20-Fs). Material is the pair more than 2%
apart; with no pair nothing is left out. The year's basis is the side of its net income pair its
value is (within 0.5%), else its tag's (ProfitLoss the total; NetIncomeLoss and the owners' IFRS
tags the owners' share): KNOT Offshore's 2017 is tagged NetIncomeLoss in later 20-Fs at the value
its first gives as ProfitLoss. A line the releases prove is kept: the same label and basis giving
twelve months within 0.5% of best's year in a year whose pair is more than 2% apart, and never
otherwise in one (SQM's "Net Income" sits below its minority interest and is the owners' share).
The period becomes a gap and the year stands.

Measured on hermes (2026-12-05, read-only, inline beside 238's `usable_facts`, 225's `best_facts`
and 239's `quarterly_rows` over the 705 companies with a release net income figure, on releases-2's
figures): 380 release figures at 70 companies leave `best_facts`, and 314 quarters at 60 companies
leave gold (234 release quarters, 80 derived); none is added. Against what each release's tables
print (34 figures settled by hand): 252 quarters right, 23 on the other basis but within 1% of it
(GFL 5, Glass House 5, Magna 4, ...), 22 wrong, 17 not settled either way (one line printed:
Adecoagro 5, Ambipar 2, Waldencast 2, ...; 3 derived quarters with no one release figure behind
them). The wrong are two patterns. 13 at 5 companies are a line without "attributable" whose value
is the owners' share: Telefonica's summary "Net Income" 7, Inter's "Net income" below its interests
2, Buenaventura's "Net Income (2)" 2 (236.9M, the owners' 236,927,000 beside 244,426,000 in total),
Eldorado's and BrasilAgro's 1 each. 9 at 6 are periods without interests in a year with them, the
line on both bases (TOYO 3, Edenor 2, Hudbay, Galiano, Glass House, Stellantis 1 each). So 45
quarters are a known cost, up to 17 more: the cost of judging materiality on the year and trusting
the line's label. Neither alternative measured is clean (the interests against the sum of the
year's quarters would serve 4 right figures again to save 5 near ones; the interests material in
two years, 2 right ones to save TOYO's 5). Kept on another basis: 1,056 of the 3,328 release net
income figures `best_facts` reads, 538 with evidence of 2% or less (Pan American, 0.2%), 508 with
no XBRL pair, 10 by proof (SQM).

Derived rows follow the quarters (`gold.derived_rows`, unchanged): 852 at 59 companies go
(quarterly net margin 312 and net income growth 156; TTM net income 158, net margin 158, net income
growth 47, ROE 21), none is added, and 30 at 6 companies change. Seven TTMs at a fiscal year end
were a sum of four quarters, one or more now left out, and become the year as the company states
it (040's stated year, the figure gold serves as the annual row); 23 ratios read them (net income
growth 10, ROE 5, net margin 4, payout 4). Each moves to the printed year on the year's basis
(table below). 88 more rows at 17 companies keep their value and change provenance as the quarters
under them go (`source_accessions` 85, `inputs` 34, `ingested_at` 80, each earlier): Magna's 2024
TTM payout and ROE cite its 40-Fs alone, no longer three 2024 releases beside them, and their
`ingested_at` moves from 2026-11-26 to 2026-10-20. So 118 derived rows change in place.

| TTM net income | without 240 (sum) | with 240 (stated year) | why |
|---|---|---|---|
| Magna 2017 | 2,206,000,000 | 2,196,000,000 | its four quarters left out; the sum held the year as first filed (0.45% off, under 221's 1%), the stated year is its 2018 40-F's |
| Ambev 2019 | 11,867,250,000 | 11,780,000,000 | Q1's total (2,749,100,000) left out of a year of the owners' share |
| Hudbay 2023 | 66,367,000 | 66,400,000 | Q1 left out; the quarters' rounding |
| Telefonica 2023 | -891,000,000 | -892,000,000 | the releases' rounding |
| United Breweries 2024 | 176,544,546,000 | 176,544,797,000 | the releases' rounding |
| United Breweries 2025 | 137,292,706,000 | 137,292,684,000 | the releases' rounding |
| Televisa 2019 | 6,106,832,000 | 6,106,813,000 | the releases' rounding |

Releases-3 (237's paused re-read) is estimated from its survey at about 460 non-annual figures at
51 companies, 184 of them new (Methanex's 2017-2026 releases, its Q4 2025 among them; Brightstar
Lottery's, which only releases-3 scales; Kinross), 78 of them equal on both bases that period:
re-measure once its catch-up has run.

`ops.check_financials` names each period: `series_gap`, info, reason `release_net_income`, with
the release, the months, the line (`owners` or `total`), the year's tag and report, the evidence
kind and the interests' part (never values); a quarter gold can no longer derive (a longer figure
less one left out, or 172's year less three quarters with one left out) carries `derived`,
`of_months` and `less_months`. 196's contiguity gap leaves those holes to it. Simulated over the 70
companies (240's `best_facts`, 239's `quarterly_rows` over it as gold): 329 findings, every one of
the 314 quarters named at its end (73 as derived), 15 more a half-year or nine months left out with
no quarter lost. A first draft named any quarter a longer figure ended 80-120 days after a figure
left out; 8 of its holes had no quarter before 240 either (a Q2 inside nine months, a Q3 inside a
year), so a derived hole now needs the figure to start with the longer one, or 172's three quarters
all there but for it. query-api groups the reason apart (`notes.py`); the web words it
(`company/notes.ts`; above 100%, where the total and owners' share differ in sign, it says so).

Rules and check version 240, scoped like 165: a company built or checked at 239 is stamped 240
unless it has a release net income figure and one filing gives a total and owners' share more than
2% apart, not a sign slip (320 of 8,142, every changed company among them); gold ~20 min, known
~3.3-4 h for the set. Hermes has applied through 236, so 238, 239 and 240 deploy together and their
stamps chain: of the 75 companies built at 225 and checked at 226, gold ends at 240 for 72 (239,
238 and 225 one each), the check at 240 for 72 (239 for 2, 226 for 1), none of the 72 among the 70
240 changes; every other company stays at 165/167 until the owner's rebuild. `best_facts` timed
inline, twice each: no measurable cost (7.98 and 8.13 s over 8 large US filers, 225's 7.99 and 7.97
s; 1.73 and 1.65 s over 8 release filers, 225's 1.66 and 1.65 s). Backout
`db/backout/release_net_income_240.sql` (225's `best_facts`, 239's check; `gold.minority_shares`
dropped). Tests: `tests/golden/test_release_net_income.py` (Methanex, Grab, Magna left out and
named; Pan American and Teekay kept; 225's `best_facts` as a temporary copy beside 240's; its
fixtures' TTM sums equal their stated years, so none of the seven changes is in them),
`test_minority_evidence.py` (GFL's 2020, whose 20-F and 40-F figures never pair; Grupo Simec's
sign slip, no evidence; KNOT Offshore's 2017, its year's basis read from its value: all their
release net income kept), `test_release_bases.py` (Grab's Q4 2024 net income now absent) and
`test_reference_set.py` (no change without release figures).

### 241_q4_as_filed.sql

A fiscal Q4 from three quarters took the latest year (finding 160, the final re-survey,
2026-12-05). Where a company's nine months are three quarters (6-K releases, or quarters with no
year-to-date), gold's fiscal Q4 is the year less them, and the year was the latest filing's. A year
a later annual report restated is on another basis than quarters filed before it. GSK's 2023 20-F
restated 2021 for the Consumer Healthcare demerger (revenue 24,696M where its 2022 20-F gave
34,114M) while its releases' quarters hold Consumer Healthcare: Q4 2021 read 109M of revenue and
-949M of operating income; its Q4 release prints 9,527M and 895M.

`gold.quarterly_rows` now takes, for such a Q4, the year as the first annual report gave it
(221's per-tag `year_versions`, the annual forms first), when no version of the year was given on
or before the latest of the three quarters' filing dates and that version is not 0, not the
year negated, and leaves no negative Q4 of a metric that can't be negative where the latest year
left none. Otherwise 172's rule stands: a year whose quarters were recast after it (Pediatrix's
2023 SG&A, recast in its 2024 10-Qs, would read 224.9M on two bases from the year as filed) keeps
the latest year. The year itself, and the TTM at its end, stay the latest filing's: only the
quarter's arithmetic is on one basis. The Q4 cites the annual report whose year it used. A year
re-tagged rather than restated has no versions (221's are per tag; ASML's IFRS 15 revenue, finding
162) and keeps 172's Q4.

Measured on hermes (2026-12-05, read-only, the body inline beside 239's over 240's `best_facts`,
every company with a release read, 838, and 400 others drawn at random): 15 quarters at 7
companies change, 12 in value and 3 appear, none goes, none of the 400 others. GSK's four equal
its releases' printed Q4 and Nexa's Q4 2023 operating income (-78.36M) its release's -78.4M; the
rest are the first annual report's year less quarters on its basis (Televisa's Q4 2020 revenue
27,782.6M MXN for 1,101.2M, ASML's Q4 2016 and 2017 net income 523.9M and 643.5M for 609.8M and
591.7M, Brightstar Lottery's Q4 2023 revenue 1,130M and operating income 256M for 7M, Edenor's Q4
2017 revenue 6,763.6M ARS for 43,321.0M, Entree Resources' Q4 2015 D&A). `gold.derived_rows` over
both: 47 rows change value, 20 appear, none goes, 36 change provenance only. Timed inline: no
measurable cost.

Rules version 241, the check unchanged (240). Not scoped: a safe set (a release read, or a year a
later filing changed with no nine months beside it) holds 4,442 of 8,147 companies, so every
company built at 240 rebuilds (on hermes the 72 the 238-240 chain stamps 240; gold about 1 min,
known about 1.6 h); the rest wait at 165 for the owner's full rebuild. Backout
`db/backout/q4_as_filed_241.sql` (239's `quarterly_rows`). Tests: `tests/golden/test_q4_as_filed.py`
(GSK's Q4 2020 and 2021 revenue and operating income equal its releases', cited to the 20-F that
gave the year first, the year and its TTM the restated 24,696M, 239's body as a temporary copy
reading 109M; Pediatrix's recast quarters unchanged from 239's).

### 243_measuring_units.sql

IAS 29: no figure from two filings in different measuring units (finding 161, the final re-survey,
2026-12-05). A company reporting in the currency of a hyperinflationary economy states every figure
of a filing, earlier periods included, in that currency's unit at the filing's own period end. Two
filings' figures are then in two units, and gold serves each period as its latest filing states it,
so a series and anything derived across filings mixed them. Turkcell's 2023 revenue growth read
116.5% (its 2025 20-F's 2023, 202.4bn December 2025 lira, over its 2023 20-F's 2022, 93.5bn December
2023 lira; the 2023 20-F's own pair is 14.6%). Edenor's Q4 2024 revenue reads 1,275,070M: the 2025
20-F's 2024 in December 2025 pesos less its Q3 2024 release's nine months in September 2024 pesos.

`gold.measuring_units` holds the currencies and the day IAS 29 applies from: ARS for periods ending
on or after 2018-07-01, TRY on or after 2022-06-30. 13 companies on hermes report in them. 241's
`gold.quarterly_rows` is renamed `gold.quarterly_candidates`, unchanged. The new `gold.quarterly_rows`
serves its rows less each one made from more than one filing in such a currency where one of those
filings was filed on or after the day (the cited filing's date, or any of them in `silver.filings`).
That covers a fiscal Q4, a quarter less a year-to-date, and a gross profit from two filings.
`gold.derived_rows` (221's body) does the same to TTM sums and to the ratios, growth rates and amounts
it computes; 176's one-filing EPS pairs stay. A figure from one filing stays, as do two filings both
filed before the day. Nothing is converted or substituted.

The cost is that two filings in one unit by chance are left out too: Telecom Argentina's 6-K/A and
6-K of 2026-02-10 both state 2024 in September 2025 pesos (9 quarters). A filing's unit isn't in its
data: its report date is the period's, not the unit's.

The check: `ops.check_financials` (240's body) names each quarter left out as a `series_gap`, info,
reason `measuring_unit`, with the currency, the filing gold would cite and the others
(`quarter_accessions`). It finds them as `quarterly_rows` does, from `gold.quarterly_candidates` at the
companies with a quarter in such a currency, and 196's contiguity finding no longer names the same
hole. A restatement filed on or after the day carries `measuring_unit`: Turkcell's 64.77% across its
2023 balance sheet is the size of Turkey's 2023 inflation, and Edenor's 31.55% across its 2024
balance sheet the size of Argentina's 2025. The Query API ranks those minor and groups them apart
from corrections.

Readers get the `measuring_unit` data note: `gold.measuring_unit_companies(text[])` is read time,
under gold's RLS, and gives each company's currency, day, and first and last period end since. It is
on the company page only, always a note, and cites no filing. `query_api/per_share.py` rule 6 derives
no Q4 or TTM EPS from more than one filing in such a currency. It changes nothing served today: no
such company has three quarterly EPS and a year in gold.

Measured on hermes (2026-12-05, read-only, inline: 241's quarters over 240's `best_facts` and the live
`derived_rows` over them, against item 2's rule) over the 13 companies:
- 61 quarters at 5 companies leave: Grupo Galicia 22, Telecom Argentina 18, IRSA 8, Edenor 7,
  Cresud 6. 5 quarters made from two filings both filed before 2018-07-01 stay.
- 405 derived rows go: ROE 109, revenue growth 80, net debt 76, net income growth 71, operating
  margin 16, net margin 13, payout 12, debt to equity 10, cash and investments 10, FCF 4, FCF
  margin 4. None is added.
- 1,646 quarters and 3,124 derived rows stay.
- No measurable cost, timed inline (four runs each): 12.3 s both ways for 8 US companies, 2.7 s
  against 2.5 s for the 13.

Known: the check's 239 reconstruction (the `basis_q4s` quarters path) still reads the latest year,
not 241's year as filed. On hermes no quarter went or appeared on the basis rule, so the effect today
is none. It is left for a check change of its own.

Rules and check version 243. Scoped: a company built at 242 (gold, known) or checked at 240 is stamped
243 unless gold holds a quarter or a year of it in such a currency (13 on hermes). The catch-ups stay
paused for the owner's one rebuild. Backout `db/backout/measuring_units_243.sql` (241's
`quarterly_rows`, 221's `derived_rows`, 240's check; it drops the new function and table).

Tests:
- `tests/golden/test_measuring_units.py`: Edenor's companyfacts to 2024 and its release reads as
  hermes stores them. Q4 2024 revenue is 630,489M in `quarterly_candidates`, and absent from
  `quarterly_rows` and gold. The releases' own quarters and the 20-F's TTM year stay. No Edenor row
  comes from two filings. The check's finding and the note's row. GSK is unchanged.
- `services/query-api/tests/test_measuring_units_db.py`: through Store under RLS.
- `test_notes_api.py` and `test_per_share.py`: rule 6, on JPMorgan's recorded inputs read as pesos.
- Web: `company/notes.test.ts`.

### 244_release_year_change.sql

A fiscal Q4 across a year changed after its release (finding 169, the final re-survey,
2026-12-05). 239 leaves out a fiscal Q4, the annual report's year less a release's nine months,
where a release table printing the year and the quarter implies other nine months. It tested only
a table whose year is gold's within 0.5% at its scale: one whose year differs was taken for
another currency or scale. A year the annual report changed after the release is such a table.
SQM's Q4 2023 release prints 2023 net income 2,012.7M and the quarter 203.2M, exactly its Q3
release's nine months, 1,809.5M; its 2023 20-F, filed after a Chilean court ruling, gives the year
as 923.2M (a tax charge of 1,089.5M its releases put in Q1 2024), so gold's Q4 read -886.3M.

`gold.release_year_change` measures, over the nine months gold subtracts, how far its year is from
such a table's year, where the table's year less its quarter is those nine months within 2% (the
tie makes the table comparable: it is in gold's currency and scale) and its year isn't gold's.
Past 2%, 239's margin, `gold.quarterly_candidates` derives no Q4 there, from a year-to-date or
from three release quarters. It proves the metric's own quarter only: 239's spread to the
company-year's other metrics stays 239's (SQM's charge is net income's alone). The quarter is a
gap; the year and the TTM at its end stay the annual report's; nothing is substituted.
`ops.check_financials` names each such quarter as 239 does (`series_gap`, info, reason
`release_basis`) with `year_change` in place of `ratio` and no `basis_metric`; the web words it
apart ("its year isn't the annual report's: the year changed after the release").

Measured on hermes (2026-12-05, read-only, 243's `quarterly_candidates` inline against 244's at the
116 companies with a release table giving a year and a quarter, on releases-2's figures): 11
quarters at 9 companies leave gold, none is added or changed, each a quarter of two years that
disagreed with the company's printed Q4 by 5% to nine times. SQM's Q4 2023 net income; Ferroglobe's
Q4 2017 operating income (-1.6M; its release 25.0M); years restated under another basis or tag
(Celestica's 2022 net income under U.S. GAAP, Teekay Tankers' 2022 and 2023 revenue under
us-gaap:Revenues, VTEX's 2024 net and operating income); Yalla's 2023 net income (gold's year
another line than the release's); and a total year less owners' nine months, the smallest the
rule takes (Pan American Silver's Q4 2016 and 2017, 2.2% and 3.5% of the nine months; Senstar's Q4
2015, 5.6%). Kept below 2%: audit-sized changes (Gogoro, Televisa's 2019 operating income, ASML's
2016-2017 revenue, Yalla's 2024-2025: 0.8-1.9%). The restated-under-another-tag years are finding
162's (221's year versions are per tag): once versions span tags those Q4s come back, the year as
first filed less the nine months. SQM's Q4 2024 net income (1,209.6M; its release 120.1M) is the
same case with its release's year unread until releases-3 (finding 168, "Dic. 31"); 237's
catch-up shifts these counts, so re-measure after it. Timing in the migration's header.

Rules and check version 244, scoped like 239 (a company at 243 without such a table is stamped
244). Backout `db/backout/release_year_change_244.sql` (243's bodies; the function dropped).
Tests:
- `tests/golden/test_release_year_change.py`: SQM's and Ferroglobe's companyfacts and release reads
  as hermes stores them. 243's body as a temporary copy reads -886.3M and -1.6M. 244 leaves both
  out, keeps their revenue and the TTM year, and the check names each with its year_change.
- Web: `company/notes.test.ts`.

### 245_sign_slips.sql

A figure that can be either sign, read from a later filing that slipped its sign (finding 158, the
final re-survey, 2026-12-05). `gold.best_facts` reads a tag's figure from its latest filing, so a
later filing's comparative with its sign slipped replaced the right one. Covenant's 10-K of 2013
gives 2011's quarters with every net income sign slipped beside the right EPS (Q1 2,464,000 beside
-0.17, Q3 11,213,000 beside -0.76); gold's 2011 quarters summed to a profit of 14,267,000
(production's TTM, on 165's rules), the loss every 10-K prints. Bionano's 10-K of 2019 gives 2017's
quarters positive with no EPS beside them; they summed to a profit of 23,365,364, the loss both its
filings print. Banco Santander Chile's 20-Fs give 2021's owners' share as -842,467M beside a total
of 852,428M and EPS of 4.47. A slip and a restatement both change a sign; what tells them apart is
the filing's own word on the figure's sign: net income's EPS beside it, EPS's net income, the rest
the arithmetic of the filing's own statement.

The rule is `gold.best_facts`' alone (the one picker), and judges ten metrics: net income, EPS
(basic, diluted), pretax income, income tax, the three cash flows, the change in cash and equity.
Each figure gets its filing's word on its sign (1 its sign, -1 the other, 0 none or both; none for
a zero or a results release figure): net income, the filing's EPS for the period (none where the
common holders' share has the EPS's sign and the figure isn't that share: preferred dividends; none
either where another of the filing's net income lines gives the figure at its size with the other
sign, outside (c)'s pair: the filing says both, and such a figure is no twin in (a). PolyPid's
20-Fs of 2022 and 2023 give 2021's net loss of 42,601,000 beside a common holders' share of
42,601,000 and their losses per share unsigned: at the EPS's word every net loss of 2021 gave way
to the common holders' share; none either from a filing whose EPS is unsigned: none of it negative,
and every net income line of its own period negative beside a positive EPS (one line of the other
sign tells nothing: Banco Santander Chile's 20-F of 2024 gives its own 2023's owners' share slipped
beside a total 2.4% larger), and from any filing of such a company with no EPS negative. Oramed's
10-K of 2015 gives fiscal 2014's net income, pretax income and tax slipped whole beside 0.62, and
its own year's loss of 7,232,000 as 7,232,000 beside 0.67; its 10-Ks of 2014 and 2016 give the
losses beside the same EPS: read as signed, the slipped figures alone had their word); EPS, the
filing's common holders' share (its numerator) where the filing gives one of one sign that no
filing gives at its size (within 0.5%) with the other, but never a positive share where any of the
filing's net income lines (NetIncomeLoss, the owners' share, ProfitLoss) is a loss (preferred
holders' claims make a profit a loss to the common holders; a positive share beside a loss is the
loss given unsigned: Microbot's 10-Q of 2017 gives Q1 2016's as 166,000 beside a loss of 276,000
and EPS of -0.01), else its net income (Binah Capital's 10-Q of 2026 gives H1 2025's EPS
of -0.02 beside net income of 378,000 and a common holders' share of -385,000: by its net income
alone that EPS was against its word, and its 10-Q of 2025's 0.02 read; Kite Realty's 10-Qs give H1
2015's common holders' share as 9,677,000 and -9,677,000, so their net income lines say, and the
10-Q of 2016's -0.12 gives way); pretax income and income tax, whether pretax less tax is one of
the filing's net income lines (NetIncomeLoss, else the owners' IFRS share; or ProfitLoss), the
figure as given and not negated (1) or negated and not as given (-1), within 0.5%; a cash flow and
the change in cash, whether the three flows add to the change; equity, assets less liabilities
(within 0.5% of assets). An input whose tags disagree in the filing gives no word. Then, among the
figures of a metric, unit and period:

- (a) a figure another gives at its size (within 0.5%) with the other sign is not read where its
  own word is the other sign (Covenant), nor where it has none and some figure of the other sign
  has its filing's word and none of its own sign has (Bionano's Q3 2017, 5,085,452 with no EPS,
  against its 10-Q's -5,085,452 beside -1.74). A later filing that corrects a slip stays (Grupo
  Simec's 20-F of 2024 gives 2021's owners' share beside its EPS, its 20-Fs of 2022 and 2023 the
  other sign beside the same EPS). Both with their filings' word: the latest stands (a restatement,
  or a slip whose EPS slipped with it: Puma Biotechnology's 10-K of 2018). Neither: the latest
  stands too, nothing tells which. Every figure against its own word: none is read (Capstone's
  2017 EPS).
- (b) nor a figure of a tag from a filing that slipped the tag's sign for another period (a), where
  its own word is the other sign or, for a period before the filing's own, where it has none and
  another filing gives it with the other sign (the earlier stands: Aflac's 10-K of 2012 gives
  2010's quarterly tax negative, its 10-K of 2011 positive) or none does but the filing slipped two
  periods or more of its kind (quarter, year to date, year, balance sheet date) ending within a
  year of it: such a table slipped whole (Bionano's 10-K of 2019 gives 2017's Q1, Q2 and Q4
  positive too, which no other filing gives, beside its Q3 and 2018's slipped). One slip says
  nothing of a figure no other filing contradicts: IEH's 10-K of 2024 slipped fiscal 2022's tax and
  gives fiscal 2021's provisions rightly. The filing's own period without a word stays: a later
  filing gives it again and (a) judges it then. A quarter left out may still be derived (Covenant's
  Q4 2011 and Bionano's Q4 2017: the year less nine months). Measured alone (2026-12-05, 240 of the
  companies 245 changes, with and without (b)): it changes 310 figures at 101 companies (151 left
  out, 40 the other sign's figure, 80 the same value from another filing, 39 another value). Of 71
  sampled against the filings' printed tables, 34 right, 3 wrong (IEH's tax for its quarter to
  December 2020, a printed provision of 307,800, and two EPS of -0.01 printed beside them,
  Capstone's 2018 and TotalEnergies' Q1 2020, left out), 2 neither (Abeona's Q2 2022 EPS: the first
  filing's -2.08 for the restated -1.36; Advanced Oxygen's fiscal 2015), 32 no table tells. Leaving
  out every earlier period without a word, as its first version did, changed 69 figures more at 42
  companies: of 24 sampled, judged by the statements' arithmetic, about 15 wrong and 2 right (IEH's
  fiscal 2021 provisions: pretax income less each is the net income printed; Avino's Q1 2021 pretax
  loss, (2,244) + 426 = (1,818); Lexaria's September 2021 net loss as printed). For income tax
  alone (the 45 companies whose tax differs between the two versions) that wider rule changes 41
  figures at 24 companies (33 left out, 8 another value): 14 right (Medallion's 2017 benefits,
  Invesco's half of 2012) and KBR's 2007 likely, 15 wrong (IEH's fiscal 2021, ImmuCell's half of
  2010 beside its slipped net income), 1 neither, 10 no table decides. Tax keeps the narrower rule
  too.
- (c) an owners' line (NetIncomeLoss, else the IFRS owners' share) and the total (ProfitLoss) that
  one filing gives a period with opposite signs within 2% (240's sign slip pair) are twins for (a),
  and their words are the filing's EPS and arithmetic together, never the EPS alone: the EPS can
  slip with the total (Forrester's 10-K of 2021 gives 2019's owners' line as -9,570,000 beside a
  total of 9,570,000 and EPS of 0.52, a year of losses; PolyPid's 20-Fs give their losses per share
  unsigned). Where pretax income less tax (none where the filing gives no tax) is the total as
  given and the EPS has its sign, the owners' line slipped (Banco Santander Chile's 20-Fs of 2023
  and 2024: 2021's owners' share -842,467M beside a total of 852,428M, pretax 1,074,092M less tax
  221,664M, EPS 4.471); the total negated and the EPS the owners' sign, the total slipped; else
  neither has a word. The same figure in another filing with no word of its own is the same slip
  (Santander's 20-F of 2022, no pretax income beside it). Where no filing gives the owners' line
  right, the year is the total (0.5-2% apart: 240's limit for interests that don't matter). An
  unsigned EPS gives the pair no word either: EoCene's 20-F of 2025 gives 2022's total as
  17,900,000 beside the owners' -17,866,000, pretax income 17,866,000 and EPS 127.8, its 20-F of
  2023 every line a loss (-17,900,000 and -17,866,000) beside 0.71; the owners' line stands, as
  before.

Nothing is negated or computed; the rule runs beside 222's scale vote and 224's tag windows, and
as of a day (`p_as_of`) on what was filed by then. The gate (167) can't tell a sign:
`silver.printed_value` applies the inline XBRL `sign` attribute, the attribute that slips.

Measured on hermes (2026-12-05, read-only, 240's body beside 245's inline, with 244's
`quarterly_candidates` under 243's `quarterly_rows` and `derived_rows` over each, over the
companies that can change: 2,035 with a figure of the ten metrics silver gives at one size with
both signs, `usable_facts`' loss EPS copies and finding 172's; every company 245's first version
changed and every other one whose EPS a common holders' share can judge, 160 of the rest as a
control, none changing): 2,516 `best_facts` figures change at 679 companies (1,725 the other sign's
figure, 521 left out, 221 the same value from another filing, 49 another value). Net income 274 at
86 companies, EPS 586 and 590 at 253, income tax 786 at 249, pretax income 62, the cash flows 154,
the change in cash 38, equity 26. Quarters: 1,623 at 508 companies (1,059 change sign, 208 another
value, 135 provenance only, 218 go at 94 companies, 3 appear). Derived rows: 3,719 at 470 (2,309
values, 735 provenance only, 559 go, 116 appear). The same rows, one for one, as on 239's
`quarterly_rows` and 221's `derived_rows`.

Witnesses: the period's own filing's printed line (silver's statement lines) covers 12 of the net
income and EPS figures that change sign or are left out: 8 changes of sign right and none wrong, 2
left out that 240 read with the wrong sign, 2 left out that were right (Capstone's 2018 EPS, -0.01,
beside its 10-K of 2019's slipped net income). Each year's first annual filing, over 310 TTMs at
fiscal year ends of the seven flows: 245 right 188, 240 right 6, both right 24, both wrong 15, gone
44 (41 that equalled the first filing), 33 whose first filing gives both signs. The 6, on review:
Innovative Industrial Properties' 2019 change in cash and ADM Tronics' fiscal 2019 tax are 245's
right (their first filings slipped); Crown Castle's 2018 tax is wrong in both (its statement prints
a provision of 19M; 240 read -19M, 245 9M); Enanta's fiscal 2014 tax and Del Monte's fiscal 2014
net income change rightly quarter by quarter and miss at the year only through a Q4 that slipped in
both bodies; USBC's fiscal 2016 net income (-1,746,495 becomes -1,736,803) is a cost. A reviewer's
sample of 245's first version (121 changes, 84 a printed table decides): 245 right 72, 240 right 4,
both 5, neither 3; 54 of its 57 changes of sign right, and 18 of the 19 figures it left out were
240's wrong sign. Two costs of that version are gone: Scores Holding's 2017 tax is 240's again
(rule (b)'s twin or two slips) and Groove Botanicals' fiscal 2015 EPS is -0.006 as printed (the
EPS's common holders' share; 240 and that version read 0.006). The EPS's word changes these from
240: Kite Realty's half and nine months of 2015 to 0.12 (its 10-Q of 2016 prints 0.12; its filings
give the common holders' share both ways, so its net income says), FG Financial's Q1 2021 diluted
to -0.06 and OneMain's Q2 2015 to -0.09 (as their 10-Qs print; OneMain's 10-K of 2017 prints 0.09
beside the loss of 12M), Freddie Mac's half and nine months of 2020 to -0.11 (beside common
holders' shares of -370M and -356M; no stored table prints them) and Groove Botanicals' (above);
with a positive common holders' share beside a net loss saying nothing, Contango Silver & Gold's
six months and quarter to December 2011 (-1.36, -0.31), Tronox's H1 2014 (-0.51) and Scinai's 2022
(-0.01) take the loss's sign. Binah Capital's H1 2025 stays 240's -0.02, and Microbot's Q1 2016 its
-0.01, as printed (its 10-Q of 2017 gives the common holders' share as 166,000 beside the loss of
276,000, its note's loss unsigned; read as a profit, that share left the -0.01 out and gold read
StemCells' -0.98 from before the merger). Finding 172's 82 filing-years (an owners' line and the
total of one size, opposite signs): 43 at 10 companies now serve the total (Banco Santander Chile's
2021 852,428M; Grupo Simec, Alterity, Seabridge Gold, Alarum, New Found Gold's 2023, Anghami,
Maison, Nvni's 2021-2022, MoneyHero); 19 at 6 keep the owners' line, rightly (the EPS slipped with
the total, Forrester, or is unsigned: EoCene, PolyPid's 2019-2020, Maris, AXIM, Microbot); 20 at 9
stay wrong (below).

`ops.check_financials` names each period the rule leaves out where gold serves nothing for it (no
quarter or balance sheet date in `gold.quarterly_financials`, no year's TTM): `series_gap`, info,
reason `sign_slip`, with the latest filing, its tag, how many figures and whether they give both
signs (`twinned`), never values. A half-year or nine months is never served itself, so never named
(a quarter it costs is 196's contiguity gap, which leaves a hole inside a named period to it); an
EPS year never is either (`derived_financials` holds no EPS TTM: per share is derived at read
time), so an EPS year left out is always named. The periods are found from best's own input, the
words being best's alone: `gold.usable_facts`' figures of the ten metrics (gold lines; a loss's
basic EPS as its diluted too; none an annual report's quarter it gives as its year, which best
drops before it judges: Powerfleet's Q4 2019 tax) at the companies whose silver facts give one a
figure of the other sign at its size (a superset: any tag, EPS basic and diluted as one, within
2%), each with whether its period gives such a twin (within 0.5%; rule (c)'s pair within 2%), and
the figures of a filing and tag one of whose twinned figures best reads with the other sign or not
at all (best's own exclusion as far as the check can see it: it never sees a word). Against best's
own diff (the periods 240 serves and 245 doesn't) at a reviewer's 12 sets, 40 companies whose
values only change and the ones 245 leaves anything out for, the periods found are exactly those,
none extra and none missed. Measured (the check's rules over 245's best and 244's
`quarterly_candidates` under 243's `quarterly_rows` and `derived_rows`, at the companies 245 leaves
anything out for): 274 periods at 132 companies, 167 quarters and 107 years (EPS 169, income tax
67, net income 18, pretax income and investing cash flow 7 each, operating cash flow and the change
in cash 3 each), 4 twinned; every period best leaves out that gold then serves nothing for is
named, and only those, with 4 stub periods gold types as year to date (first periods of 16 to 78
days) named too. query-api groups the reason apart, and twinned gaps apart from the rest
(`notes.py`: their words differ); the web words it (`company/notes.ts`).

Not scoped, like 241: every company rebuilds. A set read from silver misses twins best judges
(`gold.usable_facts` reads a loss's basic EPS as its diluted EPS too: Asiafin's, Silvia's and News
Corp's figures change outside such a set), and on hermes no company is built at 244, so a stamp
would touch nothing there. Hermes owes the full rebuild anyway. On 240's bodies the catch-ups ran
gold at 3.59 s a company (~8.1 h for 8,100), known at 36.4 s (~82 h) and the check at 1.05-1.15 s
(~2.4-2.6 h). 245's `best_facts`, `quarterly_rows` and `derived_rows` run inline take 19-25% longer
than 240's (NVDA 1.23 s against 1.03 s, Covenant 0.90 s against 0.73 s, as of a day in 2020 and
2014 alike); `best_facts` alone 20-40% (eight large US filers, jit off, four rounds: 8.6-10.0 s
against 6.9-7.2 s). The check's sign part reads `usable_facts` again for the companies of its batch
with a twin (35 of 100 random ones: 60 s, against 229 s for `best_facts` over the 100). Projected
on 245: gold ~10-11 h, known ~100-115 h, the check ~3-4 h.

What 245 doesn't see:
- Operating income: its filing gives no one witness of its sign (421 of its periods have a twin of
  the other sign). Interest expense is read as its size since 043; a results release's figure
  (165) has no word.
- A slip only one filing gives (no twin), and a table whose EPS slipped with its net income (Puma
  Biotechnology's 10-K of 2018 gives 2017's quarterly losses positive beside positive EPS; its
  later 10-Ks correct it, so the latest is right there).
- The gate (167): `silver.printed_value` applies the inline XBRL `sign` attribute, the attribute
  that slips, so a slipped fact agrees with its printed line.
- An owners' line and the total more than 2% apart are 240's material interests, not judged
  (MBIA's 2024, 2.03%; PicS, Nvni's 2023 and 2025: 2.7-8%); a pair whose filing gives the EPS and
  no pretax income stays as it was (New Found Gold's 2020-2022, Oculus, Big Digital Energy).
- Where two filings give a figure with opposite signs and neither says which, (b)'s earlier figure
  can be the slip: Laird Superfood's 10-K of 2023 gives 2021's income tax as 17,834 beside Q2 and
  Q3 2021 slipped, its 10-K of 2022 -17,834, now read (the statement prints an expense of 17,834);
  AVAI Bio's six months to September 2022 investing, the first 10-Q's 33,510 where it prints
  (33,510). A tax under about 0.25% of pretax income has no word: 0.5% can't tell its sign (Laird's
  17,834 on a loss of 23.85M).
- Where a slip is left out, best reads the period's next figure in its order: Newegg's 20-Fs
  slipped 2019's and 2020's NetIncomeLoss, and best now reads Lianluo's (the shell it merged into,
  the same CIK) before Newegg's own total. A tag's older figures of another size beside a
  left-out slip need their own rule.
- Unsigned EPS is read from a filing whose own period's net income lines are all losses beside a
  positive EPS, then spread to the company's filings with no EPS negative: a company no filing of
  which shows that isn't seen, and a profitable filer one of whose filings slipped every line of
  its own period reads as unsigned in every filing without a negative EPS (its net income then has
  no word: 240's latest stands).
- eHealth's 2017 stays the latest: its 10-K of 2018 gives -25,412,000 beside -1.37, its 8-K of
  December 2018 and later 10-Ks 25,426,000 beside 1.37; both filings confirm their sign, 14,000
  apart (likely the ASC 606 recast, not a slip).
- Twins, words and slipped filings are counted before 222's scale vote and 224's tag windows drop a
  figure: a figure dropped there can still make another a twin or a witness, or its filing slipped
  (no case found on hermes).
- Capstone's EPS stays left out (2017's -0.04, 2018's -0.01) though 245 reads its net income's sign
  from it: an EPS's word is its own filing's net income, which slipped beside it.
- A sign every filing slipped the same way has no twin and is served as 240 served it: losses
  printed unsigned under a loss label and tagged positive in every filing (a loss per share of 0.32
  beside a net loss of 14,148; 5.02; 0.64), income tax or pretax income whose XBRL slipped in every
  filing. A reviewer's sample of this version found 12 of 127 wrong in both bodies.
- A figure against its own word that nothing twins is read: at 240 random companies of the 6,668
  with gold quarters, 164 figures at 47 have the word -1, no twin and no other figure for the
  period (EPS 104, net income 18, investing cash flow 13, income tax 11, the change in cash 10, the
  rest 8). Of 24 sampled a printed table decides 17, and 16 are right as served (Navigator's 2024
  tax, whose pretax income plus the tax is within 0.4% of the owners' share; Cheniere Energy
  Partners' H1 2017 loss per unit of -4.50 beside net income of 93M; Rigetti's Q1 2026 diluted
  -0.06 beside a profit); one slipped (Clean Vision's H1 2025 operating cash flow, printed
  (3,960,207)). Leaving them out would be wrong far more often than right.

Tests:
- `tests/golden/test_sign_slips.py`: Covenant's, Bionano's, Capstone's, Grupo Simec's, Banco
  Santander Chile's, PolyPid's and EoCene's companyfacts as hermes stores them, 240's and 245's
  `best_facts` as temporary copies of their migrations' bodies (later migrations replace it),
  gold's quarters, TTMs and findings as built (README: what each shows).
- `services/facts-fetcher/tests/test_gold_selection.py`: each word on made-up facts (EPS, net
  income, the arithmetic of tax, cash flows and equity), a restatement both filings confirm, a
  correction, a filing's own quarter kept beside its slipped comparative, the pair both ways
  (Santander's, Forrester's and PolyPid's shapes), a filing that gives its net income both ways
  (PolyPid's 2021), unsigned EPS (Oramed's and EoCene's shapes), the EPS's common holders' share
  (Binah's, Kite's and Microbot's shapes; a loss on any net income line, ProfitLoss's too; a share
  given both ways within 0.5%), rule (b)'s twin and two slips (Aflac's and Bionano's shapes) and
  one slip (IEH's), the check's naming (never an annual report's quarter given as its year).
- `tests/golden/test_minority_evidence.py` (Grupo Simec's pair is still no evidence; 245's copy
  against 240's changes its 2019 and 2020 only), `test_reference_set.py` (245's copy against 240's:
  SPDR Gold Trust's Jul-Sep 2023 EPS only), web `company/notes.test.ts`.

### 246_ifrs_bases.sql

An IFRS filing's us-gaap note line, and a net income quarter across the bases of the
non-controlling interests (findings 170 and 171, the final re-survey, 2026-12-05).

1. `gold.best_facts`: a us-gaap figure an IFRS filing gives beside its own ifrs-full figure for the
   metric and period, at another value, ranks after the metric's every other tag for that period.
   Every us-gaap tag ranked above every ifrs-full one, so gold read the note. KEPCO's 20-Fs tag
   their cash generated from operations, before interest and taxes paid,
   NetCashProvidedByUsedInOperatingActivitiesContinuingOperations: 2017 read 15,250,677M where net
   cash from operating activities is 11,249,894M. Coca-Cola FEMSA's 2021-2023 revenue read its
   segment note's external revenues (2023: 236,635M for 245,088M). ENI's 2016 net income read 36M,
   us-gaap NetIncomeLoss in its 2019 20-F, against the owners' loss of 1,464M. "Another value"
   excludes the same figure within 0.5%, at a thousand or a million times (222's scale pairs) and
   a sign slip of one size (finding 172's). The IFRS figures are joined first: a self-join of the
   versions ran past 300 s on US filers, which give none.
2. `gold.quarterly_candidates`: no net income quarter derived across bases. A quarter derived from
   a year-to-date, or a fiscal Q4 from three quarters, reads each side's basis from its own line:
   a release's the owners' where the reader read its line attributable to them, else unsaid; an
   XBRL figure's by its tag, as 240's `income_years` reads it. Where the sides differ and the
   company's year holding the quarter gives total and owners' net income more than 2% apart (240's
   `gold.minority_shares` and materiality; else its equity), the quarter is left out, a gap unless
   another candidate gives it. Nothing is converted. Coca-Cola FEMSA's H1 2019 is tagged only as
   ProfitLoss (6,356M) and its Q1 release gives the owners' 2,590M: Q2 read 3,766M (the owners'
   3,497M), Q3 3,739M (4,008M). XBRL alone does it too: Aon's 2020 is NetIncomeLoss 1,969M and its
   nine months picked as ProfitLoss 1,484M, so Q4 read 485M (the owners' 524M).

Measured on hermes (2026-12-05, read-only, inline; counts in the migration's header):
- Item 1, at the 32 companies where it can fire: 85 picks change at 28 companies. KEPCO's
  operating cash flow, Coca-Cola FEMSA's revenue, ENI's net income, cash at 9 filers,
  stock-based compensation and D&A all move to the statements' lines. Shinhan's 2019 cash becomes
  its 2023 20-F's figure, by best_facts' latest-version rule.
- Item 2: 5 quarters at 4 of the 107 companies whose net income includes a release's and names
  both bases. In a sample of 600 of the other 3,236 with non-controlling interests, 29 at 20 (8
  given by another candidate). That is about 160 quarters at about 110 companies in all.
- Timing: 8 US filers 12.6-13.7 s against 11.0-13.7 s; the changed IFRS filers 2.7-3.0 s against
  2.3-2.6 s.

Rules version 246, not scoped (every company at 245 or before rebuilds: on hermes all are at 225
or before). The check is unchanged: a quarter item 2 leaves out is a generic `series_gap`. Backout
`db/backout/ifrs_bases_246.sql` (245's and 244's bodies). Tests:
- `tests/golden/test_ifrs_bases.py`: KEPCO's, Coca-Cola FEMSA's and Aon's companyfacts, and
  Coca-Cola FEMSA's release reads, as hermes stores them. The old bodies as temporary copies read
  15,250,677M, 3,766M, 3,739M and 485M; 246 reads 11,249,894M and leaves the three quarters out.
  Q1 and Q4 2019 at Coca-Cola FEMSA, its revenue and the years stay.

### 247_versions_across_tags.sql

A year re-presented under another tag kept none of its versions, and 172's fiscal Q4 took a year
restated after the nine months it subtracts (finding 162, the final re-survey, 2026-12-05). 221
gives `gold.best_facts`' years their versions and a year-to-date its figure as first filed from a
window per tag. A later filing that re-presents a period under another of the metric's tags (ASC
606's revenue tag, U.S. GAAP after IFRS, the total's cash flow tag after continuing operations')
left the new tag's figure one version, read as first filed, so a fiscal Q4 was the re-presented year
less nine months filed on the first basis: ASML's 2018 20-F re-presents 2016 revenue under
RevenueFromContractWithCustomerExcludingAssessedTax, 6,875.1M where its 2016 20-F gave 6,794.8M
under SalesRevenueNet, and Q4 2016 read 1,987.1M; its release prints 1,907.4M. The window had no
taxonomy either, so an IFRS year re-presented under the us-gaap tag of the same name was that tag's
own version: Atlassian's FY2022 R&D Q4 read its 20-F's IFRS year less U.S. GAAP nine months, 472.7M
(367.0M on one basis). And on 172's path (nine months a filing changed) the Q4 was the latest year
less them, whenever that year was restated: Lowe's Q4 FY2016 SG&A read 3,035M, its FY2018 10-K's
recast year (14,375M) less the nine months its FY2017 10-Qs gave (11,340M); its releases print
3,789M, the FY2017 10-K's year (15,129M) less them.

`gold.best_facts` (tag_latest) now reads, per period of an additive XBRL flow, each filing's one
figure: its first tag's by priority, where its tags agree within 0.5% (none where they don't: a part
beside a total, a note's line beside the statement's). A tag that first gave the period after
another did takes the earlier filings' figures in its unit as its first versions: the year's
`original_value` is the first annual report's (or an 8-K's), a year-to-date's the first filing's,
and `year_versions` lead with them, each carrying its taxonomy, tag, the last end of a year-to-date
that tag gave and the least and greatest figure it gave for it. A tag's own first figure and
versions are its taxonomy's (the same name in another taxonomy is another tag). The guards keep a
different line from passing for a re-presentation: none from a tag any filing gives beside this one
more than 0.5% away, none from a part `ops.tag_relations` declares of the tag or a total it is a
part of (Berkshire Hathaway's Depreciation beside its DepreciationDepletionAndAmortization); unless
a filing gives the two alike, none under 0.2 or over 5 times the tag's own first figure (Ford's
interest expense with Ford Credit's), except change in cash, a difference of two flows that a
restricted cash re-presentation moves far (Credit Acceptance's 2016: 8.3M without restricted cash,
65.6M with it), nor of another line of the same name (net income to common shareholders, revenue net
of taxes collected, interest expense nonoperating or on debt, the common stock's buybacks; a tag of
none of these lines, as Revenues, matches any); none zero, 1,000 or 1,000,000 times the tag's first
or latest figure (222), of the other sign (172), or of net income's other side of the
non-controlling interests (240). Where another tag's first figure is the latest but the tag's own
first isn't, the tag's own stays (221's).

`gold.quarterly_candidates`: on 172's path the year is the one first filed on or after the day the
nine months were last given (one reporting cycle's two figures; none since: the latest, as before),
on the tag's own versions too; another tag's year is a version only where that tag gave nine months
as well, one of its figures for them within 0.5% of the nine months subtracted, or with a release's
nine months (Enbridge's cash-only 2017 year beside nine months with restricted cash; Atlassian's
IFRS year beside U.S. GAAP nine months). A Q4 from another tag's version cites that tag;
`ops.check_financials`' release-basis path picks the same version, and annual_sum calls a year
restated (info) where `original_value` differs from it by more than 0.5% (chiefly a year first filed
under another tag).

Measured on hermes (2026-12-05 and 06, read-only, inline on 246's bodies) at 1,554 companies (all
262 with release quarters, a random 1,132 of the other 4,344 with a period two tags first gave on
different days, 160 of the 2,062 outside them): 1,398 fiscal Q4s move at 455 companies (814 of them
172's own quarters, 584 from another tag's version), 96 more change only their citation; ~5,090 Q4s
at ~1,660 of the 6,668 companies with quarters. Every changed quarter a results release prints moves
to it, 12 of 13 within 0.05%. Two independent checks against printed tables: of the first's 68 rows
where the first draft was right, 46 stay; of the second's 62 where the second draft was right, 59
stay; of their 12 where the old figure was right, 8 are back to it.

Known limits, left as they were: on 172's path an amendment of the same restatement filed shortly
before the nine months were last given is passed over (no case found); a derived Q4 of a higher
priority tag outranks a reported one of the same figure (Pediatrix's Q4 2023 revenue, 923.1M, now
derived); a guard that turns a later version away leaves the Q4 as before 247, with no fall back to
the year's first pair (the first independent check's 14, 13 of them right with the version: Crane's
Q4 2022 gross profit, SELLAS's Q4 2016 R&D, Pitney Bowes' Q4 2019 pretax income, Advantage
Solutions' and Jacobs' interest expense and others); the parts rule turns away re-tags between a
declared part and its total too (CostOfGoodsSold and CostOfGoodsAndServicesSold, Depreciation and
DepreciationAndAmortization): 73 Q4s in the sample stay as before 247, 12 of those the checks decide
right with the version (Abbott's Q4 2016 cost of revenue, 2,312M printed); where the second check
found the old figure right, three keep 247's (A.O. Smith's Q4 2010 pretax income, the tag's first
figure its operating income; Triton's Q4 2023 stock-based compensation, two tags within 0.5%; Dune
Oil's Q4 2017 investing, a late 10-K's year); the change in cash exception reads Accel
Entertainment's Q4 2018 on its SPAC's basis, 0; Berkshire Hathaway's Q4 2011 and 2012 D&A stay a mix
from before 247 (its DepreciationDepletionAndAmortization years less Depreciation's nine months).

Rules and check version 247, not scoped (every company rebuilds: 172's path changes companies with
no re-presented period); timed inline on 246's bodies, 247 adds +2-4% to best_facts and +2-3% to
quarterly_candidates on average (up to +6% and +9% a round; the second independent check measured up
to +11% and +10%): gold ~9.0 h and known ~91-112 h at most in the owner's full rebuild. Backout
`db/backout/versions_across_tags_247.sql` (the bodies before). Tests:
`tests/golden/test_versions_across_tags.py` (ASML's companyfacts to 2017 and its 2016-2017 release
reads: the bodies before as temporary copies read Q4 1,987.1M and 2,470.7M; 247 reads 1,906.752M and
2,560.8M cited to the first 20-Fs' SalesRevenueNet, within 0.05% of the releases, and as of the day
before the 2018 20-F no other tag's version; the years, their versions, the year-end TTMs and the
check's annual_sum info; Murphy Oil's re-tagged nine months on 172's path, Q4 2017 operating cash
flow 309.3M as before; Sphere Entertainment's year recast after the cycle, Q4 9.0M, not 682.1M;
Atlassian's IFRS year without IFRS nine months, Q4 net income -90.6M, not -185.3M, and its same-name
R&D and gross profit, 367.0M and 629.4M, not 472.7M and 616.6M); `tests/golden/test_q4_as_filed.py`
(Pediatrix's fiscal Q4 2023 from its 10-K for 2024).

### 248_release_quarter.sql

No check compared a derived quarter with the quarter the company's own results release prints, the
one witness every basis error of this pass had (finding 173, root cause 19 of the data-engineer
write-up, 2026-12-05). GSK's Q4 2021 revenue read 109M (its release 9,527M), ASML's Q4 2016
1,987.1M (1,907.4M), SQM's Q4 2023 net income -886.3M (203.2M), Canadian National's Q4 2016
operating income 1,115M (1,395M). Each was a year restated, re-presented or re-tagged after the
nine months it was less, or one basis less the other; each fix (151, 154, 160, 161, 162, 169, 171)
added one test to one path, and the next basis broke the next.

`ops.check_financials` takes each derived quarter of revenue, operating income or net income in
gold (value_source 'derived') beside each three-month figure a results release of the company
prints for it (`silver.release_figures`, ending within 7 days, starting within 7), in gold's
currency (or none named, or a bare dollar at a dollar company) and, for net income, on gold's basis
(240's and 246's reading) or at a company whose year gives the two within 2%. A figure printed with
no scale named is read at the power of 1,000 nearest gold's. The release must witness the quarter:
its own year or year-to-date ending with the quarter (the longest it prints) ties gold's quarters
over the same months within 0.5% ('year'), or its months before the quarter do ('months_before':
the year changed after the release). A release that does neither was restated later or is on
another basis, and witnesses nothing (Sequans' and Gogoro's audited years, ICON's 6-K/A). Where no
witnessing release agrees within 2% (or one unit of its table's scale), the quarter is a
`release_quarter` finding: a warning, or info where the witness is 'months_before' and the year
moved within 244's 2% (gold serves the audited year by design). The detail has the tag, the factor
(gold's over the printed) and its deviation, the release and the cell it prints the quarter in, the
witness and how many releases print it; never the values. Nothing is left out or changed: the
finding says which of the two to read, and the fix belongs in the rule that derived the quarter.
`ops.quality_tiers` lists it with the checks; the web words it ("the results release prints
another quarter") on the company page, the screener and the status page.

Measured on hermes (2026-12-06, read-only, inline on 247's rules and releases-3's figures, over
the 512 companies whose releases print a quarter): 67 quarters at 28 companies (revenue 23,
operating income 21, net income 23); 111 before 247 and the witness rule, 44 gone, none new. Read
by hand against each release: gold wrong 18 at 11 companies (findings 178-181, 184, 185: QIAGEN's
Q4 2016 net income 10.758M for 8.623M, Coca-Cola FEMSA's and Ternium's IAS 29 subsidiaries,
TELUS, Costamare's Q2 2025 across a spin-off, Paysafe's revenue tag); a release figure misread 12
at 5 (releases-4 and 253: Azul's adjusted statement, Credit Suisse Group's release under Credit
Suisse AG); the filing's own XBRL errors 8 at 4 (187: Frontline, Aurora, Versus, Yalla); the
release restated later with gold right 11 at 4; known before 17; undetermined 2. Check version 248;
the check_financials catch-up stays paused for the owner's re-check after the gold rebuild. Test:
tests/golden/test_release_quarter.py (QIAGEN's, Teekay Tankers' and Costamare's companyfacts as
stored and their 190 release reads as hermes read them).

### 249_release_reads_served.sql

The Earnings tab took a foreign quarter's first stored 6-K as its release (finding 177, the final
re-survey, 2026-12-06). ops.results_release (095, rule D 183) stores a 6-K whose name or cover says
"results" or "earning", which includes notices that only schedule the call or name the day,
monthly operating statistics and meeting results: ICON's Q3 2026 showed its 10-08 notice
"ICON Schedules Third Quarter 2026 Earnings Conference Call" (no figures) over its 10-27 results
(7 release figures). On hermes: 57 quarters at 23 companies since 2025 by a conservative count
(ICON, Shinhan, Birkenstock, LATAM, Copa, BP and others).

query_api may now read `silver.release_reads` (165: each stored 6-K the reader read and its count of
figures) under the filings tier: RLS as `silver.filing_tables` (067), the company by the read's
CIK. Only the owner read it before. `Store.results_6ks` carries each 6-K's `figures`, and
`events.assign_releases` takes a quarter's first 6-K with figures, else its first as before (a
6-K not read yet, a quarter whose 6-Ks have none). Nothing is rebuilt. Tests: query-api
`test_events_api.py` (ICON's two 6-Ks as hermes stores them) and `test_rls.py` (the policy).

### 250_coverage_successors.sql

Coverage measures the listed companies: those whose submissions name Nasdaq, NYSE, CBOE or TXSE
(`silver.trading_tickers`, 197). The SEC moves a ticker in company_tickers.json days before the
successor issuer's own submissions list its exchange, so a listed company that re-registered
resolved to an empty successor with no coverage row and no reason (finding 175, 2026-12-06):
Brookfield's BN to 0002161815 after its 8-K12B of 2026-12-01, Navigator's NVGS to 0002152859 after
its 8-K12B of 2026-12-02, their history under 0001001085 and 0001581804.

`ops.coverage_found`'s universe also takes a company holding a ticker whose submissions name no
exchange at all (OTC is named, and stays out) and that filed an 8-K12B or 8-K12G3 within a year.
On hermes exactly the two join, each one `no_figures` row, cause `successor` (201), fixable; WISeQey,
Jushi and KHEOBA, successors on OTC, stay out; every other row is unchanged. Linking each to its
predecessor stays the owner's (`re_registrations.csv`, with evidence). Test: facts-fetcher
`test_coverage_db.py` (the two, an OTC successor, a ticker with no exchange and no move).

### 251_check_rules_3.sql

The fourth re-survey (2026-12-06) found figures gold serves wrong, at scale, that no check named
(findings 188-191, 193 and 195). Each has a witness in the company's own figures, so each is a rule
of an existing check (the status page and the notes word them as that check's); none changes a
figure, and the fixes in gold belong to the rules that read them.

1. A later filing's scale slip: `restated` (072) already compared each quarter with its first
   filing. Where the factor is 1,000 or 1,000,000 and the first filing's figure fits the company's
   other quarters within three years (within 10 times their median) while gold's is 100 times or
   more off, the restatement is a warning, rule `scale`. 191's outlier rule needs two right
   neighbours and 224 leaves out a report only where its own EPS confirms the slip: Glen Burnie's
   10-K of 2015 gives two whole years of quarters in thousands and its own year right.
2. A derived quarter made from that filing (`source_accessions`), in the same year, 1.5 times off
   its own quarters' median: outlier, rule `scale`, side `absorbed` (BK Technologies' Q2 2023
   capex, H1 less a Q1 of 592).
3. Income tax whose quarter ties only with its sign flipped (pretax plus tax is net income to
   within 1% of the tax; pretax less tax misses it): 245's word chooses between filings that give
   both signs, and a filer that slips every filing gives one. Exact ties only: discontinued
   operations near twice the tax tie roughly (Baxter's Q2 2022 is no finding). Where another
   filing gives the expense, 245 reads it at a rebuild and nothing is named (Packaging
   Corporation); Eastern Co's Q3 2023 has one filing.
4. EPS above net income over the weighted count (10% and 5 cents), all three as the EPS's filing
   gives them: preferred dividends and the two-class method lower EPS, nothing raises it. Business
   development companies tag net investment income per share as EPS (9 of 11 checked).
5. 195's scale rule the other way: EPS times the count a thousandth of net income, the count in
   thousands where 176's `share_scales` declines the filing (Park Aerospace's 10-K gives its
   quarters' counts in thousands and its years' in units; BBX Capital's 10-Q, all in thousands, 176
   scales).

Measured first over hermes' stored gold, mostly built at older rules: items 3 and 5's first
examples were figures the rebuild corrects, and CI's fresh build failed both. Over the same 654
companies built by today's rules (hermes' `gold.quarterly_rows`, read-only): item 3 names 182
quarters at 101 companies (426 at 186 on stored gold), item 5 758 EPS figures at 124 (4,331 at
495). The other items' counts are of stored gold.
6. Operating income above revenue in one filing: revenue is a part (Triton), operating income a
   slipped loss, or it counts gains. A warning: a margin above 100% is what a reader questions.
7. Operating income and gross profit restated to the other sign at their size where the quarter's
   pretax (else net) income, or revenue less cost of revenue, keeps the first sign. 245 left them
   out for want of one figure in a filing that witnesses their sign; across filings the quarter's
   own pretax income does.

Rejected: operating income near minus pretax income as a sign test (leveraged companies' interest
puts pretax at minus operating income: Ingersoll Rand, Tenet, ADT); EPS above net income across
filings without the EPS's own filing's figures (a restated net income beside the original EPS).
Tests: `tests/golden/test_check_rules_3.py` on nine companies' companyfacts; web
`company/notes.test.ts` for the wording.

### 252_release_reader_4.sql

The release reader (releases.py, 165; releases-3 since 237) read Azul's reconciliations' adjusted
column wherever its tables print the adjusted figure: gold serves Azul's Q1 2023 operating income as
462.4M, the adjusted figure, where its statement records 168.0M (finding 182). It read Hudbay's
"Increase (decrease) in components of profit or loss" as its quarter, left Cenovus's statements
unread (their head "2024 | 2023" dated only by the line before the table) and read its refining
segment's non-GAAP table instead, and read MakeMyTrip's "($ | 34,498.0 | )" as positive (finding
186). It read "Year-to-Date" and "the same periods of previous fiscal years" as twelve months
(Fortis, UBS AG, BBVA Argentina, Silvercorp; finding 192). A restated comparative's head
("(Adjusted, Note 1)", "IIIQ 17 (adjusted)") made it drop Westport's and IRSA's own statements as
adjusted views (finding 194). It read TELUS's whole net income where its years are the common
shares' line (finding 181, the reader's part). And the reader's other misreads: "selected financial
information of the AGM" (the Asanko Gold Mine, Galiano's joint venture) as Galiano's (gold serves a
Q1 2019 revenue of 67.0M for a company with none), NexGen's owners' loss under "Loss (profit)
attributable to:" as a profit.

releases-4 (the rules: releases.py's docstring). Rule 2: a year to date is the fiscal year's months
to the column's end; "the same period(s) of previous (fiscal) years" names no length; Roman quarters
("IIIQ 18") are fiscal quarters; a head of bare years takes its month and day, and its length when
it names one, from the last of the 3 short lines before the table naming them (never a head of
labels: MindWalk's "FQ1 2027"; never a line naming two lengths; never where one of the 3 names a
part of the company: a segment, "our X business", "our results for corporate"). Rule 6: parentheses
in cells of their own are the number's sign; net income attributable to common shares (or common
shareholders "of the Company") is the owners' line where no row of the release prints preferred
dividends or holders' share (TC Energy's stays out) and the release proves it: its whole net income
for the period less the line is nothing or a number it prints on a non-controlling interests' row
(TELUS: 437 less 428 is its statement's 9), or another owners' line prints it alike; unproven, the
whole reads (`common_unproven`: Seanergy's line after preferred dividends it never prints, Hydro
One's highlights printing the common line alone); never under a heading naming what a label never
may (Kinross's continuing operations), never "preference" holders; no owners' line in a column
where a line between it and net income names dividends or preferred or preference shares and prints
a number (`after_dividends`: Aspen's ordinary shareholders after its preference dividends, GDS's
after its preferred shares' cumulative dividend; not UBS AG's "attributable to preferred
noteholders", nor Weibo's accretion to redeemable non-controlling interests, which its own
NetIncomeLoss takes); an owners' row under a heading naming only a loss is a loss (NexGen's,
Platinum Group Metals'), and under one naming a loss before its profit ("Loss (profit) attributable
to:", NexGen alone) reads the other way round; a label naming a loss before its profit still reads
as printed (Edenor, Maxeon print losses in parentheses under it); no line starts "other" (NatWest's
"Other owners"). Rule 7: a comparative's head marked restated doesn't make the table an adjusted
view; a table of variances, an investee's initials, tenants' sales (IRSA's malls) and a
proportionate basis (Brookfield Renewable) are not the company's; a reconciliation headed "<period>
| As recorded | Adjustments | Adjusted" makes a table printing its lines' adjusted numbers an
adjusted view, and each such figure is the reconciliation's "As recorded" cell (nil adjustments
keep it). Rule 8: with no revenue beside it, net income is anchored by all its candidates, else its
wholes, else its owners' lines, alike in two tables or more, a table printed cell for cell as an
earlier one counting once (Brookfield Renewable's Corporate segment in two exhibits; Suncor's
segments' highlights), then the owners' line of those tables; never an owners' line under a
thousandth of its column's whole (a per-share amount: Galiano's "(0.02)"); with no revenue read, a
figure with no scale named is left out beside candidates naming one that its table doesn't print
(Stellantis' "(179)"); of agreeing figures, the consolidated column's over the parent company's
(Telefônica Brasil's "Company | Consolidated").

Measured locally over the exported tables of all 16,196 stored 6-Ks, releases-3 (73193431) against
releases-4, then releases-4 without each rule in turn over the 6-Ks that change (and those the
reader without its guards changes), each changed figure given to the rules whose removal gives back
releases-3's: 931 6-Ks at 140 filers, 1,251 figures gained, 205 another value, 86 the same value
from another cell, 121 lost; by rule (what the final reader moves without it): owners' lines alike
791 figures at 81 filers, the period line 461 at 30, common shares 171 at 17 (proven: 52 at 9, by
name: 34 at 4), year to date 81 at 6, a reprint one witness 73 at 19, Roman quarters 60 at 2, the
heading guard 54 at 10, after dividends 33 at 7, loss headings 31 and 9 at NexGen and Platinum Group
Metals, the consolidated column 24 at 2, restated comparatives 21 at 2, as recorded 20 at Azul, the
rest 17 or fewer; the part-of-company line moves nothing the reprint rule doesn't (it undates 462
tables, Brookfield's segments); every changed figure is explained by one rule or two. A reprint one
witness is the one rule that costs right figures: 70 releases-3 figures lost, 23 wrong (Suncor's
segment highlights 19, Alamos's El Chanate mine 2, Santander Brasil's managerial statement 2) and 47
right: no-revenue companies whose only statement is printed twice (Akari, MBody AI, Sol-Gel, Real
REMAX...) and Suncor's Q3 2020 operating loss, none of which gold serves. A random 44 of the changed
figures read by hand against their cells: 43 right; NexGen's Q2 2020 owners' loss read as a profit,
which rule 6's loss headings now read (the same check found the "Loss (profit)" headings); the
review's 64 hand-read figures: Brookfield's Corporate quarter no longer read, Telefônica's net
income from its consolidated cell, UBS AG's H1 2018 still UBS Group's (253). Against gold's XBRL
quarters for the changed filers: 140 gained figures equal them and 33 differ, each read as printed
(restated since, another currency or basis, UBS Group's); 21 values releases-3 had wrong are now
right, 2 the other way (Hydro One's owners' basis, finding 154).

Not fixed here. The reader gets a 6-K's tables, period and fiscal year end, not whose release it
is: Credit Suisse AG's 57 co-filed with Credit Suisse Group, UBS AG's 158 with UBS Group and
TransCanada PipeLines' 24 with TC Energy are a parent's releases stored under its subsidiary
(releases-4 reads 13 more of UBS Group's quarters); 253 decides whose they are in gold. Still read
wrong, by releases-3 too: NexGen's own "Loss (profit) from operations" labels (signs the other way;
gold serves no NexGen operating income), Kinross's discontinued operations' revenue and Sabesp's
related-party "Total" under "Assets:" (no scale named: gold's size check keeps them out). Not read:
Summit's unlabelled "$000s" column (ambiguous), Azul's "Operating Result" and 4Q19 revenue. The
owners' basis where it differs from the XBRL years' ProfitLoss (Hydro One, NatWest) is finding 154.

The catch-up kind 'releases' stays paused. 237's re-read never ran, so hermes stores releases-2 and
releases-1 reads (16,238 on 2026-12-06: 16,074 and 164); one re-read covers both readers and,
against the stored rows, rewrites 3,632 6-Ks at 498 filers (8,738 figure rows deleted, 12,121
inserted): those filers' gold due. For the named companies and the review's filers, 33 served
quarters move, 2 are lost (Galiano's JV revenue, Alamos's El Chanate mine), 121 are gained and 34
derived quarters rest on a moved figure. Tests: `services/parser/tests/test_releases.py`
(fixtures/releases, as stored on hermes: Azul, Credit Suisse, Hudbay, Cenovus, MindWalk,
MakeMyTrip, Fortis, BBVA Argentina, Westport, Cresud, IRSA, TELUS, Kinross, Galiano, Stellantis,
Brookfield Renewable, Aspen, GDS, Weibo, NexGen, Maxeon, Seanergy, Hydro One, Algonquin, United
Maritime, Telefônica Brasil).

### 253_release_owners.sql

A results release filed by several registrants was read as the company whose CIK stored it (finding
183, from the triage of 248's release_quarter names). EDGAR files a co-registrants' 6-K once, under
one accession, and lists it under every filer; doc-fetcher stores it under one of them (165 reads it
under that CIK). Where the filers are one reporting group that is right: Rio Tinto plc and Rio Tinto
Ltd (a dual listing, one 20-F, every release filed by both), Granite REIT and Granite REIT Inc.
(stapled units). Where they are a parent and its subsidiary it is not: Credit Suisse Group's
releases, filed with Credit Suisse AG and stored under the AG's CIK, gave the AG its quarters. Its
Q3 2018 net income was the Group's 424,000,000, its Q4 2018 the AG's year less the Group's nine
months (-36,000,000). UBS Group's, filed with UBS AG, gave UBS AG its Q3 2018 total assets.

`gold.release_owners(company_ids, as_of)` is the one rule for whose release a read is; every
reader of `silver.release_reads` and `silver.release_figures` for a company goes through it
(usable_facts' release reads and report units, best_facts' proven lines, release_years,
check_financials' income checks, knowledge_facts), and `company_backlog`'s gold kind also
rebuilds a company when a release filed under any of its CIKs is read. A release one company
files alone (every filer CIK of its accession in the company's lineage) is its own, as before. A
release filed with registrants outside the lineage is the company's only where they are one
reporting group:

- an other filer that is a company of ours reports the company's net income years: some year
  agrees within 0.5% (any tag) and none disagrees; or it has no year of its own and files the
  company's annual reports with it (Rio Tinto Ltd's XBRL is filed under plc's CIK);
- where none of them is ours, that submitter's releases with those filers give a twelve-month
  revenue, operating income or net income agreeing with the company's own year and none
  disagreeing (Granite REIT's 2015 year).

Otherwise the release is no one's: a gap, never another company's figures. A shared annual
report alone is no evidence: Credit Suisse AG files 13 of its 20-Fs with Credit Suisse Group, one
document with both companies' statements. As of a day, on what was filed by then. The filers come
from the bronze tables (the feed's and the submissions' rows), never the `silver.filings` view (a
union with an anti-join: two minutes for one batch). `SET jit = off`: the planner's estimates are
far above the work, and compiling took 1.1 s of a 4 ms call.

Measured on hermes (2026-12-06, read-only, the rule inline over the 990 companies with a release
read, 16,238 reads): five companies change, no other read moves. Credit Suisse AG loses 59 reads
(92 figures), UBS AG 158 (39), BHP 2 (4), TC Energy 24 (0), Barclays 5 (0). In gold: Credit Suisse
AG's release quarters go (net income 9, revenue 10, total assets 18 and the balance sheet's other
lines, and the quarters derived from them: net income 6, revenue 6), with their TTMs, margins and
growth; UBS AG's Q3 2018 total assets becomes a gap; BHP's H1 2019 and H1 2020 balance sheets
become gaps. BHP Group Ltd and Plc were one reporting group until 2022, but BHP Plc is not a
company of ours and its releases give no twelve months: a known cost, 2 releases. Rio Tinto
plc's and Granite's quarters stay as served. The call costs 4 ms for one company and 0.26 s for a
batch of 56 (2.6 s for all 990). Nothing is re-read; gold.rules_version() and the check's
version are 253, so the gold and check catch-ups rebuild the companies, paused for the owner.

Test: tests/golden/test_release_owners.py (the six companies' companyfacts as stored in bronze,
their 319 release reads and 232 figures as hermes read them, each release's filers and their
annual reports from the submissions).

### 254_after_quarter_instants.sql

A balance-sheet figure dated a few days after a quarter end was served as a second balance sheet
of the same fiscal quarter, and won its calendar quarter (finding 198, the fifth full re-survey,
2026-12-06). Filers tag figures at a day after the quarter end with balance-sheet tags: an
accounting standard's adoption table ("As adjusted" columns, sometimes only the lines it changes,
their subtotals tagged as totals), a narrative figure, an opening balance after a merger,
spin-off or fresh start. Gold kept each as an instant of its own; `gold.financials` labels an
instant by its distance to the fiscal year end, rounded to quarters, and gives the calendar
quarter to the later date. So the web showed two columns of one quarter, basis=calendar and the
sheets add-in served the later figure, and ratios were computed on it. Axon's 10-K for 2018 prints
ASC 606's "January 1, 2018 (As adjusted) ... Total impacted assets 169,376", tagged
us-gaap:Assets: its Q4 2017 total assets read 169,376,000 (338,112,000 printed), its equity
142,179,000 (167,444,000), its current ratio 1.17 (1.90). TJX's ASC 842 table ("Adjusted February
3, 2019", a day after its year end) read 22,570,137,000 for 14,326,029,000; Plumas Bancorp's 10-Qs
tag a sentence's "approximately $2.3 billion" at 2025-07-02.

`gold.quarterly_rows` leaves out a figure of an instant metric dated 1 to 7 days after a day a
quarter of the company ends that gives the same metric, on a day no quarter of the company ends.
A quarter ends on a day gold gives a duration figure for, or on the period of one of the
company's periodic reports (10-K, 10-Q, 20-F, 40-F, 10-KT, 10-QT and amendments, through
`silver.report_period`) filed by the day the build is as of: a 20-F filer without quarters has its
reports' days (BP's IFRS 9 opening balance at 2018-01-01). A metric with no figure at the quarter
end keeps its own (an adoption's first lease liability); a day that is itself a quarter end
stays (52/53-week years); durations are untouched. Ratios on the day go with it: derived_rows
reads the quarters.

Measured on hermes (2026-12-06, read-only, over gold's stored quarters): 4,261 figures at 1,181
companies (1,946 days) of 6,785,916 rows; 1,394 at 695 companies differ from the quarter end's
figure by more than 2% (the rest repeat it); 190 since 2025; 108 from an 8-K or 6-K. A random 30
of the differing ones, by their days and filings: adoption days (ASC 606/842, IFRS 9/15/16),
opening balances (GE Vernova's spin-off, AlTi's merger), mis-dated duplicates (NVIDIA's cash at
2009-01-26 beside its year end of 2009-01-25). The re-survey found 1,224 of its 1,381 with no
finding: `calendar_collision` reads durations only. Inline for 8 companies the body costs nothing
measurable (18.2-18.4 s against 243's 17.6-18.2 s). Rules version 254, the gold and known
catch-ups paused for the owner's rebuild. Test: tests/golden/test_after_quarter_instants.py
(Axon's, TJX's, Plumas Bancorp's and BP's companyfacts, trimmed, with their periodic reports'
dates).

### 255_basis_breaks.sql

One quarter's lines on two bases, and TTM sums across a recast (findings 201 and 202, the sixth
full re-survey, 2026-12-06). Gold serves each line as its latest filing states it
(`gold.best_facts`), and a later filing that re-presents earlier quarters (a business sold, spun
off or discontinued, a new presentation) often tags only some of their lines. Accendra's Q1 2026
10-Q recasts Q1 2025's revenue to 673,884,000 and prints no gross profit: gold served the
original 10-Q's 526,013,000 (its revenue 2,632,048,000) beside it, a gross margin of 78.1% for
47.4%. Honeywell's Q3 2026 10-Q recasts Q3 2025 for the Aerospace separation (revenue 4,929M)
beside the 10-K's gross profit of 3,233M (revenue there 9,437M): 65.6% for about 36%. FMC's 2019
re-presentation for Livent gives 2017's gross profit beside revenue as first filed. And between
fiscal year ends a TTM was the plain sum of the four quarters' latest figures (172 and 221 test a
basis only at a year end): Honeywell's TTM revenue at 2026-09-30 read 33,614M where its Q3 2026
10-Q states nine months of 15,004M against 23,856M served; S&P Global, Resideo, Aptiv, IFF
likewise; Hasbro's added two quarters under Revenues to one under RevenueFromContract.... No check
named either: `gross_identity` and `operating_income > revenue` read one filing, `annual_sum` year
ends.

`gold.basis_breaks` (one rule for gold and the check) names each gross profit, operating income or
cost of revenue from another filing than its quarter's revenue where the two filings give the
quarter more than 2% of its revenue apart: the line's filing gives the quarter's revenue (under
revenue's tag, unit and dates) more than 2% off the revenue served (witness `revenue`), or
revenue's filing gives the line more than 2% of revenue off the line served (witness `line`). A
gross profit gold derives from a cost of revenue that breaks breaks too. `gold.derived_rows` then
serves no gross or operating margin on such a quarter, nor a TTM margin with one in the 330 days to
its end, and no TTM sum of revenue, net sales, cost of revenue, gross profit or operating income
whose quarters miss the year-to-date the latest quarter's filing states (two or three quarters,
its tag and unit, aligned to a quarter's start) by more than 2% of the larger of that
year-to-date and the quarters' sizes, unless the filing contradicts itself (a year-to-date of a
line that can't be negative below zero or below its own quarter); the ratios on such a sum go with
it. The lines themselves stay, each its latest filing's figure, and `ops.check_financials` warns
on each (`impossible_value` rule `revenue_basis`, the witness and factor, both filings). Nothing
is substituted: a TTM on one basis needs the prior year on the new basis, which the next 10-K
gives; the screener then reads the TTM before.

Measured on hermes (2026-12-06, read-only, the rules over gold's stored quarters and derived rows,
every company): 3,417 lines in 2,514 quarters at 815 companies (operating income 1,565, cost of
revenue 1,346, gross profit 506), 108 quarters since 2025, and 26 derived gross profits; 2,071
quarter and 4,188 TTM margins leave; the TTM rule leaves out 5,082 sums at 1,308 companies of
621,796 (revenue 1,116 at 563), the current TTM revenue of 74 companies. Read by hand, the TTM
rule's hits are recasts (Honeywell, S&P Global, Resideo, sold businesses, a reverse merger), one
quarter's two tags of different scope (Hasbro, Verizon's cost of services) and later corrections
the quarters don't carry. Inline for 8 companies the derived body costs nothing measurable
(49.3-50.1 s against 243's 47.5-49.8 s). Rules and check version 255, the gold, known and
check_financials catch-ups paused for the owner's rebuild. Test:
tests/golden/test_basis_breaks.py (Honeywell's, Accendra's, FMC's, Hasbro's and Apple's
companyfacts, trimmed).

### 256_annual_per_share_picks.sql

The years gold believes, per share (finding 208, the seventh full re-survey, 2026-12-06).
`gold.annual_per_share` (036) picked each fiscal year's EPS and weighted share counts by a rule
of its own: the latest filing of any form but a proxy, by tag priority, from silver's metric
column. It never took `gold.best_facts`' rules since (172's 10-Q year figures after an annual
report's, 177's merger registration statements, 198's and 214's 8-Ks carrying another company's
statements, 245's sign slips), and a tag two metrics map is stored once in silver
(EarningsPerShareBasicAndDiluted under basic), so such a company had no yearly diluted EPS.
Essential Utilities' FY2025 diluted EPS read 5.69 on 195,000,000 shares from 8-K
0001193125-26-124163 (American Water's statements) for its 10-K's 2.20 on 280,619,000; with the
year's count beside Q1-Q3's 280M, `per_share.py`'s fiscal Q4 share count came out negative and its
TTM EPS stopped at 2023-09-30. Colony Bankcorp's FY2025 read 0.38 from a 10-Q comparative dated as
the year (1.59), SmartKem's 64.48 from an S-4 (-1.29), Pinnacle Financial Partners' years from an
8-K of Synovus' figures.

256 returns `gold.best_facts`' annual rows of the four per-share metrics (which fact gold believes
is one function), the access rule first; where two end on one day (a restated comparative with
another start), an annual report's first, then the latest filed, as 036 chose (best_facts ranks a
10-Q's or an 8-K's year after an annual report's only for the same start: NCR's FY2010 1.66 from
an 8-K of 2013 for its 10-K's 0.83). Share scales and the currency are best_facts'
own. Nothing stored reads it: no version bump, no catch-up. Measured on hermes (read-only, 176's
pick against best_facts' annual rows at 810 companies: the survey's 225 and 600 at random): 31,896
year figures the same, 186 differ (the survey's 10-Q, 8-K and S-4 picks; 10-K figures whose sign
gold corrects), 2,316 years at 255 companies only best_facts gives (basic-and-diluted tags, basic
EPS in a loss year: GeoVax's FY2025 -22.40), 20 only 176 gave (an S-4's, another company's 8-K's);
seven companies' current TTM EPS comes back; the reference set's 69 printed diluted EPS all hold.
A call takes 0.95-1.10 s against 0.45-0.57 s. Test: tests/golden/test_annual_per_share_picks.py.

### 257_equity_basis.sql

Stockholders' equity is the parent's (finding 207, the seventh full re-survey, 2026-12-06). Gold's
`stockholders_equity` reads us-gaap StockholdersEquity first, then
StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest, then IFRS
EquityAttributableToOwnersOfParent and Equity. Where a filing gives the parent's line only under a
dimension or its own extension tag, the total is the only figure for the day, and gold served it
as stockholders' equity: KKR's 10-Qs (2023-06-30 60,411,021,000 between the parent's 18,807,767,000
and 20,407,773,000; the 10-Q prints 19,981,567 thousand), Ryan Specialty's 2023-06-30 943,918,000
for about 559M, Southern Co's Q1-Q3 every year. Book value, ROE and debt to equity read it; no
check named it (both tags are equity).

257 leaves a total-equity version out of `gold.best_facts`' candidates where the company's
nearest day with a pair on or before its own and its nearest after (each within 400 days, the same
unit, either taxonomy; one side alone where the other has none) both show noncontrolling
interests more than 5% of the figure less them, by every filing's pair those days: read as the
parent's equity, it would be that far off. The parent's line is read where any filing gives it for
the day; else the day has no equity (a total of the other taxonomy is judged by the same pairs;
one in another unit only by that unit's), and no ROE or debt to equity. Four choices, the first,
second and fourth from the two independent reviews of the drafts, the third from the author's own
check of the first draft:
- A pair is evidence only when its two lines are of one sign and the smaller is at least a tenth
  of the larger: filers tag an equity component as the parent's line (National Fuel Gas'
  -76,153,000 beside a total of 2,752,813,000; InflaRx's issued capital; eToro's 16,055,650,000
  beside 1,394,590,000), and believing them removed correct totals at companies with no
  noncontrolling interests at all.
- One verdict per day: every filing's pair for the nearest day must agree. Occidental's 10-K of
  2019 gives 2017-12-31's parent as -258,000,000 beside 20,572,000,000 where its 10-K of 2018 gives
  the two equal; picking one filing made the result depend on hash order.
- Materiality against the figure's own size, not the pair's parent: a company whose equity
  collapsed beside small noncontrolling interests (Boeing's 2008) would otherwise lose years they
  were under 1% (Boeing's 2007, 9,078M in total for 9,004M).
- Both sides: interests arise (an acquisition) and end, so the nearest pair alone took correct
  totals. Mediaco's 2024-03-31 (33,290,000) went on its 2024-06-30 pair, after it bought
  Estrella, though its 2023-12-31 pair gives the two equal; Lithium Americas' 2024-09-30 likewise.
  Pairs of either taxonomy judge a total of either: Semilux's 6-K gives only IFRS total equity
  (2023-06-30 323,400,000 TWD), its 20-Fs us-gaap pairs on both sides (58-71 million of
  noncontrolling interests on a parent's 224-275 million), so the same-taxonomy rule served it.
The residuals: a company with no pair within 400 days keeps its totals; one whose only pairs
within 400 days lie on one side of a day, the interests arising or ending between, loses it
(Wells Fargo's 2007-12-31 and 2008's second and third quarters, its only pair Wachovia's
2008-12-31); one that tags a component as the parent's within the tenth (InflaRx's 7,440,510
beside 61,416,039) loses a day near it; one whose IFRS statements classify the interests as
liabilities loses IFRS totals its us-gaap pairs judge (Burford's 2019-12-31 1,502M, its funds'
third-party interests).
`ops.check_financials` names each date it costs (`series_gap`, reason `equity_basis`, info: a
balance sheet date gold serves assets for and no equity, where a filing gives the total, read
through `gold.usable_facts`; never values). Measured on hermes (read-only, inline, a tenth of the 1,145 companies whose
silver gives a pair more than 5% apart): 141 equity figures at 66 of 120 companies left out, none
replaced, nothing else changing, 16 since 2024, no latest equity lost in the sample; about 1,350
dates at 630 companies in all. Cost unchanged (8.1-9.0 s for five large companies, 8.0-8.2 s
before). Rules and check version 257; the gold,
known and check catch-ups pause for the owner's rebuild. Test: tests/golden/test_equity_basis.py.

### 258_current_report_amendments.sql

8-K/As and 6-K/As are stored, as their originals are (finding 199, the owner's decision 40).
Neither path stored one: the crawl's plan (204) listed the periodic reports' amendments only and
doc-fetcher's live forms the originals, so bronze held no 8-K/A or 6-K/A and a results release
re-filed as an amendment was never read (IAMGOLD's Q2 2024 release is its 6-K/A of 2024-08-08,
which rules A-C take; no 6-K of that period is stored).

- Which: an 8-K/A by the 8-K's items (`CRAWL_8K_ITEMS`, `FETCH_8K_ITEMS`), a 6-K/A by the 6-K's
  rules (A-C in the plan; live, rule D on the cover after them; the nightly covers run reads a
  6-K/A rules A-C reject as a 6-K's), each with its original's exhibits (`index.EXHIBITS`). An
  amendment is filed for the same reasons as its original's form is chosen for: the filters that
  keep an 8-K or a 6-K out keep its amendment out.
- Budget (hermes, 2026-12-07, read-only): in the crawl's 11 years the companies with gold
  financials filed 11,776 8-K/As and 2,509 6-K/As; 8,041 and 382 pass (3,304 companies), all
  queued by the first plan after the deploy. Modelled on stored 8-Ks and 6-Ks of the same
  submission size: about 22,800 requests, 134 MB of gzip bronze, 0.35 GB of sections, tables and
  search rows before indexes; about an hour at the crawl's busiest measured pace. The finding's
  "about 13,000 requests, 54 + 78 MB" was the filings since 2024 before the filters, at 2025's
  average sizes; the crawl's window is 11 years, and the filters leave 8,423.
- Downstream, unchanged and why: both parsers split forms starting "8-K"/"6-K" (rules 13, 16, 19);
  the release reader reads 6-K/As since 165 and gold reads their figures as any release's
  (best_facts takes the later filed of two releases for a metric and period, their rank equal:
  the amendment's where the release rules read it; on today's gold 216 of 246 differing pairs are
  served from the later filed, the rest are figures those rules refuse); `silver.company_8ks` and
  `gold.fiscal_year_changes` read 8-K/As already; What changed pairs 10-K/10-Q families only;
  search indexes any stored form (`/v1/search` takes `8-K/A`, `6-K/A`); coverage expects
  periodic reports only.
- `missing_listed_item` reads original 8-Ks only: EDGAR lists the items an 8-K/A amends, and its
  document often carries an explanatory note and Item 9.01 alone (5,138 of the 8,041 list 9.01,
  719 list 2.01, an acquisition's statements filed later), so a finding would name no parser
  miss. missing_core_item and cover_only read originals for the same reason. Nothing stored
  changes (no 8-K/A is stored); the check version stays 95.
- The Earnings tab (query-api `events.py`, its DESIGN.md "Amended results releases") places a 6-K/A
  at its own period (the release reader's, else its period of report; by its filing date only with
  neither before it, as a 6-K is): of
  the 121 results 6-K/As filed since 2024, 15 came 93-120 days after their period, past the next
  quarter's end, which the filing date would give them (5 of them before any stored 6-K of that
  quarter with release figures). A quarter's release is its first original 6-K with release figures,
  else its first 6-K/A with figures: an amendment never displaces an original that gave figures and
  is listed beside it (207 of the 382 have a stored 6-K of their period with figures). An 8-K/A is
  not a quarter's release (the tab picks the last 2.02 8-K before the report by filing date, which
  an amendment re-filing an exhibit would displace, and one filed after the next quarter's end would
  map to it): the Events list shows it, with its text now.

### 259_form_15_pairs.sql

The calendar's Form 15 rule and plan deregistrations (finding 211, the seventh pass; the owner's
decision 46). 206 ended a company's estimates after any Form 15 filed on or after its last 10-K or
10-Q. A 15-15D filed beside S-8 POS forms suspends the duty an employee plan's registration
brought, and a 15-12G beside an 8-A12B moves the class from 12(g) to 12(b): the company goes on
reporting. Magnera (its 10-K of 2026-11-25, then two 15-15Ds and S-8 POS on 2026-11-30), Omega Flex
(15-15D and S-8 POS on 2026-11-19) and PetMed (15-12G, 8-A12B and 8-A12B/A on 2026-11-27) had no
estimate.

259 puts the test in one function, `silver.last_form_15(as_of)`: each company's latest Form 15
(206's twelve forms) filed by the day, leaving out a 15-15D or 15-15D/A filed the same day as S-8
POS, and a 15-12G or 15-12G/A filed the same day as an 8-A12B or 8-A12B/A, by the same company. A
company has stopped reporting when that filing date is on or after its last periodic report's.
Both calendar functions read it; anything else asking (peers that stopped reporting, decision 45)
reads it too, never a form list of its own. Callers filter on company_id outside the call: inlined,
the filter reaches the company index (0.5-3 ms for one company, generic plan included).

How "filed with" was chosen. Measured on hermes (2026-12-07, read-only): every Form 15 of a company
(1,721 rows since 1994), each against whether the company filed a 10-K or 10-Q within 200 days
after it:
- Same day: 98 15-15Ds at 60 companies beside S-8 POS and 10 15-12Gs at 10 companies beside an
  8-A12B (two only beside its amendment). Every one reported again but Magnera's, Omega Flex's and
  PetMed's, too recent to tell.
- One day apart: Qwest's 8-A12B of 2026-06-11 and 15-12G of 2026-06-12, a real stop (no 10-Q since
  2026-05-05). Same day is the one window that loses no real stop for either pair. A 15-15D alone
  would lose none of the events 206 acts on (a report in the 400 days before) at up to a week
  apart either: 112 events against 95. But one window for both pairs is simpler, and a merger's
  S-8 POS often comes days before its Form 15s (Warner Bros. Discovery: S-8 POS 2026-10-06, 15-12G
  and 15-15D 2026-10-16).
- S-8 POS is no pair for a 15-12G: of the 44 same-day ones filed 200 days or more before, 10
  stopped.
- The same company, not the same CIK: one pair of 2015 had its 8-A12B under another CIK of the
  company, and the company reported again; 206 reads Form 15s by company.
- A Form 25 within 30 days is no counter-sign: the six same-day pairs beside one all reported
  again.
No 15-15D/A or 15-12G/A has a pair on hermes; they follow their forms.

Effect and cost (both bodies inline from the migration): over every company the estimates go from
10,470 to 10,476, the 6 upcoming of Magnera, Omega Flex and PetMed; the home page's (the open
catalog's companies) from 10,408 to 10,414, the same six; no other company's change. One company
costs up to about 10 ms more (JPMorgan 62 to 71 ms), custom or generic plan, hash and merge joins
on or off; every company 2.8-3.1 s both; the home page's body about 1.3-1.5 s both (about 10.5-11 s
without hash and merge joins; the order varies between runs). `silver.last_form_15` must stay
inlinable: it is read per company (test_readings_db.py). The pair test is an OR around NOT EXISTS
so that it runs per Form 15 row: as an anti-join it read every S-8 POS and 8-A12B (1.6 s for one
company). Read time: nothing stored, no version. Test: services/query-api/tests/test_ui_db.py.

What it leaves (measured, not changed): since 2020, 263 of the Form 15s 206 acts on were followed
by a report within 200 days: 34 are these pairs, 23 were filed under another CIK of the company than
its next report's, and 206 are others, not classified (a class deregistered while another stays
would read so). 113 were real stops, 79 are too recent to tell. Each such company has no estimate
until its next report: the owner's call. A third pair behaves like 259's: a 15-12B filed the same
day as an 8-A12B or 8-A12B/A (a class moving between exchanges). On hermes every one was preceded by
a report within 400 days and followed by one within 200 days; no company is affected today, so it
is left as a measured candidate for the owner, not changed.

### 260_stopped_reporting.sql

Peers of companies that stopped reporting (the owner's decisions 45 and 33, findings 209 and 117,
the seventh pass). parser-peers profiled a company's latest usable annual report whether or not the
company still existed: Kenvue (10-Q 2026-10-30, Form 15 2026-11-12, no ticker) was Colgate-
Palmolive's, Church & Dwight's, Perrigo's and Prestige Consumer Healthcare's #1 peer, Warner Bros.
Discovery Sony's, Cumulus Media Townsquare's. On hermes (2026-12-07) 117 of the 5,940 profiles are
such companies, 218 of the 6,674 companies with financials.

`silver.stopped_reporting(company_ids, as_of)` is the one test. A company stopped when it has no
ticker and its latest Form 15 (`silver.last_form_15`, 259, so a plan's 15-15D beside S-8 POS isn't
the company stopping) is on or after its last periodic report (10-K, 10-Q, 10-KT, 10-QT, 20-F,
40-F), or when it filed a periodic report but none in the 400 days to the day and nothing else
filed in them after its latest Form 15 says it still reports: a notice of late filing (NT 10-K,
NT 10-Q, NT 20-F and amendments), a 6-K, or a registration (10-12B, 10-12G, 20FR12B, 20FR12G,
40FR12B, 40FR12G and amendments) no RW has withdrawn since. Choices, each measured on hermes:
- The 400 days alone took companies still trading and reporting: of the 185 with financials that
  filed a periodic report but none in 400 days, 17 file what a reporting company files. Endava
  (NT 20-F 2026-11-03, a 6-K 2026-12-04: a late 20-F), First Phosphate (15F-12G 2025-04-30, then a
  40FR12B 2026-07-29 and 6-Ks: registered again), Qualstar (a 10-12G 2026-11-04 after its 15-12B of
  2020) and BIOMOLECULAR Life Holdings (a 10-12G and amendments 2026-08 to 10, an NT 10-Q
  2026-12-07); Ambipar Emergency Response, Frontier Nuclear & Minerals, Gauzy, Micropolis AI
  Robotics, RoyaLand and SVRN by an NT 20-F and 6-Ks, Vestand by an NT 10-K (2026-03-31); Blue Hat
  Interactive, ICZOOM, Maxeon Solar, Premium Catering, Scully Royalty and SRIVARU by 6-Ks. All 17
  are kept, 14 of them with a profile. Twelve hold a ticker and filed nothing since that ends it;
  five may have stopped all the same: Maxeon Solar (no ticker; a 6-K 2026-10-01, a 25-NSE the
  next day), Vestand (no ticker; its NT 10-K, then a 25-NSE 2026-10-09), Ambipar Emergency
  Response (no ticker; 6-Ks to 2026-08-06 after a 25-NSE of 2025-10-29), SRIVARU (no ticker; 6-Ks
  to 2026-07-13 after a 25-NSE of 2025-07-15) and Blue Hat (BHATF over the counter; its last 6-K
  2026-03-13, a 25-NSE 2026-07-14). Whether having no ticker, or a 25-NSE after the filing that
  keeps a company, outweighs a 6-K or a notice is the owner's call: until then the four with a
  profile (all but SRIVARU) stay peers, as they were in business-2.
- Only what was filed after the latest Form 15 counts: eight companies whose last 6-K or notice
  came before or on the day of their Form 15 stay stopped (Telefonica's 6-K and 15F-12B both
  2026-01-20; Magic Software's 6-K 17 days before its 15-12G; Granite REIT, Sendas, Opthea,
  MingZhu Logistics, Nitches, Aphoenity). A registration withdrawn since counts for nothing: TX
  Rail's 10-12G of 2026-05-22, then an RW 2026-06-02, stays stopped.
- Not counted: an NT 11-K (an employee plan's report, not the company's; none of the 185 filed
  one) and 8-Ks (9 of the 168 still stopped filed one in the 400 days: Daxor and Ellington Credit
  report as funds, N-CEN, N-PORT and N-CSRS; Green Stream, Alkaline Water, Lucent, Aphoenity and
  TX Rail have a Form 15 on file, Bollinger Innovations was delisted, 25-NSE 2026-01-08, and
  NewStream Energy has no ticker). Of the 168, 150 hold a ticker, four on NYSE or Nasdaq: Credit
  Suisse AG's notes and Maiden Holdings (a 15-12G 2025-06-10) have stopped; Daxor (DXR) and
  Ellington Credit (EARN; an N-CSRS 2026-11-20, an NPORT-P 2026-11-25) report as funds, not as
  companies, so they are no peers, and Ellington's page, profiled in business-2, will say it
  stopped reporting. Whether fund reports count is the owner's call.
- A company that never filed a periodic report has stopped only by such a Form 15: read
  literally, "none in 400 days" took the 12 with financials that are new registrants.
- A Form 15 counts on its own only without a ticker (the owner's rule): 169 companies with
  financials have a ticker and a Form 15 on or after their last periodic report. 46 of them filed
  that report within the 400 days: some gone dark while their shares trade over the counter,
  others with one class deregistered beside others still listed (Brookfield Infrastructure
  Partners' 15-12G of 2026-12-04, seven tickers): not stopped. The other 123 are the 400 days' to
  judge: 120 stopped, three registered again (First Phosphate, Qualstar, BIOMOLECULAR).
- One call for a set of companies (`ANY(p_company_ids)`). The Form 15 is a probe per company
  (`LATERAL ... OFFSET 0`), asked only where a branch reads it (no ticker, or no report in the 400
  days: 307 of 6,674): flattened, the planner read every company's Form 15s (165-195 ms for one
  company) and ran the "ever filed a report" test for every company with a ticker (0.95-1.1 s for
  all).

Of the 218: 168 have no periodic report in 400 days (15 of them also no ticker and a Form 15), 50
no ticker and a Form 15 after their last report (49 with a report in the 400 days, one that never
filed one). The 117 profiles: 102 10-K Item 1s and 15 20-F Item 4s.

Who reads it: parser-peers once a run (business.py STOPPED_SQL, spec 1: no profile; the texts still
count in the document frequencies and the names stay in the name list, so no other pair moves);
`gold.peer_candidates` (the by-SIC fallback, 017's body, one call for every candidate); the Query
API's size fallback (`Store.size_peers`: Kenvue, acquired with its last revenue still current,
would otherwise come back to Colgate's list as a size peer, its profile gone) and the peers route's
`basis_reason` `stopped_reporting` for a usable section left unprofiled (`Store.stopped_reporting`).

Cost (2026-12-07, read-only, PG 16; 259's body inline, a SQL function's body planned generic; this
body against the first draft's, which had only the 400 days, in interleaved runs): every company
with financials 0.54-0.67 s (draft 0.53-0.75 s; hash and merge joins off 1.51-1.72 s, draft
1.33-1.71 s); gold.peer_candidates' candidates for Colgate (942 in its 2-digit group, 27 stopped),
JPMorgan (392, 14), Microsoft (838, 28) and Prologis (539, 16): 017's body 10-26 ms, the stopped
test on them 44-98 ms (draft 39-112 ms); 20 companies 1.3-2.2 ms, one 0.3-0.5 ms (draft 1.4-2.0
and 0.2-0.4 ms). Read time: nothing stored, no version.

The same migration's comment on `gold.business_relations.ownership` says what business-3 stores:
a majority or a stake of 10 to 50 percent the text's own company holds or is held by (Liberty Live's
30% of Live Nation, finding 117: Live Nation's #1 by text at 0.782, first for a reader who can't
read Liberty Live's figures). What it changed, on hermes' texts run locally: services/parser
DESIGN.md (business-3). Tests: services/parser/tests/test_business_db.py, services/query-api
tests/test_ui_db.py and test_readings_db.py.

### 261_instruction_exhibit_keys.sql

A 40-F's exhibits typed by the Form 40-F General Instruction they answer (finding 99, the owner's
decision 26(c), 2026-12-07). CIBC types its 40-F's annual information form, audited statements,
MD&A and other pages of its annual report "EX-99.B3(A)" to "EX-99.B3(D)" (Instruction B.(3)(a) to
(d)), its certifications "EX-99.B6(A)(1)" and "(2)" (B.(6)(a)) and its auditor's consent "EX-99.D9"
(D.(9)), each index row described so (its 2026 index, 0001193125-26-485997, saved as a doc-fetcher
fixture on 2026-12-03); every stored cover of its 12 40-Fs (2015-2026) lists B.3(a) to (d), B.6(a)
and D.9. 211's `index.FORTY_F` took none of them, so after the owner's 40-F check and back-fill
(item 26 (a) and (b), 2026-12-07: 358 exhibits of 107 40-Fs stored since 2026-12-06) 12 of the 14
`cover_only` findings left are CIBC's; Orion Digital's and BriaCell's 2021 40-Fs are the other two
(certifications and consents only, as the filings say).

doc-fetcher's `index.FORTY_F` now also keeps "EX-99." and a paragraph (a letter and 1-2 digits)
with up to two one-character subparagraphs (`index.INSTRUCTION`), but B.(6)(a) and D.(9), as it
keeps out EX-31, EX-32 and EX-23 (`index.DROPPED`). The parser keys each stored exhibit by its type
(rule 8: key "EX-99.B3(A)", item "99.B3(A)", title the index description), so no parser version.
261 widens `ops.section_key_valid`'s exhibit pattern to the same shape (twin: services/parser
`invariants.EXHIBIT`; test_invariants now reads the newest migration replacing each function):
without it `ops.check_sections` would write an `invalid_key` error on each CIBC 40-F that gains
them. No stored section has such a key (0 on hermes, 2026-12-07), so no stored finding changes and
`ops.check_sections_version()` stays 95, as in 199, 210 and 211. Only CIBC's 12 of the 1,335 stored
40-Fs and 40-F/As and none of the 16,903 stored 6-Ks cite an exhibit by General Instruction
("Exhibit B.3(a)") or as "Exhibit 99.<letter>" in their stored text; EDGAR's index pages are not
stored, so a type no cover cites is not counted (doc-fetcher logs and counts each it leaves out).
The Query API's, the web's and the agent's screen context's section key shape takes up to 16 of
A-Z, 0-9, ".", "?", "(", ")", "-" (8 without parentheses before); the agent's, the MCP server's and
the report tools' key patterns still take EX-99 and EX-99.N alone, as for a 40-F's EX-1 or EX-13.1.

Deploy: after 261, `doc-fetcher-exhibits --form 40-F --cover-only` reads the 14 indexes and stores
CIBC's (about 48 exhibits; it fetches Orion Digital's and BriaCell's 10 stored ones again, since
`--cover-only` takes every filing the finding names: about 72 requests in all; by Royal Bank of Canada's 2026 annual information form and financial
review, 0.8 MB stored and 1.06 million characters parsed, about 10 MB and 13 million characters);
each 40-F that gains exhibits is re-parsed and re-checked. Locks: CREATE OR REPLACE of a function
(catalog only). No backout guards it; undo: 095's `ops.section_key_valid`.

### 262_parser_12.sql

Parser version 12 fixes findings 200, 203 and 204 (services/parser README, sections.py rules 12, 7
and 24). Rule 7 (MD&A incorporated by reference) replaced a short Item 7 by the stretch with the
most "Management's Discussion and Analysis" lines, the contents' own line among them, so Item 7
started at the contents and ran over Items 1-6 (Deere's FY2025 10-K: 129,230 characters;
JPMorgan). The contents' line still counts toward the two (leaving it out cost 14 10-Ks whose MD&A
follows in the annual report their MD&A), but Item 7 starts at the first line outside the contents
from its own start on (a line before is another item's cross-reference: First Horizon's), from
its end on when the section after it is a stop (a short reference titled for its item: Item 7's own
lines are then its reference), and takes no text under 2,000 characters (FedEx's financial
section's own contents); otherwise Item 7 stays its own. Not stopped, it starts at its own start
(Lifetime Brands' MD&A after its "Item 7A"), and with its own title line the only one runs to the
first stop (Southern's, AmBase's MD&A). Rule 24: an "Item N" line that reads as a sentence going
on, and the Part line right before one. 24-1: the text after the number starts lower-case with a
word no item's title starts with and no label or answer ("See" / "Item 1A of this Report.", "Item
10 is incorporated by reference"), or a quoted title then lower-case text or a list (Capital
City's "Item 1. “Business”; (b)"), or closes a quotation. 24-2: the item's title (or nothing) then
a line going on, after a line ending in ",", a lower-case word or "See"; never after "Table of
Contents", "None" or a heading's own line (lululemon's, Dover's, KeyCorp's, Madison's real
headings). Rule 4 leaves such a line out of the body where the body heads its key with a title of
the item or the key is none of the form's, and keeps it while rule 5 would otherwise keep a
sentence or an untitled heading for the key (in a 10-Q, one not titled for its Part's item: First
BanCorp's Part I "ITEM 2. MANAGEMENT'S"), after a Part heading (First BanCorp's MD&A after "Part
II" / "presents,") and where its text would be in no section and rule 5 keeps no heading of its key
(Pure Cycle's 10-Q's "Item 8"); left out, it still ends the item before and every span, so a key
keeps version 11's heading unless that was the sentence. Rule 3 counts it unless only such lines
repeat a key (InnSuites' Items 1-7 had been taken for contents), then leaves out of the body an
untitled heading before version 11's start whose key a later heading titles (InnSuites' "Item 7A" /
"GENERAL" over its MD&A); rule 15 takes it for no contents entry (Geron's Item 1 and 1A, Popular's
Item 1 cut at "Part II,"). Rule 12: a 20-F's 3.D heading after an en or em space (POSCO) or run in
("3.DRisk Factors") is read, and a sub-item run into its title ("Item 4AUnresolved", Coincheck's
contents) is no item.

Measured with both Python parsers (2026-12-07) on 7,783 documents stored on hermes: the whole scope
as listed at 23:24 UTC (3,176) and 4,607 outside it (from the findings', the reviews' and random
samples). 2,125 change at 610 CIKs (1,236 10-Q, 773 10-K, 91 amendments, 20 20-F, 5 transition
reports), all in the scope; none outside it. No document loses a key its form has (the 666 keys
gone from 611 documents are keys no 10-K or 10-Q has: a 10-Q's "I-1A" or "I-7" naming the annual
report's item). Item 7 over Item 1: 162 10-Ks at 43 CIKs before, 8 at 4 after (GE's index at the
end, AT&T's bare-number contents, as before). Right text leaving its key: Item 7's own reference
(240-416 characters) in 24 10-Ks whose Item 7 starts at the MD&A after it (as version 11 does
without a contents line), and Blackstone's six 10-Qs' "ITEM 1A. UNAUDITED SUPPLEMENTAL
PRESENTATION" (4,253-4,499 characters) from I-1 to I-1A. Text that a wrong key held and no rule
places moves out of every section: 609,272 characters Item 7 had run over (514,686 of it contents
and cover before the first section), 82,760 a sentence's section held (Capital City's FY2024
Business, Quaker's FY2015 7A sentence) and one 20-F's and one 10-K's contents entries (28,119).
Every move is counted and named in services/parser DESIGN.md "parser v12".

Its re-parse is scoped as 166's, 185's and 228's were. `ops.parser_catchup` re-queues below 12 (a)
a 20-F whose section 3 holds a 3.D line after a space of U+2000-U+200A, U+205F, U+3000 or U+1680,
or run in, or with a section titled by a sub-item run in (20 on hermes), (b) a 10-K whose Item 7
starts with the MD&A line before every other section (rule 7 took a line before the body: every
document rule 7's change reaches), (c) a 10-K or 10-Q section whose first 400 characters read as
24-1 (c1), or as 24-2 (c2) unless the section ending where it starts ends on a line that ends no
sentence. A section's line before is read only from the section ending where it starts: a Part
line or the contents before a document's first item are in no section, so those heads stay in. On
hermes (2026-12-07 23:23 UTC) 3,176 documents at 827 CIKs (1,272 10-K, 1,884 10-Q, 20 20-F; 7.35
GB of HTML, 44,665 section rows): (b) only 217, c1 only 2,215, c2 only 666, the rest 58 in two or
three; 2,125 of them change (above). Rules 3, 4 and 5 act on rule 24's headings only, so they need
no clause of their own: none of the 4,607 measured documents outside the scope changes. The first
draft's (c), without the line before, labels, names and answers, held 9,678 documents (3.2
hours). The SQL copies sections.py's TITLES_10K and TITLES_10Q titles and rule 24's skipped run and
reading-on tests: a change to either changes both.

(c) reads section heads as 185's (o) does: one materialized CTE serves both, a parallel scan of
2,228,567 heads: 54 s, 185's (o) alone 32 s. Each of r and l2 is tested by one regular expression:
Postgres inlines the lateral subqueries, so each reference computes r again (two r and three l2
tests took 86 s). The whole selection 135 s at 12 against 228's 106 s at 11, the same hour; with
hash and merge joins off 141 s against 117 s (2026-12-07 22:55-23:22 UTC). It runs once an hourly
run while the kind works, daily when paused (catchup.py).

The version 11 catch-up has drained (0 behind, 90 in flight, 2026-12-07 22:44 UTC). Of the 3,176:
971 at 11 already, 2,205 below 11 that 11 leaves (parsed once, at 12); none is due at 11 too. A
request made before the catch-up first sees 12 (`ops.catchup.started_at`) counts as not made, so a
document in flight at the switch is queued again. The 90 never land: they are 8-Ks version 11 finds
no Item heading in (the parser skips them and leaves what was stored: 78 without sections, 12 at
version 8), so at the switch they are queued once more: harmless. 3,176 documents at 3,000 an hour: about 1.1 hours, two hourly runs. Every one rewrites its
tables (0.21 GB) and printed facts (0.03 GB), dead until autovacuum; the changed ones their section
rows (the scope's hold 0.32 GB). 262 sets no pause and keeps the kind's flag (catchup_begin changes
only the version): a running kind takes the scope by itself, a paused one once unpaused.
Test: `services/parser/tests/test_catchup_db.py`. No backout: 228's body of the function undoes it.

### 263_copied_instants.sql

A 10-Q's balance-sheet figure under another quarter's date (the owner's decision 47, seen by the
second review of 257). Some 10-Qs tag a figure of one of their own balance sheet columns also
under another day, most often the quarter a year before, and `gold.best_facts`, reading each tag's
figure for a day from the latest filing, served the copy over that quarter's own 10-Q: Mediaco's
Q1 2025 10-Q tags its 2024-12-31 total assets, 325,501,000, also at 2024-03-31, where its Q1 2024
10-Q gives 96,954,000; KBR's three 10-Qs of 2025 give each quarter a year before its 2025-01-03
year end's 6,663M (5,623M, 5,764M and 6,781M in its 10-Qs of 2024). 198 (3) ranks a 10-Q's quarter
under another date after the quarter's own filing; nothing did so for a balance sheet figure.

263 ranks a 10-Q's (10-Q, 10-Q/A, 10-QT) money figure for a day that is neither of its balance
sheet days after any other filing's figure of the tag for the day, where it equals (tag, unit,
value) the filing's own figure for one of those days. The balance sheet days, within 7 days: the
filing's own quarter end (198 (3)'s latest quarter) and the day before its year to date began (the
earliest start of a quarter or year to date of up to 290 days ending then: the last annual balance
sheet). It folds into `quarterly_year`, 198 (3)'s rank. Three choices, each from the data:
- The copy is the evidence, not the date. A 10-Q prints other days legitimately (a cash flow
  statement's year-ago cash, an equity statement's opening balances, a retailer's year-ago balance
  sheet), and the quarter a year before is Mediaco's own case, so no day is exempt. Two real
  balances of different days agreeing to the unit is rare in money.
- Money only. Share counts repeat legitimately (489 of the 798 count figures the rule would judge
  give the day's other filings' count) and a later count can be a split's restatement; their 124
  changes at 97 companies stay the owner's call.
- Ranked after, within the tag, as 198 (3)'s, never left out: where no other filing gives the tag
  for the day the figure stays (639 at 390 companies, mostly constants: a note's face amount, a
  shell's cash), and another tag of the metric isn't preferred (121 of those have one in the day's
  own filing, mostly cash with restricted cash and debt face amounts, where a constant is likely
  real).
A known residual: ranking the copy after the tag's other filings can hand the day to another
filing's own slip where gold's scale rules miss it (Soligenix's deposits on 2021-03-31 move from
the copy's 250,000 to 250,000,000,000, a millionfold slip gold already serves on 2020-09-30 and
2021-09-30); 16 of the survey's value changes land on a figure equal to neither the copy nor the
day's own report.

Measured on hermes (2026-12-07, read-only). A survey over every company's silver facts (each tag's
pick taken as its latest filing, the rule's figures last): 1,007 money figures at 566 companies
change value, 855 to the day's own 10-Q or 10-K and 152 to another filing's figure (a comparative,
an amendment); 687 at the quarter a year before, 249 since 2024. Total assets 388, cash 124,
long-term debt 101, inventory 97, stockholders' equity 82, current debt 52, receivables 49,
contract liabilities 63, the rest 51. 1,249 more at 386 companies keep their value and cite the
earlier filing. Both bodies inline for 60 companies (30 random of the 566, 30 random with gold): 46
figures change value and 2 only their citation, all instants the survey names; 7 it names don't
change (another of gold's rules picks the day's figure), so about 870 in all. No reference set
row's day is among them; emulated over every golden fixture, three figures change value, none a
test asserts. Cost unchanged: each body alone, warm, for Mediaco, Apple, JPMorgan, KKR, Southern
Co and GE, 0.48-1.56 s before and 0.51-1.50 s after, within 6% each, also with hash and merge joins
off. Rules version 263 (the check stays 257); the gold, known and check catch-ups pause for the
owner's rebuild. Test: tests/golden/test_copied_instants.py (Mediaco's and KBR's companyfacts,
trimmed, and Apple's, which nothing changes). Backout `copied_instants_263.sql`.

### 264_q4_recast.sql

Fiscal Q4s whose nine months a second event recast (the owner's decision 43, finding 205). 172
derives a fiscal Q4 as the year less the nine months on the year's basis: as filed by the day the
year was, where a later filing changed them. Its exception, a year whose own annual report restated
the year before, has no basis of its own and subtracts the latest nine months. That is right where
the report and the later 10-Qs are one re-presentation (Bank of America's 2025: its 10-K gave
2024's revenue 105,856M for 101,887M, its 2026 10-Qs 2025's nine months 84,730M for 81,917M; Q4
28,367M, as its release prints) and wrong where a later filing recast the nine months again:
Honeywell's 2025 10-K re-presented 2024 for Solstice, its Q3 2026 10-Q recast 2025's nine months
for Aerospace (cost of sales: Q4 read 14,685M, its release prints 6,288M; the 2025 10-Q's nine
months leave 4,386M); Sun Communities' 2025 10-Qs had already re-presented 2024 for the marinas it
sold, as its 10-K did, and its 2026 10-Qs recast 2025 again (revenue: Q4 read 860.1M, its release
prints 515.2M, the year less the Q3 2025 10-Q's nine months).

264 decides, in a restating year, which nine months a Q4 subtracts where a later filing changed
them, from the tag's own figures (`gold.best_facts`, window passes over 172's sorted versions, no
joins):
- As filed by the year's day where those were on the report's basis already and a later filing
  moved them more than 2%: every change the report made to the tag's year before is a rounding
  (the two figures within half a unit of the coarser one's last digit other than a trailing zero,
  both ends included as 234's, and within 0.5%: Celcuity's 2024 R&D, 104,203,230 in its 2024 10-K
  and 104,203,000 in its 2025 10-K), or the nine months' own filing had re-presented the year
  before's nine months as the report restated that year (each over its first filed figure, the
  two ratios within 1%, and the filing's nearer the report's than 1; Sun's 0.705 and 0.702).
- None where the latest nine months are more than 2% from the latest half year (filed after the
  year) plus their own filing's third quarter: that filing recast the year's months after the half
  year's, a second event, so no filing gives the nine months on the year's basis (Honeywell's
  8,928M against 11,121M + 3,155M). best_facts says so with a `basis_accession` (the latest's
  filing) and no `basis_value`; `gold.quarterly_candidates` derives no Q4 by either path (the
  three quarters' path would take the recast third quarter), computes no gross profit from revenue
  and cost in place of a tagged one so left out (043's step takes it as a line: the two Q4s may
  stand on two bases, HeartCore's 2025 would read -3,569,384), and `ops.check_financials` names it
  (`series_gap`, reason `recast_nine_months`, info: the quarter, the year's tag and report, the
  nine months' filing). The year, its quarters and the TTM at its end (the stated year) stay. A left-out Q4 also leaves the metric no TTM at the three quarter ends after it (derived_rows sums four contiguous quarters: Honeywell's cost of sales, SG&A, R&D, operating and pretax income from 2026-03-31 to 2026-09-30), none rather than a sum over two bases.
- The latest otherwise: 172's exception (Bank of America's: 84,730M = 55,690M + 29,040M).

Why so:
- The evidence is the filings' own figures for the same months. The latest nine months against the
  latest half year plus the nine months' own third quarter compares one period's parts as two later
  filings give them, so a volatile line (taxes, a small company's pretax income) moves both sides
  alike. A proportional test first tried (the latest nine months over those filed by the year's day
  against the report's restated year over the year before, within half the restatement) kept 42 of
  the 86 Q4s whose release prints the latest nine months' quarter: years re-present unevenly.
- As filed by the year's day needs evidence that those nine months were on the report's basis, not
  only that the latest moved: Strata Critical Medical's Q3 2025 10-Q had re-presented the year
  before's nine months to 0.580, its 10-K the year to 0.618, and its release prints the latest
  nine months' Q4 (cost of revenue 52,375K); Sun's 0.705 and 0.702 print the other. Hence 1%.
- A small restatement is not that evidence: an immaterial correction moves the year before a
  little and the year's own months more, and the later 10-Qs revise the nine months to the
  report's basis. CrowdStrike's FY2026 10-K gave FY2025's stock-based compensation 861,391K for
  865,421K (0.995; its release: "revised to reflect immaterial prior period adjustments"), its
  FY2027 10-Qs FY2026's nine months 802,042K for 822,728K; the year, 1,096,679K, is on their basis
  (172's Q4, 294,637K, makes the quarters sum to it; the year's day's nine months would leave
  273,951K, 1.9% short). A first draft read any restatement of 0.5% or less as none and took the
  year's day's nine months there (30 of the 66 Q4s it read so, by the survey's ratios); only a
  rounding is none now. Nor is a nine months' filing that re-presented nothing (its ratio 1) a
  match for a report that restated a little: its ratio must be nearer the report's than 1.
- Leaving the quarter out beats either wrong figure: no filing gives Honeywell's nine months on
  the 10-K's basis (its release's 6,288M is neither 14,685M nor 4,386M).
Limits: a cash flow line has no third quarter in a 10-Q, so the test can't run (Honeywell's capex
and stock-based compensation keep 172's Q4); a second event the half year already carries (a
recast by the second quarter's 10-Q) passes the test; nine months the year's day's filing
re-presented otherwise than the report, by more than 1%, or not at all, keep the latest; revenue
and cost Q4s on two bases still make 043's computed gross profit where no gross profit is tagged
(as before 264).

Measured on hermes (2026-12-07, read-only). The evidence: 941 fiscal Q4s at 289 companies that 172's
exception derives from nine months other than those filed by the year's day; 150 have a results
release printing the quarter (read from its text: 86 print the latest nine months' quarter, 31 the
as-filed nine months', 24 both, 9 neither; US Bancorp's 2025 operating cash flow, first counted as
the as-filed one's, is not: its "2,836" is Q1 2025 noninterest income). 264 keeps all 110 the
latest's or both print (one of both now as filed), reads 11 of the 31 as filed and leaves 4 out,
and leaves 7 of the 9 out (Honeywell's): right kept 110, right broken 0, wrong fixed 11, wrong left
out 11, wrong left 18 (16 of the 31, whose nine months moved 2% or less or whose filing
re-presented the year before otherwise than the report, and Honeywell's capex and stock-based
compensation). Of the 791 no release prints, 700 are unchanged, 35 read as filed (15 on a
rounding, 20 on a matched re-presentation, by the survey's figures; no release evidence either
way, the rule's own), 56 left out.
263's best_facts and 247's candidates beside 264's, inline: 134 rows changed at 69 companies under
the first draft over the 397 companies whose served Q4 subtracts changed nine months filed after the
year; it was run again over those 69: 114 rows change at 54 companies, every one a fiscal Q4
(82 of 2025): 67 left out (28 companies), 46 read as filed by the year's day (30), 1 gross profit
computed from revenue and cost (S&P Global's 2025: its revenue and cost Q4s both now as filed, 043's
margin test passes). A review ran both bodies again over a wider population, every company where a year's own report restated the year before and a later filing changed that year's nine months (1,506 tag-years at 519 companies, from silver, 26 sequential chunks): 120 rows change at 60 companies, 69 left out (30), 48 read as filed (32), 3 gained, 84 of 2025. All 114 are among them; the 6 more lie outside the served-gold population above (Wolverine World Wide's 2012 interest expense, Celcuity's 2025 R&D on the rounding branch: 48,397,000 now 37,631,000, as its 8-K prints), so the draft was no bound. Over the golden fixture companies, inside a fixture's periods only the test's
Honeywell, Sun and HeartCore Q4 2025 move (CrowdStrike's and US Bancorp's not; Celcuity's fixture,
added since, moves its 2025 R&D Q4 alone: both bodies inline over its facts, 2026-12-08); over the
231 not in that population (best_facts beside 263's), 23 rows at 7 companies change only their
basis, no value and no Q4 (EPS's, share counts' and net income's nine months, quarters, half
years). Cost: each body alone, warm, for Honeywell, Bank of America, Apple, JPMorgan, GE and Southern Co: best_facts
0.81-1.41 s before and 0.85-1.47 s after (4-7%: the new window passes), the candidates over it
0.89-1.51 s and 0.94-1.55 s; with hash and merge joins off 0.98-1.66 s and 1.02-1.71 s, 1.27-2.05 s
and 1.33-2.15 s. The plans gain four window aggregates, three incremental sorts and a subquery scan
(best_facts' new windows) and a small aggregate, an anti join and recast_years' CTE scans (the
candidates), nothing else, with hash and merge joins off too.
Honeywell's 2025 Q4 under the new bodies: cost of sales, D&A, income tax, operating and pretax
income, R&D and SG&A none (cost of sales 14,685M before; its nine months' row 8,928M with
`basis_accession` its Q3 2026 10-Q and no `basis_value`); its revenue Q4, which its 10-K reports,
stays; the check names the seven. Rules and check versions 264; the gold, known and check catch-ups
pause for the owner's rebuild. Test: tests/golden/test_q4_recast.py (Sun Communities', Strata's,
HeartCore's and Celcuity's companyfacts, trimmed; Honeywell's, Bank of America's and CrowdStrike's
fixtures): each branch, the rounding one on Celcuity's 2025 R&D (37,631,000; 263 read 48,397,000),
and as of 2026-09-01, before the Q3 2026 10-Qs, Honeywell's (4,386M), Bank of America's
(31,180M) and Celcuity's Q4s the year less the Q3 2025 10-Q's nine months under both bodies:
one version of the nine months is the year's basis before the left-out test runs.
Backout `q4_recast_264.sql`.

### 265_shell_history.sql

A shell's own filings ranked after the combined company's history (the owner's decision 31(b),
finding 109). A SPAC or shell that takes over an operating business in a reverse acquisition keeps
its CIK, and from then on reports the business's history as its own: its later reports restate the
periods before the combination as the operating company's. Its filings before the combination gave
the shell's figures for those periods, and `gold.best_facts` read them wherever their tag ranks
first, or within a tag where the later filing gives the figure only in an equity statement (198
(1)). Opendoor (its SPAC until the 8-K of 2020-12-18): 2020's first three quarters' net income 0,
-277,902 and -6,043,293 (the SPAC's NetIncomeLoss) and equity 3,369, 5,000,007 and 5,000,002, where
its own 2021 10-Qs give -62,196,000, -55,919,000 and -80,853,000 (ProfitLoss) and -792,166,000,
-843,519,000 and -708,650,000; its Q4 2020 was the year less the SPAC's nine months, -280,438,805,
for the 10-K's own -87,792,000. 215's shell test doesn't see it: it finds a balance sheet under a
thousandth of the business's, and a SPAC's trust (415.4M) is not one.

265 ranks a shell's filing after any later filing's figure for the period, within the tag (its
latest figure, and the year's whose day 172 reads) and across the metric's tags (before the tag's
rank). A shell's filing: one a CIK filed before its 8-K, 8-K12B or 8-K12G3 listing item 5.06 (a
change in shell company status; the 8-K12B and 8-K12G3 are a successor's, a de-SPAC that took over
its SPAC's registration: AerSale's, SES AI's), a report (10-K, 10-Q, 20-F, 40-F, amendments,
transition reports) on that day too, and a report it filed after the day for a period ending before
the event (a SPAC's last 10-Q or 10-K, filed after the combination closed: Hyliion's 10-Q of
2020-11-12 for 2020-09-30, cash 117,102,142 for Hyliion's own 7,565,000), unless that report's own
balance sheet is another entity's (below). The more such days follow a filing, the later it ranks.
Rank only: a period no later filing gives keeps the shell's figure (Opendoor's total assets at
2020's three quarter ends). The days come from the SEC's submissions history
(`bronze.submission_filings`, items split on commas as 223 does), the filer's own CIK's filings
only, known by the day asked (`p_as_of`). Choices, each from the data:
- An amendment (8-K/A, 8-K12B/A, 8-K12G3/A) counts only where its CIK filed no such original listing
  5.06 by then (Lucid's, Latch's and Mirion's 8-Ks of their combinations don't list the item, their
  8-K/As do), at the first original its CIK filed for the same event, else the event's day. An
  amendment of a 5.06 8-K is that 8-K's event filed weeks or a year later: counting its day moved
  reports filed after the combination (Addentax's 10-Q of 2017-11-20 behind its 10-Q/As of 2018).
- Any filing before the day, not reports only: a shell's 8-K is the shell's too (ANI's 8-K of
  2013-01-28 gave its own 2010-2011 EPS six times its reports', after a reverse split).
- No item 2.01 needed: 74 of the 683 originals listing 5.06 name none (Intermex's, WillScot's), and
  their changes are right. No company has 5.06 filings at two CIKs.
- The 8-K12B and 8-K12G3 (8 and 2 of the 683; 673 are 8-Ks): each is its CIK's only filing listing
  5.06, a successor that took over its SPAC's registration (AerSale's, SES AI's, PLAYSTUDIOS',
  Hycroft's, Finance of America's): 10 more days at 10 CIKs, whose changes are the SPAC's figures
  giving way as for an 8-K (AerSale's equity at 2020-06-30, 5,000,008 for 287,107,000). No amendment
  of either lists the item; all 199 amendments that do are 8-K/As.
- A report filed after the day is the business's, not the shell's, where it gives total assets for
  an earlier day (a comparative) more than 5% from every figure the CIK's own reports gave that day
  before the day (and not 1,000 or 1,000,000 times one), unless a later report of the CIK for the
  same day agrees with them. 218 of the 422 reports give such a comparative: 213 agree (to the
  dollar but one, 0.18%), 5 lie 41% or more away. Four are the business's: Ensysce's 10-Q for
  2021-06-30 (the combination closed 2021-06-30, its 8-K dated 2021-07-07: 2020-12-31's 351,807 for
  its SPAC's 12,854,634), T3 Defense's 10-K for fiscal 2023, Cycurion's 10-K for 2024 and Fortune
  Valley's 10-Q for 2018-03-31. Read as the shell's, they put later filings' other lines first
  (Ensysce's Q2 2021 ProfitLoss, -957,611, for the owners' -935,544; T3's cash with restricted cash,
  2,384,417, for 364,023). The fifth, OneMedNet's 10-Q of 2023-11-20, gave OneMedNet Corp's
  statements and was withdrawn by a non-reliance notice; its 10-Q/A of 2023-12-18 gives the SPAC's
  again, so it stays the shell's (else its original nine months stand beside its restated 2022: Q4
  net income -26,393,940 for -8,052,000). A report with no earlier day to compare stays the shell's.

A fiscal Q4 is one entity's year less its own nine months wherever the shell's own figures can tell
the two apart (below). 172's basis (the nine months as filed by
the year's day) takes nine months of the served year's side first; 221's first-filed figures keep
264's order, so 221's year as of a day still pairs a shell's year with the shell's nine months
(Hyliion's Q4 2019 stays 582,820, the SPAC's 10-K year less its nine months, beside Hyliion's own
year); a year whose versions are of both sides, after nine months without a basis figure, keeps the
nine months' side's versions (RUM Group's Q4 2021: its own year less its own nine months,
-10,548,573, not the SPAC's year less them); and where no year of the nine months' side can pair (as
`gold.quarterly_candidates` reads a year: for nine months a filing changed, one filed on or after
their day; AmeriGuard's shell's 2021 year came first: 264 derived its financing as a shell 10-K's
year less them, 14,292, and a draft of 265's the combined company's year less them, -686,043) and the shell's figures say two entities (it gave the period whose
served figure is the combined company's, none of its figures within 0.5%), the nine months carry
264's marker and no Q4 is derived (Aedis Energy's Q4 2022 investing: the combined company's year,
-4,973,000, less its SPAC's nine months, -232,300,000). `ops.check_financials` names such a quarter
as 264 does (`series_gap`, `recast_nine_months`: nine months not on the year's basis); no check
changes, and the web words a gap whose nine months were filed before the year's report as nine
months on another basis (a reverse merger's among them), not a later recast. No second or third
quarter is one entity's year to date less the other's shorter period either: where a first quarter
or half year and the year to date after it are of two sides and two entities by the same test, the
shorter carries the marker and 265's `gold.quarterly_candidates` (264's plus that one reading, for a
year to date under 300 days, so 264's nine-month markers stay the fourth quarter's alone) derives
none (Jasper Therapeutics' Q3 2020: its own nine months as tagged, 21,682,000, less its SPAC's half
year, -2,003,200, gave 23,685,200; its own quarter, -10,825,000, is served). The check doesn't name
such a quarter (its `recast_nine_months` reads a year's nine months; `series_gap` waits for two
quarters in a row). The test needs the shell's own figure for the longer period: where the shell
never gave it (most de-SPACs' years), it can't decide, and the quarter stays 264's. About 330 derived
quarters are of that kind (2026-12-08, silver facts, sides by filing days: 164 fourth quarters at 50
companies, 166 second or third at 61), some of two entities (Parabolic Technologies' Q4 2023
investing, 17,954,846: its 10-K year, 0, less its SPAC's nine months); 264 served the same values.
Net income's 198 (4) days read only pairs of one side. A first draft without the
pairing ranked the shell first in 221's first-filed figures too (Clover's 2020 nine months then
counted as never changed, and 221 took its SPAC's 10-K year: Q4 3,256,160 for -126,391,000) and
served 782 changed derived quarters, many of two entities.

Residuals: a filing other than a report filed after the day (an S-1, an S-4, an 8-K) is the combined
company's even where it carries the shell's own statements: of 492 quarters citing such a filing for
a period before its event (24 companies), 29 at 6 differ from 264's; Freenome's, Merlin's and
Teamshares' S-1s carry their SPAC's balance sheet (14 fourth quarters of 2025 the SPAC's year less
the combined company's nine months: Teamshares' investing -246,411,000 for 264's 0), Enhanced
Group's and Factorial Energy's the business's (13, right), National Energy Services Reunited's 6-K
its own comparatives (2). Telling them apart is total assets compared the other way (a non-report
agreeing with the shell's reports), a rule of its own: the owner's call. `shares=as_filed`
(per_share.py rule 5) reads each period's first periodic filing, before the day the shell's; a shell
that only began operating files later comparatives of the same entity, which the rule then prefers
(mostly roundings and its own restatements; Visium's share counts and EPS tagged under each other's
tags are wrong). Ranking the shell's filing before a later filing's tag rank serves a later
filing's figure under a lower-ranked tag where it is wrong: Visium's EPS for the quarter to
2017-12-31, 777,893 (264: 0), and weighted shares of 0.35 and 0.21 (264: 1,908,223,525 and
2,333,679,247), share counts and EPS under each other's tags; ANI Pharmaceuticals' 2012 weighted
shares, 0 (264: 21,757,906), an empty count 209 doesn't catch. An amendment listing 5.06 with no
original for its event takes its own report date as the day, months after the combination at 6
CIKs (7 days; 4 best_facts values and 2 quarters change, 0000928953's 2015 equity -29,731 for
-30,000). Telling those apart needs the filings' figures compared, a rule of its own. A
report filed after the day with no comparative to read stays the shell's (iWallet's 10-Q of
2014-08-19: 215 leaves out the shell's $15 for its one comparative day).

Measured on hermes (2026-12-08, read-only; both bodies inline). 716 days under the rule at 674 CIKs
(683 originals listing 5.06: 673 8-Ks, 8 8-K12Bs, 2 8-K12G3s; 199 8-K/As); 422 reports at 298 CIKs
filed after a day for a period ending before its event (4 the business's). 264's best_facts beside
265's, and 264's quarterly_candidates over 264's beside 265's over 265's, over the 674 companies:
best_facts changes 2,094 figures' values at 363 companies (balance sheet 1,636 at 347, flows 283 at
76, per-share 83 at 24, share counts 92 at 26), 634 only their citation (98), 2,657 only the basis
and version columns (291); none gained or lost; changed rows carry 881 new markers on first quarters
and half years, 129 on nine months. Gold's quarters: 2,096 served values change at 367 companies
(balance sheet 1,636, flows 356, per-share 50, share counts 54), 531 only their citation; 338 are no
longer served at 126 companies (290 second or third quarters at 100, 48 fourth), 1 is. Of the 338,
313 were derived from a shell's and the combined company's filings under 264, 14 are a shell's own
Q4 beside a year now the combined company's, 8 a shell's own second or third quarter (change in
cash) beside a year to date now the combined company's, 3 Ensysce's (of two sides once its business
report is counted). The 48 fourth quarters' nine months all carry the marker the check reads; 40
were filed before the year's report, 8 after. Derived quarters whose two filings are of two sides by
the days alone (the balance sheet test not applied): 1,139 at 269 companies under 264, 659 at 158
under 265; 509 no longer (313 left out, 140 another value, 56 the same value from other filings), 29
newly (all at 264's value, 28 citing another filing), the 630 in both at 264's value. The draft
before (a Q4 test only) left 13 new values of two entities, second and third quarters at 9
companies: 8 are left out now, 5 the combined company's own quarter. The 10 companies whose day is
an 8-K12B or 8-K12G3: 31 best_facts values at 7 change, 39 served quarters (31 balance sheet, 8
flows).

Companies with no 5.06 day are 264's: pre_combination is 0, so no edit of best_facts applies, and
quarterly_candidates reads a marker only before a year to date under 300 days, while 264's marker
needs a year to date before its own and 80-100 days shorter. silver has 4,133 such chains of three
periods (each first period under 80 days: inception stubs) at 727 CIKs, 157 companies'; 264's
best_facts marks no period under 220 days at the 156 outside the population. 40 random companies
without a 5.06 day: every best_facts row and quarter the same. Samples read against their filings
(first drafts, 2026-12-07 and 08): 42 changed served figures, 41 right (Teamshares' S-1, the
residual, wrong); 52 best_facts value changes, 47 right, 2 wrong (Visium's share count 0.21, an EPS
under a share tag; Accredited Solutions' current debt, one instrument for another), 1 a $1 rounding.
No reference set row changes: of its 91 companies only Tigo Energy has a 5.06 day, and its changes
end 2021-12-31 to 2023-03-31.

Cost (2026-12-08, inline, twice each; best_facts, then quarterly_candidates over it): Apple 1.30 s
for 264's, 1.28 s for 265's (1.31 s, 1.30 s); JPMorgan 1.13 s, 1.17 s (1.21 s, 1.21 s); GE 1.31 s,
1.35 s (1.43 s, 1.45 s); Southern 0.97 s, 0.99 s; Honeywell 1.19 s, 1.19 s (1.27 s, 1.31 s); with
hash and merge joins off Apple 1.41 s, 1.44 s (2.03 s, 2.07 s), JPMorgan 1.15 s, 1.21 s (1.58 s,
1.66 s). At most 0.08 s more (JPMorgan: its days read its CIK's 172,850 submissions); the five large
companies' rows 264's. Apple's plan cost estimate 33,030 against 264's 29,431 (34,878 against 31,274
with quarterly_candidates). The balance sheet test reads versions_raw only where a report filed
after a day gives figures. The days are read by windows over each CIK's filings: a first form with
correlated subqueries raised the estimate past `jit_above_cost` and JIT compiling added 1.6 s to
every call. Rules version 265 (the check stays 264); the gold, known and check catch-ups pause for
the owner's rebuild. Test: tests/golden/test_shell_history.py (Opendoor's fixture; Addentax's,
Hyliion's, Clover's, Lucid's, SDR Drone's, RUM Group's, Aedis Energy's, Ensysce's, OneMedNet's,
AerSale's, Jasper Therapeutics' and AmeriGuard's companyfacts, trimmed, with their 8-Ks, 8-K12Bs,
8-K/As and reports). Backout `shell_history_265.sql` (264's two functions).

### 270_instruction_exhibit_dots.sql

A 40-F exhibit typed by Form 40-F General Instruction with a dot after the paragraph's letter (a
follow-up to 261; finding 99, the owner's decision 26(c)). CIBC's 2022-2026 40-Fs type their annual
report "EX-99.B3(A)" to "(D)", 261's shape; its 2015-2021 40-Fs type the same exhibits
"EX-99.B.3(A)" to "(D)", their certifications "EX-99.B.6(A)(1)" and "(2)" and their consent
"EX-99.D.9", none of which 261's `index.INSTRUCTION` took. After 261's `doc-fetcher-exhibits --form
40-F --cover-only` run (2026-12-07), CIBC's 2022-2026 40-Fs held 4 exhibits each (20 sections keyed
EX-99.B3(A) to (D), 0.98-1.08 million characters a filing) and were re-checked the same day; on
hermes on 2026-12-08, 9 `cover_only` findings were left: CIBC's 7 2015-2021 40-Fs (no exhibit
stored; covers of 7,095-16,816 characters) and Orion Digital's and BriaCell's 2021 40-Fs
(certifications and consents only, as the filings say). Each of CIBC's 12 stored covers lists
B.3(a) to (d), B.6(a)(1) and (2) and D.9 as its exhibits. No other stored 40-F or 40-F/A (1,199 and
136) and no stored 6-K or 6-K/A (16,905 and 382) cites an exhibit by General Instruction or as
"99.<letter>" (five 6-K table cells read "Exhibit A" before a figure). EDGAR's index pages are not
stored, so no stored row shows the dotted types themselves: what hermes shows is that 261's run
stored none of the 7.

doc-fetcher's `index.INSTRUCTION` and `index.INSTRUCTION_DROPPED` take an optional dot after the
letter, so B.(6)(a) certifications and D.(9) consents stay out in both spellings. The stored type is
the one filed (bronze keeps the SEC's), so CIBC's annual information form is keyed "EX-99.B.3(A)"
before 2022 and "EX-99.B3(A)" since; no What changed diff reads a 40-F (0 `gold.section_diffs` rows
of a 40-F or 6-K on hermes, 2026-12-08), so nothing pairs across the two. 270 replaces
`ops.section_key_valid` with 261's body and `\.?` after the paragraph's letter (twin: services/parser
`invariants.EXHIBIT`, which test_invariants compares with this, the newest migration replacing the
function). The longest key it allows, "EX-99.B.10(A)(1)", is 16 characters: the Query API's
`research.SECTION`, the web route's `SECTION` and the agent screen context's `section_key` (up to 16
of A-Z 0-9 . ? ( ) -) take every one, "EX-99.B.6(A)(1)" included (tests pin it in each). The agent's,
MCP's and report tools' key patterns still take EX-99 and EX-99.N alone.

No stored finding changes, so `ops.check_sections_version()` stays 95 (as in 199, 210, 211 and 261):
on hermes on 2026-12-08, 0 of the 393,051 stored sections keyed EX- fail 261's pattern or 270's,
and none of the 5,549 `invalid_key` findings names an EX- key. Cost: a million keys (ten shapes,
dotted and not) took 0.99-1.15 s under 261's pattern and 1.08-1.09 s under 270's, 0.29 s of it
making the keys.

Deploy: after 270, the owner runs `doc-fetcher-exhibits --form 40-F --cover-only` once more. It
takes the 9 filings the finding names: 9 index requests, CIBC's 7 x 4 annual report exhibits (28)
and Orion Digital's and BriaCell's 10 stored exhibits again (an insert skips a stored type; both are
queued for re-parsing again), 47 requests in all. By CIBC's 2022-2026 exhibits (0.71-0.76 MB of gzip
a filing), at most about 5.3 MB stored and 7.6 million characters parsed; each 40-F that gains
exhibits is re-parsed and re-checked. Done when `SELECT f.accession_no FROM ops.section_findings f
JOIN bronze.filing_documents d USING (accession_no) WHERE d.form LIKE '40-F%' AND f.check_name =
'cover_only'` names only Orion Digital's (0001564590-21-015848) and BriaCell's
(0001493152-21-026729). Were CIBC's older indexes typed yet another way, those 40-Fs stay findings
and the run logs each exhibit "not stored: type" (`index.note_left_out`). Locks: CREATE OR REPLACE of
a function (catalog only). No backout guards it; undo: 261's `ops.section_key_valid`.

The run (2026-12-10 UTC) found every 40-F done but logged one spelling: CIBC's 2020 and 2021 40-Fs
number a certification "EX-99.B.6(A)1", a bare "1", no key and so rightly left out. doc-fetcher's
`index.DROPPED` now takes that spelling too (no migration: no key changes).

### 271_backlog_speed.sql

The hourly catch-up stalled once the rules-257 rebuild had stamped every company. On hermes on
2026-12-08 `ops.catchup_status` read gold stalled 1,302 behind with 0 done in a day, known 6,845
behind and check_financials 3,733; the segments job's log of 17:09-19:04 UTC: check_financials 200
done in 76 minutes, then gold and known 0 done after 19 minutes each. `catchup.py` calls
`ops.company_backlog(kind)` to pick each batch and to record each run, and check_financials' and
known's backlogs call the gold backlog inside (their NOT IN): each call took about 19 minutes, so
the job's budget went to measuring.

253's clause made a company's gold due when a release one of its CIKs filed with other registrants,
stored under another's CIK, is read after the build. It joined `silver.filings` for each company
as a correlated SubPlan. The view is bronze.filings UNION ALL the bronze.submission_filings rows
bronze.filings lacks (an anti-join), and the company's CIK never reached that branch: each
execution produced the view's every 6-K and 6-K/A row and kept the company's (the installed plan's
estimates: 590,706 rows from 597,970 submission rows, cost 725,519 a company), about 0.18 s each.
The version test comes first in the OR, so while companies were behind on version the SubPlan
seldom ran; once the rebuild stamped them it ran for nearly all of the 7,144 companies current on
version (the 165 clause's loops in the new body's EXPLAIN ANALYZE): 21 minutes for the gold backlog.

271 finds those companies once a call, a hashed SubPlan: from `silver.release_reads`, each read's
filers by its accession (bronze.filings' 6-K and 6-K/A rows by their key, and the submissions' 6-K
and 6-K/A rows whose accession_no and cik bronze.filings lacks), their companies through
`silver.company_ciks`, kept where the read is later than the company's gold build
(`ops.company_builds`' gold row, the outer query's `b` when the kind is gold). Those are exactly the
rows `silver.filings` (219's view) gives those forms: every bronze.filings row, its form the
form_type (the view's LEFT JOINs drop no row, and EXISTS ignores the rows they repeat), and every
submissions row with no bronze.filings row of its accession_no and cik; no cast, no normalisation,
every column text NOT NULL in the default collation, no RLS on either table. The other clauses
(074, 165, 167, 232, 086) were already index probes for each company (4-37 us each); the NOT IN
is a hashed SubPlan computed once a call, so it costs the gold backlog's second. The indexes it
reads (bronze.filings' and the submissions' (accession_no, cik) keys, company_ciks' and
company_builds' keys) were there: none added.

Measured on hermes (2026-12-08, read-only). Each kind's old (253) and new body inlined as queries
(`p_kind` as the literal, the NOT IN's gold backlog inlined from the same body), run back to back
in one REPEATABLE READ snapshot, every row printed and compared as (company_id, built_at, failed):

| Kind | Rows (each) | Symmetric difference | Failed (each) | Old | New |
|---|---|---|---|---|---|
| gold | 1,302 | 0 | 0 | 1,273.2 s | 1.16 s |
| check_financials | 3,733 | 0 | 0 | 1,273.3 s | 1.83 s |
| known | 6,845 | 0 | 0 | 1,273.3 s | 1.11 s |
| check_segments | 0 | 0 | 0 | 58 ms | 49 ms |

(Snapshots at 21:01, 21:23 and 21:44 UTC; check_segments at 21:01.) No company is due by 253's
clause alone today: it names 305, each also due by version or by 165's clause. So the clause itself
was compared too, over all 16,666 release reads in one statement (22:06 UTC): their 6-K filer
rows through `silver.filings` and through the bronze tables by accession give 16,987 (accession,
CIK) pairs each, symmetric difference 0; 321 of them are filers other than the storing CIK, and 4
companies have a co-filed release stored outside their lineage. No failed flag is set on hermes;
the DB test sets one. The clause's build test was then made a NOT EXISTS anti-join (db/CLAUDE.md's
rule for backlogs) in place of a LEFT JOIN on company_builds; against that draft (22:36 UTC) the
clause names the same 305 companies and the gold backlog the same 1,302 rows, 0 different.

EXPLAIN (ANALYZE, BUFFERS) of the new body alone (about 21:01 UTC): gold 677 ms, check_financials
1,037 ms, known 630 ms, check_segments 47 ms. The gold kind's plan, condensed:

```
Hash Left Join (companies x catchup, company_builds b)                    rows=1302
  Filter: version < 257 OR (SubPlan 1) OR (hashed SubPlan 2)
  SubPlan 1 (165): company_ciks_company -> release_reads_cik (cik, read_at)  7,144 loops, 4 us
  SubPlan 2 (253, once): Seq Scan release_reads (16,666 rows)
    -> Append: filings_pkey (accession_no), form 6-K/6-K/A
             | submission_filings_pkey (accession_no), form 6-K/6-K/A,
               anti-join filings_pkey (accession_no, cik)
    -> Memoize company_ciks_pkey (cik) -> Hash Anti Join company_builds (gold)   266 ms
Execution 544 ms, JIT 245 ms (the NOT EXISTS form, 22:36 UTC)
```

check_financials' and known's carry the same as their NOT IN's hashed SubPlan (about 0.3 s, once);
074's and 167's probes take 19 and 37 us a company.

The new plan's estimate (about 950,000: the planner's 16,421 reads at about 58 each) is above
`jit_above_cost`, so it compiles: 238 ms of the gold backlog's 677 ms. `SET jit = off` would keep
the function from being inlined (`p_kind` would no longer fold to a constant), so JIT stays on.

Speed only, the same rows: no version bump (063's precedent), nothing paused or stamped, nothing
to run after the deploy (the next hourly run's catch-up picks its batches in about a second). The
backouts' guards of `equity_basis_257.sql` to `release_owners_253.sql` expect 271's body: the one
line `scripts/backout_guards.py` changes at the head is `ops.company_backlog`'s md5 in those five
files, the md5 of the migration's body (as test_backouts' `migration_md5` reads it; written without
a database here, checked by CI's test_backouts). `release_owners_253.sql` puts back 232's, which
undoes this too. No backout file: 253's body undoes it by hand. Locks: CREATE OR REPLACE of one
function (catalog only). Test:
tests/integration/test_catchup.py (253's body as a temporary function beside 271's for every kind
over a fixture hitting each clause, and 253's co-filed release by the feed's and the submissions'
rows).

### 272_company_tag_key.sql

A tag mapped for one company could serve no other (the owner's decision 32 (a), finding 110):
055 keyed `silver.metric_tags` (metric, taxonomy, tag) when it added `company_id`, so once 217
mapped `RevenueFromRenderingOfTelecommunicationServices` for Telefonica Brasil, Telkom Indonesia,
whose income statement's top line is that tag alone, could not have it.

272 keys the table (metric, taxonomy, tag, company_id), UNIQUE NULLS NOT DISTINCT: one
every-company row (company_id NULL) per metric, taxonomy and tag, as before, and any company's own
row of a tag besides. Three choices:
- A company's own row of a tag an every-company row maps to the same metric is never added: gold
  would read the fact twice (usable_facts joins both). No constraint can say so across rows; the
  integration test checks the table holds none.
- UNIQUE (metric, priority) stays, so a second company's row of a tag takes a priority of its own
  after every row before it (Telkom's 25, after 217's 15-24). Each company reads the every-company
  rows and its own, so two companies' rows never rank against each other; one priority a row keeps
  each company's tags a strict order (best_facts ranks by priority, refresh_filing_facts keeps the
  first of a fact's rows) where a shared priority would tie them, and no new row ever ties an old.
- No rules version: no gold rule changes, and a bump would rebuild every company for one
  company's row (084's Walmart rows didn't bump either). Telkom is rebuilt by hand after the
  deploy (db/README.md, 272).

The readers (hermes' pg_proc, 2026-12-08). Eleven functions name "metric_tags"; two of them,
`gold.refresh_segment_financials` and `silver.refresh_segment_facts`, read only
`silver.segment_metric_tags`, a table of its own that 272 leaves alone. Seven of the nine that
read `silver.metric_tags` took a tag as the every-company row or the reading company's own
already: `gold.usable_facts`, `gold.share_scales`, `gold.figure_facts`, `gold.per_share_originals`
(every-company rows only), `silver.refresh_financial_facts` (217's own-company clause),
`silver.refresh_filing_facts`, `silver.refresh_registrant_facts`. `ops.coverage_found` reads the
names into a list and an EXISTS, where a name listed twice changes nothing. facts-fetcher's
`mapping()` keeps the every-company tags as one set and each company's own as its own set.
`ops.check_financials` didn't, in three CTEs:
- mistagged (a figure for a period ending after its filing) joined by tag name alone, so Walmart's
  own net sales rows (084: RevenueFromContractWithCustomerExcludingAssessedTax, SalesRevenueNet)
  read every company's revenue under those tags as net sales too: 236,366 and 117,688 facts at
  3,305 and 1,360 other companies, 7 of them ending after their filing, so 7 `net_sales`
  findings at 7 companies with no net sales line. Inline over every company, 612 latest findings
  at 246 companies before and 605 after, the same company, metric, period, filing, date and count
  but those 7.
- debt_scale joined by name alone too, sign_cos by taxonomy and name without the company. No debt
  tag is mapped in two taxonomies, and their metrics' company rows (Ford's and GM's member sums)
  name tags only those companies' facts hold (the facts a
  name-only join reads through another taxonomy's row are net income's ProfitLoss, 379,556 and
  18,064, which sign_cos already joined by taxonomy), so they read the same rows; they are joined
  as mistagged now so that none ever reads another company's row.
- Where one filing gives two tags of the metric for the period, mistagged and debt_scale now name
  gold's first (priority) rather than the plan's first. The old body's pick among them was the
  plan's, so how many findings name another tag varies from run to run (14 of the 605 in the two
  inline runs here).

Cost: the three CTEs old and new, three runs each, for Apple, JPMorgan, Walmart, Telkom, GE and
Ford: 2.2-12 ms warm, old and new within 0.4 ms, also with hash and merge joins off. Check version
272; its catch-up stays paused (264's), one re-check of every company for both.

The six companies finding 110 named, against 217's rule (the tag is the company's whole revenue,
its income statement's top line, in its own reports), read from their latest annual reports'
printed facts and statement tables (`silver.printed_facts`, `silver.filing_tables`):

| Company | Tag a row would map | Its income statement | Row |
|---|---|---|---|
| Telkom Indonesia | telecommunication services (Telefonica Brasil's) | "REVENUES" 146,742 / 149,967 / 149,216 billion rupiah (2025-2023), only under the tag (its segment note's RevenueFromExternalCustomers 146,742 too), then expenses down to operating profit 34,057 | added, priority 25 |
| BW LPG | transport services (Volaris') | "Revenue - Shipping" 1,015,745 and "Revenue - Product Services" 2,566,394 thousand USD (2025, the latter its own `bwlp:` tag), no total: the tag is 28% | none: a sum of a standard and an own tag, which `silver.metric_sums` can't scope to a company |
| argenx | sales of goods (Nyxoah's), revenue and operating income (StoneCo's) | "Product net sales" 4,151,316, "Other operating income" 96,734, "Total operating income" 4,248,050 thousand USD (2025); collaboration revenue under every company's RevenueFromContractsWithCustomers (2022: 10,026; 2023: 35,533) | none: product sales a part beside collaboration revenue, the total adds other income; a company row ranks after every company's tags, so gold would keep 2023's 35.5M of collaboration revenue beside 1,190,783 of product sales |
| Oculis | revenue and operating income | 1,199 / 686 / 883 thousand CHF (2025-2023), equal to RevenueFromGovernmentGrants | none: grants, no revenue |
| Abivax | revenue and operating income | "Total operating income", other operating income alone: 4,570 / 12,449 / 4,621 thousand EUR (2025-2023; 2024's holds 4,140 of government grants) | none: no revenue |
| Samfine | revenue not from contracts (Aprea's) | revenue from third parties 168,737,530 and related parties 1,053,547 HKD (2025), no total line; the tag's 6,641,275 equals ContractWithCustomerLiabilityRevenueRecognized | none: a contract liability note's figure, about a twenty-fifth of its revenue |

The five keep their `ops.coverage` rows (218's revenue_tag, fixable): what they need (a company
sum, a rule for argenx's sales line, a non-revenue reason for the grant filers) is the owner's.
argenx's is more than a gap, and was before 272: gold serves its 2023 revenue as 35,533,000, the
collaboration revenue alone (RevenueFromContractsWithCustomers), against 1,190,783 thousand of
product net sales that year (`gold.financials` on hermes, 2026-12-08).

Only Telkom's figures change. Of the ten stored companyfacts payloads that hold the
telecommunication tag (the projection keeps every mapped tag's facts: KT, Telecom Argentina,
Telkom, Cresud, Telefonica Brasil, Turkcell, Sify, TELUS and two CIKs that are no company here),
217's read with Telkom's row adds 33 silver facts, all Telkom's (25 in rupiah for 2015-2024, 8 US
dollar translations gold doesn't read: one currency a company), and none with today's rows; no
stored filing projection holds the tag; silver's 27 facts under it are Telefonica Brasil's, which
read its own row alone. Telkom's 2026 20-F (its 2025 year, filed 2026-05-15) was projected from its
stored instance before the row existed, and the extras never re-read a filing at the current
extractor version, so `--accessions` names it once (no SEC request). Gold has Telkom's net income
and operating income for 2015-2025 and, after it, revenue for the same years.

Locks: the key swap takes ACCESS EXCLUSIVE on `silver.metric_tags` (227 rows, 112 kB: the index
builds at once), which every silver refresh, gold build and check reads, holding ACCESS SHARE to
its transaction's end: a check_financials catch-up batch ran a median 95 s and up to 12.4 min, a
gold batch 55 s and 2.3 min (ops.company_builds, the day before). So the swap is the migration's
first statement and waits 3 s at a time (lock_timeout: readers queue behind it no longer), trying
again 12 s later, up to 100 times (25 minutes, inside the migrate Job's 60), so it meets a batch
boundary; then it fails, changing nothing. Tests: tests/golden/test_company_tag_key.py (Telkom's
and KT's companyfacts, trimmed, and Telefonica Brasil's: KT's payload gives the telecommunication
tag and two more companies' own tags and reads none), tests/integration/test_company_tag_key.py
(the key), test_filings (a third company's row of the tag read from its own filing, not
NVIDIA's), test_gold_selection (revenue after its filing is no net_sales finding). Backout
`company_tags_272.sql`.

### 273_replay_jit.sql

The 'known' catch-up (gold's history, 086) ran 6.9-8.0 s a filing date in the rules-257 batches of
2026-12-09/10: 371-449 s a company for the oldest registrants' 61-76 dates. Most of it was
compiling. `gold.replay_known` rebuilds a company's history one view per filing date, each date one
statement: `v`, the view (`gold.financial_rows(ARRAY[company], d)` and `gold.input_values`,
MATERIALIZED), `open`, the versions believed until then, `diff`, a FULL JOIN of the two, and the
data-modifying `closed` and `written`. That statement plans at a cost of about 151,700 for Apple
(156,482 for GRAIL), above `jit_above_cost` (100,000, the default). jit is on, and nothing turns
it off for the catch-up: no role or database setting, and the catch-up's connection sets none (the
Query API's Store sets `jit = off` per transaction; 253's `gold.release_owners` has `SET jit = off`).
So LLVM compiled about 7,800 expressions on every date (about 9,200 with 263-265's bodies):
expressions and tuple deforming only, the cost being under `jit_inline_above_cost` and
`jit_optimize_above_cost` (500,000), and still 5.0-5.7 s a date whatever the company's size, for
no gain in execution (the same buffers, all hits).

Measured on hermes (2026-12-10, read-only, two independent measurements agreeing). EXPLAIN
ANALYZE, Apple as of 2020-01-29: 7,807 ms, JIT 5,033 ms of it; with jit off 2,591 ms. The replay
statement for one filing date:

| Company | jit on | jit off |
|---|---|---|
| Apple | 7.72 s | 2.01 s |
| Neonode | 7.09 s | 1.51 s |
| SiTime | 6.16 s | 0.76 s |
| VisitIQ | 5.45 s | 0.28 s |
| GRAIL | 5.61 s | 0.34 s |

A company of n filing dates takes about n x (5.5 + 0.025 n) s: a fixed part a date (the compile)
and a part growing with the history each view reads. That fits 31 catch-up batches (66,189 s
predicted, 67,903 s observed); with jit off the same batches are about 15,000 s. The pass at rules
165 ran about 1.25 s a date fixed + 5.4 ms x n. What is left of 257's backlog: about 445-452 hours
of work as is, about 86 with jit off. 263-265's rules bump replays every company: 6,676 companies,
245,783 filing dates, about 513 hours (21 days) as is, about 98 with jit off (about 6 days or more:
the segments job gives the catch-up at most 2,400 s an hour, known after gold and check_financials).

273 sets `jit = off` on the function (`ALTER FUNCTION gold.replay_known(text, date) SET jit =
off`). A function's SET holds for every statement it plans and runs, through plpgsql's plan cache
(tested: 271 ms against 5,449 ms a date), and the caller's own setting is back once the call
returns. `replay_known` is plpgsql and never inlined, so the SET costs no inlining: 271 left
`ops.company_backlog`'s JIT on because a SET would have kept that SQL function from being inlined
(`p_kind` folding to a constant). Both writers of the history go through it, each by
`gold.replay_companies`: `gold.rebuild_known` (the catch-up) and `gold.refresh_known` (from
`gold.refresh_financials`). `replay_companies`' once-a-company reads (`gold.knowledge_facts`,
`gold.known_changed_from`'s body) plan at about 13,400 for Apple, below the threshold, and are left
as they are.

Speed only, the same rows (JIT changes how expressions run, not what they give): no version bump
(063's precedent), nothing paused or stamped, nothing to run after the deploy. The gold and
check_financials kinds may pay JIT too (`gold.refresh_financials`' own statements and
`ops.check_financials`): not measured, not changed here. Time a pipeline change with jit on, as
production runs it: an inline timing with jit off (245's, among others) can't see a body's cost
crossing the threshold.

Locks: ALTER FUNCTION rewrites one `pg_proc` row (catalog only; lock_timeout 3 s). It waits on no
running replay, which may finish its batch with the setting it started with; the next batch (its
own transaction) reads the new one. No backout
file: the backout guards (`scripts/backout_guards.py`, `snapshot`) hash `pg_proc.prosrc` only,
which ALTER ... SET leaves as 086 wrote it, so every guard still holds. Undo by hand: `ALTER
FUNCTION gold.replay_known(text, date) RESET jit`. A later `CREATE OR REPLACE` of the function
clears the setting (it takes every property but the owner and the grants from its own text), so it
repeats `SET jit = off`. No backout restores the function (`point_in_time_085.sql` drops it with
the history); one that did would put jit back on unseen by the guards and by the test, which reads
the migrated head. Test: tests/golden/test_point_in_time.py (`proconfig` holds `jit=off`, and the
function is plpgsql).
