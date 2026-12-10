"""Data notes (Phase 6): what a reader should know about a company's figures before trusting
them. Sources (migration 023):

- ops.quality_findings: the checks ops.check_financials / ops.check_segments write after each
  gold refresh (gaps, overlapping or colliding quarters, annual sums, sign flips, outliers,
  impossible values, segment sums, restatements). detail holds dates, filings and relative
  sizes, never values.
- gold.quarterly_financials: quarters derived from year-to-date differences (mostly fiscal Q4).
- silver.filings (public SEC index) + the accession column of silver.financial_facts: 10-K /
  10-Q filings on EDGAR, filed on or after the latest filing in gold, whose XBRL the SEC's
  companyfacts API doesn't carry yet ("companyfacts behind EDGAR").
- ops.coverage (076, the company route's `coverage`): the nightly coverage sweep's gaps, each
  with its cause and reason (`coverage_notes`).
- gold.fiscal_year_changes (223, the company route only): each change of the annual reports' year
  end that today's fiscal labels misname, where gold holds quarters of the old end's years
  (`fiscal_year_changed`, one note per change). gold.financials labels every period by today's
  year end, so before a change the fiscal years and quarters aren't the ones the company reported
  (L3Harris' "FY2016" is the four quarters to 2016-12-30; Harris' 10-K reports the year ended
  2016-07-01). The labels stay (relabelling history is the owner's call); the note says so: the old
  end, the new end, the transition report, and the last fiscal Q4 the labels make in the old years
  as the reader's example. Dated by the first report on the new end, citing it; always a `note`
  in rank (no figure is wrong, but every annual column before the change reads otherwise).
- gold.measuring_unit_companies (243, the company route only): a company reporting in a currency
  of gold.measuring_units (IAS 29: ARS since mid-2018, TRY since mid-2022), its figures filed since
  then (`measuring_unit`, one note per company and currency). Each filing states its figures in the
  currency's unit at its own period end and restates earlier periods into it, so two filings'
  figures are in two units: gold derives nothing from two filings' figures there (a quarter, a
  TTM sum, a growth rate or ratio), and the series shows each period as its latest filing states
  it. Always a `note`; the restatements those filings make carry `measuring_unit` (ranked minor:
  the unit's change, not a correction) and the quarters left out are series_gaps (reason
  `measuring_unit`).

Findings are about values, so they are NOT public metadata: the company route calls
require(financials) and the cross-company route takes the companies from readable(); then
Store runs every query as query_api with app.user_id set, so RLS (ops.quality_findings,
ops.quality_companies, gold.quarterly_financials) filters again.

What a finding says is decided here, what it finds isn't: no check is suppressed, every finding
still reaches a note (ops.check_financials' rule: fix causes, never hide findings).
- A stock split isn't a restatement. Restated share counts and EPS of one period move by reciprocal
  factors (NVIDIA's weighted shares x10 and EPS x0.1, filed 2024-08-28, for the quarter ending
  2023-07-30; AMETEK's 2010 shares in the 2011 10-Qs, its EPS in the 2012 10-K). Each split becomes
  one `stock_split` note, saying how many findings it covers. A clean factor without the other side
  stays a restatement, with `may_be_split`, and so does a period whose other share count moved by
  something else in the same filing (Four Corners' basic x0.81, diluted x0.98): real restatements
  are never folded into a split on a guess.
  Ratios (SPLIT_RATIOS): 3-for-2, 5-for-4, 4-for-3, whole numbers to 100 and the round ones past
  it to 1-for-500 (Avalo's 1-for-240), a factor within 1.5% of one or within the four places its
  change is rounded to; of several, the one those four places state (0.0100 a 1-for-100, never the
  1-for-99 1.5% off), else the roundest, then the closest. Never 1,000 or 1,000,000.
  Which splits: each restatement brackets its splits between the period's original filing and the
  restating one, k of them when its factor is a ratio to the k-th power (2.25: two 3-for-2s; never
  a unit change, never a factor that is itself a ratio), the ratio being one a single restatement
  of the company shows: of the ratios a count is within the tolerance of, the one most of the
  company's counts are (Oragenics' 1-for-60, counts at 1/58.14 and 1/59.88: one 1-for-59, not a
  1-for-58 and a 1-for-60 of August). Placed: the fewest split dates that give each single-split
  restatement one, each at its restating filing; a k-split restatement adds one beside those,
  never two alone and never on a date that has one. Dated: each moves back to the earliest
  restating filing (share count's or EPS's) that leaves every share count's number of splits as it
  was. A finding belongs to the splits its window holds when they number its k. StoneX's four
  3-for-2s: 2024-02-06, 2025-05-07, 2026-05-06, 2026-08-05. One split a day: ratios within the
  tolerance of each other dated by one filing, or explaining one finding, are one split, dated by
  the earlier (Vuzix's 1/75 and 1/76 counts of its 2013 1-for-75; HeartSciences' 1/100 and 1/98.04
  of 2024).
  Two splits in one window (since 2026-12-03): a restatement across splits of different ratios
  (Sunshine Biopharma's Q3 2025 count x1/200 across its 1-for-10 of August 2026 and 1-for-20 of
  November 2026; FTFT's x1/40 across a 1-for-10 and a 1-for-4) counts for each of them, not as the
  one ratio its factor reads as (a 1-for-200 beside the 1-for-10 adjusted that quarter
  2,000-fold). Its window's splits make its factor, or the settled ones (splits every share count
  they explain alone agrees with) and one more round ratio (`_round`; past 1-for-100, any ratio
  its four places state across splits surely in the window: Silexion's x1/240 across its 1-for-10,
  a 1-for-24) do; its EPS of the same filing goes with it. Never across a split whose ratio is
  neither round nor stated to four places by a count (Silexion's "1-for-34", 135 over its 3.98
  merger exchange ratio: its x1/135 is no 1-for-34 and a 1-for-4), nor, for a ratio no count reads
  alone, across a split that may predate the window when the count's own split stands without it
  (Bio-Path's x1/20 of 2019: its 1-for-10, dated 2018-05-15, was in February 2018). A factor past
  1-for-100 its window's other splits can't make is no split (Workhorse's x1/250 across its
  1-for-20 and a 1-for-12.5); k splits of one ratio re-read only a restatement a split explained
  alone (FTFT's 1-for-16 and 1-for-64 restatements: its three 1-for-4s). Readings repeat until
  they settle (MAX_ROUNDS; else each restatement is read alone); a restatement whose splits aren't
  all found stays a restatement, and a split left without a period whose share count and EPS both
  moved is none. Splits the findings never show apart still read as one (Nutex's 1-for-15 and
  1-for-10 of 2024 as a 1-for-150).
  Until 2026-12-02 restatements up to 550 days apart were one split (StoneX's four read as one,
  dated 2024-02-06; AMETEK's two as one). Splits closer together than the comparatives' year can
  still merge or date a filing late (HEICO's 5-for-4s): the restatements alone can't tell.
  When it took effect, as far as the findings show (analyst test 4: the notes dated NVIDIA's
  June 2024 split by the restating filing of May 28, 2025): after `effective_after`, the newest
  period restated (every restated period was first reported on the old basis), and by the period of
  report of the FIRST restating filing (`first_restated_accession` / `_filed` / `_form` /
  `_period_end`, from the filing index; the period is None when the index has no report date),
  the first filing on the new basis. The note's `date` is that period (else that filing's date),
  never a later restating filing's; the restating filings stay listed as `filings`.
- A factor of exactly 1,000 or 1,000,000 is the filing's unit changing (NVIDIA's 2011 shares), said
  as `unit_change`.
- A one-quarter spike is `seasonal` when the same quarter peaks in another year too (Deckers'
  December operating cash flow), instead of being called a scale error, and drops to info. A
  quarter a thousandth of its neighbours (191's rule 'scale') is never seasonal.

Statement callouts (F5, `callouts`, on /financials with callouts=true): the same tests placed on
the statement's own cells, so a figure far outside its series is said where it is read. A quarter
is called out when, against the quarters beside it, it is
- an `outlier`: ops.check_financials' (041) outlier test, OUTLIER_FACTOR times the larger of the two
  quarters beside it, which agree (same sign, within NEIGHBOUR_SPREAD of each other); `seasonal`
  when it is the company's habit, by the test above; or, by 191's rule 'scale', a thousandth (or a
  millionth) of the smaller, to within SCALE_TOLERANCE (`factor` under 1, never seasonal);
- a `sign` change: 041's sign_flip test (the quarters beside it share a sign, it has the other), on
  041's cost metrics and operating cash flow, where a change of sign is news. Not on the cash flow
  subtotals or the change in cash, which change sign as a matter of course.
The newest quarter has no quarter after it, so 041 never tests it; here it is tested against the two
quarters before it (`edge`), which is how a step change shows (NVIDIA's dividends: 6,047M after 243M
and 242M). A callout says what the figure is next to, never that it is wrong: every one is as filed.

Ranked, grouped and summarised (F7a, M2: the notes cried wolf; on hermes 2026-11-09 the median
company had 34 findings, the 90th percentile 114, Vertiv 24 segment-sum findings for one revenue
series). No finding is dropped; what changes is how many notes they make and which come first:
- Repeats are one note: findings of one company, kind, metric (and segment axis, rule, unit
  change, possible split, season, a series gap's reason) are one note per series, dated by its
  newest, with `repeats`, the first and last period and up to MAX_PERIODS period ends in
  `detail`, and the newest filings (MAX_FILINGS).
- Each note has a `rank`: `attention`, `note` or `minor`, from a score (`_score`): severity
  (error 2, warning 1, info 0) + materiality (1: a restatement or annual mismatch of
  MATERIAL_CHANGE or more, any 10x spike, an impossible value) + recency (+1 within RECENT_YEARS
  of today, -1 older than OLD_YEARS) + a headline metric (HEADLINE: revenue, earnings, cash flow,
  debt, cash, equity). 4 or more is attention, 3 a note, less minor. Some kinds have a fixed
  place: filings missing from the figures are always attention; a fiscal year change (223) is
  always a note; derived quarters, stock-based compensation benefits (050), unit changes and
  seasonal peaks are minor; segment sums and figures gold left out (mistagged, net debt gap) are
  at most a note.
- Notes come attention first, then note, then minor, each newest first (severity breaks ties); a
  group's rank is its most important member's. Both routes add `summary`: notes per rank and the
  findings behind them, so a page can say "3 need attention" before listing 40 minor ones.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Path, Query

from query_api.authorizer import Readable
from query_api.shapes import filing_url
from query_api.store import Store

CompanyId = Annotated[str, Path(pattern=r"^\d{10}$", description="canonical company_id")]

# Kinds of the notes that don't come from ops.quality_findings.
DERIVED, BEHIND = "derived_quarters", "companyfacts_behind"
FISCAL_YEAR = "fiscal_year_changed"  # migration 223
MEASURING_UNIT = "measuring_unit"  # migration 243
# Restatements of these, moving by reciprocal factors, are a stock split (or reverse split).
SHARE_METRICS = {"weighted_shares_basic", "weighted_shares_diluted", "shares_outstanding"}
EPS_METRICS = {"eps_basic", "eps_diluted"}
SPLIT = "stock_split"
# Split ratios companies use, old shares to new: 3-for-2, 5-for-4, 4-for-3, whole numbers to 100,
# and the round ones above it that reverse splits use, to 1-for-500 (Chesapeake's 1-for-200 of
# April 2020, Avalo's 1-for-240 of December 2023). Not beyond: a change rounded to four places
# reads 1-for-750 and 1-for-800 alike (0.0013), and 1,000 or 1,000,000 is a unit change.
LARGE_RATIOS = (110, 120, 125, 150, 175, 200, 225, 240, 250, 300, 350, 400, 450, 500)
SPLIT_RATIOS: tuple[tuple[float, str], ...] = (
    (1.25, "5-for-4"), (4 / 3, "4-for-3"), (1.5, "3-for-2"),
    *((float(n), f"{n}-for-1") for n in (*range(2, 101), *LARGE_RATIOS)),
)
RATIO_TOLERANCE = 0.015  # a share count restated to within this of a clean ratio
# ops.check_financials rounds a restatement's change to four places: a factor of 0.0029 is anything
# from 1/339 to 1/351, so a factor is also within this of its ratio's (1-for-350's 0.002857)
CHANGE_ROUNDING = 0.5e-4
# EPS is rounded to cents, so its side of the pair is loose: $0.29 / 10 reads $0.03, 3% off.
EPS_TOLERANCE = 0.15
MAX_STEPS = 4  # a restatement's factor can be this many splits of one ratio (StoneX: 1.5 x 1.5)
# two splits in one window: readings settle within this many (FTFT's in 2; on hermes' findings of
# 2026-12-03 none needed more than 3)
MAX_ROUNDS = 4
UNIT_FACTORS = (1e3, 1e6)
PEAK = 3  # another year's quarter this many times its neighbours: the spike is that quarter's habit
SEASON_YEARS = 2
# ops.check_financials' outlier test (migration 041), for the statement callouts: a quarter at least
# OUTLIER_FACTOR times the larger of the quarters beside it, which agree within NEIGHBOUR_SPREAD
OUTLIER_FACTOR = 10
NEIGHBOUR_SPREAD = 2
# 191's outlier rule 'scale': the smaller of the quarters beside it is UNIT_FACTORS times this one,
# to within this share
SCALE_TOLERANCE = 0.1
# 041's sign_flip metrics (costs, where the sign is a convention) and operating cash flow (F5)
SIGN_METRICS = frozenset({
    "cost_of_revenue", "research_and_development", "sga", "interest_expense", "capex",
    "depreciation_amortization", "stock_based_compensation", "dividends_paid", "share_buybacks",
    "operating_cash_flow"})

# detail keys that name a filing, and the role the UI shows for each
# 194's cash pair and 203's EPS pair name the other figure's filing too: a source as well
FILING_KEYS = {"accession_no": "source", "annual_accession": "annual",
               "original_accession": "original", "restated_accession": "restated",
               "total_accession": "total", "cash_accession_no": "source",
               "other_accession_no": "source"}
FILING_LIST_KEYS = {"quarter_accessions": "quarter"}


def note_date(n: dict) -> date | None:
    """When the note happened, for "recent" ordering: a split's first period on the new basis (else
    its first restating filing's date), the restating or missing filing's date, a mistagged fact's
    filing (its period end can be 2033, and would top every list until then), else the period
    end."""
    d = n.get("detail") or {}
    if n.get("kind") == SPLIT:
        when = d.get("first_restated_period_end") or d.get("first_restated_filed")
        if when:
            return _as_date(when)
    for key in ("restated_filed", "missing_filed", "filed"):
        if d.get(key):
            return _as_date(d[key])
    return _as_date(n.get("period_end"))


def accessions_of(n: dict) -> list[tuple[str, str]]:
    """(role, accession_no) of every filing a finding's detail names, in a stable order."""
    d = n.get("detail") or {}
    out = [(role, d[k]) for k, role in FILING_KEYS.items() if isinstance(d.get(k), str)]
    for k, role in FILING_LIST_KEYS.items():
        out += [(role, a) for a in d.get(k) or [] if isinstance(a, str)]
    return out


def _near(factor: float, target: float) -> bool:
    """A restatement's factor is `target` to within RATIO_TOLERANCE, or to the rounding of its
    change (`_exact`, which only a factor under 1/300 needs)."""
    return factor > 0 and (abs(factor - target) <= RATIO_TOLERANCE * target
                           or _exact(factor, target))


def _exact(factor: float, target: float) -> bool:
    """The factor is `target` to the four places its change is rounded to (never under 1/1,000,
    where four places tell nothing)."""
    return target > 1e-3 and abs(factor - target) <= CHANGE_ROUNDING * (1 + 1e-9)


def split_ratio(factor: float, base: float = 1.0) -> tuple[float, str, bool] | None:
    """(ratio, its name, reverse) when a share count's restatement factor is a clean split ratio.
    Of several within the tolerance, the one the factor states to its four places (0.0100 is a
    1-for-100, never the 1-for-99 1.5% from it; FTFT's 0.0156 a 1-for-64), else, the restated
    count being off the ratio, the roundest, then the closest (Knightscope's 0.0198 its 1-for-50,
    not a 1-for-51). After `base`, the factor of splits already known in its window (module
    docstring: two splits in one window)."""
    readings = _readings(factor, base)
    return max(readings, key=readings.__getitem__) if readings else None


def _readings(factor: float, base: float = 1.0) -> "dict[Ratio, tuple[bool, int, float]]":
    """Every split ratio `factor` is within the tolerance of (after `base`), each with its rank
    for `split_ratio`: stated to four places, roundness, closeness."""
    if factor <= 0 or base <= 0:
        return {}
    reverse = factor < base
    found: dict[Ratio, tuple[bool, int, float]] = {}
    for ratio, label in SPLIT_RATIOS:
        target = base / ratio if reverse else base * ratio
        if _near(factor, target):
            if reverse:
                new, old = label.split("-for-")
                label = f"{old}-for-{new}"
            found[(ratio, label, reverse)] = (
                _exact(factor, target), _roundness(ratio), -abs(factor / target - 1))
    return found


def _round(ratio: float) -> bool:
    """A ratio a split's reading may add unseen: a whole number to 12 or a multiple of 5 (1-for-20,
    never the 1-for-19, 1-for-21 or 1-for-41 that any factor past 1-for-33 is within 1.5% of)."""
    return not ratio % 1 and (ratio <= 12 or ratio % 5 == 0)


def _roundness(ratio: float) -> int:
    """How round a ratio is: of 5, 10, 25, 50 and 100, how many divide it (500: all five)."""
    return 0 if ratio % 1 else sum(1 for n in (5, 10, 25, 50, 100) if ratio % n == 0)


def _change(r: dict) -> float | None:
    v = (r.get("detail") or {}).get("change")
    return float(v) if isinstance(v, int | float | str) and v != "" else None


def _eps_matches(change: float, factor: float) -> bool:
    """Whether EPS moved by the reciprocal of the share factor. `change` is (new - old) / |old|, so
    the factor is 1 + change on a profit and 1 - change on a loss; either will do."""
    return any(abs(f - 1 / factor) <= EPS_TOLERANCE / factor for f in (1 + change, 1 - change))


def _unit_change(change: float) -> bool:
    f = abs(1 + change)
    return any(abs(f - u) <= RATIO_TOLERANCE * u or abs(f * u - 1) <= RATIO_TOLERANCE
               for u in UNIT_FACTORS)


def _is_outlier_seasonal(series: list[tuple[date, float]], at: date) -> bool:
    """Whether this metric peaks in the same quarter of other years: within 20 days of a year, two
    or three apart, at least SEASON_YEARS of them have the same sign and PEAK times the quarters
    beside them. A scale error doesn't repeat; one coincidence of a lumpy buyback isn't a season."""
    value = next((v for d, v in series if d == at), None)
    if value is None:
        return False
    years = 0
    for i, (d, v) in enumerate(series):
        apart = abs((d - at).days)
        if d == at or not any(abs(apart - 365.25 * y) <= 20 for y in (1, 2, 3)):
            continue
        beside = [abs(series[j][1]) for j in (i - 1, i + 1) if 0 <= j < len(series)]
        if beside and v * value > 0 and abs(v) >= PEAK * max(beside):
            years += 1
    return years >= SEASON_YEARS


def is_outlier(value: float, a: float, b: float) -> bool:
    """041's outlier test: the quarters beside it agree (same sign, the larger at most
    NEIGHBOUR_SPREAD times the smaller) and it is at least OUTLIER_FACTOR times the larger."""
    if a == 0 or b == 0 or (a > 0) != (b > 0):
        return False
    big, small = max(abs(a), abs(b)), min(abs(a), abs(b))
    return big <= NEIGHBOUR_SPREAD * small and abs(value) >= OUTLIER_FACTOR * big


def is_scale_dip(value: float, a: float, b: float) -> bool:
    """191's outlier rule 'scale': the quarters beside it agree as in is_outlier and the smaller is
    a thousand (or a million) times this one, to within SCALE_TOLERANCE."""
    if value == 0 or a == 0 or b == 0 or (a > 0) != (b > 0):
        return False
    big, small = max(abs(a), abs(b)), min(abs(a), abs(b))
    return big <= NEIGHBOUR_SPREAD * small and any(
        abs(small / abs(value) / u - 1) <= SCALE_TOLERANCE for u in UNIT_FACTORS)


def is_sign_change(value: float, a: float, b: float) -> bool:
    """041's sign_flip test: none is zero, the quarters beside it share a sign, it has the other."""
    return value != 0 and a != 0 and b != 0 and (a > 0) == (b > 0) and (value > 0) != (a > 0)


def callouts(metric: str, series: list[tuple[date, float]]) -> list[dict]:
    """The statement callouts of one metric's quarters, oldest first (module docstring): interior
    quarters against the quarters either side, the newest against the two before it."""
    out: list[dict] = []
    n = len(series)
    for i, (end, value) in enumerate(series):
        if 0 < i < n - 1:
            beside, edge = (series[i - 1], series[i + 1]), False
        elif i == n - 1 and n >= 3:
            beside, edge = (series[i - 2], series[i - 1]), True
        else:
            continue
        a, b = beside[0][1], beside[1][1]
        factor: float | None = None
        if is_outlier(value, a, b):
            kind, factor = "outlier", round(abs(value) / max(abs(a), abs(b)), 1)
        elif is_scale_dip(value, a, b):
            kind, factor = "outlier", float(f"{abs(value) / min(abs(a), abs(b)):.2g}")
        elif metric in SIGN_METRICS and is_sign_change(value, a, b):
            kind = "sign"
        else:
            continue
        out.append({
            "metric": metric, "period_end": end, "kind": kind, "edge": edge,
            "value": value, "factor": factor,
            "beside": [{"period_end": d, "value": v} for d, v in beside],
            "seasonal": factor is not None and factor >= 1 and _is_outlier_seasonal(series, end),
        })
    return out


Ratio = tuple[float, str, bool]  # split_ratio's (ratio, label, reverse)
Counted = list[tuple[dict, set[int]]]  # restatements and how many splits of one ratio each holds


def _split_events(findings: list[dict]) -> list[dict]:
    """Stock splits established by the findings themselves: for one company, restatements whose
    share counts moved by a split ratio (or a power of one, or across splits of two ratios: module
    docstring) and whose EPS moved by its reciprocal in the same period and filing. Each event,
    oldest first: {company_id, ratio, label, reverse, first_filed, first_accession (the restating
    filing that dates it, which need not be one it explains: HEICO's 2018-05-31), findings: every
    finding it explains}."""
    by_company: dict[str, list[dict]] = {}
    for r in findings:
        if r["check_name"] == "restatement" and r["metric"] in SHARE_METRICS | EPS_METRICS \
                and _change(r) is not None:
            by_company.setdefault(r["company_id"], []).append(r)
    events: list[dict] = []
    for company_id, rows in by_company.items():
        shares = [r for r in rows if r["metric"] in SHARE_METRICS]
        lists: dict[Ratio, tuple[Counted, Counted]] = {}
        for key in sorted(_ratios_read(shares)):
            step = _step(key)
            counted: Counted = []
            for r in shares:
                change = _change(r)
                k = _steps(1 + change, step)  # type: ignore[operator]
                # a factor that is itself a split ratio is that split (4 is a 4-for-1, not two
                # 2-for-1s); 1,000 is a unit change, never three 1-for-10s
                if k and (k == 1 or not (split_ratio(1 + change)  # type: ignore[operator]
                                         or _unit_change(change))):  # type: ignore[arg-type]
                    counted.append((r, {k}))
            lists[key] = (counted, [
                (r, ks) for r in rows if r["metric"] in EPS_METRICS
                if (ks := {k for k in range(1, MAX_STEPS + 1)
                           if _eps_matches(_change(r), step ** k)})])  # type: ignore[arg-type]
        found = first = _events(company_id, shares, lists)
        read = {id(r) for e in first for r in e["findings"]}  # restatements a split explains
        # two splits in one window (module docstring): such a restatement counts for each of the
        # splits it holds instead of for the ratio its factor alone would be, until that settles
        eps_rows = [r for r in rows if r["metric"] in EPS_METRICS]
        parts: dict[int, dict[Ratio, int]] = {}
        for _ in range(MAX_ROUNDS):
            again = _two_in_one(shares, eps_rows, found, lists, parts, read)
            if again == parts:
                break
            parts = again
            found = _events(company_id, shares, {
                key: (_moved(lists.get(key, ([], []))[0], shares, parts, key),
                      _moved(lists.get(key, ([], []))[1], eps_rows, parts, key))
                for key in set(lists) | {k for p in parts.values() for k in p}})
        else:
            found, parts = first, {}  # never settles: each restatement is read alone
        # one whose splits aren't all there stays a restatement, in no split; a split left
        # without a period whose shares and EPS both moved is none
        for e in found:
            e["findings"] = [r for r in e["findings"] if id(r) not in parts or all(
                sum(any(x is r for x in f["findings"]) for f in found if _key(f) == key) == n
                for key, n in parts[id(r)].items())]
        events += _one_a_day([e for e in found if _paired(e["findings"])])
    return sorted(events, key=lambda e: e["first_filed"])


def _ratios_read(shares: list[dict]) -> set[Ratio]:
    """The ratios a company's share counts read as: each count's ratio, of those within the
    tolerance of it, the one most of its counts are within the tolerance of, then `split_ratio`'s
    (Oragenics' 2023 1-for-60, its counts at 1/58.14 and 1/59.88: both within 1.5% of a 1-for-59
    only, one split, not a 1-for-58 and a 1-for-60)."""
    each = [_readings(1 + c) for r in shares if (c := _change(r)) is not None]
    return {max(ranks, key=lambda key: (sum(key in other for other in each), ranks[key]))
            for ranks in each if ranks}


def _one_a_day(found: list[dict]) -> list[dict]:
    """One split a day: ratios within the tolerance of each other read from one restating filing
    (Vuzix's 2013 1-for-75, its counts 1/75 and 1/76), or explaining one finding (Kalaris' 1/87.7,
    1/87 and 1/85.5 counts as a 1-for-87 and a 1-for-86), are that one split: the reading that
    explains the most (then the roundest, then the one most counts state to four places), with
    every finding of the others, dated by the earliest."""
    def stating(e: dict) -> int:
        return sum(1 for r in e["findings"] if r["metric"] in SHARE_METRICS
                   and _exact(1 + _change(r), _step(_key(e))))  # type: ignore[operator]

    kept: list[dict] = []
    for e in sorted(found, key=lambda e: (-len(e["findings"]), -_roundness(e["ratio"]),
                                          -stating(e))):
        same = next((k for k in kept if k["reverse"] == e["reverse"]
                     and abs(k["ratio"] / e["ratio"] - 1) <= 2 * RATIO_TOLERANCE
                     and (k["first_filed"] == e["first_filed"] or k["ratio"] != e["ratio"] and any(
                         r is x for r in e["findings"] for x in k["findings"]))), None)
        if same is None:
            kept.append(e)
        else:
            same["findings"] += [r for r in e["findings"]
                                 if all(r is not x for x in same["findings"])]
            if e["first_filed"] < same["first_filed"]:
                same["first_filed"] = e["first_filed"]
                same["first_accession"] = e["first_accession"]
    return [e for e in found if any(e is k for k in kept)]


def _paired(rows: list[dict]) -> bool:
    """Some period's share count and EPS are both among the rows."""
    periods = {r["period_end"] for r in rows if r["metric"] in SHARE_METRICS}
    return any(r["period_end"] in periods for r in rows if r["metric"] in EPS_METRICS)


def _step(key: Ratio) -> float:
    """What one split of this ratio multiplies a share count by."""
    return 1 / key[0] if key[2] else key[0]


def _events(company_id: str, shares: list[dict],
            lists: dict[Ratio, tuple[Counted, Counted]]) -> list[dict]:
    """The company's splits of each ratio from its share count and EPS restatements of it."""
    events: list[dict] = []
    for (ratio, label, reverse), (counted, eps) in sorted(lists.items()):
        # a split moves every share count a filing restates: a period whose basic count moved
        # by the ratio while its diluted count, in the same filing, moved by 2% is no split
        others = {(r["period_end"], r["detail"].get("restated_accession")) for r in shares
                  if all(r is not c for c, _ in counted)}
        for at, dating, explained in _placed(counted, eps):
            # shares and EPS of one period both moved across it (the same filing, or
            # AMETEK's 2010 split: shares restated in the 2011 10-Qs, EPS in the 2012 10-K)
            periods = {r["period_end"] for r in explained if r["metric"] in SHARE_METRICS
                       and (r["period_end"], r["detail"].get("restated_accession"))
                       not in others}
            if any(r["period_end"] in periods for r in explained if r["metric"] in EPS_METRICS):
                events.append({"company_id": company_id, "ratio": ratio, "label": label,
                               "reverse": reverse, "first_filed": at,
                               "first_accession": dating["detail"].get("restated_accession"),
                               "findings": explained})
    return events


def _two_in_one(shares: list[dict], eps: list[dict], found: list[dict],
                lists: dict[Ratio, tuple[Counted, Counted]],
                before: dict[int, dict[Ratio, int]], read: set[int]
                ) -> dict[int, dict[Ratio, int]]:
    """Share restatements whose window holds splits of more than one ratio, or of another ratio
    than their factor alone reads as (module docstring): id → {ratio: how many of its splits}, {}
    for none. Either the splits in its window make its factor (FTFT's 2024 year-end count x1/40
    across its 1-for-10 and a 1-for-4), or the settled ones (`anchors`: splits every share count
    they explain, other than those `before` read across two, agrees with) and one more `_round`
    ratio do (Sunshine Biopharma's Q3 2025 count x1/200 across its 1-for-10 of August 2026: a
    1-for-10 and a 1-for-20, never a 1-for-200). A factor past 1-for-100 is read across the other
    splits in its window when none is settled, and is no split when they can't make it; its one
    more ratio may be any its four places state when every split beside it is surely in the window
    (`earliest`). The splits beside the one more ratio must each be `stated`, and a ratio no count
    reads alone (`seen`) is never added beside a split that may predate the window when the
    count's own split `stands` without it (Silexion; Bio-Path: module docstring). k splits of one
    ratio only for a restatement in `read` (one a split explained alone). The EPS of the period, in
    the same filing, moved by the reciprocal of the whole factor counts the same."""
    def window(r: dict, b: tuple[date, date]) -> list[dict]:
        return [e for e in found if b[0] < e["first_filed"] <= b[1]]

    def agrees(r: dict) -> bool:
        b = _bracket(r)
        return b is not None and _near(1 + _change(r), _product(window(r, b)))  # type: ignore[operator]

    def own(e: dict) -> list[dict]:
        return [r for r in e["findings"] if r["metric"] in SHARE_METRICS and id(r) not in before]

    def earliest(e: dict) -> date:
        """After every window of the restatements it explains: the earliest it can have been."""
        return max((w[0] for r in e["findings"] if (w := _bracket(r))), default=date.min)

    def stands(r: dict, inside: list[dict]) -> bool:
        """r's split read alone also explains a share count whose window holds none of `inside`."""
        return any(any(x is r for x in e["findings"]) and any(
            x is not r and x["metric"] in SHARE_METRICS and (w := _bracket(x)) is not None
            and not any(w[0] < i["first_filed"] <= w[1] for i in inside) for x in e["findings"])
            for e in found if _key(e) in alone[id(r)])

    def stated(e: dict) -> bool:
        """A split's ratio is round or a share count it explains states it to four places."""
        return _round(e["ratio"]) or any(
            x["metric"] in SHARE_METRICS and _exact(1 + _change(x), _step(_key(e)))  # type: ignore[operator]
            for x in e["findings"])

    anchors = [e for e in found if all(agrees(r) for r in own(e))]
    alone = {id(r): {key: k for key, (counted, _) in lists.items()
                     for x, ks in counted if x is r for k in ks} for r in shares}
    seen = {_key(e) for e in found} | {key for a in alone.values() for key, k in a.items()
                                       if k == 1}
    parts: dict[int, dict[Ratio, int]] = {}
    by_filing: dict[tuple, tuple[float, dict[Ratio, int]]] = {}
    for r in shares:
        b, change = _bracket(r), _change(r)
        if b is None or change is None or change <= -1 or _unit_change(change):
            continue
        f = 1 + change
        large = bool(alone[id(r)]) and all(key[0] >= LARGE_RATIOS[0] for key in alone[id(r)])
        inside = window(r, b)
        if not _near(f, _product(inside)):
            inside = [e for e in anchors if e in inside] or (
                [e for e in inside if _key(e) not in alone[id(r)]] if large else [])
        if not inside or any((_step(_key(e)) < 1) != (f < 1) for e in inside):
            continue  # nothing settled in it, or a reverse split and a forward one
        count: dict[Ratio, int] = {}
        for e in inside:
            count[_key(e)] = count.get(_key(e), 0) + 1
        if not _near(f, _product(inside)):
            base = _product(inside)
            more = split_ratio(f, base)
            if more is None or more[2] != (f < 1) or not all(map(stated, inside)) or not (
                    _round(more[0]) or large and _exact(f, base * _step(more))
                    and all(earliest(e) >= b[0] for e in inside)) or (
                    more not in seen and any(earliest(e) < b[0] for e in inside)
                    and stands(r, inside)):
                if large:  # past 1-for-100 and not across the splits beside it: no split
                    parts[id(r)] = {}
                continue
            count[more] = count.get(more, 0) + 1
        if len(count) == 1 and id(r) not in read:
            continue  # k splits of one ratio, a factor that is itself one: as `_steps` reads it
        if count != alone[id(r)]:
            parts[id(r)] = count
            by_filing[(r["period_end"], r["detail"].get("restated_accession"))] = (f, count)
    for r in eps:
        f, count = by_filing.get((r["period_end"], r["detail"].get("restated_accession")),
                                 (0.0, {}))
        if count and _eps_matches(_change(r), f):  # type: ignore[arg-type]
            parts[id(r)] = count
    return parts


def _moved(counted: Counted, rows: list[dict], parts: dict[int, dict], key: Ratio) -> Counted:
    """One ratio's restatements with those of two splits in one window counted by their parts."""
    return ([(r, ks) for r, ks in counted if id(r) not in parts]
            + [(r, {parts[id(r)][key]}) for r in rows if key in parts.get(id(r), {})])


def _key(e: dict) -> Ratio:
    return e["ratio"], e["label"], e["reverse"]


def _product(events: list[dict]) -> float:
    f = 1.0
    for e in events:
        f *= _step(_key(e))
    return f


def _steps(factor: float, step: float) -> int | None:
    """k when `factor` is `step` to the k-th power (1 <= k <= MAX_STEPS), within the tolerance."""
    for k in range(1, MAX_STEPS + 1):
        if _near(factor, step ** k):
            return k
    return None


def _bracket(r: dict) -> tuple[date, date] | None:
    """A restatement's (original filing, restating filing): its splits lie after the one, by the
    other."""
    o = _as_date(r["detail"].get("original_filed"))
    f = _as_date(r["detail"].get("restated_filed"))
    return (o, f) if o and f and o < f else None


def _placed(counted: list[tuple[dict, set[int]]], eps: list[tuple[dict, set[int]]]
            ) -> list[tuple[date, dict, list[dict]]]:
    """Split dates for restatements of one ratio (module docstring). Placed: single-split
    restatements in the order of their restating filing each place a split there unless one
    already lies in their window (the fewest dates); then a restatement of k splits whose window
    lacks one adds it, only beside those already there (one restatement never makes two) and never
    on a date that has one (Profusa's x1/10,000 beside a 1-for-100 dated by the same filing). Dated:
    each moved back to the earliest restating filing, share count's or EPS's, that leaves every
    share count's number of splits as it was (the first filing on the new basis). Each date with
    the restatements it explains: their window holds as many dates as their factor has splits. And
    the restatement whose restating filing dates it (its first filing on the new basis)."""
    brackets = [(r, b, ks) for r, ks in counted if (b := _bracket(r))]
    placed: list[tuple[date, dict]] = []  # (date, the restatement that dates it)

    def inside(b: tuple[date, date], ds: list[date]) -> int:
        return sum(1 for d in ds if b[0] < d <= b[1])

    for r, b, ks in sorted(brackets, key=lambda x: (min(x[2]) > 1, x[1][1])):
        k, n = min(ks), inside(b, [d for d, _ in placed])
        if (k == 1 and n == 0) or (k > 1 and n == k - 1 and all(d != b[1] for d, _ in placed)):
            placed.append((b[1], r))
    placed.sort(key=lambda p: p[0])
    dates = [d for d, _ in placed]
    counts = [inside(b, dates) for _, b, _ in brackets]
    windows = _windows(counted, eps)
    candidates = sorted({b[1] for _, b, _ in windows})
    for i, d in enumerate(dates):
        for c in candidates:
            if c >= d:
                break
            if i and c <= dates[i - 1]:
                continue
            trial = [*dates[:i], c, *dates[i + 1:]]
            if [inside(b, trial) for _, b, _ in brackets] != counts:
                continue
            dating = next((r for r, b, ks in windows if b[1] == c and inside(b, trial) in ks), None)
            if dating is not None:
                dates[i], placed[i] = c, (c, dating)
                break
    return [(d, dating, [r for r, b, ks in windows if b[0] < d <= b[1]
                         and inside(b, dates) in ks]) for d, dating in placed]


def _windows(*lists: list[tuple[dict, set[int]]]) -> list[tuple[dict, tuple[date, date], set[int]]]:
    return [(r, b, ks) for rows in lists for r, ks in rows if (b := _bracket(r))]


def _disagreeing(r: dict, figures: dict[tuple, dict]) -> dict:
    """A tag disagreement's two figures as the filing gives them (migration 075), gold's tag first:
    `figures` [{tag, value, unit}, ...]; `corrected` when silver no longer holds both (the filing
    was restated or reloaded since the check ran). Read now, for this reader; never stored."""
    d = r["detail"] or {}
    held = figures.get((r["company_id"], r["metric"], r["period_end"], d.get("accession_no")), {})
    tags = [t for t in (d.get("tag"), d.get("other_tag")) if isinstance(t, str)]
    if len(tags) < 2 or any(t not in held for t in tags):
        return {"corrected": True}
    return {"figures": [{"tag": t, "value": held[t][0], "unit": held[t][1]} for t in tags]}


def _plain_restatement(r: dict) -> dict:
    """What a restatement that isn't part of an established split can honestly add."""
    change = _change(r)
    if change is None:
        return {}
    if _unit_change(change):
        return {"unit_change": True}
    metric = r["metric"]
    factor = None
    if metric in SHARE_METRICS:
        factor = 1 + change
    elif metric in EPS_METRICS:  # the split that would explain it: EPS x 1/f, profit or loss
        factor = next((1 / f for f in (1 + change, 1 - change)
                       if f > 0 and split_ratio(1 / f)), None)
    s = split_ratio(factor) if factor else None
    return {"may_be_split": s[1]} if s else {}


def shape(findings: list[dict], derived: list[dict], behind: list[dict],
          filings: dict[str, dict],
          series: dict[tuple[str, str], list[tuple[date, float]]] | None = None,
          now: datetime | None = None, figures: dict[tuple, dict] | None = None,
          fiscal_years: list[dict] | None = None,
          measuring_units: list[dict] | None = None) -> list[dict]:
    """One list of notes, most important first (module docstring, M2): findings as checked (a
    stock split's as one note, a series' repeats as one), a derived-quarters note per metric, a
    companyfacts-behind note per company (listing every missing filing), a fiscal-year note
    per change (`fiscal_years`: Store.fiscal_year_changes' rows, 223) and a measuring-unit note
    per company and currency (`measuring_units`: Store.measuring_unit_companies' rows, 243), each
    with its `rank`.
    `series`: (company, metric) → its quarters, oldest first, for the outliers. `figures`: the
    tag_disagreement findings' two figures (Store.disagreeing_figures), read for this reader."""

    def cite(role: str, acc: str) -> dict:
        f = filings.get(acc, {})
        return {"role": role, "accession_no": acc, "form": f.get("form"),
                "filed": f.get("filed"), "filing_url": filing_url(f.get("cik"), acc)}

    notes: list[dict] = []
    events = _split_events(findings)
    in_event = {id(r) for e in events for r in e["findings"]}
    for e in events:
        rows = e["findings"]
        restated = sorted({r["detail"]["restated_accession"] for r in rows
                           if isinstance(r["detail"].get("restated_accession"), str)})
        ends = sorted(r["period_end"] for r in rows if r["period_end"])
        # the first filing on the new basis: the earliest restating one (module docstring)
        first = min(rows, key=lambda r: str(r["detail"].get("restated_filed") or "9999"))
        first_acc = first["detail"].get("restated_accession")
        first_ref = filings.get(first_acc, {}) if isinstance(first_acc, str) else {}
        by = _as_date(first_ref.get("period_end"))
        after = ends[-1] if ends and (by is None or ends[-1] < by) else None
        notes.append({
            "company_id": e["company_id"], "kind": SPLIT, "severity": "info", "metric": None,
            "period_end": ends[-1] if ends else None,
            "detail": {"split": e["label"], "reverse": e["reverse"], "findings": len(rows),
                       "periods": len({r["period_end"] for r in rows}),
                       "metrics": sorted({r["metric"] for r in rows}),
                       "first_period_end": _iso(ends[0]) if ends else None,
                       "last_period_end": _iso(ends[-1]) if ends else None,
                       "restated_filed": max((str(r["detail"].get("restated_filed") or "")
                                              for r in rows), default=None),
                       "effective_after": _iso(after) if after else None,
                       "first_restated_accession": first_acc if isinstance(first_acc, str)
                       else None,
                       "first_restated_filed": first["detail"].get("restated_filed"),
                       "first_restated_form": first_ref.get("form"),
                       "first_restated_period_end": _iso(by) if by else None},
            "checked_at": rows[0].get("checked_at"),
            "filings": sorted((cite("restated", a) for a in restated),
                              key=lambda c: str(c["filed"] or ""), reverse=True),
        })
    for r in findings:
        if id(r) in in_event:
            continue
        n = {"company_id": r["company_id"], "kind": r["check_name"], "severity": r["severity"],
             "metric": r["metric"], "period_end": r["period_end"],
             "detail": dict(r["detail"] or {}),
             "checked_at": r.get("checked_at")}
        if n["kind"] == "restatement":
            n["detail"].update(_plain_restatement(r))
        elif n["kind"] == "tag_disagreement" and figures is not None:
            n["detail"].update(_disagreeing(r, figures))
        elif n["kind"] == "outlier" and n["detail"].get("rule") != "scale" and series \
                and _is_outlier_seasonal(
                series.get((r["company_id"], r["metric"]), []), r["period_end"]):
            n["detail"]["seasonal"] = True
            n["severity"] = "info"
        n["filings"] = [cite(role, a) for role, a in accessions_of(n)]
        notes.append(n)
    for r in derived:
        notes.append({
            "company_id": r["company_id"], "kind": DERIVED, "severity": "info",
            "metric": r["metric"], "period_end": r["latest_period_end"],
            "detail": {"quarters": r["quarters"],
                       "first_period_end": _iso(r["first_period_end"]),
                       "latest_period_end": _iso(r["latest_period_end"]),
                       # gross profit that is revenue less cost, not a year-to-date difference (039)
                       **({"computed": True} if r.get("computed") else {}),
                       # 155: on net sales (Walmart, Costco)
                       **({"net_sales": True} if r.get("on_net_sales") else {})},
            "checked_at": None,
            "filings": [cite("source", r["latest_accession"])],
        })
    by_company: dict[str, list[dict]] = {}
    for r in behind:
        by_company.setdefault(r["company_id"], []).append(r)
    for company_id, rows in by_company.items():
        newest = max(rows, key=lambda r: (r["filing_date"], r["accession_no"]))
        notes.append({
            "company_id": company_id, "kind": BEHIND, "severity": "warning", "metric": None,
            "period_end": None,
            "detail": {"missing_filings": len(rows),
                       "missing_filed": _iso(newest["filing_date"]),
                       "facts_latest_filed": _iso(newest["facts_filed"])},
            "checked_at": None,
            "filings": [{"role": "missing", "accession_no": r["accession_no"],
                         "form": r["form"], "filed": r["filing_date"],
                         "filing_url": filing_url(r["cik"], r["accession_no"])}
                        for r in sorted(rows, key=lambda r: r["filing_date"], reverse=True)],
        })
    notes += [fiscal_year_note(r, filings) for r in fiscal_years or []]
    notes += [measuring_unit_note(r) for r in measuring_units or []]
    today = (now or datetime.now(UTC)).date()
    for n in notes:
        n["date"] = note_date(n)
        n["rank"] = rank(n, today)
    return order(group_repeats(notes))


def fiscal_year_note(r: dict, filings: dict[str, dict]) -> dict:
    """A change of the year end today's fiscal labels misname (gold.fiscal_year_changes, 223), as
    a note: facts only (the old end, its last annual report, the new end's first, the transition
    report, gold's quarters in the old years and the last fiscal Q4 its labels make there). Dated
    by the new end's first report's period, which it cites; the transition report and the old
    end's last report too. Forms and dates are the function's own; the filer CIK (for the link)
    comes from `filings`."""

    def cite(role: str, acc: str, form: Any, filed: Any) -> dict:
        return {"role": role, "accession_no": acc, "form": form, "filed": filed,
                "filing_url": filing_url(filings.get(acc, {}).get("cik"), acc)}

    new_acc, transition = r["new_accession_no"], r.get("transition_accession_no")
    cited = [cite("transition" if new_acc == transition else "new_end", new_acc, r["new_form"],
                  r["new_filing_date"])]
    if transition and transition != new_acc:
        cited.append(cite("transition", transition, r["transition_form"],
                          r["transition_filing_date"]))
    cited.append(cite("old_end", r["old_accession_no"], r["old_form"], r["old_filing_date"]))
    return {
        "company_id": r["company_id"], "kind": FISCAL_YEAR, "severity": "info", "metric": None,
        "period_end": r["new_period_end"],
        "detail": {"old_end": r["old_end"], "new_end": r["new_end"],
                   "current_end": r["current_end"],
                   "old_first_period_end": _iso(r["old_first_period_end"]),
                   "old_period_end": _iso(r["old_period_end"]), "old_form": r["old_form"],
                   "old_reports": r["old_reports"],
                   "new_period_end": _iso(r["new_period_end"]), "new_form": r["new_form"],
                   "transition_period_end": _iso(r.get("transition_period_end")),
                   "transition_form": r.get("transition_form"),
                   "quarters_before": r["quarters_before"],
                   "example_period_end": _iso(r.get("example_period_end")),
                   "example_fiscal_year": r.get("example_fiscal_year")},
        "checked_at": None,
        "filings": cited,
    }


def measuring_unit_note(r: dict) -> dict:
    """A company whose figures are in a currency of gold.measuring_units since its rule applies
    (gold.measuring_unit_companies, 243), as a note: the currency, the day, the rule's basis and
    the first and last period end since. Dated by the last; cites nothing (no one filing says
    it)."""
    return {
        "company_id": r["company_id"], "kind": MEASURING_UNIT, "severity": "info", "metric": None,
        "period_end": r["last_period_end"],
        "detail": {"currency": r["currency"], "applies_from": _iso(r["applies_from"]),
                   "basis": r["basis"], "first_period_end": _iso(r["first_period_end"]),
                   "last_period_end": _iso(r["last_period_end"])},
        "checked_at": None,
        "filings": [],
    }


# --- ranking and grouping (module docstring, M2) ---
RANKS = ("attention", "note", "minor")
HEADLINE = frozenset({
    "revenue", "gross_profit", "operating_income", "net_income", "eps_basic", "eps_diluted",
    "operating_cash_flow", "free_cash_flow", "capex", "cash", "long_term_debt",
    "long_term_debt_current", "net_debt", "total_assets", "total_liabilities",
    "stockholders_equity"})
MATERIAL_CHANGE = 0.05  # a restatement or a year's quarters off by 5% or more
RECENT_YEARS, OLD_YEARS = 2, 5
MAX_PERIODS, MAX_FILINGS = 60, 6
ALWAYS_MINOR = frozenset({DERIVED})
AT_MOST_NOTE = frozenset({"mistagged_fact", "net_debt_gap", "calendar_collision",
                          "overlapping_quarters"})


def _years_ago(d: date | None, today: date) -> float | None:
    return None if d is None else (today - d).days / 365.25


def _score(n: dict, today: date) -> int:
    d = n["detail"]
    score = {"error": 2, "warning": 1}.get(n["severity"], 0)
    change = d.get("change") if n["kind"] == "restatement" else d.get("deviation")
    if n["kind"] in ("outlier", "impossible_value") or (
            isinstance(change, int | float) and abs(change) >= MATERIAL_CHANGE
            and not d.get("unit_change")):
        score += 1
    age = _years_ago(n.get("date"), today)
    if age is not None:
        score += 1 if age <= RECENT_YEARS else -1 if age > OLD_YEARS else 0
    if n["metric"] is None or n["metric"] in HEADLINE:
        score += 1
    return score


def rank(n: dict, today: date) -> str:
    """attention | note | minor for one note (module docstring)."""
    kind, d = n["kind"], n["detail"]
    if kind == BEHIND:
        return "attention"
    if kind in (FISCAL_YEAR, MEASURING_UNIT):
        # every annual column before the change reads otherwise, or every two filings' figures
        # are in two units: no figure is wrong
        return "note"
    if kind in ALWAYS_MINOR or d.get("seasonal") is True or d.get("rule") == "benefit" \
            or d.get("unit_change") is True or isinstance(d.get("measuring_unit"), str):
        return "minor"
    score = _score(n, today)
    r = "attention" if score >= 4 else "note" if score >= 3 else "minor"
    if (kind in AT_MOST_NOTE or kind.startswith("segment_sum_")) and r == "attention":
        return "note"
    return r


def _group_key(n: dict) -> tuple | None:
    if n["kind"] in (BEHIND, SPLIT, DERIVED, FISCAL_YEAR, MEASURING_UNIT):
        return None  # already one note each
    d = n["detail"]
    # 239: a series_gap's reason (release_basis; 240's release_net_income; 243's measuring_unit;
    # 245's sign_slip; 257's equity_basis; 264's recast_nine_months) is worded apart from 196's
    # contiguity gaps; 243: a restatement into a later measuring unit apart from a correction;
    # 245: a sign_slip gap whose figures give both signs ('twinned') apart from one whose filing
    # slipped the tag elsewhere (worded differently)
    return (n["company_id"], n["kind"], n["metric"], d.get("axis"), d.get("rule"),
            d.get("unit_change"), d.get("may_be_split"), d.get("seasonal"), d.get("reason"),
            d.get("measuring_unit"),
            bool(d.get("twinned")) if d.get("reason") == "sign_slip" else None)


def group_repeats(notes: list[dict]) -> list[dict]:
    """Findings of one series as one note (module docstring): the newest note's text and
    detail, plus `repeats`, `first_period_end`, `last_period_end` and `periods` when there are
    several; the group's most important rank and highest severity."""
    groups: dict[tuple, list[dict]] = {}
    out: list[dict] = []
    for n in notes:
        key = _group_key(n)
        if key is None:
            out.append(n)
        else:
            groups.setdefault(key, []).append(n)
    for members in groups.values():
        if len(members) == 1:
            out.append(members[0])
            continue
        members.sort(key=lambda m: (m["date"] or date.min, _SEVERITY.get(m["severity"], 0)),
                     reverse=True)
        head = dict(members[0])
        ends = sorted({m["period_end"] for m in members if m["period_end"]})
        filings: list[dict] = []
        for m in members:
            for f in m["filings"]:
                if all(f["accession_no"] != g["accession_no"] for g in filings):
                    filings.append(f)
        head["detail"] = {**members[0]["detail"], "repeats": len(members),
                          "first_period_end": _iso(ends[0]) if ends else None,
                          "last_period_end": _iso(ends[-1]) if ends else None,
                          "periods": [_iso(e) for e in ends[-MAX_PERIODS:]]}
        head["filings"] = filings[:MAX_FILINGS]
        head["severity"] = max((m["severity"] for m in members),
                               key=lambda v: _SEVERITY.get(v, 0))
        head["rank"] = min((m["rank"] for m in members), key=RANKS.index)
        out.append(head)
    return out


def order(notes: list[dict]) -> list[dict]:
    """Attention, note, minor; each newest first, then by severity."""
    return sorted(notes, key=lambda n: (-RANKS.index(n.get("rank", "note")),
                                        n["date"] or date.min,
                                        _SEVERITY.get(n["severity"], 0)), reverse=True)


def summary(notes: list[dict], findings: int) -> dict:
    """Notes per rank, and the findings and other notes behind them."""
    out: dict[str, int] = {r: 0 for r in RANKS}
    for n in notes:
        out[n.get("rank", "note")] += 1
    return {**out, "findings": findings}


def coverage_notes(rows: list[dict]) -> list[dict]:
    """The company's coverage gaps (migration 076's nightly sweep, `coverage` on the company's
    data notes): what is missing from its figures or documents and why, most telling first. Each
    is {kind, cause, reason, since, detail}; `reason` is fixable (Tributary's gap), not_in_sec_data
    or out_of_scope; detail holds dates, forms, accessions, metric names and counts, never values.
    The web words them (company/coverage.ts); a history cut short by a re-registration comes with
    the re_registration gap itself."""
    order = {k: i for i, k in enumerate(COVERAGE_ORDER)}
    return [{"kind": r["kind"], "cause": r["cause"], "reason": r["reason"],
             "since": _iso(_as_date(r["first_seen"])), "detail": r["detail"] or {}}
            for r in sorted(rows, key=lambda r: (order.get(r["kind"], len(order)), r["kind"]))]


# The order a page lists coverage gaps in: no figures at all first, documents last.
COVERAGE_ORDER = ("no_figures", "re_registration", "history_short", "metric_missing",
                  "figures_behind", "statements_exhibit", "documents_missing")
COMPANY_FINDINGS = 1000  # newest findings per company page (restatements can be many)
MAX_COMPANIES = 50  # as /v1/filing-index: a watchlist; beyond it the URL and the id list get long
SPLIT_ROOM, MIN_RAW_FINDINGS = 10, 200
_SEVERITY = {"error": 2, "warning": 1, "info": 0}
# the filings a fiscal-year note cites (223), looked up for their filer CIKs
FISCAL_YEAR_FILINGS = ("new_accession_no", "transition_accession_no", "old_accession_no")


def add_notes_routes(app: FastAPI, *, store: Store, current_user: Callable[..., str],
                     require: Callable[[str, str, str], None],
                     readable: Callable[[str], Readable]) -> None:
    User = Annotated[str, Depends(current_user)]

    def load(user_id: str, company_ids: list[str] | None, derived: bool,
             limit: int) -> tuple[list[dict], Any, int]:
        raw = store.data_notes(user_id, company_ids, derived, limit)
        # 223: the company's page only, like derived quarters (standing notes, not news)
        fiscal = store.fiscal_year_changes(user_id, company_ids) if derived and company_ids \
            else []
        # 243: the company's page only too
        units = store.measuring_unit_companies(user_id, company_ids) if derived and company_ids \
            else []
        accs = sorted({a for r in raw["findings"]
                       for _, a in accessions_of({"detail": r["detail"]})}
                      | {r["latest_accession"] for r in raw["derived"]}
                      | {r[k] for r in fiscal for k in FISCAL_YEAR_FILINGS if r.get(k)})
        filings = store.filing_refs(user_id, accs) if accs else {}
        spikes = [r for r in raw["findings"] if r["check_name"] == "outlier"]
        series = store.metric_series(user_id, sorted({r["company_id"] for r in spikes}),
                                     sorted({r["metric"] for r in spikes})) if spikes else {}
        # 075: a tag disagreement's two figures, read now as this user (never stored)
        disagree = sorted({r["company_id"] for r in raw["findings"]
                           if r["check_name"] == "tag_disagreement"})
        figures = store.disagreeing_figures(user_id, disagree) if disagree else {}
        return (shape(raw["findings"], raw["derived"], raw["behind"], filings, series,
                      figures=figures, fiscal_years=fiscal, measuring_units=units),
                raw["checked_at"], len(raw["findings"]))

    @app.get("/v1/companies/{company_id}/data-notes", response_model=dict)
    def company_notes(user_id: User, company_id: CompanyId) -> dict:
        """Data-quality and freshness notes for one company: gaps, overlapping quarters,
        restatements, derived quarters, filings the SEC's XBRL API doesn't reflect yet, a change
        of fiscal year end the fiscal labels don't follow. Each names its filings. `coverage`:
        what is missing from its figures or documents and why (no figures, history cut short, a
        metric missing lately, figures behind its latest report, a re-registration not linked,
        documents or statements not stored). Needs the financials tier (the notes are about
        values)."""
        require(user_id, "financials", company_id)
        notes, checked, findings = load(user_id, [company_id], True, COMPANY_FINDINGS)
        return {"company_id": company_id, "as_of": _now(), "checked_at": checked,
                "summary": summary(notes, findings), "notes": notes,
                "coverage": coverage_notes(store.coverage(user_id, company_id))}  # 076

    @app.get("/v1/data-notes", response_model=dict)
    def recent_notes(user_id: User,
                     limit: Annotated[int, Query(ge=1, le=100)] = 20,
                     company_id: Annotated[list[str] | None, Query(
                         description=f"only these companies (at most {MAX_COMPANIES}): a "
                                     "watchlist; default: the companies you can read")] = None,
                     ) -> dict:
        """The newest notes across the companies whose financials the caller can read, or those
        of them named (without the standing derived-quarters and fiscal-year notes)."""
        if company_id is not None and (
                len(company_id) > MAX_COMPANIES
                or any(len(c) != 10 or not c.isdigit() for c in company_id)):
            raise HTTPException(422, f"company_id: at most {MAX_COMPANIES} 10-digit ids")
        access = readable(user_id)
        granted = access.ids("financials")
        if company_id is not None:
            granted = sorted(c for c in set(company_id) if "financials" in access.get(c, set()))
        # several findings can read as one note, so ask for enough to fill the page
        raw_limit = max(limit * SPLIT_ROOM, MIN_RAW_FINDINGS)
        notes, checked, findings = (load(user_id, granted, False, raw_limit) if granted != []
                                    else ([], None, 0))
        # layer 1 on every note, also when no id list went into the query
        notes = [n for n in notes if "financials" in access.get(n["company_id"], set())]
        companies = len(granted) if granted is not None else sum(
            "financials" in tiers for tiers in access.values())
        return {"as_of": _now(), "checked_at": checked, "companies": companies,
                "summary": summary(notes, findings), "notes": notes[:limit]}


def _as_date(v: Any) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        try:
            return date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def _iso(v: Any) -> str | None:
    return v.isoformat() if isinstance(v, date) else v


def _now() -> str:
    return datetime.now(UTC).isoformat()
