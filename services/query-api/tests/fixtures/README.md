# Query API test fixtures

- `tiingo_daily_meta_spy.json`, `tiingo_daily_prices_nvda.json`: Tiingo end-of-day responses
  (`/tiingo/daily/<ticker>` and `/tiingo/daily/<ticker>/prices`) in the field shape Tiingo
  documents (https://www.tiingo.com/documentation/end-of-day). They are not recorded from the
  live API (there is no key in this repository) and the prices are illustrative. Before launch,
  replace them with responses recorded once with a real key (the responses carry no key).
- `releases/*.txt`: the parsed text (the parser's `html_to_text`, as `gold.filing_sections` serves
  it) of five real 8-K Item 2.02 press releases (EX-99.1), read from production through the Query
  API's sections route on 2026-11-08: Vertiv 2026-10-28 (0001628280-26-067707), Deckers
  2026-10-22 (0000910521-26-000028), NVIDIA 2026-08-26 (0001045810-26-000073), Funko 2026-11-05
  (0001704711-26-000051), PulteGroup 2026-10-22 (0000822416-26-000041). Public SEC filings;
  `test_releases.py` and `test_events_api.py` read them. Coca-Cola 2026-10-27
  (0001628280-26-067403) was added on 2026-11-15 from the EX-99.1 HTML stored on hermes, parsed by
  python-7. `releases/*.tables.json.gz` (Vertiv, NVIDIA, Coca-Cola): those releases' tables as the
  parser v7 stores them (`silver.filing_tables` rows: table_no, char_start, char_end, rows), from the
  same stored HTML; their text equals the `.txt` beside them. `test_release_tables.py` reads them.
- `announcements/*.json`: thirteen real 8-Ks with Item 7.01 or 8.01 (Vertiv, United Therapeutics,
  Blackstone, Las Vegas Sands, TKO, BWX Technologies, National Fuel Gas), read from production
  through the Query API's filings and sections routes on 2026-11-09: their items and the first
  1,200 characters (events.HEAD_CHARS) of each 7.01, 8.01 and EX-99 section, which is what
  `announcements.read` gets. The file name says what each announces; `test_announcements.py` and
  `test_events_api.py` read them.
- `changes/*.json.gz`: compared sections as the `/changes` route reads them: Deckers' 10-Q
  of 2026-10-29 (0001628280-26-068116) MD&A against its year-ago and prior 10-Q, Vertiv's 10-Q of
  2026-10-28 (0001628280-26-067893) MD&A against the prior 10-Q and Risk Factors against a year
  ago. Both section texts from production's sections route (2026-11-09) and `stored`, the rows
  `gold.section_changes` holds for them (the parser's diff-1 over those texts; their counts equal
  production's). gzip because the texts are 26-42 KB each; `test_changes.py` reads them.
  `bkng-2026-11-03-mdna-year-ago`: Booking's Q3 2026 10-Q MD&A against Q3 2025's, the same way
  from hermes on 2026-11-18, with both periods of report (Morgan 17's comparatives).
  `krgi-2026-07-14-risk-factors-prior`: King Resources Global's hard-wrapped 10-K risk factors
  (0001683168-26-005522) against its 2025 10-K, from hermes on 2026-12-03 (rule 3g).
- `model/`: the model route's inputs and the cases it is held to. `{nvda,deck,vrt}.json`:
  NVIDIA's, Deckers' and Vertiv's Query API answers and `gold.latest_reading` rows from
  production on 2026-11-09, in `Store.model_inputs`' shape. `b2-b7-cases.json`: the history
  statistics, flags, scenario choices and run-rate defaults the web app and agent-api were held to
  before the maths moved here (generated from agent-api's `model_stats.py`). `make_web_fixtures.py`
  regenerates the web app's model-run fixtures (`services/web/src/models/fixtures`) from this route;
  never hand-edit those. `test_model_maths.py` and `test_model_api.py` read them.
- `text_kpis/*.txt`: trimmed sections of production 10-Ks, 10-Qs and EX-99.1 releases (Boeing,
  Caterpillar, Emerson, Eaton, Lockheed Martin, Northrop Grumman, Vertiv), one per backlog or
  orders rule; the file name is the company, form, filing date and section. `test_text_kpis.py`
  reads them.
- `per_share/heico.json`: `Store.per_share_inputs`' quarters (`gold.financials`) and findings
  (`ops.quality_findings`) for HEICO on hermes, 2026-12-04, with no annual or original rows (read
  only): seven 5-for-4 splits, the June 2018 one dated by a 10-Q (2018-05-31) that restates none of
  the figures it explains. `test_per_share.py` reads it through the route.
- `sic_codes.csv`: the 399 SIC codes the SEC assigns and their titles (2026-11-09);
  `test_sectors.py` checks every one falls in exactly one range of migration 046.
- `per_share/{xom,snex}.json`: `Store.per_share_inputs` for Exxon Mobil and StoneX on hermes,
  2026-12-03 (read-only: `gold.annual_per_share`'s body run as written, without its RLS line;
  quarters from `gold.financials`, findings from `ops.quality_findings`). Exxon tags no diluted
  share count since 2014 (diluted EPS equals basic); StoneX made four 3-for-2 splits from 2024 to
  2026. `test_per_share.py` reads them, and `test_notes_api.py` StoneX's findings.
- `splits/restatements.json`: production's share-count and EPS restatement findings
  (`ops.quality_findings`, 2026-12-03, detail trimmed to what the split rule reads) for AMETEK (two
  3-for-2s, December 2010 and June 2012), California Resources (1-for-10, May 2016, beside a unit
  change) and Four Corners (a restatement that looks like a 4-for-5); added 2026-12-03 from the same
  table and day: Sunshine Biopharma (1-for-100 of 2024, then a 1-for-10 and a 1-for-20 both inside
  its Q3 2025 restatement), Future FinTech (a 1-for-10 and three 1-for-4s, 2025-2026, its 8-Ks),
  Avalo (1-for-240, December 2023), Workhorse (a 1-for-20 and an unlisted 1-for-12.5 restating
  counts x1/250: no 1-for-250) and Autoscope (counts x0.001 and back x1,000, no EPS: no split);
  then Bio-Path (1-for-10 of February 2018 dated by its May 10-Q, 1-for-20 of January 2019),
  Oragenics (1-for-60 of 2023, counts at 1/58.14 and 1/59.88), Silexion (1-for-9, 1-for-15,
  1-for-10, 1-for-24 and a 3.98 merger exchange ratio, its 8-Ks), HeartSciences (counts at 1/100
  and 1/98.04, 2024) and Kalaris (counts at 1/87.7, 1/87 and 1/85.5, 2025).
  `test_notes_api.py` reads it.
- `per_share/sunshine.json`: Sunshine Biopharma's per-share inputs on hermes, 2026-12-03, made as
  `xom`/`snex` were; `test_per_share.py` checks its 2026 quarters land on one share basis.
