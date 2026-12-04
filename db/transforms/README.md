# transforms

FR4–5, week 1. This folder holds no SQL: the bronze → silver → gold transforms are SQL
functions defined in the migrations. To change one, `CREATE OR REPLACE` it in a new migration
starting from the latest definition listed here (and regenerate the backout guards when a
[`../backout/`](../backout/README.md) file touches it).

## Silver

| Function | Latest definition |
|---|---|
| `silver.refresh_financial_facts(text[])` (companyfacts payloads into typed facts: the taxonomy recorded, any currency; each payload's facts read once; a tag mapped for one company read from that company's payload, 217) | `217_industry_revenue.sql` (before: `063_rebuild_speed.sql`, `056_ifrs_currencies.sql`, `011_bulk_financials.sql`, first in `003_financials.sql`); metric tags in `003_financials.sql` and `012_more_metrics.sql`, more in `024`, `038`, `048`, `049`, `077`, `080`, company tags in `055`, IFRS tags in `056` |
| `silver.refresh_filing_facts(text[])` (a filing's own XBRL into silver: a filing companyfacts lacks, a company's own tags, member sums, member picks; any currency) | `073_member_picks_cet1.sql` (before: `056_ifrs_currencies.sql`, `055_filing_xbrl_facts.sql`) |
| `silver.filing_facts_caught_up()`, `silver.supersede_filing_facts(text[])` (hand a filing back to companyfacts once it has it) | `055_filing_xbrl_facts.sql` |
| `silver.unit_fits(metric unit, fact unit)` (an amount in any ISO currency, or per share in one) | `056_ifrs_currencies.sql` |
| `silver.report_period(accession, form, period, filed)` (a periodic report's period of report given as its filing date read from the filing's own XBRL durations; parser-index's statement lines and index rows) | `205_report_period.sql` |
| `silver.refresh_company_metadata`, `silver.trading_tickers` (tickers and exchanges: the SEC's that company_tickers.json still lists) | `197_listed_tickers.sql` (before: `175_fiscal_year_ends.sql`, `013_submissions.sql`) |
| `silver.refresh_segment_facts(text[])` | `018_segments.sql` |
| `silver.refresh_insider_filings(text[])` (Forms 3/4/5 XML into insider filings and transactions; repeated elements and bad dates recorded as findings), with `silver.xml_date` | `059_fetch_outbox_insider_queue.sql` (before: `054_insider_transactions.sql`, which also has `silver.xml_flag` / `xml_number`) |
| `silver.resolve_company`, `silver.normalize_name` (entity resolution) | `002_companies.sql` |
| `silver.search_companies` (what a search box finds, ranked) | `066_company_search_classified_first.sql` (ties within a rank: figures here, filer, exchange, a SIC code, then the normalized name's length; before: `044_company_search_order.sql`, `034_company_search.sql`) |
| `silver.fiscal_year_end_month(text)` | `042_fiscal_year_end_month.sql` |

## Gold

| Function | Latest definition |
|---|---|
| `gold.refresh_financials(text[])` (quarters, then derived metrics, the screener's stored figures, then the checks, then the history, for a batch of companies; takes the companies' locks and stamps `ops.company_builds`) | `086_financials_known.sql` (before: `078_screener_figures.sql`, `071_auto_catchup.sql`, `014_gold_calendar.sql`) |
| `gold.knowledge_facts(text)` (a company's facts per filing date; a results release's figures on its filing day) | `165_release_figures.sql` (before: `086_financials_known.sql`) |
| `gold.financial_rows(text[], date)` (one view: quarters and the derived rows over them; `161_point_in_time_speed.sql`: with a day, derived_rows reads the quarters itself), `gold.input_values(jsonb)`, `gold.replay_known(text, date)`, `gold.known_changed_from(text)`, `gold.replay_companies(text[], boolean)`, `gold.rebuild_known(text[])` (the catch-up's), `gold.refresh_known(text[])` (from refresh_financials) | `086_financials_known.sql` |
| `gold.rules_version()` (the gold rules' version: replace it with the number of a migration that changes them) | `217_industry_revenue.sql` (217; before: 215, 214, 209, 198, 194, 193, 184, 179, 177, 176, 172, 165 (scoped: the migration stamps the companies its rules provably don't touch), 155, 80, 77; first: `071_auto_catchup.sql`) |
| `gold.lock_companies(text[])` | `155_analyst_fixes_1.sql` (first: `071_auto_catchup.sql`) |
| `gold.usable_facts(text[], date)` (as of a date: only facts filed by its end; which facts gold may read: tags by taxonomy and company, each company in its reporting currency, sums, dropped facts; interest expense and debt without their sign; a filing's facts to the filer its XBRL names; a results release's figures after every tag, only where no XBRL figure of the metric ends near them) | `194_cash_restricted.sql` (a cash total including disposal groups below the same filing's plain total left out; before: `193_cet1_ratio.sql`, every CET1 fact through `gold.cet1_ratio`: a percent as its fraction, none at a regulatory threshold; before: `176_share_scales.sql`, weighted share counts times their filing's scale (`gold.share_scales`), a LongTermDebt total beside its current portion read as holding it where the two would be above every liability; before: `172_year_basis.sql`, commercial paper is the current portion only within 1% of it; before: `165_release_figures.sql`, silver.release_figures read where the XBRL gives none, sized against the company's XBRL years; before: `155_analyst_fixes_1.sql`, debt due within a year: DebtCurrent, short-term borrowings, commercial paper; a long-term debt of zero where the filings show none; before: `085_point_in_time_pipeline.sql`, `p_as_of` only; before: `056_ifrs_currencies.sql`, `055_filing_xbrl_facts.sql`, `050_filers_debt_signs.sql`, `043_interest_expense_sign.sql`, `039_gold_fact_selection.sql`) |
| `gold.cet1_ratio(numeric)` (a filing's CET1 ratio as gold reads it: above 2 a percent, read as its fraction; exactly 4.5%, 6.5% or 7.0%, a regulatory threshold, NULL; usable_facts and the check read it) | `193_cet1_ratio.sql` |
| `gold.share_scales(text[])` (the scale each filing's weighted share count is off by: 1,000 or 1,000,000 short where net income / EPS says so in every period, 0.001 or 0.000001 where too large and the filing's shares outstanding bear it out) | `176_share_scales.sql` |
| `gold.best_facts(text[], date)` (as of a date, passed to usable_facts; which fact gold believes: revenue's zero and part rules, then tag priority; a year tagged ProfitLoss reads it first for net income; revenue's industry totals only where no other tag gives the period) | `215_shells.sql` (none of a filing's figures for a day its total assets are a shell's, under a thousandth of the company's own reports', and none at all when that day is its latest balance sheet; an annual report's quarter equal to a year's figure after the tag's other filings unless a 10-Q agrees; a whole revenue tag under a fifth of another in the filing is a part; a financial company's revenue under a fifth of its net interest income not read; no figure for a period ending after its filing); before: `214_acquired_statements.sql` (none of an 8-K's figures where its total assets lie more than 5% outside the company's own reports' within 7 days of some day and agree within 7 days of none: an acquired company's statements, Kraft Foods' in Kraft Heinz's 8-K); before: `209_share_classes.sql` (a share count of 0 left out for a day a filing has shares weighted to: an empty class's count); before: `198_foreign_figures.sql` (equity from a filing with a balance sheet that day first; an 8-K whose total assets contradict the company's own reports by more than 5% read for no day the company reported and after every other filing; a 10-Q's quarter under another date after the quarter's own filing); before: `184_share_counts.sql` (a share count of 0 left out where another filing gives the date a count; before: `177_gold_picks.sql`, a merger statement's figures after every other filing's, a sub-line or a zero tagged as the whole after its parts; before: `172_year_basis.sql`, each figure's `basis_value` as filed by its year's filing day, a 10-Q's year after an annual report's; before: `155_analyst_fixes_1.sql`, a periodic report cited over an 8-K or 6-K stating the same value; before: `085_point_in_time_pipeline.sql`, `p_as_of` only; before: `080_revenue_industry_tags.sql`, an industry total never read at a company that gives it as a part, nor two in one period; another revenue tag under 20% of one is a part; before: `077_net_income_one_line.sql`, one net income line per year; before: `064_revenue_net_of_interest_part.sql`, net revenue under 20% of the gross line is a part; a revenue tag 1,000x another of its period is a scale slip, which one by the period's other figures; before: `039_gold_fact_selection.sql`) |
| `gold.quarterly_rows(text[], date)` (gold's quarters as a pure function, as of a date or NULL: 043's two INSERTs; the gross profit step's keyed reads as one pass) | `172_year_basis.sql` (a fiscal Q4 is the year less the nine months as filed by the year's filing day; before: `155_analyst_fixes_1.sql`, gross profit on net sales at a 5331 company with them; before: `085_point_in_time_pipeline.sql`) |
| `gold.refresh_quarterly_financials(text[])` (DELETE + INSERT from `gold.quarterly_rows`) | `085_point_in_time_pipeline.sql` (the rules: `043_interest_expense_sign.sql`, a negative derived interest expense quarter is left out; before: `039_gold_fact_selection.sql` reads `gold.best_facts`, drops a quarter rounded for a sentence, gross profit as revenue less cost behind a guard; `031_gold_one_quarter_series.sql` one non-overlapping series of quarters per company and metric, chosen by calendar votes; `029_gold_quality_fixes.sql` instants only for balance-sheet metrics, no negative derived quarter for metrics that can't be negative; `024_gold_ignores_proxy_statements.sql` skips proxy-statement facts; `015_gold_tiebreaks.sql` deterministic tie-breaks; `011_bulk_financials.sql`; `003_financials.sql`) |
| `gold.derived_rows(text[], date, gold.quarter_row[])` (TTM, stated years and computed metrics as a pure function, from gold's quarters, the quarters given, or as of a date; 040's keyed reads as window passes) | `176_share_scales.sql` (eps_growth reads both quarters from one filing where one states them: one share basis across a split; before: `172_year_basis.sql`; before: `085_point_in_time_pipeline.sql`) |
| `gold.refresh_derived_financials(text[])` (DELETE + INSERT from `gold.derived_rows`) | `085_point_in_time_pipeline.sql` (the rules: `084_net_sales_gross_margin.sql`, gross margin on net sales where a company's are read; before: `063_rebuild_speed.sql`, 040's two-stated-years rule as a window; before: `056_ifrs_currencies.sql` computed amounts in the company's currency; `049_kpis_cash_flow.sql` `cash_and_investments`; `048_bank_metrics.sql` the efficiency ratio; `040_gold_derived_rules.sql` TTM from a stated year, net debt absent when investments or debt can't be read; `014_gold_calendar.sql`) |
| `gold.companies_for_ciks(text[])` (the companies a changed payload reaches, borrowers included), `gold.filed_by(accession, cik)` | `050_filers_debt_signs.sql` |
| `gold.refresh_segments(text[])` (stamps `check_segments`) | `071_auto_catchup.sql` (before: `018_segments.sql`) |
| `gold.refresh_segment_financials(text[])` (a restated year-to-date difference from one reporting cycle; one company at a time; a filing read as the company its XBRL names; a year under Q4's dates after the derived quarter; two far-apart QNames of one label two members) | `230_segment_entity.sql` (before: `200_segment_year.sql`, `062_segment_refresh_speed.sql`, `053_segment_same_basis.sql`, `018_segments.sql`) |
| `gold.refresh_section_search(text[])` (search passages, page furniture blanked) | `068_search_page_furniture.sql` (before: `021_section_diffs_search.sql`) |
| `ops.section_index_priors(text[])` (parser-index work: a filing's prior within its form family, a 10-KT among the 10-Ks); the diffs themselves are Python (`filing_parser/diff.py`) | `204_transition_reports.sql` (before: `021_section_diffs_search.sql`) |
| `ops.section_index_pending(text, int)` (filings never indexed or diffed first) | `204_transition_reports.sql` (before: `071_auto_catchup.sql`, `021_section_diffs_search.sql`) |

Business profiles and peers (`gold.business_*`, `047_business_peers.sql`) are computed in Python by
the parser image's `parser-peers` job, not in SQL.

## Checks

| Function | Latest definition |
|---|---|
| `ops.check_financials(text[])` (printed_mismatch over `silver.fact_disagreements`; statement_mismatch over `ops.statement_comparisons`; the confidence mark's inputs stored; tag_disagreement over `ops.tag_relations`; mistagged facts, series gaps and lumpy outliers info; annual sums against a restated year info, and against the served quarters where a stated year stands for them (181); each company's figures counted) | `203_check_rules_2.sql` (the newest quarter against the two before it, `outlier` rule `scale` side `before`; EPS pairs, `impossible_value` rules `basis` and `eps_diluted > eps_basic`; gross profit against revenue less cost of revenue, rule `gross_identity`; before: `196_series_gap.sql`, `series_gap` after two or more contiguous quarters, not four; before: `195_eps_scale.sql`, EPS a scale apart from net income over the share count, `impossible_value` rule `scale`; before: `194_cash_restricted.sql`, cash with restricted cash below cash, `impossible_value` rule `cash > cash_and_restricted_cash`; before: `193_cet1_ratio.sql`, a CET1 ratio at a regulatory threshold, `mistagged_fact` rule `regulatory_threshold`; before: `191_check_rules.sql`, EPS of the wrong sign and debt above total liabilities (`impossible_value`), a quarter a thousandth of its neighbours (`outlier` rule `scale`); before: `181_annual_sum_quarters.sql`; before: `167_fact_gate.sql`, `074_statement_reconciliation_confidence.sql`, `072_data_trust_checks.sql`; `057_currency_readings.sql` debt compared with liabilities and assets in its own currency; `050_filers_debt_signs.sql` SBC benefits as info, `debt_parts_scale`; `041_quality_findings.sql` `mistagged_fact`, `net_debt_gap`, a repeated `series_gap`, the annual comparison through `gold.best_facts`; `023_data_notes.sql` restatement; `018_segments.sql`; `014_gold_calendar.sql`) |
| `ops.check_segments(text[])` (a reconciliation member restating the segments' sum isn't added; members that overlap, some set of them making the figure, aren't a deviation: `ops.segment_cover`, zeros out and negative members in every set) | `072_data_trust_checks.sql` (before: `070_check_segments_overlap.sql`, `037_check_segments_subtotal.sql`, `018_segments.sql`) |
| `ops.check_financials_version()`, `ops.check_segments_version()` (bump with a check's replace) | `196_series_gap.sql` (check_financials; before: 195, 194, 193, 191, 181, 178, 167), `072_data_trust_checks.sql` (check_segments; first: `071_auto_catchup.sql`) |
| `ops.statement_comparisons(text[])` (each filing's statement lines against gold: own, agree, clear; a 10-Q's at its shortest stated duration, 178), `ops.core_figures(company)`, `ops.entity_kind(company, sic)` | `074_statement_reconciliation_confidence.sql`, `178_statement_spans.sql` |
| `ops.recheck(kind, text[])` | `071_auto_catchup.sql` |
| `ops.edgar_listing_hours(ts)` (weekdays 06:00 to before 17:30 New York time: EDGAR lists a filing as it accepts it), `ops.public_ingest()` (the status page's latency; with `in_hours`) | `186_ingest_hours.sql` (before: `028_public_status.sql`) |
| `ops.quality_tier(check, severity)` (the status page's groups), views `ops.quality_tiers` and `ops.quality_summary`, `ops.public_quality()` | `072_data_trust_checks.sql` (`ops.quality_tiers` with `printed_mismatch`: `167_fact_gate.sql`; with `statement_mismatch`: `074_statement_reconciliation_confidence.sql`) |
| `ops.check_sections(text[])` (parser-output checks per document; a 20-F laid out by a cross-reference index or split into one `20-F` section has no core items), `ops.check_sections_version()`, `ops.section_key_valid(form, key)` (20-F, 40-F, 6-K keys), `ops.core_section_keys(form)` (a 20-F's 3.D, 4, 5, 18) | `095_foreign_filers.sql` (before: `072_data_trust_checks.sql`) |
| `ops.section_check_backlog(int)`, `ops.public_parser_quality()` | `072_data_trust_checks.sql` |
| `ops.refresh_extremes(int)`, `ops.extreme_columns()` (the screener's columns), view `ops.extremes_report` | `072_data_trust_checks.sql` |
| `ops.coverage_found()` (the coverage sweep's rule: every listed company's gaps, cause and reason; a commodity pool's history and latest figures out of scope) | `165_release_figures.sql` (before: `081_coverage_notes.sql`, `076_coverage.sql`) |
| `ops.refresh_coverage()`, views `ops.coverage_report` / `coverage_summary`, `ops.public_coverage_gaps()`, `ops.rebuild_soon(text[])` | `076_coverage.sql` |
| `ops.figures_landed_at()` (the newest coverage run: when watched screens are checked) | `110_figures_landed.sql` |

## Documents

| Function | Latest definition |
|---|---|
| `ops.doc_crawl_plan(date, text[])` (the document crawl's targets: 10-K, 10-Q, 8-K by item, 20-F, 40-F and their amendments, results-release 6-Ks, of companies with gold financials; 10-KT and 10-QT once `ops.doc_crawl_control.transition_reports` is set) | `204_transition_reports.sql` (before: `095_foreign_filers.sql`, `020_doc_crawl.sql`) |
| `ops.results_release(period, filed, fiscal year end, document, description)` (whether a 6-K is a results release, from the filing index; the crawl plan and doc-fetcher's live path both call it) | `095_foreign_filers.sql` |

## Catch-up

| Function | Latest definition |
|---|---|
| `ops.company_backlog(kind)` (a statement read or a filing gated after a company's check makes the check due; a results release read after its gold build makes gold due; 'known' waits for gold and is due without a `gold.known_companies` row) | `167_fact_gate.sql` (before: `165_release_figures.sql`, `086_financials_known.sql`, `074_statement_reconciliation_confidence.sql`, `071_auto_catchup.sql`) |
| `ops.company_rule_version(kind)` | `086_financials_known.sql` (before: `071_auto_catchup.sql`) |
| `ops.release_backlog(reader)` (6-Ks with tables this releases.READER hasn't read) | `165_release_figures.sql` |
| `ops.statement_backlog(reader)` (10-K/10-Qs with tables this statements.READER hasn't read) | `079_catchup_status_cleanups.sql` (before: `074_statement_reconciliation_confidence.sql`) |
| `ops.section_check_backlog(int)` (documents no check of this version has seen; an anti-join) | `079_catchup_status_cleanups.sql` (before: `072_data_trust_checks.sql`) |
| `ops.catchup_record` (nine arguments, with a note), `ops.catchup_skipped`, view `ops.catchup_status` (`note`; a skip counts as progress) | `079_catchup_status_cleanups.sql` (before: `071_auto_catchup.sql`) |
| `gold.latest_row`, `gold.latest_equity`, `gold.quarterly_recent` (each with `p_as_of`: the history's versions believed then) | `087_point_in_time_reads.sql` (before: `078_screener_figures.sql`) |
| `gold.is_stale`, `gold.reading` (the readings' parts and rules), `gold.refresh_screen`, `gold.screen_backlog`, `gold.refresh_screen_backlog`, `gold.screen_company` | `078_screener_figures.sql` (`gold.reading`: `155_analyst_fixes_1.sql`, `gold.not_meaningful_for` read first) |
| `gold.screen_reading` (the stored cost of revenue beside a gross-sales venue's revenue) | `083_gross_sales_revenue.sql` (before: `078_screener_figures.sql`) |
| `ops.stamp_builds`, `ops.build_failed`, `ops.catchup_begin`, `ops.catchup_record`, view `ops.catchup_status` | `071_auto_catchup.sql` |
| `ops.parser_catchup` (documents of an older parser back through the crawl's outbox; below version 9 only those version 9 changes, below 10 those 10 changes; a document without sections counts as parsed by the version before) | `185_parser_10.sql` (before: `166_printed_facts.sql`, `071_auto_catchup.sql`) |

## Readings (read, not refreshed)

How a stored figure may be read, called by the Query API under RLS or with
`authz.readable_companies` applied inside ([../rls/](../rls/README.md)):

| Function | Latest definition |
|---|---|
| `gold.not_meaningful` (five arguments: the dollar bases only for dollar amounts; the four-argument form reads as dollars; revenue that is gross sales, its cost of revenue in the inputs) | `155_analyst_fixes_1.sql` (growth over 400% n/m; before: `083_gross_sales_revenue.sql`, `057_currency_readings.sql`, `035_value_readings.sql`) |
| `gold.gross_sales_sic(sic)` (where revenue can be gross sales: 6199, 6200-6299), `gold.with_cost(inputs, cost)` | `083_gross_sales_revenue.sql` |
| `gold.not_applicable_metrics` (the one list of banks: depository SICs, Goldman Sachs, Morgan Stanley, Schwab, American Express, Synchrony, Ally) | `058_bank_holding_companies.sql` (before: `049_kpis_cash_flow.sql` adds `cash_and_investments`; `035_value_readings.sql`) |
| `gold.period_status`, `gold.latest_period` | `035_value_readings.sql` |
| `gold.latest_reading` (`other_currency` and the unit; the base's currency from `gold.amount_currency_of`, inlined; `not_computed` and `stale`; the rules through `gold.reading`; a gross-sales venue's cost of revenue) | `083_gross_sales_revenue.sql` (before: `078_screener_figures.sql`, `069_readings_not_computed_stale.sql` (before: `061_screener_currency_inline.sql`, `060_annual_filer_currency.sql`, `057_currency_readings.sql`, `056_ifrs_currencies.sql`, `035_value_readings.sql`) |
| `gold.not_computed(metric, sic)` (why Tributary computes no gross profit for this kind of company: 039's industries, worded) | `069_readings_not_computed_stale.sql` |
| `gold.amount_currency_of(company)` (the rule: latest quarterly revenue's unit, else net income's, else the TTM rows', else USD; one row, set-returning so a caller's plan inlines it) and `gold.amount_currency(company)` (that row's unit, for scalar callers) | `061_screener_currency_inline.sql` (before: `060_annual_filer_currency.sql`, `057_currency_readings.sql`) |
| `gold.latest_value(company, span, metric)` | `032_open_access_speed.sql` |
| `gold.figure_facts(company, metric, period_end)` (the facts behind one figure, for `/components`) | `056_ifrs_currencies.sql` (taxonomy, company tags, the company's currency; before: `049_kpis_cash_flow.sql`) |
| `gold.filing_figures(company, accession)` (one filing's figures and what gold would compute from it alone, with their unit) | `057_currency_readings.sql` (before: `051_filing_figures.sql`) |
| `gold.annual_per_share(company, years)` (the 10-K's own EPS and weighted shares) | `056_ifrs_currencies.sql` (before: `036_annual_per_share.sql`) |
| `gold.company_confidence(company, sic, latest)` (high / medium / low and its reasons, from public signals; plain SQL, inlinable, the screener reads it per page row) | `155_analyst_fixes_1.sql` (a later report the figures lack named as Tributary's gap; before: `087_point_in_time_reads.sql`, `074_statement_reconciliation_confidence.sql`) |
| `gold.disagreeing_figures(companies)` (a tag disagreement's two figures, for the data notes; DEFINER, the access rule its only rule) | `075_disagreeing_figures.sql` |

See [`../migrations/`](../migrations).

## Point in time (read, not refreshed)

| Function | Latest definition |
|---|---|
| `gold.financials_at(date)` (gold.financials as of a day, from the history), `gold.company_financials_at(company, day, span, metrics)` (one company: the history, else replayed at read time; SECURITY DEFINER, the read rule), `gold.restatements(company, day)` (consecutive versions whose value differs) | `087_point_in_time_reads.sql` |
| `gold.latest_period`, `gold.amount_currency_of`, `gold.latest_reading` (`p_as_of`) | `087_point_in_time_reads.sql` (before: 035's, 061's and 083's) |
| `gold.annual_per_share(company, years, day)` (the 10-K figures filed by the day) | `176_share_scales.sql` (the weighted count times its filing's scale, `gold.share_scales`; before: `087_point_in_time_reads.sql`; before: `056_ifrs_currencies.sql`) |
| `gold.per_share_originals(company, day)` (each period's per-share figures as first filed; SECURITY DEFINER, the read rule) | `176_share_scales.sql` (counts times their scale; before: `140_per_share_originals.sql`) |
| `silver.printed_value(text, format, scale, sign)`, `silver.printed_round(value, decimals)` (an inline XBRL fact's printed number), `silver.gate_version()`, `silver.gate_facts(accessions)` (every silver fact of a filing against where it is printed: `silver.fact_gates`, `silver.fact_disagreements`), `ops.gate_backlog(version)` | `167_fact_gate.sql` |
| `gold.printed_lines(accessions, tags, units, starts, ends)` (a figure's printed line through its source fact, read time), `ops.refresh_trust()`, `ops.public_trust()` (trust as a number) | `168_printed_lines.sql` |
