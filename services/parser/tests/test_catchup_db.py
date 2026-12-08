"""Catch-up in the section-index job (migration 071, filing_parser/catchup.py) against a real
Postgres; skipped unless TEST_DATABASE_URL is set. Every test runs inside a transaction that is
rolled back."""

import itertools
import os
from datetime import date

import pytest

from filing_parser import catchup, index

psycopg = pytest.importorskip("psycopg")
Jsonb = pytest.importorskip("psycopg.types.json").Jsonb
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

CO, OTHER = "9000000071", "9000000072"
TEXT = ("Item 2. Management's Discussion and Analysis. Revenue grew in the quarter as demand"
        " for accelerated computing rose. ")


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("TRUNCATE silver.filing_sections, bronze.filing_documents, ops.section_index,"
                  " gold.section_search, gold.section_diffs, gold.section_changes,"
                  " ops.doc_crawl_targets, ops.document_outbox, ops.catchup_runs,"
                  " silver.company_aliases, silver.company_ciks, silver.companies,"
                  " bronze.submission_filings CASCADE")
        c.execute("UPDATE ops.catchup SET paused = false, version = NULL, started_at = NULL")
        for cid in (CO, OTHER):
            c.execute("INSERT INTO silver.companies (company_id, name, current_cik)"
                      " VALUES (%s, %s, %s)", (cid, f"Test {cid}", cid))
            c.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (cid, cid))
        yield c


def doc(conn, acc: str, filed: str, version: str = "rust-6", target: str | None = "published",
        cik: str = CO) -> None:
    """A stored, parsed 10-Q; target: its crawl row ('published' long ago, 'pending', or None:
    stored by the live doc-fetcher, which the crawl never plans)."""
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, '10-Q', %s,"
        " 'd.htm', %s, '\\x00', 'x', 1, '2026-01-01')", (acc, cik, filed, f"https://e/{acc}"))
    for key, part in (("I-2", "I"), ("II-1A", "II")):
        conn.execute(
            "INSERT INTO silver.filing_sections (accession_no, section_key, parser, parser_version,"
            " part, item, title, text, char_start, char_end) VALUES (%s, %s, 'rust', %s, %s, '2',"
            " 'MD&A', %s, 0, %s)", (acc, key, version, part, TEXT * 3, len(TEXT) * 3))
    if target is not None:
        conn.execute(
            "INSERT INTO ops.doc_crawl_targets (accession_no, cik, company_id, form, filing_date,"
            " priority, status, finished_at, published_at) VALUES (%s, %s, %s, '10-Q', %s, 1, %s,"
            " '2026-01-02', %s)",
            (acc, cik, cik, filed, "done" if target == "published" else target,
             "2026-01-02" if target == "published" else None))


def targets(conn) -> dict[str, tuple]:
    return {r[0]: r[1:] for r in conn.execute(
        "SELECT accession_no, status, published_at IS NULL, last_error FROM ops.doc_crawl_targets")}


def published(conn) -> None:
    """What doc-crawler does with the outbox: publish to documents.backfill, mark published."""
    conn.execute("UPDATE ops.doc_crawl_targets SET published_at = clock_timestamp()"
                 " WHERE status = 'done' AND published_at IS NULL")


def parsed(conn, version: str = "rust-7") -> None:
    """What parser-backfill does with them."""
    conn.execute("UPDATE silver.filing_sections SET parser_version = %s", (version,))


def test_older_documents_are_requeued_oldest_first_within_the_budget(conn):
    doc(conn, "a-2019", "2019-05-01", version="rust-7")  # current: never re-queued
    doc(conn, "b-2020", "2020-05-01", target=None)        # live-fetched: no crawl row
    doc(conn, "c-2021", "2021-05-01")
    doc(conn, "d-2022", "2022-05-01")
    doc(conn, "e-2023", "2023-05-01", version="python-5")
    r = catchup.parser(conn, per_run=2, version=7)
    assert (r.done, r.behind, r.in_flight, r.failed, r.oldest) == (2, 2, 2, 0, date(2022, 5, 1))
    t = targets(conn)
    assert t["b-2020"] == ("done", True, "already stored")  # the row the crawl writes for it
    assert t["c-2021"] == ("done", True, None)
    assert t["d-2022"][1] is False and t["e-2023"][1] is False and t["a-2019"][1] is False


def test_each_document_is_requeued_once_per_version(conn):
    for y in range(2020, 2024):
        doc(conn, f"x-{y}", f"{y}-05-01")
    assert catchup.parser(conn, per_run=2, version=7).done == 2
    published(conn)
    second = catchup.parser(conn, per_run=2, version=7)
    assert second.done == 2 and second.behind == 0
    published(conn)
    third = catchup.parser(conn, per_run=2, version=7)  # all requested, none parsed yet
    assert (third.done, third.behind, third.in_flight) == (0, 0, 4)
    parsed(conn)
    done = catchup.parser(conn, per_run=2, version=7)
    assert (done.done, done.behind, done.in_flight, done.failed) == (0, 0, 0, 0)
    # a new version: every document is behind again, and re-queued once more
    nxt = catchup.parser(conn, per_run=10, version=8)
    assert (nxt.done, nxt.behind) == (4, 0)


def test_version_9_requeues_only_the_documents_it_changes(conn):
    """Migration 166: below 9, a document is due only when version 9 changes it (inline XBRL,
    a 20-F, a 10-Q missing Part I items); anything below 8 stays due; version 13 scopes nothing
    (10, 11 and 12 scope themselves, 185, 228 and 262: the tests below)."""
    for acc in ("ix", "plain", "twenty", "missing", "old"):
        doc(conn, acc, "2024-05-01", version="rust-6" if acc == "old" else "rust-8")
    conn.execute("UPDATE bronze.filing_documents SET form = '20-F' WHERE accession_no = 'twenty'")
    conn.execute("INSERT INTO bronze.filing_xbrl (accession_no, cik, document_sha256,"
                 " extractor_version, status) VALUES ('ix', %s, 'x', 1, 'ok'),"
                 " ('plain', %s, 'x', 1, 'no_ixbrl')", (CO, CO))
    conn.execute("INSERT INTO ops.section_findings (accession_no, check_name, severity, detail)"
                 " VALUES ('missing', 'missing_core_item', 'warning', '{}')")
    r = catchup.parser(conn, per_run=10, version=9)
    assert (r.done, r.behind) == (4, 0)
    assert {a for a, (_, waiting, _) in targets(conn).items() if waiting} == {
        "ix", "twenty", "missing", "old"}
    published(conn)
    parsed(conn, "rust-9")
    assert catchup.parser(conn, per_run=10, version=13).done == 5


def test_version_10_requeues_only_the_documents_it_changes(conn):
    """Migration 185: below 10, a document is due only when version 10 changes it: an 8-K with a
    no_sections finding and no sections (rule 16; the catch-up never listed one before), a 10-Q
    with a Part I section after a Part II section (rule 4), a 10-K or 10-Q with a missing_core_item
    finding (rule 3), a 10-K whose section 1 is titled as the statements (rule 17), a 20-F whose
    section 3 holds a 3.D heading split over lines or "(D) Risk Factors" (rule 12b) or with a title
    that is the start of its item's (rule 10d, a common wording's too, curly apostrophe and all),
    an 8-K with a section headed by a cross-reference, its title lower-case (rule 19), or without a
    section for an item EDGAR lists for it (rules 3 and 19). Another form without sections waits,
    a 10-K whose Item 1 is its Business, a 20-F whose titles are whole and an 8-K titled as its
    items with a section for each but 9.01; version 13 scopes nothing, the 8-K still without
    sections included."""
    for acc in ("plain", "backward"):
        doc(conn, acc, "2024-05-01", version="rust-9")
    conn.execute("UPDATE silver.filing_sections SET char_start = 500"
                 " WHERE accession_no = 'backward' AND section_key = 'I-2'")
    for acc, form in (("item-dot", "8-K"), ("amended", "10-K/A")):
        conn.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, %s,"
            " '2019-07-29', 'd.htm', %s, '\\x00', 'x', 1, '2026-01-01')",
            (acc, CO, form, f"https://e/{acc}"))
        conn.execute("INSERT INTO ops.section_findings (accession_no, check_name, severity,"
                     " detail) VALUES (%s, 'no_sections', 'error', '{}')", (acc,))
    # rule 3: a 10-K or 10-Q missing a core item; rule 17: a 10-K whose Item 1 is the statements
    doc(conn, "missing-q", "2024-05-01", version="rust-9")
    # rules 12b and 10d: a 20-F's 3.D heading split over lines, or a title cut at a line's end
    for acc, form, key, title, text in (
            ("missing-k", "10-K", "1A", "Risk Factors", TEXT),
            ("statements", "10-K", "1", "Financial Statements.", TEXT),
            ("business", "10-K", "1", "Business", TEXT),
            ("risk-20f", "20-F", "3", "KEY INFORMATION", "None.\nD.\nRisk \nFactors\n" + TEXT),
            ("paren-20f", "20-F", "3", "KEY INFORMATION", "None.\n(D) RISK FACTORS\n" + TEXT),
            ("cut-20f", "20-F", "4", "INFORMATION ON THE", TEXT),
            ("quote-20f", "20-F", "16F", "Changes in  Registrant’s", TEXT),
            ("whole-20f", "20-F", "3", "Key Information",
             "D. Risk Factors\nRisk factors\n" + TEXT),
            # rule 19: an 8-K section headed "Item 7.01, including Exhibit 99.1, shall not ..."
            ("xref-8k", "8-K", "7.01", "including Exhibit 99.1, shall not be deemed", TEXT),
            ("titled-8k", "8-K", "2.02", "Results of Operations and Financial Condition", TEXT),
            # rules 3 and 19: EDGAR lists 1.01, the 8-K's sections start at 2.03
            ("listed-8k", "8-K", "2.03", "Creation of a Direct Financial Obligation", TEXT)):
        conn.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, %s,"
            " '2024-02-01', 'd.htm', %s, '\\x00', 'x', 1, '2026-01-01')",
            (acc, CO, form, f"https://e/{acc}"))
        conn.execute(
            "INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
            " parser_version, part, item, title, text, char_start, char_end) VALUES (%s, %s,"
            " 'rust', 'rust-9', 'I', %s, %s, %s, 0, %s)",
            (acc, key, key, title, text * 3, len(text) * 3))
    for acc, listed in (("titled-8k", "2.02,9.01"), ("listed-8k", "1.01,2.03,9.01")):
        conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                     " items) VALUES (%s, %s, '8-K', '2024-02-01', %s)", (acc, CO, listed))
    for acc in ("missing-q", "missing-k"):
        conn.execute("INSERT INTO ops.section_findings (accession_no, check_name, severity,"
                     " detail) VALUES (%s, 'missing_core_item', 'warning',"
                     " '{\"missing\": [\"1\"]}')", (acc,))
    r = catchup.parser(conn, per_run=20, version=10)
    assert (r.done, r.behind) == (11, 0)
    assert {a for a, (_, waiting, _) in targets(conn).items() if waiting} == {
        "item-dot", "backward", "missing-q", "missing-k", "statements", "risk-20f", "paren-20f",
        "cut-20f", "quote-20f", "xref-8k", "listed-8k"}
    published(conn)
    parsed(conn, "rust-10")  # the 8-K still has no sections
    assert catchup.parser(conn, per_run=20, version=13).done == 16


def test_version_10_requeues_items_a_running_part_header_cut(conn):
    """Migration 185 (h), rule 4: text between a 10-K's Part-less section and the next, of its
    item's Part (ServiceNow's Item 1 ended at a "Part I" page header, 0001373715-26-000007), or
    between two Part I sections of a 10-Q (Donegal's I-1 ended at "PART I. FINANCIAL
    INFORMATION"), is due; a Part II heading after Item 4, or sections without text between
    them, are not."""
    for acc, form, rows in (
            ("cut-k", "10-K", (("1", None, 7431, 9767), ("1A", "I", 58292, 140751))),
            ("cut-q", "10-Q", (("I-1", "I", 3605, 3633), ("I-2", "I", 70451, 111286))),
            ("part-ii-k", "10-K", (("4", None, 0, 100), ("5", "II", 200, 900))),
            ("whole-k", "10-K", (("1", None, 0, 100), ("1A", "I", 100, 900)))):
        conn.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, %s,"
            " '2026-02-01', 'd.htm', %s, '\\x00', 'x', 1, '2026-01-01')",
            (acc, CO, form, f"https://e/{acc}"))
        for key, part, start, end in rows:
            conn.execute(
                "INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
                " parser_version, part, item, title, text, char_start, char_end) VALUES (%s, %s,"
                " 'rust', 'rust-9', %s, %s, 'T', %s, %s, %s)",
                (acc, key, part, key.removeprefix("I-"), TEXT, start, end))
    r = catchup.parser(conn, per_run=20, version=10)
    assert (r.done, r.behind) == (2, 0)
    assert set(targets(conn)) == {"cut-k", "cut-q"}


def test_version_10_requeues_documents_a_part_line_item_left_in_no_section(conn):
    """Migration 185 (k), rule 21: a 10-K or 10-Q whose sections hold under 20,000 characters while
    more than half its printed facts (at least 50, dei aside) lie in none is due (Expedia's 10-Q
    0001324424-26-000062: 1,069 characters in sections, its statements' facts in none); one with
    half its facts in a section, one with under 50, one whose sections hold 20,000 characters and
    an 8-K are not."""
    outside = [{"a": i, "b": i + 1, "c": "us-gaap:Revenues"} for i in range(60)]
    inside = [dict(f, k="I-1") for f in outside]
    dei = [{"a": i, "b": i + 1, "c": "dei:EntityCommonStockSharesOutstanding", "k": "I-1"}
           for i in range(80)]
    for acc, form, key, end, facts in (
            ("expe-q", "10-Q", "I-1", 1069, outside + dei),
            ("half-q", "10-Q", "I-1", 1069, inside + outside),
            ("few-q", "10-Q", "I-1", 1069, outside[:49]),
            ("long-k", "10-K", "1", 20000, outside),
            ("eight-k", "8-K", "2.02", 1069, outside)):
        conn.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, %s,"
            " '2026-02-01', 'd.htm', %s, '\\x00', 'x', 1, '2026-01-01')",
            (acc, CO, form, f"https://e/{acc}"))
        conn.execute(
            "INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
            " parser_version, part, item, title, text, char_start, char_end) VALUES (%s, %s,"
            " 'rust', 'rust-9', NULL, %s, 'Results', %s, 0, %s)",
            (acc, key, key.removeprefix("I-"), TEXT, end))
        conn.execute(
            "INSERT INTO silver.printed_facts (accession_no, parser, parser_version, facts)"
            " VALUES (%s, 'rust', 'rust-9', %s)", (acc, Jsonb(facts)))
    r = catchup.parser(conn, per_run=20, version=10)
    assert (r.done, r.behind) == (1, 0)
    assert set(targets(conn)) == {"expe-q"}


def sectioned(conn, rows) -> None:
    """One stored rust-9 section each: (accession, form, section key, title, text)."""
    for acc, form, key, title, text in rows:
        conn.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, %s,"
            " '2026-02-01', 'd.htm', %s, '\\x00', 'x', 1, '2026-01-01')",
            (acc, CO, form, f"https://e/{acc}"))
        conn.execute(
            "INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
            " parser_version, part, item, title, text, char_start, char_end) VALUES (%s, %s,"
            " 'rust', 'rust-9', NULL, %s, %s, %s, 0, %s)",
            (acc, key, key.split("-")[-1], title, text, len(text)))


def test_version_10_requeues_8k_numbers_and_lettered_items(conn):
    """Migration 185 (l), rule 22: a 10-K, 10-Q or 20-F with a section keyed an 8-K item number
    (ICE's "5.02" inside 9B); (m), rule 23: a 10-K's section 1, 4, 7 or 9 or a 10-Q's II-1 titled
    with a letter mark (Halliburton's "(a) | Risk Factors") or a letter and a space ("A Risk
    Factors"); (n), the listed accessions (McCormick's 10-Q, its "ITEM 1.A" in II-1's text). An
    8-K's 5.02, a lettered Item 12, a title starting "An" and plain headings are not due."""
    sectioned(conn, (
        ("ice-k", "10-K", "5.02", "Departure of Directors", TEXT),
        ("fpi-f", "20-F", "1.01", "Entry into an Agreement", TEXT),
        ("hal-k", "10-K", "1", "(a) | Risk Factors", TEXT),
        ("lettered-k", "10-K", "7", "A. Quantitative and Qualitative", TEXT),
        ("lettered-q", "10-Q", "II-1", "(a). Risk Factors", TEXT),
        ("space-k", "10-K", "1", "A Risk Factors", TEXT),
        ("0000063754-16-000071", "10-Q", "II-1", "A", TEXT),
        ("annual-k", "10-K", "1", "Annual Report", TEXT),
        ("eight-k", "8-K", "5.02", "Departure of Directors", TEXT),
        ("twelve-k", "10-K", "12", "(a). Security Ownership", TEXT),
        ("plain-q", "10-Q", "I-2", "MD&A", TEXT)))
    r = catchup.parser(conn, per_run=20, version=10)
    due = {"ice-k", "fpi-f", "hal-k", "lettered-k", "lettered-q", "space-k",
           "0000063754-16-000071"}
    assert (r.done, r.behind) == (len(due), 0)
    assert set(targets(conn)) == due


def test_version_10_requeues_running_page_headers(conn):
    """Migration 185 (o), rule 4: a 10-K's or 10-Q's section whose first line is a running page
    header (AIG's "ITEM 1 | Notes to ...", Delta's "Item 7. MD&A - Critical Accounting
    Estimates", "(Contd.)", a page number). A title after a dash separator and plain headings are
    not due."""
    sectioned(conn, (
        ("aig-q", "10-Q", "I-1", "Notes", "ITEM 1 | Notes to Condensed Consolidated\nx"),
        ("dal-k", "10-K", "7", "MD&A", "Item 7. MD&A - Critical Accounting Estimates\nx"),
        ("cont-q", "10-Q", "I-2", "MD&A", "ITEM 2. MANAGEMENT\u2019S DISCUSSION (Contd.)\nx"),
        ("page-k", "10-K", "1A", "Risk Factors", "Item 1A. Risk Factors 12\nx"),
        ("dash-k", "10-K", "7", "MD&A", "ITEM 7 - MANAGEMENT\u2019S DISCUSSION\nx"),
        ("plain-q", "10-Q", "I-2", "MD&A", TEXT)))
    r = catchup.parser(conn, per_run=20, version=10)
    due = {"aig-q", "dal-k", "cont-q", "page-k"}
    assert (r.done, r.behind) == (len(due), 0)
    assert set(targets(conn)) == due


def test_version_11_requeues_only_the_documents_it_changes(conn):
    """Migration 228: below 11, a document is due when version 11 changes it: a 10-K or 10-K/A
    without section 1 but with another Part I item (Procter & Gamble's Item 1, rules 3, 18c and
    15), a 10-Q without I-1, a 10-Q whose I-1 starts on no Item line (rule 15 placed it at a
    balance sheet's title or the Part I line); and still an 8-K version 10 changes that no version
    gave sections (185 counted it as version 10 at 11). A 10-K with its Business, a 10-K/A with
    Part III only, a 10-Q whose I-1 starts at its own "Item 1." or "ITEM I." and an 8-K are not.
    Once parsed at 11 nothing is due again; at 13 everything is."""
    sectioned(conn, (
        ("pg-k", "10-K", "1A", "Risk Factors", TEXT),
        ("amended-k", "10-K/A", "2", "Properties", TEXT),
        ("noi1-q", "10-Q", "I-2", "MD&A", TEXT),
        ("title-q", "10-Q", "I-1", "Financial Statements",
         "CONDENSED CONSOLIDATED BALANCE SHEETS\n" + TEXT),
        ("partline-q", "10-Q", "I-1", "Financial Statements",
         "PART I. FINANCIAL INFORMATION\n" + TEXT),
        ("business-k", "10-K", "1", "Business", TEXT),
        ("part-iii-k", "10-K/A", "10", "Directors", TEXT),
        ("item-q", "10-Q", "I-1", "Financial Statements", "Item 1. Financial Statements\n" + TEXT),
        ("roman-q", "10-Q", "I-1", "Financial Statements", "ITEM I. FINANCIAL STATEMENTS\n" + TEXT),
        ("eight-k", "8-K", "2.02", "Results of Operations", TEXT)))
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes, fetched_at) VALUES ('item-dot', %s, '8-K',"
        " '2019-07-29', 'd.htm', 'https://e/item-dot', '\\x00', 'x', 1, '2026-01-01')", (CO,))
    conn.execute("INSERT INTO ops.section_findings (accession_no, check_name, severity, detail)"
                 " VALUES ('item-dot', 'no_sections', 'error', '{}')")
    r = catchup.parser(conn, per_run=20, version=11)
    due = {"pg-k", "amended-k", "noi1-q", "title-q", "partline-q", "item-dot"}
    assert (r.done, r.behind) == (len(due), 0)
    assert set(targets(conn)) == due
    published(conn)
    parsed(conn, "rust-11")  # the 8-K still has no sections: requested once at 11
    assert catchup.parser(conn, per_run=20, version=11).done == 0
    assert catchup.parser(conn, per_run=20, version=13).done == 11


def test_version_12_requeues_only_the_documents_it_changes(conn):
    """Migration 262: below 12, a document is due when version 12 changes it: a 20-F whose section
    3 holds a 3.D heading after an en space or run in ("3.DRisk Factors") or whose section is
    titled by a sub-item run into its title ("BBusiness Overview", rule 12); a 10-K whose Item 7
    rule 7 moved to an MD&A line (rule 7); a 10-K's or 10-Q's section headed by a sentence wrapped
    onto an Item line (rule 24: "Item 1 for related discussion", the item's title then a line going
    on, a line closing a quotation). Version 11's backlog stays due (a 10-Q without I-1 at 10), and
    a document 11 left at 10 is due when 12 changes it. A 20-F's plain "D. Risk Factors", Item 7
    on its own heading, headings followed by a sentence starting upper-case and an 8-K are not.
    Once parsed at 12 nothing is due again; at 13 everything is."""
    sectioned(conn, (
        ("en-space-f", "20-F", "3", "Key Information",
         "D. Key Information\nItem 3.D.\u2002Risk Factors\nRisky."),
        ("run-in-f", "20-F", "3", "Key Information", "Item 3.DRisk Factors\nRisky."),
        ("sub-f", "20-F", "4", "BBusiness Overview", TEXT),
        ("moved-k", "10-K", "7", "MD&A",
         "Management\u2019s Discussion and Analysis of Financial Condition\n" + TEXT),
        ("seasonal-k", "10-K", "1", "for related discussion of seasonality.",
         "Item 1 for related discussion of seasonality.\n" + TEXT),
        ("see-q", "10-Q", "II-1A", "Risk Factors",
         "Item 1A. Risk Factors\nfor further discussion about risks.\n" + TEXT),
        ("quoted-k", "10-K", "7", "Management\u2019s Discussion and Analysis,\u201d",
         "Item 7. Management\u2019s Discussion and Analysis,\u201d\nof this report.\n" + TEXT),
        ("plain-f", "20-F", "3", "Key Information", "D. Risk Factors\nRisky."),
        ("own-k", "10-K", "7", "MD&A",
         "Item 7. Management\u2019s Discussion and Analysis\nOverview\n" + TEXT),
        ("business-k", "10-K", "1", "Business", "Item 1. Business\nWe make chips.\n" + TEXT),
        ("investors-q", "10-Q", "II-1A", "Risk Factors",
         "Item 1A. Risk Factors\nInvestors should read this.\n" + TEXT),
        ("eight-k", "8-K", "2.02", "Results of Operations", TEXT)))
    conn.execute("UPDATE silver.filing_sections SET parser_version = CASE accession_no"
                 " WHEN 'seasonal-k' THEN 'rust-10' ELSE 'rust-11' END")
    doc(conn, "carry-q", "2024-05-01", version="rust-10", target=None)  # no I-1: 228's (b)
    r = catchup.parser(conn, per_run=30, version=12)
    due = {"en-space-f", "run-in-f", "sub-f", "moved-k", "seasonal-k", "see-q", "quoted-k",
           "carry-q"}
    assert (r.done, r.behind) == (len(due), 0)
    assert set(targets(conn)) == due
    published(conn)
    parsed(conn, "rust-12")
    assert catchup.parser(conn, per_run=30, version=12).done == 0
    assert catchup.parser(conn, per_run=30, version=13).done == 13


def test_version_12_reads_the_line_before_and_item_7s_place(conn):
    """Migration 262 after review: a section headed by its item's title then a line going on is
    due only when the section ending where it starts ends on a line that ends no sentence ("See",
    a lower-case word, ","), as rule 24's line before; a page header ("Table of Contents") leaves
    it. A 10-K whose Item 7 starts at an MD&A line is due only when no other section starts before
    it (rule 7 moved it there from the contents). A label ("a."), a name ("eBay Inc.") or an answer
    ("none.") after the Item number reads on no sentence."""
    parts = {
        "see-k": ("10-K", (("1", "Item 1. Business\nWe make chips. See"),
                           ("1A", "Item 1A. Risk Factors\nfor further discussion.\n" + TEXT))),
        "page-q": ("10-Q", (("II-1", "Item 1. Legal Proceedings\nNone.\nTable of Contents"),
                            ("II-1A", "Item 1A. Risk Factors\nfor further discussion.\n" + TEXT))),
        "late-k": ("10-K", (("1", "Item 1. Business\nWe make chips."),
                            ("7", "Management\u2019s Discussion and Analysis\n" + TEXT))),
        "label-k": ("10-K", (("15", "Item 15. Exhibits\na. Documents filed.\n" + TEXT),)),
        "answer-k": ("10-K", (("1B", "Item 1B. none.\n" + TEXT),)),
        "name-q": ("10-Q", (("I-1", "Item 1. Financial Statements\neBay Inc.\n" + TEXT),)),
    }
    for acc, (form, sections) in parts.items():
        conn.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes, fetched_at) VALUES (%s, %s, %s,"
            " '2026-02-01', 'd.htm', %s, '\\x00', 'x', 1, '2026-01-01')",
            (acc, CO, form, f"https://e/{acc}"))
        at = 0
        for key, text in sections:
            conn.execute(
                "INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
                " parser_version, part, item, title, text, char_start, char_end) VALUES (%s, %s,"
                " 'rust', 'rust-11', NULL, %s, %s, %s, %s, %s)",
                (acc, key, key.split("-")[-1], text.split("\n")[0], text, at, at + len(text)))
            at += len(text)
    r = catchup.parser(conn, per_run=30, version=12)
    assert (r.done, r.behind) == (1, 0)
    assert set(targets(conn)) == {"see-k"}


def test_requeue_waits_for_the_crawl_the_outbox_and_parser_backfill(conn):
    doc(conn, "a", "2020-05-01")
    doc(conn, "b", "2021-05-01")
    doc(conn, "crawl", "2026-05-01", version="rust-7", target="pending")
    assert catchup.parser(conn, per_run=5, version=7, crawl_busy=1).done == 0
    assert catchup.parser(conn, per_run=5, version=7, outbox=1).done == 1  # outbox now 1
    assert catchup.parser(conn, per_run=5, version=7, outbox=1).done == 0
    published(conn)
    assert catchup.parser(conn, per_run=5, version=7, in_flight=1).done == 0
    assert catchup.parser(conn, per_run=5, version=7, in_flight=2).done == 1
    assert targets(conn)["crawl"][0] == "pending"  # the crawl's own work is never touched


def test_the_live_path_is_never_used(conn):
    doc(conn, "a", "2020-05-01", target=None)
    doc(conn, "b", "2021-05-01")
    before = conn.execute("SELECT count(*) FROM ops.document_outbox").fetchone()
    assert catchup.parser(conn, per_run=5, version=7).done == 2
    # documents.fetched is published only from ops.document_outbox (doc-fetcher, migration 059)
    assert conn.execute("SELECT count(*) FROM ops.document_outbox").fetchone() == before


def test_paused_measures_and_queues_nothing_until_unpaused(conn):
    doc(conn, "a", "2020-05-01")
    doc(conn, "b", "2021-05-01")
    conn.execute("UPDATE ops.catchup SET paused = true WHERE kind = 'parser'")  # as 071 ships it
    for _ in range(2):
        r = catchup.parser(conn, per_run=5, version=7)
        assert (r.paused, r.done, r.behind, r.in_flight) == (True, 0, 2, 0)
    assert {t[1] for t in targets(conn).values()} == {False}  # nothing re-queued
    state = conn.execute("SELECT state, paused, behind, eta FROM ops.catchup_status"
                         " WHERE kind = 'parser'").fetchone()
    assert state == ("paused", True, 2, None)
    conn.execute("UPDATE ops.catchup SET paused = false WHERE kind = 'parser'")  # the owner
    r = catchup.parser(conn, per_run=5, version=7)
    assert (r.paused, r.done, r.behind, r.in_flight) == (False, 2, 0, 2)
    assert conn.execute("SELECT state FROM ops.catchup_status WHERE kind = 'parser'"
                        ).fetchone() == ("catching_up",)


def test_a_paused_parser_measures_about_daily(conn):
    """Its selection is the catch-up's dearest query (48-91 s an hourly run on hermes at version
    10's scope): paused, the parser kind keeps its last count for PAUSED_MEASURE_HOURS."""
    doc(conn, "a", "2020-05-01")
    conn.execute("UPDATE ops.catchup SET paused = true WHERE kind = 'parser'")
    assert catchup.parser(conn, per_run=5, version=7).behind == 1
    doc(conn, "b", "2021-05-01")
    r = catchup.parser(conn, per_run=5, version=7)
    assert (r.paused, r.behind, r.done) == (True, 1, 0)  # not measured: the last count kept
    assert conn.execute("SELECT state, behind, note FROM ops.catchup_status WHERE kind = 'parser'"
                        ).fetchone() == ("paused", 1, catchup.PAUSED_NOTE)
    conn.execute("UPDATE ops.catchup_runs SET run_at = run_at - interval '1 day'")
    assert catchup.parser(conn, per_run=5, version=7).behind == 2  # measured again
    conn.execute("UPDATE ops.catchup SET paused = false WHERE kind = 'parser'")  # the owner
    r = catchup.parser(conn, per_run=5, version=7)
    assert (r.paused, r.done, r.behind) == (False, 2, 0)  # every run measures and queues
    # a new version is measured at once, paused or not
    conn.execute("UPDATE ops.catchup SET paused = true WHERE kind = 'parser'")
    r = catchup.parser(conn, per_run=5, version=8)
    assert (r.paused, r.behind + r.in_flight) == (True, 2)  # measured (requested in version 7)


def test_a_paused_parser_leaves_the_other_kinds_running(conn):
    doc(conn, "a", "2020-05-01", version="rust-7")
    doc(conn, "b", "2021-05-01")
    index.run(conn)
    conn.execute("UPDATE ops.section_index SET passages_rule = NULL")
    conn.execute("UPDATE ops.catchup SET paused = true WHERE kind = 'parser'")
    results = {r.kind: r for r in catchup.run(conn, seconds=60, per_run=5)}
    assert results["parser"].paused and results["parser"].done == 0
    assert not results["passages"].paused and results["passages"].done == 2


def test_passages_catch_up_stops_at_its_deadline_and_resumes(conn):
    for y in range(2020, 2024):
        doc(conn, f"p-{y}", f"{y}-05-01", version="rust-7")
    assert index.run(conn).indexed == 4
    conn.execute("UPDATE ops.section_index SET passages_rule = NULL")
    ticks = itertools.count()
    stats = index.refresh_passages(conn, batch=1, deadline=2, clock=lambda: next(ticks))
    assert stats.filings == 1 and not stats.completed  # the clock ran out after one batch
    assert conn.execute("SELECT accession_no FROM ops.section_index"
                        " WHERE passages_rule IS NOT NULL").fetchall() == [("p-2020",)]
    r = catchup.passages(conn, 60)
    assert (r.done, r.behind) == (3, 0)
    assert catchup.passages(conn, 60).done == 0  # nothing left: a second run does nothing


def test_a_run_locked_out_does_nothing_and_says_so(conn):
    doc(conn, "a", "2020-05-01", version="rust-7")
    with psycopg.connect(DSN, autocommit=True) as other:
        other.execute("SELECT pg_advisory_lock(%s)", (index.LOCK,))
        try:
            stats = index.run(conn)
            assert stats.locked_out and not stats.completed and stats.filings == 0
            assert index.outcome(stats).startswith("another run holds the lock")
            assert index.refresh_passages(conn).locked_out
        finally:
            other.execute("SELECT pg_advisory_unlock(%s)", (index.LOCK,))
    assert index.run(conn).indexed == 1


def test_new_filings_are_indexed_before_history_is_reindexed(conn):
    doc(conn, "old-2019", "2019-05-01", version="rust-7")
    index.run(conn)
    conn.execute("UPDATE silver.filing_sections SET parsed_at = now() + interval '1 minute'")
    doc(conn, "new-2026", "2026-05-01", version="rust-7")
    rows = conn.execute("SELECT accession_no, reason FROM ops.section_index_pending(%s, 1)",
                        (index.ALGORITHM,)).fetchall()
    assert rows[0] == ("new-2026", "sections")


def test_status_view_counts_each_kind(conn):
    doc(conn, "a", "2020-05-01")
    doc(conn, "b", "2021-05-01")
    index.run(conn)
    catchup.run(conn, seconds=60, per_run=1, diffed=0)
    rows = {r[0]: r[1:] for r in conn.execute(
        "SELECT kind, version, behind, in_flight, done_last_day, progress_at IS NOT NULL"
        " FROM ops.catchup_status")}
    assert rows["parser"] == (str(catchup.parser_version()), 1, 1, 1, True)
    assert rows["passages"] == (index.SEARCH_RULE, 0, 0, 0, True)  # built with the rule
    assert rows["diffs"][1] == 0
    types = {c.name: c.type_code for c in conn.execute(
        "SELECT * FROM ops.catchup_status LIMIT 0").description}
    text_oid = 25
    # labels only: 079's note says why a run did nothing ("skipped: lock held")
    assert {n for n, t in types.items() if t == text_oid} == {"kind", "state", "version", "note"}


def status(conn) -> dict[str, tuple]:
    return {r[0]: r[1:] for r in conn.execute(
        "SELECT kind, state, version, behind, note FROM ops.catchup_status")}


def test_a_run_locked_out_by_a_hand_run_job_says_so_and_keeps_the_count(conn):
    """079: the hourly run found section-passages holding the lock. Before, its catch-up never ran
    and the status read "current, 0 behind" (2026-11-16, 409,157 behind)."""
    for y in (2020, 2021):
        doc(conn, f"h-{y}", f"{y}-05-01", version="rust-7")
    index.run(conn)
    conn.execute("UPDATE ops.section_index SET passages_rule = NULL")
    # no run recorded yet for passages: the skip measures it
    catchup.skipped(conn)
    assert status(conn)["passages"] == ("catching_up", index.SEARCH_RULE, 2,
                                        "skipped: lock held")
    # a real run, then a skip: the run's count is kept, measured at the run
    assert catchup.passages(conn, 0).behind == 2  # no time: nothing done, measured
    conn.execute("UPDATE ops.section_index SET passages_rule = %s WHERE accession_no = 'h-2020'",
                 (index.SEARCH_RULE,))  # the hand-run job rebuilds one meanwhile
    catchup.skipped(conn)
    assert status(conn)["passages"] == ("catching_up", index.SEARCH_RULE, 2,
                                        "skipped: lock held")
    # a skip counts as progress: no stall alert while the other job works
    conn.execute("UPDATE ops.catchup SET started_at = now() - interval '3 days'")
    conn.execute("UPDATE ops.catchup_runs SET run_at = run_at - interval '2 days'"
                 " WHERE note IS NULL")
    assert status(conn)["passages"][0] == "catching_up"


def test_a_new_versions_first_run_records_its_backlog_before_it_works(conn):
    for y in (2020, 2021, 2022):
        doc(conn, f"v-{y}", f"{y}-05-01", version="rust-7")
    index.run(conn)
    conn.execute("UPDATE ops.section_index SET passages_rule = NULL")
    conn.execute("INSERT INTO ops.catchup_runs (kind, run_at, version, behind)"
                 " VALUES ('passages', now() - interval '1 hour', 'furniture-0', 0)")

    def runs():
        return conn.execute("SELECT version, behind, done FROM ops.catchup_runs"
                            " WHERE kind = 'passages' ORDER BY run_at").fetchall()

    catchup.passages(conn, 60)
    assert runs() == [("furniture-0", 0, 0), (index.SEARCH_RULE, 3, 0), (index.SEARCH_RULE, 0, 3)]
    catchup.passages(conn, 60)  # the same version: one row, at the end
    assert len(runs()) == 4
