"""db/backout: the files run newest first, each puts back exactly the bodies the older migration
created, and each refuses (changing nothing) out of order, twice, or as a login that doesn't own the
functions. Skipped unless TEST_DATABASE_URL is set (CI: a superuser; the migrations ran as the
non-superuser `migrator`, which owns the functions). Every test is rolled back."""

import hashlib
import importlib.util
import os
import re
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "db" / "migrations"
_spec = importlib.util.spec_from_file_location("backout_guards",
                                               ROOT / "scripts" / "backout_guards.py")
guards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guards)

# What each file must put back: the function's body as an older migration created it (None: the
# function is gone). Independent of the guards, which are measured from the files themselves.
RESTORES = {
    "company_tags_272.sql": {"ops.check_financials(text[])": "264_q4_recast.sql"},
    "shell_history_265.sql": {
        "gold.best_facts(text[],date)": "264_q4_recast.sql",
        "gold.quarterly_candidates(text[],date)": "264_q4_recast.sql",
    },
    "q4_recast_264.sql": {
        "gold.best_facts(text[],date)": "263_copied_instants.sql",
        "gold.quarterly_candidates(text[],date)": "247_versions_across_tags.sql",
        "ops.check_financials(text[])": "257_equity_basis.sql",
    },
    "copied_instants_263.sql": {"gold.best_facts(text[],date)": "257_equity_basis.sql"},
    "equity_basis_257.sql": {
        "gold.best_facts(text[],date)": "253_release_owners.sql",
        "ops.check_financials(text[])": "255_basis_breaks.sql",
    },
    "annual_per_share_256.sql": {
        "gold.annual_per_share(text,integer,date)": "176_share_scales.sql",
    },
    "basis_breaks_255.sql": {
        "gold.derived_rows(text[],date,gold.quarter_row[])": "243_measuring_units.sql",
        "ops.check_financials(text[])": "253_release_owners.sql",
        "gold.basis_breaks(gold.quarter_row[])": None,
    },
    "after_quarter_instants_254.sql": {
        "gold.quarterly_rows(text[],date)": "243_measuring_units.sql"},
    "release_owners_253.sql": {
        "gold.usable_facts(text[],date)": "238_release_currency.sql",
        "gold.best_facts(text[],date)": "247_versions_across_tags.sql",
        "gold.release_years(text[],date)": "239_release_bases.sql",
        "ops.check_financials(text[])": "251_check_rules_3.sql",
        "gold.knowledge_facts(text)": "165_release_figures.sql",
        "ops.company_backlog(text)": "232_segment_recheck.sql",
        "gold.release_owners(text[],date)": None,
    },
    "check_rules_3_251.sql": {"ops.check_financials(text[])": "248_release_quarter.sql"},
    "release_quarter_248.sql": {"ops.check_financials(text[])": "247_versions_across_tags.sql"},
    "versions_across_tags_247.sql": {
        "gold.best_facts(text[],date)": "246_ifrs_bases.sql",
        "gold.quarterly_candidates(text[],date)": "246_ifrs_bases.sql",
        "ops.check_financials(text[])": "245_sign_slips.sql",
    },
    "coverage_successors_250.sql": {"ops.coverage_found()": "218_revenue_coverage.sql"},
    "ifrs_bases_246.sql": {
        "gold.best_facts(text[],date)": "245_sign_slips.sql",
        "gold.quarterly_candidates(text[],date)": "244_release_year_change.sql",
    },
    "sign_slips_245.sql": {
        "gold.best_facts(text[],date)": "240_release_net_income.sql",
        "ops.check_financials(text[])": "244_release_year_change.sql",
    },
    "release_year_change_244.sql": {
        "gold.quarterly_candidates(text[],date)": "243_measuring_units.sql",
        "ops.check_financials(text[])": "243_measuring_units.sql",
        "gold.release_year_change(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)":
            None,
    },
    "measuring_units_243.sql": {
        "gold.quarterly_rows(text[],date)": "241_q4_as_filed.sql",
        "gold.derived_rows(text[],date,gold.quarter_row[])": "221_q4_basis.sql",
        "ops.check_financials(text[])": "240_release_net_income.sql",
        "gold.quarterly_candidates(text[],date)": None,
        "gold.measuring_unit_companies(text[])": None,
    },
    "q4_as_filed_241.sql": {
        "gold.quarterly_rows(text[],date)": "239_release_bases.sql",
    },
    "release_net_income_240.sql": {
        "gold.best_facts(text[],date)": "225_sign_twins.sql",
        "ops.check_financials(text[])": "239_release_bases.sql",
        "gold.minority_shares(text[],date)": None,
    },
    "release_bases_239.sql": {
        "gold.quarterly_rows(text[],date)": "225_sign_twins.sql",
        "ops.check_financials(text[])": "226_negative_lines.sql",
        "gold.release_years(text[],date)": None,
        "gold.release_basis_ratio(numeric,numeric,numeric,bigint,boolean,numeric,bigint,boolean)":
            None,
    },
    "release_currency_238.sql": {
        "gold.usable_facts(text[],date)": "194_cash_restricted.sql",
    },
    "sign_twins_225.sql": {
        "gold.best_facts(text[],date)": "224_wrong_scale.sql",
        "gold.quarterly_rows(text[],date)": "221_q4_basis.sql",
    },
    "wrong_scale_224.sql": {"gold.best_facts(text[],date)": "222_scale_pairs.sql"},
    "scale_pairs_222.sql": {"gold.best_facts(text[],date)": "221_q4_basis.sql"},
    "q4_basis_221.sql": {
        "gold.best_facts(text[],date)": "215_shells.sql",
        "gold.quarterly_rows(text[],date)": "172_year_basis.sql",
        "gold.derived_rows(text[],date,gold.quarter_row[])": "176_share_scales.sql",
    },
    "coverage_218.sql": {"ops.coverage_found()": "213_re_registrations.sql"},
    "industry_revenue_217.sql": {
        "silver.refresh_financial_facts(text[])": "063_rebuild_speed.sql",
    },
    "shells_215.sql": {"gold.best_facts(text[],date)": "214_acquired_statements.sql"},
    "acquired_statements_214.sql": {"gold.best_facts(text[],date)": "209_share_classes.sql"},
    "coverage_213.sql": {"ops.coverage_found()": "212_currency_change.sql"},
    "coverage_212.sql": {"ops.coverage_found()": "201_coverage_own_documents.sql"},
    "share_classes_209.sql": {"gold.best_facts(text[],date)": "198_foreign_figures.sql"},
    "reading_207.sql": {
        "gold.reading(text,text,text,date,date,numeric,jsonb,text,text,numeric,text,boolean)":
            "155_analyst_fixes_1.sql",
    },
    "roe_202.sql": {
        "gold.not_meaningful(text,numeric,jsonb,numeric,text)": "155_analyst_fixes_1.sql",
    },
    "coverage_201.sql": {"ops.coverage_found()": "180_revenue_none_reported.sql"},
    "balance_sheet_198.sql": {"gold.best_facts(text[],date)": "184_share_counts.sql"},
    "cash_194.sql": {"gold.usable_facts(text[],date)": "193_cet1_ratio.sql"},
    "cet1_193.sql": {"gold.usable_facts(text[],date)": "176_share_scales.sql"},
    "share_counts_184.sql": {"gold.best_facts(text[],date)": "177_gold_picks.sql"},
    "coverage_180.sql": {"ops.coverage_found()": "165_release_figures.sql"},
    "picks_177.sql": {
        "gold.best_facts(text[],date)": "172_year_basis.sql",
    },
    "share_scales_176.sql": {
        "gold.usable_facts(text[],date)": "172_year_basis.sql",
        "gold.derived_rows(text[],date,gold.quarter_row[])": "172_year_basis.sql",
        "gold.annual_per_share(text,integer,date)": "087_point_in_time_reads.sql",
        "gold.per_share_originals(text,date)": "140_per_share_originals.sql",
        "gold.share_scales(text[])": None,
    },
    "year_basis_172.sql": {
        "gold.usable_facts(text[],date)": "165_release_figures.sql",
        "gold.best_facts(text[],date)": "155_analyst_fixes_1.sql",
        "gold.quarterly_rows(text[],date)": "155_analyst_fixes_1.sql",
        "gold.derived_rows(text[],date,gold.quarter_row[])": "085_point_in_time_pipeline.sql",
    },
    "release_figures_165.sql": {
        "gold.usable_facts(text[],date)": "155_analyst_fixes_1.sql",
        "gold.knowledge_facts(text)": "086_financials_known.sql",
        "ops.company_backlog(text)": "086_financials_known.sql",
        "ops.release_backlog(text)": None,
        "ops.coverage_found()": "081_coverage_notes.sql",
    },
    "analyst_fixes_155.sql": {
        "gold.usable_facts(text[],date)": "085_point_in_time_pipeline.sql",
        "gold.best_facts(text[],date)": "085_point_in_time_pipeline.sql",
        "gold.quarterly_rows(text[],date)": "085_point_in_time_pipeline.sql",
        "gold.not_meaningful(text,numeric,jsonb,numeric,text)": "083_gross_sales_revenue.sql",
        "gold.reading(text,text,text,date,date,numeric,jsonb,text,text,numeric,text,boolean)":
            "078_screener_figures.sql",
        "gold.company_confidence(text,text,date)": "087_point_in_time_reads.sql",
        "gold.not_meaningful_for(text,text)": None,
    },
    "point_in_time_085.sql": {
        "gold.usable_facts(text[])": "056_ifrs_currencies.sql",
        "gold.best_facts(text[])": "080_revenue_industry_tags.sql",
        "gold.refresh_quarterly_financials(text[])": "043_interest_expense_sign.sql",
        "gold.refresh_derived_financials(text[])": "084_net_sales_gross_margin.sql",
        "gold.usable_facts(text[],date)": None,
        "gold.best_facts(text[],date)": None,
        "gold.quarterly_rows(text[],date)": None,
        "gold.derived_rows(text[],date,gold.quarter_row[])": None,
        # 086's history
        "gold.refresh_financials(text[])": "078_screener_figures.sql",
        "ops.company_rule_version(text)": "071_auto_catchup.sql",
        "ops.company_backlog(text)": "074_statement_reconciliation_confidence.sql",
        "ops.rebuild_soon(text[])": "076_coverage.sql",
        "gold.financial_rows(text[],date)": None,
        "gold.knowledge_facts(text)": None,
        "gold.replay_known(text,date)": None,
        "gold.known_changed_from(text)": None,
        "gold.replay_companies(text[],boolean)": None,
        "gold.rebuild_known(text[])": None,
        "gold.refresh_known(text[])": None,
        "gold.input_values(jsonb)": None,
        # 087's reads
        "gold.latest_row(text,text,text)": "078_screener_figures.sql",
        "gold.latest_equity(text)": "078_screener_figures.sql",
        "gold.quarterly_recent(text,date)": "078_screener_figures.sql",
        "gold.amount_currency_of(text)": "061_screener_currency_inline.sql",
        "gold.latest_period(text)": "035_value_readings.sql",
        "gold.latest_reading(text,text,text,text,date)": "083_gross_sales_revenue.sql",
        "gold.annual_per_share(text,integer)": "056_ifrs_currencies.sql",
        "gold.latest_row(text,text,text,date)": None,
        "gold.latest_equity(text,date)": None,
        "gold.quarterly_recent(text,date,date)": None,
        "gold.amount_currency_of(text,date)": None,
        "gold.latest_period(text,date)": None,
        "gold.latest_reading(text,text,text,text,date,date)": None,
        "gold.annual_per_share(text,integer,date)": None,
        "gold.financials_at(date)": None,
        "gold.company_financials_at(text,date,text,text[])": None,
        "gold.restatements(text,date)": None,
        "gold.company_confidence(text,text,date)": "074_statement_reconciliation_confidence.sql",
    },
    "revenue_fallbacks_080.sql": {"gold.best_facts(text[])": "077_net_income_one_line.sql"},
    "screener_figures_078.sql": {
        "gold.latest_reading(text,text,text,text,date)": "069_readings_not_computed_stale.sql",
        "gold.refresh_financials(text[])": "071_auto_catchup.sql",
    },
    "net_income_077.sql": {"gold.best_facts(text[])": "064_revenue_net_of_interest_part.sql"},
    "readings_069.sql": {
        "gold.latest_reading(text,text,text,text,date)": "061_screener_currency_inline.sql",
        "gold.not_computed(text,text)": None,
    },
    "revenue_part_064.sql": {"gold.best_facts(text[])": "039_gold_fact_selection.sql"},
    "rebuild_speed_063.sql": {
        "silver.refresh_financial_facts(text[])": "056_ifrs_currencies.sql",
        "gold.refresh_derived_financials(text[])": "056_ifrs_currencies.sql",
    },
    "currency_speed_061.sql": {
        "gold.amount_currency(text)": "060_annual_filer_currency.sql",
        "gold.latest_reading(text,text,text,text,date)": "060_annual_filer_currency.sql",
        "gold.amount_currency_of(text)": None,
    },
    "annual_currency_060.sql": {
        "gold.amount_currency(text)": "057_currency_readings.sql",
        "gold.latest_reading(text,text,text,text,date)": "057_currency_readings.sql",
    },
    "banks_058.sql": {"gold.not_applicable_metrics(text,text)": "049_kpis_cash_flow.sql"},
    "currency_readings_057.sql": {
        "gold.latest_reading(text,text,text,text,date)": "056_ifrs_currencies.sql",
        "gold.not_meaningful(text,numeric,jsonb,numeric)": "035_value_readings.sql",
        "gold.not_meaningful(text,numeric,jsonb,numeric,text)": None,
        "gold.filing_figures(text,text)": "051_filing_figures.sql",
        "ops.check_financials(text[])": "050_filers_debt_signs.sql",
        "gold.amount_currency(text)": None,
    },
    "ifrs_currencies_056.sql": {
        "silver.refresh_financial_facts(text[])": "011_bulk_financials.sql",
        "silver.refresh_filing_facts(text[])": "055_filing_xbrl_facts.sql",
        "gold.usable_facts(text[])": "055_filing_xbrl_facts.sql",
        "gold.refresh_derived_financials(text[])": "049_kpis_cash_flow.sql",
        "gold.latest_reading(text,text,text,text,date)": "035_value_readings.sql",
        "gold.figure_facts(text,text,date)": "049_kpis_cash_flow.sql",
        "gold.annual_per_share(text,integer)": "036_annual_per_share.sql",
    },
    "filing_xbrl_facts_055.sql": {"gold.usable_facts(text[])": "050_filers_debt_signs.sql"},
    "filers_debt_050.sql": {
        "gold.usable_facts(text[])": "043_interest_expense_sign.sql",
        "ops.check_financials(text[])": "041_quality_findings.sql",
    },
    "kpis_049.sql": {
        "gold.refresh_derived_financials(text[])": "048_bank_metrics.sql",
        "gold.not_applicable_metrics(text,text)": "035_value_readings.sql",
    },
    "bank_metrics_048.sql": {
        "gold.refresh_derived_financials(text[])": "040_gold_derived_rules.sql"},
    "interest_expense_043.sql": {
        "gold.usable_facts(text[])": "039_gold_fact_selection.sql",
        "gold.refresh_quarterly_financials(text[])": "039_gold_fact_selection.sql",
    },
    "gold_rules_038_041.sql": {
        "gold.refresh_quarterly_financials(text[])": "031_gold_one_quarter_series.sql",
        "gold.refresh_derived_financials(text[])": "014_gold_calendar.sql",
        "ops.check_financials(text[])": "023_data_notes.sql",
    },
    "segments_entity_230.sql": {
        "gold.refresh_segment_financials(text[])": "200_segment_year.sql"},
    "segment_year_200.sql": {
        "gold.refresh_segment_financials(text[])": "062_segment_refresh_speed.sql"},
    "segments_speed_062.sql": {
        "gold.refresh_segment_financials(text[])": "053_segment_same_basis.sql"},
    "segments_same_basis_053.sql": {
        "gold.refresh_segment_financials(text[])": "018_segments.sql"},
    "insider_numbers_208.sql": {
        "silver.xml_number(text)": "054_insider_transactions.sql",
        "silver.refresh_insider_filings(text[])": "059_fetch_outbox_insider_queue.sql",
    },
    "insider_queue_059.sql": {
        "silver.xml_date(text)": "054_insider_transactions.sql",
        "silver.refresh_insider_filings(text[])": "054_insider_transactions.sql",
    },
}


ALIASES = {"int": "integer", "int4": "integer"}


def migration_md5(migration: str, signature: str) -> str:
    """md5 of the function's source as the migration file writes it (what pg_proc.prosrc holds)."""
    name, args = signature.split("(", 1)
    want = [a for a in args.rstrip(")").split(",") if a]
    sql = (MIGRATIONS / migration).read_text()
    bodies = []
    for m in re.finditer(rf"CREATE (?:OR REPLACE )?FUNCTION {re.escape(name)}\s*\(", sql):
        params = sql[m.end():sql.index(")", m.end())]
        types = [ALIASES.get(t, t) for t in
                 (p.split()[1] for p in params.replace("\n", " ").split(",") if p.strip())]
        if types != want:
            continue
        quote = re.compile(r"\$(\w*)\$").search(sql, m.end())
        close = sql.index(quote.group(0), quote.end())
        bodies.append(sql[quote.end():close])
    assert bodies, f"{migration} defines no {signature}"
    return hashlib.md5(bodies[-1].encode()).hexdigest()


def run(cur, name: str) -> None:
    cur.execute(guards.statements((guards.BACKOUT / name).read_text()))


@pytest.fixture
def cur():
    with psycopg.connect(DSN) as conn, conn.transaction(force_rollback=True), \
            conn.cursor() as c:
        yield c


def as_owner(cur) -> str:
    owner = guards.owner(cur)
    cur.execute(f'SET ROLE "{owner}"')
    return owner


def test_every_backout_is_guarded_ordered_and_documented():
    files = sorted(p.name for p in guards.BACKOUT.glob("*.sql"))
    assert sorted(guards.CHAIN + guards.INDEPENDENT) == files
    assert set(RESTORES) == set(files)
    for name in files:
        assert (guards.BACKOUT / name).read_text().count(guards.START) == 1, name
    order = (guards.BACKOUT / "README.md").read_text().split("## Order", 1)[1]
    listed = re.findall(r"^\d+\. `([a-z0-9_]+\.sql)`", order, re.M)
    assert listed == guards.CHAIN


def test_the_chain_runs_newest_first_and_restores_the_older_bodies(cur):
    owner = as_owner(cur)
    for name in guards.CHAIN + guards.INDEPENDENT:
        run(cur, name)
        now = guards.snapshot(cur)
        for signature, migration in RESTORES[name].items():
            want = None if migration is None else migration_md5(migration, signature)
            assert now.get(signature) == want, f"{name}: {signature} is not {migration}'s"
    cur.execute(
        "SELECT p.oid::regprocedure::text FROM pg_proc p"
        " JOIN pg_namespace n ON n.oid = p.pronamespace"
        " WHERE n.nspname = ANY(%s) AND pg_get_userbyid(p.proowner) <> %s",
        (list(guards.SCHEMAS), owner))
    assert cur.fetchall() == []
    # a later migration (the migrate login) can still replace what the backouts created
    cur.execute("SELECT pg_get_functiondef(%s::regprocedure)",
                ("gold.latest_reading(text,text,text,text,date)",))
    cur.execute(cur.fetchone()[0])


def test_each_backout_refuses_out_of_order_and_changes_nothing(cur):
    as_owner(cur)
    head = guards.snapshot(cur)
    newer_first = guards.CHAIN[1:] + [n for group in guards.INDEPENDENT_CHAINS for n in group[1:]]
    for name in newer_first:
        with pytest.raises(psycopg.errors.RaiseException, match="run the newer backouts first"):
            with cur.connection.transaction():
                run(cur, name)
        assert guards.snapshot(cur) == head


def test_a_backout_refuses_to_run_twice(cur):
    as_owner(cur)
    for name in (guards.CHAIN[0], guards.INDEPENDENT[0]):
        run(cur, name)
        with pytest.raises(psycopg.errors.RaiseException, match="this one only once"):
            with cur.connection.transaction():
                run(cur, name)


def test_backouts_refuse_a_login_that_does_not_own_the_functions(cur):
    owner = guards.owner(cur)
    cur.execute("SELECT current_user")
    if cur.fetchone()[0] == owner:
        pytest.skip("connected as the functions' owner")
    head = guards.snapshot(cur)
    for name in guards.CHAIN + guards.INDEPENDENT:
        with pytest.raises(psycopg.errors.RaiseException, match="the migrate login"):
            with cur.connection.transaction():
                run(cur, name)
    assert guards.snapshot(cur) == head
