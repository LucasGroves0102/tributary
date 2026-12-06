"""The release reader (filing_parser/releases.py, migration 165) on real 6-K tables: stored rows
exported from silver.filing_tables and trimmed to the tables that matter (fixtures/releases), in
the order index.served_tables serves them. Where the 6-K carries XBRL (the fixture's `xbrl`), every
figure read equals the filing's own fact."""

import gzip
import itertools
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from filing_parser import releases

FIXTURES = Path(__file__).parent / "fixtures" / "releases"


def load(name: str) -> dict:
    return json.loads(gzip.decompress((FIXTURES / f"{name}.json.gz").read_bytes()))


def read(name: str) -> tuple[releases.Read, dict]:
    fx = load(name)
    tables = [(t["section_key"], t["table_no"], t["rows"], t["before"]) for t in fx["tables"]]
    day = releases.reading_day(date.fromisoformat(fx["period"]), date.fromisoformat(fx["filed"]))
    return releases.read(tables, day, releases.fye_month(fx["fiscal_year_end"])), fx


def figures(r: releases.Read) -> dict[tuple, Decimal]:
    return {(f.metric, f.period_end.isoformat(), f.months): f.value for f in r.figures}


@pytest.mark.parametrize("name", sorted(p.name[:-8] for p in FIXTURES.glob("*.json.gz")))
def test_every_figure_equals_the_filings_own_xbrl_where_it_has_one(name):
    r, fx = read(name)
    for f in r.figures:
        facts = [x for x in fx["xbrl"] if x["m"] == f.metric and x["e"] == f.period_end.isoformat()
                 and (x["s"] is None) == (f.months is None)]
        if facts:
            assert any(abs(f.value - Decimal(str(x["v"]))) <= max(f.precision,
                                                                  Decimal("0.005") * abs(f.value))
                       for x in facts), (f, facts)


def test_tsmc_press_release_quarter_labels_and_a_unit_line():
    """"3Q26 Amounta" columns, "(Unit: NT$ million, except for EPS)" above the table."""
    r, _ = read("tsmc-3q26-release")
    assert figures(r) == {
        ("net_income", "2026-09-30", 3): Decimal("763064000000"),
        ("operating_income", "2026-09-30", 3): Decimal("876445000000"),
        ("revenue", "2026-09-30", 3): Decimal("1494243000000"),
    }
    assert {f.currency for f in r.figures} == {"TWD"}
    rev = next(f for f in r.figures if f.metric == "revenue")
    assert (rev.section_key, rev.table_no, rev.row_no, rev.col_no, rev.label) == (
        "EX-99.1", 0, 1, 1, "Net sales")


def test_tsmc_statements_continued_after_a_page_break_read_the_owners_net_income():
    """The statement of comprehensive income breaks after "(Continued)": its owners' net income
    (the next table, under "NET INCOME ATTRIBUTABLE TO:") is read beside its revenue, not the
    total with minority interests (763,340,827)."""
    r, _ = read("tsmc-3q26-statements")
    got = figures(r)
    assert got[("revenue", "2026-09-30", 3)] == Decimal("1494243284000")
    assert got[("revenue", "2026-09-30", 9)] == Decimal("3898726974000")
    assert got[("net_income", "2026-09-30", 3)] == Decimal("763064422000")
    assert got[("operating_income", "2026-09-30", 3)] == Decimal("876445164000")
    ni = next(f for f in r.figures if f.metric == "net_income" and f.months == 3)
    assert ni.attributable and ni.statement == 3 and ni.table_no == 5


def test_td_highlights_dated_columns_and_a_billions_heading_inside_the_table():
    r, _ = read("td-q2-2022")
    got = figures(r)
    assert got[("revenue", "2022-04-30", 3)] == Decimal("11263000000")  # "Total revenue – reported"
    assert got[("revenue", "2022-04-30", 6)] == Decimal("22544000000")
    assert got[("net_income", "2022-04-30", 3)] == Decimal("3811000000")
    # "Financial position (billions of Canadian dollars)" scales the rows below it
    assert got[("total_assets", "2022-04-30", None)] == Decimal("1825300000000.0")
    assert {f.currency for f in r.figures} == {"CAD"}


def test_icecure_a_net_loss_printed_without_parentheses_is_a_loss():
    r, _ = read("icecure-h1-2024")
    got = figures(r)
    assert got[("net_income", "2024-06-30", 6)] == Decimal("-6690000")
    assert got[("operating_income", "2024-06-30", 6)] == Decimal("-6878000")
    assert got[("revenue", "2024-06-30", 6)] == Decimal("1754000")


def test_astrazeneca_figures_under_the_value_column_not_the_change_columns():
    """Its head puts "H1 2021" over the "CER % change" column; the guarantors' summary (titled,
    revenue "-") is a part of the company and never read."""
    r, _ = read("astrazeneca-h1-2021")
    got = figures(r)
    assert got[("revenue", "2021-06-30", 6)] == Decimal("15540000000")
    assert got[("revenue", "2021-06-30", 3)] == Decimal("8220000000")
    assert ("net_income", "2021-06-30", 6) not in got  # the obligor group's "Loss for the period"


def test_barclays_a_units_row_switches_the_scale():
    r, _ = read("barclays-q2-2025")
    assert figures(r) == {("total_assets", "2025-06-30", None): Decimal("1598700000000.0")}


def test_bp_owners_under_comprehensive_income_are_not_net_income():
    """"Attributable to: bp shareholders" follows total comprehensive income (2,883), not net
    income. No revenue beside the profit lines: releases-3 left them out (unanchored); releases-4
    reads the owners' line, printed alike in the highlights and the statement (rule 8)."""
    r, _ = read("bp-q2-2025")
    assert all(f.value != Decimal("2883000000") for f in r.figures)
    ni = {f.months: f for f in r.figures if f.metric == "net_income"}
    assert (ni[3].value, ni[6].value) == (Decimal("1629000000"), Decimal("2316000000"))
    assert ni[3].attributable and not r.left


def test_santander_parent_only_and_movement_tables_are_not_read():
    r, _ = read("santander-h1-2018")
    # the consolidated 1,433,833 million, not the parent's 510,823 nor foreclosed assets' "Sales"
    assert figures(r) == {("total_assets", "2018-06-30", None): Decimal("1433833000000")}


def test_aercap_a_guarantors_table_is_not_read():
    r, _ = read("aercap-guarantors-h1-2024")
    assert r.figures == []


def test_descartes_a_share_count_heading_does_not_scale_money():
    r, _ = read("descartes-fy2025")
    assert figures(r)[("total_assets", "2025-01-31", None)] == Decimal("1647400000.0")


def test_wheaton_us_dollars_and_shares_in_thousands_scale_the_money():
    """Wheaton's Q2 2026 release (0001193125-26-338641): its statement of earnings' head reads "(US
    dollars and shares in thousands, except per share amounts - unaudited)". releases-2 read no
    scale there (a scale naming shares) and stored Sales as 929,201 dollars, which gold's size
    check then dropped: no revenue or net income quarter after 2025-06-30."""
    r, _ = read("wheaton-q2-2026")
    assert figures(r) == {
        ("net_income", "2026-06-30", 3): Decimal("543236000"),
        ("net_income", "2026-06-30", 6): Decimal("1125280000"),
        ("revenue", "2026-06-30", 3): Decimal("929201000"),
        ("revenue", "2026-06-30", 6): Decimal("1830670000"),
        ("total_assets", "2026-06-30", None): Decimal("12161186000"),
    }
    assert {(f.scale, f.scale_named, f.currency) for f in r.figures} == {(1000, True, "USD")}
    rev = next(f for f in r.figures if f.metric == "revenue" and f.months == 3)
    assert (rev.section_key, rev.table_no, rev.label) == ("EX-99.1", 3, "Sales")


def test_tower_dollars_and_shares_in_thousands_in_the_line_before():
    """Tower's Q2 2026 statements (0001178913-26-004158): "(dollars and shares in thousands, except
    per share data)" in the line before the statement of operations scales its money."""
    r, _ = read("tower-q2-2026")
    got = figures(r)
    assert got[("revenue", "2026-06-30", 3)] == Decimal("460079000")
    assert got[("revenue", "2026-06-30", 6)] == Decimal("873710000")
    assert got[("operating_income", "2026-06-30", 3)] == Decimal("90290000")
    assert got[("total_assets", "2026-06-30", None)] == Decimal("3771436000")
    assert all(f.scale == 1000 and f.scale_named for f in r.figures)


def test_descartes_other_than_per_share_amounts_in_millions_and_shares_alone_in_thousands():
    """Descartes' Q4 FY24 release (0001104659-24-031634): "(unaudited; dollar amounts, other than
    per share amounts, in millions)" scales its five quarters' money (releases-2 read no scale:
    a share word), while "WEIGHTED AVERAGE SHARES OUTSTANDING (thousands)", a heading naming
    shares alone, still scales none of the money below it (total assets 1,474.3 million)."""
    r, _ = read("descartes-q4-fy2024")
    assert figures(r) == {
        ("net_income", "2024-01-31", 3): Decimal("31800000.0"),
        ("operating_income", "2024-01-31", 3): Decimal("37000000.0"),
        ("revenue", "2024-01-31", 3): Decimal("148200000.0"),
        ("total_assets", "2024-01-31", None): Decimal("1474300000.0"),
    }
    assert {f.scale for f in r.figures} == {1_000_000}


def test_nexgen_a_bare_dollar_beside_canadian_dollars_is_canadian():
    """NexGen's Q2 2026 release (0001062993-26-004014): its MD&A's quarterly table heads "$000s
    except per share amounts" (now a scale, currency "$"), its statements "thousands of Canadian
    dollars". The same net income in both is one figure in Canadian dollars, not two currencies
    (ambiguous: the quarter's net income lost)."""
    r, _ = read("nexgen-q2-2026")
    assert figures(r) == {
        ("net_income", "2026-06-30", 3): Decimal("74545000"),
        ("net_income", "2026-06-30", 6): Decimal("-81486000"),
        ("total_assets", "2026-06-30", None): Decimal("2528326000"),
    }
    assert {f.currency for f in r.figures} == {"CAD"}
    assert releases.scale_and_currency(["$000s except per share amounts"]) == (1000, "$")


def test_equinox_a_units_cell_scales_its_row():
    """Equinox's Q1 2026 MD&A highlights (0001628280-26-031369, EX-99.2 table 3) print a "Unit"
    column: "Revenue | M$ | 861.6". The row's own units cell scales it, so the highlights agree
    with "Selected financial results" ("$ amounts in millions", table 10), whose net income and
    operating income then stand beside the revenue."""
    r, _ = read("equinox-q1-2026")
    assert figures(r) == {
        ("net_income", "2026-03-31", 3): Decimal("310100000.0"),
        ("operating_income", "2026-03-31", 3): Decimal("390200000.0"),
        ("revenue", "2026-03-31", 3): Decimal("861600000.0"),
        ("total_assets", "2026-03-31", None): Decimal("9656055000"),
    }
    rev = next(f for f in r.figures if f.metric == "revenue")
    assert (rev.section_key, rev.table_no, rev.scale, rev.currency) == ("EX-99.2", 3, 10**6, "$")



def test_galiano_a_joint_ventures_results_are_not_the_companys():
    """Galiano's Q4 2023 6-K (0001062993-24-003346), before it bought out its partner: the
    Asanko Gold Mine joint venture's statements ("100% basis") and the MD&A's JV rows give
    revenue and operating income that aren't Galiano's (releases-2 read the JV's 256.5 million
    revenue as Galiano's). Galiano's own net income and balance sheet still read."""
    r, _ = read("galiano-q4-2023")
    assert figures(r) == {
        ("net_income", "2023-12-31", 3): Decimal("-5758000"),
        ("net_income", "2023-12-31", 12): Decimal("26085000"),
        ("total_assets", "2023-12-31", None): Decimal("213302000"),
    }


def test_aeromexico_a_mislabelled_thousands_table_gives_no_net_income():
    """Aeromexico's 3Q26 release (0001561861-26-000081): the statement of profit or loss names no
    scale (revenue 1,619, net income 41: millions of dollars); the earnings-per-share table heads
    "(In thousands of U.S. dollars ...)" over the same 41. No net income of 41,000 is read: the
    figures stand as releases-2 read them, as printed and flagged unscaled, so gold's size band
    leaves the revenue out and the net income with it (no sized revenue in the 6-K)."""
    r, _ = read("aeromexico-3q26")
    got = figures(r)
    assert got[("net_income", "2026-09-30", 3)] == Decimal("41")
    assert got[("revenue", "2026-09-30", 3)] == Decimal("1619")
    assert Decimal("41000") not in got.values()
    assert all(not f.scale_named for f in r.figures if f.metric != "total_assets")


def test_parazero_whole_dollars_read_as_releases_2_read_them():
    """ParaZero's H1 2025 release (0001213900-25-081754) prints whole US dollars with no scale: read
    as printed, unchanged from releases-2."""
    r, _ = read("parazero-h1-2025")
    assert figures(r) == {
        ("net_income", "2025-06-30", 6): Decimal("-2295955"),
        ("operating_income", "2025-06-30", 6): Decimal("-3652278"),
        ("revenue", "2025-06-30", 6): Decimal("357979"),
    }
    assert {(f.scale, f.scale_named) for f in r.figures} == {(1, False)}


def test_kamada_unscaled_statements_beside_a_segment_table_in_thousands():
    """Kamada's Q3 2025 release (0001213900-25-107836): the statements name no scale (revenue
    47,010), a segment table "in thousands" prints the same total. Read as releases-2 read it, all
    unscaled: no revenue in thousands beside an unscaled net income."""
    r, _ = read("kamada-q3-2025")
    got = figures(r)
    assert got[("revenue", "2025-09-30", 3)] == Decimal("47010")
    assert got[("net_income", "2025-09-30", 3)] == Decimal("5296")
    assert not any(f.scale_named for f in r.figures)


def test_ssr_an_unscaled_net_income_beside_revenue_in_thousands_is_left_out():
    """SSR Mining's Q4 2015 6-K (0000921638-16-000086): the MD&A's revenue table names thousands
    (90,592), its quarterly summary names none ("Net loss for the period (66,722)", thousands
    named only pages earlier). releases-2 read a net loss of 66,722 dollars, served by gold; now
    the quarter's net income and operating income are left out (unscaled_beside_scaled)."""
    r, _ = read("ssr-q4-2015")
    got = figures(r)
    assert got[("revenue", "2015-12-31", 3)] == Decimal("90592000")
    assert ("net_income", "2015-12-31", 3) not in got
    assert ("operating_income", "2015-12-31", 3) not in got
    assert r.left["unscaled_beside_scaled"] >= 2


def test_foresight_an_exhibit_naming_no_currency_beside_us_dollars_is_us_dollars():
    """Foresight's H1 2022 6-K (0001213900-22-049684): the release's statements say "U.S. dollars
    in thousands", the financial statements exhibit's table only "thousands". The same revenue (213)
    in both is one figure in US dollars, not two currencies (releases-2: ambiguous)."""
    r, _ = read("foresight-h1-2022")
    got = figures(r)
    assert got[("revenue", "2022-06-30", 3)] == Decimal("213000")
    assert got[("net_income", "2022-06-30", 3)] == Decimal("-10116000")
    assert {f.currency for f in r.figures} == {"USD"}


def test_xchange_a_convenience_translation_beside_renminbi_is_left_out():
    """XChange TEC's H1 2026 6-K (0001213900-26-078731) prints RMB columns and a USD column
    "solely for the convenience of the readers". Two named currencies (and tables naming none) are
    never merged: every figure is left out, as under releases-2."""
    r, _ = read("xchange-h1-2026")
    assert r.figures == [] and r.left["ambiguous"] > 0


def candidates(name: str) -> dict[tuple[str, int], list[releases.Figure]]:
    """Rules 1-7 over each table of a fixture: its candidates, by (section, table)."""
    fx = load(name)
    tables = [(t["section_key"], t["table_no"], t["rows"], t["before"]) for t in fx["tables"]]
    fye = releases.fye_month(fx["fiscal_year_end"])
    day = releases.reading_day(date.fromisoformat(fx["period"]), date.fromisoformat(fx["filed"]))
    period = releases.own_period(tables, day, fye)
    others = releases.investees("\n".join(before for _, _, _, before in tables))
    return {(k, n): releases.read_table(rows, before, period, fye, section_key=k, table_no=n,
                                        others=others) for k, n, rows, before in tables}


def test_westport_another_entitys_results_are_not_the_companys():
    """Westport's Q3 2018 6-K (0001370416-18-000024): the MD&A's "a summary of the financial
    results of CWI" ("Selected CWI Statements of Operations Data") and note 8's "Assets,
    liabilities, revenue and expenses of CWI" are Cummins Westport Inc.'s, a joint venture the
    release names ('Cummins Westport Inc. ("CWI")', "our 50% interest in CWI"). releases-2 read
    CWI's 86.2 million revenue and 15.4 million net income as Westport's, and gold served them."""
    r, fx = read("westport-q3-2018")
    assert figures(r) == {("total_assets", "2018-09-30", None): Decimal("276600000.0")}
    assert {"cwi", "cummins westport inc"} <= releases.investees(
        "\n".join(t["before"] for t in fx["tables"]))
    got = candidates("westport-q3-2018")
    assert got[("EX-99.1", 2)] == [] and got[("EX-99.2", 24)] == [] and got[("EX-99.2", 26)] == []


def test_lithium_argentina_a_note_on_an_investment_in_another_entity_is_not_read():
    """Lithium Argentina's 2024 annual 6-K (0000950170-25-040632): note 7, "INVESTMENT IN
    CAUCHARI-OLAROZ PROJECT", prints the project's sales (197.7 million) and net loss, and note 6,
    "SAL DE LA PUNA JOINT VENTURE", its joint venture's expenses and net loss: neither is the
    company's. Its own net loss (the owners' share) and balance sheet read."""
    r, _ = read("lithium-argentina-fy2024")
    assert figures(r) == {
        ("net_income", "2024-12-31", 12): Decimal("-15234000"),
        ("total_assets", "2024-12-31", None): Decimal("1131223000"),
    }
    got = candidates("lithium-argentina-fy2024")
    assert got[("EX-99.1", 13)] == [] and got[("EX-99.1", 16)] == []


def test_galiano_the_companys_own_statements_naming_a_joint_venture_still_read():
    """Galiano's Q3 2018 MD&A (0001062993-18-004424) introduces "the Condensed Consolidated
    Interim Statements of Operations ... of the Company", which "includes 100% of the results for
    the AGM" until it stopped controlling it, a joint venture since: the company's own table."""
    r, _ = read("galiano-q3-2018")
    got = figures(r)
    assert got[("revenue", "2018-09-30", 3)] == Decimal("30665000")
    assert got[("operating_income", "2018-09-30", 3)] == Decimal("-5000000")


def test_harmony_a_convenience_translation_table_is_not_read():
    """Harmony's FY2022 results (0001628280-22-023862) print US$ statements titled "(CONVENIENCE
    TRANSLATION)" beside the rand ones: not read. The rand statement's "Figures in million" scales
    its operating loss (releases-2 read it as 755 rand)."""
    got = candidates("harmony-fy2022")
    assert got[("6-K", 50)] == [] and got[("6-K", 51)] == []
    oi = next(f for f in got[("6-K", 16)] if f.metric == "operating_income")
    assert (oi.value, oi.scale, oi.scale_named) == (Decimal("-755000000"), 10**6, True)


def test_dr_reddys_a_convenience_translation_column_holds_no_figure():
    """Dr. Reddy's Q2 FY2019 statements (0001575872-18-000220) head their first column
    "Convenience translation (See Note 2(d))", in U.S.$, beside the rupee ones: that column holds
    no figure, so the six months' rupee figures read (releases-2: ambiguous)."""
    r, _ = read("dr-reddys-q2-fy2019")
    got = figures(r)
    assert got[("revenue", "2018-09-30", 3)] == Decimal("37978000000")
    assert got[("revenue", "2018-09-30", 6)] == Decimal("75185000000")


def served_order(table: dict) -> tuple:
    """index.served_tables' order: the 6-K's own document, then exhibits by number, each
    section's tables by number."""
    key = table["section_key"]
    number = re.search(r"\.(\d+)$", key)
    return (key.startswith("EX-"), int(number.group(1)) if number else 10**9, key,
            table["table_no"])


@pytest.mark.parametrize("name", sorted(p.name[:-8] for p in FIXTURES.glob("*.json.gz")))
def test_every_fixture_lists_its_tables_as_they_are_served(name):
    tables = load(name)["tables"]
    assert tables == sorted(tables, key=served_order)


def test_tsmc_a_statement_continued_over_two_tables_reads_its_owners_line():
    """TSMC's 1Q23 6-K (0001628280-23-017752): EX-99.1's statement of comprehensive income runs
    over two tables, revenue on the first, net income and the owners' share on the second (its
    continuation). Served section by section, the second continues the first, so the owners' line
    is anchored to the revenue and read, as TSMC's XBRL years are. Served interleaved with the
    6-K's own tables (6-K 2 between EX-99.1 1 and 2), the second stood alone and the total was
    read: gold serves that total for the quarter (finding 153)."""
    r, fx = read("tsmc-1q23-continued")
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.value, ni.attributable, ni.table_no) == (Decimal("206986561000"), True, 2)
    tables = [(t["section_key"], t["table_no"], t["rows"], t["before"]) for t in fx["tables"]]
    interleaved = [tables[i] for i in (0, 1, 3, 2, 4)]
    day = releases.reading_day(date(2023, 3, 31), date(2023, 5, 12))
    ni = next(f for f in releases.read(interleaved, day, 12).figures if f.metric == "net_income")
    assert (ni.value, ni.attributable) == (Decimal("206949036000"), False)


def test_sigma_a_currency_named_on_the_line_after_the_scale():
    """Sigma Lithium's Q3 2024 6-K (0001104659-24-119452) heads its statements "(Expressed in
    thousands of" / "Canadian dollars)" over two lines: the scale's line names no currency, the next
    one does. Read in no currency, gold served its total assets as US dollars (finding 152)."""
    r, _ = read("sigma-q3-2024")
    got = {(f.metric, f.months): (f.value, f.currency)
           for f in r.figures if f.section_key == "EX-99.2"}
    assert got[("total_assets", None)] == (Decimal("498447000"), "CAD")
    assert got[("net_income", 3)] == (Decimal("-34246000"), "CAD")


def test_integra_a_table_naming_no_scale_reads_the_currency_before_it():
    """Integra Resources' Q2 2020 6-K (0001062993-20-003946): statements in whole dollars, a "$"
    over each column and "(Expressed in Canadian Dollars)" just before the table. The "$" is that
    dollar, whether or not the table names a scale (gold served it as US dollars, finding 152)."""
    r, _ = read("integra-q2-2020")
    got = {(f.metric, f.months): (f.value, f.scale_named, f.currency) for f in r.figures}
    assert got[("total_assets", None)] == (Decimal("105854990"), False, "CAD")
    assert got[("net_income", 6)] == (Decimal("-8351575"), False, "CAD")


@pytest.mark.parametrize("line, currency", [
    # lines just before release tables (hermes' stored 6-Ks): stating the amounts' currency
    ("(Expressed in Canadian Dollars)", "CAD"),
    ("Canadian dollars)", "CAD"),  # Sigma's head, its scale on the line before
    ("(Unaudited - Expressed in Canadian Dollars Unless Otherwise Noted)", "CAD"),
    ("(Amounts in US$, except otherwise indicated)", "USD"),
    ("and December 31, 2022 (in CHF)", "CHF"),
    ("(In Argentine Pesos (\u201c$\u201d) \u2013 unless otherwise stated)", "ARS"),
    ("These amounts are expressed in thousands of Canadian Dollars,", "CAD"),
    ("eight most recently completed fiscal quarters, stated in Canadian dollars in accordance with"
     " IFRS:", "CAD"),
    ("Unaudited results, unless otherwise stated, all results are in U.S. dollars.", "USD"),
    ("in Canadian Dollars (unaudited)", "CAD"),
    ("Israeli Shekels in thousands)", "ILS"),
    ("U.S. dollars", "USD"),
    ("Table 1 - Turnagain Project 2020 PEA Life-of-Mine Results and Assumptions (US$)", "USD"),
    # naming a currency's word, not stating the amounts' currency
    ("THE REAL BROKERAGE INC.", None),
    ("Real estate", None),
    ("REAL", None),  # Real Brokerage's name, not reais
    ("CAD/USD average exchange rate", None),
    ("could be converted into U.S. dollars at the rate indicated", None),
    ("held in USD, expressed in Canadian dollars is as follows:", None),
    ("dollar (\u201cAUD\u201d), which would impact the Company\u2019s net income.", None),
    ("the Canadian dollar (C$) to the United States dollar (US$). The change in", None),
    ("Conversion price (USD) $ 0.05000 $ 0.05000", None),
    ("in the foreign exchange rate of the U.S. dollar against the Canadian dollar would affect",
     None),
    ("(Expressed in thousands of", None),
])
def test_a_line_before_a_table_states_its_currency_or_names_none(line, currency):
    assert releases._line_currency(line) == currency


def test_genius_a_bare_dollar_beside_none_named_is_read_as_dollars():
    """Genius Sports' Q3 2024 6-K (0000950170-24-124544): its statements "(Amounts in thousands,
    ...)" name no currency, its results of operations "(dollars, in thousands)" a bare "$", both
    printing the same figures. They agree: "$" is read (gold reads "$" and none alike for a dollar
    reporter), where they were left out as two currencies."""
    r, _ = read("genius-q3-2024")
    got = {(f.metric, f.months): (f.value, f.currency, f.section_key, f.table_no)
           for f in r.figures}
    assert got[("revenue", 3)] == (Decimal("120198000"), "$", "EX-99.1", 1)
    assert got[("net_income", 9)] == (Decimal("-34828000"), "$", "EX-99.1", 1)
    assert "ambiguous" not in r.left


def test_sify_a_convenience_translation_head_names_neither_scale_nor_currency():
    """Sify's Q2 FY2019 balance sheet (0001575872-18-000243) heads its last column "Convenience
    translation into US$ (In thousands)": the rupee columns' scale and currency come from "(In
    thousands of Rupees ...)" before the table, not from that head (US dollars would make the
    statement's total assets disagree in currency with the IFRS 15 note's)."""
    r, _ = read("sify-q2-fy2019")
    ta = next(f for f in r.figures if f.metric == "total_assets")
    assert (ta.value, ta.currency, ta.section_key, ta.table_no) == (
        Decimal("27313284000"), "INR", "6-K", 2)


def test_ellomay_a_footnote_naming_a_convenience_translation_is_not_a_title():
    """Ellomay's Q2 2026 release (0001213900-26-091219): the balance sheet's footnote "* Convenience
    translation into US$" stands just above the income statement, whose euro columns still read
    (its US$ column, headed "Convenience Translation into US$*", holds no figure)."""
    r, _ = read("ellomay-q2-2026")
    got = figures(r)
    assert got[("revenue", "2026-06-30", 3)] == Decimal("12419000")
    assert {f.currency for f in r.figures} == {"EUR"}


def test_pldt_in_million_pesos():
    """PLDT's Q3 2022 statements (0000950170-22-021521) head "(in million pesos)" (releases-2 read
    641,634 pesos of total assets). "Pesos" alone names no currency: gold reads it as PLDT's own.
    Its net income is printed alike in two statements, its owners' share beside them differs and no
    revenue total is labelled: releases-3 left it out (unanchored); releases-4 reads the owners'
    share of the statement whose net income the other prints alike (rule 8)."""
    r, _ = read("pldt-q3-2022")
    ta = next(f for f in r.figures if f.metric == "total_assets")
    assert (ta.value, ta.scale, ta.scale_named, ta.currency) == (
        Decimal("641634000000"), 10**6, True, None)
    ni = {f.months: f for f in r.figures if f.metric == "net_income"}
    assert (ni[3].value, ni[9].value) == (Decimal("10641000000"), Decimal("27382000000"))
    assert (ni[9].table_no, ni[9].row_no, ni[9].attributable) == (52, 20, True)


def test_tc_energy_millions_of_canadian_dollars_written_with_a_dollar_sign():
    """TC Energy's Q4 2023 release (0001232384-24-000013): "(unaudited - millions of Canadian $,
    except per share amounts)" over its statement of income (releases-2 read 1,615 dollars)."""
    r, _ = read("tc-energy-q4-2023")
    ni = next(f for f in r.figures if f.metric == "net_income" and f.months == 3)
    assert (ni.value, ni.scale, ni.currency) == (Decimal("1615000000"), 10**6, "CAD")


def test_materialise_in_000_under_a_head_naming_two_currencies():
    """Materialise's Q3 2018 income statement (0001193125-18-312903) heads "(in 000, except per
    share amounts)" over a "U.S.$ | € | € | € | €" row: thousands, and a head naming two
    currencies names none (gold reads the company's own, euros)."""
    r, _ = read("materialise-q3-2018")
    rev = next(f for f in r.figures if f.metric == "revenue")
    assert (rev.months, rev.value, rev.scale, rev.currency) == (9, Decimal("135707000"), 1000, None)


def test_gh_research_a_curly_apostrophe_in_a_rows_scale():
    """GH Research's Q2 2023 6-K (0001140361-23-040961): "(Loss)/profit attributable to
    shareholders (in $’000)" is in thousands (releases-2 read -7,729 dollars), and agrees with the
    statements' loss for the period."""
    r, _ = read("gh-research-q2-2023")
    ni = next(f for f in r.figures if f.metric == "net_income" and f.months == 3)
    assert (ni.value, ni.scale) == (Decimal("-7729000"), 1000)


def test_a_6k_dated_by_its_filing_reads_the_quarter_it_reports():
    r, fx = read("filed-dated-q4-2025")
    assert fx["period"] == "2026-03-03" and r.period == date(2025, 12, 31)
    got = figures(r)
    assert got[("revenue", "2025-12-31", 3)] == Decimal("38155000")
    assert got[("revenue", "2025-12-31", 12)] == Decimal("141057000")


def test_numeric_dates_and_a_notes_column():
    r, _ = read("numeric-dates-q3-2026")
    got = figures(r)
    assert r.period == date(2026, 9, 30)
    assert got[("total_assets", "2026-09-30", None)] == Decimal("455570000")


# rules on their own ---------------------------------------------------------------------------

def table(head: list[list[str]], rows: list[list[str]]) -> list[dict]:
    return [{"cells": c} for c in head] + [{"cells": c} for c in rows]


def test_fiscal_and_calendar_readings_of_a_quarter_label():
    assert releases._label_ends("q3 fy26", 3)[0][0] == date(2025, 12, 31)  # March year
    assert date(2025, 9, 30) in releases._label_ends("q3 2025", 3)[0]      # its calendar Q3
    assert releases._label_ends("3q26", 12) == ([date(2026, 9, 30)], 3)
    assert releases._label_ends("1h26", 12) == ([date(2026, 6, 30)], 6)
    assert releases._label_ends("9m 2026", 12)[0][0] == date(2026, 9, 30)
    assert releases._label_ends("q1-q3 2026", 12) == ([], None)  # two labels: not read
    assert releases._label_ends("q1-2022", 3, calendar=False) == ([date(2021, 6, 30)], 3)


def test_cae_quarter_labels_of_a_march_year_are_its_fiscal_quarters():
    """CAE's Q4 FY2022 release (0001173382-22-000010; fiscal year ending March 31). EX-99.3 table
    8 heads "Q4-2022 | Q3-2022 | Q2-2022 | Q1-2022 | Q4-2021": Q4-2022 is January-March 2022 by
    its fiscal quarter and Q1-2022 by its calendar one (releases-2, reading CAE with no fiscal year
    end, stored Q1-2022's 752.7 as the quarter). Rule 3: the fiscal reading rules out the calendar
    one. EX-99.3 table 1 restates its head as "FY2022 | FY2021" over the year's rows: they are not
    the quarter's (3,371.3 was a second quarter revenue)."""
    r, fx = read("cae-q4-fy2022")
    assert fx["fiscal_year_end"] == "0331"
    assert figures(r) == {
        ("revenue", "2022-03-31", 3): Decimal("955000000.0"),
        ("operating_income", "2022-03-31", 3): Decimal("93300000.0"),
        ("net_income", "2022-03-31", 3): Decimal("55100000.0"),
        ("revenue", "2022-03-31", 12): Decimal("3371300000.0"),
        ("operating_income", "2022-03-31", 12): Decimal("284200000.0"),
        ("net_income", "2022-03-31", 12): Decimal("141700000.0"),
        ("total_assets", "2022-03-31", None): Decimal("9578800000.0")}
    assert r.left == {}


def test_cae_a_year_to_date_block_inside_a_table_is_not_the_quarter():
    """CAE's Q3 FY2022 release (0001173382-22-000003): EX-99.2 table 1 repeats its head
    "Q3-2022 | Q3-2021" under a heading row "FISCAL 2022 YEAR TO DATE"; the rows below are nine
    months (revenue 2,416.3), not the quarter's 848.7. Rule 3: the table ends there."""
    r, _ = read("cae-q3-fy2022")
    got = figures(r)
    assert got[("revenue", "2021-12-31", 3)] == Decimal("848700000.0")
    assert got[("operating_income", "2021-12-31", 3)] == Decimal("65500000.0")
    assert got[("net_income", "2021-12-31", 3)] == Decimal("26200000.0")
    assert not any(v == Decimal("2416300000.0") for (_, _, m), v in got.items() if m == 3)


def test_ats_a_label_gives_way_to_its_statements_dated_quarter():
    """ATS's Q2 FY2026 release (0001394832-25-000010; a 52-53 week year): EX-99.1 table 14 heads
    "Q2 2026 | Q1 2026 | ...", a month end (September 30, 2025), its statements the three months
    ended September 28, 2025. Read once the calendar readings no longer conflict, the label's 728.5
    million stood as a second quarter beside the statements' 728,456 thousand; rule 3: it gives way
    (they agree), so the quarter keeps its statements' date and figure."""
    r, _ = read("ats-q2-fy2026")
    assert {k: v for k, v in figures(r).items() if k[2] == 3} == {
        ("revenue", "2025-09-28", 3): Decimal("728456000"),
        ("net_income", "2025-09-28", 3): Decimal("33679000")}


def test_asml_a_labelled_figure_takes_its_releases_dated_quarter_end():
    """ASML's Q2 2018 release (0000937966-18-000014): its highlights read net income 584 million for
    "Q2 2018", a month end (June 30), and its statements in US GAAP and IFRS (584.0 and 622.6
    million) leave the dated one ambiguous. Rule 3: the label's figure takes the date the
    release's revenue gives the quarter, July 1, 2018 (gold reads a net income only beside the
    same period's revenue)."""
    r, _ = read("asml-q2-2018")
    assert figures(r) == {("net_income", "2018-07-01", 3): Decimal("584000000"),
                          ("revenue", "2018-07-01", 3): Decimal("2740400000.0"),
                          ("revenue", "2018-07-01", 6): Decimal("5025400000.0")}


def test_numeric_dates_read_one_way_only():
    assert releases._all_dates("9/30/2026") == [date(2026, 9, 30)]
    assert releases._all_dates("30.09.2026") == [date(2026, 9, 30)]
    assert releases._all_dates("6/7/2026") == []
    assert releases._all_dates("sep 26") == [date(2026, 9, 30)]


def test_period_start_and_fiscal_year_end():
    assert releases.period_start(date(2026, 3, 31), 3) == date(2026, 1, 1)
    assert releases.period_start(date(2026, 9, 30), 9) == date(2026, 1, 1)
    assert releases.period_start(date(2026, 12, 31), None) is None
    assert releases.fye_month("0331") == 3
    assert releases.fye_month("0102") == 12  # a 52-53 week year ending in January's first week
    assert releases.fye_month(None) == 12


@pytest.mark.parametrize("text, scale, currency", [
    ("(Unit: NT$ million, except for EPS)", 1_000_000, "TWD"),
    ("(In Thousands of New Taiwan Dollars, Except Earnings Per Share)", 1_000, "TWD"),
    ("(millions of Canadian dollars, except as noted)", 1_000_000, "CAD"),
    ("U.S. dollars in thousands", 1_000, "USD"),
    ("£m", 1_000_000, "GBP"),
    ("RMB'000", 1_000, "CNY"),
    ("Revenue – R million", 1_000_000, "ZAR"),
    ("(in $ millions)", 1_000_000, "$"),
    ("Shares (thousands)", None, None),
    ("in thousands, except share and per share data", 1_000, None),
    # money and shares under one scale, or money's beside the shares' own (rule 4)
    ("(US dollars and shares in thousands, except per share amounts - unaudited)", 1_000, "USD"),
    ("(dollar and share amounts in thousands, except per share data)", 1_000, "$"),
    ("(Unaudited, $ and shares in millions, except per share amounts)", 1_000_000, "$"),
    ("$ in millions and shares in thousands", 1_000_000, "$"),
    ("(Unaudited, $ in millions and shares in thousands, except per share amounts)", 1_000_000,
     "$"),
    ("(in millions of U.S. dollars and shares, except per share amounts)", 1_000_000, "USD"),
    ("Unaudited tabular amounts are in millions of U.S. dollars and thousands of shares,",
     1_000_000, "USD"),
    ("Expressed in thousands / 000's of U.S. dollars and shares (except per share information)",
     1_000, "USD"),
    ("(unaudited; dollar amounts, other than per share amounts, in millions of US dollars)",
     1_000_000, "USD"),
    # a scale of shares alone still isn't money's
    ("Weighted average shares outstanding (in thousands)", None, None),
    ("Number of shares (millions)", None, None),
    ("Options and shares (thousands)", None, None),
    ("tonnes 000", None, None),
    # units
    ("(M$)(a)", 1_000_000, "$"),
    ("M$", 1_000_000, "$"),
    ("ThUS$", 1_000, "USD"),
    ("k€", 1_000, "EUR"),
    ("($000s, except per share amounts)", 1_000, "$"),
    ("(€ in '000s, except for shares and (loss) / profit per share)", 1_000, "EUR"),
    ("Figures in '000 except per share", 1_000, None),
    ("(in USD and thousands, except per share data, unaudited)", 1_000, "USD"),
    ("(in million USD, except EPS & LPS)", 1_000_000, "USD"),
    ("($ United States millions, except per share amounts)", 1_000_000, "$"),
    ("Statements of Profit and Other Comprehensive Income (million)", 1_000_000, None),
    ("MUS$", None, None),  # SQM's millions, Chile's thousands: not read
    ("ThCh$", 1_000, "CLP"),  # Andina's units row: Chile's thousands (finding 164)
    ("MMCh$", 1_000_000, "CLP"),
    ("MCh$", None, None),  # Chile's M is thousands, SQM's MUS$ millions: not read
    ("(unaudited; millions of Canadian dollars; number of shares in millions)", 1_000_000, "CAD"),
    ("In millions of USD or on a per share basis unless otherwise noted", 1_000_000, "USD"),
    # quantities, not money, standing nearest a table (Azul, Jumia, Santander, XP, GDEV, BrasilAgro)
    ("ASK (million)", None, None),
    ("RPK (million)", None, None),
    ("RPKs (million)", None, None),
    ("Orders (million)", None, None),
    ("Quarterly Active Consumers (million)", None, None),
    ("Number of cards (million)4", None, None),
    ("Active Clients (in '000s)", None, None),
    ("MPU (thousand)", None, None),
    ("Volume (thousand)", None, None),
    ("NTD (thousand)", 1_000, None),  # UMC's New Taiwan dollars: money
    ("(in million pesos)", 1_000_000, None),  # PLDT's: "pesos" alone names no currency
    ("In million Chilean pesos", 1_000_000, "CLP"),
    ("ASSETS (Figures in million Ch$)", 1_000_000, "CLP"),  # Enel Chile's: Ch$ before "$"
    ("in thousands of Ch$", 1_000, "CLP"),
    ("(in million euros)", 1_000_000, "EUR"),
    ("Figures in million", 1_000_000, None),  # Harmony's
    ("(millions of $)", 1_000_000, "$"),  # TC Energy's
    ("(millions of Canadian $, except per share amounts)", 1_000_000, "CAD"),
    ("(in 000, except per share amounts)", 1_000, None),  # Materialise's
    ("(in $’000)", 1_000, "$"),  # GH Research's curly apostrophe
    ("(Loss)/profit attributable to shareholders (in $’000)", 1_000, "$"),  # not a share scale
    ("in 000,000", None, None),
])
def test_scale_and_currency(text, scale, currency):
    assert releases.scale_and_currency([text]) == (scale, currency)


def test_m_dollar_is_chiles_thousands_in_a_release_naming_chilean_pesos():
    """Enel Chile's and CCU's "M$" are thousands of pesos (miles), TotalEnergies' and Equinox's
    millions of dollars: a release whose tables name Chilean pesos reads no scale from M$."""
    assert releases.scale_and_currency(["M$"], m_dollar=False) == (None, None)
    rows = table([["Consolidated Income Statement", "M$", "M$"],
                  ["", "Three months ended March 31, 2026", "Three months ended March 31, 2025"]],
                 [["Revenues", "580,580,787", "440,780,570"]])
    usd = releases.read([("6-K", 0, rows, "")], date(2026, 3, 31))
    assert [(f.value, f.scale_named) for f in usd.figures] == [(Decimal("580580787000000"), True)]
    clp = releases.read([("6-K", 0, rows, "Revenues were Ch$ 580,581 million in the quarter.\n")],
                        date(2026, 3, 31))
    assert [(f.value, f.scale_named) for f in clp.figures] == [(Decimal("580580787"), False)]


def test_enel_chile_figures_in_million_ch_dollars_are_chilean_pesos():
    """Enel Chile's Q1 2023 release (0001292814-23-001862), 6-K table 9, "ASSETS (Figures in million
    Ch$)": rule 5 reads "Ch$" as Chilean pesos ahead of a bare "$" (the first form of releases-3
    stored it as "$", which gold reads as a dollar company's currency)."""
    r, _ = read("enel-chile-q1-2023")
    read_as = [(f.metric, f.value, f.scale, f.currency, f.section_key, f.table_no)
               for f in r.figures]
    assert read_as == [("total_assets", Decimal("11399462000000"), 1_000_000, "CLP", "6-K", 9)]


def test_andina_thch_dollar_units_row_is_thousands_of_chilean_pesos():
    """Andina's Q1 2023 release (0001104659-23-055876), 6-K table 2: a units row "ThCh$ | ThCh$"
    under the dates names Chilean pesos (rule 5's heading or units row), not a bare "$", and
    their scale, thousands (rule 4: "Th" before "Ch$"; finding 164 found it read as printed)."""
    r, _ = read("andina-q1-2023")
    read_as = [(f.metric, f.value, f.scale_named, f.currency) for f in r.figures]
    assert read_as == [("total_assets", Decimal("2834908825000"), True, "CLP")]


def test_enbridge_moneys_scale_in_a_semicolon_list_beside_the_shares_scale():
    """Enbridge's Q3 2017 6-K (0000895728-17-000009), table 30, the statement of financial
    position: "(unaudited; millions of Canadian dollars; number of shares in millions)". Money's
    scale is millions; total assets were stored as printed, 163,441 (finding 164)."""
    r, _ = read("enbridge-q3-2017")
    ta = next(f for f in r.figures if f.metric == "total_assets")
    assert (ta.value, ta.scale_named, ta.currency) == (Decimal("163441000000"), True, "CAD")


def test_algonquin_or_on_a_per_share_basis_is_not_a_scale_of_shares_alone():
    """Algonquin's Q3 2017 release (0001628280-17-011565), EX-99.5 table 0: "In millions of
    Canadian dollars or on a per share basis unless otherwise noted (unaudited)" is money's
    millions: shares follow "or on a per share basis", as they do "except" (finding 164)."""
    r, _ = read("algonquin-q3-2017")
    got = {(f.metric, f.months): (f.value, f.currency) for f in r.figures
           if f.section_key == "EX-99.5"}
    assert got == {
        ("revenue", 3): (Decimal("443300000.0"), "CAD"),
        ("revenue", 9): (Decimal("1454500000.0"), "CAD"),
        ("net_income", 3): (Decimal("59400000.0"), "CAD"),
        ("net_income", 9): (Decimal("133100000.0"), "CAD"),
    }


def test_stmicro_rows_below_a_non_gaap_head_inside_the_table_are_not_read():
    """STMicroelectronics' Q2 2026 release (0000932787-26-000052), table 0: "U.S. GAAP (US$ m,
    except per share data) | Q2 2026 | Q1 2026 | Q2 2025 | Q/Q | Y/Y", then inside the same table
    "Non-U.S. GAAP1 (US$ m, ...)" with the same columns. Its non-GAAP operating income (269) and
    net income (291) were read as the quarter's (finding 159): rule 7 ends the table there. The
    U.S. GAAP rows (187, 222) print "-" under Y/Y and stay misaligned."""
    r, _ = read("stmicro-q2-2026")
    assert figures(r) == {("revenue", "2026-06-30", 3): Decimal("3487000000")}
    assert r.left == {"misaligned": 2}


def test_stmicro_its_us_gaap_rows_read_once_the_non_gaap_ones_stop():
    """STMicroelectronics' Q3 2026 release (0000932787-26-000086), table 0: the U.S. GAAP rows
    (operating income 367, net income 291) were left out as ambiguous beside the non-GAAP block's
    (429, 344) in the same table; they now read."""
    r, _ = read("stmicro-q3-2026")
    assert figures(r) == {
        ("revenue", "2026-09-30", 3): Decimal("3757000000"),
        ("operating_income", "2026-09-30", 3): Decimal("367000000"),
        ("net_income", "2026-09-30", 3): Decimal("291000000"),
    }


def test_pagseguro_a_margin_row_naming_non_gaap_is_not_a_heading():
    """PagSeguro's Q4 2024 release (0001628280-25-006745), table 1: "% Margin (non-GAAP)" prints
    percentages, no figure, between non-GAAP earnings before tax and "Net Income (GAAP)": it is not
    a heading row, so the GAAP net income below it still reads (rule 7)."""
    r, _ = read("pagseguro-q4-2024")
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.value, ni.table_no, ni.label) == (Decimal("599000000"), 1, "Net Income (GAAP)")


def test_thomson_reuters_segments_below_a_non_ifrs_heading_are_not_the_companys_revenue():
    """Thomson Reuters' Q2 2025 MD&A (0000950170-25-105085), EX-99.1 table 2, "Consolidated
    results": "IFRS Financial Measures" (revenues 1,785), then "Non-IFRS Financial Measures" and,
    below it, '"Big 3" Segments' revenues 1,458, which left the quarter's revenue ambiguous."""
    r, _ = read("thomson-reuters-q2-2025")
    got = figures(r)
    assert got[("revenue", "2025-06-30", 3)] == Decimal("1785000000")
    assert got[("revenue", "2025-06-30", 6)] == Decimal("3685000000")
    assert all(f.row_no < 7 for f in r.figures if f.section_key == "EX-99.1" and f.table_no == 2)


def test_stmicro_net_revenues_not_the_net_sales_above_them():
    """STMicroelectronics' Q2 2026 report (0000932787-26-000058), 6-K table 6: "Net sales" 3,481,
    "Other revenues" 6, "Net revenues" 3,487. They agree within 0.5%, and the first was read; its
    20-F's revenue is net revenues (2025: 11,754 + 46 = 11,800). Rule 6 reads the total (finding
    166)."""
    r, _ = read("stmicro-q2-2026-report")
    rev = next(f for f in r.figures if f.metric == "revenue")
    assert (rev.period_end, rev.months, rev.value, rev.label) == (
        date(2026, 6, 27), 3, Decimal("3487000000"), "Net revenues")


def test_coca_cola_femsa_total_revenues_settle_the_quarter():
    """Coca-Cola FEMSA's Q1 2020 release (0001292814-20-001535), 6-K table 8, its consolidated
    income statement: "Net revenues" 44,958, "Other operating revenues" 390, "Total revenues"
    45,348, 0.9% apart, left the quarter's revenue ambiguous and its operating and net income
    unanchored. The total is its 20-F's revenue (2023's release: 244,264 + 824 = 245,088)."""
    r, _ = read("coca-cola-femsa-q1-2020")
    assert figures(r) == {
        ("revenue", "2020-03-31", 3): Decimal("45348000000"),
        ("operating_income", "2020-03-31", 3): Decimal("5729000000"),
        ("net_income", "2020-03-31", 3): Decimal("2552000000"),
    }


def test_alcon_net_sales_and_other_revenues_is_the_revenue():
    """Alcon's Q2 2026 release (0001167379-26-000030), EX-99.2 table 6: "Net sales" 2,782,
    "Other revenues" 41, "Net sales and other revenues" 2,823 (the 20-F's revenue: 2025's
    10,401). The two disagreed and the quarter's revenue was left out (ambiguous); the total now
    reads, for the six months too."""
    r, _ = read("alcon-q2-2026")
    got = {k: v for k, v in figures(r).items() if k[0] == "revenue"}
    assert got == {("revenue", "2026-06-30", 3): Decimal("2823000000"),
                   ("revenue", "2026-06-30", 6): Decimal("5529000000")}


def test_stmicro_income_statement_owners_line_names_the_parent_company():
    """STMicroelectronics' Q2 2026 release (0000932787-26-000052), table 3, its income statement:
    "NET INCOME (LOSS) ATTRIBUTABLE TO PARENT COMPANY STOCKHOLDERS" read as a parent-only
    statement (rule 7), so the table was never read and its U.S. GAAP operating and net income
    (187, 222) stood nowhere. It is the owners' line (finding 165), at the statement's June 27."""
    r, _ = read("stmicro-q2-2026-statements")
    assert figures(r) == {
        ("revenue", "2026-06-27", 3): Decimal("3487000000"),
        ("operating_income", "2026-06-27", 3): Decimal("187000000"),
        ("net_income", "2026-06-27", 3): Decimal("222000000"),
    }
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.table_no, ni.attributable) == (3, True)


def test_brookfield_net_income_attributable_to_parent_company_is_the_owners():
    """Brookfield Business Partners' Q1 2016 report (0001047469-16-013281), EX-99.1 table 37:
    "Net (loss) income" (29) and "Net (loss) income attributable to parent company" (5). The
    table was read as a parent's; the owners' line, its 20-F years' basis, now reads."""
    r, _ = read("brookfield-business-q1-2016")
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.value, ni.attributable) == (Decimal("-5000000"), True)


def test_bbva_profit_attributable_to_parent_company_is_a_candidate():
    """BBVA's first half 2018 (0000842180-18-000010), 6-K tables 1 and 37: "Profit" 3,230 and
    "Profit attributable to parent company" 2,649, each printed alike in both. The owners' line is
    net income (rule 6); with no revenue line releases-3 left both out (unanchored: the candidates
    don't all agree); releases-4 reads the owners' line printed alike (rule 8)."""
    got = [f for figs in candidates("bbva-h1-2018").values() for f in figs
           if f.metric == "net_income"]
    assert sorted((f.value, f.attributable) for f in got) == [
        (Decimal("2649000000"), True), (Decimal("2649000000"), True),
        (Decimal("3230000000"), False), (Decimal("3230000000"), False)]
    r, _ = read("bbva-h1-2018")
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.value, ni.attributable, ni.table_no) == (Decimal("2649000000"), True, 1)
    assert r.left == {}


def test_a_month_and_two_digits_after_the_releases_year_are_a_day():
    """Rule 2 (finding 167): "Sep 26" is September 2026, "Dec-21" December 2021, but in a release
    of 2015 "December 31" is no December 2031: the digits are its day."""
    assert releases._all_dates("sep 26", 2026) == [date(2026, 9, 30)]
    assert releases._all_dates("dec-21", 2026) == [date(2021, 12, 31)]
    assert releases._all_dates("december 31", 2015) == []
    assert releases._all_dates("december 31 2015", 2015) == [date(2015, 12, 31)]


def test_ccu_december_31_over_its_years_is_the_balance_sheets_day():
    """CCU's Q4 2015 release (0001292814-16-003448), 6-K table 14, its balance sheet: "December 31
    | December 31" over "2015 | 2014", the year row one cell narrower. "December 31" alone read as
    December 2031, so that row was the head, and 2014's total assets (1,768,901) stood at December
    2015. Its digits are the day (finding 167): the year row heads the table, 2015's 1,823,357."""
    r, _ = read("ccu-q4-2015")
    assert figures(r)[("total_assets", "2015-12-31", None)] == Decimal("1823357000000")


def test_nexgen_a_month_row_over_a_year_row_inside_a_table_ends_it():
    """NexGen's Q2 2025 report (0001062993-25-013662), EX-99.2 table 6, eight quarters in two
    blocks: "Jun 30 | Mar 31 | Dec 31 | Sep 30" over "2025 | 2025 | 2024 | 2024", then the same
    months over "2024 | 2024 | 2023 | 2023". Read as one head, as the table's head is (finding
    167), the second block ends the table: Q2 2024's 13,196 is never Q2 2025's."""
    r, _ = read("nexgen-q2-2025")
    ni = [f for f in r.figures if f.metric == "net_income" and f.months == 3]
    assert [(f.value, f.table_no) for f in ni] == [(Decimal("-86693000"), 6)]


def test_greenpower_a_head_inside_a_table_on_two_rows_ends_it():
    """GreenPower's Q1 FY2021 report (0001062993-20-004262), EX-99.2 table 0: "June 30, | March 31,
    | ..." over "2020 | 2020 | 2019 | 2019", then "June 30, | March 31, | ..." over "2019 | 2019 |
    2018 | 2018". Neither inner row alone names a period, so 2019's rows read as 2020's and
    disagreed (ambiguous); read as one head (finding 167), they end the table."""
    r, _ = read("greenpower-q1-fy2021")
    assert figures(r) == {
        ("revenue", "2020-06-30", 3): Decimal("2272255"),
        ("net_income", "2020-06-30", 3): Decimal("-1429337"),
        ("total_assets", "2020-06-30", None): Decimal("14473657"),
    }


def test_sqm_a_spanish_month_heads_its_year():
    """SQM's Q4 2024 release (0000909037-25-000007), 6-K table 13, in English, heads its year
    columns "For the twelve months ended Dic. 31,". "Dic." was no month, so the year (net income
    -404.4, revenue 4,528.8) was never read (finding 168)."""
    r, _ = read("sqm-q4-2024")
    assert figures(r) == {
        ("net_income", "2024-12-31", 3): Decimal("120100000.0"),
        ("net_income", "2024-12-31", 12): Decimal("-404400000.0"),
        ("revenue", "2024-12-31", 3): Decimal("1073800000.0"),
        ("revenue", "2024-12-31", 12): Decimal("4528800000.0"),
    }


def test_america_movil_dic_beside_sep_is_a_period():
    """América Móvil's Q3 2016 release (0001292814-16-006916), 6-K table 5, its balance sheet:
    "Sep'16 | Dic'15". "Dic'15" named no period, so each row's second number stood under none
    (misaligned). As December 2015 (finding 168), September's total assets read."""
    r, _ = read("america-movil-q3-2016")
    assert figures(r) == {("total_assets", "2016-09-30", None): Decimal("1466394000000")}
    assert releases._all_dates("dic'15", 2016) == [date(2015, 12, 31)]
    assert releases._all_dates("31 de diciembre de 2024", 2024) == []  # "de": not an English form


def test_equinor_other_income_between_does_not_make_a_total():
    """Equinor's Q1 2016 release (0001140625-16-000109), 6-K table 5: "Revenues" 10,087, then
    "Net income from equity accounted investments" and "Other income" above "Total revenues and
    other income" 10,115. Not other revenue lines: rule 6 leaves both candidates, and rule 8 reads
    the first as before."""
    r, _ = read("equinor-q1-2016")
    rev = next(f for f in r.figures if f.metric == "revenue")
    assert (rev.value, rev.row_no) == (Decimal("10087000000"), 2)


def test_lithium_argentina_candidates_agree_or_not_whatever_their_order():
    """Lithium Argentina's Q2 2026 release (0001628280-26-055476): the quarter's net income is
    printed as 1,278 and the owners' 1,385 (thousands, EX-99.1 table 2) and as 1.3 (millions,
    EX-99.2 table 9, EX-99.5 table 0). Each is within 1.3's last digit, but 1,278 and 1,385 are
    not within it of each other: they disagree in any order (rule 8; finding 164 found them
    agreeing when 1.3 came first). No revenue: releases-3 left net income out (unanchored);
    releases-4 anchors the statement by its whole, 1,278, printed alike as 1.3 in the others, and
    reads its owners' line there (rule 8)."""
    got = [f for figs in candidates("lithium-argentina-q2-2026").values() for f in figs
           if f.metric == "net_income" and f.months == 3]
    assert sorted(f.value for f in got) == [Decimal("1278000"), Decimal("1300000.0"),
                                            Decimal("1300000.0"), Decimal("1385000")]
    for order in itertools.permutations(got):
        assert not releases._agree(list(order))
    r, _ = read("lithium-argentina-q2-2026")
    ni = next(f for f in r.figures if f.metric == "net_income" and f.months == 3)
    assert (ni.value, ni.attributable, ni.section_key, ni.table_no) == (
        Decimal("1385000"), True, "EX-99.1", 2)


def test_m_euro_is_millions_in_a_release_naming_chilean_pesos_too():
    """Only "M$" is Chile's thousands: "M€" and "M£" stay millions where a release names CLP."""
    assert releases.scale_and_currency(["M€"], m_dollar=False) == (1_000_000, "EUR")
    assert releases.scale_and_currency(["(M£)"], m_dollar=False) == (1_000_000, "GBP")


def test_orion_a_scale_in_the_row_label_takes_the_heads_currency():
    """Orion's Q4 2016 release (0001609804-17-000005), EX-99.1 table 0: the head reads "In EUR
    (except where noted)", the row "Revenue (million) | 276.3": rule 5, the scale's own text names
    no currency, so the table's head does (releases-3 first stored it with none)."""
    r, _ = read("orion-q4-2016")
    rev = next(f for f in r.figures if f.metric == "revenue" and f.months == 3)
    assert (rev.value, rev.scale, rev.currency) == (Decimal("276300000.0"), 1_000_000, "EUR")


def test_a_units_cell_scales_only_its_own_row():
    rows = table([["", "Unit", "Three months ended March 31, 2026"]],
                 [["Revenue", "M$", "861.6"], ["Gold sold", "oz", "200,000"],
                  ["Total assets", "$", "9,656,055"]])
    got = releases.read_table(rows, "", date(2026, 3, 31), 12)
    assert [(f.metric, f.value, f.scale_named) for f in got] == [
        ("revenue", Decimal("861600000.0"), True), ("total_assets", Decimal("9656055"), False)]


@pytest.mark.parametrize("label, metric", [
    ("Net sales", "revenue"),
    ("Total revenue – reported", "revenue"),
    ("Total revenue – adjusted1", None),
    ("Revenue ($ millions)", "revenue"),
    ("Net income attributable to equity holders of the Bank", "net_income"),
    ("Net income attributable to non-controlling interests", None),
    ("Net income attributable to the JV", None),
    ("Joint venture net income", None),
    ("Net income available to common shareholders", None),
    ("Profit for the period", "net_income"),
    ("Income", None),
    ("Loss from operations", "operating_income"),
    ("Total operating loss", "operating_income"),
    ("Underlying operating profit", None),
    ("Total assets", "total_assets"),
])
def test_labels(label, metric):
    assert releases.line_of(releases.key_of(label), "", None)[0] == metric


def test_a_loss_line_printed_both_ways_is_left_out():
    rows = table([["", "Three months ended March 31, 2026", "Three months ended March 31, 2025"],
                  ["(in thousands of U.S. dollars)", "", ""]],
                 [["Revenue", "1,000", "900"], ["Net loss", "(50)", "40"]])
    r = releases.Read()
    got = releases.read_table(rows, "", date(2026, 3, 31), 12, read=r)
    assert [(f.metric, f.value) for f in got] == [("revenue", Decimal("1000000"))]
    assert r.left == {"sign": 1}


def test_a_table_without_a_scale_is_read_as_printed_and_flagged():
    rows = table([["", "Three months ended March 31, 2026"]], [["Revenue", "1,234,567"]])
    got = releases.read_table(rows, "", date(2026, 3, 31), 12)
    assert [(f.value, f.scale, f.scale_named) for f in got] == [(Decimal("1234567"), 1, False)]


def test_disagreeing_candidates_are_left_out():
    one = table([["", "Three months ended March 31, 2026"], ["(in millions)", ""]],
                [["Revenue", "1,000"]])
    two = table([["", "Three months ended March 31, 2026"], ["(in millions)", ""]],
                [["Revenue", "800"]])
    r = releases.read([("EX-99.1", 0, one, ""), ("EX-99.1", 1, two, "")], date(2026, 3, 31))
    assert r.figures == [] and r.left == {"ambiguous": 2}


def test_one_figure_in_two_scales_reads_the_more_precise():
    one = table([["", "Three months ended March 31, 2026"], ["(in millions)", ""]],
                [["Revenue", "1,235"]])
    two = table([["", "Three months ended March 31, 2026"], ["(in thousands)", ""]],
                [["Revenue", "1,234,567"]])
    r = releases.read([("EX-99.1", 0, one, ""), ("EX-99.2", 0, two, "")], date(2026, 3, 31))
    assert [f.value for f in r.figures] == [Decimal("1234567000")]


def test_a_release_dated_after_its_filing_reads_as_of_its_filing():
    """BrasilAgro's 3Q20 release (0001292814-20-001730), filed 2020-05-07, gives 2020-09-30 as its
    period of report. Read as of that day its "3Q20" and "9M20" columns were Jul-Sep 2020's, a
    quarter that hadn't ended (silver on hermes, releases-1); as of its filing they are its fiscal
    Q3 2020's (a June year), Jan-Mar 2020, the day its balance sheet's column says (03/31/2020)."""
    fx = load("brasilagro-3q20-dated-later")
    assert releases.reading_day(date(2020, 9, 30), date(2020, 5, 7)) == date(2020, 5, 7)
    assert releases.reading_day(date(2020, 3, 31), date(2020, 5, 7)) == date(2020, 3, 31)
    assert releases.reading_day(None, date(2020, 5, 7)) == date(2020, 5, 7)
    r, _ = read("brasilagro-3q20-dated-later")
    assert figures(r) == {
        ("net_income", "2020-03-31", 3): Decimal("24625000"),
        ("net_income", "2020-03-31", 9): Decimal("85603000"),
        ("revenue", "2020-03-31", 3): Decimal("119898000"),
        ("total_assets", "2020-03-31", None): Decimal("1933623000"),
    }
    assert {f.currency for f in r.figures} == {"BRL"}
    tables = [(t["section_key"], t["table_no"], t["rows"], t["before"]) for t in fx["tables"]]
    stored = releases.read(tables, date(2020, 9, 30), releases.fye_month(fx["fiscal_year_end"]))
    assert {(f.metric, f.period_end.isoformat()) for f in stored.figures} == {
        ("net_income", "2020-09-30"), ("revenue", "2020-09-30")}  # what silver holds today


# releases-4: one test per rule, each with the case it must keep


def test_azul_a_reconciliation_reads_the_amounts_as_recorded():
    """Azul's 4Q24 release (0001292814-25-000525): its highlights print operating income
    "adjusted for non-recurring items" (1,238.6), and 6-K table 12 reconciles it: "4Q24
    Non-recurring Adjustments | As recorded | Adjustments | Adjusted", 1,121.5 + 117.1. releases-3
    read 1,238.6. Rule 7: the highlights are an adjusted view; the reconciliation's own reported
    number is read, citing its cell. Revenue's adjustments are nil: 5,545.5 stands, from the
    income statement as before."""
    r, _ = read("azul-4q24")
    oi = next(f for f in r.figures if f.metric == "operating_income")
    assert (oi.value, oi.months, oi.currency) == (Decimal("1121500000.0"), 3, "BRL")
    assert (oi.section_key, oi.table_no, oi.row_no, oi.col_no, oi.label) == (
        "6-K", 12, 4, 1, "Operating income")
    rev = next(f for f in r.figures if f.metric == "revenue")
    assert (rev.value, rev.table_no, rev.row_no) == (Decimal("5545500000.0"), 1, 4)
    assert r.left["adjusted"] == 2
    assert all(f.value != Decimal("1238600000.0") for f in r.figures)


def test_credit_suisse_bank_figures_stay_the_banks():
    """Credit Suisse AG's Q4 2021 6-K (0001370368-22-000014), co-filed by the Group: "Selected
    financial data – Bank". Its statements are the AG's own and read as before (the Group's
    releases filed under the AG's CIK can't be told apart from the tables alone: not fixed)."""
    r, _ = read("cs-bank-q4-2021")
    assert figures(r) == {
        ("net_income", "2021-12-31", 3): Decimal("-1359000000"),
        ("revenue", "2021-12-31", 3): Decimal("4656000000"),
        ("total_assets", "2021-12-31", None): Decimal("745162000000"),
    }


def test_hudbay_a_table_of_variances_is_not_read():
    """Hudbay's Q4 2021 MD&A (0001062993-22-005570), EX-99.2 table 27: "Increase (decrease) in
    components of profit or loss:" over "Revenues | 102.9 | 409.6", the change from 2020.
    releases-3 read 102.9 million as the quarter's revenue. Rule 7: not read; the quarter's
    revenue is the highlights' 425,170 thousand. A head's "Variance %" column beside the periods'
    is rule 2's and its table still reads (CAE)."""
    got = candidates("hudbay-q4-2021")
    assert got[("EX-99.2", 27)] == []
    r, _ = read("hudbay-q4-2021")
    assert figures(r)[("revenue", "2021-12-31", 3)] == Decimal("425170000")
    assert figures(r)[("revenue", "2021-12-31", 12)] == Decimal("1501998000")
    assert figures(r)[("net_income", "2021-12-31", 12)] == Decimal("-244358000")  # "Year ended"
    cae = candidates("cae-q3-fy2022")[("EX-99.1", 0)]
    assert any(f.metric == "revenue" and f.value == Decimal("848700000.0") for f in cae)


def test_cenovus_a_head_of_years_takes_its_period_from_the_line_before():
    """Cenovus's Q4 2024 statements (0001475260-25-000004, EX-99.2 table 1) head "Three Months
    Ended | Twelve Months Ended" over "2024 | 2023 | 2024 (1) | 2023" under "For the periods ended
    December 31,": no period cell named a day, so releases-3 read none of it and took the
    quarter's revenue from the U.S. Refining segment's non-GAAP table (6,574 million). Rule 2:
    the line dates the head's bare years."""
    r, _ = read("cenovus-q4-2024")
    assert figures(r) == {
        ("net_income", "2024-12-31", 3): Decimal("146000000"),
        ("net_income", "2024-12-31", 12): Decimal("3142000000"),
        ("revenue", "2024-12-31", 3): Decimal("12813000000"),
        ("revenue", "2024-12-31", 12): Decimal("54277000000"),
        ("total_assets", "2024-12-31", None): Decimal("56539000000"),
    }
    assert releases.period_line("For the periods ended December 31,") == (12, 31, None)
    assert releases.period_line("For the years ended September 30") == (9, 30, 12)
    assert releases.period_line("For the three and six months ended June 30") == (6, 30, None)
    assert releases.period_line("Years ended December 31, 2026 and 2025") is None  # dated


def test_brookfield_renewable_a_proportionate_basis_is_a_share_basis():
    """Brookfield Renewable's Q1 2020 report (0001533232-20-000011), EX-99.1 table 24:
    "HYDROELECTRIC OPERATIONS ON PROPORTIONATE BASIS" / "...for the three months ended March 31:"
    over "2020 | 2019", its share of one technology's revenue (386 million). The period line dates
    its bare years (rule 2), which left the quarter's revenue ambiguous beside the consolidated
    792 (which releases-3 read: the segment's years had no date). Rule 7: a proportionate basis
    is a share basis, as "(61.5% basis)" is; the consolidated quarter reads."""
    got = candidates("brookfield-renewable-q1-2020")
    assert got[("EX-99.1", 24)] == []
    r, _ = read("brookfield-renewable-q1-2020")
    assert figures(r)[("revenue", "2020-03-31", 3)] == Decimal("792000000")


def test_brookfield_renewable_a_line_naming_a_part_of_the_company_dates_nothing():
    """The same report (its tables giving a candidate under any reader, whole): "The following
    table presents our results for corporate for the three months ended March 31:" over "2020 |
    2019", Corporate's "Net loss | (73)" (EX-99.1 table 33; EX-99.3 table 25 reprints it). Dated
    by the line (rule 2), it was read as the company's net income for the quarter, beside its
    revenue of 792. A line naming a part of the company dates no table; nothing reads, as
    releases-3 read nothing."""
    got = candidates("brookfield-renewable-q1-2020")
    assert got[("EX-99.1", 33)] == [] and got[("EX-99.3", 25)] == []
    r, _ = read("brookfield-renewable-q1-2020")
    assert ("net_income", "2020-03-31", 3) not in figures(r)
    assert releases.period_line("The following table presents our results for corporate for the "
                                "three months ended March 31:") is None
    assert releases.period_line("The following table presents our proportionate results for wind "
                                "operations for the three months ended March 31:") is None
    assert releases.period_line("For the three months ended March 31:") == (3, 31, 3)


def test_brookfield_renewable_a_reprinted_table_is_one_witness():
    """Rule 8 anchors net income without the period's revenue only where two tables print it
    alike. Brookfield Renewable's Corporate table is printed cell for cell in EX-99.1 (table 33)
    and EX-99.3 (table 25): one table, not two. Dated by a line naming no part, each gives the
    quarter's -73; the reprint anchors nothing."""
    fx = load("brookfield-renewable-q1-2020")
    tables = {(t["section_key"], t["table_no"]): t for t in fx["tables"]}
    day = releases.reading_day(date.fromisoformat(fx["period"]), date.fromisoformat(fx["filed"]))
    cands = [f for key in (("EX-99.1", 33), ("EX-99.3", 25)) for f in releases.read_table(
        tables[key]["rows"], "For the three months ended March 31:", day, 12,
        section_key=key[0], table_no=key[1]) if f.metric == "net_income"]
    assert [f.value for f in cands] == [Decimal("-73000000")] * 2
    assert [f.value for f in releases.choose(cands, releases.Read())] == [Decimal("-73000000")]
    reprints = {("EX-99.3", 25): ("EX-99.1", 33)}
    r = releases.Read()
    assert releases.choose(cands, r, reprints) == [] and r.left == {"unanchored": 2}


def test_mindwalk_a_fiscal_label_is_not_a_bare_year():
    """MindWalk's FQ1 2027 release (0001193125-26-390719; a year ending April): "Quarter ended
    July 31" over "FQ1 2027 | FQ1 2026". The labels name fiscal years, not the quarter's calendar
    year: the line doesn't date them (dated July 31, 2026, "FQ1 2026" would be the year before's
    quarter, 3,161). The statement's 3,834 reads, as releases-3 read it."""
    r, _ = read("mindwalk-fq1-2027")
    assert figures(r)[("revenue", "2026-07-31", 3)] == Decimal("3834000")
    assert candidates("mindwalk-fq1-2027")[("EX-99.1", 0)] == []


def test_telefonica_brasil_the_consolidated_column_over_the_parent_companys():
    """Telefônica Brasil's Q3 2019 statements (0001292814-19-003688, 6-K table 1): "Company |
    Consolidated" over each's three- and nine-month columns. Net income (965,113 thousand) is the
    same in both, and releases-4 as first reviewed cited the Company column, the first. Rule 8: of
    agreeing figures in a table, the consolidated column's reads. Where the two disagree (revenue,
    10,855,208 against 11,046,748) nothing changes: ambiguous, as before."""
    r, _ = read("telefonica-brasil-q3-2019")
    ni = next(f for f in r.figures if f.metric == "net_income" and f.months == 3)
    assert (ni.value, ni.col_no, ni.parent) == (Decimal("965113000"), 11, False)
    assert ("revenue", "2019-09-30", 3) not in figures(r)
    parent = [f for f in candidates("telefonica-brasil-q3-2019")[("6-K", 1)] if f.parent]
    assert parent and all(f.col_no < 11 for f in parent)


def test_makemytrip_parentheses_in_cells_of_their_own():
    """MakeMyTrip's Q4 FY2016 summary (0001193125-16-593876, EX-99.1 table 0): "Results from
    Operating Activities | ($ | 34,498.0 | )". releases-3 read a profit of 34,498 thousand. Rule 6:
    the parentheses around the number are its sign. "Revenue | $ | 88,000.0" stays positive."""
    r, _ = read("makemytrip-q4-fy2016")
    got = figures(r)
    assert got[("operating_income", "2016-03-31", 3)] == Decimal("-34498000.0")
    assert got[("operating_income", "2016-03-31", 12)] == Decimal("-66827000.0")
    assert got[("revenue", "2016-03-31", 3)] == Decimal("88000000.0")


def test_fortis_a_year_to_date_is_the_fiscal_years_months():
    """Fortis's Q3 2018 statements (0001666175-18-000029), EX-99.2 table 8: "Year-to-Date" over
    "September 30 | 2018": nine months. releases-3 read its revenue 6,213 million as twelve.
    Rule 2: a year to date runs from the fiscal year's start; "Year ended" is still twelve."""
    r, _ = read("fortis-q3-2018")
    got = figures(r)
    assert got[("revenue", "2018-09-30", 9)] == Decimal("6213000000")
    assert ("revenue", "2018-09-30", 12) not in got
    assert releases._length("year-to-date", date(2018, 9, 30), 12) == 9
    assert releases._length("ytd", date(2024, 6, 30), 3) == 3  # a March year's first quarter
    assert releases._length("year to date", date(2025, 10, 3), 12) == 9  # a 52-53 week end
    assert releases._length("years ended december 31") == 12
    assert releases._length("accumulated previous year 2019-01-01 - 2019-12-31") == 12


def test_bbva_argentina_the_same_periods_of_previous_fiscal_years_name_no_length():
    """BBVA Argentina's Q2 2026 statements (0001292814-26-004838), EX-99.1 table 205:
    "COMPARATIVE WITH THE SAME PERIODS OF PREVIOUS FISCAL YEARS" over "06.30.26 | 06.30.25 | ...".
    releases-3 read its six months' net income (222,551 million pesos) as twelve. Rule 2: no
    length: not read (no_length). The quarter's net income now reads from the statement, its
    owners' line (rule 8)."""
    r, _ = read("bbva-argentina-q2-2026")
    got = figures(r)
    assert not [k for k in got if k[2] == 12]
    assert got[("net_income", "2026-06-30", 3)] == Decimal("126621467000")
    assert r.left["no_length"] > 0


def test_westport_a_restated_comparative_is_not_an_adjusted_view():
    """Westport's Q3 2018 MD&A (0001370416-18-000024), EX-99.1 table 0: "Selected Consolidated
    Statements of Operations Data" marks its 2017 columns "(Adjusted, Note 1)". releases-3 left
    the table out as an adjusted view. Rule 7: a mark over a comparative only; the quarter's and
    nine months' revenue read. A bare "Adjusted" column, or one over the period, is still a view."""
    r, _ = read("westport-q3-2018-selected")
    got = figures(r)
    assert got[("revenue", "2018-09-30", 3)] == Decimal("65500000.0")
    assert got[("revenue", "2018-09-30", 9)] == Decimal("209800000.0")
    assert releases._restated("(Adjusted, Note 1)", 2018)
    assert releases._restated("IIIQ 17 (adjusted)", 2018)
    assert releases._restated("Adjusted Three months ended 31 October 2017", 2018)
    assert not releases._restated("Adjusted", 2018)
    assert not releases._restated("Adjusted EBITDA", 2018)


def test_cresud_a_roman_quarter_with_a_restated_comparative():
    """Cresud's IIIQ FY2018 release (0001654954-18-005964), 6-K table 135, "Consolidated
    Results": "In ARS million | IIIQ 18 | IIIQ 17 (adjusted) | YoY Var | 9M 18 | 9M 17 (adjusted)".
    releases-3 left it out as adjusted, and read no quarter "IIIQ". Rules 2 and 7: a June year's
    third quarter, January-March 2018; the owners' net income, as the statement prints it."""
    r, _ = read("cresud-iiiq-fy2018")
    got = figures(r)
    assert got[("revenue", "2018-03-31", 3)] == Decimal("23704000000")
    assert got[("revenue", "2018-03-31", 9)] == Decimal("69630000000")
    assert got[("operating_income", "2018-03-31", 3)] == Decimal("3497000000")
    assert got[("net_income", "2018-03-31", 3)] == Decimal("183000000")
    assert releases._label_ends("ivq17", 6, calendar=False) == ([date(2017, 6, 30)], 3)


def test_telus_net_income_attributable_to_common_shares_is_the_owners():
    """TELUS's Q4 2017 statements (0001104659-18-007654, EX-99.2 table 9): "Net income
    attributable to Common Shares" (281) below "Net income" (282). TELUS prints no preferred
    dividends: rule 6 reads the common shares' line as the owners'. releases-3 read 282. TC
    Energy prints "Preferred share dividends" above its common shares' 1,463: not the owners'."""
    r, _ = read("telus-q4-2017")
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.value, ni.attributable, ni.row_no) == (Decimal("281000000"), True, 12)
    tc, _ = read("tc-energy-q4-2023")
    assert all(f.value != Decimal("1463000000") for f in tc.figures)


def test_kinross_common_shareholders_of_net_earnings_not_of_continuing_operations():
    """Kinross's Q3 2022 statements (0000701818-22-000009), EX-99.1 table 32: "Common
    shareholders" under "Net earnings (loss) from continuing operations attributable to:" (65.9),
    "...from discontinued operations..." (-1.0) and "Net earnings (loss) attributable to:" (64.9).
    releases-3 read the whole, 64.8. Rule 6: the last is the owners'; a heading naming continuing
    operations heads none."""
    r, _ = read("kinross-q3-2022")
    got = {f.months: f for f in r.figures if f.metric == "net_income"}
    assert (got[3].value, got[3].row_no) == (Decimal("64900000.0"), 30)
    assert got[9].value == Decimal("-499200000.0")
    assert releases.line_of("common shareholders", "net earnings (loss) attributable to", None,
                            common=True) == ("net_income", True)
    assert releases.line_of("common shareholders", "net earnings (loss) from continuing "
                            "operations attributable to", None, common=True) == (None, False)
    assert releases.line_of("preference equity shareholders", "net earnings attributable to",
                            None, common=True) == (None, False)


def test_seanergy_a_common_shares_line_its_whole_doesnt_prove_is_not_the_owners():
    """Seanergy's Q2 2026 release (0001140361-26-031674; its tables giving a candidate under any
    reader, whole), EX-99.1 table 9: "Net income / (loss) | 26,243 | ... | 35,894", then "Net
    income / (loss) attributable to common shareholders | 25,565 | ... | 35,141", no row between
    them, none naming non-controlling interests anywhere. Read as the owners', it took the
    preferred dividends off (finding 181). Rule 6: a common shares' line stands only where the
    whole less it is nothing or a number the release prints on a non-controlling interests'
    row: here the whole reads, as releases-3 read it."""
    r, _ = read("seanergy-q2-2026")
    got = {f.months: f for f in r.figures if f.metric == "net_income"}
    assert (got[3].value, got[3].row_no) == (Decimal("26243000"), 22)
    assert got[6].value == Decimal("35894000")
    assert r.left["common_unproven"] == 2


def test_united_maritime_a_common_shares_line_the_minority_proves():
    """United Maritime's H1 2025 release (0001140361-25-029857), EX-99.1 table 9: "Net income /
    (loss) | ... | (3,507)", "Net income / (loss) attributable to common shareholders | ... |
    (3,501)"; its statement's "Less: Net loss attributable to non-controlling interest | ... |
    (6)". The whole less the common shares' line is the minority's 6: the owners' line reads."""
    r, _ = read("united-maritime-h1-2025")
    got = {f.months: f for f in r.figures if f.metric == "net_income"}
    assert (got[6].value, got[6].attributable, got[6].row_no) == (Decimal("-3501000"), True, 21)


def test_galiano_a_common_shares_line_proven_across_the_release():
    """Galiano's Q3 2025 release (0001062993-25-016543): its highlights (EX-99.5 tables 1 and 2)
    print only "Net (loss) income attributable to common shareholders" ((38,636), (46,116)); its
    statement (EX-99.1 table 3) the whole (42,020), (49,858) and "Non-controlling interest |
    (3,384) | ... | (3,742)". The release proves the highlights' line: the owners' read."""
    r, _ = read("galiano-q3-2025")
    f = figures(r)
    assert f[("net_income", "2025-09-30", 3)] == Decimal("-38636000")
    assert f[("net_income", "2025-09-30", 9)] == Decimal("-46116000")


def test_hydro_one_a_common_shares_line_alone_is_not_read():
    """Hydro One's Q1 2019 release (0001712356-19-000017, all its tables): its highlights print
    only "Net income attributable to common shareholders | 171", which leaves out about 4 million
    of preferred dividends the release never names; no whole net income anywhere. Unproven, it
    isn't read (releases-3 read nothing)."""
    r, _ = read("hydro-one-q1-2019")
    assert not [f for f in r.figures if f.metric == "net_income"]
    assert r.left["common_unproven"] == 1


def test_algonquin_preferred_named_only_in_a_later_cell():
    """Algonquin's Q4 2025 release (0001174169-26-000014, all its tables): its own document lists
    "99.2 | Q1 2026 Common Share & Preferred Share Dividend Press Release", preferred in a later
    cell, so the release-wide check (first cells) finds none; its digest prints "Net earnings
    (loss) attributable to common shareholders | 29.4 | ... | 208.0", continuing operations' (the
    year's owners' figure is 180.8), and no whole. Unproven: nothing reads."""
    r, _ = read("algonquin-q4-2025")
    assert not [f for f in r.figures if f.metric == "net_income"]
    assert r.left["common_unproven"] == 4


def test_irsa_its_tenants_sales_are_not_its_revenue():
    """IRSA's IIQ FY2026 release (0000933267-26-000014; a June year), 6-K table 59: "Quarterly and
    cumulative tenants' sales as of December 31, 2025" over "(ARS million) | IIQ 26 | IIQ 25 | YoY
    Var", its shopping malls' sales and their "Total sales" (956,341). Dated by rule 2's Roman
    quarter, that total would leave the quarter's revenue ambiguous beside the statement's 152,667
    (and its operating and net income unanchored). Rule 7: its tenants' sales are not the
    company's; the statement reads, as releases-3 read it."""
    got = candidates("irsa-iiq-fy2026")
    assert got[("6-K", 59)] == []
    r, _ = read("irsa-iiq-fy2026")
    f = figures(r)
    assert f[("revenue", "2025-12-31", 3)] == Decimal("152667000000")
    assert f[("operating_income", "2025-12-31", 3)] == Decimal("25434000000")
    assert f[("net_income", "2025-12-31", 3)] == Decimal("69553000000")
    assert releases._label_ends("iiq 26", 6, calendar=False) == ([date(2025, 12, 31)], 3)


def test_galiano_a_per_share_amount_under_the_owners_words():
    """Galiano's Q1 2024 highlights (0001062993-24-009282, EX-99.5 table 2, "in 000's of US
    dollars, except per share amounts"): "Net (loss) income | (4,759)", then "Net (loss) income
    attributable to common shareholders | (0.02)", a per-share amount. Rule 6 makes the common
    shareholders' line the owners'; rule 8 doesn't take one under a thousandth of the whole its
    table prints (it would read -20 dollars): the whole, as releases-3 read it."""
    r, _ = read("galiano-q1-2024")
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.value, ni.attributable) == (Decimal("-4759000"), False)


def test_stellantis_owners_lines_alike_with_no_scale_beside_the_statements():
    """Stellantis' (FCA's) Q3 2019 report (0001605484-19-000088): its earnings-per-share notes
    (EX-99.1 tables 75 and 78) print "Net (loss)/profit attributable to owners of the parent |
    million | € | (179)", read with no scale; its statements print "Net (loss)/profit" (179)
    million, its income statement by activity financial services' 77 beside it, and the quarter's
    revenue is ambiguous (its activities' columns). Rule 8
    anchors net income by the owners' lines alike, but not with no scale named beside lines read
    in a named one that their tables don't print: left out (unscaled_beside_scaled), as releases-3
    left it (unanchored). The nine months' read by their revenue, 5,092 million."""
    r, _ = read("stellantis-q3-2019")
    got = figures(r)
    assert ("net_income", "2019-09-30", 3) not in got
    assert got[("net_income", "2019-09-30", 9)] == Decimal("5092000000")
    assert r.left["unscaled_beside_scaled"] > 0


def test_galiano_another_entitys_initials():
    """Galiano's Q4 2018 MD&A (0001062993-19-000792), EX-99.2 table 10: "a summary of selected
    financial information of the AGM", the Asanko Gold Mine joint venture the notes name in full.
    releases-3 read its revenue (74.2 million) as Galiano's. Rule 7: a name's initials are the
    name. Galiano's own balance sheet still reads."""
    got = candidates("galiano-q4-2018")
    assert got[("EX-99.2", 10)] == []
    r, fx = read("galiano-q4-2018")
    assert figures(r) == {("total_assets", "2018-12-31", None): Decimal("312615000")}
    assert "agm" in releases.investees("\n".join(t["before"] for t in fx["tables"]))


def test_aspen_the_ordinary_shareholders_share_after_preference_dividends_is_not_the_owners():
    """Aspen's Q3 2023 release (0001267395-23-000059), EX-99.1 table 6: "NET INCOME/(LOSS)" (86.3
    million), "Dividends paid on preference shares" (13.8), "Net income/(loss) attributable to
    ordinary shareholders" (72.5). Rule 6: what is left after dividends taken from net income is
    not the owners' line; net income reads (86.3; the nine months 305.2, not 269.2), as its XBRL's
    NetIncomeLoss does. GDS's H1 2020 statement (0001104659-20-115830) the same, after a cumulative
    dividend on its preferred shares: its net loss (193,078 thousand), not the ordinary
    shareholders' 219,745. Kept: Weibo's "Accretion to redeemable non-controlling interests"
    (0001104659-23-122031) takes nothing from its owners' line, which its own net income is
    (259,368 thousand); nor does a line naming them that prints no number."""
    r, _ = read("aspen-q3-2023")
    got = figures(r)
    assert got[("net_income", "2023-09-30", 3)] == Decimal("86300000.0")
    assert got[("net_income", "2023-09-30", 9)] == Decimal("305200000.0")
    assert r.left["after_dividends"] == 2
    r, _ = read("gds-q2-2020")
    assert figures(r)[("net_income", "2020-06-30", 6)] == Decimal("-193078000")
    r, _ = read("weibo-q3-2023")
    ni = next(f for f in r.figures if f.metric == "net_income")
    assert (ni.value, ni.attributable) == (Decimal("259368000"), True)
    assert "after_dividends" not in r.left


def test_nexgen_an_owners_row_under_a_loss_heading_is_a_loss():
    """NexGen's Q2 2020 statements (0001279569-20-001207), EX-99.1 table 4: "Loss attributable to:"
    over "Shareholders of NexGen Energy Ltd. | 18,245,709" and "Loss for the period | 18,472,349".
    Rule 8 anchors the quarter's net income by its wholes alike (no revenue) and takes the owners'
    row, which rule 6 read as printed: a profit of 18.2 million. Rule 6: an owners' row under a
    heading naming only a loss is a loss, as a label naming only one is. Kept: under "Net earnings
    (loss) attributable to:" the printed sign stands (Kinross's 64.9 million)."""
    r, _ = read("nexgen-q2-2020")
    got = figures(r)
    assert got[("net_income", "2020-06-30", 3)] == Decimal("-18245709")
    assert got[("net_income", "2020-06-30", 6)] == Decimal("-28183174")


def test_nexgen_an_owners_row_under_a_loss_before_its_profit_reads_the_other_way_round():
    """NexGen's Q2 2018 statements (0001279569-18-001658), EX-99.1 table 2: "Loss (profit) and
    comprehensive loss (profit) attributable to:" over "Shareholders of NexGen Energy Ltd. |
    24,304,876 | ... | (5,937,322)": a loss for the quarter, a profit for the half year (its Q3
    6-K's nine months, -13,064,983, are this half year's 5,937,322 less the quarter's 19,002,306).
    Rule 6 reads an owners' row under such a heading the other way round. Kept: a label naming a
    loss before its profit reads as printed, as Maxeon's "Net loss (income) attributable to the
    stockholders | (1,509)" (0001796898-23-000053) does: a loss, its "Net (loss) income" (1,461)
    less 48 to non-controlling interests."""
    r, _ = read("nexgen-q2-2018")
    got = figures(r)
    assert got[("net_income", "2018-06-30", 3)] == Decimal("-24304876")
    assert got[("net_income", "2018-06-30", 6)] == Decimal("5937322")
    r, _ = read("maxeon-q2-2023")
    got = figures(r)
    assert got[("net_income", "2023-07-02", 3)] == Decimal("-1509000")
    assert got[("net_income", "2023-07-02", 6)] == Decimal("18762000")
