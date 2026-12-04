"""Migration 176 on real payloads: the companies' companyfacts as stored in bronze on hermes
(2026-12-03), trimmed by trim_facts.py's rule (fixtures/scales/), through bronze -> silver -> gold
with their real SICs, once for the module, and /per-share's reads (the access rule applied).

- A weighted share count the filing tagged without its scale is read in shares: McDonald's 10-Qs tag
  diluted shares 708.3 (its table's millions), Nutanix's 294,602 (thousands). Not where net income
  is the slip (Spectral Capital) or the count's values in the filing span two scales (Fitness
  Champs).
- The other way, a count tagged 1,000 times too large, where the filing's own shares outstanding
  bear the corrected count out: Waters' 10-Qs of 2026 (98,204,000,000 diluted shares), F&M Bank's
  (3,587,229,000).
- EPS growth compares two quarters as one filing states them: NVIDIA's Q1 FY2025 and Netflix's Q3
  2025 sat across a split from their year-ago quarters.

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

HERE = Path(__file__).parent / "fixtures" / "scales"
MCD, NTNX, NVDA, NFLX = "0000063908", "0001618732", "0001045810", "0001065280"
SPECTRAL, CHAMPS = "0001131903", "0002023796"
WATERS, FMBANK = "0001000697", "0000740806"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (MCD, "MCDONALDS CORP", "5812", "1231"),
    (NTNX, "Nutanix, Inc.", "7372", "0731"),
    (NVDA, "NVIDIA CORP", "3674", "0131"),
    (NFLX, "NETFLIX INC", "7841", "1231"),
    (SPECTRAL, "SPECTRAL CAPITAL Corp", "7374", "1231"),
    (CHAMPS, "Fitness Champs Holdings Ltd", "7990", "1231"),
    (WATERS, "WATERS CORP /DE/", "3826", "1231"),
    (FMBANK, "F&M BANK CORP", "6022", "1231"),
]
USER = "share-scales"
DILUTED = "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding"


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
            # the fiscal year end labels fiscal quarters: /per-share's Q4 needs them
            conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, tracked,"
                         " sic, fiscal_year_end) VALUES (%s, %s, %s, true, %s, %s)",
                         (company, name, company, sic, year_end))
            conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                         (company, company))
            store_payload(conn, company,
                          gzip.decompress((HERE / f"CIK{company}.json.gz").read_bytes()))
            refresh_silver(conn, [company])
            # /per-share's reads (gold.annual_per_share, per_share_originals) apply the access rule
            conn.execute("INSERT INTO authz.public_access (company_id, tier)"
                         " VALUES (%s, 'financials') ON CONFLICT DO NOTHING", (company,))
        conn.execute("INSERT INTO authz.user_tiers (user_id, tier) VALUES (%s, 'financials')"
                     " ON CONFLICT DO NOTHING", (USER,))
        refresh_gold(conn, [c[0] for c in COMPANIES])
        conn.execute("SELECT set_config('app.user_id', %s, true)", (USER,))
        yield conn


def quarter(conn, company: str, metric: str, end: str) -> dict | None:
    cur = conn.cursor(row_factory=psycopg.rows.dict_row)
    cur.execute("SELECT * FROM gold.quarterly_financials WHERE company_id = %s AND metric = %s"
                " AND period_end = %s", (company, metric, end))
    return cur.fetchone()


def derived(conn, company: str, metric: str, end: str) -> dict | None:
    cur = conn.cursor(row_factory=psycopg.rows.dict_row)
    cur.execute("SELECT * FROM gold.derived_financials WHERE company_id = %s AND metric = %s"
                " AND span = 'quarter' AND period_end = %s", (company, metric, end))
    return cur.fetchone()


def test_a_count_tagged_in_millions_is_read_in_shares(gold):
    """McDonald's Q3 2026 10-Q (0000063908-26-000083) prints diluted shares 708.3 and basic 706.6
    in millions and tags them so: net income 2,486M / EPS 3.51 = 708.3M."""
    q = quarter(gold, MCD, "weighted_shares_diluted", "2026-09-30")
    assert (q["value"], q["source_tag"], q["accession_no"]) == (
        Decimal(708_300_000), DILUTED, "0000063908-26-000083")
    assert quarter(gold, MCD, "weighted_shares_basic", "2026-09-30")["value"] == 706_600_000
    scales = gold.execute("SELECT DISTINCT scale FROM gold.share_scales(ARRAY[%s])",
                          (MCD,)).fetchall()
    assert scales == [(Decimal(1_000_000),)]


def test_a_count_tagged_in_thousands_is_read_in_shares(gold):
    """Nutanix's Q1 FY2027 10-Q (0001193125-26-482168): diluted 294,602 thousand; net income
    143.649M / EPS 0.49 = 293.2M."""
    q = quarter(gold, NTNX, "weighted_shares_diluted", "2026-10-31")
    assert q["value"] == 294_602_000


def test_the_per_share_reads_scale_it_too_and_q4_eps_is_derived(gold):
    """/per-share reads the 10-K's year (716.4 tagged) and the first filings' counts the same way,
    so McDonald's fiscal Q4 2025 EPS is derived: shares (716.4M x 365 - Q1-Q3's) / 92 = 713,952,174
    and net income 2,164M / them = $3.031 (the year's 11.95 less 8.92). Before, the inputs were in
    millions and the check refused it."""
    from psycopg.rows import dict_row

    from query_api import per_share

    with gold.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT metric, period_start, period_end, fiscal_year, fiscal_quarter, calendar_year,"
            " calendar_quarter, calendar_primary, value, unit, value_source, source_tag,"
            " accession_no, form, filed, source_accessions, ingested_at, NULL AS filer_cik"
            " FROM gold.financials WHERE company_id = %s AND span = 'quarter'"
            " AND metric = ANY(%s) ORDER BY metric, period_end DESC",
            (MCD, list(per_share.INPUT_METRICS)))
        quarters = cur.fetchall()
        cur.execute("SELECT * FROM gold.annual_per_share(%s, 30) ORDER BY metric, period_end DESC",
                    (MCD,))
        annual = cur.fetchall()
        cur.execute("SELECT * FROM gold.per_share_originals(%s) WHERE metric = %s"
                    " AND period_end = '2026-09-30'", (MCD, "weighted_shares_diluted"))
        original = cur.fetchall()
    year = [a for a in annual if a["metric"] == "weighted_shares_diluted"
            and a["period_end"] == date(2025, 12, 31)]
    assert [a["value"] for a in year] == [716_400_000]
    assert [o["value"] for o in original] == [708_300_000]
    out = per_share.compute({"quarters": quarters, "annual": annual, "findings": []}, "quarter")
    q4 = {r["metric"]: r for r in out["rows"]  # rows carry fiscal_period, not fiscal_quarter
          if str(r["period_end"])[:10] == "2025-12-31" and r["value_source"] == "derived"}
    assert Decimal(str(q4["weighted_shares_diluted"]["value"])) == 713_952_174
    assert Decimal(str(q4["eps_diluted"]["value"])) == Decimal("3.031")


def test_a_count_tagged_a_thousand_times_too_large_is_read_in_shares(gold):
    """Waters' Q2 2026 10-Q (0001193125-26-344691) prints diluted shares 98,204 under its table's
    "(In millions...)" and tags 98,204,000,000: net income -136M / EPS -1.39 = 97.8M, its shares
    outstanding 98,225,000. Gold served 98.2 billion shares; the same filing's comparatives for
    Q2 2025 too (gold's latest filing to state that quarter), and the Q1 10-Q's."""
    q = quarter(gold, WATERS, "weighted_shares_diluted", "2026-07-04")
    assert (q["value"], q["accession_no"]) == (Decimal(98_204_000), "0001193125-26-344691")
    assert quarter(gold, WATERS, "weighted_shares_basic", "2026-07-04")["value"] == 98_204_000
    assert quarter(gold, WATERS, "weighted_shares_diluted", "2025-06-28")["value"] == 59_656_000
    assert quarter(gold, WATERS, "weighted_shares_diluted", "2026-04-04")["value"] == 82_139_000
    # the Q3 10-Q (0001193125-26-455594) tags in shares: nothing to scale
    assert quarter(gold, WATERS, "weighted_shares_diluted", "2026-10-03")["value"] == 99_000_000
    assert gold.execute("SELECT DISTINCT scale FROM gold.share_scales(ARRAY[%s])",
                        (WATERS,)).fetchall() == [(Decimal("0.001"),)]


def test_a_count_tagged_in_thousands_on_whole_shares_is_read_in_shares(gold):
    """F&M Bank's Q3 2026 10-Q (0001654954-26-009821) tags 3,587,229 diluted shares at scale 3:
    3,587,229,000; net income 2,643,000 / EPS 0.74 = 3.57M, its shares outstanding 3,551,661."""
    q = quarter(gold, FMBANK, "weighted_shares_diluted", "2026-09-30")
    assert (q["value"], q["accession_no"]) == (Decimal(3_587_229), "0001654954-26-009821")
    assert quarter(gold, FMBANK, "weighted_shares_basic", "2026-09-30")["value"] == 3_552_262


def test_a_slipped_net_income_scales_nothing(gold):
    """Spectral Capital's S-1/A (0001213900-26-085798) tags Q4 2025 net income 918,355,000 (its
    year's ProfitLoss is 1,050,906): no share count is rescaled, since its other quarters' net
    income over EPS is the count itself. The S-1/A's Oct-Dec figures are its year's under a
    quarter's dates and gold reads none of them (221, test_q4_basis.py): its Q3 2025 count from the
    10-Q of 2026-11-13 stands as tagged."""
    assert gold.execute("SELECT count(*) FROM gold.share_scales(ARRAY[%s])",
                        (SPECTRAL,)).fetchone() == (0,)
    assert quarter(gold, SPECTRAL, "weighted_shares_diluted", "2025-09-30")["value"] == 73_029_654
    assert quarter(gold, SPECTRAL, "weighted_shares_diluted", "2025-12-31") is None


def test_a_count_whose_values_span_two_scales_keeps_them(gold):
    """Fitness Champs' 10-Q (0001493152-25-029367) tags 1 share for 2024's half year (EPS 183 on
    net income 183,000: 1,000 shares) and 15,000,000 for 2025's: no one scale fits both, so neither
    moves (2025's 15,000,000 equals its shares outstanding)."""
    assert gold.execute("SELECT count(*) FROM gold.share_scales(ARRAY[%s])"
                        " WHERE accession_no = '0001493152-25-029367'",
                        (CHAMPS,)).fetchone() == (0,)


def test_eps_growth_reads_both_quarters_from_one_filing(gold):
    """NVIDIA's Q1 FY2025 10-Q (0001045810-24-000124): 5.98 against 0.82, +629%; gold's quarter is
    the Q1 FY2026 10-Q's 0.60 (after the 10-for-1), and read against 0.82 it was -26.8%."""
    g = derived(gold, NVDA, "eps_growth", "2024-04-28")
    assert (g["value"], g["accession_no"]) == (Decimal("6.292683"), "0001045810-24-000124")
    assert g["inputs"] == {"eps_diluted": 5.98, "eps_diluted_year_ago": 0.82}
    assert quarter(gold, NVDA, "eps_diluted", "2024-04-28")["value"] == Decimal("0.6")


def test_eps_growth_across_a_later_split(gold):
    """Netflix's Q3 2025 10-Q (0001065280-25-000406): 5.87 against 5.40, +8.7%; gold's quarter is
    the Q3 2026 10-Q's 0.59 (after the 10-for-1), -89% against 5.40."""
    g = derived(gold, NFLX, "eps_growth", "2025-09-30")
    assert (g["value"], g["accession_no"]) == (Decimal("0.087037"), "0001065280-25-000406")
    assert g["source_accessions"] == ["0001065280-25-000406"]
