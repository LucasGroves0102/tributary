"""Rule 8 in the service (main.parts): a filing's document and exhibits are parsed on their own, so
a part that can't be split or read loses only itself. Real filings as stored on hermes (recorded
2026-12-03): Sylvamo's 8-K of 2022-03-02 names Item 7.01 only in a sentence (no Item heading rules
2 or 16 read), and Intellia's Q3 2026 release holds 104 "&#11;" (a character lxml refuses). Until
then each lost the whole filing: 208 stored 8-Ks had no sections, their releases included."""

import gzip
from pathlib import Path

import pytest

from filing_parser.main import parts
from filing_parser.sections import parse_document

FIXTURES = Path(__file__).parent / "fixtures" / "parts"


def read(name: str) -> bytes:
    return gzip.decompress((FIXTURES / name).read_bytes())


def test_a_release_outlives_a_document_without_item_headings():
    doc = read("slvm-8-K.htm.gz")
    with pytest.raises(ValueError, match="no Part or Item headings"):
        parse_document(doc, "8-K")
    sections, facts, failed = parts("8-K", doc, [("EX-99.1", "News release",
                                                  read("slvm-8-K-ex-99.1.htm.gz"))])
    assert [s.key for s in sections] == ["EX-99.1"]
    assert sections[0].text.startswith("Exhibit 99.1\n6400 Poplar Ave.\nMemphis, TN 38197")
    assert "Svetogorsk Mill May Curtail" in sections[0].text
    assert facts == []
    assert [(part, str(e)) for part, e in failed] == [("8-K", "no Part or Item headings")]


def test_a_document_outlives_an_unreadable_release():
    sections, _, failed = parts("8-K", read("ntla-8-K.htm.gz"),
                                [("EX-99.1", None, read("ntla-8-K-ex-99.1-vt.htm.gz"))])
    assert [s.key for s in sections] == ["2.02", "9.01"]
    assert [part for part, _ in failed] == ["EX-99.1"]
    assert "XML compatible" in str(failed[0][1])


def test_nothing_readable_is_still_a_skip():
    _, _, failed = parts("8-K", b"<p>No item headings here.</p>",
                         [("EX-99.1", None, b"<div><p>x</p>a&#11;b</div>")])
    assert [part for part, _ in failed] == ["8-K", "EX-99.1"]
