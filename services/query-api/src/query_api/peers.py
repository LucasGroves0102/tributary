"""Peers by business: how /v1/companies/{id}/peers ranks candidates (the spec; README "Peers").

Candidates come from what parser-peers stores (services/parser filing_parser/business.py,
migrations 047 and 160), read under RLS (`filings` on both companies, since they derive from the
filings' text). A profile reads an annual report's business section: a 10-K's Item 1 (Business) or,
since business-2, a 20-F's Item 4 (Information on the Company), so foreign filers (TSMC, Trip.com)
are peers too.

* `similarity`: cosine similarity of the two companies' business-section term vectors, 0 to 1,
  with the shared terms that add the most (`terms`);
* `named_by_target`: the company's own business section names this candidate in a sentence about
  competition (or the list such a sentence introduces); `names_target`: the candidate's names the
  company.

Score = similarity x division x size + NAMED (named by the target) + NAMES (names the target).
NAMED was 0.05 until business-2: 0.08 puts a named competitor the text can't compare (Intel, whose
Item 1 is a cross-reference) beside the similar ones (measured below, Relations).

Relations (business-2, Morgan 11-14): a company either text names outside competition is a
customer, supplier, partner, distributor or owner, not a peer (Super Micro builds on NVIDIA's
platforms, Southwest sells through "Expedia, Priceline", Coca-Cola's bottlers, Boeing's suppliers;
business.py spec 6 says which sentences count). `not_a_peer` drops it unless either names the
other as a competitor or they share a 4-digit SIC (TSMC and Micron supply NVIDIA and are
semiconductor companies too), and always when the sentence says one holds a majority of the other
(Imperial Oil, 69.6% Exxon's) or, since business-3, a stake of 10 to 50 percent (Liberty Live's
30% of Live Nation, its #1 by text at 0.782: a holding, not a business like it), or when the two
business sections are nearly one text (similarity
at least SAME_TEXT): a parent and its operating partnership file the same business section, so
Restaurant Brands International's top peer was its own limited partnership (0.995, then Yum at
0.225) and Empire State Realty Trust's its OP (0.993). On hermes (2026-12-03) every other related
pair outside commodity pools and blank checks is under 0.94. The size fallback drops an owner
too. Measured on hermes' texts
of 2026-11-18 run locally, 45 targets: the rule drops 17 top-10 candidates, each a relation the
filings state (above, plus Monster, Titan for Deere, Hexcel and RTX for Boeing, Micron and
GlobalFoundries for Qualcomm); against hand-written competitor sets for 18 of them (README
"Peers") the top 10 holds 106 of 180 (82 before business-2).

* division (SIC as a weak signal): the SEC's SIC division (manufacturing, retail, finance,
  services...) is the one level of SIC that separates a maker from its customers reliably (Vertiv's
  data-center customers say "colocation" and "rack" too). Same 4-digit SIC x1.15, same 2-digit
  group x1.10, same division x1.0, another division x0.80, either without a SIC x0.90.
* size: 1 / (1 + 0.3 x |log10(revenue ratio)|) on TTM revenue as the screener reads it (a value
  only when current or behind, never n/m or old), floored at $10M; a 10x gap costs 23%, 100x 38%.
  Only when the caller can read both companies' financials (an unreadable candidate's revenue
  must not move its rank: that would be an oracle). A readable candidate with no current revenue
  counts as the floor: mostly pre-revenue companies, which a $300B company's peers shouldn't open
  on (NVIDIA's had two in its top 10) and a small company's barely notice. A candidate whose
  revenue is in another currency (056) has an unknown size, not a small one: x1, as when the
  target's own revenue isn't in dollars (057; Tributary converts no currency), and so does one
  whose revenue reads not meaningful (083: a trading venue's gross sales of the assets it trades).
  Since business-2 such a size (or an unreadable candidate's) is read from the SEC filer
  categories, public float bands in dollars whatever a company reports in (`unknown_size`): the
  same category as the target's x SIZE_UNKNOWN (0.83, the median size factor of the top 10s whose
  size counts, 45 targets), each category apart as a 10x gap (x0.77, x0.63). At x1 every 20-F
  filer reporting in its own currency outranked same-sized dollar peers (Tuniu and Yatra, both
  non-accelerated, topped Booking's list). x1 still when the target's own size is unknown.

Size floor (Riley, test 6, #27): a candidate whose size counts needs TTM revenue of at least
SIZE_MIN_SHARE (2%) of the target's, the readable candidate with no current revenue counting as the
$10M floor; under it, it is no peer, whatever its text (NVIDIA's list had GSI Technology, $25M,
and Ambarella, $418M, beside a $303B company). Never applied when either size is unknown or
unreadable (the same oracle rule). Measured on hermes' stored profiles (2026-11-17, 38 targets from
$4M to $736B of revenue): the top 10 changes at 13 of them, all over $40B of revenue (JPMorgan,
Exxon and five others over $40B keep theirs); NVIDIA loses GSI Technology and Ambarella and gains
CoreWeave and Microsoft; Apple, UnitedHealth and Tesla keep 10, 13 and 13 candidates of about 60
(still a page of 10); the 18 under $40B keep their top 10, and a target under $500M every
candidate (2% of it is under the $10M floor).

Size fallback (the owner, 2026-11-17, Riley 28: Citigroup missing from JPMorgan's peers): after the
business-matched peers, up to SIZE_PEER_MAX large companies the text can't compare join the list:
the same 4-digit SIC, no business profile (no usable Item 1, a 20-F filer, or a 10-K whose filings
the caller can't read), TTM revenue read as the screener reads it and at least SIZE_PEER_SHARE
(25%) of the target's and SIZE_PEER_MIN ($5B), closest in size first, never one already
listed, nor one that stopped reporting (silver.stopped_reporting, migration 260: Kenvue, acquired
with its last revenue still current, lost its profile in business-3 and would join Colgate's).
Only for a target of at least $5B whose revenue the caller reads (a small company's peers are its
text's). Measured on the same 38 targets: ten get one or more (JPMorgan and Bank
of America Citigroup; Exxon BP, Phillips 66, Valero, Equinor; NextEra five utilities; AMD Intel
and STMicro; Lilly AstraZeneca; Coca-Cola Diageo; Duke Con Edison; American Tower and Prologis
Equinix and Weyerhaeuser); NVIDIA and every target under $5B none. Goldman Sachs files under
6211, not JPMorgan's 6021, and has a profile: it isn't one (14th by business).

No text on file for the company (no 10-K Item 1 or 20-F Item 4 in the last three years, or the
caller can't read its filings): SIC and size, as before F4 (`basis` "sic"). Blank-check shells
(SIC 6770) are never suggested for an operating company, nor a company that stopped reporting
(gold.peer_candidates, 260). The answer says what made each one
similar (`why`), in words the web app shows as they are.

Why SIC and size (`basis_reason`, `fallback_reason`), from the company's latest annual report (10-K
or 20-F) stored in the last TEXT_MAX_AGE_DAYS and its business section as parsed (parser-peers' own
test, business.py's spec):
* `filings_access`: the caller's plan doesn't include this company's filings text;
* `no_annual_report`: no 10-K or 20-F stored from the last three years (a 40-F filer, or none yet);
* `no_business_section`: the report is stored but has no business section, or one titled as
  financial statements (a mis-parse): Citigroup's 10-K follows its annual report's own layout,
  with the form's items only in a cross-reference index, so the parser finds no Item heading;
* `cross_reference`: the section is shorter than TEXT_MIN_CHARS: a pointer to pages elsewhere in
  the report ("Item 1. Business: Pages 3-5": Intel, General Electric, McDonald's; TotalEnergies'
  Item 4), not text to compare;
* `not_profiled`: a usable section the weekly parser-peers job hasn't read yet;
* `stopped_reporting`: a usable section, but the company stopped reporting (business-3 profiles
  none: silver.stopped_reporting, 260), so it is compared with no company still reporting;
* `no_close_peers`: a profile, but no stored neighbour or named competitor is a company here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal

NAMED = 0.08  # 0.05 before business-2 (README "Peers": measured on 45 targets)
SAME_TEXT = 0.98  # a related pair's business sections this alike are one business (Relations)
NAMES = 0.03
SIZE_SLOPE = 0.3
SIZE_FLOOR = Decimal(10_000_000)
# a candidate whose size doesn't count, beside a target whose does (module docstring)
SIZE_UNKNOWN = 0.83
FILER_RANK = {"non_accelerated": 0, "accelerated": 1, "large_accelerated": 2}
SIZE_MIN_SHARE = Decimal("0.02")  # a peer's revenue against the target's (docstring, Size floor)
# the size fallback (docstring)
SIZE_PEER_SHARE = Decimal("0.25")
SIZE_PEER_MIN = Decimal(5_000_000_000)
SIZE_PEER_MAX = 5
DIVISION = {4: 1.15, 3: 1.10, 2: 1.10, 1: 1.0, 0: 0.80}
NO_SIC = 0.90
SHELL = "6770"
# parser-peers' document rule (services/parser filing_parser/business.py MAX_AGE_DAYS, MIN_CHARS,
# SECTIONS; test_peers keeps them equal)
TEXT_MAX_AGE_DAYS = 1100
TEXT_MIN_CHARS = 3_000
FALLBACK_REASONS = ("filings_access", "no_annual_report", "no_business_section",
                    "cross_reference", "not_profiled", "stopped_reporting", "no_close_peers")
# what `method` says after "By SIC and size: " for each reason
FALLBACK_METHOD = {
    "filings_access": "business descriptions are part of filings text, which your plan doesn't "
                      "include for this company.",
    "no_annual_report": "this company has no 10-K or 20-F on file from the last three years, so "
                        "there is no Business section to compare.",
    "no_business_section": "this company's latest annual report has no Business section (a 10-K's "
                           "Item 1, a 20-F's Item 4) to compare: the report follows its own "
                           "layout, with the form's items only in a cross-reference index.",
    "cross_reference": "this company's latest annual report gives its Business section as a "
                       "cross-reference to pages elsewhere in the report, so there is no business "
                       "text to compare.",
    "not_profiled": "this company's latest Business section hasn't been read for peers yet "
                    "(new annual reports are read weekly).",
    "stopped_reporting": "this company has stopped reporting (no 10-K, 10-Q, 20-F or 40-F in "
                         "over a year, nor a notice that one is late, a 6-K or a new "
                         "registration; or a Form 15 after its last one), so its Business "
                         "section isn't compared with companies that still report.",
    "no_close_peers": "no other company's Business section reads close to this one's, and none "
                      "is named as a competitor.",
}


def division(sic: str | None) -> str | None:
    """The SEC's SIC division letter (A agriculture ... I services, J public administration)."""
    if not sic or not sic[:2].isdigit():
        return None
    n = int(sic[:2])
    for letter, last in (("A", 9), ("B", 14), ("C", 17), ("D", 39), ("E", 49), ("F", 51),
                         ("G", 59), ("H", 67), ("I", 89), ("J", 99)):
        if n <= last:
            return letter
    return None


def sic_match(a: str | None, b: str | None) -> int | None:
    """4 same SIC, 2 same 2-digit group, 1 same division, 0 another division, None unknown."""
    if not a or not b or a == "0000" or b == "0000":
        return None
    if a == b:
        return 4
    if a[:3] == b[:3]:
        return 3
    if a[:2] == b[:2]:
        return 2
    return 1 if division(a) == division(b) else 0


def unknown_size(target_filer: str | None, filer: str | None) -> float:
    """The size factor of a candidate whose revenue doesn't count (module docstring): by the gap
    between the two SEC filer categories (public float bands, in dollars whatever currency a
    company reports in) as if each step were 10x; SIZE_UNKNOWN in the same one or unknown."""
    a, b = FILER_RANK.get(target_filer or ""), FILER_RANK.get(filer or "")
    if a is None or b is None or a == b:
        return SIZE_UNKNOWN
    return 1 / (1 + SIZE_SLOPE * abs(a - b))


def size_factor(target: Decimal | None, peer: Decimal | None, readable: bool,
                unknown: float = SIZE_UNKNOWN) -> float:
    """1 when the target's own size is unknown (every candidate alike); `unknown` (unknown_size)
    when only the candidate's is (module docstring)."""
    if target is None:
        return 1.0
    if not readable:
        return unknown
    ratio = max(peer or SIZE_FLOOR, SIZE_FLOOR) / max(target, SIZE_FLOOR)
    return 1 / (1 + SIZE_SLOPE * abs(math.log10(ratio)))


def too_small(target: Decimal | None, peer: Decimal | None, sized: bool) -> bool:
    """Under the size floor (module docstring): only when the caller reads both sizes."""
    if target is None or not sized:
        return False
    return max(peer or SIZE_FLOOR, SIZE_FLOOR) < SIZE_MIN_SHARE * target


def size_peer_floor(target: Decimal | None) -> Decimal | None:
    """The least revenue a size-fallback peer needs (module docstring), None: no fallback (the
    target's own revenue unknown, unreadable or under SIZE_PEER_MIN)."""
    if target is None or target < SIZE_PEER_MIN:
        return None
    return max(target * SIZE_PEER_SHARE, SIZE_PEER_MIN)


@dataclass
class Candidate:
    company_id: str
    sic: str | None
    similarity: float = 0.0
    terms: list[str] = field(default_factory=list)
    named_by_target: bool = False
    names_target: bool = False
    revenue: Decimal | None = None
    readable: bool = False  # the caller reads its financials (its revenue may count)
    # its revenue is in another currency (057) or not meaningful (083): its size is unknown, not
    # the $10M floor
    size_unknown: bool = False
    # either text names the other outside competition (a customer, supplier, partner: business.py
    # spec 6), and whether that sentence says one holds a majority of the other (business-3: or a
    # stake of 10 to 50 percent)
    related: bool = False
    owned: bool = False
    filer_category: str | None = None  # the SEC's (gold.filer_category): public metadata
    score: float = 0.0


def rank(target_sic: str | None, target_revenue: Decimal | None,
         candidates: list[Candidate], target_filer: str | None = None) -> list[Candidate]:
    """Scored, best first (ties by company id). Shells are dropped for a company that isn't one,
    and candidates under the size floor or that are business relations (not_a_peer)."""
    out = []
    for c in candidates:
        if c.sic == SHELL and target_sic != SHELL:
            continue
        sized = c.readable and not c.size_unknown
        if too_small(target_revenue, c.revenue, sized):
            continue
        match = sic_match(target_sic, c.sic)
        if not_a_peer(c, match):
            continue
        div = NO_SIC if match is None else DIVISION[match]
        size = size_factor(target_revenue, c.revenue, sized,
                           unknown_size(target_filer, c.filer_category))
        c.score = (c.similarity * div * size
                   + (NAMED if c.named_by_target else 0.0) + (NAMES if c.names_target else 0.0))
        out.append(c)
    return sorted(out, key=lambda c: (-c.score, c.company_id))


def not_a_peer(c: Candidate, match: int | None) -> bool:
    """A business relation, not a competitor (module docstring, Relations): one holds a majority
    of the other or a stake in it, or the two business sections are nearly one text, or one names
    the other outside competition while neither names the other as a competitor and they don't
    share a 4-digit SIC."""
    if c.owned or (c.related and c.similarity >= SAME_TEXT):
        return True
    return c.related and not (c.named_by_target or c.names_target) and match != 4


def fallback_reason(profile: bool, can_read_filings: bool, text: dict | None,
                    stopped: bool = False) -> str:
    """Why peers are by SIC and size (module docstring). `profile`: the company has a stored
    business profile; `text`: its latest stored 10-K in the window and Item 1's length and title
    (Store.business_text; None or empty: no 10-K stored); `stopped`: it stopped reporting
    (Store.stopped_reporting, asked only when the text is usable)."""
    if profile:
        return "no_close_peers"
    if not can_read_filings:
        return "filings_access"
    if not text:
        return "no_annual_report"
    chars, title = text.get("chars"), text.get("title") or ""
    if chars is None or "financial statements" in title.lower():
        return "no_business_section"
    if chars < TEXT_MIN_CHARS:
        return "cross_reference"
    return "stopped_reporting" if stopped else "not_profiled"
