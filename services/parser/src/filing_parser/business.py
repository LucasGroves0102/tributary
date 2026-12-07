"""parser-peers: peers by business, from what each company's annual report says it does
(migrations 047, 160).

Spec (the Query API's peer ranking reads what this writes; query_api/peers.py has the rest):

1. Documents. For every company with gold financials, the business section of its latest annual
   report filed in the last MAX_AGE_DAYS that has a usable one: a 10-K's Item 1 (Business) or,
   since business-2, a 20-F's Item 4 (Information on the Company), the first TEXT_CHARS
   characters (the overview, products, markets and competition come first; the long tail is
   regulation and human capital). A 20-F's Item 4 stops at its first regulation heading after
   MIN_CHARS (`business_part`: a Chinese issuer's runs to tens of thousands of characters of PRC
   rules that every such issuer shares; 762 of 1,015 have one). Usable: at least MIN_CHARS long
   (Intel's, GE's and McDonald's Item 1 is a cross-reference, "Item 1. Business: Pages 3-5"; so is
   TotalEnergies' Item 4) and not titled financial statements (a mis-parse: Microchip's held its
   balance sheet). 74 of 4,983 latest 10-Ks failed this on 2026-11-09; 1,015 20-Fs passed on
   2026-11-18. Since business-3, never a company that stopped reporting (`silver.stopped_reporting`,
   migration 260, read once per run: STOPPED_SQL): one with no ticker whose latest Form 15
   (`silver.last_form_15`, 259: a plan's 15-15D beside S-8 POS is not the company) is on or after
   its last periodic report (10-K, 10-Q, 20-F, 40-F, transition reports), or one that filed a
   periodic report but none in 400 days and nothing else in them after its latest Form 15 that
   says it still reports (a notice of late filing, a 6-K, a registration not withdrawn: Endava's
   late 20-F, First Phosphate registering again). It gets no profile and no peer row, mention or
   relation names it (spec 5, 6): an acquired company (Kenvue, Colgate-Palmolive's #1 peer in
   business-2) leaves every list at the next run. Nothing else moves: its text still counts in
   pass 1's document frequencies (spec 3), and its names stay in `Names`, so a name it shares with
   a company still reporting stays as ambiguous as before (the old Six Flags, "Cosmos": a hit is
   dropped, never handed to the other holder). On 2026-12-07 the function named 218 companies
   with financials, 117 of them among the 5,940 profiles; a hit on any of the 218 is dropped, a
   profile or not (28 of the 101 without one are named in other companies' texts).
2. Terms. Lowercased letters-only words of 3+ letters, cut into runs at anything else (digits,
   punctuation, line breaks), each word made a simple singular (`normal`). Stop words (English,
   filing furniture, places: being based in Ohio says nothing about what a company does) end a
   run. A term is a word, or two adjacent words of one run ("data center", "athletic footwear").
3. Weights. Document frequency df over all documents (pass 1). A company's vector keeps terms with
   MIN_DF <= df <= MAX_DF_SHARE of documents: rarer ones are brand names and one-off phrasing that
   can match almost nobody, commoner ones say nothing (Hoberg and Phillips' text-based industries
   drop words in over 25% of 10-Ks too). It also drops its own name's words and tickers, and
   STRUCTURE phrases (share classes, registration rights, SPAC mergers: corporate history, not a
   business). Weight = (1 + ln tf) x ln(N / df); the TOP_TERMS heaviest kept, L2-normalised.
4. Similarity. Cosine of two vectors (a dot product: both have length 1). Each company keeps its
   NEIGHBOURS most similar companies, with the WHY_TERMS shared terms that add the most
   (weight here x weight there), so the API can say what made them similar.
5. Competitors named. Sentences of the text that mention competition (`compet`) are searched for
   other companies' names (`Names`: SEC names and former names, normalised like
   silver.normalize_name, foreign legal forms optional; a one-word name needs 4+ letters and not to
   be an ordinary word, a longer one a word that isn't a stop word; every word but connectors
   written with a capital: "natural gas services" is not Natural Gas Services Group). A sentence
   never ends after an abbreviation ("Express U.S. Domestic", "Inc. (“Lightmatter”)"), and a
   sentence about competition runs on after a ";" on its line ("include: AWS LLC; Arista
   Networks, Inc.; Broadcom Inc.") and past a page break when it stops mid-sentence ("online
   travel / 8 / Table of Contents / services platforms, such as Expedia.com"). So is the list
   such a sentence introduces: a line about competition that ends with ":" ("Our current
   competitors include:"), then each line that is a list item (it opens with a bullet, or the item
   before it ended with ";" or ","; page furniture skipped) until the first that isn't (NVIDIA
   names AMD, Intel and Broadcom only in its bullets). Each hit is stored with the sentence's
   offsets in the document's text (like silver.filing_sections' char_start), to cite.
6. Relations (business-2). A company the text names in any other sentence is a business
   relation: a customer, supplier, partner, distributor or owner (Southwest sells through
   "Expedia, Priceline"; NVIDIA buys wafers from TSMC; Super Micro builds on NVIDIA's platforms).
   Not a relation (`relation`): a deal (acquisition, merger, spin-off, proxy, repurchase: corporate
   history, often between competitors), a career (executive biographies: "held positions at Home
   Depot"), a bare name under RELATION_MIN_WORDS words (a table cell). Stored like a mention, with
   `ownership` when the sentence says one holds a stake in the other: a majority (a share over 50
   percent beside own/hold, majority-owned, majority stock ownership, majority or controlling
   shareholder: Imperial Oil's "Exxon Mobil Corporation owns approximately 69.6 percent"; for
   every company the sentence names) or, since business-3, a stake of STAKE_MIN to 50 percent in
   a sentence that is a relation (`stakes`; never a deal's or a career's: Patria's "10% of our
   existing common shares that were beneficially owned by Blackstone", long sold). Beside
   own/hold, a percent followed within STAKE_REACH characters by "of" or "in" and either the
   text's own company ("of our common stock", "a 32% limited partner interest in us", "of the
   Company's total outstanding common shares": every company the sentence names holds it) or a
   company the text's own company holds ("we", "the Company", "The Company" opening the sentence,
   or its own name before the percent), named by a whole run of capitalised words that ends there
   ("in Bunge Chevron Ag Renewables" names no Bunge stake, "the Yellowstone refined products
   pipeline" no company); what is held is shares, stock, interests, a stake, equity, voting power
   or units, never proceeds, revenue, sales, assets, capacity or a market, nor a part of the
   company ("an interest in our Brazilian rail business"). A stake read at one percent stands
   whatever a later one measures ("holds 20% of our common stock and its purchases represent 12%
   of our total revenue"). Liberty Live's "approximately 30% of the issued and outstanding shares
   of Live Nation". query_api/peers.py decides what a relation does to a ranking.

Everything is replaced in one transaction per run, so readers see the old or the new answer.
Cost, measured on hermes' texts of 2026-12-07 run locally (business-3): 5,940 usable documents
(4,904 10-Ks, 1,036 20-Fs), 117 of them from the 218 companies with financials that stopped
reporting; 137-138 s wall (business-2's code on the same texts 136 s); 5,823 profiles, 349,380
peer rows, 6,109 mentions and 31,701 relations. See services/parser/README.md "Peers by business"
and DESIGN.md (business-3).
"""

from __future__ import annotations

import argparse
import logging
import math
import os
import re
import time
from array import array
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field

ALGORITHM = "business-3"  # bump when the spec above changes; stored with each profile
# business-2: 20-F Item 4, competitor lists, capitalised names, relations (spec 1, 5, 6)
# business-3: no company that stopped reporting (spec 1), minority stakes are ownership (spec 6)
MAX_AGE_DAYS = 1100
MIN_CHARS = 3_000
TEXT_CHARS = 80_000
MIN_DF = 20
MAX_DF_SHARE = 0.25
TOP_TERMS = 400
NEIGHBOURS = 60
WHY_TERMS = 5
PROFILE_TERMS = 15
FETCH_BATCH = 200
LOCK = 2_047_001  # pg_advisory_lock key: one run at a time

log = logging.getLogger("parser_peers")

_ENGLISH = """
a about above after again against all also although am among an and any are as at be because been
before being below between both but by can could did do does doing down during each either else
etc even ever every few for from further had has have having he her here hers herself him himself
his how however i if in into is it its itself just less like may me might more most much must my
myself neither no nor not now of off on once only or other others otherwise our ours ourselves out
over own per rather same shall she should since so some such than that the their theirs them
themselves then there therefore these they this those though through thus to too under until up
upon us very via was we were what whatever when whenever where whereas whether which while who
whom whose why will with within without would yet you your yours yourself yourselves
one two three four five six seven eight nine ten first second third fourth fifth
january february march april june july august september october november december
"""
_FILING = """
item items part form annual report reports company companies corporation inc incorporated corp
llc ltd plc fiscal year years quarter quarters million millions billion billions thousand percent
approximately including include includes included primarily generally certain various related
based new use used using substantially significant significantly respectively refer reference
see note notes herein thereof therein hereof whereby page pages table
"""
_PLACES = """
alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii
idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan
minnesota mississippi missouri montana nebraska nevada hampshire jersey mexico york carolina
dakota ohio oklahoma oregon pennsylvania rhode tennessee texas utah vermont virginia washington
wisconsin wyoming puerto rico guam columbia
america americas american north south east west northern southern eastern western central
midwest midwestern northeast southeast southwest northwest pacific atlantic gulf coast
canada canadian mexican brazil brazilian argentina chile peru colombia europe european
emea apac asia asian africa african australia australian zealand china chinese hong kong taiwan
japan japanese korea korean india indian singapore malaysia thailand vietnam indonesia
philippines israel israeli germany german france french italy italian spain spanish portugal
netherlands dutch belgium switzerland swiss austria sweden norway denmark finland ireland irish
kingdom britain british england london scotland poland russia russian ukraine turkey
saudi arabia emirates uae dubai qatar egypt nigeria
prc beijing shanghai shenzhen hangzhou guangzhou macau tokyo seoul mumbai bangalore delhi paris
toronto calgary alberta ontario quebec cayman bermuda luxembourg cyprus greece greek monaco
chilean peruvian colombian argentine
chicago houston dallas atlanta boston angeles francisco seattle denver miami phoenix detroit
philadelphia pittsburgh minneapolis cleveland charlotte nashville austin diego jose
"""
# Human capital: every 10-K since 2020 describes its people, and those words made "performance
# culture" and "rotational program" the reason Vertiv resembled Johnson Controls.
_PEOPLE = """
culture talent talented workforce diversity diverse inclusion inclusive belonging wellbeing bachelor
rotational internship internships intern mentoring mentorship volunteer volunteering philanthropy
philanthropic scholarship upskilling reskilling headcount
"""
STOP = frozenset((_ENGLISH + _FILING + _PLACES + _PEOPLE).split())

# Corporate structure, not a business: share classes, registration rights, SPAC mergers. A
# company's own history (Vertiv's 2020 merger with a SPAC) otherwise makes it look like every
# other company that went public that way. Terms as `terms` makes them (singular, lowercase).
STRUCTURE = frozenset("""
business combination|blank check|special purpose|purpose acquisition|acquisition corp|trust account
registration right|right agreement|stockholder agreement|shareholder agreement|restated registration
class common|common stock|share class|class share|preferred stock|warrant|public warrant
placement warrant|sponsor|sponsor member|founder share|shelf takedown|underwritten shelf
underwritten offering|rra
merger agreement|merger sub|closing date|lock up|earnout|earn out|pipe investor|pipe investment
""".replace("\n", "|").strip("|").split("|"))

_RUN = re.compile(r"[a-z]+(?:[ \t'\-]+[a-z]+)*")
_WORD = re.compile(r"[a-z]+")


def normal(word: str) -> str | None:
    """A lowercase word as a simple singular ('products' and 'product' count once); None drops
    words under 3 letters."""
    if len(word) < 3:
        return None
    if len(word) > 4:
        if word.endswith("ies"):
            return word[:-3] + "y"
        if word.endswith("sses"):
            return word[:-2]
        if word.endswith("s") and not word.endswith(("ss", "us", "is", "ous")):
            return word[:-1]
    return word


# spec 1: a line that heads a 20-F's regulation part ("Regulations", "PRC Regulations",
# "Government Regulation"): short, about regulation, not a sentence
_REGULATION_HEADING = re.compile(r"^[^\n]{0,40}\bregulat[^\n]{0,48}$", re.I | re.M)


def business_part(text: str, section_key: str) -> str:
    """The text a profile reads (spec 1): a 20-F's Item 4 up to its first regulation heading after
    MIN_CHARS (a Chinese issuer's runs to tens of thousands of characters of PRC rules that every
    such issuer shares, so they read alike whatever they do); a 10-K's Item 1 whole."""
    if section_key != "4":
        return text
    for m in _REGULATION_HEADING.finditer(text, MIN_CHARS):
        if not m.group().rstrip().endswith((".", ":", ";", ",")):
            return text[:m.start()]
    return text


def terms(text: str) -> Counter:
    """Term counts of a text: words and two-word phrases (spec 2)."""
    out: Counter = Counter()
    for run in _RUN.findall(text.lower()):
        prev = None
        for raw in _WORD.findall(run):
            w = normal(raw)
            if w is None or w in STOP:
                prev = None
                continue
            out[w] += 1
            if prev is not None:
                out[f"{prev} {w}"] += 1
            prev = w
    return out


def own_words(names: Iterable[str], tickers: Iterable[str]) -> frozenset[str]:
    """A company's own name words and tickers, as terms make them: never evidence of a peer."""
    words = {normal(w) for n in names for w in _WORD.findall(n.lower())}
    words |= {t.lower() for t in tickers}
    return frozenset(w for w in words if w and w not in STOP)


@dataclass
class Vocabulary:
    """Pass 1: document frequencies. `keep` (after `close`) maps a usable term to its id."""
    docs: int = 0
    df: Counter = field(default_factory=Counter)
    keep: dict[str, int] = field(default_factory=dict)
    idf: array = field(default_factory=lambda: array("d"))
    names: list[str] = field(default_factory=list)
    common: frozenset[str] = frozenset()  # single words in over COMMON_SHARE of documents

    def add(self, counts: Counter) -> None:
        self.docs += 1
        self.df.update(counts.keys())

    def close(self) -> None:
        top = MAX_DF_SHARE * self.docs
        for t, n in self.df.items():
            if MIN_DF <= n <= top and t not in STRUCTURE:
                self.keep[t] = len(self.names)
                self.names.append(t)
                self.idf.append(math.log(self.docs / n))
        self.common = frozenset(t for t, n in self.df.items()
                                if n > COMMON_SHARE * self.docs and " " not in t)
        self.df = Counter()  # pass 1's memory, released


def vector(counts: Counter, vocab: Vocabulary, own: frozenset[str],
           top: int = TOP_TERMS) -> dict[int, float]:
    """Spec 3: term id -> weight, the `top` heaviest, length 1."""
    w: dict[int, float] = {}
    for t, n in counts.items():
        i = vocab.keep.get(t)
        if i is None or any(p in own for p in t.split(" ")):
            continue
        w[i] = (1 + math.log(n)) * vocab.idf[i]
    best = sorted(w.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
    norm = math.sqrt(sum(x * x for _, x in best)) or 1.0
    return {i: x / norm for i, x in best}


@dataclass(frozen=True)
class Neighbour:
    company_id: str
    similarity: float
    terms: tuple[str, ...]


def neighbours(vectors: dict[str, dict[int, float]], vocab: Vocabulary,
               keep: int = NEIGHBOURS, why: int = WHY_TERMS) -> dict[str, list[Neighbour]]:
    """Spec 4 through an inverted index: each company's `keep` most similar others, best first
    (ties by company id), each with the `why` shared terms that add the most."""
    ids = sorted(vectors)
    index = {c: k for k, c in enumerate(ids)}
    posting_docs: dict[int, array] = {}
    posting_w: dict[int, array] = {}
    for c in ids:
        for t, x in vectors[c].items():
            posting_docs.setdefault(t, array("i")).append(index[c])
            posting_w.setdefault(t, array("d")).append(x)
    out: dict[str, list[Neighbour]] = {}
    acc = [0.0] * len(ids)
    for c in ids:
        me = index[c]
        touched: set[int] = set()
        for t, x in vectors[c].items():
            for d, y in zip(posting_docs[t], posting_w[t], strict=True):
                if d != me:
                    acc[d] += x * y
                    touched.add(d)
        best = sorted(touched, key=lambda d: (-acc[d], ids[d]))[:keep]
        mine = vectors[c]
        rows = []
        for d in best:
            theirs = vectors[ids[d]]
            shared = sorted(((mine[t] * theirs[t], t) for t in mine if t in theirs),
                            key=lambda p: (-p[0], p[1]))
            rows.append(Neighbour(ids[d], round(acc[d], 6),
                                  tuple(_distinct([vocab.names[t] for _, t in shared], why))))
        for d in touched:
            acc[d] = 0.0
        out[c] = rows
    return out


def _distinct(names: Sequence[str], n: int) -> list[str]:
    """The first n terms, skipping a word already inside a chosen phrase and a phrase made of
    chosen words ("cooled" after "liquid cooled"), so the reasons don't repeat themselves."""
    picked: list[str] = []
    for t in names:
        parts = set(t.split(" "))
        if any(t == p or (" " not in t and t in p.split(" ")) or
               (" " in t and parts <= set(" ".join(picked).split(" "))) for p in picked):
            continue
        picked.append(t)
        if len(picked) == n:
            break
    return picked


def profile_terms(vec: dict[int, float], vocab: Vocabulary, n: int = PROFILE_TERMS) -> list[str]:
    ranked = [vocab.names[t] for t, _ in sorted(vec.items(), key=lambda kv: (-kv[1], kv[0]))]
    return _distinct(ranked, n)


# Competitors named -------------------------------------------------------------------------

_SUFFIX = re.compile(r"\b(INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LLC|LP|"
                     r"HOLDINGS|THE)\b")
# words a company's name may drop when others write it ("Johnson Controls", not "Johnson
# Controls International")
_OPTIONAL = ("INTERNATIONAL", "GROUP", "HOLDING", "GLOBAL", "WORLDWIDE", "ENTERPRISES", "USA",
             "US", "NV", "SA", "AG", "SE",
             # foreign legal forms: "Coca-Cola FEMSA" for COCA COLA FEMSA SAB DE CV (business-2)
             "SAB", "DE", "CV", "SPA", "ASA", "AB", "OYJ", "BV", "PTY", "KGAA", "SAA")
# a sentence ends at . ! ? or ; followed by space and a capital or an opening bracket/quote, and
# at every line break; "e.g., Delta Electronics, Inc., Stulz GmbH" stays one sentence, and so does
# "Inc. (“Lightmatter”), MACOM" and "Express U.S. Domestic" (_ABBREVIATION, business-2)
_SENTENCE_END = re.compile(r"(?<=[.!?;])[ \t]+(?=[A-Z\"(“])|\n")
_ABBREVIATION = re.compile(r"(?:\b[A-Z]|\bInc|\bCorp|\bCo|\bCos|\bLtd|\bNo|\bSt|\bMr|\bMs|\bDr|"
                           r"\bJr|\bSr|\bvs|\be\.g|\bi\.e)\.$")
_COMPETE = re.compile(r"compet", re.I)
COMMON_SHARE = 0.02  # a one-word name that is a word in over 2% of documents is an ordinary word
# Ordinary words that are also one-word company names, whatever their share
ORDINARY = frozenset("""
target gap visa square block ball crown match meta snap lumen focus vision insight motion progress
unity origin harmony genesis summit pinnacle premier pioneer frontier liberty heritage prime core
key fidelity principal charter evergreen catalyst
""".split())


def sentences(text: str) -> Iterator[tuple[int, int]]:
    """(start, end) of each sentence of a text, by _SENTENCE_END (never after an abbreviation)."""
    start = 0
    for m in _SENTENCE_END.finditer(text):
        if m.group() != "\n" and _ABBREVIATION.search(text, max(start, m.start() - 6),
                                                       m.start()):
            continue
        if m.start() > start:
            yield start, m.start()
        start = m.end()
    if start < len(text):
        yield start, len(text)


# a list item opens with a bullet (html_to_text keeps the glyph: "•suppliers of ..."); a bare
# glyph on its own line bullets the next one
_BULLET = re.compile(r"[•●◦▪■□‣⁃∙○◆◇➢➤►▸✓\-–—*]")
# an item that ends like this continues an unbulleted list ("AMD;", "Intel; and")
_ITEM_GOES_ON = re.compile(r"[;,]\s*(?:and|or)?$")


# a line that is only page furniture between a sentence and its continuation ("8", "Table of
# Contents"): a sentence about competition runs on past it
_PAGE_BREAK = re.compile(r"(?:\d{1,3}|[ivxlc]{1,6}|table of contents)", re.I)
_SENTENCE_DONE = re.compile(r"[.!?:;\"”)]\s*$")


def contexts(text: str) -> Iterator[tuple[int, int, bool]]:
    """(start, end, about competition) of each sentence (spec 5): a sentence that mentions
    competition, the sentences it runs on into (after a ";" on its line, or past a page break
    when it stops mid-sentence), and any sentence of a line in the list such a line introduces."""
    listing = more = carry = False
    for line in re.finditer(r"[^\n]+", text):
        s = line.group().strip()
        if (carry or listing) and _PAGE_BREAK.fullmatch(s):
            continue  # page furniture inside a sentence or a list: the next line goes on with it
        spans = list(sentences(line.group()))
        if listing and (_BULLET.match(s) or more):
            for a, z in spans:
                yield line.start() + a, line.start() + z, True
            more = bool(_BULLET.fullmatch(s) or _ITEM_GOES_ON.search(s))
            carry = False
            continue
        for a, z in spans:
            sentence = line.group()[a:z]
            compete = bool(_COMPETE.search(sentence)) or carry
            yield line.start() + a, line.start() + z, compete
            # a ";" ends a sentence but not a list ("include: AWS LLC; Arista Networks, Inc.; ...")
            carry = compete and sentence.rstrip().endswith(";")
        carry = carry or bool(spans) and compete and not _SENTENCE_DONE.search(s)
        # a line about competition ending in ":" introduces a list; its first line counts
        listing = more = bool(_COMPETE.search(s)) and s.endswith(":")


def normalize_name(name: str) -> str:
    """silver.normalize_name (migration 002), in Python: "Eaton Corporation plc" -> "EATON"."""
    s = name.upper().replace("&", " AND ")
    s = re.sub(r"/[A-Z]{2,3}/?$", "", s)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = _SUFFIX.sub(" ", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"( AND)+\s*$", "", s)
    return s.strip()


# words of a name written lowercase in running text ("Bank of America")
_CONNECTORS = frozenset("AND OF THE FOR DE DEL DU LA LE Y A AN IN ON AT TO".split())


def _capitalised(key: str, sentence: str) -> bool:
    """Every word of a name (but connectors and numbers) is written with a capital in the
    sentence: "Eaton", "EATON", "ExxonMobil", "Natural Gas Services"; never "natural gas
    services" or "target"."""
    return all(re.search(rf"(?<![A-Za-z0-9]){w[0]}(?i:{re.escape(w[1:])})(?![A-Za-z0-9])",
                         sentence)
               for w in key.split(" ") if w not in _CONNECTORS and w[0].isalpha())


class Names:
    """Company names to look for in a sentence. `common`: lowercase words too ordinary to be a
    name on their own (a single-word name counts only if it isn't one and is 4+ letters); every
    name must be written capitalised (`_capitalised`: "Eaton" yes, "Target" never)."""

    MAX_WORDS = 6

    def __init__(self, names: Iterable[tuple[str, str]], common: frozenset[str]):
        seen: dict[str, set[str]] = {}
        for company_id, name in names:
            full = normalize_name(name)
            if not full:
                continue
            forms = {full}
            words = full.split(" ")
            while len(words) > 1 and words[-1] in _OPTIONAL:
                words = words[:-1]
                forms.add(" ".join(words))
            for f in forms:
                seen.setdefault(f, set()).add(company_id)
        self.by_name: dict[str, str] = {}
        for f, owners in seen.items():
            if len(owners) != 1:
                continue  # two companies answer to it: ambiguous
            words = f.split(" ")
            if len(words) == 1 and (len(f) < 4 or f.isdigit() or f.lower() in STOP
                                    or f.lower() in common or normal(f.lower()) in common):
                continue
            if all(w.lower() in STOP or w in _CONNECTORS for w in words):
                continue  # "North America", "First Of"... (a place word alone: written so)
            self.by_name[f] = next(iter(owners))
        # first word -> the most words a name starting with it has (only those tokens are tried)
        self.longest: dict[str, int] = {}
        for f in self.by_name:
            w = f.split(" ")
            self.longest[w[0]] = max(self.longest.get(w[0], 0), len(w))

    def find(self, sentence: str) -> set[str]:
        """Company ids named in a sentence (whole words, written capitalised)."""
        tokens = normalize_name(sentence).split(" ")
        found: set[str] = set()
        for i, first in enumerate(tokens):
            most = self.longest.get(first)
            if most is None:
                continue
            for n in range(min(most, self.MAX_WORDS, len(tokens) - i), 0, -1):
                key = " ".join(tokens[i:i + n])
                hit = self.by_name.get(key)
                if hit is None:
                    continue
                if not _capitalised(key, sentence):
                    continue
                found.add(hit)
                break
        return found


@dataclass(frozen=True)
class Mention:
    company_id: str
    named_id: str
    char_start: int
    char_end: int


@dataclass(frozen=True)
class Relation:
    company_id: str
    named_id: str
    char_start: int
    char_end: int
    ownership: bool


# spec 6: one holds a majority of the other
_HOLDS = re.compile(r"\b(?:owns?|owned|ownership|holds?|held)\b", re.I)
_SHARE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)", re.I)
_MAJORITY = re.compile(r"\bmajority[- ]owned\b|\bmajority (?:stock |share |equity )?ownership\b|"
                       r"\b(?:majority|controlling) (?:share|stock)holder\b", re.I)
# not a relation: a deal (an acquisition, merger, spin-off: corporate history, often between
# competitors), a career (executive biographies: "held positions at Home Depot"), or a bare name
# (a table cell or a list item out of its context)
_DEAL = re.compile(r"\b(?:acquir\w*|acquisitions?|merg(?:e|ed|er|ers|ing)|divest\w*|spin-?offs?|"
                   r"spun[- ]off|split-?off|termination fee|tender offer|proxy|investee|"
                   r"repurchase\w*|(?:stock|share)holders?)\b", re.I)
_CAREER = re.compile(r"\b(?:President|Officer|Director|Chairman|Chairwoman|Treasurer|Controller|"
                     r"Counsel|Secretary|served|joined|career|positions?)\b")
RELATION_MIN_WORDS = 8


def ownership(sentence: str) -> bool:
    """The sentence says one company holds a majority of another (spec 6)."""
    if _MAJORITY.search(sentence):
        return True
    return bool(_HOLDS.search(sentence)) and any(
        50 < float(m.group(1)) <= 100 for m in _SHARE.finditer(sentence))


def relation(sentence: str) -> bool | None:
    """Spec 6: None when a sentence naming another company outside competition is no evidence of
    a business relation (a deal, a career, a bare name), else whether it says one holds a majority
    of the other."""
    owns = ownership(sentence)
    if owns:
        return True
    if (len(sentence.split()) < RELATION_MIN_WORDS or _DEAL.search(sentence)
            or _CAREER.search(sentence)):
        return None
    return False


# spec 6 (business-3): a stake of STAKE_MIN to 50 percent of a company's shares or interests
STAKE_MIN = 10
STAKE_REACH = 80  # characters from the percent to "of"/"in" and the company
_PERCENT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)", re.I)
_STAKE_WORD = re.compile(r"\b(?:interests?|stakes?|shares|stock|equity|voting (?:power|rights)|"
                         r"share capital|units)\b(?! (?:offering|options?|price|exchange|market))",
                         re.I)
# what a percent of something else measures ("50.0% of the net proceeds of our initial stock
# offering", "a 20% share of the market"); "owned by a subsidiary of Cummins" names the holder
_NOT_STAKE = re.compile(r"\b(?:proceeds|revenues?|sales|income|earnings|assets|production|"
                        r"capacity|market|deposits|loans|portfolio|by)\b", re.I)
# "of"/"in", then the text's own company or a run of capitalised words (connectors inside)
_STAKE_OF = re.compile(r"\b(?:of|in)[ \t]+(?:(?P<us>our\b|us\b|the [Cc]ompany\b)|(?:the[ \t]+)?"
                       r"(?P<name>[A-Z][\w.&\-]*(?:[ \t]+(?:[A-Z][\w.&\-]*|of|and|&|de))*))")
_POSSESSIVE = re.compile(r"^[’'](?:s\b)?")
# a name run ends the noun phrase: a word after it is punctuation or one of these ("Live Nation as
# of", "Orbit in October"), never "the Yellowstone refined products pipeline"
_AFTER_NAME = frozenset("""
a an and as at by during for from had has in is its of on or since that the their through to until
was were which while with
""".split())
# a part of the company, not the company ("an interest in our Medical-Surgical segment")
_PART = re.compile(r"\b(?:subsidiar\w*|segments?|business\w*|operations?|divisions?|units?|"
                   r"ventures?|projects?|funds?|partnerships?|propert\w*)\b", re.I)
# words a share class adds after a name ("Live Nation Common Stock")
_CLASS = re.compile(r"(?: (?:COMMON|ORDINARY|PREFERRED|CLASS|SERIES|STOCK|SHARES?|UNITS|"
                    r"[A-C]))+$")
# the text's own company holding: "we", "the Company" (or its own name) before the percent, at a
# sentence's start too ("The Company owns approximately 20% of ...")
_WE = re.compile(r"\b(?:[Ww]e|[Tt]he Company|[Tt]he Corporation)\b")


def stakes(sentence: str, names: Names, company_id: str) -> tuple[bool, set[str]]:
    """Spec 6 (business-3): (a stake of STAKE_MIN to 50 percent is in the text's own company,
    the other companies the text's own company holds such a stake in). The stake's object follows
    the percent within STAKE_REACH characters, after "of" or "in", with nothing but shares between
    (never proceeds, revenue, a market..., nor "by": the holder): "our" or "the Company's" with
    shares, stock, interests... in the five words after it, or before it when what follows is
    lower-case and no part of the company ("of the outstanding shares of our common"); "us" or "the
    Company" with one between the percent and it; or a company whose name is a whole run of
    capitalised words ending there ("in Bunge Chevron Ag Renewables LLC" names no Bunge stake),
    with one between or just after its possessive ("Calyxt's common stock"), held by the text's
    own company ("we", "the Company", "the Corporation", capitalised or not, or its own name
    before the percent: a fund's 10% of a company is no stake between two companies). A stake in
    the text's own company, once read, stands at the percents after it."""
    own, objects = False, set()
    if not _HOLDS.search(sentence):
        return own, objects
    percents = list(_PERCENT.finditer(sentence))
    for i, m in enumerate(percents):
        if not STAKE_MIN <= float(m.group(1)) <= 50:
            continue
        end = percents[i + 1].start() if i + 1 < len(percents) else len(sentence)
        tail = sentence[m.end():min(end, m.end() + STAKE_REACH)]
        for o in _STAKE_OF.finditer(tail):
            before, after = tail[:o.start()], sentence[m.end() + o.end():m.end() + o.end() + 40]
            if _NOT_STAKE.search(before):
                break
            us = o.group("us")
            if us:
                if us == "our" or _POSSESSIVE.match(after):
                    # "of our common stock", "shares of our common"; never "an interest in our
                    # Brazilian rail business" or "in our subsidiary"
                    words = after.split()[:5]
                    held = bool(_STAKE_WORD.search(" ".join(words)) or (
                        _STAKE_WORD.search(before) and words and words[0][:1].islower()
                        and not _PART.search(" ".join(words))))
                else:
                    held = bool(_STAKE_WORD.search(before))  # "an interest in us"
                # a stake read at an earlier percent stands ("holds 20% of our common stock and
                # its purchases represent 12% of our total revenue")
                own = own or held
                break
            key = _CLASS.sub("", normalize_name(o.group("name")))
            named_id = names.by_name.get(key)
            nxt = re.match(r"[ \t]+([a-z]\w*)", after)
            if named_id is None or nxt and nxt.group(1) not in _AFTER_NAME:
                break
            stake = (_STAKE_WORD.search(before)
                     or _POSSESSIVE.match(after) and _STAKE_WORD.search(
                         " ".join(after.split()[:4])))
            if not stake:
                break
            if named_id == company_id:
                own = True
            elif _WE.search(sentence, 0, m.start()) or company_id in names.find(
                    sentence[:m.start()]):
                objects.add(named_id)
            break
    return own, objects


def mentions(company_id: str, text: str, names: Names, own: Iterable[str] = (),
             base: int = 0) -> list[Mention]:
    """Spec 5: other companies named about competition, with the sentence's offsets (+ base:
    where the text starts in the document)."""
    return named(company_id, text, names, own, base)[0]


def named(company_id: str, text: str, names: Names, own: Iterable[str] = (),
          base: int = 0) -> tuple[list[Mention], list[Relation]]:
    """Spec 5 and 6: every other company the text names, as a competitor (a sentence about
    competition) or a relation (any other sentence), with the sentence's offsets."""
    skip = set(own) | {company_id}
    found: list[Mention] = []
    related: list[Relation] = []
    for start, end, compete in contexts(text):
        s = text[start:end]
        hits = sorted(names.find(s) - skip)
        if not hits:
            continue
        if compete:
            found.extend(Mention(company_id, n, base + start, base + end) for n in hits)
            continue
        owns = relation(s)
        if owns is None:
            continue
        # business-3: a minority stake is ownership too (never inside a deal or a career: Patria
        # "acquired ... 10% of our existing common shares that were beneficially owned by
        # Blackstone", long sold)
        held, objects = (True, set()) if owns else stakes(s, names, company_id)
        related.extend(Relation(company_id, n, base + start, base + end, held or n in objects)
                       for n in hits)
    return found, related


# The job -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Doc:
    company_id: str
    accession_no: str
    filed: object
    parser: str
    parsed_at: object
    section_key: str = "1"  # a 10-K's Item 1, a 20-F's Item 4


# spec 1: the business section of each annual report form
SECTIONS = {"10-K": "1", "20-F": "4"}
_SECTION = "CASE d.form WHEN '10-K' THEN '1' ELSE '4' END"
DOCS_SQL = f"""
WITH latest AS (
  SELECT DISTINCT ON (k.company_id) k.company_id, d.accession_no, d.filed,
         {_SECTION} AS section_key
  FROM bronze.filing_documents d
  JOIN silver.company_ciks k ON k.cik = d.cik
  WHERE d.form IN ('10-K', '20-F') AND d.filed > current_date - {MAX_AGE_DAYS}
    AND EXISTS (SELECT 1 FROM silver.filing_sections s
                WHERE s.accession_no = d.accession_no AND s.section_key = {_SECTION}
                  AND s.char_end - s.char_start >= {MIN_CHARS}
                  AND s.title !~* 'financial statements')
    AND EXISTS (SELECT 1 FROM gold.financials_coverage v WHERE v.company_id = k.company_id)
  ORDER BY k.company_id, d.filed DESC, d.accession_no DESC
)
SELECT l.company_id, l.accession_no, l.filed, s.parser, s.parsed_at, l.section_key
FROM latest l
CROSS JOIN LATERAL (
  SELECT parser, parsed_at FROM silver.filing_sections s
  WHERE s.accession_no = l.accession_no AND s.section_key = l.section_key
    AND s.char_end - s.char_start >= {MIN_CHARS} AND s.title !~* 'financial statements'
  ORDER BY parser = 'rust' DESC, parsed_at DESC LIMIT 1) s
ORDER BY l.company_id
"""

NAMES_SQL = """
SELECT a.company_id, a.alias FROM silver.company_aliases a
WHERE a.alias_type = 'name'
  AND EXISTS (SELECT 1 FROM gold.financials_coverage v WHERE v.company_id = a.company_id)
UNION
SELECT c.company_id, c.name FROM silver.companies c
WHERE EXISTS (SELECT 1 FROM gold.financials_coverage v WHERE v.company_id = c.company_id)
"""

TICKERS_SQL = """
SELECT company_id, alias FROM silver.company_aliases WHERE alias_type = 'ticker'
"""

# spec 1 (business-3): companies that stopped reporting, by the database's one rule (migration 260)
STOPPED_SQL = """
SELECT s.company_id
FROM silver.stopped_reporting(ARRAY(SELECT v.company_id FROM gold.financials_coverage v)) s
"""


def texts(conn, docs: Sequence[Doc],
          batch: int = FETCH_BATCH) -> Iterator[tuple[Doc, str, int]]:
    """Each document's business section (first TEXT_CHARS characters) and where the section
    starts in the document's text, fetched by primary key in batches."""
    for i in range(0, len(docs), batch):
        part = docs[i:i + batch]
        rows = conn.execute(
            "SELECT accession_no, parser, char_start, left(text, %s) FROM silver.filing_sections"
            " WHERE (accession_no, parser, section_key) IN"
            "       (SELECT * FROM unnest(%s::text[], %s::text[], %s::text[]))",
            (TEXT_CHARS, [d.accession_no for d in part], [d.parser for d in part],
             [d.section_key for d in part])).fetchall()
        by_key = {(a, p): (t, base) for a, p, base, t in rows}
        for d in part:
            found = by_key.get((d.accession_no, d.parser))
            if found is not None:
                yield d, found[0], found[1]


@dataclass
class Result:
    docs: list[Doc]
    vectors: dict[str, dict[int, float]]
    vocab: Vocabulary
    similar: dict[str, list[Neighbour]]
    found: list[Mention]
    related: list[Relation] = field(default_factory=list)


@dataclass
class Inputs:
    docs: list[Doc]
    names: list[tuple[str, str]]          # (company_id, a name it has had)
    tickers: dict[str, list[str]]
    stopped: frozenset[str] = frozenset()  # spec 1: pass 1 only, never named


def compute(read: Callable[[Sequence[Doc]], Iterable[tuple]], inputs: Inputs) -> Result:
    """Two passes over the documents (spec 1-5); nothing written. `read` yields (doc, text) or
    (doc, text, where the section starts in the document's text: mentions are stored as document
    offsets, like a section's own char_start, so the reader opens at them)."""
    vocab = Vocabulary()
    t0 = time.monotonic()
    for d, text, *_ in read(inputs.docs):
        vocab.add(terms(business_part(text, d.section_key)))
    vocab.close()
    log.info("pass 1: %d documents, %d usable terms, %.0f s", vocab.docs, len(vocab.names),
             time.monotonic() - t0)
    names = Names(inputs.names, vocab.common | ORDINARY)
    stopped = inputs.stopped
    by_company: dict[str, list[str]] = {}
    for c, n in inputs.names:
        by_company.setdefault(c, []).append(n)
    vectors: dict[str, dict[int, float]] = {}
    found: list[Mention] = []
    related: list[Relation] = []
    kept: list[Doc] = []
    for d, text, *base in read([d for d in inputs.docs if d.company_id not in stopped]):
        text = business_part(text, d.section_key)
        own = own_words(by_company.get(d.company_id, []), inputs.tickers.get(d.company_id, []))
        vectors[d.company_id] = vector(terms(text), vocab, own)
        competitors, relations = named(d.company_id, text, names, base=base[0] if base else 0)
        found.extend(m for m in competitors if m.named_id not in stopped)
        related.extend(r for r in relations if r.named_id not in stopped)
        kept.append(d)
    log.info("pass 2: %d vectors, %d competitor mentions, %d relations, %.0f s", len(vectors),
             len(found), len(related), time.monotonic() - t0)
    similar = neighbours(vectors, vocab)
    log.info("similarities: %.0f s", time.monotonic() - t0)
    return Result(kept, vectors, vocab, similar, found, related)


def write(conn, result: Result) -> dict[str, int]:
    """Replace the four tables in one transaction (readers see old or new, never a mix)."""
    with conn.transaction():
        conn.execute("SET LOCAL lock_timeout = '30s'")
        conn.execute("DELETE FROM gold.business_peers")
        conn.execute("DELETE FROM gold.business_mentions")
        conn.execute("DELETE FROM gold.business_relations")
        conn.execute("DELETE FROM gold.business_profiles")
        with conn.cursor().copy(
                "COPY gold.business_profiles (company_id, accession_no, section_key, filed, parser,"
                " parsed_at, terms, algorithm) FROM STDIN") as cp:
            for d in result.docs:
                cp.write_row((d.company_id, d.accession_no, d.section_key, d.filed, d.parser,
                              d.parsed_at,
                              profile_terms(result.vectors[d.company_id], result.vocab),
                              ALGORITHM))
        peers = 0
        with conn.cursor().copy(
                "COPY gold.business_peers (company_id, peer_id, similarity, terms)"
                " FROM STDIN") as cp:
            for c, rows in result.similar.items():
                for r in rows:
                    cp.write_row((c, r.company_id, r.similarity, list(r.terms)))
                    peers += 1
        by_doc = {d.company_id: d for d in result.docs}
        with conn.cursor().copy(
                "COPY gold.business_mentions (company_id, named_id, accession_no, section_key,"
                " char_start, char_end) FROM STDIN") as cp:
            for m in result.found:
                d = by_doc[m.company_id]
                cp.write_row((m.company_id, m.named_id, d.accession_no, d.section_key,
                              m.char_start, m.char_end))
        with conn.cursor().copy(
                "COPY gold.business_relations (company_id, named_id, accession_no, section_key,"
                " char_start, char_end, ownership) FROM STDIN") as cp:
            for r in result.related:
                d = by_doc[r.company_id]
                cp.write_row((r.company_id, r.named_id, d.accession_no, d.section_key,
                              r.char_start, r.char_end, r.ownership))
    return {"profiles": len(result.docs), "peers": peers, "mentions": len(result.found),
            "relations": len(result.related)}


def load_inputs(conn) -> Inputs:
    """The documents, names and tickers a run reads, and the companies that stopped reporting
    (spec 1: their documents count in pass 1 only, a hit on their names is dropped)."""
    stopped = frozenset(r[0] for r in conn.execute(STOPPED_SQL).fetchall())
    docs = [Doc(*r) for r in conn.execute(DOCS_SQL).fetchall()]
    tickers: dict[str, list[str]] = {}
    for c, t in conn.execute(TICKERS_SQL).fetchall():
        tickers.setdefault(c, []).append(t)
    log.info("%d companies stopped reporting: %d documents get no profile", len(stopped),
             sum(d.company_id in stopped for d in docs))
    return Inputs(docs, [(c, n) for c, n in conn.execute(NAMES_SQL).fetchall()], tickers,
                  stopped)


def run(conn) -> dict[str, int]:
    with conn.transaction():
        locked = conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()
    if not (locked and locked[0]):
        log.warning("another parser-peers run holds the lock; exiting")
        return {}
    try:
        with conn.transaction():
            inputs = load_inputs(conn)
        log.info("%d documents, %d names", len(inputs.docs), len(inputs.names))
        with conn.transaction():
            result = compute(lambda docs: texts(conn, docs), inputs)
        return write(conn, result)
    finally:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))


def main() -> None:
    import psycopg

    from tributary_telemetry.logs import configure_logging

    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    configure_logging()
    t0 = time.monotonic()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        counts = run(conn)
    log.info("done in %.0f s: %s", time.monotonic() - t0, counts)


if __name__ == "__main__":
    main()
