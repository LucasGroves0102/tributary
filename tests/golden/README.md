# Golden 10-K figures

Checks the financial pipeline (XBRL companyfacts → bronze → silver → gold) against the numbers
companies printed in their 10-Ks, read independently of the XBRL the pipeline loads: five companies
in full below (`10k_figures.csv`), and about 100 more on their headline lines in the
[reference set](#reference-set) (`reference_set.csv`).

| Company | Fiscal year (end) | 10-K |
|---|---|---|
| NVIDIA (NVDA) | FY2026 (2026-01-25) | [0001045810-26-000021](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm) |
| Costco (COST) | FY2026 (2026-08-30) | [0000909832-26-000093](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) |
| JPMorgan Chase (JPM) | 2025 (2025-12-31) | [0001628280-26-008131](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm) |
| Exxon Mobil (XOM) | 2025 (2025-12-31) | [0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm) |
| Home Depot (HD) | FY2025 (2026-02-01) | [0001628280-26-019436](https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm) |

These are the companies of `services/facts-fetcher/tests/test_pipeline.py`, each at its most
recent fiscal year in those fixtures.

## What is checked

[`10k_figures.csv`](10k_figures.csv) has 149 printed figures: 134 of the current fiscal year
(every one of the 32 standardized metrics that the company prints on its income statement,
balance sheet or cash flow statement, plus a few printed in captions or notes) and, for growth
and ROE, the prior-year revenue, net income and equity printed next to them.
[`services/facts-fetcher/tests/test_golden_10k.py`](../../services/facts-fetcher/tests/test_golden_10k.py)
loads the five companies' real companyfacts payloads
(`services/facts-fetcher/tests/fixtures/golden/`) through the real migrations and asserts, by
the CSV's `check` column:

| check | Rows | Assertion |
|---|---|---|
| `annual` | 130 | gold's fiscal-year value equals the printed figure within half its last printed digit (`printed_unit`; ±0.5 million when printed in millions). Flows: the TTM ending at year-end; balance sheet: the year-end value. |
| (same rows, flows) | 75 | gold's four fiscal quarters (Q4 usually derived as year minus nine months) sum to the printed year. |
| `annual_silver` | 18 | EPS and weighted shares: never summed or derived, so gold keeps quarters only; silver must hold the 10-K's fiscal-year fact at the printed value. |
| `absent` | 1 | printed, but gold has no value; asserted so the gap stays visible (see below). |

Every TTM derived metric (gross/operating/net/FCF margin, free cash flow, revenue and net income
growth, payout ratio, debt to equity, net debt, current ratio, ROE: 12 x 5 companies) must equal
its formula from migration 014 recomputed from the CSV's `annual` figures, within what half a
printed digit on each input can move it, or be absent when an input is. `eps_growth` is
quarterly only.

The test runs in CI's `python` job (it sets `TEST_DATABASE_URL`) and is skipped without it.

## Not covered, and why

- Metrics a company doesn't print: gross profit and R&D at Costco, Exxon and JPMorgan; cost of
  revenue at JPMorgan and Exxon (crude purchases are not a cost of revenue); the classified
  balance-sheet lines (current assets/liabilities, receivables, inventory, short-term
  investments) and capex at JPMorgan; inventory at Exxon (two lines, no total); R&D at Home
  Depot.
- Figures not on the face of the statements: JPMorgan's stock-based compensation, Exxon's
  stock-based compensation and weighted shares.
- `absent`: JPMorgan's long-term debt: an unclassified bank balance sheet has no noncurrent-debt
  tag, so gold has none by design (migration 012; 039 keeps the fallback debt tags away from banks)
  and debt ratios aren't computed.
- Definitional matches, noted per row: Exxon's revenue is total revenues and other income;
  JPMorgan's cash is cash and due from banks plus deposits with banks (the cash-flow
  statement's total); Home Depot's D&A is the cash-flow line, not the smaller income-statement
  line; Nvidia's current debt is printed as short-term debt; Exxon's current debt is printed in
  the debt note ($6.2 billion).

## What it found

Two pipeline gaps, fixed in `db/migrations/024_gold_ignores_proxy_statements.sql`:

1. **Proxy statements replaced 10-K figures.** A DEF 14A's pay-versus-performance table repeats
   five years of net income, rounded (JPMorgan 2025: 57.0 billion; the 10-K prints 57,048
   million). Filed after the 10-K, it won gold's "latest filing" rule, so the derived Q4 and the
   TTM were off by the rounding (JPMorgan 57,000 instead of 57,048; Home Depot 14,160 instead of
   14,156). On hermes 6,387 gold rows of 1,669 companies cited a DEF 14A. Gold now ignores
   proxy and information statements.
2. **Costco had no quarterly pre-tax income.** Its 10-Qs tag it only as
   `IncomeLossAttributableToParent`; added as the third pretax_income tag.

Production needs `facts-fetcher --rebuild` (`make financials-rebuild`) once 024 is deployed.

A third gap, closed by migration 038. Its row was `absent` until then, written to flip when it did:

3. **Nvidia's marketable securities.** The FY2026 10-K tags the 51,951 line with Nvidia's own extension
   (`nvda:MarketableSecuritiesAndEquitySecuritiesFVNI`), which companyfacts doesn't carry, so gold had no
   value and net debt counted it as 0. The two 10-Qs filed after it (0001045810-26-000052 and -000075)
   give the same date's line as two us-gaap parts: `DebtSecuritiesCurrent` 39,065 and
   `EquitySecuritiesFvNi` 12,886. Gold now sums parts like these (`silver.metric_sums`, only both
   from one filing for one date) and gets the hand-checked 51,951, so the row's `check` went from
   `absent` to `annual`; its `value`, `verified_by` and every other figure in the CSV are unchanged. Net
   debt at FY2026 is now 7,469 + 999 - 10,605 - 51,951 = -54,088 million; the formula test used to
   require -2,137, with the 51,951 counted as zero.

## How the figures were extracted

1. The 10-K documents are stored in `bronze.filing_documents` (`content_gzip` is gzip of the
   HTML). Pull each one read-only and decompress it into a scratch directory outside the repo:

   ```bash
   echo "COPY (SELECT translate(encode(content_gzip, 'base64'), E'\n', '')
         FROM bronze.filing_documents WHERE accession_no = '<accession>' AND form = '10-K'
         ORDER BY size_bytes DESC LIMIT 1) TO STDOUT;" \
     | ssh <server> 'psql -d tributary -At' | base64 -d | gunzip > "$SCRATCH/<accession>.htm"
   ```

2. [`extract.py`](extract.py) reads the visible text only (what a reader sees; never inline
   XBRL tag names or attributes), finds the three statement tables, reads each table's scale
   ("in millions", "millions of dollars"), and maps rows to metrics by printed label
   (`MAPPING`, with the sign flip for printed outflows and the custom readers for captions and
   notes). `python -I tests/golden/extract.py dump $SCRATCH/<accession>.htm` prints every row
   for review; `python -I tests/golden/extract.py csv $SCRATCH` writes candidate rows.
3. The candidates were reviewed row by row against the statements and committed as
   `10k_figures.csv`. Tests never re-run extraction; the CSV is the reference. Don't regenerate
   it to make a failing test pass: a failure means gold disagrees with the filing.
4. The fixtures are the same companies' companyfacts payloads as stored in
   `bronze.company_facts.raw_gzip`, trimmed by [`trim_facts.py`](trim_facts.py) to the mapped
   us-gaap tags (and, since 217, the mapped ifrs-full tags) and to periods ending in the two fiscal
   years up to year-end. Facts filed after
   the 10-K (later 10-Qs, proxy statements) are kept: they are what the pipeline really sees.
   Mapping a new tag doesn't re-trim them: re-running `trim_facts.py` on today's payloads would also
   bring every comparative filed since. For 038 only the tags its fix needs were added, from the
   payload in bronze on hermes (fetched from the SEC 2026-10-19), with `trim_facts.py`'s own window:
   Nvidia's `DebtSecuritiesCurrent` and `EquitySecuritiesFvNi`, two facts each. No other fixture
   changed; a test that needs another new tag's facts adds them the same way. 077 added Booking's
   `NetIncomeLossAvailableToCommonStockholdersBasic` (26 facts) to its reference fixture; 080
   `LiabilitiesAndStockholdersEquity` to every reference fixture (1,900 facts, each fixture's own
   window; total assets must still read `Assets`). 080's revenue industry tags have no facts in the
   fixtures' years (2024-2026): test_gold_selection.py has their cases.
   [`test_analyst_fixes.py`](test_analyst_fixes.py) has its own for 155 (`fixtures/analyst/`,
   trim_facts' rule with 155's tags, from bronze on hermes 2026-11-18: Apple, Walmart, Palantir,
   Rapid7, Teradyne, Alnylam, Broadcom's FY2018). Until 2026-12-03 155's tags weren't in these
   fixtures, so CI read the old debt figure while production read 155's and eight rows disagreed
   with hermes, CI green. On 2026-12-03 every fixture gained the mapped tags it lacked, from the
   latest payload in bronze on hermes, each fixture's own window, its other facts unchanged: 6,612
   facts in 94 reference fixtures (155's debt tags, 077's net income fallback) and 1,088 in the
   five 10-K fixtures (`services/facts-fetcher/tests/fixtures/golden/`). CrowdStrike's and
   StoneX's were re-trimmed whole (payloads of 2026-11-24 and 11-28): later filings restated
   CrowdStrike's FY2026 quarters and StoneX's shares for two splits.
   [`test_year_basis.py`](test_year_basis.py) has its own for 172 (`fixtures/basis/`, trim_facts'
   rule, from bronze on hermes 2026-12-03: IFF, L3Harris, Comfort Systems, ASML with its 6-K
   release figures as hermes read them, Analog Devices, Parker-Hannifin, Apple), each expectation
   checked against the new rules run inline on hermes;
   [`test_share_scales.py`](test_share_scales.py) for 176 (`fixtures/scales/`, the same rule and
   day: McDonald's and Nutanix's share counts without their scale, NVIDIA's and Netflix's EPS growth
   across a split, Spectral Capital and Fitness Champs where no scale applies);
   [`test_gold_picks.py`](test_gold_picks.py) for 177 (`fixtures/picks/`: Quetta's and SmartKem's
   own 10-Qs over their merger statements, McDonald's D&A, Hooker's cost of revenue and Johnson &
   Johnson's cash over a sub-line or a zero tagged as the whole);
   [`test_interest_tag.py`](test_interest_tag.py) for 179 (`fixtures/interest/`: Arrow Financial's
   and ACNB's net interest income and revenue under the 2024 tag, the old name still first);
   [`test_share_counts.py`](test_share_counts.py) for 184 and 209 (`fixtures/counts/`: Wave Life
   Sciences' count over its Q3 2026 10-Q's "nil"; Community West's and a SPAC's 0, an empty class's
   count beside shares weighted to the day, read as no count; a trust's 0 before its launch that
   stands);
   [`test_check_rules.py`](test_check_rules.py) for 191, 195, 196 and 203 (`fixtures/checks/`:
   DarioHealth's EPS sign, Jefferson Capital's debt above its liabilities, Digital Realty's share
   count a thousandth of its neighbours, BridgeBio Oncology's EPS printed a thousand times too
   large, Geron's fourth quarters missing after two or three; 203, from bronze on hermes
   2026-12-03 to 2026-12-31: Guided Therapeutics' newest shares outstanding a thousandth of the
   two before, PAVmed's EPS pair from two filings, Etsy's diluted EPS above basic as printed,
   LendingTree's segment profit tagged GrossProfit);
   [`test_cet1.py`](test_cet1.py) for 193 (`fixtures/cet1/`, fiscal 2021-2022: Alerus' and
   Catalyst's CET1 ratios tagged as percents, Catalyst's real 0.6351, First Hawaiian's 4.50%
   minimum under the standard tag);
   [`test_cash_restricted.py`](test_cash_restricted.py) for 194 (`fixtures/cash/`, the year to
   2026-09-30: Consolidated Water's disposal-group total below its plain total, Zura Bio's total
   tagged in thousands beside cash in dollars);
   [`test_foreign_figures.py`](test_foreign_figures.py) for 198 (`fixtures/foreign/`: Strategy's
   2024-12-31 equity from its 10-K's balance sheet over its 10-Qs' opening balance after ASU
   2023-08, Essential Utilities' figures over its 8-K of American Water's statements, H&R Block's
   Jan-Mar quarters over its later 10-Q's Jul-Sep losses tagged with their dates, Interactive
   Brokers' net income its common holders' share, not ProfitLoss with IBG LLC's other holders,
   trimmed to 2026-12-31);
   [`test_acquired_statements.py`](test_acquired_statements.py) for 214 (`fixtures/acquired/`:
   Kraft Heinz's 8-K of Kraft Foods Group's statements and Six Flags' of Former Six Flags' give
   gold nothing, Energy Vault's de-SPAC 8-K, which agrees with its own 10-K on a day, still gives
   its 2019 balance);
   [`test_shells.py`](test_shells.py) for 215 (`fixtures/shells/`: HMH's and Calumet's shell
   10-Qs give gold nothing, Opendoor's SPAC's 2019 year-end column gives way to Opendoor's own,
   Golden Sun's 6-K beside its 20-F's 1,000 times as much stays, LabCorp's 10-K quarters that
   are 2014's year rank after its 10-Qs' while Titan's restated Q2 2018 EPS a 10-Q agrees with
   stays, GE Capital's revenues rank after GE's sales, FVCBankcorp's fee income isn't its
   revenue, Bravo Multinational's balance sheet dated after its filing isn't read);
   [`test_industry_revenue.py`](test_industry_revenue.py) for 217 (`fixtures/industry_revenue/`:
   nine companies whose revenue is under a tag mapped for them only, ONE Gas's total not its gas
   line, five 20-F filers' years among them);
   [`test_q4_basis.py`](test_q4_basis.py) for 221 (`fixtures/q4_basis/`: Becton Dickinson's Q4
   FY2024 revenue from the year as its nine months' filings knew it, not its FY2026 10-K's
   presentation; Sports Entertainment Gaming's 10-K/A years, one a later 10-Q confirms and one it
   doesn't; FormFactor's 2010 year filed with the other sign, no basis; Spectral Capital's S-1
   years in thousands under Oct-Dec's dates read as none; and CrowdStrike's FY2025 annual figure
   the year as revised, in `test_point_in_time.py`);
   [`test_scale_pairs.py`](test_scale_pairs.py) for 222 (`fixtures/scale_pairs/`: First Northern's
   and InspireMD's D&A under two tags 1,000 times apart, Origin Investment Corp I's cash above its
   total assets, Nordicus Partners' cash in thousands tagged as dollars);
   [`test_wrong_scale.py`](test_wrong_scale.py) for 224 (`fixtures/wrong_scale/`: Dyadic's 10-Q
   a thousand times too large, Great Southern Bancorp's in thousands tagged as dollars, and New
   Concept Energy's 10-Q/A in dollars among reports in thousands, read);
   [`test_sign_twins.py`](test_sign_twins.py) for 225 (`fixtures/sign_twins/`: Carver Bancorp's
   and Timberland Bancorp's 10-Ks whose quarters' noninterest expense slipped negative, the 10-Qs'
   read; Southwest's Q4s from a year and quarters of opposite signs, none; Kartoon Studios' and
   Gen Digital's stock-based compensation from filings that slipped its sign, not read; and 226's
   finding on Southwest's Q1 2008 buybacks, negative as filed);
   [`test_release_currency.py`](test_release_currency.py) for 238 (`fixtures/release_currency/`:
   companyfacts and 6-K release reads as hermes holds them: Integra's and Sigma Lithium's releases
   naming no currency read only beside a report in the company's currency, OR Royalties' bare `$`
   only beside no other dollar's, Aduro and Pembina as before);
   [`test_release_bases.py`](test_release_bases.py) for 239 (`fixtures/release_bases/`: Equinox
   Gold's fiscal Q4s its releases prove on another basis than the 40-F's year left out and named by
   the check, Jumia's 2023 revenue and operating income too while its net income stays, and the
   hole named once where 226's check named it at Q1 2024; Grab's and Pembina's releases changing
   nothing, Grab's Q4 2024 net income as 225's quarterly_rows gives it over 240's best_facts:
   none; Equinox's history never knows the Q4);
   [`test_release_net_income.py`](test_release_net_income.py) for 240
   (`fixtures/release_net_income/`: Methanex's owners' share of 2020 beside its ProfitLoss years,
   Grab's and Magna's totals beside their owners' years, left out with no quarter derived across
   the bases and each period named by the check; Pan American's owners' share, its interests 0.2%,
   and Teekay's, on its years' basis, kept as 225 read them);
   [`test_minority_evidence.py`](test_minority_evidence.py) for 240's evidence
   (`fixtures/minority_evidence/`: GFL's 2020, whose 20-F and 40-F figures never pair; Grupo
   Simec's 2020, whose sign-slipped pair is not evidence; KNOT Offshore's 2017, its NetIncomeLoss
   year the total by value; their release net income kept as 225 read it; 245's body against 240's,
   both as copies, changes Grupo Simec's 2019 and 2020 owners' share only, and the provenance of
   KNOT's 2015 change in cash) and
   [`test_q4_as_filed.py`](test_q4_as_filed.py) for 241 (`fixtures/q4_as_filed/`: GSK's
   companyfacts to 2021 and its 6-K release reads, its fiscal Q4s the 20-F's year as first filed
   less the releases' quarters, equal to its Q4 releases, the year and TTM still the restated
   year, 239's body as a temporary copy reading 109M; Pediatrix to 2023, its quarters recast after
   the year, 239's but for its fiscal Q4 2023, which 247 derives from its 10-K for 2024's year less
   the recast nine months: SG&A 181.1M, cost of revenue 580.9M, pretax income -242.1M, revenue
   923.1M derived) and [`test_measuring_units.py`](test_measuring_units.py) for 243
   (`fixtures/measuring_units/`: Edenor's companyfacts to 2024 and its 6-K release reads, in
   pesos under IAS 29: its Q4 2024 revenue, 630,489M from the 20-F's year and a release's nine
   months, in `gold.quarterly_candidates` and nowhere in gold; no Edenor row of two filings; the
   check's `measuring_unit` gap and the note's row; GSK's pounds unchanged) and
   [`test_release_year_change.py`](test_release_year_change.py) for 244
   (`fixtures/release_year_change/`: SQM's companyfacts to 2023 and Ferroglobe's to 2017 with their
   6-K release reads, a release's year less its quarter equal to gold's nine months but the 20-F's
   year changed after it: 243's body as a temporary copy reads -886.3M and -1.6M, 244 leaves both
   quarters out, keeps their revenue and the TTM year, and the check names each with its
   `year_change`),
   [`test_sign_slips.py`](test_sign_slips.py) for 245 (`fixtures/sign_slips/`, read 2026-12-05:
   Covenant's 10-K of 2013, every 2011 quarter's net income with its sign slipped beside the right
   EPS, the 10-Qs' read and Q4 the year less nine months, as of the day before the 10-K and the day
   it was filed; Bionano's 10-K of 2019, 2017's quarters positive with no EPS beside them, Q3 its
   10-Q's and Q1 and Q2 left out and named; Capstone's 2017, its 10-K of 2018's loss beside an
   unsigned EPS and its 10-K of 2019's profit against its own: the loss, each EPS against its
   filing's net income and named; 2018, its 10-K of 2019's whole column slipped: no year and named;
   Grupo Simec's 2019 and 2020 owners' share from the 20-F whose EPS agrees, its 20-F of 2024's 2021
   kept; Banco Santander Chile's 2021, its owners' share against its EPS and pretax income less tax
   in three 20-Fs: the total; PolyPid's 2019 to 2021, a pair beside an unsigned loss per share and
   2021's loss beside a common holders' share of the other sign: each year the latest filing's, as
   before; EoCene's 2021 to 2023, its losses per share unsigned, so neither its EPS nor its 20-F of
   2025's slipped pretax income says the total's sign: the owners' line, as before; best_facts as
   240's and 245's migrations wrote it, copies)
   and [`test_ifrs_bases.py`](test_ifrs_bases.py) for 246 (`fixtures/ifrs_bases/`: KEPCO's
   companyfacts to 2017, Coca-Cola FEMSA's to 2019 with its 6-K release reads, Aon's to 2020: the
   old bodies as temporary copies read KEPCO's note line, 15,250,677M, and three net income
   quarters across bases, 246 reads the statement's 11,249,894M and leaves those quarters out)
   and [`test_versions_across_tags.py`](test_versions_across_tags.py) for 247
   (`fixtures/versions_across_tags/`: ASML's companyfacts to 2017 with its 6-K release reads,
   2016-2017 revenue re-presented under ASC 606's tag by its 2018 20-F: the bodies before as
   temporary copies read Q4 1,987.1M and 2,470.7M, 247 reads 1,906.752M and 2,560.8M cited to the
   first 20-Fs' SalesRevenueNet, as of the day before the 2018 20-F no other tag's version, the
   years, their versions and the year-end TTMs stay, and the check's annual_sum is info, restated
   'year'; Murphy Oil's to 2017, its nine months re-tagged: Q4 2017 operating cash flow the year
   first filed after them less them, 309.3M as before; Sphere Entertainment's to FY2020, a year
   recast after the nine months' cycle: Q4 revenue 9.0M, not 682.1M; Atlassian's to FY2022, IFRS
   years with no IFRS nine months: Q4 net income -90.6M, not -185.3M, and R&D and gross profit,
   whose ifrs-full and us-gaap tags share a name, 367.0M and 629.4M, not 472.7M and 616.6M)
   and [`test_release_quarter.py`](test_release_quarter.py) for 248 (`fixtures/release_quarter/`:
   QIAGEN's, Teekay Tankers' and Costamare's companyfacts as stored in bronze, with their 6-K
   release reads: QIAGEN's Q4 2016 net income and operating income and Costamare's Q2 2025
   operating income named as warnings, their releases' own year or six months witnessing; Teekay
   Tankers' Q4 2017 revenue as info, its year changed after the release within 244's 2%; every
   other derived quarter a release prints agrees; the status page's counts)
   and [`test_check_rules_3.py`](test_check_rules_3.py) for 251 (`fixtures/checks3/`: the companies'
   companyfacts as stored in bronze, trimmed: Glen Burnie's 2012-2013 quarters a 10-K gave in
   thousands as dollars, a `restatement` warning rule `scale`; BK Technologies' Q2 2023 capex
   derived across a slipped Q1, `outlier` side `absorbed`; Eastern Co's income tax tagged with the
   other sign beside its pretax and net income, `sign_flip` rule `arithmetic`, and Packaging
   Corporation's none, 245's word reading the filing that gives it right; Main Street Capital's net
   investment income per share tagged as EPS, `impossible_value` rule `eps_above`; Park Aerospace's
   weighted shares in thousands that 176 can't scale, 195's `scale` the other way, and BBX
   Capital's none, 176 scaling them; Triton's equipment trading
   revenue tagged as Revenues below operating income, rule `operating_income > revenue`; Axsome's
   2015 quarters' operating expenses given as operating income by its 10-K, `restatement` rule
   `sign`)
   and [`test_release_owners.py`](test_release_owners.py) for 253 (`fixtures/release_owners/`:
   Rio Tinto plc's, Credit Suisse AG's, UBS AG's, UBS Group's and Granite REIT's companyfacts as
   stored in bronze, with their 6-K release reads and each release's filers: the reads each
   company owns, 238's usable_facts beside 253's losing only co-filed releases' figures, Credit
   Suisse AG serving none of Credit Suisse Group's quarters, UBS AG keeping its own releases
   only, Rio Tinto's and Granite's kept as one reporting group's)
   and [`test_after_quarter_instants.py`](test_after_quarter_instants.py) for 254
   (`fixtures/after_quarter/`: Axon's, TJX's, Plumas Bancorp's and BP's companyfacts, trimmed,
   with their periodic reports' dates: ASC 606's and ASC 842's adoption columns, a narrative
   total and IFRS 9's opening balance left out, the quarter's one balance sheet and its ratio
   kept, as of a day too; nothing else changes beside 243's body)
   and [`test_basis_breaks.py`](test_basis_breaks.py) for 255 (`fixtures/basis_breaks/`:
   Honeywell's, Accendra's, FMC's, Hasbro's and Apple's companyfacts, trimmed: a quarter's line
   and revenue on two bases named either way, its margin left out and the line kept, Honeywell's
   TTM revenue across its recast and Hasbro's sum of two tags left out, beside 243's body only
   rows taken away, Apple untouched)
   and [`test_annual_per_share_picks.py`](test_annual_per_share_picks.py) for 256
   (`fixtures/annual_per_share/`: Essential Utilities', Colony Bankcorp's and GeoVax's
   companyfacts, trimmed, and basis_breaks' Apple: another company's 8-K and a 10-Q's year-dated
   comparative never a year, a loss year's diluted EPS read from basic, Apple's years unchanged,
   every row gold.best_facts' own under the access rule)
   and [`test_equity_basis.py`](test_equity_basis.py) for 257 (`fixtures/equity_basis/`: KKR's,
   Ryan Specialty's, Southern Co's, Mediaco's and Semilux's companyfacts, trimmed, and
   basis_breaks' Apple: total equity with material noncontrolling interests never stockholders'
   equity, the parent's line kept, no ROE on the total, each date left out named by the check
   (`series_gap`, `equity_basis`), Mediaco's total from before its interests arose kept, Semilux's
   IFRS totals judged by its us-gaap pairs, only those rows changed against 253's best_facts,
   Apple's and Mediaco's unchanged)
   and [`test_copied_instants.py`](test_copied_instants.py) for 263 (`fixtures/copied_instants/`:
   Mediaco's companyfacts trimmed to 2025-12-31 and KBR's to 2026-01-02, from bronze on hermes
   2026-12-07, and basis_breaks' Apple: a 10-Q's balance sheet figure copied under another day
   ranked after the day's own report, Mediaco's 2024-03-31 total assets 96,954,000 and KBR's
   three 2024 quarters their own, the copies' own days kept, only those rows changed against
   257's best_facts, today and as of 2025-06-01, Apple's unchanged)
   and [`test_q4_recast.py`](test_q4_recast.py) for 264 (`fixtures/q4_recast/`: Sun Communities',
   Strata Critical Medical's and HeartCore's companyfacts trimmed to 2026-09-30, from bronze on
   hermes 2026-12-07, Celcuity's the same way 2026-12-08, basis_breaks' Honeywell and the
   reference set's Bank of America and CrowdStrike: a fiscal Q4 whose nine months a second event
   recast left out and named (`series_gap`, `recast_nine_months`), no gross profit computed in
   place of one so left out, nine months already on the year's basis subtracted as filed by the
   year's day (a matched re-presentation, Sun's; a report whose changes to the year before are
   only roundings, Celcuity's 2025 R&D 37,631,000 where 263 read 48,397,000), one
   re-presentation's and an immaterial correction's latest nine months kept, as of 2026-09-01
   (before the Q3 2026 10-Qs) Honeywell's, Bank of America's and Celcuity's Q4 the year less the
   Q3 2025 10-Q's nine months under both bodies, only fiscal Q4 2025 rows changed against 263's
   best_facts and 247's candidates; Celcuity's and the as-of expectations were run inline on
   hermes over exactly the fixtures' facts)
   and [`test_shell_history.py`](test_shell_history.py) for 265 (215's Opendoor fixture and
   `fixtures/shell_history/`: Addentax's, Hyliion's, Clover's, Lucid's, SDR Drone's, RUM Group's,
   Aedis Energy's, Ensysce's, OneMedNet's, AerSale's, Jasper Therapeutics' and AmeriGuard's
   companyfacts trimmed to a year end, from bronze on hermes 2026-12-08, with their 8-Ks, 8-K/As,
   8-K12B and reports as `bronze.submission_filings` rows: the SPAC's 2020 quarters, equity and
   fourth quarter giving way to Opendoor's restated comparatives, its total assets kept, a shell's
   share count and equity giving way to the operating company's, the 8-K/As moving no day, a SPAC's
   10-Q filed after the day giving way, an 8-K/A listing the item its 8-K left out, an 8-K12B's item
   5.06 (AerSale), a CIK that left shell status twice, fourth quarters of one side only (kept, moved
   to the combined company's or left out with 264's marker, also where the nine months' side's only
   year came before nine months a filing changed: AmeriGuard), no second or third quarter of two
   entities (Jasper), a report filed after the day with the business's balance sheet ranking as any
   filing (Ensysce), one its 10-Q/A gave back to the SPAC staying the shell's (OneMedNet), and
   best_facts 264's as of the day before the 8-K or without it),
   and [`test_company_tag_key.py`](test_company_tag_key.py) for 272 (`fixtures/company_tag_key/`:
   Telkom Indonesia's and KT's companyfacts trimmed to 2024-12-31, from bronze on hermes
   2026-12-08, with the telecommunication tag 217's rows map, and Telefonica Brasil's from
   `fixtures/industry_revenue/`: one tag two companies' own, Telkom's 2023 and 2024 revenue its
   telecommunication services in rupiah, Telefonica Brasil's unchanged, KT reading neither it nor
   two more companies' own tags its payload gives).
   Until 2026-12-03 `trim_facts.py` skipped every metric with a digit in its name (`cet1_ratio`):
   fixtures trimmed before then have no CET1 facts.

## Reference set

[`reference_set.csv`](reference_set.csv): 808 figures of 91 companies' latest 10-Ks (filed
2025-11 to 2026-11), chosen for spread ([`reference_companies.csv`](reference_companies.csv)):
mega and small caps, every sector, banks and brokers (JPMorgan in `10k_figures.csv`, Goldman,
Schwab, Bank of America, Zions, StoneX), insurers, REITs, utilities, Walmart and Costco, AT&T and
Verizon, Imperial Oil, Enbridge and Canadian Pacific in Canadian dollars, splits after the 10-K
(Booking 25-for-1, CrowdStrike 4-for-1, Monster 2-for-1), DTE (a co-registrant), Ford and GM (finance
arms), Tigo, Plexus, Kennametal, Goldman's provision, a SPAC, a commodity pool, a BDC. Per company,
what its statements print of: revenue, net income, diluted EPS as filed and split-adjusted, total
assets, total liabilities, equity, cash, long-term debt and its current portion, operating cash flow,
capex. Each row cites the accession, the printed line and its table (`notes`); `fiscal_year` is the
calendar year the fiscal year ends in.

[`test_reference_set.py`](test_reference_set.py) loads the companies' companyfacts payloads
([`fixtures/`](fixtures), trimmed by `trim_facts.py`'s rule, gzip) with their real SICs, once per
module (10 s), and checks each row: `annual` (gold's TTM for a flow, within two printed units: four
quarters each rounded as filed; the year-end balance within one), `annual_per_share` (the 10-K's EPS
as the API reads it, `gold.annual_per_share`), `adjusted` (EPS split-adjusted as `/per-share`
computes it, `query_api.per_share`), `differs` (an exception below, asserted so a fix shows). Every
gold rule change must keep it passing. What a rules bump changes for the reference companies shows
here: 238 to 240 change no reference company's figures (240's best_facts as a temporary copy against
225's), and 245 one (245's best_facts against 240's, both copies of their migrations' bodies, so
later bodies don't move it): SPDR Gold Trust's 10-K of 2024 gives Jul-Sep 2023's EPS as 3.93 beside
a net loss of 1,222,655,000 (its quarterly table prints 3.93 beside (1,222,655), its 10-K of 2023
(3.93)), which 240 read; 245 reads the 10-K of 2023's -3.93 (`test_245_changes_only_a_slipped_eps`).

How it was read: [`extract_reference.py`](extract_reference.py) parses each stored 10-K with the
parser's own v7 rules and reads its tables with `filing_parser.statements` (cells, periods, the
current column, the scale) under one label pattern per metric; `review` sets every candidate against
the 10-K's own XBRL facts for gold's tags. Kept: the candidate that equals the 10-K's fact of the
best-priority gold tag the 10-K carries (734), or, with no scale words by the table, at the page
heading's millions (2); 3 read by hand (StoneX's revenue, Booking's net income and EPS); the 70
split-adjusted EPS rows are the printed EPS over the splits since. A metric with no such candidate was left out
(statements printing no total liabilities, debt inside another line, an EPS line worded its own
way): not every company has every metric. Nobody has hand-checked these rows yet. 155 made "debt due
within a year" the balance sheet's short-term debt (the filer's DebtCurrent where larger than the
current portion): Cisco's row is now its balance sheet's $10,161M and Qualcomm's $2,492M (both
lines read in the stored 10-Ks' text), not the debt notes' current portions ($3,500M, $1,993M).
AbbVie's, Philip Morris', Duke's, Enbridge's and Home Depot's rows (`10k_figures.csv`) became their
balance sheets' short-term lines together on 2026-12-03, read in the stored 10-Ks' tables (each
row's `notes` cites them); StoneX's split-adjusted EPS became $5.89 over its two 3-for-2 splits
since the 10-K (2.6178), which the split rule merged until then. American Tower's net income was its
"NET INCOME" line (2,628.5M, `ProfitLoss`: its minority interests' share included), the one its 10-K
tags with gold's best tag it carries; every other row reads the parent's share, and since 198 gold
does for American Tower too: the row is now "NET INCOME ATTRIBUTABLE TO AMERICAN TOWER CORPORATION
COMMON STOCKHOLDERS" (2,529.5M, the line its EPS divides).

### Against production

The rows above are checked on fixtures frozen when they were read, so production can drift with
CI green. [`check_production.py`](check_production.py) reads production's gold for every `annual`
and `differs` row of both CSVs (798; EPS rows run under RLS as a user and are left out) with each
test's own lookup and tolerance, read-only, and lists every disagreement:
`make reference-production PSQL="ssh tributary psql -d tributary -XAt"` (or `DATABASE_URL`). Run
it after a gold rule change lands on hermes and monthly with the coverage sample.
[`test_check_production.py`](test_check_production.py) replays production's answer of
2026-12-03 (`fixtures/production/`): one disagreement today, American Tower's net income, which
production reads as before 198 until the owner's gold rebuild (`BEFORE_REBUILD`), and the eight of
origin/main's rows.

### Exceptions (owner-visible)

Companies with no figures (`reference_companies.csv` `exception`):

| Companies | Why |
|---|---|
| GE, IBM, Wells Fargo, Citigroup, U.S. Bancorp, Progressive | the 10-K's statements are in its annual report exhibit (EX-13) or another document; only the primary document is stored |
| TSMC, Birkenstock, Rectitude (20-F); Canadian Natural, TELUS (40-F) | no 20-F or 40-F is stored (the crawl stores 10-K, 10-Q and 8-K) and tests never call the SEC |

Rows where gold holds another figure (`differs`):

| Company | Line | Printed | Gold | Why |
|---|---|---|---|---|
| Coca-Cola | debt due within a year | 3,373 | 3,317 | its "Loans and notes payable" line is tagged `NotesAndLoansPayable`, which gold doesn't read, so only the commercial paper inside it (1,495) is added |
| NextEra | debt due within a year | 6,063 | 5,455 | its "Other short-term debt" (608) is tagged `OtherShortTermBorrowings`, which gold doesn't read |
| StoneX | diluted EPS (annual) | $5.89 | $2.62 | the FY2026 10-K states FY2025 after two 3-for-2 splits; annual EPS reads the latest 10-K, by design |
| Zions | total assets, liabilities | 88,990; 81,810 | 88,690; 81,510 | the Q3 2026 10-Q restated Dec 31, 2025; the latest filing wins, by design |
| FedEx | cash, current debt | 13,311; 1,676 | 13,060; 1,633 | the Q2 FY2027 10-Q restated May 31, 2026 (FedEx Freight's separation), by design |
| Bank of America, American Express | long-term debt | 317,816; 56,387 | none | a bank: no noncurrent debt tag by design (012, 039), as JPMorgan |

## Hand check

These 21 figures were hand-checked against the filings by the owner (Lucas Groves) on
2026-10-27, and all matched; their CSV rows have `verified_by` = "Lucas Groves, 2026-10-27".
Values are as printed (millions of dollars unless noted).

| # | Company | Statement | Line | Printed | Filing |
|---|---|---|---|---|---|
| 1 | NVIDIA | Income statement | Revenue | 215,938 | [nvda-20260125.htm](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm) |
| 2 | NVIDIA | Income statement | Net income per share, Diluted | $4.90 | [nvda-20260125.htm](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm) |
| 3 | NVIDIA | Balance sheet | Marketable securities | 51,951 | [nvda-20260125.htm](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm) |
| 4 | NVIDIA | Cash flows | Purchases related to property and equipment and intangible assets | (6,042) | [nvda-20260125.htm](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm) |
| 5 | Costco | Income statement | Total revenue | 303,154 | [cost-20260830.htm](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) |
| 6 | Costco | Income statement | Income before income taxes | 12,251 | [cost-20260830.htm](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) |
| 7 | Costco | Income statement | Shares used in calculation (000's), Diluted | 444,427 | [cost-20260830.htm](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) |
| 8 | Costco | Balance sheet | Current portion of long-term debt | 2,248 | [cost-20260830.htm](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) |
| 9 | Costco | Cash flows | Cash dividend payments | (2,458) | [cost-20260830.htm](https://www.sec.gov/Archives/edgar/data/909832/000090983226000093/cost-20260830.htm) |
| 10 | JPMorgan | Income statement | Total net revenue | 182,447 | [jpm-20251231.htm](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm) |
| 11 | JPMorgan | Income statement | Net income | 57,048 | [jpm-20251231.htm](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm) |
| 12 | JPMorgan | Balance sheet | Total stockholders' equity | 362,438 | [jpm-20251231.htm](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm) |
| 13 | JPMorgan | Cash flows | Cash and due from banks and deposits with banks at the end of the period | 343,338 | [jpm-20251231.htm](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm) |
| 14 | Exxon Mobil | Income statement | Total revenues and other income | 332,238 | [xom-20251231.htm](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm) |
| 15 | Exxon Mobil | Income statement | Net income (loss) attributable to ExxonMobil | 28,844 | [xom-20251231.htm](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm) |
| 16 | Exxon Mobil | Debt note (text) | Long-term debt maturing within one year | $6.2 billion | [xom-20251231.htm](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm) |
| 17 | Exxon Mobil | Cash flows | Additions to property, plant, and equipment | (28,358) | [xom-20251231.htm](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm) |
| 18 | Home Depot | Income statement | Net earnings | 14,156 | [hd-20260201.htm](https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm) |
| 19 | Home Depot | Balance sheet | Long-term debt, excluding current installments | 46,341 | [hd-20260201.htm](https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm) |
| 20 | Home Depot | Balance sheet | Common stock caption: outstanding shares at February 1, 2026 | 996 (millions) | [hd-20260201.htm](https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm) |
| 21 | Home Depot | Cash flows | Depreciation and amortization, excluding amortization of intangible assets | 3,514 | [hd-20260201.htm](https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm) |

The other 128 rows have an empty `verified_by`: machine-extracted and reviewed, not hand-checked.
