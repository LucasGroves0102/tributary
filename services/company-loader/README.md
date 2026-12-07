# company-loader

FR5, week 1. Batch job that builds company identity in `silver.companies`,
`silver.company_ciks` and `silver.company_aliases`. Run it daily; each run is idempotent.
Every later stage joins through these tables: [facts-fetcher](../facts-fetcher) and
[doc-fetcher](../doc-fetcher) read the tracked CIKs, gold rows are keyed by `company_id`, and
the [Query API](../query-api) resolves tickers with `silver.resolve_company` and searches companies with `silver.search_companies`.

Sources:
- `company_tickers.json`: every SEC-registered ticker, CIK and current name (one request)
- `data.sec.gov/submissions`: former names and industry, fetched for tracked companies only
  (the bulk load below covers every company; this keeps tracked ones current between loads)
- `src/company_loader/data/`: curated files the SEC doesn't publish
  - `tracked.csv`: companies whose financials and documents get fetched: the 20 demo
    companies plus TSLA (the demo watchlist trap) and LLY (in the adversarial ground truth).
    Every ticker must be in `tests/fixtures/company_tickers.json`
  - `successions.csv`: old CIK → new CIK (e.g. Google Inc. → Alphabet)
  - `re_registrations.csv`: a predecessor CIK linked to a successor that was already a company
    here, which keeps its id: a re-registration by 8-K12B or 8-K12G3 (Broadcom Inc. through
    Broadcom Ltd and Avago; Marvell) or a move without one (below). Each row has its evidence:
    the successor's own figures for periods before the move equal the predecessor's, or (before
    XBRL) the same name plus address or phone, and the predecessor's 10-K/10-Q/20-F/40-F stop at
    the move. Candidates the rules refused (mergers, predecessors still reporting, two
    candidates, figures that disagree) are in `re_registrations_uncertain.csv` beside this README,
    for the owner;
    `re_registrations_review.md` is the 2026-11-17 review of its 25 worth a look (9 linked).
    ContextLogic Inc. (Wish) to ContextLogic Holdings was linked on 2026-12-03 (8-K12G3, 26 of
    30 shared facts equal); the search had missed it. A predecessor that moved without an 8-K12
    (coverage's `predecessor` gap, 213: Texas Pacific Land Trust, STERIS Ltd, Alkermes Inc.,
    savings banks' second-step conversions) is linked on its figures alone: its evidence starts
    "no 8-K12; " and then the figures clause, at 213's bar (75% of the periods both give, at least
    four; `test_build` checks it). 24 such rows (23 companies, STERIS a chain of two) were added on
    2026-12-07, each re-measured on hermes; Inhibrx Biosciences (a spin-off whose history includes
    the business sold) and JBS N.V. (its predecessor reported in another currency) stay out as
    doubtful. A successor issuer with no report of its own yet (coverage's `successor`, 201: BIP,
    VRSA, CDLR, WQEY, CBAT and GORO on 2026-12-07) has no figures to compare, so no row until it
    reports
  - `ticker_history.csv`: retired tickers (e.g. FB)

`company_id` is the first CIK in a company's lineage, so it never changes when a successor
appears; a re-registration link keeps the successor's id instead (its users, grants and saved work
hold it). A load that links a CIK to a company marks the company's gold and its history (`known`)
as built at the epoch (`ops.rebuild_soon`, migrations 076 and 086): the hourly catch-up rebuilds
it first, with the linked CIK's companyfacts. Until then the company keeps its old gold, and the
nightly coverage, which no longer counts the linked CIK as a predecessor, reads the missing years
as `history_short` cause `companyfacts_gold` (which looks like a gold rule's gap) where its
late-start test fires, else as no gap (15 of the 23 linked on 2026-12-07 the first way). A
paused kind in `ops.catchup` rebuilds nothing: while `gold` is paused,
rebuild the relinked companies by hand right after the load, with the suspended
`financials-rebuild` CronJob's command given `--ciks` (the linked CIKs and the companies' own:
the catch-up's gold step, re-projection, silver and gold), then `ops.refresh_coverage()`. Their
history (`gold.rebuild_known`, five companies a transaction) can wait for the catch-up. A link
also puts the linked CIK's filings within the doc crawl's window into its plan (the plan reads
`silver.filings`, which joins through `silver.company_ciks`).

The rows came from a read-only search of the stored submissions and facts
([db/research/re_registration_search.sql](../../db/research/re_registration_search.sql): every
8-K12B and 8-K12G3, candidates by name, address or phone, their filings and figures; its header has
the rules); the uncertain file's `for_the_owner` column marks the 25 worth a look. The nightly
coverage sweep lists a new unlinked re-registration (`make coverage KIND=re_registration`). Tickers from `company_tickers.json` are tracked over time: when one disappears its
row gets a `valid_to` instead of being deleted.

Look up a company: `SELECT * FROM silver.resolve_company('FB');`

```bash
make companies   # docker-compose job
```

On k3s it runs nightly as the `companies` CronJob (03:00 New York). Each load records its run and
counts in `ops.company_loads` (one transaction with the load), which `ops.pipeline_outputs` checks
(db migration 171, alert `PipelineOutputStale` after 30 hours): a quiet night changes no company,
so nothing else says it ran.

Config (env): `SEC_USER_AGENT`, `DATABASE_URL` (both required), `LOG_LEVEL`.
SEC requests share one rate limit with every other service (`libs/sec`): `SEC_CALLER_CLASS`
(`batch` for both jobs) and `SEC_LIMITER_DATABASE_URL` (default `DATABASE_URL`).

## Bulk submissions: `company-loader-submissions`

Loads the SEC's nightly `submissions.zip` (~1.6 GB, one JSON per CIK plus
`CIK..-submissions-NNN.json` pages for long histories) for every filer:

- `bronze.submissions`: each CIK's metadata (the JSON without its filing arrays) and content hash
- `bronze.submission_filings`: every filing per (accession, CIK): form, filing date, acceptance
  time, period of report, primary document, and an 8-K's item numbers (`items`, "2.02,9.01"),
  which the Query API's earnings and events read through `silver.company_8ks` (migration 045)
- `silver.companies` metadata for known companies: SIC and industry, tickers, exchanges, fiscal
  year end (MMDD), state of incorporation, filer categories; former names as aliases
  (`silver.refresh_company_metadata`). The fiscal year end is the latest annual report's (10-K,
  10-KT, 20-F, 40-F) period end where the SEC's `fiscalYearEnd` is more than 7 days from it or
  missing (`silver.fiscal_year_end_of`, migration 175: CACI's "1231" against its June 10-Ks); one
  filed within 14 days of its period end is a shell company report and doesn't count.
  Tickers and exchanges are the submissions' that the SEC's daily company_tickers.json still lists,
  each with its paired exchange, plus open tickers the submissions lack (`silver.trading_tickers`,
  migration 197): a company that delisted and stopped filing has none, so coverage's listed
  universe leaves it out (Kenvue, after its 25-NSE and 15-12G)
- `silver.filings`: the live filings.raw sink (`bronze.filings`) plus the bulk history, one row
  per (accession, CIK), `source` = feed / daily-index / seed / submissions

History is never published to `filings.raw`, so doc-fetcher and the ops freshness views only see
live filings. The SEC's `acceptanceDateTime` is UTC, as labelled (checked 2026-12-02 against the
live feed's own times); `accepted_at` stores it and `accepted_utc` marks the row. Rows loaded
before 2026-12-02 are unmarked and 4-5 hours early (the loader used to shift the value by the
Eastern offset): `silver.filings` reads them corrected (migration 170), and
`bronze.correct_acceptance_times` rewrites them (db README, "Acceptance times").

Each run downloads the zip through `libs/sec` to `--download-dir` (default `/tmp`;
If-Modified-Since the last finished load, sent in UTC; a 304 ends the run), then loads at most `--max-ciks`
CIKs whose content changed (default 500), 100 CIKs per
transaction, with `bronze.submissions_loads` recording progress per zip snapshot. A rerun skips
what earlier runs loaded, so the first load is many short runs and a crash loses one batch.
`--rounds N --pause-seconds S` repeats the load up to N times from one download, pausing S
seconds between rounds and stopping early once the zip is fully loaded.
Memory stays bounded: the zip is read entry by entry (`bulkzip.py`; `zipfile` would hold ~780 MB
of directory entries).

```bash
set -a; . ./.env; set +a
.venv/bin/company-loader-submissions --zip /path/to/submissions.zip --max-ciks 500
```

Config (env): `DATABASE_URL`, `SEC_USER_AGENT` (unless `--zip`), `SUBMISSIONS_DBNAME` (load
another database on the same server; same as `--dbname`).

On k3s this is the `submissions` CronJob, nightly at 05:30 New York (`--max-ciks 20000 --rounds
60`, no pause; a night with an unchanged zip ends at the 304). Start an extra run with
`kubectl -n tributary create job --from=cronjob/submissions submissions-1`.

Sectors aren't loaded: the screener's 12 sectors and 88 industries are Tributary's own fixed
grouping of the SIC code this load stores (`silver.sic_sectors`, migration 046), and the fiscal
year end month people see is read from `fiscal_year_end` by `silver.fiscal_year_end_month` (042).

## Tests

`pytest services/company-loader`: identity building against trimmed real SEC responses in
`tests/fixtures/` and the real curated files; zip reading and submissions parsing. `test_db.py`
and `test_bulk_db.py` need `TEST_DATABASE_URL`.
