"""Per-share figures on one share basis (query_api.per_share; Riley, test 6; owner decisions 1 and
2): split-adjusted history, derived fiscal Q4 and TTM, as filed one parameter away. Fixtures are
production's Store.per_share_inputs answers (hermes, 2026-11-15) for NVIDIA (4-for-1 in 2021,
10-for-1 in 2024), JPMorgan (preferred dividends) and Deckers (6-for-1 in 2024)."""

import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from query_api.app import create_app
from query_api.notes import _split_events
from query_api.per_share import compute, splits

from .conftest import SECRET
from .test_api import NVDA, FakeAuthorizer

FIXTURES = Path(__file__).parent / "fixtures" / "per_share"


def inputs(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def at(rows: list[dict], metric: str, end: str) -> dict:
    return next(r for r in rows if r["metric"] == metric and r["period_end"] == end)


def test_splits_come_from_the_split_notes_with_their_first_restating_filing():
    got = splits(inputs("nvda")["findings"])
    assert [(s["label"], s["first_filed"].isoformat()) for s in got] == [
        ("4-for-1", "2021-08-20"), ("10-for-1", "2024-08-28")]
    assert [s["label"] for s in splits(inputs("deck")["findings"])] == ["6-for-1"]
    assert splits(inputs("jpm")["findings"]) == []


def test_every_year_is_on_todays_share_basis_with_what_was_filed_kept():
    """Riley 1: FY2019 $6.63 on 625M shares, FY2020 $1.13 on 2.47B, FY2023 $0.17 on 25.07B."""
    rows = compute(inputs("nvda"), "annual")["rows"]
    fy19 = at(rows, "eps_diluted", "2019-01-27")
    assert (fy19["value"], fy19["as_filed"]) == ("0.1658", "6.63")
    assert [s["label"] for s in fy19["splits"]] == ["4-for-1", "10-for-1"]
    fy20 = at(rows, "eps_diluted", "2020-01-26")  # restated by NVIDIA itself after the 4-for-1
    assert (fy20["value"], fy20["as_filed"]) == ("0.113", "1.13")
    assert [s["label"] for s in fy20["splits"]] == ["10-for-1"]
    fy23 = at(rows, "eps_diluted", "2023-01-29")  # restated after both: as filed
    assert (fy23["value"], fy23["splits"]) == (fy23["as_filed"], [])
    shares19 = at(rows, "weighted_shares_diluted", "2019-01-27")
    assert Decimal(shares19["value"]) == Decimal(shares19["as_filed"]) * 40
    # one basis: every year's diluted shares within 10% of the next year's
    shares = sorted((r["period_end"], Decimal(r["value"])) for r in rows
                    if r["metric"] == "weighted_shares_diluted" and r["period_end"] >= "2018")
    assert all(abs(b / a - 1) < Decimal("0.1")
               for (_, a), (_, b) in zip(shares, shares[1:], strict=False))


def test_as_filed_is_each_filings_own_figure():
    rows = compute(inputs("nvda"), "annual", "as_filed")["rows"]
    assert at(rows, "eps_diluted", "2019-01-27")["value"] == "6.63"
    assert all(r["splits"] == [] for r in rows)


def test_a_quarter_the_company_never_restated_takes_the_split_after_its_filing():
    """NVIDIA's Apr 2023 quarter is only ever filed before the 10-for-1 (gold: 0.82 on 2.49B)."""
    rows = compute(inputs("nvda"), "quarter")["rows"]
    q = at(rows, "eps_diluted", "2023-04-30")
    assert (q["value"], q["as_filed"], [s["label"] for s in q["splits"]]) == ("0.082", "0.82",
                                                                               ["10-for-1"])
    assert at(rows, "weighted_shares_diluted", "2023-04-30")["value"] == "24900000000"


def test_fiscal_q4_is_derived_from_its_net_income_and_derived_shares():
    """Riley 7: Q4 EPS read "—". Q4 = net income / Q4 diluted shares (owner decision 2)."""
    rows = compute(inputs("nvda"), "quarter")["rows"]
    q4 = at(rows, "eps_diluted", "2026-01-25")
    assert q4["value_source"] == "derived" and q4["fiscal_period"] == "FY2026 Q4"
    assert q4["derivation"]["method"] == "q4_eps"
    roles = [i["role"] for i in q4["derivation"]["inputs"]]
    assert roles == ["Q4 net income", "Q4 shares", "year"]
    # the year less nine months, to the cent: $4.90 - ($0.76 + $1.08 + $1.30) = $1.76
    assert abs(Decimal(q4["value"]) - Decimal("1.76")) < Decimal("0.005")
    shares = at(rows, "weighted_shares_diluted", "2026-01-25")
    assert shares["derivation"]["method"] == "q4_shares"
    assert 24_400_000_000 < int(shares["value"]) < 24_483_000_000  # below Q3's: buybacks
    assert "note" not in q4["derivation"]  # $0.17 rounding isn't a preferred dividend


def test_preferred_dividends_come_off_a_derived_q4():
    """JPMorgan's Q4 2024 diluted EPS was $4.81; net income / shares alone is $4.93."""
    rows = compute(inputs("jpm"), "quarter")["rows"]
    q4 = at(rows, "eps_diluted", "2024-12-31")
    assert abs(Decimal(q4["value"]) - Decimal("4.81")) < Decimal("0.05")
    assert "available to common" in q4["derivation"]["note"]


def test_ttm_eps_is_the_four_quarters_added():
    """Riley 6: TTM EPS read "n/a". The market convention: the four quarters' EPS added."""
    out = compute(inputs("nvda"), "ttm")
    t = at(out["rows"], "eps_diluted", "2026-01-25")
    parts = [Decimal(i["value"]) for i in t["derivation"]["inputs"]]
    assert len(parts) == 4 and Decimal(t["value"]) == sum(parts)
    assert t["derivation"]["inputs"][-1].get("derived") is True  # its Q4
    assert abs(Decimal(t["value"]) - Decimal("4.90")) < Decimal("0.01")  # the 10-K's year
    shares = at(out["rows"], "weighted_shares_diluted", "2026-01-25")
    assert shares["derivation"]["method"] == "ttm_shares"


def test_as_filed_never_adds_quarters_across_a_split():
    adjusted = {r["period_end"] for r in compute(inputs("deck"), "ttm")["rows"]
                if r["metric"] == "eps_diluted"}
    filed = {r["period_end"] for r in compute(inputs("deck"), "ttm", "as_filed")["rows"]
             if r["metric"] == "eps_diluted"}
    assert filed < adjusted  # the windows across the 6-for-1 drop out as filed
    deck = compute(inputs("deck"), "annual")["rows"]
    fy22 = at(deck, "eps_diluted", "2022-03-31")
    assert (fy22["value"], fy22["as_filed"]) == ("2.71", "16.26")


def test_a_q4_whose_year_and_quarters_disagree_is_left_out():
    data = inputs("nvda")
    for r in data["annual"]:  # the year's EPS off by a dollar: no one share count fits
        if r["metric"] == "eps_diluted" and r["period_end"] == "2026-01-25":
            r["value"] = str(Decimal(r["value"]) + 1)
    rows = compute(data, "quarter")["rows"]
    assert not [r for r in rows if r["metric"] == "eps_diluted" and r["period_end"] == "2026-01-25"]


def with_originals(name: str = "nvda") -> dict:
    """Production's inputs with gold.per_share_originals' answer (hermes, 2026-11-18)."""
    return {**inputs(name), "originals": json.loads((FIXTURES / f"{name}-originals.json")
                                                     .read_text())["originals"]}


def test_as_filed_reads_each_quarters_own_filing_never_a_later_comparative():
    """Riley, test 10, finding 4: Jul 2023 read $0.25, the Aug 2024 10-Q's split-recast
    comparative, beside $0.82 for Apr 2023. Its own 10-Q (Aug 28, 2023) says $2.48."""
    gold = at(compute(inputs("nvda"), "quarter", "as_filed")["rows"], "eps_diluted", "2023-07-30")
    assert gold["value"] == "0.25"  # what gold holds: the latest filing to state the quarter
    rows = compute(with_originals(), "quarter", "as_filed")["rows"]
    q = at(rows, "eps_diluted", "2023-07-30")
    assert (q["value"], q["citation"]["accession_no"], q["citation"]["filed"]) == (
        "2.48", "0001045810-23-000175", "2023-08-28")
    assert at(rows, "eps_diluted", "2023-04-30")["value"] == "0.82"
    assert at(rows, "weighted_shares_diluted", "2023-07-30")["value"] == "2499000000"
    # a year as its own 10-K stated it: FY2023 $1.74 (Feb 2023), not FY2025's comparative $0.17
    years = compute(with_originals(), "annual", "as_filed")["rows"]
    assert at(years, "eps_diluted", "2023-01-29")["value"] == "1.74"
    # split-adjusted doesn't read them: gold's latest figure, then the splits after it
    adjusted = compute(with_originals(), "quarter")["rows"]
    assert at(adjusted, "eps_diluted", "2023-07-30")["value"] == at(
        compute(inputs("nvda"), "quarter")["rows"], "eps_diluted", "2023-07-30")["value"]


def test_as_filed_from_originals_still_adds_quarters_only_on_one_share_basis():
    rows = compute(with_originals(), "ttm", "as_filed")["rows"]
    ttm = {r["period_end"] for r in rows if r["metric"] == "eps_diluted"}
    # the windows across the Jun 2024 10-for-1 (first restated Aug 28, 2024) drop out
    assert not {"2024-07-28", "2024-10-27", "2025-01-26"} & ttm
    # the four quarters to Apr 2024, each filed before it: $17.10 on the old basis
    assert at(rows, "eps_diluted", "2024-04-28")["value"] == "17.0978"
    assert "2026-07-26" in ttm


def test_a_10k_that_restated_a_year_for_the_split_is_on_the_new_basis():
    """Morgan, test 11, finding 1: Walmart's 3-for-1 (Feb 2024). The findings' first restating
    filing is the 10-Q of 2024-06-07, but the 10-K of 2024-03-15 already states FY2022 at $1.62
    on 8,415M shares (its own 10-K: $4.87 on 2,805M); the split was applied again: $0.54 on
    25.25B. wmt.json: production's per_share_inputs with originals (hermes, 2026-11-18)."""
    data = inputs("wmt")
    assert [(s["label"], s["first_filed"].isoformat()) for s in splits(data["findings"])] == [
        ("3-for-1", "2024-06-07")]  # the findings alone
    out = compute(data, "annual")
    assert [(s["label"], s["first_filed"], s["first_accession"]) for s in out["splits"]] == [
        ("3-for-1", "2024-03-15", "0000104169-24-000056")]
    rows = out["rows"]
    fy22 = at(rows, "eps_diluted", "2022-01-31")
    assert (fy22["value"], fy22["as_filed"], fy22["splits"]) == ("1.62", "1.62", [])
    assert at(rows, "weighted_shares_diluted", "2022-01-31")["value"] == "8415000000"
    # a year only its own 10-K stated, before the split: divided by 3 (FY2021 $4.75)
    fy21 = at(rows, "eps_diluted", "2021-01-31")
    assert (fy21["as_filed"], fy21["value"]) == ("4.75", "1.5833")
    assert [s["label"] for s in fy21["splits"]] == ["3-for-1"]
    # one share basis: every year's diluted shares within 10% of the next year's
    shares = sorted((r["period_end"], Decimal(r["value"])) for r in rows
                    if r["metric"] == "weighted_shares_diluted")
    assert all(abs(b / a - 1) < Decimal("0.1")
               for (_, a), (_, b) in zip(shares, shares[1:], strict=False))
    # the fiscal Q4 FY2022 can now be derived: the year and its quarters share one basis
    q4 = at(compute(data, "quarter")["rows"], "eps_diluted", "2022-01-31")
    assert q4["value_source"] == "derived"
    # without the originals (an older caller) the findings' date stands, as before
    no_originals = {k: v for k, v in data.items() if k != "originals"}
    assert at(compute(no_originals, "annual")["rows"], "eps_diluted", "2022-01-31")["value"] \
        == "0.54"


def test_a_10k_long_before_a_split_restated_another_one():
    """CSX split 3-for-1 in 2011 and again in 2021; only the second is in the findings. A 10-K of
    2013 stating 2010 at 3x its first filing is the 2011 split, not evidence that the 2021 one
    took effect then: a 10-K counts only within NEW_BASIS_DAYS of the split's first findings."""
    data = inputs("wmt")
    late = {"restated_filed": "2025-06-07"}  # the same split, first restated a year later
    data["findings"] = [{**f, "detail": {**f["detail"], **late}} if f["period_end"] >= "2023"
                        else f for f in data["findings"]]
    out = compute(data, "annual")
    # the 10-K of 2025-03-14 (FY2023 restated) is near enough; the one of 2024-03-15 isn't
    assert [(s["label"], s["first_filed"]) for s in out["splits"]] == [("3-for-1", "2025-03-14")]
    assert at(out["rows"], "eps_diluted", "2022-01-31")["value"] == "0.54"


def test_a_10k_only_moves_a_split_it_reflects():
    """NVIDIA's two splits keep their first restating 10-Qs: its 10-Ks restated after them."""
    out = compute(with_originals(), "annual")
    assert [(s["label"], s["first_filed"]) for s in out["splits"]] == [
        ("4-for-1", "2021-08-20"), ("10-for-1", "2024-08-28")]
    assert out["rows"] == compute(inputs("nvda"), "annual")["rows"]


class Store:
    def __init__(self):
        self.calls = []

    def per_share_inputs(self, user_id, company_id, as_of=None):
        self.calls.append(company_id)
        return with_originals()  # Store reads the originals in the same session (155)


@pytest.fixture
def client():
    store = Store()
    auth = FakeAuthorizer({"alice": {NVDA: {"financials"}}})
    return TestClient(create_app(auth, store, SECRET)), store


def test_the_route_checks_the_tier_first_and_cites_each_figure(client, token):
    c, store = client
    r = c.get(f"/v1/companies/{NVDA}/per-share", headers=token("bob"))
    assert r.status_code == 403 and store.calls == []
    r = c.get(f"/v1/companies/{NVDA}/per-share", params={"view": "ttm", "quarters": 4},
              headers=token("alice"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["view"], body["shares"]) == ("ttm", "adjusted")
    assert [s["label"] for s in body["splits"]] == ["4-for-1", "10-for-1"]
    by = {}
    for row in body["rows"]:
        by.setdefault(row["metric"], []).append(row)
        assert row["citation"]["filing_url"].startswith("https://www.sec.gov/Archives/")
        assert "filer_cik" not in row["citation"] and "calendar_primary" not in row
    assert all(len(v) <= 4 for v in by.values())
    filed = c.get(f"/v1/companies/{NVDA}/per-share",
                  params={"view": "annual", "shares": "as_filed"}, headers=token("alice")).json()
    assert at(filed["rows"], "eps_diluted", "2019-01-27")["value"] == "6.63"
    store.calls.clear()
    c.get(f"/v1/companies/{NVDA}/per-share", headers=token("alice"))
    assert store.calls == [NVDA]


def test_a_split_dated_by_a_filing_it_doesnt_explain_still_serves(token):
    """HEICO's seven 5-for-4s (production's inputs, 2026-12-04): the 2018 June split is dated by
    the 10-Q of 2018-05-31, which restates no figure that split explains (theirs are 2018-08-31 and
    later). The route raised StopIteration (HTTP 500) looking for that filing among them."""
    heico = "0000046619"
    data = inputs("heico")

    class HeicoStore:
        def per_share_inputs(self, user_id, company_id, as_of=None):
            return data

    auth = FakeAuthorizer({"alice": {heico: {"financials"}}})
    c = TestClient(create_app(auth, HeicoStore(), SECRET))  # type: ignore[arg-type]
    for view in ("quarter", "ttm"):
        r = c.get(f"/v1/companies/{heico}/per-share", params={"view": view},
                  headers=token("alice"))
        assert r.status_code == 200, r.text
    got = [(s["label"], s["first_filed"], s["first_accession"]) for s in r.json()["splits"]]
    assert [g[1] for g in got] == ["2011-09-01", "2012-05-31", "2013-12-19", "2017-05-25",
                                   "2018-03-01", "2018-05-31", "2019-05-30"]
    assert got[5] == ("5-for-4", "2018-05-31", "0000046619-18-000056")
    assert all(s["first_accession"] for s in r.json()["splits"])
    june = next(e for e in _split_events(data["findings"]) if str(e["first_filed"]) == "2018-05-31")
    assert "0000046619-18-000056" not in {f["detail"]["restated_accession"]
                                          for f in june["findings"]}


def test_a_filer_with_no_diluted_share_count_gets_its_fiscal_q4_and_ttm_from_basic_shares():
    """Exxon (production's inputs, 2026-12-03) tags diluted EPS equal to basic and no diluted
    weighted shares since 2014: its newest TTM diluted EPS was 2014-09-30 (7.9531), which the
    Overview showed as its twelve-month EPS."""
    xom = inputs("xom")
    assert not [r for r in xom["quarters"]
                if r["metric"] == "weighted_shares_diluted" and r["period_end"] >= "2014"]
    q4 = at(compute(xom, "quarter")["rows"], "eps_diluted", "2025-12-31")
    # FY2025 $6.70 (10-K 0000034088-26-000045) less Q1-Q3's 1.76 + 1.64 + 1.76 = 1.54
    assert (q4["value"], q4["value_source"]) == ("1.5355", "derived")
    assert q4["derivation"]["inputs"][1]["metric"] == "weighted_shares_basic"
    assert "basic weighted shares are used" in q4["derivation"]["note"]
    # no diluted share count is made from basic ones
    assert not [r for r in compute(xom, "quarter")["rows"]
                if r["metric"] == "weighted_shares_diluted" and r["period_end"] >= "2014"]
    ttm = [r for r in compute(xom, "ttm")["rows"] if r["metric"] == "eps_diluted"]
    assert (ttm[0]["period_end"], ttm[0]["value"]) == ("2026-09-30", "9.7355")
    fy25 = at(ttm, "eps_diluted", "2025-12-31")
    assert abs(Decimal(fy25["value"]) - Decimal("6.70")) < Decimal("0.01")


def test_a_q4_from_basic_shares_needs_diluted_eps_equal_to_basic_everywhere():
    xom = inputs("xom")
    for r in xom["quarters"]:  # Q2 2025's diluted EPS a cent under basic: no Q4 for FY2025
        if r["metric"] == "eps_diluted" and r["period_end"] == "2025-06-30":
            r["value"] = "1.63"
    rows = compute(xom, "quarter")["rows"]
    assert not [r for r in rows if r["metric"] == "eps_diluted" and r["period_end"] == "2025-12-31"]
    assert at(rows, "eps_diluted", "2024-12-31")["value_source"] == "derived"


def test_four_splits_of_one_ratio_put_stonex_on_one_share_basis():
    """StoneX (production's inputs, 2026-12-03): four 3-for-2 splits from 2024 to 2026, read until
    2026-12-02 as one dated 2024-02-06, so "split-adjusted" diluted shares went 31M, 47M, 74M,
    112M, 54M, 124M quarter to quarter."""
    snex = inputs("snex")
    assert [(s["label"], str(s["first_filed"])) for s in splits(snex["findings"])] == [
        ("3-for-2", "2024-02-06"), ("3-for-2", "2025-05-07"), ("3-for-2", "2026-05-06"),
        ("3-for-2", "2026-08-05")]
    rows = [r for r in compute(snex, "quarter")["rows"]
            if r["metric"] == "weighted_shares_diluted" and r["period_end"] >= "2021-12-31"]
    counts = [Decimal(r["value"]) for r in rows]  # newest first
    assert all(abs(a / b - 1) < Decimal("0.07") for a, b in zip(counts, counts[1:], strict=False))
    q2 = at(rows, "weighted_shares_diluted", "2025-12-31")
    assert (q2["as_filed"], q2["value"]) == ("53654586", "120722818")  # x2.25: filed before two


def test_a_q4_after_an_ipo_is_checked_in_money_not_by_adding_eps():
    """CoreWeave (production's inputs, 2026-12-03): its 2025 IPO took the diluted count from 249M
    in Q1 to 487M in Q2. The year's EPS less Q1-Q3's (-2.75 + 2.22 = -0.53 basic) is no Q4 EPS
    when the count moves, so the check refused the Q4 (-0.92) and with it every TTM EPS after
    2025-09-30, the Overview's twelve-month EPS a year stale. In money it agrees: the year's EPS x
    shares less Q1-Q3's EPS x shares, over Q4's shares, is -0.89."""
    crwv = inputs("crwv")
    rows = compute(crwv, "quarter")["rows"]
    basic = at(rows, "eps_basic", "2025-12-31")
    assert (basic["value"], basic["value_source"]) == ("-0.9167", "derived")
    assert at(rows, "weighted_shares_basic", "2025-12-31")["value"] == "505456522"
    ttm = [r for r in compute(crwv, "ttm")["rows"] if r["metric"] == "eps_diluted"]
    assert (ttm[0]["period_end"], ttm[0]["value"]) == ("2026-09-30", "-4.7469")


def test_a_q4_with_one_share_count_is_still_checked_by_adding_eps():
    """Where Q1-Q3's and the year's counts are within 15% (NVIDIA's), only the year's EPS less
    Q1-Q3's checks a Q4: a Q4 net income $1B off is refused, though in money it would agree."""
    data = inputs("nvda")
    for r in data["quarters"]:
        if r["metric"] == "net_income" and r["period_end"] == "2026-01-25":
            r["value"] = str(Decimal(r["value"]) * Decimal("1.5"))
    rows = compute(data, "quarter")["rows"]
    assert not [r for r in rows if r["metric"] == "eps_diluted" and r["period_end"] == "2026-01-25"]


def test_two_splits_in_one_window_put_sunshine_on_one_share_basis():
    """Sunshine Biopharma (production's inputs, 2026-12-03): a 1-for-10 first on its basis in the
    10-Q of 2026-08-13 and a 1-for-20 in the 10-Q of 2026-11-12, whose Q3 2025 restatement
    (x1/200) holds both. Until 2026-12-03 the 1-for-20 went unseen: Q1-Q3 2026 basic EPS read
    -2.5, -1.15 and -5.2, three share bases."""
    data = inputs("sunshine")
    assert [(s["label"], str(s["first_filed"])) for s in splits(data["findings"])] == [
        ("1-for-100", "2024-05-20"), ("1-for-10", "2026-08-13"), ("1-for-20", "2026-11-12")]
    rows = compute(data, "quarter")["rows"]
    got = [(Decimal(at(rows, "eps_basic", end)["value"]), at(rows, "eps_basic", end)["as_filed"])
           for end in ("2026-03-31", "2026-06-30", "2026-09-30")]
    assert got == [(Decimal("-50"), "-0.25"), (Decimal("-23"), "-1.15"), (Decimal("-5.2"), "-5.2")]
    assert [s["label"] for s in at(rows, "eps_basic", "2026-03-31")["splits"]] == [
        "1-for-10", "1-for-20"]


PLAIN = re.compile(r"-?\d+(?:\.\d+)?")  # tributary_agent/verify.py `_number`: a value it reads


def _strings(out: dict) -> list[tuple[str, str]]:
    """Every value string compute() serves: each row's value and as-filed figure and its
    derivation's inputs."""
    got = []
    for r in out["rows"]:
        where = f'{r["metric"]} {r["period_end"]}'
        got += [(where, r[k]) for k in ("value", "as_filed") if r.get(k) is not None]
        got += [(where, i["value"]) for i in (r.get("derivation") or {}).get("inputs", [])
                if i.get("value") is not None]
    return got


# --- rule 6: measuring units (243, IAS 29) --------------------------------------------------------
# No company in a currency of gold.measuring_units has three quarterly EPS and a year in gold
# (hermes, 2026-12-05: Banco Galicia 4 quarters over two years, Telecom Argentina 2), so rule 6
# changes nothing served today. JPMorgan's recorded inputs, as they are (dollars) and with their
# currency read as pesos (every value, period and filing as recorded), stand in for one.
UNITS = [{"currency": "ARS", "applies_from": "2018-07-01"},
         {"currency": "TRY", "applies_from": "2022-06-30"}]


def as_pesos(data: dict) -> dict:
    out = json.loads(json.dumps(data))
    for k in ("quarters", "annual", "originals"):
        for r in out.get(k) or []:
            if isinstance(r.get("unit"), str) and r["unit"].startswith("USD"):
                r["unit"] = "ARS" + r["unit"][3:]
    return out


def derived(rows: list[dict]) -> list[tuple[str, str]]:
    return sorted((r["metric"], r["period_end"]) for r in rows if r["value_source"] == "derived")


def test_dollars_are_never_in_a_measuring_unit():
    for view in ("quarter", "ttm"):
        assert compute({**inputs("jpm"), "measuring_units": UNITS}, view) == \
            compute(inputs("jpm"), view)


def test_no_q4_or_ttm_eps_from_two_filings_in_a_measuring_unit():
    """243: in pesos, JPMorgan's FY2023-2025 Q4s would be the 10-K's year less three 10-Qs' (each
    filing's own pesos): no Q4 EPS, nor the share count derived and checked with it; no TTM EPS
    of four filings' quarters, and no TTM share count without its Q4's. Before 243 (no
    measuring units read) the same pesos derive all of them."""
    pesos = as_pesos(inputs("jpm"))
    assert derived(compute(pesos, "quarter")["rows"]) == \
        derived(compute(inputs("jpm"), "quarter")["rows"])
    q4s = {(m, e) for m, e in derived(compute(pesos, "quarter")["rows"])}
    assert ("eps_diluted", "2024-12-31") in q4s and len(q4s) == 12
    assert derived(compute({**pesos, "measuring_units": UNITS}, "quarter")["rows"]) == []
    assert len(derived(compute(pesos, "ttm")["rows"])) == 48
    assert derived(compute({**pesos, "measuring_units": UNITS}, "ttm")["rows"]) == []
    # the reported quarters stay, each its own filing's
    kept = compute({**pesos, "measuring_units": UNITS}, "quarter")["rows"]
    assert at(kept, "eps_diluted", "2024-09-30")["value_source"] == "reported"


def test_a_measuring_unit_reads_only_filings_from_its_day():
    """The day is the currency's: read as lira (TRY from 2022-06-30), JPMorgan's FY2023-2025 Q4s
    are all filed after it and go; with the day after every filing, all stay."""
    lira = json.loads(json.dumps(as_pesos(inputs("jpm"))).replace('"ARS', '"TRY'))
    assert derived(compute({**lira, "measuring_units": UNITS}, "quarter")["rows"]) == []
    later = [{"currency": "TRY", "applies_from": "2099-01-01"}]
    assert len(derived(compute({**lira, "measuring_units": later}, "quarter")["rows"])) == 12


@pytest.mark.parametrize("name", sorted(p.stem for p in FIXTURES.glob("*.json")))
def test_every_value_is_a_plain_decimal(name):
    """A computed figure that is a multiple of 10 was served in exponent form: Sunshine
    Biopharma's split-adjusted Q1 2026 basic EPS as "-5E+1" (Decimal.normalize()), a TTM of
    exactly 10 as "1E+1". The agent's verify.py reads a value only as plain digits, so a correct
    citation of such a quarter went unverified; the API, MCP tools and add-ins served the
    exponent."""
    for view in ("quarter", "ttm", "annual"):
        for basis in ("adjusted", "as_filed"):
            for where, v in _strings(compute(inputs(name), view, basis)):  # type: ignore[arg-type]
                assert isinstance(v, str) and PLAIN.fullmatch(v), (view, basis, where, v)
