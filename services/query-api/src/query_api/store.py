"""Layer 2: every query runs as the query_api role with the caller's user_id set, so Postgres
row-level security (db/migrations/007_query_api_rls.sql) filters rows even if layer 1 were
skipped."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol

import psycopg
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row

from query_api.formula import Compiled
from query_api.screener import Compiled as Screen

# Every query: SET LOCAL ROLE doesn't apply the role's own settings (those apply at login), so
# a timeout on query_api would never reach these sessions. Search sets its own, longer one.
QUERY_TIMEOUT = "5s"
SEARCH_TIMEOUT = "8s"
# /v1/search's orders (gold.search_page's p_sort): fixed SQL chosen by a validated key, never text
SEARCH_ORDERS = {
    "relevance": "h.rank DESC, h.filed DESC, h.accession_no, h.section_key",
    "date": "h.filed DESC, h.rank DESC, h.accession_no, h.section_key",
}
# A recap's one-time-item flags are optional: a slow pass must cost the panel little, and never
# all of it (ui.py answers without them).
FLAGS_TIMEOUT = "2s"
# Data notes: a 10-K/10-Q filed in the last BEHIND_DAYS whose XBRL isn't in companyfacts yet.
BEHIND_DAYS = 120
# silver.filings.filed_on (migration 032) is the date from the row's own base table, so a filter
# on it reaches both UNION branches. Up to this many days from filing_date (a filing accepted
# after hours before a long weekend is dated days later), so bounds on it carry this margin.
FILED_ON_MARGIN_DAYS = 7
# 155: a figure gold read or computed (a `derived:` source tag: the no-debt zero, gross profit as
# revenue or net sales less cost) reads as derived, whatever gold's own value_source says, so no
# reader seals it as a figure the filing states. shapes.value_source_shown is its Python twin.
DERIVED_SHOWN = "CASE WHEN source_tag LIKE 'derived:%%' THEN 'derived' ELSE value_source END"
# The companies the caller can read at any tier, as their CIKs: a base column of silver.filings
# (company_id comes from a join inside each UNION branch), in the caller's session under RLS.
READABLE_CIKS = """ARRAY(SELECT k.cik FROM silver.company_ciks k WHERE k.company_id IN (
    SELECT r FROM authz.readable_companies('financials') r
    UNION SELECT r FROM authz.readable_companies('filings') r))"""
HEADLINE = ("StartSel=«, StopSel=», MaxWords=35, MinWords=15, MaxFragments=2,"
            " FragmentDelimiter=\" … \"")
_QUOTED = re.compile(r'(-?)"([^"]*)"')
_OR = re.compile(r"(?:^|\s)or(?:\s|$)", re.IGNORECASE)


def exact_phrases(q: str) -> str | None:
    """The quoted phrases of a web-search query that must match their exact words (migration
    065: "liquid cooling" never "liquid-cooled"), as web-search text for the 'simple' tsquery
    gold.search_page tests each passage's own text with; None when there is nothing to test.
    Each phrase not excluded ("-" before it) of two or more words counts; a quoted single word
    stays a word, stemmed like the rest. None when the query has an `or` outside quotes: an exact
    AND of the phrases would narrow an either-or, so such a query stays stemmed."""
    if _OR.search(_QUOTED.sub(" ", q)):
        return None
    phrases = [p.strip() for neg, p in _QUOTED.findall(q)
               if not neg and len(re.findall(r"\w+", p)) >= 2]
    return " ".join(f'"{p}"' for p in phrases) or None
# Store.cadence: the annual and quarterly reports in the filing index, and how recent a quarter in
# gold must be for a 20-F/40-F filer's figures to count as quarters (some furnish them on 6-Ks).
PERIODIC_FORMS = ("10-K", "10-K/A", "10-KT", "10-KT/A", "10-Q", "10-Q/A", "10-QT", "10-QT/A",
                  "20-F", "20-F/A", "40-F", "40-F/A")
CADENCE_RECENT_DAYS = 800


def cadence_of(recent: bool, quarters: bool, years: bool, figures: bool,
               latest_form: str | None) -> str | None:
    """'annual' when the company reports once a year: gold has years (TTM rows) and no quarter in
    the last CADENCE_RECENT_DAYS, and its latest annual or quarterly report is a 20-F or 40-F (or,
    with no such report in the index at all, gold has never had a quarter: the facts' period
    lengths). Never because figures stopped: a US filer whose figures end years ago (EIDP files
    10-Qs; its figures end in 2019) stays 'quarterly' and its figures read as old. None without
    figures."""
    if recent:
        return "quarterly"
    if years and latest_form is not None and latest_form.startswith(("20-F", "40-F")):
        return "annual"
    if years and latest_form is None and not quarters:
        return "annual"
    return "quarterly" if (figures or years) else None


class SearchTooBroad(Exception):
    """Ranking every match took longer than SEARCH_TIMEOUT."""


class Pool(Protocol):
    def connection(self) -> Any: ...  # context manager yielding a psycopg.Connection


class Store:
    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    @contextmanager
    def _session(self, user_id: str, known_on: date | None = None) -> Iterator[psycopg.Cursor]:
        """A transaction as query_api with app.user_id set (RLS). known_on: an as-of read (B1,
        migrations 085-087): "today" is that day for the readings (gold.is_stale reads
        tributary.today), for this transaction only."""
        with self._pool.connection() as conn, conn.transaction(), \
                conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SET LOCAL ROLE query_api")
            cur.execute(f"SET LOCAL statement_timeout = '{QUERY_TIMEOUT}'")
            # These queries read few rows but cost a lot on paper (a LATERAL is charged the RLS
            # policy's hashed subplan on every rescan), so JIT compiled them for 0.7-1.6 s to
            # save nothing (hermes and local plans, migration 032).
            cur.execute("SET LOCAL jit = off")
            cur.execute("SELECT set_config('app.user_id', %s, true)", (user_id,))
            if known_on is not None:
                cur.execute("SELECT set_config('tributary.today', %s, true)",
                            (known_on.isoformat(),))
            try:
                yield cur
            finally:  # don't leak the role or user into an enclosing transaction
                # (a failed transaction is rolled back, which undoes both anyway)
                if conn.info.transaction_status != TransactionStatus.INERROR:
                    cur.execute("RESET ROLE")
                    cur.execute("SELECT set_config('app.user_id', '', true)")

    def metric_names(self) -> dict[str, list[str]]:
        """{metrics: silver.metrics, derived_metrics: gold.derived_metrics}, by name."""
        with self._session("") as cur:
            cur.execute(
                "SELECT ARRAY(SELECT metric FROM silver.metrics ORDER BY 1) AS metrics,"
                "       ARRAY(SELECT metric FROM gold.derived_metrics ORDER BY 1)"
                "           AS derived_metrics")
            return dict(cur.fetchone() or {})

    def search(self, user_id: str, q: str, limit: int = 5, only: list[str] | None = None,
               readable_only: bool = False) -> list[dict]:
        """Best matches for what someone typed: a ticker, a CIK, or part of a name
        (silver.search_companies has the ranking). only: just these companies (the caller's
        readable ones, for a demo that lists nothing else); None: every company. readable_only:
        the same narrowing when the catalog is public (no id list; RLS on the authz tables).
        Narrowed before LIMIT, so a page of unreadable matches can't hide a readable one."""
        narrow = (" AND r.company_id IN (SELECT x FROM authz.readable_companies('financials') x)"
                  if readable_only else "")
        with self._session(user_id) as cur:
            cur.execute(
                "SELECT r.company_id, r.name, r.matched_on, r.matched_alias, r.is_current,"
                "       c.sic, c.sic_description AS industry, c.exchanges, c.tickers"
                " FROM silver.search_companies(%(q)s) WITH ORDINALITY r"
                " JOIN silver.companies c USING (company_id)"
                " WHERE (%(only)s::text[] IS NULL OR r.company_id = ANY(%(only)s::text[]))" + narrow
                + " ORDER BY r.ordinality LIMIT %(limit)s",
                {"q": q, "only": only, "limit": limit})
            return cur.fetchall()

    def catalog_companies(self, user_id: str) -> frozenset[str]:
        """The public catalog's company ids while it is public (authz.public_access, written by
        authz-sync; RLS shows it only to a session with a user). Empty while closed."""
        with self._session(user_id) as cur:
            cur.execute("SELECT DISTINCT company_id FROM authz.public_access")
            return frozenset(r["company_id"] for r in cur.fetchall())

    def figures_landed_at(self) -> datetime | None:
        """When the nightly figures last landed (tributary 110, ops.figures_landed_at: the
        financials-bulk job's coverage report, its last step); None before any run. A timestamp
        only, read without a user (the alerts job's watches, watch_job.py)."""
        with self._session("") as cur:
            cur.execute("SELECT ops.figures_landed_at() AS at")
            row = cur.fetchone()
            return row["at"] if row else None

    def profiles(self, user_id: str, company_ids: list[str]) -> dict[str, dict]:
        """company_id → name, sic, industry, exchanges."""
        with self._session(user_id) as cur:
            cur.execute("SELECT company_id, name, sic, sic_description AS industry, exchanges"
                        " FROM silver.companies WHERE company_id = ANY(%s)", (company_ids,))
            return {r.pop("company_id"): r for r in cur.fetchall()}

    def resolve_tickers(self, user_id: str, tickers: list[str]) -> dict[str, str]:
        """ticker → company_id, by silver.resolve_company's best ticker match (public identity).
        Tickers that match nothing are absent."""
        with self._session(user_id) as cur:
            cur.execute(
                "SELECT t.ticker,"
                "       (SELECT r.company_id FROM silver.resolve_company(t.ticker)"
                "        WITH ORDINALITY r WHERE r.matched_on = 'ticker'"
                "        ORDER BY r.ordinality LIMIT 1) AS company_id"
                " FROM unnest(%s::text[]) t(ticker)", (tickers,))
            return {r["ticker"]: r["company_id"] for r in cur.fetchall() if r["company_id"]}

    def resolve_companies(self, user_id: str, names: list[str]) -> dict[str, str]:
        """name (a ticker or a CIK) → company_id, by silver.resolve_company's best ticker or CIK
        match (public identity; a CIK of any company in a lineage). Names matching neither are
        absent. The spreadsheet route (query_api.sheets)."""
        with self._session(user_id) as cur:
            cur.execute(
                "SELECT t.name,"
                "       (SELECT r.company_id FROM silver.resolve_company(t.name)"
                "        WITH ORDINALITY r WHERE r.matched_on IN ('ticker', 'cik')"
                "        ORDER BY r.ordinality LIMIT 1) AS company_id"
                " FROM unnest(%s::text[]) t(name)", (names,))
            return {r["name"]: r["company_id"] for r in cur.fetchall() if r["company_id"]}

    def tickers(self, user_id: str, company_ids: list[str]) -> dict[str, list[str]]:
        """company_id → its current tickers."""
        with self._session(user_id) as cur:
            cur.execute("SELECT company_id, array_agg(DISTINCT upper(alias) ORDER BY upper(alias))"
                        "  AS tickers"
                        " FROM silver.company_aliases"
                        " WHERE alias_type = 'ticker' AND valid_to IS NULL"
                        "   AND company_id = ANY(%s)"
                        " GROUP BY company_id", (company_ids,))
            return {r["company_id"]: r["tickers"] for r in cur.fetchall()}

    def formula(self, user_id: str, compiled: Compiled) -> list[dict]:
        """Points of a compiled formula (query_api.formula.compile)."""
        with self._session(user_id) as cur:
            cur.execute(compiled.sql, compiled.params)  # pyright: ignore[reportArgumentType]
            return cur.fetchall()

    def screen(self, user_id: str, compiled: Screen, known_on: date | None = None) -> list[dict]:
        """Rows of a compiled screen (query_api.screener); known_on: one compiled as of that day,
        read with "today" that day."""
        with self._session(user_id, known_on) as cur:
            cur.execute(compiled.sql, compiled.params)  # pyright: ignore[reportArgumentType]
            return cur.fetchall()

    def expected_filings(self, user_id: str, company_ids: list[str] | None, as_of: date,
                         periods: int) -> list[dict]:
        """Estimated next 10-Q/10-K filings (gold.expected_filings; public filing index).
        company_ids None: every company the caller can read (gold.expected_filings_recent)."""
        with self._session(user_id) as cur:
            if company_ids is None:
                cur.execute("SELECT * FROM gold.expected_filings_recent(%s, %s)",
                            (as_of, periods))
            else:
                cur.execute("SELECT * FROM gold.expected_filings(%s, %s, %s)",
                            (company_ids, as_of, periods))
            return cur.fetchall()

    def last_reports(self, user_id: str, company_ids: list[str]) -> dict[str, dict]:
        """company_id → its latest 10-K/10-Q (or amendment) from the public filing index."""
        with self._session(user_id) as cur:
            cur.execute("SELECT DISTINCT ON (company_id) company_id, accession_no, form,"
                        "       filing_date, period_end"
                        " FROM silver.company_reports(%s)"
                        " ORDER BY company_id, filing_date DESC, accession_no DESC",
                        (company_ids,))
            return {r.pop("company_id"): r for r in cur.fetchall()}

    def filing(self, user_id: str, accession_no: str,
               company_id: str | None = None) -> dict | None:
        """A filing's company, form, dates and period from the public filing index. A combined
        report is filed under each co-registrant (Southern Co's 10-Q under Georgia Power too):
        `company_id` names the one asked about (None when the filing isn't under it); without
        it, the company whose CIK starts the accession number (the parent files its own), then
        the lowest CIK."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT f.company_id, f.cik, f.form, f.filing_date,
                       coalesce(f.report_date, d.period_of_report) AS period_end
                FROM silver.filings f
                LEFT JOIN bronze.filing_documents d ON d.accession_no = f.accession_no
                WHERE f.accession_no = %(a)s AND f.company_id IS NOT NULL
                  AND (%(c)s::text IS NULL OR f.company_id = %(c)s)
                ORDER BY left(f.accession_no, 10) = f.cik DESC, f.report_date IS NULL, f.cik
                LIMIT 1
                """, {"a": accession_no, "c": company_id})
            return cur.fetchone()

    def filings_meta(self, user_id: str, accession_nos: list[str]) -> dict[str, dict]:
        """accession_no → form, filed, period_end from the public filing index."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (accession_no) accession_no, form, filing_date AS filed,
                       report_date AS period_end
                FROM silver.filings
                WHERE accession_no = ANY(%s)
                ORDER BY accession_no, report_date IS NULL, cik
                """, (accession_nos,))
            return {r.pop("accession_no"): r for r in cur.fetchall()}

    def recap(self, user_id: str, company_id: str, accession_no: str, period_end: date | None,
              metrics: list[str]) -> list[dict]:
        """gold.filing_recap rows. Without a period of report, the latest period this filing
        is cited for (under RLS like the rest)."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT r.*,
                       -- 155: a ratio the company's kind doesn't make first (a lender's gross
                       -- margin), as gold.reading reads it
                       coalesce(gold.not_meaningful_for(r.metric, (
                                    SELECT c.sic FROM silver.companies c
                                    WHERE c.company_id = %(company)s)),
                                gold.not_meaningful(r.metric, r.value, (
                           SELECT d.inputs FROM gold.derived_financials d
                           WHERE d.company_id = %(company)s AND d.span = r.span
                             AND d.metric = r.metric AND d.period_end = r.period_end),
                           NULL, gold.amount_currency(%(company)s)))  -- 057
                           AS not_meaningful
                FROM gold.filing_recap(
                    %(company)s,
                    coalesce(%(period_end)s::date,
                             (SELECT max(q.period_end) FROM gold.quarterly_financials q
                              WHERE q.company_id = %(company)s
                                AND q.accession_no = %(accession)s)),
                    %(metrics)s) r
                """, {"company": company_id, "period_end": period_end,
                      "accession": accession_no, "metrics": metrics})
            return cur.fetchall()

    def filing_flags(self, user_id: str, accession_no: str) -> list[dict]:
        """gold.filing_flags rows (RLS: filings tier), under its own short timeout."""
        with self._session(user_id) as cur:
            cur.execute(f"SET LOCAL statement_timeout = '{FLAGS_TIMEOUT}'")
            cur.execute("SELECT * FROM gold.filing_flags(%s)", (accession_no,))
            return cur.fetchall()

    def peers(self, user_id: str, company_id: str, granted: list[str] | None,
              revenue: Decimal | None, limit: int, granted_only: bool = False) -> list[dict]:
        """Ranked peer candidates (gold.peer_candidates): SIC level, then the same revenue size
        band as `revenue` (only companies in `granted` have one; RLS applies too), then the
        same filer category, then revenue closeness, then name. A candidate's revenue is read as
        the screener sorts it (gold.latest_reading, 035): a TTM over 300 days behind the
        company's own latest period, or not meaningful, gives no band and no closeness.
        granted_only: only candidates in `granted`. granted None: the catalog is public at this
        tier, RLS alone bounds the revenue (query_api.authorizer.Readable)."""
        gate = "" if granted is None else "WHERE p.company_id = ANY(%(granted)s)"
        only = ("p.company_id IN (SELECT x FROM authz.readable_companies('financials') x)"
                if granted is None else "p.company_id = ANY(%(granted)s)")
        with self._session(user_id) as cur:
            cur.execute(
                f"""
                SELECT p.company_id, p.sic_level, p.same_filer_category,
                       gold.revenue_band(r.value) AS revenue_band
                FROM gold.peer_candidates(%(company)s) p
                JOIN silver.companies c ON c.company_id = p.company_id
                LEFT JOIN LATERAL (
                    SELECT CASE WHEN x.status IS NULL OR x.status = 'behind'
                                THEN x.value END AS value
                    FROM gold.latest_period(p.company_id) lp
                    CROSS JOIN LATERAL gold.latest_reading(p.company_id, 'ttm', 'revenue',
                                                           c.sic, lp.latest) x
                    {gate}
                ) r ON true
                WHERE NOT %(granted_only)s OR {only}
                ORDER BY p.sic_level DESC,
                         coalesce(gold.revenue_band(r.value)
                                  = gold.revenue_band(%(revenue)s::numeric), false) DESC,
                         p.same_filer_category DESC,
                         CASE WHEN r.value > 0 AND %(revenue)s::numeric > 0
                              THEN abs(ln(r.value / %(revenue)s::numeric)) END NULLS LAST,
                         c.name, p.company_id
                LIMIT %(limit)s
                """, {"company": company_id, "granted": granted, "revenue": revenue,
                      "limit": limit, "granted_only": granted_only})
            return cur.fetchall()

    def business_peers(self, user_id: str, company_id: str) -> dict:
        """Peers by business (migrations 047, 160) for one company, under RLS (`filings` on both
        sides): its profile (None: no usable business section, or the caller can't read its
        filings), its stored neighbours, competitor mentions both ways with the sentence to cite,
        and business relations both ways (which pairs, and whether one holds a majority of the
        other or, since business-3, a stake of 10% or more). Primary-key and index reads of one
        company only."""
        with self._session(user_id) as cur:
            cur.execute("SELECT accession_no, section_key, filed, terms, computed_at"
                        " FROM gold.business_profiles WHERE company_id = %s", (company_id,))
            profile = cur.fetchone()
            if profile is None:
                return {"profile": None, "peers": [], "mentions": [], "relations": []}
            cur.execute("SELECT peer_id, similarity, terms FROM gold.business_peers"
                        " WHERE company_id = %s", (company_id,))
            peers = cur.fetchall()
            cur.execute(
                "SELECT company_id, named_id, accession_no, section_key, char_start, char_end"
                " FROM gold.business_mentions WHERE company_id = %(c)s OR named_id = %(c)s"
                " ORDER BY company_id, named_id, char_start", {"c": company_id})
            mentions = cur.fetchall()
            cur.execute(
                "SELECT company_id, named_id, bool_or(ownership) AS ownership"
                " FROM gold.business_relations WHERE company_id = %(c)s OR named_id = %(c)s"
                " GROUP BY company_id, named_id ORDER BY company_id, named_id", {"c": company_id})
            return {"profile": profile, "peers": peers, "mentions": mentions,
                    "relations": cur.fetchall()}

    RELATIONS = """
        SELECT r.company_id, r.named_id, r.accession_no, r.section_key, r.char_start, r.char_end,
               r.ownership, s.form, s.filed, s.cik, s.sentence,
               c.name AS other_name, c.tickers AS other_tickers
        FROM gold.business_relations r
        LEFT JOIN LATERAL (
            SELECT x.form, x.filed, x.cik,
                   substr(x.text, r.char_start - x.char_start + 1, r.char_end - r.char_start)
                       AS sentence
            FROM gold.filing_sections x
            WHERE x.company_id = r.company_id AND x.accession_no = r.accession_no
              AND x.section_key = r.section_key
              AND x.char_start <= r.char_start AND r.char_end <= x.char_end
            LIMIT 1) s ON true
        LEFT JOIN silver.companies c ON c.company_id = {other}
        WHERE {side} = %(c)s
        ORDER BY {other}, r.accession_no, r.char_start
        LIMIT %(limit)s
        """

    def business_relations(self, user_id: str, company_id: str, limit: int) -> dict:
        """Business relations (migration 160) both ways for one company, under RLS (`filings` on
        the company whose text states each one): `names` are the sentences of its own business
        section naming another company, `named_by` the sentences of other companies' business
        sections naming it. Each row carries the sentence sliced from the served section by the
        relation's document offsets (NULL when no served section holds them) and the other
        company's public name and tickers. At most `limit` + 1 rows a side (the route says
        `truncated`). An index read each way: the primary key, then business_relations_named."""
        out: dict = {}
        with self._session(user_id) as cur:
            for key, side, other in (("names", "r.company_id", "r.named_id"),
                                     ("named_by", "r.named_id", "r.company_id")):
                cur.execute(self.RELATIONS.format(side=side, other=other),
                            {"c": company_id, "limit": limit + 1})
                out[key] = cur.fetchall()
        return out

    def business_text(self, user_id: str, company_id: str, days: int) -> dict | None:
        """The company's latest stored annual report (10-K or 20-F) filed in the last `days` and
        its business section as parsed (a 10-K's Item 1, a 20-F's Item 4; the longest parse:
        `chars`, `title`; both None without one), to say why it has no business profile
        (query_api/peers.py). None: no annual report stored. They come from the filing index by
        the company's CIKs (= ANY(ARRAY(...)) reaches both branches of the UNION view), each
        probed by primary key; the section reads under RLS (filings tier)."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT f.accession_no, f.form, f.filing_date AS filed, s.chars, s.title
                FROM silver.filings f
                JOIN bronze.filing_documents d ON d.accession_no = f.accession_no
                LEFT JOIN LATERAL (
                    SELECT x.char_end - x.char_start AS chars, x.title
                    FROM silver.filing_sections x
                    WHERE x.accession_no = f.accession_no
                      AND x.section_key = CASE f.form WHEN '10-K' THEN '1' ELSE '4' END
                    ORDER BY x.char_end - x.char_start DESC LIMIT 1) s ON true
                WHERE f.cik = ANY(ARRAY(SELECT k.cik FROM silver.company_ciks k
                                        WHERE k.company_id = %(c)s))
                  AND f.form IN ('10-K', '20-F')
                  AND f.filing_date > current_date - %(days)s::int
                ORDER BY f.filing_date DESC, f.accession_no DESC
                LIMIT 1
                """, {"c": company_id, "days": days})
            return cur.fetchone()

    def peer_facts(self, user_id: str, company_ids: list[str],
                   granted: list[str] | None) -> dict[str, dict]:
        """company_id -> sic, sector, filer category, and TTM revenue read like Store.peers (only
        for `granted`; None: RLS alone), and whether that revenue's size is unknown: in another
        currency (057) or not meaningful (083: gross sales); then no value, and not small. For at
        most a page of candidates, never the catalog."""
        gate = "" if granted is None else "WHERE c.company_id = ANY(%(granted)s)"
        with self._session(user_id) as cur:
            cur.execute(
                f"""
                SELECT c.company_id, c.sic, s.sector, s.industry AS sector_industry,
                       gold.filer_category(c.filer_categories) AS filer_category,
                       r.value AS revenue,
                       coalesce(r.size_unknown, false) AS revenue_size_unknown
                FROM silver.companies c
                LEFT JOIN silver.sic_sectors s ON c.sic BETWEEN s.sic_from AND s.sic_to
                LEFT JOIN LATERAL (
                    SELECT CASE WHEN x.status IS NULL OR x.status = 'behind'
                                THEN x.value END AS value,
                           -- 056/057: another currency; 083: gross sales
                           x.status IN ('other_currency', 'not_meaningful') AS size_unknown
                    FROM gold.latest_period(c.company_id) lp
                    CROSS JOIN LATERAL gold.latest_reading(c.company_id, 'ttm', 'revenue',
                                                           c.sic, lp.latest) x
                    {gate}
                ) r ON true
                WHERE c.company_id = ANY(%(ids)s)
                """, {"ids": company_ids, "granted": granted})
            return {r.pop("company_id"): r for r in cur.fetchall()}

    def size_peers(self, user_id: str, company_id: str, sic: str, granted: list[str] | None,
                   revenue: Decimal, floor: Decimal, limit: int) -> list[dict]:
        """The size fallback's peers (query_api/peers.py): companies of this 4-digit SIC with no
        business profile the caller can see, TTM revenue read as the screener reads it (stored
        figures, gold.screen_reading: a value only when current or behind) of at least `floor`,
        closest to `revenue` first, never one that stopped reporting (silver.stopped_reporting,
        260: an acquired company has no profile and its last revenue is still current). Values
        only for `granted` (None: RLS alone, the catalog public); the profile under RLS at
        filings. One SIC's companies, never the catalog."""
        gate = "" if granted is None else "AND c.company_id = ANY(%(granted)s)"
        with self._session(user_id) as cur:
            cur.execute(
                f"""
                WITH big AS (
                    SELECT c.company_id, r.value AS revenue
                    FROM silver.companies c
                    CROSS JOIN LATERAL gold.screen_company(c.company_id) s
                    CROSS JOIN LATERAL gold.screen_reading(c.company_id, 'ttm', 'revenue', c.sic,
                                                           s.latest, s.cached, s.equity,
                                                           s.currency, s.recent) r
                    WHERE c.sic = %(sic)s AND c.company_id <> %(company)s {gate}
                      AND (r.status IS NULL OR r.status = 'behind') AND r.value >= %(floor)s
                      AND NOT EXISTS (SELECT 1 FROM gold.business_profiles b
                                      WHERE b.company_id = c.company_id))
                SELECT b.company_id, b.revenue
                FROM big b
                WHERE NOT EXISTS (
                    SELECT 1 FROM silver.stopped_reporting(ARRAY(SELECT company_id FROM big)) x
                    WHERE x.company_id = b.company_id)
                ORDER BY abs(ln(b.revenue / %(revenue)s::numeric)), b.company_id
                LIMIT %(limit)s
                """, {"sic": sic, "company": company_id, "granted": granted, "floor": floor,
                      "revenue": revenue, "limit": limit})
            return cur.fetchall()

    def stopped_reporting(self, user_id: str, company_id: str) -> bool:
        """Whether the company stopped reporting (silver.stopped_reporting, 260: public
        filing-index metadata), to say why it has no business profile."""
        with self._session(user_id) as cur:
            cur.execute("SELECT EXISTS (SELECT 1 FROM silver.stopped_reporting(ARRAY[%s::text]))"
                        " AS stopped", (company_id,))
            row = cur.fetchone()
            return bool(row and row["stopped"])

    def sectors(self, user_id: str) -> list[dict]:
        """The sector classification (migration 046): one row per SIC range, and how many
        companies with financials each covers (public metadata, like the SIC codes)."""
        with self._session(user_id) as cur:
            cur.execute(
                "SELECT s.sector, s.industry, s.sic_from, s.sic_to,"
                "       count(v.company_id) AS companies"
                " FROM silver.sic_sectors s"
                " LEFT JOIN silver.companies c ON c.sic BETWEEN s.sic_from AND s.sic_to"
                "      AND c.sic ~ '^\\d{4}$'"
                " LEFT JOIN gold.financials_coverage v ON v.company_id = c.company_id"
                " GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3")
            return cur.fetchall()

    def co_registrants(self, user_id: str) -> list[dict]:
        """Every pair of companies filing one combined 10-K (silver.co_registrants, 047): public
        filing-index metadata, a few dozen rows."""
        with self._session(user_id) as cur:
            cur.execute("SELECT r.company_id, r.other_id, r.accession_no, r.filing_date,"
                        "       r.filed_by, c.name AS other_name"
                        " FROM silver.co_registrants() r"
                        " JOIN silver.companies c ON c.company_id = r.other_id"
                        " ORDER BY r.company_id, r.other_id")
            return cur.fetchall()

    def annual_reports(self, user_id: str, company_id: str) -> dict:
        """Public index metadata for why a company has no figures to compare: whether gold has
        any (gold.financials_coverage), and its latest annual report of each kind (10-K, 20-F,
        40-F) from the filing index. One company: index probes on its CIKs."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT EXISTS (SELECT 1 FROM gold.financials_coverage v
                               WHERE v.company_id = %(c)s) AS has_financials,
                       (SELECT c.sic FROM silver.companies c WHERE c.company_id = %(c)s) AS sic,
                       (SELECT jsonb_object_agg(kind, latest) FROM (
                            SELECT CASE WHEN f.form LIKE '20-F%%' THEN '20-F'
                                        WHEN f.form LIKE '40-F%%' THEN '40-F'
                                        ELSE '10-K' END AS kind,
                                   max(f.filing_date) AS latest
                            FROM silver.filings f
                            -- = ANY(ARRAY(...)), not IN (subquery): the CIKs reach both branches
                            -- of the UNION view as an index condition (hermes: 93 ms vs 4.2 s)
                            WHERE f.cik = ANY(ARRAY(SELECT k.cik FROM silver.company_ciks k
                                                    WHERE k.company_id = %(c)s))
                              AND f.form IN ('10-K', '10-K/A', '10-KT', '20-F', '20-F/A',
                                             '40-F', '40-F/A')
                            GROUP BY 1) a) AS annual
                """, {"c": company_id})
            return cur.fetchone() or {}

    def cadence(self, user_id: str, company_id: str) -> str | None:
        """How often the company's figures come (migration 056; `cadence_of` is the rule): the
        facts' period lengths and the forms the company files, never how old its figures are. Gold
        under RLS, like the figures; the filing index is public metadata."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT g.recent, g.quarters, g.years, g.figures,
                       -- the index only when the facts leave it open (an InitPlan runs when first
                       -- needed: a company with recent quarters never reads it, ~1 ms in all)
                       CASE WHEN g.years AND NOT g.recent THEN
                           (SELECT f.form FROM silver.filings f
                            -- = ANY(ARRAY(...)): the CIKs reach both branches of the UNION view
                            WHERE f.cik = ANY(ARRAY(SELECT k.cik FROM silver.company_ciks k
                                                    WHERE k.company_id = %(c)s))
                              AND f.form = ANY(%(forms)s)
                            ORDER BY f.filing_date DESC, f.accession_no DESC LIMIT 1)
                       END AS latest_form
                FROM (SELECT EXISTS (SELECT 1 FROM gold.quarterly_financials q
                                     WHERE q.company_id = %(c)s AND q.period_start IS NOT NULL
                                       AND q.period_end >= current_date - %(recent)s) AS recent,
                             EXISTS (SELECT 1 FROM gold.quarterly_financials q
                                     WHERE q.company_id = %(c)s AND q.period_start IS NOT NULL)
                                 AS quarters,
                             EXISTS (SELECT 1 FROM gold.derived_financials d
                                     WHERE d.company_id = %(c)s AND d.span = 'ttm') AS years,
                             EXISTS (SELECT 1 FROM gold.quarterly_financials q
                                     WHERE q.company_id = %(c)s) AS figures) g
                """, {"c": company_id, "recent": CADENCE_RECENT_DAYS,
                      "forms": list(PERIODIC_FORMS)})
            row = cur.fetchone()
            return cadence_of(**row) if row else None

    # One company's rows: gold.financials, or as of a day gold.company_financials_at (087: its
    # history, else gold's pipeline replayed at read time; SECURITY DEFINER with the read rule).
    # Each takes (company, span, metrics) and gives gold.financials' columns.
    TODAY = ("(SELECT * FROM gold.financials WHERE company_id = %(c)s AND span = %(span)s"
             " AND metric = ANY(%(metrics)s))")
    AS_OF = "gold.company_financials_at(%(c)s, %(as_of)s, %(span)s, %(metrics)s)"

    def _rows_of(self, as_of: date | None) -> str:
        return self.AS_OF if as_of is not None else self.TODAY

    def financials(self, user_id: str, company_id: str, metrics: list[str], quarters: int,
                   view: str = "quarter", basis: str = "fiscal",
                   as_of: date | None = None) -> list[dict]:
        """view: quarter | ttm. basis: fiscal (every fiscal period) | calendar (one row per
        calendar quarter). as_of: gold as it stood at the end of that day (migrations 085-087)."""
        with self._session(user_id, as_of) as cur:
            cur.execute(
                f"""
                SELECT metric, period_start, period_end, fiscal_year, fiscal_quarter,
                       calendar_year, calendar_quarter, value, unit,
                       -- 155: a figure Tributary read or computed (a `derived:` tag: the
                       -- no-debt zero, gross profit on revenue or net sales) is derived to every
                       -- reader, never sealed as stated; gold keeps its own value_source
                       {DERIVED_SHOWN} AS value_source,
                       source_tag, inputs, accession_no, form, filed, source_accessions,
                       ingested_at,
                       -- 057: the dollar bases only for a company whose amounts are dollars;
                       -- 155: first what its kind of company's figures don't make (a lender's
                       -- gross margin), as gold.reading reads it
                       coalesce(gold.not_meaningful_for(metric, co.sic),
                                gold.not_meaningful(metric, value, inputs, NULL, cu.currency))
                           AS not_meaningful,
                       (SELECT f.cik FROM silver.financial_facts f
                        WHERE f.accession_no = q.accession_no LIMIT 1) AS filer_cik
                FROM (
                    SELECT *, row_number() OVER (PARTITION BY metric ORDER BY period_end DESC)
                    FROM {self._rows_of(as_of)} f
                    WHERE (%(basis)s = 'fiscal' OR calendar_primary)
                ) q
                CROSS JOIN (SELECT c.unit AS currency
                            FROM gold.amount_currency_of(%(c)s, %(as_of)s) c) cu
                LEFT JOIN silver.companies co ON co.company_id = %(c)s
                WHERE row_number <= %(quarters)s
                ORDER BY metric, period_end DESC
                """, {"c": company_id, "span": view, "metrics": metrics, "basis": basis,
                      "as_of": as_of, "quarters": quarters})
            return cur.fetchall()

    LINE_STATUS = {"a": "agrees", "d": "disagrees", "n": "not_located", "x": "not_applicable"}

    def printed_lines(self, user_id: str,
                      keys: list[tuple[str, str, str, date | None, date]]) -> dict[int, dict]:
        """Where each fact is printed (migrations 166-168, gold.printed_lines under RLS: the
        filings tier): key = (accession, tag's local name, unit, period start, period end) ->
        {status, section_key, char_start, char_end} by the key's index; a key the gate has no
        result for (no inline XBRL, not gated yet, no filings tier) is left out. An older
        database without the gate answers none."""
        if not keys:
            return {}
        with self._session(user_id) as cur:
            cur.execute("SELECT to_regprocedure('gold.printed_lines(text[], text[], text[],"
                        " date[], date[])') IS NOT NULL AS ok")
            row = cur.fetchone()
            if not row or not row["ok"]:
                return {}
            cur.execute("SELECT * FROM gold.printed_lines(%s, %s, %s, %s::date[], %s::date[])",
                        ([k[0] for k in keys], [k[1] for k in keys], [k[2] for k in keys],
                         [k[3] for k in keys], [k[4] for k in keys]))
            out = {}
            for r in cur.fetchall():
                line = {"status": self.LINE_STATUS.get(r["status"], r["status"])}
                if r["section_key"] is not None:
                    line |= {"section_key": r["section_key"], "char_start": r["char_start"],
                             "char_end": r["char_end"]}
                out[r["n"] - 1] = line
            return out

    def originals(self, user_id: str, company_id: str, span: str, metrics: list[str],
                  as_of: date | None = None) -> list[dict]:
        """Each changed figure's first version (migration 086's history, under RLS): for every
        (metric, period) whose value was changed by a later filing by `as_of` (None: today), the
        first value believed, its citation and day, and the restatements' rows
        (gold.restatements, 087) to word the change. One company."""
        with self._session(user_id, as_of) as cur:
            cur.execute(
                """
                SELECT r.*, (SELECT f.cik FROM silver.financial_facts f
                             WHERE f.accession_no = r.original_accession LIMIT 1) AS filer_cik
                FROM gold.restatements(%(c)s, %(as_of)s) r
                WHERE (r.span = %(span)s OR (%(span)s = 'ttm' AND r.span = 'quarter'))
                  AND r.metric = ANY(%(metrics)s)
                ORDER BY r.metric, r.period_end, r.original_known_from
                """, {"c": company_id, "span": span, "metrics": metrics, "as_of": as_of})
            return cur.fetchall()

    HISTORY = ("SELECT EXISTS (SELECT 1 FROM gold.financials_known k"
               " WHERE k.company_id = %s) AS history")

    def history_kept(self, user_id: str, company_id: str) -> bool:
        """Whether gold keeps the company's history of itself yet (086, under RLS): without it
        no figure can say what it was first reported as (`originals`, /restatements)."""
        with self._session(user_id) as cur:
            cur.execute(self.HISTORY, (company_id,))
            row = cur.fetchone()
        return bool(row and row["history"])

    def restatements(self, user_id: str, company_id: str, as_of: date | None) -> dict:
        """The company's restatements by `as_of` (gold.restatements, 087, under RLS), whether its
        history is built by today's rules, and its stock-split findings (the notes' split rule
        reads them with the changes). One company."""
        with self._session(user_id, as_of) as cur:
            cur.execute(
                """
                SELECT r.*,
                       (SELECT f.cik FROM silver.financial_facts f
                        WHERE f.accession_no = r.original_accession LIMIT 1) AS original_cik,
                       (SELECT f.cik FROM silver.financial_facts f
                        WHERE f.accession_no = r.restated_accession LIMIT 1) AS restated_cik
                FROM gold.restatements(%s, %s) r
                ORDER BY r.metric, r.span, r.period_end, r.restated_known_from
                """, (company_id, as_of))
            rows = cur.fetchall()
            cur.execute(self.HISTORY, (company_id,))
            row = cur.fetchone()
        return {"rows": rows, "history": bool(row and row["history"])}

    FIGURE = """
        SELECT metric, period_start, period_end, fiscal_year, fiscal_quarter, value, unit,
               value_source, source_tag, inputs, accession_no, form, filed, source_accessions,
               (SELECT f.cik FROM silver.financial_facts f
                WHERE f.accession_no = q.accession_no LIMIT 1) AS filer_cik
        FROM gold.financials q
        WHERE company_id = %s AND span = %s AND metric = ANY(%s) AND period_end = %s
        """

    def components(self, user_id: str, company_id: str, span: str, metric: str,
                   period_end: date) -> dict:
        """What query_api.components shapes, in one session under RLS: the figure's gold row,
        its inputs' rows at the same date (and revenue and cost for a computed gross profit),
        gold.figure_facts (049) for every row built from facts, and the derived metric's
        definition. One company, one date: index probes."""
        with self._session(user_id) as cur:
            cur.execute(self.FIGURE, (company_id, span, [metric], period_end))
            row = cur.fetchone()
            if row is None:
                return {"row": None, "rows": {}, "facts": {}, "definition": None,
                        "present": set()}
            want = {k for k in (row["inputs"] or {}) if k != "quarters"
                    and not k.endswith("_year_ago")}
            if metric in ("net_debt", "cash_and_investments"):
                want.add("short_term_investments")
            if "gross_profit" in want or row["source_tag"] == "derived:revenue-cost_of_revenue":
                want |= {"revenue", "cost_of_revenue"}
            if row["source_tag"] == "derived:net_sales-cost_of_revenue":  # 155: on net sales
                want |= {"net_sales", "cost_of_revenue"}
            rows: dict[str, dict] = {}
            if want:
                cur.execute(self.FIGURE, (company_id, span, sorted(want), period_end))
                rows = {r["metric"]: r for r in cur.fetchall()}
            facts: dict[tuple[str, date], list[dict]] = {}
            if span == "quarter":
                for r in [row, *rows.values()]:
                    if r["inputs"] or (r["source_tag"] or "").startswith("derived:"):
                        continue
                    ends = {r["period_end"]}
                    if r["value_source"] == "derived" and r["period_start"]:
                        ends.add(r["period_start"] - timedelta(days=1))
                    for end in sorted(ends):
                        cur.execute("SELECT * FROM gold.figure_facts(%s, %s, %s)",
                                    (company_id, r["metric"], end))
                        facts[(r["metric"], end)] = cur.fetchall()
            cur.execute("SELECT definition FROM gold.derived_metrics WHERE metric = %s", (metric,))
            d = cur.fetchone()
            return {"row": row, "rows": rows, "facts": facts,
                    "definition": d["definition"] if d else None, "present": set(rows)}

    def filing_figures(self, user_id: str, company_id: str, accession_no: str) -> list[dict]:
        """What one filing itself says (gold.filing_figures, 051): its facts as gold reads them,
        the best tag per metric and period, and the net debt, cash and investments and free cash
        flow computed from that filing alone. In the caller's session: the function reads only a
        company authz.readable_companies('financials') gives this user. One company, one filing."""
        with self._session(user_id) as cur:
            cur.execute(
                "SELECT * FROM gold.filing_figures(%s, %s)"
                " ORDER BY how DESC, metric, period_end, period_start NULLS FIRST",
                (company_id, accession_no))
            return cur.fetchall()

    def not_computed(self, user_id: str, company_id: str, metrics: list[str]) -> dict[str, str]:
        """Why Tributary computes none of these metrics for this kind of company (migration 069's
        gold.not_computed over the company's public SIC code): {metric: reason}, only where a rule
        says so. Gross margin for Walmart, Costco (5331) and the telecoms (48xx) today."""
        if not metrics:
            return {}
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT m.metric, gold.not_computed(m.metric, c.sic) AS reason
                FROM silver.companies c CROSS JOIN unnest(%s::text[]) AS m(metric)
                WHERE c.company_id = %s AND gold.not_computed(m.metric, c.sic) IS NOT NULL
                """, (metrics, company_id))
            return {r["metric"]: r["reason"] for r in cur.fetchall()}

    def equity_readings(self, user_id: str, company_id: str, metrics: list[str], quarters: int,
                        view: str = "quarter", basis: str = "fiscal",
                        as_of: date | None = None) -> list[dict]:
        """Why a metric reads n/m because of the company's stockholders' equity, at each of its
        latest `quarters` equity periods (the window financials() reads), whatever metrics the
        rows hold: by migration 035's gold.not_meaningful (debt/equity and ROE on negative
        equity, where gold has no row: 014's guard). Under RLS like every read.
        [{metric, period_end, reason}]."""
        if not metrics:
            return []
        with self._session(user_id, as_of) as cur:
            cur.execute(
                f"""
                SELECT m.metric, e.period_end, r.reason
                FROM (
                    SELECT period_end, value FROM {self._rows_of(as_of)} f
                    WHERE (%(basis)s = 'fiscal' OR calendar_primary)
                    ORDER BY period_end DESC LIMIT %(quarters)s
                ) e
                CROSS JOIN unnest(%(wanted)s::text[]) AS m(metric)
                CROSS JOIN LATERAL (
                    SELECT gold.not_meaningful(m.metric, NULL, NULL, e.value) AS reason) r
                WHERE r.reason IS NOT NULL
                ORDER BY m.metric, e.period_end DESC
                """, {"c": company_id, "span": view, "metrics": ["stockholders_equity"],
                      "basis": basis, "quarters": quarters, "wanted": metrics,
                      "as_of": as_of})
            return cur.fetchall()

    def annual_per_share(self, user_id: str, company_id: str, years: int,
                         as_of: date | None = None) -> list[dict]:
        """EPS and weighted shares per fiscal year as gold believes them (gold.annual_per_share:
        gold.best_facts' annual rows, migration 256; 087: filed by `as_of`): gold's quarters have
        no annual per-share figure, and these don't add."""
        with self._session(user_id, as_of) as cur:
            cur.execute("SELECT * FROM gold.annual_per_share(%s, %s, %s)"
                        " ORDER BY metric, period_end DESC", (company_id, years, as_of))
            return cur.fetchall()

    def per_share_inputs(self, user_id: str, company_id: str, as_of: date | None = None) -> dict:
        """What query_api.per_share reads, in one session under RLS: gold's fiscal quarters of the
        per-share metrics and net income (newest 120 each), gold's per-share facts by year
        (gold.annual_per_share: best_facts' annual rows, 256), the company's restatement findings on
        share counts and EPS (ops.quality_findings, the split notes' source) and each period's
        figures as first filed (`originals`, gold.per_share_originals, 140: a split's first filing
        on the new basis, and `as_filed`) and gold.measuring_units (243, rule 6; none before 243).
        One company.
        as_of (087): gold's quarters and the 10-K figures as they stood at the end of that day,
        and only the restatements filed by then (a split first restated later isn't applied)."""
        from query_api.per_share import FINDING_METRICS, INPUT_METRICS

        with self._session(user_id, as_of) as cur:
            cur.execute(
                f"""
                SELECT metric, period_start, period_end, fiscal_year, fiscal_quarter,
                       calendar_year, calendar_quarter, calendar_primary, value, unit,
                       value_source, source_tag, accession_no, form, filed, source_accessions,
                       ingested_at,
                       (SELECT f.cik FROM silver.financial_facts f
                        WHERE f.accession_no = q.accession_no LIMIT 1) AS filer_cik
                FROM (
                    SELECT *, row_number() OVER (PARTITION BY metric ORDER BY period_end DESC)
                    FROM {self._rows_of(as_of)} f
                ) q
                WHERE row_number <= 120
                ORDER BY metric, period_end DESC
                """, {"c": company_id, "span": "quarter", "metrics": list(INPUT_METRICS),
                      "as_of": as_of})
            quarters = cur.fetchall()
            cur.execute("SELECT * FROM gold.annual_per_share(%s, 30, %s)"
                        " ORDER BY metric, period_end DESC", (company_id, as_of))
            annual = cur.fetchall()
            cur.execute(
                """
                SELECT company_id, check_name, metric, period_end, severity, detail
                FROM ops.quality_findings
                WHERE company_id = %s AND check_name = 'restatement' AND metric = ANY(%s)
                  AND (%s::date IS NULL OR (detail->>'restated_filed')::date <= %s::date)
                ORDER BY metric, period_end
                """, (company_id, list(FINDING_METRICS), as_of, as_of))
            findings = cur.fetchall()
            cur.execute("SELECT * FROM gold.per_share_originals(%s, %s)"
                        " ORDER BY metric, span, period_end", (company_id, as_of))
            originals = cur.fetchall()
            cur.execute("SELECT to_regclass('gold.measuring_units') IS NOT NULL AS ok")
            row = cur.fetchone()
            units: list[dict] = []
            if row and row["ok"]:
                cur.execute("SELECT currency, applies_from FROM gold.measuring_units"
                            " ORDER BY currency")
                units = cur.fetchall()
        return {"quarters": quarters, "annual": annual, "findings": findings,
                "originals": originals, "measuring_units": units}

    def model_inputs(self, user_id: str, company_id: str, metrics: list[str], quarters: int,
                     recent: int, years: int, latest: list[str]) -> dict:
        """What a model run reads (query_api.model_maths), in one session under RLS: TTM rows
        (fiscal, `quarters` per metric), quarterly rows (`recent` per metric), the yearly
        per-share figures (gold.annual_per_share: gold's years, 256) with `per_share`,
        per_share_inputs (the route puts the years on one share basis), and the latest reading
        of each `latest` metric (gold.latest_reading, 035: value, date, status, reason, unit, and
        period_status, its age alone). Rows carry filer_cik."""
        rows = """
            SELECT metric, period_start, period_end, fiscal_year, fiscal_quarter, value, unit,
                   value_source, source_tag, accession_no, form, filed,
                   (SELECT f.cik FROM silver.financial_facts f
                    WHERE f.accession_no = q.accession_no LIMIT 1) AS filer_cik
            FROM (
                SELECT *, row_number() OVER (PARTITION BY metric ORDER BY period_end DESC)
                FROM gold.financials
                WHERE company_id = %s AND span = %s AND metric = ANY(%s)
            ) q
            WHERE row_number <= %s
            ORDER BY metric, period_end DESC
            """
        with self._session(user_id) as cur:
            cur.execute(rows, (company_id, "ttm", metrics, quarters))
            ttm = cur.fetchall()
            cur.execute(rows, (company_id, "quarter", metrics, recent))
            by_quarter = cur.fetchall()
            cur.execute("SELECT * FROM gold.annual_per_share(%s, %s)"
                        " ORDER BY metric, period_end DESC", (company_id, years))
            annual = cur.fetchall()
            cur.execute(
                """
                SELECT m.metric, x.period_end, x.value, x.accession_no, x.form, x.filed,
                       x.status, x.reason, x.unit,
                       -- the reading's age alone (035's rule): how an amount in another
                       -- currency (status other_currency) reads in that currency; net debt and
                       -- shares have no not-meaningful rule
                       gold.period_status(x.period_end, lp.latest) AS period_status,
                       (SELECT f.cik FROM silver.financial_facts f
                        WHERE f.accession_no = x.accession_no LIMIT 1) AS filer_cik
                FROM silver.companies c
                CROSS JOIN LATERAL gold.latest_period(c.company_id) lp
                CROSS JOIN unnest(%s::text[]) AS m(metric)
                CROSS JOIN LATERAL gold.latest_reading(c.company_id, 'quarter', m.metric,
                                                       c.sic, lp.latest) x
                WHERE c.company_id = %s
                """, (latest, company_id))
            readings = {r["metric"]: r for r in cur.fetchall()}
        # the per-share pipeline's inputs: the route puts the years on today's share basis
        return {"ttm": ttm, "quarters": by_quarter, "annual": annual, "latest": readings,
                "per_share": self.per_share_inputs(user_id, company_id)}

    def sheet_readings(self, user_id: str, company_id: str, pairs: list[tuple[str, str]],
                       dates: list[date], as_of: date | None = None) -> dict:
        """How one company's figures read, for the spreadsheet route (query_api.sheets), in one
        session under RLS: `latest`, {(span, metric): gold.latest_reading's row (value, date,
        status, reason, unit), with period_status (its age alone, as model_inputs) and
        filer_cik}, and `ages`, {date: gold.period_status of that period end against the
        company's latest period}, for figures read elsewhere (per-share, fiscal years). as_of
        (087): the readings as they stood at the end of that day (stale against that day)."""
        out: dict[str, dict] = {"latest": {}, "ages": {}}
        with self._session(user_id, as_of) as cur:
            if pairs:
                cur.execute(
                    """
                    SELECT m.span, m.metric, x.period_end, x.value, x.accession_no, x.form,
                           x.filed, x.status, x.reason, x.unit,
                           gold.period_status(x.period_end, lp.latest) AS period_status,
                           (SELECT f.cik FROM silver.financial_facts f
                            WHERE f.accession_no = x.accession_no LIMIT 1) AS filer_cik
                    FROM silver.companies c
                    CROSS JOIN LATERAL gold.latest_period(c.company_id, %(as_of)s) lp
                    CROSS JOIN unnest(%(spans)s::text[], %(metrics)s::text[]) AS m(span, metric)
                    CROSS JOIN LATERAL gold.latest_reading(c.company_id, m.span, m.metric,
                                                           c.sic, lp.latest, %(as_of)s) x
                    WHERE c.company_id = %(c)s
                    """, {"c": company_id, "as_of": as_of, "spans": [s for s, _ in pairs],
                          "metrics": [m for _, m in pairs]})
                out["latest"] = {(r["span"], r["metric"]): r for r in cur.fetchall()}
            if dates:
                cur.execute(
                    "SELECT d.d, gold.period_status(d.d, lp.latest) AS status"
                    " FROM gold.latest_period(%s, %s) lp CROSS JOIN unnest(%s::date[]) d(d)",
                    (company_id, as_of, dates))
                out["ages"] = {r["d"]: r["status"] for r in cur.fetchall()}
        return out

    def feed_status(self) -> dict:
        """When the newest filing was accepted by EDGAR and reached bronze (ops.feed_status,
        migration 026): public, no user."""
        with self._session("") as cur:
            cur.execute("SELECT * FROM ops.feed_status()")
            return cur.fetchone() or {"last_accepted_at": None, "last_ingested_at": None}

    def data_status(self) -> dict:
        """The public status page's aggregates (migration 028's SECURITY DEFINER functions):
        counts and timestamps only, no user. {freshness, ingest, completeness, coverage,
        quality: [one row per check and severity], parser: [one row per parser check] (072),
        gaps: [one row per coverage kind and reason] (076), catch (169)}."""
        with self._session("") as cur:
            out = {}
            cur.execute("SELECT * FROM ops.feed_status()")
            out["freshness"] = cur.fetchone() or {}
            cur.execute("SELECT * FROM ops.public_ingest()")
            out["ingest"] = cur.fetchone() or {}
            cur.execute("SELECT * FROM ops.public_completeness()")
            out["completeness"] = cur.fetchone() or {}
            cur.execute("SELECT * FROM ops.public_coverage()")
            out["coverage"] = dict(cur.fetchone() or {})
            # 141: the public catalog's size, the sidebar's count (an older database: none)
            cur.execute("SELECT to_regprocedure('ops.public_catalog_size()') IS NOT NULL AS ok")
            row = cur.fetchone()
            if row and row["ok"]:
                cur.execute("SELECT ops.public_catalog_size() AS n")
                size = cur.fetchone()
                out["coverage"]["catalog_companies"] = size["n"] if size else None
            cur.execute("SELECT * FROM ops.public_quality()")
            out["quality"] = cur.fetchall()
            cur.execute("SELECT * FROM ops.public_parser_quality()")
            out["parser"] = cur.fetchall()
            # 076: gaps per kind and reason (an older database without the sweep: none)
            cur.execute("SELECT to_regprocedure('ops.public_coverage_gaps()') IS NOT NULL AS ok")
            row = cur.fetchone()
            out["gaps"] = []
            if row and row["ok"]:
                cur.execute("SELECT * FROM ops.public_coverage_gaps()")
                out["gaps"] = cur.fetchall()
            # 169: how each filing was caught: live, by the hourly recheck or the nightly check
            cur.execute("SELECT to_regprocedure('ops.public_catch()') IS NOT NULL AS ok")
            row = cur.fetchone()
            out["catch"] = {}
            if row and row["ok"]:
                cur.execute("SELECT * FROM ops.public_catch()")
                out["catch"] = cur.fetchone() or {}
            # 168: trust as a number (an older database, or no run yet: none)
            cur.execute("SELECT to_regprocedure('ops.public_trust()') IS NOT NULL AS ok")
            row = cur.fetchone()
            out["trust"] = None
            if row and row["ok"]:
                cur.execute("SELECT * FROM ops.public_trust()")
                out["trust"] = cur.fetchone()
            return out

    def segment_metric_names(self) -> list[str]:
        """silver.segment_metrics, by name."""
        with self._session("") as cur:
            cur.execute("SELECT ARRAY(SELECT metric FROM silver.segment_metrics ORDER BY 1)"
                        " AS metrics")
            row = cur.fetchone()
            return list(row["metrics"]) if row else []

    def segments(self, user_id: str, company_id: str, axis: str | None, metric: str | None,
                 periods: int, view: str = "quarter", basis: str = "fiscal") -> list[dict]:
        """gold.segments rows of the latest `periods` period ends (calendar basis: calendar
        quarters, one row each) per axis and metric. view: quarter | ttm."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT axis, member, member_label, member_aliases, metric, period_start,
                       period_end, fiscal_year, fiscal_quarter, calendar_year,
                       calendar_quarter, value, unit, value_source, source_tag, axis_qname,
                       accession_no, filer_cik, form, filed, source_accessions, ingested_at
                FROM (
                    SELECT *, dense_rank() OVER (
                        PARTITION BY axis, metric
                        ORDER BY CASE WHEN %(basis)s = 'calendar'
                                      THEN make_date(calendar_year, calendar_quarter * 3 - 2, 1)
                                      ELSE period_end END DESC) AS recency
                    FROM gold.segments
                    WHERE company_id = %(company)s AND span = %(view)s
                      AND (%(axis)s::text IS NULL OR axis = %(axis)s)
                      AND (%(metric)s::text IS NULL OR metric = %(metric)s)
                      AND (%(basis)s = 'fiscal' OR calendar_primary)
                ) s
                WHERE recency <= %(periods)s
                ORDER BY axis, metric, member_label, member, period_end DESC
                """, {"company": company_id, "view": view, "axis": axis, "metric": metric,
                      "basis": basis, "periods": periods})
            return cur.fetchall()

    def insider_filings(self, user_id: str, company_id: str, limit: int,
                        before: date | None = None,
                        after: tuple[date, str] | None = None) -> list[dict]:
        """One company's insider filings (Forms 3/4/5, migration 054), newest first (filed, then
        accession, both descending: a total order), at most `limit`, each with its `lines` in
        document order. `before`: filed before that day. `after`: the page after that (filed,
        accession_no), a stable cursor (a day can hold more filings than a page). Under RLS
        (granted_filings): one session, two index-backed reads; never more than `limit`
        accessions in the second. Each line's `total_as_price`: its price is the trade's total
        (gold.insider_total_as_price, migration 227: under RLS, so False where the caller can't
        read the company's financials)."""
        after_filed, after_accession = after if after else (None, None)
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT f.accession_no, f.issuer_cik, f.form, f.filed, f.period_of_report,
                       f.owners, f.aff10b5_one
                FROM silver.insider_filings f
                WHERE f.company_id = %(company)s
                  AND (%(before)s::date IS NULL OR f.filed < %(before)s)
                  AND (%(after_filed)s::date IS NULL
                       OR (f.filed, f.accession_no) < (%(after_filed)s::date,
                                                       %(after_accession)s::text))
                ORDER BY f.filed DESC, f.accession_no DESC
                LIMIT %(limit)s
                """, {"company": company_id, "before": before, "limit": limit,
                      "after_filed": after_filed, "after_accession": after_accession})
            filings = cur.fetchall()
            if not filings:
                return []
            cur.execute(
                """
                SELECT accession_no, line, kind, derivative, security_title, transaction_date,
                       code, equity_swap, shares, price, acquired_disposed, shares_after,
                       direct_indirect, nature, exercise_price, underlying_title,
                       underlying_shares
                FROM silver.insider_transactions
                WHERE accession_no = ANY(%(accessions)s) AND company_id = %(company)s
                ORDER BY accession_no, line
                """, {"accessions": [f["accession_no"] for f in filings], "company": company_id})
            lines: dict[str, list[dict]] = {}
            for r in cur.fetchall():
                lines.setdefault(r["accession_no"], []).append({**r, "total_as_price": False})
            # 227: lines whose price is the trade's total (an older database: none)
            cur.execute("SELECT to_regprocedure('gold.insider_total_as_price(text, text[])')"
                        " IS NOT NULL AS ok")
            row = cur.fetchone()
            if row and row["ok"]:
                cur.execute("SELECT accession_no, line FROM gold.insider_total_as_price(%s, %s)",
                            (company_id, [f["accession_no"] for f in filings]))
                doubtful = {(r["accession_no"], r["line"]) for r in cur.fetchall()}
                for acc_lines in lines.values():
                    for r in acc_lines:
                        r["total_as_price"] = (r["accession_no"], r["line"]) in doubtful
            return [{**f, "lines": lines.get(f["accession_no"], [])} for f in filings]

    def filings(self, user_id: str, company_id: str, limit: int,
                accession_no: str | None = None, as_of: date | None = None) -> list[dict]:
        """Recent filings (or one filing) with the sections each contains (no text); as_of:
        filed by the end of that day."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT accession_no, form, filed, period_of_report,
                       (array_agg(document_url ORDER BY section_key LIKE 'EX-%%', char_start))[1]
                           AS document_url,
                       json_agg(json_build_object('section_key', section_key, 'title', title,
                                                  'chars', length(text))
                                ORDER BY section_key LIKE 'EX-%%', char_start) AS sections
                FROM gold.filing_sections
                WHERE company_id = %s AND (%s::text IS NULL OR accession_no = %s)
                  AND (%s::date IS NULL OR filed <= %s::date)
                GROUP BY accession_no, form, filed, period_of_report
                ORDER BY filed DESC
                LIMIT %s
                """, (company_id, accession_no, accession_no, as_of, as_of, limit))
            return cur.fetchall()

    def periodic_reports(self, user_id: str, company_id: str) -> list[dict]:
        """The company's 10-K/10-Q (transition reports, amendments too) from the public filing
        index with the period each covers; the SEC index's quirk of a period equal to the filing
        date (NVIDIA's 2008 10-K) is left out, as in filing_index."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT accession_no, form, filing_date, period_end
                FROM silver.company_reports(ARRAY[%s]::text[])
                WHERE period_end IS NOT NULL AND period_end <> filing_date
                ORDER BY period_end DESC, filing_date, accession_no
                """, (company_id,))
            return cur.fetchall()

    def foreign_reports(self, user_id: str, company_id: str) -> list[dict]:
        """The company's 20-F and 40-F (amendments too) from the public filing index with the
        period each covers, for a foreign filer's Earnings tab (migration 095). Index probes on
        its CIKs, as in annual_reports."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (f.accession_no) f.accession_no, f.form, f.filing_date,
                       f.report_date AS period_end
                FROM silver.filings f
                WHERE f.cik = ANY(ARRAY(SELECT k.cik FROM silver.company_ciks k
                                        WHERE k.company_id = %s))
                  AND f.form IN ('20-F', '20-F/A', '40-F', '40-F/A')
                  AND f.report_date IS NOT NULL AND f.report_date <> f.filing_date
                ORDER BY f.accession_no, f.report_date
                """, (company_id,))
            return cur.fetchall()

    def results_6ks(self, user_id: str, company_id: str, since: date) -> list[dict]:
        """The company's stored 6-Ks and 6-K/As (258) filed on or after `since`, newest first:
        results releases, the only 6-Ks doc-fetcher stores (migration 095). Read from the parsed
        sections under RLS (the filings tier), so a 6-K not parsed yet isn't listed; no text.
        `figures`: how many figures the release reader read from it (silver.release_reads, 249;
        RLS the filings tier), None before it was read; `release_period`: the period the reader
        read it as (rule 3; a 6-K/A's own period, events.amended_period), None likewise."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (s.accession_no) s.accession_no, s.cik, s.form,
                       s.filed AS filing_date, s.period_of_report AS report_date,
                       r.figures, r.period AS release_period
                FROM gold.filing_sections s
                LEFT JOIN silver.release_reads r ON r.accession_no = s.accession_no
                WHERE s.company_id = %s AND s.form IN ('6-K', '6-K/A') AND s.filed >= %s
                ORDER BY s.accession_no
                """, (company_id, since))
            rows = cur.fetchall()
        return sorted(rows, key=lambda r: (r["filing_date"], r["accession_no"]), reverse=True)

    def company_8ks(self, user_id: str, company_id: str, since: date) -> list[dict]:
        """The company's 8-K and 8-K/A filed on or after `since`, newest first, with their items
        from the filing index (silver.company_8ks, migration 045); for a filing the nightly
        submissions load doesn't have yet, `parsed_items`: the item headings the parser found
        (RLS on silver.filing_sections: none without the filings tier)."""
        with self._session(user_id) as cur:
            cur.execute(
                r"""
                SELECT e.*,
                       CASE WHEN e.items IS NULL THEN ARRAY(
                           SELECT DISTINCT s.section_key FROM silver.filing_sections s
                           WHERE s.accession_no = e.accession_no
                             AND s.section_key ~ '^[0-9]\.[0-9]{2}$'
                           ORDER BY 1) END AS parsed_items
                FROM silver.company_8ks(%s, %s) e
                ORDER BY e.filing_date DESC, e.accepted_at DESC NULLS LAST, e.accession_no DESC
                """, (company_id, since))
            return cur.fetchall()

    def section_heads(self, user_id: str, company_id: str, accession_nos: list[str],
                      head_chars: int) -> dict[str, list[dict]]:
        """accession_no → its parsed sections (key, title, length, offsets, document) with the
        first `head_chars` characters of each, in document order. A bounded list of one
        company's filings (an events page, a few releases), never a catalog's."""
        if not accession_nos:
            return {}
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT accession_no, section_key, title, left(text, %s) AS head,
                       length(text) AS chars, char_start, char_end, document_url
                FROM gold.filing_sections
                WHERE company_id = %s AND accession_no = ANY(%s)
                ORDER BY accession_no, section_key LIKE 'EX-%%', char_start, section_key
                """, (head_chars, company_id, accession_nos))
            out: dict[str, list[dict]] = {}
            for r in cur.fetchall():
                out.setdefault(r.pop("accession_no"), []).append(r)
            return out

    def section_texts(self, user_id: str, company_id: str,
                      wanted: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
        """(accession_no, section_key) → the section's whole text, for these few sections."""
        if not wanted:
            return {}
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT accession_no, section_key, text FROM gold.filing_sections
                WHERE company_id = %s AND accession_no = ANY(%s) AND section_key = ANY(%s)
                """, (company_id, sorted({a for a, _ in wanted}), sorted({k for _, k in wanted})))
            pairs = set(wanted)
            return {(r["accession_no"], r["section_key"]): r["text"] for r in cur.fetchall()
                    if (r["accession_no"], r["section_key"]) in pairs}

    def release_tables(self, user_id: str, company_id: str,
                       wanted: list[tuple[str, str]]) -> dict[tuple[str, str], list[dict]]:
        """(accession_no, section_key) → the section's stored tables (parser v7, migration 067:
        silver.filing_tables under RLS on the section's company, the filings tier), in text
        order, for these few sections; a section parsed before v7 has none."""
        if not wanted:
            return {}
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT accession_no, section_key, table_no, char_start, char_end, rows
                FROM silver.filing_tables
                WHERE accession_no = ANY(%s) AND section_key = ANY(%s)
                ORDER BY accession_no, section_key, table_no
                """, (sorted({a for a, _ in wanted}), sorted({k for _, k in wanted})))
            pairs = set(wanted)
            out: dict[tuple[str, str], list[dict]] = {}
            for r in cur.fetchall():
                if (r["accession_no"], r["section_key"]) in pairs:
                    out.setdefault((r["accession_no"], r["section_key"]), []).append(r)
            return out

    def kpi_sections(self, user_id: str, company_id: str, since: date, releases: list[str],
                     limit: int) -> dict:
        """What query_api.text_kpis reads (F8b, H11), under RLS on the section text (the
        filings tier): the company's name, and its 10-K Items 1 and 7, 10-Q Part I Item 2 and
        these earnings releases' EX-99.1 (EX-99, EX-99.01), filed on or after `since`, that
        mention backlog or orders, newest first. One company and bounded (`releases` is the
        route's newest few, `limit` sections), never a catalog's."""
        with self._session(user_id) as cur:
            cur.execute("SELECT name FROM silver.companies WHERE company_id = %s", (company_id,))
            row = cur.fetchone()
            cur.execute(
                r"""
                SELECT accession_no, form, filed, period_of_report, section_key, char_start,
                       document_url, text
                FROM gold.filing_sections
                WHERE company_id = %(company)s AND filed >= %(since)s
                  AND ((form = '10-K' AND section_key IN ('1', '7'))
                       OR (form = '10-Q' AND section_key = 'I-2')
                       OR (form = '8-K' AND accession_no = ANY(%(releases)s)
                           AND section_key ~ '^EX-99(\.0?1)?$'))
                  AND (text ILIKE '%%backlog%%' OR text ILIKE '%%orders%%')
                ORDER BY filed DESC, accession_no, section_key
                LIMIT %(limit)s
                """, {"company": company_id, "since": since, "releases": releases,
                      "limit": limit})
            return {"name": row["name"] if row else None, "sections": cur.fetchall()}

    def filing_index(self, user_id: str, company_ids: list[str] | None, forms: list[str],
                     start: date | None, end: date | None, limit: int, offset: int,
                     sections_for: list[str] | None) -> list[dict]:
        """The public SEC filing index (silver.filings) of these companies, newest first, one
        row per accession: the company the filing is about where the feed names it (a 13G's
        Subject, a Form 4's Issuer, 219), not the holder that filed it. `sections` counts parsed
        sections only for companies in `sections_for` (layer 1 said the caller may read their
        filings); RLS on silver.filing_sections filters that count again. NULL for every other
        company.

        company_ids None: every company the caller can read, without an id list (the catalog
        is public): filtered on their CIKs and a window on filed_on, the two base columns that
        reach silver.filings' UNION branches. Call it with a `start` (ui.py walks windows).
        sections_for None: every company on the page, RLS alone."""
        if company_ids is None:
            scope = f"f.cik = ANY({READABLE_CIKS})"
            if start is not None:
                scope += " AND f.filed_on >= %(start)s::date - %(margin)s"
        else:
            scope = "f.company_id = ANY(%(companies)s)"
        sections = "true" if sections_for is None else "p.company_id = ANY(%(sections_for)s)"
        with self._session(user_id) as cur:
            cur.execute(
                f"""
                WITH f AS (
                    SELECT DISTINCT ON (f.accession_no)
                           f.accession_no, f.company_id, f.cik, f.form, f.filing_date,
                           f.accepted_at, f.report_date, f.primary_document
                    FROM silver.filings f
                    WHERE {scope}
                      AND (cardinality(%(forms)s::text[]) = 0 OR f.form = ANY(%(forms)s))
                      AND (%(start)s::date IS NULL OR f.filing_date >= %(start)s)
                      AND (%(end)s::date IS NULL OR f.filing_date <= %(end)s)
                    ORDER BY f.accession_no, f.role IN ('Issuer', 'Subject') IS NOT TRUE,
                             f.report_date IS NULL, f.cik
                ),
                page AS (
                    SELECT * FROM f
                    ORDER BY filing_date DESC, accepted_at DESC NULLS LAST, accession_no DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                )
                SELECT p.accession_no, p.company_id, c.name, p.cik, p.form,
                       p.filing_date AS filed, p.accepted_at,
                       -- the SEC's index gives some old 10-Ks and 10-Qs their filing date as the
                       -- period (NVIDIA's 2008 10-K): a report can't cover a period ending that day
                       CASE WHEN p.form ~ '^10-[KQ]' AND p.report_date = p.filing_date
                            THEN NULL ELSE p.report_date END AS period_of_report,
                       p.primary_document,
                       CASE WHEN {sections} THEN (
                           SELECT count(DISTINCT s.section_key) FROM silver.filing_sections s
                           WHERE s.accession_no = p.accession_no) END AS sections
                FROM page p
                LEFT JOIN silver.companies c ON c.company_id = p.company_id
                ORDER BY p.filing_date DESC, p.accepted_at DESC NULLS LAST, p.accession_no DESC
                """, {"companies": company_ids, "forms": forms, "start": start, "end": end,
                      "limit": limit, "offset": offset, "sections_for": sections_for,
                      "margin": FILED_ON_MARGIN_DAYS})
            return cur.fetchall()

    def latest_filings(self, user_id: str, company_ids: list[str] | None,
                       limit: int) -> list[dict]:
        """Newest parsed filings of these companies (no text). company_ids None: of every
        company the caller can read (the catalog is public): walk the documents newest first
        and stop at `limit` with sections, instead of grouping every section under RLS."""
        accessions: list[str] | None = None
        with self._session(user_id) as cur:
            if company_ids is None:
                cur.execute(
                    """
                    SELECT d.accession_no, k.company_id
                    FROM bronze.filing_documents d
                    JOIN silver.company_ciks k ON k.cik = d.cik
                    WHERE k.company_id IN (SELECT r FROM authz.readable_companies('filings') r)
                      AND EXISTS (SELECT 1 FROM silver.filing_sections x
                                  WHERE x.accession_no = d.accession_no)
                    ORDER BY d.filed DESC, d.fetched_at DESC
                    LIMIT %s
                    """, (limit,))
                newest = cur.fetchall()
                # Their companies as bound values too: only company_id reaches the view's DISTINCT
                # ON (025), neither the accession nor a subquery does.
                company_ids = sorted({r["company_id"] for r in newest})
                accessions = [r["accession_no"] for r in newest]
            cur.execute(
                """
                SELECT s.company_id, c.name, s.accession_no, s.form, s.filed,
                       s.period_of_report, s.document_url, count(*) AS sections,
                       max(s.ingested_at) AS ingested_at
                FROM gold.filing_sections s
                JOIN silver.companies c USING (company_id)
                WHERE s.company_id = ANY(%s) AND (%s::text[] IS NULL OR s.accession_no = ANY(%s))
                GROUP BY s.company_id, c.name, s.accession_no, s.form, s.filed,
                         s.period_of_report, s.document_url
                ORDER BY s.filed DESC, max(s.ingested_at) DESC
                LIMIT %s
                """, (company_ids, accessions, accessions, limit))
            return cur.fetchall()

    def sections(self, user_id: str, company_id: str, section_key: str, form: str | None,
                 accession_no: str | None, limit: int, max_chars: int,
                 as_of: date | None = None) -> list[dict]:
        """A section's text from the company's newest filings that have it (as_of: filed by the
        end of that day), or from the filing named."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT accession_no, form, filed, period_of_report, section_key, title,
                       left(text, %s) AS text, length(text) AS total_chars,
                       document_url, char_start, char_end, parser, ingested_at
                FROM gold.filing_sections
                WHERE company_id = %s AND section_key = %s
                  AND (%s::text IS NULL OR form = %s)
                  AND (%s::text IS NULL OR accession_no = %s)
                  AND (%s::date IS NULL OR filed <= %s::date)
                ORDER BY filed DESC
                LIMIT %s
                """, (max_chars, company_id, section_key, form, form, accession_no,
                      accession_no, as_of, as_of, limit))
            return cur.fetchall()

    def section_diffs(self, user_id: str, company_id: str, accession_no: str,
                      section_key: str | None, basis: str) -> list[dict]:
        """gold.section_diffs rows of a filing with both section texts. A side whose section
        was re-parsed after the diff (parser or parsed_at differ) comes back with text NULL."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT d.*, doc.period_of_report, doc.url AS document_url,
                       doc.fetched_at AS ingested_at, s.title, s.text, s.char_start,
                       pdoc.cik AS prior_cik, pdoc.period_of_report AS prior_period_of_report,
                       pdoc.url AS prior_document_url, ps.text AS prior_text,
                       ps.char_start AS prior_char_start
                FROM gold.section_diffs d
                JOIN bronze.filing_documents doc ON doc.accession_no = d.accession_no
                JOIN bronze.filing_documents pdoc ON pdoc.accession_no = d.prior_accession_no
                LEFT JOIN silver.filing_sections s
                       ON s.accession_no = d.accession_no AND s.section_key = d.section_key
                      AND s.parser = d.parser AND s.parsed_at = d.parsed_at
                LEFT JOIN silver.filing_sections ps
                       ON ps.accession_no = d.prior_accession_no
                      AND ps.section_key = d.section_key
                      AND ps.parser = d.prior_parser AND ps.parsed_at = d.prior_parsed_at
                WHERE d.company_id = %s AND d.accession_no = %s AND d.basis = %s
                  AND (%s::text IS NULL OR d.section_key = %s)
                ORDER BY d.section_key
                """, (company_id, accession_no, basis, section_key, section_key))
            return cur.fetchall()

    def section_bases(self, user_id: str, company_id: str, accession_no: str) -> list[dict]:
        """What this filing was compared with, one row per basis (gold.section_diffs under
        RLS, a PK prefix probe): basis, this filing's form, the compared filing."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (d.basis) d.basis, d.form, d.prior_accession_no,
                       d.prior_form, d.prior_filed,
                       pdoc.period_of_report AS prior_period_of_report
                FROM gold.section_diffs d
                LEFT JOIN bronze.filing_documents pdoc
                       ON pdoc.accession_no = d.prior_accession_no
                WHERE d.company_id = %s AND d.accession_no = %s
                ORDER BY d.basis, d.section_key
                """, (company_id, accession_no))
            return cur.fetchall()

    def section_changes(self, user_id: str, accession_no: str, section_keys: list[str],
                        basis: str, kind: str | None) -> list[dict]:
        """gold.section_changes rows in reading order."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT section_key, ordinal, kind, similarity, new_spans, prior_spans, words
                FROM gold.section_changes
                WHERE accession_no = %s AND section_key = ANY(%s) AND basis = %s
                  AND (%s::text IS NULL OR kind = %s)
                ORDER BY section_key, ordinal
                """, (accession_no, section_keys, basis, kind, kind))
            return cur.fetchall()

    def has_filing(self, user_id: str, company_id: str, accession_no: str) -> bool:
        """Whether the caller can read parsed sections of this filing of this company."""
        with self._session(user_id) as cur:
            cur.execute("SELECT EXISTS (SELECT 1 FROM gold.filing_sections"
                        " WHERE company_id = %s AND accession_no = %s) AS found",
                        (company_id, accession_no))
            row = cur.fetchone()
            return bool(row and row["found"])

    def search_sections(self, user_id: str, company_ids: list[str] | None, q: str,
                        form: str | None, section_key: str | None, start: date | None,
                        end: date | None, limit: int, offset: int,
                        sort: str = "relevance") -> list[dict]:
        """Best passage per section matching websearch_to_tsquery(q), a quoted phrase by its exact
        words (exact_phrases, migration 065), ranked by ts_rank_cd
        (sort "relevance") or newest filed first ("date"), with a ts_headline snippet cut from
        that passage only (never the whole section), its page furniture blanked (migration 068:
        the passage's stored spans, else the rule on the passage); every row carries `total`, the
        sections matching in all. company_ids None: every company the caller can read
        (gold.search_page, migration 052 over 032's search_passages, applies the same read rule as
        RLS; the section text below is still read under RLS). Raises SearchTooBroad when ranking
        the matches takes over SEARCH_TIMEOUT."""
        order = SEARCH_ORDERS[sort]
        try:
            with self._session(user_id) as cur:
                cur.execute(f"SET LOCAL statement_timeout = '{SEARCH_TIMEOUT}'")
                cur.execute(
                    """
                    WITH q AS (SELECT websearch_to_tsquery('english', %(q)s) AS q),
                    page AS (
                        SELECT p.*
                        FROM q CROSS JOIN LATERAL gold.search_page(
                            q.q, %(companies)s::text[], %(form)s::text, %(section)s::text,
                            %(start)s::date, %(end)s::date, %(sort)s::text, %(limit)s::int,
                            %(offset)s::int,
                            websearch_to_tsquery('simple', %(exact)s::text)) p  -- 065
                    )
                    SELECT h.company_id, c.name, h.accession_no, h.form, h.filed,
                           h.section_key, h.rank, h.passages_matched, h.total, s.title,
                           s.char_start + h.start_char AS char_start,
                           s.char_start + h.end_char AS char_end,
                           regexp_replace(
                               ts_headline('english',
                                           gold.blank(x.t, coalesce(ss.furniture,
                                                                    gold.page_furniture(x.t))),
                                           q.q, %(headline)s),
                               '\\s+', ' ', 'g') AS snippet,  -- 068: no page furniture
                           coalesce(e.url, d.url) AS document_url, d.cik,
                           d.period_of_report, d.fetched_at AS ingested_at
                    FROM page h
                    CROSS JOIN q
                    JOIN silver.filing_sections s
                      ON s.accession_no = h.accession_no AND s.section_key = h.section_key
                     AND s.parser = h.parser
                    JOIN gold.section_search ss
                      ON ss.accession_no = h.accession_no AND ss.section_key = h.section_key
                     AND ss.passage = h.passage
                    CROSS JOIN LATERAL (SELECT substr(s.text, h.start_char + 1,
                                                      h.end_char - h.start_char) AS t) x
                    JOIN bronze.filing_documents d ON d.accession_no = h.accession_no
                    LEFT JOIN bronze.filing_exhibits e
                           ON e.accession_no = h.accession_no AND e.exhibit_type = h.section_key
                    JOIN silver.companies c ON c.company_id = h.company_id
                    ORDER BY """ + order + """
                    """, {"q": q, "companies": company_ids, "form": form,
                          "section": section_key, "start": start, "end": end, "sort": sort,
                          "limit": limit, "offset": offset, "headline": HEADLINE,
                          "exact": exact_phrases(q)})
                return cur.fetchall()
        except psycopg.errors.QueryCanceled:
            raise SearchTooBroad from None

    def data_notes(self, user_id: str, company_ids: list[str] | None, derived: bool,
                   limit: int) -> dict[str, Any]:
        """Raw data notes (query_api.notes): the newest `limit` quality findings, quarters
        derived from year-to-date values per metric (when `derived`), 10-K/10-Q filings on
        EDGAR since the latest one in gold that companyfacts doesn't carry yet, and when the
        companies were last checked. RLS filters findings and gold rows. company_ids None:
        every company the caller can read (the catalog is public), RLS alone; no `derived`."""
        scope = "TRUE" if company_ids is None else "f.company_id = ANY(%(c)s)"
        with self._session(user_id) as cur:
            cur.execute(
                f"""
                SELECT f.company_id, f.check_name, f.severity, f.metric, f.period_end,
                       f.detail, q.checked_at
                FROM ops.quality_findings f
                LEFT JOIN ops.quality_companies q ON q.company_id = f.company_id
                WHERE {scope}
                ORDER BY coalesce((f.detail->>'restated_filed')::date, (f.detail->>'filed')::date,
                                  f.period_end) DESC,
                         f.company_id, f.check_name, f.metric
                LIMIT %(limit)s
                """, {"c": company_ids, "limit": limit})
            findings = cur.fetchall()
            rows: list[dict] = []
            if derived:
                cur.execute(
                    """
                    SELECT company_id, metric, count(*) AS quarters,
                           min(period_end) AS first_period_end,
                           max(period_end) AS latest_period_end,
                           (array_agg(accession_no ORDER BY period_end DESC))[1]
                               AS latest_accession,
                           bool_and(source_tag LIKE 'derived:%%') AS computed,
                           -- 155: gross profit on net sales (Walmart, Costco)
                           bool_and(source_tag = 'derived:net_sales-cost_of_revenue')
                               AS on_net_sales
                    FROM gold.quarterly_financials
                    WHERE company_id = ANY(%s) AND value_source = 'derived'
                    GROUP BY company_id, metric
                    ORDER BY company_id, metric
                    """, (company_ids,))
                rows = cur.fetchall()
            if company_ids is None:
                # The filings since the BEHIND_DAYS cut without facts are few, so start there and
                # read each one's company's latest gold filing (RLS), not gold for every company.
                cur.execute(
                    """
                    WITH recent AS MATERIALIZED (
                        SELECT f.company_id, f.accession_no, f.form, f.filing_date, f.cik
                        FROM silver.filings f
                        WHERE f.form IN ('10-K', '10-Q')
                          AND f.filing_date >= current_date - %(days)s
                          AND f.filed_on >= current_date - %(days)s - %(margin)s
                          AND f.company_id IS NOT NULL
                          AND NOT EXISTS (SELECT 1 FROM silver.financial_facts x
                                          WHERE x.accession_no = f.accession_no)
                          -- 220: read from its own XBRL, no figure to add: not behind
                          AND NOT EXISTS (SELECT 1 FROM silver.filings_read_from_xbrl r
                                          WHERE r.accession_no = f.accession_no)
                    )
                    SELECT DISTINCT ON (f.accession_no)
                           f.company_id, l.facts_filed, f.accession_no, f.form, f.filing_date,
                           f.cik
                    FROM recent f
                    CROSS JOIN LATERAL (
                        SELECT max(q.filed) AS facts_filed FROM gold.quarterly_financials q
                        WHERE q.company_id = f.company_id
                    ) l
                    WHERE f.filing_date >= l.facts_filed
                    ORDER BY f.accession_no, f.filing_date DESC
                    """, {"days": BEHIND_DAYS, "margin": FILED_ON_MARGIN_DAYS})
                behind = cur.fetchall()
                cur.execute("SELECT max(checked_at) AS checked_at FROM ops.quality_companies")
                checked = (cur.fetchone() or {}).get("checked_at")
                return {"findings": findings, "derived": rows, "behind": behind,
                        "checked_at": checked}
            # silver.filings gets company_id from a join inside each UNION branch, so a filter on
            # it can't reach the 27M-row bronze.submission_filings index: filter on the CIKs
            # (a base column) as literal values instead (5.4 s → 0.07 s for 20 companies).
            # Companyfacts lags by days, so only the last BEHIND_DAYS count as "behind"; a filing
            # facts-fetcher-filings read from its own XBRL holds nothing to add (220).
            cur.execute("SELECT array_agg(cik) AS ciks FROM silver.company_ciks"
                        " WHERE company_id = ANY(%s)", (company_ids,))
            ciks = (cur.fetchone() or {}).get("ciks") or []
            cur.execute(
                """
                WITH latest AS (
                    SELECT company_id, max(filed) AS facts_filed
                    FROM gold.quarterly_financials
                    WHERE company_id = ANY(%(c)s)
                    GROUP BY company_id
                )
                SELECT DISTINCT ON (f.accession_no)
                       l.company_id, l.facts_filed, f.accession_no, f.form, f.filing_date,
                       f.cik
                FROM silver.filings f
                JOIN latest l ON l.company_id = f.company_id
                WHERE f.cik = ANY(%(ciks)s) AND f.form IN ('10-K', '10-Q')
                  AND f.filing_date >= l.facts_filed
                  AND f.filing_date >= current_date - %(days)s
                  AND NOT EXISTS (SELECT 1 FROM silver.financial_facts x
                                  WHERE x.accession_no = f.accession_no)
                  -- 220: read from its own XBRL, no figure to add: not behind
                  AND NOT EXISTS (SELECT 1 FROM silver.filings_read_from_xbrl r
                                  WHERE r.accession_no = f.accession_no)
                ORDER BY f.accession_no, f.filing_date DESC
                """, {"c": company_ids, "ciks": ciks, "days": BEHIND_DAYS})
            behind = cur.fetchall()
            cur.execute("SELECT max(checked_at) AS checked_at FROM ops.quality_companies"
                        " WHERE company_id = ANY(%s)", (company_ids,))
            checked = (cur.fetchone() or {}).get("checked_at")
            return {"findings": findings, "derived": rows, "behind": behind,
                    "checked_at": checked}

    def metric_series(self, user_id: str, company_ids: list[str], metrics: list[str],
                      as_of: date | None = None) -> dict[tuple[str, str], list[tuple[date, float]]]:
        """(company, metric) → its quarters, oldest first (a data note's one-quarter spike, read
        against the other years). A few companies and metrics at most, under RLS. as_of: one
        company's quarters as they stood at the end of that day (087)."""
        with self._session(user_id, as_of) as cur:
            if as_of is not None:
                cur.execute("SELECT company_id, metric, period_end, value"
                            " FROM unnest(%s::text[]) c(id)"
                            " CROSS JOIN LATERAL gold.company_financials_at(c.id, %s, 'quarter',"
                            "                                               %s) f"
                            " WHERE f.value_source <> 'computed'"
                            " ORDER BY company_id, metric, period_end",
                            (company_ids, as_of, metrics))
            else:
                cur.execute("SELECT company_id, metric, period_end, value"
                            " FROM gold.quarterly_financials"
                            " WHERE company_id = ANY(%s) AND metric = ANY(%s)"
                            " ORDER BY company_id, metric, period_end", (company_ids, metrics))
            out: dict[tuple[str, str], list[tuple[date, float]]] = {}
            for r in cur.fetchall():
                out.setdefault((r["company_id"], r["metric"]), []).append(
                    (r["period_end"], float(r["value"])))
            return out

    def disagreeing_figures(self, user_id: str, company_ids: list[str]) -> dict[tuple, dict]:
        """The figures behind these companies' tag_disagreement findings (migration 075,
        gold.disagreeing_figures: the finding's filing, tags and period, as silver still holds
        them), as the user: (company, metric, period end, accession) -> tag -> (value, unit). A
        company the caller can't read has none (the function's own access rule)."""
        if not company_ids:
            return {}
        out: dict[tuple, dict] = {}
        with self._session(user_id) as cur:
            cur.execute("SELECT company_id, metric, period_end, accession_no, tag, value, unit"
                        " FROM gold.disagreeing_figures(%s)", (company_ids,))
            for r in cur.fetchall():
                key = (r["company_id"], r["metric"], r["period_end"], r["accession_no"])
                out.setdefault(key, {})[r["tag"]] = (r["value"], r["unit"])
        return out

    def fiscal_year_changes(self, user_id: str, company_ids: list[str]) -> list[dict]:
        """Changes of these companies' fiscal year end that today's fiscal labels misname
        (migration 223, gold.fiscal_year_changes; the `fiscal_year_changed` data note): the old
        end and its last annual report, the new end's first report, the transition report, gold's
        quarters in the old years and the last fiscal Q4 its labels make there. As the user: RLS
        on gold.quarterly_financials leaves a company the caller can't read without any. A
        database before 223 answers none."""
        if not company_ids:
            return []
        with self._session(user_id) as cur:
            cur.execute("SELECT to_regprocedure('gold.fiscal_year_changes(text[])') IS NOT NULL"
                        " AS ok")
            row = cur.fetchone()
            if not row or not row["ok"]:
                return []
            cur.execute("SELECT * FROM gold.fiscal_year_changes(%s)"
                        " ORDER BY company_id, old_period_end", (company_ids,))
            return cur.fetchall()

    def measuring_unit_companies(self, user_id: str, company_ids: list[str]) -> list[dict]:
        """These companies' figures in a currency of gold.measuring_units filed since its rule
        applies (migration 243, gold.measuring_unit_companies; the `measuring_unit` data note):
        the currency, the day, its basis, the first and last period end. As the user: RLS on
        gold's tables leaves a company the caller can't read without any. A database before 243
        answers none."""
        if not company_ids:
            return []
        with self._session(user_id) as cur:
            cur.execute("SELECT to_regprocedure('gold.measuring_unit_companies(text[])')"
                        " IS NOT NULL AS ok")
            row = cur.fetchone()
            if not row or not row["ok"]:
                return []
            cur.execute("SELECT * FROM gold.measuring_unit_companies(%s)"
                        " ORDER BY company_id, currency", (company_ids,))
            return cur.fetchall()

    def coverage(self, user_id: str, company_id: str) -> list[dict]:
        """The company's open coverage gaps (migration 076, ops.coverage under RLS, financials
        tier): kind, cause, reason, detail (dates, forms, accessions, metrics, counts) and since
        when. A table the nightly sweep writes; an older database without it answers none."""
        with self._session(user_id) as cur:
            cur.execute("SELECT to_regclass('ops.coverage') IS NOT NULL AS ok")
            row = cur.fetchone()
            if not row or not row["ok"]:
                return []
            cur.execute("SELECT kind, cause, reason, detail, first_seen FROM ops.coverage"
                        " WHERE company_id = %s ORDER BY kind", (company_id,))
            return cur.fetchall()

    def filing_refs(self, user_id: str, accessions: list[str]) -> dict[str, dict]:
        """accession_no → form, filed, cik (the filer, for EDGAR links), period_end (the period of
        report, None when the index has none), from the public filing index; the facts' filer CIK
        when the index doesn't have it."""
        with self._session(user_id) as cur:
            cur.execute(
                """
                SELECT a.accession_no, i.form, i.filing_date AS filed,
                       coalesce(i.cik, (SELECT x.cik FROM silver.financial_facts x
                                        WHERE x.accession_no = a.accession_no LIMIT 1)) AS cik,
                       i.report_date AS period_end
                FROM unnest(%s::text[]) a(accession_no)
                LEFT JOIN LATERAL (
                    SELECT f.form, f.filing_date, f.cik, f.report_date FROM silver.filings f
                    WHERE f.accession_no = a.accession_no
                    ORDER BY f.filing_date LIMIT 1
                ) i ON true
                """, (accessions,))
            return {r.pop("accession_no"): r for r in cur.fetchall()}

    def alert_filings(self, user_id: str, company_ids: list[str], forms: list[str],
                      since: date) -> list[dict]:
        """Filing alerts (query_api/alert_job.py): these companies' original filings of `forms`
        filed on or after `since`, one row per (accession, company), newest first, with an 8-K's
        items from the filing index (migration 045; NULL until the nightly submissions load has
        it). Public index metadata (silver.filings runs as its owner, 017). A bounded id list
        (the job passes at most alert_job.CHUNK followed companies), never the catalog's."""
        if not company_ids:
            return []
        with self._session(user_id) as cur:
            cur.execute(
                r"""
                SELECT DISTINCT ON (f.accession_no, f.company_id)
                       f.company_id, f.accession_no, f.cik, f.form, f.filing_date, f.accepted_at,
                       CASE WHEN f.form ~ '^10-[KQ]' AND f.report_date = f.filing_date
                            THEN NULL ELSE f.report_date END AS period_end,
                       CASE WHEN btrim(coalesce(h.items, '')) <> ''
                            THEN regexp_split_to_array(btrim(h.items), '\s*,\s*') END AS items
                FROM silver.filings f
                LEFT JOIN bronze.submission_filings h
                       ON h.accession_no = f.accession_no AND h.cik = f.cik
                WHERE f.company_id = ANY(%(ids)s) AND f.form = ANY(%(forms)s)
                  AND f.filing_date >= %(since)s
                  AND f.filed_on >= %(since)s::date - %(margin)s
                ORDER BY f.accession_no, f.company_id, h.items IS NULL, f.report_date IS NULL,
                         f.cik
                """, {"ids": company_ids, "forms": forms, "since": since,
                      "margin": FILED_ON_MARGIN_DAYS})
            rows = cur.fetchall()
        rows.sort(key=lambda r: (r["filing_date"], r["accession_no"]), reverse=True)
        return rows
