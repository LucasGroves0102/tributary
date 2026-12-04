"""Migration 215 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/shells/), through bronze -> silver -> gold
with their real SICs and year ends, once for the module.

1. A shell's balance sheet (a newly formed registrant's, a SPAC's before its IPO) isn't the
   business's: a filing whose total assets for a day are under a thousandth of the company's own
   reports' that day (or on both sides within 200 days) gives none of its figures for the day,
   and none at all when that day is its own latest balance sheet. One figure in two scales is no
   shell.
2. An annual report's quarter that equals a year's figure is the year under a quarter's dates:
   ranked after the tag's other filings, unless a 10-Q gives the quarter the same value.
3. A part of revenue tagged as the whole ranks after it; a bank's fee income isn't its revenue.
4. A figure for a period ending after its filing was filed isn't read.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "shells"
HMH, CLMT, CLMT_LP, OPEN = "0002021880", "0002013745", "0001340122", "0001801169"
LH, GE, FVCB, GSUN, TWI, BRVO = ("0000920148", "0000040545", "0001675644", "0001826376",
                                 "0000899751", "0001444839")
COMPANIES = [  # company_id, name, SIC, fiscal year end, CIKs (silver.companies on hermes)
    (HMH, "HMH Holding Inc", "3533", "1231", [HMH]),
    (CLMT, "Calumet, Inc. /DE", "2911", "1231", [CLMT, CLMT_LP]),
    (OPEN, "Opendoor Technologies Inc.", "6531", "1231", [OPEN]),
    (LH, "LABCORP HOLDINGS INC.", "8071", "1231", [LH]),
    (GE, "GENERAL ELECTRIC CO", "3600", "1231", [GE]),
    (FVCB, "FVCBankcorp, Inc.", "6022", "1231", [FVCB]),
    (GSUN, "Golden Sun Technology Group Ltd.", "8200", "0930", [GSUN]),
    (TWI, "TITAN INTERNATIONAL INC", "3312", "1231", [TWI]),
    (BRVO, "Bravo Multinational Inc.", "7990", "1231", [BRVO]),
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
        for company, name, sic, year_end, ciks in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            for cik in ciks:
                conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                             (cik, company))
                store_payload(conn, cik,
                              gzip.decompress((HERE / f"CIK{cik}.json.gz").read_bytes()))
            refresh_silver(conn, ciks)
        refresh_gold(conn, [c[0] for c in COMPANIES])
        yield conn


def versions(conn, company: str, accession: str) -> set[tuple[str, str, Decimal]]:
    """best_facts' versions of the filing: what gold may pick from."""
    return {(m, str(end), v) for m, end, v in conn.execute(
        "SELECT metric, period_end, value FROM gold.best_facts(ARRAY[%s]) WHERE accession_no = %s",
        (company, accession))}


def quarter(conn, company: str, metric: str, end: str, start: str | None = None):
    return conn.execute(
        "SELECT value FROM gold.quarterly_financials WHERE company_id = %s AND metric = %s"
        " AND period_end = %s AND (%s::date IS NULL OR period_start = %s::date)",
        (company, metric, end, start, start)).fetchone()


def value(conn, company: str, metric: str, end: str, start: str | None = None):
    row = quarter(conn, company, metric, end, start)
    return None if row is None else row[0]


def test_a_shell_s_own_report_gives_nothing(gold):
    """HMH's Q1 2026 10-Q (0001628280-26-031295) is the newly formed registrant's own: total
    assets $10 at 2026-03-31, its latest balance sheet, beside the business's 1,357.7M at
    2025-12-31 and 1,362.6M at 2026-06-30. 198 (1) ranked the business's equity statement after
    it, so 214 read HMH's equity at 2026-03-31 as 10."""
    assert versions(gold, HMH, "0001628280-26-031295") == set()
    assert value(gold, HMH, "stockholders_equity", "2026-03-31") == 709_927_000
    assert value(gold, HMH, "total_assets", "2026-03-31") is None
    assert value(gold, HMH, "total_assets", "2026-06-30") == 1_362_565_000


def test_a_successor_s_shell_quarter_leaves_a_gap_not_100(gold):
    """Calumet, Inc.'s Q2 2024 10-Q (0002013745-24-000011) is the new corporation's before the
    partnership (CIK 0001340122) converted into it: total assets $100 beside 2,731.6M at
    2024-03-31 and 2,640.1M at 2024-09-30. No XBRL gives the business's 2024-06-30 balance
    sheet, so the day's total assets are a gap; its equity comes from the restated 10-Q's."""
    assert versions(gold, CLMT, "0002013745-24-000011") == set()
    assert value(gold, CLMT, "total_assets", "2024-06-30") is None
    assert value(gold, CLMT, "stockholders_equity", "2024-06-30") == -566_400_000
    assert value(gold, CLMT, "total_assets", "2024-03-31") == 2_731_600_000


def test_a_spac_s_year_end_column_is_not_the_business_s(gold):
    """Opendoor's CIK is its SPAC's: the SPAC's 10-Qs of 2020 give 2019-12-31 total assets of
    $52,673 and equity of -21,631 beside Opendoor's own 2,231.7M and -733M (10-Ks of 2021 and
    2023). The SPAC's later balance sheets hold its trust (415M) and stay read: no size tells
    them apart (finding 109)."""
    for acc in ("0001104659-20-069851", "0001104659-20-094657", "0001104659-20-121496"):
        assert not {v for v in versions(gold, OPEN, acc) if v[1] == "2019-12-31"}, acc
    assert value(gold, OPEN, "stockholders_equity", "2019-12-31") == -733_000_000
    assert value(gold, OPEN, "total_assets", "2019-12-31") == 2_231_684_000


def test_one_figure_in_two_scales_is_no_shell(gold):
    """Golden Sun's 2025 6-K gives total assets of 12,349,215 at 2024-03-31 beside its 2024 6-K's
    16,439,934,000 and its 17,083,469 at 2024-09-30 beside the 2025 20-F's 17,083,469,000: the
    filer's own scale slip, not a shell, so the 6-K stays read (the checks' business)."""
    assert value(gold, GSUN, "total_assets", "2024-03-31") == 12_349_215


def test_a_year_under_a_quarter_s_dates_ranks_after_the_quarter(gold):
    """LabCorp's 10-K of 2017 (0000920148-17-000018) gives 2014's revenue (6,011.6M) and net
    income (511.2M, the year other 10-Ks give) as Q1 2014's; its 10-Qs say 1,430.7M and
    113.1M."""
    assert value(gold, LH, "revenue", "2014-03-31", "2014-01-01") == 1_430_700_000
    assert value(gold, LH, "net_income", "2014-03-31", "2014-01-01") == 113_100_000


def test_a_quarter_a_10q_agrees_with_stays(gold):
    """Titan's Q2 2018 EPS was restated to 0.06 (10-K of 2019, 10-Q of 2019), and its 2018 EPS
    is 0.06 too: the 10-Q's agreement keeps it, not the original 10-Q's 0.02."""
    assert value(gold, TWI, "eps_basic", "2018-06-30", "2018-04-01") == Decimal("0.06")


def test_a_part_of_revenue_ranks_after_the_whole(gold):
    """GE's 10-K of 2017 (0000040545-17-000010) gives GE Capital's revenues as Revenues for each
    quarter of 2015 (2,585M for Q4) beside sales of goods and services (30,614M)."""
    for end in ("2015-03-31", "2015-06-30", "2015-09-30", "2015-12-31"):
        v = value(gold, GE, "revenue", end)
        assert v is not None and v > 20_000_000_000, (end, v)


def test_a_bank_s_fee_income_is_not_its_revenue(gold):
    """FVCBankcorp tags its service fees (458K for Q1 2026) under the contract revenue tag beside
    net interest income of 17,404K, and no noninterest income to sum with it: revenue is a gap,
    net interest income stays."""
    assert not {v for v in versions(gold, FVCB, "0001675644-26-000059") if v[0] == "revenue"
                and v[2] < 1_000_000}
    assert value(gold, FVCB, "revenue", "2026-03-31", "2026-01-01") is None
    assert value(gold, FVCB, "net_interest_income", "2026-03-31", "2026-01-01") == 17_404_000


def test_a_period_ending_after_its_filing_is_not_read(gold):
    """Bravo Multinational's 10-Q filed 2023-07-28 (0001091818-23-000140) dates its balance sheet
    2023-07-30."""
    assert not {v for v in versions(gold, BRVO, "0001091818-23-000140") if v[1] == "2023-07-30"}
    assert value(gold, BRVO, "total_assets", "2023-07-30") is None
