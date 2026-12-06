"""parser-index's release figures (migration 165, index.write_releases, the catch-up kind
'releases') against a real Postgres; skipped unless TEST_DATABASE_URL is set. Every test runs
inside a transaction that is rolled back. The 6-K is TSMC's 3Q26 results release (fixtures/releases)
stored as the parsers store it."""

import gzip
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from filing_parser import catchup, index, releases

Jsonb = pytest.importorskip("psycopg.types.json").Jsonb

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

CO = "0001046179"
ACC = "0001046179-26-000726"
FIXTURE = Path(__file__).parent / "fixtures" / "releases" / "tsmc-3q26-release.json.gz"
BRASILAGRO = "0001499849"
BRASILAGRO_ACC = "0001292814-20-001730"
BRASILAGRO_FIXTURE = FIXTURE.parent / "brasilagro-3q20-dated-later.json.gz"


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("TRUNCATE silver.filing_sections, bronze.filing_documents, silver.release_reads,"
                  " ops.catchup_runs, silver.company_aliases, silver.company_ciks,"
                  " silver.companies CASCADE")
        c.execute("UPDATE ops.catchup SET paused = false, version = NULL, started_at = NULL")
        c.execute("INSERT INTO silver.companies (company_id, name, current_cik, fiscal_year_end)"
                  " VALUES (%s, 'Taiwan Semiconductor', %s, '1231')", (CO, CO))
        c.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (CO, CO))
        yield c


def stored(conn, acc: str = ACC, fixture: Path = FIXTURE, cik: str = CO) -> None:
    """The 6-K and its sections and tables as parser-rs stores them: each section's text holds the
    text before each table, the table at that offset."""
    fx = json.loads(gzip.decompress(fixture.read_bytes()))
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, period_of_report,"
        " document_name, url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES"
        " (%s, %s, '6-K', %s, %s, 'd.htm', %s, '\\x00', 'x', 1, '2026-10-15')",
        (acc, cik, fx["filed"], fx["period"], f"https://e/{acc}"))
    sections: dict[str, list] = {}
    for t in fx["tables"]:
        sections.setdefault(t["section_key"], []).append(t)
    for key, tables in sections.items():
        text, at = "", []
        for t in tables:
            text += t["before"]
            at.append(len(text))
            text += "\n"
        conn.execute(
            "INSERT INTO silver.filing_sections (accession_no, section_key, parser, parser_version,"
            " item, title, text, char_start, char_end) VALUES (%s, %s, 'rust', 'rust-8', %s, %s,"
            " %s, 0, %s)", (acc, key, key, key, text, len(text)))
        for t, start in zip(tables, at, strict=True):
            conn.execute(
                "INSERT INTO silver.filing_tables (accession_no, section_key, parser, table_no,"
                " char_start, char_end, rows) VALUES (%s, %s, 'rust', %s, %s, %s, %s)",
                (acc, key, t["table_no"], start, start + 1, Jsonb(t["rows"])))


def figures(conn) -> dict[tuple, tuple]:
    return {(r[0], r[1], r[2]): r[3:] for r in conn.execute(
        "SELECT metric, period_end, months, value, currency, scale_named, section_key, table_no,"
        " row_no, col_no, label FROM silver.release_figures WHERE accession_no = %s", (ACC,))}


def test_a_release_is_read_into_silver_with_its_table_and_cell(conn):
    stored(conn)
    assert index.write_releases(conn, [ACC]) == 3
    got = figures(conn)
    assert got[("revenue", date(2026, 9, 30), 3)] == (
        Decimal("1494243000000"), "TWD", True, "EX-99.1", 0, 1, 1, "Net sales")
    assert got[("net_income", date(2026, 9, 30), 3)][0] == Decimal("763064000000")
    read = conn.execute("SELECT form, period, reader, figures, left_out FROM silver.release_reads"
                        " WHERE accession_no = %s", (ACC,)).fetchone()
    assert read == ("6-K", date(2026, 9, 30), releases.READER, 3, {})
    start = conn.execute("SELECT period_start FROM silver.release_figures WHERE metric ="
                         " 'revenue'").fetchone()[0]
    assert start == date(2026, 7, 1)


def test_reading_it_again_unchanged_keeps_its_rows(conn):
    stored(conn)
    index.write_releases(conn, [ACC])
    before = conn.execute("SELECT r.read_at, array_agg(f.figure_id ORDER BY f.figure_id)"
                          " FROM silver.release_reads r JOIN silver.release_figures f"
                          " USING (accession_no) GROUP BY r.read_at").fetchall()
    assert index.write_releases(conn, [ACC]) == 3
    assert conn.execute("SELECT r.read_at, array_agg(f.figure_id ORDER BY f.figure_id)"
                        " FROM silver.release_reads r JOIN silver.release_figures f"
                        " USING (accession_no) GROUP BY r.read_at").fetchall() == before
    # another reader's read is read again: the same figures are relabelled, its rows and read_at
    # kept, what was left out read anew (237)
    conn.execute("UPDATE silver.release_reads SET reader = 'releases-0', left_out = '{\"x\": 1}',"
                 " read_at = '2020-01-01'")
    assert conn.execute("SELECT count(*) FROM ops.release_backlog(%s)",
                        (releases.READER,)).fetchone()[0] == 1
    index.write_releases(conn, [ACC])
    assert conn.execute("SELECT reader, left_out, read_at = '2020-01-01' FROM silver.release_reads"
                        ).fetchone() == (releases.READER, {}, True)
    assert conn.execute("SELECT array_agg(figure_id ORDER BY figure_id) FROM silver.release_figures"
                        ).fetchone()[0] == before[0][1]


def test_the_catch_up_reads_every_stored_6k_once_per_reader(conn):
    stored(conn)
    r = catchup.release_figures(conn, 60)
    assert (r.kind, r.done, r.behind) == ("releases", 1, 0)
    assert len(figures(conn)) == 3
    assert catchup.release_figures(conn, 60).done == 0
    status = conn.execute("SELECT state, behind FROM ops.catchup_status WHERE kind = 'releases'"
                          ).fetchone()
    assert status == ("current", 0)


def test_a_10q_is_not_a_release(conn):
    stored(conn)
    conn.execute("UPDATE bronze.filing_documents SET form = '10-Q'")
    assert index.write_releases(conn, [ACC]) == 0
    assert conn.execute("SELECT count(*) FROM silver.release_reads").fetchone()[0] == 0


def test_a_release_dated_after_its_filing_is_read_as_of_its_filing(conn):
    """BrasilAgro's 3Q20 release (fixtures/releases), filed 2020-05-07 with a period of report of
    2020-09-30 in bronze, as on hermes. Read as of that day its figures were stored as Jul-Sep
    2020's; read as of its filing they are Jan-Mar 2020's, its fiscal Q3 2020 (a June year)."""
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, fiscal_year_end)"
                 " VALUES (%s, 'BrasilAgro', %s, '0630')", (BRASILAGRO, BRASILAGRO))
    conn.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (BRASILAGRO, BRASILAGRO))
    stored(conn, BRASILAGRO_ACC, BRASILAGRO_FIXTURE, BRASILAGRO)
    assert index.write_releases(conn, [BRASILAGRO_ACC]) == 4
    assert conn.execute("SELECT period, filed, reader FROM silver.release_reads"
                        " WHERE accession_no = %s", (BRASILAGRO_ACC,)).fetchone() == (
        date(2020, 3, 31), date(2020, 5, 7), releases.READER)
    assert {r for r in conn.execute(
        "SELECT metric, period_start, period_end, value FROM silver.release_figures"
        " WHERE accession_no = %s", (BRASILAGRO_ACC,))} == {
        ("net_income", date(2020, 1, 1), date(2020, 3, 31), Decimal("24625000")),
        ("net_income", date(2019, 7, 1), date(2020, 3, 31), Decimal("85603000")),
        ("revenue", date(2020, 1, 1), date(2020, 3, 31), Decimal("119898000")),
        ("total_assets", None, date(2020, 3, 31), Decimal("1933623000")),
    }


TSMC_1Q23_ACC = "0001628280-23-017752"
TSMC_1Q23_FIXTURE = FIXTURE.parent / "tsmc-1q23-continued.json.gz"


def test_a_6ks_tables_are_read_section_by_section(conn):
    """TSMC's 1Q23 6-K (fixtures/releases): its own document's tables 0-2, then EX-99.1's 1 and 2,
    an income statement continued over two tables (net income and the owners' share on the
    second). Every section starts at character 0, so served_tables ordered by char_start then table
    number interleaved them (6-K 2 between EX-99.1 1 and 2), the continuation stood alone, its
    owners' line wasn't anchored to the revenue and the total was stored (finding 153)."""
    stored(conn, TSMC_1Q23_ACC, TSMC_1Q23_FIXTURE)
    served = index.served_tables(conn, [TSMC_1Q23_ACC])[TSMC_1Q23_ACC]
    assert [(key, n) for key, n, _, _ in served] == [
        ("6-K", 0), ("6-K", 1), ("6-K", 2), ("EX-99.1", 1), ("EX-99.1", 2)]
    assert index.write_releases(conn, [TSMC_1Q23_ACC]) == 3
    assert conn.execute(
        "SELECT value, attributable, section_key, table_no, label FROM silver.release_figures"
        " WHERE accession_no = %s AND metric = 'net_income'", (TSMC_1Q23_ACC,)).fetchone() == (
        Decimal("206986561000"), True, "EX-99.1", 2, "Shareholders of the parent")


def test_exhibits_are_served_by_number(conn):
    """The 6-K's own document first, then EX-99.2 before EX-99.10 (37 stored 6-Ks have ten
    exhibits or more), whatever order the sections were stored in."""
    acc = "0001046179-26-000999"
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, period_of_report,"
        " document_name, url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES"
        " (%s, %s, '6-K', '2026-10-15', '2026-09-30', 'd.htm', %s, '\\x00', 'x', 1,"
        " '2026-10-15')", (acc, CO, f"https://e/{acc}"))
    for key in ("EX-99.10", "EX-99.2", "6-K", "EX-99.1"):
        conn.execute(
            "INSERT INTO silver.filing_sections (accession_no, section_key, parser, parser_version,"
            " item, title, text, char_start, char_end) VALUES (%s, %s, 'rust', 'rust-8', %s, %s,"
            " 'x', 0, 1)", (acc, key, key, key))
        for n in (1, 0):
            conn.execute(
                "INSERT INTO silver.filing_tables (accession_no, section_key, parser, table_no,"
                " char_start, char_end, rows) VALUES (%s, %s, 'rust', %s, 0, 1, '[]')",
                (acc, key, n))
    served = index.served_tables(conn, [acc])[acc]
    assert [(key, n) for key, n, _, _ in served] == [
        ("6-K", 0), ("6-K", 1), ("EX-99.1", 0), ("EX-99.1", 1), ("EX-99.2", 0), ("EX-99.2", 1),
        ("EX-99.10", 0), ("EX-99.10", 1)]


WHEATON = "0001323404"
WHEATON_ACC = "0001193125-26-338641"
WHEATON_FIXTURE = FIXTURE.parent / "wheaton-q2-2026.json.gz"


def test_dollars_and_shares_in_thousands_are_read_as_money_in_thousands(conn):
    """Wheaton's Q2 2026 release (fixtures/releases): "(US dollars and shares in thousands, except
    per share amounts - unaudited)". releases-2 stored Sales as 929,201 with no scale named."""
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, fiscal_year_end)"
                 " VALUES (%s, 'Wheaton Precious Metals', %s, '1231')", (WHEATON, WHEATON))
    conn.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (WHEATON, WHEATON))
    stored(conn, WHEATON_ACC, WHEATON_FIXTURE, WHEATON)
    assert index.write_releases(conn, [WHEATON_ACC]) == 5
    assert conn.execute(
        "SELECT value, scale, scale_named, currency, section_key, table_no, label"
        " FROM silver.release_figures WHERE accession_no = %s AND metric = 'revenue'"
        " AND months = 3", (WHEATON_ACC,)).fetchone() == (
        Decimal("929201000"), 1000, True, "USD", "EX-99.1", 3, "Sales")


# Wheaton's Q2 2026 read as hermes stores it under releases-2 (silver.release_figures, 2026-12-04):
# FIGURE_COLUMNS
WHEATON_RELEASES_2 = [
    ("net_income", date(2026, 4, 1), date(2026, 6, 30), 3, Decimal("543236"), None, 1, False,
     "Net earnings", "EX-99.1", 3, 17, 3, True, False),
    ("net_income", date(2026, 1, 1), date(2026, 6, 30), 6, Decimal("1125280"), None, 1, False,
     "Net earnings", "EX-99.1", 3, 17, 11, True, False),
    ("revenue", date(2026, 4, 1), date(2026, 6, 30), 3, Decimal("929201"), None, 1, False,
     "Sales", "EX-99.1", 3, 2, 3, True, False),
    ("revenue", date(2026, 1, 1), date(2026, 6, 30), 6, Decimal("1830670"), None, 1, False,
     "Sales", "EX-99.1", 3, 2, 11, True, False),
    ("total_assets", None, date(2026, 6, 30), None, Decimal("12161186000"), "USD", 1000, True,
     "Total assets", "EX-99.1", 4, 15, 3, True, False),
]


def test_the_catch_up_rewrites_only_the_6ks_a_new_reader_reads_differently(conn):
    """catchup.release_figures (the 'releases' kind, 237's re-read) over two 6-Ks an earlier
    reader read: Wheaton's, stored as releases-2 stored it (Sales 929,201, no scale named), is
    rewritten and its gold falls due; TSMC's, read to the same figures, is relabelled with its rows
    and read_at kept, and nothing falls due."""
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, fiscal_year_end)"
                 " VALUES (%s, 'Wheaton Precious Metals', %s, '1231')", (WHEATON, WHEATON))
    conn.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (WHEATON, WHEATON))
    stored(conn, WHEATON_ACC, WHEATON_FIXTURE, WHEATON)
    conn.execute("INSERT INTO silver.release_reads (accession_no, cik, form, period, filed, reader,"
                 " figures, left_out, read_at) VALUES (%s, %s, '6-K', '2026-06-30', '2026-08-07',"
                 " 'releases-2', 5, '{}', '2020-01-01')", (WHEATON_ACC, WHEATON))
    with conn.cursor() as cur:
        cur.executemany(f"INSERT INTO silver.release_figures (accession_no, {index.FIGURE_COLUMNS})"
                        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        [(WHEATON_ACC, *f) for f in WHEATON_RELEASES_2])
    stored(conn)
    index.write_releases(conn, [ACC])
    conn.execute("UPDATE silver.release_reads SET reader = 'releases-0', read_at = '2020-01-01'"
                 " WHERE accession_no = %s", (ACC,))
    for company in (WHEATON, CO):  # gold built since both reads, at the current rules
        conn.execute("INSERT INTO ops.company_builds (kind, company_id, version, built_at)"
                     " VALUES ('gold', %s, ops.company_rule_version('gold'), '2021-01-01')",
                     (company,))

    def ids(acc: str) -> set[int]:
        return {r[0] for r in conn.execute(
            "SELECT figure_id FROM silver.release_figures WHERE accession_no = %s", (acc,))}

    def due() -> set[str]:
        return {r[0] for r in conn.execute("SELECT company_id FROM ops.company_backlog('gold')")}

    wheaton_ids, tsmc_ids = ids(WHEATON_ACC), ids(ACC)
    assert due() == set()
    r = catchup.release_figures(conn, 60)
    assert (r.kind, r.done, r.behind) == ("releases", 2, 0)
    assert conn.execute(
        "SELECT value, scale, scale_named FROM silver.release_figures WHERE accession_no = %s"
        " AND metric = 'revenue' AND months = 3", (WHEATON_ACC,)).fetchone() == (
        Decimal("929201000"), 1000, True)
    assert ids(WHEATON_ACC).isdisjoint(wheaton_ids)
    assert ids(ACC) == tsmc_ids
    reads = {r[0]: r[1:] for r in conn.execute(
        "SELECT accession_no, reader, read_at > '2021-01-01' FROM silver.release_reads")}
    assert reads == {WHEATON_ACC: (releases.READER, True), ACC: (releases.READER, False)}
    assert due() == {WHEATON}
