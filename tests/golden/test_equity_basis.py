"""Migration 257 on real payloads: KKR's, Ryan Specialty's, Southern Co's, Mediaco's and Semilux's
companyfacts as stored in bronze on hermes (2026-12-06), trimmed by trim_facts.py's rule
(fixtures/equity_basis/; Apple's is fixtures/basis_breaks/'s), through bronze -> silver -> gold
with their real SICs and fiscal year ends, once for the module.

Gold's stockholders' equity is the parent's. Where a filing tagged the parent's line only under a
dimension or its own extension, gold read total equity with noncontrolling interests instead
(StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest), so the series jumped:
- KKR's 10-Qs: 2022-09-30 53,792,999,000, 2023-03-31 56,979,250,000, 2023-06-30 60,411,021,000,
  between the parent's 18,807,767,000 (2022-12-31) and 20,407,773,000 (2023-09-30); its Q2 2023
  10-Q prints the parent's 19,981,567 thousand. TTM ROE at 2023-06-30 read 3.5% on it.
- Ryan Specialty's 2023-06-30 943,918,000 for the parent's 558,935,000 (its own extension).
- Southern Co's Q1-Q3 equity is the total's every year, its Q4 the parent's: 2025-12-31 gives
  36,016M for the parent and 38,867M in all.
257 reads no total where the company's nearest days with a pair on or before its own and after it
(within 400 days; one side alone where the other has none) both show noncontrolling interests more
than 5% of the total less them. Apple has no noncontrolling interests: nothing changes. Mediaco's
arose with an acquisition between 2024-03-31 and 2024-06-30: its 2024-03-31 total stays (its
2023-12-31 pair gives the two equal; the nearest-side draft took it on the later pair). Pairs of
either taxonomy judge a total of either: Semilux's 6-K gives only IFRS total equity (2023-06-30
323,400,000 TWD), its 20-Fs us-gaap pairs on both sides (2023-12-31: 224,511,000 beside
282,869,000).

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
import re
from datetime import date
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
KKR, RYAN, SOUTHERN, APPLE = "0001404912", "0001849253", "0000092122", "0000320193"
MEDIACO, SEMILUX = "0001784254", "0001990950"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes), fixture dir
    (KKR, "KKR & Co. Inc.", "6282", "1231", "equity_basis"),
    (RYAN, "RYAN SPECIALTY HOLDINGS, INC.", "6411", "1231", "equity_basis"),
    (SOUTHERN, "SOUTHERN CO", "4911", "1231", "equity_basis"),
    (APPLE, "Apple Inc.", "3571", "0925", "basis_breaks"),
    (MEDIACO, "Mediaco Holding Inc.", "4832", "1231", "equity_basis"),
    (SEMILUX, "Semilux International Ltd.", "3674", "1231", "equity_basis"),
]
IDS = [c[0] for c in COMPANIES]
TOTAL = "us-gaap:StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"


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
            store_payload(conn, company, gzip.decompress(
                (FIXTURES / folder / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
        refresh_gold(conn, IDS)  # gold, then its checks (gold.refresh_financials)
        yield conn


def equity(conn, company: str, end: str):
    row = conn.execute("SELECT value, source_tag FROM gold.quarterly_financials"
                       " WHERE company_id = %s AND metric = 'stockholders_equity'"
                       " AND period_end = %s", (company, date.fromisoformat(end))).fetchone()
    return tuple(row) if row else ()


def picks_253(conn) -> dict:
    """253's gold.best_facts (as pg_temp.best_facts_253) beside 257's, every row of the four."""
    sql = (MIGRATIONS / "253_release_owners.sql").read_text()
    m = re.search(r"^CREATE OR REPLACE FUNCTION gold\.best_facts\(.*?^\$\$;\n", sql, re.M | re.S)
    assert m
    conn.execute(m.group(0).replace("FUNCTION gold.best_facts(",
                                    "FUNCTION pg_temp.best_facts_253(", 1))
    out = {}
    for name in ("pg_temp.best_facts_253", "gold.best_facts"):
        out[name] = {(c, mt, s, e): (tx + ":" + t, v) for c, mt, s, e, tx, t, v in conn.execute(
            f"SELECT company_id, metric, period_start, period_end, taxonomy, tag, value"
            f" FROM {name}(%s, NULL)", (IDS,)).fetchall()}
    return out


def test_kkr_s_total_equity_is_never_its_stockholders_equity(gold):
    for end in ("2022-09-30", "2023-03-31", "2023-06-30"):
        assert equity(gold, KKR, end) == (), end
    assert equity(gold, KKR, "2022-12-31") == (18_807_767_000, "us-gaap:StockholdersEquity")
    assert equity(gold, KKR, "2023-09-30") == (20_407_773_000, "us-gaap:StockholdersEquity")
    # no ratio on the total: TTM ROE at 2023-06-30 read 3.5% on 60,411M; the year's stays
    assert gold.execute("SELECT count(*) FROM gold.derived_financials WHERE company_id = %s"
                        " AND period_end = '2023-06-30' AND inputs ? 'stockholders_equity'",
                        (KKR,)).fetchone()[0] == 0
    roe = gold.execute("SELECT inputs FROM gold.derived_financials WHERE company_id = %s"
                       " AND span = 'ttm' AND metric = 'roe' AND period_end = '2023-12-31'",
                       (KKR,)).fetchone()
    assert roe and roe[0]["stockholders_equity"] == 22_858_694_000
    assert roe[0]["stockholders_equity_year_ago"] == 18_807_767_000


def test_each_date_left_out_is_named(gold):
    """The check names each balance sheet date gold serves assets for and leaves equity out of:
    series_gap, reason equity_basis, info, the latest filing of the total (never values)."""
    named = {(c, e): (s, d) for c, e, s, d in gold.execute(
        "SELECT company_id, period_end, severity, detail FROM ops.quality_findings"
        " WHERE check_name = 'series_gap' AND metric = 'stockholders_equity'"
        " AND detail->>'reason' = 'equity_basis'").fetchall()}
    severity, detail = named[(KKR, date(2023, 6, 30))]
    assert severity == "info" and detail["accession_no"].startswith("0001404912-")
    assert detail["tag"] == TOTAL.split(":")[1] and "value" not in detail
    for end in ("2025-03-31", "2025-06-30", "2025-09-30"):
        assert (SOUTHERN, date.fromisoformat(end)) in named, end
    assert (RYAN, date(2023, 6, 30)) in named
    for end in ("2023-06-30", "2024-06-30"):  # IFRS totals, judged by the 20-Fs' us-gaap pairs
        assert named[(SEMILUX, date.fromisoformat(end))][1]["tag"] == "Equity", end
    assert not any(c in (APPLE, MEDIACO) for c, _ in named)
    assert all(equity(gold, c, e.isoformat()) == () for c, e in named)


def test_ryan_s_and_southern_s_totals_go_and_their_parents_stay(gold):
    assert equity(gold, RYAN, "2023-06-30") == ()
    assert equity(gold, RYAN, "2023-09-30") == (542_978_000, "us-gaap:StockholdersEquity")
    for end in ("2025-03-31", "2025-06-30", "2025-09-30"):
        assert equity(gold, SOUTHERN, end) == (), end
    assert equity(gold, SOUTHERN, "2025-12-31") == (36_016_000_000, "us-gaap:StockholdersEquity")


def test_interests_that_arise_later_leave_earlier_totals(gold):
    """Mediaco's 2024-03-31 total stays: its pairs on 2023-12-31 give the parent's line and the
    total equal (37,410,000), its 2024-06-30 ones apart (13,653,000 and 32,110,000) after it bought
    Estrella. Both sides must show the interests material, not the nearest alone."""
    assert equity(gold, MEDIACO, "2024-03-31") == (33_290_000, TOTAL)
    assert equity(gold, MEDIACO, "2023-12-31") == (37_410_000, "us-gaap:StockholdersEquity")
    assert equity(gold, MEDIACO, "2024-06-30") == (13_653_000, "us-gaap:StockholdersEquity")


def test_either_taxonomy_s_pairs_judge_a_total(gold):
    """Semilux's 6-K tags only IFRS total equity (323,400,000 TWD at 2023-06-30, 252,587,000 at
    2024-06-30); its 20-Fs give us-gaap pairs on both sides with non-controlling interests of
    58-71 million. The IFRS totals go; the 20-Fs' parent's lines stay."""
    for end in ("2023-06-30", "2024-06-30"):
        assert equity(gold, SEMILUX, end) == (), end
    assert equity(gold, SEMILUX, "2023-12-31") == (224_511_000, "us-gaap:StockholdersEquity")


def test_only_totals_read_as_equity_go(gold):
    """253's picks beside 257's on the same facts: every row stays but a total read as equity at
    KKR, Ryan, Southern and Semilux; Apple and Mediaco keep every row."""
    out = picks_253(gold)
    before, after = out["pg_temp.best_facts_253"], out["gold.best_facts"]
    assert set(after) <= set(before)
    changed = {k for k in before if after.get(k) != before[k]}
    assert changed and {k[0] for k in changed} == {KKR, RYAN, SOUTHERN, SEMILUX}
    for k in changed:  # gone, or the parent's line another filing gives for the day
        assert k[1] == "stockholders_equity" and before[k][0] in (TOTAL, "ifrs-full:Equity"), k
        assert k not in after or after[k][0] in ("us-gaap:StockholdersEquity",
                                                 "ifrs-full:EquityAttributableToOwnersOfParent"), k
