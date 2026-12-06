"""Migration 241: a fiscal Q4 from three quarters takes the year as filed beside them, on GSK's real
payload: its companyfacts as stored in bronze on hermes (2026-12-05), trimmed by trim_facts.py's
rule (fixtures/q4_as_filed/), and its 6-K results release figures as hermes read them
(fixtures/q4_as_filed/releases.json: the releases of the two years up to 2021-12-31), through
bronze -> silver -> gold with its real SIC.

GSK's 6-K releases print quarters only (no nine months), so gold derives each fiscal Q4 as the
20-F's year less three release quarters (172). Its 2023 20-F restated 2020 and 2021 for the
Consumer Healthcare demerger (Haleon): revenue 2021 24,696M where its 2022 20-F gave 34,114M,
while the releases' quarters still hold Consumer Healthcare. Less the latest year, Q4 2021 read
109M; less the year as filed beside the quarters, it is 9,527M, as the Q4 release prints.

Pediatrix (its companyfacts the same way, to 2023-12-31) is the control: its 2023 quarters were
recast in its 2024 10-Qs, after the 2023 10-K, so the 2023 10-K's year is on no basis of theirs;
its quarters stay 239's. Its fiscal Q4 2023 is 172's: the nine months a filing changed (SG&A
748.1M in the November 2023 10-Q, 602.1M recast in the November 2024 10-Q) less a year. 239 read
the latest year (its 10-K for 2025, recast again: 512.4M, Q4 none: below zero); 247 the year first
filed on or after the nine months were last given, its 10-K for 2024 (783.2M): Q4 181.1M.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import json
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "q4_as_filed"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
GSK, PED = "0001131399", "0001517228"
M = Decimal(1_000_000)
FIRST_20F_2020, FIRST_20F_2021 = "0001193125-21-079417", "0001193125-22-068957"


def releases(conn) -> None:
    data = json.loads((HERE / "releases.json").read_text())
    for r in data["reads"]:
        conn.execute("INSERT INTO silver.release_reads (accession_no, cik, form, period, filed,"
                     " reader, figures, left_out) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                     (r["accession_no"], r["cik"], r["form"], r["period"], r["filed"],
                      r["reader"], r["figures"], json.dumps(r["left_out"])))
    for f in data["figures"]:
        conn.execute(
            "INSERT INTO silver.release_figures (accession_no, metric, period_start, period_end,"
            " months, value, currency, scale, scale_named, label, section_key, table_no, row_no,"
            " col_no, titled, attributable) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
            " %s, %s, %s, %s, %s)",
            (f["accession_no"], f["metric"], f["period_start"], f["period_end"], f["months"],
             Decimal(str(f["value"])), f["currency"], f["scale"], f["scale_named"], f["label"],
             f["section_key"], f["table_no"], f["row_no"], f["col_no"], f["titled"],
             f["attributable"]))


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies, silver.release_figures,"
                     " silver.release_reads")
        for company, name, sic in ((GSK, "GSK plc", "2834"),
                                   (PED, "Pediatrix Medical Group, Inc.", "8060")):
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic) VALUES (%s, %s, %s, true, %s)", (company, name, company, sic))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        releases(conn)
        refresh_gold(conn, [GSK, PED])
        yield conn


def quarter(conn, metric: str, end: str) -> tuple | None:
    return conn.execute(
        "SELECT value, value_source, accession_no FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = %s AND period_end = %s"
        " AND period_start > %s::date - 100",
        (GSK, metric, end, end)).fetchone()


def temp_copy(migration: str, name: str, as_name: str) -> str:
    """A function's body as `migration` wrote it, created as pg_temp.<as_name>."""
    sql = (MIGRATIONS / migration).read_text()
    m = re.search(rf"^CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\(.*?^\$\$;\n", sql,
                  re.M | re.S)
    assert m, (migration, name)
    return re.sub(r"^CREATE (?:OR REPLACE )?FUNCTION \S+?\(",
                  f"CREATE OR REPLACE FUNCTION pg_temp.{as_name}(", m.group(0), count=1)


def test_the_years_as_filed_and_as_restated(gold):
    """The trap: two versions of each year, the first filed beside the releases' quarters."""
    assert gold.execute(
        "SELECT DISTINCT accession_no, value FROM silver.financial_facts WHERE cik = %s"
        " AND tag = 'Revenue' AND period_start = '2021-01-01' AND period_end = '2021-12-31'"
        " ORDER BY 1", (GSK,)).fetchall() == [
        ("0001131399-24-000007", 24_696 * M), (FIRST_20F_2021, 34_114 * M),
        ("0001193125-23-067105", 24_696 * M)]


def test_q4_is_the_year_as_filed_less_the_three_quarters(gold):
    """Q4 2021 and Q4 2020 equal the Q4 releases' own figures (9,527M and 8,739M revenue,
    895M and 1,061M operating income), cited to the 20-F that gave the year first."""
    assert quarter(gold, "revenue", "2021-12-31") == (9_527 * M, "derived", FIRST_20F_2021)
    assert quarter(gold, "operating_income", "2021-12-31") == (895 * M, "derived",
                                                                FIRST_20F_2021)
    assert quarter(gold, "revenue", "2020-12-31") == (8_739 * M, "derived", FIRST_20F_2020)
    assert quarter(gold, "operating_income", "2020-12-31") == (1_061 * M, "derived",
                                                                FIRST_20F_2020)
    assert quarter(gold, "revenue", "2021-09-30") == (9_077 * M, "reported",
                                                      "0001654954-21-011403")


def test_the_year_and_its_ttm_stay_the_latest(gold):
    """The year itself stays the latest filing's (the restated 24,696M), and so does the TTM at
    its end: the four quarters (34,114M) are more than 1% off the stated year (172)."""
    assert gold.execute(
        "SELECT value FROM gold.derived_financials WHERE company_id = %s AND metric = 'revenue'"
        " AND span = 'ttm' AND period_end = '2021-12-31'", (GSK,)).fetchone() == (24_696 * M,)


def test_239s_body_read_the_latest_year(gold):
    """239's gold.quarterly_rows, as a temporary copy beside 241's: Q4 2021 revenue 109M (the
    restated year less quarters with Consumer Healthcare) and operating income -949M."""
    gold.execute(temp_copy("239_release_bases.sql", "gold.quarterly_rows", "quarterly_rows_239"))
    old = dict(gold.execute(
        "SELECT metric, value FROM pg_temp.quarterly_rows_239(ARRAY[%s]) WHERE period_end ="
        " '2021-12-31' AND period_start = '2021-10-01' AND metric IN ('revenue',"
        " 'operating_income')", (GSK,)).fetchall())
    assert old == {"revenue": 109 * M, "operating_income": -949 * M}


# Pediatrix's fiscal Q4 2023 rows 247 changes: the year first filed on or after the recast nine
# months were last given (its 10-K for 2024) less them
PED_10K_2024, PED_10K_2025 = "0000950170-25-027196", "0001193125-26-072523"
PED_Q4_2023 = ("period_end = '2023-12-31' AND period_start > '2023-09-30' AND metric IN"
               " ('cost_of_revenue', 'income_tax', 'pretax_income', 'research_and_development',"
               " 'revenue', 'sga')")
PRETAX = ("us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItems"
          "NoncontrollingInterest")


def test_quarters_given_after_the_year_keep_239s_rule(gold):
    """Pediatrix: its 2023 quarters as its 2024 10-Qs recast them (SG&A 232.0M, 230.0M, 186.4M),
    its 2023 10-K's year 873.3M on the old basis. Less that year, Q4 would read 224.9M on two
    bases; the quarters were filed after the year, so 241's quarterly_rows equals 239's, but for
    the fiscal Q4 2023 rows 247 derives from the next annual report (below)."""
    assert gold.execute(
        "SELECT value FROM silver.financial_facts WHERE cik = %s AND metric = 'sga'"
        " AND period_start = '2023-07-01' AND period_end = '2023-09-30' ORDER BY filed",
        (PED,)).fetchall() == [(Decimal("229700000"),), (Decimal("186400000"),)]
    gold.execute(temp_copy("239_release_bases.sql", "gold.quarterly_rows", "quarterly_rows_239"))
    for a, b in (("pg_temp.quarterly_rows_239", "gold.quarterly_rows"),
                 ("gold.quarterly_rows", "pg_temp.quarterly_rows_239")):
        assert gold.execute(f"SELECT count(*) FROM (SELECT * FROM {a}(ARRAY[%(c)s])"
                            f" WHERE NOT ({PED_Q4_2023}) EXCEPT ALL"
                            f" SELECT * FROM {b}(ARRAY[%(c)s]) WHERE NOT ({PED_Q4_2023})) x",
                            {"c": PED}).fetchone()[0] == 0


def test_q4_2023_is_the_next_years_report_less_the_recast_nine_months(gold):
    """Pediatrix's fiscal Q4 2023 (247, 172's path): the nine months were last given in the
    November 2024 10-Q, so Q4 is its 10-K for 2024's year less them, one cycle's two figures. SG&A
    783.2M - 602.1M = 181.1M and cost of revenue 2,901.0M - 2,320.1M = 580.9M, where 239's latest
    year left none (512.4M and 963.5M, below the nine months); pretax income -998.4M + 756.3M =
    -242.1M (239: 183.3M), income tax 97.4M + 74.4M = 171.8M (154.2M), R&D 383.1M - 297.9M =
    85.2M (20.9M). Revenue is derived too, 4,565.2M - 3,642.1M = 923.1M under the year's own tag:
    the same figure as the reported Q4 239 kept (the 10-K for 2024's quarter under
    RevenueFromContractWithCustomerIncludingAssessedTax), which a derived figure of a higher
    priority tag at the same end outranks (quarterly_candidates' ranking per end)."""
    rows = {m: (v, s, t, a) for m, v, s, t, a in gold.execute(
        "SELECT metric, value, value_source, source_tag, accession_no"
        f" FROM gold.quarterly_rows(ARRAY[%s]) WHERE {PED_Q4_2023}", (PED,)).fetchall()}
    us = "us-gaap:"
    assert rows == {
        "cost_of_revenue": (Decimal(580_900_000), "derived", us + "CostOfRevenue", PED_10K_2024),
        "income_tax": (Decimal(171_800_000), "derived", us + "IncomeTaxExpenseBenefit",
                       PED_10K_2024),
        "pretax_income": (Decimal(-242_100_000), "derived", PRETAX, PED_10K_2024),
        "research_and_development": (Decimal(85_200_000), "derived",
                                     us + "ResearchAndDevelopmentExpense", PED_10K_2024),
        "revenue": (Decimal(923_100_000), "derived",
                    us + "RevenueFromContractWithCustomerExcludingAssessedTax", PED_10K_2024),
        "sga": (Decimal(181_100_000), "derived", us + "SellingGeneralAndAdministrativeExpense",
                PED_10K_2024)}
    gold.execute(temp_copy("239_release_bases.sql", "gold.quarterly_rows", "quarterly_rows_239"))
    old = {m: (v, s, t, a) for m, v, s, t, a in gold.execute(
        "SELECT metric, value, value_source, source_tag, accession_no"
        f" FROM pg_temp.quarterly_rows_239(ARRAY[%s]) WHERE {PED_Q4_2023}", (PED,)).fetchall()}
    assert old == {
        "income_tax": (Decimal(154_200_000), "derived", us + "IncomeTaxExpenseBenefit",
                       PED_10K_2025),
        "pretax_income": (Decimal(183_300_000), "derived", PRETAX, PED_10K_2025),
        "research_and_development": (Decimal(20_900_000), "derived",
                                     us + "ResearchAndDevelopmentExpense", PED_10K_2025),
        "revenue": (Decimal(923_100_000), "reported",
                    us + "RevenueFromContractWithCustomerIncludingAssessedTax", PED_10K_2024)}
