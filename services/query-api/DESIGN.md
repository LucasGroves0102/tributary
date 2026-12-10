# query-api: design notes

The [README](README.md) is the entry point: what the API is, how to run it, every route. This file
holds the rest: each feature's full rules, the reasons behind them and what was measured. Sections
carry the README's headings, so a README section's "Design notes" link lands on its match here.

## Contents

- [Route details](#route-details)
- [Formulas](#formulas)
- [Public metadata vs permissioned data](#public-metadata-vs-permissioned-data)
- [Screener](#screener)
- [Per-share figures on one share basis](#per-share-figures-on-one-share-basis)
- [Spreadsheets](#spreadsheets)
- [Filing recap](#filing-recap)
- [Peers](#peers)
- [Workspaces (saved work)](#workspaces-saved-work)
- [Theses and models](#theses-and-models)
- [Models: one copy of the maths](#models-one-copy-of-the-maths)
- [Reports](#reports)
- [Thesis checks](#thesis-checks)
- [Customizable views](#customizable-views)
- [Status page](#status-page)
- [Demo sandboxes](#demo-sandboxes)
- [GitHub sign-in](#github-sign-in)
- [Password accounts](#password-accounts)
- [API keys](#api-keys)
- [Connect your data](#connect-your-data)
- [Your data](#your-data)
- [Tests](#tests)
- [Filing alerts](#filing-alerts)
- [Saved screens that alert](#saved-screens-that-alert)
- [Statement callouts](#statement-callouts)
- [Reported vs standardised](#reported-vs-standardised)
- [Data notes](#data-notes)
- [Earnings and events](#earnings-and-events)
- [What changed](#what-changed)
- [Insider filings](#insider-filings)
- [Backlog and orders from the text](#backlog-and-orders-from-the-text)
- [Search](#search)

## Route details

Every route's full description (the README's table keeps each one short).

| Route | Needs | Returns |
|---|---|---|
| `GET /health` | | `{"status": "ok"}` |
| `GET /v1/status` | | pipeline freshness for outside uptime checks: `last_accepted_at` (EDGAR acceptance of the newest filing) and `last_ingested_at`, from `ops.feed_status()` (migration 026); no filing or company |
| `GET /v1/status/data` | | the public status page: freshness, ingest latency, completeness against EDGAR, coverage counts, data-quality totals and the last recorded suite runs; aggregate counts and timestamps only, cached 60 s ([Status page](#status-page)) |
| `GET /v1/demo/users` | `DEMO_USERS` set | demo accounts (404 when disabled) |
| `POST /v1/demo/token` | `DEMO_USERS` set | an 8-hour token for a demo account (never a sandbox user) |
| `GET /v1/demo/sandbox` | `DEMO_SANDBOX_ENABLED` | what "Try the demo" creates: lifetime, plan, tickers, whether every company is open (`catalog_public`), assistant allowance ([Demo sandboxes](#demo-sandboxes)) |
| `POST /v1/demo/sandbox` | `DEMO_SANDBOX_ENABLED` | 201: a new temporary user and its token (expires with the sandbox); 429 when the per-IP or live-sandbox cap is hit. Takes no input |
| `GET /v1/demo/agent-quota` | token | agent-api only (nginx hides it): what POST would still allow today, taking nothing: `{"capped": true, "per_day": n, "left_today": n}`, or `{"capped": false}` for users not limited here |
| `POST /v1/demo/agent-quota` | token | agent-api only (nginx hides it): takes one assistant question (or `{"questions": n}`, 1-5, all or none: a report counts as 3) from a sandbox's or GitHub account's daily caps, or from a password account's own daily cap; 429 with the message to show; `{"demo": false}` for other users |
| `POST /v1/demo/agent-quota/refund` | token | agent-api only (nginx hides it): gives back `{"questions": n}` (1-5) taken for a run agent-api gives back (a model error before any output, a thesis check cut off at max_tokens; at most twice a day per user: agent README, Limits), at most what the caller used today (UTC) and never below zero (a run that started before midnight comes off today's count: usage moves a day, no question is gained); `{"demo": true, "refunded": n}`, or `{"demo": false}` for users not capped here |
| `GET /v1/auth/providers` | | `{"github": true\|false, "password": true\|false}`: which sign-in buttons the web app shows |
| `POST /v1/auth/password` | `APP_DATABASE_URL` | `{"username", "password"}` → `{"token", "expires_in"}` (a 7-day JWT) for an owner-created account; 401 with one body for every refusal, 429 per client address, 422 never echoes the input ([Password accounts](#password-accounts)) |
| `GET /v1/auth/github/start` | `GITHUB_CLIENT_ID` + `GITHUB_CLIENT_SECRET` | 302 to GitHub's authorize page (no scopes) with a signed `state`, and the state's nonce in a short-lived cookie (404 when not configured; [GitHub sign-in](#github-sign-in)) |
| `GET /v1/auth/github/callback?code=&state=` | `GITHUB_CLIENT_ID` + `GITHUB_CLIENT_SECRET` | GitHub's redirect back: 302 to `/#/signed-in?token=…&expires_in=…` (a 7-day JWT, in the URL fragment), or `/#/signed-in?error=<code>` |
| `GET /v1/api-keys` | token (sign-in only, never a key) | the caller's API keys (name, first 8 characters, scopes, dates, today's requests and refusals; never a key or its hash), active ones and those revoked or expired in the last 30 days, plus `allowed` (false for a demo sandbox), `max_active`, `expiry_days`, `scopes` and `limits` ([API keys](#api-keys)) |
| `POST /v1/api-keys` | token (sign-in only; not a demo sandbox: 403), app DB | `{"name", "scopes": ["read"] or ["read", "write"], "expires_in_days": 30, 90 or 365}` → 201 `{"key", "api_key"}`: the key itself in this answer only (`Cache-Control: no-store`); 409 with 5 active keys |
| `DELETE /v1/api-keys/{key_id}` | token (sign-in only), app DB | revokes the caller's key at once (its next request is a 401); another user's, or one revoked already, is the same 404 |
| `GET /v1/openapi-keys.json` | | the OpenAPI of the routes an API key can use, generated from this app's own (`x-tributary-scope` read, write or public per operation, `x-tributary-limits`), for the web app's "Using the API" page and scripts |
| `GET /v1/me` | token | `catalog`: `{public, tiers, companies}`, whether every catalog company is readable to the caller and with which tiers (`companies`: how many); `companies`: with the catalog public, only what the caller reads beyond it (private grants), else every company the caller can read, with tiers; `sandbox` (expiry, plan, assistant allowance) for a demo sandbox user; `github` (login, plan, the demo's company ids, assistant allowance) for a GitHub sign-in; `account` (username, plan, `agent_questions_per_day`) for a password account; `api_key` (key id, name, prefix, scopes, expiry) only for a request made with an API key |
| `GET /v1/companies/search?q=&access=&limit=` | token | tickers, CIKs and any part of a name, best match first (`silver.search_companies`, migration 034; ties ordered by 044 and 066: a company with a SIC code before a fund or BDC without one): public identity + caller's access; `limit` 1-25, default 5; `access=financials`: only companies you can read, narrowed before the limit |
| `GET /v1/metrics` | | metric names served by `financials`: `silver.metrics` and `gold.derived_metrics`, read once |
| `GET /v1/companies/{id}/financials?metrics=&quarters=&view=&basis=&format=&readings=&callouts=` | financials | values + citation + freshness; `quarters` 1-120 (every quarter there is, the Statements tab's Max); `format=csv`: one row per value with its source filing; `callouts=true` (view quarter): quarters far outside their series ([Statement callouts](#statement-callouts)); `currency` (only when not USD: the company's reporting currency, every amount is in it, migration 056) and `cadence: "annual"` (only for a filer whose figures are fiscal years, a 20-F/40-F filer: gold never splits a year into quarters; `Store.cadence`, under RLS: gold has years and no quarter in the last 800 days AND the company's latest 10-K/10-Q/20-F/40-F in the filing index is a 20-F or 40-F, or with none indexed gold never had a quarter. Never from staleness: a US filer whose figures stopped, EIDP's at 2019 though it files 10-Qs, has no `cadence` and its figures read as old) |
| `GET /v1/companies/{id}/components?metric=&period_end=&view=` | financials | what one figure is made of: a derived figure's inputs, a TTM's quarters, a sum's parts, and the tags, values and filings behind each ([Reported vs standardised](#reported-vs-standardised)) |
| `GET /v1/companies/{id}/filings/{accession}/figures` | financials | what one filing itself says: its facts as gold reads them and the net debt, cash and investments and free cash flow computed from that filing alone; the thesis check's H2 guard reads it ([Reported vs standardised](#reported-vs-standardised)) |
| `GET /v1/companies/{id}/insiders?limit=&cursor=&before=` | filings | insider filings (Forms 3, 4, 5), newest first: owners and roles, each line's code (in words), shares, price, value and shares owned after, a per-filing summary ([Insider filings](#insider-filings)) |
| `GET /v1/companies/{id}/text-kpis?years=` | filings | backlog, orders and order growth as the filings state them in words (MD&A, the 10-K's Item 1, earnings releases), each value with the passages that state it; `years` 1-15, default 10 ([Backlog and orders from the text](#backlog-and-orders-from-the-text)) |
| `GET /v1/companies/{id}/segments?axis=&metric=&quarters=&view=&basis=&format=` | financials | values per segment member (business segment, geography, product/service, reconciliation), exact decimal strings, citation per value ([Segments](README.md#segments)) |
| `GET /v1/companies/{id}/filings?limit=&accession_no=` | filings | recent parsed filings (or one) and their section outline, no text |
| `GET /v1/companies/{id}/filing-index?form=&from=&to=&limit=&offset=` | token | every filing in the SEC index (public metadata), newest first; `sections` count only where the caller can read filings (OpenFGA check, then RLS) |
| `GET /v1/filing-index?company_id=&form=&from=&to=&limit=&offset=` | token | the same across up to 50 companies (default: the caller's readable companies) |
| `GET /v1/filings/latest?limit=` | token | newest parsed filings across the companies the caller can read filings for |
| `GET /v1/companies/{id}/sections/{key}?form=&accession_no=&limit=&max_chars=` | filings | section text + citation; `max_chars` default 8,000, up to 1,000,000 (the reader asks for the whole section) |
| `GET /v1/companies/{id}/filings/{accession}/changes?section=&basis=&kind=&view=&q=&numbers=` | filings | new / removed / rewritten Risk Factors and MD&A paragraphs vs the comparable earlier filing, word diffs, citations in both filings; with `view` read for materiality (noise hidden and counted, periods, figures, score and why; a 10-Q against a year ago by default; topic and new-figure filters) ([What changed](#what-changed)) |
| `GET /v1/search?q=&company=&form=&section=&from=&to=&limit=&offset=&sort=&window=` | filings (every company searched) | best passage per section, ranked or newest first, with snippet, citation and a total ([Search](#search)) |
| `GET /v1/companies/{id}/events` | filings | 8-K filings since the latest 10-Q/10-K period end, newest first: items (SEC title, kind), an excerpt of the 8-K's own words, the press release exhibit, `announced` (a completed deal or new financing read from a 7.01/8.01 announcement), and `stale`: figures at that period end an event after it may have changed ([Earnings and events](#earnings-and-events)) |
| `GET /v1/companies/{id}/earnings?quarters=&tables=` | filings | each quarter's earnings release (8-K Item 2.02), newest first, `quarters` 1-8 (default 4): the release, its headline, outlook passages and management's adjustments (reconciliation tables, dollar notes), each with offsets into the release; `tables=true`: outlook and reconciliation passages carry `parts`, the tables they quote as grids (parser v7); no beat or miss ([Earnings and events](#earnings-and-events)) |
| `GET /v1/companies/{id}/data-notes` | financials | data-quality and freshness notes: gaps, overlapping quarters, restatements, derived quarters, filings companyfacts doesn't carry yet, a fiscal year end change, each with its filings ([Data notes](#data-notes)) |
| `GET /v1/companies/{id}/annual-per-share?years=` | financials | EPS and weighted shares per fiscal year as gold believes them (`gold.best_facts`' annual rows, migration 256; 036 picked its own; `years` 1-30, default 10) |
| `GET /v1/companies/{id}/per-share?view=&basis=&shares=&quarters=` | financials | EPS and weighted shares on one share basis by quarter, TTM or fiscal year: split-adjusted by default (`shares=as_filed` for each filing's figure), fiscal Q4 and TTM derived and labelled ([Per-share figures](#per-share-figures-on-one-share-basis)) |
| `GET /v1/data-notes?limit=&company_id=` | financials (every company covered) | the newest notes across the caller's companies, or the named ones of them (at most 50), without derived-quarters or fiscal-year notes ([Data notes](#data-notes)) |
| `POST /v1/formulas/validate` | token | AST, unit and inputs, or errors with positions |
| `POST /v1/formulas/evaluate` | financials, every company in the formula | series; each point cites every input's filing |
| `GET /v1/screener?columns=&where=&...&format=` | token | companies with a figure in these columns: public metadata + latest values where permitted, each with how to read it ([Screener](#screener)) |
| `GET /v1/screener/columns` | | column keys, filer categories, size bands |
| `GET /v1/watchlist?columns=&sort=&format=` | token, app DB | the caller's watchlist: metadata, last report, next expected filing, values where permitted |
| `PUT` / `DELETE /v1/watchlist/{id}` | token, app DB | add / remove a company (grants nothing) |
| `GET /v1/calendar/expected-filings?days=&scope=&format=` | token | expected 10-Q/10-K filings in the next N days (watchlist or readable companies) |
| `GET /v1/companies/{id}/expected-filings?periods=` | token | estimated next 10-Q/10-K dates with their basis |
| `GET /v1/filings/{accession}/recap?metrics=` | financials (flags: filings) | metrics vs prior quarter and year-ago, cited; one-time-item flags |
| `GET /v1/companies/{id}/peers?limit=&columns=&access=` | financials | suggested peers by business (10-K Item 1 similarity, competitors named, SIC division and size), each with why; a bank's peers on bank columns; values where permitted ([Peers](#peers)) |
| `GET /v1/companies/{id}/peers/check/{candidate}` | financials on `{id}` | can `candidate` join these comps, and if not why: a foreign filer (20-F/40-F), no XBRL figures yet, no annual report ([Peers](#peers)) |
| `GET /v1/sectors` | token | the open sector and industry grouping over SIC codes (migration 046), each industry's SIC ranges and company count |
| `GET /v1/connections` | token | providers offered and the caller's market-data connections (provider, `…last4`, dates; never the key); both empty without `DATA_CONNECTIONS_KEY` ([Connect your data](#connect-your-data)) |
| `PUT /v1/connections/{provider}` | `DATA_CONNECTIONS_KEY`, token | `{"api_key": "…"}`: validated with one provider call, stored encrypted |
| `DELETE /v1/connections/{provider}` | `DATA_CONNECTIONS_KEY`, token | deletes the key and every price fetched with it |
| `GET /v1/companies/{id}/prices?from=&to=` | `DATA_CONNECTIONS_KEY`, financials, the caller's own connection | the caller's end-of-day closes (exact decimals), refreshed at most once per US Eastern day |
| `GET /v1/companies/{id}/valuation` | `DATA_CONNECTIONS_KEY`, financials, the caller's own connection | market cap, P/E, P/S, EV/EBIT from the caller's latest close and the latest gold figures, each with its date and citation |
| `GET /v1/alerts/unread` | token, app DB | the bell: unread filing alerts, the newest one's time, the alerts job's last look for the caller ([Filing alerts](#filing-alerts)) |
| `GET /v1/alerts/notifications?company_id=&limit=` | token, app DB (figures: financials now) | the caller's alerts, newest filing first: form, dates, an 8-K's items, a 10-K/10-Q's key figures and red-line results (stripped for a company the caller can no longer read), the filer's EDGAR link |
| `POST /v1/alerts/notifications/read` | token, app DB | `{"ids": [...]}`, `{"company_id": ...}` or `{"all": true}`: marks the caller's own read |
| `GET /v1/alerts/settings` | token, app DB | followed companies (watchlist, analysis projects) with the forms alerted, webhooks (URL masked, never the secret), whether email is on, the last check |
| `PUT /v1/alerts/settings/{id}` | token, app DB | `{"forms": ["10-K", "10-Q", "8-K"], "other_8ks": false}` (any subset; `[]` = none; `other_8ks`: 8-Ks under 7.01/8.01 alone alert too, absent = unchanged) for one company |
| `GET /v1/alerts/red-lines?company_id=&evaluate=` | token, app DB (`evaluate`: financials on the company) | the caller's red lines; with `evaluate=true` each on the company's latest figures |
| `POST /v1/alerts/red-lines` | token, app DB | `{company_id, label, formula, view, op, threshold}`: a formula-language rule (no ticker, printable ASCII, no control characters in the label), checked like a chart formula; at most 10 per company and 200 per user |
| `DELETE /v1/alerts/red-lines/{rule}` | token, app DB | the caller's own; another's is the same 404 as none |
| `GET /v1/alerts/webhooks` | token, app DB | the caller's webhooks: masked URL, format, on/off, last delivery |
| `POST /v1/alerts/webhooks` | token (not a demo sandbox: 403), app DB | `{"url", "format"?}` parsed by hand (a 422 never echoes the URL): https to a public address only (checked after DNS; 20 attempts an hour); stored with its scheme and host in lower case; answers the signing secret once; at most 3 |
| `PATCH /v1/alerts/webhooks/{id}` | token, app DB | `{"enabled": bool}` |
| `POST /v1/alerts/webhooks/{id}/rotate` | token, app DB | a new signing secret, shown once |
| `DELETE /v1/alerts/webhooks/{id}` | token, app DB | the webhook and its delivery log |
| `POST /v1/alerts/webhooks/{id}/test` | token, app DB | sends a signed test event to the caller's own webhook now (5 an hour), through the same checks; the result goes in the log |
| `GET /v1/alerts/deliveries?webhook_id=&limit=` | token, app DB | the caller's delivery log: status, attempts, last HTTP status, a short error code, next try |

Saved work (workspaces, items, versions, reports, recent), views, model runs and thesis checks
have their own sections below.

`{id}` is the canonical 10-digit `company_id`. Prometheus metrics are on `/metrics` (including
`tributary_permission_checks_total{tier,result}`); the web proxy blocks it and `/docs` from the
public. OpenAPI docs at `http://localhost:8000/docs`.

## Formulas

Chart layers can be formulas (`formula/`; the grammar is in `grammar.py`'s docstring):
`net_income / revenue`, `revenue / revenue[-4q] - 1`, `KO.revenue / PEP.revenue`,
`ttm(revenue)`, `abs(free_cash_flow)`. Both routes take
`{"formula", "default_company", "basis", "view", "from", "to"}`; `default_company` is the
company_id of metrics written without a ticker.

- **Grammar** (`grammar.py`): numbers, metric names (every base and derived metric),
  `TICKER.metric`, lags `[-Nq]` / `[-Ny]` on any non-constant term, `ttm()`, `abs()`, `+ - * /`,
  unary minus, parentheses. A recursive-descent parser builds an AST; nothing is evaluated.
  Limits: 500 characters, 24 levels of nesting, 100 nodes, 40 quarters of lag, 5 companies,
  20 distinct input series.
- **Checks** (`check.py`): unknown metrics (every one at once, each with "did you mean" when
  there's a close name; `GET /v1/metrics` lists them), metrics without values in the requested
  view (`ttm(eps_diluted)`), a division by a constant that is zero (`revenue / 0`), and units: +
  and - need the same unit (a constant takes the other side's), * and / combine them (USD /
  shares = USD/shares, USD / USD = ratio).
- **Display** (rules in `check.py`'s docstring): a dimensionless result isn't necessarily a
  percent, so both routes also say `display`: `percent` (`net_income / revenue`,
  `revenue / revenue[-4q] - 1`), `multiple` (`NVDA.revenue / MSFT.revenue`, `debt_to_equity`) or
  `number` (`receivables / revenue * 365`, days); `null` when the result has a unit. Values don't
  change, only how a chart reads them. A saved chart layer's `display` overrides it.
- **Tickers** resolve through `silver.resolve_company` (best ticker match). A ticker that
  matches nothing and one the caller can't read give the same error
  ("KO isn't one of your companies"); suggestions come only from the caller's own companies.
- **SQL** (`compile.py`): one parameterized query over `gold.financials`; the SQL text holds
  no user input. Each input row gets a period key: with one company and basis `fiscal`, its
  fiscal quarter; otherwise (basis `calendar`, or several companies) the calendar quarter of
  migration 014's rule, using `calendar_primary` rows. A lag of n moves an input's rows n keys
  later. A point exists where the expression is not NULL: a missing input or a division by zero
  in the data is a gap. `view` picks quarter or TTM inputs; `ttm(...)` forces TTM inside it. The rows are
  also filtered on the input companies' ids as a bound array: `gold.financials` is a UNION
  view, and a company filter that arrives only through a join can't reach its indexes.
- **n/m** (F7a): each input row carries migration 035's `gold.not_meaningful` reason, the tables'
  rule, and a point built from one says `not_meaningful` (the reason; with several inputs, which
  one: "PEP.operating_margin: ..."). `value` stays the exact figure, so an older web app draws what
  it drew; the web app leaves the point as a gap and says why under the chart. The rule gets each
  input company's currency (057: `gold.amount_currency`), so a yen company's margin isn't n/m for a
  "$100K" base that is ¥100K.
- **Currency** (057): amounts are in each company's reporting currency (056), and each input row
  carries its `unit`. A series whose money isn't in dollars says so: `currency` ("CNY") beside the
  catalog's `unit` ("USD" = an amount, "USD/shares" = per share), and per input; a dollar series'
  JSON is as before (no `currency`). Inputs in two currencies (SAP's euros and NVIDIA's dollars,
  added or divided) are refused, 422 code `currency`: Tributary converts none. One company's own
  ratio has no currency and is drawn as before.
- **Errors**: `{"code", "message", "pos", "length", "hint"}`. `validate` returns them with
  200 and `valid: false`; `evaluate` returns 422 (formula, or `currency` when its data mixes
  currencies) or 403 (company) with `{"detail": {"errors": [...]}}`.

`evaluate` checks `can_read_financials` for every company the formula references before the
query, which runs through `Store` under RLS like every other route. Each point has `period`
(`FY2026 Q1` or `CY2025 Q4`), `period_key`, `period_end` (the latest of its unlagged inputs),
`value`, `source_accessions`, and per input its period, value, citation and freshness.

## Public metadata vs permissioned data

Company identity and metadata (`silver.companies`: name, tickers, SIC, exchange, fiscal year
end, state, filer category), the SEC filing index (`silver.filings`: accession, form, dates,
period of report) and what is derived only from them (expected filing dates, peer candidates,
"has financials" via `gold.financials_coverage`) are public: any signed-in caller gets them, still
through `Store`. Financial values need `financials` on that company and section text `filings`,
checked in OpenFGA and again by RLS. Routes that list many companies (screener, watchlist,
peers) take the caller's readable companies from OpenFGA (`readable()`), read values only for
those (in SQL, and RLS filters again) and null any value of other companies before responding.
SQL for these routes is in `db/migrations/017_ui_data.sql` and `032_open_access_speed.sql`.

`readable()` never asks OpenFGA to enumerate the catalog (ListObjects over ~6,000 companies is
capped at 1,000 by default, and slow). `FgaAuthorizer.access()` makes one Check
(`catalog:sec#reader`): closed → ListObjects `can_read_*` as before (two small lists); public →
the user's tiers (ListObjects `subscriber` on `tier`) and private grants (ListObjects `granted`,
which never includes the catalog). The catalog's company ids come from `authz.public_access`
(`Store.catalog_companies`, read under RLS) and are cached for 60 s in the process: every
user sees the same list. `require()` stays a single Check.

**The catalog's ids never go into SQL.** `readable()` keeps the whole answer in Python for layer
1's per-row checks, but a route narrows a query with `Readable.ids(tier)`: a short sorted list
while the catalog is closed (or not public at this tier), `None` when it is public at this tier,
and then the query takes no id list and RLS alone bounds the rows. The list would only repeat
`authz.public_access`, which RLS reads anyway. `tests/test_catalog_queries.py` fails if a
route passes a catalog-sized list. What changes per route when public:

| Route | With the catalog public | Why it has to differ |
|---|---|---|
| `/v1/screener`, `/v1/watchlist`, `/peers` | two stages: each company's reading per column for the sort and value filters (the screener's stored figures, 078: `gold.screen_company` and `gold.screen_reading`; `/peers` `gold.latest_reading`), the other columns only for the page | pivoting `gold.latest_financials` read and sorted 1.6M rows for a page of 50 |
| `/v1/filings/latest` | documents newest first, stop at `limit` with sections, then the same grouping | grouped every section under RLS, then `LIMIT` |
| `/v1/filing-index` (no `company_id`) | filing-date windows (3, 14, 90, 365 days, all time) on CIKs and `filed_on`, stopping at the first that fills the page: the same rows, because the query sorts newest first | `silver.filings` joined and de-duplicated 5M rows, then `LIMIT` |
| `/v1/search` (no `company`) | ranks the newest window that fills the page (30, 180, 730 days, all time): **`searched_from` in the response says how far back** | can't rank 276,000 passages ("supply chain") in 8 s; see Search |
| `/v1/data-notes` | findings under RLS; "behind" starts from recent filings without facts | gold grouped for every company |
| `/v1/calendar/expected-filings?scope=readable` (the home page) | `gold.expected_filings_recent`: the same estimates from the last 1,500 days of reports | read every 10-K/10-Q of all time; a company with long gaps can get fewer lag samples |

The formula routes' ticker suggestions on an unknown ticker still pass the list (an error path,
an index lookup on a small table).

Every `Store` session also sets `jit = off`: a LATERAL is charged the policy's hashed subplan on each
rescan, so these queries read few rows but cost millions on paper, and JIT spent 0.7-1.6 s compiling
them for nothing.

What a per-company LATERAL calls must inline into the query. A scalar SQL function whose body has
sub-selects never does, so it runs as a query of its own per row, and as `query_api` each run builds
the policy's subplan over the catalog's ids again: `gold.amount_currency` inside `gold.latest_reading`
made every margin and growth sort read 6,594 companies that way (10 s on a catalog-sized copy, 503 in
production) until migration 061 made the rule a set-returning function the planner inlines. The pool
also prepares a statement after its fifth run, and a screen's SQL is the same text whatever its
columns, so plans are often generic: a test on a parameter alone (`p_metric IN (...)`) only skips work
when it sits inside its own subquery (`LIMIT 1`), where it stays a one-time filter. Every screener
sort now answers in 0.17-0.40 s on that copy, custom or generic plan
(`test_the_screener_reads_a_bases_currency_in_its_own_plan` checks both plans).

## Screener

`GET /v1/screener`: every company with a figure in at least one of the requested columns
(`access=financials`: only companies you can read). A row of blanks isn't a result, so it isn't
counted; `q` and `issue` list a company whatever it has, and with the catalog closed a company you
can't read is listed anyway. `issue` (a data-quality check's name, the status page's rows) lists only
companies with a finding of it, read under RLS: one the caller can't read never matches, so it says
nothing about them. The JSON echoes `issue`, so a client can tell an older API that ignored it (and
listed everyone) from an answer. Columns are `<metric>_ttm` (trailing twelve months; balance-sheet metrics at the
quarter end) or `<metric>_q` (latest fiscal quarter) for every metric in the formula catalog,
each the latest value with its own `sources[key]` (`period_end`, `accession_no`, `form`,
`filed`). Filters: `sic` (4-digit, repeatable), `sic_prefix` (1-3 digits), `industry` (SIC
description contains), `q` (name contains or exact ticker), `exchange`,
`fiscal_year_end_month`, `sector` / `sector_industry` (repeatable, exact names from `/v1/sectors`;
given together they are a tree: an industry narrows its own sector, a sector none of whose
industries is given counts whole, an industry of another sector adds it; industry names are
unique, so a sector with an industry inside it reads as sector AND industry, as before),
`company_id` (repeatable, at most 21: only these companies, including
ones without gold financials, for a comps table or a tearsheet), `filer_category` (`large_accelerated`, `accelerated`,
`non_accelerated`), `revenue_band` / `assets_band` (`lt100m`, `100m-1b`, `1b-10b`, `10b-100b`,
`gte100b` on `revenue_ttm` / `total_assets_q`) and `where=<column>:<gt|gte|lt|lte>:<number>`
(ratios as fractions: `operating_margin_ttm:gte:0.2`). `fiscal_year_end_month` and the
`fiscal_year_end` sort read `silver.fiscal_year_end_month` (migration 042): a 52/53-week year ending
in a month's first week belongs to the month before (J&J's `0103` is December), while the row keeps
the SEC's MMDD. `sort` is a column key or `name`, `sic` (the
Industry column: by its name, not the code), `sector` (sector, then industry: the web app's grouping),
`fiscal_year_end`, `filer_category`, `state_of_incorporation`, `-` for descending; nulls last.
`limit` (500 as JSON, 5000 as CSV), `offset`, `format=json|csv`. JSON:
`{as_of, total, limit, offset, sort, columns: [{key, metric, span, unit, balance}], rows: [{company_id,
name, tickers, exchanges, sic, industry, fiscal_year_end, filer_category, filer_categories,
state_of_incorporation, access: [tiers], values: {key: value}, sources: {key: {...}},
readings: {key: {status, reason}}, latest_period, not_applicable: [metrics], sector, sector_industry,
co_registrants: [{company_id, name, accession_no, filed, filed_by}]}]}`. CSV adds a `notes`
column. `balance`: a point in time, so its `_ttm` column is the same number as its `_q` one.

**Sectors** (migration 046, `GET /v1/sectors`): Tributary's own grouping of the SEC's SIC codes into
12 sectors and 88 industries (not GICS or any licensed scheme), one row per SIC range in
`silver.sic_sectors`; the judgment calls (Alphabet's 7370 stays Technology, Walmart's 5331 is
Consumer Staples retail, UnitedHealth's 6324 Health Care, blank checks and commodity trusts "Funds &
Vehicles") are listed in the migration's header. Rows carry `sector` and `sector_industry` beside the
SIC `industry`, which stays the filing's own label. The screener looks the sector up for every company
only when a sector filter or the sector sort needs it, otherwise for the page's rows alone.

**Co-registrants** (#135, migration 047): some companies file one combined 10-K as separate
registrants, a parent and its subsidiary (PG&E Corp and Pacific Gas & Electric, Southern Co and
Georgia Power, Corteva and EIDP) or a REIT and its operating partnership. They are two companies
with their own figures, not a duplicate; `co_registrants` names the other one(s), from the 10-K
accessions filed under more than one company's CIKs in the last 400 days (`silver.co_registrants()`,
10 such filings on 2026-11-09). Read once an hour per process (~190 ms cold); a failure leaves the
list empty rather than failing the screener.

**A figure gold read or computed** (155): a row whose source tag starts `derived:` (the no-debt zero,
gross profit as revenue or net sales less cost) is `value_source: "derived"` in every answer
(`/financials` JSON and CSV, the recap, `/components`, whose `how` is `none` for the no-debt zero), set
once by `store.DERIVED_SHOWN` / `shapes.value_source_shown`; gold keeps its own value_source (the
point-in-time history reads it). So no reader seals one as a figure the filing states.

**A figure from the press release** (165): a foreign filer's quarter read from its 6-K results
release's table (gold's source tag `release:<section>/<table>/<row>/<column>`, read where no XBRL
figure covers the period) is `value_source: "reported"` (the release states it) and its citation
gains `release: {section, table, row, column}` (`shapes.release_cell`, counted from 0 like the stored
tables), on `/financials`, the recap (a 6-K's too: [Filing recap](#filing-recap)) and
`/components` (whose `how` is `release`); every other citation keeps exactly its keys. The web words
it "from the press release" with the table and row.

**How a value reads** (`readings`, migration 035, the only definition, used by the screener, watchlist
and peers): `not_meaningful` (with `reason`): a margin on under $100K of revenue, a gross or operating
margin over 100%, any margin over ±1,000%, growth of over 1,000% from under $10M or from a base under
$100K, growth over 400% (a year-earlier figure under a fifth of this one, migration 155), a lender's
gross margin (SIC 6111, 6141, 6153, 6159, 6162: `gold.not_meaningful_for`, 155), debt over 100 times
equity, debt or equity below zero, ROE or payout over ten times, a current ratio over 100x. `not_applicable` (with `reason`): a bank's gross and operating margin, FCF, FCF margin,
net debt, cash and investments, debt to equity and current ratio, whether or not a value exists. `old`: more than 300 days
before the company's `latest_period` (the newest of its revenue, net income and total assets, never a
future date). `behind`: more than 45. `stale` (migration 069, with `reason`): the company's latest
period itself is long past today, more than 270 days for a quarterly filer and 500 for an annual one (a
20-F, 40-F or 6-K reading, or no quarterly revenue or net income within 200 days of its latest period:
its next annual report isn't due yet before that); the figure is kept, dated, out of sorts and
medians. `not_computed` (069, with `reason`): no figure, or only an old one, because Tributary
computes none for this kind of company (`gold.not_computed`: 039's industries without a gross profit
line, Walmart's and Costco's membership fees, a telecom's network costs), only where the caller reads
the company's figures. `other_currency` (migration 056, with `reason` and `unit`): an
amount or per-share figure in a currency other than the dollar (a 20-F filer's euros: `unit` "EUR" or
"EUR/shares"); ratios have no currency and read as anyone's. Age comes first (207): an old amount in
another currency reads `old`, a stale company's `stale`, as a dollar figure's do, and every reading
gives the figure's `unit` so it is shown in its currency (Fresenius Medical Care's 2020 euros read
`other_currency`, undated, as its figure in December 2026). `values` keeps the exact figure in every
case, but all except `behind` sort after real values and never pass a `where` or a size band: sorting
by gross margin doesn't open on 209,828%, and a euro revenue is never ranked, filtered, banded or
averaged with dollars. `/financials?readings=true` adds the row's `not_meaningful` (debt/equity and
ROE on that period's negative equity first) and `not_meaningful_periods: [{metric, period_end,
reason}]`, the periods a requested metric has no row because of the company's equity there (gold has
no debt/equity or ROE on negative equity), taken from the company's own latest `quarters` equity
periods whatever metrics were asked (`debt_to_equity` alone still gets them), both by
`gold.not_meaningful` (`Store.equity_readings`, under RLS, after `require()`), and
`not_computed: {metric: reason}` (069, `Store.not_computed`, from the company's SIC); off
by default, so the agent's tool sees what it always did. The web app reads these instead of working
out equity itself.

Companies you can't read financials for are **listed with metadata only** (values and sources
null, `access` without `financials`), because identity is public and the screener is how you
find companies; but **they never match a value filter** (it can't be evaluated without reading
the value, and evaluating it would be an oracle), and a value sort puts them last. The SQL
(`screener.py`) holds no user input: column and sort keys come from fixed catalogs, every
value is a bind parameter.

## Point in time

Gold keeps a history of itself (db/DESIGN.md "086"): each version of a figure, from the day a filing
first stated it to the day a filing changed it, built by gold's own pipeline as of each filing date
(085: `p_as_of` on gold.usable_facts). The routes read it under RLS:

- One company (`/financials`, `/per-share`, formulas, callouts): `gold.company_financials_at`
  (SECURITY DEFINER, `authz.readable_companies` its only rule) returns gold.financials' rows as of
  the day from the history, or, while today's rules haven't built the company's history yet (a
  rules_version bump, a new company), from gold's pipeline replayed at read time: the same values,
  0.2-1 s, citing the latest filing to state a figure by then instead of the first.
- The screener: every company read live, `gold.latest_period` and `gold.latest_reading` with the
  day (each probe a one-time-filtered branch into the history's primary key; nothing stored is
  used), in a session whose `tributary.today` is the day, so stale is against it and the readings'
  rules are the same function (`gold.reading`). Equal to the company page's latest row
  (tests/golden/test_point_in_time.py).
- Per share: the 10-K figures filed by the day (`gold.annual_per_share` with `p_as_of`) and only the
  restatement findings whose restating filing was filed by then, so a split first restated later
  isn't applied (findings are today's check; their `restated_filed` dates them).
- Filings, sections, search: `filed <= day`.
- Restatements: `gold.restatements` lists consecutive versions whose value differs; the kind is
  decided in Python by the notes' one split rule (`notes._split_events` over the changes as
  restatement findings), then by whether the XBRL tag stayed the same. `originals=true` compares each
  row with its period's first version.

What isn't point in time: segments, data notes, coverage and the confidence mark (today's; the web
labels them, and an as-of screen's rows carry no confidence: the web asks for today's), and a
figure's citation for a company replayed at read time (above).

## Per-share figures on one share basis

`GET /v1/companies/{id}/per-share` (query_api/per_share.py, its docstring is the spec; Riley, test 6;
owner decisions 1 and 2, 2026-11-15) is the one per-share pipeline the Statements tab reads for
quarters, TTM and years. Gold and `/financials` keep every per-share figure as filed (the agent's tool
is unchanged); this route reads one company's gold quarters of EPS, weighted shares and net income,
the 10-K's per-share facts (036) and its restatement findings, under RLS after `require(financials)`.

- **Split-adjusted by default.** A stock split is what the data notes call one (restated shares at a
  clean ratio, EPS at its reciprocal, for one period; each split placed between the filings its
  restatements bracket, [stock_split](#data-notes)); it applies to every figure filed before its first
  restating filing. The findings compare quarters, so a 10-K counts too: a year whose weighted shares a
  later 10-K states at the splits' ratio to its first filing's (`originals`) puts that 10-K on the new
  basis when it is within 200 days before the findings' first (Morgan, test 11, finding 1: Walmart's
  FY2022 read $0.54 on 25.25B shares, its 3-for-1 applied twice; the FY2024 10-K of 2024-03-15 already
  says $1.62 on 8,415M; on hermes 57 of 1,071 splitting companies, 240 annual figures). Where the
  company restated a period itself, gold already holds that figure and only later splits apply. NVIDIA's FY2019 EPS $6.63 (filed before the 2021 4-for-1 and the 2024 10-for-1)
  reads $0.17; each row keeps `as_filed` and the `splits` applied. `shares=as_filed` gives the filings'
  own figures: each period as the FIRST periodic filing to state it stated it (`gold.per_share_originals`,
  140; Riley, test 10: gold holds the latest filing's figure, so NVIDIA's Jul 2023 quarter read $0.25, the
  Aug 2024 10-Q's split-recast comparative, beside $0.82 for Apr 2023; its own 10-Q says $2.48).
- **Models** read the years' EPS and diluted shares through this pipeline's annual view (model_api
  `split_adjusted_years`), so a split no longer mixes share bases in one history row.
- **Fiscal Q4, derived** (`derivation.method` `q4_eps`, `q4_shares`): Q4 shares = the year's weighted
  shares x its days less Q1-Q3's x theirs, over Q4's days; Q4 EPS = Q4 net income / Q4 shares, scaled
  by the year's EPS x shares / net income when preferred dividends make that more than 1% (beyond the
  filed EPS's rounding) from 1 (JPMorgan's Q4 2024: $4.79 against the reported $4.81). Kept only when
  the shares are within 25% of the year's and EPS within max($0.03, 15%) of the year less nine months,
  or, where Q1-Q3's and the year's share counts are more than 15% apart, of the year's EPS x shares
  less Q1-Q3's EPS x shares, over Q4's shares: EPS adds up only in money. CoreWeave's FY2025 (its IPO
  took the count from 249M in Q1 to 487M in Q2): -2.75 less Q1-Q3's -2.22 is -0.53 against a Q4 of
  -0.92, so it had no Q4 and no TTM EPS after 2025-09-30 until 2026-12-03 (on hermes, 2026-12-03: 168
  fiscal years since 2024 at 159 companies had no Q4 for this alone).
  A filer whose diluted EPS equals its basic EPS for the year and each of Q1-Q3 may tag no diluted
  share count (Exxon since 2014): its basic counts stand in for diluted EPS's Q4 (said in the
  derivation's note), and no diluted share count is made from them. Without it Exxon had no TTM
  diluted EPS after 2014-09-30 (2026-12-02; 93 companies had basic counts to use).
- **TTM, derived** (`ttm_eps`, `ttm_shares`): EPS = the four quarters' EPS added (the market
  convention), shares = their day-weighted average; four quarters in a row, 350-380 days.
- **Measuring units** (rule 6, migration 243): in a currency of `gold.measuring_units` (IAS 29:
  ARS since 2018-07-01, TRY since 2022-06-30; Store.per_share_inputs' `measuring_units`) each
  filing states its money in the currency's unit at its own period end. No Q4 EPS from the money
  of more than one filing, one of them filed on or after the day, nor the Q4 count derived and
  checked with it; no TTM EPS of four quarters from more than one filing; a TTM count needs its
  window's Q4 count. On hermes (2026-12-05) it changes nothing served: no such company has three
  quarterly EPS and a year in gold (tests read JPMorgan's recorded inputs as pesos).
- On hermes (2026-12-03) the split notes establish 1,766 splits at 1,156 companies (1,357 reverse;
  1,288 since 2019; 104 companies with two or more of one ratio, which the 550-day clusters before
  2026-12-02 read as one: 1,632 splits, StoneX's four as one). Scored on every pair of consecutive
  quarters' first-filed diluted share counts at the 1,163 companies with a split under either rule
  (33,745 pairs: the jump between two quarters' first filings should be the splits dated between
  them, within 12%; acquisitions and issuance miss too): 6,850 misfits against the old rule's
  6,940, better at 101 companies, worse at 26 by a pair or two (a split dated a filing off; HEICO's
  5-for-4s came more often than yearly).
- Since 2026-12-03 (ratios past 1-for-100 to 1-for-500, two splits in one window, one split a day:
  `notes.py`'s docstring) the same findings give 1,826 splits at 1,177 companies (1,418 reverse, 52
  past 1-for-100); 136 companies' splits changed. Companies with a split-shaped restatement (shares
  and EPS reciprocal) their splits don't explain: 328 to 279 (49 fixed, none new; Sunshine
  Biopharma's Q1-Q3 2026 EPS -2.5, -1.15, -5.2 now -50, -23, -5.2). Bio-Path's 1-for-20 (2019),
  Oragenics' 1-for-60 (2023, read 1-for-59) and Silexion's splits read as before or better (tests).
  Splits the findings never show apart still read as one past 1-for-100 (Nutex's 1-for-15 and
  1-for-10 of 2024 as a 1-for-150: its Q1 2023 EPS, last filed between them, 15-fold too small).

`/annual-per-share` stays (the 10-K's own figures; MCP's tools read it).

## Spreadsheets

`POST /v1/sheets/values` (query_api/sheets.py, its docstring is the spec; roadmap A, 2026-11-17)
feeds the Excel add-in and the Google Sheets script (web `public/addins`, README "Spreadsheet
add-ins"). A sheet asks for many single figures at once; the route answers each ask on its own so
one bad cell never fails the rest, and computes nothing new.

- **Access as the single routes.** Names resolve through `silver.resolve_company` (ticker or CIK:
  public identity). One `allowed(financials)` per distinct company, all before any read; then Store's
  own reads under RLS as the caller: `financials` (gold's rows, as of a day through
  `company_financials_at`), `per_share_inputs` + `per_share.compute` for EPS and weighted shares,
  `not_computed`, and `sheet_readings` (one query: `gold.latest_reading` per span and metric, and
  `gold.period_status` of given period ends). An unknown name and an unreadable company get the same
  answer, the single routes' 403 words, with no company id. OpenFGA down is a 503 for the request.
- **Readings, not thresholds.** Latest and TTM take `gold.latest_reading`'s status as is. FY and
  per-share figures (no SQL reading of their own) take its verdicts on the metric (not_applicable,
  not_computed, stale, old), the row's own n/m and `gold.period_status` of their period. A period
  asked for by name is a historical figure: n/m and n/a apply, stale and old don't, which is how a
  stale figure is read anyway. `value` is set only for current, behind and ok.
- **Currency.** An amount is a number only in the currency asked (`currency`, default USD); a
  latest amount asked in its own currency reads its age alone (`period_status`, model_inputs'
  precedent, so stale isn't said there). Never converted: a spreadsheet sums what it is given.
- **Periods.** FY2024 is gold's TTM row at fiscal Q4 (a balance: its Q4 row), as the Statements'
  annual view; per-share years are the 10-K's own figure, named by the fourth quarter ending within
  `MATCH_DAYS` of it. Labels read back as periods (FY2027 Q2, TTM CY2026 Q2, FY2026).
- **Cost.** One request counts once against a key's limits; at most 200 asks, 25 distinct (name,
  as_of) pairs (counted on the names sent: no oracle) and 40 periods a series. Per company and day:
  one `financials` call per span and basis (1 row per metric for latest, 120 for a named period),
  one readings query, per-share inputs only when asked.
- **Clients.** Excel batches cells for 50 ms into requests within those limits, one at a time, and
  keeps answers 10 minutes; Google Sheets sends a range's cells together (`fetchAll` for several
  requests) and caches six hours. Both send the key only in `Authorization`, to this site.
- Tests: `test_sheets.py` (fakes: access, readings, periods, per-share, as_of, limits),
  `test_sheets_db.py` (Postgres, catalog closed: two users, layer 2 alone and both layers),
  `test_catalog_queries.py` POSTS, web `src/addins/addins.test.ts` (both clients, the manifest).

## Filing recap

`GET /v1/filings/{accession}/recap` resolves the filing in the public index (unknown accession
→ the same 403 as a company you can't read), checks `financials`, then returns per metric and
span (`quarter`, `ttm`) the `current` value (period ending within 7 days of the period of
report), `prior_quarter` (80-120 days earlier) and `year_ago` (350-380 days), each with
citation and freshness, and `change` / `pct_change` (6 decimals; null for ratios, where
`change` is in ratio points). `shapes.percent_change` is the one rule for a percentage change (the
recap's and alerts'): none from a zero or negative base, nor into a negative figure, nor over 1,000% from
a dollar base under $10M (035's revenue growth bound: Pro-Dex's cash +35,533.3%, Riley 45), nor over
400% from any base (155: Kennametal's operating income +909.7%, Morgan 18), and the recap
says why in `pct_not_meaningful` (additive; JPMorgan's operating cash flow from -$25.28B to $33.16B
read "+231%" by |earlier|, analyst test 4). Values are as currently in gold, so a restated value
cites the restating filing. With `filings` access, `flags` lists one-time-item keyword matches
(impairment, restructuring, one-time/non-recurring, gain or loss on sale, write-down,
litigation settlement) in MD&A and EX-99 sections, each citing section and character offset;
without it `flags` is null. Flags are optional: they run under their own 2 s timeout, and if they
fail the recap still answers with `flags: null` and `flags_unavailable` saying why (the same field
explains a plan without `filings`).

A 6-K (165) recaps too: a foreign filer that reports its quarters only in 6-K results releases has
them in gold, read from the release's tables (or, where a 6-K carries XBRL, its own facts). A 6-K's
period of report is often its filing day, so its quarter is `period_end` when given (the earnings
answer's: a quarter's first 6-K may not be the one gold cites) or the latest quarter gold cites the
6-K for, and the answer's `period_end` is that quarter. `period_end` on a 10-Q or 10-K is a 422: they
recap their own period, byte for byte as before. Flags read the release's EX-99 text like an 8-K's.

## Peers

`GET /v1/companies/{id}/peers` (F4, H6): `require(financials)` on the company first, like every
company route, then by business when its 10-K or 20-F has a Business section on file (`basis: "business"`),
else by SIC and size (`basis: "sic"`). The ranking is specified in `query_api/peers.py`'s docstring:

- **Candidates**: the 60 companies whose latest 10-K Item 1 is most similar to this one's (cosine of
  TF-IDF term vectors, `gold.business_peers`, built weekly by the parser image's `parser-peers` job,
  [services/parser](../parser/README.md#peers-by-business)), plus any company either Item 1 names in
  a sentence about competition (`gold.business_mentions`). All three tables read under RLS at
  `filings` (a similarity needs both companies' filings readable), so a plan without filings text
  falls back to SIC.
- **Score** = similarity x SIC division (same SIC x1.15, same group x1.10, same division x1.0,
  another division x0.80: a maker vs its customers) x size (1 / (1 + 0.3 x |log10 revenue ratio|), only
  when the caller reads both revenues; no current revenue counts as $10M; a revenue in another
  currency or not meaningful (083: gross sales), or one the caller can't read, is an unknown size,
  read since business-2 from the SEC filer categories: the same as the target's x0.83, a typical
  ranked peer's; each category apart as a 10x gap) + 0.08 (0.05 before business-2) if this company's
  annual report names it as a competitor + 0.03 if it names this company. Blank checks (SIC 6770)
  are never suggested for an operating company.
- **Relations** (business-2, Morgan 11-14; `gold.business_relations`, 160, RLS like the mentions): a
  company either text names outside competition (a customer, supplier, partner, distributor or
  owner) is no peer unless one names the other as a competitor or they share a 4-digit SIC; one
  that holds a majority of the other (business-3: or a stake of 10 to 50 percent, Liberty Live's 30%
  of Live Nation) never is, by business, size or SIC, and neither is one whose
  business section is nearly the company's own (similarity at least 0.98, `SAME_TEXT`: a parent
  and its operating partnership, Restaurant Brands International and its LP at 0.995, Empire State
  Realty Trust and its OP at 0.993; every other related pair on hermes outside commodity pools and
  blank checks is under 0.94).
- **Size floor** (Riley 27): where both sizes count, a candidate needs revenue of at least 2% of the
  target's (no current revenue counts as $10M), else it is no peer. On 38 targets from hermes'
  profiles (2026-11-17): 13 top tens change, all over $40B; NVIDIA loses GSI Technology ($25M) and
  Ambarella ($418M) for CoreWeave and Microsoft; JPMorgan's is unchanged (Bank of America and Wells
  Fargo in it; Goldman 14th; Citigroup has no Item 1 to compare); a target under $500M keeps every
  candidate.
- **Size fallback** (the owner, Riley 28): after the business-matched peers, up to 5 large companies
  of the same 4-digit SIC with no business profile the caller can see and TTM revenue of at least 25%
  of the target's and $5B (`Store.size_peers`, the screener's stored readings), closest in size
  first, never one already listed; `match.size_peer`. Only for a target of $5B or more. On the 38:
  ten get some (JPMorgan and Bank of America: Citigroup; Exxon: BP, Phillips 66, Valero, Equinor;
  NextEra: five utilities), NVIDIA and every target under $5B none. Goldman (SIC 6211, profiled)
  isn't one.
- **Stopped reporting** (business-3, the owner's decision 45, finding 209; migration 260): a company
  `silver.stopped_reporting` names (no ticker and a Form 15 after its last periodic report, or a
  periodic report but none in 400 days and nothing filed in them since its latest Form 15 that says
  it still reports: a late-filing notice, a 6-K, a registration) is never a peer. parser-peers
  gives it no profile and no row names it; the size fallback (`Store.size_peers`) and the SIC
  fallback (`gold.peer_candidates`) ask the same function, one call for all their candidates:
  Kenvue, acquired with its last revenue still current, would otherwise come back to
  Colgate-Palmolive's list as a size peer. Its own page says `stopped_reporting`. Cost on hermes
  (2026-12-07, generic plans): the SIC fallback's candidates 10-26 ms before, 44-98 ms more (942
  candidates for Colgate's group); the size fallback's few, 0.3-2.2 ms more (db/migrations/260's
  header).
- **`match`** says why: `similarity`, `terms` (the shared terms that add the most), `named_by_target` /
  `names_target` (the sentence: accession, section, offsets, to cite), `sic_level`, `same_sector`,
  `same_industry`, `same_filer_category`, `revenue_band`, `same_revenue_band`. `business` is the
  company's own profile (filing, its most distinctive terms). The old fields stay, so an older web app
  still reads `sic_level` and the bands.
- **A bank** (035's rule, `gold.not_applicable_metrics`, read from the company's screener row: the same
  rule as its readings and the web's bank template; 058 added Schwab, American Express, Synchrony and
  Ally) without `columns` gets bank columns: revenue, net interest income, efficiency ratio, provision
  for credit losses, loans, deposits, ROE, net margin (migration 048).
- **`basis_reason`** (pre-ship; null by business) says why there was no business text to rank by,
  from the company's latest 10-K or 20-F stored in the last three years and its Item 1 or 4 as parsed
  (`Store.business_text`: silver.filings by its CIKs, a primary-key probe of the document, the
  section under RLS at `filings`; 2.4 ms for Intel on hermes): `filings_access` (your plan),
  `no_annual_report`, `no_business_section` (Citigroup: its 10-K follows the annual report's own
  layout and the parser finds no Item heading), `cross_reference` (Item 1 under 3,000 characters,
  parser-peers' own threshold: Intel's "Business: ... Pages 3-5", GE's, McDonald's), `not_profiled`
  (the weekly job hasn't read it yet), `stopped_reporting` (a usable section business-3 leaves out:
  `Store.stopped_reporting`, asked only then), `no_close_peers`. `method` says the same in words.

Measured on hermes' Item 1 texts of 2026-11-09 (run locally through this route; before = production's
SIC and size answer the same day; the root README has the full table):
VRT before LG Display, Impinj...; after Eaton and Johnson Controls (both named in Vertiv's 10-K),
AAON, nVent, Forgent Power, Super Micro, Ciena, Flex, Amphenol. DECK before Crocs, Nike, Silverton
Energy, Carlisle...; after Crocs, Columbia, Steve Madden, Under Armour, Nike, Kontoor, Wolverine.
NVDA before Micron, Tigo Energy, Broadcom, Intel...; after AMD, Ambarella, Qualcomm, Super Micro,
Broadcom, Micron, Marvell. JPM before Bank of America, Wells Fargo, Citigroup...; after PNC, Morgan
Stanley, Bank of America, U.S. Bancorp, Capital One, Huntington, Wells Fargo. Precision at 10 against
hand-written lists for nine companies: 47 of 90 ([services/parser DESIGN.md](../parser/DESIGN.md#peers-by-business)).
Gaps: a 10-K whose Item 1 is a cross-reference (Intel, General Electric, McDonald's) or wasn't parsed
(Citigroup) has no profile, so it is never suggested by business (NVIDIA's list loses Intel, TI and
ADI; JPMorgan's loses Citigroup), and its own peers are by SIC and size, with `basis_reason` saying
which (owner's decision, 2026-11-09: no parser change for them).

Business-2 (Morgan 11-14; 20-F Item 4, competitor lists, relations, NAMED 0.08, unknown size x0.83),
hermes' texts of 2026-11-18 run locally through this ranking, 45 targets (lists in
[services/parser DESIGN.md](../parser/DESIGN.md#peers-by-business)): against hand-written competitor
sets for 18 of them the top 10 holds 106 of 180 (82 before). NVIDIA: AMD, Qualcomm, Marvell, HPE,
Broadcom, Arista, Cisco, Micron, IBM, Intel (Super Micro, a customer, and CoreWeave gone). Exxon:
Chevron, YPF, Marathon, Eni, Air Products, PBF, CVR, Linde, SLB, ONEOK, then BP, Phillips 66,
Valero (Imperial Oil, 69.6% Exxon's, gone). Booking: MakeMyTrip, Marriott, Trip.com, Tuniu, Yatra,
Alaska Air, trivago, Sabre, TripAdvisor, Viking, then Expedia (Southwest, which sells through
Priceline, gone; Airbnb 15th). Coca-Cola: PepsiCo, Keurig Dr Pepper, Coca-Cola Consolidated,
FEMSA, AB InBev, Ambev, National Beverage, CCU, Primo Brands, Celsius (Ball gone; Monster and
the bottlers that don't name Coca-Cola as a competitor, partners, gone). JPMorgan unchanged
(Goldman still outside the 10). Still missing: ConocoPhillips ("Items 1 and 2" isn't parsed as
Item 1), Shell and TotalEnergies (their 20-F Item 4 is a cross-reference or unparsed), Expedia
(its stored Item 1 is the table of contents): the parser batch.

Business-3 (the owner's decisions 45 and 33; companies that stopped reporting, minority stakes as
ownership), hermes' texts of 2026-12-07 run locally through this ranking ([services/parser
DESIGN.md](../parser/DESIGN.md#peers-by-business) has the counts): of the 45 targets eight top 10s
change, seven by a company that stopped reporting leaving it (Kenvue from Colgate's, Church &
Dwight's, Perrigo's and Prestige's first place; Warner Bros. Discovery from Disney's and Sony's;
Cumulus Media from Townsquare's) and Microsoft's by one leaving its stored 60 (Magic Software:
Accenture enters 8th, HP leaves 10th); hits against the 18 competitor sets (rewritten for this run
and now kept there: business-2's weren't) 102 of 180 before and after. Liberty Live (30% of Live
Nation) was already off Live Nation's top 10 for a reader of both companies' figures (1.6% of its
revenue, under the 2% floor) but first for one who can't read Liberty Live's; it is off for
everyone now, and Live Nation (0.665) off Liberty Live's.

`GET /v1/companies/{id}/peers/check/{candidate}`: `require(financials)` on the comps' company, then
public filing-index metadata about the candidate: `ok`, `reason` (`null`; `metadata_only`: it has
figures your plan doesn't cover; `foreign_filer`: it files 20-F/40-F annual reports and none of its
figures are here (since migration 056 most foreign filers' are, in their own currency, and pass);
`no_xbrl`: it files 10-Ks but no XBRL figures are here yet; `no_annual_report`), `annual_form`,
`annual_filed`. The web app asks before adding a peer and says why.

By SIC and size (`basis: "sic"`): companies with financials in the same 4-digit SIC, then the
3- and 2-digit groups; within a level, the same TTM revenue size band first (only for
companies you can read, and only if you can read the company's own revenue), then the same
filer category, revenue closeness and name. A revenue is read as the screener sorts it
(`gold.latest_reading`, migration 035): a TTM over 300 days behind the company's own latest period,
or not meaningful, gives no band and no closeness, for a peer or the company itself (a peer whose
revenue stopped in 2024 isn't "same size band"). Each peer has screener-style metadata, `values`
where permitted and `match` (`sic_level`, `same_filer_category`, `revenue_band`,
`same_revenue_band`). `access=financials` ranks only companies you can read (the web app asks
for that in a demo sandbox, which lists nothing else); the default ranks every company.

## Workspaces (saved work)

Workspaces are named folders of saved items in the app database (`workspace_api.py`,
`workspaces.py`, app migrations 004 and 009): a chart builder state (`chart`: title, range,
alignment, up to 12 layers: `metric`, `formula`, `segment` (company, segment metric,
`segmentAxis`, 1-20 `members` as XBRL QNames, transforms q / ttm / yoy / contrib; the web app's
Revenue view saves these, and reads their values from `/segments`) or `price` (a company only,
transforms q / yoy / idx; the web app reads the viewer's own prices, [Connect your
data](#connect-your-data)); a metric or formula layer may
say how a dimensionless value reads, `display`: percent, multiple or number), a comps set (`comps`: target, up to 20 peers, columns), a screener
screen (`screen`: filters and sort), a thesis (`thesis`) or a model (`model`; both below).
A workspace can also be an **analysis project** (app migration 012, the web app's Analysis
tab): its `project` is `{companyId, peers (up to 20), notes (up to 4,000 characters, "How it
makes money"), done (guided steps marked done: business, numbers, earnings, changes, peers,
model, thesis, monitor)}`, validated strictly (`ProjectState`: unknown fields, a peer twice or the
company among its peers refused); every other workspace has `project: null` and works as
before. `POST /v1/workspaces` takes `{name, project?}`; `PATCH /v1/workspaces/{id}` takes
`{name?, project?}` (a project for a plain workspace is a 422: folders stay folders). A project's
charts, models and thesis are ordinary items in it, so everything below applies unchanged;
duplicating a project copies its `project` too.
`GET/POST /v1/workspaces`, `PATCH/DELETE /v1/workspaces/{id}`,
`POST /v1/workspaces/{id}/duplicate`, `POST /v1/workspaces/{id}/items`,
`GET/PUT/DELETE /v1/workspace-items/{id}`, `POST /v1/workspace-items/{id}/open` (returns the
state and records it for Home), `POST /v1/workspace-items/{id}/duplicate` (same or another of
your workspaces), `GET /v1/recent` (recently opened items and recently read filings, newest
first) and `PUT /v1/recent/filings` (the reader records what you open; the newest 20 are kept).

- **Owner-only.** The user is the JWT `sub`; no route takes a user id (a `user_id` in a body is
  a 422). Another user's workspace or item and a missing one get the same 404. Ids are random
  UUIDs; anything else is a 422. The tables' row-level security is FORCEd, so even a statement
  that forgot its `WHERE user_id` sees only the transaction's `app.user_id`
  (`test_workspaces_db.py` proves it as the table owner).
- **Validated.** Each kind's state has a strict schema (unknown fields refused) mirroring the web
  app's state; names are 1-100 (workspace) / 1-120 (item) characters without control
  characters; a state is at most 16,000 bytes of compact UTF-8 JSON (a thesis 120,000, a model
  60,000: app migration 015); item
  create/save bodies over 160,000 bytes, other saved-work bodies over 32 KiB (or any without a
  Content-Length) are refused before they are read. Caps: 50 workspaces, 100 items per
  workspace, 500 items per user (409 beyond).
- **Grants nothing.** An item holds company ids and settings. Opening it reads no data: the web
  app reads through the permission-checked routes as usual, so a chart saved for a company you
  have since lost shows the same "no access" state as anywhere else.
- **Demo sandboxes** start with the workspace "PepsiCo vs Coca-Cola" (`sandbox.py`
  `sandbox_workspaces`: a margins chart for PEP vs KO, comps for PEP vs KO, KDP, MNST) and an
  example analysis, "Nvidia" (`demo_analysis`: an analysis project on NVDA, nothing written in its
  steps, so the web's Analysis opens on a project rather than "No analyses yet"; sandboxes only,
  a GitHub or password account starts without it), written in the sandbox's creation
  transaction; they are deleted with the sandbox user (ON DELETE CASCADE). `starter` takes a
  `project` (validated like the API's), which `seed` writes to `workspaces.project`.
- **Not streamed, no OpenFGA type.** Nothing is shared: a workspace is its owner's alone. Sharing
  would need a `workspace` type in `authz/model.fga` (`owner`, `viewer`) with model tests,
  `workspaces` (+ a shares table) in Debezium's `table.include.list` with REPLICA IDENTITY FULL,
  the authz-sync mapping to tuples, and these routes checking `viewer` through OpenFGA before
  reading (keeping the owner filter for writes).

## Theses and models

Two item kinds the user writes (app migration 009), through the same generic item routes as
charts (`POST /v1/workspaces/{id}/items`, `PUT /v1/workspace-items/{id}` to save over or
rename), owner-only and validated like every item:

- **`thesis`** (`ThesisState`): `{companyId?, markdown}`. The item's name is the thesis's title;
  the company is optional. Markdown up to 100,000 characters, newlines and tabs but no other
  control characters, the state at most 120,000 bytes (the table allows 128 KiB, as for
  reports). Lines `[[embed:<item id>]]` draw another item of the same workspace in the web app;
  they aren't checked here (an embedded item may be deleted later) and the web app drops any
  that don't resolve. `GET /v1/workspaces/{id}` leaves a thesis's state out (null, like a
  report's); `/v1/workspace-items/{id}` returns it. **Versions** (app migration 014; models too
  since F2): a save that changes a thesis's or a model's state keeps the version it replaced
  (`item_versions`, in the same transaction; the newest `MAX_VERSIONS` = 30 per item; a rename or
  a save that changes nothing keeps none). `GET /v1/workspace-items/{id}/versions` lists them
  newest first without their state (`version_id`, `name`, `saved_at`, `replaced_at`, `characters`
  of a thesis's text, a model's forecast `years` and whether it had bear and bull `cases`), `GET
  /v1/workspace-items/{id}/versions/{version_id}` returns one with its state; restoring is the web
  app loading it into the editor, and saving it is an ordinary save. Owner-only like the item
  (another user's is the same 404), forced RLS on `app.user_id`, deleted with the item.
- **`model`** (`ModelState`): `{companyId, historyYears (3-10, default 8), assumptions: [{growth,
  margin, note?}] (1-10)}`, growth -100..1000 and operating margin -1000..100, in percent; notes
  up to 500 characters (blank ones dropped). Optional `scenarios: {bear?, bull?}`, each a list
  of the same per-year assumptions for exactly as many years as `assumptions`, which is the
  **base** case (a model saved before scenarios is base only and validates unchanged); the
  thesis check reads the base case only. F2 adds, all optional so a model saved before
  validates and saves unchanged: per year `nonOperating` (interest and other, % of revenue,
  -100..100), `taxRate` (-100..100), `shareChange` (diluted shares, % a year, -50..100) and
  `fcfMargin` (-1000..100), absent meaning the default from history; `ytd: true` (year 1 is the
  current fiscal year's reported quarters plus the remainder, its growth and margin the
  remainder's); `adjustments` (up to 20 `{name (1-80), fy, quarter (1-4), kind: one_off |
  acquired, amount}`, the user's own one-offs and acquired revenue, applied to the company's
  figures as they are, so in its reporting currency); `price` (`{value > 0, date, currency?}`, a
  price per share the user typed; `currency` three capitals, absent = dollars). Numbers in these are JSON numbers (a string or a
  `"yes"` is refused). Only what the user typed is stored: every run reads the history again
  ([Models](#models-one-copy-of-the-maths)), as the caller, so a model of a company you can't
  read draws nothing (403 as always).

Both grant nothing (a company id, the user's text and numbers). A thesis can be checked by the
assistant ([Thesis checks](#thesis-checks)). Reports never include them:
`ReportItem` still accepts only charts, comps and screens, and agent-api's report writer skips
them. Tests: `test_workspaces.py` (states, sizes, bodies, scenarios, F2's fields, model
versions, projects, another user's thesis, model or project is a 404 for every route),
`test_workspaces_db.py` (forced RLS as the table owner, the 128 KiB check for theses, 64 KiB for
models, a full model's versions, projects and their 16 KiB check).

## Models: one copy of the maths

`POST /v1/companies/{id}/model` (`model_api.py`) runs a model: the body is a model item's state
(`ModelState` above, strict; its `companyId` must be the path's), the answer everything the model
page shows. The maths exist only here, in `model_maths.py`, whose docstring is the spec: the web
app's model page and thesis embeds and agent-api's thesis check all call this route
(before F2 they were two hand-kept copies, the web's `models/model.ts` and agent-api's
`model_stats.py`). `require(financials)` comes first (the same 403 for any company you can't
read), then `Store.model_inputs` reads in one session under RLS: TTM rows (40 quarters) and
quarterly rows (12) of revenue, operating income, pretax income, income tax, net income,
operating cash flow, capex, free cash flow, buybacks and diluted weighted shares; the 10-K's EPS
and diluted shares (`gold.annual_per_share`: best_facts' years, 256); the latest net debt and shares outstanding
with their readings (`gold.latest_reading`, 035). A run stores nothing; bodies over 128 KiB are
refused before they are read.

The answer: `history` (fiscal years: reported and adjusted operating income and margin, interest
and other, tax rate, net income, the 10-K's diluted EPS and shares, share change, operating cash
flow, capex, FCF and its margin, buybacks, each figure's filing; a diluted share count that moves
by more than half in a year is a split or a merger, not buybacks, so that year has no share change
or EPS growth and the years before it are on another share basis: Deckers' 6-for-1, NVIDIA's 4- and
10-for-1, Vertiv's SPAC merger), `ttm` (the latest TTM when it
isn't a fiscal year end), `current` (the current fiscal year's reported quarters and the same
quarters a year earlier), `stats` and `run_rate` (B2 and B7's; since Morgan 16 the long run is
the 5-year median margin and FCF margin, and the CAGR never starts in a trough, below), and per case (`bear`,
`base`, `bull`; bear and bull `preview`ed from the base case until the user adds them) the
`defaults` (what Reset sets, per year; a bear or bull year's FCF margin follows the case's own
operating margin, below) and the projected `years` (revenue, growth, organic growth,
operating income reported and adjusted, margin, pretax and net income, shares, EPS and its
growth, FCF; which rates were `defaulted`; for a `ytd` year 1 its `actual` and `remainder`). The
base case also has the B2 `check` and `user_set` the thesis check reads. A model saved before F2
(no `ytd`) gets, per case, the `implied_remainder`: the remainder its full-year year 1 implies
after the reported quarters, which the web app offers to rebuild year 1 from without changing it. With a `price`,
`valuation`: market cap (price x latest shares outstanding), net debt with its date and reading,
EV (only when net debt is current or merely behind; `ev_note` says why not: `old`, `absent`, ...)
and P/E (price over adjusted diluted EPS in every column, the TTM column's EPS its net income over the
latest quarter's diluted shares: Riley 11 found it read market cap over net income beside a base year at
price over EPS), EV/Revenue, EV/EBIT and FCF yield for the current twelve months (`ttm`; when the newest
TTM ends at a fiscal Q4 there is no TTM column and `history` holds that one base year) and each
case's years; `"n/m"` over losses. No other history year (analyst test 4): today's price over
FY2021's EPS read as "P/E FY2021 560.6x" at Vertiv, a multiple it never traded at, and Tributary
has no past prices. Currency (057): the run says the company's (`currency`, the unit of its rows;
every amount is in it) and the price says its own (`price.currency`, three capitals; a price saved
without one is in dollars, as before). When they differ, market cap is still price x shares, in the
price's currency (`market_cap_currency`), but EV and every multiple are left out (`ev_note`
"currency", `currency_mismatch: {price, figures}`): a dollar price never divides euro EPS. When
they agree, net debt in that currency (its reading says `other_currency`: not a dollar figure) is
read by its age alone, as a dollar company's is, so a euro price gives a euro company's EV and EV
multiples in euros.

The long run (Morgan 16, test 11): Booking's base case faded its 32.8% margin toward a 5-year mean
with FY2021 in it, and the thesis check compared 6% growth with a 31.7% "5-yr CAGR" from the FY2020
trough. Now the margins' long run is the 5-year median, and a CAGR whose start year is more than 20%
below the best of the two years before it starts at that year (6 or 7 years; `cagr_years` says).
Measured on hermes' TTM rows of 45 companies (2026-11-18): the CAGR moves for 20, every one a 2020
trough, pandemic or oil price (Booking 31.7% to 10.2% from FY2019, Delta 30.0% to 5.1%, Hilton 22.8%
to 4.1%, Exxon 12.9% to 2.2%, Boeing 9.0% to -1.7%), the other 25 unchanged (NVIDIA 66.9%); the margin's
long run moves where one year is an outlier: Carnival's base case faded to -67.8% by year 5 (a
-371% FY2021 in the mean) and now to 9.5%, Norwegian -71.1% to 11.1%, Royal Caribbean -33.6% to
21.1%, NVIDIA 47.2% to 54.8% (FY2023's write-down year), Booking 29.2% to 30.0%; Apple, Costco,
Walmart, PepsiCo within 0.3 points. Year 1 (the run rate) never moves. `user_set` still compares
with today's default and the pre-B7 flat one (on B2's mean and window, `_flat`), no third.

Measured on the real inputs in `tests/fixtures/model` (production answers of 2026-11-09):
Vertiv's FY2026 is Q1-Q3 reported ($10.24B, 39.3% over the same nine months) plus a Q4 whose
default grows Q4 FY2025's $2.88B at the trailing twelve months' 35.3% growth, at their 20.1%
operating margin. The remainder of the current year starts from the TTM like any first year
(owner's decision, 2026-11-09): last year's remaining quarters moved by this year's change in
margin carried one strong half forward, so NVIDIA's H2 FY2027 read 75.0% (H2 FY2026's 64.2% +10.8
points) and +95.8%; it now reads the TTM's 65.2% and +83.4%, a full year of 65.5%. The remainder's
FCF margin stays those quarters' a year earlier, since working capital is seasonal (Deckers: H1
FY2027 -1.9%, H2 FY2026 35.7%, the TTM 18.9%).

Bear and bull FCF margins (analyst test 4, finding 15): every case used to default to the base
case's FCF margin, so Vertiv's bull case as typed (operating margins 24%, 25%, 25.5%) had free
cash flow falling $3.70B, $3.37B, $3.14B while its operating income rose to $6.47B. A bear or bull
year's default is now the base case's FCF margin that year (typed, else its default) moved by the
case's operating margin minus the base case's, after tax (x (1 - the case's tax rate, held in [0,
100%])): a point of margin is a point of revenue more operating income, and after tax that much more
cash. That bull case reads 34.8%, 23.7%, 21.9% and $3.84B, $4.93B, $5.55B; the previewed cases
(the spread alone) 27.7/13.1/9.7% (bear) and 35.7/19.3/15.1% (bull) around the base case's
unchanged 31.7/16.2/12.4%. The spread moves a margin by a quarter of itself (Riley 35: a fifth with
a 3-point floor took Costco's 3.9% to 0.9% and 6.9%, EPS -71.4% and +102.6% in a year; now 2.9% and
4.9%); growth by half, at least 5 points. The base case's defaults don't change, so B2 and B7's cases and
`user_set` hold. Deckers' FY2027 is H1 reported plus H2, with diluted shares down 8.4% a
year (FY2027 Q2 against FY2026 Q2) as the default share change, and a $46M one-off in Q2 FY2027
taking the year-to-date margin from 21.8% to 19.9%; Deckers' latest net debt reading is from
2014 (`old`), so its EV multiples stay blank with that reason. B2 and B7's shared cases
(`fixtures/model/b2-b7-cases.json`) give the same statistics, flags, run rates, defaults and
`user_set` as before. Tests: `test_model_maths.py`, `test_model_api.py` (403 first and the same
for any company, strict states, body cap), `test_rls.py` (the Store read under RLS alone). The web
app's run fixtures are this route's answers: `fixtures/model/make_web_fixtures.py` regenerates
them.

## Reports

A report is a workspace item of kind `report` (app migration 005, `reports.py`): the research
note agent-api writes from a workspace's charts, comps and screens (services/agent README,
"Reports"). `GET /v1/workspaces/{id}` returns one workspace with its items' states (a report's
only from `/v1/workspace-items/{id}`); `POST /v1/workspaces/{id}/reports` (`{name, state}`)
and `PUT /v1/workspaces/{id}/reports/{item_id}` (`{state}`, regenerate) store one. Those two
are for agent-api only: nginx 404s them on the public site, and the generic item routes refuse
to create a report or write its state (renaming, duplicating, deleting and opening work like
any item).

- **Validated.** `ReportState` is strict: Markdown (at most 40,000 characters, no control
  characters) whose `[[embed:item-N]]` lines name exactly the report's items; up to 8 item
  snapshots (ref, item id, kind, name, state), each state validated against its kind like a
  saved one; citations (accession, form, filed, company, `https://www.sec.gov/` URL, section
  keys); the figure verification, whose `ok` is recomputed here; as-of, written-at, model,
  questions (1-10), stop. At most 120,000 bytes (the table allows 128 KiB for reports and theses,
  16 KiB for every other kind); report bodies may be 160,000 bytes, like item bodies (a thesis);
  the other saved-work routes keep 32 KiB.
- **Owner-only and grants nothing**, exactly like other items: the same filters, the same forced
  row-level security, the same 404 for someone else's. The web app draws each embedded chart from
  its snapshot, reading the data through the permission-checked routes as the viewer.

## Thesis checks

"Check my thesis" results (app migration 010, `thesis_checks.py`; services/agent README, "Thesis
checks"), one row per check in `thesis_checks`, kept with the thesis they checked.

- `POST /v1/thesis-checks/{item_id}` (`{result}`) stores one. For agent-api only: nginx 404s
  `/v1/thesis-checks` on the public site, like the report routes. The item must be the caller's
  thesis (anything else, someone else's included, is the same 404); the result must name it.
- `GET /v1/workspace-items/{item_id}/checks`: the thesis's checks, newest first, without
  results (check id, created, `text_hash`, model, cost, counts of supported / contradicted /
  unverifiable / model claims (`model` is absent from checks stored before it: read it as 0),
  flagged assumptions, points not mentioned, `ok`), plus what the web
  app's Revisit notice compares, read out of the stored result: the thesis's `company_id`,
  `checked_at` and `filings` (`[]` for checks stored before Revisit).
  `GET /v1/workspace-items/{item_id}/checks/{check_id}` returns one with its result.
- **Validated.** `CheckResult` is strict: a supported or contradicted claim and every "not
  mentioned" point cites at least one filing the agent's tools returned (`verified`); a
  supported claim has no figure that isn't in the data (none of its `figures` and no citation's
  `figure_status` is `unverified`: the agent downgrades such a claim to unverifiable) and no
  `filing_figures` entry (H2: a claimed computed figure against the cited filing's own, optional)
  that disagrees with its filing; citation
  URLs only `https://www.sec.gov/`; accession numbers, section keys, the text hash and
  timestamps by pattern; numbers finite; at most 30 claims, 10 points, 4 models; the
  verification's `ok` recomputed. `filings` (Revisit, optional so older results still
  validate; `version` stays 1): at most 12 companies, once each, `latest` a 10-K or 10-Q,
  `evidence` one of the result's own verified citations of that company. At most 120,000 bytes (the table allows 128 KiB); bodies up to
  160,000 bytes. The newest 20 checks per thesis are kept.
- **Your model** (analyst test 4, finding 9; additive, `version` stays 1). A claim made of the
  user's own model's figures has status `model` and `model` {ref, item_id, name, currency,
  matches[] {figure as written, line, fy, case base/bear/bull, kind money/percent/multiple,
  value}}: a forecast, neither supported nor contradicted, so it needs no citation; `model` comes
  with that status only, and must name one of the result's checked `assumptions` (ref and item).
  A figure (claim, citation, assumption, point, verification) may have status `model`: not in
  what the tools returned, but one the user's model run gives; it doesn't make `ok` false
  (`CheckFigure`, the report's statuses plus `model`). Deploy before agent-api.
- **Why a table and not the thesis's state:** the thesis state is written by the browser through
  the generic item routes, so a verdict stored there could be forged; a history of results
  wouldn't fit a thesis's 128 KiB; and an old check must stay readable after the text changes
  (its `text_hash` is what the web app's stale notice compares).
- **Owner-only and grants nothing,** like every saved item: statements filter on the JWT
  `sub`, row-level security is FORCEd on `app.user_id`, and `(item_id, user_id)` references
  the thesis, so a check can't name another owner and goes when the thesis is deleted. Tests:
  `test_thesis_checks.py` (routes, validation, nginx), `test_thesis_checks_db.py` (forced RLS
  as the table owner, the composite key, the cascade).

## Customizable views

Per-user preferences in the app database (migration 006, `views.py`): Home's card arrangement
(`home`: cards `status`, `recent`, `watchlist`, `filings`, `expected`, `notes`, each shown or
hidden, in order; a card left out shows after the listed ones) and the column sets of the
screener (`screener`, 1-12) and the watchlist (`watchlist`, 1-8), each a list of screener column
keys from `GET /v1/screener/columns`. `GET /v1/views` returns each view's saved state (null = the
default), the defaults and the options; `PUT /v1/views/{view}` with `{"state": ...}` saves;
`DELETE /v1/views/{view}` resets. With nothing saved, Home is the watchlist, new filings and data
notes, with the status strip, Continue and Expected filings off (`DEFAULT_HOME`, F6 #127; the web
app's `views/model.ts` applies the same). Owner-only like workspaces (JWT `sub`, filtered statements,
FORCEd row-level security; `test_views_db.py`), validated against fixed catalogs, not streamed,
and grants nothing: the pages still read every value through the permission-checked routes, so a
column added for an ungranted company stays masked.

## Status page

`GET /v1/status/data` (`status.py`) backs the web app's public `#/status` page. No token: it
returns only aggregate counts and timestamps, never a company, ticker, accession number, value
or text. query_api can't read the bronze and ops tables behind it, so each part comes from a
SECURITY DEFINER function of migration 028 (search_path pinned, EXECUTE only for query_api), and
`status.shape` copies named fields only, so a function that returned more couldn't reach the
route. The result is cached per process for 60 s (`max_age_seconds`).

| Field | Source |
|---|---|
| `freshness` | `ops.feed_status()` (026): newest EDGAR acceptance and ingest time in `bronze.filings` |
| `ingest` | `ops.public_ingest()`: filings accepted in the last 7 days, how many the live feed caught (`live_pct`), and p50/p95 seconds from EDGAR acceptance to bronze for those (feed rows only, as `ops.filing_latency`), and (186) `in_hours` with `in_hours_p50_seconds`/`in_hours_p95_seconds`: those accepted in EDGAR's listing hours (`ops.edgar_listing_hours`, weekdays 06:00-17:30 New York), the figure the pages lead with, since EDGAR lists most later filings at 6 am the next business day and the week's p95 is that hold; null on an older database. `ops.public_catch()` (169) splits the rest: `via_recheck` (found by the hourly recheck, later: mostly evening filings EDGAR lists the next morning; `recheck_p50_seconds`/`recheck_p95_seconds` exact, from the feed's acceptance time; `last_recheck_at`) and `via_index` (only the nightly daily-index check, the next day); all null on an older database |
| `completeness` | `ops.public_completeness()`: the nightly completeness check (`ops.filing_completeness`, 027) over the last 30 days: days checked, accessions in EDGAR's daily indexes, missing at each day's latest check (then republished), rows republished. `days_checked` is 0 until the first run |
| `coverage` | `ops.public_coverage()`: companies with `gold.quarterly_financials` rows, `bronze.filing_documents` rows, search-indexed filings and their sections (`ops.section_index`) |
| `quality` | `ops.public_quality()`: `ops.quality_tiers`, one row per check and severity (072: a check can have two) with its `tier` (`error` a figure shown that can't be right, `warning` one to double-check, `kept_out` one the data leaves out, `coverage` one missing, `info`; an older database: the severity), findings, companies, `per_1000` (findings per 1,000 gold figures of the companies checked), companies checked, `figures`, last run |
| `parser` | `ops.public_parser_quality()` (072): per parser-output check, documents with a finding and `per_1000` of the documents checked, documents checked, last check |
| `gaps` | `ops.public_coverage_gaps()` (076): the coverage sweep's open gaps, `kinds` = companies per kind and reason (`fixable`, `not_in_sec_data`, `out_of_scope`), `listed` companies measured, `refreshed_at`; empty `kinds` before the first run or on an older database |
| `recorded` | `query_api/data/recorded_results.json`: the last recorded adversarial and citation runs and the golden 10-K figures, with the commit that last changed each; written by `make status-results` ([tests/status](../../tests/status)) |

```json
{"as_of": "2026-11-02T15:00:00+00:00", "max_age_seconds": 60,
 "freshness": {"last_accepted_at": "…", "last_ingested_at": "…"},
 "ingest": {"window_days": 7, "window_start": "…", "filings": 0, "via_feed": 0, "live_pct": null,
            "p50_seconds": null, "p95_seconds": null, "in_hours": 0, "in_hours_p50_seconds": null,
            "in_hours_p95_seconds": null, "via_recheck": 0, "via_index": 0,
            "recheck_p50_seconds": null, "recheck_p95_seconds": null, "last_recheck_at": null},
 "completeness": {"window_days": 30, "window_start": "2026-10-03", "days_checked": 0, "indexed": null,
                  "missing": null, "republished": null, "days_with_missing": 0, "last_checked_at": null},
 "coverage": {"companies_with_financials": 0, "documents": 0, "indexed_filings": 0, "sections": 0,
              "last_indexed_at": null},
 "quality": {"companies_checked": 0, "last_checked_at": null, "figures": 0,
             "checks": [{"check": "impossible_value", "severity": "error", "tier": "error",
                         "findings": 0, "companies": 0, "per_1000": 0.0}]},
 "parser": {"documents_checked": 0, "last_checked_at": null,
            "checks": [{"check": "invalid_key", "severity": "error", "documents": 0, "per_1000": null}]},
 "recorded": {"adversarial": {"recorded_at": "2026-10-18T20:51:00Z", "attacks": 59, "leaks": 0, "…": "…"},
              "citations": {"…": "…"}, "golden": {"…": "…"}}}
```

## Demo sandboxes

"Try the demo" (`sandbox.py`, `demo.py`, app migration 003) creates a temporary REAL user so a
visitor exercises the whole access path instead of sharing an account: one app-DB transaction
writes `users`, `subscriptions` (plan pro), `company_grants` for the 20 companies in
`sandbox.py` `DEMO_TICKERS` (the only list; resolved through `silver.resolve_company`, never
CIK = company; written only while the public catalog is closed: with it open the sandbox reads
every company through it, so `grant_demo_access` writes no grant), a watchlist (`DEMO_WATCHLIST`: PEP, KO, MSFT, NVDA, COST, JPM) and
`demo_sandboxes` (expiry). The Query API writes no tuples: Debezium → Kafka → authz-sync turns
those rows into OpenFGA tuples and `authz.user_access` like any user's, so the web app polls
`/v1/me` until all 20 companies are readable (with the catalog open there is nothing to wait
for: `/v1/me` says every company is readable). The response's token is an ordinary JWT, `sub` =
the new user (`demo-` + 16 hex), `exp` = the sandbox's expiry; nothing can extend it, and the
creation route takes no input, so it can't pick a plan, companies or lifetime.
`query-api-demo-cleanup` (Helm CronJob `demo-cleanup`, hourly) deletes expired sandbox users
(only users with a `demo_sandboxes` row); revocation then travels through CDC like any user
deletion, and their watchlist and usage rows cascade.

| Env | Default | |
|---|---|---|
| `DEMO_SANDBOX_ENABLED` | false | needs `APP_DATABASE_URL` |
| `DEMO_SANDBOX_TTL_HOURS` | 24 | 1-168 |
| `DEMO_SANDBOX_PER_IP_PER_HOUR` | 3 | creations per client address (`X-Client-IP` from nginx, stored as an HMAC keyed by the JWT secret) |
| `DEMO_SANDBOX_MAX_LIVE` | 200 | unexpired sandboxes at once; then "The demo is full right now" |
| `DEMO_AGENT_ENABLED` | true | false: the assistant refuses sandbox users (429 with a clear message) |
| `DEMO_AGENT_QUESTIONS_PER_USER_PER_DAY` | 10 | per sandbox per UTC day |
| `DEMO_AGENT_QUESTIONS_PER_DAY` | 200 | across all sandboxes per UTC day |

Creation runs under a transaction-level advisory lock so the caps can't be raced. In the Helm
chart these come from `demo.sandbox` in values.yaml (chart README, "Demo sandboxes").

## GitHub sign-in

"Sign in with GitHub" (`github.py`, app migration 007) gives a visitor a permanent account with
the same access as a demo sandbox. Off unless both `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`
(a GitHub OAuth app's) are set: then `/v1/auth/providers` says `{"github": true}` and the two
routes below exist; otherwise they 404. It needs `APP_DATABASE_URL`.

1. `GET /v1/auth/github/start` redirects to `https://github.com/login/oauth/authorize` with the
   client id, `GITHUB_REDIRECT_URI` (if set; else GitHub uses the app's registered callback),
   an empty `scope` and a `state` = `nonce.expiry.HMAC-SHA256` (key derived from
   `QUERY_API_JWT_SECRET`, 10 minutes). It sets the nonce in a cookie `tributary_gh_nonce`:
   HttpOnly, Secure, SameSite=Lax, `Path=/api/query/v1/auth/`, 10 minutes.
2. `GET /v1/auth/github/callback` checks the state's signature and expiry and that its nonce
   equals the cookie's (so a state only works in the browser that started it: no login CSRF,
   no replay elsewhere), and clears the cookie. It POSTs the code to
   `https://github.com/login/oauth/access_token` with the client secret (server-side), GETs
   `https://api.github.com/user` once with the access token, and discards the token. Then it
   finds or creates the user and mints the app's ordinary JWT (`sub` = `gh-<GitHub id>`, 7 days),
   and redirects to `/#/signed-in?token=…&expires_in=604800`. The token is in the URL fragment,
   which browsers never send to a server, so it isn't in any access log; the web app moves it
   to its session storage and clears the address bar. Every failure redirects to
   `/#/signed-in?error=<code>` with no detail: `state` (bad, expired or from another browser),
   `denied` (consent refused), `github` (GitHub refused the code or didn't answer),
   `unavailable` (app database down, or no demo company resolves).

A first sign-in writes, in ONE app-DB transaction, `users` (`user_id` `gh-<id>`, `email`
GitHub's no-reply form `<id>+<login>@users.noreply.github.com`), `github_accounts` (id, login,
first and last sign-in) and exactly what a sandbox gets (`sandbox.grant_demo_access`): plan pro,
`company_grants` on the 20 `DEMO_TICKERS` (only while the public catalog is closed), the
`DEMO_WATCHLIST` and the starter workspace. The
Query API writes no tuples: CDC → authz-sync grants the access, and the web app shows the same
propagation progress as for a sandbox. A returning sign-in changes no access and keeps the
user's workspaces and watchlist; only `github_accounts.login` and `last_sign_in_at` are
updated. The account never expires: there is no `demo_sandboxes` row, so `demo-cleanup`
never deletes it. Its assistant questions count against the same caps as a sandbox's
(`DEMO_AGENT_QUESTIONS_PER_USER_PER_DAY` per account, and the shared
`DEMO_AGENT_QUESTIONS_PER_DAY`), even with `DEMO_SANDBOX_ENABLED` off. `/v1/demo/token` never
mints a `gh-` user's token.

Privacy: no OAuth scopes are requested, so GitHub shares only the public profile; the API keeps
the numeric id and login, never an email address, name or the access token (stored nowhere,
never logged). The app's JWT is stateless: "Sign out" in the web app forgets it, and it expires
after 7 days.

| Env | |
|---|---|
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | the OAuth app's; both, or sign-in is off |
| `GITHUB_REDIRECT_URI` | the OAuth app's "Authorization callback URL", e.g. `https://<host>/api/query/v1/auth/github/callback` |

Outbound: only `github.com` and `api.github.com` over HTTPS (Helm `uses: github`).

## Password accounts

Username/password accounts the owner creates by hand (`passwords.py`, `password_accounts.py`,
app migration 013), for testers who shouldn't need GitHub. **There is no signup**: no route
creates an account. The owner runs the CLI inside the Query API pod (Helm chart README,
"Password accounts"):

```bash
query-api-account create <username> --questions-per-day 100  # prompts twice for the password
query-api-account set-password <username>                    # prompts; unlocks; ends sessions
query-api-account set-limit <username> --questions-per-day 50
query-api-account disable <username>                         # refuses sign-in, ends sessions
query-api-account enable <username>                          # also unlocks
query-api-account list                                       # never prints a hash
```

The password is read with `getpass` (twice, must match) on a terminal, or as one line from
stdin when it isn't one; it is never an argument, never printed. Usernames match
`^[a-z0-9_.-]{3,32}$`; passwords are 12-256 characters. `create` writes, in ONE app-DB
transaction, `users` (`user_id` `pw-<username>`, email `<username>@password.invalid`),
`password_accounts` and exactly what a GitHub account gets (`sandbox.grant_demo_access`): plan
pro, the demo's watchlist and starter workspace and, only while the public catalog is closed,
grants on the 20 `DEMO_TICKERS` (with it open every signed-in user reads the catalog). Plain
app-DB rows: authz-sync grants the access through CDC; nothing writes OpenFGA tuples. It needs
`APP_DATABASE_URL` and, to resolve the demo's tickers, `DATABASE_URL` (both in the pod).

**Hashing.** stdlib `hashlib.scrypt` (no dependency), a random 16-byte salt per password,
n=2^15, r=8, p=1, 32-byte key, stored self-describing as
`scrypt$n=32768,r=8,p=1$<salt b64>$<key b64>` so the parameters can be raised later (a weaker
stored hash still verifies and is replaced at the next sign-in). Each call passes an explicit
`maxmem` (scrypt needs 128·r·n = 32 MiB here, OpenSSL's default limit) and verification reads
the parameters with bounds, so a bad row can't exhaust memory. Comparison is
`hmac.compare_digest`. At most 2 hashes run at once per replica (`SCRYPT_SLOTS`; the pod has
384 MiB); a sign-in that waits more than 10 s gets 503.

**Sign-in** (`POST /v1/auth/password`, public through nginx like the GitHub routes): the body
is parsed by hand (exactly `username` and `password`, strings, at most 4 KiB), so a validation
error never echoes the password (FastAPI's 422 would). Unknown username, wrong password,
disabled and locked all answer the same `401 {"detail": "Wrong username or password, or the
account is locked."}`, and each attempt runs exactly one scrypt (an unknown or malformed
username is checked against a dummy hash), so neither the body nor the timing says whether an
account exists. 10 consecutive failures lock the account for 15 minutes (the count starts
again after the lock; a success resets it). Each client address gets 20 attempts per 15
minutes (`X-Client-IP`, which nginx sets from Cloudflare's `CF-Connecting-IP`; in process, per
replica): then 429. Logs carry the user id of a known account and the refusal reason, never the
password, the token or a username that matched no account. Success mints the ordinary JWT
(`sub` = `pw-<username>`, 7 days).

**Sessions.** Every route's token check also refuses a `pw-` token when its account is
disabled, deleted, or the token was issued before `sessions_valid_after` (moved by
`set-password` and `disable`); the check is cached 10 s per user, so a disable takes effect
within 10 s. `/v1/demo/token` never mints a `pw-` user's token.

**Assistant.** `agent-quota` takes a password account's questions from its own
`questions_per_day` (0 turns its assistant off), counted in `demo_agent_usage` and never in, or
blocked by, the demo's shared `DEMO_AGENT_QUESTIONS_PER_DAY`: the owner chose that allowance,
and the shared cap exists to bound anonymous visitors, so a busy demo day must not stop a
tester. `DEMO_SANDBOX_ENABLED` and `DEMO_AGENT_ENABLED` don't apply either; agent-api's
hourly per-user and per-IP limits and its daily model budget (`AGENT_DAILY_BUDGET_USD`) still
do. Refusals read "Your account has used its N assistant questions for today…".

## API keys

Personal access tokens, so a user can use Tributary from their own scripts and from their own AI
models through the [MCP server](../mcp-server), which calls these routes with the user's key. `api_keys.py` (its
docstring is the spec), app migration 019.

- **The key.** `trb_` + 32 random bytes in base64url (47 characters), shown once, in the answer
  that creates it. The app database keeps its SHA-256 and its first 8 characters (`trb_` + 4, so the
  owner can tell keys apart), a name, the scopes, created / last used / expires / revoked. Nothing
  logs a key, its hash, or more of it than those 8 characters: logs carry the key id.
- **Authentication.** `Authorization: Bearer trb_...` is accepted beside the JWT on every route
  that takes a token. One app-DB transaction per request finds the key by its hash (the
  `key_holder` policy: a transaction that names a key's hash can read that row and nothing else;
  then `hmac.compare_digest`), checks it isn't revoked or expired (and, for a password account, that
  the account isn't disabled and the key was made after its last `set-password` or `disable`, the
  rule its tokens follow), counts the request as the key's user and refuses it over a limit. From
  there the request is the web app's: `require()` (OpenFGA) on every data route and Store's
  row-level security as that user, unchanged. An unknown, malformed, expired or revoked key, and a
  key without an app database, all get the same `401 {"detail": "invalid token"}` as a bad JWT.
  **Revocation takes effect on the key's next request** on every replica: nothing is cached (a
  password account's disable is read in the same transaction too). App DB unreachable: 503.
- **Scopes** (default deny, `KEY_ROUTES`: a route added later refuses keys until it is listed).
  `read`: the data routes (every GET on companies, filings, sections, What changed, search,
  screener, peers, events, earnings, insiders, data notes, the calendar, sectors and `/v1/me`, plus
  the POST calculations that store nothing: `/v1/formulas/validate`, `/v1/formulas/evaluate`,
  `/v1/companies/{id}/model`) and the user's own watchlist and saved work (workspaces, items, item
  versions). `write` (always with read): `PUT`/`DELETE /v1/watchlist/{id}`, creating, renaming,
  duplicating workspaces, adding, saving over and duplicating items. Deleting a workspace or an item
  stays sign-in only (not restorable from a script). Everything else answers any key with 403
  ("API keys can't use this route: sign in to Tributary"): the key routes themselves, alerts
  (notifications, settings, red lines, webhooks, deliveries), views, recent, market-data
  connections, the demo and sign-in routes, reports and thesis checks. A route the key's scope
  doesn't reach: 403 "this API key can't write: it has the read scope". agent-api refuses keys
  itself (403): the assistant, reports and thesis checks need a sign-in.
- **Limits.** Per key, `API_KEY_PER_MINUTE` (60) requests in each clock minute and
  `API_KEY_PER_DAY` (10,000) in each UTC day. One row per key per day in `api_key_usage` holds the
  day's count and the current minute's; one `INSERT ... ON CONFLICT DO UPDATE ... WHERE` counts the
  request only while under both, under the row's lock, so the bound holds across every replica
  (`test_api_keys_db` runs eight threads over two app instances: exactly the limit gets through).
  Over a limit: 429 with `Retry-After` (seconds to the next minute, or to UTC midnight), the request
  isn't counted but noted (`limited`). A replica whose clock is behind never restarts the minute.
  Every answer to a key carries `X-RateLimit-Limit-Minute`, `X-RateLimit-Remaining-Minute`,
  `X-RateLimit-Limit-Day`, `X-RateLimit-Remaining-Day`. A request a route refuses (403) still
  counts. Sign-ins are never limited here. `last_used_at` is written at most once a minute.
- **Who.** Any signed-in account but a demo sandbox (GitHub and password accounts in production;
  the table CHECKs that no `demo-` user holds a key), 5 active keys each (an advisory lock per
  user makes the cap hold under concurrent creates). Expiry is required: 30, 90 (default) or 365
  days. Keys revoked or expired more than 30 days ago, and usage rows older than 90 days, are
  deleted when their owner makes a new key; the list shows active keys and those of the last 30
  days.
- **Docs.** `GET /v1/openapi-keys.json` (public) is `app.openapi()` filtered to `KEY_ROUTES` and the
  two public routes scripts need (`/v1/metrics`, `/v1/screener/columns`), with only the schemas they
  reference: the parameters, bodies and types are generated from the app, never written by hand. The
  words are not the developer docstrings: each route's summary and description for API users (what
  it returns, its parameters) are in `api_key_docs.py` (`ROUTE_DOCS`), the scope is added as the
  description's last paragraph, and every other description (docstrings, parameter and model notes)
  is dropped. `test_api_keys` fails if the public spec names a table (`silver.`, `gold.`, `ops.`,
  `bronze.`), a migration or its number, a file, a finding or ticket number or other developer
  notes, and if a key route has no words. A new key route needs its entry there. The web app's
  "Using the API" page (`#/api`, public) renders it; a one-file Python client is in
  [clients/python](../../clients/python/README.md).
- **Metrics.** `tributary_api_key_requests_total{result}`: ok, invalid, limited_minute,
  limited_day, refused_route, refused_scope, unavailable.

```bash
curl -H "Authorization: Bearer $TRIBUTARY_API_KEY" \
  "https://tributary.lucasgroves.dev/api/query/v1/companies/0001045810/financials?metrics=revenue"
```

Tests: `test_api_keys.py` (routes with an in-memory store that keeps the real one's rules: shown
once, the list, the cap, a sandbox refused, one 401 for unknown, malformed, one-character-off,
revoked, expired and disabled keys, the user only from the key's row whatever a parameter or
header says, another user's data and saved work unreachable, the key only from the Authorization
header, a read key can't write, every signed-in route outside `KEY_ROUTES` refuses a write key,
limits with Retry-After, the key, its hash and parts of either in no log record and no later
answer, the generated OpenAPI) and `test_api_keys_db.py` (on the app schema as the tables' owner:
forced RLS and the hash-only lookup, revoked/expired/disabled/older-than-the-password keys refused,
the limits and Retry-After, a slow clock, limits and the cap across two instances at once, a key
against the real saved-work store, and with `TEST_DATABASE_URL` a key behind an allow-all
authorizer reading only what RLS gives its user).

## Connected apps (OAuth)

MCP phase 3: a user adds Tributary to claude.ai, ChatGPT or another MCP client by its URL
(`https://tributary.lucasgroves.dev/mcp`), signs in at Tributary, approves the app on a consent
screen, and the app reads Tributary as them with no key to copy. The Query API is the OAuth 2.1
authorization server (it has the users and the sign-in); the MCP server is the resource server.
`oauth.py` and `client_metadata.py` (their docstrings are the spec), app migration 025, web
`src/connect/`. Built against the MCP authorization spec of 2025-11-25 (mcp 2.3.0 also speaks
2026-07-28, which changes nothing here).

- **Discovery.** `/mcp` without a credential answers 401 with `WWW-Authenticate: Bearer
  resource_metadata=".../.well-known/oauth-protected-resource/mcp", scope="read"` (RFC 9728); that
  document (the MCP server's) names `resource` (the URL exactly as users type it) and one
  authorization server, the site's origin (`OAUTH_ISSUER`, no path, so its metadata is at
  `/.well-known/oauth-authorization-server`, RFC 8414). nginx routes both, and `/oauth/*`; every
  other `/.well-known/` path is a 404, never the app's HTML. The metadata says S256 only
  (`code_challenge_methods_supported`, which clients must find), `none`, `client_secret_basic` and
  `client_secret_post`, `client_id_metadata_document_supported: true`, a registration and a
  revocation endpoint, scope `read`, and `authorization_response_iss_parameter_supported`
  (RFC 9207: `iss` is on every authorization answer, success and error; ChatGPT uses its stable
  redirect URI only then).
- **Clients, two ways.** (1) Client ID metadata documents: `client_id` is an https URL; the
  server fetches the JSON (`client_id` must equal the URL, 1-10 redirect URIs that pass the
  redirect rule, a name) and caches it in `oauth_clients` for its `max-age`, 5 minutes to 24 hours
  (a failed refresh keeps a copy up to 7 days). The URL arrives unauthenticated, so the fetch is
  webhooks.py's SSRF rules (a host name, port 443, every address public, the connection pinned to
  the address checked, no redirects, 8 KB, 5 s on a worker thread), 20 fetches per address and 200
  per replica each 10 minutes; cached documents cost nothing. claude.ai (and Claude Code) and
  ChatGPT pick this when the metadata advertises it with `none`, and treat it as a public client.
  (2) Dynamic registration (RFC 7591), the fallback: JSON read by hand, the same redirect rule,
  grant types `authorization_code` (+ `refresh_token`), response type `code`, a name cleaned of
  control and format characters (at most 100). `token_endpoint_auth_method` defaults to
  `client_secret_basic` as RFC 7591 says: such a client gets `trs_` + 32 bytes, shown once, kept
  as SHA-256, and must present it (Basic or in the body). 30 registrations per address and 300 per
  replica an hour (claude.ai registers from a few addresses; most will use documents). A
  registration never used is deleted after a day, a used one 60 days after its last use (a refresh
  token can't outlive 30). The prune can't see grants (forced RLS), so it goes by `last_used_at`,
  which approval and every token exchange write.
- **Redirect URIs.** https (any host), or http on `localhost`, `127.0.0.1` or `[::1]` (apps on the
  user's computer, Claude Code); no fragment, user info, spaces, backslashes or IPv6 zone; nothing
  else (javascript:, data:, custom schemes). An authorization request must name one of the
  client's exactly, except that a loopback URI's port may differ (RFC 8252 7.3; Claude Code picks a
  port per session; for `localhost` too, as Claude's docs ask).
- **Authorize.** The client and redirect URI are checked first; a problem with either never
  redirects (Tributary's own page, `/#/connect?error=client|redirect_uri|unavailable`). Then, back
  to the app with `error`, `state` and `iss`: a repeated parameter or a `state` over 1,024
  characters (`invalid_request`), `response_type` other than `code`, PKCE missing or not S256 (plain
  is refused), a `resource` that isn't this MCP server's (`invalid_target`; compared canonically:
  scheme and host case, default port, trailing slash). `resource` absent means this server.
  Scopes: only `read` exists; others asked for are ignored and the token answer says `read`.
  Nothing is stored: the request (client, redirect URI, challenge, state, resource, a nonce's hash,
  10 minutes) is sealed with HMAC under a key derived from the JWT secret with its own label (no
  new secret), and the browser goes to `/#/connect?request=<sealed>` with the nonce in an HttpOnly,
  Secure, SameSite=Lax cookie for `/api/query/v1/oauth/` (the GitHub sign-in's pattern).
- **Consent (web).** Signed out, the sealed request waits in the tab's sessionStorage while the
  user signs in (only a sealed request, never a URL: no open redirect through the sign-in) and the
  page reopens after. `POST /v1/oauth/consent` checks the seal, expiry, the cookie's nonce and that
  the client still lists the redirect URI, and says the app's name, its publisher (a document's
  host), the redirect host (the MCP spec: shown clearly), whether it is a loopback address (a
  warning: any local program can claim a name) and `allowed` (false for a demo sandbox).
  Approve does the same checks, refuses a sandbox (403; a CHECK too) and more than 25 live
  connections (409), then in one transaction as the user stores a grant (whose `consent_hash`, the
  nonce's, is unique: a request is approved once) and a code (60 s, single use, bound to the
  grant, so client and user, the redirect URI and the challenge), and answers the redirect (code,
  state, iss); Deny answers access_denied. Both clear the cookie. The consent routes take the user
  only from the signed-in bearer token (never a cookie, a key or an app's token), so a forged
  cross-site request has nothing to ride on, and the cookie means a victim can't approve a request
  someone else started (a link to it fails in their browser). The web follows the answer only to
  https or a loopback http address. Grants that never got a token, or whose tokens all expired, are
  revoked when the user next approves; revoked ones are deleted after 30 days.
- **Tokens.** `POST /oauth/token`, form-encoded, parsed by hand (secrets: never pydantic), each
  parameter once, 16 KB. `authorization_code`: the code is spent on its first presentation whatever
  follows (an attempt with another client, redirect URI or verifier burns it); a second
  presentation revokes the grant and everything it issued (RFC 6749 4.1.2). Then the client, the
  exact redirect URI, `S256(code_verifier)` and `resource` must match. `refresh_token`: rotated
  every time (OAuth 2.1 for public clients; the new pair in the same answer); a used one presented
  again revokes the grant (reuse detection: someone else has a copy), and another client's is
  refused and spent. Access tokens `tro_` + 32 random bytes, 1 hour; refresh `trr_` + 32, 30 days;
  opaque, kept as SHA-256 + the first 8 characters, like API keys. Errors are RFC 6749's
  (`invalid_grant` for any bad code or refresh token, so Claude's refresh logic reads them;
  `invalid_client` 401). `POST /oauth/revoke` (RFC 7009) revokes the token's grant for its own
  client; 200 for anything else.
- **Using a token.** `current_user` routes `tro_`/`trr_` to `OAuthAuth.user`: one app-DB
  transaction finds the access token by hash (`token_holder` policy), then as its user the live
  grant (not revoked; a password account not disabled and the grant made after its last password
  change) and counts the request (`oauth_usage`, the API-key limits per grant: 60 a minute, 10,000
  a day, 429 with Retry-After, `X-RateLimit-*`). The grant's resource must be this MCP server's.
  Then the route must be in `api_keys.READ_ROUTES` (default deny: anything else, the account
  routes, writes and the portfolio among them, answers 403 "connected apps can't use this route"),
  and the request is the web app's: OpenFGA, then RLS as that user. One 401 for unknown, expired,
  revoked and malformed tokens; a refresh token is never an access token. `/v1/me` adds
  `connected_app` (name, scopes, expiry). agent-api refuses `tro_`/`trr_` (403), like keys.
- **Audience.** Tokens are issued only for the MCP server's URL. The MCP server forwards the token
  to the Query API, which is its own backend and the token's issuer (not a third party, so not the
  spec's forbidden token passthrough); the Query API checks the grant's resource and takes the
  token only on read routes, so used directly it can do nothing a read API key can't.
- **Settings.** `GET /v1/oauth/connections`: one row per app with a live grant (a refresh token
  unused and unexpired): name, publisher, redirect hosts, first connected, last used. `DELETE`
  revokes every grant of that app for the user at once; its next request is refused (and the MCP
  server answers 401, so the app asks to sign in again).
- **Metrics.** `tributary_oauth_events_total{event,result}` (register, document, authorize,
  approve, deny, token, refresh, revoke, use). Logs carry user, client key and grant ids and short
  codes, never a code, token, secret, verifier, state or document.

Tests: `test_oauth.py` (the adversarial list: a code twice, for another client, a redirect URI
one character off, a missing, wrong or plain PKCE verifier, a token for another resource at
authorize, token and use, a refresh token reused or another client's, Disconnect and revocation,
every non-read route and the consent and account routes refusing an app's token, keys refused on
consent, a demo sandbox refused, unregistered redirect URIs and unknown clients never followed,
CSRF on consent (no cookie, another request's, a forged or expired seal, approving twice),
registration refusing javascript:, data:, non-loopback http, fragments and bad metadata, rate
limits, nothing secret in a log or a later answer, one user's token never reaching another's
datasets, saved work or companies, nor anyone's portfolio, the nginx routes),
`test_client_metadata.py` (which URLs are fetched, private addresses never connected to,
redirects, content types, size and time limits, the document's checks) and `test_oauth_db.py`
(forced RLS and hash-only lookups, a code and a refresh token presented twice at the same moment,
the password-account rule, the sandbox CHECK, one approval per consent, the grant cap, the prune
never touching a used client, limits across two instances).

## Connect your data

Share prices can't be shown publicly: market-data vendors license them for personal use, not
redistribution. So each user connects their **own** market-data API key; the Query API fetches
end-of-day prices with that key, stores them for that user only and shows them only to that
user. There is no shared price cache across users (`connections.py`, `keybox.py`,
`providers.py`, `valuation.py`, app migration 011).

**Off unless `DATA_CONNECTIONS_KEY` is set.** Without it `GET /v1/connections` answers
`{"providers": [], "connections": []}` (the web app asks on every load; a 404 there was an error
line in every visitor's console), every other route below is absent (404), and the web app hides
the feature, so deploying the code changes nothing. A malformed value stops the API
at start (never a silent "off"). It needs `APP_DATABASE_URL`.

**Provider: Tiingo** (end-of-day daily prices, US equities). Chosen because its developer guide
explicitly covers this model: software that requires each user to supply their own Tiingo API
token, without contacting Tiingo, as long as the software does not redistribute the data and
Tiingo is clearly attributed as the source (every price view and chart footnote names it). Free
plan (as published by third parties; check Tiingo's pricing page): 50 requests/hour,
1,000/day, 500 symbols/month. Others considered:

| Provider | Why not first |
|---|---|
| Financial Modeling Prep | terms restrict a key to the individual's own use and prohibit "enabling" others' use of the services; a key used by a third-party server is a grey area |
| Massive (formerly Polygon.io) | individual plans are personal, non-business use; no statement on third-party software holding the key |
| Alpha Vantage | free tier 25 requests/day; adjusted daily series is premium |
| Finnhub | daily candles moved to paid plans |
| EODHD | free tier 20 calls/day |
| Yahoo | no official API |

**Verify before launch** (terms change; this was read on 2026-11-02 from tiingo.com's
documentation, the developer appendix and third-party summaries, not a lawyer's review):
(1) Tiingo's current Terms of Service still allow a user's own token in third-party
server-side software, with the attribution wording they require; (2) the free plan's limits
above; (3) `Authorization: Token <key>` header auth and the metadata endpoint used to validate
a key (`GET /tiingo/daily/SPY`); (4) re-record the test fixtures from the live API once
(`tests/fixtures/README.md`: today they follow the documented shape).

**Keys at rest** (`keybox.py`): envelope encryption with AES-256-GCM (Python `cryptography`).
`DATA_CONNECTIONS_KEY` = one or more `<key id>:<base64 of 32 random bytes>`, comma-separated,
newest first. Per save: a fresh random 256-bit data key encrypts the API key (12-byte random
nonce); the current master key wraps the data key (own nonce). Both use associated data
`"tributary data-connection v1\0" + user id + "\0" + provider`, so a ciphertext moved to another
user's row (or provider) fails to decrypt. Stored: `key_id`, `wrapped_key`, `nonce`,
`ciphertext`, `last4`. Rotation: put the new key first in `DATA_CONNECTIONS_KEY` and keep the
old one listed; new saves use the new key, old rows still open (`Keyring.rewrap` re-wraps a row
without touching the API key; there is no bulk rewrap job). The key is decrypted only in
process, into a `Secret` (repr `Secret(***)`), straight into the provider request's
`Authorization` header: never into a URL (httpx logs request URLs), a log line, an exception
message or a response. The `PUT` body is parsed by hand (FastAPI's 422 would echo the input):
a key must match the provider's pattern (Tiingo: 20-64 letters/digits), bodies over 1 KiB are
refused with 413, then ONE provider call validates it; a refused key is not stored.

**Prices** (app DB `market_prices`, `market_price_fetches`): fetched on demand when the user
opens a company's Price tab, valuation, or a chart with a price layer. A (user, company) is
refreshed at most once per US Eastern day: the first fetch asks for 10 years, later ones from
10 days before the newest stored day (catches the provider's corrections). The ticker is the
company's current SEC ticker (alphabetically first if several). Per-user limits, in process
(per replica): 30 provider calls and 5 key saves per hour; over the limit, or when the provider
fails, the stored prices are served with `stale: true` and a `warning`. A key the provider now
refuses answers 409 ("reconnect"). Disconnecting deletes the key and (FK `ON DELETE CASCADE`)
every price and fetch row; deleting the user deletes everything.

**Two layers** (like every private thing here): layer 1, `require(financials)` on the company
(OpenFGA) before anything else, and the route reads only the JWT user's own connection; layer 2,
the three tables' FORCEd owner-only row-level security on `app.user_id` (every statement also
filters on it). Why the app DB and not the tributary DB: prices are per-user private data, like
saved work, so they live next to `users` with the same owner-only policy, cascade with the
user and the connection, and never mix with the shared, catalog-wide analytics tables (whose
RLS is per company, not per user). The valuation joins them in Python: gold through `Store`
(as `query_api`, RLS), prices through `AppConnections` (owner RLS).

**Valuation** (`valuation.py`; latest close × latest gold figures, each with its own date):

| Figure | Formula |
|---|---|
| Market cap | close × `shares_outstanding` (latest reported) |
| P/E | market cap / TTM `net_income` (net income ≤ 0: not meaningful) |
| P/S | market cap / TTM `revenue` |
| EV | market cap + `net_debt` (long-term debt incl. current − cash − short-term investments) |
| EV/EBIT | EV / TTM `operating_income` (≤ 0 or no net debt: not shown) |

P/E here is market cap over TTM net income (the Price tab, off on hermes); the model's is price over
diluted EPS. The two differ by the diluted vs outstanding share count and preferred dividends, and
each page says which it uses. The close used is the newest within 14 days.
A company with several share classes (several current tickers) prices one class against the
total share count; the response lists them in `share_classes`.

| Env | |
|---|---|
| `DATA_CONNECTIONS_KEY` | master key(s), `k1:<base64 32 bytes>[,k0:…]`; unset = feature off |

Outbound: the provider adapters' hosts only (today `api.tiingo.com`) over HTTPS (Helm
`uses: market-data`). Metric: `tributary_market_data_calls_total{provider,kind,result}`.
The agent has no price tool: its citation contract has no shape for licensed data.

## Your data

B2 of the core plan: "you bring the data, Tributary brings the analysis and its own data". This
batch is datasets (B2c) and own metrics (B2d), owner-only. Organisation sharing and own files are
designed below and come next.

**Storage** (tributary migration 100). `userdata.datasets` (name, title, fields, units, currency,
`known_from`, counts, `bytes`) and `userdata.rows` (`dataset_id, user_id, company_id, day,
known_at, vals numeric[]`, PK `(dataset_id, company_id, day, known_at)`), beside gold so formulas,
the screener and a later SQL workspace (B3a) join them in one query; `userdata.series` is the same
one value a row for that workspace. Wide rows, not one row a value: the densest file allowed
(180,000 rows of 48 fields, 8.7M values) is ~100 MB as arrays against ~1 GB as single values, and
stores in ~7 s end to end (measured locally, the full upload). In every backup: unlike gold, none
of it can be rebuilt.

**Access.** Forced row-level security on all three tables, policies `TO query_api` keyed on
`app.user_id` (USING and WITH CHECK), so a session that hasn't named the user reads and writes
nothing, the owner's login included; a row's foreign key carries the user id, so it can't hang off
another user's dataset. Every route also filters on the JWT `sub` (or the API key's row). A
dataset's companies are matched by public identity only, and reading one's own rows needs no tier:
nothing about Tributary's data is revealed by them. A formula or metric naming a dataset looks it up
under the caller's RLS only: another user's name reads as "You have no dataset", suggestions come
only from the caller's names, and names reach SQL only as a bound dataset id and field position.
Tests: `tests/test_datasets_db.py` (two users through every route, SQL as `query_api`, API key
scopes, sandboxes, names as SQL) and `test_datasets_csv.py`.

**The file** (`datasets_csv.py`). Read by hand, two passes over the decoded text (a check that
keeps one small key a row, then the values for storing), so a 20 MB file costs ~150 MB at worst;
one file at a time per process (`BoundedSemaphore`), and the pod's limit is 512 MiB. A non-number
in a field refuses the whole file: values are numbers only, so nothing a spreadsheet would run
(`=cmd`) or a reader would follow is ever stored, and an answer quotes no cell (rows and columns
only; the web reads the header itself to offer the columns). A publication column is used only
when the upload names it (a guess would decide what was known when).

**Point in time.** `known_at` = the declared publication date (never after the upload day), else
the upload day in US Eastern, as B1 dates filings. As of D a row counts from `known_at <= D`, the
latest version per (company, day) wins. Append mode inserts a row only when it differs from the
version known before it (numeric equality), so a re-upload of an unchanged file adds no versions and
a corrected value becomes a later one; replace mode starts the history again (honest, if lossy:
nothing is ever read before it was known).

**Formulas** (`formula/compile.py`). Dataset inputs are a second branch of `keyed` over
`userdata.field_points`, which labels each day with gold.financials' own fiscal (from the
company's fiscal year end) and calendar (`day - 35`) rules: a dataset of period ends lines up with
Tributary's quarters, fiscal or calendar, and the latest day in a quarter counts (as for gold's
rows). A field is never summed into a TTM (`ttm()` and the TTM view read it as given). Money is in
the dataset's currency; `_input_currencies` refuses mixing it with another. A formula with no dataset
compiles to exactly the SQL it always did.

**Own metrics in the screener** (`screener.py`, "Own metrics"). Evaluated at read time, at most 5 a
screen: per company, each input's latest reading (078's stored figures through
`gold.screen_reading`, or as of a day `gold.latest_reading`) or the latest day of the dataset
field, then the formula over the comparable values (k's rule: no n/m, n/a, old, stale or other
currency), so a reading that isn't a value never makes one. Sorts and filters take it like any
column (the ranked stage reads it for every company only when it sorts or filters). No ticker (each
row is its own company) and no lag (only the latest figures are read). Materialising them is the
fallback if a sort over the catalog grows slow.

**Limits and why.** The plan's: 20 MB, 200,000 rows x 50 columns a file, 50 datasets and 200 MB
(of uploads, counted as sent) per user, 10 uploads an hour (plus 20 previews), 20 metrics. Added:
`USER_DATA_SPACE_MB` (default 4 GB of rows on disk across everyone; past it 507 "no room", a number
never shown) because the server is one home disk and anyone can sign in with GitHub. Demo
sandboxes can't upload (a day-long anonymous user, like webhooks); they can save metrics.

**Deleting an account.** Nothing deletes GitHub or password accounts automatically (only sandboxes
expire, and they hold no datasets). If the owner deletes one, delete its datasets too, as
`postgres` (or `SET ROLE query_api` with `app.user_id` set to it): `DELETE FROM userdata.datasets
WHERE user_id = '<id>'` (rows cascade).

### Next: organisation sharing (B2a, designed, not built)

- App DB (a new migration): `uploads (upload_id uuid PK, owner_id → users, kind 'dataset' | 'file',
  org_shared bool, REPLICA IDENTITY FULL)`, one row per dataset or file, written by the Query API in
  the dataset's transaction (two databases: the app row first, the userdata row after, a reconcile
  sweep deleting app rows without data); streamed by CDC (Debezium `table.include.list`).
- OpenFGA: `type upload` with `owner: [user]`, `shared_org: [organization]`, `define viewer: owner
  or member from shared_org`; written only by authz-sync from the CDC topic (the model test in
  `authz/`; `make authz` re-applies the model; nothing by hand).
- Postgres mirror: `authz.upload_viewers(user_id, upload_id)` written by authz-sync like
  `user_access`, and `authz.readable_uploads()` (plain SQL, one SELECT, like readable_companies);
  `userdata.*` policies become `dataset_id IN (SELECT u FROM authz.readable_uploads() u)` for SELECT,
  owner-only for writes.
- Routes: every read `require(user, "viewer", "upload:<id>")` first; writes stay owner-only; a shared
  dataset reads in formulas as `org.<dataset>.<field>` (another namespace, so a member's own names
  never collide). Adversarial tests: a member reads, an ex-member stops within the propagation
  bound, a non-member gets the same 404, writes refused.
- Owner's step on hermes: none beyond the deploy (the model is applied by the existing authz job);
  CI: the propagation suite gains the share/unshare timing.

### Next: own files (B2b, designed, not built)

- A new `upload-parser` service (its own Deployment, `services/upload-parser`), consuming Kafka
  `uploads.received` (key: upload id; idempotent on it; at-least-once like every consumer), with
  CPU, memory and time limits and no egress (a NetworkPolicy allowing only Postgres and Kafka).
  The Query API stores the original bytes (gzip `bytea STORAGE EXTERNAL`, 20 MB) and an outbox row in
  one transaction, like documents; the parser sniffs magic bytes (PDF, DOCX, HTML, TXT, MD only),
  caps pages and characters, guards against zip bombs, extracts text (pypdf, python-docx, the
  parser's HTML text) and writes `userdata.passages` (offsets + tsvector, GIN) by the filings'
  passage rule. Search gains `include=mine`; citations verify like filings (a quote inside the
  stored text); served back only as attachments (octet-stream, CSP sandbox). Shared files are
  untrusted text for every reader's assistant (prompt injection), like filings.
- Owner's steps on hermes: a SCRAM user `upload-parser` and its secret (sops), its entry in
  `deploy/helm/platform/files/kafka-acls.yaml` (read `uploads.received`, its consumer group), the
  Deployment and NetworkPolicy in the Flux release, and the ToS line on uploaded content. The
  assistant reading own files is a tool-schema change (replays re-recorded: money): MCP first.

## Tests

`pytest services/query-api` (install with `pip install -e 'services/query-api[test]'`).
`test_api.py` and `test_formula_api.py` use a fake authorizer and store; `test_formula.py`
covers the formula grammar, checks and compiled SQL; `test_formula_db.py` evaluates formulas
over real gold rows (PepsiCo, Coca-Cola, Apple) with both permission layers (needs
`TEST_DATABASE_URL`); `test_screener.py` and `test_ui_api.py` cover the UI routes with fakes
(including stores that return values for every company, to prove layer 1 nulls them);
`test_github.py` covers GitHub sign-in with a fake GitHub (state tampering, expiry, the
cookie nonce, error redirects, the fragment token, the caps) and `HttpGitHub` over
GitHub-shaped responses (never GitHub itself); `test_github_db.py` runs it on the real app
schema (`APP_TEST_DATABASE_URL`); `test_passwords.py` covers password accounts with fakes
(scrypt round trip and parameter encoding, bounds, one scrypt per attempt and one 401 for
every refusal, lockout and reset, the per-address limit, bodies never echoed, nothing secret in
any log record, disable and set-password ending sessions, the per-account assistant cap, the
CLI's password prompt) and `test_password_accounts_db.py` on the real app schema (`create` in
one transaction, the owner commands, lockout rows, the account's own cap beside a used-up
demo day; `APP_TEST_DATABASE_URL`);
`test_ui_db.py` runs expected dates, recaps, flags and peers on real Postgres (and the status
functions of 026 and 028 as query_api, which still can't read the tables behind them) and
`test_watchlist_db.py` the app-database watchlist (`APP_TEST_DATABASE_URL`); `test_rls.py` wires the API to an authorizer that
allows everything and checks that row-level security alone still hides ungranted rows, and that
a public catalog is readable only with a user id, within the user's tiers, while private grants
stay per user (needs `TEST_DATABASE_URL`); `test_authorizer.py` checks which OpenFGA calls
`access()` makes (never ListObjects over a public catalog). Connect your data:
`test_keybox.py` (round trip, a ciphertext moved to another user or tampered fails, rotation,
nothing prints key material), `test_connections.py` (routes absent without the master key, the
key never in a response or any log record, forged and oversized input refused before any
provider call, another user can't see my connection or prices, layer 1 before the provider,
once-a-day refresh, rate limits, disconnect deletes the prices, valuation formulas; the real
Tiingo adapter over `httpx.MockTransport` with `tests/fixtures/`, never Tiingo itself) and
`test_connections_db.py` (the three tables' forced owner RLS for another user and for no user,
WITH CHECK, cascades, checks; `APP_TEST_DATABASE_URL`). Filing alerts: `test_webhooks.py` (every
URL and address refusal, a rebound name refused at send time with nothing sent, the connection
going to the checked address, redirects and errors as codes, size caps, the derived secret and the
signature), `test_alerts.py` (material 8-Ks, key figures, red-line checks and evaluation, figures
stripped without access, the webhook form refusing `http://169.254.169.254` and private addresses
before anything is stored, strict bodies), `test_alerts_db.py` (forced RLS on all six tables, binding
the owner; one user can't read, mark, change, test, rotate, delete or see the deliveries of another's
alerts and webhooks; the secret never in a later response or a log; the job end to end over a fake
index: follow dates, forms, routine 8-Ks skipped, 7.01/8.01-only 8-Ks only when asked, pending then
ready with red lines, idempotent runs, retries after backoff, email only with a verified address,
a stalled webhook not starving the user's others, stalls across runs, each user's fair share of the
send budget), `test_alert_filings_db.py` (the job's
index query as query_api without a user) and `test_alert_email.py`.

The rest, by feature: `test_catalog_queries.py` (no cross-company route passes a catalog-sized id
list into SQL), `test_auth.py` (JWTs: signature, expiry, the secret's length) and
`test_telemetry.py` (metrics, request ids, log fields), `test_sandbox.py` / `test_sandbox_db.py` (demo sandboxes and the assistant quota, with fakes and on
the app schema), `test_views.py` (views with fakes; `test_views_db.py` on the app schema),
`test_reports.py` (report routes), `test_research_api.py`, `test_changes.py` and
`test_changes_api.py` (What changed and search; `test_changes.py` over production texts in
`tests/fixtures/changes`), `test_events_api.py`, `test_releases.py`, `test_release_tables.py`
(the grids over real releases' stored tables) and `test_announcements.py` (earnings and events over
real releases and 8-Ks), `test_notes_api.py` and `test_callouts.py`
(data notes, statement callouts), `test_components.py` (reported vs standardised),
`test_peers.py` and `test_sectors.py` (peers, the sector mapping against every SIC code),
`test_insiders.py`, `test_text_kpis.py` (each rule on real text), `test_percent_change.py` (the one
percentage-change rule), `test_per_share.py` (splits, the derived fiscal Q4 and TTM over
`tests/fixtures/per_share`) and `test_readings_db.py` (035's and 069's readings, 036's annual
per-share figures and the currency rules on real Postgres). Fixtures:
[tests/fixtures](tests/fixtures/README.md).

## Filing alerts

F6 (Phase 9 E, #154): when a company a user watches or analyses files a 10-K, a 10-Q or an 8-K
with a material item, the user gets an alert in the app (the bell, the Alerts page, the Monitor
step) and, if they add one, at a webhook (Discord, Slack or any https endpoint), with the key
figures and their red lines evaluated on it. Rules are `alerts.py`'s docstring; storage is app
migrations 016 and 017 (owner-only, forced RLS, not streamed).

- **Who follows what.** The watchlist (from the day a company was added) and each analysis
  project's company (from the day the project was made). Per company the user can turn any of the
  three forms off, and turn on 8-Ks under 7.01 / 8.01 alone (`other_8ks`). Watching grants nothing:
  figures and red lines are read as the user, through OpenFGA and RLS, or not at all
  (`figures_status: no_access`).
- **What alerts.** Originals only. An 8-K alerts when it has a material item: results (2.02), a
  deal, debt, leadership, an impairment, non-reliance, a delisting and so on. Routine items alone
  never alert (5.07, 5.08, 9.01: `events.ROUTINE`), and by default neither do 8-Ks whose only items
  are 7.01 (Regulation FD: presentations, press releases) and/or 8.01 (Other events): the owner's
  default of 2026-11-09 (`OTHER_8K_ITEMS`). `PUT /v1/alerts/settings/{id}` with `"other_8ks": true`
  turns those on for one company (app migration 017; absent from the body = unchanged, so an older
  web app's save keeps it; settings answer `other_8k_items` so the web app knows it may offer the
  choice). Rows saved before 017 read false. An 8-K that doesn't alert is kept `skipped` (never
  shown; `detail.quiet` for a 7.01/8.01 one), so turning the choice on applies from then on. Its
  items come from the filing index, else the parsed item headings (filings tier). A 10-Q or 10-K
  waits until gold has its figures (its recap cites the filing),
  then shows revenue with its change on a year earlier, gross (else operating) margin, and diluted
  EPS (net income for a 10-K's year); after 3 days without them it shows without.
- **Red lines.** A formula in the [formula language](#formulas) (catalog metrics, + - * /, lags,
  `ttm()`, `abs()`; no ticker: it reads its company), a view, `<`, `<=`, `>` or `>=`, and a constant.
  Compiled like a chart formula (bound parameters only) and run as the user. Evaluated at the
  filing's period on each 10-K/10-Q, and on demand on the latest figures (`?evaluate=true`). A red
  line describes trouble: crossed means the alert says so. Example, measured on the screenshot
  harness: `(receivables / receivables[-4q] - 1) - (revenue / revenue[-4q] - 1) > 0.10` on NVIDIA-like
  figures gives 26.2 points, crossed; `gross_margin < 0.70` (TTM 71.2%) clear. A red line on an
  amount says its `unit` in the company's currency (057: "CNY"), so messages and the web word it
  "CNY 996.3B", never "$"; key figures in a message are in their unit too ("€2.1B", "€1.22 a share").
- **How alerts are made: a database poll, not a Kafka consumer.** `query-api-alerts`
  (`alert_job.py`) is a CronJob every 10 minutes. A filing reaches `silver.filings` within seconds
  of the feed, but what an alert says arrives later from elsewhere (an 8-K's items with the nightly
  submissions load, a 10-Q's figures with companyfacts), so a consumer would wait and come back to
  the database anyway, and it would need its own SCRAM user, ACL entry and a secret only the owner
  can create on hermes. Each run re-reads the last 3 days of the index and inserts with ON CONFLICT
  DO NOTHING (one alert per user, filing and company; one delivery per webhook and alert), so a
  missed or repeated run loses or doubles nothing; alerts older than 180 days are deleted. A user's
  `alert_checks` row (the "last checked" the bell, the alerts page, settings and the Monitor step
  show) is rewritten only when something changed (the newest filing date, alerts made or made
  ready) or it is an hour old (`CHECK_EVERY`), and each run is recorded once in `alert_runs` (app
  migration 018): "last checked" is the newer of the two, the run's only when it checked every user
  it planned (none failed or deferred). Cost per run: one short app-DB transaction per
  user who follows something (a handful of statements), one filing-index query per 50 followed
  companies (13 ms on hermes for 50 companies, index scans only, measured 2026-11-09), then a recap
  and the red lines only for the filings that just arrived. One pod for a few seconds every 10
  minutes; no SEC requests; no Kafka.
- **Webhooks** (`webhooks.py`, its docstring is the spec). https only, port 443, no user info, no
  IPv6 zone, an ASCII path, no internal names; the name is resolved as an absolute name (no search
  domains: a cluster's short service names don't resolve) and refused if any answer is private,
  loopback, link-local (169.254.169.254), shared, reserved, multicast, site-local, or an IPv6 form
  of one (mapped, NAT64, 6to4, Teredo), when saved and again before every send, and the request
  goes to the address just checked (no rebinding). Redirects are never followed. 3 s per socket
  operation and a hard 8 s for the whole send, the name's lookup included (it all runs on a worker
  thread and the socket is shut down at the deadline, so a slow resolver or an endpoint trickling
  bytes can't hold the job: tests do both, one over a real socket; past the deadline nothing is
  connected or sent, `dns_timeout` if the name hadn't resolved), 16 KiB body, 4 KiB of the answer
  read; any failure is a short code. Each request is signed: `X-Tributary-Signature: v1=` HMAC-SHA256 of
  `timestamp.body` with the webhook's secret, which is derived from the JWT secret, the webhook id
  and a random salt (never stored, shown once on create or rotate, never logged; rotating the JWT
  secret changes them all). The URL is stored (forced RLS) and returned masked. Delivery log with
  retries after 5 min, 30 min, 2 h and 6 h, then failed; errors are codes. The job sends after
  every user's alerts are made, users in a random order, each with a fair share of the 240 s
  budget (what's left over the users left, so time one doesn't use goes to the next), 10
  deliveries per user per run taken in turns across the user's webhooks (one webhook's backlog
  can't fill the batch), nothing started after 240 s. A webhook that stalls (no answer in time, a
  name that doesn't resolve or resolves too slowly, no connection, TLS, or a name that now
  resolves to a private address, refused at send time) is skipped for the rest of
  the run; after consecutive stalls it is left out of later runs for 30 min, 2 h, then 6 h each
  (app migration 017, `stalls` / `stalled_until` on the webhook, shown on the settings page), and
  anything it answers, a test that arrives or turning it off and on clears that; its deliveries
  stay due. A slow, dead or hostile endpoint delays only its owner. Each send is recorded as soon
  as it's made, and a retry sends figures only while the user can still read the company (layer
  1 again).
  Making alerts also runs users in a random order within 240 s; a user not reached waits for the
  next run (the 3-day window covers it). Webhooks need a permanent account (GitHub or a
  password account): an anonymous demo sandbox gets a 403, so a visitor can't make the server post
  to a URL of their choosing. The Helm network policy (443 to public addresses only) is a second
  layer under these checks.
- **Email** (`alert_email.py`): a provider interface, off. `ALERT_SMTP_HOST` + `ALERT_SMTP_FROM`
  (any SMTP relay, TLS; `ALERT_SMTP_PORT` default 587, `ALERT_SMTP_USER`, `ALERT_SMTP_PASSWORD`)
  turn a provider on in the job, but a user also needs an address they
  proved they own and none is stored yet, so nothing is sent; the settings say email isn't set up.
  The network policy opens only 443, so SMTP also needs `alertEmail.enabled` in the Helm values
  (`allow-smtp`, port 587 by default; deploy/helm/tributary README).

## Saved screens that alert

Direction A ("alerts on holdings (done), saved screens that alert"): a user watches a saved screen and
hears, after the nightly figures land, which companies entered or left it and which crossed a line
they set. Rules: `watches.py`'s docstring; the pass: `watch_job.py`; storage: app migration 024.

- **A saved screen is the workspace item it always was.** Companies has saved screens as workspace
  items of kind `screen` since Phase 6 (owner-only, forced RLS, listed in the sidebar's workspaces,
  renamed and deleted there), so a watch points at one (`(item_id, user_id)` references the item and
  goes with it) instead of a second kind of saved screen. The watch keeps the screener columns the
  page showed when it was saved (`columns`: a company with no figure in any of them isn't listed, the
  screener's rule), since those are a per-user view, not part of the screen. Limits: 20 watches a
  user, 5 lines a watch, 500 companies a screen (`too_broad` past it: a broader screen alerts nothing,
  its ids aren't stored), 20 companies listed an alert.
- **A seam for saved SQL queries (B3b).** `watches.source` is `'screen'`; a saved query (a notebook's
  SQL cell) would be another source with its own reference columns and route
  (`PUT /v1/watches/query/{item}/{cell}`), giving `watches.Snapshot` (company ids in it, the lines'
  values). The diff, the caps, the storage, the alerts and their delivery stay as they are.
- **When.** The alerts CronJob (every 10 minutes) runs the pass between making filing alerts and
  sending, so a screen alert's webhooks go out in the same run, and needs nothing new on the cluster
  (no CronJob, no role, no env). A watch is due when `ops.figures_landed_at()` (tributary 110: the
  newest coverage run, the bulk job's last step, about 5-6 a.m. New York time) is newer than its last
  check, or 26 hours after it if the figures never say they landed, or at once when it is new or it
  or its screen was saved since. Watches get at most 60 s a run, and none starts later than 20 s after
  the filing pass's budget (the Job's 540 s deadline keeps room for the sends): one not reached waits
  10 minutes.
- **As whom.** The owner only. Layer 1 is the owner's `Access` (one OpenFGA Check on the catalog and
  small lists; down: the user is skipped, fail closed); the screen is compiled by the screener with
  `granted_only` and the owner's id list (None with the catalog open: RLS alone, never a catalog-sized
  array) and run by Store as the owner (RLS); layer 1 drops any row it doesn't allow again. Own metrics
  resolve through the owner's items and datasets. So a company the owner can't read is never in their
  screen, whoever else reads it (`test_watch_screens_db.py`, catalog closed and open).
- **Exactly the screener.** `screen_of` maps a saved state the way the web's `screenParams` and
  `/v1/screener` do (growth and margin as minimum fractions, band, one sic, exchange, filer,
  name, issue; sectors and industries as lists, a string saved before several being one); a DB test compares its members with `/v1/screener?access=financials` for the same
  screen. Lines read the screener's own values: `Screen.blank_columns` adds their columns to the query
  without changing which companies `hide_blank` lists (None: the screener's SQL byte for byte), and a
  value compares only as k<i> would (`comparable`: none for n/m, n/a, old, another currency). A line
  on a named company reads it like a comps table, in the screen or not.
- **What alerts.** Entering and leaving: the difference of the company ids with the last check's. A
  crossing: a company whose readable value was on the near side at the last check and past the line
  now (above >, below <); for "any company", only companies in the screen now. Unreadable either side,
  no crossing. Only company ids are stored (`members`, per line `near`), never a value; the alert
  keeps the value it crossed with, as read for the owner.
- **No storms.** The first check, and the first after the screen's filters, the watch's columns or
  lines, its own metrics' formulas or the owner's access change (`basis`, a hash of them), only
  records: so opening the catalog, a new grant or editing the screen never floods anyone. One alert
  per watch per check; at most 20 companies listed across its sections (lines, then entering, then
  leaving), each with "and N more". A failed check (a metric gone, a query over 5 s) keeps what it saw
  and waits for the next landing.
- **Delivery.** `screen_alerts` rows count on the bell and list on the Alerts page; each makes a
  `webhook_deliveries` row per enabled webhook (`screen_alert_id`), sent by `alert_job.deliver`
  through the same `HttpsSender`, retries and stall rules, as event `screen` with a link back to the
  screen (`/#/screen/{item}`) and to each company. Shown and sent, a company the user can no longer
  read is left out (`hidden` counts them), as filing alerts strip figures. Email: the same digest,
  once a provider and a verified address exist. Kept KEEP_DAYS like notifications.
- **Account routes only.** `/v1/watches*` and `/v1/alerts/screens` are never in `KEY_ROUTES`
  (test_api_keys ACCOUNT); no agent tool, no MCP tool.

## Statement callouts

`/financials?callouts=true` (F5, `query_api/notes.py` `callouts`, its docstring is the spec) adds
`callouts` for view `quarter`: for each base metric asked for, every quarter of its gold series (not
just the window, since a quarter's neighbours can be outside it), tested as ops.check_financials (041)
tests it:

- `outlier`: at least 10 times the larger of the quarters either side, which agree (same sign, within
  2x of each other); `seasonal` when the same quarter peaks in two other years too (the data notes'
  rule). NVIDIA's dividends: 6,047M after 243M and 242M (`factor` 24.9). Or, by 191's rule
  `scale`, a thousandth or a millionth of the smaller of them, to within 10% (`factor` under 1,
  never `seasonal`): Digital Realty's 2024-12-31 shares outstanding 336,637 between 331,347,000 and
  336,743,000 (`factor` 0.001). The data notes never call such a dip seasonal either.
- `sign`: the other sign from both quarters beside it, on 041's sign_flip metrics (costs) and operating
  cash flow (JPMorgan's swings between -$251.8B and +$147.8B). Never on the cash flow subtotals or the
  change in cash: they change sign as a matter of course.
- The newest quarter has no quarter after it, so 041 never tests it: here it is tested against the two
  quarters before it (`edge: true`). That is how a step change shows.

Each callout: `metric`, `period_end`, `kind`, `edge`, `value`, `factor` (outliers), `beside` (the two
quarters compared, with values) and `seasonal`. It says what a figure is next to, never that it is
wrong. Without `callouts=true` the answer is unchanged (the agent's `get_financials` reads it);
`test_callouts.py` checks the thresholds against 041's SQL text.

## Reported vs standardised

`GET /v1/companies/{id}/components?metric=&period_end=&view=quarter|ttm` (F5, `query_api/components.py`,
its docstring is the spec): one figure opened into what gold made it of, the FactSet/Koyfin pattern.
`require(financials)` first, then `Store.components` in one session under RLS: the figure's
`gold.financials` row, its inputs' rows at the same date, `gold.figure_facts` (migration 049) for each
row built from facts, and the derived metric's definition. One company, one date.

- `how`: `derived` (net debt, cash and investments, free cash flow, gross margin...: `components` from
  the row's stored `inputs`, each with its role `+`, `-`, `numerator`, `denominator`, its own gold
  figure and citation; a left-out input says why: `inside_cash` or `not_reported`), `ttm` (`parts`:
  the four quarters, or the year a 10-K states), `sum` (a line tagged as parts, 038), `computed`
  (gross profit as revenue less cost, 039: `parts` are the two), `ytd` (a quarter from year-to-date
  figures: the two facts), `release` (a quarter read from a 6-K results release's table, 165: no
  XBRL facts; the citation's `release` names the cell), `reported`.
- `facts` (quarter view): the fact selection, every mapped tag with a value for the period, its
  `priority`, whether it is a `line` or only part of a sum, its filing, how many `filings` stated it,
  and which gold `used`. `gold.figure_facts` is SECURITY DEFINER (query_api has two columns of
  `silver.financial_facts`) with `authz.readable_companies('financials')` as its only rule, like 036.
- Values are exact decimal strings. 404 when gold has no figure there (or RLS hides it); 422 for a
  metric `/v1/metrics` doesn't list.

`GET /v1/companies/{id}/filings/{accession}/figures` (F7a, H2): one filing's own figures.
`require(financials)` first, then `Store.filing_figures`, `gold.filing_figures` (migration 051) in the
caller's session: the filing's facts as `gold.usable_facts` reads them (signs, sums, a total's current
portion, a co-registrant's filing), the best tag per metric and period (`how: reported`, `xbrl_tag`),
and `how: computed` rows for `net_debt`, `cash_and_investments` (each balance-sheet date, 040's rule for
investments inside cash) and `free_cash_flow` (each cash-flow period), with their `inputs`. Nothing
from other filings, so it says what the cited filing gives, not what gold settled on. Empty when the
filing has no facts for that company. Same SECURITY DEFINER rule as `figure_facts`. agent-api's thesis
check compares a supported claim's computed figure with it (agent README, "Thesis checks").

## Data notes

`query_api/notes.py` (migration 023). Findings are about values, so they are not public
metadata: the company route calls `require(financials)`; `/v1/data-notes` takes the companies
from `readable()` (financials) and passes them into the SQL (with the catalog public, no list:
`Readable.ids`); RLS (`granted_financials` on `ops.quality_findings`, `ops.quality_companies`,
`gold.quarterly_financials`) filters again.

- Findings from `ops.check_financials` / `ops.check_segments` (`kind` = check name: `series_gap`,
  `overlapping_quarters`, `calendar_collision`, `annual_sum`, `impossible_value`, `sign_flip`,
  `outlier`, `segment_sum_*`, `restatement`, `mistagged_fact`, `net_debt_gap`), with `severity`
  error / warning / info and `detail` as the check wrote it (dates, filings, relative sizes; never
  values). Migration 041: `mistagged_fact` is a fact gold leaves out (`rule`
  `period_after_filing`, with `filed` and `periods`; `debt_above_liabilities`; migration 050's
  `debt_parts_scale`, current and noncurrent debt tagged at 1,000x the same filing's total, with
  `factor`); `net_debt_gap` is
  the latest balance sheet with debt and cash but no net debt (`investments_end` when an investments
  series stopped, else debt that can't carry its interest); a `series_gap` with `repeated` is the same
  quarter missing that many years, one with `reason` `release_basis` (migration 239) a fiscal Q4
  gold leaves out because a results release's table proves its nine months on another basis than
  the year (`accession_no` the release, `annual_accession` the year's report, `ratio` the nine
  months the release implies over those gold would subtract, `basis_metric` when another metric's
  table proved it), one with `reason` `sign_slip` (migration 245) a period gold leaves out and
  serves nothing for because its filings give it at one size with both signs and no figure's own
  filing confirms its sign (`twinned` true), or because the filings giving it slipped the sign of
  another period and don't confirm this one's (`twinned` false) (`accession_no` and `tag` the
  latest figure's, `figures` how many; an instant's `missing_from` is its day), one with `reason`
  `equity_basis` (migration 257) a balance sheet date gold serves assets for and leaves equity out
  of because the only figure is total equity and the pairs around it show material noncontrolling
  interests (`accession_no`
  and `tag` the latest total's), one with `reason` `recast_nine_months` (migration 264) a fiscal Q4
  gold leaves out because no filing gives its nine months on the year's basis: the annual report
  restated the year before and a later filing recast the nine months again, or (migration 265) the
  year is a reverse merger's operating company's and the nine months its shell's (`accession_no`
  the nine months' filing, `annual_accession` the year's report, `tag` the year's); each groups
  apart from the other gaps, and `sign_slip` gaps group by `twinned` too (their words differ). Since
  migration 070 a `segment_sum_*`
  finding means no set of the axis's members makes the consolidated figure within 0.5%: members that
  overlap (a parent beside its children, two cuts of one revenue) are no longer a finding.
- `derived_quarters` (company route only): per metric, how many quarters are derived from
  year-to-date differences, the period range and the latest one's filing; `computed: true` when
  they're gross profit as revenue less cost of revenue (migration 039), not a year-to-date difference.
- `companyfacts_behind`: 10-K/10-Q filings in the public index (`silver.filings`), filed on or
  after the latest filing in the company's gold rows and within the last 120 days
  (`store.BEHIND_DAYS`; companyfacts lags by days, not months), that no XBRL fact cites yet,
  unless facts-fetcher-filings has read the filing from its own XBRL (`silver.filings_read_from_xbrl`,
  migration 220): then it holds no figure Tributary reads (a commodity fund's 10-Q), and the SEC's
  data isn't behind. The companies' CIKs are looked up first and `silver.filings` is filtered on
  that array.
- `stock_split`: what a split's restatements read as, one note per split (`detail`: `split`
  "10-for-1", `reverse`, `findings`, `periods`, `metrics`, first and last period, and when it took
  effect as far as the findings show: `effective_after`, the newest restated period, and the first
  restating filing, `first_restated_accession` / `_filed` / `_form` / `_period_end` (its period of
  report from the filing index), the first on the new basis; NVIDIA's June 2024 10-for-1 reads
  "between Apr 28, 2024 and Jul 28, 2024", not May 28, 2025, its last restating filing). Needs a share count
  restated by a clean ratio and EPS by its reciprocal for the same period, and no other share count
  of that period moved otherwise in the same filing; restatements of one ratio a year apart are
  separate splits, and one across two splits counts for both, placed and dated as `notes.py`'s
  docstring says (StoneX's four 3-for-2s, AMETEK's two; Sunshine Biopharma's 1-for-10 and 1-for-20
  of 2026). Without the other side a finding stays a `restatement`, with `may_be_split`; a factor of 1,000 or 1,000,000 gets
  `unit_change`. An `outlier` the same quarter also has in two other years gets `seasonal` and
  severity info. No check is suppressed: every finding still reaches a note.
- `fiscal_year_changed` (company route only, migration 223): gold.financials labels every period by
  the year end of the company's latest annual report (014, 175), so after a change the years before
  it are cut at the new end: L3Harris' "FY2016" is the four quarters to 2016-12-30 (5,952M), Harris'
  fiscal 2016 ended 2016-07-01 (7,467M). Relabelling is the owner's call; the note says so instead.
  One note per change from `gold.fiscal_year_changes` (the rule is its migration's header), read as
  the user (RLS on gold's quarters: none for a company the user can't read). Severity info, always
  rank `note`; dated by the new end's first annual report. `detail`: `old_end` / `new_end` /
  `current_end` (MMDD), `old_first_period_end`, `old_period_end`, `old_form`, `old_reports`,
  `new_period_end`, `new_form`, `transition_period_end` / `transition_form` (the 10-KT or 10-QT
  between, else null), `quarters_before` (gold's quarter ends in the old years) and
  `example_period_end` / `example_fiscal_year` (the last of them the labels make a fiscal Q4:
  L3Harris' FY2018 is the four quarters to 2018-12-28; null when none lands on one, H&R Block's
  April years under a June end). `filings`: roles `new_end`, `transition` (the 10-KT when it is the
  first report on the new end too, cited once) and `old_end`. On hermes (2026-12-04) 248 changes at
  233 companies.
- `measuring_unit` (company route only, migration 243): the company reports in a currency of
  `gold.measuring_units` (IAS 29: ARS for periods ending since 2018-07-01, TRY since 2022-06-30), so
  each filing states every figure, earlier periods' included, in that currency's unit at its own
  period end, and gold makes nothing from two filings' figures (its quarters, TTM sums, ratios and
  growth: db/DESIGN.md 243). One note per company and currency from
  `gold.measuring_unit_companies`, read as the user; severity info, always rank `note`, no
  filings, dated by the last period end since the day. `detail`: `currency`, `applies_from`,
  `basis`, `first_period_end`, `last_period_end`. The quarters left out are each a `series_gap`
  with `reason: measuring_unit` (the filing gold would cite as `source`, the others as
  `quarter`), grouped apart from 196's gaps; a `restatement` with `measuring_unit` (the restating
  filing filed since the day: its change is the currency's inflation) ranks `minor` and groups
  apart from corrections. On hermes 13 companies (11 in pesos, 2 in lira).
- Every note has `date` (a split's first period on the new basis, else its first restating filing;
  restating or missing filing, a mistagged fact's filing, else the period end: a 2033 period mustn't
  top the list) and
  `filings` (`role`, accession, form, filed, EDGAR `filing_url` from the public index). The
  plain-language wording is the web app's (`services/web/src/company/notes.ts`).
- **Ranked, grouped, summarised (F7a, M2).** The checks cried wolf (on hermes the median company had
  34 findings, the 90th percentile 114). Nothing is dropped; instead a series' repeats are one note
  (same company, kind, metric, segment axis, rule, unit change, possible split, season: `detail`
  gains `repeats`, `first_period_end`, `last_period_end`, `periods`, and the note keeps the newest
  filings), and every note has a `rank`: `attention`, `note` or `minor`, scored from severity,
  materiality (a 5% restatement or annual mismatch, a 10x spike, an impossible value), recency (2 and
  5 years) and whether it's a headline metric; missing filings are always attention, derived
  quarters, stock-based compensation benefits (050), unit changes and seasonal peaks always minor,
  segment sums and left-out figures at most a note, a fiscal year change always a note (`notes.py`
  docstring has the table). Notes come
  attention first, then note, then minor, each newest first. Both routes add `summary` (notes per
  rank, findings behind them). On 220 random companies' real findings: median 35 findings became 15
  notes (0 attention, 1 note, 13 minor); 42 companies have anything needing attention, at most 6.

## Earnings and events

`/v1/companies/{id}/events` and `/v1/companies/{id}/earnings` (`events.py`, `releases.py`; rules
in their docstrings) put the filings an analyst reads between 10-Qs next to the figures: what the
company filed under Form 8-K since its last report, and each quarter's earnings release. Both
`require(filings)` first, then read through `Store` as `query_api`: the 8-K list and its items
are filing-index metadata (`silver.company_8ks`, migration 045, from the SEC's submissions
history; a filing too new for the nightly load shows the items the parser found in it, under
RLS), the excerpts and passages are section text under RLS on `silver.filing_sections`.

- **Events since the last report.** `since` is the period end of the latest original 10-K or
  10-Q (the last 400 days, `window: "recent"`, when there is none that recent); `events` are the
  8-K and 8-K/A filed after it, at most 25, each with `items` (`{item, title, kind}`; `kind`:
  deal, debt, agreement, leadership, impairment, non_reliance, earnings, disclosure, ...),
  `items_from` (`index` or `parsed`), `material` (false when every item is routine: a vote,
  nominations, exhibits alone), `event_date` (the 8-K's date of report), `excerpt` (the opening of
  its most material item's section after the item's heading, cited with offsets; an item that only
  says another is incorporated by reference gives way to the next), `release` (its first EX-99 exhibit) and
  `affects`. **Stale figures**: an original 8-K whose event is dated after the period end flags
  the balance-sheet figures it can change, listed once each in `stale` as of that period end with
  the events behind them: 2.01 completed acquisition or disposition (cash, debt, net debt, total
  assets), 2.03 new debt and 2.04 accelerated debt (debt, net debt, debt to equity; 2.03 cash
  too), 2.06 impairment (total assets, equity, debt to equity), 3.02 unregistered equity sale
  (shares, equity),
  1.03 bankruptcy and 4.02 non-reliance (`*`: every figure). A flag, never a recomputed figure.
- **Announced under 7.01 / 8.01** (F1b, `announcements.py`, rules in its docstring): many
  companies announce a closed acquisition or a new financing in a Regulation FD or Other Events
  8-K with a press release, without Item 2.01 or 2.03. Such an 8-K (7.01 or 8.01, never one with
  2.02: an earnings release recaps its quarter) is read at the opening of its press release and
  item text, sentence by sentence, by fixed phrases: a **completed** acquisition or disposition
  ("Completes Acquisition", "has acquired", "closed the sale of", not "agreement to acquire",
  "expected to close", "upon completion") flags 2.01's figures; a **new financing** (notes priced
  or issued, a credit facility or term loan entered, a term loan drawn; not a proposed or launched
  offering, an amendment, a buyback, a dividend or guidance) flags 2.03's. `announced` on the
  event says what was read: `kind` (deal, financing), `item` (7.01 or 8.01), `words` (the phrase
  that matched, as written), `sentence` and a `citation` with offsets into the section it came
  from. Checked on real 8-Ks (`tests/fixtures/announcements`, from production): Vertiv's Oct 26,
  2026 7.01 8-K ("Vertiv Completes Acquisition of King Environmental Services") flags; its Sep 24
  agreement to acquire the same company, its UIG agreement and plan of merger, its Oct 28 earnings
  release, United Therapeutics' $2B buyback, a dividend, BWX's launched notes offering and National
  Fuel's planned separation don't; Blackstone's, Las Vegas Sands' and TKO's priced notes do. Of
  50 more 8-Ks sampled from production's search (7.01 and 8.01 sections, Oct 1 - Nov 6, 2026), 38
  are read (7.01 or 8.01, no 2.02) and 2 flag, both rightly (Peoples Bancorp "Completes
  Acquisition of Citizens National", TKO's priced notes). Reading the other 36's completion,
  pricing and credit sentences by hand, none announces a completed deal or a new financing the
  rules missed, except a "pricing of the Offering" whose 8-K never says what was offered (two
  more completions there are 2.01 8-Ks, flagged by their item).
- **Earnings releases.** A quarter's release is the 8-K with Item 2.02 filed after its end (within
  120 days, the latest quarter end before the filing), the last one on or before the quarter's
  10-Q/10-K when there are several (`other_releases` lists the rest); a quarter whose 10-Q isn't
  filed yet is `estimated` (gold.expected_filings' next period end). Its text is the first EX-99
  exhibit, else the 8-K's `2.02` section. From it, by fixed rules (no model): `headline`,
  `outlook` (the blocks under the release's own Outlook or Guidance headings) and `adjustments`
  (reconciliation tables, and footnotes before the statements that state a dollar amount; since
  analyst test 4 also lettered or numbered notes under a non-GAAP notes heading that exclude or adjust
  a dollar amount: JPMorgan's "d.Third-quarter 2026 net income ... excluding $658 million of net
  investment securities losses", its reconciliation tables being in its financial supplement, EX-99.2,
  which isn't read. Measured over 612 production releases that mention non-GAAP, July-November 2026
  (banks, brokers, insurers, REITs and a 1-in-40 sample of the rest): two change, JPMorgan's note and
  Redwood Trust's recourse-debt exclusion; the five fixtures are unchanged). Each
  passage has `heading`, `text` (lines as the parser wrote them), `truncated` and a `citation`
  with offsets into the release. A release without such a heading or table gets none: the web app
  and the agent say so. No beat or miss: Tributary holds no estimates.
- **The release's own tables** (parser v7, `tables=true`; `release_tables.py`, rules in its
  docstring; analyst test 4, finding 31: the outlook read as alternating label and value lines, the
  reconciliation as a monospace dump). The parser records each HTML table beside the text
  (`silver.filing_tables`, migration 067: rows with offsets into the release, cells in order with
  their colspans). `Store.release_tables` reads the chosen releases' tables under RLS (the filings
  tier, one query for the few releases shown), and an outlook or reconciliation passage that covers a
  table's lines gets `parts`, in reading order: `{"lines": [...]}` for its own lines and `{"table":
  {columns, head, body, char_start, char_end}}` for each table, its rows within the passage only.
  The grid puts the release's layout back into columns: a "$" or "(" cell joins its figure, a ")"
  or "%" cell the figure before it, spacer cells go, the value columns are where the body rows'
  figures are (merged where they overlap), head rows (a `<thead>`, `<th>` cells, or leading rows
  without a figure) span the columns they cover, and a heading inside the table spans its columns
  too. Every cell is the release's text; nothing is read as a number. A table without a figure, or a
  release parsed before v7, has no grid: the passage keeps `text` alone and the web app shows it as
  before. Without `tables` the answer is byte for byte the old one: the agent's
  `get_earnings_release` never asks (no tool-schema change, the recorded suites replay unchanged),
  and the grids have no `rows` or `sections` key (verify.py would read those as figures). Checked on
  Vertiv's, NVIDIA's and Coca-Cola's Q3 2026 releases (`tests/fixtures/releases/*.tables.json.gz`,
  their tables as python-7 stores them): Vertiv's guidance tables are a label and a value column,
  its reconciliations five columns under their period heads, its EPS bridges a title row over seven
  columns; Coca-Cola's reconciliation keeps nine columns past a heading row inside the table.
- **Measured** (hermes, 2026-11-08, operating companies, filings since 2024-11-01): 32,188 8-Ks
  with Item 2.02 from 3,994 companies, every one stored, 30,578 (95%) with a parsed EX-99.1;
  of 40,588 10-Q/10-K quarters, 30,284 (75%) have a 2.02 8-K between the period end and the
  report (+7 days) and 28,866 (71%) a parsed EX-99. On 45 releases sampled across industries (one
  per two-digit SIC, Oct 15 - Nov 6, 2026), 33 had an Outlook or Guidance heading and the rules
  found 32 (the miss: a release whose text breaks every printed line); every block found was the
  release's own outlook section, some opening with its disclaimer. Of operating companies'
  111,113 8-Ks in that window, 76,711 were stored on 2026-11-08, when the crawl took only 2.02,
  7.01 and 8.01; since 2026-11-09 the live fetcher and the crawl also store the material-event
  items (`FETCH_8K_ITEMS`, `CRAWL_8K_ITEMS`, doc-fetcher README). An event whose 8-K isn't
  stored is still listed, from the index, with its EDGAR link and no excerpt.
- **Amended results releases** (migration 258 stores 6-K/As). A 6-K/A is placed at its own period
  (`events.amended_period`: the release reader's, else its period of report before its filing),
  not by its filing date as every other release is. Measured on hermes (2026-12-07): of the 121
  6-K/As filed since 2024 by companies with gold financials that rules A-C call results, 100 came
  within 92 days of their period, 6 have none before their filing (dated by it, as a 6-K is) and
  15 came 93-120 days after it, each past the next quarter's end. At 5 of those 15 a stored 6-K
  maps to that next quarter by the tab's own mapping (at 2 more one was filed in the next quarter's
  span but maps to the amendment's quarter by its period of report), and at 5 none with release figures was filed before the amendment:
  by filing date, an amendment read with figures would have been that quarter's release
  (Prenetics' Q2 2025 6-K/A of 2025-10-21 ahead of its Q3 release of 2025-11-10). Which is shown
  (`events.six_k_release`): the first original 6-K with release figures, else the first 6-K/A
  with figures, else the first original, else the first. The original stays because the tab
  quotes the announcement as the company made it on the day; an amendment re-files it to correct
  or complete it, is listed beside it (`other_releases` names its `form`), and the quarter's
  figures are gold's, which takes the later filed of two releases' figures where the release rules
  read them. Where no original gave figures (none stored, as at IAMGOLD's Q2 2024, or only a call
  notice) the amendment is the release. Of the crawl window's 382 results 6-K/As, 207 have a
  stored 6-K of their period with release figures (listed beside it); 175 don't. Original 6-Ks
  keep 095's placement by filing date: 327 of the 7,039 stored since 2024 came more than 92 days
  after their own period (187 with release figures), a separate rule change.
- Per company, bounded: one company's 8-Ks (an index probe per CIK, 1.4 ms for NVIDIA's two
  years on hermes), the sections of at most 25 events or 8 releases. No catalog-wide form.

## What changed

`GET /v1/companies/{id}/filings/{accession}/changes`: for a 10-K (Risk Factors `1A`, MD&A `7`)
or 10-Q (`II-1A`, `I-2`), the paragraphs that are new, removed or rewritten since the
comparable earlier filing, from `gold.section_diffs` / `gold.section_changes` (migration 021,
built by the parser's `parser-index`; algorithm in `services/parser/src/filing_parser/diff.py`).
`require(filings)` first, then `Store` as `query_api` under the `granted_filings` policies.

- `basis=prior` (default): the previous 10-K / 10-Q; `basis=year_ago` (10-Q): the 10-Q for the
  same quarter a year earlier. `section` (default all compared sections), `kind`
  (`new`, `removed`, `rewritten`).
- Per section: `compared_to` (the earlier filing), `summary` counts (`unchanged` includes
  `minor_edits`; `numbers_only` = unchanged once numbers and years are masked), `changes` in
  reading order, `stale` and `freshness` (filed, ingested_at, computed_at).
- Per change: `kind`, `similarity` (rewritten), `text` / `prior_text`, `words` (rewritten:
  `[op, text]` runs, `=` both, `-` prior only, `+` this filing only), `citation` /
  `prior_citation` with character offsets into each filing's document text.
- Gold stores offsets and word-diff opcodes, not text: paragraphs are cut from the section text
  the diff was computed on (matched by parser and parsed_at). A section re-parsed since then is
  returned with `stale: true` and no changes until the job recomputes it.
- An accession that isn't a parsed filing of this company → 404 (the same for another company's
  filing); a parsed filing with nothing compared yet → 200 with `sections: []` and a `note`.

### Read for materiality

F3: the `view`, `q` and `numbers` parameters. The stored diff counts every paragraph a page break split, every "second quarter" that became
"third", every table row whose figures moved: Deckers' Q2 FY27 10-Q had 121 changes against its
Q1 10-Q, half of them fragments, and its three-month text was diffed against six-month text
(analyst tests, audit H4). With `view` the route runs a second pass over the stored changes at
query time (`changes.py`, rules in its docstring), from the two section texts it already reads:
no stored row changes and nothing is rebuilt.

- `view=reading` (reading order) or `view=ranked` (highest score first); `q` or `numbers` alone
  imply `reading`. Without any of the three the answer is exactly as above (the agent's
  `get_section_changes` and an older web app read that).
- `basis` defaults, with `view`, to the same quarter a year earlier for a 10-Q that has one
  (else the prior filing); `comparisons` lists the filings this one was compared with
  (`basis`, accession, form, filed, period), from `Store.section_bases` (one PK probe of
  `gold.section_diffs` under RLS, 1.6 ms on hermes).
- The pass: page furniture dropped ("Table of Contents 25", running headers with their page
  number masked, never a table row); paragraphs a page break or a line-wrapped document split
  joined; then hidden and counted per section in `material.hidden`: `resplit` (only split or
  rejoined, or only furniture differed), `calendar` (equal once month names, "second/third
  quarter" and the quarter's three months vs the year to date's six or nine months are masked),
  `figures_only` (a table row whose words didn't change), `minor` (similarity >= 0.9, the
  stored diff's threshold) and `comparative` (Morgan 17, a 10-Q with both filings' periods: a
  passage on the same period a year earlier that repeats what the earlier 10-Q said of it, with
  no new figure, or the earlier 10-Q's passage on a year this one no longer presents). Booking's
  Q3 2026 10-Q paired its 2025 operating-cash-flow paragraph with the Q3 2025 10-Q's 2024 one and
  read "$4.8 → $4.0 billion" under an unchanged-looking "nine months ended September 30, 2025";
  now 2026's is the rewrite of 2025's. On 24 large companies' latest year-ago MD&A diffs it hides
  7 of 1,767 passages, each a comparative two years back (Coca-Cola's six were paired 2026 with
  2024 before); the prior-10-Q basis never moves. Pairs are re-made over what's left: never a quarter's passage with a
  year-to-date one, a split-and-edited paragraph takes in its neighbours, and two passages with
  the same run-in heading ("Gross Profit.") and period pair even when rewritten past
  recognition.
- `verbatim` (rule 3g, 2026-12-03): what's left after pairing is hidden when every side's words
  (numbers masked, the unit's or its whole stretch's) stand in order in the other filing's
  section. Some filing agents wrap their HTML source at about 130 columns and the parser keeps
  each source newline, so a sentence's lines start paragraphs and the stored diff, which joins a
  line to the next only when that one starts in lower case, compares fragments wrapped at other
  words each year ("According to Article 177\nof the Securities Law" against "...177 of\nthe
  Securities Law"). 108 of the 491 10-K risk-factor diffs against the prior 10-K from July to
  December 2026 have a hard-wrapped side (over 30% of lines start in lower case); on them 438 of
  3,766 changes shown had their words in the other filing, on 40 others 45 of 1,443; after the
  rule none (King Resources Global: 8 shown, all fragments, now 0). The search goes from a
  passage's rarest token over a token index of each section: at most 62 ms on the largest pair
  (630,000 characters), median read 33 ms. No stored diff changes; a fix in `diff.py` itself
  (join any line that doesn't end a sentence) needs a new ALGORITHM and every diff recomputed.
- Per change, besides the stored fields: `period` (10-Q: "three months", "six months", "nine
  months", "three and six months"; from the passage, else its period heading), `figures`
  (`new`: figures the compared passage doesn't state, `removed`), `moved` (the most significant
  replaced figure that moved 10% or more: a dollar amount first, the largest first), `risk_terms` (risk wording new to the passage), `subsection`,
  `score`, `why` (what counted, in words: "new passage", "5 new figures", "0.2% → 4.8%", "new
  risk wording: tariff", "Liquidity and capital resources") and `merged` (stored paragraphs
  behind it). Score = where it sits (Risk Factors 1.5; MD&A liquidity 1.3, results 1.0, critical
  accounting 0.8, non-GAAP 0.6, boilerplate 0.3) x (new 2, removed 1.5, rewritten 1-3 by how
  much; + new and removed figures; + how far figures moved; + new risk wording), halved under
  12 words. `ranking` is the one line that says so. In a rewritten passage's `words`, a
  calendar-only swap ("second" → "third" quarter, "June 30, 2025" → "September 30, 2026") is shown
  as the new words, unmarked, with the earlier filing's own words third in that "=" run (`["=", new, old]`) so the
  side-by-side reader quotes each filing as it was (Riley 5: an Aug 2025 10-Q read "fiscal year 2027");
  every other word change is marked.
- Filters, after the pass: `q` (2-100 characters; every word must appear in the passage or its
  compared one, as a word prefix with a plural dropped, so "tariffs" finds "tariff"; "quoted
  phrases" as written), `numbers=new` (passages with a new figure), `kind`, `section`. The answer
  echoes `view` and `filters` (`terms` is what was matched), and counts `matched` (shown) and
  `total` (after the pass, before filters). A web app that gets no `view` back is talking to an
  older API.
- Measured on production's texts (the stored rows reproduced exactly from them with the parser's
  diff), changes shown after the pass, before filters: Deckers 10-Q Q2 FY27 against Q2 FY26
  147 → 91 (against Q1: 121 → 80, of which 51 six-month passages new in Q2, now labelled);
  Vertiv 10-Q Q3 2026 against the prior 10-Q 39 → 22 (9 calendar rollovers hidden), against Q3
  2025 62 → 54; NVIDIA 10-K FY26 133 → 122, 10-Q Q2 FY27 against a year ago 129 → 119; Vertiv
  10-K 2025 112 → 93; Deckers 10-K FY26 379 → 264. With `q=tariffs` Deckers' 10-Q shows 10
  passages, the $46.0M IEEPA refund second. The pass costs 20-70 ms per 10-Q section and up to
  145 ms for Deckers' 10-K Risk Factors (178 stored changes), in the request.
- Per company, per filing: the same three per-accession reads as without a view plus
  `section_bases`; no catalog ids, no `@@` (the topic is matched in Python on the passages the
  caller already read under RLS).

## Insider filings

`GET /v1/companies/{id}/insiders` (#117, `insiders.py`, its docstring is the spec): `require(filings)`
first (a filing's content), then `Store.insider_filings` under RLS (`silver.insider_filings` and
`silver.insider_transactions`, migration 054, `granted_filings` on company_id): one session, the
newest `limit` (1-100, default 50) filings filed before `before`, then their lines by accession (at
most 101). Silver is parsed in SQL from the SEC's ownershipDocument XML (doc-fetcher stores it), so
every figure is as filed. Per filing: `owners` (name, CIK, `roles`: Director, the officer title,
10% owner, other), `aff10b5_one` (a Rule 10b5-1 plan), `summary` (shares and value bought (P), sold
(S), and acquired (`other_acquired`: awards, exercises) and disposed of (`other_disposed`:
withholding, gifts) otherwise, from the non-derivative table only: an option's, swap's or receipt's
units are no shares, so derivative trades are `summary.derivative`, a count and their securities;
one `other` total added acquired and disposed shares alike, Microsoft's 29,724 awarded and 18,081
withheld reading 47,805, so it now holds only a line without a direction, none on hermes), `lines`
in document order (`kind` transaction or holding, `derivative`, `code` and `code_label` from the
SEC's Form 4 codes, `shares`, `price`, `value` = shares x price for a priced transaction (null
with `value_note` "price_looks_like_total" where `gold.insider_total_as_price`, migration 227,
names the price the trade's total: shares x price above $50M and twice the company's latest total
assets; SL Science's 4,545,306 shares "at" 2,272,653 read $10.3 trillion; 16 lines in 15 filings
at 7 companies on hermes, 2026-12-04), `acquired_disposed`, `shares_after`, `direct_indirect`, `nature`, a derivative's exercise
price and underlying), and a `citation` to the filing on EDGAR. Numbers are exact decimal strings.
Amendments are listed as filed, never netted. Not an agent tool: the recorded suites are
unchanged. Pages: newest first by (filed, accession_no); with `has_more`, `next_cursor` is the page's
last pair and `cursor=<it>` returns the filings after it, so a day split across two pages is never cut
(`before=<day>` skips the rest of that day: it stays for older clients, not for paging).

## Backlog and orders from the text

`GET /v1/companies/{id}/text-kpis` (F8b, H11; `text_kpis.py`, its docstring is the spec): figures a
company states in words but doesn't tag in XBRL. `require(filings)` first (they are read from filing
text), then, under RLS: the filing index's 10-K/10-Q period ends (`Store.periodic_reports`), its 8-Ks
(`Store.company_8ks`; the newest 60 with Item 2.02 are earnings releases, each dated by the quarter it
reports, as `/earnings` does), and `Store.kpi_sections`: the company's name and its 10-K Items 1 and 7,
10-Q Part I Item 2 and those releases' EX-99.1 filed in the last `years`, that mention backlog or
orders (at most 160 sections; one company, never a catalog's ids). Fixed rules, no model:

- **Backlog**: a sentence whose subject is the company's ("Vertiv's estimated combined order backlog
  was $15.0 billion and $7.2 billion as of December 31, 2025 and 2024, respectively"; "the dollar
  amount of backlog believed to be firm was approximately $20.6 billion"; "Backlog totaled $109.6
  billion"), or a table's "Total backlog" row (its first column, at the document's period end, when the
  table states a scale in dollars, its header's first year is the period's and it isn't split into
  funded and unfunded columns). A segment's backlog, funded or unfunded backlog, a part of it, a bound
  ("more than $5 billion") and guidance are never read.
- **Orders** for a quarter: "GE Vernova orders of $9.7 billion" in a 10-Q or earnings release that
  names the quarter (a company subject: "Orders of $5.0 billion" under a segment's heading has none),
  or a "Total orders" row of a three-months table. **Order growth**: "third quarter organic orders up
  ~60% compared to prior year period", with `basis` organic or reported; never sequential or TTM.
- Each value is kept only when its number as written is in its passage, and cites every passage that
  states it (`sources`: written, sentence or table, the passage, a citation with offsets the reader
  opens at). Dates the filings disagree on keep a table's total, then a company-wide subject, then the
  figure more filings state, else they are left out; `conflicts` lists each.

The answer has `metrics.{backlog, orders, orders_growth}` with `points` (values as numbers: dollars, or
percentage points for growth) and never a `rows` or `sections` key (verify.py reads those). `read` says
what was read: sections and filings that mention backlog or orders, the oldest filed, and `latest`
(additive; `latest_filing`): the newest 10-K, 10-Q or earnings release filed in the window, whether or
not it states a figure, so a page can say a figure isn't stated since (Vertiv states its backlog only
in the 10-K, $15.0B at Dec 31, 2025; its 2026 releases and 10-Qs don't, analyst test 4). `method` is
shown to users as it is: it names no file. Not an
agent tool: the recorded suites are unchanged. Cost: 70-150 ms of Python per company over five years
of sections (CAT, 3.4M characters: 68 ms).

Measured by hand on 2026-11-09, on production's sections (2021-2026), every kept value checked against
its passage. Built on 21 companies: Vertiv, Caterpillar, GE Vernova, Boeing, Lockheed Martin, Eaton,
Northrop Grumman, General Dynamics, RTX, Honeywell, Emerson, Rockwell, Parker-Hannifin, Flowserve,
Hubbell, Xylem, Deere, and NVIDIA, Coca-Cola, Deckers (which state none): 174 values at 13
companies (161 backlog, 1 orders, 12 order growth), all correct after the rules above; the errors found
on the way, each now a rule and a test: General Dynamics' segment sentences (15 wrong values),
Northrop's funded column (15), Emerson's table with last year first (5), Honeywell's segment "Orders
grew 19%" (1), Vertiv's "as of the end of August" (1); and, caught as conflicts rather than kept,
Xylem's comparative year-end figures dated at the quarter (9 quarters lost), RTX's segment paragraphs,
Boeing's line broken mid-sentence, Quanta's "remaining performance obligations and backlog were".
Then held
out, untouched: Textron, Huntington Ingalls, L3Harris, GE Aerospace, AMETEK, Dover, ITT, PulteGroup,
Apple, Pfizer, Wabtec, Cummins, Jacobs, Quanta, Trane: 88 backlog values at 7 companies, all correct;
none at the other 8 (no backlog stated, or not in these ways: L3Harris, AMETEK). Recall is lower by
design: Flowserve's identical total and segment sentences tie on 10 of 21 quarters (left out), Lockheed
Martin's 2021-22 release tables have their scale note too far up, and orders and order growth are
stated in many ways (ITT's "Q4 orders up 9% (10% organic)" has no year-on-year words): only Vertiv's
and GE Vernova's wording is read today.

## Search

`GET /v1/search`: Postgres full-text search over `gold.section_search` (one row per
~2,000-character passage of every parsed section, `tsvector` with a GIN index; migration 021).
With `company`, `require(filings)` on it; without, the companies `readable()` lists with the
filings tier (no OpenFGA list entry → no query), or with the catalog public at that tier every
company the read rule allows. The first stage is `gold.search_page` (migration 052: 032's
`gold.search_passages` with an order and a total), which applies
`authz.readable_companies('filings')` itself: `@@` isn't leakproof, so under RLS on
`gold.section_search` the planner can't use the GIN index at all. It returns offsets and ranks,
no text; the snippet's text is still read through RLS on `silver.filing_sections`.

- `q`: `websearch_to_tsquery('english', q)`: words, `"a phrase"`, `or`, `-excluded`. A quoted
  phrase matches its words adjacent and in order; `gold.section_search` keeps positions, so this runs
  in the index. Since 065 it matches its EXACT words: the stemmed match is tested again on the
  passage's own text with the 'simple' configuration (`store.exact_phrases` builds that query from
  the quoted phrases of two or more words not excluded; `gold.search_page`'s `p_exact`), so `"liquid
  cooling"` no longer matches "liquid-cooled" and `"export controls"` no longer matches "export
  control rules" (a hyphenated "liquid-cooling" is the same words and still matches). Unquoted words
  stay stemmed, and a query with `or` outside quotes stays wholly stemmed (an exact AND of its phrases
  would narrow the either-or). `total` stays exact. `ts_headline` still marks each of the phrase's
  words wherever it stands in the snippet; the web app re-marks a phrase query's snippet itself (#80).
  Filters: `company`, `form` (`10-K`, `10-Q`, `8-K`, `/A` amendments), `section`, `from` / `to`
  (filing date). `limit` 1-50 (default 10), `offset` up to 1000, `has_more`.
- One result per section: its best passage by `ts_rank_cd`; with `sort=relevance` (default) best
  rank first, then newest filing, with `sort=date` newest filing first, then rank (#145).
  `total` is how many sections match in the range searched (`null` past the last page; the same
  ranking pass counts them, migration 052's `gold.search_page`). `sort` and `window` are echoed:
  the web app reads an answer without them as an older API.
  `passages_matched` counts the section's matching passages. `snippet` is `ts_headline` over that
  passage only (matches between « and »), cut from `silver.filing_sections` at query time, with the
  passage's page furniture blanked (migration 068, parser README "Search without page furniture":
  page numbers, contents links and running headers become spaces, offsets unchanged; a passage
  indexed before 068 is blanked by the same rule run on the passage at query time). The exact-phrase
  check reads the passage the same way, and passages rebuilt by 068 index it so: a phrase across a
  page break matches.
  `citation` has the passage's character offsets into the document text.
- Ranking runs over every match of the companies searched. With a company or a closed catalog
  that is all time. With the catalog public (no `company`) ranking every match of a common phrase
  can't finish in time, so the route ranks the newest window that fills the page: 30 days back
  from `to` (or today), then 180, 730, then all time (a phrase with few recent matches has few
  matches), never before `from`. `searched_from` in the response is that lower bound (`null`:
  all time or `from`). A consequence: a page past the end of one window re-ranks a wider one, so
  deep paging can repeat a result. `window=exact` (the web app sends it whenever the reader picked
  dates or "All dates", #81) skips the windows: exactly `from`-`to`, which may be too broad.
  Measured on hermes (2026-11-09, the inner query as the owner): "export controls" ranks 647
  sections of 30 days in 0.5 s, 7,017 of a year in 4.3 s. The agent's tool sends neither `sort`
  nor `window`, so its searches are unchanged. Queries still stop after 8 s (`SEARCH_TIMEOUT`)
  with 422 "search too broad".
