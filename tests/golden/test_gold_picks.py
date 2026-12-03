"""Migration 177 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/picks/), through bronze -> silver -> gold
with their real SICs, once for the module.

- A business combination's registration statement (S-4, F-4) ranks after the company's own
  filings: Quetta Acquisition's F-4/A and SmartKem's S-4 tag other companies' figures as theirs;
  where one of its figures for a day contradicts the company's own report, none is read.
- A figure ranks after the others of its period when its own filing gives a part of it more than
  5 times larger: McDonald's DepreciationDepletionAndAmortization (111M a quarter, beside its cash
  flow statement's DepreciationAndAmortization 565M), Hooker's CostOfRevenue (4,269,000 beside
  CostOfGoodsAndServicesSold 43,151,000), Johnson & Johnson's total of cash and restricted cash
  with its disposal group (1,225M and 0 beside 21-25B); a total of zero beside a positive part too.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "picks"
QUETTA, SMARTKEM, MCD, HOOKER = "0001978528", "0001817760", "0000063908", "0001077688"
JNJ = "0000200406"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (QUETTA, "Quetta Acquisition Corp", "6770", "1231"),
    (SMARTKEM, "SmartKem, Inc.", "3674", "1231"),
    (MCD, "MCDONALDS CORP", "5812", "1231"),
    (HOOKER, "HOOKER FURNISHINGS Corp", "2510", "0131"),
    (JNJ, "JOHNSON & JOHNSON", "2834", "0103"),
]


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies")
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
        yield conn


def quarter(conn, company: str, metric: str, end: str) -> dict | None:
    cur = conn.cursor(row_factory=psycopg.rows.dict_row)
    cur.execute("SELECT * FROM gold.quarterly_financials WHERE company_id = %s AND metric = %s"
                " AND period_end = %s", (company, metric, end))
    return cur.fetchone()


def test_a_spacs_own_10q_wins_over_its_merger_statement(gold):
    """Quetta's 10-Q (0001493152-26-023415) gives 2026-03-31's total liabilities 5,389,398 and
    equity -5,494,249; its F-4/A (0001493152-26-052967), filed later, tags 9,745 and -9,745 for
    the same day, and gold read those."""
    q = quarter(gold, QUETTA, "total_liabilities", "2026-03-31")
    assert (q["value"], q["form"], q["accession_no"]) == (
        5_389_398, "10-Q", "0001493152-26-023415")
    q = quarter(gold, QUETTA, "stockholders_equity", "2026-03-31")
    assert (q["value"], q["form"]) == (-5_494_249, "10-Q")


def test_a_quarter_derived_from_the_merger_statement_is_not(gold):
    """Q2 2025's financing cash flow: the 10-Q's six months (-54,612,224) less Q1's (-54,902,224),
    290,000. Before, the F-4/A's six months (828,877, another company's) made it 55,731,101."""
    q = quarter(gold, QUETTA, "financing_cash_flow", "2025-06-30")
    assert q["value"] == 290_000



def test_a_merger_statement_that_contradicts_the_company_reads_nothing_for_that_day(gold):
    """Quetta's F-4/A gives 2025-12-31's total liabilities 8,482,517 where its 10-K says 5,068,335:
    the F-4/A's figures for that day are the target's, so its accounts payable (1,019,941) and
    receivables, which no report of Quetta's gives, are not read either."""
    assert quarter(gold, QUETTA, "total_liabilities", "2025-12-31")["value"] == 5_068_335
    assert quarter(gold, QUETTA, "accounts_payable", "2025-12-31") is None
    assert quarter(gold, QUETTA, "receivables", "2025-12-31") is None

def test_an_s4_that_signs_an_operating_loss_as_income_is_not_read(gold):
    """SmartKem's S-4 (0001104659-26-126378) tags Q2 2025's operating loss +4,372,000 and EPS
    -14.87; its 10-Q (0001558370-25-011221) gives -4,372,000 and -0.30."""
    q = quarter(gold, SMARTKEM, "operating_income", "2025-06-30")
    assert (q["value"], q["form"]) == (-4_372_000, "10-Q")
    assert quarter(gold, SMARTKEM, "eps_basic", "2025-06-30")["value"] == Decimal("-0.3")


def test_a_sub_line_tagged_as_the_whole_gives_way_to_the_whole(gold):
    """McDonald's Q2 2026 10-Q (0000063908-26-000073) tags DepreciationDepletionAndAmortization
    111,000,000 (a line of its income statement) and its cash flow statement's
    DepreciationAndAmortization 565,000,000: gold read the 111M."""
    q = quarter(gold, MCD, "depreciation_amortization", "2026-06-30")
    assert (q["value"], q["source_tag"], q["accession_no"]) == (
        565_000_000, "us-gaap:DepreciationAndAmortization", "0000063908-26-000073")


def test_a_cost_of_revenue_a_tenth_of_its_part_gives_way(gold):
    """Hooker's Q2 FY2027 10-Q (0001185185-26-003941): CostOfRevenue 4,269,000 beside
    CostOfGoodsAndServicesSold 43,151,000."""
    q = quarter(gold, HOOKER, "cost_of_revenue", "2026-08-02")
    assert (q["value"], q["source_tag"]) == (43_151_000, "us-gaap:CostOfGoodsAndServicesSold")


def test_a_total_with_the_disposal_group_below_the_total_without_it_gives_way(gold):
    """Johnson & Johnson's Q2 2024 10-Q (0000200406-24-000075) tags 2023-07-02's cash, equivalents
    and restricted cash including its disposal group 1,225M, beside 21,183M without it."""
    q = quarter(gold, JNJ, "cash_and_restricted_cash", "2023-07-02")
    assert q["value"] == 21_183_000_000


def test_a_total_of_zero_beside_a_positive_part_gives_way(gold):
    """Its Q1 2024 10-Q (0000200406-24-000049) tags the same total 0 for 2024-03-31, beside
    25,473M: gold read 0."""
    q = quarter(gold, JNJ, "cash_and_restricted_cash", "2024-03-31")
    assert (q["value"], q["source_tag"]) == (
        25_473_000_000, "us-gaap:CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")
