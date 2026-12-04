"""Migration 193's CET1 rule on real payloads: three banks' companyfacts as stored in bronze on
hermes (2026-12-03), trimmed by trim_facts.py's rule to fiscal 2021-2022 (fixtures/cet1/), through
bronze -> silver -> gold with their real SICs, once for the module; gold's refresh runs the checks.

- Alerus' 10-Qs for 2021 tag their CET1 ratio as the percent printed (13.48 for 13.48%, no scale),
  between quarters tagged 0.1275 and 0.1465: gold reads 0.1348.
- Catalyst Bancorp's 10-Q for 2022-06 tags 58.51; its 10-K for 2022 tags 2021-12-31 as 0.6351, a
  real ratio above a half (a thrift with few risk-weighted assets), which stays as filed.
- First Hawaiian's 10-Qs for 2022 tag the standard CET1 tag on the 4.50% minimum
  (0001558370-22-012636: its own 11.98% under fhb:CommonEquityTierOneRiskBasedCapitalToRisk-
  WeightedAssets, which gold doesn't map): gold has no CET1 ratio for the quarter, and the check
  says why (mistagged_fact, rule 'regulatory_threshold', info: kept out).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "cet1"
FHB, ALERUS, CATALYST = "0000036377", "0000903419", "0001849867"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (FHB, "FIRST HAWAIIAN, INC.", "6022", "1231"),
    (ALERUS, "ALERUS FINANCIAL CORP", "6021", "1231"),
    (CATALYST, "Catalyst Bancorp, Inc.", "6035", None),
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


def cet1(conn, company: str) -> dict[str, Decimal]:
    return {end.isoformat(): value for end, value in conn.execute(
        "SELECT period_end, value FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = 'cet1_ratio'", (company,))}


def test_a_percent_tagged_without_its_scale_is_read_as_its_fraction(gold):
    ratios = cet1(gold, ALERUS)
    assert ratios["2021-03-31"] == Decimal("0.1348")
    assert ratios["2021-06-30"] == Decimal("0.143")
    assert ratios["2022-03-31"] == Decimal("0.1427")
    # the quarters filed at their scale are unchanged
    assert ratios["2020-12-31"] == Decimal("0.1275")
    assert ratios["2022-06-30"] == Decimal("0.1419")
    assert all(v < 1 for v in ratios.values())


def test_a_real_ratio_above_a_half_stays_as_filed(gold):
    ratios = cet1(gold, CATALYST)
    assert ratios["2022-06-30"] == Decimal("0.5851")
    assert ratios["2021-12-31"] == Decimal("0.6351")
    assert ratios["2022-09-30"] == Decimal("0.5784")


def test_the_regulatory_minimum_is_not_read_as_the_ratio(gold):
    ratios = cet1(gold, FHB)
    for end in ("2021-03-31", "2021-06-30", "2021-09-30", "2022-03-31", "2022-06-30"):
        assert end not in ratios  # every filing for the date gives only the 4.50% minimum
    assert ratios["2022-09-30"] == Decimal("0.1179")
    # a later filing gives the date its ratio: that is read, the minimum never
    assert ratios["2021-12-31"] == Decimal("0.1224")
    found = gold.execute(
        "SELECT severity, detail FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = 'mistagged_fact' AND metric = 'cet1_ratio'"
        " AND period_end = %s", (FHB, date(2022, 6, 30))).fetchall()
    assert found == [("info", {"rule": "regulatory_threshold", "filed": "2022-08-08",
                               "form": "10-Q", "accession_no": "0001558370-22-012636",
                               "tag": "CommonEquityTierOneCapitalRatio"})]


def test_no_finding_where_no_threshold_is_tagged(gold):
    assert gold.execute(
        "SELECT count(*) FROM ops.quality_findings WHERE company_id IN (%s, %s)"
        " AND detail ->> 'rule' = 'regulatory_threshold'", (ALERUS, CATALYST)).fetchone() == (0,)
