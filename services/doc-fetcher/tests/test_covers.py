"""Rule D (migration 183): what a 6-K's cover says it carries. Real 6-K covers recorded from EDGAR
on 2026-12-03 (tests/fixtures/covers), of filers whose results 6-Ks ops.results_release never took:
their name, description and period of report say nothing; and XP Inc.'s 2Q26 covers as hermes
stored them (xp-2q26-*, taken by rules A-C for their names; its 3Q26 ones, named alike but
dp256943_6k-er.htm, never were). index.cover_material reads the cover's list; ops.results_cover
decides; doc-fetcher-covers runs it nightly over the week's 6-Ks the live path didn't decide (235)
(the database tests at the end: TEST_DATABASE_URL, CI)."""

import os
import random
from datetime import date
from pathlib import Path

import httpx
import pytest
from lxml import html

from doc_fetcher import covers, index
from doc_fetcher.index import cover_material

REPO = Path(__file__).parents[3]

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
    # XP Inc.'s 2Q26 earnings release and its statements (bronze, 2026-12-04)
    "xp-2q26-er": ("0000950103-26-012481", True),
    "xp-2q26-finstate": ("0000950103-26-012482", True),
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
    ("xp-2q26-er", "Exhibit No. Description\n99.1 Press Release dated August 17, 2026 – XP Inc."
     " Reports 2Q26 Financial Results.\n99.2 XP Inc. – 2Q26 Earnings Presentation."),
    ("xp-2q26-finstate", "Exhibit No. Description\n99.1 XP Inc. – Unaudited interim condensed"
     " consolidated financial statements for the three months period ended March 31, 2026"),
])
def test_the_cover_lists_one_item_a_line(name, expected):
    assert material(name) == expected


def test_toyotas_material_contained_in_this_report():
    items = material("toyota-results-and-notices").split("\n")
    assert [i[:4] for i in items] == ["I. E", "II. ", "III.", "IV. "]
    assert "results of operations for the second quarter of FY2027" in items[1]


def test_a_document_over_a_cover_s_length_is_not_read():
    assert cover_material(b"<p>Exhibit 99.1 Third Quarter Results</p>" * 400) == ""


def tree_count(raw: bytes) -> int:
    """cover_material's own measure of a document: its lines' characters and a newline each."""
    text = html.fromstring(index._BLOCK_END.sub(b"\n", raw) or b"<html/>").text_content()
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return sum(len(line) + 1 for line in lines if line)


def body_count(raw: bytes) -> int:
    """What _text_past counts, to the end: the body's non-space characters."""
    parser = html.HTMLParser(target=index._BodyText(limit=10**12))
    for piece in index._cover_bytes(raw):
        parser.feed(piece)
    return parser.close()


RECORDED = sorted(COVERS.glob("*.htm"))  # the covers and their index pages


@pytest.mark.parametrize("size", [1, 7, 256, 4096])
def test_a_large_document_is_read_in_pieces_that_rejoin_exactly(size):
    made = b'<p>a</p><br title="a<b">x</p ><script>"</p aaaa"</script><BR/>\n' * 3
    for raw in [made] + [path.read_bytes() for path in RECORDED]:
        pieces = list(index._cover_bytes(raw, size))
        assert len(pieces) > 1 or len(raw) <= size
        assert b"".join(pieces) == index._BLOCK_END.sub(b"\n", raw)


@pytest.mark.parametrize("path", RECORDED, ids=lambda p: p.stem)
def test_the_count_without_a_tree_never_exceeds_the_tree_s(path):
    raw = path.read_bytes()
    count = body_count(raw)
    assert 0 < count <= tree_count(raw)
    assert index._text_past(raw, count - 1)
    assert not index._text_past(raw, count)


SOUP = [b"<html>", b"</html>", b"<head>", b"</head>", b"<body>", b"</body>", b"<p>", b"</p>",
        b"<div>", b"</div>", b"<font size=2>", b"</font>", b"<table>", b"<tr>", b"<td>", b"</td>",
        b"</tr>", b"</table>", b"<br>", b"<script>", b"</script>", b"<style>", b"</style>",
        b"<title>", b"</title>", b"<textarea>", b"</textarea>", b"<frameset>", b"</frameset>",
        b"<noframes>", b"</noframes>", b"<!-- c -->", b"<!--", b"-->", b"<!DOCTYPE html>",
        b"<?xml version='1.0'?>", b"<meta charset='utf-8'>", b"&amp;", b"&nbsp;", b"<template>",
        b"</template>", b"<noscript>", b"</noscript>", b"<select>", b"<option>", b"</select>",
        b"<svg>", b"</svg>", b"<![CDATA[", b"]]>", b"<plaintext>", b"<xmp>", b"</xmp>",
        b"<iframe>", b"</iframe>", b"<object>", b"</object>", b"<li>", b"<a href=x>", b"</a>",
        b"<b>", b"</b>", b"<h1>", b"</h1>", b"<caption>", b"<col>",
        b"T", b"Word", b" ", b"\n", b"\xc3\xa9", b"\x93q\x94", b"<", b">"]


def test_the_count_never_exceeds_the_tree_s_on_random_tag_soup():
    """The review that broke the first draft (a second document after </html>, a body after it,
    a cut inside a match) fuzzed this way; 200,000 documents passed on 2026-12-09."""
    rng = random.Random(20261209)
    for _ in range(3_000):
        raw = b"".join(rng.choice(SOUP) for _ in range(rng.randint(1, 40)))
        size = rng.randint(1, 64)
        assert b"".join(index._cover_bytes(raw, size)) == index._BLOCK_END.sub(b"\n", raw)
        try:
            tree = html.fromstring(index._BLOCK_END.sub(b"\n", raw) or b"<html/>").text_content()
        except Exception:
            continue  # cover_material raises either way
        parser = html.HTMLParser(target=index._BodyText(limit=10**12))
        try:
            for piece in index._cover_bytes(raw, size):
                parser.feed(piece)
            count = parser.close()
        except SyntaxError:
            continue
        assert count <= len("".join(tree.split())), raw


def test_a_large_document_s_text_is_counted_without_a_tree():
    raw = b"<html><body>" + b"<p>Exhibit 99.1 Third Quarter Results</p>" * 30_000
    assert len(raw) > index.COVER_TREE_BYTES
    assert index._text_past(raw, index.COVER_CHARS)
    assert cover_material(raw) == ""


def test_a_large_cover_of_markup_still_lists_its_exhibit():
    raw = (b"<html><body>" + b'<span style="margin: 0pt; text-align: center"></span>' * 25_000
           + b"<p>Exhibit index</p><p>99.1 Press release: third quarter results</p></body></html>")
    assert len(raw) > index.COVER_TREE_BYTES
    assert cover_material(raw) == "99.1 Press release: third quarter results"


def test_only_the_body_is_counted_without_a_tree():
    """html.fromstring's element holds the head's text only with the whole document, so the count
    before the tree leaves it out: a lower bound either way."""
    raw = (b"<html><head><style>" + b"p { margin: 0 }\n" * 80_000 + b"</style></head>"
           b"<body><p>Exhibit 99.1 Press release</p></body></html>")
    assert not index._text_past(raw, index.COVER_CHARS)
    assert body_count(raw) == len("Exhibit99.1Pressrelease")


COVER = (b"<p>FORM 6-K</p><p>Exhibit index</p>"
         b"<p>99.1 Press release: third quarter results</p><p>Signatures</p>")
RELEASE = b"<p>Revenue for the quarter rose on higher volumes.</p>\n" * 25_000


@pytest.mark.parametrize("raw", [
    b"<html><body>" + COVER + b"</body></html>\n<html><body>" + RELEASE + b"</body></html>",
    b"<html><body>" + COVER + b"</body></html><body>" + RELEASE + b"</body>",
], ids=["a-second-document", "a-body-after-the-document"])
def test_what_the_tree_leaves_out_is_not_counted(raw):
    assert len(raw) > index.COVER_TREE_BYTES
    assert cover_material(raw) == "99.1 Press release: third quarter results"


def test_a_tree_libxml2_cuts_short_is_over_by_its_text():
    """Unclosed FONT tags nest a level a paragraph: past 256 libxml2's tree drops the rest, and its
    count missed the release (it read the cover). Counted without a tree, the text is over."""
    raw = (b"<HTML><BODY><FONT SIZE=2>" + COVER.replace(b"<p>", b"<FONT SIZE=2><P>")
           + RELEASE.replace(b"<p>", b"<FONT SIZE=2><P>"))
    assert len(raw) > index.COVER_TREE_BYTES
    assert cover_material(raw) == ""


def test_utf_32_is_left_to_the_tree():
    raw = ("<html><body>" + "<p>Exhibit 99.1 Third Quarter Results</p>" * 8_000).encode("utf-32")
    assert len(raw) > index.COVER_TREE_BYTES
    assert not index._text_past(raw, index.COVER_CHARS)


def test_nothing_to_count_leaves_the_tree_to_decide():
    assert not index._text_past(b"", 0)
    assert cover_material(b"") == ""


class FakeConn:
    """What main reads and writes without a database: no candidates; the run's record."""

    def __init__(self):
        self.candidates: list[dict] = []
        self.runs: list[tuple] = []

    def execute(self, sql, params=()):
        if "ops.cover_runs" in sql:
            self.runs.append(params)
        else:
            self.candidates.append(params)

        class Rows:
            def fetchall(self):
                return []
        return Rows()


def test_the_nightly_run_reads_the_last_week_of_every_filer():
    """235: --days 7 is a window ending today, without --silent; a run that finds nothing to read
    is still recorded (ops.pipeline_outputs' evidence that the job ran)."""
    conn = FakeConn()
    covers.main(["--days", "7"], conn=conn, client=httpx.Client(), today=lambda: date(2026, 11, 17))
    [params] = conn.candidates
    assert (params["since"], params["silent"], params["silent_before"]) == (
        date(2026, 11, 10), False, None)
    assert conn.runs == [(date(2026, 11, 10), 0, 0, 0)]
    with pytest.raises(SystemExit):
        covers.arguments(["--days", "7", "--since", "2026-11-10"])  # one window
    with pytest.raises(SystemExit):
        covers.arguments(["--silent"])  # a window is required


def test_the_helm_jobs_run_the_covers_command():
    """values.yaml's nightly covers-recent and the owner's covers-backfill: every filer's 6-Ks of
    the window since 2025, the silent filers' before (XP and Suncor were outside --silent)."""
    yaml = pytest.importorskip("yaml")
    jobs = yaml.safe_load((REPO / "deploy/helm/tributary/values.yaml").read_text())["jobs"]
    nightly, history = jobs["covers-recent"], jobs["covers-backfill"]
    assert nightly["command"][0] == history["command"][0] == "doc-fetcher-covers"
    args = covers.arguments(nightly["command"][1:])
    assert (args.days, args.silent, args.silent_before) == (7, False, None)
    assert not nightly.get("suspend", False) and nightly["schedule"] == "30 7 * * *"
    args = covers.arguments(history["command"][1:])
    assert (args.since, args.silent_before) == (date(2015, 11, 17), date(2025, 1, 1))
    assert history["suspend"] is True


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
        return [a for a, *_ in cover_candidates(db, since=date(2026, 11, 1), silent=True)
                if a in SIXKS]

    assert candidates() == ["0001104659-26-133074", "0001104659-26-130757",
                            "0001104659-26-130115"]  # newest first
    assert covers.backfill(db, edgar(), [(a, BABA, "6-K") for a in candidates()]) == (3, 2)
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


@needs_db
def test_a_6ka_rules_a_c_reject_is_read_by_its_cover_and_stored_as_a_6ka(db):
    """258: 6-K/As are stored as 6-Ks are, so the nightly run reads a 6-K/A's cover too. No
    results 6-K/A of Alibaba's is recorded: its results 6-K (0001104659-26-130115) stands in,
    listed and indexed as a 6-K/A (the index page's Type cell, as EDGAR types an amendment)."""
    from doc_fetcher import covers
    from doc_fetcher.db import cover_candidates

    acc = "0001104659-26-130115"
    db.execute("UPDATE bronze.submission_filings SET form = '6-K/A' WHERE accession_no = %s",
               (acc,))
    assert [r for r in cover_candidates(db, since=date(2026, 11, 1)) if r[0] == acc] == [
        (acc, BABA, "6-K/A")]
    index = (COVERS / "alibaba-results-index.htm").read_bytes().replace(
        b'<td scope="row">6-K</td>', b'<td scope="row">6-K/A</td>')
    assert index.count(b'<td scope="row">6-K/A</td>') == 1

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if name == f"{acc}-index.htm":
            return httpx.Response(200, content=index)
        if name == "tm2630263d1_6k.htm":
            return httpx.Response(200, content=(COVERS / "alibaba-results.htm").read_bytes())
        return httpx.Response(200, content=b"<html>release</html>")

    client = httpx.Client(transport=httpx.MockTransport(respond))
    assert covers.backfill(db, client, [(acc, BABA, "6-K/A")]) == (1, 1)
    assert db.execute(
        "SELECT d.form, e.exhibit_type FROM bronze.filing_documents d"
        " JOIN bronze.filing_exhibits e USING (accession_no) WHERE d.accession_no = %s",
        (acc,)).fetchall() == [("6-K/A", "EX-99.1")]



XP = "0001787425"
# XP Inc.'s 6-Ks as bronze.submission_filings lists them on hermes (2026-12-04): (document,
# description, filed and dated)
XP_SIXKS = {
    # its 3Q25 release: rules A-C take it for its name, so --silent leaves XP out
    "0000950103-25-014855": ("dp237481_6k-3q25.htm", "FORM 6-K", date(2025, 11, 17)),
    # its 3Q26 releases, by the daily index only (2026-11-17): named alike, rules A-C reject them
    "0000950103-26-017560": ("dp256942_6k-pr.htm", "FORM 6-K", date(2026, 11, 16)),
    "0000950103-26-017561": ("dp256943_6k-er.htm", "FORM 6-K", date(2026, 11, 16)),
    "0000950103-26-017562": ("dp256944_6k-fs.htm", "FORM 6-K", date(2026, 11, 16)),
    # a month earlier: outside the nightly run's week
    "0001193125-26-424071": ("d79350d6k.htm", "6-K", date(2026, 10, 16)),
}


@pytest.fixture
def xp():
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN, autocommit=True) as c, c.transaction(force_rollback=True):
        c.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                  " fiscal_year_end) VALUES (%s, 'XP Inc.', %s, false, '1231')", (XP, XP))
        c.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)", (XP, XP))
        c.execute(
            "INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
            " period_end, value, unit, value_source, source_tag, accession_no, form, filed,"
            " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-04-01',"
            " '2026-06-30', 1, 'BRL', 'reported', 'ifrs-full:X', 'x', '6-K', '2026-08-17',"
            " ARRAY['x'], now())", (XP,))
        for acc, (doc, description, filed) in XP_SIXKS.items():
            c.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form,"
                      " filing_date, report_date, primary_document, primary_doc_description)"
                      " VALUES (%s, %s, '6-K', %s, %s, %s, %s)",
                      (acc, XP, filed, filed, doc, description))
        yield c


def xp_edgar(requests: list[str]) -> httpx.Client:
    """EDGAR for XP's 3Q26 6-Ks. Their pages were never read (tests make no SEC calls): XP's 2Q26
    earnings and statements 6-Ks (0000950103-26-012481/2), the same template, stand in for -017561
    and -017562, their covers as hermes stored them, their index pages shaped from bronze's rows.
    -017560's index fails (503) every time."""
    pages = {"0000950103-26-017561-index.htm": COVERS / "xp-2q26-er-index.htm",
             "0000950103-26-017562-index.htm": COVERS / "xp-2q26-finstate-index.htm",
             "dp251884_6k-2q26er.htm": COVERS / "xp-2q26-er.htm",
             "dp251887_6k-2q26finstate.htm": COVERS / "xp-2q26-finstate.htm"}

    def respond(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if f"/{int(XP)}/" in request.url.path:
            requests.append(name)
        if name == "0000950103-26-017560-index.htm":
            return httpx.Response(503)
        page = pages.get(name)
        return httpx.Response(200, content=page.read_bytes() if page else b"<html>exhibit</html>")
    return httpx.Client(transport=httpx.MockTransport(respond))


@needs_db
def test_the_nightly_run_takes_a_results_6k_the_live_path_never_saw(xp):
    """Finding 145: XP's 3Q26 releases came only by the daily index, so neither the live path nor
    the crawl's plan (rules A-C) took them, and --silent never reads XP (its 3Q25 6-K was taken).
    The nightly run (235: covers-recent, doc-fetcher-covers --days 7) reads the week's covers
    whatever the filer's history, stores the results ones with their exhibits for parser-backfill,
    leaves a cover it couldn't read for the next night and records each run."""
    from doc_fetcher.db import cover_candidates

    def xps(rows):
        return [a for a, *_ in rows if a in XP_SIXKS]

    third_quarter = ["0000950103-26-017560", "0000950103-26-017561", "0000950103-26-017562"]
    assert xps(cover_candidates(xp, since=date(2025, 11, 1), silent=True)) == []
    # the owner's history run: every filer's since 2025-01-01, the silent filers' before
    assert xps(cover_candidates(xp, since=date(2015, 11, 17), silent_before=date(2025, 1, 1))) \
        == [*third_quarter, "0001193125-26-424071"]

    requests: list[str] = []
    covers.main(["--days", "7"], conn=xp, client=xp_edgar(requests),
                today=lambda: date(2026, 11, 17))
    assert requests == [
        "0000950103-26-017560-index.htm",                        # 503: nothing recorded
        "0000950103-26-017561-index.htm", "dp251884_6k-2q26er.htm",
        "dp251884_6k-ex9901.htm", "dp251884_6k-ex9902.htm",
        "0000950103-26-017562-index.htm", "dp251887_6k-2q26finstate.htm", "dp251887_ex9901.htm"]
    assert dict(xp.execute("SELECT accession_no, results FROM ops.cover_checks"
                           " WHERE accession_no = ANY(%s)", (list(XP_SIXKS),)).fetchall()) == {
        "0000950103-26-017561": True, "0000950103-26-017562": True}
    assert sorted(xp.execute(
        "SELECT d.accession_no, e.exhibit_type FROM bronze.filing_documents d"
        " LEFT JOIN bronze.filing_exhibits e USING (accession_no) WHERE d.cik = %s",
        (XP,)).fetchall()) == [("0000950103-26-017561", "EX-99.1"),
                               ("0000950103-26-017561", "EX-99.2"),
                               ("0000950103-26-017562", "EX-99.1")]
    assert sorted(xp.execute("SELECT accession_no, status, published_at FROM"
                             " ops.doc_crawl_targets WHERE cik = %s", (XP,)).fetchall()) == [
        ("0000950103-26-017561", "done", None), ("0000950103-26-017562", "done", None)]
    since, candidates, read, stored = xp.execute(
        "SELECT since, candidates, read, stored FROM ops.cover_runs"
        " ORDER BY id DESC LIMIT 1").fetchone()
    assert since == date(2026, 11, 10) and candidates >= 3 and read >= 2 and stored >= 2
    assert {r[0]: r[3] for r in xp.execute(
        "SELECT output, cronjob, age_seconds, stale FROM ops.pipeline_outputs")}["6-K covers"] \
        is False

    requests.clear()  # the next night: only the cover it couldn't read
    covers.main(["--days", "7"], conn=xp, client=xp_edgar(requests),
                today=lambda: date(2026, 11, 18))
    assert requests == ["0000950103-26-017560-index.htm"]
