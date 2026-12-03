"""check_production.py on production's own answer (fixtures/production/2026-12-03.json: gold for
every row it checks, read from hermes 2026-12-03 with its own SQL). No database needed."""

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).parent


def _load(name: str):
    """A sibling module (pytest runs in importlib mode: tests/golden isn't on the path)."""
    spec = importlib.util.spec_from_file_location(f"golden_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


cp = _load("check_production")
test_reference_set = _load("test_reference_set")
PRODUCTION = json.loads((HERE / "fixtures" / "production" / "2026-12-03.json").read_text())

# the rows as they stood on origin/main before 2026-12-03: what production contradicted
STALE = {
    ("KO", "long_term_debt_current"): ("1822000000", "annual"),
    ("ABBV", "long_term_debt_current"): ("6056000000", "annual"),
    ("PM", "long_term_debt_current"): ("3533000000", "annual"),
    ("NEE", "long_term_debt_current"): ("3500000000", "annual"),
    ("DUK", "long_term_debt_current"): ("7104000000", "annual"),
    ("ENB", "long_term_debt_current"): ("5031000000", "annual"),
    ("CRWD", "net_income"): ("-162502000", "differs"),
    ("HD", "long_term_debt_current"): ("4967000000", "annual"),
}


def test_every_checked_row_has_production_s_answer():
    checked = cp.rows()
    assert len(checked) == 798
    assert {cp.key(r) for r in checked} == set(PRODUCTION)
    statement = cp.sql(checked)
    assert all(cp.key(r) in statement for r in checked)


# rows whose gold changes with a rule production hasn't rebuilt with yet: 198 reads American
# Tower's common holders' share (2,529.5M), production its consolidated profit (2,628.5M) until
# the owner's rebuild
BEFORE_REBUILD = {("AMT", "net_income")}


def test_today_s_rows_agree_with_production():
    bad = cp.disagreements(cp.rows(), PRODUCTION)
    assert {(r["ticker"], r["metric"]) for r in bad} == BEFORE_REBUILD


def test_it_fires_on_the_rows_production_contradicted():
    """Replays 2026-12-03: CI was green on the frozen fixtures while these eight rows disagreed
    with hermes (155's debt due within a year, CrowdStrike's restated quarters)."""
    stale = []
    for r in cp.rows():
        if (r["ticker"], r["metric"]) in STALE:
            r = {**r}
            r["value"], r["check"] = STALE[(r["ticker"], r["metric"])]
        stale.append(r)
    bad = cp.disagreements(stale, PRODUCTION)
    assert {(r["ticker"], r["metric"]) for r in bad} == set(STALE) | BEFORE_REBUILD


def test_a_differs_row_that_production_now_matches_fires():
    ko = next(r for r in cp.rows()
              if r["ticker"] == "KO" and r["metric"] == "long_term_debt_current")
    assert ko["check"] == "differs"
    fixed = {**PRODUCTION, cp.key(ko): int(ko["value"])}  # gold reads the printed line one day
    assert [r["ticker"] for r in cp.disagreements([ko], fixed)] == ["KO"]


def test_the_tolerances_are_the_tests_own():
    for r in cp.rows():
        if r["set"] == "reference":
            assert cp.tolerance(r) == test_reference_set.tolerance(r), r
        else:  # services/facts-fetcher/tests/test_golden_10k.py: half a printed unit
            assert cp.tolerance(r) * 2 == int(r["printed_unit"]), r
