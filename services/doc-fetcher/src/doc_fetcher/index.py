"""Parse an EDGAR filing index page (…-index.htm)."""

import re
from dataclasses import dataclass
from datetime import date

from lxml import html

SEC_BASE = "https://www.sec.gov"
# A press release is typed EX-99.1, EX-99.01 or plain EX-99 (Target, Pfizer, Eaton, Best Buy:
# about 3% of earnings 8-Ks, a few even described "EX-99.1"). Until 2026-12-03 only the numbered
# types were stored, so 8,590 stored earnings 8-Ks had no release.
EXHIBIT = re.compile(r"EX-99(\.\d{1,2})?")
# The exhibits stored with each form: an 8-K's press releases and similar (EX-99.x); a 10-K's
# annual report to shareholders (EX-13), where IBM, Wells Fargo and others print their financial
# statements, Item 8 only pointing to it (the coverage sweep's statements_exhibit, migration 076);
# a 6-K's press release and a 40-F's annual information form, MD&A and statements (EX-99.x,
# migration 095: a 40-F's own document is a cover).
EXHIBITS = {"8-K": EXHIBIT, "10-K": re.compile(r"EX-13(\.\d{1,2})?"), "6-K": EXHIBIT,
            "40-F": EXHIBIT, "40-F/A": EXHIBIT}


@dataclass(frozen=True)
class FilingIndex:
    filed: date
    period_of_report: date | None
    document_name: str
    url: str
    description: str | None = None  # the primary document's, "FORM 6-K"; None when it's the type


def parse_index(raw: bytes, form: str) -> FilingIndex:
    """The primary document is the row whose Type equals the form (sequence 1 in practice)."""
    doc = html.fromstring(raw)
    info = _form_info(doc)
    for tr in doc.xpath("//table[@class='tableFile']//tr[td]"):
        cells = [c.text_content().strip() for c in tr.xpath("./td")]
        hrefs = tr.xpath(".//a/@href")
        if len(cells) >= 4 and cells[3] == form and hrefs:
            href = hrefs[0].removeprefix("/ix?doc=")  # inline-XBRL viewer link
            return FilingIndex(
                filed=date.fromisoformat(info["Filing Date"]),
                period_of_report=(date.fromisoformat(info["Period of Report"])
                                  if "Period of Report" in info else None),
                document_name=href.rsplit("/", 1)[-1],
                url=SEC_BASE + href,
                description=cells[1] if cells[1] and cells[1] != cells[3] else None,
            )
    raise ValueError(f"no {form} document in filing index")


@dataclass(frozen=True)
class Exhibit:
    exhibit_type: str        # "EX-99.1"
    description: str | None  # "PRESS RELEASE"; None when the index just repeats the type
    document_name: str
    url: str


def parse_exhibits(raw: bytes, form: str = "8-K") -> list[Exhibit]:
    """The form's stored HTML exhibits (EXHIBITS: an 8-K's EX-99.x, a 10-K's EX-13), in index
    order; none for another form."""
    pattern = EXHIBITS.get(form)
    if pattern is None:
        return []
    doc = html.fromstring(raw)
    exhibits = []
    for tr in doc.xpath("//table[@class='tableFile']//tr[td]"):
        cells = [c.text_content().strip() for c in tr.xpath("./td")]
        hrefs = tr.xpath(".//a/@href")
        if len(cells) < 4 or not hrefs or not pattern.fullmatch(cells[3]):
            continue
        href = hrefs[0].removeprefix("/ix?doc=")
        if not href.lower().endswith((".htm", ".html")):
            continue
        exhibits.append(Exhibit(
            exhibit_type=cells[3],
            description=cells[1] if cells[1] and cells[1] != cells[3] else None,
            document_name=href.rsplit("/", 1)[-1],
            url=SEC_BASE + href,
        ))
    return exhibits


ITEM = re.compile(r"Item\s+(\d{1,2}\.\d{2})")


def parse_items(raw: bytes) -> frozenset[str]:
    """An 8-K's items from its index page ("Item 2.02: Results of ..." lines), e.g.
    {"2.02", "9.01"}; empty when the page lists none."""
    return frozenset(ITEM.findall(_form_info(html.fromstring(raw)).get("Items", "")))


def index_url(cik: str, accession_no: str) -> str:
    return (f"{SEC_BASE}/Archives/edgar/data/{int(cik)}/{accession_no.replace('-', '')}/"
            f"{accession_no}-index.htm")


def _form_info(doc: html.HtmlElement) -> dict[str, str]:
    """The 'Filing Date', 'Period of Report', ... label/value pairs at the top of the page."""
    info = {}
    for group in doc.xpath("//div[@class='formGrouping']"):
        labels = [e.text_content().strip() for e in group.xpath("./div[@class='infoHead']")]
        values = [e.text_content().strip() for e in group.xpath("./div[@class='info']")]
        info.update(zip(labels, values, strict=False))
    return info
