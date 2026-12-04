# db

All SQL for Tributary. Two Postgres databases on one server:

| Database | Migrations | Contents |
|---|---|---|
| `tributary` | [`migrations/`](migrations) | the bronze / silver / gold medallion, the access tables, ops tables and views |
| `app` | [`app/migrations/`](app) | users, organizations, plans, grants, watchlists, saved work, filing alerts, watched screens ([app/README.md](app/README.md)) |

OpenFGA keeps its own `openfga` database, migrated by OpenFGA itself.

## Schemas in `tributary`

| Schema | Holds | Written by |
|---|---|---|
| `bronze` | data as received: `filings` (filings.raw sink), `submissions` / `submission_filings` (every filer's filing history and 8-K items), `company_facts` (XBRL payloads), `filing_documents`, `filing_exhibits` (gzip), `filing_xbrl` (facts extracted from the documents' inline XBRL), `filing_instances` / `filing_facts` (a filing's own XBRL where companyfacts lacks it), `ownership_documents` (Forms 3/4/5 as filed), load checkpoints | bronze-loader, company-loader, facts-fetcher, doc-fetcher |
| `silver` | typed and resolved: `companies`, `company_ciks`, `company_aliases`, `metrics`, `metric_tags`, `metric_sums`, `member_sums`, `financial_facts`, `filing_sections`, `filings` (view), `sic_sectors` / `company_sectors` (view), `segment_axes`, `segment_metrics`, `segment_metric_tags`, `segment_facts`, `insider_filings`, `insider_transactions` | company-loader, facts-fetcher and doc-fetcher (via SQL functions), parser |
| `gold` | what the Query API serves, with provenance (FR6): `quarterly_financials`, `derived_financials` (TTM and computed metrics), `financials` / `latest_financials` (views), `filing_sections` (view), `segment_financials` (view `segments`), `section_search`, `section_diffs`, `section_changes`, `business_profiles`, `business_peers`, `business_mentions`, `business_relations` | `gold.refresh_financials`, `gold.refresh_segments`, `gold.refresh_section_search`, parser-index, parser-peers |
| `authz` | `user_access` (private grants: user, company, tier), `user_tiers` (each user's plan tiers), `public_access` (public catalog: company, tier); `readable_companies(tier)`, the read rule every policy uses | authz-sync |
| `ops` | freshness and pipeline-health views for Grafana, the ops exporter and the public status page; the data-quality findings; the shared SEC rate limit; the document crawl's queue; the section index's checkpoint; daily completeness and hourly rechecks; doc-fetcher's outbox and insider queue | the services named per migration below |
| `userdata` | a user's own data (migration 100): `datasets`, `rows` (by company, day and when known), `uploads` (the hourly limit), `series` (view); owner-only, forced RLS on `app.user_id`, nothing grants access; in every backup (it can't be rebuilt) | the Query API, as the user |

Transforms are SQL functions (`silver.refresh_financial_facts`, `gold.refresh_quarterly_financials`,
`gold.refresh_derived_financials`, `silver.refresh_company_metadata`, ...: [transforms/](transforms/README.md)
lists the latest definition of each); Python services only fetch data and call them. Company lookup:
`SELECT * FROM silver.resolve_company('FB');`.

Row-level security: the Query API's queries run as the `query_api` role with the transaction's
`app.user_id` set, and every per-company table it reads has a policy on
`authz.readable_companies(tier)`: private grants (`authz.user_access`) plus the public catalog
(`authz.public_access`, within the user's `authz.user_tiers`). No `app.user_id`, no rows. A few
SECURITY DEFINER functions apply the same rule themselves where a policy can't run an index or
`query_api` has no grant on the values ([rls/](rls/README.md)).

## Migrations

`scripts/migrate.sh <dir> <database-url>` applies `<dir>/*.sql` in name order, each once, in
one transaction together with its row in `public.schema_migrations`.

```bash
make migrate    # both databases, from .env
make seed-app   # demo users in the app database
make psql       # psql shell on tributary
```

Files are numbered (`001_bronze.sql`, ...) and never edited after they land: changes go in a
new file. On k3s, the Helm chart's `migrate` pre-install/upgrade Job runs the same script from
the image built by [`Dockerfile`](Dockerfile) and seeds demo users when `demo.enabled`.

A migration that changes which facts gold reads or what it computes reaches existing rows by
itself ([below](#versions-and-catch-up)); `facts-fetcher --rebuild` (`make financials-rebuild`;
production: the `financials-rebuild` job) does it all at once. Those that
replaced gold functions since 038 can be undone by hand from [`backout/`](backout/README.md):
newest first, as the migrate login; each file's guard refuses any other order or login and changes
nothing. Each migration's header has the measurements behind its thresholds and its lock impact on
production.

[`rls/`](rls) and [`transforms/`](transforms) hold no SQL; their READMEs point to the
migrations that define those objects. [`research/`](research) holds read-only queries behind curated
data (the re-registration search behind company-loader's `re_registrations.csv`); never run by a job.

### Acceptance times

Until 2026-12-02 every `bronze.submission_filings.accepted_at` was stored 4-5 hours early (the
loader shifted the SEC's UTC value by the Eastern offset). Since migration 170 `silver.filings`,
which every reader goes through, reads an unmarked row (`accepted_utc` NULL) through
`bronze.submission_accepted_at`, and the loader writes marked rows, so nothing has to be rewritten
for answers to be right. Rewriting the stored rows makes bronze itself right (a reader of the
table must otherwise apply the rule); it is the owner's call, measured on hermes 2026-12-03:
27,474,268 rows, heap 5,086 MB and indexes 3,505 MB at fillfactor 100, so nearly every row gets a
new version and new index entries: up to ~8.6 GB more on disk until vacuum (the files don't
shrink), WAL of the same order (watch `ReplicationSlotRetainingWal`), 995,580 CIKs in batches.
Time one batch first, as the migrate login, then loop until it reports 0 CIKs:

```bash
sudo -u postgres psql -d tributary -q -c "SET ROLE tributary" -c "\timing on" \
  -c "SELECT * FROM bronze.correct_acceptance_times(2000)"      # ~1/500 of the work
while [ "$(sudo -u postgres psql -d tributary -qXAt -c 'SET ROLE tributary' \
  -c 'SELECT ciks FROM bronze.correct_acceptance_times(2000)')" != 0 ]; do :; done
sudo -u postgres psql -d tributary -c "VACUUM ANALYZE bronze.submission_filings"
```

Progress: `SELECT * FROM bronze.acceptance_correction` (last CIK, rows rewritten). Done when
`SELECT count(*) FROM bronze.submission_filings WHERE accepted_utc IS NOT TRUE` is 0.

### Versions and catch-up

Stored data records the version of the rule that built it, and the hourly jobs bring older data up
to date by themselves, oldest first, a budget per run, after their own work (migration 071):

| Kind | Current version | Stamp | Caught up by |
|---|---|---|---|
| parser | `PARSER_VERSION` (sections.py, both parsers) | `silver.filing_sections.parser_version` | `section-index` re-queues documents for `parser-backfill` |
| passages | `SEARCH_RULE` (index.py) | `ops.section_index.passages_rule` | `section-index` |
| diffs | `diff.ALGORITHM` | `ops.section_index.algorithm` | `section-index` (its own run) |
| gold | `gold.rules_version()` | `ops.company_builds` ('gold') | `segments`: the rebuild path, per company |
| checks | `ops.check_financials_version()`, `ops.check_segments_version()` | `ops.company_builds` | `segments`: the check re-run |
| known | `gold.rules_version()` | `ops.company_builds` ('known') and a `gold.known_companies` row | `segments`: each company's history replayed after its gold (086) |
| parser checks | `ops.check_sections_version()` | `ops.section_checks.version` | `section-index` (072) |

**A migration that changes gold's rules or `silver.metric_tags` (anything that needed
financials-rebuild) replaces `gold.rules_version()` with its own number; one that replaces
`ops.check_financials` or `ops.check_segments` bumps that check's version.** Every refresh stamps the
companies it built (`gold.refresh_financials`, `gold.refresh_segments`); a company without a stamp was
built with `ops.catchup.baseline`. Gold writers of one company take turns (`gold.lock_companies`).
Progress for ops_reader: `ops.catchup_status` (behind, in flight, failed, the last day's pace, ETA);
pause a kind with `UPDATE ops.catchup SET paused = true WHERE kind = '...'` (a paused kind is still
measured, the parser kind about daily, and the alert ignores it). The parser kind ships paused: `UPDATE ops.catchup SET paused =
false WHERE kind = 'parser';` starts it. A backout leaves the
versions as they are: run `financials-rebuild` after one.

A run that did nothing says why in `note` (079: `skipped: lock held` while a hand-run job holds
parser-index's lock, with the last count), and a new version's backlog is recorded when its first
run starts. The screener's stored figures (078: `gold.screen_companies`, `gold.screen_figures`) are
written by every gold build and filled for companies without them by the `segments` job's catch-up,
first (`gold.refresh_screen_backlog`); a company without them is read live. Gold's history
(086: `gold.financials_known`) is kept by every gold build for a company the current rules replayed
(the filing dates whose facts changed), and replayed whole by the 'known' kind (every company after
the deploy and after every rules bump; it runs from the deploy, pausable like the others). The dumps
leave the history out: after a restore, the catch-up replays every company.

### What each migration adds

One line each; the full notes (what it changes, why, the measurements) are in [DESIGN.md](DESIGN.md).

- [`001_bronze.sql`](DESIGN.md#001_bronzesql): `bronze.filings`: one row per (filing, filer) from `filings.raw`, the message untouched.
- [`002_companies.sql`](DESIGN.md#002_companiessql): company identity (FR5): companies, CIKs, aliases, `silver.resolve_company`.
- [`003_financials.sql`](DESIGN.md#003_financialssql): XBRL financials: companyfacts payloads, metrics and tags, `silver.financial_facts`, `gold.quarterly_financials`.
- [`004_documents.sql`](DESIGN.md#004_documentssql): filing documents (gzip), `silver.filing_sections` and the view `gold.filing_sections`.
- [`005_filings_coverage.sql`](DESIGN.md#005_filings_coveragesql): `bronze.filings_daily_coverage`: how much of each day the live poller caught.
- [`006_user_access.sql`](DESIGN.md#006_user_accesssql): the `authz` schema and `authz.user_access`, written by authz-sync.
- [`007_query_api_rls.sql`](DESIGN.md#007_query_api_rlssql): the `query_api` role and the first RLS policies.
- [`008_filing_urls.sql`](DESIGN.md#008_filing_urlssql): a column grant on `silver.financial_facts (cik, accession_no)` for citation links.
- [`009_filing_exhibits.sql`](DESIGN.md#009_filing_exhibitssql): `bronze.filing_exhibits`: 8-K exhibits (EX-99.x), parsed as sections keyed by type.
- [`010_ops.sql`](DESIGN.md#010_opssql): the `ops` schema's first freshness views and the `ops_reader` role.
- [`011_bulk_financials.sql`](DESIGN.md#011_bulk_financialssql): every SEC filer's XBRL from the nightly companyfacts.zip.
- [`012_more_metrics.sql`](DESIGN.md#012_more_metricssql): the full income statement, balance sheet and cash flow lines as metrics.
- [`013_submissions.sql`](DESIGN.md#013_submissionssql): every filer's filing history from the nightly submissions.zip; `silver.filings`.
- [`014_gold_calendar.sql`](DESIGN.md#014_gold_calendarsql): calendar quarters, fiscal labels, TTM and derived metrics; the data-quality checks.
- [`015_gold_tiebreaks.sql`](DESIGN.md#015_gold_tiebreakssql): deterministic tie-breaks in gold refreshes.
- [`016_seed_source.sql`](DESIGN.md#016_seed_sourcesql): `source = 'seed'` for history loaded by doc-fetcher-seed.
- [`017_ui_data.sql`](DESIGN.md#017_ui_datasql): what the research UI reads: latest figures, coverage, expected filings, profiles.
- [`018_segments.sql`](DESIGN.md#018_segmentssql): segment and KPI facts from the documents' inline XBRL.
- [`019_sec_rate_limit.sql`](DESIGN.md#019_sec_rate_limitsql): one SEC rate limit for every process (token bucket in one locked row).
- [`020_doc_crawl.sql`](DESIGN.md#020_doc_crawlsql): the document crawl's queue, plan, pause switch and checkpoint.
- [`021_section_diffs_search.sql`](DESIGN.md#021_section_diffs_searchsql): full-text search passages and What changed diffs, built by parser-index.
- [`022_sec_limiter_role.sql`](DESIGN.md#022_sec_limiter_rolesql): the `sec_limiter` role: EXECUTE on the rate-limit functions only.
- [`023_data_notes.sql`](DESIGN.md#023_data_notessql): the `restatement` check and the Query API's read of data-quality findings.
- [`024_gold_ignores_proxy_statements.sql`](DESIGN.md#024_gold_ignores_proxy_statementssql): gold skips facts from proxy and information statements.
- [`025_filing_sections_company_pushdown.sql`](DESIGN.md#025_filing_sections_company_pushdownsql): `gold.filing_sections` keyed by company first, so company filters use indexes.
- [`026_feed_status.sql`](DESIGN.md#026_feed_statussql): `ops.feed_status()`: two freshness timestamps for uptime checks.
- [`027_filing_completeness.sql`](DESIGN.md#027_filing_completenesssql): daily completeness against EDGAR's daily index.
- [`028_public_status.sql`](DESIGN.md#028_public_statussql): the public status page's aggregate functions.
- [`029_gold_quality_fixes.sql`](DESIGN.md#029_gold_quality_fixessql): two causes of quality-check errors in gold fixed.
- [`030_public_access.sql`](DESIGN.md#030_public_accesssql): open access, layer 2: `authz.public_access`, `user_tiers`, `authz.readable_companies(tier)`.
- [`031_gold_one_quarter_series.sql`](DESIGN.md#031_gold_one_quarter_seriessql): one non-overlapping series of quarters per company and metric.
- [`032_open_access_speed.sql`](DESIGN.md#032_open_access_speedsql): fast cross-company reads with the catalog open (latest values, search passages).
- [`033_filing_sections_accession_pushdown.sql`](DESIGN.md#033_filing_sections_accession_pushdownsql): `gold.filing_sections` outputs the accession key so accession filters push down.
- [`034_company_search.sql`](DESIGN.md#034_company_searchsql): `silver.search_companies`: tickers, CIKs and names, ranked.
- [`035_value_readings.sql`](DESIGN.md#035_value_readingssql): the one definition of how a figure may be read (`not_meaningful`, banks, old periods).
- [`036_annual_per_share.sql`](DESIGN.md#036_annual_per_sharesql): `gold.annual_per_share`: the 10-K's own EPS and weighted shares per year.
- [`037_check_segments_subtotal.sql`](DESIGN.md#037_check_segments_subtotalsql): `ops.check_segments` stops adding a reconciliation member that restates the sum.
- [`038_metric_tags_moved.sql`](DESIGN.md#038_metric_tags_movedsql): tags a line moved to, and gold rules backed by `db/backout`.
- [`039_gold_fact_selection.sql`](DESIGN.md#039_gold_fact_selectionsql): `gold.usable_facts` and `gold.best_facts`: which fact gold believes.
- [`040_gold_derived_rules.sql`](DESIGN.md#040_gold_derived_rulessql): stated-year TTM, net debt and other derived-metric rules.
- [`041_quality_findings.sql`](DESIGN.md#041_quality_findingssql): quality findings: annual comparison from `best_facts`, `impossible_value`, `mistagged_fact`.
- [`042_fiscal_year_end_month.sql`](DESIGN.md#042_fiscal_year_end_monthsql): `silver.fiscal_year_end_month`: the month a 52/53-week year belongs to.
- [`043_interest_expense_sign.sql`](DESIGN.md#043_interest_expense_signsql): interest expense read as a cost (`abs(value)`).
- [`044_company_search_order.sql`](DESIGN.md#044_company_search_ordersql): company search ties broken by coverage and name length.
- [`045_filing_events.sql`](DESIGN.md#045_filing_eventssql): 8-K item numbers readable by the Query API (`silver.company_8ks`).
- [`046_sectors.sql`](DESIGN.md#046_sectorssql): sectors: Tributary's own open grouping of SIC codes.
- [`047_business_peers.sql`](DESIGN.md#047_business_peerssql): peers by business: profiles, similar companies and named competitors from 10-K Item 1.
- [`048_bank_metrics.sql`](DESIGN.md#048_bank_metricssql): a bank's own lines (net interest income, deposits, CET1 ...).
- [`049_kpis_cash_flow.sql`](DESIGN.md#049_kpis_cash_flowsql): cash flow subtotals and the KPIs analysts asked for.
- [`050_filers_debt_signs.sql`](DESIGN.md#050_filers_debt_signssql): a filing read as the company its XBRL names; debt signs.
- [`051_filing_figures.sql`](DESIGN.md#051_filing_figuressql): `gold.filing_figures`: one filing's facts as gold reads them.
- [`052_search_sort_total.sql`](DESIGN.md#052_search_sort_totalsql): `gold.search_page`: search with an order and a total.
- [`053_segment_same_basis.sql`](DESIGN.md#053_segment_same_basissql): segment quarters derived on the same basis.
- [`054_insider_transactions.sql`](DESIGN.md#054_insider_transactionssql): insider filings (Forms 3, 4, 5).
- [`055_filing_xbrl_facts.sql`](DESIGN.md#055_filing_xbrl_factssql): a filing's own XBRL where companyfacts lacks it (`source` 'filing', 'filing_extra').
- [`056_ifrs_currencies.sql`](DESIGN.md#056_ifrs_currenciessql): foreign filers: IFRS tags and any ISO currency.
- [`057_currency_readings.sql`](DESIGN.md#057_currency_readingssql): companies read in their own currency; readings say the currency.
- [`058_bank_holding_companies.sql`](DESIGN.md#058_bank_holding_companiessql): Schwab, American Express, Synchrony and Ally read as banks.
- [`059_fetch_outbox_insider_queue.sql`](DESIGN.md#059_fetch_outbox_insider_queuesql): doc-fetcher's document outbox and insider queue.
- [`060_annual_filer_currency.sql`](DESIGN.md#060_annual_filer_currencysql): an annual filer's currency from its TTM rows.
- [`061_screener_currency_inline.sql`](DESIGN.md#061_screener_currency_inlinesql): the currency rule made set-returning so the screener can afford it.
- [`062_segment_refresh_speed.sql`](DESIGN.md#062_segment_refresh_speedsql): segment refresh in time linear in the companies of a call.
- [`063_rebuild_speed.sql`](DESIGN.md#063_rebuild_speedsql): two slow parts of the financials rebuild made faster.
- [`064_revenue_net_of_interest_part.sql`](DESIGN.md#064_revenue_net_of_interest_partsql): two revenue rules in `gold.best_facts` (net-of-interest part, scale slips).
- [`065_search_exact_phrase.sql`](DESIGN.md#065_search_exact_phrasesql): search: a quoted phrase matches its exact words.
- [`066_company_search_classified_first.sql`](DESIGN.md#066_company_search_classified_firstsql): company search: a company with a SIC code before a fund named after it.
- [`067_filing_tables.sql`](DESIGN.md#067_filing_tablessql): `silver.filing_tables`: each section's HTML tables beside its text (parser v7).
- [`068_search_page_furniture.sql`](DESIGN.md#068_search_page_furnituresql): search passages without page furniture.
- [`069_readings_not_computed_stale.sql`](DESIGN.md#069_readings_not_computed_stalesql): readings `not_computed` and `stale`.
- [`070_check_segments_overlap.sql`](DESIGN.md#070_check_segments_overlapsql): `ops.check_segments`: overlapping members aren't a deviation when a set adds up.
- [`071_auto_catchup.sql`](DESIGN.md#071_auto_catchupsql): rule versions, per-company build stamps and the catch-up's state, status and parser re-queue.
- [`072_data_trust_checks.sql`](DESIGN.md#072_data_trust_checkssql): the tag-disagreement check, check tiers and findings per 1,000 figures, parser-output checks, the extremes report.
- [`078_screener_figures.sql`](DESIGN.md#078_screener_figuressql): the screener's latest figures, stored by the gold build; the readings' rules in `gold.reading`.
- [`079_catchup_status_cleanups.sql`](DESIGN.md#079_catchup_status_cleanupssql): catch-up status says why a run did nothing; backlogs as anti-joins; search's old forms dropped.
- [`080_revenue_industry_tags.sql`](DESIGN.md#080_revenue_industry_tagssql): revenue under industry totals (goods, services, real estate) where no other tag gives it; total assets from liabilities and equity.
- [`081_coverage_notes.sql`](DESIGN.md#081_coverage_notessql): the coverage sweep's notes after 080: revenue tagged only yearly, commodity trusts, partners' capital.
- [`082_sector_hvac_controls.sql`](DESIGN.md#082_sector_hvac_controlssql): SIC 3822 (Trane) in Industrials with the HVAC makers.
- [`083_gross_sales_revenue.sql`](DESIGN.md#083_gross_sales_revenuesql): a trading venue's gross sales read as not-meaningful revenue (Bullish).
- [`084_net_sales_gross_margin.sql`](DESIGN.md#084_net_sales_gross_marginsql): Walmart's and Costco's net sales, and their gross margin on them.
- [`085_point_in_time_pipeline.sql`](DESIGN.md#085_point_in_time_pipelinesql): gold's pipeline as pure functions of a knowledge date (`p_as_of`); the same rows.
- [`086_financials_known.sql`](DESIGN.md#086_financials_knownsql): gold's history of itself (`gold.financials_known`): every version of every row, from the filing that first stated it; the 'known' catch-up kind.
- [`087_point_in_time_reads.sql`](DESIGN.md#087_point_in_time_readssql): reading gold as of a day: `gold.financials_at`, the single-company read, the readings' probes with `p_as_of`, restatements.
- [`095_foreign_filers.sql`](DESIGN.md#095_foreign_filerssql): foreign filers' 20-F, 40-F and results-release 6-Ks in the document crawl (`ops.results_release`), and the parser checks' keys for them.
- [`100_userdata.sql`](DESIGN.md#100_userdatasql): Bring your own data: the schema `userdata` (a user's own datasets, their rows by company, day and when known, the upload log), owner-only under forced RLS, in every backup.
- [`110_figures_landed.sql`](DESIGN.md#110_figures_landedsql): `ops.figures_landed_at()`, when the nightly figures last landed (the bulk job's coverage run): when watched screens are checked.
- [`140_per_share_originals.sql`](DESIGN.md#140_per_share_originalssql): `gold.per_share_originals`: each period's EPS and weighted shares as its own filing first stated them (per-share "As filed").
- [`141_public_catalog_size.sql`](DESIGN.md#141_public_catalog_sizesql): `ops.public_catalog_size()`, the public catalog's company count (the status page's, so every page says one number).
- [`165_release_figures.sql`](DESIGN.md#165_release_figuressql): foreign filers' quarters from their 6-K results releases' own tables (`silver.release_reads`, `silver.release_figures`, the `releases` catch-up kind), read by gold after every tag and only where no XBRL figure covers the period; rules version 165, scoped to the companies whose releases are read. A commodity pool's short history and latest figures are out of scope in the coverage sweep, as its missing metrics are.
- [`166_printed_facts.sql`](DESIGN.md#166_printed_factssql): the proof layer, part 1: `silver.printed_facts`, where each inline XBRL fact is printed (parser v9, rule 14); the parser catch-up scoped to the documents version 9 changes, and paused for the owner's OK.
- [`167_fact_gate.sql`](DESIGN.md#167_fact_gatesql): the proof layer, part 2, the gate: every silver fact of a filing with printed facts joined to its printed line and its printed value checked (`silver.fact_gates`, `silver.fact_disagreements`), the `gate` catch-up kind, the `printed_mismatch` finding (check version 167).
- [`168_printed_lines.sql`](DESIGN.md#168_printed_linessql): the proof layer, part 3: `gold.printed_lines` (each figure's printed line through its source fact, read time, under RLS) and trust as a number (`ops.trust_runs`, `ops.refresh_trust`, `ops.public_trust` for the status page).
- [`169_filing_recheck.sql`](DESIGN.md#169_filing_rechecksql): the hourly recheck's record (`ops.filing_rechecks`), the status page's split of how each filing was caught (`ops.public_catch()`: live, the hourly recheck, the nightly check), `via_recheck` in the coverage views; `silver.filings` trusts a recheck row's acceptance time.
- [`170_acceptance_times.sql`](DESIGN.md#170_acceptance_timessql): acceptance times from the submissions data were 4-5 hours early, every one: `accepted_utc` marks rows the fixed loader writes, `bronze.submission_accepted_at` reads unmarked ones corrected (`silver.filings`), `bronze.correct_acceptance_times` rewrites them ([below](#acceptance-times)).
- [`171_pipeline_outputs.sql`](DESIGN.md#171_pipeline_outputssql): `ops.pipeline_outputs`, each scheduled job's last recorded output against its schedule (`PipelineOutputStale`; doc-crawler reports it), with the pure rules `ops.recheck_expected` and `ops.output_stale`; `ops.company_loads`, the companies job's record of each run; `bronze.bulk_loads.checked_at`, the bulk job's record of each check (a 304 included).
- [`172_year_basis.sql`](DESIGN.md#172_year_basissql): gold's fiscal Q4 is the year less the nine months as filed when the year was (IFF's Q4 2025 2,589M, not 5,052M), a TTM sum its restated quarters no longer make gives way to the stated year, a 10-Q's "year" ranks after the 10-K's (Comfort Systems), a 10-K's "quarter" carrying the year's value is dropped (L3Harris), commercial paper joins the current portion (Apple 19,268M), and a Q4 from three release quarters (ASML); rules 172, gold and known catch-ups shipped paused (about 9-11 h and 4-5 days).
- [`173_completeness_found.sql`](DESIGN.md#173_completeness_foundsql): the nightly completeness check keeps the most any check of a day found (`found_missing`, `found_republished`), rebuilt for history from bronze's daily-index rows; `ops.public_completeness` sums them (the latest check alone read 0 the night after a republish).
- [`174_status_counts.sql`](DESIGN.md#174_status_countssql): the status page's "with quarterly financials" counts companies with a quarter (5,881, was every company with gold: 6,666) and "companies checked" those with figures (6,666, was 8,136 with 1,470 empty).
- [`175_fiscal_year_ends.sql`](DESIGN.md#175_fiscal_year_endssql): a company's fiscal year end is its latest annual report's where the SEC's is more than 7 days off or missing (`silver.fiscal_year_end_of`, nightly in `silver.refresh_company_metadata`): 43 corrected (CACI, Amcor, Brown & Brown, Gaming & Leisure) and 211 filled on hermes, a shell company report (an annual report filed within 14 days of its period end) never read; the fiscal labels and per-share Q4 follow at read time.
- [`176_share_scales.sql`](DESIGN.md#176_share_scalessql): a weighted share count a filing tagged 1,000 or 1,000,000 times too small is read in shares (`gold.share_scales`: net income / EPS says so in every period, McDonald's 708.3 is 708,300,000; gold, `annual_per_share`, `per_share_originals`), and one tagged that much too large where the filing's shares outstanding bear it out (Waters' 98,204,000,000 is 98,204,000), and a LongTermDebt total holds its current portion where the two would exceed every liability of the date (Alpine Income's net debt 373,150,000, not 473,150,000), and `eps_growth` compares two quarters as one filing states them (NVIDIA's Q1 FY2025 +629%, not -26.8% across the split); rules 176, gold and known catch-ups paused again (one rebuild with 172's).
- [`177_gold_picks.sql`](DESIGN.md#177_gold_pickssql): `gold.best_facts` ranks a merger's registration statement (S-4, F-4) after the company's own filings (Quetta's F-4/A gave another company's balance sheet as its own), reads none of its figures for a day where one contradicts the company's own report, and a figure after the others of its period when its filing gives a part of it more than 5 times larger, or any positive part beside a total of zero (McDonald's D&A 111M a quarter beside 565M, Johnson & Johnson's cash 0); rules 177, gold and known catch-ups paused (one rebuild with 172's and 176's).
- [`178_statement_spans.sql`](DESIGN.md#178_statement_spanssql): the statement check compares a 10-Q's quarter only with the shortest duration the filing states for the line, never a cash flow statement's year to date (Gentherm's net loss of 2.6M against 6.0M for nine months: 702 false `differs` at 234 companies); check version 178, its catch-up paused for the owner.
- [`179_interest_revenue_tag.sql`](DESIGN.md#179_interest_revenue_tagsql): net interest income under the 2024 taxonomy's `InterestRevenueExpenseNet` (after `InterestIncomeExpenseNet`), and a bank's revenue sum of it and `NoninterestIncome` (Arrow Financial's net interest income and revenue stopped at Q2 2024, ACNB's revenue read its gross Revenues tag); rules 179, gold and known stay paused (one rebuild with 172's, 176's and 177's).
- [`180_revenue_none_reported.sql`](DESIGN.md#180_revenue_none_reportedsql): a core-metric gap whose company's latest 10-K or 10-Q gives no revenue (income statement read, no revenue line, nothing printed under a revenue name) is cause `none_reported`, reason `not_in_sec_data`, no longer Tributary's `fixable` (61 of 95 on hermes: biotechs after their last collaboration revenue, mortgage REITs); web words it. Backout: `db/backout/coverage_180.sql`.
- [`181_annual_sum_quarters.sql`](DESIGN.md#181_annual_sum_quarterssql): `annual_sum` compares the year with the four quarters gold serves where the derived TTM row is the stated year itself (172 lets it stand for a sum its quarters no longer make, and the check compared the year with itself: 3,324 findings at 1,267 companies would have gone with 172's rebuild); one finding per year end; check version 181, its catch-up paused with 178's.
- [`182_filing_parts.sql`](DESIGN.md#182_filing_partssql): parser rule 8 keeps a filing's readable parts (208 stored 8-Ks had lost their releases to an unsplit 8-K or an unreadable release), so `no_sections` means none of the document's own (its exhibits' counted) and `exhibit_unread` (error) names a stored exhibit with no section; `ops.parser_quality_summary` lists it. Check version stays 95: no stored result changes (measured).
- [`183_results_cover.sql`](DESIGN.md#183_results_coversql): rule D, `ops.results_cover(material)`: a 6-K whose cover lists results (Alibaba, NetEase, PDD, Trip.com, Baidu, Toyota: 379 operating foreign filers had none of their 29,543 6-Ks taken by rules A-C); used by the live path and `doc-fetcher-covers`, which records each cover it reads in `ops.cover_checks`. The crawl plan is unchanged.
- [`184_share_counts.sql`](DESIGN.md#184_share_countssql): `gold.best_facts` leaves out a share count of 0 where another filing (not a merger statement) gives the tag and date a count (Wave Life Sciences' Q3 2026 10-Q printed "nil" for 2025-12-31's new common stock beside 187,660,263 ordinary shares: 49 quarters at 46 companies); rules 184, gold and known catch-ups paused (one rebuild with 172-179's).
- [`185_parser_10.sql`](DESIGN.md#185_parser_10sql): parser version 10's re-parse, scoped: `ops.parser_catchup` re-queues below 10 only the 8-Ks with a `no_sections` finding (rule 16: "Item. 2.02", "Item2.02", a bare "5.02.") and the 10-Qs with a Part I section after a Part II one (rule 4: a cross-reference to Part I inside Part II), and (rules 3, 17 and 18) the 10-Ks and 10-Qs with a `missing_core_item` finding and the 10-Ks whose Item 1 is titled as the statements, and (rules 12b and 10d) the hard-wrapped 20-Fs whose 3.D heading or titles span lines, and (rules 19 and 3) the 8-Ks with a section headed by a cross-reference ("Item 7.01, including ...") or without a section for an item EDGAR lists, and (rules 4 and 20) the 10-Ks and 10-Qs with text left between sections by a Part page header or a Part line that reads as a sentence, and (rule 21: "Part I. Item 1. Business" headings, Expedia's) the 10-Ks and 10-Qs whose sections hold under 20,000 characters with most printed facts in none, and (rules 22 and 23: ICE's "Item 5.02." and "ITEM 1 (A).") the 10-Ks, 10-Qs and 20-Fs with a section keyed an 8-K item number or titled with a letter mark ("(a). Risk Factors", "A Risk Factors") and a list of 181 more with a lettered item line in their text ("Item 1(a)") that version 10 changes, and (rule 4's running page headers: AIG's "ITEM 7 | Executive Summary") the 10-Ks and 10-Qs with a section headed by one; about 33,800 documents, 11.3 hours (recounted 2026-12-04 after the regression sweep's fixes, which change only documents inside it or back to version 9's split: the same). A document without sections now counts as parsed by the version before. The parser kind paused for the owner's OK.
- [`186_ingest_hours.sql`](DESIGN.md#186_ingest_hourssql): `ops.edgar_listing_hours(ts)` (weekdays 06:00 to before 17:30 New York time, when EDGAR lists a filing as it accepts it) and `ops.public_ingest()`'s `in_hours`, `in_hours_p50_seconds`, `in_hours_p95_seconds`: the status figures' latency in those hours, since the week's p95 is EDGAR's overnight hold.
- [`187_live_fetch_failures.sql`](DESIGN.md#187_live_fetch_failuressql): `ops.live_fetch_failures`, one row per failed live document fetch (accession, attempt, reason, error, whether doc-fetcher retries it): the errors that were only log lines while 1-3.4% of live filings a normal day, and 81 of 265 on 2026-11-23, waited hours for the crawl.
- [`188_companyfacts_lag.sql`](DESIGN.md#188_companyfacts_lagsql): `ops.companyfacts_lag` (010) reads the tracked companies' CIKs first: same 22 rows, 0.3 s instead of 23 s on hermes, so doc-crawler reports it hourly for `CompanyFactsBehindEdgar`, which had no data (ops-exporter isn't deployed).
- [`189_feed_status_live.sql`](DESIGN.md#189_feed_status_livesql): `ops.feed_status()` (`/v1/status`, the uptime check, "Newest filing listed here") reads the live paths' rows only (feed, recheck): the nightly daily-index republish moved its newest ingest to 2 am every night.
- [`190_seed_times.sql`](DESIGN.md#190_seed_timessql): the first history load's rows (no source, acceptance time the Eastern offset late: NVIDIA's 10-K at 02:42 UTC for 21:42) are corrected and marked `seed` by `bronze.correct_seed_times()`, called once (140 rows on hermes): 016 compared them with submissions times that were themselves early and matched none.
- [`191_check_rules.sql`](DESIGN.md#191_check_rulessql): `ops.check_financials` flags EPS whose sign contradicts the quarter's own net income (`impossible_value` rule `sign`: DarioHealth's 0.73 on a 8.8M loss; gold keeps it as filed), debt above total liabilities (rule `debt > total_liabilities`), and a quarter a thousandth or a millionth of the two beside it (`outlier` rule `scale`: Digital Realty's 2024 shares outstanding 336,637); check version 191, its catch-up paused with 178's and 181's.
- [`192_insider_gaps.sql`](DESIGN.md#192_insider_gapssql): `ops.insider_missing(since)`, the insider jobs' one rule for the Forms 3/4/5 to take (`ownership.pending` reads it), and `ops.insider_gaps`, what the daily catch-up (now 90 days, as the backfill) leaves: 1,123 overdue at 173 companies on hermes before the fix, 0.9 s; doc-crawler reports it hourly (`InsiderFilingsOverdue`).
- [`193_cet1_ratio.sql`](DESIGN.md#193_cet1_ratiosql): `gold.cet1_ratio(value)`, the one CET1 rule: a ratio tagged as its percent (above 2: Alerus' 12.48) read as its fraction, and none at a regulatory threshold (4.5%, 6.5%, 7.0%: First Hawaiian's minimum under the standard tag); `gold.usable_facts` reads every CET1 fact through it and `ops.check_financials` records what it leaves out (`mistagged_fact`, rule `regulatory_threshold`). Rules and check version 193 (catch-ups paused for the owner's rebuild); backout `backout/cet1_193.sql`.
- [`194_cash_restricted.sql`](DESIGN.md#194_cash_restrictedsql): cash with restricted cash below cash itself: `gold.usable_facts` leaves out a total including disposal groups below the same filing's plain total (Consolidated Water's discontinued operations' 45,947 beside 132.6M), and `ops.check_financials` flags the rest (`impossible_value`, rule `cash > cash_and_restricted_cash`: an error within one filing or a scale apart, a warning across two). Rules and check version 194 (catch-ups paused for the owner's rebuild); backout `backout/cash_194.sql`.
- [`195_eps_scale.sql`](DESIGN.md#195_eps_scalesql): `ops.check_financials` flags EPS a scale apart from net income over the share count (`impossible_value`, rule `scale`: EPS times the weighted count, or the shares outstanding of its own filing, 1,000 or 1,000,000 times net income; BridgeBio Oncology's printed 705.20). Check version 195 (no rebuild); no backout.
- [`196_series_gap.sql`](DESIGN.md#196_series_gapsql): `series_gap` also for a quarter missing after two or three contiguous ones (it needed four; 12,743 holes at 3,615 companies were unexplained, Geron's Q4 2025 revenue among them). Check version 196 (no rebuild); no backout.
- [`197_listed_tickers.sql`](DESIGN.md#197_listed_tickerssql): a company keeps only the tickers the SEC's daily company_tickers.json still lists, each with its paired exchange, and gains the open tickers its submissions lack (23 delisted companies, Kenvue among them, were counted as exchange-listed; 244 change, listed 6,065 to 6,037). No version, no backout.
- [`198_foreign_figures.sql`](DESIGN.md#198_foreign_figuressql): equity read from a filing with a balance sheet that day (Strategy's 2024 equity was its 10-Qs' opening balance after ASU 2023-08, above its assets); an 8-K with another company's statements read for no day the company reported (Essential Utilities' TTM net income was American Water's year less its own nine months); a 10-Q's quarter under another date after the quarter's own filing (H&R Block's Jan-Mar profits read as its Jul-Sep losses); net income where noncontrolling interests are material (total equity over 115% of the parent's) the common holders' share before ProfitLoss (Interactive Brokers' TTM read 5,058M for 1,177M; 737 quarters at 64 companies). Rules 198, in the owner's one rebuild; backout `balance_sheet_198.sql`.
- [`199_listed_items.sql`](DESIGN.md#199_listed_itemssql): `ops.check_sections` adds `missing_listed_item` (warning): an 8-K without a section for an item EDGAR's index lists for it (`bronze.submission_filings.items`, 9.01 aside, unless a section's title names it). It fires on 5,313 of 459,441 stored 8-Ks (rule 3's lost items, version 10 reads most); the check version stays 95, the owner checks the stored ones once. And `text_between` (warning): a 10-K's or 10-Q's core item followed by over 5,000 characters in no section, over 3 times its own (a Part line ended it: parser rules 4 and 20); 599 stored documents, all in 185's scope.
- [`200_segment_year.sql`](DESIGN.md#200_segment_yearsql): a segment's year from a 10-Q ranks after the annual report's (Comfort Systems' Mechanical Q4 2025 read -3,449M, now 1,822M; 85 quarters at 23 companies, applied as companies are refreshed: the owner's refresh of the 201 it reaches, in its header); `ops.check_segments` adds `segment_negative_quarter` (868 findings at 575 companies on hermes), version 200 (the catch-up re-checks every company, 41 s of reads). Backout `segment_year_200.sql`.
- [`201_coverage_own_documents.sql`](DESIGN.md#201_coverage_own_documentssql): `ops.coverage_found` counts a 10-K or 10-Q as stored for a company only under one of its own CIKs (detail `elsewhere`: stored under a co-registrant's). Listed companies with a `documents_missing` row on hermes: 20 to 32 (Corteva, Entergy, Eversource, Edison International...; 451 filings at 13 companies stored under another company's CIK); a listed company with no figures that took over another's registration in the last 18 months is a `successor` gap (6 on hermes: BIP Inc., Versa Bancorp, Cadeler plc), not one outside the SEC's data. Coverage also counts a 10-KT or 10-QT as the report it stands for, and a listed company whose latest annual report isn't stored is a `latest_annual` gap (6 on hermes: Ferguson's, Starz's 10-KT). Backout `coverage_201.sql`.
- [`202_roe_year_ago.sql`](DESIGN.md#202_roe_year_agosql): a TTM return on equity whose year-ago equity was zero or less reads not meaningful (`gold.not_meaningful`, read time): Seagate's 259% on (3,453M - 63M) / 2; 161 latest ROE figures on hermes read as plain returns. Backout `roe_202.sql`.
- [`203_check_rules_2.sql`](DESIGN.md#203_check_rules_2sql): `ops.check_financials` checks the newest quarter against the two before it (`outlier` rule `scale`, side `before`: 40 series, Guided Therapeutics' 98,188 shares after 96.5M), one quarter's EPS pair (`impossible_value` rule `basis`: basic and diluted from two filings on two share bases, PAVmed's -8.81 and -0.29; rule `eps_diluted > eps_basic`, info where one filing prints both) and gross profit against revenue less cost of revenue in one filing (rule `gross_identity`: LendingTree's segment profit; 1,137 quarters). Check version 203 (no rebuild); no backout.
- [`204_transition_reports.sql`](DESIGN.md#204_transition_reportssql): transition reports (10-KT, 10-QT, a fiscal-year change's annual or quarterly report) were never stored; doc-fetcher takes new ones live, the crawl's plan adds the 167 since 2016 once the owner sets `ops.doc_crawl_control.transition_reports` (about 37 MB), and What changed pairs a 10-KT among the 10-Ks (Greif's FY2026 10-K was compared with FY2024's). No backout.
- [`205_report_period.sql`](DESIGN.md#205_report_periodsql): a periodic report whose period of report the SEC gives as its filing date (Sonic Automotive's 10-Qs) read no statement lines; `silver.report_period` reads it from the filing's own XBRL durations, for parser-index's statement lines and index rows from now on. The 82 stored reads and 95 index rows wait for the owner (DESIGN.md "205": two statements, minutes). No backout.
- [`206_stopped_reporting.sql`](DESIGN.md#206_stopped_reportingsql): `gold.expected_filings` and `gold.expected_filings_recent` expect no 10-K or 10-Q from a company that filed a Form 15 after its last one (Encision, 10 months "overdue" after its 15-12G): overdue expectations on hermes 281 to 185 (due 475 to 470, upcoming 9,876 to 9,815). Read time; no backout (017's and 032's bodies undo it).
- [`207_age_before_currency.sql`](DESIGN.md#207_age_before_currencysql): `gold.reading` reads an old figure `old` and a stale company's `stale` in any currency; `other_currency` came first, so 1,614 quarter and 1,274 TTM old figures and 37 stale companies' read as current in their own currency (Fresenius Medical Care's 2020 euros). Read time. Backout `reading_207.sql`.
- [`208_insider_numbers.sql`](DESIGN.md#208_insider_numberssql): an insider filing's number written without a leading zero ('.0959', '0.') is read (`silver.xml_number`): 83 prices, 8 exercise prices and 8 share counts in 77 stored documents were NULL (Stereotaxis' purchase at $.0959); a number still unread gets a `bad_number` finding. The 77 documents wait for the owner's refresh (DESIGN.md "208", seconds). Backout `insider_numbers_208.sql`.
- [`209_share_classes.sql`](DESIGN.md#209_share_classessql): `gold.best_facts` leaves out a share count of 0 for a day a filing has shares weighted to (an empty class's undimensioned count beside the real classes tagged by class: Community West Bancshares, Ethos, ARKO and three more read 0 shares as their latest); the day reads no count. Rules version 209, in the owner's one rebuild for 172 to 209. Backout `share_classes_209.sql`.
- [`210_figures_outside.sql`](DESIGN.md#210_figures_outsidesql): `ops.check_sections` adds `figures_outside` (warning): a 10-K or 10-Q with sections of its own whose printed facts (at least 50, dei aside) lie more than half outside them (Expedia's contents lines read as its sections, AT&T's and Mastercard's 10-Q statements before a section, cross-reference index layouts). It fires on 4,768 stored documents; the check version stays 95, the owner checks the stored ones once.
- [`211_cover_only.sql`](DESIGN.md#211_cover_onlysql): `ops.check_sections` adds `cover_only` (warning): a 40-F whose sections, its exhibits' included, hold under 50,000 characters, its annual information form, MD&A and statements not stored (doc-fetcher kept only EX-99.x until 2026-12-03; `index.FORTY_F` now keeps EX-1, EX-1.1, EX-13.1 and the like). It fires on 121 of 1,199 stored 40-Fs (22 filers); the check version stays 95, the owner checks the stored 40-Fs once and runs `doc-fetcher-exhibits --form 40-F --cover-only`. `figures_outside` reads 20-Fs too: 96 stored 20-Fs and 20-F/As laid out by a cross-reference index (Stellantis, Unilever, HSBC) hold every printed figure outside their sections.
- [`212_currency_change.sql`](DESIGN.md#212_currency_changesql): `ops.coverage_found` gives a company that changed its reporting currency a `history_short` gap, cause `currency_change`, fixable: gold reads one currency per company (056), so its earlier reports in another are left out with their periods, and coverage said nothing (it measured history only for 10-K and 10-Q filers). A report's own currency is most of its amounts (a convenience translation is no change). 43 listed companies on hermes (EDAP TMS, Diageo, Constellium, Fresenius Medical Care, Genmab, argenx); 1,093 coverage rows become 1,132. Backout `coverage_212.sql`.
- [`213_re_registrations.sql`](DESIGN.md#213_re_registrationssql): `ops.coverage_found`'s `re_registration` gap only where the CIK that moved (8-K12B/8-K12G3) filed no report of its own before, and the figures, quarter or TTM, start with the successor's own first reports (1,100 days before the move to 400 after). On hermes 24 of 49 rows go (HCA's, Seagate's, SPACs' own earlier reports; Obsidian's 2016 figures read as cut short by a 2011 move) and 22 come (Bunge, Restaurant Brands, Ovintiv, AB InBev, AngloGold Ashanti). And cause `predecessor`: a registration that is no company here, whose figures equal the company's own in its first three years and which stopped reporting as the company began, a move without an 8-K12 (Texas Pacific Land Trust, STERIS Ltd, Alkermes Inc.): 25 listed companies, seven of them savings banks' second-step conversions. The function reads in 63-73 s (212's 54 s). Backout `coverage_213.sql`.
- [`214_acquired_statements.sql`](DESIGN.md#214_acquired_statementssql): `gold.best_facts` reads none of an 8-K's figures where its total assets lie more than 5% outside the company's own reports' within 7 days of some day and agree with them within 7 days of none: an acquired company's statements. 198 compared the same day only and left the 8-K's other days in: Kraft Heinz's 2013 quarters were Kraft Foods Group's (a 52-53-week year: 2014-12-27 beside 2014-12-28), Former Six Flags' quarters sat beside Cedar Fair's. On hermes 92 quarterly rows at three companies after 198; 53 8-Ks that agree on some day (drop-down recasts, reverse mergers, de-SPACs) keep 198's rule. Not caught: Amcor's 8-K of Berry Global (total assets within 1%). Rules version 214, in the owner's one rebuild for 172 to 214. Backout `acquired_statements_214.sql`.
- [`215_shells.sql`](DESIGN.md#215_shellssql): `gold.best_facts` reads none of a filing's figures for a day its total assets are a shell's (under a thousandth of the company's own reports' that day, or on both sides within 200 days, unless one figure in two scales), and none of its figures at all when that day is its own latest balance sheet: a newly formed registrant's $1-$100 (Jersey Mike's, HMH, Calumet), a SPAC's before its IPO. 198 (1) had made it worse (HMH's equity 10, Calumet's 100). An annual report's quarter equal to a year's figure ranks after the tag's other filings unless a 10-Q agrees (LabCorp's Q1 2014 revenue 6,011.6M); a revenue tag under a fifth of another whole tag in the same filing is a part (GE Capital's revenues as GE's for 2015); a financial company's revenue under a fifth of its net interest income is fee income, not read (FVCBankcorp); a figure for a period ending after its filing isn't read, and the check names any day after (203's rule said over 7 days). On hermes 4,712 rows at 190 companies (shells), 50 (years), 107 at 20 (parts), 16 at 2 banks, 11 at 3 (dates). Not caught: a SPAC's trust balance sheets (finding 109). Rules version 215, in the owner's one rebuild for 172 to 215. Backout `shells_215.sql`.
- [`216_release_dates.sql`](DESIGN.md#216_release_datessql): a 6-K whose period of report is after its filing date is read as of its filing (`releases.reading_day`, reader `releases-2`): BrasilAgro's release of 2020-05-07 was read as Jul-Sep 2020. 164 stored 6-Ks at 35 filers give such a date; every other read is relabelled `releases-2`, so the catch-up kind `releases` re-reads only those (12 change: BrasilAgro's 4 move to their quarters, 8 gain figures). The kind ships paused for the owner (about 10 seconds of one hourly run; the 35 filers' gold is due after).
- [`217_industry_revenue.sql`](DESIGN.md#217_industry_revenuesql): nine companies' revenue under tags gold maps for no one else, mapped for those companies only (`silver.metric_tags.company_id`): ONE Gas (RegulatedOperatingRevenue, before it RegulatedOperatingRevenueGas; it had no quarter of revenue and no year after 2022), Moelis (InvestmentBankingRevenue), Werewolf, Aprea, Volaris, StoneCo, Nyxoah, Vinci Compass and Telefonica Brasil (none had revenue in gold). Elsewhere every tag fails 080's bar. `silver.refresh_financial_facts` reads a tag mapped for one company from that company's companyfacts too (before, only from its stored filings' XBRL: the 20-F filers have none): 735 facts. Rules version 217, in the owner's one rebuild for 172 to 217. Backout `industry_revenue_217.sql`.
- [`218_revenue_coverage.sql`](DESIGN.md#218_revenue_coveragesql): `ops.coverage_found`'s `metric_missing` gap for revenue gold never read, or not for over 400 days with under four quarters of it (076's gap needs four), when the latest periodic report prints it for a later period under an industry or IFRS line gold maps for no company (cause `revenue_tag`) or only under the company's own tag (`own_tag`), both `fixable`; detail names the printed concepts and the report. On hermes 39 new rows, the other 1,155 unchanged (18 IFRS banks, Novartis, Sanofi, ONE Gas, Moelis, Volaris, ...); web words both. The function reads in 68-88 s (213's 76 s the same hour). Backout `coverage_218.sql`.
- [`219_filing_role.sql`](DESIGN.md#219_filing_rolesql): `silver.filings.role`, the feed's role for each row (Filer, Reporting, Issuer, Subject, Filed by; `Unknown` on daily-index rows, NULL on submissions-only rows); the filing index keeps the company a filing is about (a 13G's Subject, a Form 4's Issuer) where it named the holder: 569 accessions of November 2026 change, every one from the filer to the subject; 10-Ks, 10-Qs and 8-Ks none. The view only (catalog).
- [`220_facts_behind.sql`](DESIGN.md#220_facts_behindsql): `silver.filings_read_from_xbrl` (the filings facts-fetcher-filings read from their own XBRL, for the Query API); a filing read so is no longer "behind" in the `companyfacts_behind` data note or `ops.companyfacts_lag`: it holds no figure Tributary reads (commodity funds' and BDCs' 10-Qs said "the SEC's XBRL data doesn't include yet ... waiting 119 days" while companyfacts carries them). On hermes 8 of the 9 notes older than 3 days, at 4 companies; the view's 22 rows unchanged. Views only (catalog).
- [`221_q4_basis.sql`](DESIGN.md#221_q4_basissql): a fiscal Q4 derived from a year a later filing changed and nine months no filing changed is the year as filed by the last day a report gave the nine months (none by then: its first annual report's), cited to that report: `gold.best_facts` carries `original_value` and `year_versions`, `gold.quarterly_rows` reads them. Becton Dickinson's Q4 FY2024 revenue read 2,079M (the FY2026 10-K's presentation less the old nine months), now 5,437M as its release; a 10-K/A the nine months confirm stands; a version of 0 or of the other sign is no basis. `gold.derived_rows` takes the stated year for the TTM at a year end its quarters miss by over 1%, whichever was filed later, the year of the sum's own start, a year recast down included (CrowdStrike's FY2025 net income -15,241,000 as revised, its Q4 as filed; XPO's 2019 capex 379M after GXO's spin-off). A non-annual filing's quarter at 1,000 or 1,000,000 times the year its annual reports give is none of its figures (Spectral Capital's S-1: TTM revenue 22.7B). On 400 random companies 1,762 quarters change at 213; 19 of 19 releases agree with the new figure. Rules version 221, in the owner's one rebuild. Backout `q4_basis_221.sql`.
- [`222_scale_pairs.sql`](DESIGN.md#222_scale_pairssql): of one figure a filing gives under two tags of a money metric (not revenue: 064's; not share counts: 176's) 1,000 or 1,000,000 times apart, `gold.best_facts` leaves out the one a single vote calls the slip: a balance-sheet part above every total the company gives within 200 days while the other isn't, then the one fewer of the company's facts give (any filing, tag or metric), then for a never-negative flow the one its shorter periods all disagree with, then the tag the same filing slipped in another period; neither where none decides (the check still names the pair). First Northern's Q4 2025 D&A read 995.2M, now 243,000; Origin Investment Corp I's cash 834.1M on total assets of 72.6M, now 834,106. Of 589 such pairs at 217 companies, 77 served figures change at 27, each checked; at 60 other companies one (Keysight's 2019 contract liabilities). Rules version 222, in the owner's one rebuild. Backout `scale_pairs_222.sql`.
- [`155_analyst_fixes_1.sql`](DESIGN.md#155_analyst_fixes_1sql): debt due within a year with short-term borrowings and commercial paper, a long-term debt of zero where the filings show none, a periodic report cited over an 8-K stating the same value, gross profit on net sales (Walmart, Costco); a lender's gross margin and growth over 400% read n/m; the confidence mark names a report the figures lack as Tributary's gap. Rules version 155.
