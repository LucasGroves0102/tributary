"""Migration 214 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/acquired/), through bronze -> silver -> gold
with their real SICs and year ends, once for the module.

An 8-K whose total assets lie more than 5% outside the company's own reports' within 7 days of
some day, and agree with them within 7 days of none, carries another company's statements (an
acquired business's): none of its figures is read, whatever the day.

- Kraft Heinz's 8-K of 2015-08-10 carries Kraft Foods Group's statements. Its days are a 52-53-week
  year's (2014-12-27 beside Kraft Heinz's own 2014-12-28), so 198's same-day test never read it as
  another company's, and gold read Kraft Foods' quarters as Kraft Heinz's history.
- Six Flags' 8-K of 2024 carries Former Six Flags' statements. 198 left out its figures for the
  days the company's own reports give; its quarters to 2023-04-02 and 2023-07-02 stayed beside
  Cedar Fair's, the company's own history.
- Energy Vault's 8-K of its de-SPAC lies outside the SPAC's own total assets at 2020-12-31 and
  agrees with the company's 10-K at 2021-12-31: the company's history, read as 198 reads it.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "acquired"
KHC, SIX, NRGV = "0001637459", "0001999001", "0001828536"
KHC_8K, SIX_8K, NRGV_8K = ("0001637459-15-000025", "0001999001-24-000014",
                           "0001104659-22-040992")
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (KHC, "Kraft Heinz Co", "2030", "1226"),
    (SIX, "Six Flags Entertainment Corporation/NEW", "7900", "1231"),
    (NRGV, "Energy Vault Holdings, Inc.", "3690", "1231"),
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


def versions(conn, company: str, accession: str) -> set[tuple[str, str, int]]:
    """best_facts' versions of the filing: what gold may pick from."""
    return {(m, str(end), int(v)) for m, end, v in conn.execute(
        "SELECT metric, period_end, value FROM gold.best_facts(ARRAY[%s]) WHERE accession_no = %s",
        (company, accession))}


def gold_rows(conn, company: str, accession: str) -> int:
    return conn.execute(
        "SELECT (SELECT count(*) FROM gold.quarterly_financials WHERE company_id = %(c)s"
        " AND accession_no = %(a)s) + (SELECT count(*) FROM gold.derived_financials"
        " WHERE company_id = %(c)s AND accession_no = %(a)s)",
        {"c": company, "a": accession}).fetchone()[0]


def quarter(conn, company: str, metric: str, end: str):
    return conn.execute("SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
                        " AND metric = %s AND period_end = %s", (company, metric, end)).fetchone()


def test_kraft_foods_quarters_are_not_kraft_heinz_s(gold):
    """0001637459-15-000025: total assets 22,947M at 2014-12-27 beside Kraft Heinz's own 36,535M
    at 2014-12-28, and 23,148M at 2013-12-28 with no own report near it. Gold read Kraft Foods'
    revenue to 2014-03-29 (4,362M) as Kraft Heinz's, before Heinz's 2,729M to 2014-06-29."""
    assert versions(gold, KHC, KHC_8K) == set()
    assert gold_rows(gold, KHC, KHC_8K) == 0
    for end in ("2013-12-28", "2014-03-29", "2014-06-28", "2014-09-27", "2014-12-27"):
        assert quarter(gold, KHC, "revenue", end) is None, end
    assert quarter(gold, KHC, "total_assets", "2014-12-27") is None


def test_former_six_flags_quarters_are_not_six_flags(gold):
    """0001999001-24-000014: total assets 2,713.6M at 2023-07-02 beside the company's own 2,316.4M
    at 2023-06-25, 2,711.5M beside 2,240.5M at 2023-12-31, 3,166.8M beside 2,347.8M at
    2024-06-30: on no day does it agree. Its quarters to 2023-04-02 and 2023-07-02 (revenue
    443.7M to 2023-07-02) sat beside Cedar Fair's to 2023-03-26 and 2023-06-25."""
    assert versions(gold, SIX, SIX_8K) == set()
    assert gold_rows(gold, SIX, SIX_8K) == 0
    for end in ("2023-01-01", "2023-04-02", "2023-07-02"):
        assert quarter(gold, SIX, "revenue", end) is None, end


def test_a_de_spac_s_8k_that_agrees_on_a_day_is_the_company_s_history(gold):
    """0001104659-22-040992 gives Energy Vault's statements at its de-SPAC: total assets 30.4M at
    2020-12-31 beside the SPAC's own 209,896 (another company's, 198 says), and 125.3M at
    2021-12-31 equal to the company's own 10-K. Its 2019-12-31 balance, a day no own report
    gives, still reads (198's rule: its figures for the SPAC's days don't)."""
    assert ("stockholders_equity", "2019-12-31", -14_049_398) in versions(gold, NRGV, NRGV_8K)
    assert not {v for v in versions(gold, NRGV, NRGV_8K) if v[1] == "2020-12-31"}
