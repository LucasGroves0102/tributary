"""UI routes with fake layers: expected filings, watchlist, recap, peers, CSV exports."""

from datetime import date
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient

from query_api.app import create_app
from query_api.ui import RECAP_METRICS

from .conftest import SECRET
from .test_api import NVDA, TSLA, FakeAuthorizer, FakeStore
from .test_screener import ScreenStore

TODAY = date(2026, 8, 15)
EXPECTED = {"company_id": NVDA, "form": "10-Q", "period_end": date(2026, 10, 25),
            "expected_date": date(2026, 11, 19), "deadline": date(2026, 12, 4),
            "deadline_days": 40, "filer_category": "large_accelerated", "basis": "history",
            "typical_lag_days": 25, "lag_samples": 8, "last_period_end": date(2026, 7, 26),
            "last_filed": date(2026, 8, 26), "status": "upcoming"}


class FakeWatchlists:
    def __init__(self, entries):
        self.entries = dict(entries)  # user → [company_id]

    def list(self, user_id):
        return [{"company_id": c, "added_at": "2026-10-01T00:00:00Z"}
                for c in self.entries.get(user_id, [])]

    def count(self, user_id):
        return len(self.entries.get(user_id, []))

    def add(self, user_id, company_id):
        mine = self.entries.setdefault(user_id, [])
        if company_id in mine:
            return False
        mine.append(company_id)
        return True

    def remove(self, user_id, company_id):
        mine = self.entries.get(user_id, [])
        if company_id not in mine:
            return False
        mine.remove(company_id)
        return True


class UIStore(ScreenStore, FakeStore):
    def __init__(self):
        ScreenStore.__init__(self)
        FakeStore.__init__(self)

    def last_reports(self, user_id, company_ids):
        return {c: {"accession_no": "x", "form": "10-Q", "filing_date": date(2026, 8, 26),
                    "period_end": date(2026, 7, 26)} for c in company_ids}

    def filing_index(self, user_id, company_ids, forms, start, end, limit, offset,
                     sections_for):
        """Returns every company's filings with a section count, as if RLS let them all
        through: the route must still blank the counts of companies it didn't check."""
        self.calls.append(("filing_index", user_id, tuple(company_ids), tuple(forms), start,
                           end, limit, offset, tuple(sections_for)))
        return [{"accession_no": f"{c[-4:]}000000-26-00000{i}", "company_id": c,
                 "name": "Co", "cik": c, "form": "8-K", "filed": date(2026, 8, 20 - i),
                 "accepted_at": None, "period_of_report": None,
                 "primary_document": "doc 1.htm",
                 "sections": 3 if c in sections_for else None}
                for c in company_ids for i in range(min(limit, 3))]

    def expected_filings(self, user_id, company_ids, as_of, periods):
        self.calls.append(("expected_filings", user_id, tuple(company_ids), as_of, periods))
        return [{**EXPECTED, "company_id": c} for c in company_ids]


@pytest.fixture
def client():
    store, lists = UIStore(), FakeWatchlists({"alice": [TSLA, NVDA]})
    c = TestClient(create_app(FakeAuthorizer({"alice": {NVDA: {"financials"}}}), store, SECRET,
                              today=lambda: TODAY, watchlists=lists))
    c.store, c.lists = store, lists
    return c


def test_expected_filings_are_public_estimates(client, token):
    """Derived from the public filing index only: no tier needed, still through Store."""
    r = client.get(f"/v1/companies/{TSLA}/expected-filings?periods=1", headers=token("carol"))
    assert r.status_code == 200
    body = r.json()
    assert body["as_of"] == "2026-08-15" and "Estimate" in body["method"]
    assert body["expected"][0] | {"estimate": True} == body["expected"][0]
    assert body["expected"][0]["expected_date"] == "2026-11-19"
    assert client.store.calls == [("expected_filings", "carol", (TSLA,), TODAY, 1)]


def test_expected_filings_need_a_token(client):
    assert client.get(f"/v1/companies/{NVDA}/expected-filings").status_code == 401


def test_watchlist_never_grants_access(client, token):
    """alice watches TSLA without a grant: metadata, last filing and next expected filing, but
    no values; the query only reads values of NVDA."""
    r = client.get("/v1/watchlist", headers=token("alice"))
    assert r.status_code == 200
    rows = {c["company_id"]: c for c in r.json()["companies"]}
    assert rows[TSLA]["values"] == {k: None for k in rows[TSLA]["values"]}
    assert rows[TSLA]["access"] == [] and rows[TSLA]["name"] == "Tesla, Inc."
    assert rows[TSLA]["last_filing"]["form"] == "10-Q"
    assert rows[TSLA]["next_expected"]["expected_date"] == "2026-11-19"
    assert rows[NVDA]["values"]["revenue_ttm"] == "130497000000"
    assert list(rows[NVDA]["values"]) == ["revenue_ttm", "revenue_growth_q",
                                          "operating_margin_ttm", "free_cash_flow_ttm"]
    compiled = client.store.compiled[0]
    assert compiled.params["granted"] == [NVDA]
    assert compiled.params["ids"] == sorted([TSLA, NVDA])


def test_watchlist_is_per_user(client, token):
    assert client.get("/v1/watchlist", headers=token("bob")).json()["companies"] == []
    assert client.store.compiled[0].params["ids"] == []


def test_watchlist_csv(client, token):
    r = client.get("/v1/watchlist?format=csv", headers=token("alice"))
    assert r.status_code == 200
    header, *lines = r.text.splitlines()
    assert header.split(",")[-5:] == ["revenue_ttm", "revenue_growth_q", "operating_margin_ttm",
                                      "free_cash_flow_ttm", "notes"]
    tsla = next(line for line in lines if line.startswith(TSLA))
    assert tsla.endswith(",,,,") and "2026-11-19" in tsla


def test_watch_and_unwatch(client, token):
    class Profiles(UIStore):
        def profiles(self, user_id, ids):
            return {i: {"name": "x"} for i in ids if i != "0000000000"}

    lists = FakeWatchlists({})
    c = TestClient(create_app(FakeAuthorizer({}), Profiles(), SECRET, watchlists=lists))
    assert c.put(f"/v1/watchlist/{TSLA}", headers=token("carol")).json() == \
        {"company_id": TSLA, "added": True}
    assert c.put(f"/v1/watchlist/{TSLA}", headers=token("carol")).json()["added"] is False
    assert lists.entries == {"carol": [TSLA]}
    assert c.put("/v1/watchlist/0000000000", headers=token("carol")).status_code == 404
    assert c.delete(f"/v1/watchlist/{TSLA}", headers=token("carol")).json()["removed"] is True
    assert lists.entries == {"carol": []}


def test_watchlist_without_app_database_is_503(token):
    c = TestClient(create_app(FakeAuthorizer({}), UIStore(), SECRET))
    assert c.get("/v1/watchlist", headers=token("alice")).status_code == 503
    assert c.put(f"/v1/watchlist/{TSLA}", headers=token("alice")).status_code == 503


def test_calendar_over_the_watchlist(client, token):
    r = client.get("/v1/calendar/expected-filings?days=120", headers=token("alice"))
    assert r.status_code == 200
    body = r.json()
    assert body["through"] == "2026-12-13"
    assert {f["company_id"] for f in body["filings"]} == {NVDA, TSLA}
    assert all(f["expected_date"] == "2026-11-19" and f["estimate"] for f in body["filings"])
    assert ("expected_filings", "alice", (NVDA, TSLA), TODAY, 2) in client.store.calls


def test_calendar_window(client, token):
    body = client.get("/v1/calendar/expected-filings?days=30", headers=token("alice")).json()
    assert body["filings"] == []  # expected 2026-11-19 is after 2026-09-14


def test_calendar_of_readable_companies(client, token):
    client.get("/v1/calendar/expected-filings?scope=readable", headers=token("alice"))
    assert ("expected_filings", "alice", (NVDA,), TODAY, 2) in client.store.calls


ACC_NVDA, ACC_TSLA, ACC_8K = "0001045810-26-000075", "0001318605-26-000010", "0001045810-26-000080"
ACC_KT = "0001045810-26-000090"  # a 10-KT: a transition period's report


def recap_row(comparison, metric, value, period_end, unit="USD"):
    return {"comparison": comparison, "metric": metric, "span": "quarter",
            "period_start": None, "period_end": period_end, "fiscal_year": 2027,
            "fiscal_quarter": 2, "calendar_year": 2026, "calendar_quarter": 2,
            "value": Decimal(value), "unit": unit, "value_source": "reported",
            "source_tag": "us-gaap:Revenues", "accession_no": ACC_NVDA, "form": "10-Q",
            "filed": date(2026, 8, 26), "source_accessions": [ACC_NVDA],
            "ingested_at": "2026-08-26T21:00:00Z"}


class RecapStore(UIStore):
    def filing(self, user_id, accession_no, company_id=None):
        self.calls.append(("filing", accession_no))
        found = {ACC_NVDA: {"company_id": NVDA, "cik": "0001045810", "form": "10-Q",
                            "filing_date": date(2026, 8, 26), "period_end": date(2026, 7, 26)},
                 ACC_TSLA: {"company_id": TSLA, "cik": "0001318605", "form": "10-Q",
                            "filing_date": date(2026, 7, 23), "period_end": date(2026, 6, 30)},
                 ACC_8K: {"company_id": NVDA, "cik": "0001045810", "form": "8-K",
                          "filing_date": date(2026, 8, 26), "period_end": None},
                 ACC_KT: {"company_id": NVDA, "cik": "0001045810", "form": "10-KT",
                          "filing_date": date(2026, 8, 26), "period_end": date(2026, 7, 26)},
                 }.get(accession_no)
        # Store.filing: None when the filing isn't under the company asked about
        return None if found and company_id not in (None, found["company_id"]) else found

    def recap(self, user_id, company_id, accession_no, period_end, metrics):
        self.calls.append(("recap", company_id, period_end, tuple(metrics)))
        return [recap_row("current", "revenue", "46743000000", date(2026, 7, 26)),
                recap_row("prior_quarter", "revenue", "44062000000", date(2026, 4, 26)),
                recap_row("year_ago", "revenue", "30040000000", date(2025, 7, 27)),
                recap_row("current", "gross_margin", "0.72", date(2026, 7, 26), "ratio"),
                recap_row("year_ago", "gross_margin", "0.75", date(2025, 7, 27), "ratio"),
                recap_row("current", "net_income", "5", date(2026, 7, 26)),
                recap_row("prior_quarter", "net_income", "0", date(2026, 4, 26)),
                # JPMorgan's operating cash flow (analyst test 4): from a negative base
                recap_row("current", "operating_cash_flow", "33160000000", date(2026, 7, 26)),
                recap_row("prior_quarter", "operating_cash_flow", "-25280000000",
                          date(2026, 4, 26)),
                recap_row("year_ago", "operating_cash_flow", "-45620000000", date(2025, 7, 27)),
                recap_row("year_ago", "cash", "1", date(2025, 7, 27))]  # no current: dropped

    def filing_flags(self, user_id, accession_no):
        self.calls.append(("filing_flags", accession_no))
        return [{"flag": "impairment", "section_key": "I-2", "title": "MD&A", "matches": 2,
                 "char_start": 51234, "snippet": "...goodwill impairment of...",
                 "document_url": "https://www.sec.gov/x.htm", "form": "10-Q",
                 "filed": date(2026, 8, 26)}]


def recap_client(grants):
    store = RecapStore()
    c = TestClient(create_app(FakeAuthorizer(grants), store, SECRET))
    c.store = store
    return c


def test_recap_changes_and_citations(token):
    c = recap_client({"alice": {NVDA: {"financials"}}})
    r = c.get(f"/v1/filings/{ACC_NVDA}/recap", headers=token("alice"))
    assert r.status_code == 200, r.text
    body = r.json()
    m = {(e["metric"], e["span"]): e for e in body["metrics"]}
    rev = m[("revenue", "quarter")]
    assert rev["current"]["value"] == "46743000000"
    assert rev["current"]["fiscal_period"] == "FY2027 Q2"
    assert rev["current"]["citation"]["filing_url"] == \
        "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/"
    assert (rev["prior_quarter"]["change"], rev["prior_quarter"]["pct_change"]) == \
        ("2681000000", "0.060846")
    assert (rev["year_ago"]["change"], rev["year_ago"]["pct_change"]) == \
        ("16703000000", "0.556025")
    gm = m[("gross_margin", "quarter")]
    assert (gm["year_ago"]["change"], gm["year_ago"]["pct_change"]) == ("-0.03", None)
    assert gm["prior_quarter"] is None
    ni = m[("net_income", "quarter")]["prior_quarter"]
    assert ni["pct_change"] is None and ni["pct_not_meaningful"] == "the earlier figure is zero"
    ocf = m[("operating_cash_flow", "quarter")]
    for k in ("prior_quarter", "year_ago"):  # +231% and +173% by |earlier| before
        assert ocf[k]["pct_change"] is None
        assert ocf[k]["pct_not_meaningful"].startswith("the earlier figure is negative")
    assert ocf["prior_quarter"]["change"] == "58440000000"  # the change itself stays
    assert "pct_not_meaningful" not in rev["prior_quarter"]  # additive: only when it applies
    assert "pct_not_meaningful" not in gm["year_ago"]  # a ratio changes in points
    assert ("cash", "quarter") not in m
    # free plan: no filings tier, so no flags and no section query
    assert body["flags"] is None and "flags_unavailable" in body
    assert ("filing_flags", ACC_NVDA) not in c.store.calls
    assert c.store.calls[1][:3] == ("recap", NVDA, date(2026, 7, 26))


def test_recap_flags_with_filings_access(token):
    c = recap_client({"bob": {NVDA: {"financials", "filings"}}})
    body = c.get(f"/v1/filings/{ACC_NVDA}/recap", headers=token("bob")).json()
    assert body["flags"][0]["citation"] == {
        "accession_no": ACC_NVDA, "form": "10-Q", "filed": "2026-08-26", "section_key": "I-2",
        "char_start": 51234, "document_url": "https://www.sec.gov/x.htm"}
    assert "flags_unavailable" not in body


def test_recap_survives_flags_failing(token):
    """Flags are optional: a timeout there still answers with the metrics, and says why."""
    c = recap_client({"bob": {NVDA: {"financials", "filings"}}})

    def too_slow(user_id, accession_no):
        raise psycopg.errors.QueryCanceled("canceling statement due to statement timeout")

    c.store.filing_flags = too_slow
    r = c.get(f"/v1/filings/{ACC_NVDA}/recap", headers=token("bob"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["metrics"] and body["flags"] is None
    assert body["flags_unavailable"] == "one-time-item flags couldn't be read just now"


def test_recap_denied_and_unknown_look_the_same(token):
    c = recap_client({"alice": {NVDA: {"financials"}}})
    denied = c.get(f"/v1/filings/{ACC_TSLA}/recap", headers=token("alice"))
    unknown = c.get("/v1/filings/0000000000-26-000001/recap", headers=token("alice"))
    assert denied.status_code == unknown.status_code == 403
    assert denied.json() == unknown.json()
    assert not any(call[0] in ("recap", "filing_flags") for call in c.store.calls)


def test_recap_only_for_periodic_reports(token):
    c = recap_client({"alice": {NVDA: {"financials"}}})
    assert c.get(f"/v1/filings/{ACC_8K}/recap", headers=token("alice")).status_code == 422


def test_a_transition_report_is_recapped(token):
    """AnaptysBio's 10-KT is its quarter's report on the Earnings tab (events.py's PERIODIC)."""
    c = recap_client({"alice": {NVDA: {"financials"}}})
    r = c.get(f"/v1/filings/{ACC_KT}/recap", headers=token("alice"))
    assert r.status_code == 200
    assert ("recap", NVDA, date(2026, 7, 26), RECAP_METRICS) in c.store.calls


def test_recap_of_the_company_asked_about(token):
    """A combined report is filed under each co-registrant: the Earnings tab names its company.
    A filing not under the company named answers as an unknown one."""
    c = recap_client({"alice": {NVDA: {"financials"}, TSLA: {"financials"}}})
    ok = c.get(f"/v1/filings/{ACC_NVDA}/recap?company_id={NVDA}", headers=token("alice"))
    assert ok.status_code == 200
    other = c.get(f"/v1/filings/{ACC_NVDA}/recap?company_id={TSLA}", headers=token("alice"))
    unknown = c.get("/v1/filings/0000000000-26-000001/recap", headers=token("alice"))
    assert other.status_code == unknown.status_code == 403
    assert other.json() == unknown.json()


TSMC, ACC_6K, ACC_20F = "0001046179", "0001046179-26-000726", "0001046179-26-000210"


def release_row(comparison, value, period_end, tag="release:EX-99.1/0/1/1", acc=ACC_6K,
                form="6-K", source="reported"):
    """A foreign filer's quarter as gold.filing_recap gives it (165): read from its 6-K results
    release's table (a `release:` tag) or, for its fiscal Q4, derived from the 20-F's year."""
    return {**recap_row(comparison, "revenue", value, period_end, "TWD"),
            "source_tag": tag, "accession_no": acc, "form": form, "value_source": source,
            "filed": date(2026, 10, 15), "source_accessions": [acc]}


class ReleaseRecapStore(RecapStore):
    def filing(self, user_id, accession_no, company_id=None):
        self.calls.append(("filing", accession_no))
        # a 6-K's period of report is often its filing day, not the quarter it reports
        return {ACC_6K: {"company_id": TSMC, "cik": TSMC, "form": "6-K",
                         "filing_date": date(2026, 10, 15), "period_end": date(2026, 10, 15)},
                ACC_NVDA: {"company_id": NVDA, "cik": "0001045810", "form": "10-Q",
                           "filing_date": date(2026, 8, 26), "period_end": date(2026, 7, 26)},
                }.get(accession_no)

    def recap(self, user_id, company_id, accession_no, period_end, metrics):
        self.calls.append(("recap", company_id, period_end, tuple(metrics)))
        if company_id != TSMC:
            return super().recap(user_id, company_id, accession_no, period_end, metrics)
        return [release_row("current", "1494243000000", date(2026, 9, 30)),
                release_row("prior_quarter", "1270400000000", date(2026, 6, 30),
                            tag="release:EX-99.1/2/3/1", acc="0001046179-26-000451"),
                release_row("year_ago", "759690000000", date(2025, 9, 30),
                            tag="ifrs-full:Revenue", acc=ACC_20F, form="20-F")]


def release_client(grants):
    store = ReleaseRecapStore()
    c = TestClient(create_app(FakeAuthorizer(grants), store, SECRET))
    c.store = store
    return c


def test_a_6k_recaps_the_quarter_its_results_release_reports(token):
    """165: a foreign filer's 6-K recaps its release's quarter (the latest gold cites the 6-K
    for, never its period of report, here its filing day); a figure read from the release's
    table cites the table and cell, every other citation keeps exactly its keys."""
    c = release_client({"bob": {TSMC: {"financials", "filings"}}})
    r = c.get(f"/v1/filings/{ACC_6K}/recap", headers=token("bob"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert ("recap", TSMC, None, tuple(RECAP_METRICS)) in c.store.calls
    assert (body["form"], body["period_end"]) == ("6-K", "2026-09-30")
    rev = body["metrics"][0]
    assert (rev["current"]["value"], rev["current"]["value_source"]) == ("1494243000000",
                                                                         "reported")
    assert rev["current"]["citation"]["release"] == {"section": "EX-99.1", "table": 0, "row": 1,
                                                     "column": 1}
    assert rev["prior_quarter"]["citation"]["release"]["table"] == 2
    assert "release" not in rev["year_ago"]["citation"]  # the 20-F's own fact
    assert rev["year_ago"]["citation"]["form"] == "20-F"
    assert rev["current"]["citation"]["filing_url"] == \
        "https://www.sec.gov/Archives/edgar/data/1046179/000104617926000726/"
    # the release's EX-99 text is read for one-time items like an 8-K's
    assert ("filing_flags", ACC_6K) in c.store.calls


def test_a_6k_recaps_the_quarter_asked_for(token):
    """The earnings answer's quarter: its first 6-K may not be the one gold's figures cite."""
    c = release_client({"bob": {TSMC: {"financials"}}})
    body = c.get(f"/v1/filings/{ACC_6K}/recap?period_end=2026-09-30", headers=token("bob")).json()
    assert ("recap", TSMC, date(2026, 9, 30), tuple(RECAP_METRICS)) in c.store.calls
    assert body["period_end"] == "2026-09-30"


def test_period_end_is_only_for_a_6k(token):
    c = release_client({"alice": {NVDA: {"financials"}}})
    r = c.get(f"/v1/filings/{ACC_NVDA}/recap?period_end=2026-04-26", headers=token("alice"))
    assert r.status_code == 422
    assert not any(call[0] == "recap" for call in c.store.calls)
    # without it, a 10-Q's recap is exactly as before: its own period of report
    body = c.get(f"/v1/filings/{ACC_NVDA}/recap", headers=token("alice")).json()
    assert body["period_end"] == "2026-07-26"
    assert all("release" not in e["current"]["citation"] for e in body["metrics"])


def test_a_6k_of_a_company_you_cant_read_is_the_same_403(token):
    c = release_client({"alice": {NVDA: {"financials"}}})
    denied = c.get(f"/v1/filings/{ACC_6K}/recap?period_end=2026-09-30", headers=token("alice"))
    unknown = c.get("/v1/filings/0000000000-26-000001/recap", headers=token("alice"))
    assert denied.status_code == unknown.status_code == 403
    assert denied.json() == unknown.json()
    assert not any(call[0] in ("recap", "filing_flags") for call in c.store.calls)


@pytest.mark.parametrize("path", ["/v1/filings/0001045810-26-75/recap",
                                  f"/v1/filings/{ACC_NVDA}/recap?metrics=salary"])
def test_recap_rejects_bad_input(token, path):
    c = recap_client({"alice": {NVDA: {"financials"}}})
    assert c.get(path, headers=token("alice")).status_code == 422
    assert c.store.calls == []


AAPL = "0000320193"


class PeerStore(UIStore):
    def business_peers(self, user_id, company_id):
        return {"profile": None, "peers": [], "mentions": []}  # no Item 1: SIC and size

    def peers(self, user_id, company_id, granted, revenue, limit, granted_only=False):
        self.calls.append(("peers", company_id, tuple(granted), revenue, limit)
                          + (("granted_only",) if granted_only else ()))
        return [{"company_id": NVDA, "sic_level": 4, "same_filer_category": True,
                 "revenue_band": 4 if NVDA in granted else None},
                {"company_id": TSLA, "sic_level": 2, "same_filer_category": True,
                 "revenue_band": None}]


def peer_client(grants):
    store = PeerStore()
    c = TestClient(create_app(FakeAuthorizer(grants), store, SECRET))
    c.store = store
    return c


def test_peers_metrics_only_where_permitted(token):
    c = peer_client({"alice": {NVDA: {"financials"}}})
    r = c.get(f"/v1/companies/{NVDA}/peers?limit=5", headers=token("alice"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["company"]["revenue_band"] == ">=$100B"
    peers = {p["company_id"]: p for p in body["peers"]}
    assert peers[NVDA]["values"]["revenue_ttm"] == "130497000000"
    assert peers[NVDA]["match"] == {"sic_level": 4, "same_filer_category": True,
                                    "revenue_band": ">=$100B", "same_revenue_band": True}
    assert set(peers[TSLA]["values"].values()) == {None}
    assert peers[TSLA]["match"]["revenue_band"] is None
    assert ("peers", NVDA, (NVDA,), Decimal("130497000000"), 5) in c.store.calls


def test_peers_of_an_ungranted_company_are_refused(token):
    """F4: the route calls require(financials) first, like every company route; ungranted and
    unknown look the same (no existence oracle), and nothing is read."""
    c = peer_client({"carol": {}})
    denied = c.get(f"/v1/companies/{TSLA}/peers", headers=token("carol"))
    unknown = c.get(f"/v1/companies/{AAPL}/peers", headers=token("carol"))
    assert denied.status_code == unknown.status_code == 403
    assert denied.json() == unknown.json()
    assert not any(call[0] in ("peers", "business_peers") for call in c.store.calls)


def test_peers_can_be_only_readable_companies(token):
    c = peer_client({"alice": {NVDA: {"financials"}}})
    r = c.get(f"/v1/companies/{NVDA}/peers?access=financials", headers=token("alice"))
    assert r.status_code == 200, r.text
    assert ("peers", NVDA, (NVDA,), Decimal("130497000000"), 10, "granted_only") in c.store.calls


def test_peers_of_unknown_company(token):
    """Granted (as a demo could be) but not a company: 404 after require()."""
    c = peer_client({"carol": {AAPL: {"financials"}}})
    assert c.get(f"/v1/companies/{AAPL}/peers", headers=token("carol")).status_code == 404


def test_financials_csv_cites_every_value(token):
    c = TestClient(create_app(FakeAuthorizer({"alice": {NVDA: {"financials"}}}), FakeStore(),
                              SECRET))
    r = c.get(f"/v1/companies/{NVDA}/financials?format=csv&view=ttm", headers=token("alice"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    header, row = r.text.splitlines()
    assert header.split(",") == ["metric", "view", "period_start", "period_end", "fiscal_period",
                                 "calendar_period", "value", "unit", "value_source",
                                 "accession_no", "form", "filed", "xbrl_tag",
                                 "source_accessions", "filing_url", "ingested_at"]
    assert row.split(",")[:12] == ["revenue", "ttm", "2026-04-27", "2026-07-26", "FY2027 Q2",
                                   "CY2026 Q2", "96221000000", "USD", "reported",
                                   "0001045810-26-000075", "10-Q", "2026-08-26"]


def test_financials_csv_is_permission_checked(token):
    store = FakeStore()
    c = TestClient(create_app(FakeAuthorizer({"alice": {NVDA: {"financials"}}}), store, SECRET))
    r = c.get(f"/v1/companies/{TSLA}/financials?format=csv", headers=token("alice"))
    assert r.status_code == 403 and store.calls == []


def test_csv_neutralizes_formulas():
    from query_api.csv_export import cell
    assert cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert cell(Decimal("-5")) == "-5" and cell(None) == "" and cell(["NYSE", "Nasdaq"]) == \
        "NYSE Nasdaq"


def test_filing_index_is_public_metadata_with_sections_only_when_readable(client, token):
    """alice (free) can't read NVDA's filings: she gets the index, no section counts; the
    count is only asked for companies layer 1 allowed."""
    r = client.get(f"/v1/companies/{NVDA}/filing-index?form=8-K&form=10-K&limit=2"
                   "&from=2026-01-01", headers=token("alice"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["has_more"] is True and len(body["filings"]) == 2
    f = body["filings"][0]
    assert f["sections"] is None and f["sections_available"] is False
    assert f["filing_url"] == "https://www.sec.gov/Archives/edgar/data/1045810/" \
                              "581000000026000000/"
    assert f["document_url"].endswith("/doc%201.htm")
    assert client.store.calls[-1] == ("filing_index", "alice", (NVDA,), ("10-K", "8-K"),
                                      date(2026, 1, 1), None, 3, 0, ())


def test_filing_index_marks_parsed_filings_for_filings_readers(token):
    store = UIStore()
    c = TestClient(create_app(FakeAuthorizer({"bob": {NVDA: {"financials", "filings"}}}), store,
                              SECRET, today=lambda: TODAY))
    f = c.get(f"/v1/companies/{NVDA}/filing-index", headers=token("bob")).json()["filings"][0]
    assert f["sections"] == 3 and f["sections_available"] is True
    assert store.calls[-1][-1] == (NVDA,)


def test_filing_index_across_companies(client, token):
    r = client.get(f"/v1/filing-index?company_id={TSLA}&company_id={NVDA}&limit=10",
                   headers=token("alice"))
    assert r.status_code == 200
    assert {f["company_id"] for f in r.json()["filings"]} == {TSLA, NVDA}
    assert client.store.calls[-1][2] == (NVDA, TSLA) and client.store.calls[-1][-1] == ()
    # default: the caller's readable companies
    client.get("/v1/filing-index", headers=token("alice"))
    assert client.store.calls[-1][2] == (NVDA,)


def test_filing_index_without_companies_skips_the_database(client, token):
    r = client.get("/v1/filing-index", headers=token("carol"))
    assert r.json()["filings"] == [] and r.json()["has_more"] is False
    assert client.store.calls == []


@pytest.mark.parametrize("query", ["form=10-K%3BDROP", "form=" + "X" * 21,
                                   "&".join(f"form=F{i}" for i in range(21)),
                                   "limit=101", "offset=-1"])
def test_filing_index_rejects_bad_filters(client, token, query):
    r = client.get(f"/v1/companies/{NVDA}/filing-index?{query}", headers=token("alice"))
    assert r.status_code == 422


def test_filing_index_rejects_too_many_companies(client, token):
    ids = "&".join(f"company_id={i:010d}" for i in range(51))
    assert client.get(f"/v1/filing-index?{ids}", headers=token("alice")).status_code == 422
    assert client.get("/v1/filing-index?company_id=123", headers=token("alice")).status_code \
        == 422


def test_filing_index_needs_a_token_and_fails_closed(token):
    store = UIStore()
    c = TestClient(create_app(FakeAuthorizer({}, down=True), store, SECRET))
    assert c.get(f"/v1/companies/{NVDA}/filing-index").status_code == 401
    assert c.get(f"/v1/companies/{NVDA}/filing-index", headers=token("bob")).status_code == 503
    assert c.get("/v1/filing-index", headers=token("bob")).status_code == 503
    assert store.calls == []
