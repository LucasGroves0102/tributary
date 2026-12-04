from datetime import date
from pathlib import Path

import httpx
import pytest

from doc_fetcher.index import parse_index

INDEX = (Path(__file__).parent / "fixtures" / "nvda-10-K-index.htm").read_bytes()


def test_primary_document():
    idx = parse_index(INDEX, "10-K")
    assert idx.document_name == "nvda-20260125.htm"
    assert idx.url == ("https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/"
                       "nvda-20260125.htm")  # inline-XBRL viewer prefix stripped
    assert idx.filed == date(2026, 2, 25)
    assert idx.period_of_report == date(2026, 1, 25)


def test_wrong_form_raises():
    with pytest.raises(ValueError, match="no 10-Q document"):
        parse_index(INDEX, "10-Q")


def test_exhibits_from_8k_index():
    from doc_fetcher.index import parse_exhibits

    raw = (Path(__file__).parent / "fixtures" / "nvda-8-K-index.htm").read_bytes()
    exhibits = parse_exhibits(raw)
    assert [(e.exhibit_type, e.document_name) for e in exhibits] == [
        ("EX-99.1", "q2fy27pr.htm"), ("EX-99.2", "q2fy27cfocommentary.htm")]
    assert exhibits[0].url == ("https://www.sec.gov/Archives/edgar/data/1045810/"
                               "000104581026000073/q2fy27pr.htm")
    assert exhibits[0].description is None  # the index repeats the type


def test_a_10k_stores_its_annual_report_exhibit_only():
    """A 10-K's EX-13 (the annual report to shareholders, where IBM and Wells Fargo print their
    statements) and nothing else; an 8-K's EX-99.x only; a 10-Q none. The EX-13 page is NVIDIA's
    real FY2026 10-K index with its EX-19.1 row relabelled EX-13 (the shape IBM's index has)."""
    from doc_fetcher.index import parse_exhibits

    fixtures = Path(__file__).parent / "fixtures"
    assert parse_exhibits(INDEX, "10-K") == []  # EX-19.1, 21.1, 23.1, 31, 32, 101: none stored
    raw = (fixtures / "nvda-10-K-index-ex13.htm").read_bytes()
    exhibits = parse_exhibits(raw, "10-K")
    assert [(e.exhibit_type, e.document_name) for e in exhibits] == [
        ("EX-13", "nvda-2026xex13.htm")]
    assert parse_exhibits(raw, "10-Q") == [] and parse_exhibits(raw, "8-K") == []
    assert parse_exhibits((fixtures / "nvda-8-K-index.htm").read_bytes(), "10-K") == []


FORTY_F = Path(__file__).parent / "fixtures" / "forty-f"


def test_a_40f_stores_its_annual_report_however_numbered():
    """The 40-F indexes of Royal Bank of Canada (0001193125-26-485878), FirstService
    (0001171843-26-000985), Pan American Silver (0000771992-26-000019) and TransCanada PipeLines
    (0001232384-26-000015) as the SEC served them on 2026-12-03: the annual information form, MD&A
    and statements typed EX-1, EX-2, EX-1.1 to 1.3, EX-13.1 to 13.3, never stored before; consents,
    certifications and clawback policies left out. CIBC (0001193125-26-485997) types them
    "EX-99.B3(A)", no section key: none. CAE's is as the SEC served it on the same day."""
    from doc_fetcher.index import parse_exhibits

    def stored(name: str, form: str = "40-F") -> list[tuple[str, str | None]]:
        raw = (FORTY_F / f"{name}-40-F-index.htm").read_bytes()
        return [(e.exhibit_type, e.description) for e in parse_exhibits(raw, form)]

    assert stored("ry") == [
        ("EX-1", "EX-1 ANNUAL INFORMATION FORM"), ("EX-2", "EX-2 FINANCIAL REVIEW"),
        ("EX-3", "EX-3 CONSENT OF INDEPENDENT REGISTERED PUBLIC ACCOUNTING FIRM"),
        ("EX-4", "EX-4 CODE OF CONDUCT"), ("EX-5", "EX-5 RETURN ON EQUITY AND ASSETS RATIOS")]
    assert stored("fsv") == [("EX-1", "EXHIBIT 1"), ("EX-2", "EXHIBIT 2"), ("EX-3", "EXHIBIT 3")]
    assert stored("paas") == [("EX-1.1", None), ("EX-1.2", None), ("EX-1.3", None)]
    assert stored("trp") == [
        ("EX-13.1", "ANNUAL INFORMATION FORM"), ("EX-13.2", "MANAGEMENT'S DISCUSSION AND ANALYSIS"),
        ("EX-13.3", "ANNUAL FINANCIAL STATEMENTS"),
        ("EX-99.1", "CODE OF BUSINESS ETHICS POLICY, AS AMENDED")]
    assert stored("cm") == []
    # CAE's (0001173382-18-000021) Type column adds a word: "EX-99.1 AIF", "EX-99.3 2018 MD&A"
    assert [k for k, _ in stored("cae")] == [
        "EX-99.1", "EX-99.2", "EX-99.3", "EX-99.4", "EX-99.5", "EX-99.6", "EX-99.7", "EX-99.8",
        "EX-99.10"]
    assert stored("trp", "40-F/A") == stored("trp")
    assert stored("trp", "6-K") == [("EX-99.1", "CODE OF BUSINESS ETHICS POLICY, AS AMENDED")]


def test_index_url():
    from doc_fetcher.index import index_url

    assert index_url("0001045810", "0001045810-26-000073") == (
        "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000073/"
        "0001045810-26-000073-index.htm")


def test_a_press_release_typed_plain_ex99_is_stored():
    """Target's Q3 2026 earnings 8-K (0000027419-26-000051) types its release plain "EX-99";
    Synaptics' (0000817720-26-000104) too, described "EX-99.1". Until 2026-12-03 neither was
    stored: 8,590 stored earnings 8-Ks had no release. Real index pages, recorded 2026-12-03."""
    from doc_fetcher.index import parse_exhibits

    fixtures = Path(__file__).parent / "fixtures"
    target = parse_exhibits((fixtures / "tgt-8-K-index-ex99.htm").read_bytes(), "8-K")
    assert [(e.exhibit_type, e.description, e.document_name) for e in target] == [
        ("EX-99", None, "a2026q3ex-99.htm")]
    synaptics = parse_exhibits((fixtures / "syna-8-K-index-ex99.htm").read_bytes(), "6-K")
    assert [(e.exhibit_type, e.description, e.document_name) for e in synaptics] == [
        ("EX-99", "EX-99.1", "syna-q1278kexx991.htm")]


def test_ibms_10k_lists_its_annual_report():
    """IBM's FY2025 10-K (0000051143-26-000010), whose Item 8 points to its EX-13: the real index,
    recorded 2026-12-03 (its exhibit was never fetched: the back-fill took 8-Ks only)."""
    from doc_fetcher.index import parse_exhibits

    raw = (Path(__file__).parent / "fixtures" / "ibm-10-K-index-ex13.htm").read_bytes()
    assert [(e.exhibit_type, e.document_name) for e in parse_exhibits(raw, "10-K")] == [
        ("EX-13", "ibm-20251231_d2.htm")]


WMT = "https://www.sec.gov/Archives/edgar/data/104169/000010416926000168/"


def test_an_index_page_without_its_table_falls_back_to_the_headers_page():
    """Walmart's Q3 FY2027 earnings 8-K (0000104169-26-000168): EDGAR's index page says 59
    documents and ends in "undefined" where the table should be (recorded 2026-12-03, two weeks
    after filing); its -index-headers.html lists each document's type and file name."""
    from doc_fetcher.index import fetch_index, parse_exhibits, parse_items

    fixtures = Path(__file__).parent / "fixtures"
    broken = (fixtures / "wmt-8-K-index-no-table.htm").read_bytes()
    headers = (fixtures / "wmt-8-K-index-headers.html").read_bytes()
    with pytest.raises(ValueError, match="no 8-K document"):
        parse_index(broken, "8-K")  # what the crawl skipped as unusable
    seen: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, content=headers if str(request.url).endswith("-headers.html")
                              else broken)

    page, url, made = fetch_index(httpx.Client(transport=httpx.MockTransport(respond)),
                                  f"{WMT}0000104169-26-000168-index.htm")
    assert (url, made) == (f"{WMT}0000104169-26-000168-index-headers.html", 2)
    assert seen == [f"{WMT}0000104169-26-000168-index.htm", url]
    idx = parse_index(page, "8-K", url)
    assert (idx.document_name, idx.url, idx.filed, idx.period_of_report, idx.description) == (
        "wmt-20261119.htm", f"{WMT}wmt-20261119.htm", date(2026, 11, 19), date(2026, 11, 19), None)
    assert [(e.exhibit_type, e.document_name, e.url) for e in parse_exhibits(page, "8-K", url)] == [
        ("EX-99.1", "earningsreleasefy27q3.htm", f"{WMT}earningsreleasefy27q3.htm"),
        ("EX-99.2", "earningspresentationfy27.htm", f"{WMT}earningspresentationfy27.htm")]
    assert parse_items(page) == {"2.02", "9.01"}


def test_an_index_page_with_its_table_is_read_alone():
    from doc_fetcher.index import fetch_index

    seen: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, content=INDEX)

    url = "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/x-index.htm"
    assert fetch_index(httpx.Client(transport=httpx.MockTransport(respond)), url)[1:] == (url, 1)
    assert len(seen) == 1
