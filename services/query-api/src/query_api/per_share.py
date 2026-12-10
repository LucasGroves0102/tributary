"""Per-share figures on one share basis: EPS and weighted shares by quarter, by year and for
trailing twelve months, split-adjusted by default, with derived fiscal Q4 and TTM figures (Riley,
test 6, 2026-11-15; owner decisions 1 and 2). The one pipeline the Statements tab reads for all
three views; gold keeps every figure as filed, and so does `/financials` (the agent's tool).

Inputs (Store.per_share_inputs, one company, under RLS): gold's quarters of eps_diluted, eps_basic,
weighted_shares_diluted, weighted_shares_basic and net_income (each as gold chose it: the latest
filing to state that quarter), the per-share facts gold believes by fiscal year
(gold.annual_per_share: gold.best_facts' annual rows, 256), the company's restatement findings on
share counts and EPS (ops.quality_findings), and
`originals`: each period's per-share figures as their first filing stated them (1 and 5).

1. Splits. A stock split is what query_api.notes calls one (`_split_events`): restated share counts
   at a clean ratio and EPS at its reciprocal, for the same period, each split placed between the
   filings its restatements bracket (StoneX's four 3-for-2s, two inside one year's comparatives).
   It takes effect for the figures filed before its first restating filing (`first_filed`, and
   `first_accession` the filing that dates it, which need not restate a figure of this split:
   HEICO's June 2018 5-for-4, dated by the 10-Q of 2018-05-31); a
   figure filed on or after it is already on the new basis (a company restates every period it
   presents). NVIDIA: 4-for-1 (first restated in the 10-Q filed 2021-08-20) and 10-for-1
   (2024-08-28). The findings compare quarters only, so a
   10-K is evidence too (`_first_on_new_basis`): a year's weighted share count that a later 10-K
   states at the splits' ratio to its first filing's (`originals`, 5) is already restated, and that
   10-K is on the new basis, when it is earlier than the findings' first. Walmart's 3-for-1 (Feb
   2024): the findings' first restating filing is the 10-Q of 2024-06-07, but the 10-K of 2024-03-15
   already restated FY2022 (8,415M shares, $1.62; first filed 2,805M, $4.87), which read $0.54 on
   25.25B shares, the split applied twice (Morgan, test 11, finding 1).
2. Split-adjusted ("today's share basis"): a figure as filed, with every split after its own filing
   applied: shares x ratio, EPS / ratio. Where the company itself restated a period in a later
   filing, gold already holds that later figure, so only the splits after it apply ("the company's
   own later restated figures where filed, else the split ratio"). NVIDIA's FY2019 EPS $6.63 (10-K
   filed before both splits) reads $0.17 (/ 40), FY2020's $1.13 (restated once, in a 10-K after the
   4-for-1) reads $0.11 (/ 10). Each figure keeps `as_filed` and the splits it took (`splits`).
3. Fiscal Q4 (derived; a 10-K gives the year, not its fourth quarter). On the adjusted basis:
     shares Q4 = (year's weighted shares x the year's days - sum of Q1-Q3's shares x their days)
                 / Q4's days
   (a weighted average over the year is the day-weighted average of its quarters'), and
     EPS Q4 = Q4 net income x common / shares Q4,
   `common` = the year's EPS x shares / net income when that is more than 1% from 1 beyond the
   filed EPS's own rounding (half a cent: NVIDIA's FY2023 $0.17 is 2.4% off by rounding alone),
   since preferred dividends and participating securities come off net income before EPS
   (JPMorgan's 97%); else 1. Needs the year's Q1-Q3 shares, the 10-K's shares and EPS for the
   year (its end within 7 days of Q4's), and gold's four quarters of net income. Kept only when
   shares Q4 is within 25% of the year's and EPS Q4 within max($0.03, 15%) of the year's EPS less
   Q1-Q3's (else the inputs don't describe one share count), or, where Q1-Q3's and the year's
   share counts are more than 15% apart, of the year's EPS x shares less each of Q1-Q3's EPS x
   shares, over shares Q4: EPS adds up only in money (CoreWeave's FY2025, its IPO doubling the
   count after Q1: -2.75 less Q1-Q3's -2.22 is -0.53, its Q4 -0.92; no Q4 and no TTM EPS after
   2025-09-30 until 2026-12-03). A filer whose diluted EPS is its basic
   EPS may tag no diluted share count (Exxon since 2014: EarningsPerShareDiluted equal to Basic,
   no WeightedAverageNumberOfDilutedSharesOutstanding): where diluted shares are missing for the
   year or any of Q1-Q3 and diluted EPS equals basic EPS for the year and each of Q1-Q3, the basic
   counts stand in for diluted EPS's Q4 (its derivation's inputs and note say so), and no diluted
   share count is made from them. Until 2026-12-02 Exxon had no TTM diluted EPS after 2014-09-30,
   which the Overview showed as its twelve-month EPS.
4. TTM (derived; market convention): EPS = the four quarters' EPS added (derived Q4s included);
   weighted shares = the four quarters' day-weighted average. Four quarters in a row (each starting
   within 7 days of the last one's end), 350-380 days in all.
5. As filed (`basis=as_filed`): every figure as the FIRST periodic filing to state it for its
   period states it (Store's `originals`, gold.per_share_originals, migration 140: a quarter's own
   10-Q, a year's own 10-K), never a later filing's comparative restated for a split (Riley, test
   10: NVIDIA's Jul 2023 quarter read $0.25 from the Aug 2024 10-Q beside $0.82 for Apr 2023; its
   own 10-Q says $2.48; for a period before a reverse merger's item 5.06 the first filing is
   the shell's own, where gold reads the combined company's comparative: migration 265). Only a
   period gold has is swapped, in the same unit; without originals
   (an older caller) gold's figure stays. A derived Q4 or TTM only when all its inputs are on one
   share basis (no split between their filings), else none.
6. Measuring units (243, IAS 29): in a currency of gold.measuring_units (Store's
   `measuring_units`: ARS since 2018-07-01, TRY since 2022-06-30) each filing states its money
   in the currency's unit at its own period end, so no Q4 EPS from the money of more than one
   filing, one of them filed on or after the day (the year's EPS, Q1-Q3's, four quarters of net
   income), nor the Q4 share count derived and checked with it; no TTM EPS of four quarters from
   more than one filing. gold.quarterly_rows leaves out such a quarter's net income already. A
   TTM share count adds no money but needs its window's Q4 count: only where that is reported.

A derived figure says what it was made of (`derivation`: method, inputs with their periods); none is
ever stored. Units are the company's (056: "EUR/shares" for a euro filer's EPS)."""

from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Literal

from query_api.notes import RATIO_TOLERANCE, _split_events

EPS = ("eps_diluted", "eps_basic")
SHARES = {"eps_diluted": "weighted_shares_diluted", "eps_basic": "weighted_shares_basic"}
METRICS = (*EPS, *SHARES.values())
INPUT_METRICS = (*METRICS, "net_income")
FINDING_METRICS = (*METRICS, "shares_outstanding")
MATCH_DAYS = 7          # a 10-K's year end and gold's Q4 end can differ by a few days
COMMON_SLACK = Decimal("0.01")
CENT = Decimal("0.005")  # half a cent: how far a filed EPS can be from its exact figure
SHARE_BAND = Decimal("0.25")
CHECK_FLOOR, CHECK_SHARE = Decimal("0.03"), Decimal("0.15")
TTM_DAYS = (350, 380)
EPS_PLACES = Decimal("0.0001")
# a 10-K's restated share count within this of its first filing's x the splits' factor (notes'
# split test for share counts)
SHARE_TOLERANCE = Decimal(str(RATIO_TOLERANCE))
# how far before the findings' first restating filing a 10-K on the new basis can be: the next
# quarter's 10-Q follows a 10-K within months (Walmart: 84 days; on hermes 58 of 62 within 164)
NEW_BASIS_DAYS = 200

View = Literal["quarter", "ttm", "annual"]
Basis = Literal["adjusted", "as_filed"]


def _day(v) -> date | None:
    if v is None or isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _dec(v) -> Decimal | None:
    if v is None or v == "":
        return None
    return v if isinstance(v, Decimal) else Decimal(str(v))


def _days(start: date | None, end: date | None) -> int | None:
    return None if start is None or end is None else (end - start).days + 1


def splits(findings: list[dict]) -> list[dict]:
    """The company's stock splits, oldest first: {label, ratio, reverse, factor (shares x),
    first_filed,
    first_accession}. `factor` is what a share count filed before `first_filed` is multiplied by."""
    out = []
    for e in _split_events(findings):  # one per split, two of one ratio a year apart included
        ratio = Decimal(str(e["ratio"]))
        out.append({"label": e["label"], "ratio": float(ratio), "reverse": e["reverse"],
                    "factor": (1 / ratio) if e["reverse"] else ratio,
                    "first_filed": e["first_filed"],
                    # the filing that dates it, not always one of the restatements it explains
                    "first_accession": e["first_accession"]})
    return sorted(out, key=lambda s: s["first_filed"])


def _first_on_new_basis(events: list[dict], annual: list[dict],
                        originals: dict[tuple[str, str, str], dict]) -> list[dict]:
    """The splits with each one's first filing on the new basis moved back to a 10-K found on it
    (module docstring, 1): a year's weighted share count, as gold.annual_per_share reads it
    (gold's pick, 256: the latest annual report to state the year), against the same year's first
    filed count (`originals`). When the ratio between them is the product of the oldest k splits
    after that first filing (shares only: EPS is rounded to the cent and too loose to tell), the
    later 10-K reflects those k splits, so none of them took effect after it. Never moves a split
    later, never adds one."""
    if not events or not originals:
        return events
    out = [dict(s) for s in events]  # oldest first (splits())
    for r in annual:
        if r["metric"] not in SHARES.values():
            continue
        o = originals.get((r["metric"], "annual", str(r["period_end"])[:10]))
        if o is None or o.get("unit") != r.get("unit"):
            continue
        new, old = _dec(r["value"]), _dec(o.get("value"))
        filed, first = _day(r.get("filed")), _day(o.get("filed"))
        if not new or not old or new <= 0 or old <= 0 or filed is None or first is None \
                or filed <= first:
            continue
        pending = [s for s in out if s["first_filed"] > first]
        for k in range(len(pending), 0, -1):
            if abs(new / old / _factor(pending[:k]) - 1) <= SHARE_TOLERANCE:
                later = [s for s in pending[:k] if filed < s["first_filed"]]
                # a 10-K long before a split's first restating filing restated another split of
                # the same ratio, one the findings don't show (CSX's 3-for-1 of 2011 beside its
                # 3-for-1 of 2021): no evidence about this one
                if all((s["first_filed"] - filed).days <= NEW_BASIS_DAYS for s in later):
                    for s in later:
                        s["first_filed"], s["first_accession"] = filed, r.get("accession_no")
                break
    return sorted(out, key=lambda s: s["first_filed"])


def _after(events: list[dict], filed: date | None) -> list[dict]:
    """The splits a figure filed then doesn't reflect yet."""
    if filed is None:
        return []
    return [s for s in events if s["first_filed"] > filed]


def _factor(applied: Iterable[dict]) -> Decimal:
    f = Decimal(1)
    for s in applied:
        f *= s["factor"]
    return f


def _plain(value: Decimal) -> Decimal:
    """`value` without trailing zeros, written in plain digits: normalize() alone writes a
    multiple of 10 as an exponent (-50 as "-5E+1"), which verify.py and clients don't read."""
    value = value.normalize()
    return value.quantize(Decimal(1)) if value.as_tuple().exponent > 0 else value  # type: ignore[operator]


def _scaled(metric: str, value: Decimal, factor: Decimal) -> Decimal:
    if factor == 1:
        return value
    if metric in EPS:
        return _plain((value / factor).quantize(EPS_PLACES, rounding=ROUND_HALF_EVEN))
    return (value * factor).quantize(Decimal(1), rounding=ROUND_HALF_EVEN)


def _split_words(s: dict) -> dict:
    return {"label": s["label"], "reverse": s["reverse"],
            "first_filed": s["first_filed"].isoformat(), "first_accession": s["first_accession"]}


def _period(prefix: str, year, quarter) -> str | None:
    return f"{prefix}{year} Q{quarter}" if year and quarter else None


class _Figure:
    """One figure as filed and on the requested basis."""

    __slots__ = ("row", "metric", "start", "end", "filed", "as_filed", "applied", "value")

    def __init__(self, row: dict, events: list[dict], basis: Basis):
        self.row = row
        self.metric = row["metric"]
        self.start, self.end = _day(row.get("period_start")), _day(row["period_end"])
        self.filed = _day(row.get("filed"))
        self.as_filed = _dec(row["value"])
        self.applied = _after(events, self.filed) if self.metric in METRICS else []
        f = _factor(self.applied) if basis == "adjusted" else Decimal(1)
        self.value = None if self.as_filed is None else _scaled(self.metric, self.as_filed, f)

    @property
    def key(self) -> Decimal:
        """Its share basis: the product of the splits it doesn't reflect yet."""
        return _factor(self.applied)


def _reported(fig: _Figure, basis: Basis, labels: dict | None = None) -> dict:
    r = fig.row
    labels = labels or r
    out = {
        "metric": fig.metric, "period_start": r.get("period_start"), "period_end": r["period_end"],
        "fiscal_period": _period("FY", labels.get("fiscal_year"), labels.get("fiscal_quarter")),
        "calendar_period": _period("CY", labels.get("calendar_year"),
                                   labels.get("calendar_quarter")),
        "calendar_primary": labels.get("calendar_primary", True),
        "value": None if fig.value is None else str(fig.value), "unit": r["unit"],
        "value_source": r.get("value_source") or "reported",
        "as_filed": None if fig.as_filed is None else str(fig.as_filed),
        "splits": [_split_words(s) for s in fig.applied] if basis == "adjusted" else [],
        "citation": {"accession_no": r["accession_no"], "form": r.get("form"),
                     "filed": r.get("filed"), "xbrl_tag": r.get("source_tag"),
                     "source_accessions": r.get("source_accessions") or [r["accession_no"]],
                     "filer_cik": r.get("filer_cik")},
        "freshness": {"filed": r.get("filed"), "ingested_at": r.get("ingested_at")},
    }
    return out


def _derived(metric: str, value: Decimal, unit: str, at: dict, method: str,
             inputs: list[dict], note: str | None = None) -> dict:
    """A derived figure, labelled like the quarter row `at` (its period, its citation)."""
    out = _reported_like(at)
    out.update({"metric": metric, "value": str(value), "unit": unit, "value_source": "derived",
                "as_filed": None, "splits": [],
                "derivation": {"method": method, "inputs": inputs,
                               **({"note": note} if note else {})}})
    return out


def _reported_like(at: dict) -> dict:
    return {
        "period_start": at.get("period_start"), "period_end": at["period_end"],
        "fiscal_period": _period("FY", at.get("fiscal_year"), at.get("fiscal_quarter")),
        "calendar_period": _period("CY", at.get("calendar_year"), at.get("calendar_quarter")),
        "calendar_primary": at.get("calendar_primary", True),
        "citation": {"accession_no": at["accession_no"], "form": at.get("form"),
                     "filed": at.get("filed"), "xbrl_tag": None,
                     "source_accessions": at.get("source_accessions") or [at["accession_no"]],
                     "filer_cik": at.get("filer_cik")},
        "freshness": {"filed": at.get("filed"), "ingested_at": at.get("ingested_at")},
    }


def _input(fig: _Figure, role: str) -> dict:
    return {"role": role, "metric": fig.metric, "period_end": fig.row["period_end"],
            "value": str(fig.value), "accession_no": fig.row["accession_no"],
            "form": fig.row.get("form")}


def _first_filed(row: dict, span: str, originals: dict[tuple[str, str, str], dict]) -> dict:
    """The row as the first filing to state its period filed it (module docstring, 5), when there
    is such a figure in the same unit; else the row."""
    o = originals.get((row["metric"], span, str(row["period_end"])[:10]))
    if o is None or o.get("unit") != row.get("unit") or _dec(o.get("value")) is None:
        return row
    return {**row, "value": o["value"], "accession_no": o["accession_no"], "form": o.get("form"),
            "filed": o.get("filed"), "source_tag": o.get("source_tag"),
            "source_accessions": [o["accession_no"]],
            "filer_cik": o.get("filer_cik", row.get("filer_cik")), "value_source": "reported"}


def _originals(inputs: dict) -> dict[tuple[str, str, str], dict]:
    return {(o["metric"], o["span"], str(o["period_end"])[:10]): o
            for o in inputs.get("originals") or [] if o.get("metric") in METRICS}


def _by_quarter(quarters: list[dict], events: list[dict], basis: Basis,
                originals: dict | None = None,
                ) -> tuple[list[_Figure], dict[tuple[str, int, int], _Figure]]:
    """Every quarter's figure, and (metric, fiscal_year, fiscal_quarter) → figure for the Q4 rule
    (a quarter without fiscal labels is shown, never used to derive one). `originals`: as filed,
    each period's first filing's figure (module docstring, 5)."""
    figures: list[_Figure] = []
    by: dict[tuple[str, int, int], _Figure] = {}
    for r in quarters:
        if r["metric"] not in INPUT_METRICS:
            continue
        if originals and r["metric"] in METRICS:
            r = _first_filed(r, "quarter", originals)
        fig = _Figure(r, events, basis)
        if fig.value is None:
            continue
        figures.append(fig)
        if r.get("fiscal_year") is not None and r.get("fiscal_quarter") is not None:
            by.setdefault((r["metric"], r["fiscal_year"], r["fiscal_quarter"]), fig)
    return figures, by


def _annual(annual: list[dict], events: list[dict], basis: Basis,
            originals: dict | None = None) -> dict[str, list[_Figure]]:
    out: dict[str, list[_Figure]] = {}
    for r in annual:
        if originals:
            r = _first_filed(r, "annual", originals)
        fig = _Figure(r, events, basis)
        if fig.value is not None:
            out.setdefault(r["metric"], []).append(fig)
    return out


def _year_of(annual: list[_Figure], end: date) -> _Figure | None:
    return next((a for a in annual if a.end and abs((a.end - end).days) <= MATCH_DAYS), None)


def _units(inputs: dict) -> dict[str, date]:
    """Rule 6: each currency of gold.measuring_units and the day its rule applies from."""
    return {r["currency"]: d for r in inputs.get("measuring_units") or []
            if (d := _day(r["applies_from"])) is not None}


def _two_units(unit: str | None, filings: Iterable[tuple[str | None, date | None]],
               units: dict[str, date]) -> bool:
    """Rule 6: money of more than one filing in a currency of gold.measuring_units, one of those
    filed on or after its day: in two measuring units."""
    since = units.get((unit or "").split("/", 1)[0])
    if since is None:
        return False
    pairs = list(filings)
    return len({a for a, _ in pairs if a}) > 1 and any(f is not None and f >= since
                                                       for _, f in pairs)


def _q4(eps_metric: str, fy: int, q: dict, annual: dict[str, list[_Figure]],
        basis: Basis, units: dict[str, date] | None = None) -> list[dict]:
    """A fiscal year's derived Q4 EPS and shares (module docstring, 3), or nothing."""
    shares_metric = SHARES[eps_metric]
    ni4 = q.get(("net_income", fy, 4))
    if ni4 is None or (eps_metric, fy, 4) in q or ni4.end is None:
        return []
    firsts = [q.get((shares_metric, fy, i)) for i in (1, 2, 3)]
    eps3 = [q.get((eps_metric, fy, i)) for i in (1, 2, 3)]
    nis = [q.get(("net_income", fy, i)) for i in (1, 2, 3)]
    year_shares = _year_of(annual.get(shares_metric, []), ni4.end)
    year_eps = _year_of(annual.get(eps_metric, []), ni4.end)
    basic_shares = eps_metric == "eps_diluted" and (None in firsts or year_shares is None) \
        and _diluted_is_basic(fy, q, annual, ni4.end, eps3, year_eps)
    if basic_shares:
        firsts = [q.get(("weighted_shares_basic", fy, i)) for i in (1, 2, 3)]
        year_shares = _year_of(annual.get("weighted_shares_basic", []), ni4.end)
    if None in firsts or None in eps3 or None in nis or year_shares is None or year_eps is None:
        return []
    if basis == "as_filed" and len({f.key for f in (*firsts, *eps3, year_shares, year_eps)}) > 1:
        return []  # a split between their filings: one basis only when adjusted
    if _two_units(year_eps.row.get("unit"), ((f.row.get("accession_no"), f.filed)
                                             for f in (ni4, *nis, *eps3, year_eps)), units or {}):
        return []  # rule 6: money of two filings in two measuring units
    q1 = firsts[0]
    days_year = _days(year_shares.start, year_shares.end)
    days = [_days(f.start, f.end) for f in firsts]
    days4 = _days(ni4.start, ni4.end)
    if None in (days_year, days4, *days) or q1.start is None or year_shares.start is None \
            or abs((q1.start - year_shares.start).days) > MATCH_DAYS:
        return []
    shares4 = (year_shares.value * days_year  # type: ignore[operator]
               - sum(f.value * d for f, d in zip(firsts, days, strict=True))) / days4
    if shares4 <= 0 or abs(shares4 / year_shares.value - 1) > SHARE_BAND:
        return []
    ni_year = ni4.value + sum(n.value for n in nis)
    common = Decimal(1)
    if ni_year and year_eps.value and year_eps.as_filed:
        k = year_eps.value * year_shares.value / ni_year
        # the year's EPS is rounded to the cent as filed: NVIDIA's FY2023 $0.17 is 2.4% under
        # net income / shares by rounding alone, which is no preferred dividend
        if k > 0 and abs(k - 1) > COMMON_SLACK + CENT / abs(year_eps.as_filed):
            common = k
    eps4 = ni4.value * common / shares4
    if not _q4_checks(eps4, shares4, year_eps, year_shares, eps3, firsts):
        return []
    shares4 = shares4.quantize(Decimal(1), rounding=ROUND_HALF_EVEN)
    eps4 = _plain(eps4.quantize(EPS_PLACES, rounding=ROUND_HALF_EVEN))
    at = {**ni4.row, "fiscal_quarter": 4}
    share_inputs = [_input(year_shares, "year"), *(_input(f, f"Q{i}") for i, f in
                                                  enumerate(firsts, start=1))]
    note = None if common == 1 else (
        f"net income available to common shareholders: the year's EPS x shares is "
        f"{(common * 100).quantize(Decimal('0.1'))}% of its net income")
    # its share basis: as filed, the one all its inputs share; adjusted, today's
    key = year_shares.key if basis == "as_filed" else Decimal(1)
    if basic_shares:  # diluted EPS's Q4 only: no diluted share count is made from basic ones
        basic_note = ("no diluted share count tagged and diluted EPS equals basic EPS for the year"
                      " and each quarter: the basic weighted shares are used")
        return [{**_derived(eps_metric, eps4, year_eps.row["unit"], at, "q4_eps",
                            [_input(ni4, "Q4 net income"),
                             {"role": "Q4 shares", "metric": "weighted_shares_basic",
                              "period_end": ni4.row["period_end"], "value": str(shares4),
                              "accession_no": None, "form": None},
                             _input(year_eps, "year")],
                            "; ".join(n for n in (note, basic_note) if n)),
                 "_key": key}]
    return [
        {**_derived(shares_metric, shares4, year_shares.row["unit"], at, "q4_shares", share_inputs),
         "_key": key},
        {**_derived(eps_metric, eps4, year_eps.row["unit"], at, "q4_eps",
                    [_input(ni4, "Q4 net income"),
                     {"role": "Q4 shares", "metric": shares_metric,
                      "period_end": ni4.row["period_end"], "value": str(shares4),
                      "accession_no": None, "form": None},
                     _input(year_eps, "year")], note), "_key": key},
    ]


def _q4_checks(eps4: Decimal, shares4: Decimal, year_eps: _Figure, year_shares: _Figure,
               eps3: list, firsts: list) -> bool:
    """A derived Q4 EPS agrees with what the year's EPS leaves (module docstring, 3): the year's
    EPS less Q1-Q3's, or, where the share count moved within the year by more than the check's
    share, the year's EPS x shares less each quarter's EPS x shares, over Q4's shares (EPS adds up
    only in money: CoreWeave's FY2025 -2.75 less Q1-Q3's -2.22 is -0.53, for a Q4 of -0.92 on
    twice Q1's shares after its IPO)."""
    band = max(CHECK_FLOOR, CHECK_SHARE * abs(eps4))
    if abs(eps4 - (year_eps.value - sum(e.value for e in eps3))) <= band:
        return True
    counts = [f.value for f in (*firsts, year_shares)]
    if max(counts) <= min(counts) * (1 + CHECK_SHARE):
        return False  # one share count: the year's EPS less Q1-Q3's is Q4's
    left = year_eps.value * year_shares.value - sum(e.value * f.value
                                                     for e, f in zip(eps3, firsts, strict=True))
    return abs(eps4 - left / shares4) <= band


def _diluted_is_basic(fy: int, q: dict, annual: dict[str, list[_Figure]], end: date,
                      eps3: list[_Figure | None], year_eps: _Figure | None) -> bool:
    """Diluted EPS equals basic EPS for the year and each of its Q1-Q3 (module docstring, 3)."""
    basic3 = [q.get(("eps_basic", fy, i)) for i in (1, 2, 3)]
    year_basic = _year_of(annual.get("eps_basic", []), end)
    pairs = [*zip(eps3, basic3, strict=True), (year_eps, year_basic)]
    return all(d is not None and b is not None and d.value == b.value for d, b in pairs)


def _consecutive(quarters: list[dict]) -> bool:
    ends = [_day(q["period_end"]) for q in quarters]
    starts = [_day(q.get("period_start")) for q in quarters]
    if None in ends or None in starts:
        return False
    for prev_end, start in zip(ends, starts[1:], strict=False):
        if not 0 <= (start - prev_end).days <= MATCH_DAYS:  # type: ignore[operator]
            return False
    span = (ends[-1] - starts[0]).days + 1  # type: ignore[operator]
    return TTM_DAYS[0] <= span <= TTM_DAYS[1]


def _ttm(series: dict[str, list[dict]], basis: Basis,
         units: dict[str, date] | None = None) -> list[dict]:
    """Twelve months to each quarter end (module docstring, 4). `series`: each metric's quarters
    (reported and derived Q4s), oldest first, each with its share basis `_key`."""
    out = []
    for eps_metric, shares_metric in SHARES.items():
        for metric, how in ((eps_metric, "ttm_eps"), (shares_metric, "ttm_shares")):
            rows = series.get(metric, [])
            for i in range(3, len(rows)):
                four = rows[i - 3:i + 1]
                if not _consecutive(four):
                    continue
                if basis == "as_filed" and len({r["_key"] for r in four}) > 1:
                    continue
                if how == "ttm_eps" and _two_units(
                        four[-1]["unit"], ((a, _day(r["citation"]["filed"])) for r in four
                                           for a in r["citation"]["source_accessions"]),
                        units or {}):
                    continue  # rule 6
                values = [Decimal(r["value"]) for r in four]
                if how == "ttm_eps":
                    value = _plain(sum(values, Decimal(0)))
                else:
                    days = [_days(_day(r["period_start"]), _day(r["period_end"])) for r in four]
                    total = sum(v * d for v, d in zip(values, days, strict=True))  # type: ignore
                    value = (total / sum(days)).quantize(  # type: ignore[arg-type]
                        Decimal(1), rounding=ROUND_HALF_EVEN)
                last = four[-1]
                at = {"period_start": four[0]["period_start"], "period_end": last["period_end"],
                      "fiscal_year": _fy(last), "fiscal_quarter": _fq(last),
                      "calendar_year": _cy(last), "calendar_quarter": _cq(last),
                      "calendar_primary": last.get("calendar_primary", True),
                      "accession_no": last["citation"]["accession_no"],
                      "form": last["citation"]["form"], "filed": last["citation"]["filed"],
                      "source_accessions": sorted({a for r in four
                                                   for a in r["citation"]["source_accessions"]}),
                      "ingested_at": last["freshness"]["ingested_at"],
                      "filer_cik": last["citation"]["filer_cik"]}
                out.append(_derived(metric, value, last["unit"], at, how, [
                    {"role": r["fiscal_period"] or r["period_end"], "metric": metric,
                     "period_end": r["period_end"], "value": r["value"],
                     "accession_no": r["citation"]["accession_no"], "form": r["citation"]["form"],
                     **({"derived": True} if r["value_source"] == "derived" else {})}
                    for r in four]))
    return out


def _fy(r):
    p = r.get("fiscal_period")
    return int(p[2:6]) if p else None


def _fq(r):
    p = r.get("fiscal_period")
    return int(p[-1]) if p else None


def _cy(r):
    p = r.get("calendar_period")
    return int(p[2:6]) if p else None


def _cq(r):
    p = r.get("calendar_period")
    return int(p[-1]) if p else None


def compute(inputs: dict, view: View, basis: Basis = "adjusted") -> dict:
    """{splits, rows} for one company (module docstring). Rows are newest first per metric."""
    originals = _originals(inputs)
    units = _units(inputs)
    events = _first_on_new_basis(splits(inputs.get("findings") or []),
                                 inputs.get("annual") or [], originals)
    first = originals if basis == "as_filed" else None
    figures, q = _by_quarter(inputs.get("quarters") or [], events, basis, first)
    annual = _annual(inputs.get("annual") or [], events, basis, first)
    if view == "annual":
        rows = [_reported(f, basis) for m in METRICS for f in annual.get(m, [])]
    else:
        quarter_rows = [{**_reported(f, basis), "_key": f.key} for f in figures
                        if f.metric in METRICS]
        years = sorted({fy for (_, fy, _) in q})
        for eps_metric in EPS:
            for fy in years:
                quarter_rows += _q4(eps_metric, fy, q, annual, basis, units)
        if view == "quarter":
            rows = quarter_rows
        else:
            series: dict[str, list[dict]] = {}
            for r in sorted(quarter_rows, key=lambda r: str(r["period_end"])):
                series.setdefault(r["metric"], []).append(r)
            rows = _ttm(series, basis, units)
        for r in quarter_rows:
            r.pop("_key", None)
    rows.sort(key=lambda r: (r["metric"], str(r["period_end"])), reverse=True)
    return {"basis": basis, "splits": [_split_words(s) | {"ratio": s["ratio"]} for s in events],
            "rows": rows}

