"""Migration 221 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/q4_basis/), through bronze -> silver -> gold
with their real SICs and year ends, once for the module.

1. A fiscal Q4 derived from a year a later filing changed, less nine months no filing changed, is
   the year as filed by the last day a filing gave the nine months (none by then: as its first
   annual report gave it), cited to the year's own report. A 10-K/A whose year a later 10-Q's nine
   months confirm stands. A year filed as zero or as the latest figure with the other sign is no
   basis: a slip, not a presentation. The year itself, and the TTM at its end (the annual
   column), stay the latest filing's.
2. A filing that isn't an annual report giving a quarter ending on a year's last day at 1,000 or
   1,000,000 times the year its annual reports give (the year in another scale under a quarter's
   dates) gives none of its figures for that quarter.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "q4_basis"
BDX, SEGG, FCCN, FORM = "0000010795", "0001673481", "0001131903", "0001039399"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (BDX, "BECTON DICKINSON & CO", "3841", "0930"),
    (SEGG, "Sports Entertainment Gaming Global Corp", "7372", "1231"),
    (FCCN, "SPECTRAL CAPITAL Corp", "7374", "1231"),
    (FORM, "FORMFACTOR INC", "3674", "1226"),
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


def quarter(conn, company: str, metric: str, start: str, end: str):
    return conn.execute(
        "SELECT value, value_source, accession_no, source_accessions"
        " FROM gold.quarterly_financials WHERE company_id = %s AND metric = %s"
        " AND period_start = %s AND period_end = %s",
        (company, metric, start, end)).fetchone()


def test_a_year_restated_years_later_less_its_nine_months_as_filed(gold):
    """Becton Dickinson's FY2024 revenue: 20,178M in its FY2024 and FY2025 10-Ks, 16,820M in its
    FY2026 10-K (a later presentation); the nine months 14,741M in its 10-Qs of 2024 and 2025,
    never recast. Q4 was 16,820 - 14,741 = 2,079M; on the nine months' basis it is 5,437M, cited
    to the FY2024 10-K. The year itself stays the latest filing's, and so does the TTM at its end
    (the four quarters sum to 20,178M on the nine months' basis)."""
    assert quarter(gold, BDX, "revenue", "2024-07-01", "2024-09-30") == (
        Decimal(5_437_000_000), "derived", "0000010795-24-000084",
        ["0000010795-25-000072", "0000010795-24-000084"])
    assert gold.execute(
        "SELECT value FROM gold.best_facts(ARRAY[%s]) WHERE metric = 'revenue'"
        " AND period_type = 'annual' AND period_end = '2024-09-30'", (BDX,)).fetchone() == (
        Decimal(16_820_000_000),)
    assert gold.execute(
        "SELECT value FROM gold.derived_financials WHERE company_id = %s"
        " AND span = 'ttm' AND metric = 'revenue' AND period_end = '2024-09-30'",
        (BDX,)).fetchone() == (Decimal(16_820_000_000),)


def test_the_year_as_of_the_nine_months_last_filing(gold):
    """Sports Entertainment Gaming's 2020 net income: -809,047 in its 10-K, -3,166,547 in its
    10-K/A of 2021-06-28, -5,812,663 in its 2021 10-K. The nine months (-618,464) were given
    again on 2021-11-15, after the 10-K/A: Q4 is the 10-K/A's year less them, -2,548,083, not
    -5,194,199."""
    assert quarter(gold, SEGG, "net_income", "2020-10-01", "2020-12-31")[:3] == (
        Decimal(-2_548_083), "derived", "0001213900-21-034278")


def test_a_correction_the_nine_months_confirm_stands(gold):
    """Its 2021 revenue: 68,527,394 in the 10-K, 16,409,922 in the 10-K/A of 2023-05-10 (under
    another tag; the Revenues tag changed on 2023-06-15). The nine months (14,035,328) were filed
    on 2023-05-24, after the correction: Q4 is the corrected year less them."""
    assert quarter(gold, SEGG, "revenue", "2021-10-01", "2021-12-31")[:2] == (
        Decimal(2_374_594), "derived")


def test_a_year_filed_with_the_other_sign_is_no_basis(gold):
    """FormFactor's 2010 depreciation and amortization: -28,155,000 in its 10-K of 2012-02-21,
    28,155,000 in its 10-K of 2013-03-13; the nine months 24,720,000 in its 10-Q of 2011-10-27,
    before either. The first-filed year would leave a negative quarter (no quarter at all): Q4 is
    the latest year less the nine months, as before 221."""
    assert quarter(gold, FORM, "depreciation_amortization", "2010-09-26", "2010-12-25")[:3] == (
        Decimal(3_435_000), "derived", "0001445305-13-000585")


def test_a_year_in_thousands_under_a_quarter_s_dates(gold):
    """Spectral Capital's S-1 of 2026-07-20 and S-1/A of 2026-08-05 give Oct-Dec 2025 revenue of
    21,839,868,000, 1,000 times its 2025 10-K's year (21,839,868), and every other figure of the
    quarter so (EPS and share counts equal to the year's). None is read: Q4 is the year less the
    nine months, 18,700,622."""
    for acc in ("0001213900-26-079360", "0001213900-26-085798"):
        assert gold.execute(
            "SELECT count(*) FROM gold.best_facts(ARRAY[%s]) WHERE accession_no = %s"
            " AND period_type = 'quarter' AND period_end IN ('2024-12-31', '2025-12-31')",
            (FCCN, acc)).fetchone() == (0,), acc
    assert quarter(gold, FCCN, "revenue", "2025-10-01", "2025-12-31")[:2] == (
        Decimal(18_700_622), "derived")
    assert quarter(gold, FCCN, "eps_basic", "2025-10-01", "2025-12-31") is None
