/** Statement callouts in words (F5, #106, #112). The API decides which quarters are called out
 * (query_api/notes.py `callouts`: 041's outlier and sign_flip tests, the newest quarter against the two
 * before it, `seasonal` by the data notes' rule); this file only words them, never re-derives one.
 *
 * Wording is neutral: a callout says what a figure is next to and where to read why, never that it is
 * wrong. Figures read with the statement's own sign (an outflow line shows them negative). A row whose
 * sign changes in SWING or more of the shown quarters is said once, for the row (JPMorgan's operating
 * cash flow), instead of once per quarter. Each figure reads as the row's cells do: in the table's
 * currency, per share to the cent, a share count as shares (Alnylam's EPS was "$16 ... $2 and $1"). */

import { paren } from "../format";
import type { Callout } from "../types";
import { fmt, type Fmt, type MetricTable, type TableCell } from "./data";

/** sign changes in this many shown quarters of one row read as a row that swings */
export const SWING = 3;

export interface CalloutLine {
  key: string;
  metric: string;
  text: string;
  /** the cells it is about, newest last: each value opens its filing */
  cells: { label: string; cell: TableCell }[];
}

// a factor under 1 is 191's scale dip: a thousandth (or a millionth) of the smaller quarter beside it
const times = (f: number | null) =>
  f === null ? "" : f < 1 ? `about ${f < 0.00001 ? "a millionth" : "a thousandth"} of` : `${f >= 10 ? Math.round(f) : f.toFixed(1)} times`;

/** One callout as a sentence, for the cell's hover and the list under the table. `sign` is the row's
 * display sign (-1 on an outflow line); `kind` and `currency` the row's and the table's, as its cells. */
export function calloutText(c: Callout, label: string, period: string, sign = 1, shown = false,
  kind: Fmt = "usd", currency = "USD"): string {
  // `shown`: the list under the table writes a negative as the table does, in parentheses (Riley, test 10,
  // finding 81); a hover keeps the signed figure
  const v = (x: number) => (shown ? paren : (t: string) => t)(fmt(kind, sign * x, currency));
  const [a, b] = c.beside.map((x) => v(x.value));
  const against = c.edge ? "the two quarters before it" : "the quarters either side";
  if (c.kind === "outlier") {
    return `${label}, ${period}: ${v(c.value)}, ${times(c.factor)} ${against}, ${a} and ${b}.` +
      (c.seasonal ? " The same quarter peaks in other years too: it's the company's pattern." : " The filing says why.");
  }
  return `${label}, ${period}: ${v(c.value)}, the other sign from ${against}, ${a} and ${b}. The filing says why.`;
}

/** The callouts of a table's shown cells, one line each, or one for a row that swings. */
export function calloutLines(table: MetricTable): CalloutLine[] {
  const out: CalloutLine[] = [];
  const currency = table.currency ?? "USD";
  for (const row of table.rows) {
    const sign = row.opts?.outflow ? -1 : 1;
    const kind = row.kind ?? "usd";
    const marked = row.cells.flatMap((cell, i) => (cell?.callout ? [{ cell, i }] : []));
    const flips = marked.filter((m) => m.cell.callout!.kind === "sign");
    const swings = flips.length >= SWING;
    if (swings) {
      const shown = row.cells.flatMap((c) => (c && Number.isFinite(Number(c.raw)) && c.raw !== "" ? [Number(c.raw)] : []));
      const lo = Math.min(...shown);
      const hi = Math.max(...shown);
      out.push({
        key: `${row.metric}|swings`,
        metric: row.metric,
        text: `${row.label} changes sign in ${flips.length} of these ${row.cells.filter(Boolean).length} quarters, ` +
          `from ${paren(fmt(kind, lo, currency))} to ${paren(fmt(kind, hi, currency))}: read any one quarter with the ones beside it.`,
        cells: flips.map(({ cell, i }) => ({ label: table.columns[i]!.label, cell })),
      });
    }
    for (const { cell, i } of marked) {
      if (swings && cell.callout!.kind === "sign") continue;
      out.push({
        key: `${row.metric}|${table.columns[i]!.periodEnd}`,
        metric: row.metric,
        text: calloutText(cell.callout!, row.label, table.columns[i]!.label, sign, true, kind, currency),
        cells: [{ label: table.columns[i]!.label, cell }],
      });
    }
  }
  return out;
}
