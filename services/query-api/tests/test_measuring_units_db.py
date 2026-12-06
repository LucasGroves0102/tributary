"""gold.measuring_unit_companies and gold.measuring_units (migration 243: the `measuring_unit` data
note, per_share rule 6) over real Postgres, through Store as query_api with app.user_id set (RLS):
made-up companies and figures, one in Argentine pesos (quarters filed before and after IAS 29
applies, a TTM year, per-share figures), one in dollars, and a reader without access.
Skipped unless TEST_DATABASE_URL is set; every test is rolled back."""

import os
from contextlib import contextmanager
from datetime import date, timedelta

import pytest

from query_api.store import Store

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

PESOS, DOLLARS = "9224300001", "9224300002"
USER = "t-mu"


class OneConnection:
    def __init__(self, conn):
        self.conn = conn

    @contextmanager
    def connection(self):
        yield self.conn


def company(conn, cid):
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik) VALUES (%s, %s, %s)",
                 (cid, f"Co {cid}", cid))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)", (cid, cid))
    conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier)"
                 " VALUES (%s, %s, 'financials')", (USER, cid))


def quarter(conn, cid, end, unit, filed, metric="revenue"):
    acc = f"{cid}-{filed:%y}-{end:%m%d}00"
    conn.execute(
        "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
        " value, unit, value_source, source_tag, accession_no, form, filed, source_accessions,"
        " ingested_at) VALUES (%s, %s, %s, %s, 1000, %s, 'reported', 'ifrs-full:Revenue', %s,"
        " '6-K', %s, ARRAY[%s], now())",
        (cid, metric, end - timedelta(days=90), end, unit, acc, filed, acc))


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as conn, conn.transaction(force_rollback=True):
        company(conn, PESOS)
        company(conn, DOLLARS)
        # filed before IAS 29 applied to pesos (2018-07-01), then after
        quarter(conn, PESOS, date(2017, 12, 31), "ARS", date(2018, 3, 9))
        quarter(conn, PESOS, date(2018, 3, 31), "ARS", date(2018, 5, 10))
        quarter(conn, PESOS, date(2018, 6, 30), "ARS", date(2018, 8, 9))
        quarter(conn, PESOS, date(2024, 9, 30), "ARS", date(2024, 11, 12))
        quarter(conn, PESOS, date(2024, 9, 30), "ARS/shares", date(2024, 11, 12), "eps_basic")
        conn.execute(
            "INSERT INTO gold.derived_financials (company_id, span, metric, period_start,"
            " period_end, value, unit, value_source, source_tag, inputs, accession_no, form, filed,"
            " source_accessions, ingested_at, refreshed_at) VALUES (%s, 'ttm', 'revenue',"
            " '2025-01-01', '2025-12-31', 4000, 'ARS', 'ttm', 'ifrs-full:Revenue', '{}', %s,"
            " '20-F', '2026-04-15', ARRAY[%s], now(), now())",
            (PESOS, f"{PESOS}-26-000001", f"{PESOS}-26-000001"))
        quarter(conn, DOLLARS, date(2024, 9, 30), "USD", date(2024, 11, 1))
        yield conn


def units(conn, ids, user=USER):
    return Store(OneConnection(conn)).measuring_unit_companies(user, ids)


def test_one_row_per_company_and_currency_from_its_figures_filed_since_the_day(conn):
    """The quarter filed 2018-03-09 is before the day: the first period is Q2 2018's (filed
    2018-08-09); the last is the TTM year to 2025-12-31. Dollars are no measuring unit."""
    (r,) = units(conn, [PESOS, DOLLARS])
    assert (r["company_id"], r["currency"], r["applies_from"]) == (PESOS, "ARS", date(2018, 7, 1))
    assert "IAS 29" in r["basis"]
    assert (r["first_period_end"], r["last_period_end"]) == (date(2018, 6, 30),
                                                             date(2025, 12, 31))


def test_none_without_access_or_without_such_figures(conn):
    assert units(conn, [PESOS], user="t-nobody") == []  # RLS: gold holds nothing for this reader
    assert units(conn, [DOLLARS]) == []
    conn.execute("DELETE FROM gold.derived_financials WHERE company_id = %s", (PESOS,))
    conn.execute("DELETE FROM gold.quarterly_financials WHERE company_id = %s"
                 " AND filed >= '2018-07-01' AND unit = 'ARS'", (PESOS,))
    assert units(conn, [PESOS]) == []  # its EPS ('ARS/shares') isn't an amount: no note


def test_per_share_reads_the_measuring_units(conn):
    got = Store(OneConnection(conn)).per_share_inputs(USER, PESOS)
    assert [(r["currency"], r["applies_from"]) for r in got["measuring_units"]] == [
        ("ARS", date(2018, 7, 1)), ("TRY", date(2022, 6, 30))]
