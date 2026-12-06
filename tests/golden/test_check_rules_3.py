"""Migration 251's check rules on real payloads: the companies' companyfacts as stored in bronze on
hermes (2026-12-05), trimmed by trim_facts.py's rule (fixtures/checks3/; Glen Burnie's over the five
years to 2015, so its two slipped years have right ones around them), through bronze -> silver ->
gold with their real SICs, once for the module; gold's refresh runs the checks.

- 189: Glen Burnie's 10-K of 2015 (0001571049-15-002039) gives 2012's and 2013's quarters in
  thousands as dollars: Q1 2012 net income 730 where its 10-Q gave 730,000. Gold serves the latest
  filing's figure; the restatement is a warning, rule 'scale'. BK Technologies' Q1 2024 10-Q
  (0001654954-24-005809) gives Q1 2023 capex as 592 (its 2023 10-Q 592,000), and gold derives Q2
  2023 as H1's 918,000 less 592: outlier, rule 'scale', side 'absorbed'.
- 191: Eastern Co's 10-Q for Q3 2023 (0001654954-23-013877), the quarter's only filing, tags its
  income tax as -984,289 beside pretax income of 4,046,248 and net income of 3,061,959: sign_flip,
  rule 'arithmetic'. Packaging Corporation's Q2 2023 (-65,100,000 in its Q2 2024 10-Q) is none:
  its 2023 10-Q gave +65,100,000, and 245's word reads that at a rebuild (hermes served the minus
  from gold built at 165's rules, where 251 measured it).
- 190: Main Street Capital's Q1 2026 10-Q (0001396440-26-000073) tags net investment income per
  share, 0.93, as EPS beside net income of 48,981,000 on 90,654,821 shares (0.54 a share):
  impossible_value, rule 'eps_above', a warning.
- 195: Park Aerospace's 10-K for fiscal 2024 (0001437749-24-019951) gives its quarters' weighted
  shares in thousands (Q3 of fiscal 2023: 20,471, three filings before gave 20,471,000) beside its
  years' in units, so 176's share_scales leaves it, and gold serves the latest: EPS 0.11 times
  20,471 is a thousandth of net income of 2,230,000. impossible_value, rule 'scale', an error,
  195's rule the other way. BBX Capital's Q1 2020 (19,318 in its 10-Q) is none: 176 reads it as
  19,318,000 at a rebuild.
- 193: Triton's Q2 2024 10-Q tags only its equipment trading revenues as Revenues (13,971,000)
  beside operating income of 152,030,000: impossible_value, rule 'operating_income > revenue'.
- 188: Axsome's 10-K for 2016 (0001558370-17-001426) gives 2015's quarters' total operating
  expenses as operating income (Q1 2015 1,933,123, its 10-Q -1,933,123) beside net losses:
  restatement, rule 'sign', a warning.

Skipped unless TEST_DATABASE_URL is set; rolled back."""

import gzip
import os
from datetime import date
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent / "fixtures" / "checks3"
GLBZ, BKTI, PKG, MAIN = "0000890066", "0000002186", "0000075677", "0001396440"
BBX, TRITON, AXSM = "0001814974", "0001660734", "0001579428"
EASTERN, PARK = "0000031107", "0000076267"
COMPANIES = [  # company_id, name, SIC, fiscal year end (silver.companies on hermes)
    (GLBZ, "GLEN BURNIE BANCORP", "6022", "1231"),
    (BKTI, "BK Technologies Corp", "3663", "1231"),
    (PKG, "PACKAGING CORP OF AMERICA", "2650", "1231"),
    (MAIN, "Main Street Capital CORP", None, "1231"),
    (BBX, "BBX Capital, Inc.", "5400", "1231"),
    (TRITON, "Triton International Ltd", "7359", "1231"),
    (AXSM, "Axsome Therapeutics, Inc.", "2834", "1231"),
    (EASTERN, "EASTERN CO", "3420", "0103"),
    (PARK, "PARK AEROSPACE CORP", "3728", "0228"),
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


def served(conn, company: str, metric: str, end: str):
    row = conn.execute("SELECT value FROM gold.quarterly_financials WHERE company_id = %s"
                       " AND metric = %s AND period_end = %s",
                       (company, metric, date.fromisoformat(end))).fetchone()
    return row[0] if row else None


GLBZ_QUARTERS = ("2012-03-31", "2012-06-30", "2012-09-30", "2012-12-31",
                 "2013-03-31", "2013-06-30", "2013-09-30", "2013-12-31")


def test_a_run_of_quarters_a_later_filing_gave_at_a_thousandth_is_a_scale_warning(gold):
    """251 (1): gold serves the later filing's figure; 191's rule needs two right neighbours."""
    assert served(gold, GLBZ, "net_income", "2012-03-31") == 730
    for end in GLBZ_QUARTERS:
        severity, detail = findings(gold, GLBZ, "restatement", end)["net_income"]
        assert severity == "warning", end
        assert detail["rule"] == "scale", end
        assert float(detail["vs_median"]) < 0.01, end
    # the right quarters either side restated nothing at a scale
    for end in ("2011-12-31", "2014-03-31"):
        found = findings(gold, GLBZ, "restatement", end).get("net_income")
        assert found is None or found[0] == "info", end


def test_a_quarter_derived_across_a_scale_slip_is_an_outlier(gold):
    """251 (2): Q2 is H1 less a Q1 at a thousandth; Q3 used no figure of that filing."""
    severity, detail = findings(gold, BKTI, "restatement", "2023-03-31")["capex"]
    assert (severity, detail["rule"]) == ("warning", "scale")
    severity, detail = findings(gold, BKTI, "outlier", "2023-06-30")["capex"]
    assert severity == "warning"
    assert (detail["rule"], detail["side"]) == ("scale", "absorbed")
    assert detail["slipped"] == "2023-03-31"
    assert float(detail["vs_median"]) > 1.5
    found = findings(gold, BKTI, "outlier", "2023-09-30").get("capex")
    assert found is None or found[1].get("side") != "absorbed"


def test_income_tax_its_quarter_s_arithmetic_denies_is_a_sign_warning(gold):
    """251 (3): pretax less the tax misses net income; pretax plus it gives it exactly."""
    assert served(gold, EASTERN, "income_tax", "2023-09-30") == -984_289
    severity, detail = findings(gold, EASTERN, "sign_flip", "2023-09-30")["income_tax"]
    assert severity == "warning"
    assert detail["rule"] == "arithmetic"
    assert detail["tag"] == "us-gaap:IncomeTaxExpenseBenefit"
    assert detail["accession_no"] == "0001654954-23-013877"
    # a quarter whose tax is signed as an expense is no finding (Q1 2023: 194,845)
    found = findings(gold, EASTERN, "sign_flip", "2023-04-01").get("income_tax")
    assert found is None or found[1].get("rule") != "arithmetic"


def test_a_tax_sign_another_filing_gives_right_is_gold_s_and_no_finding(gold):
    """245's word reads Packaging Corporation's 2023 10-Q (+65.1M), not its 2024 10-Q's minus."""
    assert served(gold, PKG, "income_tax", "2023-06-30") == 65_100_000
    found = findings(gold, PKG, "sign_flip", "2023-06-30").get("income_tax")
    assert found is None or found[1].get("rule") != "arithmetic"


def test_eps_above_net_income_per_share_is_a_warning(gold):
    """251 (4): net investment income per share tagged as EPS."""
    for metric in ("eps_basic", "eps_diluted"):
        severity, detail = findings(gold, MAIN, "impossible_value", "2026-03-31")[metric]
        assert severity == "warning", metric
        assert detail["rule"] == "eps_above", metric
        assert float(detail["factor"]) == pytest.approx(0.93 / (48_981_000 / 90_654_821),
                                                        rel=2e-3), metric


def test_eps_a_thousandth_of_net_income_over_the_shares_is_an_error(gold):
    """251 (5): 195's scale rule the other way: the count tagged in thousands."""
    assert served(gold, PARK, "weighted_shares_basic", "2022-11-27") == 20_471
    found = findings(gold, PARK, "impossible_value", "2022-11-27")
    assert found["eps_basic"] == ("error", {"rule": "scale"})


def test_a_count_176_scales_is_gold_s_and_no_finding(gold):
    """176's share_scales reads BBX Capital's 19,318 as 19,318,000: EPS ties net income."""
    assert served(gold, BBX, "weighted_shares_basic", "2020-03-31") == 19_318_000
    assert "eps_basic" not in findings(gold, BBX, "impossible_value", "2020-03-31")


def test_operating_income_above_revenue_is_a_warning(gold):
    """251 (6): the revenue gold reads is one of its parts."""
    severity, detail = findings(gold, TRITON, "impossible_value", "2024-06-30")["operating_income"]
    assert severity == "warning"
    assert detail["rule"] == "operating_income > revenue"
    assert float(detail["factor"]) == pytest.approx(152_030_000 / 13_971_000, rel=1e-3)


def test_operating_income_restated_to_the_sign_its_quarter_denies_is_a_warning(gold):
    """251 (7): a later filing's sign slip, which 245 doesn't judge."""
    assert served(gold, AXSM, "operating_income", "2015-03-31") == 1_933_123
    for end in ("2015-03-31", "2015-06-30", "2015-09-30"):
        severity, detail = findings(gold, AXSM, "restatement", end)["operating_income"]
        assert (severity, detail["rule"]) == ("warning", "sign"), end
