"""Rule D (migration 183): what a 6-K's cover says it carries. Real 6-K covers recorded from EDGAR
on 2026-12-03 (tests/fixtures/covers), of filers whose results 6-Ks ops.results_release never took:
their name, description and period of report say nothing. index.cover_material reads the cover's
list; ops.results_cover decides (the database tests at the end: TEST_DATABASE_URL, CI)."""

import os
from datetime import date
from pathlib import Path

import httpx
import pytest

from doc_fetcher.index import cover_material

COVERS = Path(__file__).parent / "fixtures" / "covers"
# fixture -> (accession, ops.results_cover's answer)
CASES = {
    "alibaba-results": ("0001104659-26-130115", True),
    "alibaba-interim-report": ("0001104659-26-133074", True),
    "alibaba-grant": ("0001104659-26-130757", False),
    "netease-results": ("0001104659-26-129894", True),
    "netease-disclosure-return": ("0001104659-26-132996", False),
    "netease-grant": ("0001104659-26-132257", False),
    "pdd-results": ("0001104659-26-130116", True),
    "pdd-agm": ("0001104659-26-131295", False),
    "tripcom-results": ("0001193125-26-392473", True),
    "tripcom-results-date": ("0001193125-26-467690", False),  # the date, and "to Report" results
    "baidu-results": ("0001193125-26-462286", True),
    "baidu-dividend-date": ("0001193125-26-480737", False),
    "toyota-statements": ("0001193125-26-479077", True),
    "toyota-results-and-notices": ("0001193125-26-448368", True),  # item II: Q2 FY2027 results
    "toyota-repurchase": ("0001193125-26-446018", False),
    "mufg-no-listing": ("0001193125-26-482790", False),  # a cover listing nothing
}


def material(name: str) -> str:
    return cover_material((COVERS / f"{name}.htm").read_bytes())


def test_each_case_is_recorded():
    assert sorted(p.stem for p in COVERS.glob("*.htm") if not p.stem.endswith("-index")) == \
        sorted(CASES)


@pytest.mark.parametrize("name, expected", [
    ("alibaba-results", "Exhibit 99.1 – Announcement with The Stock Exchange of Hong Kong Limited"
     " – Announcement of the September Quarter 2026 Results and Interim Results for the Six"
     " Months Ended September 30, 2026 2"),
    ("tripcom-results-date", "Exhibit No. Description\n99.1 Announcement — Date of Audit Committee"
     " Meeting and Announcement Date of Third Quarter of 2026 Results\n99.2 Press Release —"
     " Trip.com Group Limited to Report Third Quarter of 2026 Financial Results on December 1,"
     " 2026 U.S. Time"),
    ("pdd-agm", "Exhibit 99.1—Notice of Annual General Meeting\nExhibit 99.2—Proxy Statement for"
     " Annual General Meeting\nExhibit 99.3—Form of Proxy for Annual General Meeting"),
    ("mufg-no-listing", ""),
])
def test_the_cover_lists_one_item_a_line(name, expected):
    assert material(name) == expected


def test_toyotas_material_contained_in_this_report():
    items = material("toyota-results-and-notices").split("\n")
    assert [i[:4] for i in items] == ["I. E", "II. ", "III.", "IV. "]
    assert "results of operations for the second quarter of FY2027" in items[1]


def test_a_document_over_a_cover_s_length_is_not_read():
    assert cover_material(b"<p>Exhibit 99.1 Third Quarter Results</p>" * 400) == ""


DSN = os.environ.get("TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")


@needs_db
@pytest.mark.parametrize("name", sorted(CASES))
def test_rule_d_on_each_recorded_cover(name):
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN) as conn:
        got = conn.execute("SELECT ops.results_cover(%s)", (material(name),)).fetchone()[0]
    assert got is CASES[name][1]


@needs_db
def test_nothing_listed_is_not_results():
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT ops.results_cover(NULL), ops.results_cover('')").fetchone() == (
            False, False)


BABA = "0001577552"
# Alibaba's 6-Ks as the submissions data lists them: named alike, "FORM 6-K", dated the filing day
SIXKS = {"0001104659-26-130115": ("tm2630263d1_6k.htm", date(2026, 11, 19), "alibaba-results"),
         "0001104659-26-130757": ("tm2630460d1_6k.htm", date(2026, 11, 23), "alibaba-grant"),
         "0001104659-26-133074": ("tm2630976d1_6k.htm", date(2026, 12, 1),
                                  "alibaba-interim-report")}


@pytest.fixture
def db():
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN, autocommit=True) as c, c.transaction(force_rollback=True):
        c.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                  " fiscal_year_end) VALUES (%s, 'ALIBABA GROUP HOLDING LTD', %s, false, '0331')",
                  (BABA, BABA))
        c.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                  (BABA, BABA))
        c.execute(
            "INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
            " period_end, value, unit, value_source, source_tag, accession_no, form, filed,"
            " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-04-01',"
            " '2026-06-30', 1, 'CNY', 'reported', 'us-gaap:X', 'x', '6-K', '2026-08-29',"
            " ARRAY['x'], now())", (BABA,))
        for acc, (doc, filed, _) in SIXKS.items():
            c.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                      " filing_date, report_date, primary_document, primary_doc_description)"
                      " VALUES (%s, %s, '6-K', %s, %s, %s, 'FORM 6-K')",
                      (acc, BABA, filed, filed, doc))
        yield c


def edgar() -> httpx.Client:
    """EDGAR as recorded: each 6-K's index page and cover, a body for anything else."""
    pages = {}
    for acc, (doc, _, name) in SIXKS.items():
        pages[f"{acc}-index.htm"] = COVERS / f"{name}-index.htm"
        pages[doc] = COVERS / f"{name}.htm"

    def respond(request: httpx.Request) -> httpx.Response:
        page = pages.get(request.url.path.rsplit("/", 1)[-1])
        return httpx.Response(200, content=page.read_bytes() if page else b"<html>exhibit</html>")
    return httpx.Client(transport=httpx.MockTransport(respond))


@needs_db
def test_the_backfill_stores_what_the_covers_name_and_resumes(db):
    from doc_fetcher import covers
    from doc_fetcher.db import cover_candidates

    def candidates():
        return [a for a, _ in cover_candidates(db, since=date(2026, 11, 1), silent=True)
                if a in SIXKS]

    assert candidates() == ["0001104659-26-133074", "0001104659-26-130757",
                            "0001104659-26-130115"]  # newest first
    assert covers.backfill(db, edgar(), [(a, BABA) for a in candidates()]) == (3, 2)
    assert dict(db.execute("SELECT accession_no, results FROM ops.cover_checks"
                           " WHERE accession_no = ANY(%s)", (list(SIXKS),)).fetchall()) == {
        "0001104659-26-130115": True, "0001104659-26-130757": False,
        "0001104659-26-133074": True}
    assert sorted(db.execute(
        "SELECT d.accession_no, d.document_name, e.exhibit_type FROM bronze.filing_documents d"
        " LEFT JOIN bronze.filing_exhibits e USING (accession_no) WHERE d.cik = %s",
        (BABA,)).fetchall()) == [
        ("0001104659-26-130115", "tm2630263d1_6k.htm", "EX-99.1"),
        ("0001104659-26-133074", "tm2630976d1_6k.htm", None)]  # its report is no HTML exhibit
    # queued for documents.backfill: done crawl targets nothing has published yet
    assert sorted(db.execute("SELECT accession_no, status, published_at FROM ops.doc_crawl_targets"
                             " WHERE cik = %s", (BABA,)).fetchall()) == [
        ("0001104659-26-130115", "done", None), ("0001104659-26-133074", "done", None)]
    assert candidates() == []  # a second run reads nothing again

