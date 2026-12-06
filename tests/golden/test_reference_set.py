"""Gold against the reference set: figures printed in about 100 companies' latest 10-Ks
(tests/golden/reference_set.csv, README "Reference set").

The companies' real companyfacts payloads (fixtures/, trimmed by trim_facts.py's rule: the mapped
tags, two fiscal years, later filings included) go through bronze -> silver -> gold with their
real SICs, once for the module, and each row's check:

- `annual`: gold's fiscal-year figure equals the printed one within rounding (`tolerance`).
  Flows (revenue, net income, operating cash flow, capex): the TTM ending at fiscal year-end;
  balance-sheet lines: the year-end value.
- `annual_per_share`: diluted EPS as filed, as the API reads it (gold.annual_per_share, 256:
  gold.best_facts' year, the latest annual report's figure).
- `adjusted`: diluted EPS on today's share basis, as /per-share computes it (query_api.per_share,
  splits from the company's own restatements): the printed figure over the splits since the 10-K.
- `differs`: printed, but gold holds another figure or none: a documented exception (the row's
  notes say why), asserted so a fix shows up here and the row becomes `annual`.

Every future gold rule change must keep this passing; a failure means gold disagrees with the
filing: fix the pipeline, never the CSV. Skipped unless TEST_DATABASE_URL is set; rolled back.
"""

import csv
import gzip
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent
MIGRATIONS = HERE.parent.parent / "db" / "migrations"
ROWS = list(csv.DictReader((HERE / "reference_set.csv").open(newline="")))
COMPANIES = list(csv.DictReader((HERE / "reference_companies.csv").open(newline="")))
GLD = "0001222333"  # SPDR Gold Trust
USER = "reference-set"
FLOWS = {"revenue", "net_income", "operating_cash_flow", "capex"}
CHECKS = {"annual", "annual_per_share", "adjusted", "differs"}


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    loaded = [c for c in COMPANIES if c["ciks"]]
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies")
        for c in loaded:
            ciks = c["ciks"].split()
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)",
                         (c["company_id"], c["name"], ciks[-1], c["sic"] or None))
            for cik in ciks:
                conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                             (cik, c["company_id"]))
                store_payload(conn, cik, gzip.decompress(
                    (HERE / "fixtures" / f"CIK{cik}.json.gz").read_bytes()))
            refresh_silver(conn, ciks)
            # the API's reads (gold.annual_per_share) apply the access rule: a reader of all
            conn.execute("INSERT INTO authz.public_access (company_id, tier)"
                         " VALUES (%s, 'financials') ON CONFLICT DO NOTHING", (c["company_id"],))
        conn.execute("INSERT INTO authz.user_tiers (user_id, tier) VALUES (%s, 'financials')"
                     " ON CONFLICT DO NOTHING", (USER,))
        ids = [c["company_id"] for c in loaded]
        for i in range(0, len(ids), 25):
            refresh_gold(conn, ids[i:i + 25])
        conn.execute("SELECT set_config('app.user_id', %s, true)", (USER,))
        yield conn


def row_id(r: dict) -> str:
    return f"{r['ticker']}-{r['metric']}"


def tolerance(r: dict) -> Decimal:
    """Within rounding: a flow is gold's TTM, four quarters each rounded as filed (Q4 is the year
    less nine months), so up to two printed units; a balance can be a later filing's comparative,
    re-rounded, one unit; EPS half a cent (over the split ratio when adjusted)."""
    unit = Decimal(r["printed_unit"])
    if r["metric"] in FLOWS:
        return 2 * unit
    if r["metric"].startswith("eps"):
        return unit / 2 + Decimal("0.0001")
    return unit


def gold_value(conn, r: dict) -> Decimal | None:
    company, metric, end = r["company_id"], r["metric"], r["period_end"]
    if metric in FLOWS:
        row = conn.execute(
            "SELECT value FROM gold.derived_financials WHERE company_id = %s AND span = 'ttm'"
            " AND metric = %s AND period_end BETWEEN %s::date - 3 AND %s::date + 3"
            " ORDER BY abs(period_end - %s::date) LIMIT 1",
            (company, metric, end, end, end)).fetchone()
    elif metric == "eps_diluted":
        row = conn.execute(
            "SELECT value FROM gold.annual_per_share(%s, 5) WHERE metric = 'eps_diluted'"
            " AND period_end BETWEEN %s::date - 7 AND %s::date + 7", (company, end, end)).fetchone()
    elif metric == "eps_diluted_adjusted":
        return adjusted(conn, company, end)
    else:
        row = conn.execute(
            "SELECT value FROM gold.quarterly_financials WHERE company_id = %s AND metric = %s"
            " AND period_end BETWEEN %s::date - 3 AND %s::date + 3"
            " ORDER BY abs(period_end - %s::date) LIMIT 1",
            (company, metric, end, end, end)).fetchone()
    return None if row is None else row[0]


def adjusted(conn, company: str, end: str) -> Decimal | None:
    """/per-share's annual diluted EPS, split-adjusted, from the same reads as
    Store.per_share_inputs (one company, the access rule applied)."""
    from datetime import date

    from psycopg.rows import dict_row

    from query_api import per_share

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT metric, period_start, period_end, fiscal_year, fiscal_quarter, calendar_year,"
            " calendar_quarter, calendar_primary, value, unit, value_source, source_tag,"
            " accession_no, form, filed, source_accessions, ingested_at, NULL AS filer_cik"
            " FROM gold.financials WHERE company_id = %s AND span = 'quarter'"
            " AND metric = ANY(%s) ORDER BY metric, period_end DESC",
            (company, list(per_share.INPUT_METRICS)))
        quarters = cur.fetchall()
        cur.execute("SELECT * FROM gold.annual_per_share(%s, 30) ORDER BY metric, period_end DESC",
                    (company,))
        annual = cur.fetchall()
        cur.execute("SELECT company_id, check_name, metric, period_end, severity, detail"
                    " FROM ops.quality_findings WHERE company_id = %s"
                    " AND check_name = 'restatement' AND metric = ANY(%s)",
                    (company, list(per_share.FINDING_METRICS)))
        findings = cur.fetchall()
    out = per_share.compute({"quarters": quarters, "annual": annual, "findings": findings},
                            "annual", "adjusted")
    day = date.fromisoformat(end)
    for r in out["rows"]:
        e = r["period_end"]
        e = date.fromisoformat(str(e)[:10]) if not isinstance(e, date) else e
        if r["metric"] == "eps_diluted" and abs((e - day).days) <= 7:
            return Decimal(str(r["value"]))
    return None


def test_the_csv_is_well_formed():
    assert {r["check"] for r in ROWS} <= CHECKS
    assert all(r["accession_no"] and r["line_label"] for r in ROWS)
    assert all(r["notes"].strip() for r in ROWS if r["check"] == "differs")
    assert len({(r["ticker"], r["metric"]) for r in ROWS}) == len(ROWS)
    tickers = {c["ticker"] for c in COMPANIES}
    assert {r["ticker"] for r in ROWS} <= tickers
    # every company is either read or a documented exception (README "Exceptions")
    for c in COMPANIES:
        assert bool(c["exception"]) != any(r["ticker"] == c["ticker"] for r in ROWS), c


@pytest.mark.parametrize("r", ROWS, ids=row_id)
def test_printed_figure(gold, r):
    value = gold_value(gold, r)
    printed = Decimal(r["value"])
    if r["check"] == "differs":
        assert value is None or abs(value - printed) > tolerance(r), (
            f"gold now matches the filing ({value}): make the row `{expected(r)}`")
        return
    assert value is not None, f"no gold {r['metric']} at {r['period_end']}"
    assert abs(value - printed) <= tolerance(r), (
        f"gold {value} vs printed {printed} ({r['line_label']}, {r['accession_no']})")


def expected(r: dict) -> str:
    return {"eps_diluted": "annual_per_share", "eps_diluted_adjusted": "adjusted"}.get(
        r["metric"], "annual")


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


@pytest.mark.parametrize("day", [None, "2016-06-30", "2020-03-31", "2024-12-31"])
def test_165_changes_nothing_without_release_figures(gold, day):
    """The scope of 165's rules bump (its header, 4): with no release figures, 165's
    gold.usable_facts gives exactly 155's rows and gold.knowledge_facts 086's for every reference
    company, today and as of past days, so every view and history gold builds is unchanged: a
    company built at 155 is built at 165. (165's body, not the live one: 172 replaced it.)"""
    gold.execute(temp_copy("155_analyst_fixes_1.sql", "gold.usable_facts", "usable_facts_155"))
    gold.execute(temp_copy("165_release_figures.sql", "gold.usable_facts", "usable_facts_165"))
    gold.execute(temp_copy("086_financials_known.sql", "gold.knowledge_facts",
                           "knowledge_facts_086"))
    assert gold.execute("SELECT count(*) FROM silver.release_figures").fetchone()[0] == 0
    ids = [c["company_id"] for c in COMPANIES if c["ciks"]]
    args = {"ids": ids, "day": day}
    if day is None:  # the comparison below compares something
        assert gold.execute("SELECT count(*) FROM pg_temp.usable_facts_165(%(ids)s, NULL)",
                            args).fetchone()[0] > 10_000
    assert gold.execute(
        "SELECT count(*) FROM ((SELECT * FROM pg_temp.usable_facts_165(%(ids)s, %(day)s::date)"
        "  EXCEPT ALL SELECT * FROM pg_temp.usable_facts_155(%(ids)s, %(day)s::date))"
        " UNION ALL (SELECT * FROM pg_temp.usable_facts_155(%(ids)s, %(day)s::date)"
        "  EXCEPT ALL SELECT * FROM pg_temp.usable_facts_165(%(ids)s, %(day)s::date))) x",
        args).fetchone()[0] == 0
    if day is None:
        assert gold.execute(
            "SELECT count(*) FROM unnest(%(ids)s::text[]) c(id) CROSS JOIN LATERAL ("
            " (SELECT * FROM gold.knowledge_facts(c.id)"
            "  EXCEPT ALL SELECT * FROM pg_temp.knowledge_facts_086(c.id))"
            " UNION ALL (SELECT * FROM pg_temp.knowledge_facts_086(c.id)"
            "  EXCEPT ALL SELECT * FROM gold.knowledge_facts(c.id))) x", args).fetchone()[0] == 0


@pytest.mark.parametrize("day", [None, "2024-12-31"])
def test_238_to_240_change_nothing_without_release_figures(gold, day):
    """The scope of 238's, 239's and 240's rules bumps (their headers, 3 and 5): with no release
    figures, 238's gold.usable_facts gives exactly 194's rows, 239's gold.quarterly_rows 225's and
    240's gold.best_facts 225's for every reference company, today and as of a past day (the
    fixtures' facts were filed from 2024), so a company built at 225 is built at 238, 239 and 240
    (tests/golden/test_release_currency.py, test_release_bases.py and test_release_net_income.py
    compare them where release figures exist). Each side runs once. 240's best_facts is its copy:
    245 changes SPDR Gold Trust's rows (test_245_changes_only_a_slipped_eps below)."""
    gold.execute(temp_copy("194_cash_restricted.sql", "gold.usable_facts", "usable_facts_194"))
    gold.execute(temp_copy("225_sign_twins.sql", "gold.quarterly_rows", "quarterly_rows_225"))
    gold.execute(temp_copy("225_sign_twins.sql", "gold.best_facts", "best_facts_225"))
    gold.execute(temp_copy("240_release_net_income.sql", "gold.best_facts", "best_facts_240"))
    assert gold.execute("SELECT count(*) FROM silver.release_figures").fetchone()[0] == 0
    ids = [c["company_id"] for c in COMPANIES if c["ciks"]]
    for new, old, least in (("gold.usable_facts", "pg_temp.usable_facts_194", 1_000),
                            ("gold.quarterly_rows", "pg_temp.quarterly_rows_225", 100),
                            ("pg_temp.best_facts_240", "pg_temp.best_facts_225", 1_000)):
        rows, differ = gold.execute(
            f"WITH n AS MATERIALIZED (SELECT * FROM {new}(%(ids)s, %(day)s::date)),"
            f" o AS MATERIALIZED (SELECT * FROM {old}(%(ids)s, %(day)s::date))"
            " SELECT (SELECT count(*) FROM n), (SELECT count(*) FROM ("
            "  (SELECT * FROM n EXCEPT ALL SELECT * FROM o)"
            "  UNION ALL (SELECT * FROM o EXCEPT ALL SELECT * FROM n)) x)",
            {"ids": ids, "day": day}).fetchone()
        assert rows > least and differ == 0, new


@pytest.mark.parametrize("day", [None, "2024-12-31"])
def test_245_changes_only_a_slipped_eps(gold, day):
    """What 245 changes over the reference set: its gold.best_facts (as its migration wrote it,
    a copy, so later bodies don't move this) gives 240's rows for every reference company, today
    and as of a past day, but one. SPDR Gold Trust's 10-K of 2024 gives Jul-Sep 2023's EPS as 3.93
    beside the quarter's net loss of 1,222,655,000 (its quarterly table prints 3.93 beside
    (1,222,655), its 10-K of 2023 (3.93)); 240 read it, 245 reads the 10-K of 2023's -3.93."""
    gold.execute(temp_copy("240_release_net_income.sql", "gold.best_facts", "best_facts_240"))
    gold.execute(temp_copy("245_sign_slips.sql", "gold.best_facts", "best_facts_245"))
    ids = [c["company_id"] for c in COMPANIES if c["ciks"]]
    rows = gold.execute(
        "WITH n AS MATERIALIZED (SELECT * FROM pg_temp.best_facts_245(%(ids)s, %(day)s::date)),"
        " o AS MATERIALIZED (SELECT * FROM pg_temp.best_facts_240(%(ids)s, %(day)s::date))"
        " SELECT 'new', company_id, metric, period_start::text, period_end::text, value,"
        "        accession_no FROM (SELECT * FROM n EXCEPT ALL SELECT * FROM o) x"
        " UNION ALL"
        " SELECT 'old', company_id, metric, period_start::text, period_end::text, value,"
        "        accession_no FROM (SELECT * FROM o EXCEPT ALL SELECT * FROM n) x",
        {"ids": ids, "day": day}).fetchall()
    assert sorted(rows) == [
        ("new", GLD, "eps_basic", "2023-07-01", "2023-09-30", Decimal("-3.93"),
         "0001437749-23-032876"),
        ("old", GLD, "eps_basic", "2023-07-01", "2023-09-30", Decimal("3.93"),
         "0001437749-24-036161")]
