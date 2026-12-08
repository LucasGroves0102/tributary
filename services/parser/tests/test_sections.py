import gzip
import re
from pathlib import Path

import pytest

from filing_parser.sections import (
    _tree,
    _walk,
    exhibit_section,
    extract,
    find_sections,
    html_to_text,
    parse,
    parse_document,
)

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(form: str) -> bytes:
    return gzip.decompress((FIXTURES / f"nvda-{form}.htm.gz").read_bytes())


@pytest.fixture(scope="module")
def ten_k():
    return parse(fixture("10-K"), "10-K")


def test_10k_items_in_order(ten_k):
    keys = [s.key for s in ten_k]
    assert keys == ["1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A",
                    "9B", "9C", "10", "11", "12", "13", "14", "15", "16"]


def test_10k_body_not_table_of_contents(ten_k):
    risk = next(s for s in ten_k if s.key == "1A")
    assert risk.title == "Risk Factors"
    assert len(risk.text) > 100_000
    assert risk.part == "I"
    mdna = next(s for s in ten_k if s.key == "7")
    assert mdna.part == "II"
    assert "results of operations" in mdna.text[:500].lower()


def test_offsets_point_into_extracted_text(ten_k):
    text = html_to_text(fixture("10-K"))
    for s in ten_k:
        assert text[s.char_start:s.char_end].strip() == s.text


def test_10q_keys_include_part():
    keys = [s.key for s in parse(fixture("10-Q"), "10-Q")]
    assert keys == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-5", "II-6"]


def test_a_decimal_item_run_into_its_title_keeps_its_number():
    """Rule 2: "Item 7.01Regulation FD Disclosure" (no space) was keyed 7 in 589 production rows; a
    decimal item ends before anything but a digit. "Item 7.012" stays item 7, as before."""
    body = "Text. " * 20
    text = "\n".join(["Item 2.02Results of Operations and Financial Condition", body,
                      "Item 7.01Regulation FD Disclosure", body,
                      "ITEM 9.01FINANCIAL STATEMENTS AND EXHIBITS", body])
    sections = find_sections(text, "8-K")
    assert [(s.key, s.item, s.title) for s in sections] == [
        ("2.02", "2.02", "Results of Operations and Financial Condition"),
        ("7.01", "7.01", "Regulation FD Disclosure"),
        ("9.01", "9.01", "FINANCIAL STATEMENTS AND EXHIBITS"),
    ]
    assert [s.key for s in find_sections("\n".join(["Item 7.012 Other", body]), "8-K")] == ["7"]


def test_8k_decimal_items():
    sections = parse(fixture("8-K"), "8-K")
    assert [s.key for s in sections] == ["8.01", "9.01"]
    assert sections[0].title == "Other Events."


def items(name: str) -> bytes:
    return gzip.decompress((FIXTURES / "items" / f"{name}.htm.gz").read_bytes())


@pytest.mark.parametrize(("name", "keys", "title"), [
    # rule 16, stored 8-Ks that had no sections until version 10 (recorded from hermes 2026-12-03)
    ("rrbi-8-K-item-dot", ["2.02", "9.01"], "Results of Operations and Financial Condition."),
    ("cgem-8-K-no-space", ["2.02", "9.01"], "Results of Operations and Financial Condition"),
    ("vvv-8-K-items", ["5.02"], "Departure of Directors or Certain Officers; Election of"
                                " Directors; Appointment of Certain Officers; Compensatory"
                                " Arrangements of Certain Officers."),
    ("hwkn-8-K-bare", ["5.02"], "Departure of Directors or Certain Officers; Election of"
                                " Directors; Appointment of Certain Officers; Compensatory"
                                " Arrangements of Certain Officers."),
])
def test_8k_item_headings_written_otherwise(name, keys, title):
    """Red River's "Item. 2.02", Cullinan's "Item2.02", Valvoline's "Items 5.02", Hawkins' bare
    "5.02." with its title on the next line."""
    sections = parse(items(name), "8-K")
    assert [s.key for s in sections] == keys
    assert sections[0].title == title


@pytest.mark.parametrize("name", ["mur-8-K-table", "mpu-8-K-sentence"])
def test_a_bare_number_that_is_no_heading_stays_none(name):
    """Murphy Oil's release prints "9.01" above "8.02" in a table, Mega Matrix's 8-K wraps a
    sentence onto "1.05x as required by Section 6.15.3": neither is an item heading."""
    with pytest.raises(ValueError, match="no Part or Item headings"):
        parse(items(name), "8-K")


@pytest.mark.parametrize(("name", "keys"), [
    # rule 19 (recorded from hermes 2026-12-03): a sentence wrapped onto a line "Item 7.01, ..."
    ("esco-8-K-xref", ["2.02", "5.02", "7.01", "9.01"]),
    ("abvc-8-K-xref", ["1.01", "1.02", "2.03", "3.02", "5.07", "7.01", "9.01"]),
    # headings that stay: combined without a second "Item", a lower-case title, a comma first
    ("spgi-8-K-combined", ["2.02", "9.01"]),
    ("virt-8-K-lower-title", ["2.02", "8.01", "9.01"]),
    ("top-8-K-comma-title", ["3.02", "7.01", "9.01"]),
])
def test_an_8k_cross_reference_is_no_heading(name, keys):
    """ESCO's 8-K 0001104659-26-130152 wraps "... furnished pursuant to Item 2.02 and" / "Item
    7.01, including Exhibit 99.1, shall not be deemed ...": rule 3 read that line as a contents
    repeat, so the 8-K was one 7.01 section from it; ABVC's 0001213900-26-114729 kept 7.01 and
    9.01 only. S&P Global's "Item 2.02 and 7.01. Results", Virtu's "Item 2.02 results of
    operations" and TOP Financial's "Item 3.02, Unregistered Sales" are headings."""
    sections = parse(items(name), "8-K")
    assert [s.key for s in sections] == keys
    assert all(not s.text.startswith(("Item 7.01,", "Item 7.01 of")) for s in sections)


@pytest.mark.parametrize(("name", "keys"), [
    # rules 3 and 19 (recorded from hermes 2026-12-03): each 8-K's items as EDGAR lists them
    ("onct-8-K-see-item", ["1.01", "2.03", "3.02", "9.01"]),
    ("tmgi-8-K-repeat", ["1.01", "3.02", "3.03", "5.01", "5.02", "5.03", "9.01"]),
    ("kplt-8-K-label", ["1.01", "2.01", "2.03", "3.02", "5.01", "5.02", "8.01", "9.01"]),
    ("kvue-8-K-item-list", ["1.02", "2.01", "3.01", "3.03", "5.01", "5.02", "5.03", "8.01",
                            "9.01"]),
])
def test_an_8k_has_no_table_of_contents(name, keys):
    """Rule 3 took a repeated item for the end of a table of contents and left every item before
    it in no section. Oncotelic's 8-K 0001493152-26-035999 ("See" / "Item 1.01. The issuance of
    ...") kept 1.01 and 9.01; Transglobal's 0001683168-26-007705 lost 3.02, 3.03 and 5.01;
    Katapult's 0001104659-26-094116 ("Item 9.01(a) will be filed", rule 19's label) all but
    9.01; Kenvue's 0000950157-26-001147 (", Item 3.01, Item 5.01 and Item 5.03 of this Current
    Report", rule 19's list) 1.02, 3.01 and 3.03."""
    assert [s.key for s in parse(items(name), "8-K")] == keys


def test_an_8k_index_is_left_out_by_rule_5():
    """Peoples Bancorp's 8-K 0001654954-26-009034 has an INDEX ("Item 2.02 - Results of
    Operations and Financial Condition 3"): rule 5 keeps the body's headings, as rule 3 did."""
    sections = parse(items("pebk-8-K-index"), "8-K")
    assert [s.key for s in sections] == ["2.02", "9.01"]
    assert sections[0].text.startswith("Item 2.02. Results of Operations")


def test_rule_19_cases():
    body = "Text. " * 20
    def keys(*lines: str) -> list[str]:
        return [s.key for s in find_sections("\n".join(x for line in lines for x in (line, body)),
                                             "8-K")]
    assert keys("Item 2.02 Results of Operations", "Item 2.02 of this Current Report is",
                "Item 9.01 Financial Statements") == ["2.02", "9.01"]
    assert keys("Item 7.01, including Exhibit 99.1, shall not", "Item 8.01 Other Events") == [
        "8.01"]
    assert keys("Item 2.02 and Item 7.01 of this report", "Item 8.01 other events") == ["8.01"]
    assert keys("Item 5.05 amendment to the code", "Item 1A of our Annual Report") == ["5.05"]
    # none left: rule 16 reads the bare number
    assert keys("Item 1.01 above is incorporated", "2.03 Creation of a Direct Obligation") == [
        "2.03"]
    # a list of items, a label, a parenthesis
    assert keys("Item 2.01 Completion of Acquisition",
                "Item 2.01, Item 3.01, Item 5.01 and Item 5.03 of this Current Report",
                "Item 9.01(a) will be filed", "Item 7.01 (including Exhibit 99.1), shall not",
                "Item 9.01(d) Exhibits") == ["2.01", "9.01"]
    assert keys("Item 2.02 and Item 7.01. Results", "Item 8.01; 9.01 other events") == [
        "2.02", "8.01"]


def test_rule_16_only_without_an_item_heading():
    text = "\n".join(["Item 2.02 Results of Operations", "Revenue grew. " * 5,
                      "5.02 Departure of Directors", "A director left. " * 5])
    assert [s.key for s in find_sections(text, "8-K")] == ["2.02"]
    assert [s.key for s in find_sections(text.removeprefix("Item "), "8-K")] == ["2.02", "5.02"]
    assert [s.key for s in find_sections("2.02 Results\nRevenue.\n5.02x\nNo.", "8-K")] == [
        "2.02"]


def test_a_cross_reference_to_part_i_inside_part_ii_keeps_part_ii():
    """Stereotaxis' Q3 2026 10-Q (0001493152-26-052157): its Part II Item 1 ends "... included in"
    and the next line begins "Part I, Item 1 of this report". Until version 10 that line set Part I:
    Item 1's last sentence was in no section, Part II's risk factors read I-1A and took in items 2-4
    (I-2 to I-4 being Part I's), its items 5 and 6 read I-5 and I-6."""
    sections = parse(gzip.decompress((FIXTURES / "stxs-10-Q.htm.gz").read_bytes()), "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-3", "II-4", "II-5", "II-6"]
    legal = next(s for s in sections if s.key == "II-1")
    assert "Part I, Item 1 of this" in legal.text.replace("\n", " ")
    risk = next(s for s in sections if s.key == "II-1A")
    assert risk.text.startswith("ITEM\n1A. RISK FACTORS\nExcept\nas set forth")


def contents_fixture(name: str, form: str):
    return parse(gzip.decompress((FIXTURES / "contents" / f"{name}.htm.gz").read_bytes()), form)


def test_an_items_own_next_heading_is_no_repeat():
    """Avis's 10-K for 2025 (0000723612-26-000012): its contents name Parts and items without
    "Item", so the first key to repeat was "ITEM 15. EXHIBITS..." then "ITEM 15(A)(1)": rule 3
    took items 1-14 for the contents and only 15 and 16 were stored (every Avis 10-K since 2022).
    An item's own next heading is no repeat (version 10)."""
    sections = contents_fixture("car-10-K", "10-K")
    assert [s.key for s in sections] == [
        "1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B", "9C",
        "10", "11", "12", "13", "14", "15", "16"]
    business = next(s for s in sections if s.key == "1")
    assert business.text.startswith("ITEM 1. BUSINESS\nExcept as expressly indicated")
    assert len(business.text) == 42235


def test_an_item_repeated_after_another_still_ends_the_contents():
    text = "\n".join([
        "Item 1. Business", "Item 1A. Risk Factors", "Item 7. MD&A",   # contents
        "Item 1. Business", "We sell. " * 20,
        "Item 1A. Risk Factors", "Risky. " * 20,
        "Item 7. MD&A", "Item 7. Results of Operations", "Revenue grew. " * 20,
    ])
    assert [s.key for s in find_sections(text, "10-K")] == ["1", "1A", "7"]


def test_the_first_items_own_next_heading_starts_the_body_when_its_key_repeats_later():
    """Lifetime Brands' 10-K/A (0001193125-16-721708) heads "Item 15.", a page's "Item 15", its
    statements (after a line "Item 8 – Financial Statements and Supplementary Data."), then their
    schedule "Item 15(a)": with an item's own next heading no repeat, "Item 15(a)" was the first
    and Item 8's 99,892 characters were in no section. When the first two Item headings share
    their key and it repeats after another key's, the body starts at the second of the two, as in
    version 9; so for Caesars' 10-K/A (0001047469-16-016439: "Item 9A on Form 10-K that was
    previously omitted", "Item 9A.", "ITEM 15.", then a closing list "Item 9A." "ITEM 15.")."""
    sections = contents_fixture("lcut-10-KA", "10-K/A")
    assert [(s.key, s.char_start, s.char_end) for s in sections] == [
        ("8", 23259, 123151), ("15", 123151, 124646)]
    assert sections[0].text.startswith("Item 8 – Financial Statements and Supplementary Data.")
    sections = contents_fixture("czr-10-KA", "10-K/A")
    assert [(s.key, s.char_start, s.char_end) for s in sections] == [
        ("9A", 4516, 14300), ("15", 14300, 16209)]
    assert sections[0].text.startswith("Item 9A. Controls and Procedures.\nEvaluation")
    # an own next heading whose key doesn't repeat later is still no repeat: no contents
    text = "\n".join([
        "Item 9A. Controls and Procedures", "Effective. " * 20,
        "Item 9A. Controls and Procedures (continued)", "Still effective. " * 20,
        "Item 15. Exhibits", "Exhibit list. " * 20])
    assert [(s.key, s.char_start) for s in find_sections(text, "10-K/A")] == [("9A", 0),
                                                                             ("15", 640)]


def test_an_items_own_next_heading_after_another_parts_heading_is_a_repeat():
    """Cyanotech's 10-K/A (0001437749-18-012219) lists "Item 8." and "PART IV 15." over its
    body's "Item 8.": with no Item heading between them the body's was no repeat, the whole
    document was the body and Item 8 was its contents line (54 characters; 70,892 in version
    9). A Part heading between the two, not a cross-reference, naming another Part than the
    item's number does (8: Part II) makes the second a repeat."""
    sections = contents_fixture("cyan-10-KA", "10-K/A")
    assert [(s.key, s.char_start, s.char_end) for s in sections] == [
        ("8", 5467, 76359), ("15", 76367, 80367)]
    text = "\n".join([
        "Item 8. Financial Statements", "PART IV", "Item 15. Exhibits",  # contents
        "Item 8. Financial Statements", "Revenue. " * 20, "PART IV", "Item 15. Exhibits",
        "Exhibit list. " * 20])
    assert [(s.key, s.char_start) for s in find_sections(text, "10-K/A")] == [("8", 55),
                                                                             ("15", 273)]
    # a page header naming the item's own Part changes nothing (ResMed's "Part I")
    text = "\n".join([
        "Item 1. Business", "We sell. " * 20, "PART I", "Item 1. Business", "More. " * 20,
        "Item 7. MD&A", "We grew. " * 20])
    assert [(s.key, s.char_start, s.char_end) for s in find_sections(text, "10-K")] == [
        ("1", 0, 343), ("7", 343, 536)]


def test_a_10q_contents_before_any_part_heading_are_part_i():
    """Elanco's Q3 2026 10-Q (0001739104-26-000043): its contents list Part I's items before any
    Part heading. Rule 3 keyed them "?-1".."?-4" and the body's "I-1".."I-4", so the first repeat
    was Part II's Item 1 and Part I (statements and MD&A) was stored nowhere: 2,363 10-Qs without
    an invalid_key finding on hermes. A 10-Q's Part-less item is Part I in rule 3 as in rule 4."""
    sections = contents_fixture("elan-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-3", "II-4", "II-5", "II-6"]
    mdna = next(s for s in sections if s.key == "I-2")
    assert mdna.text.startswith("ITEM 2. MANAGEMENT\u2019S DISCUSSION AND ANALYSIS")
    assert (mdna.char_start, len(mdna.text)) == (61055, 32014)


def test_a_page_header_naming_the_items_part_ends_no_item():
    """ServiceNow's 10-K for 2025 (0001373715-26-000007): its body starts at "Item 1. Business",
    the Part I heading over 50 characters before it, and each page repeats "Part I" as a header.
    Rule 4 took the first for Part I's heading (no Part was current): Item 1 ended after 2,336
    characters and the 48,525 before Item 1A were in no section, no search and no peers (6-9 10-Ks
    a year since 2016; ResMed, Con Edison and Corebridge lost their Business every year). Donegal's
    10-Q (0001140361-26-042098) heads its statements "Item 1." then "PART I. FINANCIAL
    INFORMATION": I-1 was 28 characters. A Part heading equal to the Part the items before any
    Part heading imply is a page header (version 10)."""
    sections = contents_fixture("now-10-K", "10-K")
    assert [s.key for s in sections] == [
        "1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B", "9C",
        "10", "11", "12", "13", "14", "15", "16"]
    business, risks = sections[0], sections[1]
    assert (business.char_start, len(business.text), risks.char_start) == (7431, 50860, 58292)
    header = "2025 Annual Report 1\nTable of Contents\nPart I\nimplementing AI-enabled"
    assert header in business.text
    sections = contents_fixture("dgica-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-3", "II-4", "II-5", "II-6"]
    statements, mdna = sections[0], sections[1]
    assert (statements.char_start, len(statements.text), mdna.char_start) == (3605, 66845, 70451)
    assert statements.text.startswith("Item 1.\nFinancial Statements\nPART I. FINANCIAL")


def test_an_item_after_a_part_headings_numeral_is_read():
    """Expedia's 10-Q (0001324424-26-000062) heads every body item "Part I. Item 1. Consolidated
    Financial Statements": rule 2 read Part headings only, its contents' lines were the sections
    and 126,898 of its 130,851 characters were in no section (its 10-Ks and 10-Qs since 2024).
    Rule 21 reads the Item after the Part heading's numeral (version 10)."""
    sections = contents_fixture("expe-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-5", "II-6"]
    statements, mdna = sections[0], sections[1]
    assert (statements.char_start, len(statements.text), mdna.char_start, len(mdna.text)) == (
        3961, 66614, 70576, 54438)
    assert statements.text.startswith("Item 1. Consolidated Financial Statements\nEXPEDIA GROUP")
    text = "\n".join([
        "PART I - FINANCIAL INFORMATION", "Item 1. Financial Statements", "Item 2. MD&A",
        "PART II - OTHER INFORMATION", "Item 1A. Risk Factors",
        "PART I - ITEM 1. FINANCIAL STATEMENTS", "Revenue. " * 20,
        "Part I, Item 1A of our Annual Report describes risks. " * 3,  # a cross-reference
        "Part I. Item 2. Management's Discussion", "We grew. " * 20,
        "PART II - ITEM 1A. RISK FACTORS", "Risks. " * 20,
        "Part II. Item 1.01 Entry into an agreement", "More. " * 5,  # never an 8-K's number
    ])
    assert [(s.key, s.title) for s in find_sections(text, "10-Q")] == [
        ("I-1", "FINANCIAL STATEMENTS"), ("I-2", "Management's Discussion"),
        ("II-1A", "RISK FACTORS")]
    # with a table of contents found nothing changes: an amendment's note listing the items it
    # restates (0002013745-25-000019) would make a contents before the real one
    text = "\n".join([
        "Part I - Item 1. Financial Statements", "Part II - Item 6. Exhibits",  # the note
        "Item 1. Financial Statements", "Item 6. Exhibits",  # contents
        "Item 1. Financial Statements", "Revenue. " * 20, "Item 6. Exhibits", "Exhibit. " * 20])
    assert [(s.key, s.char_start) for s in find_sections(text, "10-Q/A")] == [
        ("I-1", 111), ("I-6", 321)]
    # nor without a capital: an index entry (Edison International's "Part II Item 5" then
    # "EXHIBITS"; Entergy's "Part II. Item 7. 1") or a page header (Entergy's "and 1B")
    text = "\n".join([
        "PART I - ITEM 1. FINANCIAL STATEMENTS", "Revenue. " * 20, "Part I Item 1A and 1B",
        "More revenue. " * 20, "Part II Item 5", "EXHIBITS", "Text. " * 20, "Part II. Item 7. 1",
        "Page. " * 20])
    sections = find_sections(text, "10-Q")
    assert [(s.key, s.char_start, s.char_end) for s in sections] == [("I-1", 9, 522)]
    assert "Part I Item 1A and 1B\nMore revenue." in sections[0].text


def test_rule_21s_items_are_read_by_rule_23():
    """AVITA Medical's 10-K/A (0001193125-21-076691) lists "Part II: Item 9.A – CONTROLS AND
    PROCEDURES" and "Part IV: Item 15 - EXHIBITS ...": rule 21 read the first as Item 9, so 15 was
    the first key to repeat and the body's Item 9A, 4,355 characters, was in no section. Rule 23
    reads rule 21's items too."""
    sections = contents_fixture("rcel-10-KA", "10-K/A")
    assert [(s.key, s.char_start, s.char_end) for s in sections] == [
        ("9A", 5421, 9776), ("15", 9784, 11203)]
    assert sections[0].text.startswith("Item 9A. CONTROLS AND PROCEDURES\nEvaluation")


def test_a_later_part_heading_still_ends_the_items_before_any_part():
    text = "\n".join([
        "Item 1. Business", "Item 7. MD&A",  # contents
        "Item 1. Business", "We sell. " * 20, "PART I", "More selling. " * 20,
        "PART II", "Item 7. MD&A", "Revenue grew. " * 20,
    ])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.part) for s in sections] == [("1", None), ("7", "II")]
    assert "More selling." in sections[0].text and "PART II" not in sections[0].text


def test_a_part_line_that_reads_as_a_sentence_is_no_heading():
    """Mosaic ImmunoEngineering's 10-Q (0001683168-26-004152) wraps a line of its MD&A at "Part
    II, Item 1A. Risk Factors for a discussion of certain risk factors applicable to our
    business": rule 4 kept it as Part II's heading, MD&A ended after 1,650 characters and Items 3
    and 4 read II-3 and II-4, which rule 5 kept over Part II's own. Rule 20 drops a Part line that
    reads as a sentence (version 10)."""
    sections = contents_fixture("cpmv-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-3", "II-4", "II-5", "II-6"]
    mdna = sections[1]
    assert (mdna.char_start, len(mdna.text)) == (46132, 16369)
    assert "Please see\nPart II, Item 1A. Risk Factors for a discussion" in mdna.text
    assert sections[2].text.startswith("Item 3.\nQuantitative and Qualitative Disclosures")
    text = "\n".join([
        "PART I, FINANCIAL INFORMATION", "Item 2. MD&A", "We grew. " * 20,
        "Part II of the SERENITY III study was designed to test the dose.",
        "part Ii other information", "Item 1. Legal Proceedings", "None. " * 20,
    ])
    assert [s.key for s in find_sections(text, "10-Q")] == ["I-2", "II-1"]
    assert "SERENITY" in find_sections(text, "10-Q")[0].text


def test_a_10k_statements_headed_item_1_stay_in_item_8():
    """Blue Line's 10-K (0001493152-25-014917) heads its statements, inside Item 8, "PART I" and
    "Item 1 Financial Statements" as a 10-Q would: rule 5 kept that heading, the longest, as Item
    1, and the Business text was in no section (356 stored 10-Ks). Rule 17 drops both headings."""
    sections = contents_fixture("blue-line-10-K", "10-K")
    assert [s.key for s in sections][:2] == ["1", "1A"]
    business = next(s for s in sections if s.key == "1")
    assert business.text.startswith("ITEM 1.\nBUSINESS\nCorporate\nHistory")
    statements = next(s for s in sections if s.key == "8")
    assert (statements.char_start, len(statements.text)) == (34169, 26227)
    dropped = "F-1\nPART\nI FINANCIAL INFORMATION\nItem\n1. Financial Statements\nBlue"
    assert dropped in statements.text


def test_a_10k_statements_after_part_iv_lose_their_part_i_heading_too():
    """Aditxt's 10-K for 2024 (0001213900-25-026256) heads its statements after Item 15 "PART I -
    FINANCIAL INFORMATION", the auditor's report, then "Item 1. Financial Statements": rule 17
    dropped the Item heading, the Part heading 3,288 characters before it ended Item 15, and the
    statements (235,959 characters) were in no section. After a Part IV heading rule 17 drops it
    too (version 9 kept the statements as Item 1, Business)."""
    sections = contents_fixture("adtx-10-K", "10-K")
    assert [s.key for s in sections][:2] == ["1", "1A"]
    assert sections[0].text.startswith("Item 1. Business.\nOverview and Mission")
    last = sections[-1]
    assert (last.key, last.char_start, last.char_end) == ("15", 303873, 585408)
    assert "F-1\nPART I - FINANCIAL INFORMATION\nREPORT OF" in last.text
    assert "F-2\nItem 1. Financial Statements\nADITXT, INC." in last.text
    for part, end in (("PART IV", 1338), ("PART III", 673)):  # only after Part IV
        text = "\n".join([
            "PART I", "Item 1. Business", "We sell. " * 40, part, "Item 15. Exhibits",
            "3.1 Charter. " * 20, "PART I - FINANCIAL INFORMATION",
            "Report of Independent Registered Public Accounting Firm. " * 5,
            "Item 1. Financial Statements", "Balance sheets. " * 20,
        ])
        found = [(s.key, s.char_end) for s in find_sections(text, "10-K")]
        assert found == [("1", 385), ("15", end)]


def test_item_headings_run_into_their_titles_are_read():
    """California Resources' Q3 2026 10-Q (0001609253-26-000147) sets "Item 1" and its title in
    adjacent spans: "Item 1Financial Statements", which rule 2's \\b after the number never reads.
    Rule 3 took Part II's contents for the body, and Part I was stored as nothing; its 10-Ks lost
    items 1, 7 and 8 the same way (since 2024). Rule 18a reads such a line as the item whose title
    it starts with."""
    sections = contents_fixture("crc-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-5", "II-6"]
    mdna = next(s for s in sections if s.key == "I-2")
    assert mdna.text.startswith("Item 2Management\u2019s Discussion and Analysis")
    assert (mdna.char_start, len(mdna.text)) == (89157, 55683)
    assert mdna.title.startswith("Management\u2019s Discussion and Analysis")


def test_combined_items_are_read_as_the_first():
    """Emerson's 10-Q (0000032604-22-000009) heads MD&A "Items 2 and 3." (Norfolk Southern's,
    Silver Bull's 10-Ks "Items 1 and 2. Business and Properties"): rule 2 reads only "Item", so
    MD&A ran on inside the statements' I-1 and the 10-Q had no I-2. Rule 18b reads it as Item 2."""
    sections = contents_fixture("emr-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-4", "II-2", "II-6"]
    mdna = next(s for s in sections if s.key == "I-2")
    assert mdna.text.startswith("Items 2 and 3.\nManagement's Discussion and Analysis")
    assert (mdna.char_start, len(mdna.text)) == (28692, 20711)
    assert len(next(s for s in sections if s.key == "I-1").text) == 25711


@pytest.mark.parametrize("line, key", [
    ("ITEM 9ACONTROLS AND PROCEDURES", "9A"), ("ITEM 1BUSINESS", "1"), ("ITEM 1BUSINESS. ", "1"),
    ("ITEM 6RESERVED", "6"), ("ITEM 6[RESERVED]", "6"), ("ITEM 10DIRECTORS, EXECUTIVE", "10"),
    ("ITEM 1ARISK FACTORS", "1A"), ("Items 1 and 2. Business and Properties", "1"),
    ("ITEMS 1 & 2", "1"), ("Items 1, 2 Business", "1"), ("ITEM 7QUARTERLY RESULTS", None),
    ("ITEM 7XRISK", None), ("Items 10, 11, 12, 13 and 14 of Part III", None),
    ("Item 1Ax", None), ("ITEM 4\u212aMINE", None), ("ITEM 123BUSINESS", None),
    ("Items 1. and 2. Business and Properties", "1"), ("Items 1:& 2 Business", "1"),
    ("Items 1.and 2 Business", "1"), ("Items 7.01 and 9.01 Business", None),
])
def test_rule_18_lines(line, key):
    title = "BUSINESS AND PROPERTIES" if line == "ITEMS 1 & 2" else ""
    text = "\n".join(["Item 3. Legal Proceedings", "None. " * 20, line, title, "Text. " * 20,
                     "Item 15. Exhibits", "Exhibit list. " * 20])
    keys = [s.key for s in find_sections(text, "10-K")]
    assert keys == ["3", *([key] if key else []), "15"]


def test_rule_18_leaves_rule_2s_lines_and_other_forms_alone():
    text = "\n".join(["Item 1A Risk Factors", "Risky. " * 20, "Item 7. MD&A", "Sales. " * 20])
    assert [s.key for s in find_sections(text, "10-K")] == ["1A", "7"]  # once, not twice
    eight_k = "\n".join(["Item 2.02 Results", "Results. " * 20, "Item 9Financial Statements",
                         "Exhibits. " * 20])
    assert [s.key for s in find_sections(eight_k, "8-K")] == ["2.02"]


def test_combined_items_with_a_period_after_the_first_number():
    """Freeport-McMoRan's 10-K for 2025 (0000831259-26-000012) heads "Items 1. and 2. Business and
    Properties" and "Items 7. and 7A. Management's Discussion ...": rule 18b wanted the second
    number right after the first, so Business was in no section and MD&A ran on inside Item 6's
    "Reserved." (28 of 331 recorded 10-Ks of such filers). Rule 18b allows "." or ":" after the
    first number (version 10)."""
    sections = contents_fixture("fcx-10-K", "10-K")
    assert [s.key for s in sections] == [
        "1", "1A", "1B", "1C", "3", "4", "5", "6", "7", "8", "9", "9A", "9B", "9C", "10", "11",
        "12", "13", "14", "15", "16"]
    business, mdna = sections[0], sections[8]
    assert business.text.startswith("Items 1. and 2. Business and Properties.\n")
    assert mdna.text.startswith("Items 7. and 7A. Management\u2019s Discussion and Analysis")
    assert (business.char_start, len(business.text), mdna.char_start, len(mdna.text)) == (
        5477, 165116, 332215, 149513)
    assert len(sections[7].text) == 38  # Item 6, "Reserved."


def test_lettered_items_and_8k_numbers_on_ices_10k():
    """ICE's 10-K for 2025 (0001571949-26-000004) heads "ITEM 1(A). RISK FACTORS", "ITEM 1 (B).",
    "ITEM 7 (A).", "ITEM 9 (B)." and reports "Item 5.02." inside Item 9B. Read as items 1, 7 and
    9, the lettered headings were each a new heading of the item before, and "5.02" ended the
    9B-9B pair rule 3 lets pass in a 10-K: 9B was the first key to repeat, and items 1-9B were in
    no section (8 sections, 56,143 of 596,436 characters). Rule 22 drops 8-K item numbers outside
    8-Ks; rule 23 reads the lettered items (version 10)."""
    sections = contents_fixture("ice-10-K", "10-K")
    assert [s.key for s in sections] == [
        "1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B", "9C",
        "10", "11", "12", "13", "14", "15", "16"]
    business, risks = sections[0], sections[1]
    assert (business.char_start, len(business.text)) == (14532, 67135)
    assert risks.text.startswith("ITEM 1(A). RISK FACTORS\n") and risks.title == "RISK FACTORS"
    assert (risks.char_start, len(risks.text)) == (81668, 122439)
    other = next(s for s in sections if s.key == "9B")
    assert other.text.startswith("ITEM 9 (B). OTHER INFORMATION") and "Item 5.02" in other.text


def test_lettered_items_and_running_headers_on_halliburtons_10k():
    """Halliburton's 10-K for 2025 (0000045012-26-000015) heads "Item 1(a). Risk Factors." and
    sets "Item 1 | Business" and "Item 1(a) | Risk Factors" atop its pages. Read as Item 1, each was
    a new heading of it: rule 5 kept Item 1 from the risk factors' first page (37,932), so Business
    was cut and the 10-K had no 1A, 1B, 1C, 7A, 9A, 9B or 9C. Rules 23 and 4 (version 10)."""
    sections = contents_fixture("hal-10-K", "10-K")
    assert [s.key for s in sections] == [
        "1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B", "9C",
        "10", "11", "12", "13", "14", "15", "16"]
    business, risks = sections[0], sections[1]
    assert (business.char_start, len(business.text)) == (5920, 28565)
    assert business.text.startswith("Item 1. Business.\n") and "Item 1 | Business" in business.text
    assert risks.text.startswith("Item 1(a). Risk Factors.") and risks.title == "Risk Factors."
    assert next(s for s in sections if s.key == "12").title.startswith("(a). Security Ownership")


def test_running_page_headers_on_aigs_10q_and_deltas_10k():
    """AIG's Q3 2025 10-Q (0000005272-25-000160) heads "Item 1. | Financial Statements" and sets
    "ITEM 1 | Notes to Condensed Consolidated Financial Statements ..." atop 45 pages; Delta's 10-K
    for 2025 (0000027904-26-000013) sets "Item 7. MD&A - Results of Operations" and the like atop
    MD&A's pages under "Item 7. MD&A". Each was a new heading of its item: rule 5 kept the item
    from a page deep inside it (AIG's statements from 41,763, MD&A from 304,472; Delta's MD&A from
    170,593, the 34,870 characters before stored as Item 6). Rule 4 skips them (version 10)."""
    sections = contents_fixture("aig-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-5", "II-6"]
    statements, mdna = sections[0], sections[1]
    assert (statements.char_start, len(statements.text), mdna.char_start, len(mdna.text)) == (
        4375, 182388, 186764, 150829)
    assert statements.text.startswith("Item 1. | Financial Statements\n")
    assert mdna.text.startswith("ITEM 2 | Management\u2019s Discussion and Analysis")
    sections = contents_fixture("dal-10-K", "10-K")
    assert len(sections) == 23
    reserved, mdna = sections[8], sections[9]
    assert (reserved.key, len(reserved.text), mdna.key, mdna.char_start, len(mdna.text)) == (
        "6", 73, "7", 135796, 61695)
    assert mdna.text.startswith("ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS")
    assert "\nItem 7. MD&A - Critical Accounting Estimates\n" in mdna.text


@pytest.mark.parametrize("first, header, skipped", [
    # a: under a heading whose same-line title starts with "|" or "/", any not titled as the item
    ("Item 7 | Management's Discussion and Analysis", "Item 7 | Executive Summary", True),
    ("ITEM 7 / MANAGEMENT'S DISCUSSION", "Item 7 / Results", True),
    ("Item 7 | Management's Discussion and Analysis", "Item 7. Management's Discussion", False),
    # b: "|" or "/" first under a heading titled as the item
    ("Item 7. Management's Discussion and Analysis", "Item 7 | Executive Summary", True),
    ("Item 7. Overview", "Item 7 | Executive Summary", False),
    # c: a kept same-line title, then " (", " - ", " – ", " — " and more, or a page number
    ("Item 7. MD&A", "Item 7. MD&A - Results of Operations", True),
    ("Item 7. MD&A", "ITEM 7. MD&A (Continued)", True),
    ("Item 7. MD&A", "Item 7. MD&A \u2013 Liquidity", True),
    ("Item 7. MD&A", "Item 7. MD&A \u2014 Liquidity", True),
    ("Item 7. MD&A", "Item 7. MD&A 34", True),
    ("Item 7. MD&A", "Item 7. MD&A -", False),
    ("Item 7. MD&A", "Item 7. MD&A 34a", False),
    ("Item 7. MD&A", "Item 7. MD&A-Results", False),
    ("Item 7. MD&A", "Item 7. MD&Accounting", False),
    ("Item 7. MD&A", "Item 7. MD&A \uff13\uff14", False),  # page numbers are ASCII digits
    ("Item 7. Management's Discussion", "Item 7. MD&A - Results", False),
])
def test_rule_4_running_page_headers(first, header, skipped):
    text = "\n".join(["Item 1. Business", "We sell. " * 20, first, "Sales grew. " * 20, header,
                     "Costs fell. " * 40, "Item 8. Financial Statements", "Numbers. " * 20])
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert mdna.char_start == text.index(first if skipped else header)
    # 10-Ks and 10-Qs only: rule 5 still picks the longer span elsewhere
    twenty_f = text.replace("Item 8. Financial Statements", "Item 18. Financial Statements")
    mdna = next(s for s in find_sections(twenty_f, "20-F") if s.key == "7")
    assert mdna.char_start == text.index(header)


def test_rule_4_running_headers_keep_a_line_leading_cross_reference_apart():
    """The first same-key heading a cross-reference: the item's own heading still wins rule 5,
    and the headers under it are skipped."""
    text = "\n".join([
        "Item 1. Business", "We sell. " * 20, "Item 7 of this report discusses our results.",
        "More business. " * 30, "Item 7. MD&A", "Sales grew. " * 20, "Item 7. MD&A - Results",
        "Costs fell. " * 40, "Item 8. Financial Statements", "Numbers. " * 20])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.char_start) for s in sections] == [
        ("1", 0), ("7", text.index("Item 7. MD&A")), ("8", text.index("Item 8."))]
    assert "Item 7. MD&A - Results" in sections[1].text


def test_rule_4_running_header_tests_stop_at_a_kept_part_heading():
    """AIG's page header of Item 15, "Part IV", then Item 15's own heading: after a kept Part
    heading rule 4's running header tests don't apply, and rule 5 picks."""
    text = "\n".join([
        "PART III", "Item 14. Principal Accountant Fees and Services", "Fees. " * 20,
        "ITEM 15 | Exhibits,", "Financial Statement Schedules | AIG", "Part IV",
        "ITEM 15 | Exhibits, Financial Statement Schedules", "Exhibits. " * 40])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.char_start) for s in sections] == [
        ("14", text.index("Item 14.")), ("15", text.index("ITEM 15 | Exhibits, Financial"))]
    assert sections[0].char_end == text.index("Part IV")
    no_part = text.replace("Part IV\n", "")  # test a skips the second heading
    sections = find_sections(no_part, "10-K")
    assert (sections[1].char_start, sections[1].char_end) == (
        no_part.index("ITEM 15 | Exhibits,"), len(no_part))


def test_rule_4_after_a_part_heading_on_aigs_10ka():
    """AIG's 2016 10-K/A (0001193125-17-143255) sets "ITEM 15 | Exhibits," / "Financial Statement
    Schedules | AIG" atop the page, then "Part IV" and "ITEM 15 | Exhibits, Financial". Under rule
    4's test a (a title starting "|" is not titled) the second was skipped: Item 15 was the
    55-character page header and 20,007 characters, its text, signatures and exhibit index, were
    in no section (AIG's FY2017 10-K lost its Item 5 so). Not after a kept Part heading
    (version 10)."""
    sections = contents_fixture("aig-10-KA", "10-K/A")
    assert [(s.key, s.char_start) for s in sections] == [
        ("10", 5781), ("11", 40888), ("12", 197577), ("13", 207060), ("14", 214071),
        ("15", 217784)]
    fees, exhibits = sections[4], sections[5]
    assert fees.char_end == 217776 and fees.text.endswith("Financial Statement Schedules | AIG")
    assert (exhibits.char_end, len(exhibits.text)) == (237783, 19999)
    assert exhibits.text.startswith("ITEM 15 | Exhibits, Financial\nStatement Schedules\n")
    assert exhibits.title == "Exhibits, Financial Statement Schedules"


@pytest.mark.parametrize("line, key", [
    ("ITEM 1 (A). RISK FACTORS", "1A"), ("Item 1(a) | Risk Factors", "1A"),
    ("Item 1.A. Risk Factors", "1A"), ("Item 1.a Risk Factors", "1A"),
    ("Item 7(a). Quantitative and Qualitative Disclosures About Market Risk", "7A"),
    ("Item 9 (B). OTHER INFORMATION", "9B"), ("Item 9(c): Disclosure Regarding Foreign", "9C"),
    ("Item 4.A. Executive Officers of the Registrant", "4A"),
    ("Item 4(a) Information about our Executive Officers", "4A"),
    # not lettered: another title (Regulation S-K 101(b), a BDC's 1(c)), no mark, a mark run into
    # its title, two spaces, a letter outside ASCII, an item without letters
    ("Item 1(b) Financial Information About Operating Segments", "1"),
    ("Item 1(c). Description of Business", "1"), ("Item 4(a) Submission of Matters", "4"),
    ("Item 1.Business", "1"), ("Item 1(a)Risk Factors", "1"), ("Item 1  (a) Risk Factors", "1"),
    ("Item 7(\u0130) Market Risk", "7"), ("Item 12(a). Security Ownership", "12"),
    ("Item 2(a). Properties", "2"),
])
def test_rule_23_lines(line, key):
    text = "\n".join(["Item 3. Legal Proceedings", "None. " * 20, line, "Text. " * 20,
                     "Item 15. Exhibits", "Exhibit list. " * 20])
    assert [s.key for s in find_sections(text, "10-K")] == ["3", key, "15"]


def test_rule_23_in_a_10q_and_rule_22():
    text = "\n".join(["PART II", "Item 1. Legal Proceedings", "None. " * 20,
                     "Item 1(a). Risk Factors", "Risks. " * 20, "Item 2(a). Unregistered Sales",
                     "Sales. " * 20, "Item 6. Exhibits", "Exhibit list. " * 20])
    assert [s.key for s in find_sections(text, "10-Q")] == ["II-1", "II-1A", "II-2", "II-6"]
    # rule 22: an 8-K's item number inside a 10-K's item stays in its text
    text = "\n".join(["Item 9A. Controls and Procedures", "Controls. " * 20,
                     "Item 9B. Other Information", "Other. " * 10,
                     "Item 5.02. Departure of Directors", "Our CFO resigned. " * 10,
                     "Item 10. Directors", "Board. " * 20])
    sections = find_sections(text, "10-K")
    assert [s.key for s in sections] == ["9A", "9B", "10"]
    assert "Item 5.02. Departure" in sections[1].text
    # a 10-K/A that is an 8-K's report keeps its numbers
    amendment = "\n".join(["Item 9.01 Financial Statements and Exhibits", "Exhibits. " * 20])
    assert [s.key for s in find_sections(amendment, "10-K/A")] == ["9.01"]
    assert [s.key for s in find_sections(text, "8-K")] == ["9A", "9B", "5.02", "10"]


def test_rule_22_headings_still_end_an_untitled_headings_span_on_next_groups_10k():
    """Next Group Holdings' (then Pleasant Kids') 10-K for fiscal 2015 (0001469709-16-000697)
    heads "ITEM 2. BUSINESS DESCRIPTION" then "Item 2.01. Business Description" inside Item 1.
    With rule 22 alone the 2.01 line ended nothing, so that misnumbered Item 2 ran to Item 1A
    (2,251 characters), beat "ITEM 2. PROPERTIES." (232) in rule 5, and Properties went into
    Item 1B. A heading rule 22 drops still ends the span of one not titled as its item (rule 5,
    version 10)."""
    sections = contents_fixture("nxgh-10-K", "10-K")
    assert [s.key for s in sections] == [
        "1", "1A", "1B", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B", "10", "11",
        "12", "13", "14", "15"]
    business, unresolved, properties = sections[0], sections[2], sections[3]
    assert (business.char_start, business.char_end) == (6050, 21011)
    assert "\nITEM 2. BUSINESS DESCRIPTION\nItem 2.01. Business Description\n" in business.text
    assert (unresolved.char_end, len(unresolved.text)) == (59752, 41)
    assert (properties.char_start, properties.char_end) == (59752, 59985)
    assert properties.text.startswith("ITEM 2. PROPERTIES.\n") and properties.title == "PROPERTIES."


def test_rule_22_headings_end_an_exhibit_index_headings_span():
    """Iron Mountain's 10-Ks (0001020569-16-000013, -17-000010, -19-000018) head their exhibit
    index's columns "Exhibit" / "Item" over "2.1" (rule 2: Item 2, titled "1") and again over
    "4.10" a page on: ended there, that heading loses rule 5 to "Item 2. Properties."; run on to
    the text's end it won. Rule 5 cuts only in 10-Ks and 10-Qs."""
    text = "\n".join([
        "Item 1B. Unresolved Staff Comments", "Item 2. Properties", "Item 3. Legal Proceedings",
        "Item 15. Exhibits", "Item 1B. Unresolved Staff Comments.", "None.",
        "Item 2. Properties.", "We lease offices. " * 20, "Item 3. Legal Proceedings.",
        "None. " * 10, "Item 15. Exhibits and Financial Statements.", "Statements. " * 10,
        "INDEX TO EXHIBITS", "Exhibit", "Item", "2.1", "Scheme Implementation Deed. " * 5,
        "Exhibit", "Item", "4.10", "Senior Indenture. " * 40])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.char_start) for s in sections] == [
        ("1B", text.index("Item 1B. Unresolved Staff Comments.")),
        ("2", text.index("Item 2. Properties.")), ("3", text.index("Item 3. Legal Proceedings.")),
        ("15", text.index("Item 15. Exhibits and"))]
    assert sections[3].char_end == len(text) and "\nItem\n4.10\n" in sections[3].text
    twenty_f = next(s for s in find_sections(text, "20-F") if s.key == "2")
    assert twenty_f.char_start == text.index("Item\n2.1")


def test_rule_22_headings_leave_a_titled_headings_span_alone():
    """RBI's "Item 9B. Other Information" reports "Item 5.02." at once: titled as 9B, its span
    still runs to Item 10 and beats the cross-reference's ("Item 9B of this report")."""
    text = "\n".join([
        "Item 9A. Controls and Procedures", "Controls. " * 20,
        "Item 9B of this report describes our director's departure.", "Controls. " * 30,
        "Item 9B. Other Information", "Item 5.02. Departure of Directors",
        "Our director resigned. " * 30, "Item 10. Directors", "Board. " * 20])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.char_start) for s in sections] == [
        ("9A", 0), ("9B", text.index("Item 9B. Other")), ("10", text.index("Item 10."))]
    assert "Item 5.02. Departure" in sections[1].text and "Item 9B of" in sections[0].text


@pytest.mark.parametrize("title, statements", [
    ("Financial Statements.", True), ("FINANCIAL STATEMENTS (CONT\u2019D)", True),
    ("Consolidated Financial Statements", True), ("- condensed consolidated financial statements",
                                                  True),
    ("Interim Condensed Financial Statements", True), ("Business", False),
    ("Financial Statement Schedules", False), ("Notes to Financial Statements", False),
    ("Consolidated  Financial Statements", False), ("Financial statements\u0130", True),
])
def test_rule_17_titles(title, statements):
    text = "\n".join(["Item 1. Business", "We sell. " * 20, "Item 8. Financial Statements",
                     "See below. " * 20, f"Item 1 {title}", "Balance sheet. " * 40])
    keys = [s.key for s in find_sections(text, "10-K")]
    # dropped, or a repeat of item 1 that ends rule 3's contents
    assert keys == (["1", "8"] if statements else ["1"])


def test_rule_17_drops_a_part_i_heading_only_within_50_characters():
    near = ["PART I", "Item 1 Financial Statements"]
    far = ["PART I", "Balance sheets of the company and its subsidiaries follow.",
           "Item 1 Financial Statements"]
    for lines, keys in ((near, ["1", "8"]), (far, ["1", "8"])):
        text = "\n".join(["PART I", "Item 1. Business", "We sell. " * 20, "PART II",
                         "Item 8. Financial Statements", "See below. " * 20, *lines,
                         "Balance sheet. " * 40])
        sections = find_sections(text, "10-K")
        assert [s.key for s in sections] == keys
        statements = next(s for s in sections if s.key == "8")
        # a Part I heading more than 50 characters before the dropped Item 1 stays, and ends Item 8
        assert ("Balance sheet." in statements.text) is (lines is near)
    # only in a 10-K: a 10-Q's Item 1 is its statements
    text = "\n".join(["PART I", "Item 1 Financial Statements", "Balance sheet. " * 40])
    assert [s.key for s in find_sections(text, "10-Q")] == ["I-1"]


def test_a_backward_part_heading_that_is_no_cross_reference_still_counts():
    text = "\n".join([
        "PART I", "Item 2. MD&A", "Revenue grew. " * 20,
        "PART II", "Item 1A. Risk Factors", "Risky. " * 20,
        "Part I, Item 1A of our Annual Report lists them.",   # a cross-reference: skipped
        "Item 6. Exhibits", "31.1 Certification",
        "PART I", "Item 4. Controls", "Effective. " * 20,      # a Part heading: kept
    ])
    assert [s.key for s in find_sections(text, "10-Q")] == ["I-2", "II-1A", "II-6", "I-4"]


def test_hidden_inline_xbrl_header_is_dropped():
    raw = (b"<html><body><div style='display: none'><ix:header>Item 1. Hidden</ix:header></div>"
           b"<p>Visible</p></body></html>")
    assert html_to_text(raw) == "Visible"


def test_cross_reference_does_not_steal_section():
    text = "\n".join([
        "Item 1. Business", "Item 7. MD&A",  # table of contents
        "Item 1. Business", "We make chips. " * 20,
        "Item 7 of this report discusses results.",  # line-leading cross-reference
        "More business text. " * 5,
        "Item 7. MD&A", "Revenue grew. " * 50,
    ])
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert mdna.text.startswith("Item 7. MD&A\nRevenue grew.")


def test_title_on_next_line():
    text = "Item 1A.\nRisk Factors\n" + "Risky. " * 10
    assert find_sections(text, "10-K")[0].title == "Risk Factors"


def test_running_page_headers_are_ignored():
    page = "PART II\nItem 7\n"
    text = "\n".join([
        "PART I", "Item 1. Business", "PART II", "Item 7. MD&A",          # table of contents
        "PART I", "Item 1. Business", "We make chips. " * 20,
        "PART II", "Item 7. MD&A", "Page one. " * 30,
        page + "Page two. " * 30,
        page + "Page three. " * 30,
    ])
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert "Page one." in mdna.text and "Page three." in mdna.text


def test_10q_body_without_part_one_heading():
    text = "\n".join([
        "Part I", "Item 1.", "Item 2.", "Part II", "Item 1A.", "Item 2.",  # table of contents
        "Item 2. Management's Discussion", "Revenue grew. " * 30,           # body: no "Part I"
        "PART II", "Item 1A. Risk Factors", "Risky. " * 30,
    ])
    keys = [s.key for s in find_sections(text, "10-Q")]
    assert keys == ["I-2", "II-1A"]


def _mdna_10k(*body_lines: str) -> str:
    head = ["Part II", "Item 7. Management’s Discussion and Analysis of Financial Condition",
            "Item 8. Financial Statements"]
    body = ["Part II",
            "Item 7. Management’s Discussion and Analysis of Financial Condition",
            "Reference is made to Management’s discussion and analysis in the Financial Section.",
            "Item 8. Financial Statements", "See the Financial Section.",
            "FINANCIAL SECTION", "Management’s discussion and analysis", *body_lines]
    return "\n".join(head + body)


def test_mdna_incorporated_by_reference_is_found():
    text = _mdna_10k(
        "Management’s report on internal control over financial reporting",  # contents
        "Management’s discussion and analysis", "Revenue grew on strong demand.",
        "Management’s discussion and analysis", "Liquidity remained strong.",
        "Report of Independent Registered Public Accounting Firm", "We have audited ...")
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert mdna.text.startswith("Management’s discussion and analysis\nRevenue grew")
    assert mdna.text.endswith("Liquidity remained strong.")
    assert text[mdna.char_start:mdna.char_end].strip() == mdna.text
    assert mdna.title.startswith("Management’s Discussion")


def test_mdna_needs_a_run_of_headings():
    text = _mdna_10k("Revenue grew.",
                     "Report of Independent Registered Public Accounting Firm", "We audited.")
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert mdna.text.startswith("Item 7.")  # one MD&A line is not enough: Item 7 unchanged


def _mdna_contents_10k(*body_lines: str) -> str:
    """A 10-K whose contents list Item 7's title on its own line (Deere's shape), Item 7 a
    reference to the MD&A that follows Item 8."""
    return "\n".join([
        "PART I", "Item 1. Business 3", "PART II", "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 30", "PART I", "Item 1. Business", "We make chips. " * 30,
        "PART II", "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations",
        "See the information under the caption “Management’s Discussion and Analysis.”",
        "Item 8. Financial Statements", "See the Financial Section.", *body_lines])


def test_rule_7_reads_no_mdna_line_of_the_contents():
    """Version 11 counted the contents' line among the MD&A lines: with Item 7's own title line
    it made a stretch of two, and Item 7 started in the contents and ran over Item 1 (Deere's
    shape)."""
    text = _mdna_contents_10k("Revenue grew. " * 30)
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert mdna.text.startswith("Item 7.\nManagement’s Discussion")  # one line: Item 7 its own
    assert mdna.char_end == text.index("Item 8. Financial Statements\nSee")
    # Item 7's own lines still count (Citigroup's MD&A starts at its own Item 7 title line): with
    # the body's MD&A lines they make the stretch, which starts at Item 7's title, not the contents
    text = _mdna_contents_10k("Management’s discussion and analysis", "Revenue grew. " * 100,
                              "Management’s discussion and analysis", "Liquidity. " * 100,
                              "Report of Independent Registered Public Accounting Firm",
                              "We audited.")
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    title = "Management’s Discussion and Analysis of Financial Condition and Results of Operations"
    assert mdna.char_start == text.index(title + "\nSee")
    assert mdna.text.endswith("Liquidity.")


def test_rule_7_a_contents_line_counts_where_the_body_has_one():
    """A 10-K incorporating its annual report's MD&A (0000950170-25-014412's shape): the contents'
    MD&A line and the annual report's make the stretch; Item 7 starts at the annual report's, the
    first outside the contents, Item 7 stopped by its titled reference "Item 7A" (a draft of
    version 12 counted only the one and left Item 7 its reference; version 11 started it at the
    contents)."""
    text = "\n".join([
        "PART I", "Item 1. Business 3", "PART II", "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 30", "PART I", "Item 1. Business", "We make chips. " * 30,
        "PART II", "Item 7. Management’s Discussion and Analysis of Financial Condition and"
        " Results of Operations", "The information under “Management’s Discussion and"
        " Analysis” in our Annual Report is incorporated by reference.",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk", "See page 40.",
        "Item 8. Financial Statements", "See the Annual Report.", "ANNUAL REPORT",
        "MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS",
        "Revenue grew. " * 150, "Report of Independent Registered Public Accounting Firm",
        "We audited."])
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert (mdna.char_start, mdna.char_end) == (
        text.index("MANAGEMENT’S DISCUSSION AND ANALYSIS OF"),
        text.index("Report of Independent"))


def test_rule_7_without_contents_reads_every_mdna_line():
    """Intel's 10-K lists its own sections, no Item, before its MD&A and a cross-reference index at
    its end: rule 3 reads no contents, and every MD&A line counts (as in version 11)."""
    text = "\n".join([
        "Contents", "Management’s Discussion and Analysis", "Results 14",
        "Management’s Discussion and Analysis", "Revenue grew. " * 30,
        "Report of Independent Registered Public Accounting Firm", "We audited.",
        "PART II", "Item 7. Management’s Discussion and Analysis", "Pages 13-27",
        "Item 8. Financial Statements", "Pages 60-90"])
    mdna = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert mdna.char_start == 0 + len("Contents\n")


def test_rule_7_deere_item_7_is_its_own():
    """Deere's FY2025 10-K (0001104659-25-122321; trimmed, its words masked): its contents set
    "ITEM 7." over "MANAGEMENT’S DISCUSSION AND ANALYSIS ...", its Item 7 refers to the MD&A that
    follows Item 16. Version 11 started Item 7 at the contents' line (3,406 here) and ran it over
    Items 1-6; version 12 leaves Item 7 its own heading and reference."""
    sections = contents_fixture("de-10-K", "10-K")
    assert [s.key for s in sections] == TEN_K_KEYS
    by = {s.key: s for s in sections}
    assert (by["7"].char_start, by["7"].char_end) == (54487, 54660)
    assert by["7"].text.startswith("ITEM 7.\nMANAGEMENT’S DISCUSSION AND ANALYSIS")
    assert [by[k].char_start for k in ("1", "6", "7A")] == [4338, 54468, 54660]


def _mdna_7a_10k(seven: str, seven_a: list[str]) -> str:
    """A 10-K whose contents set Item 7's title on its own line, Item 7 `seven` and the lines of
    `seven_a` after it, then Item 8, titled and a reference."""
    return "\n".join([
        "PART I", "Item 1. Business 3", "PART II", "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 50", "PART I", "Item 1. Business", "We make power. " * 30,
        "PART II", seven, *seven_a, "Item 8. Financial Statements and Supplementary Data",
        "See page F-1.", "Balance sheet. " * 30])


def test_rule_7_an_item_7_whose_mdna_follows_it_runs_to_a_stop():
    """Southern Company's FY2019 10-K (0000092122-20-000017's shape): Item 7's own title line is
    the only MD&A line outside the contents, and its MD&A follows under "Item 7A", whose text
    mentions the MD&A and runs long: no stop. Item 7 runs from its start to Item 8, the first
    stop (titled, a reference). A draft of version 12 left Item 7 its own 144 characters; AmBase's
    MD&A, after "Item 8 – Note 7 to the Company's consolidated financial statements.", alike."""
    text = _mdna_7a_10k("Item 7.\nManagement’s Discussion and Analysis of Financial Condition and"
                        " Results of Operations\nThe registrant’s discussion and analysis follows.",
                        ["Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
                         "See Management’s Discussion and Analysis – Market Price Risk herein.",
                         "Revenue grew. " * 200])
    by = {s.key: s for s in find_sections(text, "10-K")}
    assert (by["7"].char_start, by["7"].char_end) == (
        text.index("Item 7.\nManagement’s Discussion and Analysis of Financial Condition and"
                   " Results of Operations\nThe"), text.index("Item 8. Financial Statements and"))
    assert by["7A"].char_start == text.index("Item 7A. Quantitative and Qualitative Disclosures"
                                             " About Market Risk\nSee")
    # the section after Item 7 a stop (a reference titled for its item): its MD&A is elsewhere
    text = _mdna_7a_10k("Item 7.\nManagement’s Discussion and Analysis of Financial Condition and"
                        " Results of Operations\nThe registrant’s discussion and analysis follows.",
                        ["Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
                         "Not applicable."])
    seven = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert seven.char_end == text.index("Item 7A. Quantitative and Qualitative Disclosures About"
                                        " Market Risk\nNot")


def test_rule_7_an_mdna_after_a_section_no_stop_keeps_item_7s_start():
    """Lifetime Brands' 10-Ks (0001193125-17-085508's shape): Item 7 refers to the MD&A, which
    goes on under 'Item 7A “Quantitative and Qualitative Disclosures Regarding Market Risk.” The
    Company undertakes ...', no stop. Item 7 starts at its own start and ends at the stretch's end
    (a draft of version 12 started it at the MD&A line and lost Item 7's own text)."""
    text = "\n".join([
        "PART I", "Item 1. Business 3", "PART II", "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 50", "PART I", "Item 1. Business", "We make knives. " * 30,
        "PART II", "Item 7. Management’s Discussion and Analysis of Financial Condition and"
        " Results of Operations", "The discussion and analysis follows below.",
        "Item 7A. Market risk", "The Company undertakes no hedging.",
        "MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS",
        "Revenue grew. " * 150, "Report of Independent Registered Public Accounting Firm",
        "We audited.", "Item 8. Financial Statements", "Balance sheet. " * 30])
    seven = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert (seven.char_start, seven.char_end) == (
        text.index("Item 7. Management’s Discussion and Analysis of Financial Condition and"
                   " Results of Operations\nThe"), text.index("Report of Independent"))


def test_rule_7_an_mdna_under_a_reference_long_keeps_item_7():
    """FedEx's 10-Ks (0001564590-20-032775's shape): the stretch's one MD&A line outside the
    contents is in its financial section's own table of contents, an end line a few lines on.
    Item 7 keeps its own reference: a draft of version 12 made it those lines of the contents
    (745 characters) and lost the reference."""
    text = "\n".join([
        "PART I", "Item 1. Business 3", "PART II", "Item 7.",
        "Management’s Discussion and Analysis of Results of Operations and Financial Condition 31",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk 31",
        "Item 8. Financial Statements 32", "PART I", "Item 1. Business", "We ship parcels. " * 30,
        "PART II", "Item 7. Management’s Discussion and Analysis of Results of Operations and"
        " Financial Condition", "The information required is in the Financial Section.",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
        "The information required is in the Financial Section.",
        "Item 8. Financial Statements and Supplementary Data",
        "The information required is in the Financial Section.",
        "FINANCIAL SECTION TABLE OF CONTENTS",
        "Management’s Discussion and Analysis of Results of Operations and Financial Condition",
        "Overview 33", "Management’s Report on Internal Control over Financial Reporting 101",
        "Revenue grew. " * 100])
    seven = next(s for s in find_sections(text, "10-K") if s.key == "7")
    assert (seven.char_start, seven.char_end) == (
        text.index("Item 7. Management’s"),
        text.index("Item 7A. Quantitative and Qualitative Disclosures About Market Risk\nThe"))


def test_rule_7_no_line_before_item_7_nor_its_own_when_stopped():
    """A line before Item 7 is another item's cross-reference (First Horizon's FY2015 Item 1A:
    "Management’s Discussion and Analysis ... section of our 2015 Annual Report, which is part of
    the material ..."); with Item 7 stopped, its own lines are its reference (0001437749-16-027847:
    its title line and an index line "... Results of Operations" / "3-14", then "ITEM 7A." / "Not
    required"). Both leave Item 7 its own; a draft of version 12 started it at the line and ran it
    over the items after (165,582 and 17,435 characters)."""
    def ten_k(item_1: str, seven: list[str]) -> str:
        return "\n".join([
            "PART I", "Item 1. Business 3", "PART II", "Item 7.",
            "Management’s Discussion and Analysis of Financial Condition and Results of Operations"
            " 20", "Item 8. Financial Statements 30", "PART I", "Item 1. Business",
            "We lend. " * 30, item_1, "We lend. " * 30, "PART II", *seven,
            "Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
            "Not required for smaller reporting companies.",
            "Item 8. Financial Statements", "See the Annual Report.", "Balance sheet. " * 200,
            "Report of Independent Registered Public Accounting Firm", "We audited."])
    before = ten_k("Management’s Discussion and Analysis section of our Annual Report, which is"
                   " part of the material", ["Item 7. Management’s Discussion and Analysis of"
                                             " Financial Condition and Results of Operations",
                                             "Incorporated by reference to the Annual Report."])
    own = ten_k("We borrow.", ["ITEM 7.", "MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL"
                               " CONDITION AND RESULTS OF OPERATIONS", "Management’s Discussion"
                               " and Analysis of Financial Condition and Results of Operations",
                               "3-14"])
    for text, heading in ((before, "Item 7. Management’s"), (own, "ITEM 7.\nMANAGEMENT")):
        by = {s.key: s for s in find_sections(text, "10-K")}
        assert (by["7"].char_start, by["7"].char_end) == (text.index(heading),
                                                          by["7A"].char_start)


def test_exhibit_section():
    from filing_parser.sections import exhibit_section

    s = exhibit_section("EX-99.1", None, b"<html><body><p>NVIDIA Announces Results</p>"
                                         b"<p>Revenue of $46.7 billion</p></body></html>")
    assert (s.key, s.item, s.title, s.part) == ("EX-99.1", "99.1", "Exhibit 99.1", None)
    assert s.text == "NVIDIA Announces Results\nRevenue of $46.7 billion"
    assert (s.char_start, s.char_end) == (0, len(s.text))


def test_edgar_envelope_and_title_are_dropped():
    raw = (b"<DOCUMENT>\n<TYPE>EX-99.1\n<SEQUENCE>2\n<FILENAME>pr.htm\n<DESCRIPTION>EX-99.1\n"
           b"<TEXT>\n<HTML><HEAD><TITLE>pr</TITLE></HEAD><BODY><P>Results</P></BODY></HTML>\n"
           b"</TEXT>\n</DOCUMENT>")
    assert html_to_text(raw) == "Results"


# rule 9: filings whose items are titled but not numbered (real Q3 2026 10-Qs)

def _titled(name: str) -> tuple[str, list]:
    raw = gzip.decompress((FIXTURES / f"{name}-10-Q.htm.gz").read_bytes())
    return html_to_text(raw), parse(raw, "10-Q")


def _check_offsets(text: str, sections: list) -> None:
    for s in sections:
        assert text[s.char_start:s.char_end].strip() == s.text


def test_titles_with_part_headings():
    # Molina: "PART I—FINANCIAL INFORMATION", then "RISK FACTORS"; no Item 1 or 6 title
    text, sections = _titled("moh")
    assert [s.key for s in sections] == ["I-2", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-5"]
    mdna = next(s for s in sections if s.key == "I-2")
    assert mdna.title.startswith("MANAGEMENT’S DISCUSSION AND ANALYSIS")  # (“MD&A”) suffix
    assert mdna.part == "I" and len(mdna.text) > 50_000
    risk = next(s for s in sections if s.key == "II-1A")
    assert risk.text.startswith("RISK FACTORS\nCertain risks may have a material adverse")
    # the "Legal Proceedings" note in Part I's financial statements is not Part II, Item 1
    legal = next(s for s in sections if s.key == "II-1")
    assert legal.text.startswith("LEGAL PROCEEDINGS\nFor information regarding legal")
    _check_offsets(text, sections)


def test_titles_without_part_headings():
    # Edison: titles only, in the body and in a table of contents with "Part I, Item 2" lines
    text, sections = _titled("eix")
    assert [s.key for s in sections] == ["I-2", "I-3", "I-1", "I-4", "II-1", "II-2", "II-5",
                                         "II-6"]
    mdna = next(s for s in sections if s.key == "I-2")
    assert mdna.text.startswith("MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND"
                                " RESULTS OF OPERATIONS\nMANAGEMENT OVERVIEW\nHighlights")
    assert len(mdna.text) > 50_000
    _check_offsets(text, sections)


def test_titles_with_cross_reference_index():
    # TriNet: index lines "Part I, Item 2. 7" are not Part headings; running page headers
    text, sections = _titled("tnet")
    assert [s.key for s in sections] == ["I-2", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-3",
                                         "II-4", "II-5", "II-6"]
    mdna = next(s for s in sections if s.key == "I-2")
    assert mdna.text.startswith("Management’s Discussion and Analysis of Financial Condition and"
                                " Results of Operations\nExecutive Summary")
    risk = next(s for s in sections if s.key == "II-1A")
    assert risk.text.startswith("Risk Factors\nThere have been no material changes")
    _check_offsets(text, sections)


def test_titles_ignored_when_items_are_numbered():
    text = "\n".join(["Item 1A. Risk Factors", "Risky. " * 30,
                      "LEGAL PROCEEDINGS", "None. " * 30])
    assert [s.key for s in find_sections(text, "10-K")] == ["1A"]
    with pytest.raises(ValueError):  # rule 9 is for 10-K and 10-Q only
        find_sections(text.replace("Item 1A. ", ""), "8-K")


def test_title_core_and_part():
    text = "\n".join([
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations",
        "Part II, Item 2. 7",  # contents; a cross-reference, not a Part heading
        "PART I",
        "Management's Discussion and Analysis of Results of Operations and Financial Condition"
        " (MD&A):",
        "Revenue grew. " * 30,
        "Legal proceedings",  # Part II title inside Part I: skipped
        "More revenue. " * 30,
        "PART II",
        "Risk Factors.", "Risky. " * 30,
        "RISK FACTORS",  # repeat of the current section: running header
        "Still risky. " * 30,
        "Exhibits (a list of more than twenty characters)",  # not a title
    ])
    sections = find_sections(text, "10-Q")
    assert [(s.key, s.part) for s in sections] == [("I-2", "I"), ("II-1A", "II")]
    assert "More revenue." in sections[0].text
    assert "Still risky." in sections[1].text
    assert sections[0].title.endswith("(MD&A):")


def test_titles_10k():
    text = "\n".join(["BUSINESS", "We make chips. " * 30, "ITEM-LESS RISK FACTORS",
                      "Risk factors", "Risky. " * 30, "Form 10-K Summary", "None."])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.part) for s in sections] == [("1", "I"), ("1A", "I"), ("16", "IV")]


def _titles(text: str, form: str) -> dict[str, str]:
    return {s.key: s.title for s in find_sections(text, form)}


def test_rule_10_leading_punctuation_and_quotes():
    """M4 (audit 2026-11-06): titles from production that started with punctuation."""
    body = "Text. " * 20
    text = "\n".join([
        "Item 2.02, \"Results of Operations and Financial Condition\"", body,
        "Item 7.01 ‑  Regulation FD Disclosure", body,
        "Item 8.01‎ Other Events.", body,
        "Item 9.01 , “Financial Statements and Exhibits.” and more", body,
    ])
    assert _titles(text, "8-K") == {
        "2.02": "Results of Operations and Financial Condition",
        "7.01": "Regulation FD Disclosure",
        "8.01": "Other Events.",
        "9.01": "Financial Statements and Exhibits.",
    }
    text = "\n".join(["Item 1. | Business", body, "Item 1A. “Risk", body,
                      "Item 6. [Reserved]", body, "Item 9A. …..CONTROLS AND PROCEDURES…..", body,
                      "Item 9B. ,", body])
    assert _titles(text, "10-K") == {"1": "Business", "1A": "Risk", "6": "[Reserved]",
                                     "9A": "CONTROLS AND PROCEDURES", "9B": ""}


def test_rule_10_cross_reference_title_is_the_quoted_one():
    """A heading that quotes its title is titled by the quoted one."""
    text = "\n".join([
        "Item 7, “Management’s Discussion and Analysis of Financial Condition and Results of"
        " Operations,”", "Report. " * 30])
    assert _titles(text, "10-K")["7"] == ("Management’s Discussion and Analysis of Financial"
                                          " Condition and Results of Operations")


def test_rule_24_a_quoted_title_read_on_in_lower_case_is_a_sentence():
    """Deckers' 10-K (parser 11 kept the cross-reference, the longer span, by rule 5)."""
    text = "\n".join([
        "ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL",
        "CONDITION AND RESULTS OF OPERATIONS",
        "The following discussion should be read together with our financial statements. For"
        " 2024, refer to Part II,",
        "Item 7, “Management’s Discussion and Analysis of Financial Condition and Results of"
        " Operations,” of our Annual",
        "Report on Form 10-K for the fiscal year ended March 31, 2025.", "Revenue grew. " * 30,
        "ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK", "Rates. " * 30])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.char_start) for s in sections] == [("7", 0), ("7A", text.index("ITEM 7A"))]
    assert sections[0].title == ("MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND"
                                 " RESULTS OF OPERATIONS")


def _starts(text: str, form: str = "10-K") -> list[tuple[str, int]]:
    return [(s.key, s.char_start) for s in find_sections(text, form)]


def test_rule_24_a_sentence_wrapped_onto_an_item_line_is_no_heading():
    """Geron's shape: "... in Part I," / "Item 1A of this Report." inside Item 1 had the longer
    span, so rule 5 kept it as 1A and the Business text after it went to 1A."""
    text = "\n".join([
        "Item 1. Business", "We develop drugs. " * 20, "Our risks are described in Part I,",
        "Item 1A of this Report. Our approval may be delayed.", "We sell drugs. " * 60,
        "Item 1A. Risk Factors", "Risky. " * 30, "Item 1B. none.",
        "Item 2. Properties", "We lease offices. " * 20])
    assert _starts(text) == [("1", 0), ("1A", text.index("Item 1A. Risk")),
                             ("1B", text.index("Item 1B.")), ("2", text.index("Item 2."))]


@pytest.mark.parametrize("lines, cross", [
    (["is described in Part II,", "Item 7A of this Report."], True),  # (a)
    (["Item 10 is incorporated by reference to our proxy statement."], True),  # (a)
    (["see Part II,", "Item 7, “Management’s Discussion and Analysis,” of this Report."],
     True),  # (b)
    (["refer to", "Item 5,", "“Market for", "Registrant’s Common", "Equity” for more."],
     True),  # (b)
    (["as discussed in “Part I,", "Item 3.", "Legal Proceedings,”", "is uncertain."], True),  # (c)
    (["see the Introductory Note and", "Item 1A Risk Factors", "of this Report."], True),  # 24-2
    (["Item 1A. Risk Factors", "Risky."], False),
    (["Item 1. business overview", "We make chips."], False),  # its title's first word
    (["Item 1B. None.", "Item 2. Properties"], False),
    (["Item 9B. a. Not applicable."], False),
    (["Item 7. “Management’s Discussion and Analysis”", "Overview"], False),
    (["Item 4. Controls and Procedures", "a. Disclosure controls."], False),  # a label
    (["Table of Contents", "Item 1A. Risk Factors", "Investors should read this."], False),
    (["Table of Contents", "Item 2. Unregistered Sales of Equity Securities and Use of Proceeds",
      "Items 2(a) and 2(b) are not applicable."], False),  # the next line starts upper-case
    (["Item 1A. RISK", "FACTORS"], False),  # rule 10's wrapped title
    (["Item 17. form 10-k summary", "None."], False),  # any item's title (a misnumbered 16)
    (["Part I - Financial", "Information", "Item 1. Consolidated Financial Statements",
      "theMaven, Inc. and"], False),  # a name, no sentence's word (a 10-Q of 2017)
])
def test_rule_24_reads_on(lines, cross):
    from filing_parser.sections import _headings, _xref_item

    text = "\n".join(lines)
    h = next(h for h in _headings(text) if h.item is not None)
    assert _xref_item(text, h, "10-K") is cross


@pytest.mark.parametrize("lines, form, cross", [
    (["in Part I,", "Item 1. “Business”;", "(b) “Risk Factors”"], "10-Q", True),  # (b): a list
    (["“Explanatory Note” preceding “Part I -", "Item 1. Business” above. In addition, it is"
      " restated."], "10-K", True),  # (c): a quotation closed inside the line
    (["See", "Item 1A. Risk Factors", "for further discussion."], "10-K", True),  # 24-2 after See
    # 24-2: a page header or an answer ends the line before, the next line a name, units or the
    # title going on
    (["Table of Contents", "ITEM 8. FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA",
      "lululemon athletica inc."], "10-K", False),
    (["Table of Contents", "ITEM 6. SELECTED FINANCIAL DATA",
      "in thousands except per share data"], "10-K", False),
    (["None", "Item 6. Exhibits", "and Reports on Form 8-K"], "10-Q", False),
])
def test_rule_24_reads_on_after_review(lines, form, cross):
    """Version 12's review (2026-12-07): Capital City's "Item 1. “Business”; (b)" and "Item 1.
    Business” above." went unread and its 10-Qs' statements lost Item 1 to rule 4; lululemon's,
    agilon's, Dover's and KeyCorp's 10-Ks lost Item 8 or 6, three 10-Qs Item 6."""
    from filing_parser.sections import _headings, _xref_item

    text = "\n".join(lines)
    h = next(h for h in _headings(text) if h.item is not None)
    assert _xref_item(text, h, form) is cross


def test_rule_24_capital_city_statements_keep_item_1():
    """Capital City Bank Group's 10-Qs (0000726601-22-000010's shape): its forward-looking note
    cites "in Part I," / "Item 1. “Business”;" and "listed in" / "Item 1A Risk Factors" / "or
    discussed ...". Reading only the second as a sentence left the first as I-1, and rule 4 then
    took the statements' own "Item 1." for its running header: I-1 was 243 characters."""
    text = "\n".join([
        "PART I", "Item 1. Financial Statements 3", "Item 2. Management’s Discussion 30",
        "PART II", "Item 1A. Risk Factors 40", "Item 6. Exhibits 41",
        "FORWARD-LOOKING STATEMENTS", "See the following sections of our Annual Report:",
        "(a) “Introductory Note” in", "Part I,", "Item 1.", "“Business”; (b)",
        "“Risk Factors” in Part I,", "Item 1A, as", "updated in our quarterly reports; and (c)",
        "Part II, Item 7, as well as:", "our ability to grow.",
        "Other factors besides those listed in", "Item 1A Risk Factors",
        "or discussed in this Form 10-Q also could affect us.", "PART", "I.",
        "FINANCIAL INFORMATION", "Item 1.", "CAPITAL CITY BANK", "Balance sheet. " * 40,
        "Item 2. Management’s Discussion and Analysis", "Revenue grew. " * 30,
        "PART II", "Item 1A. Risk Factors", "None.", "Item 6. Exhibits", "31.1"])
    starts = dict(_starts(text, "10-Q"))
    assert (starts["I-1"], starts["I-2"]) == (text.index("Item 1.\nCAPITAL"),
                                              text.index("Item 2. Management’s Discussion and"))
    # "Item 1A, as" right after the kept "Item 1." stays, as in version 11: a sentence's text never
    # joins one of rule 24's kept headings
    assert starts["I-1A"] == text.index("Item 1A, as")


@pytest.mark.parametrize("refer", [
    ["Refer to", "Part II,", "Item 5,", "“Market for", "Registrant’s Common",
     "Equity” for further information."],  # Popular's
    ["Refer", "to", "Part", "II,", "Item", "5,", "“Market for Registrant’s Common Equity” of this",
     "Form 10-K for further information."],  # First BanCorp's: the Part heading wraps too
])
def test_rule_24_a_part_line_over_a_cross_reference_is_none(refer):
    """Popular's FY2025 10-K: "Refer to" / "Part II," / "Item 5," / "“Market for" ... /
    "Equity Securities” for further information" inside Item 1: the Part line ended Item 1."""
    text = "\n".join([
        "PART I", "Item 1. Business 3", "Item 1A. Risk Factors 9", "PART II", "Item 5. Market 20",
        "PART I", "Item 1. Business", "We are a bank. " * 30, *refer, "We lend. " * 30,
        "Item 1A. Risk Factors", "Risky. " * 30, "PART II", "Item 5. Market for Registrant’s Common"
        " Equity", "Our stock trades. " * 20])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.char_start) for s in sections] == [
        ("1", text.index("Item 1. Business\n")), ("1A", text.index("Item 1A. Risk Factors\n")),
        ("5", text.index("Item 5. Market for"))]
    assert sections[0].char_end == sections[1].char_start  # the Part line no longer ends Item 1


def test_rule_24_a_sentence_repeats_no_key_for_rule_3():
    """InnSuites' 10-Ks: "See" / "Item 1 for related discussion of seasonality." inside Item 7 was
    rule 3's first repeat, so Items 1-7 were taken for contents and left in no section."""
    text = "\n".join([
        "PART I", "Item 1. Business", "We own hotels. " * 30, "PART II",
        "Item 7. Management’s Discussion and Analysis", "Revenue grew. " * 30, "SEASONALITY", "See",
        "Item 1 for related discussion of seasonality.", "Rooms. " * 30,
        "Item 8. Financial Statements", "Balance sheet. " * 30])
    assert _starts(text) == [("1", text.index("Item 1. Business")), ("7", text.index("Item 7.")),
                             ("8", text.index("Item 8."))]


def test_rule_24_a_sentence_before_the_body_is_no_contents_entry():
    """A 10-Q of 2017 (ANI's shape): no body heading for Item 1, and "Please see Other Information
    in Part II," / "Item 5 of this Form 10-Q." before its MD&A: rule 15 places Item 1 by its
    contents entry, read up to the contents' own last Item heading."""
    text = "\n".join([
        "PART I", "Item 1. Financial Statements", "Condensed Consolidated Balance Sheets 3",
        "Item 2. Management’s Discussion and Analysis 20", "PART II",
        "Item 2. Unregistered Sales of Equity Securities 29", "Item 5. Other Information 30",
        "Item 6. Exhibits 31", "Condensed Consolidated Balance Sheets", "Assets. " * 40,
        "Please see Other Information in Part II,", "Item 5 of this Form 10-Q.",
        "Item 2. Management’s Discussion and Analysis", "Revenue grew. " * 30,
        "Item 5. Other Information", "None.", "Item 6. Exhibits", "31.1"])
    assert _starts(text, "10-Q")[:2] == [
        ("I-1", text.index("Condensed Consolidated Balance Sheets\nAssets")),
        ("I-2", text.index("Item 2. Management’s Discussion and Analysis\nRevenue"))]


def test_rule_24_geron_business_and_risk_factors():
    """Geron's FY2025 10-K (0000886744-26-000008; trimmed, its words masked): "Item 1A of this
    Report." inside Item 1 was kept as 1A by rule 5 and a running header "Business - ..." as Item
    1, so Business and Risk Factors were swapped (version 11)."""
    sections = contents_fixture("gern-10-K", "10-K")
    assert [s.key for s in sections] == TEN_K_KEYS
    business, risks = sections[0], sections[1]
    assert (business.char_start, risks.char_start, risks.char_end) == (12997, 70618, 214964)
    assert business.text.startswith("ITEM 1.BUSINESS\n")
    assert risks.text.startswith("ITEM 1A. RISK FACTORS\n") and risks.title == "RISK FACTORS"


def test_rule_24_a_heading_line_before_is_no_sentence():
    """Madison's 10-Q/A (0001493152-16-013502's shape): its Part line "part" / "I – financial
    information" ends lower-case and the statements' first line "interim" goes on, but the line
    before the Item heading is a heading's: 24-2 reads no sentence (a draft of version 12 lost
    I-1)."""
    text = "\n".join(["part", "I – financial information", "Item", "1. Financial Statements.",
                      "interim", "Consolidated Balance Sheets", "Assets. " * 40, "Item",
                      "2. Management’s Discussion and Analysis", "Revenue grew. " * 30])
    assert _starts(text, "10-Q") == [("I-1", text.index("Item\n1.")),
                                     ("I-2", text.index("Item\n2."))]


def test_rule_3_a_sentence_still_repeats_a_key():
    """Saker's 10-Q (0001144204-16-102127's shape): rule 3's first repeat is "Item 2 contains
    forward-looking statements ...", a sentence. Rule 3 still counts it (only when nothing but
    rule 24's headings repeats is there no contents): the body starts there, as in version 11
    (a draft of version 12 found no contents and lost I-2)."""
    text = "\n".join([
        "Index", "PART I - FINANCIAL INFORMATION", "ITEM 1. FINANCIAL STATEMENTS", "Balance Sheets",
        "1", "ITEM 2. MANAGEMENT’S DISCUSSION AND ANALYSIS 7", "PART II - OTHER INFORMATION",
        "ITEM 6. EXHIBITS 12", "BALANCE SHEETS", "Assets. " * 40,
        "Item 2 - Management’s Discussion and Analysis of Financial", "Condition and Results",
        "Item 2 contains forward-looking statements that involve risks.", "Revenue grew. " * 40,
        "Item 3 – Quantitative and Qualitative Disclosures about", "Market Risk", "None.",
        "PART II – OTHER INFORMATION", "Item 6. Exhibits", "31.1"])
    assert _starts(text, "10-Q") == [("I-2", text.index("Item 2 contains")),
                                     ("I-3", text.index("Item 3 –")),
                                     ("II-6", text.index("Item 6. Exhibits\n31.1"))]


def test_rule_24_with_no_item_left_every_sentence_stays():
    """A 10-Q of 2017 (0001193125-17-247402's shape) whose only Item heading is a sentence with a
    key no 10-Q has: left out, no Item heading would be left, so it stays (as in version 11; a
    draft of version 12 raised "no Part or Item headings")."""
    text = "\n".join(["Quarterly report", "Our risks are described in Part I,",
                      "Item 1A of our Annual Report on Form 10-K for 2016.", "Words. " * 40])
    assert _starts(text, "10-Q") == [("I-1A", text.index("Item 1A of"))]


def test_rule_3_no_contents_an_untitled_heading_before_leaves_the_body():
    """InnSuites' 10-Ks (0001493152-19-009454's shape): no table of contents since only a sentence
    repeats a key, so "Item 7A" / "GENERAL" over the MD&A, version 11's contents, is in the body,
    and rule 5 kept it, the longer span, over "Item 7A. Quantitative ...": 7A held the MD&A and
    Item 7 its heading line (a draft of version 12). Left out, as a heading before the first
    sentence not titled for its key while one after it is."""
    text = "\n".join([
        "PART I", "Item 1. Business", "We own hotels. " * 30, "PART II",
        "Item 7. Management’s Discussion and Analysis", "Overview.", "Item 7A", "GENERAL",
        "Revenue grew. " * 30, "SEASONALITY", "See",
        "Item 1 for related discussion of seasonality.", "Rooms. " * 30,
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk", "Not applicable.",
        "Item 8. Financial Statements", "Balance sheet. " * 30])
    assert _starts(text) == [("1", text.index("Item 1. Business")), ("7", text.index("Item 7.")),
                             ("7A", text.index("Item 7A. Quantitative")),
                             ("8", text.index("Item 8."))]


def test_rule_24_a_10q_item_of_another_part_keeps_the_sentences():
    """First BanCorp's 10-Qs (0001057706-23-000008's shape): Part I's "Item 2. Management's ..."
    after a Part II line is read as II-2, titled for some item 2. With the sentence "Item 2,
    “Management’s Discussion ...”" left out, rule 5 kept it for II-2, and the real "Item 2.
    Unregistered Sales" went into II-1A (a draft of version 12). Not titled for Part II's item 2
    while a heading of II-2 is, it keeps the sentences of II-2, as version 11 did."""
    text = "\n".join([
        "PART I", "Item 1. Financial Statements 3",
        "Item 2. Management’s Discussion and Analysis 20", "PART II", "Item 1A. Risk Factors 40",
        "Item 2. Unregistered Sales of Equity Securities 41", "Item 6. Exhibits 42",
        "PART I", "Item 1. Financial Statements", "Assets. " * 40, "PART II",
        "Item 2. Management’s Discussion and Analysis", "Revenue grew. " * 30,
        "Item 1A. Risk Factors", "Our risks are described in",
        "Item 2, “Management’s Discussion and Analysis” of our Annual Report.", "Risks. " * 100,
        "Item 2. Unregistered Sales of Equity Securities", "None. " * 5, "Item 6. Exhibits",
        "31.1"])
    sections = find_sections(text, "10-Q")
    assert [(s.key, s.char_start) for s in sections] == [
        ("I-1", text.index("Item 1. Financial Statements\nAssets")),
        ("II-1A", text.index("Item 1A. Risk Factors\nOur")), ("II-2", text.index("Item 2, “")),
        ("II-6", text.index("Item 6. Exhibits\n31.1"))]
    assert "Item 2. Unregistered Sales" in sections[2].text


def test_rule_24_a_sentence_after_a_part_heading_stays():
    """First BanCorp's 10-Qs: "Part II" / "presents ..." (a Part heading), then "Part II," /
    "Item 7, “Management’s Discussion ...” in the 2021 Annual Report": left out after a Part
    heading, the sentence's text would be in no section (121,326 characters of one 10-Q's MD&A,
    a draft of version 12). Kept, as in version 11."""
    text = "\n".join([
        "PART I", "Item 1. Financial Statements", "Assets. " * 40,
        "Item 2. Management’s Discussion and Analysis", "Revenue grew. " * 30,
        "Our 2021 Annual Report, in", "Part II", "presents our policies, and",
        "Part II,", "Item 7, “Management’s Discussion and Analysis” in the 2021 Annual Report,",
        "describes them. " * 30, "PART II", "Item 6. Exhibits", "31.1"])
    assert _starts(text, "10-Q") == [
        ("I-1", 7), ("I-2", text.index("Item 2.")), ("II-7", text.index("Item 7, “")),
        ("II-6", text.index("Item 6."))]


def test_rule_24_a_sentence_whose_text_no_section_holds_stays():
    """Pure Cycle's 10-Q (0001654954-16-000617's shape): "Item 8 of the 2015 Annual Report) are
    shown net ..." follows Item 1's heading, which rule 5 does not keep (a later "Item 1" runs
    longer): left out, its text (34,276 characters) would be in no section (a draft of version
    12). No heading of its key is kept, so it stays, keyed I-8 as in version 11."""
    text = "\n".join([
        "PART I", "Item 1. Financial Statements 3",
        "Item 2. Management’s Discussion and Analysis 20", "Item 4. Controls and Procedures 30",
        "PART I", "Item 1. Financial Statements", "Assets. " * 5,
        "Royalties (described in Part I,", "Item 8 of the 2015 Annual Report) are shown net of the"
        " royalties to the Land Board.", "Statements. " * 100,
        "Item 2. Management’s Discussion and Analysis", "Revenue grew. " * 30,
        "Item 1. Financial Statements (continued)", "Water. " * 200,
        "Item 4. Controls and Procedures", "Effective."])
    assert _starts(text, "10-Q") == [
        ("I-8", text.index("Item 8 of")), ("I-2", text.index("Item 2. Management’s Discussion"
                                                             " and Analysis\nRevenue")),
        ("I-1", text.index("Item 1. Financial Statements (")),
        ("I-4", text.index("Item 4. Controls and Procedures\nEffective"))]

def test_rule_5_a_sentence_still_ends_a_span():
    """A 10-K/A (0001104659-22-047408's shape): a sentence before the contents ("Item 14) to
    update") made rule 3 end them at "Item 14.", so the contents' "Item 15" entry is a body
    heading; a sentence after it ("Item 1A under the heading") ended its span. Left out of the
    body, the sentence no longer would, and the entry would outrun Item 15's own "Item 15(a)(3)"
    (a draft of version 12). Rule 5 still ends a heading's span at rule 24's headings: which
    heading a key keeps is version 11's unless that one was a sentence."""
    text = "\n".join([
        "EXPLANATORY NOTE", "This amendment amends Part III (Part III,",
        "Item 14) to update the fees billed by our auditors.",
        "PART I", "Item 1.", "Business", "7", "Item 1A.", "Risk Factors", "29",
        "PART III", "Item 14.", "Principal Accountant Fees and Services", "96", "PART IV",
        "Item 15", "Exhibits and Financial Statement Schedules", "97", "Signatures", "103",
        "FORWARD-LOOKING STATEMENTS", "Our results may differ, as described in Part I,",
        "Item 1A under the heading “Risk Factors.” The risks are many.", "Words. " * 400,
        "PART I", "Item 1.", "BUSINESS", "We sell things. " * 200,
        "Item 1A.", "RISK FACTORS", "Risky. " * 200,
        "PART III", "Item 14. PRINCIPAL ACCOUNTANT FEES AND SERVICES", "Fees. " * 100,
        "PART IV", "Item 15. EXHIBITS AND FINANCIAL STATEMENT SCHEDULES",
        "Item 15(a).", "The following documents are filed:",
        "Item 15(a)(3)", "Exhibits", "31.1 Certification. " * 120])
    assert _starts(text, "10-K/A") == [
        ("1", text.index("Item 1.\nBUSINESS")), ("1A", text.index("Item 1A.\nRISK")),
        ("14", text.index("Item 14. PRINCIPAL")), ("15", text.index("Item 15(a)(3)"))]


def test_rule_4_a_sentence_left_out_still_ends_the_item_before():
    """A 10-Q of 2020 (0001387131-20-012222's shape): its MD&A heading repeats on every page, and
    a sentence ("Item 1A in this Form 10-Q.") follows the first. Version 11 kept the sentence as
    I-1A, so the next page's heading was no repeat and, the longer span, was I-2's. Left out, the
    sentence still ends the item before for rule 4's running headers, and rule 5's spans: I-2 is
    version 11's (a draft of version 12 kept a later page's)."""
    text = "\n".join([
        "PART I", "Item 1. Financial Statements 3",
        "Item 2. Management’s Discussion and Analysis 20",
        "Item 3. Quantitative and Qualitative Disclosures About Market Risk 30",
        "Item 4. Controls and Procedures 31",
        "PART I", "Item 1. Financial Statements", "Assets. " * 300,
        "Item", "2 – Management’s Discussion and Analysis", "Forward-looking statements. " * 20,
        "These risks are described in Part II,",
        "Item 1A in this Form 10-Q. We have no obligation to update them.", "Words. " * 100,
        "Item", "2 – Management’s Discussion and Analysis", "Revenue grew. " * 200,
        "Item", "2 – Management’s Discussion and Analysis", "Costs fell. " * 100,
        "Item", "3 – Quantitative and Qualitative Disclosures About Market Risk", "None.",
        "Item", "4 – Controls and Procedures", "Effective. " * 20])
    second = text.index("Item\n2 –", text.index("Item 1A in"))
    assert _starts(text, "10-Q") == [
        ("I-1", text.index("Item 1. Financial Statements\nAssets")), ("I-2", second),
        ("I-3", text.index("Item\n3 –")), ("I-4", text.index("Item\n4 –"))]


def test_rule_10_wrapped_titles_are_completed():
    text = "\n".join([
        "Item 7. MANAGEMENT’S", "DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND",
        "RESULTS OF OPERATIONS", "Revenue grew. " * 30,
        "Item 7A. Quantitative and Qualitative Disclosures", "about Market Risk.", "Rates. " * 30,
        # the filer's own short title: the next line doesn't continue it, so it stays
        "Item 9. Changes in and Disagreements", "None.",
        "Item 9A. Controls", "Our controls work. " * 10,
    ])
    titles = _titles(text, "10-K")
    assert titles["7"] == ("MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND"
                           " RESULTS OF OPERATIONS")
    assert titles["7A"] == "Quantitative and Qualitative Disclosures about Market Risk."
    assert titles["9"] == "Changes in and Disagreements"
    assert titles["9A"] == "Controls"
    # a 10-Q's title by its Part: Part I item 2 is MD&A, never Part II item 2's title
    text = "\n".join(["PART I", "Item 2. Management’s Discussion and Analysis",
                      "of Financial Condition and Results of Operations", "Sales. " * 30,
                      "PART II", "Item 2. Unregistered Sales of Equity Securities",
                      "and Use of Proceeds", "None. " * 5])
    assert _titles(text, "10-Q") == {
        "I-2": ("Management’s Discussion and Analysis of Financial Condition and Results"
                " of Operations"),
        "II-2": "Unregistered Sales of Equity Securities and Use of Proceeds",
    }


def test_rule_10_wrapping_stops_after_three_lines_and_at_long_lines():
    text = "\n".join(["Item 7. Management's", "Discussion", "and", "Analysis",
                      "of Financial Condition", "Body. " * 30])
    assert _titles(text, "10-K")["7"] == "Management's Discussion and Analysis"
    text = "\n".join(["Item 7. Management's Discussion and Analysis of", "Financial " + "x" * 120,
                      "Body. " * 30])
    assert _titles(text, "10-K")["7"] == "Management's Discussion and Analysis of"


def test_rule_10_changes_titles_only(ten_k):
    """Same keys, text and offsets as rules 1-9 give; the NVIDIA fixtures' titles were clean."""
    assert [s.title for s in ten_k][:3] == ["Business", "Risk Factors", "Unresolved Staff Comments"]


def test_no_titles_keeps_previous_result():
    assert find_sections("PART I\nNothing numbered or titled here.", "10-Q") == []
    with pytest.raises(ValueError):
        find_sections("No headings at all.", "10-Q")


# --- rule 11: tables beside the text ------------------------------------------------------------

def _rows(section) -> list[list[str]]:
    return [[c.text for c in r.cells] for t in section.tables for r in t.rows]


def test_tables_rows_cells_spans_and_offsets():
    raw = (b"<html><body><p>Item 2.02 Results</p><p>Intro.</p>"
           b"<table><thead><tr><td></td><td colspan='3'>Three Months Ended</td></tr></thead>"
           b"<tr><td></td><td>2026</td><td></td><td>2025</td></tr>"
           b"<tr><td><p>Net   sales</p></td><td>$</td><td>1,234</td><td>$&nbsp; 1,100 </td></tr>"
           b"<tr><td> </td><td></td></tr>"  # a spacer row: dropped
           b"<tr><th>Margin</th><th>45.1</th><td> % </td></tr>"
           b"</table><p>After.</p></body></html>")
    (s,) = parse(raw, "8-K")
    assert s.text == ("Item 2.02 Results\nIntro.\nThree Months Ended\n2026 2025\nNet sales\n$ 1,234"
                      " $ 1,100\nMargin 45.1 %\nAfter.")
    (t,) = s.tables
    assert [[c.text for c in r.cells] for r in t.rows] == [
        ["", "Three Months Ended"], ["", "2026", "", "2025"],
        ["Net sales", "$", "1,234", "$ 1,100"], ["Margin", "45.1", "%"]]
    assert [c.span for c in t.rows[0].cells] == [1, 3]
    assert [r.head for r in t.rows] == [True, False, False, False]  # thead; th and a td: not all th
    assert [s.text[r.start:r.end] for r in t.rows] == [
        "Three Months Ended", "2026 2025", "Net sales\n$ 1,234 $ 1,100", "Margin 45.1 %"]
    assert (t.start, t.end) == (t.rows[0].start, t.rows[-1].end)


def test_tables_head_rows_of_th_cells_nested_tables_and_cells_outside_rows():
    raw = (b"<div>Item 8.01 Other</div><table>"
           b"<tr><th>Metric</th><th></th><th>Low</th></tr>"
           b"<tr><td>Revenue<table><tr><td>inner</td><td>x</td></tr><tr><td>y</td></tr></table></td>"
           b"<td>2.5</td></tr><td>loose cell</td></table>")
    (s,) = parse(raw, "8-K")
    outer, inner = s.tables
    assert [r.head for r in outer.rows] == [True, False]
    assert [[c.text for c in r.cells] for r in outer.rows] == [
        ["Metric", "", "Low"], ["Revenueinner x y", "2.5"]]  # a table starts no line
    assert [[c.text for c in r.cells] for r in inner.rows] == [["inner", "x"], ["y"]]


def test_tables_colspan_values():
    def spans(value: bytes) -> int:
        raw = (b"<p>Item 8.01 Other</p><table><tr><td colspan" + value + b">a</td></tr>"
               b"<tr><td>b</td></tr></table>")
        return parse(raw, "8-K")[0].tables[0].rows[0].cells[0].span
    assert [spans(v) for v in (b"=2", b"='\n 3'", b"=4px", b"=0", b"=x", b"", b"=999999999999",
                                b"=&#53;", b"='+2'")] == [2, 3, 4, 1, 1, 1, 100, 5, 1]


def test_tables_keep_only_rows_inside_the_section():
    """A table straddling an Item heading gives each section the rows within it; a section keeps
    a table only with two rows or more."""
    raw = (b"<p>Item 1.01 Agreement</p><table><tr><td>a</td><td>1</td></tr>"
           b"<tr><td>b</td><td>2</td></tr><tr><td>Item 2.03 Obligation</td></tr>"
           b"<tr><td>c</td><td>3</td></tr></table><p>Text.</p>")
    first, second = parse(raw, "8-K")
    assert _rows(first) == [["a", "1"], ["b", "2"]]
    assert second.key == "2.03" and _rows(second) == [["Item 2.03 Obligation"], ["c", "3"]]
    one_row = b"<p>Item 1.01 Agreement</p><table><tr><td>a</td><td>1</td></tr></table><p>x</p>"
    assert parse(one_row, "8-K")[0].tables == []


def test_tables_of_an_exhibit_and_hidden_ones():
    raw = (b"<html><body><p>Outlook</p><table><tr><td>Revenue</td><td>$2.5 billion</td></tr>"
           b"<tr><td>Margin</td><td>20%</td></tr></table>"
           b"<table style='display:none'><tr><td>h</td></tr><tr><td>i</td></tr></table>"
           b"</body></html>")
    s = exhibit_section("EX-99.1", "Press release", raw)
    assert _rows(s) == [["Revenue", "$2.5 billion"], ["Margin", "20%"]]
    assert s.tables[0].start == len("Outlook\n")


@pytest.mark.parametrize("name,form,least", [("nvda-10-K", "10-K", 600), ("nvda-10-Q", "10-Q", 300),
                                             ("nvda-8-K", "8-K", 6), ("moh-10-Q", "10-Q", 80)])
def test_tables_on_real_filings(name, form, least):
    """Each row's text is its non-empty cells joined by a space (a "\\n" read as one), the
    tables lie in their section in order, and the walk rebuilds text_content() exactly."""
    raw = gzip.decompress((FIXTURES / f"{name}.htm.gz").read_bytes())
    doc = _tree(raw)
    assert _walk(doc)[0] == doc.text_content()
    sections = parse(raw, form)
    assert [(s.key, s.text, s.char_start, s.char_end) for s in sections] == [
        (s.key, s.text, s.char_start, s.char_end) for s in find_sections(html_to_text(raw), form)]
    rows = 0
    for s in sections:
        last = -1
        for t in s.tables:
            assert last <= t.start < t.end <= len(s.text) and len(t.rows) >= 2
            for r in t.rows:
                rows += 1
                assert s.text[r.start:r.end].replace("\n", " ") == " ".join(
                    c.text for c in r.cells if c.text)
            last = t.start
    assert rows >= least


# rules 12 and 13: Form 20-F items, 6-K and 40-F documents. A 20-F laid out as most are (Workiva and
# Donnelley: a contents table listing items and sub-items, "3.D. Risk Factors" under Item 3, Item 18
# pointing to the F-pages). No 20-F, 40-F or 6-K was stored on hermes when these rules were written:
# the documents below are shaped like them, not copied.

TWENTY_F = (
    b"<html><body><p>FORM 20-F</p><p>TABLE OF CONTENTS</p><table>"
    b"<tr><td>PART I</td></tr>"
    b"<tr><td>Item 1.</td><td>Identity of Directors, Senior Management and Advisers</td></tr>"
    b"<tr><td>Item 3.</td><td>Key Information</td></tr>"
    b"<tr><td>Item 3.D.</td><td>Risk Factors</td></tr>"
    b"<tr><td>Item 4.</td><td>Information on the Company</td></tr>"
    b"<tr><td>Item 4A.</td><td>Unresolved Staff Comments</td></tr>"
    b"<tr><td>Item 5.</td><td>Operating and Financial Review and Prospects</td></tr>"
    b"<tr><td>PART III</td></tr>"
    b"<tr><td>Item 18.</td><td>Financial Statements</td></tr>"
    b"<tr><td>Item 19.</td><td>Exhibits</td></tr></table>"
    b"<p>PART I</p>"
    b"<p>ITEM 1. IDENTITY OF DIRECTORS, SENIOR MANAGEMENT AND ADVISERS</p><p>Not applicable.</p>"
    b"<p>ITEM 3. KEY INFORMATION</p><p>3.A. [Reserved]</p><p>3.B. Capitalization and"
    b" Indebtedness</p><p>Not applicable.</p>"
    b"<p>3.D. RISK FACTORS</p><p>Risks Relating to Our Business</p>"
    b"<p>Demand for our wafers may fall.</p>"
    b"<p>ITEM 4. INFORMATION ON THE COMPANY</p><p>4.A. History and Development</p>"
    b"<p>We were founded in 1987.</p><p>Item 4.B. Business Overview</p><p>We make chips.</p>"
    b"<p>ITEM 4A. UNRESOLVED STAFF COMMENTS</p><p>None.</p>"
    b"<p>ITEM 5. OPERATING AND FINANCIAL REVIEW AND PROSPECTS</p>"
    b"<p>Item 5.A. Operating Results</p><p>Net revenue rose 31.6%.</p>"
    b"<p>Item 5.B. Liquidity and Capital Resources</p><p>Cash was NT$2.1 trillion.</p>"
    b"<p>PART III</p>"
    b"<p>ITEM 18. FINANCIAL STATEMENTS</p><p>See pages F-1 through F-90.</p>"
    b"<p>ITEM 19. EXHIBITS</p><p>1.1 Articles of Incorporation</p>"
    b"</body></html>"
)


def test_20f_items_with_3d_and_sub_items_kept_in_their_item():
    text = html_to_text(TWENTY_F)
    sections = parse(TWENTY_F, "20-F")
    assert [s.key for s in sections] == ["1", "3", "3.D", "4", "4A", "5", "18", "19"]
    by = {s.key: s for s in sections}
    assert by["3"].text == ("ITEM 3. KEY INFORMATION\n3.A. [Reserved]\n3.B. Capitalization and"
                            " Indebtedness\nNot applicable.")
    risk = by["3.D"]
    assert (risk.item, risk.part, risk.title) == ("3.D", "I", "3.D. RISK FACTORS")
    assert risk.text.endswith("Demand for our wafers may fall.")
    assert "Business Overview\nWe make chips." in by["4"].text  # a sub-item stays in its item
    assert by["5"].text.endswith("Cash was NT$2.1 trillion.")  # 5.A and 5.B: one Item 5
    assert by["18"].part == "III" and by["4A"].title == "UNRESOLVED STAFF COMMENTS"
    _check_offsets(text, sections)
    assert by["3"].char_end == risk.char_start


def test_20f_sub_item_headings_and_3d_lines():
    from filing_parser.sections import _headings, _is_3d_heading

    subs = [(h.item, h.sub) for h in _headings(
        "Item 3.D Risk\nITEM 5.A.\nItem 3.Dividends\nItem 4A. x\nItem 2.02.A\nItem 4.b\n"
        "Item 3.DRisk Factors\nItem 4.BBusiness Overview\nItem 4.Information on the Company\n"
        "Item 5.ADSs")]
    assert subs == [("3", True), ("5", True), ("3", False), ("4A", False), ("2.02", False),
                    ("4", True), ("3", True), ("4", True), ("4", False), ("5", False)]
    for line in ("D. Risk Factors", "3.D RISK FACTORS", "Item 3.D. Risk factors", "Risk Factors",
                 "D Risk Factors (continued)", "İtem 3.d - Rİsk factors", "3D. Risk Factors:",
                 "(D) RISK FACTORS", "Item 3.D.\u2002Risk Factors", "D.\u2003RISK FACTORS",
                 "Item 3.D. \u2002Risk Factors", "Item 3.DRisk Factors", "3.DRISK FACTORS"):
        assert _is_3d_heading(line), line
    for line in ("Summary of Risk Factors", "dRisk Factors", "E. Risk Factors", "(D)RISK FACTORS",
                 "(E) Risk Factors", "XDRisk Factors", "Item 3.dRisk Factors",
                 "Item 3. Risk Factors", "D. Risk Factors" + " " * 120):
        assert not _is_3d_heading(line), line


def test_20f_3d_after_an_en_space():
    """POSCO Holdings' 20-F for 2023 (0001193125-24-119728; trimmed, its words masked) heads its
    sub-items "Item 3.D.<en space>Risk Factors": rule 1 keeps U+2002, which wasn't one of rule
    12b's separators, so its risk factors stayed in Item 3 (version 11; 18 stored 20-Fs at 9
    companies, en or em spaces or "3.DRisk Factors")."""
    sections = contents_fixture("posco-20-F", "20-F")
    assert " ".join(s.key for s in sections) == ("1 2 3 3.D 4 4A 5 6 7 8 9 10 11 12 13 14 15 16"
                                                 " 17 18 19")
    risk = sections[3]
    assert (risk.char_start, risk.char_end) == (6969, 25395)
    assert risk.title == "Item 3.D.\u2002Risk Factors"
    assert len(sections[2].text) == 164


def test_hard_wrapped_20f_reads_its_risk_factors_and_whole_titles():
    """Tian'an Technology's 20-F (0001493152-26-024881) is hard-wrapped HTML: "D.", "Risk" and
    "Factors" each end a source line, so rule 12b found no 3.D (its risk factors stayed in section
    3, 91,203 characters) and titles stopped at their first line ("IDENTITY", "KEY")."""
    sections = contents_fixture("tian-an-20-F", "20-F")
    assert [s.key for s in sections][:6] == ["1", "2", "3", "3.D", "4", "4A"]
    by = {s.key: s for s in sections}
    assert (len(by["3"].text), by["3"].title) == (151, "KEY INFORMATION")
    risk = by["3.D"]
    assert (risk.title, risk.char_start, len(risk.text)) == ("D. Risk Factors", 15870, 91051)
    assert risk.text.startswith("D.\nRisk\nFactors\nAn\ninvestment in our capital stock")
    assert [by[k].title for k in ("1", "5", "6")] == [
        "IDENTITY OF DIRECTORS, SENIOR MANAGEMENT AND ADVISERS",
        "OPERATING AND FINANCIAL REVIEW AND PROSPECTS",
        "DIRECTORS, SENIOR MANAGEMENT AND EMPLOYEES"]


WRAPPED_20F = ("PART I\nItem 3. Key Information\nA. Selected data\nNone.\n{}\nOur risks.\n"
               "Item 4. Information on\nthe Company\nWe make chips.\nItem 5. OPERATING\n"
               "AND FINANCIAL REVIEW AND\nPROSPECTS\nRevenue.")


@pytest.mark.parametrize("block, title, start", [
    ("D.\nRISK\nFACTORS", "D. RISK FACTORS", "D.\n"),
    ("D. RISK\nFACTORS", "D. RISK FACTORS", "D. "),
    ("3.D.\nRisk\nFactors", "3.D. Risk Factors", "3.D."),
    ("Item 3.D\nRisk\nFactors", "Item 3.D Risk Factors", "Item"),
    ("3.\nD.\nRisk\nFactors", "3. D. Risk Factors", "3."),
    ("Item\n3.\nD.\nRisk\nFactors", "3. D. Risk Factors", "3."),
    ("D.\nRISK\nFACTORS\n(continued)", "D. RISK FACTORS", "D."),
    ("(D) RISK FACTORS", "(D) RISK FACTORS", "(D)"), ("D.\nRisk Factors", "Risk Factors", "Risk"),
    ("D.\nRisk\nFactors of ours", None, None), ("D.\nRisk\n" + "F" * 21, None, None)])
def test_rule_12b_reads_3d_headings_split_over_short_lines(block, title, start):
    """Up to four lines of at most 20 characters, the fewest first; a heading's last line that is
    one alone ("Risk Factors") is read there, as before."""
    sections = find_sections(WRAPPED_20F.format(block), "20-F")
    risk = next((s for s in sections if s.key == "3.D"), None)
    assert (risk and risk.title, risk and risk.text[:len(start or "")] or None) == (title, start)
    titles = [s.title for s in sections if s.key in ("4", "5")]
    assert titles == ["Information on the Company", "OPERATING AND FINANCIAL REVIEW AND PROSPECTS"]


def test_the_20f_titles_are_one_list_with_the_catch_ups_scope():
    """Migration 185 re-parses a 20-F with a title that is the start of one of TITLES_20F's: the
    same pairs, in the same order."""
    from filing_parser.sections import TITLES_20F

    sql = (Path(__file__).parents[3] / "db" / "migrations" / "185_parser_10.sql").read_text()
    block = sql[sql.index("-- sections.py TITLES_20F"):sql.index(") t (item, title)")]
    pairs = re.findall(r"\('([^']+)', '((?:[^']|'')+)'\)", block)
    assert [(item, title.replace("''", "'")) for item, title in pairs] == list(TITLES_20F)


def test_20f_lettered_sub_items_stay_in_their_item_and_16a_16k_are_items():
    text = ("PART I\nItem 5. Operating Review\nItem 5A. Operating Results\nRevenue.\nPART II\n"
            "Item 16A. Audit Committee\nx\nItem 16F. Change in Accountant\nNone.\nItem 16L. y\nz")
    sections = find_sections(text, "20-F")
    assert [s.key for s in sections] == ["5", "16A", "16F"]
    assert sections[0].text.endswith("Revenue.") and sections[2].text.endswith("Item 16L. y\nz")


def test_20f_without_3d_line_keeps_item_3_whole():
    sections = find_sections("PART I\nItem 3. Key Information\nNone.\nItem 4. The Company\nx",
                             "20-F")
    assert [s.key for s in sections] == ["3", "4"]


def test_20f_laid_out_by_a_cross_reference_index_is_one_section():
    text = "Annual Report and Form 20-F 2025\nStrategic report\nRisk factors\nOur risks."
    (s,) = find_sections(text, "20-F/A")
    assert (s.key, s.item, s.part, s.title) == ("20-F", "20-F", None, "Form 20-F")
    assert (s.text, s.char_start, s.char_end) == (text, 0, len(text))


def test_6k_and_40f_primary_documents_are_one_section_with_their_tables():
    raw = (b"<html><body><p>TSMC Reports Third Quarter EPS of NT$17.44</p><p>Item 2. x</p>"
           b"<table><tr><td>Net revenue</td><td>989.92</td></tr>"
           b"<tr><td>Gross margin</td><td>59.5%</td></tr></table></body></html>")
    for form, key in (("6-K", "6-K"), ("40-F", "40-F"), ("40-F/A", "40-F")):
        (s,) = parse(raw, form)
        assert (s.key, s.item, s.part, s.title) == (key, key, None, f"Form {key}")
        assert s.text == html_to_text(raw) and (s.char_start, s.char_end) == (0, len(s.text))
        assert [[c.text for c in r.cells] for r in s.tables[0].rows] == [
            ["Net revenue", "989.92"], ["Gross margin", "59.5%"]]
    with pytest.raises(ValueError):
        parse(b"<html><body><p> </p></body></html>", "6-K")


# Rule 14: printed facts -------------------------------------------------------------------------

IX_HEADER = (
    '<div style="display:none"><ix:header><ix:resources>'
    '<xbrli:context id="q"><xbrli:entity><xbrli:identifier>1</xbrli:identifier></xbrli:entity>'
    "<xbrli:period><xbrli:startDate>2026-04-27</xbrli:startDate>"
    "<xbrli:endDate>2026-07-26</xbrli:endDate></xbrli:period></xbrli:context>"
    '<xbrli:context id="i"><xbrli:period><xbrli:instant> 2026-07-26 </xbrli:instant>'
    "</xbrli:period></xbrli:context>"
    '<xbrli:context id="d"><xbrli:entity><xbrli:segment><xbrldi:explicitMember dimension="a">'
    "x:M</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period>"
    "<xbrli:instant>2026-07-26</xbrli:instant></xbrli:period></xbrli:context>"
    '<xbrli:context id="q"><xbrli:period><xbrli:instant>1999-01-01</xbrli:instant></xbrli:period>'
    "</xbrli:context>"
    '<xbrli:context id="f"><xbrli:period><xbrli:forever/></xbrli:period></xbrli:context>'
    '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
    '<xbrli:unit id="eps"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:USD'
    "</xbrli:measure></xbrli:unitNumerator><xbrli:unitDenominator><xbrli:measure>xbrli:shares"
    "</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit>"
    "</ix:resources><ix:hidden>"
    '<ix:nonFraction name="dei:Hidden" contextRef="i" unitRef="usd">5</ix:nonFraction>'
    "</ix:hidden></ix:header></div>")


def ix_document(body: str) -> bytes:
    return f"<html><body>{IX_HEADER}{body}</body></html>".encode()


IX_BODY = (
    '<p>Shares outstanding: <ix:nonFraction name="dei:Shares" contextRef="i" unitRef="sh">24.1'
    "</ix:nonFraction> billion</p>"
    "<p>Item 1. Financial Statements</p>"
    "<table><tr><td>Revenue</td><td>$</td><td>"
    '<ix:nonFraction name="us-gaap:Revenues" contextRef="q" unitRef="usd" scale="6"'
    ' decimals="-6" format="ixt:num-dot-decimal">96,221</ix:nonFraction></td></tr>'
    '<tr><td>EPS</td><td><ix:nonFraction name="us-gaap:EarningsPerShareDiluted" contextRef="q"'
    ' unitRef="eps" decimals="2">3.91</ix:nonFraction></td></tr>'
    '<tr><td>Cash</td><td>(<ix:nonFraction name="us-gaap:Cash" contextRef="i" unitRef="usd"'
    ' sign="-" scale Decimals="-3" decimals="-6">1,2 34</ix:nonFraction>)</td></tr>'
    '<tr><td>Segment</td><td><ix:nonFraction name="us-gaap:Revenues" contextRef="d"'
    ' unitRef="usd">7</ix:nonFraction></td></tr>'
    '<tr><td>Unknown</td><td><ix:nonFraction name="us-gaap:Revenues" contextRef="zz"'
    ' unitRef="usd">8</ix:nonFraction><ix:nonFraction name="us-gaap:Revenues" contextRef="f"'
    ' unitRef="usd">9</ix:nonFraction><ix:nonFraction name="" contextRef="q">10</ix:nonFraction>'
    "</td></tr>"
    '<tr><td>Nil</td><td><ix:nonFraction name="us-gaap:Revenues" contextRef="q" unitRef="usd"'
    ' xsi:nil="true"></ix:nonFraction></td></tr></table>'
    "<p>Item 2. Management's Discussion</p><p>Revenue was $"
    '<ix:nonFraction name="us-gaap:Revenues" contextRef="q" unitRef="usd" scale="9"'
    ' decimals="-8">96.2</ix:nonFraction> billion.</p>')


def test_printed_facts_with_their_contexts_units_and_sections():
    raw = ix_document(IX_BODY)
    sections, facts = parse_document(raw, "10-Q")
    text = html_to_text(raw)
    assert [s.key for s in sections] == ["I-1", "I-2"]
    assert [(f.section, f.concept, f.context, f.unit_ref, f.unit, f.start, f.end, f.scale,
             f.sign, f.decimals, f.format, f.text) for f in facts] == [
        (None, "dei:Shares", "i", "sh", None, None, "2026-07-26", None, None, None, None,
         "24.1"),
        ("I-1", "us-gaap:Revenues", "q", "usd", "USD", "2026-04-27", "2026-07-26", "6", None,
         "-6", "ixt:num-dot-decimal", "96,221"),
        ("I-1", "us-gaap:EarningsPerShareDiluted", "q", "eps", "USD/shares", "2026-04-27",
         "2026-07-26", None, None, "2", None, "3.91"),
        ("I-1", "us-gaap:Cash", "i", "usd", "USD", None, "2026-07-26", "", "-", "-3", None,
         "1,2 34"),
        ("I-2", "us-gaap:Revenues", "q", "usd", "USD", "2026-04-27", "2026-07-26", "9", None,
         "-8", None, "96.2"),
    ]
    for f in facts:  # the text, offsets and sections are rule 1's and rules 2-6's, unchanged
        assert text[f.char_start:f.char_end] == f.text
    assert parse(raw, "10-Q") == sections and extract(raw)[0] == text


def test_printed_facts_only_from_the_primary_document_and_none_without_ixbrl():
    raw = ix_document(IX_BODY)
    assert exhibit_section("EX-99.1", None, raw).text == html_to_text(raw)  # no facts there
    assert parse_document(fixture("8-K"), "8-K")[1] == []


@pytest.mark.parametrize(("name", "form", "facts", "section"), [
    ("nvda-10-Q", "10-Q", 513, "I-1"), ("nvda-10-K", "10-K", 671, "15"),
    ("jpm-10-Q", "10-Q", 241, "I-1")])
def test_printed_facts_on_real_filings(name, form, facts, section):
    raw = gzip.decompress((FIXTURES / f"{name}.htm.gz").read_bytes())
    sections, found = parse_document(raw, form)
    text = html_to_text(raw)
    by_key = {s.key: s for s in sections}
    assert len(found) == facts
    assert sum(f.section == section for f in found) > facts // 2
    for f in found:
        assert f.text == text[f.char_start:f.char_end].replace("\n", " ") and f.text.strip()
        if f.section is not None:
            s = by_key[f.section]
            assert s.text[f.char_start - s.char_start:f.char_end - s.char_start] == f.text


def test_printed_facts_the_reader_needs_on_nvidias_10q():
    _, found = parse_document(fixture("10-Q"), "10-Q")
    revenue = next(f for f in found if f.concept == "us-gaap:Revenues")
    assert (revenue.section, revenue.text, revenue.start, revenue.end, revenue.unit,
            revenue.scale) == ("I-1", "96,221", "2026-04-27", "2026-07-26", "USD", "6")


# Rule 15: a 10-Q's Part I items 1 and 2 placed by its contents ---------------------------------

CONTENTS_10Q = "\n".join([
    "FORM 10-Q", "TABLE OF CONTENTS", "Part I - Financial information", "Page", "Item 1.",
    "Financial Statements",
    "Consolidated statements of income (unaudited) for the three months ended June 30", "92",
    "Notes to Consolidated Financial Statements (unaudited)", "97", "Page", "Item 2.",
    "Management's Discussion and Analysis of Financial Condition and Results of Operations.",
    "Consolidated Financial Highlights", "3", "Introduction", "4", "Item 3.",
    "Quantitative and Qualitative Disclosures About Market Risk.", "202",
    "Part II - Other information", "Item 1. Legal Proceedings.", "202",
    "Item 3. Defaults Upon Senior Securities.", "203", "2"])
BODY = "Words of the body. " * 30


def test_contents_place_items_1_and_2_jpmorgan_style():
    text = "\n".join([
        CONTENTS_10Q, "JPMorgan Chase & Co.", "Consolidated financial highlights (unaudited)", BODY,
        "Introduction", BODY, "91", "Consolidated statements of income (unaudited)", BODY,
        "NOTES TO CONSOLIDATED FINANCIAL STATEMENTS (unaudited)", BODY,
        "Item 3. Quantitative and Qualitative Disclosures About Market Risk.", BODY,
        "Part II - Other Information", "Item 1. Legal Proceedings.", BODY])
    sections = find_sections(text, "10-Q")
    assert [(s.key, s.part, s.item, s.title) for s in sections] == [
        ("I-2", "I", "2",
         "Management's Discussion and Analysis of Financial Condition and Results of Operations."),
        ("I-1", "I", "1", "Financial Statements"),
        ("I-3", "I", "3", "Quantitative and Qualitative Disclosures About Market Risk."),
        ("II-1", "II", "1", "Legal Proceedings."),
    ]
    mdna, statements = sections[0], sections[1]
    assert mdna.text.startswith("Consolidated financial highlights (unaudited)")
    assert statements.text.startswith("Consolidated statements of income (unaudited)")
    assert statements.text.endswith(BODY.strip()) and "NOTES TO" in statements.text
    for s in sections:
        assert text[s.char_start:s.char_end].strip() == s.text
    # a 10-K's items are never placed so
    assert not any(s.text.startswith(("Consolidated statements", "Consolidated financial"))
                   for s in find_sections(text, "10-K"))


def test_contents_place_item_1_the_body_keys_under_the_last_part():
    """BRT Apartments' 10-Q: the contents end with Part II's items 2 and 6, so the body's "Item 1"
    (no Part heading before it) is keyed II-1 by rule 3, the body starts at "Item 2" and Part I's
    Item 1 was lost (12,191 10-Qs on hermes miss I-1 only)."""
    text = "\n".join([
        "Part I - Financial Information", "Item 1. Financial Statements",
        "Consolidated Balance Sheets - June 30, 2026 (unaudited) and December 31, 2025", "3",
        "Item 2. Management's Discussion and Analysis of Financial Condition and Results of"
        " Operations", "20", "Part II - Other Information",
        "Item 2. Unregistered Sales of Equity Securities and Use of Proceeds", "34",
        "Item 6. Exhibits", "35", "Item 1. Financial Statements", "BRT APARTMENTS CORP.",
        "CONSOLIDATED BALANCE SHEETS", "(Unaudited)", BODY,
        "Item 2. Management's Discussion and Analysis of Financial Condition and Results of"
        " Operations", BODY, "Part II - Other Information",
        "Item 2. Unregistered Sales of Equity Securities and Use of Proceeds", BODY,
        "Item 6. Exhibits", BODY])
    sections = find_sections(text, "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "II-2", "II-6"]
    assert sections[0].text.startswith("CONSOLIDATED BALANCE SHEETS")
    assert sections[0].title == "Financial Statements"


def test_contents_entries_page_numbers_and_short_lines():
    """Entries skip page numbers and "Page"; a gap line matches an entry whole, or starts one
    with at least two words; a line taken by item 1 isn't item 2's."""
    contents = "\n".join([
        "Part I", "Item 1.", "Financial Statements", "Page", "12 ", "Operations", "Item 2.",
        "Management's Discussion", "Operations", "Item 3. Market Risk", "4", "Item 4. Controls",
        "5"])
    text = "\n".join([contents, "Page", "12", "operations.", BODY,
                      "Item 3. Market Risk", BODY, "Item 4. Controls", BODY])
    sections = find_sections(text, "10-Q")
    # "operations." matches both items' entry "Operations": item 1 takes it, item 2 finds nothing
    assert [(s.key, s.char_start) for s in sections][:1] == [("I-1", text.index("operations."))]
    assert [s.key for s in sections] == ["I-1", "I-3", "I-4"]
    one_word = text.replace("operations.", "Statements")
    assert [s.key for s in find_sections(one_word, "10-Q")] == ["I-3", "I-4"]


def test_contents_items_on_jpmorgans_10q():
    raw = gzip.decompress((FIXTURES / "jpm-10-Q.htm.gz").read_bytes())
    sections = {s.key: s for s in parse(raw, "10-Q")}
    assert list(sections) == ["I-2", "I-1", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-3", "II-4",
                              "II-5", "II-6"]
    assert sections["I-2"].text.startswith("Consolidated financial highlights (unaudited)")
    assert sections["I-1"].text.startswith("Consolidated statements of income (unaudited)")
    assert "Total net revenue" in sections["I-1"].text


def test_contents_place_items_by_the_part_i_heading_and_their_titles():
    """Arrow Financial's 10-Q (0000717538-16-000252) lists "Item 1. Financial Statements" and
    "Item 2. Management's Discussion and Analysis ..." with page numbers only, heads its statements
    "PART I - Financial Information" (rule 3 counts it among the contents) and its MD&A with that
    title: nothing matched and its statements and MD&A, 168,333 characters, were in no section.
    Item 1 starts at the body's Part I heading and an item without entries matches its title."""
    sections = contents_fixture("arow-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-3", "II-4", "II-5", "II-6"]
    statements, mdna = sections[0], sections[1]
    assert (statements.char_start, mdna.char_start, mdna.char_end) == (2800, 73319, 171133)
    assert statements.text.startswith("PART I - Financial Information\nARROW FINANCIAL")
    assert mdna.text.startswith("MANAGEMENT'S DISCUSSION AND ANALYSIS OF\nFINANCIAL CONDITION")
    assert (statements.title, mdna.title[:22]) == ("Financial Statements",
                                                   "Management's Discussio")
    text = "\n".join(CONTENTS_SHORT + [
        "PART I - FINANCIAL INFORMATION", "Balance sheets", BODY,
        "Management's Discussion and Analysis", BODY] + BODY_ITEMS_3_4)
    assert [(s.key, s.char_start) for s in find_sections(text, "10-Q")][:2] == [
        ("I-1", text.index("PART I - FIN")), ("I-2", text.index("Management's Discussion and An"
                                                                  "alysis\nWords"))]


CONTENTS_SHORT = [
    "PART I", "Item 1. Financial Statements", "3", "Item 2. Management's Discussion and Analysis",
    "20", "Item 3. Market Risk", "30", "Item 4. Controls", "30", "PART II", "Item 6. Exhibits",
    "46", "Table of Contents"]
BODY_ITEMS_3_4 = ["ITEM 3. MARKET RISK", BODY, "ITEM 4. CONTROLS", BODY]
PAGE_HEADER = ["Part I, Item 2. Management's Discussion and Analysis", BODY,
               "ITEM 2. MANAGEMENT'S DISCUSSION AND ANALYSIS", BODY]


def test_contents_gap_starts_after_the_last_item_heading():
    """RTB Digital's 10-Q (0001185185-26-003545): its contents end "Item 6. Exhibits", then its
    statements with no heading, then a page header "Part I, Item 2. Management's ..." over MD&A
    (rule 3 counts that among the contents). The gap began after the header, so item 1's entry
    "Condensed" matched nothing and the statements, 93,105 characters to MD&A's heading, were in no
    section (version 9 filed 83,523 of them as I-6). The gap starts after the contents' last Item
    heading."""
    contents = ["PART I", "Item 1.", "Financial", "Statements", "Condensed",
                "Consolidated Balance Sheets", "3"] + CONTENTS_SHORT[3:]
    text = "\n".join(contents + ["CONDENSED", "CONSOLIDATED BALANCE SHEETS", BODY] + PAGE_HEADER
                     + BODY_ITEMS_3_4)
    assert [(s.key, s.char_start) for s in find_sections(text, "10-Q")][:2] == [
        ("I-1", text.index("CONDENSED\n")), ("I-2", text.index("ITEM 2."))]
    # item 1 without entries: its title, never a cross-reference's Part heading
    text = "\n".join(CONTENTS_SHORT + ["Company Inc.", "FINANCIAL STATEMENTS", BODY]
                     + PAGE_HEADER + BODY_ITEMS_3_4)
    assert [(s.key, s.char_start) for s in find_sections(text, "10-Q")][:2] == [
        ("I-1", text.index("FINANCIAL STATEMENTS")), ("I-2", text.index("ITEM 2."))]
    text = text.replace("FINANCIAL STATEMENTS", "Balance sheets")
    assert [s.key for s in find_sections(text, "10-Q")] == ["I-2", "I-3", "I-4"]


# version 11: Item 1 the parser lost (finding 142: no business profile, no peers by business)

TEN_K_KEYS = ["1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B",
              "9C", "10", "11", "12", "13", "14", "15", "16"]


def test_the_first_item_unlisted_in_the_contents_starts_the_body():
    """Procter & Gamble's 10-K for FY2026 (0000080424-26-000103) lists "PART I Item 1. Business"
    in its contents: a Part heading (rule 21 reads its item only without contents), so the body's
    "Item 1. Business." was no repeat, Item 1A was the first and Business, 14,285 characters, was
    in no section (every P&G, Prudential, Trane, Allegion 10-K since 2021). Waterstone's 10-Q
    (0001437749-22-011317) lists "Item l." and lost its statements the same way. The form's first
    item right before the first repeat, its key's only heading before it, starts the body (rule 3,
    version 11)."""
    sections = contents_fixture("pg-10-K", "10-K")
    assert [s.key for s in sections] == TEN_K_KEYS
    business, risks = sections[0], sections[1]
    assert (business.char_start, len(business.text), risks.char_start) == (7245, 14285, 21531)
    assert business.text.startswith("Item 1. Business.\nThe Procter & Gamble Company")
    assert business.title == "Business." and business.part == "I"
    sections = contents_fixture("wsbf-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2",
                                         "II-3", "II-4", "II-5", "II-6"]
    statements, mdna = sections[0], sections[1]
    assert (statements.char_start, len(statements.text), mdna.char_start) == (3790, 94819, 98610)
    assert statements.text.startswith("Item 1. Financial Statements\nWATERSTONE FINANCIAL")


@pytest.mark.parametrize("contents", [
    ["PART I Item 1. Business 3"],  # P&G, Trane, Prudential
    ["PART I ITEM 1.", "BUSINESS 3"],  # Valaris, Rexford
    ["PART I.", "Business 3"],  # River Financial
    ["Item 1. Business 3"],  # listed: a repeat, as before
])
def test_rule_3_the_first_item_before_the_first_repeat(contents):
    text = "\n".join([*contents, "Item 1A. Risk Factors 9", "Item 7. MD&A 20", "PART I",
                      "Item 1. Business.", "We make chips. " * 30, "Item 1A. Risk Factors.",
                      "Risky. " * 30, "PART II", "Item 7. MD&A", "Sales. " * 30])
    assert [(s.key, s.char_start) for s in find_sections(text, "10-K")] == [
        ("1", text.index("Item 1. Business.")), ("1A", text.index("Item 1A. Risk Factors.")),
        ("7", text.index("Item 7. MD&A\n"))]
    # not when another heading of its key comes before it (its own next heading, no repeat)
    text = "\n".join(["Item 1A. Risk Factors 9", "Item 7. MD&A 20", "Item 1. Business.",
                      "We make chips. " * 30, "Item 1. Business (continued)", "More. " * 30,
                      "Item 1A. Risk Factors.", "Risky. " * 30, "Item 7. MD&A", "Sales. " * 30])
    assert [(s.key, s.char_start) for s in find_sections(text, "10-K")] == [
        ("1A", text.index("Item 1A. Risk Factors.")), ("7", text.index("Item 7. MD&A\n"))]


@pytest.mark.parametrize("form, first, second, last", [
    ("10-K", "Item 1. Business", "Item 1A. Risks", "Item 7. MD&A"),
    ("10-Q", "Item 1. Financial Statements", "Item 2. Management's Discussion and Analysis",
     "Item 4. Controls and Procedures"),
])
def test_rule_3_no_step_back_onto_the_items_own_entry(form, first, second, last):
    """The body's Item 1 after a contents entry of Item 1 alone (a 10-K's first two Item headings,
    Lifetime Brands' rule; a 10-Q's first repeat): the body starts at the body's heading, as in
    version 10, not at the entry."""
    text = "\n".join([first, "Contents line. " * 2, first, "Text one. " * 30, second,
                      "Text two. " * 30, last, "Text three. " * 30, first + " (continued)",
                      "More. " * 30])
    sections = find_sections(text, form)
    assert sections[0].char_start == text.index(first + "\nText one.")
    assert [s.char_start for s in sections[1:3]] == [text.index(second), text.index(last)]


def test_item_1_written_otherwise_is_read():
    """PulteGroup heads its Business "ITEM I. BUSINESS" (0000822416-26-000007, no contents
    found), Herc "ITEM l. BUSINESS" with an "ITEM l. BUSINESS (Continued)" page header on each
    page (0001364479-26-000050): rule 2 reads digits only, rule 3 took the contents for the body
    or rule 5 none, and Item 1 was in no section (Columbia Financial, Healthcare Services, HubSpot,
    Horizon "ITEM1.", Eos "ITEM. 1", FB Financial "ITEM - 1."). Rule 18c (version 11)."""
    sections = contents_fixture("phm-10-K", "10-K")
    assert [s.key for s in sections] == TEN_K_KEYS
    business, risks = sections[0], sections[1]
    assert (business.char_start, len(business.text), risks.char_start) == (5384, 31132, 36517)
    assert business.text.startswith("ITEM I. BUSINESS\nPulteGroup, Inc. is a Michigan")
    assert business.title == "BUSINESS"
    sections = contents_fixture("hri-10-K", "10-K")
    assert [s.key for s in sections] == TEN_K_KEYS
    business, risks = sections[0], sections[1]
    assert (business.char_start, len(business.text), risks.char_start) == (9191, 37739, 46931)
    assert business.text.startswith("ITEM l. BUSINESS\nOur Company\nHerc Holdings")
    assert business.text.count("ITEM l. BUSINESS (Continued)") == 7  # page headers (rule 4)


@pytest.mark.parametrize("line, key", [
    ("ITEM I. BUSINESS", "1"), ("ITEM l. BUSINESS", "1"), ("ITEM1. BUSINESS", "1"),
    ("Items 1.Business", "1"), ("ITEM. 1 BUSINESS", "1"), ("ITEM - 1. Business", "1"),
    ("Item\nI. Business", "1"), ("Item i. Business", "1"), ("İTEM I. BUSINESS", "1"),
    ("ITEM I – BUSINESS", "1"), ("ITEM—I. Business", "1"), ("ITEMS I. BUSINESS", "1"),
    ("ITEM I.BUSINESS", "1"), ("ITEM I . BUSINESS", "1"), ("ITEM I BUSINESS", "1"),
    ("ITEM I. BUSINESS", "1"), ("ITEM I. [RESERVED]", "1"), ("Item 1 Business", "1"),
    ("ITEM I. RISK FACTORS", None), ("Item Il", None), ("Itemized costs", None),
    ("Item I, Part", None), ("ITEM II. PROPERTIES", None), ("ITEM I.", None), ("ITEM I", None),
    ("ITEM L. BUSINESS", None),
    # a list of items (Interparfums' 10-Qs), a comma and one or two digits, a letter, "."
    ("Items 1. Business and Properties, 3. Legal Proceedings", None),
    ("ITEM I. BUSINESS OVERVIEW, 1A. RISK FACTORS", None),
    ("Item I. Business overview, 10. Directors", None), ("ITEM I. BUSINESS OVERVIEW,2. X", None),
    ("ITEM I. BUSINESS AND PROPERTIES, 2025", "1"), ("ITEM I. BUSINESS OVERVIEW, PRODUCTS", "1"),
    ("ITEM I. BUSINESS 2. PROPERTIES", "1"), ("ITEM I. BUSINESS OVERVIEW, 123. X", "1"),
])
def test_rule_18c_lines(line, key):
    text = "\n".join(["Item 3. Legal Proceedings", "None. " * 20, line, "Text. " * 20,
                      "Item 15. Exhibits", "Exhibit list. " * 20])
    assert [s.key for s in find_sections(text, "10-K")] == ["3", *([key] if key else []), "15"]


def test_rule_18c_reads_no_list_of_items():
    """Interparfums' 10-Q for Q1 2026 (0001753926-26-000771) ends Part II with "Items 1. Legal
    Proceedings, 3. Defaults Upon Senior Securities and 4. Mine Safety Disclosures, are omitted
    ...": read by rule 18c as Item 1, it came after Item 5 and cut Item 5 from 479 characters to
    261 (13 of its 10-Qs since 2023). A line naming another item number after a comma is a list,
    no heading: the split is version 10's."""
    sections = contents_fixture("ipar-10-Q", "10-Q")
    assert [s.key for s in sections] == ["I-1", "I-2", "I-3", "I-4", "II-1A", "II-2", "II-5",
                                         "II-6"]
    assert (sections[6].char_start, len(sections[6].text)) == (73941, 479)


def test_rule_18c_leaves_rule_9s_documents_alone():
    """A document read by its titles (rule 9: no Item heading) keeps that reading: an "ITEM I."
    line adds no Item heading to it."""
    text = "\n".join(["BUSINESS", "We make chips. " * 30, "ITEM I. BUSINESS", "More chips. " * 30,
                      "Risk factors", "Risky. " * 30, "Form 10-K Summary", "None."])
    assert [(s.key, s.char_start) for s in find_sections(text, "10-K")] == [
        ("1", 0), ("1A", text.index("Risk factors")), ("16", text.index("Form 10-K"))]
    text = "\n".join(["Item 1A. Risk Factors", "Risky. " * 30, "ITEM I. BUSINESS", "Chips. " * 30])
    assert [s.key for s in find_sections(text, "10-K")] == ["1A", "1"]


def test_a_10ks_item_1_placed_by_its_part_i_heading():
    """BioCardia's 10-K for 2025 (0001437749-26-009587) lists "Item 1. Business" in its contents
    and heads it "PART I. BUSINESS" in the body (Hamilton Insurance "Part I" / "BUSINESS"): the
    Business text, 125,744 characters, was in no section. Rule 15 places a 10-K's item 1 at the
    body's Part I heading (version 11)."""
    sections = contents_fixture("bcda-10-K", "10-K")
    assert [s.key for s in sections] == TEN_K_KEYS[:-1]
    business, risks = sections[0], sections[1]
    assert (business.char_start, len(business.text), risks.char_start) == (9964, 125744, 135709)
    assert business.text.startswith("PART I. BUSINESS\nOverview\nWe are a clinical-stage")
    assert (business.title, business.part) == ("Business", "I")


@pytest.mark.parametrize("head", [["PART I", "BUSINESS"], ["PART I. BUSINESS"],
                                  ["Part I", "Our Business"], ["PART I"]])
def test_rule_15_a_10ks_item_1(head):
    text = "\n".join(["Item 1. Business", "Item 1A. Risk Factors", "Item 7. MD&A", *head,
                      "We make chips. " * 30, "Item 1A. Risk Factors.", "Risky. " * 30,
                      "Item 7. MD&A.", "Sales. " * 30])
    sections = find_sections(text, "10-K")
    assert [(s.key, s.char_start) for s in sections] == [
        ("1", text.index(head[0] + "\n")), ("1A", text.index("Item 1A. Risk Factors.")),
        ("7", text.index("Item 7. MD&A."))]
    assert (sections[0].title, sections[0].part) == ("Business", "I")
    # only by the Part I heading: no entries, no title
    text = text.replace(head[0] + "\n", "")
    assert [s.key for s in find_sections(text, "10-K")] == ["1A", "7"]
