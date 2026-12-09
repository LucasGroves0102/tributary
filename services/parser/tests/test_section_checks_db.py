"""The parser-output checks in the database (072, 095, 182, 199, 210, 211, 261, 270:
ops.check_sections, run by section-index and the catch-up); skipped unless TEST_DATABASE_URL is
set. Every test runs inside a transaction that is rolled back."""

import gzip
import itertools
import os
from pathlib import Path

import pytest

from filing_parser import catchup, index
from filing_parser import sections as rules
from filing_parser.db import write_sections
from filing_parser.sections import parse, parse_document

psycopg = pytest.importorskip("psycopg")
Jsonb = pytest.importorskip("psycopg.types.json").Jsonb
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

FIXTURES = Path(__file__).parent / "fixtures"
CO = "9000000072"
LONG = "Revenue grew in the quarter as demand for accelerated computing rose. " * 6


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("TRUNCATE silver.filing_sections, bronze.filing_documents, ops.section_index,"
                  " gold.section_search, gold.section_diffs, gold.section_changes,"
                  " ops.section_findings, ops.section_checks, ops.catchup_runs,"
                  " silver.company_aliases, silver.company_ciks, silver.companies,"
                  " bronze.submission_filings CASCADE")
        c.execute("UPDATE ops.catchup SET paused = false, version = NULL, started_at = NULL")
        c.execute("INSERT INTO silver.companies (company_id, name, current_cik)"
                  " VALUES (%s, 'Test Co', %s)", (CO, CO))
        c.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (CO, CO))
        yield c


def doc(conn, acc: str, form: str, sections: dict[str, str] | None = None,
        filed: str = "2026-05-01", fetched: str = "2026-05-02", parser: str = "rust") -> None:
    """A stored document and its sections (key -> text), as one parser wrote them."""
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, %s, %s, 'd.htm',"
        " %s, '\\x00', 'x', 1, %s)", (acc, CO, form, filed, f"https://e/{acc}", fetched))
    for n, (key, text) in enumerate((sections or {}).items()):
        conn.execute(
            "INSERT INTO silver.filing_sections (accession_no, section_key, parser, parser_version,"
            " part, item, title, text, char_start, char_end) VALUES (%s, %s, %s, %s, NULL, %s,"
            " '', %s, %s, %s)", (acc, key, parser, f"{parser}-7", key, text, n * 1000,
                                 n * 1000 + len(text)))


def findings(conn, acc: str | None = None) -> dict[tuple[str, str], tuple]:
    return {(a, c): (s, d) for a, c, s, d in conn.execute(
        "SELECT accession_no, check_name, severity, detail FROM ops.section_findings"
        " WHERE %s::text IS NULL OR accession_no = %s ORDER BY 1, 2", (acc, acc))}


def check(conn, *accessions: str) -> int:
    return conn.execute("SELECT ops.check_sections(%s)", (list(accessions),)).fetchone()[0]


def test_keys_the_form_does_not_have(conn):
    doc(conn, "8k", "8-K", {"7": "Item 7.01Regulation FD Disclosure. " + LONG, "9.01": LONG + "x",
                           "EX-99.1": LONG + "y"})
    doc(conn, "10q", "10-Q", {"I-1": LONG, "I-2": LONG + "a", "I-6": LONG + "b",
                              "II-5.02": LONG + "c"})
    doc(conn, "10k", "10-K", {"1": LONG, "1A": LONG + "a", "4A": LONG + "b", "7": LONG + "c",
                              "8": LONG + "d"})
    assert check(conn, "8k", "10q", "10k") == 2
    assert findings(conn) == {
        ("8k", "invalid_key"): ("error", {"keys": ["7"], "count": 1}),
        ("10q", "invalid_key"): ("error", {"keys": ["I-6", "II-5.02"], "count": 2})}


def test_core_items_missing_unless_amended_or_cross_referenced(conn):
    doc(conn, "k", "10-K", {"1": LONG, "1A": LONG + "a", "7": LONG + "b"})
    doc(conn, "ka", "10-K/A", {"10": LONG})
    doc(conn, "kx", "10-K", {"1": "Form 10-K Cross-Reference Index. " + LONG})
    doc(conn, "q", "10-Q", {"I-2": LONG, "II-1A": LONG + "a"})
    check(conn, "k", "ka", "kx", "q")
    assert findings(conn) == {
        ("k", "missing_core_item"): ("warning", {"missing": ["8"]}),
        ("q", "missing_core_item"): ("warning", {"missing": ["I-1"]})}


def test_foreign_forms_keys_and_core_items(conn):
    # 095: a 20-F's items with 3.D (parser rule 12), or one section keyed 20-F (rule 12c); a 6-K's
    # and a 40-F's primary document is one section (rule 13), beside its exhibits
    doc(conn, "20f", "20-F", {"3": LONG, "3.D": LONG + "a", "4": LONG + "b", "5": LONG + "c",
                              "16K": LONG + "d", "5A": LONG + "e"})
    doc(conn, "20fx", "20-F", {"20-F": "Annual Report and Form 20-F. " + LONG})
    doc(conn, "20fa", "20-F/A", {"16F": LONG})
    doc(conn, "6k", "6-K", {"6-K": LONG, "EX-99.1": LONG + "a"})
    doc(conn, "40f", "40-F/A", {"40-F": LONG, "EX-99.2": LONG + "a", "1": LONG + "b"})
    check(conn, "20f", "20fx", "20fa", "6k", "40f")
    assert findings(conn) == {
        ("20f", "invalid_key"): ("error", {"keys": ["5A"], "count": 1}),
        ("20f", "missing_core_item"): ("warning", {"missing": ["18"]}),
        ("40f", "invalid_key"): ("error", {"keys": ["1"], "count": 1})}


def test_empty_and_repeated_sections(conn):
    doc(conn, "8k", "8-K", {"2.02": "Item 2.02.", "7.01": "Item 7.01 " + LONG,
                           "EX-99.1": "", "EX-99.2": LONG, "EX-99.3": LONG})
    doc(conn, "10k", "10-K", {"1": LONG, "1A": LONG + "a", "6": "Item 6.", "7": LONG + "b",
                              "8": LONG + "c", "9B": "ITEM 9B", "4": "Item 4. Not applicable."})
    check(conn, "8k", "10k")
    assert findings(conn) == {
        ("8k", "duplicate_section"): ("warning", {"keys": ["EX-99.2", "EX-99.3"]}),
        ("8k", "empty_section"): ("info", {"keys": ["2.02", "EX-99.1"], "count": 2}),
        ("10k", "empty_section"): ("info", {"keys": ["9B"], "count": 1})}  # Item 6 is reserved


def test_a_document_with_no_sections_and_the_stamps(conn):
    doc(conn, "none", "8-K")
    doc(conn, "ok", "8-K", {"8.01": LONG})
    assert check(conn, "none", "ok") == 1
    assert findings(conn) == {("none", "no_sections"): ("error", {})}
    stamps = {r[0]: r[1:] for r in conn.execute(
        "SELECT accession_no, form, version, sections, findings FROM ops.section_checks")}
    assert stamps == {"none": ("8-K", 95, 0, 1), "ok": ("8-K", 95, 1, 0)}
    # parsed later: checked again, the finding goes
    doc(conn, "late", "8-K")
    conn.execute("INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
                 " parser_version, item, title, text, char_start, char_end) VALUES"
                 " ('none', '8.01', 'rust', 'rust-7', '8.01', '', %s, 0, 10)", (LONG,))
    assert check(conn, "none") == 0 and findings(conn) == {}


def exhibit(conn, acc: str, exhibit_type: str) -> None:
    conn.execute(
        "INSERT INTO bronze.filing_exhibits (accession_no, exhibit_type, description,"
        " document_name, url, content_gzip, content_sha256, size_bytes)"
        " VALUES (%s, %s, NULL, 'ex.htm', 'u',"
        " '\\x00', 'x', 1)", (acc, exhibit_type))


def test_exhibits_alone_and_an_exhibit_left_out(conn):
    """182: parser rule 8 keeps a filing's readable parts. Red River's 8-K (no Item heading rule 2
    reads) keeps only its release: still no_sections, the release counted. Intellia's keeps its
    items, not its unreadable release: exhibit_unread. A 10-K with only its EX-13 has no
    missing_core_item beside its no_sections; with nothing at all, no exhibit_unread either."""
    doc(conn, "rrbi", "8-K", {"EX-99.1": LONG})
    exhibit(conn, "rrbi", "EX-99.1")
    doc(conn, "ntla", "8-K", {"2.02": LONG, "9.01": LONG + "a"})
    exhibit(conn, "ntla", "EX-99.1")
    doc(conn, "k13", "10-K", {"EX-13": LONG})
    exhibit(conn, "k13", "EX-13")
    doc(conn, "none", "8-K")
    exhibit(conn, "none", "EX-99.1")
    doc(conn, "ok", "8-K", {"2.02": LONG, "EX-99.1": LONG + "a"})
    exhibit(conn, "ok", "EX-99.1")
    assert check(conn, "rrbi", "ntla", "k13", "none", "ok") == 4
    assert findings(conn) == {
        ("k13", "no_sections"): ("error", {"exhibits": 1}),
        ("none", "no_sections"): ("error", {}),
        ("ntla", "exhibit_unread"): ("error", {"exhibits": ["EX-99.1"]}),
        ("rrbi", "no_sections"): ("error", {"exhibits": 1})}
    summary = {r[0]: r[1:] for r in conn.execute(
        "SELECT check_name, severity, documents FROM ops.parser_quality_summary")}
    assert summary["exhibit_unread"] == ("error", 1) and summary["no_sections"] == ("error", 3)
    assert len(summary) == 10  # 182's six, 199's missing_listed_item and text_between, 210's
    # figures_outside, 211's cover_only


def test_an_8k_without_a_section_for_an_item_edgar_lists(conn):
    """199: EDGAR's index lists each 8-K's items. Kenvue's merger 8-K (0000950157-26-001147) lost
    1.02, 3.01 and 3.03 to parser rule 3 before version 10: missing_listed_item, a warning. 9.01
    aside, and an item a combined heading's title names ("Item 2.02 Results ... and Item 7.01
    Regulation FD Disclosure") is there; an 8-K the index lists no items for has none, one without
    sections no_sections only."""
    doc(conn, "kvue", "8-K", {"2.01": LONG, "5.01": LONG + "a", "5.02": LONG + "b",
                              "5.03": LONG + "c", "8.01": LONG + "d"})
    doc(conn, "both", "8-K", {"2.02": LONG})
    conn.execute("UPDATE silver.filing_sections SET title = 'Results of Operations and Financial"
                 " Condition and Item 7.01 Regulation FD Disclosure' WHERE accession_no = 'both'")
    doc(conn, "unlisted", "8-K", {"8.01": LONG})
    doc(conn, "none", "8-K")
    listed = "1.02,2.01,3.01,3.03,5.01,5.02,5.03,8.01,9.01"
    for acc, items in (("kvue", listed), ("both", "2.02, 7.01, 9.01"), ("unlisted", ""),
                       ("none", "2.02")):
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                     " items) VALUES (%s, %s, '8-K', '2026-05-01', %s)", (acc, CO, items))
    assert check(conn, "kvue", "both", "unlisted", "none") == 2
    assert findings(conn) == {
        ("kvue", "missing_listed_item"): (
            "warning", {"missing": ["1.02", "3.01", "3.03"], "listed": listed.split(",")}),
        ("none", "no_sections"): ("error", {})}
    summary = {r[0]: r[1:] for r in conn.execute(
        "SELECT check_name, severity, documents FROM ops.parser_quality_summary")}
    assert summary["missing_listed_item"] == ("warning", 1)


def test_an_8ka_carries_only_what_it_amends(conn):
    """258: EDGAR lists the items an 8-K/A amends; its document often heads only an explanatory
    note and Item 9.01 (an acquisition's statements filed after the 2.01 8-K), so
    missing_listed_item reads original 8-Ks only. The same sections in an 8-K still name 2.01."""
    doc(conn, "amended", "8-K/A", {"9.01": LONG})
    doc(conn, "original", "8-K", {"9.01": LONG})
    for acc, form in (("amended", "8-K/A"), ("original", "8-K")):
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                     " items) VALUES (%s, %s, %s, '2026-05-01', '2.01,9.01')", (acc, CO, form))
    check(conn, "amended", "original")
    assert {k: v for k, v in findings(conn).items() if k[1] == "missing_listed_item"} == {
        ("original", "missing_listed_item"): (
            "warning", {"missing": ["2.01"], "listed": ["2.01", "9.01"]})}


def test_a_core_item_followed_by_text_in_no_section(conn):
    """199: ServiceNow's 10-K (0001373715-26-000007) as hermes' parser split it: a "Part I" page
    header ended Item 1 at 9,767 and Item 1A starts at 58,292, so 48,525 characters were in no
    section (parser rules 4 and 20). text_between, a warning, on the served parser's rows; the
    same document split whole by rust (python's rows still cut) has none."""
    offsets = {"1": (7431, 9767), "1A": (58292, 140751), "7": (140752, 200000),
               "8": (200001, 300000)}
    for acc in ("now", "whole"):
        doc(conn, acc, "10-K", {k: LONG + k for k in offsets})
        for key, (start, end) in offsets.items():
            conn.execute("UPDATE silver.filing_sections SET char_start = %s, char_end = %s"
                         " WHERE accession_no = %s AND section_key = %s", (start, end, acc, key))
    conn.execute("INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
                 " parser_version, part, item, title, text, char_start, char_end)"
                 " SELECT accession_no, section_key, 'python', 'python-7', part, item, title, text,"
                 " char_start, char_end FROM silver.filing_sections WHERE accession_no = 'whole'")
    conn.execute("UPDATE silver.filing_sections SET char_end = 58291 WHERE accession_no = 'whole'"
                 " AND section_key = '1' AND parser = 'rust'")
    assert check(conn, "now", "whole") == 1
    assert findings(conn) == {
        ("now", "text_between"): ("warning", {"keys": ["1"], "characters": 48525})}
    summary = {r[0]: r[1:] for r in conn.execute(
        "SELECT check_name, severity, documents FROM ops.parser_quality_summary")}
    assert summary["text_between"] == ("warning", 1)


def test_gold_serves_the_rust_rows(conn):
    doc(conn, "8k", "8-K", {"7": LONG}, parser="python")
    conn.execute("INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
                 " parser_version, item, title, text, char_start, char_end) VALUES"
                 " ('8k', '7.01', 'rust', 'rust-7', '7.01', '', %s, 0, 10)", (LONG,))
    check(conn, "8k")
    # the python row's "7" is still a key of the document (no rust row for it)
    assert findings(conn)[("8k", "invalid_key")][1]["keys"] == ["7"]


def test_section_index_checks_what_it_indexes(conn):
    doc(conn, "a", "10-Q", {"I-1": LONG, "I-2": LONG + "a", "I-6": LONG + "b"})
    stats = index.run(conn)
    assert stats.indexed == 1 and stats.section_findings == 1
    assert set(findings(conn)) == {("a", "invalid_key")}


def test_the_real_8k_checks_clean(conn):
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes) VALUES ('cvr', %s, '8-K', '2024-07-01',"
        " 'd.htm', 'https://e/cvr', '\\x00', 'x', 1)", (CO,))
    raw = gzip.decompress((FIXTURES / "cvr-8-K.htm.gz").read_bytes())
    write_sections(conn, "cvr", parse(raw, "8-K"))
    assert check(conn, "cvr") == 0


def test_catch_up_checks_every_document_once_per_version(conn):
    for n, filed in enumerate(("2019-01-02", "2021-01-02", "2020-01-02")):
        doc(conn, f"d{n}", "8-K", {"8.01": LONG} if n else None, filed=filed)
    doc(conn, "today", "8-K", fetched="now()")  # waits for its parse
    ticks = itertools.chain([0, 0], itertools.repeat(100))  # time for one batch only
    first = catchup.sections(conn, 1, batch=2, clock=lambda: next(ticks))
    assert (first.done, first.behind) == (2, 1)
    assert {r[0] for r in conn.execute("SELECT accession_no FROM ops.section_checks")} == \
        {"d0", "d2"}  # oldest filings first
    rest = catchup.sections(conn, 60)
    assert (rest.done, rest.behind) == (1, 0)
    assert catchup.sections(conn, 60).done == 0  # nothing left
    assert set(findings(conn)) == {("d0", "no_sections")}
    conn.execute("CREATE OR REPLACE FUNCTION ops.check_sections_version() RETURNS integer"
                 " LANGUAGE sql STABLE AS 'SELECT 999'")
    assert catchup.sections(conn, 60).done == 3  # a new version checks everything again
    assert conn.execute("SELECT kind, version, behind FROM ops.catchup_status"
                        " WHERE kind = 'check_sections'").fetchone() == \
        ("check_sections", "999", 0)


def test_the_public_page_and_ops_read_counts_only(conn):
    doc(conn, "8k", "8-K", {"7": LONG})
    doc(conn, "none", "8-K")
    check(conn, "8k", "none")
    conn.execute("SET LOCAL ROLE query_api")
    rows = {r[0]: r[1:] for r in conn.execute("SELECT * FROM ops.public_parser_quality()")}
    assert rows["invalid_key"] == ("error", 1, 2, rows["invalid_key"][3])
    assert rows["no_sections"][1] == 1 and rows["empty_section"][1] == 0
    assert rows["exhibit_unread"] == ("error", 0, 2, rows["exhibit_unread"][3])  # 182
    for table in ("ops.section_findings", "ops.section_checks"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute(f"SELECT 1 FROM {table} LIMIT 1")
    conn.execute("RESET ROLE")
    conn.execute("SET LOCAL ROLE ops_reader")
    # one row per check: 182 added exhibit_unread to the five, 199 missing_listed_item and
    # text_between, 210 figures_outside, 211 cover_only
    assert conn.execute("SELECT count(*) FROM ops.parser_quality_summary").fetchone() == (10,)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("SELECT 1 FROM ops.section_findings LIMIT 1")


def test_most_printed_figures_in_no_section(conn, monkeypatch):
    """210: Expedia's 10-Q (0001324424-26-000062) split as version 9 split it, before parser rule
    21, and written as the parser writes it: its contents lines were the sections and all 474 of
    its printed facts (dei aside) lie after them, in none: figures_outside, a warning, with the
    counts. Split by rule 21 it has none."""
    raw = gzip.decompress((FIXTURES / "contents" / "expe-10-Q.htm.gz").read_bytes())
    doc(conn, "expe", "10-Q")
    with monkeypatch.context() as m:
        m.setattr(rules, "_part_line_items", lambda text, headings: [])
        write_sections(conn, "expe", *parse_document(raw, "10-Q"))
    assert check(conn, "expe") == 1
    assert findings(conn) == {("expe", "figures_outside"): (
        "warning", {"facts": 474, "outside": 474, "before": 0, "after": 474})}
    summary = {r[0]: r[1:] for r in conn.execute(
        "SELECT check_name, severity, documents FROM ops.parser_quality_summary")}
    assert summary["figures_outside"] == ("warning", 1)
    write_sections(conn, "expe", *parse_document(raw, "10-Q"))
    assert check(conn, "expe") == 0


def test_a_20f_laid_out_by_a_cross_reference_index(conn):
    """211: a 20-F whose items were read from the cross-reference index of its annual report
    (Stellantis' 0001605484-26-000021: 31 sections of 5,885 characters, all 1,315 printed facts
    outside them; missing_core_item spares the layout, so it had no finding): figures_outside, as
    for a 10-K. A 6-K with the same printed facts has none (rule 13 keeps it whole). Made-up
    rows."""
    index = "Cross-reference index to Form 20-F. Item 3 Key information: page 112. " * 30
    facts = ([{"c": "ifrs-full:Revenue", "a": 9_000 + n * 10, "b": 9_000 + n * 10 + 5}
              for n in range(60)] + [{"c": "dei:EntityRegistrantName", "a": 1, "b": 5}])
    doc(conn, "stla", "20-F", {"3": index, "4": "y" * 3_000})
    doc(conn, "stla-6k", "6-K", {"6-K": "z" * 5_000})
    for acc in ("stla", "stla-6k"):
        conn.execute("INSERT INTO silver.printed_facts (accession_no, parser, parser_version,"
                     " facts) VALUES (%s, 'rust', 'rust-9', %s)", (acc, Jsonb(facts)))
    assert check(conn, "stla", "stla-6k") == 1
    assert findings(conn) == {("stla", "figures_outside"): (
        "warning", {"facts": 60, "outside": 60, "before": 0, "after": 60})}


def test_a_40f_stored_as_its_cover(conn):
    """211: Royal Bank of Canada's 40-F (0001193125-26-485878) as stored before doc-fetcher kept
    its EX-1 and EX-2: its cover alone, 14,023 characters: cover_only, a warning, with the
    characters and the exhibit sections. With its annual information form stored it has none,
    nor has a small 40-F/A."""
    doc(conn, "ry", "40-F", {"40-F": "x" * 14_023})
    doc(conn, "ry-whole", "40-F", {"40-F": "x" * 14_023, "EX-1": "y" * 400_000})
    doc(conn, "ry-amended", "40-F/A", {"40-F": "z" * 3_000})
    assert check(conn, "ry", "ry-whole", "ry-amended") == 1
    assert findings(conn) == {("ry", "cover_only"): (
        "warning", {"characters": 14_023, "exhibits": 0})}


def test_a_40f_exhibit_typed_by_its_general_instruction(conn):
    """261 and 270: CIBC's 40-F annual report, typed by Form 40-F General Instruction
    "EX-99.B3(A)" (2022-2026) or with a dot after the letter "EX-99.B.3(A)" (2015-2021), is a
    key the form has, and with it stored the 40-F is no cover alone. Two dots are no key."""
    doc(conn, "cm-2021", "40-F", {"40-F": "x" * 13_004, "EX-99.B.3(A)": "a" * 60_000,
                                  "EX-99.B.3(B)": LONG})
    doc(conn, "cm-2022", "40-F", {"40-F": "x" * 13_318, "EX-99.B3(A)": "a" * 60_000})
    doc(conn, "cm-typo", "40-F", {"40-F": "x" * 13_318, "EX-99.B..3(A)": "a" * 60_000})
    check(conn, "cm-2021", "cm-2022", "cm-typo")
    assert findings(conn) == {("cm-typo", "invalid_key"): (
        "error", {"keys": ["EX-99.B..3(A)"], "count": 1})}
    keys = ["EX-99.B3(A)", "EX-99.B.3(A)", "EX-99.B.6(A)(1)", "EX-99.D.9", "EX-99.B.10(A)(1)",
            "EX-99.B..3(A)", "EX-99.B3.(A)", "EX-99.B.3(A)(1)(2)", "EX-99.(A)(1)"]
    assert [conn.execute("SELECT ops.section_key_valid('40-F', %s)", (k,)).fetchone()[0]
            for k in keys] == [True] * 5 + [False] * 4
