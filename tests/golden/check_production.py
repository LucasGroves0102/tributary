"""The reference set and the 10-K figures against a live database: production, read-only.

The golden tests (test_reference_set.py, services/facts-fetcher/tests/test_golden_10k.py) run on
fixtures frozen when their rows were read, so they keep passing while production drifts: on
2026-12-03 eight rows disagreed with hermes (155 redefined debt due within a year; CrowdStrike's
restated quarters; StoneX's splits) and CI was green. This reads production's gold for every row
the tests check with SQL (`annual` and `differs` rows: flows as the TTM ending at the year end,
balances at it, each set with its own test's lookup and tolerance) and lists every disagreement.
EPS rows are left out: the API's per-share reads run under RLS as a user.

    python tests/golden/check_production.py                  # DATABASE_URL, read-only
    python tests/golden/check_production.py --psql "ssh tributary psql -d tributary -XAt"

Exit 1 when a row disagrees. Run it after a gold rule change lands on hermes and monthly with the
coverage sample (`make reference-production`); fix the pipeline, or correct a row that misreads
its filing, never to make it pass.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shlex
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).parent
REFERENCE = HERE / "reference_set.csv"
TEN_K = HERE / "10k_figures.csv"
FLOWS = {"revenue", "net_income", "operating_cash_flow", "capex"}  # test_reference_set.FLOWS


def rows() -> list[dict]:
    """Every row a production read can check: {set, ticker, metric, period_end, value, check,
    printed_unit, line_label, accession_no, cik or company_id}."""
    out = []
    for r in csv.DictReader(REFERENCE.open(newline="")):
        if r["check"] in ("annual", "differs") and not r["metric"].startswith("eps"):
            out.append({**r, "set": "reference"})
    for r in csv.DictReader(TEN_K.open(newline="")):
        if r["check"] == "annual":
            out.append({**r, "set": "10k"})
    return out


def key(r: dict) -> str:
    return f"{r['set']}|{r['ticker']}|{r['metric']}|{r['period_end']}"


def tolerance(r: dict) -> Decimal:
    """Each test's own: the reference set's (a flow is a TTM of four rounded quarters: two printed
    units; a balance one) and the 10-K figures' (half a printed unit)."""
    unit = Decimal(r["printed_unit"])
    if r["set"] == "10k":
        return unit / 2
    return 2 * unit if r["metric"] in FLOWS else unit


def sql(checked: list[dict]) -> str:
    """One read-only statement: a JSON object of each row's key and gold's value (null: none)."""
    def lit(s: str) -> str:
        return "'" + s.replace("'", "''") + "'"

    values = ",\n".join(
        f"({lit(key(r))}, {lit(r['set'])}, "
        + (f"{lit(r['company_id'])}" if r["set"] == "reference"
           else f"(SELECT company_id FROM silver.company_ciks WHERE cik = {lit(r['cik'])})")
        + f", {lit(r['metric'])}, {lit(r['period_end'])}::date)" for r in checked)
    return f"""SELECT json_object_agg(v.k, CASE
  -- test_reference_set.gold_value: a flow's TTM or a balance within 3 days of the year end
  WHEN v.s = 'reference' AND v.metric IN ({", ".join(lit(m) for m in sorted(FLOWS))}) THEN (
    SELECT d.value FROM gold.derived_financials d WHERE d.company_id = v.company_id
       AND d.span = 'ttm' AND d.metric = v.metric
       AND d.period_end BETWEEN v.period_end - 3 AND v.period_end + 3
     ORDER BY abs(d.period_end - v.period_end) LIMIT 1)
  WHEN v.s = 'reference' THEN (
    SELECT q.value FROM gold.quarterly_financials q WHERE q.company_id = v.company_id
       AND q.metric = v.metric AND q.period_end BETWEEN v.period_end - 3 AND v.period_end + 3
     ORDER BY abs(q.period_end - v.period_end) LIMIT 1)
  -- test_golden_10k.gold_value: by the metric's kind, on the year end itself
  WHEN m.kind = 'instant' THEN (
    SELECT q.value FROM gold.quarterly_financials q WHERE q.company_id = v.company_id
       AND q.metric = v.metric AND q.period_end = v.period_end)
  ELSE (
    SELECT d.value FROM gold.derived_financials d WHERE d.company_id = v.company_id
       AND d.span = 'ttm' AND d.metric = v.metric AND d.period_end = v.period_end) END)
FROM (VALUES {values}) v(k, s, company_id, metric, period_end)
JOIN silver.metrics m USING (metric);"""


def disagreements(checked: list[dict], gold: dict[str, object]) -> list[dict]:
    """The rows production contradicts: an `annual` row gold doesn't equal within its test's
    tolerance, or a `differs` row it now matches (make it `annual`)."""
    out = []
    for r in checked:
        v = gold.get(key(r))
        value = None if v is None else Decimal(str(v))
        printed = Decimal(r["value"])
        near = value is not None and abs(value - printed) <= tolerance(r)
        if near != (r["check"] != "differs"):
            out.append({**r, "gold": value})
    return out


def read(statement: str, psql: str | None) -> dict[str, object]:
    if psql:
        prefix = "SET default_transaction_read_only = on; SET statement_timeout = '120s';\n"
        done = subprocess.run(shlex.split(psql) + ["-v", "ON_ERROR_STOP=1", "-q"],
                              input=prefix + statement, capture_output=True, text=True,
                              check=True)
        return json.loads(done.stdout.strip().splitlines()[-1])
    import psycopg

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.read_only = True
        conn.execute("SET statement_timeout = '120s'")
        return conn.execute(statement).fetchone()[0]  # type: ignore[index]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--psql", help="a psql command taking SQL on stdin, e.g. over ssh")
    p.add_argument("--save", type=Path, help="write production's answer here (a test fixture)")
    args = p.parse_args(argv)
    checked = rows()
    gold = read(sql(checked), args.psql)
    if args.save:
        args.save.write_text(json.dumps(gold, indent=0, sort_keys=True) + "\n")
    bad = disagreements(checked, gold)
    for r in bad:
        print(f"{r['set']:9} {r['ticker']:6} {r['metric']:24} {r['period_end']} {r['check']:7}"
              f" printed {r['value']} gold {r['gold']}  ({r['line_label']}, {r['accession_no']})")
    print(f"{len(bad)} of {len(checked)} rows disagree with production")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
