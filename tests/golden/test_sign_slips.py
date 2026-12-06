"""Migration 245 on real payloads: Covenant's, Bionano's, Capstone's, Grupo Simec's, Banco Santander
Chile's, PolyPid's and EoCene's companyfacts as stored in bronze on hermes (read 2026-12-05),
trimmed by trim_facts.py's rule (fixtures/sign_slips/), through bronze -> silver -> gold with their
real SICs, once for the module.

A figure that can be either sign isn't read where another figure of the metric and period gives it
at the same size with the other sign and its own filing says the other sign (net income beside its
EPS, EPS beside its net income), nor where its own filing says nothing and only the other sign has
its filing's word; nor, from a filing that slipped one so, a figure of the tag its filing says
the other sign of, or says nothing of for a period before the filing's own. Where both or neither
have their filing's word, the latest stands as before. An owners' line and the total one filing
gives with opposite signs within 2% take their word from the EPS and pretax income less tax
together, never the EPS alone; a net income line its own filing also gives with the other sign
has no word and is no twin, and so has net income from a filing whose EPS is unsigned.

best_facts is read as 240's and 245's migrations wrote it (copies: later migrations replace it);
the quarters, TTMs and the check's findings are gold's own, as built.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "sign_slips"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
COVENANT, BIONANO, CAPSTONE, SIMEC = "0000928658", "0001411690", "0000887151", "0000887153"
SANTANDER, POLYPID, EOCENE = "0001027552", "0001611842", "0001595353"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (COVENANT, "COVENANT LOGISTICS GROUP, INC.", "4213", "1231"),
    (BIONANO, "Bionano Genomics, Inc.", "3826", "1231"),
    (CAPSTONE, "Capstone Holding Corp.", "5030", "1231"),
    (SIMEC, "GRUPO SIMEC, S.A.B. de C.V.", "3312", "1231"),
    (SANTANDER, "BANCO SANTANDER CHILE", "6029", "1231"),
    (POLYPID, "PolyPid Ltd.", "3841", "1231"),
    (EOCENE, "EoCene Ltd.", "2834", "1231"),
]


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies, gold.financials_known,"
                     " gold.known_companies")
        conn.execute("DELETE FROM ops.company_builds")
        for company, name, sic, year_end in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        refresh_gold(conn, [c[0] for c in COMPANIES])
        conn.execute(temp_copy("240_release_net_income.sql", "gold.best_facts", "best_facts_240"))
        conn.execute(temp_copy("245_sign_slips.sql", "gold.best_facts", "best_facts_245"))
        yield conn


def best(conn, company: str, metric: str, start: str, end: str,
         body: str = "pg_temp.best_facts_245", day: str | None = None):
    """The figure best_facts reads for the period (as of `day`): (value, accession), or None."""
    row = conn.execute(
        f"SELECT value, accession_no FROM {body}(ARRAY[%s], %s::date) WHERE metric = %s"
        " AND period_start = %s::date AND period_end = %s::date",
        (company, day, metric, start, end)).fetchall()
    assert len(row) <= 1, row
    return row and (row[0][0], row[0][1]) or None


def quarter(conn, company: str, start: str, end: str, metric: str = "net_income"):
    row = conn.execute(
        "SELECT value, value_source, accession_no FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = %s AND period_start = %s::date"
        " AND period_end = %s::date", (company, metric, start, end)).fetchone()
    return row and tuple(row)


def ttm(conn, company: str, end: str, metric: str = "net_income"):
    row = conn.execute(
        "SELECT value FROM gold.derived_financials WHERE company_id = %s AND span = 'ttm'"
        " AND metric = %s AND period_end = %s::date", (company, metric, end)).fetchone()
    return row and row[0]


def sign_gaps(conn, company: str) -> list[tuple]:
    return conn.execute(
        "SELECT metric, period_end, detail->>'accession_no', (detail->>'figures')::int,"
        " (detail->>'twinned')::boolean FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = 'series_gap' AND detail->>'reason' = 'sign_slip' ORDER BY 1, 2",
        (company,)).fetchall()


def test_a_later_comparative_its_own_eps_contradicts_is_not_read(gold):
    """Covenant's 10-K of 2013 (0001008886-13-000025) gives 2011's quarters with every net income
    sign slipped beside the right EPS: Q1 2,464,000 beside -0.17, Q2 -1,655,000 beside 0.11, Q3
    11,213,000 beside -0.76, Q4 2,245,000 beside -0.15. 240 read the latest filing's, so 2011
    summed to a profit of 14,267,000 where every 10-K prints a loss of 14,267,000 (EPS -0.97).
    The 10-Qs' quarters are read; Q4, which only that 10-K gives, is the year less nine months."""
    k13 = "0001008886-13-000025"
    assert best(gold, COVENANT, "net_income", "2011-01-01", "2011-03-31",
                "pg_temp.best_facts_240") == (Decimal(2_464_000), k13)
    assert best(gold, COVENANT, "net_income", "2011-01-01", "2011-03-31") == (
        Decimal(-2_464_000), "0001008886-12-000075")
    assert quarter(gold, COVENANT, "2011-04-01", "2011-06-30") == (
        Decimal(1_655_000), "reported", "0001008886-12-000106")
    assert quarter(gold, COVENANT, "2011-07-01", "2011-09-30") == (
        Decimal(-11_213_000), "reported", "0001008886-12-000136")
    assert best(gold, COVENANT, "net_income", "2011-10-01", "2011-12-31") is None
    assert quarter(gold, COVENANT, "2011-10-01", "2011-12-31")[:2] == (
        Decimal(-2_245_000), "derived")
    assert ttm(gold, COVENANT, "2011-12-31") == Decimal(-14_267_000)
    # the left out quarters had a twin, or none to say which: no period is named
    assert sign_gaps(gold, COVENANT) == []
    # as of a day: the day before the 10-K of 2013 both read the 10-Q's loss; from its day 240
    # reads the 10-K's slipped profit and 245 still the loss
    k12 = "0001008886-12-000075"
    for day, was in (("2013-03-27", (Decimal(-2_464_000), k12)),
                     ("2013-03-28", (Decimal(2_464_000), k13))):
        assert best(gold, COVENANT, "net_income", "2011-01-01", "2011-03-31",
                    "pg_temp.best_facts_240", day) == was, day
        assert best(gold, COVENANT, "net_income", "2011-01-01", "2011-03-31", day=day) == (
            Decimal(-2_464_000), k12), day


def test_a_filing_that_slipped_a_quarter_gives_no_quarter_it_does_not_confirm(gold):
    """Bionano's 10-K of 2019 (0001628280-19-002959) gives 2017's quarters positive with no EPS
    beside them: Q3 5,085,452 where its 10-Q of 2018 gives -5,085,452 beside -1.74, Q1 5,685,530,
    Q2 6,674,458 and Q4 5,919,924 where no other filing gives them. 240's 2017 summed them to a
    profit of 23,365,364, the year both filings print as a loss. Q3 is the 10-Q's, Q4 the year
    less nine months; Q1 and Q2 are left out and named."""
    k19 = "0001628280-19-002959"
    assert best(gold, BIONANO, "net_income", "2017-01-01", "2017-03-31",
                "pg_temp.best_facts_240") == (Decimal(5_685_530), k19)
    assert quarter(gold, BIONANO, "2017-07-01", "2017-09-30") == (
        Decimal(-5_085_452), "reported", "0001564590-18-028130")
    assert quarter(gold, BIONANO, "2017-01-01", "2017-03-31") is None
    assert quarter(gold, BIONANO, "2017-04-01", "2017-06-30") is None
    assert quarter(gold, BIONANO, "2017-10-01", "2017-12-31")[:2] == (
        Decimal(-5_919_924), "derived")
    assert ttm(gold, BIONANO, "2017-12-31") == Decimal(-23_365_364)
    assert sign_gaps(gold, BIONANO) == [
        ("net_income", date(2017, 3, 31), k19, 1, False),
        ("net_income", date(2017, 6, 30), k19, 1, False)]


def test_a_year_both_filings_contradict_is_left_out_and_named(gold):
    """Capstone's 10-K of 2018 gives 2017's net loss of 1,755,000 beside EPS of 0.04, its own
    year: every net income line a loss beside a positive EPS, so its EPS is unsigned and gives the
    loss no word. Its 10-K of 2019 gives a profit of 1,755,000 beside -0.04, against its own EPS:
    the loss is read (its statement prints one). Each EPS is against its filing's net income, so
    neither is read, and the check names the year. That 10-K slipped its whole net income column:
    2018's 380,000 beside -0.01 (its statement prints a loss of 380,000) isn't read either, nor
    its EPS: the filing slipped both tags' signs for 2017, and its own year's word is the other
    sign. Nothing serves 2018, so it is named."""
    k18, k19 = "0001171843-18-001546", "0001171843-19-001915"
    assert best(gold, CAPSTONE, "net_income", "2017-01-01", "2017-12-31",
                "pg_temp.best_facts_240") == (Decimal(1_755_000), k19)
    assert best(gold, CAPSTONE, "net_income", "2017-01-01", "2017-12-31") == (
        Decimal(-1_755_000), k18)
    assert ttm(gold, CAPSTONE, "2017-12-31") == -1_755_000
    for metric in ("eps_basic", "eps_diluted"):
        assert best(gold, CAPSTONE, metric, "2017-01-01", "2017-12-31") is None, metric
    for metric in ("net_income", "eps_basic", "eps_diluted"):
        assert best(gold, CAPSTONE, metric, "2018-01-01", "2018-12-31") is None, metric
    assert sign_gaps(gold, CAPSTONE) == [
        ("eps_basic", date(2017, 12, 31), k19, 2, True),
        ("eps_basic", date(2018, 12, 31), k19, 1, False),
        ("eps_diluted", date(2017, 12, 31), k19, 2, True),
        ("eps_diluted", date(2018, 12, 31), k19, 1, False),
        ("net_income", date(2018, 12, 31), k19, 2, False)]


def test_a_slip_is_read_from_the_filing_whose_eps_agrees_and_a_correction_stays(gold):
    """Grupo Simec's 20-Fs of 2022 and 2023 give the owners' share of 2020 as -2,798,083,000
    beside EPS of 6.04 (and 2019's as 1,639,858,000 beside -3.52): 240 read them. Its 20-F of 2021
    gives 2,798,188,000 and 2019's -1,635,909,000, which are read. 2021's owners' share is
    -9,445,867,000 beside 20.41 in the 20-Fs of 2022 and 2023, and 9,444,208,000 beside 20.41 in
    the 20-F of 2024, the one read before and after."""
    assert best(gold, SIMEC, "net_income", "2020-01-01", "2020-12-31",
                "pg_temp.best_facts_240") == (Decimal(-2_798_083_000), "0001213900-23-034743")
    assert best(gold, SIMEC, "net_income", "2020-01-01", "2020-12-31") == (
        Decimal(2_798_188_000), "0000891092-21-004699")
    assert best(gold, SIMEC, "net_income", "2019-01-01", "2019-12-31") == (
        Decimal(-1_635_909_000), "0000891092-21-004699")
    assert best(gold, SIMEC, "net_income", "2021-01-01", "2021-12-31") == (
        Decimal(9_444_208_000), "0001213900-24-099265")
    assert sign_gaps(gold, SIMEC) == []


def test_an_owners_share_its_eps_and_arithmetic_contradict_gives_way_to_the_total(gold):
    """Banco Santander Chile's 20-Fs of 2023 and 2024 give 2021's owners' share as -842,467M
    beside a total of 852,428M (1.2% apart), EPS of 4.471 and pretax income of 1,074,092M less
    tax of 221,664M, the total: the owners' share slipped. Its 20-F of 2022 gives the same
    -842,467M beside 4.487 with no pretax income: the same slip. 240 read -842,467M; 245 reads the
    total, the one figure the filings confirm. 2020's pair (-547,614M beside 552,730M) is read as
    the total before and after: the 20-F of 2023 tags it us-gaap ProfitLoss too."""
    k24 = "0001213900-24-015910"
    assert best(gold, SANTANDER, "net_income", "2021-01-01", "2021-12-31",
                "pg_temp.best_facts_240") == (Decimal(-842_467_000_000), k24)
    assert best(gold, SANTANDER, "net_income", "2021-01-01", "2021-12-31")[0] == 852_428_000_000
    assert ttm(gold, SANTANDER, "2021-12-31") == 852_428_000_000
    for body in ("pg_temp.best_facts_240", "pg_temp.best_facts_245"):
        assert best(gold, SANTANDER, "net_income", "2020-01-01", "2020-12-31",
                    body)[0] == 552_730_000_000, body


def test_a_filing_that_gives_a_figure_both_ways_is_no_witness(gold):
    """PolyPid's 20-Fs of 2022 and 2023 give 2021's net loss of 42,601,000 beside a common
    holders' share of 42,601,000, the same figure positive, and their losses per share unsigned
    (2.28; 68.27 in its 20-F of 2024, after a reverse split). Taken at their EPS's word, every net
    loss of 2021 would give way to the common holders' share; a filing that gives one figure with
    both signs says nothing of either, and its line is no twin of another filing's: each year
    stays the latest filing's, as before (2019 and 2020 too: a pair beside unsigned losses per
    share and no pretax income)."""
    for start, end, value, accession in (
            ("2019-01-01", "2019-12-31", -6_905_000, "0001213900-22-009722"),
            ("2020-01-01", "2020-12-31", -36_869_000, "0001213900-23-025399"),
            ("2021-01-01", "2021-12-31", -42_601_000, "0001213900-24-020424")):
        for body in ("pg_temp.best_facts_240", "pg_temp.best_facts_245"):
            assert best(gold, POLYPID, "net_income", start, end, body) == (
                Decimal(value), accession), (end, body)
    assert ttm(gold, POLYPID, "2021-12-31") == -42_601_000


def test_a_filing_whose_eps_is_unsigned_says_nothing_of_net_income(gold):
    """EoCene's (Galmed's) 20-Fs give its losses per share as positive numbers (0.71 beside 2022's
    net loss of 17,866,000; 10.65 and 127.8 after reverse splits), none negative. Its 20-F of 2025
    gives 2022's total as 17,900,000 beside the owners' -17,866,000, pretax income of 17,866,000
    and EPS of 127.8, all positive; its 20-F of 2023 every line a loss (-17,900,000 and
    -17,866,000) beside 0.71, so its EPS is unsigned in every filing with none negative. Read as
    signed, that EPS and pretax income made the total the year (17,900,000); unsigned, they say
    nothing, and the owners' line stands, as before (2023 too: -6,912,000, not the 20-F of 2026's
    total of 10,300,000; 2021 the 20-F of 2024's, not an earlier copy)."""
    for start, end, value, accession in (
            ("2021-01-01", "2021-12-31", -32_467_000, "0001493152-24-013203"),
            ("2022-01-01", "2022-12-31", -17_866_000, "0001641172-25-002362"),
            ("2023-01-01", "2023-12-31", -6_912_000, "0001493152-26-014182")):
        for body in ("pg_temp.best_facts_240", "pg_temp.best_facts_245"):
            assert best(gold, EOCENE, "net_income", start, end, body) == (
                Decimal(value), accession), (end, body)
    assert ttm(gold, EOCENE, "2022-12-31") == -17_866_000
