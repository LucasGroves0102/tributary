"""Migration 191's three check rules, 195's, 196's and 203's on real payloads: the companies'
companyfacts as stored in bronze on hermes (2026-12-03), trimmed by trim_facts.py's rule
(fixtures/checks/), through bronze -> silver -> gold with their real SICs, once for the module;
gold's refresh runs the checks.

- DarioHealth's Q3 2026 10-Q (0001104659-26-125567) tags its loss per share as 0.73 beside a net
  loss of 8,849,000 on 12,060,332 shares: impossible_value, rule 'sign', an error. Gold keeps EPS
  as filed (the sign rule), so the finding is what tells a reader.
- Jefferson Capital's 10-K for 2025 (0001104659-26-027199) tags LongTermDebt 1,753,800,000 beside
  total liabilities of 1,611,238,000: impossible_value, rule 'debt > total_liabilities'.
- Digital Realty's 10-K for 2025 (0001104659-26-015365) tags its 2024-12-31 shares outstanding
  336,637 (its earlier filings 336,637,000), which gold serves as the latest filing's: outlier,
  rule 'scale', a warning, where 041's outlier test only looked up.
- BridgeBio Oncology's Q2 2026 10-Q (0001193125-26-344661) prints a loss per share of 705.20 on a
  net loss of 56,454 thousand and 80,054 thousand shares; its Q1 10-Q prints 526.11 and tags the
  count in thousands without its scale: impossible_value, rule 'scale' (195), an error, by the
  weighted count in Q2 and by the shares outstanding its own filing gives in Q1.
- Geron's 10-Ks tag the year's revenue only by product and royalty, so gold has no fourth quarter
  of 2024 or 2025; each hole follows two or three contiguous quarters (the payload starts in 2024):
  series_gap (196), info, where it needed four.
- 203: Guided Therapeutics' Q3 2026 10-Q (0001477932-26-007012) tags its shares outstanding at
  2026-09-30 as 98,188 after 96,537,000 and 96,508,000, its newest quarter: outlier, rule 'scale',
  side 'before'. PAVmed's Q3 2026 10-Q (0001437749-26-037174) restates Q3 2025's basic EPS for its
  reverse split, -8.81, and not its diluted, so gold reads -0.29 from the quarter's own 10-Q:
  impossible_value, rule 'basis', on the earlier figure. Etsy's Q2 2026 10-Q
  (0001370637-26-000080) prints basic -0.49 and diluted -0.36: rule 'eps_diluted > eps_basic',
  info (the filing's own). LendingTree's Q3 2026 10-Q (0001628280-26-071681) tags its segment
  note's profit, 96,140,000, as GrossProfit beside revenue 343,588,000 and cost of revenue
  11,670,000: rule 'gross_identity', a warning.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from datetime import date
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "checks"
DARIO, DLR, JEFFERSON = "0001533998", "0001297996", "0002046042"
BBOT, GERON = "0001869105", "0000886744"
GUIDED, PAVMED, ETSY, TREE = "0000924515", "0001624326", "0001370637", "0001434621"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (DARIO, "DarioHealth Corp.", "3841", "1231"),
    (DLR, "DIGITAL REALTY TRUST, INC.", "6798", "1231"),
    (JEFFERSON, "Jefferson Capital, Inc. / DE", "6153", "1231"),
    (BBOT, "BridgeBio Oncology Therapeutics, Inc.", "2834", "1231"),
    (GERON, "GERON CORP", "2834", "1231"),
    (GUIDED, "GUIDED THERAPEUTICS INC", "3845", "1231"),
    (PAVMED, "PAVmed Inc.", "3841", "1231"),
    (ETSY, "ETSY INC", "7389", "1231"),
    (TREE, "LendingTree, Inc.", "6163", "1231"),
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


def findings(conn, company: str, check: str, end: str) -> dict[str, tuple[str, dict]]:
    return {m: (s, d) for m, s, d in conn.execute(
        "SELECT metric, severity, detail FROM ops.quality_findings WHERE company_id = %s"
        " AND check_name = %s AND period_end = %s", (company, check, date.fromisoformat(end)))}


def test_a_loss_per_share_tagged_as_a_profit_is_an_error(gold):
    found = findings(gold, DARIO, "impossible_value", "2026-09-30")
    assert found["eps_basic"] == ("error", {"rule": "sign"})
    assert found["eps_diluted"] == ("error", {"rule": "sign"})
    # the nine months' 2.46 on a 25,022,000 loss is the year-to-date figure, not a quarter


def test_debt_above_every_liability_is_an_error(gold):
    found = findings(gold, JEFFERSON, "impossible_value", "2025-12-31")
    assert found["long_term_debt"] == ("error", {"rule": "debt > total_liabilities"})


def test_a_quarter_a_thousand_times_short_of_its_neighbours_is_a_scale_outlier(gold):
    found = findings(gold, DLR, "outlier", "2024-12-31")
    severity, detail = found["shares_outstanding"]
    assert severity == "warning"
    assert detail["rule"] == "scale"
    assert detail["accession_no"] == "0001104659-26-015365"
    assert float(detail["vs_neighbours"]) == pytest.approx(336_637 / 331_347_000, rel=1e-3)


def test_the_neighbours_of_a_scale_slip_are_no_findings(gold):
    for end in ("2024-09-30", "2025-03-31"):
        assert "shares_outstanding" not in findings(gold, DLR, "outlier", end)


def test_eps_a_thousand_times_net_income_over_the_shares_is_an_error(gold):
    for end in ("2026-03-31", "2026-06-30"):
        found = findings(gold, BBOT, "impossible_value", end)
        assert found["eps_basic"] == ("error", {"rule": "scale"}), end
        assert found["eps_diluted"] == ("error", {"rule": "scale"}), end
    # Q3 2026's 0.43 on a 34,176,000 loss and 80,184,540 shares is right
    q3 = findings(gold, BBOT, "impossible_value", "2026-09-30")
    assert "eps_basic" not in q3 and "eps_diluted" not in q3


def test_a_quarter_missing_after_two_contiguous_ones_is_a_series_gap(gold):
    for end, start, to in (("2026-03-31", "2025-10-01", "2025-12-31"),
                           ("2025-03-31", "2024-10-01", "2024-12-31")):
        found = findings(gold, GERON, "series_gap", end)
        assert found["revenue"] == ("info", {"missing_from": start, "missing_to": to}), end
    # the quarters either side of a hole are no gap
    assert "revenue" not in findings(gold, GERON, "series_gap", "2025-09-30")


def test_the_newest_quarter_a_thousandth_of_the_two_before_is_a_scale_outlier(gold):
    """203: no quarter after it, so 191's rule never looked; the two before it agree."""
    severity, detail = findings(gold, GUIDED, "outlier", "2026-09-30")["shares_outstanding"]
    assert severity == "warning"
    assert (detail["rule"], detail["side"]) == ("scale", "before")
    assert detail["accession_no"] == "0001477932-26-007012"
    assert float(detail["vs_neighbours"]) == pytest.approx(98_188 / 96_537_000, rel=1e-3)
    # the quarters before it are no findings
    for end in ("2026-03-31", "2026-06-30"):
        assert "shares_outstanding" not in findings(gold, GUIDED, "outlier", end)


def test_eps_of_one_quarter_from_two_filings_on_two_bases_is_a_warning_on_the_earlier(gold):
    found = findings(gold, PAVMED, "impossible_value", "2025-09-30")
    severity, detail = found["eps_diluted"]
    assert severity == "warning"
    assert detail == {"rule": "basis", "accession_no": "0001493152-25-022017",
                      "other_accession_no": "0001437749-26-037174",
                      "factor": pytest.approx(0.0329, abs=1e-4)}
    assert "eps_basic" not in found  # the later filing's figure is the restated one


def test_diluted_eps_above_basic_in_the_filing_s_own_figures_is_info(gold):
    severity, detail = findings(gold, ETSY, "impossible_value", "2026-06-30")["eps_diluted"]
    assert severity == "info"
    assert detail == {"rule": "eps_diluted > eps_basic", "accession_no": "0001370637-26-000080",
                      "other_accession_no": "0001370637-26-000080"}


def test_gross_profit_that_isnt_revenue_less_cost_of_revenue_is_a_warning(gold):
    severity, detail = findings(gold, TREE, "impossible_value", "2026-09-30")["gross_profit"]
    assert severity == "warning"
    assert detail["rule"] == "gross_identity"
    assert detail["accession_no"] == "0001628280-26-071681"
    assert float(detail["factor"]) == pytest.approx(96_140_000 / (343_588_000 - 11_670_000),
                                                    abs=1e-4)
