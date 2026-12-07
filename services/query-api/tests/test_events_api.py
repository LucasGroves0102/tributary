"""/v1/companies/{id}/events and /earnings with fake layers: filings tier checked first, the
quarter and event rules of query_api/events.py, shapes. Store rows mirror Store's (real 8-K
items and release texts of Vertiv and Deckers, fixtures/releases)."""

import gzip
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from query_api.app import create_app
from query_api.events import (
    affects,
    assign_releases,
    excerpt,
    excerpt_section,
    foreign_periods,
    items_of,
    material,
    next_quarter_end,
    opening,
    periods,
    quarter_end_before,
    release_section,
)

from .conftest import SECRET
from .test_api import NVDA, FakeAuthorizer

VRT = "0001674101"
DECK = "0000910521"
GRANTS = {"bob": {VRT: {"financials", "filings"}, DECK: {"financials", "filings"}},
          "alice": {VRT: {"financials"}, DECK: {"financials"}}}
FIXTURES = Path(__file__).parent / "fixtures"
RELEASES = FIXTURES / "releases"


def report(acc, form, filed, end):
    return {"accession_no": acc, "form": form, "filing_date": filed, "period_end": end}


def eight_k(acc, filed, items, event=None, form="8-K", cik=VRT, parsed=None):
    return {"accession_no": acc, "cik": cik, "form": form, "filing_date": filed,
            "accepted_at": datetime(filed.year, filed.month, filed.day, 20, 5, tzinfo=UTC),
            "report_date": event or filed, "primary_document": "d.htm",
            "items": items, "parsed_items": parsed}


def section(key, head, title=None, chars=None, start=0, url="https://www.sec.gov/x.htm"):
    return {"section_key": key, "title": title, "head": head, "chars": chars or len(head),
            "char_start": start, "char_end": start + (chars or len(head)), "document_url": url}


# Vertiv on 2026-11-08 (hermes): its 10-Q for Sep 30 and the 8-Ks after it
VRT_REPORTS = [report("0001628280-26-067893", "10-Q", date(2026, 10, 28), date(2026, 9, 30)),
               report("0001628280-26-050609", "10-Q", date(2026, 7, 29), date(2026, 6, 30)),
               report("0001628280-26-030000", "10-K", date(2026, 2, 12), date(2025, 12, 31))]
UIG = "0001628280-26-067393"
VRT_8KS = [
    eight_k("0001628280-26-067707", date(2026, 10, 28), ["2.02", "7.01", "9.01"]),
    eight_k(UIG, date(2026, 10, 27), ["2.01", "7.01", "9.01"]),
    eight_k("0001628280-26-067127", date(2026, 10, 26), ["7.01", "9.01"]),
    eight_k("0001193125-26-379306", date(2026, 9, 2), ["1.01", "7.01", "9.01"],
            event=date(2026, 9, 1)),
    eight_k("0001628280-26-050323", date(2026, 7, 29), ["2.02", "7.01", "9.01"]),
]
UIG_TEXT = ("On October 27, 2026, Vertiv Holdings Co completed its previously announced "
            "acquisition of UIG for approximately $1.45 billion in cash, subject to customary "
            "adjustments, plus contingent consideration of up to $1.15 billion. The acquisition "
            "was funded with cash on hand. Additional details are set out in the press release "
            "furnished as Exhibit 99.1 to this Current Report on Form 8-K, which is incorporated "
            "herein by reference.")


class Store:
    def __init__(self, reports=VRT_REPORTS, rows=VRT_8KS, heads=None, texts=None, tables=None,
                 foreign=(), sixks=()):
        self.reports, self.rows = reports, rows
        self.foreign, self.sixks = list(foreign), list(sixks)
        self.heads = heads if heads is not None else {
            UIG: [section("2.01", UIG_TEXT, "Completion of Acquisition", start=1200),
                  section("7.01", "On October 27, 2026, Vertiv issued a press release."),
                  section("EX-99.1", "Vertiv Completes Acquisition of UIG", "PRESS RELEASE")],
            "0001628280-26-067707": [section("2.02", "On October 28, 2026, Vertiv reported."),
                                     section("EX-99.1", "", "Exhibit 99.1", chars=39984)],
        }
        self.texts = texts or {}
        self.tables = tables or {}
        self.calls = []

    def periodic_reports(self, user_id, company_id):
        self.calls.append(("periodic_reports", company_id))
        return self.reports

    def company_8ks(self, user_id, company_id, since):
        self.calls.append(("company_8ks", company_id, since))
        return [r for r in self.rows if r["filing_date"] >= since]

    def foreign_reports(self, user_id, company_id):
        self.calls.append(("foreign_reports", company_id))
        return self.foreign

    def results_6ks(self, user_id, company_id, since):
        self.calls.append(("results_6ks", company_id, since))
        return [r for r in self.sixks if r["filing_date"] >= since]

    def section_heads(self, user_id, company_id, accessions, head_chars):
        self.calls.append(("section_heads", company_id, tuple(accessions), head_chars))
        return {a: [{**s, "head": s["head"][:head_chars]} for s in self.heads.get(a, [])]
                for a in accessions if a in self.heads}

    def section_texts(self, user_id, company_id, wanted):
        self.calls.append(("section_texts", company_id, tuple(wanted)))
        return {w: self.texts[w] for w in wanted if w in self.texts}

    def release_tables(self, user_id, company_id, wanted):
        self.calls.append(("release_tables", company_id, tuple(wanted)))
        return {w: self.tables[w] for w in wanted if w in self.tables}


def client(store, today=date(2026, 11, 8)):
    c = TestClient(create_app(FakeAuthorizer(GRANTS), store, SECRET, today=lambda: today))
    c.store = store  # type: ignore[attr-defined]
    return c


# --- rules ------------------------------------------------------------------------------------

def test_items_come_from_the_index_else_the_parsed_headings():
    assert items_of({"items": ["2.02", "9.01"], "parsed_items": ["2.02"]}) == (["2.02", "9.01"],
                                                                             "index")
    assert items_of({"items": None, "parsed_items": ["2.02", "EX-99.1", "9.01"]}) == (
        ["2.02", "9.01"], "parsed")
    assert items_of({"items": None, "parsed_items": None}) == ([], None)


def test_routine_filings_are_not_material():
    assert not material(["5.07"]) and not material(["9.01"]) and not material(["5.07", "9.01"])
    assert material(["5.07", "8.01"]) and material(["7.01", "9.01"]) and material([])


def test_what_an_event_after_the_quarter_end_affects():
    end = date(2026, 9, 30)
    assert affects(["2.01", "7.01", "9.01"], "8-K", date(2026, 10, 27), end) == [
        "cash", "long_term_debt", "net_debt", "total_assets"]
    assert affects(["1.01", "2.03"], "8-K", date(2026, 10, 2), end) == [
        "long_term_debt", "net_debt", "debt_to_equity", "cash"]
    assert affects(["4.02", "2.03"], "8-K", date(2026, 10, 2), end) == ["*"]
    assert affects(["2.01"], "8-K/A", date(2026, 10, 27), end) == []  # an amendment
    assert affects(["2.03"], "8-K", date(2026, 9, 29), end) == []  # in that balance sheet
    assert affects(["5.02", "7.01"], "8-K", date(2026, 10, 2), end) == []


def test_the_press_release_is_the_lowest_ex99():
    assert release_section(["2.02", "9.01", "EX-99.2", "EX-99.1"]) == "EX-99.1"
    assert release_section(["2.02", "EX-99.01", "EX-99.02"]) == "EX-99.01"
    assert release_section(["2.02", "9.01"]) == "2.02"
    assert release_section(["8.01", "EX-10.1"]) is None


@pytest.mark.parametrize("end,expected", [
    (date(2026, 9, 30), date(2026, 12, 31)), (date(2026, 6, 30), date(2026, 9, 30)),
    (date(2026, 11, 30), date(2027, 2, 28)), (date(2026, 2, 28), date(2026, 5, 31)),
    (date(2026, 7, 26), date(2026, 10, 25)),  # a 52/53-week year: + 91 days
])
def test_next_quarter_end(end, expected):
    assert next_quarter_end(end) == expected


@pytest.mark.parametrize("head,item,words", [
    # real 8-K item sections (hermes, 2026-11-08): heading, title lines, then the item's own words
    ("Item 2.03\nCreation of a Direct Financial Obligation\nThe information set forth in Item 1.01",
     "2.03", "The information set forth"),
    ("Item 8.01\nOther Events.\nBoard Approval of Forward Stock Split and Authorized Share"
     " Increase\nOn July 9, 2024, the board of directors", "8.01", "On July 9, 2024"),
    ("Item 5.02\nDeparture of Directors or Certain Officers; Election of Directors; Appointment of "
     "Certain Officers; Compensatory Arrangements of Certain Officers.\nThe Board appointed",
     "5.02", "The Board appointed"),
    ("Item 2.02 Results of Operations and Financial Condition.\nOn August 28, 2024, NVIDIA",
     "2.02", "On August 28, 2024"),
    ("Item 7.01\nRegulation FD Disclosure.**\nOn May 22, 2025, the Company issued", "7.01",
     "On May 22, 2025"),
    ("On October 27, 2026, Vertiv completed", "2.01", "On October 27, 2026"),  # no heading
])
def test_an_excerpt_starts_after_the_items_heading(head, item, words):
    assert head[opening(head, item):].startswith(words)


def test_an_item_that_only_points_to_another_gives_way():
    """NVIDIA's 2026-08-17 8-K: its Item 2.03 says only that Item 1.01 is incorporated by
    reference; the excerpt quotes Item 1.01 instead."""
    secs = [section("2.03", "Item 2.03. Creation of a Direct Financial Obligation\nThe information"
                            " set forth in Item 1.01 above is hereby incorporated by reference into"
                            " this Item 2.03.\n"),
            section("1.01", "Item 1.01 Entry into a Material Definitive Agreement.\nOn August 17,"
                            " 2026, NVIDIA issued $10.0 billion of senior notes.\n")]
    quoted, start = excerpt_section(["1.01", "2.03", "7.01"], secs)
    assert quoted["section_key"] == "1.01"
    assert quoted["head"][start:].startswith("On August 17, 2026, NVIDIA issued")
    only, start = excerpt_section(["2.03"], secs[:1])  # nothing else: the pointer it is
    assert only["section_key"] == "2.03" and only["head"][start:].startswith("The information")
    assert excerpt_section(["8.01"], []) == (None, 0)


def test_excerpt_cuts_at_a_sentence():
    assert len(UIG_TEXT) > 400
    assert excerpt(UIG_TEXT) == UIG_TEXT[:UIG_TEXT.index("cash on hand.") + 13]
    assert excerpt("short text") == "short text"
    assert excerpt("word " * 200).endswith("word …")


def deck(filed_10q: date | None):
    reports = [report("0000910521-26-000022", "10-Q", date(2026, 7, 30), date(2026, 6, 30))]
    if filed_10q:
        reports.insert(0, report("0001628280-26-068116", "10-Q", filed_10q, date(2026, 9, 30)))
    releases = [eight_k("0000910521-26-000028", date(2026, 10, 22), ["2.02"], cik=DECK),
                eight_k("0000910521-26-000015", date(2026, 7, 23), ["2.02"], cik=DECK)]
    return reports, releases


def test_a_release_before_its_10q_reports_an_estimated_quarter():
    """Deckers on 2026-10-23: the Q2 release is out, its 10-Q isn't."""
    reports, releases = deck(None)
    quarters = periods(reports, releases)
    assign_releases(quarters, releases)
    assert [(q["period_end"], q["estimated"]) for q in quarters[:2]] == [
        (date(2026, 9, 30), True), (date(2026, 6, 30), False)]
    assert quarters[0]["release_row"]["accession_no"] == "0000910521-26-000028"
    assert quarters[1]["release_row"]["accession_no"] == "0000910521-26-000015"


def test_once_the_10q_is_filed_the_quarter_is_reported():
    reports, releases = deck(date(2026, 10, 29))
    quarters = periods(reports, releases)
    assign_releases(quarters, releases)
    assert quarters[0]["period_end"] == date(2026, 9, 30) and not quarters[0]["estimated"]
    assert quarters[0]["release_row"]["accession_no"] == "0000910521-26-000028"


def test_of_several_releases_the_last_before_the_report_is_shown():
    reports = [report("r-q3", "10-Q", date(2026, 11, 5), date(2026, 9, 30))]
    pre = eight_k("pre", date(2026, 10, 10), ["2.02"])  # a pre-announcement
    full = eight_k("full", date(2026, 11, 4), ["2.02", "9.01"])
    after = eight_k("after", date(2026, 11, 20), ["2.02", "7.01"])  # after the 10-Q
    quarters = periods(reports, [pre, full, after])
    assign_releases(quarters, [pre, full, after])
    assert quarters[0]["release_row"]["accession_no"] == "full"
    assert [r["accession_no"] for r in quarters[0]["others"]] == ["pre", "after"]


def test_a_release_long_after_any_quarter_end_is_left_out():
    reports = [report("r", "10-Q", date(2025, 5, 1), date(2025, 3, 31))]
    late = eight_k("late", date(2026, 3, 1), ["2.02"])
    quarters = periods(reports, [late])
    assign_releases(quarters, [late])
    assert all(q.get("release_row") is None for q in quarters)


# --- routes -----------------------------------------------------------------------------------

@pytest.mark.parametrize("route", ["events", "earnings"])
def test_filings_tier_is_checked_before_the_store(token, route):
    store = Store()
    r = client(store).get(f"/v1/companies/{VRT}/{route}", headers=token("alice"))
    assert r.status_code == 403 and store.calls == []
    r = client(store).get(f"/v1/companies/{NVDA}/{route}", headers=token("bob"))
    assert r.status_code == 403 and store.calls == []


def test_events_since_the_last_report_flag_the_figures_they_make_stale(token):
    """Tester 1's case: the UIG acquisition closed after Vertiv's Sep 30 balance sheet."""
    store = Store()
    body = client(store).get(f"/v1/companies/{VRT}/events", headers=token("bob")).json()
    assert body["since"] == "2026-09-30" and body["window"] == "since_report"
    assert body["latest_report"] == {"accession_no": "0001628280-26-067893", "form": "10-Q",
                                     "filed": "2026-10-28", "period_end": "2026-09-30"}
    assert ("company_8ks", VRT, date(2026, 10, 1)) in store.calls
    assert [e["filed"] for e in body["events"]] == ["2026-10-28", "2026-10-27", "2026-10-26"]
    uig = body["events"][1]
    assert [i["item"] for i in uig["items"]] == ["2.01", "7.01", "9.01"]
    assert uig["items"][0] == {"item": "2.01", "kind": "deal",
                               "title": "Completion of Acquisition or Disposition of Assets"}
    assert uig["items_from"] == "index" and uig["material"] and not uig["amendment"]
    assert uig["affects"] == ["cash", "long_term_debt", "net_debt", "total_assets"]
    assert uig["excerpt"]["item"] == "2.01"
    assert uig["excerpt"]["text"].endswith("funded with cash on hand.")
    assert uig["excerpt"]["citation"] == {
        "accession_no": UIG, "form": "8-K", "filed": "2026-10-27",
        "filing_url": "https://www.sec.gov/Archives/edgar/data/1674101/000162828026067393/",
        "section_key": "2.01", "document_url": "https://www.sec.gov/x.htm",
        "char_start": 1200, "char_end": 1200 + len(UIG_TEXT)}
    assert uig["release"] == {"section_key": "EX-99.1", "title": "PRESS RELEASE"}
    assert body["stale"] == [{"metric": m, "as_of": "2026-09-30", "events": [UIG]}
                             for m in ("cash", "long_term_debt", "net_debt", "total_assets")]
    # the earnings release and the Reg FD 8-K change no figure
    assert body["events"][0]["affects"] == [] and body["events"][2]["affects"] == []
    assert body["events"][2]["excerpt"] is None and not body["events"][2]["sections_available"]


def test_a_reg_fd_8k_announcing_a_closed_acquisition_flags_like_2_01(token):
    """F1b: Vertiv's 8-K of Oct 26, 2026 is Item 7.01 only; its press release says the KES
    acquisition is complete, so it flags 2.01's figures and quotes the words that did it. The
    earnings release (2.02 + 7.01) beside it is never read."""
    kes = json.loads((FIXTURES / "announcements" / "vrt-2026-10-26-kes-completed.json")
                     .read_text())
    heads = Store().heads | {kes["accession_no"]: [
        section(k, h, start=500 * i) for i, (k, h) in enumerate(kes["heads"].items())]}
    body = client(Store(heads=heads)).get(f"/v1/companies/{VRT}/events",
                                          headers=token("bob")).json()
    release, uig, event = body["events"][:3]
    assert event["accession_no"] == kes["accession_no"]
    assert [i["item"] for i in event["items"]] == ["7.01", "9.01"]
    assert event["affects"] == ["cash", "long_term_debt", "net_debt", "total_assets"]
    [a] = event["announced"]
    assert (a["kind"], a["item"], a["section_key"], a["words"]) == (
        "deal", "7.01", "EX-99.1", "Completes Acquisition")
    assert a["sentence"].startswith("Vertiv Completes Acquisition of King Environmental")
    head = kes["heads"]["EX-99.1"]
    assert a["citation"]["section_key"] == "EX-99.1"
    assert a["citation"]["char_start"] == 500  # the section's start + the sentence's offset
    assert a["citation"]["char_end"] == 500 + head.index("\n")
    assert body["stale"][0] == {"metric": "cash", "as_of": "2026-09-30",
                                "events": [UIG, kes["accession_no"]]}
    assert release["announced"] == [] and release["affects"] == []
    assert uig["announced"] == []  # 2.01 already flags it
    assert "7.01 or 8.01" in body["method"]


def test_an_announcement_before_the_period_end_flags_nothing(token):
    kes = json.loads((FIXTURES / "announcements" / "vrt-2026-10-26-kes-completed.json")
                     .read_text())
    rows = [eight_k(kes["accession_no"], date(2026, 9, 28), ["7.01", "9.01"])]
    heads = {kes["accession_no"]: [section(k, h) for k, h in kes["heads"].items()]}
    store = Store(reports=VRT_REPORTS, rows=rows, heads=heads)
    store.company_8ks = lambda user_id, company_id, since: rows  # type: ignore[method-assign]
    body = client(store).get(f"/v1/companies/{VRT}/events", headers=token("bob")).json()
    [event] = body["events"]
    assert event["affects"] == [] and event["announced"] == [] and body["stale"] == []


def test_events_without_a_recent_report_cover_the_last_400_days(token):
    old = [report("r", "10-K", date(2024, 3, 1), date(2023, 12, 31))]
    store = Store(reports=old, rows=[])
    body = client(store).get(f"/v1/companies/{VRT}/events", headers=token("bob")).json()
    assert body["window"] == "recent" and body["since"] == "2025-10-04"
    assert body["events"] == [] and body["stale"] == []
    assert ("company_8ks", VRT, date(2025, 10, 5)) in store.calls


def test_events_too_new_for_the_index_use_the_parsed_items(token):
    rows = [eight_k("0001628280-26-070001", date(2026, 11, 6), None,
                    parsed=["2.03", "9.01", "EX-99.1"])]
    store = Store(rows=rows, heads={})
    body = client(store).get(f"/v1/companies/{VRT}/events", headers=token("bob")).json()
    [event] = body["events"]
    assert event["items_from"] == "parsed"
    assert [i["item"] for i in event["items"]] == ["2.03", "9.01"]
    assert event["affects"] == ["long_term_debt", "net_debt", "debt_to_equity", "cash"]


def test_earnings_quotes_the_release_with_offsets_into_it(token):
    text = (RELEASES / "deck-2026-10-22-ex99-1.txt").read_text(encoding="utf-8")
    acc = "0000910521-26-000028"
    reports, releases = deck(date(2026, 10, 29))
    store = Store(reports=reports, rows=releases, heads={
        acc: [section("2.02", "Results"), section("EX-99.1", "", "Exhibit 99.1",
                                                    chars=len(text))]},
        texts={(acc, "EX-99.1"): text})
    body = client(store).get(f"/v1/companies/{DECK}/earnings?quarters=2",
                             headers=token("bob")).json()
    latest, prior = body["quarters"]
    assert latest["period_end"] == "2026-09-30" and not latest["estimated"]
    assert latest["report"] == {"accession_no": "0001628280-26-068116", "form": "10-Q",
                                "filed": "2026-10-29"}
    assert latest["release"]["accession_no"] == acc
    assert latest["release"]["section_key"] == "EX-99.1"
    assert [i["item"] for i in latest["release"]["items"]] == ["2.02"]
    [outlook] = latest["outlook"]
    cite = outlook["citation"]
    assert cite["section_key"] == "EX-99.1" and cite["accession_no"] == acc
    assert text[cite["char_start"]:cite["char_end"]].startswith("Full Fiscal Year 2027 Outlook")
    assert "$7.80 to $7.95" in outlook["text"]
    [note] = latest["adjustments"]
    assert note["kind"] == "note" and "$46.0 million" in note["text"]
    assert latest["headline"]["text"].startswith("DECKERS BRANDS REPORTS SECOND QUARTER")
    # the July release: its text wasn't read here, so nothing is quoted, and it says which
    assert prior["release"]["accession_no"] == "0000910521-26-000015"
    assert prior["outlook"] == [] and prior["headline"] is None
    assert ("section_texts", DECK, ((acc, "EX-99.1"),)) in store.calls
    assert "No beat or miss" in body["method"]


def test_earnings_tables_are_asked_for_and_give_the_quoted_tables_as_grids(token):
    """Parser v7: with tables=true, outlook and reconciliation passages that quote a stored table
    carry `parts` (lines, and the table as a grid); without it the answer is as before (the
    agent's get_earnings_release never asks)."""
    acc = "0001628280-26-067707"
    text = (RELEASES / "vrt-2026-10-28-ex99-1.txt").read_text(encoding="utf-8")
    tables = json.loads(gzip.decompress(
        (RELEASES / "vrt-2026-10-28-ex99-1.tables.json.gz").read_bytes()))
    store = Store(texts={(acc, "EX-99.1"): text}, tables={(acc, "EX-99.1"): tables})
    url = f"/v1/companies/{VRT}/earnings?quarters=1"
    plain = client(store).get(url, headers=token("bob")).json()
    [quarter] = plain["quarters"]
    assert quarter["release"]["accession_no"] == acc
    assert not any("parts" in p for p in quarter["outlook"] + quarter["adjustments"])
    assert not any(c[0] == "release_tables" for c in store.calls)

    body = client(store).get(f"{url}&tables=true", headers=token("bob")).json()
    [q] = body["quarters"]
    assert ("release_tables", VRT, ((acc, "EX-99.1"),)) in store.calls
    with_parts = [p["heading"] for p in q["outlook"] if "parts" in p]
    assert with_parts == ["Fourth Quarter 2026 Guidance", "Full Year 2026 Guidance"]
    guidance = next(p for p in q["outlook"] if "parts" in p)
    [part] = [x for x in guidance["parts"] if "table" in x]
    assert part["table"]["columns"] == 2
    assert part["table"]["body"][0] == [{"text": "Net sales", "col": 0, "span": 1},
                                        {"text": "$4,313M - $4,513M", "col": 1, "span": 1}]
    # the same passage otherwise: text, offsets and citation unchanged
    assert {k: v for k, v in guidance.items() if k != "parts"} in quarter["outlook"]
    assert all("parts" in a for a in q["adjustments"] if a["kind"] == "reconciliation"
               and a["heading"] != "Reconciliation of GAAP and non-GAAP Financial Measures")
    assert not any("parts" in a for a in q["adjustments"] if a["kind"] == "note")
    assert not {"rows", "sections"} & keys(q)  # what the agent's verify.py reads as figures


def keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in keys(v)}
    return set()


def test_a_quarter_without_a_release_says_so(token):
    store = Store(reports=VRT_REPORTS[:1], rows=[], heads={})
    body = client(store).get(f"/v1/companies/{VRT}/earnings", headers=token("bob")).json()
    [quarter] = body["quarters"]
    assert quarter["release"] is None and quarter["outlook"] == []
    assert quarter["report"]["accession_no"] == "0001628280-26-067893"
    assert not any(c[0] == "section_texts" for c in store.calls)


# --- foreign filers (migration 095) -----------------------------------------------------------

TSM = "0001046179"


def six_k(acc, filed, period):
    return {"accession_no": acc, "cik": TSM, "form": "6-K", "filing_date": filed,
            "report_date": period}


# TSMC as the filing index has it (hermes, 2026-11-17): its FY2025 20-F, and the 6-Ks
# ops.results_release takes (the Q3 2026 earnings release of Oct 15 and the quarter's statements
# of Nov 13 both report Sep 30; a UK-style release on its filing day maps to the quarter before)
TSM_20F = [report("0001628280-26-025362", "20-F", date(2026, 4, 16), date(2025, 12, 31))]
TSM_6KS = [six_k("0001046179-26-000801", date(2026, 11, 13), date(2026, 9, 30)),
           six_k("0001046179-26-000726", date(2026, 10, 15), date(2026, 9, 30)),
           six_k("0001046179-26-000451", date(2026, 7, 16), date(2026, 7, 16)),
           six_k("0001046179-26-000020", date(2026, 1, 15), date(2025, 12, 31))]


@pytest.mark.parametrize(("filed", "fiscal_month", "expected"), [
    (date(2026, 7, 16), 12, date(2026, 6, 30)), (date(2026, 1, 15), 12, date(2025, 12, 31)),
    (date(2026, 5, 2), 3, date(2026, 3, 31)), (date(2026, 6, 13), 10, date(2026, 4, 30)),
    (date(2026, 10, 1), 12, date(2026, 9, 30)), (date(2026, 9, 30), 12, date(2026, 6, 30))])
def test_quarter_end_before(filed, fiscal_month, expected):
    assert quarter_end_before(filed, fiscal_month) == expected


def test_foreign_periods_are_the_annual_reports_and_the_releases_quarters():
    found = foreign_periods(TSM_20F, TSM_6KS)
    assert [(q["period_end"], q["report"] and q["report"]["form"]) for q in found] == [
        (date(2026, 9, 30), None), (date(2026, 6, 30), None), (date(2025, 12, 31), "20-F")]
    assert not any(q["estimated"] for q in found)
    assign_releases(found, TSM_6KS)
    q3, q2, fy = found
    assert q3["release_row"]["accession_no"] == "0001046179-26-000726"  # the first: the release
    assert [r["accession_no"] for r in q3["others"]] == ["0001046179-26-000801"]
    assert q2["release_row"]["filing_date"] == date(2026, 7, 16)
    assert fy["release_row"]["filing_date"] == date(2026, 1, 15)  # before the 20-F
    # a fiscal year ending in March: its quarter months are 3, 6, 9 and 12 as well
    march = foreign_periods([report("a", "20-F", date(2026, 7, 30), date(2026, 3, 31))],
                            [six_k("b", date(2026, 8, 10), date(2026, 8, 10))])
    assert [q["period_end"] for q in march] == [date(2026, 6, 30), date(2026, 3, 31)]


def test_a_6k_quarter_s_release_is_its_first_with_figures():
    """ICON's Q3 2026 as hermes stores it (2026-12-06): its 10-08 6-K only schedules the call
    (0 release figures), its 10-27 6-K reports the results (7). The results are the release; a
    quarter whose 6-Ks have no figures read (or none read yet) keeps its first, as before 249."""
    icon = [report("0001628280-26-038487", "20-F", date(2026, 5, 27), date(2025, 12, 31))]
    notice = {**six_k("0001628280-26-065404", date(2026, 10, 8), date(2026, 10, 8)), "figures": 0}
    results = {**six_k("0001628280-26-067629", date(2026, 10, 27), date(2026, 10, 27)),
               "figures": 7}
    found = foreign_periods(icon, [results, notice])
    assign_releases(found, [results, notice])
    q3 = next(q for q in found if q["period_end"] == date(2026, 9, 30))
    assert q3["release_row"]["accession_no"] == "0001628280-26-067629"
    assert [r["accession_no"] for r in q3["others"]] == ["0001628280-26-065404"]
    for figures in (0, None):
        unread = [{**r, "figures": figures} for r in (results, notice)]
        found = foreign_periods(icon, unread)
        assign_releases(found, unread)
        q3 = next(q for q in found if q["period_end"] == date(2026, 9, 30))
        assert q3["release_row"]["accession_no"] == "0001628280-26-065404"


def test_an_amended_6k_is_read_as_a_6k():
    """258: IAMGOLD's 2024 filings as bronze.submission_filings lists them on hermes (2026-12-07):
    its Q2 2024 results release is a 6-K/A (0001628280-24-036222, q220246k.htm, dated 2024-06-30,
    filed 2024-08-08), no 6-K of the quarter. Stored now (not read yet: figures None), it is the
    quarter's release. Beside an earlier 6-K of the quarter with figures (made up here), the
    amendment is listed after it, by its own form."""
    iag = [report("0001062993-24-006457", "40-F", date(2024, 3, 15), date(2023, 12, 31))]
    q1 = {**six_k("0001628280-24-022304", date(2024, 5, 9), date(2024, 3, 31)), "figures": 2}
    q2 = {**six_k("0001628280-24-036222", date(2024, 8, 8), date(2024, 6, 30)), "form": "6-K/A",
          "figures": None}
    q3 = {**six_k("0001628280-24-046388", date(2024, 11, 7), date(2024, 9, 30)), "figures": 0}
    found = foreign_periods(iag, [q3, q2, q1])
    assign_releases(found, [q3, q2, q1])
    assert {q["period_end"]: q["release_row"]["accession_no"] for q in found
            if q.get("release_row")} == {
        date(2024, 9, 30): "0001628280-24-046388", date(2024, 6, 30): "0001628280-24-036222",
        date(2024, 3, 31): "0001628280-24-022304"}
    original = {**six_k("a-6k", date(2024, 7, 31), date(2024, 6, 30)), "figures": 3}
    for amended in ({**q2, "figures": 3}, q2):
        found = foreign_periods(iag, [amended, original, q1])
        assign_releases(found, [amended, original, q1])
        q = next(q for q in found if q["period_end"] == date(2024, 6, 30))
        assert q["release_row"]["accession_no"] == "a-6k"
        assert [(r["accession_no"], r["form"]) for r in q["others"]] == [
            ("0001628280-24-036222", "6-K/A")]


# Prenetics as hermes has it (2026-12-07): its FY2024 20-F, its Q2 2025 results 6-K (7 release
# figures), a 6-K/A dated 2025-06-30 filed 2025-10-21, 113 days on and past Sep 30 (not stored
# yet: its figures are the test's), and its Q3 6-K dated by its filing (the reader: Sep 30, 7)
PRE_20F = [report("0001628280-25-021127", "20-F", date(2025, 4, 30), date(2024, 12, 31))]
PRE_Q2 = {**six_k("0001876431-25-000013", date(2025, 9, 12), date(2025, 6, 30)), "figures": 7,
          "release_period": date(2025, 6, 30)}
PRE_Q2A = {**six_k("0001876431-25-000016", date(2025, 10, 21), date(2025, 6, 30)),
           "form": "6-K/A", "figures": 7, "release_period": date(2025, 6, 30)}
PRE_Q3 = {**six_k("0001628280-25-050792", date(2025, 11, 10), date(2025, 11, 10)), "figures": 7,
          "release_period": date(2025, 9, 30)}


def releases_by_quarter(found):
    return {q["period_end"]: (q["release_row"] and q["release_row"]["accession_no"],
                              [r["accession_no"] for r in q["others"]]) for q in found}


def test_an_amendment_filed_past_the_next_quarter_end_stays_at_its_own_period():
    """258: a 6-K/A goes by its own period, not its filing date: Prenetics' Q2 amendment, filed
    after Sep 30 and before the Q3 release, was mapped to Q3 and, with figures, shown as Q3's
    release. Q2's original keeps Q2 (the amendment beside it) and Q3's release is Q3's, whether
    the amendment has figures or the reader hasn't read it."""
    for amended in (PRE_Q2A, {**PRE_Q2A, "figures": None, "release_period": None}):
        sixks = [PRE_Q3, amended, PRE_Q2]
        found = foreign_periods(PRE_20F, sixks)
        assign_releases(found, sixks)
        assert releases_by_quarter(found) == {
            date(2025, 9, 30): ("0001628280-25-050792", []),
            date(2025, 6, 30): ("0001876431-25-000013", ["0001876431-25-000016"]),
            date(2024, 12, 31): (None, [])}
    # before the Q3 release is filed the amendment makes no quarter of its own filing date
    found = foreign_periods(PRE_20F, [PRE_Q2A, PRE_Q2])
    assign_releases(found, [PRE_Q2A, PRE_Q2])
    assert [q["period_end"] for q in found] == [date(2025, 6, 30), date(2024, 12, 31)]


def test_an_amendment_s_own_period_is_the_reader_s_else_its_period_of_report():
    """A 6-K/A dated by its filing (period of report = filing date, as Cellectis dates its 6-Ks)
    goes by the period the release reader read it as; read as nothing yet, by its filing date,
    as a 6-K would, and listed beside that quarter's release, never displacing it."""
    dated = {**six_k("a", date(2025, 10, 14), date(2025, 10, 14)), "form": "6-K/A",
             "figures": 1, "release_period": date(2025, 6, 30)}
    q3 = {**six_k("q3", date(2025, 11, 7), date(2025, 11, 7)), "figures": 1,
          "release_period": date(2025, 9, 30)}
    found = foreign_periods(PRE_20F, [q3, dated])
    assign_releases(found, [q3, dated])
    assert releases_by_quarter(found)[date(2025, 6, 30)] == ("a", [])
    assert releases_by_quarter(found)[date(2025, 9, 30)] == ("q3", [])
    unread = {**dated, "figures": None, "release_period": None}
    found = foreign_periods(PRE_20F, [q3, unread])
    assign_releases(found, [q3, unread])
    assert date(2025, 6, 30) not in releases_by_quarter(found)
    assert releases_by_quarter(found)[date(2025, 9, 30)] == ("q3", ["a"])


@pytest.mark.parametrize(("pool", "chosen"), [
    # an original with figures stays the release, whichever was filed first
    ([("6-K", 3), ("6-K/A", 3)], 0), ([("6-K/A", 3), ("6-K", 3)], 1),
    # an amendment with figures replaces an original that gave none (a call notice) or isn't read
    ([("6-K", 0), ("6-K/A", 4)], 1), ([("6-K", None), ("6-K/A", 4)], 1),
    # none with figures: the first original, else the first
    ([("6-K/A", None), ("6-K", None)], 1), ([("6-K/A", 0), ("6-K/A", None)], 0),
    ([("6-K", 0), ("6-K/A", 0), ("6-K", 5)], 2)])
def test_a_quarter_s_release_is_an_original_before_an_amendment(pool, chosen):
    rows = [{**six_k(f"r{i}", date(2025, 8, 1) + timedelta(days=i), date(2025, 6, 30)),
             "form": form, "figures": figures} for i, (form, figures) in enumerate(pool)]
    found = foreign_periods(PRE_20F, rows)
    assign_releases(found, rows)
    q2 = next(q for q in found if q["period_end"] == date(2025, 6, 30))
    assert q2["release_row"]["accession_no"] == f"r{chosen}"
    assert [r["accession_no"] for r in q2["others"]] == [
        f"r{i}" for i in range(len(pool)) if i != chosen]


def test_earnings_place_an_amended_release_at_its_own_quarter(token):
    store = Store(reports=[], rows=[], foreign=PRE_20F, sixks=[PRE_Q3, PRE_Q2A, PRE_Q2])
    body = client(store, today=date(2025, 11, 20)).get(
        f"/v1/companies/{VRT}/earnings?quarters=4", headers=token("bob")).json()
    got = [(q["period_end"], q["release"] and (q["release"]["accession_no"], q["release"]["form"]),
            [(o["accession_no"], o["form"]) for o in q["other_releases"]])
           for q in body["quarters"]]
    assert got == [
        ("2025-09-30", ("0001628280-25-050792", "6-K"), []),
        ("2025-06-30", ("0001876431-25-000013", "6-K"), [("0001876431-25-000016", "6-K/A")]),
        ("2024-12-31", None, [])]


def test_a_6k_release_is_its_exhibit_else_its_own_document():
    assert release_section(["6-K", "EX-99.1"]) == "EX-99.1"
    assert release_section(["6-K"]) == "6-K"
    # 176: exhibits numbered otherwise, as Elbit, Deutsche Bank and STMicroelectronics type them
    assert release_section(["6-K", "EX-1"]) == "EX-1"
    assert release_section(["6-K", "EX-2", "EX-1"]) == "EX-1"
    assert release_section(["6-K", "EX-13.1", "EX-12.2", "EX-12.1"]) == "EX-12.1"
    assert release_section(["6-K", "EX-1", "EX-99.2"]) == "EX-99.2"  # an EX-99 first
    assert release_section(["2.02", "9.01"]) == "2.02"


def test_earnings_of_a_foreign_filer_are_its_6k_releases_beside_its_20f(token):
    text = "TSMC Reports Third Quarter EPS of NT$17.44\nRevenue rose 41% year over year."
    store = Store(reports=[], rows=[], foreign=TSM_20F, sixks=TSM_6KS, heads={
        "0001046179-26-000726": [section("6-K", "Form 6-K", "Form 6-K"),
                                 section("EX-99.1", "", "Earnings release", chars=len(text))],
        "0001046179-26-000451": [section("6-K", "Second quarter results", "Form 6-K")]},
        texts={("0001046179-26-000726", "EX-99.1"): text})
    body = client(store).get(f"/v1/companies/{VRT}/earnings?quarters=4",
                             headers=token("bob")).json()
    got = [(q["period_end"], q["report"] and q["report"]["form"],
            q["release"] and (q["release"]["form"], q["release"]["section_key"]))
           for q in body["quarters"]]
    assert got == [("2026-09-30", None, ("6-K", "EX-99.1")), ("2026-06-30", None, ("6-K", "6-K")),
                   ("2025-12-31", "20-F", ("6-K", None))]
    q3 = body["quarters"][0]
    assert q3["release"]["items"] == [] and q3["headline"]["text"].startswith("TSMC Reports")
    assert [(o["accession_no"], o["form"]) for o in q3["other_releases"]] == [
        ("0001046179-26-000801", "6-K")]
    assert "6-K" in body["method"]
    assert ("results_6ks", VRT, date(2026, 11, 8) - timedelta(days=4 * 92 + 151)) in store.calls


def test_a_company_filing_10qs_never_reads_6ks(token):
    store = Store()
    client(store).get(f"/v1/companies/{VRT}/earnings", headers=token("bob"))
    assert not any(c[0] in ("foreign_reports", "results_6ks") for c in store.calls)
