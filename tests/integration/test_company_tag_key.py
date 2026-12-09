"""silver.metric_tags' key (migration 272): (metric, taxonomy, tag, company_id), NULLS NOT DISTINCT.
One every-company row (company_id NULL) per metric, taxonomy and tag; any company its own row of a
tag besides, at a priority of its own; never a company's row of a tag an every-company row maps to
the same metric (gold would read it twice: no constraint can say so, this test does). Skipped
unless TEST_DATABASE_URL is set; every test is rolled back."""

import os

import pytest

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

TELECOM = ("revenue", "ifrs-full", "RevenueFromRenderingOfTelecommunicationServices")
TELEFONICA, TELKOM, KT = "0001066119", "0001001807", "0000892450"


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        yield c


def insert(conn, metric, taxonomy, tag, priority, company):
    with conn.transaction():
        conn.execute("INSERT INTO silver.metric_tags (metric, taxonomy, tag, priority, company_id)"
                     " VALUES (%s, %s, %s, %s, %s)", (metric, taxonomy, tag, priority, company))


def test_the_telecommunication_tag_is_two_companies_own(conn):
    rows = conn.execute("SELECT priority, company_id FROM silver.metric_tags"
                        " WHERE metric = %s AND taxonomy = %s AND tag = %s ORDER BY priority",
                        TELECOM).fetchall()
    assert rows == [(24, TELEFONICA), (25, TELKOM)]


def test_another_company_may_take_a_tag_but_no_company_twice(conn):
    insert(conn, *TELECOM, 99, KT)
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(conn, *TELECOM, 98, TELKOM)


def test_one_every_company_row_per_tag(conn):
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(conn, "revenue", "us-gaap", "Revenues", 99, None)


def test_a_priority_is_one_rows(conn):
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(conn, *TELECOM, 25, KT)


def test_no_company_row_repeats_an_every_company_row(conn):
    assert conn.execute(
        "SELECT c.metric, c.taxonomy, c.tag, c.company_id"
        " FROM silver.metric_tags c"
        " JOIN silver.metric_tags g ON g.metric = c.metric AND g.taxonomy = c.taxonomy"
        "                          AND g.tag = c.tag AND g.company_id IS NULL"
        " WHERE c.company_id IS NOT NULL").fetchall() == []
