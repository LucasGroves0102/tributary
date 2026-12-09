"""Invariants over the real stored filings in fixtures/ (filing_parser.invariants): every key one
the form has, every core item present. Rust agrees with Python on these documents
(test_rust_service.py, CI), so a rule both get wrong fails here, not just in production's parser
checks.

cvr-8-K is Chicago Rivet & Machine's 8-K of 2024-07-01 (0001193125-24-173280, from production's
bronze): "Item 7.01Regulation FD Disclosure", the title run into the item number. Before rule 2's
fix (PARSER_VERSION 6) both parsers keyed it "7"; that fails test_every_key_is_one_the_form_has.

stxs-10-Q is Stereotaxis' 10-Q of 2026-11 (0001493152-26-052157): a line in Part II beginning
"Part I, Item 1 of this report" set Part I until rule 4's fix (PARSER_VERSION 10): Part II's items
read I-1A, I-5 and I-6, which fails test_every_key_is_one_the_form_has."""

import gzip
import re
from pathlib import Path

import pytest

from filing_parser import invariants
from filing_parser import sections as rules
from filing_parser.sections import PrintedFact, Section, exhibit_section, parse, parse_document

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATION = Path(__file__).parents[3] / "db" / "migrations" / "095_foreign_filers.sql"


def latest_body(function: str) -> str:
    """The body of the newest migration that replaces this function (095 for both, 261's
    ops.section_key_valid since the owner's decision 26(c), 270's since CIBC's dotted types)."""
    head = f"CREATE OR REPLACE FUNCTION {function}("
    sql = [t for t in (p.read_text() for p in sorted(MIGRATION.parent.glob("*.sql")))
           if head in t][-1]
    body = sql[sql.index(head):]
    return body[:body.index("$$;")]

# every stored filing in fixtures/, with its form
FILINGS = sorted((p.name.removesuffix(".htm.gz"), p.name.split("-", 1)[1].removesuffix(".htm.gz")
                  .removesuffix("-prior").removesuffix("-year-ago"))
                 for p in FIXTURES.glob("*.htm.gz"))


def sections(name: str, form: str):
    return parse(gzip.decompress((FIXTURES / f"{name}.htm.gz").read_bytes()), form)


def test_the_fixtures_cover_every_form():
    assert {form for _, form in FILINGS} == {"8-K", "10-K", "10-Q"}
    assert ("cvr-8-K", "8-K") in FILINGS


@pytest.mark.parametrize(("name", "form"), FILINGS)
def test_every_key_is_one_the_form_has(name, form):
    keys = [s.key for s in sections(name, form)]
    assert keys and invariants.invalid_keys(form, keys) == []


# A known gap, both parsers (production's missing_core_item counts it: 14,882 10-Qs on 2026-11-16):
# Part I Item 1 isn't found when no line starts "Item 1" in the body and its title isn't a line of
# its own there (Molina: "1. Financial Statements"; TriNet: the title only in the contents). Strict:
# a fix that finds it fails these until the marks go.
KNOWN_MISSING = {"moh-10-Q", "tnet-10-Q"}


@pytest.mark.parametrize(("name", "form"), [
    pytest.param(name, form, marks=pytest.mark.xfail(
        strict=True, reason="Part I Item 1 not found without an Item heading (known gap)"))
    if name in KNOWN_MISSING else (name, form) for name, form in FILINGS])
def test_core_items_are_present(name, form):
    assert invariants.missing_core(form, [s.key for s in sections(name, form)]) == []


@pytest.mark.parametrize(("name", "form"), FILINGS)
def test_no_section_is_empty_or_repeated(name, form):
    found = sections(name, form)
    texts = [s.text for s in found]
    assert all(t.strip() for t in texts) and len(set(texts)) == len(texts)


CONTENTS = sorted((p.name.removesuffix(".htm.gz"), p.name.split("-", 1)[1].removesuffix(".htm.gz"))
                  for p in (FIXTURES / "contents").glob("*.htm.gz"))


@pytest.mark.parametrize(("name", "form"), FILINGS + [(f"contents/{n}", f) for n, f in CONTENTS])
def test_no_core_item_is_cut_short(name, form):
    assert invariants.text_between(form, sections(name, form)) == []


def test_text_between_finds_an_item_a_part_line_ended():
    """ServiceNow's 10-K (0001373715-26-000007) as hermes' parser (version 9) split it: Item 1 from
    7,431 to 9,767, ended by a "Part I" page header, and Item 1A from 58,292."""
    def cut(key: str, start: int, end: int) -> Section:
        return Section(key, None, key, "", "x", start, end)
    assert invariants.text_between("10-K", [cut("1", 7431, 9767), cut("1A", 58292, 140751),
                                            cut("1B", 140752, 140820)]) == ["1"]
    assert invariants.text_between("10-K", [cut("1", 7431, 58291), cut("1A", 58292, 140751)]) == []
    assert invariants.text_between("10-K/A", [cut("7", 0, 3000), cut("8", 9000, 9100)]) == []
    assert invariants.text_between("10-K/A", [cut("7", 0, 1000), cut("8", 9000, 9100)]) == ["7"]
    assert invariants.text_between("8-K", [cut("2.02", 0, 10), cut("9.01", 90000, 90100)]) == []


@pytest.mark.parametrize(("name", "form"), FILINGS + [(f"contents/{n}", f) for n, f in CONTENTS])
def test_most_figures_are_in_a_section(name, form):
    raw = gzip.decompress((FIXTURES / f"{name}.htm.gz").read_bytes())
    assert not invariants.figures_outside(form, parse_document(raw, form)[1])


def test_figures_outside_finds_a_contents_read_as_the_body(monkeypatch):
    """Expedia's 10-Q (0001324424-26-000062) as hermes' parser (version 9) split it, before rule
    21: its contents lines were the sections and 474 of its 474 printed facts (dei aside) in
    none."""
    raw = gzip.decompress((FIXTURES / "contents" / "expe-10-Q.htm.gz").read_bytes())
    monkeypatch.setattr(rules, "_part_line_items", lambda text, headings: [])
    facts = parse_document(raw, "10-Q")[1]
    assert sum(f.section is None for f in facts if not f.concept.startswith("dei:")) == 474
    assert invariants.figures_outside("10-Q", facts)
    assert invariants.figures_outside("10-Q/A", facts)
    assert invariants.figures_outside("20-F", facts)  # 211: a cross-reference index layout
    assert not invariants.figures_outside("8-K", facts)
    assert not invariants.figures_outside("6-K", facts)

    def fact(concept: str, section: str | None) -> PrintedFact:
        return PrintedFact(section, concept, "c1", None, None, None, "2026-09-30", None, None,
                           None, None, "1", 0, 1)
    out, dei = [fact("us-gaap:Revenues", None)] * 50, [fact("dei:EntityName", "I-1")] * 60
    assert invariants.figures_outside("10-K", out + dei)  # dei's aside
    assert not invariants.figures_outside("10-K", out[:49])  # under 50
    assert not invariants.figures_outside("10-K", out + [fact("us-gaap:Revenues", "8")] * 50)


def test_cover_only_finds_a_40f_stored_as_its_cover():
    """Royal Bank of Canada's 40-F (0001193125-26-485878) as stored before doc-fetcher kept its
    EX-1 and EX-2: one section, its cover, 14,023 characters."""
    def cut(key: str, chars: int) -> Section:
        return Section(key, None, key, "", "x" * chars, 0, chars)
    assert invariants.cover_only("40-F", [cut("40-F", 14_023)])
    assert invariants.cover_only("40-F", [cut("40-F", 14_023), cut("EX-99.1", 35_976)])
    assert not invariants.cover_only("40-F", [cut("40-F", 14_023), cut("EX-1", 35_977)])
    assert not invariants.cover_only("40-F/A", [cut("40-F", 3_000)])
    assert not invariants.cover_only("6-K", [cut("6-K", 3_000)])


def test_cover_only_is_the_databases():
    """ops.check_sections' cover_only (211; 258's body, the latest) uses the same threshold and
    form."""
    sql = (MIGRATION.parent / "258_current_report_amendments.sql").read_text()
    assert f"WHERE d.form = '40-F' AND c.chars < {invariants.COVER_CHARS}" in sql


def test_figures_outside_is_the_databases():
    """ops.check_sections' figures_outside (210; 211 adds 20-Fs; 258's body, the latest) uses the
    same threshold, share and forms."""
    sql = (MIGRATION.parent / "258_current_report_amendments.sql").read_text()
    assert f"AND c.facts >= {invariants.FIGURES_MIN} AND c.outside * 2 > c.facts" in sql
    assert "WHERE f->>'c' NOT LIKE 'dei:%'" in sql
    assert ("WHERE (d.form LIKE '10-K%' OR d.form LIKE '10-Q%' OR d.form LIKE '20-F%')"
            in sql)


def test_text_between_is_the_databases():
    """ops.check_sections' text_between (199) uses the same thresholds and core items."""
    sql = (MIGRATION.parent / "199_listed_items.sql").read_text()
    gap, times = invariants.GAP_CHARS, invariants.GAP_TIMES
    assert f"WHERE g.gap > {gap} AND g.gap > {times} * g.chars" in sql
    core = {f: "ARRAY[" + ", ".join(f"'{k}'" for k in keys) + "]"
            for f, keys in invariants.CORE_KEYS.items()}
    assert f"THEN {core['10-K']}" in sql and f"ELSE {core['10-Q']} END" in sql


def test_the_run_on_item_is_7_01():
    assert [s.key for s in sections("cvr-8-K", "8-K")] == ["7.01"]


def test_the_rules_catch_what_the_parity_tests_missed():
    assert not invariants.valid_key("8-K", "7")       # "Item 7.01Regulation" before rule 2's fix
    assert not invariants.valid_key("10-Q", "I-6")    # a Part II item read as Part I
    assert not invariants.valid_key("10-K", "5.02")   # an 8-K item quoted in Item 9B
    assert invariants.valid_key("10-K", "4A") and invariants.valid_key("10-K/A", "9C")
    assert invariants.valid_key("8-K", "EX-99.1") and invariants.valid_key("8-K/A", "5.07")
    assert not invariants.valid_key("8-K", "EX-99.1 PRESS")
    assert invariants.valid_key("20-F", "3.D") and invariants.valid_key("20-F/A", "16K")
    assert not invariants.valid_key("20-F", "5A") and not invariants.valid_key("20-F", "3D")
    assert invariants.valid_key("6-K", "6-K") and invariants.valid_key("40-F/A", "40-F")
    assert invariants.valid_key("40-F", "EX-99.2") and not invariants.valid_key("6-K", "1")
    assert invariants.valid_key("F-4", "anything")
    assert invariants.missing_core("20-F", ["3", "4", "5"]) == ["3.D", "18"]
    assert invariants.missing_core("20-F", ["20-F"]) == []
    assert invariants.missing_core("20-F/A", ["1"]) == []
    assert invariants.missing_core("10-K", ["1", "7"]) == ["1A", "8"]
    assert invariants.missing_core("10-K/A", []) == []
    assert invariants.missing_core("10-Q", ["II-1"]) == ["I-1", "I-2"]
    exhibit = exhibit_section("EX-99.1", "Press release", b"<p>Revenue grew.</p>")
    assert invariants.valid_key("8-K", exhibit.key)


def test_a_40f_exhibit_typed_by_its_general_instruction_is_a_key():
    """CIBC's 40-F (0001193125-26-485997) types its annual information form "EX-99.B3(A)" (Form
    40-F General Instruction B.(3)(a)): rule 8 keys the exhibit by its type, a key the form has
    since the owner's decision 26(c) (migration 261), as its certifications' type would be."""
    exhibit = exhibit_section("EX-99.B3(A)", "ANNUAL INFORMATION FORM",
                              b"<p>Annual Information Form</p>")
    assert (exhibit.key, exhibit.item, exhibit.title) == (
        "EX-99.B3(A)", "99.B3(A)", "ANNUAL INFORMATION FORM")
    assert exhibit_section("EX-99.B3(B)", None, b"<p>Statements</p>").title == "Exhibit 99.B3(B)"
    assert invariants.valid_key("40-F", exhibit.key)
    assert invariants.valid_key("6-K", "EX-99.B6(A)(1)")
    assert invariants.valid_key("40-F", "EX-99.D9")
    for key in ("EX-99.(A)(1)", "EX-99.B3(AA)", "EX-99.B3(A)(1)(2)", "EX-98.B3(A)", "EX-99.B3(a)"):
        assert not invariants.valid_key("40-F", key), key
    assert "|99\\.[A-Z]" in latest_body("ops.section_key_valid")  # the newest migration's


def test_an_instruction_key_with_a_dot_after_its_letter_is_a_key():
    """CIBC's 2015-2021 40-Fs type the same exhibits with a dot after the paragraph's letter:
    "EX-99.B.3(A)" to "(D)", certifications "EX-99.B.6(A)(1)", consent "EX-99.D.9" (migration
    270). Rule 8 keys each by its type, as filed; one dot only, right after the letter. The
    longest such key is 16 characters, the Query API's and web route's section key limit."""
    exhibit = exhibit_section("EX-99.B.3(A)", "ANNUAL INFORMATION FORM",
                              b"<p>Annual Information Form</p>")
    assert (exhibit.key, exhibit.item, exhibit.title) == (
        "EX-99.B.3(A)", "99.B.3(A)", "ANNUAL INFORMATION FORM")
    assert exhibit_section("EX-99.B.3(D)", None, b"<p>Other pages</p>").title == \
        "Exhibit 99.B.3(D)"
    for key in ("EX-99.B.3(A)", "EX-99.B.3(D)", "EX-99.B.6(A)(1)", "EX-99.D.9",
                "EX-99.B.10(A)(1)"):
        assert invariants.valid_key("40-F", key) and invariants.valid_key("6-K", key), key
    assert len("EX-99.B.10(A)(1)") == 16
    for key in ("EX-99.B..3(A)", "EX-99.B3.(A)", "EX-99.B.3.(A)", "EX-99.B.(3)", "EX-99..B3(A)",
                "EX-99.B.3(A)(1)(2)", "EX-99.B.", "EX-99.B.3(a)", "EX-98.B.3(A)"):
        assert not invariants.valid_key("40-F", key), key
    assert "99\\.[A-Z]\\.?[0-9]" in latest_body("ops.section_key_valid")  # 270's


def test_the_patterns_are_the_databases():
    """ops.section_key_valid (095, 261, 270) and ops.core_section_keys (095) say the same,
    pattern for pattern, in the newest migration that replaces each."""
    body = latest_body("ops.section_key_valid")
    found = dict(re.findall(r"WHEN p_form ~ '\^([0-9A-Z-]+)' THEN p_key ~ '([^']+)'", body))
    assert found == invariants.KEY_PATTERNS
    assert re.search(r"THEN p_key ~ '([^']+)'", body).group(1) == invariants.EXHIBIT
    core = latest_body("ops.core_section_keys")
    assert {form: tuple(re.findall(r"'([0-9A-Z.-]+)'", keys)) for form, keys in
            re.findall(r"WHEN '([0-9A-Z-]+)' THEN ARRAY\[([^\]]+)\]", core)} == \
        invariants.CORE_KEYS
