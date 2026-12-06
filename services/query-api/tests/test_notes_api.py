"""Data notes routes with fake layers: financials tier checked first, companies only from
readable(), and the note shapes (kinds, filings, newest first)."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from query_api.app import create_app
from query_api.notes import _split_events, accessions_of, note_date, shape

from .conftest import SECRET
from .test_api import NVDA, TSLA, FakeAuthorizer

AAPL = "0000320193"
GRANTS = {"bob": {NVDA: {"financials", "filings"}, TSLA: {"filings"}},
          "alice": {AAPL: {"financials"}}}
CHECKED = datetime(2026, 10, 20, 6, tzinfo=UTC)
ORIG, RESTATED, Q4 = "0001045810-25-000023", "0001045810-26-000021", "0001045810-26-000075"


class Store:
    def __init__(self, fiscal=(), units=()):
        self.calls = []
        self.fiscal = list(fiscal)
        self.units = list(units)

    def data_notes(self, user_id, company_ids, derived, limit):
        self.calls.append(("data_notes", user_id, tuple(company_ids), derived, limit))
        findings = [
            {"company_id": c, "check_name": "restatement", "severity": "info",
             "metric": "revenue", "period_end": date(2025, 4, 27),
             "detail": {"original_accession": ORIG, "original_filed": "2025-05-28",
                        "restated_accession": RESTATED, "restated_filed": "2026-02-25",
                        "change": 0.0123},
             "checked_at": CHECKED} for c in company_ids
        ] + [{"company_id": company_ids[0], "check_name": "series_gap", "severity": "warning",
              "metric": "capex", "period_end": date(2019, 7, 28),
              "detail": {"missing_from": "2019-01-28", "missing_to": "2019-04-28"},
              "checked_at": CHECKED}]
        derived_rows = [{"company_id": company_ids[0], "metric": "revenue", "quarters": 9,
                         "first_period_end": date(2017, 1, 29),
                         "latest_period_end": date(2026, 1, 25), "latest_accession": Q4}]
        behind = [{"company_id": company_ids[0], "facts_filed": date(2026, 5, 28),
                   "accession_no": "0001045810-26-000099", "form": "10-Q",
                   "filing_date": date(2026, 8, 27), "cik": "0001045810"}]
        return {"findings": findings, "derived": derived_rows if derived else [],
                "behind": behind, "checked_at": CHECKED}

    def filing_refs(self, user_id, accessions):
        self.calls.append(("filing_refs", user_id, tuple(accessions)))
        return {a: {"form": "10-K", "filed": date(2026, 2, 25), "cik": "0001045810",
                    "period_end": date(2026, 1, 25)} for a in accessions}

    def fiscal_year_changes(self, user_id, company_ids):
        self.calls.append(("fiscal_year_changes", user_id, tuple(company_ids)))
        return [r for r in self.fiscal if r["company_id"] in company_ids]

    def measuring_unit_companies(self, user_id, company_ids):
        self.calls.append(("measuring_unit_companies", user_id, tuple(company_ids)))
        return [r for r in self.units if r["company_id"] in company_ids]

    def coverage(self, user_id, company_id):
        self.calls.append(("coverage", user_id, company_id))
        return [{"kind": "documents_missing", "cause": "partial", "reason": "fixable",
                 "detail": {"expected": 40, "stored": 12, "last_filed": "2026-08-27"},
                 "first_seen": CHECKED},
                {"kind": "history_short", "cause": "revenue_tag", "reason": "fixable",
                 "detail": {"figures_from": "2009-06-30", "revenue_from": "2017-03-31",
                            "first_xbrl_report": "2009-11-02"},
                 "first_seen": CHECKED}]


def client(grants=GRANTS, down=False, fiscal=(), units=()):
    store = Store(fiscal, units)
    auth = FakeAuthorizer(grants, down)
    c = TestClient(create_app(auth, store, SECRET))
    c.store, c.authz = store, auth  # type: ignore[attr-defined]
    return c


def test_company_notes_need_financials_and_check_first(token):
    c = client()
    r = c.get(f"/v1/companies/{TSLA}/data-notes", headers=token("bob"))  # filings only
    assert r.status_code == 403
    assert c.store.calls == []  # type: ignore[attr-defined]
    assert c.authz.checks == [("bob", "financials", TSLA)]  # type: ignore[attr-defined]


def test_unknown_and_ungranted_company_look_the_same(token):
    c = client()
    a = c.get("/v1/companies/0000000001/data-notes", headers=token("alice"))
    b = c.get(f"/v1/companies/{NVDA}/data-notes", headers=token("alice"))
    assert (a.status_code, a.json()) == (b.status_code, b.json())
    assert a.status_code == 403


def test_company_notes_shapes(token):
    c = client()
    r = c.get(f"/v1/companies/{NVDA}/data-notes", headers=token("bob"))
    assert r.status_code == 200
    body = r.json()
    assert body["checked_at"].startswith("2026-10-20T06:00:00")
    kinds = [n["kind"] for n in body["notes"]]
    # newest first: the missing 10-Q (Aug 2026), the restatement (filed Feb 2026), derived
    # quarters (latest period Jan 2026), the 2019 gap
    assert kinds == ["companyfacts_behind", "restatement", "derived_quarters", "series_gap"]
    behind, restated, derived, gap = body["notes"]
    assert behind["severity"] == "warning"
    assert behind["detail"] == {"missing_filings": 1, "missing_filed": "2026-08-27",
                                "facts_latest_filed": "2026-05-28"}
    assert behind["filings"][0]["filing_url"].endswith("/1045810/000104581026000099/")
    assert [(f["role"], f["accession_no"]) for f in restated["filings"]] == [
        ("original", ORIG), ("restated", RESTATED)]
    assert restated["filings"][0]["form"] == "10-K"
    assert derived["detail"]["quarters"] == 9
    assert derived["filings"][0]["accession_no"] == Q4
    assert gap["filings"] == []
    assert ("data_notes", "bob", (NVDA,), True, 1000) in c.store.calls  # type: ignore[attr-defined]


def test_company_notes_say_what_is_missing_and_why(token):
    """076: the coverage sweep's gaps, most telling first, each with cause, reason and since."""
    c = client()
    body = c.get(f"/v1/companies/{NVDA}/data-notes", headers=token("bob")).json()
    assert body["coverage"] == [
        {"kind": "history_short", "cause": "revenue_tag", "reason": "fixable",
         "since": "2026-10-20", "detail": {"figures_from": "2009-06-30",
                                          "revenue_from": "2017-03-31",
                                          "first_xbrl_report": "2009-11-02"}},
        {"kind": "documents_missing", "cause": "partial", "reason": "fixable",
         "since": "2026-10-20", "detail": {"expected": 40, "stored": 12,
                                          "last_filed": "2026-08-27"}}]
    assert ("coverage", "bob", NVDA) in c.store.calls  # type: ignore[attr-defined]
    # only on the company's own page, never across companies
    assert "coverage" not in c.get("/v1/data-notes", headers=token("bob")).json()


def test_recent_notes_cover_readable_financials_only(token):
    c = client()
    r = c.get("/v1/data-notes?limit=2", headers=token("bob"))
    assert r.status_code == 200
    body = r.json()
    assert body["companies"] == 1
    assert [n["kind"] for n in body["notes"]] == ["companyfacts_behind", "restatement"]
    # TSLA (filings only) never reaches the store; no derived-quarters notes on Home. It asks for
    # more findings than it shows, since a split's read as one note
    assert c.store.calls[0] == ("data_notes", "bob", (NVDA,), False, 200)  # type: ignore[attr-defined]


def test_recent_notes_of_named_companies_only_those_the_caller_can_read(token):
    c = client()
    r = c.get(f"/v1/data-notes?company_id={NVDA}&company_id={TSLA}&company_id={AAPL}",
              headers=token("bob"))
    assert r.status_code == 200 and r.json()["companies"] == 1
    assert c.store.calls[0][2] == (NVDA,)  # type: ignore[attr-defined]
    assert {n["company_id"] for n in r.json()["notes"]} == {NVDA}
    # a watchlist of nothing readable asks for nothing
    c = client()
    r = c.get(f"/v1/data-notes?company_id={TSLA}", headers=token("bob"))
    assert r.json()["notes"] == [] and c.store.calls == []  # type: ignore[attr-defined]


def test_recent_notes_refuse_a_long_or_malformed_list(token):
    c = client()
    many = "&".join(f"company_id={i:010d}" for i in range(51))
    assert c.get(f"/v1/data-notes?{many}", headers=token("bob")).status_code == 422
    assert c.get("/v1/data-notes?company_id=NVDA", headers=token("bob")).status_code == 422


def test_recent_notes_without_companies_skip_the_store(token):
    c = client()
    r = c.get("/v1/data-notes", headers=token("carol"))
    assert r.json()["notes"] == [] and r.json()["companies"] == 0
    assert c.store.calls == []  # type: ignore[attr-defined]


def test_notes_fail_closed(token):
    c = client(down=True)
    assert c.get(f"/v1/companies/{NVDA}/data-notes", headers=token("bob")).status_code == 503
    assert c.get("/v1/data-notes", headers=token("bob")).status_code == 503
    assert c.get("/v1/data-notes").status_code == 401


def test_accessions_and_dates_from_detail():
    n = {"detail": {"accession_no": "a", "annual_accession": "b",
                    "quarter_accessions": ["c", "d"], "rule": "negative"},
         "period_end": date(2026, 1, 1)}
    assert accessions_of(n) == [("source", "a"), ("annual", "b"), ("quarter", "c"),
                                ("quarter", "d")]
    assert note_date(n) == date(2026, 1, 1)
    # 203's EPS pair (PAVmed's Q3 2025) and 194's cash pair cite both filings
    assert accessions_of({"detail": {"rule": "basis", "accession_no": "0001493152-25-022017",
                                     "other_accession_no": "0001437749-26-037174"}}) == [
        ("source", "0001493152-25-022017"), ("source", "0001437749-26-037174")]
    assert accessions_of({"detail": {"accession_no": "x", "cash_accession_no": "y"}}) == [
        ("source", "x"), ("source", "y")]
    assert note_date({"detail": {"restated_filed": "2026-02-25"}}) == date(2026, 2, 25)
    assert note_date({"detail": {}, "period_end": None}) is None


def test_shape_orders_errors_before_warnings_on_the_same_date():
    same = date(2026, 3, 31)
    rows = [{"company_id": NVDA, "check_name": c, "severity": s, "metric": "revenue",
             "period_end": same, "detail": {}} for c, s in
            (("outlier", "warning"), ("impossible_value", "error"))]
    assert [n["kind"] for n in shape(rows, [], [], {})] == ["impossible_value", "outlier"]


def restated(metric, end, change, filing="0001045810-24-000264", filed="2024-08-28"):
    return {"company_id": NVDA, "check_name": "restatement", "severity": "info", "metric": metric,
            "period_end": end, "checked_at": CHECKED,
            "detail": {"original_accession": ORIG, "original_filed": "2023-08-28",
                       "restated_accession": filing, "restated_filed": filed, "change": change}}


# NVIDIA's 10-for-1, as ops.check_financials found it (real figures)
TEN_FOR_ONE = [
    restated("eps_basic", date(2023, 7, 30), -0.9000),
    restated("eps_diluted", date(2023, 7, 30), -0.8992),
    restated("weighted_shares_basic", date(2023, 7, 30), 8.9996),
    restated("weighted_shares_diluted", date(2023, 7, 30), 9.0016),
    restated("eps_diluted", date(2023, 10, 29), -0.9003, "0001045810-24-000316", "2024-11-20"),
    restated("weighted_shares_diluted", date(2023, 10, 29), 9.0,
             "0001045810-24-000316", "2024-11-20"),
    restated("shares_outstanding", date(2024, 1, 28), 9.0012, "0001045810-25-000023", "2025-02-26"),
]


def only(notes, kind):
    return [n for n in notes if n["kind"] == kind]


def test_a_stock_split_reads_as_one_note_and_counts_what_it_covers():
    notes = shape(TEN_FOR_ONE, [], [], {})
    assert [n["kind"] for n in notes] == ["stock_split"]
    split = notes[0]
    assert split["severity"] == "info"
    assert split["detail"]["split"] == "10-for-1" and split["detail"]["reverse"] is False
    assert split["detail"]["findings"] == 7 and split["detail"]["periods"] == 3
    assert split["detail"]["first_period_end"] == "2023-07-30"
    assert split["detail"]["last_period_end"] == "2024-01-28"
    assert {f["role"] for f in split["filings"]} == {"restated"}
    assert len(split["filings"]) == 3
    # dated by the first filing on the new basis, never the last restating one (2025-02-26)
    assert split["detail"]["first_restated_accession"] == "0001045810-24-000264"
    assert split["detail"]["first_restated_filed"] == "2024-08-28"
    assert split["date"] == date(2024, 8, 28)


def test_a_split_is_dated_between_the_last_old_period_and_the_first_new_one():
    """Analyst test 4: NVIDIA's 10-for-1 (June 2024) read May 28, 2025, the restating filing's
    date. The index's period of report for the first restating filing bounds it."""
    refs = {"0001045810-24-000264": {"form": "10-Q", "filed": date(2024, 8, 28),
                                     "cik": "0001045810", "period_end": date(2024, 7, 28)},
            "0001045810-24-000316": {"form": "10-Q", "filed": date(2024, 11, 20),
                                     "cik": "0001045810", "period_end": date(2024, 10, 27)},
            "0001045810-25-000023": {"form": "10-K", "filed": date(2025, 2, 26),
                                     "cik": "0001045810", "period_end": date(2025, 1, 26)}}
    split = shape(TEN_FOR_ONE, [], [], refs)[0]
    d = split["detail"]
    assert d["effective_after"] == "2024-01-28"  # the newest period first reported pre-split
    assert (d["first_restated_form"], d["first_restated_period_end"]) == ("10-Q", "2024-07-28")
    assert split["date"] == date(2024, 7, 28)
    # the restating filings are still named, separately
    assert [f["filed"] for f in split["filings"]] == [date(2025, 2, 26), date(2024, 11, 20),
                                                      date(2024, 8, 28)]


def test_a_split_without_a_report_date_says_only_its_first_filing():
    refs = {"0001045810-24-000264": {"form": "10-Q", "filed": date(2024, 8, 28),
                                     "cik": "0001045810", "period_end": None}}
    d = shape(TEN_FOR_ONE, [], [], refs)[0]["detail"]
    assert d["first_restated_period_end"] is None and d["first_restated_form"] == "10-Q"
    assert d["effective_after"] == "2024-01-28"


def test_two_splits_of_one_company_are_two_notes():
    filing = ("0001045810-21-000131", "2021-08-20")
    four = [restated("eps_diluted", date(2020, 7, 26), -0.7475, *filing),
            restated("weighted_shares_diluted", date(2020, 7, 26), 3.0, *filing)]
    for r in four:  # first filed in 2020 (a restatement's original always precedes it)
        r["detail"]["original_filed"] = "2020-08-19"
    notes = shape([*four, *TEN_FOR_ONE], [], [], {})
    assert sorted(n["detail"]["split"] for n in notes) == ["10-for-1", "4-for-1"]


def test_real_restatements_beside_a_split_are_not_folded_into_it():
    real = [restated("net_income", date(2023, 7, 30), 0.0612),
            restated("eps_diluted", date(2016, 5, 1), 0.0606, "0001045810-18-000010", "2018-02-28")]
    notes = shape([*TEN_FOR_ONE, *real], [], [], {})
    assert len(only(notes, "stock_split")) == 1
    assert sorted(n["metric"] for n in only(notes, "restatement")) == ["eps_diluted", "net_income"]
    assert all("may_be_split" not in n["detail"] for n in only(notes, "restatement"))


def test_a_reverse_split_on_a_loss_is_a_split_too():
    # Guerrilla RF's 1-for-6: shares x 1/6, a loss per share six times the size
    guer = [restated("weighted_shares_basic", date(2022, 9, 30), -0.8333),
            restated("eps_basic", date(2022, 9, 30), -5.0)]
    notes = shape(guer, [], [], {})
    assert [n["kind"] for n in notes] == ["stock_split"]
    assert notes[0]["detail"]["split"] == "1-for-6" and notes[0]["detail"]["reverse"] is True


def test_one_side_alone_stays_a_restatement_that_may_be_a_split():
    eps = shape([restated("eps_diluted", date(2023, 7, 30), -0.9)], [], [], {})[0]
    assert eps["kind"] == "restatement" and eps["detail"]["may_be_split"] == "10-for-1"
    shares = shape([restated("shares_outstanding", date(2023, 7, 30), 5.0)], [], [], {})[0]
    assert shares["kind"] == "restatement" and shares["detail"]["may_be_split"] == "6-for-1"
    # a change that isn't a clean ratio says nothing of the kind
    plain = shape([restated("eps_diluted", date(2023, 7, 30), 0.0606)], [], [], {})[0]
    assert "may_be_split" not in plain["detail"]


def test_shares_and_eps_that_dont_match_arent_a_split():
    mismatch = [restated("weighted_shares_diluted", date(2023, 7, 30), 9.0),
                restated("eps_diluted", date(2023, 7, 30), -0.2)]
    assert [n["kind"] for n in shape(mismatch, [], [], {})] == ["restatement", "restatement"]


def test_a_factor_of_a_thousand_is_a_unit_change_and_not_a_split():
    # NVIDIA's weighted shares, filed in thousands then in ones
    notes = shape([restated("weighted_shares_basic", date(2011, 7, 31), 999.0),
                   restated("weighted_shares_basic", date(2009, 7, 26), -0.999)], [], [], {})
    assert all(n["kind"] == "restatement" and n["detail"]["unit_change"] for n in notes)


def spike(end, x=12.1):
    return {"company_id": NVDA, "check_name": "outlier", "severity": "warning",
            "metric": "operating_cash_flow", "period_end": end,
            "detail": {"vs_neighbours": x, "accession_no": Q4}, "checked_at": CHECKED}


# Deckers' operating cash flow, $M: December every year
DECK = [(date(2023, 3, 31), 59.5), (date(2023, 6, 30), 125.3), (date(2023, 9, 30), -3.7),
        (date(2023, 12, 31), 940.3), (date(2024, 3, 31), -28.7), (date(2024, 6, 30), 112.7),
        (date(2024, 9, 30), -90.6), (date(2024, 12, 31), 1095.4), (date(2025, 3, 31), -73.0),
        (date(2025, 6, 30), 36.1), (date(2025, 9, 30), 8.1), (date(2025, 12, 31), 1041.9)]


def test_a_spike_the_same_quarter_has_every_year_is_seasonal():
    n = shape([spike(date(2024, 12, 31))], [], [], {},
              {(NVDA, "operating_cash_flow"): DECK})[0]
    assert n["kind"] == "outlier" and n["detail"]["seasonal"] is True and n["severity"] == "info"


def test_a_spike_only_this_quarter_has_stays_a_warning():
    # JPMorgan's cash, $B: Dec 2015 and nothing like it in other Decembers
    jpm = [(date(2014, 9, 30), 25.37), (date(2014, 12, 31), 27.83), (date(2015, 3, 31), 22.82),
           (date(2015, 6, 30), 24.1), (date(2015, 9, 30), 21.26), (date(2015, 12, 31), 361.68),
           (date(2016, 3, 31), 18.21), (date(2016, 6, 30), 19.71), (date(2016, 9, 30), 21.39),
           (date(2016, 12, 31), 25.0), (date(2017, 3, 31), 22.0)]
    n = shape([spike(date(2015, 12, 31), 17.0)], [], [], {},
              {(NVDA, "operating_cash_flow"): jpm})[0]
    assert n["severity"] == "warning" and "seasonal" not in n["detail"]
    # no series at all: nothing to say it's seasonal
    assert "seasonal" not in shape([spike(date(2015, 12, 31))], [], [], {})[0]["detail"]


def test_a_scale_dip_is_never_seasonal():
    # Deckers' Decembers peak every year; a December a thousandth of its neighbours is a slip
    dip = spike(date(2024, 12, 31), 0.0010164)
    dip["detail"]["rule"] = "scale"
    n = shape([dip], [], [], {}, {(NVDA, "operating_cash_flow"): DECK})[0]
    assert n["severity"] == "warning" and "seasonal" not in n["detail"]


def test_one_other_year_is_a_coincidence_not_a_season():
    # a buyback in two Decembers out of four
    lumpy = [(date(2022, 9, 30), 1.0), (date(2022, 12, 31), 1.0), (date(2023, 3, 31), 1.0),
             (date(2023, 9, 30), 1.0), (date(2023, 12, 31), 12.0), (date(2024, 3, 31), 1.0),
             (date(2024, 9, 30), 1.0), (date(2024, 12, 31), 15.0), (date(2025, 3, 31), 1.0),
             (date(2025, 9, 30), 1.0), (date(2025, 12, 31), 1.0), (date(2026, 3, 31), 1.0)]
    n = shape([spike(date(2024, 12, 31))], [], [], {}, {(NVDA, "operating_cash_flow"): lumpy})[0]
    assert "seasonal" not in n["detail"] and n["severity"] == "warning"


def covered(notes):
    return sum(n["detail"]["findings"] if n["kind"] == "stock_split"
               else n["detail"].get("repeats", 1) for n in notes)


def test_every_finding_still_reaches_a_note():
    findings = [*TEN_FOR_ONE, restated("net_income", date(2023, 7, 30), 0.06),
                spike(date(2024, 12, 31)), *VERTIV_SEGMENTS]
    notes = shape(findings, [], [], {})
    assert covered(notes) == len(findings)


# --- M2: ranked, grouped, summarised -----------------------------------------------------------

NOW = datetime(2026, 11, 9, tzinfo=UTC)
# Vertiv's product/service revenue members, double counted every quarter since 2021 (24 findings)
VERTIV_SEGMENTS = [
    {"company_id": NVDA, "check_name": "segment_sum_product_service", "severity": "warning",
     "metric": "revenue", "period_end": date(2021 + i // 4, 3 * (i % 4) + 1, 28),
     "detail": {"axis": "product_service", "members": 6, "deviation": 1.0, "accession_no": Q4},
     "checked_at": CHECKED} for i in range(24)]


def finding(kind, metric, end, severity="warning", **detail):
    return {"company_id": NVDA, "check_name": kind, "severity": severity, "metric": metric,
            "period_end": end, "detail": detail, "checked_at": CHECKED}


def test_a_series_repeats_are_one_note_with_its_periods():
    (n,) = shape(VERTIV_SEGMENTS, [], [], {}, now=NOW)
    assert n["kind"] == "segment_sum_product_service"
    assert n["detail"]["repeats"] == 24
    assert n["detail"]["first_period_end"] == "2021-01-28"
    assert n["detail"]["last_period_end"] == "2026-10-28"
    assert len(n["detail"]["periods"]) == 24 and n["period_end"] == date(2026, 10, 28)
    assert n["filings"] == [{"role": "source", "accession_no": Q4, "form": None, "filed": None,
                             "filing_url": None}]


def test_different_rules_or_metrics_stay_apart():
    notes = shape([finding("impossible_value", "revenue", date(2026, 3, 31), "error",
                           rule="negative"),
                   finding("impossible_value", "revenue", date(2026, 6, 30), "error",
                           rule="gross_profit > revenue"),
                   finding("impossible_value", "cash", date(2026, 6, 30), "error",
                           rule="negative")], [], [], {}, now=NOW)
    assert len(notes) == 3 and all("repeats" not in n["detail"] for n in notes)


def test_a_q4_left_out_for_its_basis_is_its_own_note():
    """239: a fiscal Q4 left out because a release proves another basis (reason release_basis)
    isn't grouped with 196's contiguity gaps of the metric; two such years are one note, citing
    the release and the year's report."""
    basis = {"reason": "release_basis", "tag": "ifrs-full:Revenue", "ratio": 0.6598}
    notes = shape([
        finding("series_gap", "revenue", date(2025, 12, 31), "info", **basis,
                missing_from="2025-10-01", missing_to="2025-12-31", accession_no="r-2025",
                annual_accession="a-2025"),
        finding("series_gap", "revenue", date(2020, 12, 31), "info", **basis,
                missing_from="2020-10-01", missing_to="2020-12-31", accession_no="r-2020",
                annual_accession="a-2020"),
        finding("series_gap", "revenue", date(2023, 3, 31), "info",
                missing_from="2022-10-01", missing_to="2022-12-31"),
    ], [], [], {}, now=NOW)
    gaps = sorted((n for n in notes if n["kind"] == "series_gap"),
                  key=lambda n: n["detail"].get("reason") or "")
    assert [n["detail"].get("reason") for n in gaps] == [None, "release_basis"]
    assert "repeats" not in gaps[0]["detail"]
    grouped = gaps[1]
    assert grouped["detail"]["repeats"] == 2 and grouped["period_end"] == date(2025, 12, 31)
    assert [(f["role"], f["accession_no"]) for f in grouped["filings"]] == [
        ("source", "r-2025"), ("annual", "a-2025"), ("source", "r-2020"), ("annual", "a-2020")]



def test_release_net_income_left_out_is_its_own_note():
    """240: release net income left out on another basis than the years (reason
    release_net_income) is grouped apart from 239's release_basis Q4s and 196's contiguity gaps of
    the metric, citing each release and the year's report. A regression lock: 239's grouping key
    (the detail's reason) already does this, and 240 changes no query-api code."""
    left = {"reason": "release_net_income", "line": "owners", "tag": "ifrs-full:ProfitLoss",
            "evidence": "equity", "share": 0.2028, "annual_accession": "a-2020"}
    notes = shape([
        finding("series_gap", "net_income", date(2020, 9, 30), "info", **left,
                missing_from="2020-07-01", missing_to="2020-09-30", months=[3, 9],
                accession_no="r-q3"),
        finding("series_gap", "net_income", date(2020, 12, 31), "info", **left,
                missing_from="2020-10-01", missing_to="2020-12-31", derived=True, of_months=12,
                less_months=9, accession_no="r-q3"),
        finding("series_gap", "net_income", date(2025, 12, 31), "info",
                reason="release_basis", tag="ifrs-full:ProfitLoss", ratio=0.9,
                missing_from="2025-10-01", missing_to="2025-12-31", accession_no="r-2025",
                annual_accession="a-2025"),
        finding("series_gap", "net_income", date(2023, 3, 31), "info",
                missing_from="2022-10-01", missing_to="2022-12-31"),
    ], [], [], {}, now=NOW)
    gaps = sorted((n for n in notes if n["kind"] == "series_gap"),
                  key=lambda n: n["detail"].get("reason") or "")
    assert [n["detail"].get("reason") for n in gaps] == [
        None, "release_basis", "release_net_income"]
    grouped = gaps[2]
    assert grouped["detail"]["repeats"] == 2 and grouped["period_end"] == date(2020, 12, 31)
    assert [(f["role"], f["accession_no"]) for f in grouped["filings"]] == [
        ("source", "r-q3"), ("annual", "a-2020")]


def test_sign_slip_gaps_twinned_and_not_are_two_notes():
    """245: a sign_slip gap whose figures give both signs ('twinned') is worded apart from one
    whose filing slipped the tag for another period, so the two group apart: each note's words
    fit all its periods."""
    def slip(end, twinned, acc):
        return finding("series_gap", "income_tax", end, "info", reason="sign_slip",
                       twinned=twinned, figures=2 if twinned else 1, accession_no=acc,
                       tag="us-gaap:IncomeTaxExpenseBenefit",
                       missing_from=str(end.replace(day=1)), missing_to=str(end))
    notes = shape([slip(date(2021, 3, 31), True, "k-2022"), slip(date(2021, 6, 30), True, "k-2022"),
                   slip(date(2020, 9, 30), False, "k-2022"),
                   slip(date(2020, 12, 31), False, "k-2022")], [], [], {}, now=NOW)
    gaps = sorted((n for n in notes if n["kind"] == "series_gap"),
                  key=lambda n: n["detail"]["twinned"])
    assert [(n["detail"]["twinned"], n["detail"]["repeats"], n["period_end"]) for n in gaps] == [
        (False, 2, date(2020, 12, 31)), (True, 2, date(2021, 6, 30))]


def test_what_matters_comes_first_whatever_its_date():
    notes = shape([
        restated("revenue", date(2026, 6, 30), 0.003, filed="2026-10-30"),       # small: minor
        finding("impossible_value", "revenue", date(2025, 3, 31), "error", rule="negative"),
        finding("outlier", "net_income", date(2026, 3, 31), vs_neighbours=14.0),  # attention
        finding("impossible_value", "gross_profit", date(2012, 3, 31), "error",
                rule="gross_profit > revenue"),
        finding("sign_flip", "stock_based_compensation", date(2026, 6, 30), "info",
                rule="benefit"),                                                  # 050: minor
        finding("series_gap", "revenue", date(2025, 9, 30)),                      # note
    ], [{"company_id": NVDA, "metric": "revenue", "quarters": 9,
         "first_period_end": date(2017, 1, 29), "latest_period_end": date(2026, 9, 30),
         "latest_accession": Q4}], [], {}, now=NOW)
    got = [(n["rank"], n["kind"], n["metric"], str(n["period_end"])) for n in notes]
    assert got == [
        ("attention", "outlier", "net_income", "2026-03-31"),
        ("attention", "impossible_value", "revenue", "2025-03-31"),
        ("note", "series_gap", "revenue", "2025-09-30"),
        ("note", "impossible_value", "gross_profit", "2012-03-31"),  # old, still a note
        ("minor", "restatement", "revenue", "2026-06-30"),  # dated by its filing, Oct 30
        ("minor", "derived_quarters", "revenue", "2026-09-30"),
        ("minor", "sign_flip", "stock_based_compensation", "2026-06-30"),
    ]


def test_missing_filings_always_need_attention_and_segment_sums_never_do():
    notes = shape([finding("segment_sum_geography", "revenue", date(2026, 6, 30), "warning",
                           axis="geography", deviation=0.4)], [], [
        {"company_id": NVDA, "facts_filed": date(2026, 5, 28), "accession_no": Q4, "form": "10-Q",
         "filing_date": date(2018, 8, 27), "cik": NVDA}], {}, now=NOW)
    assert [(n["kind"], n["rank"]) for n in notes] == [
        ("companyfacts_behind", "attention"), ("segment_sum_geography", "note")]


def test_a_group_takes_its_most_important_members_rank(token):
    old = [finding("outlier", "revenue", date(2012 + i, 3, 31), vs_neighbours=11.0)
           for i in range(3)]
    (n,) = shape([*old, finding("outlier", "revenue", date(2026, 3, 31), vs_neighbours=11.0)],
                 [], [], {}, now=NOW)
    assert n["rank"] == "attention" and n["detail"]["repeats"] == 4


def test_both_routes_summarise_notes_by_rank(token):
    c = client()
    body = c.get(f"/v1/companies/{NVDA}/data-notes", headers=token("bob")).json()
    assert body["summary"] == {"attention": 1, "note": 0, "minor": 3, "findings": 2}
    recent = c.get("/v1/data-notes", headers=token("bob")).json()
    assert recent["summary"]["findings"] == 2 and recent["notes"][0]["rank"] == "attention"


def test_a_mistagged_fact_is_dated_by_its_filing_not_its_period():
    """Legacy Housing's income tax at 2033-03-31, in a 10-Q filed 2024-05-09: not the newest note
    until 2033."""
    from datetime import date

    from query_api.notes import note_date
    note = {"period_end": date(2033, 3, 31), "detail": {"filed": "2024-05-09"}}
    assert note_date(note) == date(2024, 5, 9)


# production's share and EPS restatement findings (tests/fixtures/README.md)
SPLITS = json.loads((Path(__file__).parent / "fixtures/splits/restatements.json").read_text())
SNEX = json.loads((Path(__file__).parent / "fixtures/per_share/snex.json").read_text())["findings"]


def split_dates(findings):
    return [(e["label"], str(e["first_filed"])) for e in _split_events(findings)]


def test_splits_of_one_ratio_a_year_apart_are_separate_splits():
    """StoneX: four 3-for-2s, the last two inside one year's comparatives (Q2 2025's shares
    restated x2.25 in August 2026). Until 2026-12-02 restatements up to 550 days apart were one
    split: StoneX read one, dated 2024-02-06."""
    assert split_dates(SNEX) == [("3-for-2", "2024-02-06"), ("3-for-2", "2025-05-07"),
                                 ("3-for-2", "2026-05-06"), ("3-for-2", "2026-08-05")]
    notes = only(shape(SNEX, [], [], {}), "stock_split")
    assert len(notes) == 4
    # Q2 2025's x2.25 restatement is explained by the two splits its filings bracket
    q2 = [n for n in notes if n["detail"]["last_period_end"] == "2025-09-30"]
    assert len(q2) == 2


def test_two_splits_eighteen_months_apart_are_two_and_pair_across_filings():
    """AMETEK's 3-for-2s of December 2010 and June 2012: the 2010 one's share counts were restated
    in the 2011 10-Qs, its EPS only in the 2012 10-K (the same periods, another filing)."""
    assert split_dates(SPLITS["ametek"]) == [("3-for-2", "2011-05-05"), ("3-for-2", "2012-08-02")]


def test_a_split_is_dated_by_the_first_filing_on_its_basis():
    """California Resources' 1-for-10 of May 2016: its first clean share restatement came in the
    2017 10-K, but EPS was restated in the 10-Q of 2016-08-04, which every share count's window
    allows. Its other share counts moved by the split and a unit change (x100,078): not counted."""
    assert split_dates(SPLITS["california_resources"]) == [("1-for-10", "2016-08-04")]


def test_a_period_whose_other_share_count_moved_otherwise_is_no_split():
    """Four Corners' basic weighted shares for Q1 2016 restated x0.81, its diluted x0.98 in the
    same filing: a split moves every share count, so this is a restatement."""
    assert split_dates(SPLITS["four_corners"]) == []
    kinds = {n["kind"] for n in shape(SPLITS["four_corners"], [], [], {})}
    assert kinds == {"restatement"}


def test_a_unit_change_is_never_several_splits_and_one_restatement_never_makes_two():
    one = restated("weighted_shares_diluted", date(2023, 7, 30), 9.0)
    unit = restated("weighted_shares_diluted", date(2023, 10, 29), 999.0,
                    "0001045810-24-000316", "2024-11-20")  # x1,000: never three 10-for-1s
    eps = restated("eps_diluted", date(2023, 7, 30), -0.9)
    events = _split_events([one, unit, eps])
    assert [len(e["findings"]) for e in events] == [2]
    assert unit not in events[0]["findings"]
    # shares x2.25 and EPS x0.444 across one window: two 3-for-2s only beside one placed there
    twice = [restated("weighted_shares_diluted", date(2023, 7, 30), 1.25),
             restated("eps_diluted", date(2023, 7, 30), -0.5556)]
    earlier = [restated("weighted_shares_diluted", date(2021, 7, 30), 0.5,
                        "0001045810-22-000100", "2022-08-30"),
               restated("eps_diluted", date(2021, 7, 30), -0.3333,
                        "0001045810-22-000100", "2022-08-30")]
    for r in earlier:
        r["detail"]["original_filed"] = "2021-08-30"
    assert split_dates([*twice, *earlier]) == [("3-for-2", "2022-08-30")]
    assert not any(r in e["findings"] for e in _split_events([*twice, *earlier]) for r in twice)
    beside = restated("weighted_shares_diluted", date(2023, 4, 30), 0.5,
                      "0001045810-24-000200", "2024-05-28")
    assert split_dates([*twice, *earlier, beside]) == [
        ("3-for-2", "2022-08-30"), ("3-for-2", "2024-05-28"), ("3-for-2", "2024-08-28")]


def test_two_splits_in_one_window_are_each_counted_not_read_as_their_product():
    """Sunshine Biopharma: its Q3 2025 counts were restated x1/200 in the 10-Q of 2026-11-12,
    across its 1-for-10 (first on its basis 2026-08-13) and a 1-for-20. Until 2026-12-03 that
    read as no split beside the 1-for-10 (the 1-for-20 missing, Q1-Q3 2026 EPS on three bases),
    and its 1-for-100 of 2024 as a 1-for-99."""
    assert split_dates(SPLITS["sunshine"]) == [
        ("1-for-100", "2024-05-20"), ("1-for-10", "2026-08-13"), ("1-for-20", "2026-11-12")]
    events = _split_events(SPLITS["sunshine"])
    q3 = [r for r in SPLITS["sunshine"] if r["period_end"] == "2025-09-30"
          and r["detail"]["restated_filed"] == "2026-11-12"]
    assert q3 and all(sum(r in e["findings"] for e in events) == 2 for r in q3)


def test_k_splits_of_one_ratio_read_across_another_split_in_the_window():
    """Future FinTech: a 1-for-10 (April 2025) and three 1-for-4s (January, July and August 2026,
    its 8-Ks); Q2 2025's count restated x1/16 and Q3's x1/64 in one filing each. Until 2026-12-03
    those read as a 1-for-16 and a 1-for-64 of their own."""
    assert split_dates(SPLITS["future_fintech"]) == [
        ("1-for-10", "2025-05-20"), ("1-for-4", "2026-03-18"), ("1-for-4", "2026-08-14"),
        ("1-for-4", "2026-11-16")]


def test_a_reverse_split_past_one_for_a_hundred_is_a_split():
    """Avalo's 1-for-240 of December 2023 (shares 192,382,419 at 2023-09-30, 801,746 at year-end):
    no split until 2026-12-03, ratios stopping at 100."""
    assert split_dates(SPLITS["avalo"]) == [("1-for-240", "2024-03-29")]


def test_a_large_factor_its_windows_other_split_cant_make_is_no_split():
    """Workhorse: a 1-for-20 (June 2024) and a 1-for-12.5 (March 2025, not a listed ratio); its
    2023 year-end and Q1 2024 counts restated x1/250 across both. Read alone that is a 1-for-250,
    which beside the 1-for-20 would adjust Q1 2024 5,000-fold: no split."""
    assert split_dates(SPLITS["workhorse"]) == [("1-for-20", "2024-08-19")]


def test_a_scale_slip_stays_no_split():
    """Autoscope's weighted share counts restated x0.001 and back x1,000 (2019-2021), EPS never:
    a unit change and nothing else, ratios past 100 notwithstanding."""
    assert split_dates(SPLITS["autoscope"]) == []
    assert not only(shape(SPLITS["autoscope"], [], [], {}), "stock_split")


def test_a_factor_reads_as_the_ratio_its_four_places_state():
    from query_api.notes import split_ratio
    assert split_ratio(0.01) == (100.0, "1-for-100", True)  # never the 1-for-99 1.5% off
    assert split_ratio(0.0156) == (64.0, "1-for-64", True)
    assert split_ratio(0.0198)[1] == "1-for-50"  # off every ratio's four places: the roundest
    assert split_ratio(1 / 240 * 1.002)[1] == "1-for-240"
    assert split_ratio(0.0013) is None  # 1-for-750 and 1-for-800 alike: past 1-for-500
    assert split_ratio(0.001) is None and split_ratio(1000.0) is None  # unit changes
    assert split_ratio(0.0042, 0.1) == (24.0, "1-for-24", True)  # after a 1-for-10 in its window


def test_adjacent_ratios_read_from_one_filing_are_one_split():
    """Vuzix's 2013 1-for-75: one count restated 1/75, the other 1/76 (four places: 0.0133 and
    0.0132). Two splits dated by one filing would adjust its figures 5,700-fold."""
    rows = [restated("weighted_shares_basic", date(2023, 7, 30), -0.9867),
            restated("weighted_shares_diluted", date(2023, 7, 30), -0.9868),
            restated("eps_basic", date(2023, 7, 30), 74.0),
            restated("eps_diluted", date(2023, 7, 30), 75.0)]
    events = _split_events(rows)
    assert [(e["label"], len(e["findings"])) for e in events] == [("1-for-75", 4)]


def test_a_split_read_alone_isnt_parted_across_one_that_came_before_its_window():
    """Bio-Path's 2017 year-end count restated x1/20 (filed 2018-04-02, restated 2019-03-19): its
    1-for-20 of January 2019. The 1-for-10 is dated 2018-05-15, its first restating filing, but
    was in February 2018, before the window; its 1-for-20 stands on counts whose windows hold no
    1-for-10. Read as a 1-for-10 and a 1-for-2 the count fell out of the 1-for-20, re-dated
    2019-05-15."""
    assert split_dates(SPLITS["bio_path"]) == [
        ("1-for-10", "2018-05-15"), ("1-for-20", "2019-03-19"), ("1-for-20", "2024-03-07")]
    twenty = _split_events(SPLITS["bio_path"])[1]
    assert any(r["period_end"] == "2017-12-31" for r in twenty["findings"])


def test_counts_a_ratio_apart_are_one_split():
    """Oragenics' 1-for-60 of January 2023: counts restated 1/58.14 (four places: a 1-for-58) and
    1/59.88 (a 1-for-60). Only a 1-for-59 is within 1.5% of both: one split, dated by its first
    restating filing (2023-04-17), not a 1-for-60 of August. HeartSciences' 1/100 and 1/98.04
    are one split too, never a 1-for-100 and a 1-for-98 (9,800-fold); Kalaris' neighbouring
    readings merge into the one its counts state."""
    assert split_dates(SPLITS["oragenics"]) == [
        ("1-for-10", "2018-02-16"), ("1-for-59", "2023-04-17"), ("1-for-30", "2025-08-08")]
    assert len(_split_events(SPLITS["oragenics"])[1]["findings"]) == 6
    assert split_dates(SPLITS["heartsciences"]) == [("1-for-99", "2024-07-29")]
    assert split_dates(SPLITS["kalaris"]) == [("1-for-87", "2025-05-14")]


def test_a_ratio_beside_a_split_its_counts_dont_state_is_no_split():
    """Silexion: 1-for-9 (2024), 1-for-15 (2025), 1-for-10 (2026) and 1-for-24 (2026). Its
    '1-for-34' is no split (135 over its 3.98 merger exchange ratio; counts 1/33.67), so the Q3
    2024 count x1/135 across it is no 1-for-4. The Q3 2025 count x1/240 across the 1-for-10
    states a 1-for-24 to four places (0.0042)."""
    assert split_dates(SPLITS["silexion"]) == [
        ("1-for-34", "2025-08-12"), ("1-for-10", "2026-08-10"), ("1-for-24", "2026-11-12")]


# --- a fiscal year change (migration 223) ---------------------------------------------------------
# gold.fiscal_year_changes' rows as recorded on hermes on 2026-12-04 (read-only, 175's year ends)
L3HARRIS, HRB = "0000202058", "0000012659"
L3HARRIS_CHANGE = {
    "company_id": L3HARRIS, "current_end": "0102",
    "old_end": "0628", "old_first_period_end": date(1994, 6, 30), "old_reports": 26,
    "old_accession_no": "0000202058-19-000090", "old_form": "10-K",
    "old_filing_date": date(2019, 8, 22), "old_period_end": date(2019, 6, 28),
    "new_end": "0103", "new_accession_no": "0000202058-20-000011", "new_form": "10-KT",
    "new_filing_date": date(2020, 3, 3), "new_period_end": date(2020, 1, 3),
    "transition_accession_no": "0000202058-20-000011", "transition_form": "10-KT",
    "transition_filing_date": date(2020, 3, 3), "transition_period_end": date(2020, 1, 3),
    "quarters_before": 46, "example_period_end": date(2018, 12, 28), "example_fiscal_year": 2018}
# H&R Block, April to June: the stub in a 10-QT, the first year on the new end in the next 10-K;
# none of its April-year quarters lands on a June fiscal Q4, so no example
HRB_CHANGE = {
    "company_id": HRB, "current_end": "0630",
    "old_end": "0430", "old_first_period_end": date(1994, 4, 30), "old_reports": 28,
    "old_accession_no": "0001838862-21-000028", "old_form": "10-K",
    "old_filing_date": date(2021, 6, 15), "old_period_end": date(2021, 4, 30),
    "new_end": "0630", "new_accession_no": "0001838862-22-000028", "new_form": "10-K",
    "new_filing_date": date(2022, 8, 16), "new_period_end": date(2022, 6, 30),
    "transition_accession_no": "0001838862-21-000036", "transition_form": "10-QT",
    "transition_filing_date": date(2021, 8, 9), "transition_period_end": date(2021, 6, 30),
    "quarters_before": 60, "example_period_end": None, "example_fiscal_year": None}


def test_a_fiscal_year_change_is_one_note_dated_by_the_new_ends_first_report():
    """L3Harris: Harris' years ended near June 30 until 2019; its 10-KT to 2020-01-03 is the
    first report on the new end and the transition report, cited once; the old end's last 10-K
    too. The labels' own example: "FY2018" is the four quarters to 2018-12-28."""
    filings = {a: {"cik": "0000202058"} for a in ("0000202058-19-000090", "0000202058-20-000011")}
    (n,) = shape([], [], [], filings, now=NOW, fiscal_years=[L3HARRIS_CHANGE])
    assert (n["kind"], n["severity"], n["rank"], n["metric"]) == (
        "fiscal_year_changed", "info", "note", None)
    assert n["date"] == date(2020, 1, 3) and n["period_end"] == date(2020, 1, 3)
    assert n["detail"] == {
        "old_end": "0628", "new_end": "0103", "current_end": "0102",
        "old_first_period_end": "1994-06-30", "old_period_end": "2019-06-28", "old_form": "10-K",
        "old_reports": 26, "new_period_end": "2020-01-03", "new_form": "10-KT",
        "transition_period_end": "2020-01-03", "transition_form": "10-KT",
        "quarters_before": 46, "example_period_end": "2018-12-28", "example_fiscal_year": 2018}
    assert [(f["role"], f["accession_no"], f["form"], f["filed"]) for f in n["filings"]] == [
        ("transition", "0000202058-20-000011", "10-KT", date(2020, 3, 3)),
        ("old_end", "0000202058-19-000090", "10-K", date(2019, 8, 22))]
    assert n["filings"][0]["filing_url"].endswith("/202058/000020205820000011/")


def test_a_transition_report_apart_from_the_first_year_on_the_new_end_is_cited_too():
    """H&R Block: the 10-QT for May-June 2021 is the transition report; the 10-K for the year to
    2022-06-30 is the first on the new end and dates the note."""
    (n,) = shape([], [], [], {}, now=NOW, fiscal_years=[HRB_CHANGE])
    assert n["date"] == date(2022, 6, 30)
    assert [(f["role"], f["form"]) for f in n["filings"]] == [
        ("new_end", "10-K"), ("transition", "10-QT"), ("old_end", "10-K")]
    assert n["filings"][0]["filing_url"] is None  # no filer CIK looked up: no link made up
    assert n["detail"]["example_fiscal_year"] is None and n["detail"]["quarters_before"] == 60


def test_two_changes_of_one_company_stay_two_notes_and_rank_above_minor_ones():
    later = dict(HRB_CHANGE, old_end="0630", old_period_end=date(2023, 6, 30),
                 new_end="1231", new_period_end=date(2024, 12, 31),
                 new_accession_no="0001838862-25-000001")
    notes = shape([], [{"company_id": HRB, "metric": "revenue", "quarters": 9,
                        "first_period_end": date(2017, 1, 31),
                        "latest_period_end": date(2026, 9, 30), "latest_accession": Q4}],
                  [], {}, now=NOW, fiscal_years=[HRB_CHANGE, later])
    assert [(n["rank"], n["kind"], str(n["date"])) for n in notes] == [
        ("note", "fiscal_year_changed", "2024-12-31"),
        ("note", "fiscal_year_changed", "2022-06-30"),
        ("minor", "derived_quarters", "2026-09-30")]


def test_the_company_page_reads_fiscal_year_changes_and_the_cross_company_route_doesnt(token):
    c = client(grants={"bob": {L3HARRIS: {"financials"}}}, fiscal=[L3HARRIS_CHANGE])
    r = c.get(f"/v1/companies/{L3HARRIS}/data-notes", headers=token("bob"))
    assert r.status_code == 200
    (n,) = [n for n in r.json()["notes"] if n["kind"] == "fiscal_year_changed"]
    assert n["date"] == "2020-01-03" and n["rank"] == "note"
    assert n["detail"]["example_period_end"] == "2018-12-28"
    assert ("fiscal_year_changes", "bob", (L3HARRIS,)) in c.store.calls  # type: ignore[attr-defined]
    # its filings' CIKs come from the public index lookup with the others
    (refs,) = [x for x in c.store.calls if x[0] == "filing_refs"]  # type: ignore[attr-defined]
    assert {"0000202058-19-000090", "0000202058-20-000011"} <= set(refs[2])
    c = client(grants={"bob": {L3HARRIS: {"financials"}}}, fiscal=[L3HARRIS_CHANGE])
    r = c.get("/v1/data-notes", headers=token("bob"))
    assert "fiscal_year_changed" not in {n["kind"] for n in r.json()["notes"]}
    assert not any(x[0] == "fiscal_year_changes" for x in c.store.calls)  # type: ignore[attr-defined]


# --- measuring units (migration 243) --------------------------------------------------------------
# Edenor (ARS) as hermes holds it on 2026-12-05 (read-only): gold.measuring_unit_companies' body
# over its gold with 243's two rows; a restatement ops.check_financials found (every 2024 balance in
# the 2025 20-F x1.3155, Argentina's 2025 inflation: IAS 29), as 243's check words it; and the Q4
# 2024 revenue 243 leaves out (the 2024 20-F's year less a 6-K's nine months, two measuring units)
EDENOR = "0001395213"
ARS_BASIS = ("Argentina's economy hyperinflationary under IAS 29 for reporting periods ending on "
             "or after 1 July 2018")
EDENOR_UNIT = {"company_id": EDENOR, "currency": "ARS", "applies_from": date(2018, 7, 1),
               "basis": ARS_BASIS, "first_period_end": date(2015, 12, 31),
               "last_period_end": date(2026, 9, 30)}
RESTATED_2025 = {"original_accession": "0001292814-25-001581", "original_filed": "2025-04-22",
                 "restated_accession": "0001292814-26-002270", "restated_filed": "2026-04-15",
                 "change": 0.3155}


def edenor(kind, metric, end, severity="info", **detail):
    return dict(finding(kind, metric, end, severity, **detail), company_id=EDENOR)


def test_a_measuring_unit_is_one_note_per_company_dated_by_its_last_period():
    """243: Edenor's figures filed since 2018-07-01 are each in its own filing's pesos (IAS 29):
    one note, always a note (no figure is wrong), citing no filing (none says it alone)."""
    (n,) = shape([], [], [], {}, now=NOW, measuring_units=[EDENOR_UNIT])
    assert (n["kind"], n["severity"], n["rank"], n["metric"], n["company_id"]) == (
        "measuring_unit", "info", "note", None, EDENOR)
    assert n["date"] == date(2026, 9, 30) and n["period_end"] == date(2026, 9, 30)
    assert n["detail"] == {"currency": "ARS", "applies_from": "2018-07-01", "basis": ARS_BASIS,
                           "first_period_end": "2015-12-31", "last_period_end": "2026-09-30"}
    assert n["filings"] == []


def test_a_restatement_into_a_later_measuring_unit_is_minor_and_apart_from_corrections():
    """243: the 2025 20-F restates every 2024 balance by Argentina's 2025 inflation; the check
    names the currency (`measuring_unit`). Those are minor (a note each per metric, as before); the
    same change without it (a correction) keeps its own rank, note, and grouping."""
    unit = [edenor("restatement", m, date(2024, 12, 31), **RESTATED_2025, measuring_unit="ARS")
            for m in ("cash", "current_assets", "current_liabilities")]
    plain = edenor("restatement", "cash", date(2023, 12, 31), **RESTATED_2025)
    notes = shape([*unit, plain], [], [], {}, now=NOW)
    ranked = {(n["metric"], n["detail"].get("measuring_unit")): n["rank"] for n in notes}
    assert {k: v for k, v in ranked.items() if k[1] == "ARS"} == {
        ("cash", "ARS"): "minor", ("current_assets", "ARS"): "minor",
        ("current_liabilities", "ARS"): "minor"}
    (cash,) = [n for n in notes if n["metric"] == "cash" and "measuring_unit" not in n["detail"]]
    assert cash["period_end"] == date(2023, 12, 31) and "repeats" not in cash["detail"]
    (alone,) = shape([plain], [], [], {}, now=NOW)
    assert cash["rank"] == alone["rank"] == "note"


def test_a_quarter_left_out_for_its_measuring_units_is_its_own_note():
    """243: Edenor's Q4 2024 revenue would be the 2024 20-F's year (2024 pesos) less a 6-K's nine
    months (September 2024 pesos): reason measuring_unit, apart from 196's contiguity gaps, citing
    the filing gold would cite and the one its nine months come from."""
    notes = shape([
        edenor("series_gap", "revenue", date(2024, 12, 31), reason="measuring_unit",
               missing_from="2024-10-01", missing_to="2024-12-31", currency="ARS",
               accession_no="0001292814-25-001581", quarter_accessions=["0001292814-24-004162"]),
        edenor("series_gap", "revenue", date(2017, 3, 31), "warning",
               missing_from="2016-10-01", missing_to="2016-12-31"),
    ], [], [], {}, now=NOW)
    (gap,) = [n for n in notes if n["detail"].get("reason") == "measuring_unit"]
    assert gap["detail"]["currency"] == "ARS" and "repeats" not in gap["detail"]
    assert [(f["role"], f["accession_no"]) for f in gap["filings"]] == [
        ("source", "0001292814-25-001581"), ("quarter", "0001292814-24-004162")]
    assert len([n for n in notes if n["kind"] == "series_gap"]) == 2


def test_the_company_page_reads_measuring_units_and_the_cross_company_route_doesnt(token):
    c = client(grants={"bob": {EDENOR: {"financials"}}}, units=[EDENOR_UNIT])
    r = c.get(f"/v1/companies/{EDENOR}/data-notes", headers=token("bob"))
    assert r.status_code == 200
    (n,) = [n for n in r.json()["notes"] if n["kind"] == "measuring_unit"]
    assert n["rank"] == "note" and n["detail"]["currency"] == "ARS"
    assert n["detail"]["applies_from"] == "2018-07-01" and n["filings"] == []
    assert ("measuring_unit_companies", "bob", (EDENOR,)) in c.store.calls  # type: ignore[attr-defined]
    c = client(grants={"bob": {EDENOR: {"financials"}}}, units=[EDENOR_UNIT])
    r = c.get("/v1/data-notes", headers=token("bob"))
    assert "measuring_unit" not in {n["kind"] for n in r.json()["notes"]}
    assert not any(x[0] == "measuring_unit_companies" for x in c.store.calls)  # type: ignore[attr-defined]
