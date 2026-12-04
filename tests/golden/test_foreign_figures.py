"""Migration 198 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/foreign/), through bronze -> silver -> gold
with their real SICs and year ends, once for the module.

- Equity for a day is read from a filing with a balance sheet that day: Strategy's 2026 10-Qs give
  2024-12-31's equity after ASU 2023-08 (30,976M) beside the 10-K's balance sheet (18,230M);
  H&R Block's later 10-Qs date a September balance at 2025-03-31.
- An 8-K whose total assets for a day are more than 5% outside the company's own reports' values
  ranks after them, all its figures: Essential Utilities' 8-K of 2026-03-25 carries American
  Water's statements (assets 32,830M at 2024-12-31 against its own 18,027M; 2025's net income
  1,111M against its own 616M), from which gold derived its fiscal Q4.
- A 10-Q's quarter under another date ranks after the quarter's own filing: H&R Block's 10-Q for
  the quarter to 2026-09-30 tags its Jul-Sep losses as Jan-Mar 2025 and 2026.
- Consolidated profit where noncontrolling interests are material ranks after the common holders'
  share: Interactive Brokers tags no NetIncomeLoss, and its ProfitLoss carries IBG LLC's other
  holders (1,348M in Q3 2026 against its own 314M).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "foreign"
HRB, WTRG, MSTR, IBKR = "0000012659", "0000078128", "0001050446", "0001381197"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (HRB, "H&R BLOCK INC", "7200", "0630"),
    (WTRG, "Essential Utilities, Inc.", "4941", "1231"),
    (MSTR, "Strategy Inc", "6199", "1231"),
    (IBKR, "Interactive Brokers Group, Inc.", "6211", "1231"),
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


def row(conn, company: str, metric: str, end: str, span: str = "quarter") -> dict | None:
    table = "gold.quarterly_financials" if span == "quarter" else "gold.derived_financials"
    extra = "" if span == "quarter" else " AND span = 'ttm'"
    cur = conn.cursor(row_factory=psycopg.rows.dict_row)
    cur.execute(f"SELECT * FROM {table} WHERE company_id = %s AND metric = %s"
                f" AND period_end = %s{extra}", (company, metric, end))
    return cur.fetchone()


def test_equity_is_the_balance_sheet_s_that_gives_the_day(gold):
    """Strategy's 10-K for 2025 (0001050446-26-000020) gives 2024-12-31's total assets 25,844M
    and equity 18,230M; its 2026 10-Qs' equity statements give that day's opening balance after
    ASU 2023-08, 30,976M, and gold read that above the assets."""
    q = row(gold, MSTR, "stockholders_equity", "2024-12-31")
    assert (q["value"], q["accession_no"]) == (18_229_984_000, "0001050446-26-000020")
    assert row(gold, MSTR, "total_assets", "2024-12-31")["value"] == 25_843_685_000
    # H&R Block's 10-Qs filed 2025-11-06 and 2026-11-09 date a September balance at 2025-03-31;
    # the 10-Q whose balance sheet is that day's gives -192.8M
    q = row(gold, HRB, "stockholders_equity", "2025-03-31")
    assert (q["value"], q["accession_no"]) == (-192_838_000, "0001605297-25-000005")


def test_an_8k_with_another_company_s_statements_ranks_after_the_company_s_own(gold):
    """Essential Utilities' 8-K 0001193125-26-124163 tags American Water's statements as its
    own: every figure of it ranks after the company's 10-K and 10-Qs."""
    q = row(gold, WTRG, "total_assets", "2024-12-31")
    assert (q["value"], q["accession_no"]) == (18_026_554_000, "0000078128-26-000050")
    # Q4 2025: the 10-K's year (616,369,000) less the third quarter 10-Q's nine months
    # (483,693,000), not the 8-K's 1,111M less them
    assert row(gold, WTRG, "net_income", "2025-12-31")["value"] == 132_676_000
    assert row(gold, WTRG, "net_income", "2025-12-31", "ttm")["value"] == 616_369_000
    assert not gold.execute("SELECT count(*) FROM gold.quarterly_financials WHERE company_id = %s"
                            " AND accession_no = '0001193125-26-124163'", (WTRG,)).fetchone()[0]


def test_a_10q_s_quarter_under_another_date_ranks_after_the_quarter_s_own_filing(gold):
    """H&R Block's 10-Q 0000012659-26-000036 (quarter to 2026-09-30) tags its Jul-Sep 2026 and
    2025 losses (-188,478,000, -165,819,000) as Jan-Mar 2026 and 2025, whose own 10-Qs give
    847,901,000 and 722,330,000."""
    q = row(gold, HRB, "net_income", "2026-03-31")
    assert (q["value"], q["accession_no"]) == (847_901_000, "0000012659-26-000017")
    assert row(gold, HRB, "net_income", "2025-03-31")["value"] == 722_330_000
    # its own quarter stays its own
    assert row(gold, HRB, "net_income", "2026-09-30")["value"] == -188_478_000
    # TTM to 2026-09-30: the year to June 2026 (733,596,000) less Jul-Sep 2025, plus Jul-Sep 2026
    # (it read -325,442,000)
    assert row(gold, HRB, "net_income", "2026-09-30", "ttm")["value"] == 710_937_000


def test_net_income_is_the_owners_share_where_minority_interests_are_material(gold):
    """Interactive Brokers' Q3 2026 10-Q (0001381197-26-000163): ProfitLoss 1,348M, the common
    holders' share 314M; total equity 23,251M beside its own 6,215M. Its EPS (0.69 on 454M
    diluted shares) is the share's."""
    q = row(gold, IBKR, "net_income", "2026-09-30")
    assert (q["value"], q["source_tag"]) == (
        314_000_000, "us-gaap:NetIncomeLossAvailableToCommonStockholdersBasic")
    # Q4 2025: the year's 984M less nine months' 700M; the TTM read 5,058M of consolidated profit
    assert row(gold, IBKR, "net_income", "2025-12-31")["value"] == 284_000_000
    assert row(gold, IBKR, "net_income", "2026-09-30", "ttm")["value"] == 1_177_000_000
