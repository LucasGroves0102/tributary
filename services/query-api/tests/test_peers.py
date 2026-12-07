"""Peers by business (query_api/peers.py, the spec) and the routes around it, with fake layers:
/peers ranking and its words, a bank's columns, /peers/check reasons, /v1/sectors and the
screener's co-registrants (#135)."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from query_api import peers as P
from query_api.app import create_app

from .conftest import SECRET
from .test_api import NVDA, TSLA, FakeAuthorizer
from .test_screener import meta
from .test_ui_api import PeerStore

AMD, SHELL, TINY, OTHER = "0000002488", "0009999999", "0001111111", "0002222222"


def cand(cid, sic="3674", sim=0.2, **kw):
    return P.Candidate(cid, sic, sim, ["gpu"], **kw)


def test_division_is_a_weak_signal():
    assert P.sic_match("3674", "3674") == 4 and P.sic_match("3674", "3672") == 3
    assert P.sic_match("3674", "3699") == 2 and P.sic_match("3679", "3590") == 1
    assert P.sic_match("3679", "7374") == 0 and P.sic_match(None, "3674") is None
    assert P.division("6021") == "H" and P.division("7372") == "I" and P.division("") is None
    # a maker with less similar text still beats a customer in another division by a little
    ranked = P.rank("3679", None, [cand("A", "7374", 0.090), cand("B", "3590", 0.080)])
    assert [c.company_id for c in ranked] == ["B", "A"]


def test_size_counts_only_where_both_revenues_are_readable():
    big, small = Decimal("13e9"), Decimal("13e6")
    assert P.size_factor(big, big, True) == 1.0
    assert round(P.size_factor(big, Decimal("1.3e9"), True), 3) == round(1 / 1.3, 3)
    # unreadable: no oracle, its size counts as a typical peer's whatever the revenue
    assert P.size_factor(big, small, False) == P.size_factor(big, big * 1000, False) \
        == P.SIZE_UNKNOWN
    assert P.size_factor(None, small, True) == 1.0          # target's own size unknown
    # readable with no current revenue: the floor (a pre-revenue company)
    assert P.size_factor(big, None, True) == P.size_factor(big, P.SIZE_FLOOR, True)
    assert P.size_factor(Decimal("2e7"), None, True) > 0.9  # a small company barely notices
    assert P.size_factor(big, Decimal(1), True) == P.size_factor(big, P.SIZE_FLOOR, True)


def test_a_revenue_in_another_currency_is_an_unknown_size_not_a_small_one():
    """057: Store.peer_facts gives no value for a yuan revenue (056: never compared with
    dollars); it was read as the $10M floor, a 38% cut beside a $100B target. Unknown counts as a
    typical peer's size (business-2: at x1 every 20-F filer outranked same-sized dollar peers)."""
    mid = Decimal("4e8")  # 2% of it is under the $10M floor: no candidate is under the size floor
    yuan = cand(OTHER, sim=0.14, revenue=None, readable=True, size_unknown=True)
    tiny = cand(TINY, sim=0.14, revenue=None, readable=True)
    same = cand(AMD, sim=0.14, revenue=mid, readable=True)
    ranked = P.rank("3674", mid, [yuan, tiny, same])
    assert [c.company_id for c in ranked] == [AMD, OTHER, TINY]
    assert ranked[1].score == pytest.approx(0.14 * 1.15 * P.SIZE_UNKNOWN)
    assert ranked[2].score == pytest.approx(0.14 * 1.15 / (1 + 0.3 * 1.60206), 1e-4)
    # the target's own size unknown: every candidate alike, x1
    assert P.rank("3674", None, [yuan])[0].score == pytest.approx(0.14 * 1.15)
    # beside a $100B target the $10M floor is under 2% of it: the unknown size stays
    assert [c.company_id for c in P.rank("3674", Decimal("1e11"), [yuan, tiny])] == [OTHER]


def test_an_unknown_size_reads_the_sec_filer_categories():
    """Tuniu and Yatra (non-accelerated, yuan and rupees) topped Booking's list at x1."""
    assert P.unknown_size("large_accelerated", "large_accelerated") == P.SIZE_UNKNOWN
    assert P.unknown_size("large_accelerated", None) == P.SIZE_UNKNOWN
    assert P.unknown_size("large_accelerated", "accelerated") == pytest.approx(1 / 1.3)
    assert P.unknown_size("large_accelerated", "non_accelerated") == pytest.approx(1 / 1.6)
    bkng = Decimal("2.6e10")
    tour = cand("TOUR", sim=0.14, revenue=None, readable=True, size_unknown=True,
                filer_category="non_accelerated")
    tcom = cand("TCOM", sim=0.12, revenue=None, readable=True, size_unknown=True,
                filer_category="large_accelerated")
    assert [c.company_id for c in P.rank("4700", bkng, [tour, tcom], "large_accelerated")] == [
        "TCOM", "TOUR"]
    # without the target's category, both are the typical peer's size
    assert [c.company_id for c in P.rank("4700", bkng, [tour, tcom])] == ["TOUR", "TCOM"]


def test_peers_under_two_percent_of_the_targets_revenue_are_no_peers():
    """Riley 27: GSI Technology ($25M) and Ambarella ($418M) among NVIDIA's ($303B) peers."""
    nvda = Decimal("303e9")
    gsit = cand("GSIT", sim=0.3, revenue=Decimal("25e6"), readable=True)
    amba = cand("AMBA", sim=0.3, revenue=Decimal("418e6"), readable=True)
    crwv = cand("CRWV", sim=0.1, revenue=Decimal("9.9e9"), readable=True)
    edge = cand("EDGE", sim=0.1, revenue=nvda * P.SIZE_MIN_SHARE, readable=True)  # 2% exactly
    named = cand("NAMED", sim=0.1, revenue=Decimal("1e9"), readable=True, named_by_target=True)
    unread = cand("UNREAD", sim=0.1, revenue=None, readable=False)  # no oracle: never dropped
    unknown = cand("UNKNOWN", sim=0.1, revenue=None, readable=True, size_unknown=True)
    ranked = P.rank("3674", nvda, [gsit, amba, crwv, edge, named, unread, unknown])
    assert {c.company_id for c in ranked} == {"CRWV", "EDGE", "UNREAD", "UNKNOWN"}
    # the target's own size unknown: nobody is too small
    assert len(P.rank("3674", None, [gsit, amba, crwv])) == 3
    # a small target ($80M) keeps a pre-revenue candidate: 2% of it is under the $10M floor
    assert P.too_small(Decimal("80e6"), None, True) is False
    assert P.too_small(nvda, None, True) and not P.too_small(nvda, None, False)


def test_competitors_named_lift_a_peer_and_shells_never_appear():
    ranked = P.rank("3674", Decimal("1e11"), [
        cand(AMD, sim=0.12, named_by_target=True, revenue=Decimal("4e10"), readable=True),
        cand(OTHER, sim=0.14, revenue=Decimal("1e11"), readable=True),
        cand(SHELL, sic="6770", sim=0.5),
        cand(TINY, sim=0.12, revenue=Decimal("1e6"), readable=True)])  # under the size floor
    assert [c.company_id for c in ranked] == [AMD, OTHER]
    assert ranked[0].score == pytest.approx(0.12 * 1.15 / (1 + 0.3 * 0.39794) + P.NAMED, 1e-4)
    assert ranked[1].score == pytest.approx(0.14 * 1.15)  # same size, not named
    tiny = P.rank("3674", Decimal("3e8"), [cand(TINY, sim=0.12, revenue=Decimal("1e6"),
                                                readable=True)])
    assert tiny[0].score == pytest.approx(0.12 * 1.15 / (1 + 0.3 * 1.477121), 1e-4)  # $10M floor
    # a shell's peers may be shells
    assert [c.company_id for c in P.rank("6770", None, [cand(SHELL, sic="6770")])] == [SHELL]


def test_customers_suppliers_and_owners_are_no_peers():
    """Morgan 11-14 (business-2): a company either text names outside competition is a business
    relation (Super Micro builds on NVIDIA's platforms; Southwest sells through Priceline), not a
    peer, unless one names the other as a competitor or they share a 4-digit SIC (TSMC, NVIDIA's
    foundry, is a semiconductor company too); one that holds a majority of the other (Imperial
    Oil, 69.6% Exxon's) never is."""
    nvda = Decimal("2e11")
    smci = cand("SMCI", sic="3571", sim=0.19, revenue=Decimal("2.5e10"), readable=True,
                related=True)
    hpe = cand("HPE", sic="3570", sim=0.12, revenue=Decimal("3e10"), readable=True,
               related=True, named_by_target=True)
    back = cand("BACK", sic="3570", sim=0.12, revenue=Decimal("3e10"), readable=True,
                related=True, names_target=True)
    tsm = cand("TSM", sic="3674", sim=0.1, revenue=None, readable=True, size_unknown=True,
               related=True)
    imo = cand("IMO", sic="3674", sim=0.3, revenue=Decimal("4e10"), readable=True, related=True,
               owned=True, named_by_target=True)
    ranked = P.rank("3674", nvda, [smci, hpe, back, tsm, imo])
    assert [c.company_id for c in ranked] == ["HPE", "BACK", "TSM"]
    assert P.not_a_peer(smci, P.sic_match("3674", "3571"))
    assert not P.not_a_peer(tsm, 4) and P.not_a_peer(imo, 4)


def test_a_parent_and_its_operating_partnership_are_one_business():
    """Restaurant Brands International's stored neighbours (gold.business_peers on hermes,
    2026-12-03): its limited partnership at 0.995, related and in its SIC (5812), was its top peer
    over Yum (0.225). Related but less alike, a company in the target's SIC stays a peer (as
    Imperial Petroleum's spin-off C3is does for it, 0.731)."""
    qsp = cand("0001618755", sic="5812", sim=0.995, revenue=Decimal("9.4e9"), readable=True,
               related=True)
    yum = cand("0001041061", sic="5812", sim=0.225, revenue=Decimal("8e9"), readable=True)
    spun = cand("SPUN", sic="5812", sim=0.731, revenue=Decimal("8e9"), readable=True,
                related=True)
    assert [c.company_id for c in P.rank("5812", Decimal("9.4e9"), [qsp, yum, spun])] == [
        "SPUN", "0001041061"]
    # a fund family's near-identical prospectus text, unrelated, stays (the currency trusts)
    twin = cand("TWIN", sic="5812", sim=1.0, revenue=Decimal("9e9"), readable=True)
    assert not P.not_a_peer(twin, 4)


class BusinessStore(PeerStore):
    """NVDA's stored neighbours: AMD (named in NVDA's Item 1), TSLA, a blank check; TSLA's Item 1
    names NVDA too."""

    def __init__(self, bank=False):
        super().__init__()
        self.bank = bank

    def screen(self, user_id, compiled, known_on=None):
        rows = super().screen(user_id, compiled)
        if AMD in compiled.params.get("ids", []):  # values for every company, as RLS off
            rows.append({**meta(AMD, "ADVANCED MICRO DEVICES INC"), "total": 3,
                         **{f"v{i}": Decimal("3e10") for i in compiled.slots.values()},
                         **{f"src{i}": {"period_end": "2026-09-27", "accession_no": "m",
                                        "form": "10-Q", "filed": "2026-11-04"}
                            for i in compiled.slots.values()}})
        for r in rows:
            r["not_applicable"] = ["gross_margin"] if self.bank else []
            r["sector"], r["sector_industry"] = "Technology", "Semiconductors"
        return rows

    def business_peers(self, user_id, company_id):
        self.calls.append(("business_peers", company_id))
        return {"profile": {"accession_no": "0001045810-26-000021", "section_key": "1",
                            "filed": date(2026, 2, 25), "terms": ["gpu", "accelerated computing"],
                            "computed_at": None},
                "peers": [{"peer_id": TSLA, "similarity": 0.12, "terms": ["autonomous driving"]},
                          {"peer_id": SHELL, "similarity": 0.4, "terms": ["acquisition"]},
                          {"peer_id": AMD, "similarity": 0.25, "terms": ["gpu", "cpu"]}],
                "mentions": [{"company_id": NVDA, "named_id": AMD, "accession_no": "a",
                              "section_key": "1", "char_start": 10, "char_end": 90},
                             {"company_id": TSLA, "named_id": NVDA, "accession_no": "t",
                              "section_key": "1", "char_start": 5, "char_end": 50}]}

    def peer_facts(self, user_id, ids, granted):
        self.calls.append(("peer_facts", tuple(ids), granted))
        sic = {AMD: "3674", TSLA: "3711", SHELL: "6770", BIG: "3674"}
        return {c: {"sic": sic[c], "sector": "Technology" if c in (AMD, BIG) else "Other",
                    "sector_industry": "Semiconductors" if c in (AMD, BIG) else "Other",
                    "filer_category": "large_accelerated", "revenue": Decimal("3e10")}
                for c in ids}

    def size_peers(self, user_id, company_id, sic, granted, revenue, floor, limit):
        self.calls.append(("size_peers", company_id, sic, revenue, floor, limit))
        return []


BIG = "0000831001"  # a large company of NVDA's SIC with no business profile (Citigroup's role)


class SizeStore(BusinessStore):
    """The size fallback's answer: AMD (already a business peer) and BIG."""

    def size_peers(self, user_id, company_id, sic, granted, revenue, floor, limit):
        super().size_peers(user_id, company_id, sic, granted, revenue, floor, limit)
        return [{"company_id": AMD, "revenue": Decimal("3e10")},
                {"company_id": BIG, "revenue": Decimal("8e10")}]

    def screen(self, user_id, compiled, known_on=None):
        rows = super().screen(user_id, compiled)
        if BIG in compiled.params.get("ids", []):
            rows.append({**meta(BIG, "BIG CO"), "total": 4,
                         **{f"v{i}": Decimal("8e10") for i in compiled.slots.values()},
                         **{f"src{i}": {"period_end": "2026-09-30", "accession_no": "b",
                                        "form": "10-Q", "filed": "2026-11-04"}
                            for i in compiled.slots.values()}})
        return rows


def test_large_same_sic_companies_without_a_profile_follow_the_business_peers(token):
    """The owner's size fallback (Riley 28: Citigroup, no Item 1, missing from JPMorgan's)."""
    c = client({"alice": {NVDA: {"financials", "filings"}, AMD: {"financials"},
                          BIG: {"financials"}}}, SizeStore())
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert [p["company_id"] for p in body["peers"]] == [AMD, TSLA, BIG]  # AMD once, BIG last
    big = body["peers"][2]["match"]
    assert big["size_peer"] is True and big["sic_level"] == 4 and big["same_industry"] is True
    assert "similarity" not in big and big["revenue_band"] == "$10B-$100B"
    assert "same SIC code" in body["method"]
    revenue = Decimal("130497000000")
    assert ("size_peers", NVDA, "3674", revenue, revenue * P.SIZE_PEER_SHARE, 7) in c.store.calls
    assert "size_peer" not in body["peers"][0]["match"]
    # the plain BusinessStore finds none: the method says nothing of it
    plain = client({"alice": {NVDA: {"financials", "filings"}}}).get(
        f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert "same SIC code" not in plain["method"]


def test_the_size_fallback_is_for_large_companies_only():
    assert P.size_peer_floor(None) is None
    assert P.size_peer_floor(Decimal("4.9e9")) is None  # a small company's peers are its text's
    assert P.size_peer_floor(Decimal("1e10")) == P.SIZE_PEER_MIN
    assert P.size_peer_floor(Decimal("2.0315e11")) == Decimal("2.0315e11") * Decimal("0.25")


def client(grants, store=None):
    s = store or BusinessStore()
    c = TestClient(create_app(FakeAuthorizer(grants), s, SECRET))
    c.store = s
    return c


def test_business_peers_rank_say_why_and_cite(token):
    c = client({"alice": {NVDA: {"financials", "filings"}, AMD: {"financials"}}})
    r = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["basis"] == "business" and body["business"]["terms"][0] == "gpu"
    assert [p["company_id"] for p in body["peers"]] == [AMD, TSLA]  # the shell is dropped
    amd, tsla = (p["match"] for p in body["peers"])
    assert amd["named_by_target"] == {"accession_no": "a", "section_key": "1",
                                      "char_start": 10, "char_end": 90}
    assert amd["terms"] == ["gpu", "cpu"] and amd["similarity"] == 0.25
    assert amd["same_industry"] is True and amd["sic_level"] == 4
    assert tsla["names_target"]["accession_no"] == "t" and tsla["named_by_target"] is None
    # sizes only for what alice reads: AMD has a band, TSLA none, and no oracle in the score
    assert amd["revenue_band"] == "$10B-$100B" and tsla["revenue_band"] is None
    assert tsla["same_revenue_band"] is False
    assert "Business sections" in body["method"]


class RelationStore(SizeStore):
    """NVDA's Item 1 names TSLA as a customer and BIG (a size peer) as its majority owner."""

    def business_peers(self, user_id, company_id):
        out = super().business_peers(user_id, company_id)
        return {**out, "relations": [
            {"company_id": NVDA, "named_id": TSLA, "ownership": False},
            {"company_id": BIG, "named_id": NVDA, "ownership": True}]}


def test_customers_and_owners_leave_the_list(token):
    """Morgan 11-14: NVDA's text names TSLA (another SIC) as a customer; TSLA stays while its own
    text names NVDA as a competitor, and goes once it doesn't. An owner (BIG, a same-SIC size
    peer) never is a peer."""
    c = client({"alice": {NVDA: {"financials", "filings"}, AMD: {"financials"},
                          BIG: {"financials"}}}, RelationStore())
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert [p["company_id"] for p in body["peers"]] == [AMD, TSLA]  # TSLA names NVDA: stays
    assert "customer, supplier, partner or owner" in body["method"]

    class Customer(RelationStore):
        def business_peers(self, user_id, company_id):
            out = super().business_peers(user_id, company_id)
            return {**out, "mentions": [m for m in out["mentions"] if m["company_id"] != TSLA]}

    c = client({"alice": {NVDA: {"financials", "filings"}, AMD: {"financials"},
                          BIG: {"financials"}}}, Customer())
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert [p["company_id"] for p in body["peers"]] == [AMD]


def test_peers_need_financials_on_the_company_first(token):
    c = client({"alice": {TSLA: {"financials"}}})
    assert c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).status_code == 403
    assert c.store.calls == []


def test_only_readable_peers_when_asked(token):
    c = client({"alice": {NVDA: {"financials", "filings"}, AMD: {"financials"}}})
    body = c.get(f"/v1/companies/{NVDA}/peers?access=financials", headers=token("alice")).json()
    assert [p["company_id"] for p in body["peers"]] == [AMD]


def test_a_bank_is_compared_on_bank_columns(token):
    c = client({"alice": {NVDA: {"financials", "filings"}}}, BusinessStore(bank=True))
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    keys = [col["key"] for col in body["columns"]]
    assert keys[:3] == ["revenue_ttm", "net_interest_income_ttm", "efficiency_ratio_ttm"]
    assert "loans_q" in keys and "deposits_q" in keys and "gross_margin_ttm" not in keys
    asked = c.get(f"/v1/companies/{NVDA}/peers?columns=revenue_ttm",
                  headers=token("alice")).json()
    assert [col["key"] for col in asked["columns"]] == ["revenue_ttm"]  # what was asked wins


def test_the_text_rule_is_parser_peers_own():
    business = pytest.importorskip("filing_parser.business")
    assert (P.TEXT_MAX_AGE_DAYS, P.TEXT_MIN_CHARS) == (business.MAX_AGE_DAYS, business.MIN_CHARS)


# the latest 10-Ks' Item 1 on hermes, 2026-11-09 (accession, length, title)
INTEL = {"accession_no": "0000050863-26-000011", "chars": 143, "title": "Business:"}
GE = {"accession_no": "0000040545-26-000008", "chars": 34, "title": "Business 4-7, 9-10, 71-73"}
MCD = {"accession_no": "0000063908-26-000035", "chars": 23, "title": "Business Page 3"}
CITI = {"accession_no": "0000831001-26-000011", "chars": None, "title": None}  # no sections


@pytest.mark.parametrize("profile,can_read,text,reason", [
    (False, True, INTEL, "cross_reference"),
    (False, True, GE, "cross_reference"),
    (False, True, MCD, "cross_reference"),
    (False, True, CITI, "no_business_section"),
    (False, True, {"chars": 40_000, "title": "Financial Statements"}, "no_business_section"),
    (False, True, {"chars": 40_000, "title": "Business"}, "not_profiled"),
    (False, True, {"chars": 40_000, "title": "Business", "stopped": True}, "stopped_reporting"),
    (False, True, None, "no_annual_report"),
    (False, False, None, "filings_access"),
    (True, True, None, "no_close_peers"),
])
def test_why_peers_fall_back_to_sic_and_size(profile, can_read, text, reason):
    stopped = bool(text and text.get("stopped"))
    assert P.fallback_reason(profile, can_read, text, stopped) == reason
    # stopping explains only a usable section left unread
    assert P.fallback_reason(profile, can_read, text, True) == (
        "stopped_reporting" if reason == "not_profiled" else reason)
    assert reason in P.FALLBACK_REASONS and P.FALLBACK_METHOD[reason].endswith(".")


class TextStore(PeerStore):
    """No business profile; the latest 10-K's Item 1 is `text` (Store.business_text); `stopped`:
    the company stopped reporting (Store.stopped_reporting, migration 260)."""

    def __init__(self, text, stopped=False):
        super().__init__()
        self.text, self.stopped = text, stopped

    def business_text(self, user_id, company_id, days):
        self.calls.append(("business_text", company_id, days))
        return self.text

    def stopped_reporting(self, user_id, company_id):
        self.calls.append(("stopped_reporting", company_id))
        return self.stopped


@pytest.mark.parametrize("text,reason,words", [
    (INTEL, "cross_reference", "cross-reference to pages elsewhere"),
    (CITI, "no_business_section", "no Business section (a 10-K's Item 1"),
    (None, "no_annual_report", "no 10-K or 20-F on file")])
def test_peers_by_sic_and_size_say_why_there_is_no_business_text(token, text, reason, words):
    c = client({"alice": {NVDA: {"financials", "filings"}}}, TextStore(text))
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert body["basis"] == "sic" and body["basis_reason"] == reason
    assert body["method"].startswith("By SIC and size: ") and words in body["method"]
    assert "Same 4-digit SIC first" in body["method"]
    assert ("business_text", NVDA, P.TEXT_MAX_AGE_DAYS) in c.store.calls
    assert [p["company_id"] for p in body["peers"]] == [NVDA, TSLA]  # SIC and size, as before


@pytest.mark.parametrize("stopped,reason,words", [
    (False, "not_profiled", "read weekly"),
    (True, "stopped_reporting", "a Form 15 after its last one")])
def test_a_usable_section_without_a_profile_says_whether_the_company_stopped(token, stopped,
                                                                            reason, words):
    """business-3 profiles no company that stopped reporting (Kenvue): its page says so, not
    "read weekly". Asked only for a usable section."""
    usable = {"accession_no": "x", "chars": 40_000, "title": "Business"}
    c = client({"alice": {NVDA: {"financials", "filings"}}}, TextStore(usable, stopped))
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert body["basis_reason"] == reason and words in body["method"]
    assert ("stopped_reporting", NVDA) in c.store.calls
    c = client({"alice": {NVDA: {"financials", "filings"}}}, TextStore(INTEL, True))
    assert c.get(f"/v1/companies/{NVDA}/peers",
                 headers=token("alice")).json()["basis_reason"] == "cross_reference"
    assert not any(call[0] == "stopped_reporting" for call in c.store.calls)


def test_without_filings_the_text_isnt_read_and_the_plan_is_why(token):
    c = client({"alice": {NVDA: {"financials"}}}, TextStore(INTEL))
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert body["basis_reason"] == "filings_access" and "your plan" in body["method"]
    assert not any(call[0] == "business_text" for call in c.store.calls)


def test_by_business_has_no_fallback_reason(token):
    c = client({"alice": {NVDA: {"financials", "filings"}, AMD: {"financials"}}})
    body = c.get(f"/v1/companies/{NVDA}/peers", headers=token("alice")).json()
    assert body["basis"] == "business" and body["basis_reason"] is None


class CheckStore(BusinessStore):
    REPORTS = {AMD: {"has_financials": True, "sic": "3674", "annual": {"10-K": "2026-02-04"}},
               "0001977102": {"has_financials": False, "sic": "3140",
                              "annual": {"20-F": "2025-12-10"}},
               "0001234567": {"has_financials": False, "sic": "7372",
                              "annual": {"10-K": "2026-03-01"}},
               "0007654321": {"has_financials": False, "sic": "6770", "annual": None}}

    def annual_reports(self, user_id, company_id):
        return self.REPORTS.get(company_id, {"has_financials": False, "sic": None,
                                             "annual": None})


@pytest.mark.parametrize("candidate,ok,reason,form", [
    (AMD, True, None, "10-K"),
    ("0001977102", False, "foreign_filer", "20-F"),   # Birkenstock
    ("0001234567", False, "no_xbrl", "10-K"),
    ("0007654321", False, "no_annual_report", None)])
def test_peer_check_says_why_a_company_cannot_join(token, candidate, ok, reason, form):
    c = client({"alice": {NVDA: {"financials"}, AMD: {"financials"}}}, CheckStore())
    r = c.get(f"/v1/companies/{NVDA}/peers/check/{candidate}", headers=token("alice"))
    assert r.status_code == 200, r.text
    assert (r.json()["ok"], r.json()["reason"], r.json()["annual_form"]) == (ok, reason, form)


def test_peer_check_metadata_only_and_refusals(token):
    c = client({"alice": {NVDA: {"financials"}}}, CheckStore())
    r = c.get(f"/v1/companies/{NVDA}/peers/check/{AMD}", headers=token("alice")).json()
    assert (r["ok"], r["reason"]) == (True, "metadata_only")
    assert c.get(f"/v1/companies/{NVDA}/peers/check/0000000009",
                 headers=token("alice")).status_code == 404
    assert c.get(f"/v1/companies/{TSLA}/peers/check/{AMD}",
                 headers=token("alice")).status_code == 403


class SectorStore(CheckStore):
    def sectors(self, user_id):
        return [{"sector": "Technology", "industry": "Semiconductors", "sic_from": "3674",
                 "sic_to": "3674", "companies": 100},
                {"sector": "Technology", "industry": "Electronic components", "sic_from": "3670",
                 "sic_to": "3673", "companies": 10},
                {"sector": "Technology", "industry": "Electronic components", "sic_from": "3675",
                 "sic_to": "3679", "companies": 30}]


def test_sectors_route_groups_ranges(token):
    c = client({}, SectorStore())
    body = c.get("/v1/sectors", headers=token("carol")).json()
    (tech,) = body["sectors"]
    assert tech["companies"] == 140
    assert tech["industries"][0] == {"name": "Electronic components", "sic": ["3670-3673",
                                     "3675-3679"], "companies": 40}
    assert "not GICS" in body["note"]


def test_screener_rows_carry_co_registrants_and_sector_filters(token):
    c = client({"alice": {NVDA: {"financials"}}})
    r = c.get("/v1/screener?sector=Technology&sector_industry=Semiconductors&sort=sector",
              headers=token("alice"))
    assert r.status_code == 200, r.text
    compiled = c.store.compiled[-1]
    assert compiled.params["sectors"] == ["Technology"]
    assert compiled.params["sector_industries"] == ["Semiconductors"]
    # both given: the tree (test_screener), with the names bound, never in the SQL
    assert "ss.industry = ANY(%(sector_industries)s) OR ss.sector = ANY(ARRAY(" in compiled.sql
    assert "Technology" not in compiled.sql and "Semiconductors" not in compiled.sql
    rows = {x["company_id"]: x for x in r.json()["rows"]}
    assert rows[NVDA]["co_registrants"][0]["company_id"] == TSLA
    assert rows[TSLA]["co_registrants"] == []


def test_saved_comps_and_screens_accept_f4_fields():
    """A bank's comps columns and a screen's sector filter and grouping save (web
    compare/state.ts COMPARE_COLUMNS, companies/screen.ts); unknown ones are still refused."""
    from pydantic import ValidationError

    from query_api.workspaces import CompsState, ScreenState

    comps = CompsState(target=NVDA, cols=["revenue_ttm", "net_interest_income_ttm", "deposits_q",
                                          "cet1_ratio_q"])
    assert comps.cols is not None and comps.cols[-1] == "cet1_ratio_q"
    screen = ScreenState(sector="Financials", sector_industry="Banks & thrifts", sort="sector")
    assert screen.sort == "sector"
    with pytest.raises(ValidationError):
        CompsState(target=NVDA, cols=["salary_ttm"])  # type: ignore[list-item]
    with pytest.raises(ValidationError):
        ScreenState(sort="-salary")
    # several sectors and industries save as lists; one stays the string it always was
    several = ScreenState.model_validate({"sector": ["Utilities", "Materials"],
                                          "sector_industry": ["Metals & mining"]})
    assert several.model_dump(exclude_none=True) == {
        "sector": ["Utilities", "Materials"], "sector_industry": ["Metals & mining"]}
    assert screen.model_dump(exclude_none=True)["sector"] == "Financials"
    for bad in ({"sector": []}, {"sector": ["x" * 41]}, {"sector": ["Energy"] * 13},
                {"sector_industry": ["Coal"] * 21}, {"sector_industry": [""]},
                {"sector": [3]}):
        with pytest.raises(ValidationError):
            ScreenState.model_validate(bad)
