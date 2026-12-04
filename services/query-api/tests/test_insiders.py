"""GET /v1/companies/{id}/insiders (#117): layer 1 first, the shape the web app words, bounded."""

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from query_api.app import create_app
from query_api.insiders import roles, summary

from .conftest import SECRET
from .test_research_api import GRANTS, NVDA, TSLA, FakeAuthorizer

KRESS = "0001588670-26-000014"


def line(n, kind="transaction", code="S", shares="100", price="200", **extra):
    return {"line": n, "kind": kind, "derivative": False, "security_title": "Common",
            "transaction_date": date(2026, 9, 17), "code": code, "equity_swap": False,
            "shares": Decimal(shares) if shares else None,
            "price": Decimal(price) if price else None, "acquired_disposed": "D",
            "shares_after": Decimal("795340"), "direct_indirect": "D", "nature": None,
            "exercise_price": None, "underlying_title": None, "underlying_shares": None, **extra}


class Store:
    def __init__(self):
        self.calls = []

    def insider_filings(self, user_id, company_id, limit, before=None, after=None):
        self.calls.append((user_id, company_id, limit, before) + ((after,) if after else ()))
        return [{"accession_no": KRESS, "issuer_cik": NVDA, "form": "4", "filed": date(2026, 9, 18),
                 "period_of_report": date(2026, 9, 16), "aff10b5_one": True,
                 "owners": [{"cik": "0001588670", "name": "Kress Colette", "director": False,
                             "officer": True, "title": "EVP & Chief Financial Officer",
                             "ten_percent": False, "other": False, "other_text": None}],
                 "lines": [line(1, code="F", shares="40747", price="212.17"),
                           line(2, shares="4681", price="218.0144"),
                           line(3, kind="holding", code=None, shares=None, price=None)]}] * limit


def client():
    store = Store()
    c = TestClient(create_app(FakeAuthorizer(GRANTS), store, SECRET))
    c.store = store  # type: ignore[attr-defined]
    return c


def test_insiders_are_checked_first_and_shaped(token):
    c = client()
    assert c.get(f"/v1/companies/{TSLA}/insiders", headers=token("bob")).status_code == 403
    assert c.store.calls == []  # type: ignore[attr-defined]
    r = c.get(f"/v1/companies/{NVDA}/insiders?limit=2", headers=token("bob"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["has_more"] is True and len(body["filings"]) == 2
    f = body["filings"][0]
    assert f["owners"] == [{"cik": "0001588670", "name": "Kress Colette",
                            "roles": ["EVP & Chief Financial Officer"]}]
    sale = f["lines"][1]
    assert (sale["code"], sale["code_label"], sale["shares"], sale["price"], sale["value"]) == (
        "S", "Open-market sale", "4681", "218.0144", "1020525.4064")
    assert f["lines"][2]["value"] is None  # a holding has no value
    assert f["summary"] == {"other_disposed": {"shares": "40747", "value": "8645290.99"},
                            "sold": {"shares": "4681", "value": "1020525.4064"}}
    assert sale["value_note"] is None
    assert f["citation"]["filing_url"] == (
        "https://www.sec.gov/Archives/edgar/data/1045810/000158867026000014/")
    assert c.store.calls[-1] == ("bob", NVDA, 3, None)  # type: ignore[attr-defined]


def test_insiders_without_filings_access_and_bad_input(token):
    c = client()
    # alice reads NVDA's financials only: insider filings are filing content
    assert c.get(f"/v1/companies/{NVDA}/insiders", headers=token("alice")).status_code == 403
    for q in ("limit=0", "limit=101", "before=soon", "cursor=2026-09-18",
              f"cursor=2026-02-30_{KRESS}", f"cursor=2026-09-18_{KRESS}' OR 1=1"):
        assert c.get(f"/v1/companies/{NVDA}/insiders?{q}", headers=token("bob")).status_code == 422
    assert c.get("/v1/companies/NVDA/insiders", headers=token("bob")).status_code == 422
    assert c.store.calls == []  # type: ignore[attr-defined]


def test_the_next_page_starts_after_the_last_filing_not_the_next_day(token):
    """Pre-ship review: `before=<the last filing's day>` skipped the rest of that day. The cursor
    is the page's last (filed, accession_no); an older web that ignores it still pages as before."""
    c = client()
    body = c.get(f"/v1/companies/{NVDA}/insiders?limit=2", headers=token("bob")).json()
    assert body["next_cursor"] == f"2026-09-18_{KRESS}"
    r = c.get(f"/v1/companies/{NVDA}/insiders?limit=2&cursor={body['next_cursor']}",
              headers=token("bob"))
    assert r.status_code == 200, r.text
    assert c.store.calls[-1] == ("bob", NVDA, 3, None, (date(2026, 9, 18), KRESS))  # type: ignore[attr-defined]
    # the last page has no cursor
    c.store.insider_filings = lambda *a: []  # type: ignore[attr-defined]
    last = c.get(f"/v1/companies/{NVDA}/insiders?limit=2", headers=token("bob")).json()
    assert last["has_more"] is False and last["next_cursor"] is None


def test_roles_and_summary_rules():
    assert roles({"director": True, "officer": True, "title": None, "ten_percent": True,
                  "other": True, "other_text": "Member of 13(d) group"}) == [
        "Director", "Officer", "10% owner", "Member of 13(d) group"]
    # an unpriced line makes its kind's value unknown, never a wrong total
    assert summary([line(1, code="P", price=None), line(2, code="P")]) == {
        "bought": {"shares": "200", "value": None}}


def test_derivative_lines_are_never_added_to_shares():
    """Aura Minerals' Form 4 (0002117905-26-000056, lines as stored on hermes): 80,000 common
    shares sold and 21,600 converted from receipts. Table II's swaps and Brazilian Depositary
    Receipts were added in as shares: "sold 494,767", "bought 413,266". Calumet's
    (0001823742-26-000007): 255 call contracts on 25,500 shares were "bought 255 shares"."""
    def row(n, derivative, title, code, shares, price):
        return line(n, derivative=derivative, security_title=title, code=code, shares=shares,
                    price=price, acquired_disposed="A" if code in ("C", "P") else "D")
    swap, bdr = "Cash-Settled Total Return Swap", "Brazilian Depositary Receipts"
    aura = [row(1, False, "Common Shares", "C", "12370", "67.495"),
            row(2, False, "Common Shares", "C", "8300", "68.0203"),
            row(3, False, "Common Shares", "C", "930", "67.531"),
            row(4, False, "Common Shares", "S", "80000", "67.4291"),
            row(5, True, swap, "P", "372478", "22.7618"),
            row(6, True, swap, "P", "40788", "22.7618"),
            row(7, True, bdr, "C", "2790", "22.4908"),
            row(8, True, swap, "S", "24651", "21.133"),
            row(9, True, swap, "S", "40788", "21.8681"),
            row(10, True, swap, "S", "47982", "21.508"),
            row(11, True, bdr, "C", "62010", "22.4915"),
            row(12, True, swap, "S", "299845", "21.8681"),
            row(13, True, bdr, "S", "1501", "22.4915")]
    assert summary(aura) == {
        "sold": {"shares": "80000", "value": "5394328.0000"},
        "other_acquired": {"shares": "21600", "value": "1462285.4700"},
        "derivative": {"transactions": 9, "securities": [swap, bdr]}}
    calumet = [row(1, True, "Call Option (right to buy)", "P", "255", "590")]
    assert summary(calumet) == {
        "derivative": {"transactions": 1, "securities": ["Call Option (right to buy)"]}}


def test_other_lines_are_split_by_direction():
    """Microsoft's Form 4 0000789019-26-000153 (lines as stored on hermes): 29,724 shares awarded
    (A) and 18,080.548 withheld for tax (F, disposed). One "other" total read 47,804.548 shares,
    neither what the insider received, gave up nor the net."""
    award = line(1, code="A", shares="29724", price="0", acquired_disposed="A")
    withheld = line(2, code="F", shares="18080.548", price="513.53")
    assert summary([award, withheld]) == {
        "other_acquired": {"shares": "29724", "value": "0"},
        "other_disposed": {"shares": "18080.548", "value": "9284903.81444"}}
    # a line without a direction (none on hermes today) stays apart, never added to either
    assert summary([line(1, code="J", acquired_disposed=None)]) == {
        "other": {"shares": "100", "value": "20000"}}


def test_a_price_that_is_the_trades_total_gives_no_value():
    """SL Science's Form 4 0001104659-26-112844 (as stored on hermes): 4,545,306 shares bought
    "at" 2,272,653, the aggregate price (its footnote F2). Served as a $10.3 trillion purchase;
    gold.insider_total_as_price (227) names the line, the price stays as filed."""
    from query_api.insiders import line_shape

    bought = line(1, code="P", shares="4545306", price="2272653", acquired_disposed="A",
                  total_as_price=True)
    shaped = line_shape(bought)
    assert (shaped["price"], shaped["value"], shaped["value_note"]) == (
        "2272653", None, "price_looks_like_total")
    assert summary([bought]) == {"bought": {"shares": "4545306", "value": None}}
    # a line the rule doesn't name keeps its value
    assert line_shape(line(1, code="P", total_as_price=False))["value"] == "20000"
