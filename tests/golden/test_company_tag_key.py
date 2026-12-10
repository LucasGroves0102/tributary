"""Migration 272 on real payloads: Telkom Indonesia's and KT's companyfacts as stored in bronze on
hermes (2026-12-08), trimmed by trim_facts.py's rule to the two years to 2024-12-31
(fixtures/company_tag_key/; the telecommunication tag kept as 217's rows are), and Telefonica
Brasil's from 217's test (fixtures/industry_revenue/, to 2025-12-31).

Telkom prints its revenue ("REVENUES", 149,967 billion rupiah for 2024) only under
RevenueFromRenderingOfTelecommunicationServices, the tag 217 maps for Telefonica Brasil alone; 272
keys silver.metric_tags per company, so the tag is now each one's own. KT's payload gives the tag
too (a part of its revenue: 1,188,365 million won for 2024 of 26,379,644 million) and two more of
other companies' own tags (Nyxoah's sales of goods, StoneCo's revenue and operating income): it
reads none of them, and its revenue stays the every-company ifrs-full Revenue.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures"
TLKM, KT, VIV = "0001001807", "0000892450", "0001066119"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes), fixture
    (TLKM, "PERUSAHAAN PERSEROAN PERSERO PT TELEKOMUNIKASI INDONESIA TBK", "4813", "1231",
     "company_tag_key"),
    (KT, "KT CORP", "4813", "1231", "company_tag_key"),
    (VIV, "TELEFONICA BRASIL S.A.", "4813", "1231", "industry_revenue"),
]
TELECOM = "ifrs-full:RevenueFromRenderingOfTelecommunicationServices"


@pytest.fixture(scope="module")
def gold():
    from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn, \
            conn.transaction(force_rollback=True):
        conn.execute("TRUNCATE gold.quarterly_financials, gold.derived_financials,"
                     " gold.segment_financials, ops.quality_findings, ops.quality_companies,"
                     " silver.financial_facts, bronze.company_facts, silver.company_aliases,"
                     " silver.company_ciks, silver.companies")
        for company, name, sic, year_end, folder in COMPANIES:
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / folder / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        refresh_gold(conn, [c[0] for c in COMPANIES])
        yield conn


def year(conn, company: str, metric: str, y: int):
    """A stated year (a 20-F filer's years are TTM rows of gold.derived_financials)."""
    row = conn.execute("SELECT value, source_tag, unit FROM gold.derived_financials"
                       " WHERE company_id = %s AND metric = %s AND span = 'ttm'"
                       " AND period_start = %s AND period_end = %s",
                       (company, metric, f"{y}-01-01", f"{y}-12-31")).fetchone()
    return None if row is None else (int(row[0]), row[1], row[2])


def test_telkoms_revenue_is_its_telecommunication_services(gold):
    """Its 20-Fs' "REVENUES": 149,216 and 149,967 billion rupiah (the US dollar translations
    beside them aren't read: gold reads a company in one currency)."""
    assert year(gold, TLKM, "revenue", 2023) == (149_216_000_000_000, TELECOM, "IDR")
    assert year(gold, TLKM, "revenue", 2024) == (149_967_000_000_000, TELECOM, "IDR")


def test_telefonica_brasil_keeps_the_tag_as_its_own(gold):
    assert year(gold, VIV, "revenue", 2025) == (59_595_000_000, TELECOM, "BRL")


def test_kt_reads_no_other_companys_tag(gold):
    assert year(gold, KT, "revenue", 2024) == (26_379_644_000_000, "ifrs-full:Revenue", "KRW")
    # its payload gives all three; silver keeps none (each is another company's own)
    assert gold.execute(
        "SELECT count(*) FROM silver.financial_facts WHERE cik = %s AND taxonomy = 'ifrs-full'"
        " AND tag IN ('RevenueFromRenderingOfTelecommunicationServices', 'RevenueFromSaleOfGoods',"
        " 'RevenueAndOperatingIncome')", (KT,)).fetchone() == (0,)


def test_every_company_rows_stay_every_companys(gold):
    """Net income under the every-company tags for each of the three."""
    for company in (TLKM, KT, VIV):
        got = year(gold, company, "net_income", 2024)
        assert got is not None and got[1].startswith("ifrs-full:"), company


def test_the_tag_is_two_companies_own(gold):
    rows = gold.execute("SELECT priority, company_id FROM silver.metric_tags"
                        " WHERE metric = 'revenue' AND taxonomy = 'ifrs-full'"
                        " AND tag = 'RevenueFromRenderingOfTelecommunicationServices'"
                        " ORDER BY priority").fetchall()
    assert rows == [(24, VIV), (25, TLKM)]
