"""Peers by business (filing_parser/business.py): terms, weights, neighbours and competitor names,
on the openings of real 10-K Item 1 sections (fixtures/business, hermes 2026-11-09)."""

import json
from pathlib import Path

import pytest

from filing_parser import business as b

FIX = Path(__file__).parent / "fixtures" / "business"
INDEX = json.loads((FIX / "index.json").read_text())


def text(key: str) -> str:
    return (FIX / f"{key}.txt").read_text()


def test_terms_are_words_and_two_word_phrases_within_a_run():
    c = b.terms("Our data centers use liquid cooling. Products, power distribution; the UPS 3000")
    assert c["data center"] == 1 and c["liquid cooling"] == 1 and c["power distribution"] == 1
    assert c["product"] == 1 and c["center"] == 1 and c["ups"] == 1
    assert "cooling product" not in c          # a full stop ends a run
    assert "our" not in c and "the" not in c   # stop words
    assert "distribution ups" not in c         # nor does a stop word (the)


def test_normal_makes_simple_singulars():
    assert [b.normal(w) for w in ("products", "batteries", "classes", "business", "status",
                                  "gas", "is")] == ["product", "battery", "class", "business",
                                                    "status", "gas", None]


def test_places_and_people_words_are_not_business():
    c = b.terms("Ohio bank serving Texas customers with a performance culture and diversity")
    assert "ohio" not in c and "texas" not in c and "culture" not in c and "diversity" not in c
    assert "ohio bank" not in c and "performance culture" not in c


def test_own_name_and_tickers_never_count():
    own = b.own_words(["Vertiv Holdings Co", "GS Acquisition Holdings Corp II"], ["VRT"])
    assert {"vertiv", "vrt", "acquisition"} <= own


@pytest.fixture
def small(monkeypatch):
    """Thresholds for a ten-document corpus (in it, a name in two documents is 25% of them)."""
    monkeypatch.setattr(b, "MIN_DF", 2)
    monkeypatch.setattr(b, "MAX_DF_SHARE", 0.6)
    monkeypatch.setattr(b, "COMMON_SHARE", 0.9)


def corpus(keys=("vrt", "etn", "nvt", "deck", "crox", "nke", "jpm", "bac")):
    docs = [b.Doc(INDEX[k]["company_id"], INDEX[k]["accession_no"], INDEX[k]["filed"], "rust", None)
            for k in keys]
    texts = {INDEX[k]["company_id"]: text(k) for k in keys}
    names = [(v["company_id"], v["name"]) for v in INDEX.values()]
    tickers = {v["company_id"]: v["tickers"] for v in INDEX.values()}
    return docs, texts, b.Inputs(docs, names, tickers)


def run(keys=None):
    docs, texts, inputs = corpus(*(keys,) if keys else ())
    return b.compute(lambda ds: ((d, texts[d.company_id]) for d in ds), inputs)


def ids(key):
    return INDEX[key]["company_id"]


def test_vectors_have_length_one_and_drop_structure_phrases(small):
    r = run()
    for v in r.vectors.values():
        assert abs(sum(x * x for x in v.values()) - 1) < 1e-9
    vrt = {r.vocab.names[t] for t in r.vectors[ids("vrt")]}
    assert not vrt & b.STRUCTURE
    assert "vertiv" not in vrt


def test_neighbours_follow_the_business_not_the_sic_code(small):
    r = run()
    first = {k: [n.company_id for n in r.similar[ids(k)][:2]] for k in ("vrt", "deck", "jpm")}
    assert set(first["vrt"]) <= {ids("etn"), ids("nvt")}
    assert ids("crox") in first["deck"] and ids("nke") in first["deck"] + [
        n.company_id for n in r.similar[ids("deck")][:3]]
    assert first["jpm"][0] == ids("bac")
    jpm_bac = r.similar[ids("jpm")][0]
    assert 0 < jpm_bac.similarity <= 1 and jpm_bac.terms
    # symmetric: the cosine is the same both ways
    back = next(n for n in r.similar[ids("bac")] if n.company_id == ids("jpm"))
    assert abs(back.similarity - jpm_bac.similarity) < 1e-6


def test_why_terms_do_not_repeat_themselves():
    assert b._distinct(["liquid cooled", "cooled", "rack", "liquid", "rack power"], 4) == [
        "liquid cooled", "rack", "rack power"]


def test_sentences_keep_lists_of_company_names_together():
    s = ("We compete with niche players (e.g., Delta Electronics, Inc., Stulz GmbH, and Socomec "
         "Holding SA). Eaton is large.\nNext line")
    parts = [s[a:z] for a, z in b.sentences(s)]
    assert parts[0].startswith("We compete") and parts[0].endswith("SA).")
    assert parts[1] == "Eaton is large." and parts[2] == "Next line"


def test_competitors_named_in_item_1_are_found_with_their_sentence(small):
    r = run()
    named = {(m.company_id, m.named_id) for m in r.found}
    assert (ids("vrt"), ids("etn")) in named  # "Eaton Corporation Plc"
    m = next(m for m in r.found if (m.company_id, m.named_id) == (ids("vrt"), ids("etn")))
    sentence = text("vrt")[m.char_start:m.char_end]
    assert "competitors" in sentence and "Eaton" in sentence
    assert all(m.company_id != m.named_id for m in r.found)


def test_names_need_capitals_and_must_not_be_ordinary_words():
    names = b.Names([("1", "Eaton Corp plc"), ("2", "Target Corp"), ("3", "Johnson Controls "
                     "International plc"), ("4", "Apple Inc."), ("5", "Apple Hospitality REIT")],
                    common=frozenset({"target"}))
    assert names.find("We compete with Eaton and Johnson Controls.") == {"1", "3"}
    assert names.find("we compete on eaton road") == set()     # one word, not capitalised
    assert names.find("Our Target market competes") == set()    # an ordinary word
    assert "APPLE" in names.by_name                              # unique once suffixes go...
    assert names.find("Competitors include Apple Hospitality REIT") == {"5"}


def test_normalize_name_matches_silver():
    assert b.normalize_name("Eaton Corporation plc") == "EATON"
    assert b.normalize_name("PROCTER & GAMBLE Co") == "PROCTER AND GAMBLE"
    assert b.normalize_name("COSTCO WHOLESALE CORP /NEW") == "COSTCO WHOLESALE"


# business-2 (Morgan 11-14): competitor lists, capitalised names, relations, 20-F Item 4, on real
# excerpts (fixtures/business/relations.json, hermes 2026-11-18)

REL = json.loads((FIX / "relations.json").read_text())
NAMES = b.Names([
    ("nvda", "NVIDIA CORP"), ("amd", "ADVANCED MICRO DEVICES INC"), ("intc", "INTEL CORP"),
    ("avgo", "Broadcom Inc."), ("qcom", "QUALCOMM INC/DE"), ("anet", "Arista Networks, Inc."),
    ("csco", "CISCO SYSTEMS, INC."), ("hpe", "Hewlett Packard Enterprise Co"),
    ("mrvl", "Marvell Technology, Inc."), ("tsm", "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD"),
    ("xom", "EXXON MOBIL CORP"), ("xom", "ExxonMobil Holdings Corp"),
    ("bkng", "Booking Holdings Inc."), ("bkng", "Priceline Group Inc."),
    ("expe", "Expedia Group, Inc."), ("ups", "UNITED PARCEL SERVICE INC"),
    ("hd", "HOME DEPOT, INC."), ("ngs", "NATURAL GAS SERVICES GROUP INC"),
    ("kof", "COCA COLA FEMSA SAB DE CV"), ("hlt", "Hilton Worldwide Holdings Inc.")],
    common=frozenset({"booking"}))


def found(key, company_id="self"):
    competitors, relations = b.named(company_id, REL[key]["text"], NAMES)
    return ({m.named_id for m in competitors},
            {(r.named_id, r.ownership) for r in relations})


def test_a_competitor_list_counts_every_item():
    """NVIDIA names its competitors only in bullets under "Our current competitors include:"."""
    competitors, relations = found("nvda", "nvda")
    assert {"amd", "intc", "avgo", "qcom", "anet", "csco", "hpe", "mrvl"} <= competitors
    assert relations == set()
    # the bullets end at the next heading: "Patents and Proprietary Rights" is no competitor
    text = REL["nvda"]["text"]
    assert [c for a, z, c in b.contexts(text)
            if text[a:z] == "Patents and Proprietary Rights"] == [False]


def test_a_semicolon_list_a_page_break_and_an_abbreviation_stay_one_sentence():
    assert found("csco")[0] == {"avgo", "anet"}          # "include: ...; Broadcom Inc.; ..."
    assert found("fdx")[0] == {"ups"}                     # "Express U.S. Domestic include ... UPS"
    competitors, relations = found("mar")                 # "compete for guests with online travel"
    assert {"expe", "bkng", "hlt"} <= competitors        # past "8 / Table of Contents"
    assert relations == set()


def test_names_written_elsewhere_are_relations():
    """A supplier, a distribution partner, an owner: named, but not about competition."""
    assert found("nvda_suppliers") == (set(), {("tsm", False)})
    assert found("luv") == (set(), {("expe", False), ("bkng", False)})  # "Expedia, Priceline"
    assert found("imo") == (set(), {("xom", True)})        # 69.6 percent of the shares
    assert found("smci") == (set(), {("nvda", False)})


def test_careers_deals_and_lowercase_phrases_are_not_relations():
    assert found("bio") == (set(), set())                  # "held positions at Home Depot"
    assert b.relation("We completed the acquisition of Expedia's former unit from them.") is None
    assert b.relation("Expedia.") is None                 # a bare name: a table cell
    assert b.ownership("Exxon Mobil Corporation owns approximately 69.6 percent of the shares.")
    assert not b.ownership("We own 19.3 percent of Monster Beverage Corporation's shares.")
    assert NAMES.find("we provide natural gas services to producers") == set()
    assert NAMES.find("Natural Gas Services Group rents compressors") == {"ngs"}
    assert NAMES.find("•Coca-Cola FEMSA, S.A.B. de C.V. (“Coca-Cola FEMSA”), which") == {"kof"}


# business-3 (the owner's decisions 33 and 45): minority stakes and companies that stopped
# reporting, on real excerpts (fixtures/business/relations.json, hermes 2026-12-07)

STAKES = b.Names([
    ("lyv", "Live Nation Entertainment, Inc."), ("lyv", "Live Nation, Inc."),
    ("llyv", "Liberty Live Holdings, Inc."),
    ("mhla", "Maiden Holdings, Ltd."), ("kg", "Kestrel Group Ltd"), ("ms", "MORGAN STANLEY"),
    ("mufg", "MITSUBISHI UFJ FINANCIAL GROUP INC"), ("bg", "Bunge Global SA"),
    ("cvx", "CHEVRON CORP"), ("cmi", "CUMMINS INC"), ("rush", "RUSH ENTERPRISES INC TX"),
    ("merc", "MERCER INTERNATIONAL INC."), ("ystone", "Yellowstone Group Ltd."),
    ("mnst", "Monster Beverage Corp")], common=frozenset())


def stake_relations(key, company_id):
    competitors, relations = b.named(company_id, REL[key]["text"], STAKES)
    assert not competitors
    return {(r.named_id, r.ownership) for r in relations}


def test_a_stake_of_ten_to_fifty_percent_is_ownership():
    """Liberty Live holds 30% of Live Nation (finding 117: its #1 peer by text, 0.782)."""
    assert stake_relations("llyv", "llyv") == {("lyv", True)}
    assert stake_relations("mufg", "mufg") == {("ms", True)}      # "of the voting rights in"
    assert stake_relations("kg", "kg") == {("mhla", True)}        # "of the Company's ... shares"
    # still not a majority (spec 6's first rule), but a stake the text's own company holds
    own, objects = b.stakes("We own 19.3 percent of Monster Beverage Corporation's shares.",
                            STAKES, "ko")
    assert (own, objects) == (False, {"mnst"})
    assert not b.ownership("We own 19.3 percent of Monster Beverage Corporation's shares.")


def test_a_stake_found_stands_and_the_company_holds_at_a_sentence_start():
    """A later percent of something else doesn't undo a stake read at an earlier one; "The
    Company" opening a sentence is the text's own company, as "the Company" inside one."""
    held = ("Monster Beverage Corporation holds 20% of our common stock and its purchases "
            "represent 12% of our total revenue.")
    assert b.stakes(held, STAKES, "ko") == (True, set())
    assert {(r.named_id, r.ownership) for r in b.named("ko", held, STAKES)[1]} == {("mnst", True)}
    for holder in ("The Company", "the Company", "The Corporation", "We"):
        owns = (f"{holder} owns approximately 20% of the outstanding common stock of Monster "
                "Beverage Corporation.")
        assert b.stakes(owns, STAKES, "ko") == (False, {"mnst"}), holder
        assert {(r.named_id, r.ownership) for r in b.named("ko", owns, STAKES)[1]} == {
            ("mnst", True)}, holder


def test_a_percent_of_something_else_is_no_stake():
    assert stake_relations("cvx_bunge", "cvx") == {("bg", False)}  # a joint venture's name
    assert stake_relations("parr", "parr") == {("ystone", False)}  # a pipeline, not a company
    assert stake_relations("rush", "rush") == {("cmi", False)}     # "owned by ... Cummins"
    assert stake_relations("mercer", "mercer") == {("merc", False)}  # "of the net proceeds"
    for sentence in (
            # a fund's stake is no stake between the text's company and another
            "BlackRock holds 12% of Monster Beverage Corporation's outstanding shares.",
            # a part of the company, not the company
            "Monster Beverage Corporation holds a 20% interest in our Brazilian rail business.",
            # under STAKE_MIN, and over 50 (the majority rule's)
            "We hold 5% of the outstanding shares of Monster Beverage Corporation.",
            "We hold 60% of the outstanding shares of Monster Beverage Corporation."):
        assert b.stakes(sentence, STAKES, "ko") == (False, set()), sentence
    # inside a deal a stake is no relation at all, as before
    assert b.named("ko", "We acquired a 15% interest in Monster Beverage Corporation in a "
                         "merger that closed last year after the proxy vote.", STAKES)[1] == []


def test_a_company_that_stopped_reporting_is_nobodys_peer(small):
    """Spec 1 (business-3): no profile, no peer row, mention or relation names it; nothing else
    moves (its text still counts in pass 1, its names stay ambiguous where they were)."""
    full = run()
    docs, texts, inputs = corpus()
    gone = ids("etn")                                            # Vertiv names Eaton
    assert (ids("vrt"), gone) in {(m.company_id, m.named_id) for m in full.found}
    inputs = b.Inputs(inputs.docs, inputs.names, inputs.tickers, frozenset({gone}))
    cut = b.compute(lambda ds: ((d, texts[d.company_id]) for d in ds), inputs)
    assert gone not in cut.vectors and gone not in cut.similar
    assert all(d.company_id != gone for d in cut.docs)
    assert all(n.company_id != gone for rows in cut.similar.values() for n in rows)
    assert all(gone not in (m.company_id, m.named_id) for m in cut.found)
    assert all(gone not in (r.company_id, r.named_id) for r in cut.related)
    assert cut.vocab.docs == full.vocab.docs                     # pass 1 read every document
    for c, rows in cut.similar.items():
        before = {n.company_id: n.similarity for n in full.similar[c]}
        assert all(abs(before[n.company_id] - n.similarity) < 1e-12 for n in rows)
    assert {(m.company_id, m.named_id) for m in cut.found} == {
        (m.company_id, m.named_id) for m in full.found if gone not in (m.company_id, m.named_id)}


def test_stopped_reporting_is_read_from_the_one_test():
    """The job asks silver.stopped_reporting (migration 260), never a form list of its own."""
    assert "silver.stopped_reporting(" in b.STOPPED_SQL
    assert "15-1" not in b.STOPPED_SQL and "10-K" not in b.STOPPED_SQL


def test_a_20f_reads_item_4_up_to_its_regulation_part():
    """Trip.com's Item 4 runs into tens of thousands of characters of PRC rules every Chinese
    issuer shares; the profile stops at "Government Regulations"."""
    text = REL["tcom"]["text"]
    part = b.business_part(text, "4")
    assert part.startswith("ITEM 4.") and "Government Regulations" not in part
    assert len(part) >= b.MIN_CHARS and text.startswith(part)
    assert b.business_part(text, "1") == text              # a 10-K's Item 1 whole
    assert b.SECTIONS == {"10-K": "1", "20-F": "4"}
