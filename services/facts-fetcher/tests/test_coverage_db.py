"""The coverage sweep (migration 076, facts_fetcher/coverage.py) on the five loaded companies plus
a few made-up listed companies, each built to have one kind of gap; skipped unless
TEST_DATABASE_URL is set. Rolled back."""

import gzip
import os
from datetime import date, timedelta

import psycopg
import pytest
from psycopg.types.json import Jsonb

from facts_fetcher import coverage
from facts_fetcher.db import refresh_gold, refresh_silver, store_payload

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="TEST_DATABASE_URL not set")

NVDA, COST, JPM, XOM, HD = "0001045810", "0000909832", "0000019617", "0000034088", "0000354950"
FUND, BANK, NEW = "0009000001", "0009000002", "0009000003"
EDAP = "0001041934"
TODAY = date.today()


def company(conn, company_id, name, sic=None):
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, sic, exchanges)"
                 " VALUES (%s, %s, %s, %s, ARRAY['NYSE'])", (company_id, name, company_id, sic))
    conn.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                 (company_id, company_id))


def filing(conn, cik, accession, form, filed, report=None, xbrl=True):
    conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date,"
                 " report_date, is_xbrl) VALUES (%s, %s, %s, %s, %s, %s)",
                 (accession, cik, form, filed, report, xbrl))


def first_and_last(conn, company_id):
    return conn.execute(
        "SELECT min(period_end), max(period_end) FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric IN ('revenue', 'net_income', 'total_assets')",
        (company_id,)).fetchone()


@pytest.fixture
def listed(loaded):
    loaded.execute("DELETE FROM bronze.submission_filings")
    loaded.execute("UPDATE silver.companies SET exchanges = ARRAY['Nasdaq']")
    return loaded


def found(conn):
    return {(r[0], r[1]): (r[2], r[3], r[4]) for r in conn.execute(
        "SELECT company_id, kind, cause, reason, detail FROM ops.coverage_found()")}


def test_a_company_with_no_figures_says_why(listed):
    company(listed, FUND, "Some Income Fund", "6726")
    filing(listed, FUND, "0009000001-25-000001", "N-CSR", TODAY - timedelta(days=90))
    company(listed, BANK, "Some Bank", "6022")
    filing(listed, BANK, "0009000002-20-000001", "8-K", date(2020, 1, 2))
    company(listed, NEW, "Brand New Co")
    filing(listed, NEW, "0009000003-26-000001", "S-1", TODAY - timedelta(days=60))
    gaps = found(listed)
    assert gaps[(FUND, "no_figures")][:2] == ("fund", "out_of_scope")
    assert gaps[(BANK, "no_figures")][:2] == ("bank_regulator", "not_in_sec_data")
    assert gaps[(NEW, "no_figures")][:2] == ("no_reports_yet", "not_in_sec_data")
    assert not any(k == "no_figures" for (c, k) in gaps if c in (NVDA, COST, JPM, XOM, HD))


def test_figures_behind_the_latest_report(listed):
    _, last = first_and_last(listed, NVDA)
    filed = TODAY - timedelta(days=20)
    filing(listed, NVDA, "0001045810-99-000001", "10-Q", filed, last + timedelta(days=120))
    cause, reason, detail = found(listed)[(NVDA, "figures_behind")]
    assert (cause, reason) == ("companyfacts_lacks", "fixable")
    assert detail["accession_no"] == "0001045810-99-000001"
    assert detail["figures_to"] == str(last)
    # a filing without XBRL: not in the SEC's structured data
    listed.execute("UPDATE bronze.submission_filings SET is_xbrl = false"
                   " WHERE accession_no = '0001045810-99-000001'")
    assert found(listed)[(NVDA, "figures_behind")][:2] == ("no_xbrl", "not_in_sec_data")
    # 165: a commodity pool's latest figures are out of scope, as its missing metrics are (081)
    listed.execute("UPDATE silver.companies SET sic = '6221' WHERE company_id = %s", (NVDA,))
    assert found(listed)[(NVDA, "figures_behind")][:2] == ("trust", "out_of_scope")


def first_flow(conn, company_id):
    """The company's first flow, a quarter or a TTM row (213's figs.first_flow)."""
    return conn.execute(
        "SELECT least((SELECT min(period_end) FROM gold.quarterly_financials"
        "              WHERE company_id = %(c)s"
        "                AND metric IN ('revenue', 'net_income', 'operating_cash_flow')),"
        "             (SELECT min(period_end) FROM gold.derived_financials"
        "              WHERE company_id = %(c)s AND span = 'ttm'"
        "                AND metric IN ('revenue', 'net_income', 'operating_cash_flow')))",
        {"c": company_id}).fetchone()[0]


def test_an_unlinked_re_registration_and_its_history(listed):
    """An 8-K12B whose registration filed no report before it, with the figures starting in the
    successor's own first reports: its earlier reports are under the registration it succeeded,
    unlinked. 213: not when its own registration filed reports before (HCA's, a SPAC's), nor when
    the figures start long after the move or reach back past its comparatives."""
    flow = first_flow(listed, COST)
    moved = flow + timedelta(days=100)
    filing(listed, COST, "0000909832-99-000001", "8-K12B", moved)
    gaps = found(listed)
    assert gaps[(COST, "re_registration")][:2] == ("unlinked", "fixable")
    assert gaps[(COST, "re_registration")][2]["moved_on"] == str(moved)
    assert gaps[(COST, "re_registration")][2]["figures_from"] == str(flow)
    # a 10-K its own registration filed before the move: its earlier reports are its own
    filing(listed, COST, "0000909832-99-000002", "10-K", date(2009, 11, 1))  # XBRL era starts
    gaps = found(listed)
    assert (COST, "re_registration") not in gaps
    assert gaps[(COST, "history_short")][0] != "re_registration"
    assert gaps[(COST, "history_short")][1] == "fixable"
    # 165: at a commodity pool the short history is out of scope
    listed.execute("UPDATE silver.companies SET sic = '6221' WHERE company_id = %s", (COST,))
    assert found(listed)[(COST, "history_short")][:2] == ("trust", "out_of_scope")
    listed.execute("UPDATE silver.companies SET sic = '5331' WHERE company_id = %s", (COST,))
    listed.execute("DELETE FROM bronze.submission_filings"
                   " WHERE accession_no = '0000909832-99-000002'")
    assert (COST, "re_registration") in found(listed)
    # figures that start long after the move, or reach back past three years of comparatives
    for days in (-500, 1200):
        listed.execute("UPDATE bronze.submission_filings SET filing_date = %s"
                       " WHERE accession_no = '0000909832-99-000001'",
                       (flow + timedelta(days=days),))
        assert (COST, "re_registration") not in found(listed)
    listed.execute("UPDATE bronze.submission_filings SET filing_date = %s"
                   " WHERE accession_no = '0000909832-99-000001'", (moved,))
    # the predecessor linked: its CIK reported up to the move
    listed.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES ('0009000009', %s)",
                   (COST,))
    filing(listed, "0009000009", "0009000009-09-000001", "10-Q", moved - timedelta(days=30))
    gaps = found(listed)
    assert (COST, "re_registration") not in gaps

def test_a_change_of_reporting_currency_cuts_the_history_short(listed, fixtures_dir):
    """212: EDAP TMS's companyfacts as stored on hermes (fetched 2026-11-06; the mapped tags, every
    period): euros in its 20-Fs and 6-Ks from 2009, dollars from its first 10-K
    (0001104659-26-034528, filed 2026-03-25). gold reads one currency, the latest report's: its
    figures start at 2024-12-31, and coverage says why, with the 20 earlier reports in euros."""
    company(listed, EDAP, "EDAP TMS SA", "3845")  # silver.companies on hermes
    listed.execute("UPDATE silver.companies SET fiscal_year_end = '1231' WHERE company_id = %s",
                   (EDAP,))
    store_payload(listed, EDAP,
                  gzip.decompress((fixtures_dir / f"CIK{EDAP}.json.gz").read_bytes()))
    refresh_silver(listed, [EDAP])
    refresh_gold(listed, [EDAP])
    assert listed.execute("SELECT DISTINCT unit FROM gold.quarterly_financials"
                          " WHERE company_id = %s AND metric = 'revenue'",
                          (EDAP,)).fetchall() == [("USD",)]
    cause, reason, detail = found(listed)[(EDAP, "history_short")]
    assert (cause, reason) == ("currency_change", "fixable")
    assert {k: detail[k] for k in ("currency", "currency_from", "earlier_currency",
                                   "earlier_from", "earlier_reports")} == {
        "currency": "USD", "currency_from": "2024-12-31", "earlier_currency": "EUR",
        "earlier_from": "2009-12-31", "earlier_reports": 20}
    # a convenience translation is no change: the same reports with most amounts in dollars and
    # only their revenue in euros (a 20-F's translated year the other way round)
    listed.execute(
        "UPDATE silver.financial_facts f SET unit = 'USD' WHERE f.cik = %s AND f.unit = 'EUR'"
        " AND f.tag <> 'Revenues' AND NOT EXISTS (SELECT 1 FROM silver.financial_facts u"
        " WHERE u.cik = f.cik AND u.tag = f.tag AND u.unit = 'USD'"
        " AND u.accession_no = f.accession_no AND u.period_end = f.period_end"
        " AND u.period_start IS NOT DISTINCT FROM f.period_start)", (EDAP,))
    assert listed.execute("SELECT count(*) FROM silver.financial_facts WHERE cik = %s"
                          " AND unit = 'EUR' AND tag = 'Revenues'", (EDAP,)).fetchone()[0] > 20
    assert (EDAP, "history_short") not in found(listed)


def test_a_predecessor_without_an_8k12_is_found_by_its_figures(listed):
    """213: Texas Pacific Land's kind, a trust made a corporation with no 8-K12. A registration
    that is no company here, whose figures equal the company's own in its first years, that
    reported earlier and stopped as the company began: an unlinked predecessor, fixable."""
    flow = first_flow(listed, COST)
    pred, began = "0009000008", flow + timedelta(days=60)
    listed.execute(
        "INSERT INTO silver.financial_facts (cik, metric, tag, unit, period_start, period_end,"
        " value, accession_no, form, filed)"
        " SELECT %(p)s, q.metric, q.metric, 'USD', q.period_start, q.period_end, q.value,"
        " '0009000008-24-000001', '10-Q', q.period_end + 40"
        " FROM gold.quarterly_financials q WHERE q.company_id = %(c)s"
        " AND q.metric IN ('revenue', 'net_income', 'total_assets', 'stockholders_equity')"
        " AND q.value <> 0",
        {"p": pred, "c": COST})
    listed.execute(  # and its years before
        "INSERT INTO silver.financial_facts (cik, metric, tag, unit, period_start, period_end,"
        " value, accession_no, form, filed) VALUES (%s, 'total_assets', 'total_assets', 'USD',"
        " NULL, %s, 1000000, '0009000008-22-000001', '10-K', %s)",
        (pred, flow - timedelta(days=800), flow - timedelta(days=740)))
    filing(listed, pred, "0009000008-24-000002", "10-Q", began - timedelta(days=30))
    filing(listed, COST, "0000909832-99-000010", "10-K", began)  # its own first report
    cause, reason, detail = found(listed)[(COST, "re_registration")]
    assert (cause, reason) == ("predecessor", "fixable")
    assert detail["cik"] == pred and detail["figures_from"] == str(flow)
    assert detail["equal"] == detail["shared"] >= 4
    assert detail["predecessor_from"] == str(flow - timedelta(days=800))
    assert detail["predecessor_to"] == str(began - timedelta(days=30))
    # a bank's revenue is gold's sum of two tags and a fiscal Q4 is derived: neither is one filed
    # fact, and the predecessor's facts for those days differ (Lake Shore Bancorp's second-step
    # conversion); only figures read as one filed fact count
    listed.execute("UPDATE gold.quarterly_financials SET source_tag ="
                   " 'us-gaap:InterestIncomeExpenseNet+NoninterestIncome'"
                   " WHERE company_id = %s AND metric = 'revenue'", (COST,))
    derived = [r[0] for r in listed.execute(
        "SELECT period_end FROM gold.quarterly_financials WHERE company_id = %s"
        " AND metric = 'net_income' ORDER BY period_end LIMIT 3", (COST,))]
    listed.execute("UPDATE gold.quarterly_financials SET value_source = 'derived'"
                   " WHERE company_id = %s AND metric = 'net_income' AND period_end = ANY(%s)",
                   (COST, derived))
    listed.execute("UPDATE silver.financial_facts SET value = value + 1 WHERE cik = %s"
                   " AND (metric = 'revenue' OR (metric = 'net_income' AND period_end = ANY(%s)))",
                   (pred, derived))
    cause, _, detail = found(listed)[(COST, "re_registration")]
    assert cause == "predecessor" and detail["equal"] == detail["shared"] >= 4
    # still reporting: a parent's subsidiary, not a predecessor
    filing(listed, pred, "0009000008-26-000003", "10-Q", TODAY - timedelta(days=30))
    assert (COST, "re_registration") not in found(listed)
    listed.execute("DELETE FROM bronze.submission_filings"
                   " WHERE accession_no = '0009000008-26-000003'")
    assert (COST, "re_registration") in found(listed)
    # linked (re_registrations.csv): a company's own
    listed.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                   (pred, COST))
    assert (COST, "re_registration") not in found(listed)


def test_a_core_metric_missing_lately(listed):
    """Booking's kind: net income stops (its quarters end three years before the rest) while
    revenue goes on. Silver has NVIDIA's later net income: gold dropped it, a fixable gap."""
    listed.execute("UPDATE gold.quarterly_financials SET period_start = period_start - 1095,"
                   " period_end = period_end - 1095"
                   " WHERE company_id = %s AND metric = 'net_income'", (NVDA,))
    listed.execute("DELETE FROM gold.derived_financials WHERE company_id = %s"
                   " AND metric = 'net_income'", (NVDA,))
    assert listed.execute("SELECT count(*) FROM gold.quarterly_financials WHERE company_id = %s"
                          " AND metric = 'net_income'", (NVDA,)).fetchone()[0] >= 4
    cause, reason, detail = found(listed)[(NVDA, "metric_missing")]
    assert (cause, reason) == ("gold_dropped", "fixable")
    assert [m["metric"] for m in detail["metrics"]] == ["net_income"]
    listed.execute("DELETE FROM silver.financial_facts WHERE cik = %s AND metric = 'net_income'",
                   (NVDA,))
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("not_read", "fixable")


def shift_back(conn, company_id, metric, days=1095):
    conn.execute("UPDATE gold.quarterly_financials SET period_start = period_start - %s,"
                 " period_end = period_end - %s WHERE company_id = %s AND metric = %s",
                 (days, days, company_id, metric))
    conn.execute("DELETE FROM gold.derived_financials WHERE company_id = %s AND metric = %s",
                 (company_id, metric))


def test_a_metric_missing_says_whose_gap(listed):
    """081: a sum's part in silver (a biotech's net interest income) isn't the line gold dropped;
    a commodity trust has no such statements; a partnership's equity is its partners' capital."""
    shift_back(listed, NVDA, "revenue")
    listed.execute("DELETE FROM silver.financial_facts WHERE cik = %s AND metric = 'revenue'",
                   (NVDA,))
    listed.execute(
        "INSERT INTO silver.financial_facts (cik, metric, tag, unit, period_start, period_end,"
        " value, accession_no, form, filed) VALUES (%s, 'revenue', 'InterestIncomeExpenseNet',"
        " 'USD', '2026-04-01', '2026-06-30', 5000000, 'x', '10-Q', '2026-08-01')", (NVDA,))
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("not_read", "fixable")
    listed.execute("UPDATE silver.companies SET sic = '6221' WHERE company_id = %s", (NVDA,))
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("trust", "out_of_scope")

    # equity that stopped three years before the rest (the fixture has none: copy its assets back)
    listed.execute(
        "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
        " value, unit, value_source, source_tag, accession_no, form, filed, source_accessions,"
        " ingested_at, refreshed_at) SELECT company_id, 'stockholders_equity', period_start,"
        " period_end - 1095, value, unit, value_source, source_tag, accession_no, form, filed,"
        " source_accessions, ingested_at, refreshed_at FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = 'total_assets'", (COST,))
    assert found(listed)[(COST, "metric_missing")][:2] == ("not_read", "fixable")
    listed.execute("UPDATE silver.companies SET name = 'Some Pipeline Partners LP'"
                   " WHERE company_id = %s", (COST,))
    assert found(listed)[(COST, "metric_missing")][:2] == ("partners_capital", "fixable")



def report(conn, company_id, accession, concepts, lines):
    """A latest 10-Q as stored and read: its document, the concepts it prints (parser v9's
    printed facts) and the statement reader's lines."""
    filed = TODAY - timedelta(days=20)
    filing(conn, company_id, accession, "10-Q", filed)
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes) VALUES (%s, %s, '10-Q', %s, 'q.htm', 'u',"
        " '\\x00', 'x', 1)", (accession, company_id, filed))
    conn.execute("INSERT INTO silver.printed_facts (accession_no, parser, parser_version, facts)"
                 " VALUES (%s, 'rust', 'rust-9', %s)",
                 (accession, Jsonb([{"c": c, "v": "1,000"} for c in concepts])))
    conn.execute("INSERT INTO silver.statement_reads (accession_no, cik, form, period, filed,"
                 " reader, lines) VALUES (%s, %s, '10-Q', %s, %s, 'test', %s)",
                 (accession, company_id, filed - timedelta(days=40), filed, len(lines)))
    for n, line in enumerate(lines):
        conn.execute("INSERT INTO silver.statement_lines (accession_no, line, n, label, value,"
                     " section_key, table_no, row_no, titled, loss_label) VALUES (%s, %s, %s,"
                     " %s, 1000, 'I-1', 1, %s, true, false)", (accession, line, n, line, n))


def test_revenue_a_latest_report_does_not_give(listed):
    """180: revenue that stopped where the latest 10-Q's income statement has net income and no
    revenue line, and the document prints nothing under a revenue name (a biotech after its last
    collaboration revenue: Gain Therapeutics) is the SEC data's gap, not Tributary's. Net interest
    income on its cash is revenue's part at a bank only; a REIT's lease income (an industry total
    080 measured and left unmapped) keeps the gap Tributary's."""
    shift_back(listed, NVDA, "revenue")
    listed.execute("DELETE FROM silver.financial_facts WHERE cik = %s AND metric = 'revenue'",
                   (NVDA,))
    listed.execute("UPDATE silver.companies SET sic = '2834' WHERE company_id = %s", (NVDA,))
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("not_read", "fixable")  # none read
    report(listed, NVDA, "0001045810-26-900001",
           ["us-gaap:ResearchAndDevelopmentExpense", "us-gaap:InterestIncomeExpenseNet",
            "us-gaap:NetIncomeLoss"], ["net_income"])
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("none_reported", "not_in_sec_data")
    listed.execute("UPDATE silver.companies SET sic = '6022' WHERE company_id = %s", (NVDA,))
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("not_read", "fixable")
    listed.execute("UPDATE silver.companies SET sic = '6798' WHERE company_id = %s", (NVDA,))
    report(listed, NVDA, "0001045810-26-900002",
           ["us-gaap:OperatingLeaseLeaseIncome", "us-gaap:NetIncomeLoss"], ["net_income"])
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("not_read", "fixable")

def printed(conn, company_id, accession, facts, filed_days_ago=20):
    """A latest 10-Q whose printed facts (parser v9) are these (concept, start, end, value)."""
    filed = TODAY - timedelta(days=filed_days_ago)
    filing(conn, company_id, accession, "10-Q", filed)
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes) VALUES (%s, %s, '10-Q', %s, 'q.htm', 'u',"
        " '\\x00', 'x', 1)", (accession, company_id, filed))
    conn.execute("INSERT INTO silver.printed_facts (accession_no, parser, parser_version, facts)"
                 " VALUES (%s, 'rust', 'rust-9', %s)",
                 (accession, Jsonb([{"c": c, "s": str(a), "e": str(b), "v": v,
                                     "f": "ixt:num-dot-decimal"} for c, a, b, v in facts])))


def test_revenue_under_a_name_gold_does_not_read(listed):
    """218: revenue gold never read (or read for fewer than four quarters, long ago) while the
    latest report prints it every period under an industry or IFRS line gold maps for no company
    (Volaris' transport services, an IFRS bank's interest income) or only under the company's own
    tag (Safe Bulkers' sb:NetRevenues) is Tributary's gap; a pre-revenue report, a line gold
    reads at every company, or a comparative of a period gold has, is not this gap."""
    listed.execute("DELETE FROM gold.quarterly_financials WHERE company_id = %s"
                   " AND metric = 'revenue'", (NVDA,))
    listed.execute("DELETE FROM gold.derived_financials WHERE company_id = %s"
                   " AND metric = 'revenue'", (NVDA,))
    listed.execute("UPDATE silver.companies SET sic = '4512' WHERE company_id = %s", (NVDA,))
    q_start, q_end = TODAY - timedelta(days=130), TODAY - timedelta(days=40)
    assert (NVDA, "metric_missing") not in found(listed)
    printed(listed, NVDA, "0001045810-26-900101",  # pre-revenue: no revenue line
            [("us-gaap:ResearchAndDevelopmentExpense", q_start, q_end, "5,000"),
             ("us-gaap:NetIncomeLoss", q_start, q_end, "1,000")])
    assert (NVDA, "metric_missing") not in found(listed)
    transport = ("ifrs-full:RevenueFromRenderingOfTransportServices", q_start, q_end, "9,000")
    printed(listed, NVDA, "0001045810-26-900102", [transport])
    cause, reason, detail = found(listed)[(NVDA, "metric_missing")]
    assert (cause, reason) == ("revenue_tag", "fixable")
    assert detail == {"metrics": [{"metric": "revenue", "last": None}],
                      "concepts": ["ifrs-full:RevenueFromRenderingOfTransportServices"],
                      "accession_no": "0001045810-26-900102"}
    # a line gold reads at every company printed too: gold has it, another cause's gap
    printed(listed, NVDA, "0001045810-26-900103",
            [transport, ("us-gaap:Revenues", q_start, q_end, "9,000")])
    assert (NVDA, "metric_missing") not in found(listed)
    printed(listed, NVDA, "0001045810-26-900104", [("nvda:NetRevenues", q_start, q_end, "9,000")])
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("own_tag", "fixable")
    # an IFRS bank's interest income at a bank only; a zero is no revenue
    interest = ("ifrs-full:RevenueFromInterest", q_start, q_end, "9,000")
    printed(listed, NVDA, "0001045810-26-900105", [interest])
    assert (NVDA, "metric_missing") not in found(listed)
    listed.execute("UPDATE silver.companies SET sic = '6029' WHERE company_id = %s", (NVDA,))
    assert found(listed)[(NVDA, "metric_missing")][:2] == ("revenue_tag", "fixable")
    printed(listed, NVDA, "0001045810-26-900106", [interest[:3] + ("0",)])
    assert (NVDA, "metric_missing") not in found(listed)
    # ONE Gas's kind: a year of revenue long ago (fewer than four quarters); the report prints
    # the line for that year only (a comparative), then for a later quarter
    # (the fixture's two earliest net income quarters, moved to end 800 days before its latest
    # figures: it holds about two years)
    last_any = listed.execute("SELECT max(period_end) FROM gold.quarterly_financials"
                              " WHERE company_id = %s", (NVDA,)).fetchone()[0]
    last = last_any - timedelta(days=800)
    listed.execute(
        "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
        " value, unit, value_source, source_tag, accession_no, form, filed, source_accessions,"
        " ingested_at) SELECT q.company_id, 'revenue', q.period_start + x.shift,"
        " q.period_end + x.shift, 1, q.unit, q.value_source, 'us-gaap:Revenues', q.accession_no,"
        " q.form, q.filed, q.source_accessions, q.ingested_at"
        " FROM (SELECT * FROM gold.quarterly_financials WHERE company_id = %(c)s"
        "       AND metric = 'net_income' ORDER BY period_end LIMIT 2) q"
        " CROSS JOIN (SELECT %(last)s::date - max(period_end) AS shift FROM ("
        "     SELECT period_end FROM gold.quarterly_financials WHERE company_id = %(c)s"
        "     AND metric = 'net_income' ORDER BY period_end LIMIT 2) e) x",
        {"c": NVDA, "last": last})
    assert listed.execute("SELECT count(*), max(period_end) FROM gold.quarterly_financials"
                          " WHERE company_id = %s AND metric = 'revenue'",
                          (NVDA,)).fetchone() == (2, last)
    regulated = "us-gaap:RegulatedOperatingRevenue"
    printed(listed, NVDA, "0001045810-26-900107",
            [(regulated, last - timedelta(days=90), last, "9,000")])
    assert (NVDA, "metric_missing") not in found(listed)
    printed(listed, NVDA, "0001045810-26-900108",
            [(regulated, last - timedelta(days=90), last, "9,000"),
             (regulated, q_start, q_end, "9,000")])
    cause, reason, detail = found(listed)[(NVDA, "metric_missing")]
    assert (cause, detail["metrics"]) == ("revenue_tag",
                                          [{"metric": "revenue", "last": last.isoformat()}])


def test_revenue_read_for_years_before_its_quarters(listed):
    """081: the 10-Ks' years give revenue long before the first quarter of it: the 10-Qs don't tag
    it (not in the SEC's data); without those years it stays revenue_tag."""
    (ni_first,) = listed.execute(
        "SELECT min(period_end) FROM gold.quarterly_financials"
        " WHERE company_id = %s AND metric = 'net_income'", (COST,)).fetchone()
    filing(listed, COST, "0000909832-99-000003", "10-K", ni_first + timedelta(days=60))
    listed.execute("DELETE FROM gold.quarterly_financials WHERE company_id = %s"
                   " AND metric = 'revenue' AND period_end < %s",
                   (COST, ni_first + timedelta(days=450)))
    listed.execute(
        "UPDATE gold.derived_financials SET period_start = %s, period_end = %s"
        " WHERE (company_id, span, metric, period_end) = (SELECT company_id, span, metric,"
        " min(period_end) FROM gold.derived_financials WHERE company_id = %s AND span = 'ttm'"
        " AND metric = 'revenue' GROUP BY 1, 2, 3)",
        (ni_first - timedelta(days=364), ni_first, COST))
    cause, reason, detail = found(listed)[(COST, "history_short")]
    assert (cause, reason) == ("revenue_yearly", "not_in_sec_data")
    assert detail["revenue_years_from"] == str(ni_first)
    listed.execute("DELETE FROM gold.derived_financials WHERE company_id = %s"
                   " AND metric = 'revenue'", (COST,))
    assert found(listed)[(COST, "history_short")][:2] == ("revenue_tag", "fixable")
    # 080's exclusions say why: sales before excise taxes, a predecessor's filings
    listed.execute("INSERT INTO silver.industry_total_exclusions (company_id, tag, cause)"
                   " VALUES (%s, 'SalesRevenueGoodsNet', 'excise')", (COST,))
    assert found(listed)[(COST, "history_short")][:2] == ("revenue_excise", "not_in_sec_data")
    listed.execute("UPDATE silver.industry_total_exclusions SET cause = 'predecessor'"
                   " WHERE company_id = %s", (COST,))
    assert found(listed)[(COST, "history_short")][:2] == ("revenue_predecessor", "out_of_scope")


def test_documents_and_statements_in_an_exhibit(listed):
    filing(listed, JPM, "0000019617-24-000001", "10-K", TODAY - timedelta(days=200))
    filing(listed, JPM, "0000019617-24-000002", "10-Q", TODAY - timedelta(days=100))
    gaps = found(listed)
    assert gaps[(JPM, "documents_missing")] == ("none", "fixable", {
        "expected": 2, "stored": 0, "elsewhere": 0,
        "last_filed": str(TODAY - timedelta(days=100))})
    listed.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes) VALUES ('0000019617-24-000001', %s, '10-K',"
        " %s, 'a.htm', 'u', '\\x00', 'x', 1)", (JPM, TODAY - timedelta(days=200)))
    listed.execute(
        "INSERT INTO silver.filing_sections (accession_no, section_key, parser, parser_version,"
        " item, title, text, char_start, char_end) VALUES ('0000019617-24-000001', '8', 'rust',"
        " 'rust-7', '8', 'Financial Statements', 'Item 8. The information required is in"
        " Exhibit 13, the 2025 Annual Report to Shareholders.', 0, 90)")
    gaps = found(listed)
    assert gaps[(JPM, "statements_exhibit")][:2] == ("ex13", "fixable")
    assert (JPM, "documents_missing") not in gaps  # one of two stored: not under half of 8+


def test_a_combined_filing_stored_under_a_co_registrant_is_not_the_other_s(listed):
    """201: Corteva's 10-K for 2025 (0001755672-26-000004, filed 2026-02-12) is EIDP's too: EDGAR
    lists it under both CIKs, and the crawl stored it under EIDP's (0000030554), so every reader of
    documents serves it to EIDP alone. Coverage counted it stored for Corteva: Corteva has a
    documents_missing gap, one filing stored elsewhere; EIDP has none."""
    ctva, eidp, acc = "0001755672", "0000030554", "0001755672-26-000004"
    company(listed, ctva, "Corteva, Inc.", "2870")
    company(listed, eidp, "EIDP, Inc.", "2870")
    for cik in (ctva, eidp):
        filing(listed, cik, acc, "10-K", date(2026, 2, 12), date(2025, 12, 31))
    listed.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes) VALUES (%s, %s, '10-K', '2026-02-12',"
        " 'a.htm', 'u', '\\x00', 'x', 1)", (acc, eidp))
    gaps = found(listed)
    assert gaps[(ctva, "documents_missing")] == ("none", "out_of_scope", {
        "expected": 1, "stored": 0, "elsewhere": 1, "last_filed": "2026-02-12"})
    assert (eidp, "documents_missing") not in gaps


def test_a_latest_annual_report_not_stored_is_a_gap_and_a_transition_report_counts(listed):
    """201: Ferguson's latest annual report is a 10-KT (0002011641-26-000006, the five months to
    2025-12-31, filed 2026-02-27) that doc-fetcher and the crawl never stored; its 10-Qs were. One
    missing filing of ten never crossed `partial`'s threshold, and coverage counted no 10-KT."""
    fergn = "0002011641"
    company(listed, fergn, "Ferguson Enterprises Inc. /DE/", "5070")
    tenkt = "0002011641-26-000006"
    filing(listed, fergn, tenkt, "10-KT", date(2026, 2, 27), date(2025, 12, 31))
    for i, (filed, report) in enumerate(((date(2026, 6, 9), date(2026, 4, 30)),
                                         (date(2026, 9, 9), date(2026, 7, 31)),
                                         (date(2026, 11, 9), date(2026, 9, 30)))):
        acc = f"0002011641-26-00002{i}"
        filing(listed, fergn, acc, "10-Q", filed, report)
        listed.execute(
            "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
            " url, content_gzip, content_sha256, size_bytes) VALUES (%s, %s, '10-Q', %s, 'q.htm',"
            " 'u', '\\x00', 'x', 1)", (acc, fergn, filed))
    gaps = found(listed)
    assert gaps[(fergn, "documents_missing")] == ("latest_annual", "out_of_scope", {
        "expected": 4, "stored": 3, "elsewhere": 0, "last_filed": "2026-11-09",
        "latest_annual": tenkt})
    listed.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name, url,"
        " content_gzip, content_sha256, size_bytes) VALUES (%s, %s, '10-KT', '2026-02-27',"
        " 'k.htm', 'u', '\\x00', 'x', 1)", (tenkt, fergn))
    assert (fergn, "documents_missing") not in found(listed)


def test_a_successor_issuer_without_reports_of_its_own_is_unlinked_not_out_of_the_sec(listed):
    """201: Brookfield Infrastructure Partners Inc. (0002155396) filed its 8-K12B on 2026-11-19,
    succeeding BIP L.P.'s registration, and no report of its own since; BIP L.P.'s reports are in
    the SEC's data. It read "no reports yet", not in SEC data. A move 18 months back or more, or a
    company that has filed its own reports since, is read as before."""
    bip, old = "0002155396", "0009000099"
    company(listed, bip, "Brookfield Infrastructure Partners Inc.", "4911")
    filing(listed, bip, "0001193125-26-000001", "8-K12B", TODAY - timedelta(days=14))
    company(listed, old, "A Company That Moved Long Ago")
    filing(listed, old, "0009000099-15-000001", "8-K12B", date(2015, 3, 2))
    gaps = found(listed)
    assert gaps[(bip, "no_figures")] == ("successor", "fixable", {
        "moved_on": str(TODAY - timedelta(days=14)),
        "first_filing": str(TODAY - timedelta(days=14))})
    assert gaps[(old, "no_figures")][:2] == ("no_sec_reports", "not_in_sec_data")


def test_a_successor_whose_submissions_name_no_exchange_yet_is_listed(listed):
    """250: the SEC moves a ticker in company_tickers.json days before the successor's own
    submissions list its exchange. Brookfield Corp Ltd. (0002161815, BN) filed its 8-K12B
    (0001104659-26-133401) on 2026-12-01 and Navigator Gas plc (0002152859, NVGS) its own
    (0001193125-26-485212) the next day; on hermes both hold their ticker, an empty exchanges array
    and no figures, and had no coverage row. WISeQey (0001738699), a successor on OTC, stays out;
    so does a ticker with no exchange and no 8-K12B or 8-K12G3 within the year."""
    def successor(company_id, name, sic, ticker, exchanges, accession=None, days=0):
        listed.execute("INSERT INTO silver.companies (company_id, name, current_cik, sic, tickers,"
                       " exchanges) VALUES (%s, %s, %s, %s, %s, %s)",
                       (company_id, name, company_id, sic, [ticker], exchanges))
        listed.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                       (company_id, company_id))
        if accession:
            filing(listed, company_id, accession, "8-K12B", TODAY - timedelta(days=days))

    bn, nvgs, wise, quiet = "0002161815", "0002152859", "0001738699", "0009000098"
    successor(bn, "Brookfield Corp Ltd.", "6512", "BN", [], "0001104659-26-133401", 5)
    successor(nvgs, "Navigator Gas plc", "4412", "NVGS", [], "0001193125-26-485212", 4)
    successor(wise, "WISeQey Corp.", "7374", "WSKEF", ["OTC"], "0001213900-26-106484", 65)
    successor(quiet, "A Ticker With No Exchange", "7374", "QUIET", [])
    gaps = found(listed)
    for company_id, days in ((bn, 5), (nvgs, 4)):
        moved = str(TODAY - timedelta(days=days))
        assert gaps[(company_id, "no_figures")] == ("successor", "fixable", {
            "moved_on": moved, "first_filing": moved}), company_id
    assert not {k for k in gaps if k[0] in (wise, quiet)}


def test_refresh_keeps_first_seen_and_closes_gaps(listed):
    company(listed, FUND, "Some Income Fund", "6726")
    filing(listed, FUND, "0009000001-25-000001", "N-CSR", TODAY - timedelta(days=90))
    listed.execute("DELETE FROM ops.coverage")
    assert coverage.refresh(listed) >= 1
    listed.execute("UPDATE ops.coverage SET first_seen = '2026-01-01'")
    coverage.refresh(listed)
    assert listed.execute("SELECT first_seen::date FROM ops.coverage WHERE company_id = %s",
                          (FUND,)).fetchone()[0] == date(2026, 1, 1)
    listed.execute("UPDATE silver.companies SET exchanges = NULL WHERE company_id = %s", (FUND,))
    coverage.refresh(listed)
    assert not listed.execute("SELECT 1 FROM ops.coverage WHERE company_id = %s",
                              (FUND,)).fetchone()
    listed_now, gaps = listed.execute("SELECT listed, gaps FROM ops.coverage_runs"
                                      " ORDER BY run_at DESC LIMIT 1").fetchone()
    assert listed_now == 5 and gaps == listed.execute("SELECT count(*) FROM ops.coverage"
                                                      ).fetchone()[0]


def test_readers_ops_and_the_public_counts(listed, capsys):
    company(listed, FUND, "Some Income Fund", "6726")
    filing(listed, FUND, "0009000001-25-000001", "N-CSR", TODAY - timedelta(days=90))
    coverage.refresh(listed)
    listed.execute("SET LOCAL ROLE ops_reader")
    assert listed.execute("SELECT name FROM ops.coverage_report WHERE company_id = %s",
                          (FUND,)).fetchone() == ("Some Income Fund",)
    assert listed.execute("SELECT companies FROM ops.coverage_summary WHERE kind = 'no_figures'"
                          " AND cause = 'fund'").fetchone() == (1,)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), listed.transaction():
        listed.execute("SELECT 1 FROM ops.coverage LIMIT 1")
    listed.execute("RESET ROLE")
    listed.execute("SET LOCAL ROLE query_api")
    counts = listed.execute("SELECT kind, reason, companies, listed"
                            " FROM ops.public_coverage_gaps()").fetchall()
    assert ("no_figures", "out_of_scope", 1, 6) in counts
    listed.execute("RESET ROLE")
    print(coverage.render_summary(coverage.summary(listed)))
    print(coverage.render_rows(coverage.rows(listed, "no_figures")))
    out = capsys.readouterr().out
    assert "no_figures" in out and "Some Income Fund" in out


def test_the_monthly_sample_is_seeded_by_month(listed):
    a = coverage.sample_companies(listed, "2026-11", n=3)
    assert a == coverage.sample_companies(listed, "2026-11", n=3)
    assert len(a) == 3
    months = {tuple(c["company_id"] for c in coverage.sample_companies(listed, m, n=3))
              for m in ("2026-11", "2026-12", "2027-01", "2027-02")}
    assert len(months) > 1
    seen = {c["company_id"]: coverage.shown(listed, c["company_id"]) for c in a}
    text = coverage.checklist("2026-11", a, seen)
    assert text.startswith("# Coverage audit 2026-11")
    assert text.count("\n## ") == 3 and "- [ ] revenue TTM to" in text
