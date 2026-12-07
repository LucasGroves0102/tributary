"""Tributary Query API. Read-only; every data route is permission-checked twice:
OpenFGA first (layer 1), then Postgres row-level security (layer 2, in Store)."""

import logging
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import Counter
from pydantic import BaseModel, Field

from query_api import per_share, point_in_time
from query_api.alerts import AppAlerts, add_alert_routes
from query_api.api_keys import ApiKeys, KeyAuth, Limits, add_api_key_routes, is_api_key, key_info
from query_api.auth import Unauthenticated, mint, verify_claims
from query_api.authorizer import (
    Access,
    Authorizer,
    AuthzUnavailable,
    Readable,
    readable_from,
)
from query_api.client_metadata import DocumentFetcher
from query_api.components import add_components_routes
from query_api.connections import MarketData, add_connection_routes
from query_api.csv_export import csv_response
from query_api.datasets import UserData, add_dataset_routes
from query_api.demo import add_sandbox_routes, demo_company_resolver
from query_api.events import add_event_routes
from query_api.formula import (
    CATALOG,
    Analysis,
    FormulaError,
    Input,
    Node,
    alignment,
    analyze,
    compile_formula,
    parse,
    suggest,
    to_dict,
)
from query_api.formula.check import FIELD_UNITS, DatasetInfo, mine_refs
from query_api.github import Accounts, GitHub, GitHubConfig, add_github_routes, is_github_user
from query_api.insiders import add_insider_routes
from query_api.journal import add_journal_routes
from query_api.model_api import add_model_routes
from query_api.notes import add_notes_routes
from query_api.notes import callouts as statement_callouts
from query_api.oauth import OAuthAuth, OAuthConfig, OAuthStore, add_oauth_routes, app_info
from query_api.password_accounts import PasswordAccounts, add_password_routes
from query_api.passwords import is_password_user
from query_api.portfolio import AppPortfolio, add_portfolio_routes, own_prices_from
from query_api.research import SECTION, add_research_routes
from query_api.sandbox import (
    DEMO_PLAN,
    SandboxConfig,
    Sandboxes,
    is_sandbox_user,
    sandbox_workspaces,
)
from query_api.screener import MetricColumn, ScreenError, metric_column, metric_datasets
from query_api.shapes import currency_of, filing_url, release_citation
from query_api.shapes import period as _period
from query_api.sheets import add_sheet_routes
from query_api.status import add_status_routes
from query_api.store import QUERY_TIMEOUT, Store
from query_api.text_kpis import add_text_kpi_routes
from query_api.thesis_checks import ThesisChecks, add_thesis_check_routes
from query_api.ui import add_ui_routes, today_eastern
from query_api.views import Views, add_view_routes
from query_api.watches import AppWatches, add_watch_routes
from query_api.watchlist import Watchlists
from query_api.webhooks import Sender
from query_api.workspace_api import add_workspace_routes
from query_api.workspaces import Workspaces
from tributary_telemetry.http import instrument

FINANCIALS_CSV = ["metric", "view", "period_start", "period_end", "fiscal_period",
                  "calendar_period", "value", "unit", "value_source", "accession_no", "form",
                  "filed", "xbrl_tag", "source_accessions", "filing_url", "ingested_at"]
SEGMENTS_CSV = ["axis", "member", "member_label", "metric", "view", "period_start", "period_end",
                "fiscal_period", "calendar_period", "value", "unit", "value_source",
                "accession_no", "form", "filed", "xbrl_tag", "xbrl_axis", "source_accessions",
                "filing_url", "ingested_at"]
SegmentAxis = Literal["business_segment", "geography", "product_service", "reconciliation"]
CompanyId = Annotated[str, Path(pattern=r"^\d{10}$", description="canonical company_id")]


DEMO_TOKEN_TTL = 8 * 3600
# The public catalog's company ids are the same for every user and change only when authz-sync
# adds a company (every ~10 min) or the catalog opens or closes: read once a minute at most.
CATALOG_TTL_SECONDS = 60.0
SANDBOX_OFF = SandboxConfig()
KEY_LIMITS = Limits()  # 60 a minute, 10,000 a day per key

PERMISSION_CHECKS = Counter("tributary_permission_checks_total",
                            "OpenFGA checks by tier (list: readable companies) and result "
                            "(allowed, denied, error)", ["tier", "result"])

log = logging.getLogger("query_api")
# /v1/companies/{id}/financials: the web app's "Max" statements. XBRL facts start around 2009, so
# this is every quarter there is; one company's rows through an index, not a scan.
MAX_FINANCIAL_QUARTERS = 120


class DemoLogin(BaseModel):
    user_id: str


class FormulaRequest(BaseModel):
    formula: str = Field(max_length=2000, description="e.g. net_income / revenue")
    default_company: str | None = Field(None, pattern=r"^\d{10}$",
                                        description="company_id of metrics without a ticker")
    basis: Literal["fiscal", "calendar"] = "fiscal"
    view: Literal["quarter", "ttm"] = "quarter"
    start: date | None = Field(None, alias="from", description="earliest period end")
    end: date | None = Field(None, alias="to", description="latest period end")
    as_of: date | None = Field(None, description="a past day: the inputs as they stood at its "
                                                 "end (point_in_time.py)")


def create_app(authorizer: Authorizer, store: Store, jwt_secret: str,
               demo_users: frozenset[str] = frozenset(),
               today: Callable[[], date] | None = None,
               watchlists: Watchlists | None = None,
               sandboxes: Sandboxes | None = None,
               sandbox_config: SandboxConfig = SANDBOX_OFF,
               clock: Callable[[], datetime] | None = None,
               workspaces: Workspaces | None = None,
               views: Views | None = None,
               github_config: GitHubConfig | None = None,
               github: GitHub | None = None,
               github_accounts: Accounts | None = None,
               thesis_checks: ThesisChecks | None = None,
               market_data: MarketData | None = None,
               password_accounts: PasswordAccounts | None = None,
               alerts: AppAlerts | None = None,
               webhook_sender: Sender | None = None,
               webhook_resolver: Callable[..., Any] | None = None,
               monotonic: Callable[[], float] = time.monotonic,
               api_keys: ApiKeys | None = None,
               api_key_limits: Limits = KEY_LIMITS,
               portfolio: AppPortfolio | None = None,
               userdata: UserData | None = None,
               watches: AppWatches | None = None,
               oauth: OAuthStore | None = None,
               oauth_config: OAuthConfig | None = None,
               client_documents: DocumentFetcher | None = None) -> FastAPI:
    """demo_users: accounts anyone may sign in as without a password (empty disables it).
    today: the current US Eastern date (EDGAR's), injectable for tests.
    watchlists: the app database's watchlists (None: watchlist routes answer 503).
    sandboxes, sandbox_config: "Try the demo" sandboxes (query_api.sandbox); off unless
    sandbox_config.enabled and sandboxes are given. clock: the current UTC time.
    workspaces: saved work in the app database (None: those routes answer 503).
    views: per-user view preferences in the app database (None: those routes answer 503).
    github_config, github, github_accounts: "Sign in with GitHub" (query_api.github); its
    routes 404 unless all three are given.
    thesis_checks: "Check my thesis" history in the app database (None: those routes answer
    503).
    market_data: "Connect your data" (query_api.connections); None (no DATA_CONNECTIONS_KEY):
    its routes don't exist.
    password_accounts: owner-created username/password accounts (query_api.password_accounts);
    None (no app database): POST /v1/auth/password answers 404 and "pw-" tokens are refused.
    alerts: filing alerts in the app database (query_api.alerts; None: its routes answer 503);
    watches: saved screens that alert (query_api.watches; None: its routes answer 503);
    webhook_sender, webhook_resolver: how a webhook test send connects and resolves names
    (query_api.webhooks; injected in tests).
    api_keys, api_key_limits: personal API keys (query_api.api_keys; None: a "trb_" bearer is
    refused like a bad token, and the key routes answer 503).
    portfolio: holdings and the decision journal (query_api.portfolio, query_api.journal; None:
    those routes answer 503); values use market_data's prices only when it is on.
    userdata: the caller's own datasets (query_api.datasets; None: those routes answer 503 and
    a formula naming mine.<dataset>.<field> too).
    oauth, oauth_config, client_documents: connected apps (query_api.oauth: the authorization
    server for the MCP server; its routes 404 unless both oauth and oauth_config are given, and
    an app's token is refused like a bad token); client_documents fetches client ID metadata
    documents (query_api.client_metadata; injected in tests)."""
    app = FastAPI(title="Tributary Query API", version="1")
    instrument(app)

    @app.exception_handler(psycopg.errors.QueryCanceled)
    def too_slow(_request, _exc) -> JSONResponse:
        """Store's statement_timeout tripped: the request asked for too much at once."""
        return JSONResponse({"detail": f"query took longer than {QUERY_TIMEOUT}; narrow it "
                                       "(fewer companies, columns or periods)"}, status_code=503)
    bearer = HTTPBearer(auto_error=False)
    password_session_ok, password_info = add_password_routes(
        app, accounts=password_accounts, jwt_secret=jwt_secret,
        clock=clock or (lambda: datetime.now(UTC)), monotonic=monotonic)

    now = clock or (lambda: datetime.now(UTC))
    key_auth = KeyAuth(api_keys, api_key_limits, now)
    oauth_auth = OAuthAuth(oauth, oauth_config, api_key_limits, now)

    def current_user(
        request: Request,
        creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> str:
        if creds is None:
            raise HTTPException(401, "missing bearer token")
        if is_api_key(creds.credentials):
            # the key's own row says whose it is, what it may reach and its limits (api_keys)
            return key_auth.user(request, creds.credentials)
        if creds.credentials.startswith(("tro_", "trr_")):
            # a connected app's token: its grant's row says whose (oauth; read routes only)
            return oauth_auth.user(request, creds.credentials)
        try:
            claims = verify_claims(creds.credentials, jwt_secret)
        except Unauthenticated:
            raise HTTPException(401, "invalid token") from None
        user_id = claims["sub"]
        # a password account's token dies with a disable or a password change
        try:
            ok = password_session_ok(user_id, claims.get("iat"))
        except psycopg.Error:
            log.warning("password account check unavailable", extra={"user_id": user_id})
            raise HTTPException(503, "sign-in check unavailable") from None
        if not ok:
            raise HTTPException(401, "invalid token")
        return user_id

    User = Annotated[str, Depends(current_user)]

    def allowed(user_id: str, tier: str, company_id: str) -> bool:
        """Layer 1 check; OpenFGA unreachable → 503 (fail closed)."""
        fields = {"user_id": user_id, "tier": tier, "company_id": company_id}
        try:
            ok = authorizer.can(user_id, tier, company_id)
        except AuthzUnavailable as e:
            PERMISSION_CHECKS.labels(tier, "error").inc()
            log.warning("authorization unavailable: %s", e, extra=fields)
            raise HTTPException(503, "authorization unavailable") from None
        if not ok:
            PERMISSION_CHECKS.labels(tier, "denied").inc()
            log.info("permission denied", extra=fields)
            return False
        PERMISSION_CHECKS.labels(tier, "allowed").inc()
        return True

    def require(user_id: str, tier: str, company_id: str) -> None:
        """Layer 1. Same answer whether the company doesn't exist or isn't permitted."""
        if not allowed(user_id, tier, company_id):
            raise HTTPException(403, f"not permitted to read {tier} for this company")

    def access_of(user_id: str) -> Access:
        """Layer 1 for cross-company routes: the public catalog's tiers plus the companies
        listed individually (authorizer.Access); OpenFGA unreachable → 503."""
        try:
            access = authorizer.access(user_id)
        except AuthzUnavailable as e:
            PERMISSION_CHECKS.labels("list", "error").inc()
            log.warning("authorization unavailable: %s", e, extra={"user_id": user_id})
            raise HTTPException(503, "authorization unavailable") from None
        PERMISSION_CHECKS.labels("list", "allowed").inc()
        return access

    catalog_cache: dict[str, Any] = {"until": float("-inf"), "ids": frozenset()}

    def catalog(user_id: str) -> frozenset[str]:
        """The public catalog's company ids, from Postgres, cached CATALOG_TTL_SECONDS."""
        now = monotonic()
        if catalog_cache["until"] <= now:
            catalog_cache["ids"] = store.catalog_companies(user_id)
            catalog_cache["until"] = now + CATALOG_TTL_SECONDS
        return catalog_cache["ids"]

    def readable(user_id: str) -> Readable:
        """company_id → tiers, for every company the user can read: with the catalog public,
        every catalog company (one Check, then the cached list) plus their private grants.
        Layer 1's answer in Python; routes pass Readable.ids(tier) into SQL, never the whole
        list (query_api.authorizer.Readable)."""
        return readable_from(access_of(user_id), lambda: catalog(user_id))

    def own_metrics(user_id: str, item_ids: list[str]) -> dict[str, MetricColumn]:
        """The caller's saved metrics (workspace items of kind `metric`) as screener columns;
        another user's item and one that doesn't exist are the same 404."""
        if workspaces is None:
            raise HTTPException(503, "workspaces unavailable")
        items = []
        for item_id in item_ids:
            item = workspaces.item(user_id, item_id)
            if item is None or item.get("kind") != "metric":
                raise HTTPException(404, "metric not found")
            items.append(item)
        names = sorted({n for i in items for n in metric_datasets(i["state"]["formula"])})
        if names and userdata is None:
            raise HTTPException(503, "your data is unavailable")
        datasets = userdata.catalog(user_id, names) if names and userdata else {}
        out = {}
        for i in items:
            try:
                m = metric_column(i["item_id"], i["name"], i["state"]["formula"],
                                  i["state"].get("view", "ttm"), datasets)
            except ScreenError as e:
                raise HTTPException(422, str(e)) from None
            out[m.key] = m
        return out

    add_ui_routes(app, store=store, current_user=current_user, require=require,
                  allowed=allowed, readable=readable, today=today, watchlists=watchlists,
                  own_metrics=own_metrics)
    add_research_routes(app, store=store, current_user=current_user, require=require,
                        readable=readable)
    add_notes_routes(app, store=store, current_user=current_user, require=require,
                     readable=readable)
    add_event_routes(app, store=store, current_user=current_user, require=require,
                     today=today or today_eastern)
    add_model_routes(app, store=store, current_user=current_user, require=require)
    add_insider_routes(app, store=store, current_user=current_user, require=require)
    add_text_kpi_routes(app, store=store, current_user=current_user, require=require,
                        today=today or today_eastern)

    add_workspace_routes(app, store=store, workspaces=workspaces, current_user=current_user)
    add_thesis_check_routes(app, checks=thesis_checks, current_user=current_user)
    add_view_routes(app, views=views, current_user=current_user)
    add_connection_routes(app, market=market_data, store=store, current_user=current_user,
                          require=require)

    latest_closes, refresh_prices = own_prices_from(market_data) if market_data else (None, None)
    reviews_due = add_portfolio_routes(
        app, portfolio=portfolio, store=store, current_user=current_user, readable=readable,
        today=today or today_eastern, own_prices=latest_closes, refresh_prices=refresh_prices,
        clock=now)
    add_journal_routes(app, portfolio=portfolio, current_user=current_user,
                       today=today or today_eastern, clock=now)
    add_alert_routes(app, alerts=alerts, store=store, current_user=current_user, require=require,
                     readable=readable, jwt_secret=jwt_secret, sender=webhook_sender,
                     resolver=webhook_resolver, clock=now,
                     reviews_due=reviews_due if portfolio is not None else None)
    add_watch_routes(app, watches=watches, current_user=current_user, readable=readable)
    add_status_routes(app, store=store, clock=now)
    add_dataset_routes(app, data=userdata, current_user=current_user,
                       today=today or today_eastern)
    add_api_key_routes(app, keys=api_keys, current_user=current_user, limits=api_key_limits,
                       clock=now)
    add_oauth_routes(app, config=oauth_config, store=oauth, documents=client_documents,
                     jwt_secret=jwt_secret, current_user=current_user, limits=api_key_limits,
                     clock=now)
    demo_companies = demo_company_resolver(store)
    sandbox_info = add_sandbox_routes(
        app, store=store, sandboxes=sandboxes, config=sandbox_config, jwt_secret=jwt_secret,
        current_user=current_user, clock=now, demo_companies=demo_companies)
    github_login = add_github_routes(
        app, config=github_config, github=github, accounts=github_accounts,
        jwt_secret=jwt_secret, demo_companies=demo_companies, workspaces=sandbox_workspaces,
        clock=now, password=password_accounts is not None)

    def github_info(user_id: str) -> dict | None:
        """/v1/me's `github` for a GitHub sign-in: the login, and the demo's companies and
        assistant allowance (the web app's scope and propagation progress)."""
        login = github_login(user_id)
        if login is None:
            return None
        ids = demo_companies()
        return {"login": login, "plan": DEMO_PLAN,
                "company_ids": sorted(set(ids.values())),
                "agent": sandbox_config.agent_enabled,
                "agent_questions_per_day": sandbox_config.agent_questions_per_user_per_day
                if sandbox_config.agent_enabled else 0}

    def account_info(user_id: str) -> dict | None:
        """/v1/me's `account` for an owner-created password account: the username, plan and
        its own daily assistant allowance."""
        info = password_info(user_id)
        if info is None:
            return None
        return {"username": info["username"], "plan": DEMO_PLAN,
                "agent_questions_per_day": info["questions_per_day"]}

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/v1/status")
    def status() -> dict:
        """Public pipeline status for outside uptime checks: when the newest filing was
        accepted by EDGAR and when it was ingested. Two timestamps, no filing or company."""
        return {"status": "ok", "as_of": _now(), **store.feed_status()}

    @app.get("/v1/demo/users")
    def demo_user_list() -> dict:
        if not demo_users:
            raise HTTPException(404)
        return {"users": sorted(demo_users)}

    @app.post("/v1/demo/token")
    def demo_token(body: DemoLogin) -> dict:
        # a sandbox user's only token is the one its creation returned (it can't be renewed);
        # a GitHub user's come only from signing in with GitHub
        if (body.user_id not in demo_users or is_sandbox_user(body.user_id)
                or is_github_user(body.user_id) or is_password_user(body.user_id)):
            raise HTTPException(404)
        return {"token": mint(body.user_id, jwt_secret, DEMO_TOKEN_TTL),
                "expires_in": DEMO_TOKEN_TTL}

    @app.get("/v1/me")
    def me(user_id: User, request: Request) -> dict:
        """Who the caller is and what they can read. `catalog.public`: every company in the
        public catalog is readable with `catalog.tiers`, and `companies` lists only what the
        caller reads beyond it (private grants); otherwise `companies` is everything."""
        access = access_of(user_id)
        listed = access.listed
        profiles = store.profiles(user_id, sorted(listed)) if listed else {}
        sandbox = sandbox_info(user_id)
        github_account = github_info(user_id)
        account = account_info(user_id)
        key = key_info(request)  # only for a request made with an API key
        connected = app_info(request)  # only for a request made with an app's token
        return {
            "user_id": user_id,
            "catalog": ({"public": True, "tiers": sorted(access.public),
                         "companies": len(catalog(user_id))} if access.public
                        else {"public": False, "tiers": [], "companies": 0}),
            "companies": [{"company_id": c, **_PROFILE, **profiles.get(c, {}), "tiers": sorted(t)}
                          for c, t in sorted(listed.items())],
            **({"sandbox": sandbox} if sandbox else {}),
            **({"github": github_account} if github_account else {}),
            **({"account": account} if account else {}),
            **({"api_key": key} if key else {}),
            **({"connected_app": connected} if connected else {}),
        }

    @app.get("/v1/companies/search")
    def search(
        user_id: User, q: Annotated[str, Query(min_length=1, max_length=100)],
        access_filter: Annotated[Literal["all", "financials"], Query(
            alias="access", description="all: every company; financials: only companies you "
                                        "can read (a demo sandbox lists nothing else)")] = "all",
        limit: Annotated[int, Query(ge=1, le=25)] = 5,
    ) -> dict:
        """Tickers, CIKs and any part of a name, best match first (silver.search_companies).
        Company identity is public metadata; `access` says what the caller can read."""
        access = readable(user_id)
        narrow = access_filter == "financials"
        only = access.ids("financials") if narrow else None
        return {"results": [
            {**r, "access": sorted(access.get(r["company_id"], set()))}
            for r in store.search(user_id, q, limit, only=only,
                                  readable_only=narrow and only is None)
        ]}

    known: dict[str, list[str]] = {}

    def metric_names() -> dict[str, list[str]]:
        """Read once from the database: metrics change only with a migration (and a deploy)."""
        if not known:
            known.update(store.metric_names())
        return known

    @app.get("/v1/metrics")
    def metrics() -> dict:
        """Metric names financials accepts: reported (silver.metrics) and derived."""
        return metric_names()

    add_components_routes(app, store=store, current_user=current_user, require=require,
                          metric_names=metric_names)
    add_sheet_routes(app, store=store, current_user=current_user, allowed=allowed,
                     metric_names=metric_names, today=today or today_eastern)

    @app.get("/v1/companies/{company_id}/financials", response_model=dict)
    def financials(
        user_id: User, company_id: CompanyId,
        metrics: Annotated[list[str] | None, Query(description="default: all")] = None,
        quarters: Annotated[int, Query(ge=1, le=MAX_FINANCIAL_QUARTERS)] = 4,
        view: Annotated[Literal["quarter", "ttm"], Query(
            description="quarter, or trailing twelve months ending each quarter")] = "quarter",
        basis: Annotated[Literal["fiscal", "calendar"], Query(
            description="fiscal: every fiscal quarter; calendar: one per calendar quarter")]
            = "fiscal",
        fmt: Annotated[Literal["json", "csv"], Query(
            alias="format", description="csv: one row per value, with its source filing")]
            = "json",
        readings: Annotated[bool, Query(
            description="add `not_meaningful` (why a ratio reads n/m, migration 035) to each row, "
                        "`not_meaningful_periods` for periods a ratio has no row because of "
                        "the company's equity, and `not_computed` (metric: why Tributary computes "
                        "none for this kind of company, migration 069)")]
            = False,
        callouts: Annotated[bool, Query(
            description="view=quarter: add `callouts`, quarters far outside their series or "
                        "of the other sign from the quarters beside them (query_api.notes)")]
            = False,
        as_of: Annotated[date | None, Query(
            description="a past day (YYYY-MM-DD): figures as they stood at its end, from the "
                        "filings filed by then (echoed as `known_on`)")] = None,
        originals: Annotated[bool, Query(
            description="add `original` to each row whose value a later filing changed: the "
                        "first value, its filing and day, and the change's kind "
                        "(point_in_time.py), and `history`: whether the company's history is "
                        "kept yet (without it no row can have one)")] = False,
        lines: Annotated[bool, Query(
            description="add `line` to a reported figure's citation: where its filing prints "
                        "it (the section and the printed figure's character offsets in the "
                        "document's text, as /sections' citations count them) and whether "
                        "the printed number agrees with the figure (`agrees`, `disagrees`, "
                        "`not_located`, `not_applicable`); a filing without inline XBRL has "
                        "none. Needs the filings tier")] = False,
    ) -> dict | Response:
        """A company's figures by quarter or TTM, fiscal or calendar, each with its citation
        (filing, form, XBRL tag) and freshness; `format=csv` for one row per value. `as_of`: as
        they stood at the end of a past day (point_in_time.py)."""
        names = metric_names()
        every = names["metrics"] + names["derived_metrics"]
        unknown = set(metrics or []) - set(every)
        if unknown:
            raise HTTPException(422, f"unknown metrics: {sorted(unknown)}")
        known_on = point_in_time.check(as_of, (today or today_eastern)())
        require(user_id, "financials", company_id)
        rows = store.financials(user_id, company_id, metrics or every, quarters, view, basis,
                                known_on)
        meta: dict[str, Any] = {"company_id": company_id, "view": view, "basis": basis,
                                "as_of": _now(),
                                **({"known_on": known_on} if known_on is not None else {})}
        # additive, only when not the usual (migration 056): the currency the company's amounts
        # are in, and that its figures are fiscal years (a 20-F/40-F filer), never quarters
        # any amount's, per-share ones too ("EUR/shares": a request for EPS alone, 057)
        currency = next((c for r in rows if (c := currency_of(r["unit"])) is not None), "USD")
        if currency != "USD":
            meta["currency"] = currency
        if fmt == "json" and store.cadence(user_id, company_id) == "annual":
            meta["cadence"] = "annual"
        # equity's reasons (035): over a row's own, and where gold has no row (negative equity)
        by_equity: dict[tuple[str, date], str] = {}
        if readings and fmt == "json":
            # the company's own equity periods in the window, not just the rows' ends: a request
            # for debt_to_equity alone has no row at a negative-equity date to hang it on
            for e in store.equity_readings(user_id, company_id, metrics or every, quarters, view,
                                           basis, known_on):
                by_equity[(e["metric"], e["period_end"])] = e["reason"]
            for r in rows:
                if (r["metric"], r["period_end"]) in by_equity:
                    r["not_meaningful"] = by_equity.pop((r["metric"], r["period_end"]))
            meta["not_meaningful_periods"] = [
                {"metric": m, "period_end": end, "reason": reason}
                for (m, end), reason in sorted(by_equity.items(),
                                               key=lambda x: (x[0][0], -x[0][1].toordinal()))]
            # why a figure is blank for this kind of company (069: Walmart's gross margin)
            meta["not_computed"] = store.not_computed(user_id, company_id, metrics or every)
        if callouts and view == "quarter" and fmt == "json":
            # every quarter of the series, not just the window: a quarter's neighbours can be
            # outside it (F5; only for the web's statements, so the agent's JSON is unchanged)
            base = sorted(set(metrics or every) & set(names["metrics"]))
            series = store.metric_series(user_id, [company_id], base, known_on) if base else {}
            meta["callouts"] = [c for (_, m), s in sorted(series.items())
                                for c in statement_callouts(m, s)]
        found: dict[tuple, dict] = {}
        if originals and fmt == "json":
            # whether any figure can be marked yet: no history kept, no originals (086's
            # catch-up builds it company by company; the web says so instead of marking none)
            meta["history"] = store.history_kept(user_id, company_id)
        if originals and fmt == "json" and rows:
            found = point_in_time.originals(company_id, view, rows, store.originals(
                user_id, company_id, view, sorted({r["metric"] for r in rows}), known_on))
        printed: dict[int, dict] = {}
        if lines and fmt == "json" and rows:
            # 168: a reported figure is its source fact: (filing, tag, unit, period) -> its line
            keyed = [(i, (r["accession_no"], r["source_tag"].split(":", 1)[1], r["unit"],
                          r["period_start"], r["period_end"]))
                     for i, r in enumerate(rows)
                     if r["value_source"] == "reported" and r.get("accession_no")
                     and ":" in (r.get("source_tag") or "")
                     and not r["source_tag"].startswith(("derived:", "release:"))]
            by_key = store.printed_lines(user_id, [k for _, k in keyed])
            printed = {i: by_key[n] for n, (i, _) in enumerate(keyed) if n in by_key}
        if fmt == "csv":
            return csv_response(f"{company_id}-financials-{view}-{basis}.csv", FINANCIALS_CSV, ([
                r["metric"], view, r["period_start"], r["period_end"],
                _period("FY", r.get("fiscal_year"), r.get("fiscal_quarter")),
                _period("CY", r.get("calendar_year"), r.get("calendar_quarter")),
                r["value"], r["unit"], r["value_source"], r["accession_no"], r["form"],
                r["filed"], r["source_tag"], r["source_accessions"],
                filing_url(r.get("filer_cik"), r["accession_no"]), r["ingested_at"],
            ] for r in rows))
        return {**meta, "rows": [
            {
                "metric": r["metric"], "period_start": r["period_start"],
                "period_end": r["period_end"],
                "fiscal_period": _period("FY", r.get("fiscal_year"), r.get("fiscal_quarter")),
                "calendar_period": _period("CY", r.get("calendar_year"),
                                           r.get("calendar_quarter")),
                "value": r["value"], "unit": r["unit"], "value_source": r["value_source"],
                **({"inputs": r["inputs"]} if r.get("inputs") else {}),
                **({"not_meaningful": r.get("not_meaningful")} if readings else {}),
                **({"original": found.get((r["metric"], r["period_end"]))} if originals else {}),
                "citation": {"accession_no": r["accession_no"], "form": r["form"],
                             "filed": r["filed"], "xbrl_tag": r["source_tag"],
                             "source_accessions": r["source_accessions"],
                             "filing_url": filing_url(r.get("filer_cik"), r["accession_no"]),
                             **release_citation(r["source_tag"]),  # 165
                             **({"line": printed[i]} if i in printed else {})},  # 168
                "freshness": {"filed": r["filed"], "ingested_at": r["ingested_at"]},
            } for i, r in enumerate(rows)
        ]}

    @app.get("/v1/companies/{company_id}/per-share", response_model=dict)
    def per_share_figures(
        user_id: User, company_id: CompanyId,
        view: Annotated[Literal["quarter", "ttm", "annual"], Query(
            description="quarter, trailing twelve months to each quarter end, or fiscal year")]
            = "quarter",
        basis: Annotated[Literal["fiscal", "calendar"], Query(
            description="fiscal: every fiscal quarter; calendar: one per calendar quarter")]
            = "fiscal",
        shares: Annotated[Literal["adjusted", "as_filed"], Query(
            description="adjusted: every period on today's share basis (stock splits applied); "
                        "as_filed: as each filing states it")] = "adjusted",
        quarters: Annotated[int, Query(ge=1, le=MAX_FINANCIAL_QUARTERS)] = 40,
        as_of: Annotated[date | None, Query(
            description="a past day (YYYY-MM-DD): figures as they stood at its end, from the "
                        "filings filed by then (echoed as `known_on`)")] = None,
    ) -> dict:
        """EPS and weighted shares on one share basis by quarter, year or TTM, with the fiscal Q4
        and TTM figures derived (per_share.py's docstring is the spec). Gold and /financials keep
        every figure as filed. `as_of`: on the share basis of that day (splits restated by then)."""
        known_on = point_in_time.check(as_of, (today or today_eastern)())
        require(user_id, "financials", company_id)
        inputs = store.per_share_inputs(user_id, company_id, known_on)
        out = per_share.compute(inputs, view, shares)
        kept: dict[str, int] = {}
        rows = []
        for r in out["rows"]:  # newest first per metric
            if view != "annual" and basis == "calendar" and not r.pop("calendar_primary", True):
                continue
            r.pop("calendar_primary", None)
            if kept.get(r["metric"], 0) >= quarters:
                continue
            kept[r["metric"]] = kept.get(r["metric"], 0) + 1
            c = r["citation"]
            c["filing_url"] = filing_url(c.pop("filer_cik", None), c["accession_no"])
            rows.append(r)
        return {"company_id": company_id, "view": view, "basis": basis, "shares": shares,
                "as_of": _now(), **({"known_on": known_on} if known_on is not None else {}),
                "splits": out["splits"], "rows": rows}

    @app.get("/v1/companies/{company_id}/annual-per-share", response_model=dict)
    def annual_per_share(
        user_id: User, company_id: CompanyId,
        years: Annotated[int, Query(ge=1, le=30)] = 10,
        as_of: Annotated[date | None, Query(
            description="a past day (YYYY-MM-DD): figures as they stood at its end, from the "
                        "filings filed by then (echoed as `known_on`)")] = None,
    ) -> dict:
        """EPS and weighted shares for each fiscal year as gold believes them (gold.best_facts'
        annual rows, 256: the latest annual report to state the year; a loss year's diluted EPS its
        basic where only basic is tagged; gold keeps per-share figures as filed). The split-adjusted
        history, the derived fiscal Q4 and TTM are /per-share's (per_share.py). `as_of`: the
        filings filed by the end of that day."""
        known_on = point_in_time.check(as_of, (today or today_eastern)())
        require(user_id, "financials", company_id)
        rows = store.annual_per_share(user_id, company_id, years, known_on)
        return {"company_id": company_id, "as_of": _now(),
                **({"known_on": known_on} if known_on is not None else {}), "rows": [
            {
                "metric": r["metric"], "period_start": r["period_start"],
                "period_end": r["period_end"], "fiscal_period": None, "calendar_period": None,
                "value": r["value"], "unit": r["unit"], "value_source": "reported",
                "citation": {"accession_no": r["accession_no"], "form": r["form"],
                             "filed": r["filed"], "xbrl_tag": r["source_tag"],
                             "source_accessions": [r["accession_no"]],
                             "filing_url": filing_url(r["filer_cik"], r["accession_no"])},
                "freshness": {"filed": r["filed"], "ingested_at": r["ingested_at"]},
            } for r in rows
        ]}

    @app.get("/v1/companies/{company_id}/restatements", response_model=dict)
    def restatements(user_id: User, company_id: CompanyId, as_of: Annotated[date | None, Query(
            description="a past day (YYYY-MM-DD): figures as they stood at its end, from the "
                        "filings filed by then (echoed as `known_on`)")] = None) -> dict:
        """Every figure a later filing changed: the value first believed and the one after, each
        with its filing and the day, and the kind (split, another_line, same_line;
        point_in_time.py). Quarters and trailing twelve months' sums; `as_of`: changes filed by
        the end of that day. `history` false: no history is kept for the company yet."""
        known_on = point_in_time.check(as_of, (today or today_eastern)())
        require(user_id, "financials", company_id)
        found = store.restatements(user_id, company_id, known_on)
        return {"company_id": company_id, "as_of": _now(),
                **({"known_on": known_on} if known_on is not None else {}),
                "history": found["history"],
                "rows": point_in_time.restatement_rows(company_id, found["rows"])}

    segment_known: list[str] = []

    def segment_metric_names() -> list[str]:
        """Read once from the database (silver.segment_metrics): changed only by migrations."""
        if not segment_known:
            segment_known.extend(store.segment_metric_names())
        return segment_known

    @app.get("/v1/companies/{company_id}/segments", response_model=dict)
    def segments(
        user_id: User, company_id: CompanyId,
        axis: Annotated[SegmentAxis | None, Query(
            description="business_segment, geography, product_service or reconciliation"
                        " (corporate, eliminations); default: all")] = None,
        metric: Annotated[str | None, Query(
            description="e.g. revenue, operating_income; default: all")] = None,
        quarters: Annotated[int, Query(ge=1, le=40, description="latest periods")] = 8,
        view: Annotated[Literal["quarter", "ttm"], Query(
            description="quarter, or trailing twelve months ending each quarter")] = "quarter",
        basis: Annotated[Literal["fiscal", "calendar"], Query(
            description="fiscal: every fiscal quarter; calendar: one per calendar quarter")]
            = "fiscal",
        fmt: Annotated[Literal["json", "csv"], Query(
            alias="format", description="csv: one row per value, with its source filing")]
            = "json",
    ) -> dict | Response:
        """Revenue, operating income and other metrics per segment member, from the filings'
        XBRL dimensions. Values are exact decimal strings; each cites its filing."""
        names = segment_metric_names()
        if metric is not None and metric not in names:
            raise HTTPException(422, f"unknown segment metric; one of {names}")
        require(user_id, "financials", company_id)
        rows = store.segments(user_id, company_id, axis, metric, quarters, view, basis)
        if fmt == "csv":
            return csv_response(f"{company_id}-segments-{view}-{basis}.csv", SEGMENTS_CSV, ([
                r["axis"], r["member"], r["member_label"], r["metric"], view,
                r["period_start"], r["period_end"],
                _period("FY", r.get("fiscal_year"), r.get("fiscal_quarter")),
                _period("CY", r.get("calendar_year"), r.get("calendar_quarter")),
                r["value"], r["unit"], r["value_source"], r["accession_no"], r["form"],
                r["filed"], r["source_tag"], r["axis_qname"], r["source_accessions"],
                filing_url(r.get("filer_cik"), r["accession_no"]), r["ingested_at"],
            ] for r in rows))
        return {"company_id": company_id, "view": view, "basis": basis, "as_of": _now(),
                "axis": axis, "metric": metric, "rows": [
            {
                "axis": r["axis"], "member": r["member"], "member_label": r["member_label"],
                "member_aliases": r.get("member_aliases") or [],
                "metric": r["metric"], "period_start": r["period_start"],
                "period_end": r["period_end"],
                "fiscal_period": _period("FY", r.get("fiscal_year"), r.get("fiscal_quarter")),
                "calendar_period": _period("CY", r.get("calendar_year"),
                                           r.get("calendar_quarter")),
                "value": str(r["value"]), "unit": r["unit"], "value_source": r["value_source"],
                "citation": {"accession_no": r["accession_no"], "form": r["form"],
                             "filed": r["filed"], "xbrl_tag": r["source_tag"],
                             "xbrl_axis": r["axis_qname"], "xbrl_member": r["member"],
                             "source_accessions": r["source_accessions"],
                             "filing_url": filing_url(r.get("filer_cik"), r["accession_no"])},
                "freshness": {"filed": r["filed"], "ingested_at": r["ingested_at"]},
            } for r in rows
        ]}

    @app.get("/v1/companies/{company_id}/filings")
    def filings(user_id: User, company_id: CompanyId,
                limit: Annotated[int, Query(ge=1, le=20)] = 8,
                accession_no: Annotated[str | None, Query(
                    pattern=r"^\d{10}-\d{2}-\d{6}$",
                    description="only this filing (any age): the reader's outline")] = None,
                as_of: Annotated[date | None, Query(
                    description="a past day: filings filed by its end (echoed as `known_on`)")]
                = None,
                ) -> dict:
        """Parsed filings, newest first, with their sections (titles and sizes, no text)."""
        known_on = point_in_time.check(as_of, (today or today_eastern)())
        require(user_id, "filings", company_id)
        return {"company_id": company_id, "as_of": _now(),
                **({"known_on": known_on} if known_on is not None else {}),
                "filings": store.filings(user_id, company_id, limit, accession_no, known_on)}

    @app.get("/v1/filings/latest")
    def latest_filings(user_id: User,
                       limit: Annotated[int, Query(ge=1, le=50)] = 20) -> dict:
        """Newest parsed filings across the companies the caller can read filings for."""
        access = readable(user_id)
        companies = access.ids("filings")
        rows = store.latest_filings(user_id, companies, limit) if companies != [] else []
        # layer 1 on every row, also when no id list went into the query
        return {"as_of": _now(), "filings": [
            r for r in rows if "filings" in access.get(r["company_id"], set())]}

    @app.get("/v1/companies/{company_id}/sections/{section_key}")
    def sections(
        user_id: User, company_id: CompanyId,
        section_key: Annotated[str, Path(pattern=SECTION,
                                         description='10-K "1A", 10-Q "II-1A", 8-K "2.02", 20-F'
                                                     ' "3.D", 6-K "6-K", 40-F exhibit'
                                                     ' "EX-99.B3(A)"')],
        form: Annotated[str | None, Query(pattern=r"^(10-K|10-Q|8-K|20-F|40-F|6-K)$")] = None,
        accession_no: Annotated[str | None, Query(pattern=r"^\d{10}-\d{2}-\d{6}$")] = None,
        limit: Annotated[int, Query(ge=1, le=5)] = 1,
        max_chars: Annotated[int, Query(ge=100, le=1_000_000, description=(
            "the web reader asks for the whole section; the longest are about 400,000"))] = 8_000,
        as_of: Annotated[date | None, Query(
            description="a past day: the newest filings filed by its end (echoed as "
                        "`known_on`)")] = None,
    ) -> dict:
        """A section's text (10-K "1A", 10-Q "II-1A", 8-K "2.02", "EX-99.1") from the company's
        newest filings that have it (`limit`, of one `form` if given) or from the filing named,
        with its citation and character offsets."""
        known_on = point_in_time.check(as_of, (today or today_eastern)())
        require(user_id, "filings", company_id)
        rows = store.sections(user_id, company_id, section_key, form, accession_no, limit,
                              max_chars, known_on)
        return {"company_id": company_id, "as_of": _now(),
                **({"known_on": known_on} if known_on is not None else {}), "sections": [
            {
                "section_key": r["section_key"], "title": r["title"], "text": r["text"],
                "truncated": r["total_chars"] > len(r["text"]),
                "total_chars": r["total_chars"],
                "citation": {"accession_no": r["accession_no"], "form": r["form"],
                             "filed": r["filed"], "period_of_report": r["period_of_report"],
                             "section_key": r["section_key"], "document_url": r["document_url"],
                             "char_start": r["char_start"], "char_end": r["char_end"]},
                "freshness": {"filed": r["filed"], "ingested_at": r["ingested_at"]},
            } for r in rows
        ]}

    def own_datasets(user_id: str, ast: Node) -> dict[str, DatasetInfo] | None:
        """The caller's own datasets a formula names (mine.<dataset>.<field>), read only when it
        names one: a formula of Tributary's figures alone costs nothing more."""
        names = mine_refs(ast)
        if not names:
            return None
        if userdata is None:
            raise HTTPException(503, "your data is unavailable")
        return userdata.catalog(user_id, sorted(names))

    def checked(user_id: str, body: FormulaRequest) -> tuple[Node, Analysis]:
        try:
            ast = parse(body.formula)
            a = analyze(ast, body.view, own_datasets(user_id, ast))
        except FormulaError as e:
            raise HTTPException(422, {"errors": [x.to_dict() for x in e.all()]}) from None
        if a.bare and not body.default_company:
            raise HTTPException(422, {"errors": [_no_default(a.bare).to_dict()]})
        return ast, a

    def not_yours(user_id: str, tickers: dict[str, tuple[int, int]]) -> list[dict]:
        """The same error for a ticker that matches nothing and one the caller can't read;
        suggestions come only from the caller's own companies."""
        mine = sorted(c for c, tiers in readable(user_id).items() if "financials" in tiers)
        names = [t for ts in (store.tickers(user_id, mine) if mine else {}).values() for t in ts]
        out = []
        for t, (pos, length) in tickers.items():
            s = suggest(t, names)
            out.append(FormulaError(f"{t} isn't one of your companies", pos, length,
                                    f"Did you mean {s}?" if s else
                                    "Only companies granted to you can be charted",
                                    code="company").to_dict())
        return out

    @app.post("/v1/formulas/validate")
    def validate_formula(user_id: User, body: FormulaRequest) -> dict:
        """Parse and check a formula: names, units, limits, and that every ticker is one of
        the caller's companies. Reads no financial data."""
        try:
            ast, a = checked(user_id, body)
        except HTTPException as e:
            if e.status_code != 422:
                raise
            return {"valid": False, **e.detail}
        resolved = store.resolve_tickers(user_id, sorted(a.tickers)) if a.tickers else {}
        if a.tickers:
            mine = {c for c, tiers in readable(user_id).items() if "financials" in tiers}
            bad = {t: p for t, p in a.tickers.items() if resolved.get(t) not in mine}
            if bad:
                return {"valid": False, "errors": not_yours(user_id, bad)}
        ids = {resolved[t] for t in a.tickers} | ({body.default_company} if a.bare else set())
        return {"valid": True, "unit": a.unit, "display": a.display,
                "alignment": alignment(body.basis, ids),
                "ast": to_dict(ast), "inputs": _inputs(a, {**resolved, None: body.default_company})}

    @app.post("/v1/formulas/evaluate")
    def evaluate_formula(user_id: User, body: FormulaRequest) -> dict:
        """A formula's series. Every company it references is checked (layer 1) before the
        query, which runs under RLS like every Store query. The caller's own data
        (mine.<dataset>.<field>) is read under its owner-only RLS (query_api.datasets)."""
        ast, a = checked(user_id, body)
        resolved = store.resolve_tickers(user_id, sorted(a.tickers)) if a.tickers else {}
        companies: dict[str | None, str] = {t: resolved[t] for t in a.tickers if t in resolved}
        if a.bare and body.default_company:
            companies[None] = body.default_company
            require(user_id, "financials", body.default_company)
        checks: dict[str, bool] = {}
        denied = {}
        for t, p in a.tickers.items():
            cid = resolved.get(t)
            if cid is not None and cid not in checks:
                checks[cid] = allowed(user_id, "financials", cid)
            if cid is None or not checks[cid]:
                denied[t] = p
        if denied:
            raise HTTPException(403, {"errors": not_yours(user_id, denied)})
        known_on = point_in_time.check(body.as_of, (today or today_eastern)())
        compiled = compile_formula(ast, a, companies, body.basis, body.start, body.end, known_on)
        rows = store.formula(user_id, compiled)
        # 057: amounts are in each company's own currency (056). Inputs in two currencies can't be
        # added, subtracted or divided: Tributary converts none. One currency: the series' money is
        # in it (`currency`, only when not USD, so a dollar formula's JSON is as before).
        currencies = _input_currencies(rows)
        mixed = sorted(set().union(*currencies.values())) if currencies else []
        if len(mixed) > 1:
            raise HTTPException(422, {"errors": [_mixed_currencies(body.formula, a,
                                                                   currencies).to_dict()]})
        currency = mixed[0] if mixed else "USD"
        return {
            "formula": body.formula, "unit": a.unit, "display": a.display,
            **({"currency": currency} if currency != "USD" and a.unit in MONEY_UNITS else {}),
            "basis": body.basis, "view": body.view,
            "alignment": compiled.alignment, "as_of": _now(),
            **({"known_on": known_on} if known_on is not None else {}),
            "inputs": _inputs(a, companies, currencies),
            "points": [_point(r, compiled.alignment, [i.ref for i in a.inputs]) for r in rows],
        }

    return app


def _no_default(at: tuple[int, int]) -> FormulaError:
    return FormulaError("Metrics without a ticker need a default company", at[0], at[1],
                        "Choose a default company, or write TICKER.metric", code="company")


MONEY_UNITS = ("USD", "USD/shares")


def _input_currencies(rows: list[dict]) -> dict[int, set[str]]:
    """input index -> the currencies of its rows' amounts (057; each company has one: 056)."""
    out: dict[int, set[str]] = {}
    for r in rows:
        for x in r["inputs"]:
            c = currency_of(x.get("unit"))
            if c is not None:
                out.setdefault(x["input"], set()).add(c)
    return out


def _mixed_currencies(formula: str, a: Analysis, currencies: dict[int, set[str]]) -> FormulaError:
    said = "; ".join(f"{a.inputs[i].ref} is in {', '.join(sorted(cs))}"
                     for i, cs in sorted(currencies.items()))
    return FormulaError(f"These figures are in different currencies ({said}): Tributary doesn't "
                        "convert currencies, so a formula can't combine them", 0,
                        max(1, len(formula)),
                        "Chart each company on its own, or compare ratios such as margins and "
                        "growth, which have no currency", code="currency")


def _inputs(a: Analysis, companies: dict[str | None, str | None],
            currencies: dict[int, set[str]] | None = None) -> list[dict]:
    def currency(i: int) -> dict:
        cs = (currencies or {}).get(i, set())
        return {"currency": next(iter(cs))} if len(cs) == 1 and cs != {"USD"} else {}

    def unit(inp: Input) -> str:
        if inp.dataset is None:
            return CATALOG[inp.metric][0]
        return FIELD_UNITS[a.datasets[inp.dataset].unit_of(inp.metric)][2]

    return [{"input": i, "ref": inp.ref, "ticker": inp.ticker,
             "company_id": companies.get(inp.ticker), "metric": inp.metric, "span": inp.span,
             "lag_quarters": inp.lag, "unit": unit(inp), **currency(i),
             # B2c: the caller's own dataset this input reads (additive: only then)
             **({"dataset": inp.dataset, "dataset_id": a.datasets[inp.dataset].dataset_id}
                if inp.dataset else {})}
            for i, inp in enumerate(a.inputs)]


def _point(r: dict, align: str, refs: list[str] | None = None) -> dict:
    """One point with its inputs' provenance. `not_meaningful` (F7a, item 7): the reason an input
    reads n/m by migration 035, the tables' rule, so a chart leaves a gap and says why instead of
    plotting the raw ratio; with several inputs it names the input. `value` stays the exact
    figure, so an older web app that ignores the field draws what it always drew."""
    year, quarter = divmod(r["period_key"], 4)
    prefix = "FY" if align == "fiscal" and r["fiscal_key"] else "CY"
    inputs = [{
        # the caller's own data (B2c): no filing to cite, the day it was known instead
        "input": x["input"], "period_start": None, "period_end": x["period_end"],
        "value": x["value"], "value_source": "yours", "citation": None,
        "known_at": x["filed"],
    } if x["value_source"] == "yours" else {
        "input": x["input"], "period_start": x["period_start"], "period_end": x["period_end"],
        "value": x["value"], "value_source": x["value_source"],
        **({"not_meaningful": x["not_meaningful"]} if x.get("not_meaningful") else {}),
        "citation": {"accession_no": x["accession_no"], "form": x["form"], "filed": x["filed"],
                     "source_accessions": x["source_accessions"],
                     "filing_url": filing_url(x.get("filer_cik"), x["accession_no"])},
        "freshness": {"filed": x["filed"], "ingested_at": x["ingested_at"]},
    } for x in r["inputs"]]
    nm = next((x for x in r["inputs"] if x.get("not_meaningful")), None)
    reason = None
    if nm is not None:
        ref = (refs or [])[nm["input"]] if nm["input"] < len(refs or []) else None
        reason = nm["not_meaningful"] if not refs or len(refs) == 1 or ref is None \
            else f"{ref}: {nm['not_meaningful']}"
    return {"period": f"{prefix}{year} Q{quarter + 1}", "period_key": r["period_key"],
            "period_end": r["period_end"], "value": r["value"], "inputs": inputs,
            **({"not_meaningful": reason} if reason else {}),
            "source_accessions": sorted({a for x in r["inputs"] for a in x["source_accessions"]})}


_PROFILE = {"name": None, "sic": None, "industry": None, "exchanges": None}


def _now() -> str:
    return datetime.now(UTC).isoformat()
