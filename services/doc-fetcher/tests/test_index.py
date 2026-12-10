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
    certifications and clawback policies left out. CIBC (0001193125-26-485997) types them by the
    Form 40-F General Instruction they answer, "EX-99.B3(A)" to "(D)" (B.(3): stored since the
    owner's decision 26(c)), its certifications "EX-99.B6(A)(1)" and "(2)" and its consent
    "EX-99.D9" (left out). CAE's is as the SEC served it on the same day."""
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
    assert stored("cm") == [
        ("EX-99.B3(A)", "ANNUAL INFORMATION FORM"),
        ("EX-99.B3(B)", "AUDITED CONSOLIDATED FINANCIAL STATEMENTS FOR THE YEAR ENDED OCTOBER 31,"
                        " 2026"),
        ("EX-99.B3(C)", "MANAGEMENT'S DISCUSSION AND ANALYSIS"),
        ("EX-99.B3(D)", "OTHER PAGES OF CIBC'S 2026 ANNUAL REPORT INCORPORATED IN ANNUAL"
                        " INFORMATION FORM")]
    # CAE's (0001173382-18-000021) Type column adds a word: "EX-99.1 AIF", "EX-99.3 2018 MD&A"
    assert [k for k, _ in stored("cae")] == [
        "EX-99.1", "EX-99.2", "EX-99.3", "EX-99.4", "EX-99.5", "EX-99.6", "EX-99.7", "EX-99.8",
        "EX-99.10"]
    assert stored("trp", "40-F/A") == stored("trp")
    assert stored("trp", "6-K") == stored("trp")  # 176: a 6-K's are numbered as freely


SIX_K = Path(__file__).parent / "fixtures" / "six-k"


def test_a_6ks_exhibits_numbered_otherwise_are_stored():
    """176: results 6-Ks as the SEC served their index pages on 2026-12-06, each stored on hermes
    as its cover alone. Elbit Systems (0001027664-26-000025) types its Q3 2026 release EX-1, Loma
    Negra (0001711375-26-000059) its statements EX-1, Deutsche Bank (0001159508-26-000044) EX-1
    and EX-2, STMicroelectronics (0000932787-26-000094) EX-12.1, 12.2 and 13.1; Infosys
    (0001067491-26-000044) adds a word to each type ("EX-99.1 CHARTER"); Novartis
    (0001114448-26-000014) types both its reports plain EX-99. Fresenius Medical Care's
    (0001104659-26-121730) are certifications: none, as before."""
    from doc_fetcher.index import left_out, parse_exhibits

    def stored(name: str) -> list[tuple[str, str]]:
        raw = (SIX_K / f"{name}-6-K-index.htm").read_bytes()
        return [(e.exhibit_type, e.document_name) for e in parse_exhibits(raw, "6-K")]

    def left(name: str) -> list[tuple[str, str, str]]:
        return left_out((SIX_K / f"{name}-6-K-index.htm").read_bytes(), "6-K")

    assert stored("elbit") == [("EX-1", "esltq320266k.htm")]
    assert stored("loma") == [("EX-1", "financialstatements3q26e.htm")]
    assert stored("db") == [("EX-1", "db20261028991.htm"), ("EX-2", "db20261028992.htm")]
    assert stored("stm") == [("EX-12.1", "stm-ex12_1xq326.htm"), ("EX-12.2", "stm-ex12_2xq326.htm"),
                             ("EX-13.1", "stm-ex13_1xq326.htm")]
    assert [k for k, _ in stored("infy")] == [
        "EX-99.1", "EX-99.2", "EX-99.3", "EX-99.4", "EX-99.5", "EX-99.6", "EX-99.7", "EX-99.13",
        "EX-99.9", "EX-99.10"]
    assert stored("nvs") == [("EX-99", "a261027-99_1.htm"), ("EX-99", "a261027-99_2.htm")]
    assert stored("fms") == []
    # what is not stored, but on purpose: Novartis' second plain EX-99 (bronze keeps one per type)
    assert left("nvs") == [("EX-99", "a261027-99_2.htm", "same_type")]
    for name in ("elbit", "loma", "db", "stm", "infy", "fms"):  # certifications are on purpose
        assert left(name) == [], name
    # an 8-K's other exhibits are left out by design: never counted
    assert left_out((SIX_K / "elbit-6-K-index.htm").read_bytes(), "8-K") == []


def test_an_amendments_exhibits_are_its_originals():
    """258: an 8-K/A keeps an 8-K's EX-99.x, a 6-K/A a 6-K's numbered exhibits (Elbit's index,
    its primary document retyped 6-K/A as EDGAR types an amendment), and a 6-K/A's index that
    lists an exhibit typed as no section key is named as a 6-K's would be."""
    from doc_fetcher.index import left_out, parse_exhibits

    raw = (SIX_K / "elbit-6-K-index.htm").read_bytes()
    amended = raw.replace(b'<td scope="row">6-K</td>', b'<td scope="row">6-K/A</td>')
    assert amended != raw
    assert parse_index(amended, "6-K/A").document_name == "coveresltq320266k.htm"
    assert [e.exhibit_type for e in parse_exhibits(amended, "6-K/A")] == ["EX-1"]
    assert left_out(amended.replace(b">EX-1<", b">EX-1(A)<"), "6-K/A") == [
        ("EX-1(A)", "esltq320266k.htm", "type")]
    eight_k = (Path(__file__).parent / "fixtures" / "nvda-8-K-index.htm").read_bytes()
    assert [e.exhibit_type for e in parse_exhibits(eight_k, "8-K/A")] == ["EX-99.1", "EX-99.2"]
    assert left_out(eight_k, "8-K/A") == []  # an 8-K's other exhibits, by design


def test_a_40f_exhibit_typed_as_no_section_key_is_named():
    """CIBC's 40-F (0001193125-26-485997): its annual report, typed "EX-99.B3(A)" and so on, is
    stored; its certifications ("EX-99.B6(A)(1)", "(2)"), consent ("EX-99.D9") and clawback policy
    (EX-97) are left out on purpose, so nothing is named. The same page with one exhibit retyped
    as a tender offer's "EX-99.(A)(1)", no section key: that one is named and counted (alert
    ExhibitLeftOut on 6-Ks)."""
    from doc_fetcher.index import DROPPED, LEFT_OUT, left_out, note_left_out, parse_exhibits

    raw = (FORTY_F / "cm-40-F-index.htm").read_bytes()
    assert left_out(raw, "40-F") == []
    for kind in ("EX-99.B6(A)(1)", "EX-99.B6(A)(2)", "EX-99.D9", "EX-97"):
        assert DROPPED.fullmatch(kind), kind
    retyped = raw.replace(b">EX-99.B3(D)<", b">EX-99.(A)(1)<")
    assert retyped != raw
    assert left_out(retyped, "40-F") == [("EX-99.(A)(1)", "d426334dex99b3d.htm", "type")]
    assert [e.exhibit_type for e in parse_exhibits(retyped, "40-F")] == [
        "EX-99.B3(A)", "EX-99.B3(B)", "EX-99.B3(C)"]
    before = LEFT_OUT.labels("40-F", "type")._value.get()
    assert note_left_out(retyped, "40-F", None, "0001193125-26-485997") == 1
    assert LEFT_OUT.labels("40-F", "type")._value.get() == before + 1


def test_an_instruction_typed_exhibit_is_a_section_key_but_certifications_and_consents():
    """The Form 40-F General Instruction types (CIBC's): a paragraph and up to two
    subparagraphs. B.(6)(a), the certifications, and D.(9), the consents, are left out, as EX-31,
    EX-32 and EX-23 are; anything else under 99 so typed is kept (B.(6)(b), management's
    conclusions on its controls, were it filed apart)."""
    from doc_fetcher.index import DROPPED, FORTY_F

    for kind in ("EX-99.B3(A)", "EX-99.B3(D)", "EX-99.B6(B)", "EX-99.B14", "EX-99.B3(A)(1)"):
        assert FORTY_F.fullmatch(kind) and not DROPPED.fullmatch(kind), kind
    for kind in ("EX-99.B6(A)", "EX-99.B6(A)(1)", "EX-99.D9", "EX-99.D9(A)"):
        assert DROPPED.fullmatch(kind) and not FORTY_F.fullmatch(kind), kind
    for kind in ("EX-99.(A)(1)", "EX-99.B3(AA)", "EX-99.B3(A)(1)(2)", "EX-99.B", "EX-98.B3(A)",
                 "EX-99.B3(a)"):
        assert not FORTY_F.fullmatch(kind) and not DROPPED.fullmatch(kind), kind


def test_an_instruction_type_with_a_dot_after_its_letter_is_the_same():
    """CIBC's 2015-2021 40-Fs put a dot after the paragraph's letter: "EX-99.B.3(A)" to "(D)",
    certifications "EX-99.B.6(A)(1)", consent "EX-99.D.9" (after 261's back-fill those 7 still
    held their cover alone). Migration 270: either spelling is kept, or left out on purpose,
    alike; one dot only, right after the letter."""
    from doc_fetcher.index import DROPPED, FORTY_F

    for kind in ("EX-99.B.3(A)", "EX-99.B.3(D)", "EX-99.B.6(B)", "EX-99.B.14",
                 "EX-99.B.3(A)(1)", "EX-99.B.10(A)(1)"):
        assert FORTY_F.fullmatch(kind) and not DROPPED.fullmatch(kind), kind
    for kind in ("EX-99.B.6(A)", "EX-99.B.6(A)(1)", "EX-99.B.6(A)(2)", "EX-99.D.9",
                 "EX-99.D.9(A)"):
        assert DROPPED.fullmatch(kind) and not FORTY_F.fullmatch(kind), kind
    for kind in ("EX-99.B..3(A)", "EX-99.B3.(A)", "EX-99.B.3.(A)", "EX-99.B.(3)", "EX-99..B3(A)",
                 "EX-99.B.3(A)(1)(2)", "EX-99.B.", "EX-99.b.3(A)", "EX-99.B.3(a)", "EX-99.(A).1"):
        assert not FORTY_F.fullmatch(kind) and not DROPPED.fullmatch(kind), kind


def test_a_40f_index_typed_with_dots_stores_its_annual_report():
    """CIBC's 2026 index (0001193125-26-485997) retyped as its 2015-2021 indexes type the same
    exhibits (a dot after the letter): its annual report is stored under the types as filed, its
    certifications and consent are left out on purpose (nothing named), as on the 2026 page."""
    from doc_fetcher.index import left_out, parse_exhibits

    raw = (FORTY_F / "cm-40-F-index.htm").read_bytes()
    dotted = raw.replace(b">EX-99.B3(", b">EX-99.B.3(").replace(
        b">EX-99.B6(", b">EX-99.B.6(").replace(b">EX-99.D9<", b">EX-99.D.9<")
    assert dotted.count(b">EX-99.B.") == 6 and b">EX-99.D.9<" in dotted
    assert [(e.exhibit_type, e.document_name) for e in parse_exhibits(dotted, "40-F")] == [
        ("EX-99.B.3(A)", "d426334dex99b3a.htm"), ("EX-99.B.3(B)", "d426334dex99b3b.htm"),
        ("EX-99.B.3(C)", "d426334dex99b3c.htm"), ("EX-99.B.3(D)", "d426334dex99b3d.htm")]
    assert left_out(dotted, "40-F") == []


def test_a_certification_numbered_with_a_bare_number_is_left_out_on_purpose():
    """CIBC's 2020 and 2021 40-Fs (0001193125-20-308976, 0001193125-21-346025) number a
    certification with a bare "1", not "(1)": "EX-99.B.6(A)1". No section key, so never stored,
    but the --cover-only run of 2026-12-10 (UTC) named it "not stored: type". DROPPED takes a bare
    number right after a certification's or consent's ")", in either spelling; a consent's only
    after a subparagraph ("EX-99.D91" is paragraph 91, a key kept). An annual report's part so
    numbered is still no key and still named."""
    from doc_fetcher.index import DROPPED, FORTY_F

    for kind in ("EX-99.B.6(A)1", "EX-99.B.6(A)2", "EX-99.B6(A)1", "EX-99.B6(A)2",
                 "EX-99.B.6(A)(1)2", "EX-99.D.9(A)1", "EX-99.D9(1)2", "EX-99.B.6(A)10"):
        assert DROPPED.fullmatch(kind) and not FORTY_F.fullmatch(kind), kind
    for kind in ("EX-99.D91", "EX-99.D.91", "EX-99.B61", "EX-99.B.61"):
        assert FORTY_F.fullmatch(kind) and not DROPPED.fullmatch(kind), kind
    for kind in ("EX-99.B.3(A)1", "EX-99.B3(A)1", "EX-99.B.6(B)1", "EX-99.B.6(A)123",
                 "EX-99.B.6(A).1", "EX-99.B.6(A)A", "EX-99.D.9.1", "EX-99.B.6(A)-1"):
        assert not FORTY_F.fullmatch(kind) and not DROPPED.fullmatch(kind), kind


def test_a_40f_index_with_a_bare_numbered_certification_names_nothing():
    """CIBC's 2026 index (0001193125-26-485997) retyped as the run of 2026-12-10 found its 2020
    and 2021 indexes typing the same exhibits: a dot after the letter, the first certification
    "EX-99.B.6(A)1". Its annual report is stored as before; nothing is named or counted (LEFT_OUT),
    on a 40-F or a 6-K (alert ExhibitLeftOut), nor were the second numbered so too."""
    from doc_fetcher.index import LEFT_OUT, left_out, note_left_out, parse_exhibits

    raw = (FORTY_F / "cm-40-F-index.htm").read_bytes()
    dotted = raw.replace(b">EX-99.B6(A)(1)<", b">EX-99.B.6(A)1<").replace(
        b">EX-99.B3(", b">EX-99.B.3(").replace(b">EX-99.B6(", b">EX-99.B.6(").replace(
        b">EX-99.D9<", b">EX-99.D.9<")
    assert b">EX-99.B.6(A)1<" in dotted and b">EX-99.B.6(A)(2)<" in dotted
    both = dotted.replace(b">EX-99.B.6(A)(2)<", b">EX-99.B.6(A)2<")
    assert both != dotted
    for page in (dotted, both):
        assert [(e.exhibit_type, e.document_name) for e in parse_exhibits(page, "40-F")] == [
            ("EX-99.B.3(A)", "d426334dex99b3a.htm"), ("EX-99.B.3(B)", "d426334dex99b3b.htm"),
            ("EX-99.B.3(C)", "d426334dex99b3c.htm"), ("EX-99.B.3(D)", "d426334dex99b3d.htm")]
        assert left_out(page, "40-F") == [] and left_out(page, "6-K") == []
        before = {form: LEFT_OUT.labels(form, "type")._value.get() for form in ("40-F", "6-K")}
        assert note_left_out(page, "40-F", None, "0001193125-21-346025") == 0
        assert note_left_out(page, "6-K", None, "0001193125-21-346025") == 0
        assert {form: LEFT_OUT.labels(form, "type")._value.get() for form in before} == before
    # an annual report's part typed so is still named: it would be a report not stored
    report = dotted.replace(b">EX-99.B.3(D)<", b">EX-99.B.3(A)1<")
    assert left_out(report, "40-F") == [("EX-99.B.3(A)1", "d426334dex99b3d.htm", "type")]


def test_the_bare_number_changes_nothing_stored():
    """DROPPED's bare number changes what is named, never what is stored: FORTY_F keeps and
    refuses what it did before it (main 13198296, 2026-12-09: patterns copied below) over every
    type the index fixtures list and about 65,000 made-up ones around the numbered and
    instruction shapes, and DROPPED still takes everything it took then."""
    import itertools
    import re

    from doc_fetcher.index import DROPPED, FORTY_F, _rows, _typed

    instruction = r"99\.[A-Z]\.?\d{1,2}(?:\([A-Z0-9]\)){0,2}"
    certifications = r"99\.(?:B\.?6\(A\)|D\.?9)(?:\([A-Z0-9]\)){0,2}"
    forty_f_then = re.compile(r"EX-(?:(?!(?:23|31|32|97)(?:\.|$))\d{1,3}(\.\d{1,3})?[A-Z]?"
                              rf"|(?!{certifications}$){instruction})")
    dropped_then = re.compile(rf"EX-(?:(?:23|31|32|97)(\.\d{{1,3}})?[A-Z]?|{certifications})")
    fixtures = Path(__file__).parent / "fixtures"
    kinds = {k for page in fixtures.rglob("*-index*.htm*")
             for _, k, _, _ in _typed(_rows(page.read_bytes(), None))}
    assert {"EX-1.1", "EX-13.3", "EX-99.B3(D)", "EX-99.B6(A)(1)", "EX-99.D9", "EX-97"} <= kinds
    kinds |= {f"EX-{n}{d}{s}" for n, d, s in itertools.product(
        ("0", "1", "2", "12", "13", "23", "31", "32", "97", "98", "99", "100", "999", "1000"),
        ("", ".", ".1", ".01", ".10", ".100", ".1000", ".1.1"), ("", "A", "a", "AB"))}
    kinds |= {f"EX-{p}{letter}{dot}{n}{sub}{tail}"
              for p, letter, dot, n, sub, tail in itertools.product(
                  ("99.", "98.", "99", "99.."), ("A", "B", "D", "Z", "b", ""), ("", ".", ".."),
                  ("", "3", "6", "9", "10", "14", "61", "91", "100"),
                  ("", "(A)", "(B)", "(1)", "(a)", "(AA)", "(A)(1)", "(B)(2)", "(A)(1)(2)", "()",
                   "(A"),
                  ("", "1", "2", "10", "123", ".1", " 1", "A", "(1)", ")"))}
    assert len(kinds) > 60_000
    for kind in kinds:
        assert bool(FORTY_F.fullmatch(kind)) == bool(forty_f_then.fullmatch(kind)), kind
        assert not dropped_then.fullmatch(kind) or DROPPED.fullmatch(kind), kind


def test_a_covers_links_are_its_own_folders_html_files():
    """Elbit's stored cover (0001027664-26-000025, as hermes stores it) links its EX-1 by name."""
    from doc_fetcher.index import linked_files

    cover = (SIX_K / "elbit-6-K-cover.htm").read_bytes()
    assert linked_files(cover, "coveresltq320266k.htm") == ["esltq320266k.htm"]
    assert linked_files(cover, "esltq320266k.htm") == []  # never itself
    assert linked_files(b'<a href="https://www.sec.gov/x.htm">x</a><a href="../y.htm">y</a>'
                        b'<a href="z.pdf">z</a><a href="#top">t</a>', "d.htm") == []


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
