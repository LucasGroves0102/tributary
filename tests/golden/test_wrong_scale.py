"""Migration 224 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-04), trimmed by trim_facts.py's rule (fixtures/wrong_scale/), through bronze -> silver ->
gold with their real SICs and year ends, once for the module.

A report in the wrong scale (every money figure a thousand times too large or too small) isn't
read: at least three of its money figures are 1,000 or 1,000,000 times what two or more of the
company's other reports give the tag, unit and period, ten times as many as agree; its own EPS
times its share count says the same of its net income; and no count on a day the company's
reports give within 200 days makes its net income.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "wrong_scale"
DYADIC, GSBC, NCE = "0001213809", "0000854560", "0000105744"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (DYADIC, "DYADIC INTERNATIONAL INC", "2836", "1231"),
    (GSBC, "GREAT SOUTHERN BANCORP, INC.", "6022", "1231"),
    (NCE, "New Concept Energy, Inc.", "1311", "1231"),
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


def quarter(conn, company: str, metric: str, start: str | None, end: str):
    row = conn.execute(
        "SELECT value, accession_no FROM gold.quarterly_financials WHERE company_id = %s"
        " AND metric = %s AND period_start IS NOT DISTINCT FROM %s::date AND period_end = %s",
        (company, metric, start, end)).fetchone()
    return row and (row[0], row[1])


def test_a_report_a_thousand_times_too_large_is_not_read(gold):
    """Dyadic's 10-Q for Q1 2022 (0001437749-22-012148) gives total assets of 18,530,241,000 (its
    other reports: 21.3M and 17.2M) and its Q1 2021 comparatives the same way; its EPS of -0.09
    times its 28,264,157 shares is a thousandth of its net loss of 2,491,665,000. Its balance
    sheet day has no other report: no figure, not a wrong one. Q1 2021 comes from that quarter's
    own 10-Q."""
    assert quarter(gold, DYADIC, "total_assets", None, "2022-03-31") is None
    assert quarter(gold, DYADIC, "revenue", "2021-01-01", "2021-03-31") == (
        Decimal(460_520), "0001437749-21-012046")
    assert quarter(gold, DYADIC, "operating_cash_flow", "2021-01-01", "2021-03-31")[0] == \
        Decimal(-1_906_513)
    # the half year less Q1 (it read 1,902,205,217)
    assert quarter(gold, DYADIC, "operating_cash_flow", "2021-04-01", "2021-06-30")[0] == \
        Decimal(-2_401_270)


def test_a_report_in_thousands_tagged_as_dollars_is_not_read(gold):
    """Great Southern Bancorp's 10-Q for Q3 2020 (0000927089-20-000515) gives total assets of
    5,443,010 for a $5.4B bank, and its 2019 comparatives the same way, which replaced the 2019
    10-Q's figures; its EPS times its 13,880,570 shares is 1,000 times its net income. Its weighted
    shares elsewhere are in thousands (14,084): only counts on a day may excuse a report."""
    assert quarter(gold, GSBC, "total_assets", None, "2020-09-30") is None
    assert quarter(gold, GSBC, "net_income", "2019-07-01", "2019-09-30") == (
        Decimal(19_732_000), "0000927089-19-000412")
    # the year less the nine months (it read 211,190,288 with the thousandths' nine months)
    assert quarter(gold, GSBC, "revenue", "2019-10-01", "2019-12-31")[0] == Decimal(52_637_000)


def test_a_report_in_the_right_scale_among_reports_in_the_wrong_one_stays(gold):
    """New Concept Energy's 10-Q/A for Q2 2011 (0001010549-11-001019) is in dollars; its 10-Ks
    and 2012 10-Qs give the same figures in thousands tagged as dollars, so its figures are 1,000
    times theirs. Its weighted shares are in thousands too (1,947), so its EPS says the same; its
    10-Ks' count of 1,946,935 shares makes its net income of 66,000 at 0.03 a share."""
    assert quarter(gold, NCE, "revenue", "2011-04-01", "2011-06-30") == (
        Decimal(1_013_000), "0001010549-11-001019")
    assert quarter(gold, NCE, "total_assets", None, "2011-06-30") == (
        Decimal(23_885_000), "0001010549-11-001019")
