# backout

SQL to undo a migration's effect by hand, for when a rebuild shows its figures are wrong. Never a
migration: `scripts/migrate.sh` doesn't read this folder and `db/Dockerfile` doesn't copy it, so it
can't run by accident. Migrations stay applied; a file here restores the functions they replaced and
removes the rows they added, and the rebuild job then rebuilds gold the old way. The table lists them
in the order they run ([Order](#order)), the two independent groups last.

| File | Undoes | Then |
|---|---|---|
| [`company_tags_272.sql`](company_tags_272.sql) | 272: `silver.metric_tags` keyed (metric, taxonomy, tag) again, Telkom Indonesia's telecommunication services row and its silver facts deleted (its revenue none again), `ops.check_financials` back to 264's body (mistagged and debt_scale read the tags by name alone again: Walmart's net sales rows name other companies' revenue as net sales). Refuses where a tag has two companies' rows besides Telkom's (a later migration's). The check version stays 272. Same signature: CREATE OR REPLACE, no image needed. Tested: 272 then this, the function equal to 264's | `gold.refresh_financials` of Telkom (the file's header), `ops.check_financials` of the companies the check named |
| [`shell_history_265.sql`](shell_history_265.sql) | 265: `gold.best_facts` and `gold.quarterly_candidates` back to 264's bodies (a filing a company's CIK made before its item 5.06 on an 8-K, 8-K12B or 8-K12G3, or a report filed after it for a period before the combination whose balance sheet isn't the business's, the SPAC's or shell's own, ranks by tag and filing day alone again: Opendoor's Q2 2020 net income -277,902, its SPAC's, for its own -55,919,000, and its Q4 2020 the year less the SPAC's nine months, -280,438,805; a quarter may again pair one entity's period with the other's shorter one). The version stays 265: list the companies built at 265 first, run this, then rebuild, replay and re-check them (the file's header). Same signatures: CREATE OR REPLACE, no image needed. Tested: 265 then this, the functions equal to 264's | `gold.refresh_financials`, `gold.rebuild_known` and `ops.check_financials` of the listed companies |
| [`q4_recast_264.sql`](q4_recast_264.sql) | 264: `gold.best_facts` back to 263's body, `gold.quarterly_candidates` to 247's and `ops.check_financials` to 257's (a fiscal Q4 of a year whose report restated the year before subtracts the latest nine months again, wherever a later filing recast them: Honeywell's Q4 2025 cost of sales 14,685M against its release's 6,288M; no `recast_nine_months` gap named). The versions stay 264: list the companies built at 264 first, run this, then rebuild, replay and re-check them (the file's header). Same signatures: CREATE OR REPLACE, no image needed. Tested: 264 then this, the functions equal to 263's, 247's and 257's | `gold.refresh_financials`, `gold.rebuild_known` and `ops.check_financials` of the listed companies |
| [`copied_instants_263.sql`](copied_instants_263.sql) | 263: `gold.best_facts` back to 257's body (a 10-Q's balance-sheet figure copied under another day read as that day's again where it is the latest filing's: Mediaco's 2024-03-31 total assets 325,501,000, its 2024-12-31 figure, for its Q1 2024 10-Q's 96,954,000). The version stays 263: list the companies built at 263 first, run this, then rebuild, replay and re-check them (the file's header). Same signature: CREATE OR REPLACE, no image needed. Tested: 263 then this, the function equal to 257's | `gold.refresh_financials`, `gold.rebuild_known` and `ops.check_financials` of the listed companies |
| [`equity_basis_257.sql`](equity_basis_257.sql) | 257: `gold.best_facts` back to 253's body and `ops.check_financials` to 255's (total equity with noncontrolling interests read as stockholders' equity again where a filing tags the parent's line only under a dimension or an extension: KKR's 2023-06-30 60,411M; no `equity_basis` gap named). The versions stay 257: list the companies built at 257 first, run this, then rebuild, replay and re-check them (the file's header). Same signatures: CREATE OR REPLACE, no image needed. Tested: 257 then this, the functions equal to 253's and 255's | `gold.refresh_financials`, `gold.rebuild_known` and `ops.check_financials` of the listed companies |
| [`annual_per_share_256.sql`](annual_per_share_256.sql) | 256: `gold.annual_per_share` back to 176's body, its own pick of each year's EPS and weighted shares from silver (another company's 8-K, a 10-Q's year-dated comparative or an S-4 read again). Nothing stored reads it: no rebuild. Same signature: CREATE OR REPLACE, no image needed. Tested: 256 then this, the function equal to 176's | nothing |
| [`basis_breaks_255.sql`](basis_breaks_255.sql) | 255: `gold.derived_rows` and `ops.check_financials` back to their bodies before 255 (243's, 253's), `gold.basis_breaks` dropped: margins on a quarter's line and revenue on two bases, and TTM sums across a recast, served again. The versions stay 255: list the companies built at 255 first, run this, then rebuild, replay and re-check them (the file's header). Same signatures: CREATE OR REPLACE, no image needed. Tested: 255 then this, the functions equal to the older migrations' | `gold.refresh_financials`, `gold.rebuild_known` and `ops.check_financials` of the listed companies |
| [`after_quarter_instants_254.sql`](after_quarter_instants_254.sql) | 254: `gold.quarterly_rows` back to 243's body (a balance-sheet figure dated days after a quarter end served again as a second balance sheet of the quarter). The version stays 254: list the companies built at 254 first, run this, then rebuild and replay them (the file's header). Same signature: CREATE OR REPLACE, no image needed. Tested: 254 then this, the function equal to 243's | `gold.refresh_financials` and `gold.rebuild_known` of the listed companies |
| [`release_owners_253.sql`](release_owners_253.sql) | 253: `gold.usable_facts`, `gold.best_facts`, `gold.release_years`, `ops.check_financials`, `gold.knowledge_facts` and `ops.company_backlog` back to their bodies before 253 (238's, 247's, 239's, 251's, 165's, 232's), `gold.release_owners` dropped: a co-filed results release read as the company whose CIK stored it again. The versions stay 253: list the companies built at 253 first, run this, then rebuild, replay and re-check them (the file's header). Same signatures: CREATE OR REPLACE, no image needed. Tested: 253 then this, the functions equal to the older migrations' | `gold.refresh_financials`, `gold.rebuild_known` and `ops.check_financials` of the listed companies |
| [`check_rules_3_251.sql`](check_rules_3_251.sql) | 251: `ops.check_financials` back to 248's body and `ops.quality_tiers` to 248's view (no scale restatement is a warning; no derived quarter across a scale slip is named; no income tax its quarter's arithmetic denies; no EPS above net income per share; no EPS a thousandth of it; no operating income above revenue; no sign restatement of operating income or gross profit). The version stays 251. Same signatures: CREATE OR REPLACE, no image needed. Tested: 251 then this, the function and view equal to 248's | `ops.check_financials` of every company (the check_financials catch-up after a version bump) |
| [`release_quarter_248.sql`](release_quarter_248.sql) | 248: `ops.check_financials` back to 247's body and `ops.quality_tiers` to 231's view (no derived quarter compared with the quarter its company's results release prints). The version stays 248: run this, then re-check the companies with a `release_quarter` finding (the file's header). Same signatures: CREATE OR REPLACE, no image needed. Tested: 248 then this, the function equal to 247's | `ops.check_financials` of the listed companies |
| [`versions_across_tags_247.sql`](versions_across_tags_247.sql) | 247: `gold.best_facts` and `gold.quarterly_candidates` back to 246's bodies (a year re-presented under another tag keeps no earlier version again: ASML's Q4 2016 revenue 1,987.1M; 172's fiscal Q4 the latest year less the nine months again: Lowe's Q4 FY2016 SG&A 3,035M) and `ops.check_financials` to 245's (annual_sum calls no year restated by another tag's first figure). The versions stay 247: list the companies built at 247 first (the file's header), run this, then rebuild them. Same signatures: CREATE OR REPLACE, no image needed. Tested: 247 then this, the functions equal to 246's and 245's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`coverage_successors_250.sql`](coverage_successors_250.sql) | 250: `ops.coverage_found` back to 218's body (a successor issuer whose submissions name no exchange yet is outside the listed universe again: Brookfield's and Navigator's no_figures rows go at the next sweep). Same signature: no other image needed. Tested: 250 then this, the function equal to 218's | none (the next nightly coverage sweep, or `SELECT ops.refresh_coverage()`) |
| [`ifrs_bases_246.sql`](ifrs_bases_246.sql) | 246: `gold.best_facts` and `gold.quarterly_candidates` back to 245's and 244's bodies (an IFRS filing's us-gaap note line ranked first again: KEPCO's 2017 operating cash flow 15,250,677M; a net income quarter derived across bases again: Coca-Cola FEMSA's Q2 2019 3,766M). The version stays 246: list the companies built at 246 first (the file's header), run this, then rebuild them. Same signatures: CREATE OR REPLACE, no image needed. Tested: 246 then this, both functions equal to their bodies before | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`sign_slips_245.sql`](sign_slips_245.sql) | 245: `gold.best_facts` back to 240's body (a figure beside a twin of the other sign read whatever its own filing says of its sign: Bionano's 2017 quarters read again from its 10-K of 2019, positive, its 2017 net loss summed to a profit; Banco Santander Chile's 2021 the owners' share again, -842,467M) and `ops.check_financials` to 244's (no `sign_slip` gap). The versions stay 245: list the companies built at 245 first (the file's header), run this, then rebuild them. Same signatures: CREATE OR REPLACE, no image needed. Tested: 245 then this, the functions equal to 240's and 244's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`release_year_change_244.sql`](release_year_change_244.sql) | 244: `gold.quarterly_candidates` and `ops.check_financials` back to 243's bodies (a fiscal Q4 the annual report's year less a release's nine months again where the year changed after the release: SQM's Q4 2023 net income -886.3M; no `year_change` gap), `gold.release_year_change` dropped. The versions stay 244: list the companies built at 244 first (the file's header), run this, then rebuild them. Same signatures: CREATE OR REPLACE, no image needed. Tested: 244 then this, both functions equal to 243's, the new one gone | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`measuring_units_243.sql`](measuring_units_243.sql) | 243: `gold.quarterly_rows` back to 241's body, `gold.derived_rows` to 221's and `ops.check_financials` to 240's (quarters, TTM sums and computed figures from two filings in a hyperinflationary currency's different units again: Turkcell's 2023 revenue growth 116.5%; no measuring_unit gap or restatement detail); `gold.quarterly_candidates`, `gold.measuring_unit_companies` and `gold.measuring_units` dropped (the Query API then answers no measuring_unit note and per_share.py no rule). The versions stay 243: list the companies built at 243 first (the file's header), run this, then rebuild them. Same signatures: no image needed. Tested: 243 then this, each function equal to its older migration's, the new ones gone | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`q4_as_filed_241.sql`](q4_as_filed_241.sql) | 241: `gold.quarterly_rows` back to 239's body (a fiscal Q4 from three quarters the latest year less them, whatever filing changed the year after them: GSK's Q4 2021 revenue 109M again, its release prints 9,527M). The version stays 241: list the companies built at 241 first (the file's header), run this, then rebuild them. Same signature: CREATE OR REPLACE, no image needed. Tested: 241 then this, the function equal to 239's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`release_net_income_240.sql`](release_net_income_240.sql) | 240: `gold.best_facts` back to 225's body (a results release's net income read whatever its basis beside the company's years: Methanex's 2020 quarters, the owners' share beside its ProfitLoss years, and its Q4 2020 the year less nine months of the owners' share, 4,531,000, again) and `ops.check_financials` to 239's (no `release_net_income` gap); `gold.minority_shares` dropped. The versions stay 240: list the companies built at 240 first (the file's header), run this, then rebuild them. Same signatures: CREATE OR REPLACE, no image needed. Tested: 240 then this, the functions equal to 225's and 239's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`release_bases_239.sql`](release_bases_239.sql) | 239: `gold.quarterly_rows` back to 225's body (a fiscal Q4 the year less a release's nine months even where a release proves them on another basis: Equinox Gold's Q4 2025 revenue 95,821,000 again, its release prints 681.4M) and `ops.check_financials` to 226's (no `release_basis` finding); `gold.release_years` and `gold.release_basis_ratio` dropped. The versions stay 239: list the companies built at 239 first (the file's header), run this, then rebuild them. Same signatures: CREATE OR REPLACE, no image needed. Tested: 239 then this, the functions equal to 225's and 226's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them, then `ops.check_financials` of them |
| [`release_currency_238.sql`](release_currency_238.sql) | 238: `gold.usable_facts` back to 194's body (a release figure naming no currency read in the company's latest currency whatever its reports were in then, a bare '$' at a company whose reports were in another dollar: Integra's CAD total assets of 2020-2021 and OR Royalties' CAD quarters of 2022-2024 served as USD again). The rules version stays 238: list the companies built at 238 first (the file's header), run this, then rebuild them. Same signature: CREATE OR REPLACE, no image needed. Tested: 238 then this, the function equal to 194's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`sign_twins_225.sql`](sign_twins_225.sql) | 225: `gold.best_facts` back to 224's body and `gold.quarterly_rows` to 221's (a line that can't be negative read negative where another filing gives the same figure positive: Carver Bancorp's fiscal 2012 noninterest expense -7,294,000 again; a fiscal Q4 from a year and nine months of opposite signs again). The rules version stays 225: list the companies built at 225 first (the file's header), run this, then rebuild them. Same signatures: CREATE OR REPLACE, no image needed. Tested: 225 then this, the functions equal to 224's and 221's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`wrong_scale_224.sql`](wrong_scale_224.sql) | 224: `gold.best_facts` back to 222's body (a report whose money figures are all a thousand times too large or too small read again: Dyadic's total assets of 18,530,241,000 at 2022-03-31 again). The rules version stays 224: list the companies built at 224 first (the file's header), run this, then rebuild them. Same signature: CREATE OR REPLACE, no image needed. Tested: 224 then this, the function equal to 222's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`scale_pairs_222.sql`](scale_pairs_222.sql) | 222: `gold.best_facts` back to 221's body (of a figure a filing gives under two tags 1,000 or 1,000,000 times apart, whichever tag ranks first read again: First Northern Community Bancorp's Q4 2025 D&A 995.2M again, not 243,000). The rules version stays 222: list the companies built at 222 first (the file's header), run this, then rebuild them. Same signature: CREATE OR REPLACE, no image needed. Tested: 222 then this, the function equal to 221's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`q4_basis_221.sql`](q4_basis_221.sql) | 221: `gold.best_facts` back to 215's body, `gold.quarterly_rows` to 172's (a fiscal Q4 the latest year less the nine months whatever filed the year: Becton Dickinson's Q4 FY2024 revenue 2,079M again, not 5,437M; a quarter from a filing that isn't an annual report at 1,000 times its year read again: Spectral Capital's S-1) and `gold.derived_rows` to 176's (a TTM sum at a year end replaced by the stated year only where a quarter was filed after it). The rules version stays 221: list the companies built at 221 first (the file's header), run this, then rebuild them. Two columns fewer: DROP and CREATE, no image needed (no service reads them). Tested: 221 then this, the functions equal to 215's, 172's and 176's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`coverage_218.sql`](coverage_218.sql) | 218: `ops.coverage_found` back to 213's body (revenue printed under a name gold doesn't read gives no metric_missing gap where gold has under four quarters of it: the 39 rows 218 adds on hermes). Same signature: no other image needed. Tested: 218 then this, the function equal to 213's | none (the next nightly coverage sweep, or `SELECT ops.refresh_coverage()`) |
| [`industry_revenue_217.sql`](industry_revenue_217.sql) | 217: `silver.refresh_financial_facts` back to 063's body (a tag mapped for one company read only from its stored filings' own XBRL, never its companyfacts), and the ten company-scoped revenue rows and their silver facts deleted (ONE Gas's, Moelis', Volaris' and six more companies' revenue as before 217). The rules version stays 217. Same signature: no other image needed. Tested: 217 then this, the function equal to 063's | `facts-fetcher --rebuild --ciks` for the nine companies (the file's header), then `gold.rebuild_known` of them |
| [`shells_215.sql`](shells_215.sql) | 215: `gold.best_facts` back to 214's body (a shell's balance sheet read as the business's: HMH's $10, Calumet's $100; a year under a quarter's dates; a part of revenue tagged as the whole; a figure for a period ending after its filing). The rules version stays 215: list the companies built at 215 first (the file's header), run this, then rebuild them. Same signature: no other image needed. Tested: 215 then this, the function equal to 214's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`acquired_statements_214.sql`](acquired_statements_214.sql) | 214: `gold.best_facts` back to 209's body (an 8-K with an acquired company's statements read on days the company's own reports don't give: Kraft Foods' quarters as Kraft Heinz's history, Former Six Flags' beside Cedar Fair's). The rules version stays 214: list the companies built at 214 first (the file's header), run this, then rebuild them. Same signature: no other image needed. Tested: 214 then this, the function equal to 209's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`coverage_213.sql`](coverage_213.sql) | 213: `ops.coverage_found` back to 212's body (a re_registration gap read from any 8-K12 whose company's first quarter is no earlier than 400 days before it: HCA's, Seagate's and SPACs' own earlier reports read as unlinked, Bunge's and Restaurant Brands' predecessors missed). Same signature: no other image needed. Tested: 213 then this, the function equal to 212's | none (the next nightly coverage sweep, or `SELECT ops.refresh_coverage()`) |
| [`coverage_212.sql`](coverage_212.sql) | 212: `ops.coverage_found` back to 201's body (a company that changed its reporting currency has no `history_short` row: its periods before the change left out of gold with no reason given). Same signature: no other image needed. Tested: 212 then this, the function equal to 201's | none (the next nightly coverage sweep, or `SELECT ops.refresh_coverage()`) |
| [`share_classes_209.sql`](share_classes_209.sql) | 209: `gold.best_facts` back to 198's body (a share count of 0 read for a day a filing has shares weighted to: an empty class's count, Community West's "none issued" non-voting stock). The rules version stays 209: list the companies built at 209 first (the file's header), run this, then rebuild them. Same signature: no other image needed. Tested: 209 then this, `best_facts` equal to 198's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`reading_207.sql`](reading_207.sql) | 207: `gold.reading` back to 155's body (an amount in another currency reads `other_currency` before its age again: an old or stale one shown, undated, as the company's figure). The screener's readings keep giving each figure's unit (additive). Same signature: no other image needed. Tested: 207 then this, the function equal to 155's | none (readings are computed when read) |
| [`roe_202.sql`](roe_202.sql) | 202: `gold.not_meaningful` back to 155's body (a TTM return on equity whose year-ago equity was negative reads as a figure again). Same signature: no other image needed. Tested: 202 then this, the function equal to 155's | none (readings are computed when read) |
| [`coverage_201.sql`](coverage_201.sql) | 201: `ops.coverage_found` back to 180's body (a 10-K or 10-Q stored under any CIK counts as stored for every filer of it: a co-registrant's gap unreported again). Same signature: no other image needed. Tested: 201 then this, the function equal to 180's | none (the next nightly coverage sweep, or `SELECT ops.refresh_coverage()`) |
| [`balance_sheet_198.sql`](balance_sheet_198.sql) | 198: `gold.best_facts` back to 184's body (equity read from the latest filing to give the day, balance sheet or not; an 8-K with another company's total assets and a 10-Q's quarter under another date ranked like any filing). The rules version stays 198: list the companies built at 198 first (the file's header), run this, then rebuild them. Same signature: no other image needed. | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`cash_194.sql`](cash_194.sql) | 194: `gold.usable_facts` back to 193's body (a total of cash and restricted cash including disposal groups read first even below the same filing's plain total). Its check has no file (as 191's): 193's body and version undo it. The rules version stays 194: list the companies built at 194 first (the file's header), run this, then rebuild them. Same signature: no other image needed. Tested: 194 then this, `usable_facts` equal to 193's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`cet1_193.sql`](cet1_193.sql) | 193: `gold.usable_facts` back to 176's body (every CET1 fact read as filed: a percent written as a number stays 100 times its fraction, a regulatory threshold tagged as the ratio is read). `gold.cet1_ratio` stays: 193's check (no file, as 191's) calls it. The rules version stays 193: list the companies built at 193 first (the file's header), run this, then rebuild them. Same signature: no other image needed. Tested: 193 then this, `usable_facts` equal to 176's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`share_counts_184.sql`](share_counts_184.sql) | 184: `gold.best_facts` back to 177's body (a share count of 0 read like any figure where another filing gives the date a count). The rules version stays 184: list the companies built at 184 first (the file's header), run this, then rebuild them. Same signature: no other image needed. Tested: 184 then this, `best_facts` equal to 177's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`coverage_180.sql`](coverage_180.sql) | 180: `ops.coverage_found` back to 165's body (a company whose latest report gives no revenue is a `not_read`, `fixable` gap again). Same signature: no other image needed. Tested: 180 then this, the function equal to 165's | none (the next nightly coverage sweep, or `SELECT ops.refresh_coverage()`) |
| [`picks_177.sql`](picks_177.sql) | 177: `gold.best_facts` back to 172's body (a merger registration statement's figure ranked like any filing's; a sub-line tagged as the whole read where its own filing gives the part more than 5 times larger). The rules version stays 177: list the companies built at 177 first (the file's header), run this, then rebuild them. Same signature: no other image needed. Tested: 177 then this, `best_facts` equal to 172's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`share_scales_176.sql`](share_scales_176.sql) | 176: `gold.usable_facts` and `gold.derived_rows` back to 172's bodies (weighted share counts read as tagged, 1,000 or 1,000,000 times too small where a filing left out the scale; `eps_growth` from gold's two quarters, across a split too), `gold.annual_per_share` to 087's and `gold.per_share_originals` to 140's, `gold.share_scales` dropped. The rules version stays 176: list the companies built at 176 first (the file's header), run this, then rebuild them. Same signatures: no other image needed. Tested: 176 then this, every function equal to 172's, 087's and 140's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`year_basis_172.sql`](year_basis_172.sql) | 172: `gold.usable_facts` back to 165's body (commercial paper up to 10% above the current portion left out of debt due within a year again), `gold.best_facts` to 155's (no basis columns; a 10-Q's figure for a whole year and an annual report's quarter carrying the year's value read again), `gold.quarterly_rows` to 155's (fiscal Q4 the year less the latest nine months; none from three quarters), `gold.derived_rows` to 085's (a TTM sum of restated quarters over the stated year). The rules version stays 172: list the companies built at 172 first (the file's header), run this, then rebuild them. Same signatures for every caller: no other image needed. Tested: 172 then this, every function equal to 165's, 155's and 085's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job), then `gold.rebuild_known` of them |
| [`release_figures_165.sql`](release_figures_165.sql) | 165: `gold.usable_facts` back to 155's body (no figure read from a 6-K results release's tables), `gold.knowledge_facts` and `ops.company_backlog` to 086's, `ops.coverage_found` to 081's, `silver.release_reads`, `silver.release_figures`, `ops.release_backlog` and the `releases` catch-up kind dropped; 167's `gate` kind goes too (166-168 have no backout of their own: their tables and functions stay, unread, once the previous parser image runs). List the companies with release rows first (the file's header), deploy the previous parser image, run this, then rebuild those companies. Tested: 165 then this, every function equal to 155's and 086's | `facts-fetcher --rebuild --ciks` for the listed companies (or the `financials-rebuild` job) |
| [`analyst_fixes_155.sql`](analyst_fixes_155.sql) | 155: `gold.usable_facts`, `best_facts` and `quarterly_rows` back to 085's bodies (debt due within a year the current portion alone; no long-term debt of zero where a filing tags none; an 8-K cited over a 10-K stating the same value; no gross profit on net sales), `gold.not_meaningful` to 083's, `gold.reading` to 078's, `gold.company_confidence` to 087's, `gold.not_meaningful_for` dropped, 155's tags and their silver facts removed. Deploy the previous query-api image first (it calls `gold.not_meaningful_for`). Tested: 155 then this, every function equal to the migration's before | `financials-rebuild` job |
| [`point_in_time_085.sql`](point_in_time_085.sql) | 085-087, point in time, newest first: 087's reads (`gold.financials_at`, `company_financials_at`, `restatements` dropped; the readings' probes back to one signature each: `gold.latest_row`, `latest_equity` and `quarterly_recent` 078's, `amount_currency_of` 061's, `latest_period` 035's, `latest_reading` 083's; `gold.annual_per_share` 056's; `gold.company_confidence` 074's), 086's history (`gold.financials_known`, `gold.known_companies` and their functions dropped, the 'known' catch-up kind and its stamps removed; `gold.refresh_financials` back to 078's body, `ops.company_rule_version`, `ops.company_backlog` and `ops.rebuild_soon` to 071's, 074's and 076's), then 085's pipeline (`gold.usable_facts` and `gold.best_facts` with one argument, 056's and 080's; the writers 043's and 084's; `gold.quarterly_rows`, `gold.derived_rows` and their types dropped). Deploy the previous query-api image first (it calls the as-of forms). Gold's rows are the same either way. Tested: 087 then this, every function equal to the migration's before | none |
| [`revenue_fallbacks_080.sql`](revenue_fallbacks_080.sql) | 080: `gold.best_facts` back to 077's body (a revenue tag under a fifth of an industry total believed again: Conagra's FY2012-2016 Revenues of $1.6-1.7B), revenue's industry tags (`RealEstateRevenueNet`, `SalesRevenueGoodsNet`, `SalesRevenueServicesNet`) and total assets' `LiabilitiesAndStockholdersEquity` removed with their silver facts (revenue history starting late again at those companies). Tested: 080 then this, the function equal to 077's | `financials-rebuild` job |
| [`screener_figures_078.sql`](screener_figures_078.sql) | 078: `gold.latest_reading` back to 069's body (the same readings, its rules inline again), `gold.refresh_financials` to 071's, `gold.financials_coverage` to 017's view; the screener reads live (`gold.screen_company`/`screen_reading` live only, the backlog empty, both tables emptied: the cold first request as slow as before). Same signatures: no other image needed. Tested: 078 then this, both functions equal to 069's and 071's | none |
| [`net_income_077.sql`](net_income_077.sql) | 077: `gold.best_facts` back to 064's body (a year tagged ProfitLoss reads NetIncomeLoss again where later comparatives tag it: PNC's 2025 TTM 7,015), net income's last fallback tag (`NetIncomeLossAvailableToCommonStockholdersBasic`) and its silver facts removed (Booking without net income after 2015 again). Tested: 077 then this, the function equal to 064's | `financials-rebuild` job |
| [`readings_069.sql`](readings_069.sql) | 069: `gold.latest_reading` back to 061's body, `gold.not_computed` dropped (no `not_computed` reading: Walmart's gross margin a bare blank again; no `stale`: a company whose latest period is long past sorts with current figures again). Same signature: no other image needed. Tested: 069 then this, the function equal to 061's | none |
| [`revenue_part_064.sql`](revenue_part_064.sql) | 064: `gold.best_facts` back to 039's body (`RevenuesNetOfInterestExpense` under 20% of the period's gross revenue is believed again: Rectitude's FY2025 S$74,328, StoneX's net operating revenues; and revenue figures 1,000x apart in one period are both believed again: Tigo's $50B contract tag, Plexus' quarters in thousands). Tested: 064 then this, the function equal to 039's | `financials-rebuild` job for the CIKs 064's runbook rebuilt (or all) |
| [`rebuild_speed_063.sql`](rebuild_speed_063.sql) | 063: `silver.refresh_financial_facts` and `gold.refresh_derived_financials` back to 056's bodies (the same rows; the rebuild slower again). Tested: 063 then this, both functions equal to a database at 062 | none |
| [`currency_speed_061.sql`](currency_speed_061.sql) | 061: `gold.amount_currency` and `gold.latest_reading` back to 060's bodies, `gold.amount_currency_of` dropped (the same readings; the screener's margin and growth sorts slow again). Same signatures: no other image needed. Tested: 061 then this, both functions equal to a database at 060 | none |
| [`annual_currency_060.sql`](annual_currency_060.sql) | 060: `gold.amount_currency` and `gold.latest_reading` back to 057's bodies (an annual-only 20-F/40-F filer's currency reads USD again). Same signatures: no other image needed. Tested: 060 then this, both functions equal to a database at 057 | none |
| [`banks_058.sql`](banks_058.sql) | 058: `gold.not_applicable_metrics` back to 049's body (Schwab, American Express and Synchrony no longer banks; Ally stays one by its SIC) | none for the readings; the `financials-rebuild` job puts their fallback debt tags back into gold |
| [`currency_readings_057.sql`](currency_readings_057.sql) | 057: `gold.not_meaningful` back to 035's four arguments (the five-argument one dropped), `gold.latest_reading` to 056's, `gold.filing_figures` to 051's (no `unit`), `ops.check_financials` to 050's; `gold.amount_currency` dropped. Deploy the previous query-api image with it. Tested: 057 then this, those functions equal to a database at 056 | none (then `ops.check_financials` over every company for 050's debt findings) |
| [`ifrs_currencies_056.sql`](ifrs_currencies_056.sql) | 056: the IFRS tags and their sum removed, every silver fact in an ifrs-full tag or a currency other than the dollar deleted, and the seven functions it replaced back to 011's, 055's, 049's, 035's and 036's bodies (`gold.latest_reading` loses `unit`: deploy the previous query-api image with it). Tested: 056 then this, every function equal to a database at 055 | `financials-rebuild` job |
| [`filing_xbrl_facts_055.sql`](filing_xbrl_facts_055.sql) | 055: every silver fact read from a filing's own XBRL deleted, the company tags and member sums removed, `gold.usable_facts` back to 050's body; the tables and functions stay, unused. Suspend the `filing-facts` CronJob first | `financials-rebuild` job |
| [`filers_debt_050.sql`](filers_debt_050.sql) | 050: `gold.usable_facts` back to 043's body (no co-registrant attribution, debt with the filing's sign, slipped debt parts kept), `ops.check_financials` to 041's; `gold.companies_for_ciks` stays but returns only the CIKs' own companies | `financials-rebuild` job |
| [`kpis_049.sql`](kpis_049.sql) | 049: the cash flow subtotals, contract balances, RPO, payables and cash and investments removed, `gold.refresh_derived_financials` back to 048's body and `gold.not_applicable_metrics` to 035's (`gold.figure_facts` stays: see its header). Tested on 60 companies of the sample: gold equal to before 049 row for row | `financials-rebuild` job |
| [`bank_metrics_048.sql`](bank_metrics_048.sql) | 048: a bank's metrics, tags and rows removed, `gold.refresh_derived_financials` back to 040's body | `financials-rebuild` job |
| [`interest_expense_043.sql`](interest_expense_043.sql) | 043 alone: interest expense read with the filing's sign again, a negative derived quarter kept (back to 039's two functions) | `financials-rebuild` job |
| [`gold_rules_038_041.sql`](gold_rules_038_041.sql) | 038's tags and sums, 039's fact selection and computed gross profit, 040's net debt and annual TTM, 041's checks (back to 031, 014 and 023; with 043 applied, it undoes 043 too) | `financials-rebuild` job ([helm chart](../../deploy/helm/tributary/README.md)) |
| [`segments_entity_230.sql`](segments_entity_230.sql) | 230: `gold.refresh_segment_financials` back to 200's body (a filing's segments on the company that stored it, an annual report's year under Q4's dates read as Q4, two QNames with one label merged). Before 200's, never after. Tested: 230 then this, the function equal to 200's | the 230 header's refresh of the 34 companies |
| [`segment_year_200.sql`](segment_year_200.sql) | 200: `gold.refresh_segment_financials` back to 062's body (a 10-Q's figure dated as the year ranked by its filing day again); the segment check stays (undone by hand: the 200 header). Before 062's, never after. Tested: 200 then this, the function equal to 062's | the 200 header's refresh of the companies it reaches |
| [`segments_speed_062.sql`](segments_speed_062.sql) | 062: `gold.refresh_segment_financials` back to 053's body (the same rows; refreshes quadratic in the companies of a call again). Before 053's, never after. Tested: 062 then this, the function equal to 053's | none |
| [`segments_same_basis_053.sql`](segments_same_basis_053.sql) | 053: `gold.refresh_segment_financials` back to 018's body (derived quarters from the latest filings again). After 062's; independent of the chain. Tested on JPM, NVDA, DECK and VRT: gold equal to 018's row for row | the segments refresh (db/README "053") |
| [`insider_numbers_208.sql`](insider_numbers_208.sql) | 208: `silver.xml_number` back to 054's body (an insider filing's number written without a leading zero, '.0959', is NULL again) and `silver.refresh_insider_filings` to 059's (no `bad_number` finding); the findings' CHECK loses the kind and its rows go. Before 059's, never after. Tested: 208 then this, both functions equal to 054's and 059's | none (lines refreshed since keep their numbers until refreshed again) |
| [`insider_queue_059.sql`](insider_queue_059.sql) | 059: `silver.xml_date` and `silver.refresh_insider_filings` back to 054's bodies, `ops.document_outbox`, `ops.insider_queue` and `ops.insider_findings` dropped. Deploy the previous doc-fetcher image first, once the outbox is empty | none |

## Order

Newest first, always. To undo a migration, run every file above it in this list first, then it, and
the rebuild its row names once, after the last file:

1. `company_tags_272.sql`
2. `shell_history_265.sql`
3. `q4_recast_264.sql`
4. `copied_instants_263.sql`
5. `equity_basis_257.sql`
6. `annual_per_share_256.sql`
7. `basis_breaks_255.sql`
8. `after_quarter_instants_254.sql`
9. `release_owners_253.sql`
10. `check_rules_3_251.sql`
11. `release_quarter_248.sql`
12. `versions_across_tags_247.sql`
13. `coverage_successors_250.sql`
14. `ifrs_bases_246.sql`
15. `sign_slips_245.sql`
16. `release_year_change_244.sql`
17. `measuring_units_243.sql`
18. `q4_as_filed_241.sql`
19. `release_net_income_240.sql`
20. `release_bases_239.sql`
21. `release_currency_238.sql`
22. `sign_twins_225.sql`
23. `wrong_scale_224.sql`
24. `scale_pairs_222.sql`
25. `q4_basis_221.sql`
26. `coverage_218.sql`
27. `industry_revenue_217.sql`
28. `shells_215.sql`
29. `acquired_statements_214.sql`
30. `coverage_213.sql`
31. `coverage_212.sql`
32. `share_classes_209.sql`
33. `reading_207.sql`
34. `roe_202.sql`
35. `coverage_201.sql`
36. `balance_sheet_198.sql`
37. `cash_194.sql`
38. `cet1_193.sql`
39. `share_counts_184.sql`
40. `coverage_180.sql`
41. `picks_177.sql`
42. `share_scales_176.sql`
43. `year_basis_172.sql`
44. `release_figures_165.sql`
45. `analyst_fixes_155.sql`
46. `point_in_time_085.sql`
47. `revenue_fallbacks_080.sql`
48. `screener_figures_078.sql`
49. `net_income_077.sql`
50. `readings_069.sql`
51. `revenue_part_064.sql`
52. `rebuild_speed_063.sql`
53. `currency_speed_061.sql`
54. `annual_currency_060.sql`
55. `banks_058.sql`
56. `currency_readings_057.sql`
57. `ifrs_currencies_056.sql`
58. `filing_xbrl_facts_055.sql`
59. `filers_debt_050.sql`
60. `kpis_049.sql`
61. `bank_metrics_048.sql`
62. `interest_expense_043.sql`
63. `gold_rules_038_041.sql`

The checks since 072 up to 226's (`ops.check_financials`; `ops.check_segments`, last 231's) and
073's `silver.refresh_filing_facts` have no file: 240's check goes back with
`release_net_income_240.sql` (239's body), 239's with `release_bases_239.sql` (226's body), the
guards after it expect 226's, `currency_readings_057.sql` puts back 050's
`ops.check_financials` as before, and the older bodies named in each migration's header (with their
versions) undo them by hand. So does 167's body for 232's `ops.company_backlog`, and 253's for 271's
(speed only, 253's rows): the guards of `company_tags_272.sql` to `release_owners_253.sql`
expect 271's body, which `release_owners_253.sql` replaces with 232's (the older guards expect 232's;
`release_figures_165.sql` puts back 086's). 273 (`gold.replay_known` SET jit = off, speed only) has
none either: the guards hash bodies only, which an ALTER ... SET leaves as they are; `ALTER FUNCTION
gold.replay_known(text, date) RESET jit` undoes it, and `point_in_time_085.sql` drops the function
with its setting.

Two groups stand apart, replacing functions the list above never touches, so each runs at any point,
once, newest first within it: `segments_entity_230.sql`, `segment_year_200.sql`,
`segments_speed_062.sql`, then `segments_same_basis_053.sql` (all
`gold.refresh_segment_financials`: 230's file puts back 200's body, 200's 062's, 062's 053's, 053's
then 018's), and `insider_numbers_208.sql` then `insider_queue_059.sql`
(`silver.xml_number`, `silver.xml_date`, `silver.refresh_insider_filings`: 208's file puts back
054's number rule and 059's refresh, 059's then 054's; it also refuses while `ops.document_outbox`
still owes an event).

Each file starts with a guard that refuses, changing nothing, unless the database is exactly where that
file belongs: every function any file above replaces or drops must have the body (md5 of its source)
it has once the files above have run and this one hasn't. Run out of order, a file would put back an
older function over a newer rule: 048's, 049's or 050's alone on a database at 056 or 057 brought back
pre-056 functions and dropped the currency rule. Run twice, it refuses too. Why each pair is ordered:

- 155 first: it puts back 085's `gold.usable_facts`, `best_facts` and `quarterly_rows` and 087's
  `gold.company_confidence`, which 085's file then drops or replaces.
- 085 next (point in time, 085-087 in one file, newest first): it drops the reads, the history and
  the as-of forms and puts back 083's `gold.latest_reading`, 078's `gold.refresh_financials` and the
  one-argument `gold.usable_facts` and `gold.best_facts` (080's body) that 080's and 078's files then
  replace.
- 069 first: its file puts back 061's `gold.latest_reading` (and drops `gold.not_computed`); 061's then
  puts back 060's.
- 064 next: no other file touches `gold.best_facts`, but every guard checks it, so 064's file runs
  before the rest like any newest backout (each later file's guard expects 039's body there).
- 063 before 056: 063's file puts back 056's `silver.refresh_financial_facts` and
  `gold.refresh_derived_financials`; 056's then puts back 011's and 049's.
- 061 before 060: 061's file puts back 060's `gold.amount_currency` and `gold.latest_reading`;
  060's then puts back 057's.
- 060 before 057: 060's file puts back 057's `gold.amount_currency` and `gold.latest_reading`;
  057's then drops the one and puts back 056's other.
- 058 before 049: both put back `gold.not_applicable_metrics` (049's body, then 035's).
- 057 before 056: 056's file puts back 035's `gold.latest_reading`, which calls the four-argument
  `gold.not_meaningful` 057's file restores.
- 056 before 055, and both before 050 and 049: each puts back the body the migration before it left
  (055's also refuses while 056's IFRS tags are still there).
- 050 before 043 and 038-041: they restore older bodies of `gold.usable_facts` and
  `ops.check_financials`, and 050's would then bring back 043's and 041's.
- 049 before 048: 048's file puts back 040's `gold.refresh_derived_financials`, and 049's would then
  bring back 048's (with the efficiency ratio its rows no longer have).
- 043 before 038-041: run after it, 043's would put back 039's fact selection with
  `silver.metric_sums` emptied and 038's tags gone, a state no migration ever built (it also checks
  that `silver.metric_sums` still has rows). 038-041's file restores 031's quarters, so after it 043 is
  undone too.

## Who runs them

The migration owner: the migrate login `tributary` on hermes, through `SET ROLE` as the owner's own
shell can't log in as it:

```bash
sudo -u postgres psql -d tributary -v ON_ERROR_STOP=1 -1 -c 'SET ROLE tributary' -f db/backout/<file>
```

Run as `postgres` itself, a file that drops and re-creates a function (056's `gold.latest_reading`,
057's `gold.filing_figures`) left it owned by postgres, and the next migration from the non-superuser
migrate login couldn't replace it. The guard refuses any login that doesn't own the functions.

## Adding one, or a migration that replaces a function a file here touches

Add the file to `CHAIN` in `scripts/backout_guards.py` (newest first) and to the list above, then
rewrite every guard from a database migrated to the head, as its owner or a superuser (nothing is
changed: it runs the chain in a transaction it rolls back):

```bash
python scripts/backout_guards.py "postgresql:///tributary?host=..."
```

`tests/integration/test_backouts.py` (TEST_DATABASE_URL, rolled back) runs the chain as the owner and
checks that each file puts back exactly the bodies the older migration created (read from the migration
files), that each refuses out of order, twice and as another login, that nothing is left owned by
anyone but the migrate login, and that this list matches `CHAIN`.
