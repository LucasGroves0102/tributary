"""Parse an EDGAR filing index page (…-index.htm)."""

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from urllib.parse import urljoin

import httpx
from lxml import html
from prometheus_client import Counter

log = logging.getLogger("doc_fetcher.index")

SEC_BASE = "https://www.sec.gov"
# A press release is typed EX-99.1, EX-99.01 or plain EX-99 (Target, Pfizer, Eaton, Best Buy:
# about 3% of earnings 8-Ks, a few even described "EX-99.1"). Until 2026-12-03 only the numbered
# types were stored, so 8,590 stored earnings 8-Ks had no release.
EXHIBIT = re.compile(r"EX-99(\.\d{1,2})?")
# The exhibits stored with each form: an 8-K's press releases and similar (EX-99.x); a 10-K's
# annual report to shareholders (EX-13), where IBM, Wells Fargo and others print their financial
# statements, Item 8 only pointing to it (the coverage sweep's statements_exhibit, migration 076);
# a 6-K's press release; and a 40-F's annual information form, MD&A and statements (migration
# 095: a 40-F's own document is a cover, FORTY_F).
# A 40-F's exhibits are numbered as the filer likes: EX-99.x most often, but EX-1 and EX-2 (Royal
# Bank of Canada, FirstService), EX-1.1 to 1.3 (Pan American Silver) or EX-13.1 to 13.3
# (TransCanada PipeLines), which until 2026-12-03 were never stored: 121 stored 40-Fs held only
# their cover. Every exhibit typed as a section key can be (parser rule 8, ops.section_key_valid:
# "EX-" 1-3 digits, an optional "." and 1-3 digits, an optional letter; or INSTRUCTION) is kept,
# but those typed as consents (EX-23), certifications (EX-31, EX-32) and clawback policies (EX-97).
# CIBC types its 40-F's exhibits by the Form 40-F General Instruction they answer (finding 99, the
# owner's decision 26(c), 2026-12-07): EX-99.B3(A) to EX-99.B3(D), Instruction B.(3), its annual
# information form, statements, MD&A and other pages of its annual report; EX-99.B6(A)(1) and
# (2), B.(6)(a), its certifications; EX-99.D9, D.(9), its auditor's consent. Until then they were
# no section key, so its 12 stored 40-Fs (2015-2026) held only their cover. They are kept as the
# others are (a key since migration 261), but the certifications and consents
# (INSTRUCTION_DROPPED). Its 2015-2021 40-Fs put a dot after the letter (EX-99.B.3(A),
# EX-99.B.6(A)(1), EX-99.D.9): after 261's back-fill on 2026-12-07 those 7 still held their cover
# alone (cover_only), so either spelling is kept or left out alike (a key since migration 270).
# A 6-K's are numbered as freely (finding 176, the final re-survey, 2026-12-06): EX-1 and EX-2
# (Elbit Systems, Loma Negra, Pampa Energía, Deutsche Bank), EX-12.1 and EX-13.1
# (STMicroelectronics), as well as EX-99.x. Until then a 6-K kept EX-99.x alone, so 628 stored
# results 6-Ks at 113 filers held only their cover (with the type's added word and plain EX-99,
# fixed 2026-12-03): Elbit's 49 since 2016, Loma Negra's statements. A 6-K keeps FORTY_F's set.
# "99.B3(A)" or "99.B.3(A)": paragraph (270: a dot after its letter or not), subparagraphs
INSTRUCTION = r"99\.[A-Z]\.?\d{1,2}(?:\([A-Z0-9]\)){0,2}"
INSTRUCTION_DROPPED = r"99\.(?:B\.?6\(A\)|D\.?9)(?:\([A-Z0-9]\)){0,2}"  # certifications, consents
FORTY_F = re.compile(r"EX-(?:(?!(?:23|31|32|97)(?:\.|$))\d{1,3}(\.\d{1,3})?[A-Z]?"
                     rf"|(?!{INSTRUCTION_DROPPED}$){INSTRUCTION})")
# 258: an 8-K/A's and a 6-K/A's, as their originals' (an amended release is an exhibit too)
EXHIBITS = {"8-K": EXHIBIT, "10-K": re.compile(r"EX-13(\.\d{1,2})?"), "6-K": FORTY_F,
            "40-F": FORTY_F, "40-F/A": FORTY_F,
            "10-KT": re.compile(r"EX-13(\.\d{1,2})?"),  # 204: a transition report's, as a 10-K's
            "8-K/A": EXHIBIT, "6-K/A": FORTY_F}
# The exhibits FORTY_F leaves out on purpose: consents, certifications, clawback policies. CIBC's
# 2020 and 2021 40-Fs number a certification with a bare "1", not "(1)" (EX-99.B.6(A)1): no section
# key, so never stored, but the --cover-only run of 2026-12-10 (UTC) counted it as reason "type".
# DROPPED takes a bare number right after a certification's or consent's ")" (BARE_NUMBER); FORTY_F
# is unchanged (INSTRUCTION ends at its last ")", so it takes no such type), and the consent's bare
# number only after a subparagraph: EX-99.D91 reads as paragraph 91, a key FORTY_F keeps.
BARE_NUMBER = r"(?<=\))\d{1,2}"
DROPPED = re.compile(rf"EX-(?:(?:23|31|32|97)(\.\d{{1,3}})?[A-Z]?"
                     rf"|{INSTRUCTION_DROPPED}(?:{BARE_NUMBER})?)")
LEFT_OUT = Counter("tributary_documents_exhibits_left_out_total",
                   "HTML exhibits a stored 6-K's or 40-F's index lists that doc-fetcher didn't"
                   " store (not on purpose): reason type (no section key) or same_type (a second"
                   " exhibit of a type already stored)", ["form", "reason"])
for _form in ("6-K", "6-K/A", "40-F"):  # at 0 from the start, so increase() sees the first
    for _reason in ("type", "same_type"):
        LEFT_OUT.labels(_form, _reason)


@dataclass(frozen=True)
class FilingIndex:
    filed: date
    period_of_report: date | None
    document_name: str
    url: str
    description: str | None = None  # the primary document's, "FORM 6-K"; None when it's the type


TABLE = b"tableFile"  # the index page's document table


def fetch_index(client: httpx.Client, url: str) -> tuple[bytes, str, int]:
    """(page, its URL, requests made): the filing's index page, or where EDGAR's has no document
    table, its -index-headers.html, which lists every document's type and file name. Walmart's
    Q3 FY2027 earnings 8-K (0000104169-26-000168, 59 documents) has an index page that ends in
    "undefined" where the table should be, since 2026-11-19: the crawl skipped it as unusable and
    the live path dropped it. An HTTP error raises."""
    resp = client.get(url)
    resp.raise_for_status()
    if TABLE in resp.content or not url.endswith("-index.htm"):
        return resp.content, url, 1
    headers = url.removesuffix(".htm") + "-headers.html"
    alt = client.get(headers)
    alt.raise_for_status()
    return alt.content, headers, 2


def _rows(raw: bytes, page_url: str | None) -> list[tuple[str, str, str, str]]:
    """(description, type, document name, URL) of each document a page lists: the index page's
    table, or a headers page's <DOCUMENT> blocks (their links are relative to the page)."""
    if TABLE not in raw and b"&lt;DOCUMENT&gt;" in raw:
        out = []
        for block in _HEADER_DOC.findall(raw.decode("latin-1")):
            f = dict(_HEADER_FIELD.findall(block))
            if f.get("TYPE") and f.get("FILENAME"):
                out.append((f.get("DESCRIPTION", ""), f["TYPE"], f["FILENAME"],
                            urljoin(page_url or SEC_BASE, f["FILENAME"])))
        return out
    out = []
    for tr in html.fromstring(raw).xpath("//table[@class='tableFile']//tr[td]"):
        cells = [c.text_content().strip() for c in tr.xpath("./td")]
        hrefs = tr.xpath(".//a/@href")
        if len(cells) >= 4 and hrefs:
            href = hrefs[0].removeprefix("/ix?doc=")  # inline-XBRL viewer link
            out.append((cells[1], cells[3], href.rsplit("/", 1)[-1], urljoin(SEC_BASE, href)))
    return out


_HEADER_DOC = re.compile(r"&lt;DOCUMENT&gt;(.*?)&lt;/DOCUMENT&gt;", re.S)
_HEADER_FIELD = re.compile(r"&lt;(TYPE|SEQUENCE|FILENAME|DESCRIPTION)&gt;([^\r\n<]*)")
_HEADER_DATE = re.compile(r"<(FILING-DATE|PERIOD)>(\d{8})")


def parse_index(raw: bytes, form: str, page_url: str | None = None) -> FilingIndex:
    """The primary document is the row whose Type equals the form (sequence 1 in practice).
    `page_url` resolves a headers page's relative links (fetch_index)."""
    info = _info(raw)
    for description, kind, name, url in _rows(raw, page_url):
        if kind == form:
            return FilingIndex(
                filed=date.fromisoformat(info["Filing Date"]),
                period_of_report=(date.fromisoformat(info["Period of Report"])
                                  if "Period of Report" in info else None),
                document_name=name,
                url=url,
                description=description if description and description != kind else None,
            )
    raise ValueError(f"no {form} document in filing index")


@dataclass(frozen=True)
class Exhibit:
    exhibit_type: str        # "EX-99.1"
    description: str | None  # "PRESS RELEASE"; None when the index just repeats the type
    document_name: str
    url: str


def parse_exhibits(raw: bytes, form: str = "8-K", page_url: str | None = None) -> list[Exhibit]:
    """The form's stored HTML exhibits (EXHIBITS: an 8-K's or 8-K/A's EX-99.x, a 10-K's EX-13, a
    6-K's, 6-K/A's or 40-F's FORTY_F), in index order; none for another form."""
    pattern = EXHIBITS.get(form)
    if pattern is None:
        return []
    return [Exhibit(exhibit_type=kind,
                    description=description if description and description != kind else None,
                    document_name=name, url=url)
            for description, kind, name, url in _typed(_rows(raw, page_url))
            if pattern.fullmatch(kind) and name.lower().endswith((".htm", ".html"))]


def left_out(raw: bytes, form: str, page_url: str | None = None) -> list[tuple[str, str, str]]:
    """(type, document name, reason) of each HTML exhibit a 6-K's or 40-F's index lists that
    parse_exhibits doesn't store, but those DROPPED on purpose: reason "type", a type that is no
    section key (a tender offer's "EX-99.(A)(1)"); "same_type", a second exhibit of a type
    already kept (bronze.filing_exhibits is keyed by type: Novartis types its two reports plain
    "EX-99", the owner's call), a 6-K/A's as a 6-K's. None for another form: an 8-K keeps its
    EX-99.x alone by design."""
    if EXHIBITS.get(form) is not FORTY_F:
        return []
    kept: set[str] = set()
    left = []
    for _, kind, name, _ in _typed(_rows(raw, page_url)):
        if not kind.startswith("EX-") or not name.lower().endswith((".htm", ".html")):
            continue
        if FORTY_F.fullmatch(kind):
            if kind in kept:
                left.append((kind, name, "same_type"))
            kept.add(kind)
        elif not DROPPED.fullmatch(kind):
            left.append((kind, name, "type"))
    return left


def note_left_out(raw: bytes, form: str, page_url: str | None, accession_no: str) -> int:
    """Log and count (LEFT_OUT; alert ExhibitLeftOut) the exhibits left_out names; how many."""
    left = left_out(raw, form, page_url)
    for kind, name, reason in left:
        LEFT_OUT.labels(form, reason).inc()
        log.warning("%s %s: exhibit %s (%s) not stored: %s", form, accession_no, name, kind,
                    reason, extra={"form": form, "accession_no": accession_no})
    return len(left)


HREF = re.compile(rb"""(?i)href\s*=\s*["']([^"'#?]+)["']""")


def linked_files(document: bytes, name: str) -> list[str]:
    """The HTML files a stored document links in its own folder (an href with no "/" or ":"), but
    itself: a 6-K's cover links its exhibits by file name (Elbit's coveresltq320266k.htm links
    esltq320266k.htm, its EX-1). doc-fetcher-exhibits --linked selects by them."""
    own = name.lower()
    return sorted({h.decode("latin-1") for h in HREF.findall(document)
                   if b"/" not in h and b":" not in h
                   and h.lower().endswith((b".htm", b".html"))
                   and h.decode("latin-1").lower() != own})


def _typed(rows: list[tuple[str, str, str, str]]) -> list[tuple[str, str, str, str]]:
    """Each row's type as its first word: CAE's 40-F index types its annual information form
    "EX-99.1 AIF" (0001173382-18-000021)."""
    return [(d, k.split(maxsplit=1)[0] if k.strip() else k, n, u) for d, k, n, u in rows]


ITEM = re.compile(r"Item\s+(\d{1,2}\.\d{2})")


def parse_items(raw: bytes) -> frozenset[str]:
    """An 8-K's items from its index page ("Item 2.02: Results of ..." lines) or headers page
    (<ITEMS>2.02), e.g. {"2.02", "9.01"}; empty when the page lists none."""
    if TABLE not in raw and b"<ITEMS>" in raw:
        return frozenset(re.findall(r"<ITEMS>(\d{1,2}\.\d{2})", raw.decode("latin-1")))
    return frozenset(ITEM.findall(_form_info(html.fromstring(raw)).get("Items", "")))


def index_url(cik: str, accession_no: str) -> str:
    return (f"{SEC_BASE}/Archives/edgar/data/{int(cik)}/{accession_no.replace('-', '')}/"
            f"{accession_no}-index.htm")


def _info(raw: bytes) -> dict[str, str]:
    """'Filing Date' and 'Period of Report' (ISO) from an index page, or a headers page's
    FILING-DATE and PERIOD."""
    if TABLE not in raw and b"&lt;DOCUMENT&gt;" in raw:
        names = {"FILING-DATE": "Filing Date", "PERIOD": "Period of Report"}
        return {names[k]: f"{v[:4]}-{v[4:6]}-{v[6:]}"
                for k, v in _HEADER_DATE.findall(raw.decode("latin-1"))}
    return _form_info(html.fromstring(raw))


def _form_info(doc: html.HtmlElement) -> dict[str, str]:
    """The 'Filing Date', 'Period of Report', ... label/value pairs at the top of the page."""
    info = {}
    for group in doc.xpath("//div[@class='formGrouping']"):
        labels = [e.text_content().strip() for e in group.xpath("./div[@class='infoHead']")]
        values = [e.text_content().strip() for e in group.xpath("./div[@class='info']")]
        info.update(zip(labels, values, strict=False))
    return info


COVER_CHARS = 8_000  # longer, the 6-K's document is its material, not a cover listing it
# Larger, a document's text is counted without a tree first (_text_past): a tree takes several
# times the document (a 59 MB 6-K's took 196 MB and ended the 256 MiB covers job, 2026-12-09 UTC).
COVER_TREE_BYTES = 1_000_000
_BLOCK_END = re.compile(rb"(?i)<(?:br|/p|/div|/tr|/td|/th|/li|/h[1-6]|/table)\b[^>]*>")
_MATERIAL = re.compile(r"(?i)^(?:exhibit index|index to exhibits|exhibits?|exhibit no\.?"
                       r"|material contained in this report)\b")
_ITEM = re.compile(r"(?i)^(?:exhibit\s*(?:no\.?\s*)?)?(?:99(?:\.\d{1,2})?|[ivx]{1,4}\.|\d{1,2}\.)"
                   r"(?:\s|[\u2013\u2014:\-]|$)")
_SIGNATURE = re.compile(r"(?i)^signatures?\b")


class _PastLimit(Exception):
    """The body's text ran past the limit (_BodyText)."""


class _BodyText:
    """An lxml parser target counting the non-space characters of the first body's text, up to its
    end or the first top-level element's, building no tree (the tree leaves out text after a
    "</body>" and a second document after the first). Past the limit it raises _PastLimit, which
    stops the parse."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.chars = 0
        self.depth = 0
        self.body = "before"  # then "in", then "after"

    def start(self, tag: str, attrib: dict[str, str]) -> None:
        self.depth += 1
        if tag == "body" and self.body == "before":
            self.body = "in"

    def end(self, tag: str) -> None:
        self.depth -= 1
        if (self.body == "in" and tag == "body") or self.depth <= 0:
            self.body = "after"

    def data(self, text: str) -> None:
        if self.body == "in":
            self.chars += len("".join(text.split()))
            if self.chars > self.limit:
                raise _PastLimit

    def close(self) -> int:
        return self.chars


def _cover_bytes(raw: bytes, size: int = 1 << 20) -> Iterator[bytes]:
    """_BLOCK_END.sub(b"\\n", raw) in pieces, each cut just after a ">" (the last of about size
    bytes, else the next): a match ends at its only ">", so none spans two pieces and their join
    is the whole substitution."""
    start = 0
    while start < len(raw):
        end = raw.rfind(b">", start, start + size) + 1
        if end <= start:
            end = raw.find(b">", start + size) + 1 or len(raw)
        yield _BLOCK_END.sub(b"\n", raw[start:end])
        start = end


def _text_past(raw: bytes, limit: int) -> bool:
    """Whether the body of cover_material's parse holds more than limit non-space characters of
    text, read without a tree and stopping there. html.fromstring's element is the document's body,
    its one child or the document, so its text holds these, unless libxml2 cut the tree short
    (nesting past 256, a text node over 10 MB): there the text is really over. UTF-32, which the
    parser reads only whole, is left to the tree."""
    if raw[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff", b"<\x00\x00\x00", b"\x00\x00\x00<"):
        return False
    parser = html.HTMLParser(target=_BodyText(limit))
    try:
        for piece in _cover_bytes(raw):
            parser.feed(piece)
        parser.close()
    except _PastLimit:
        return True
    except SyntaxError:  # lxml's XMLSyntaxError: nothing to parse; the tree's parse decides
        return False
    return False


def cover_material(raw: bytes) -> str:
    """What a 6-K's cover says it carries, one item a line (ops.results_cover reads it, 183): the
    lines after its "Exhibit index", "Exhibits", "Exhibit No." or "Material contained in this
    report" heading up to the signatures, else its lines starting "Exhibit 99"; a line starting
    with an exhibit number or "I." starts an item, others continue it. Empty for a document over
    COVER_CHARS characters (it is the material itself, which rules A-C read by name). A document
    over COVER_TREE_BYTES is counted without a tree first, so a long one builds none."""
    if len(raw) > COVER_TREE_BYTES and _text_past(raw, COVER_CHARS):
        return ""
    text = html.fromstring(_BLOCK_END.sub(b"\n", raw) or b"<html/>").text_content()
    lines = [" ".join(line.split()) for line in text.split("\n")]
    lines = [line for line in lines if line]
    if sum(len(line) + 1 for line in lines) > COVER_CHARS:
        return ""
    start = next((i for i, line in enumerate(lines) if _MATERIAL.match(line)), None)
    if start is None:
        return "\n".join(line for line in lines if re.match(r"(?i)^exhibit\s*99", line))
    items: list[str] = []
    for line in lines[start + 1:]:
        if _SIGNATURE.match(line):
            break
        if _ITEM.match(line) or not items:
            items.append(line)
        else:
            items[-1] += " " + line
    return "\n".join(items)

