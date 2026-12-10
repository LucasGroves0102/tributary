/** Data notes in plain language: what each quality finding (ops checks), derived-quarters note,
 * "companyfacts behind EDGAR" note and fiscal year change (223) means for someone reading the
 * numbers. The Query API
 * sends kinds, dates, filings and relative sizes; values only where a note needs them, read for
 * this reader (a tag disagreement's two figures, migration 075). The words live here. */

import { metricLabel } from "../chart/metrics";
import { asFiled, day } from "../format";
import type { DataNote, NoteFiling, NoteRank } from "../types";

export interface Explained {
  /** short heading, e.g. "Revenue restated" */
  title: string;
  /** one or two sentences: what happened and what it means for the figures shown */
  text: string;
  /** figures the filing states, each shown with a seal to it (a tag disagreement's two, 075) */
  figures?: { text: string; tag: string }[];
}

/** A tag disagreement's figures as the API read them for this reader (075), gold's tag first. */
function stated(d: Record<string, unknown>): { tag: string; text: string }[] | null {
  if (!Array.isArray(d.figures) || d.figures.length !== 2) return null;
  const out = d.figures.map((f) => {
    const x = f as Record<string, unknown>;
    const value = Number(x.value);
    return typeof x.tag === "string" && typeof x.unit === "string" && Number.isFinite(value)
      ? { tag: x.tag, text: asFiled(value, x.unit) }
      : null;
  });
  return out.every((x) => x !== null) ? (out as { tag: string; text: string }[]) : null;
}

/** Groups on the Data notes tab, in order, with the kinds each holds. */
export const NOTE_GROUPS: { key: string; label: string; kinds: (k: string) => boolean }[] = [
  { key: "freshness", label: "Freshness", kinds: (k) => k === "companyfacts_behind" },
  { key: "splits", label: "Stock splits", kinds: (k) => k === "stock_split" },
  { key: "fiscal_year", label: "Fiscal year changes", kinds: (k) => k === "fiscal_year_changed" },
  { key: "measuring_unit", label: "Inflation accounting", kinds: (k) => k === "measuring_unit" },
  { key: "restated", label: "Restated figures", kinds: (k) => k === "restatement" || k === "annual_sum" },
  { key: "periods", label: "Gaps and overlapping periods", kinds: (k) => ["series_gap", "overlapping_quarters", "calendar_collision", "net_debt_gap"].includes(k) },
  { key: "values", label: "Values to double-check", kinds: (k) => ["impossible_value", "tag_disagreement", "statement_mismatch", "printed_mismatch", "release_quarter", "sign_flip", "outlier", "mistagged_fact", "segment_negative_quarter", "segment_over_revenue", "segment_high_quarter"].includes(k) || k.startsWith("segment_sum_") },
  { key: "derived", label: "Derived quarters", kinds: (k) => k === "derived_quarters" },
];

const SEVERITY_LABEL = { error: "check", warning: "note", info: "info" } as const;

export function severityLabel(s: DataNote["severity"]): string {
  return SEVERITY_LABEL[s] ?? s;
}

const str = (v: unknown): string | null => (typeof v === "string" && v ? v : null);
/** A ratio in words: "1,000", "5.6", "1,076". */
const times = (r: number): string => r.toLocaleString("en-US", { maximumFractionDigits: r < 10 ? 1 : 0 });
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const date = (v: unknown): string => (str(v) ? day(str(v)!, true) : "an unknown date");
const signedPct = (r: number): string => `${r >= 0 ? "+" : "−"}${Math.abs(r * 100).toLocaleString("en-US", { maximumFractionDigits: Math.abs(r) < 0.1 ? 1 : 0, minimumFractionDigits: Math.abs(r) < 0.1 ? 1 : 0 })}%`;
/** A restatement this many times the original (1,000%) isn't a correction of the same figure. */
const BIG_CHANGE = 10;

/** "the 10-Q filed Feb 25, 2026", from the note's filing with that role. */
function filingPhrase(n: DataNote, role: NoteFiling["role"], fallbackDate?: unknown): string {
  const f = n.filings.find((x) => x.role === role);
  const form = f?.form ?? "filing";
  const filed = f?.filed ?? str(fallbackDate);
  return `the ${form}${filed ? ` filed ${day(filed, true)}` : ""}`;
}

const AXES: Record<string, string> = {
  business_segment: "business segments",
  geography: "geographic areas",
  product_service: "products and services",
};

/** A year end as the API sends it ("0628") in words: "Jun 28"; null when it isn't one. */
function monthDay(v: unknown): string | null {
  const s = str(v);
  return s && /^(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$/.test(s) ? day(`2000-${s.slice(0, 2)}-${s.slice(2)}`) : null;
}

/** A currency of gold.measuring_units (243) in words; the code itself for any other. */
const MEASURING_CURRENCY: Record<string, string> = { ARS: "Argentine pesos", TRY: "Turkish lira" };
function currencyWords(v: unknown): string {
  const code = str(v);
  return code ? MEASURING_CURRENCY[code] ?? code : "its currency";
}
/** IAS 29 in a reader's words, once per note (243). */
const IAS29 = "IAS 29, hyperinflation accounting";

/** The SEC's XBRL data usually follows a filing within this many days; past it the note says so
 * rather than promising the usual. */
const USUAL_LAG_DAYS = 3;

/** How much a note matters (the API's rank, M2); an older API sends none: a plain note. */
export function rankOf(n: DataNote): NoteRank {
  return n.rank === "attention" || n.rank === "minor" ? n.rank : "note";
}

const RANK_ORDER: Record<NoteRank, number> = { attention: 0, note: 1, minor: 2 };

/** When a stock split took effect, as far as the filings show (the API's `effective_after` and
 * `first_restated_period_end`): "between Apr 28, 2024 and Jul 28, 2024", or "by Jul 28, 2024";
 * null for an older API, which sent neither. Never a restating filing's date (analyst test 4). */
export function splitWhen(n: Pick<DataNote, "kind" | "detail">): string | null {
  if (n.kind !== "stock_split") return null;
  const after = str(n.detail.effective_after);
  const by = str(n.detail.first_restated_period_end);
  if (after && by) return `between ${date(after)} and ${date(by)}`;
  return by ? `by ${date(by)}` : null;
}

/** The date beside a note's title: a split's "took effect between ..." (splitWhen), else the
 * note's own date. A split from an older API (no effective dates) shows none: its date was the
 * last restating filing's, which reads as the split's. */
export function noteWhen(n: Pick<DataNote, "kind" | "detail" | "date">): string | null {
  if (n.kind === "stock_split") {
    const when = splitWhen(n);
    return when ? `took effect ${when}` : null;
  }
  return n.date ? day(n.date, true) : null;
}

/** A note in words, and, for a series the API grouped (`repeats`), where else it was found. */
export function explain(n: DataNote, now = Date.now()): Explained {
  const e = explainOne(n, now);
  const repeats = num(n.detail.repeats);
  if (repeats === null || repeats < 2) return e;
  const span = str(n.detail.first_period_end) && str(n.detail.last_period_end)
    ? `, from ${date(n.detail.first_period_end)} to ${date(n.detail.last_period_end)}`
    : "";
  return {
    title: `${e.title} (${repeats} periods)`,
    text: `${e.text} The same check found this in ${repeats} periods${span}; this is the newest.`,
  };
}

/** One finding in words. Every number keeps its unit (%, days, ×) and period. */
function explainOne(n: DataNote, now: number): Explained {
  const d = n.detail;
  const m = n.metric ? metricLabel(n.metric) : "A figure";
  const pe = n.period_end ? `the period ending ${day(n.period_end, true)}` : "one period";
  switch (n.kind) {
    case "companyfacts_behind": {
      const count = num(d.missing_filings) ?? n.filings.length;
      const newest = n.filings[0];
      // the filings come newest first, so the last is the one that has waited longest
      const oldestFiled = n.filings.at(-1)?.filed ?? str(d.missing_filed);
      const waited = oldestFiled ? Math.floor((now - Date.parse(oldestFiled.slice(0, 10))) / 86_400_000) : 0;
      const which = count === 1
        ? `a ${newest?.form ?? "10-Q/10-K"} filed ${date(d.missing_filed)}`
        : `${count} 10-K/10-Q filings, the newest filed ${date(d.missing_filed)} and the oldest ${date(oldestFiled)},`;
      return {
        title: count === 1 ? "A newer filing isn't in the figures yet" : "Newer filings aren't in the figures yet",
        text:
          `EDGAR has ${which} that the SEC's XBRL data (companyfacts) doesn't include yet, so the financials here end with the filing of ${date(d.facts_latest_filed)}. ` +
          (waited > USUAL_LAG_DAYS
            ? `${count === 1 ? "It has" : "The oldest has"} been waiting ${waited} days, longer than the usual day or two. The figures update only when the SEC publishes that data; until then, read the filing itself.`
            : "They update once the SEC publishes that data, usually within a day or two."),
      };
    }
    case "fiscal_year_changed": {
      // 223: the labels follow today's year end; the years before the change were reported on another
      const oldEnd = monthDay(d.old_end) ?? "another date";
      const newEnd = monthDay(d.new_end) ?? "another date";
      const oldForm = str(d.old_form) ?? "annual report";
      const newForm = str(d.new_form) ?? "annual report";
      const trForm = str(d.transition_form);
      const trEnd = str(d.transition_period_end);
      // the first report on the new end can be the transition report itself (L3Harris' 10-KT)
      const firstIsTransition = trForm !== null && trForm === newForm && trEnd !== null && trEnd === str(d.new_period_end);
      // one report on the old end (often the first annual report on file): its year, not its years
      const before = (num(d.old_reports) ?? 2) > 1
        ? `Its fiscal years ended around ${oldEnd} until the ${oldForm} for the year ended ${date(d.old_period_end)}`
        : `Its year end was around ${oldEnd} in the ${oldForm} for the year ended ${date(d.old_period_end)}`;
      // "from", never "since": a later change can move it again (its own note)
      const change = firstIsTransition
        ? `; its transition report, the ${trForm} for the period ended ${date(trEnd)}, moved the year end to around ${newEnd}. `
        : `, and around ${newEnd} from the ${newForm} for the year ended ${date(d.new_period_end)}. ` +
          (trForm && trEnd ? `The transition report, the ${trForm} for the period ended ${date(trEnd)}, covers the months between. ` : "");
      // the API's example: the last fiscal Q4 the labels make in the old years (none when no quarter lands on one)
      const year = num(d.example_fiscal_year);
      const labels = "Fiscal years and quarters here are labelled by its current year end, so before the change they aren't the years and quarters it reported";
      const what = year !== null && str(d.example_period_end)
        ? `${labels}: "FY${year}" here is the four quarters to ${date(d.example_period_end)}, while its fiscal years then ended around ${oldEnd}. `
        : (num(d.quarters_before) ?? 0) > 0
          ? `${labels}. None of its quarters before the change ends where a fiscal Q4 does today, so those years have no annual column here. `
          : `${labels}. `;
      return {
        title: "Fiscal year end changed",
        text:
          before + change + what +
          "Compare those figures with its filings by period end, not by fiscal label.",
      };
    }
    case "measuring_unit": {
      // 243: a company reporting in a hyperinflationary economy's currency since IAS 29 applies
      // there (gold.measuring_units); the API's first and last period ends since then
      const money = currencyWords(d.currency);
      return {
        title: "Inflation-adjusted figures",
        text:
          `It reports in ${money}, and from ${date(d.applies_from)} ${IAS29} applies to them: each annual or interim report states its figures, earlier periods' included, ` +
          `in the purchasing power of ${money} at its own period end. So two filings' figures for the same period differ, and figures from two filings aren't in one unit. ` +
          "Each figure here is as its filing states it, and nothing is made from two filings' figures: a fourth quarter as the year less nine months, a twelve-month total, " +
          `a growth rate or a ratio across them is left out. This applies to its figures from ${date(d.first_period_end)} to ${date(d.last_period_end)}; compare figures from the same filing.`,
      };
    }
    case "stock_split": {
      const split = str(d.split) ?? "A split";
      const periods = num(d.periods) ?? 0;
      const firstForm = str(d.first_restated_form) ?? "filing";
      const by = str(d.first_restated_period_end);
      const firstFiled = str(d.first_restated_filed);
      // when it took effect, as far as the filings show (the API's first filing on the new basis);
      // the restating filings are listed under the note, never given as the split's date
      const took = by
        ? `It took effect ${splitWhen(n)}, as far as the filings show: the ${firstForm} for the period ended ${date(by)}${firstFiled ? `, filed ${date(firstFiled)},` : ""} is the first on the new share basis. `
        : firstFiled
          ? `It was first reported in the ${firstForm} filed ${date(firstFiled)}. `
          : "";
      return {
        title: `${split} ${d.reverse ? "reverse " : ""}stock split`,
        text:
          took +
          `Later filings restated share counts and per-share figures for ${periods} ${periods === 1 ? "period" : "periods"} from ${date(d.first_period_end)} to ${date(d.last_period_end)} ` +
          "by the split's ratio, share counts and EPS moving opposite ways in the same filing (the restating filings are listed below). That isn't a correction. Periods no filing restated stay on the old share count, so read per-share figures across the split with care.",
      };
    }
    case "restatement": {
      const change = num(d.change);
      const unit = d.unit_change === true;
      const maybeSplit = str(d.may_be_split);
      const big = change !== null && Math.abs(change) >= BIG_CHANGE;
      // 243: the restating filing states the currency's purchasing power at a later date (IAS 29)
      const measuring = str(d.measuring_unit);
      if (measuring && !unit) {
        return {
          title: `${m} restated for inflation`,
          text:
            `${m} for ${pe} was first reported in ${filingPhrase(n, "original", d.original_filed)} and ` +
            `changed${change !== null ? ` by ${signedPct(change)}` : ""} in ${filingPhrase(n, "restated", d.restated_filed)}, which states ${currencyWords(measuring)} ` +
            `in their purchasing power at its own period end (${IAS29}). That's the currency's inflation between the two filings' period ends, not a correction. ` +
            "Tributary shows the latest figure; compare it with figures from the same filing.",
        };
      }
      // 251 (1): a factor of 1,000 (or 1,000,000) that leaves the figure that far from the company's
      // other quarters: a scale slip on one side
      if (str(d.rule) === "scale" && !unit) {
        const x = num(d.vs_median);
        const far = x !== null && (x > 100000 || x < 0.00001) ? "a million times" : "a thousand times";
        return {
          title: `${m}: restated to another scale`,
          text:
            `${m} for ${pe} was first reported in ${filingPhrase(n, "original", d.original_filed)} and ` +
            `changed by a factor of ${far.replace(" times", "")} in ${filingPhrase(n, "restated", d.restated_filed)}, which is shown. ` +
            `It sits about ${far} ${x !== null && x < 1 ? "smaller than" : "larger than"} the company's other quarters, so one side is a scale slip in the filings' XBRL ` +
            "(thousands tagged as units, or the reverse), and figures computed from it (TTM, growth, margins) are off too. Check the filings before using it.",
        };
      }
      // 251 (7): restated to the other sign at its size, which the quarter's own figures deny
      if (str(d.rule) === "sign" && !unit) {
        const witness = n.metric === "gross_profit" ? "revenue less cost of revenue" : "pretax (or net) income";
        return {
          title: `${m}: restated to the other sign`,
          text:
            `${m} for ${pe} was first reported in ${filingPhrase(n, "original", d.original_filed)}; ` +
            `${filingPhrase(n, "restated", d.restated_filed)}, which is shown, gives it at the same size with the other sign, and the quarter's own ${witness} has the first sign. ` +
            "That's most likely a sign slip in the later filing's XBRL (an expense total tagged as operating income, say), not a correction. Check the filings before using it.",
        };
      }
      return {
        title: unit ? `${m}: unit changed between filings` : `${m} restated`,
        text:
          `${m} for ${pe} was first reported in ${filingPhrase(n, "original", d.original_filed)} and ` +
          `changed${change !== null ? ` by ${signedPct(change)}` : ""} in ${filingPhrase(n, "restated", d.restated_filed)}. ` +
          (unit
            ? "That's the size of a unit change (thousands against ones) in the filing's XBRL, not a change in the figure."
            : maybeSplit
              ? `That's exactly what a ${maybeSplit} stock split does, so it may be a split; nothing else here confirms it, so check the filing.`
              : big
                ? "A change this large usually means the two filings describe different things (a shell company before a merger, say) or a scale slip in one, rather than a correction. Tributary shows the latest figure."
                : "Tributary shows the latest figure; growth rates against the original would differ."),
      };
    }
    case "annual_sum": {
      const dev = num(d.deviation);
      // 072: the check says when a restatement explains it (the year's figure, or one of its quarters)
      const restated = str(d.restated);
      return {
        title: restated ? `${m}: quarters differ from a restated year` : `${m}: quarters don't add up to the year`,
        text:
          `The four quarters of ${m.toLowerCase()} in the fiscal year ending ${n.period_end ? day(n.period_end, true) : "?"} sum to ` +
          `${dev !== null ? `${Math.abs(dev * 100).toFixed(1)}% ${dev > 0 ? "more" : "less"} than` : "something other than"} the annual figure in the 10-K` +
          (restated === "year"
            ? ". A later filing changed that year's figure and not every quarter with it, so the restatement is the difference, not an error. TTM uses the quarters."
            : restated === "quarter"
              ? ". One of the year's quarters was restated after it was first reported, which accounts for the difference. TTM uses the quarters."
              : ", usually because a quarter was later restated or reclassified. TTM uses the quarters."),
      };
    }
    case "series_gap": {
      if (str(d.reason) === "measuring_unit") {
        // 243: a quarter that would be made from two filings' figures in two measuring units
        const others = n.filings.filter((f) => f.role === "quarter").length;
        const from = others > 1 ? `${others} earlier filings` : filingPhrase(n, "quarter");
        return {
          title: `${m}: quarter left out`,
          text:
            `The quarter from ${date(d.missing_from)} to ${date(d.missing_to)} would be made from figures in ${filingPhrase(n, "source")} and ${from}, ` +
            `which state ${currencyWords(d.currency)} at different dates' purchasing power (${IAS29}), so their difference isn't the quarter. ` +
            "It's left out rather than mixed; each filing's own figures are shown as stated.",
        };
      }
      if (str(d.reason) === "release_basis") {
        // 239: Equinox Gold's Q4 2025 revenue, its 40-F's year less a release's nine months that
        // held operations sold since; its Q4 release prints the year and the quarter. 244: SQM's
        // Q4 2023 net income, its release's year and quarter leave the same nine months, but its
        // 20-F's year took a tax charge after the release (year_change, no ratio)
        const ratio = num(d.ratio);
        const changed = num(d.year_change) !== null;
        const basis = str(d.basis_metric);
        return {
          title: `${m}: fourth quarter left out`,
          text:
            `The quarter from ${date(d.missing_from)} to ${date(d.missing_to)} would be the year in ${filingPhrase(n, "annual")} less nine months from an earlier results release, ` +
            `but ${filingPhrase(n, "source")} prints the year and the quarter` +
            (basis ? ` of ${metricLabel(basis).toLowerCase()}` : "") +
            (changed
              ? ", on the nine months' basis, and its year isn't the annual report's: the year changed after the release (a restatement, or an adjustment made after it), so the difference isn't the quarter. "
              : (ratio ? `, which leave nine months ${Math.round(ratio * 100)}% of the earlier release's` : "") +
                ": the year is on another basis (a restatement, or operations sold since), so the difference isn't the quarter. ") +
            (basis ? `This quarter's nine months come from the same release. ` : "") +
            "It's left out rather than guessed; the year is shown as stated.",
        };
      }
      if (str(d.reason) === "release_net_income") {
        // 240: Methanex's releases give net income attributable to its shareholders, its 40-Fs'
        // years (ProfitLoss) include non-controlling interests; Grab's and Magna's releases a
        // total beside their owners' years
        const owners = str(d.line) === "owners";
        const share = num(d.share);
        const releaseLine = owners ? "attributable to the company's owners" : "in total, non-controlling interests included";
        const yearLine = owners ? "in total, non-controlling interests included" : "the owners' share";
        const part = str(d.evidence) === "equity" ? "equity" : "net income";
        // the share is the two figures' gap over the larger: above 1 they differ in sign
        const interests =
          "the company's non-controlling interests are material" +
          (share === null
            ? ""
            : share > 1
              ? ` (that year its ${part} in total and the owners' share differ in sign)`
              : ` (their part of ${part} that year: ${Math.round(share * 100)}%)`);
        const SPAN: Record<number, string> = { 3: "the quarter", 6: "the six months", 9: "the nine months", 12: "the year" };
        const source = filingPhrase(n, "source");
        if (d.derived === true) {
          const of = num(d.of_months);
          const less = num(d.less_months);
          return {
            title: `${m}: ${of === 12 ? "fourth quarter" : "quarter"} left out`,
            text:
              `The quarter from ${date(d.missing_from)} to ${date(d.missing_to)} would be ${(of !== null && SPAN[of]) || "a longer period"} in ${filingPhrase(n, "annual")} ` +
              `(${str(d.tag) ?? "its tag"}) less ${of === 12 && less === 3 ? "its three quarters, one of them the quarter" : (less !== null && SPAN[less]) || "a period"} ` +
              `from ${source}, which gives net income ${releaseLine}, ` +
              `and ${interests}. The two aren't on one basis, so the quarter is left out rather than mixed; ` +
              (of === 12 ? "the year is shown as stated." : "the longer period is shown as filed."),
          };
        }
        const months = Array.isArray(d.months) ? d.months.filter((x): x is number => typeof x === "number") : [];
        const spans = months.map((x) => SPAN[x]).filter(Boolean);
        return {
          title: `${m}: results release left out`,
          text:
            `${source.replace(/^the/, "The")} gives net income for ${spans.length ? spans.join(" and ") : "the period"} to ${date(d.missing_to)} ${releaseLine}, but ` +
            `the annual reports' net income Tributary reads (${str(d.tag) ?? "their tag"}, in ${filingPhrase(n, "annual")}) is ${yearLine}, ` +
            `and ${interests}. The two bases don't mix, so the release's figures are left out rather than converted.`,
        };
      }
      if (str(d.reason) === "sign_slip") {
        // 245: a 10-K of 2018 gives 2017's net loss of 1,755,000 beside EPS of +0.04, its 10-K of
        // 2019 the year as a profit beside EPS of -0.04: each filing's own EPS says the other sign.
        // Bionano's 10-K of 2019 gives 2017's quarters positive, Q3 against its 10-Q's loss and Q1
        // and Q2 with no other filing giving them (twinned false)
        const figures = num(d.figures);
        const same = !d.missing_from || str(d.missing_from) === str(d.missing_to);
        const period = same ? date(d.missing_to) : `${date(d.missing_from)} to ${date(d.missing_to)}`;
        if (d.twinned === false) {
          return {
            title: `${m}: left out, its sign in doubt`,
            text:
              `The filings that give ${m.toLowerCase()} for ${period} (the latest: ${filingPhrase(n, "source")}) give other periods of it ` +
              "with the sign slipped (against the same figure in other filings), and nothing in them confirms this period's sign " +
              "(its earnings per share or the statement's arithmetic is missing or says the other sign), so the period is left out rather than trusted.",
          };
        }
        return {
          title: `${m}: left out, its sign in doubt`,
          text:
            `The filings give ${m.toLowerCase()} for ${period} ` +
            `at one size with both signs (${figures && figures > 1 ? `${figures} figures, ` : ""}the latest in ${filingPhrase(n, "source")}), ` +
            "and no figure's own filing confirms its sign (net income beside its earnings per share, a figure beside the arithmetic of its own statement). " +
            "One of them slipped and nothing tells which, so the period is left out rather than guessed.",
        };
      }
      if (str(d.reason) === "recast_nine_months") {
        // 264: Honeywell's Q4 2025 cost of sales. Its 2025 10-K re-presented 2024 for the Solstice
        // spin-off; a 2026 10-Q recast 2025's nine months again for the Aerospace separation, so
        // neither its nine months nor the 2025 10-Q's are on the 10-K's basis. 265: Aedis
        // Energy's Q4 2022 investing. Its 10-K of 2024 gives 2022 as the operating company that
        // combined with its SPAC; the nine months, in a 10-Q of 2023, are the SPAC's own. The
        // detail doesn't say which rule, so the wording goes by the two filings' days (hermes,
        // 2026-12-08: 40 of the 48 fourth quarters 265 leaves out have the nine months filed first)
        const nine = n.filings.find((x) => x.role === "source")?.filed;
        const year = n.filings.find((x) => x.role === "annual")?.filed;
        const why =
          nine && year && nine < year
            ? `the nine months, in ${filingPhrase(n, "source")}, were filed before that annual report, and its year is on another basis ` +
              "(a later restatement, or a reverse merger: the year the operating company's, the nine months the shell's or SPAC's own). "
            : `${filingPhrase(n, "source")} recast the nine months again after the annual report ` +
              "(they no longer add up from the half year and the third quarter as later filed: a second change such as a business sold or spun off, or a reverse merger). ";
        return {
          title: `${m}: fourth quarter left out`,
          text:
            `The quarter from ${date(d.missing_from)} to ${date(d.missing_to)} would be the year in ${filingPhrase(n, "annual")} less the nine months before it, ` +
            `but no filing gives those nine months on the year's basis: ${why}` +
            "The difference would mix two bases, so the quarter is left out rather than guessed; the year and the other quarters are shown as filed.",
        };
      }
      if (str(d.reason) === "equity_basis") {
        // 257: KKR's 10-Qs tag only total equity with non-controlling interests (60.4 billion at
        // 2023-06-30), its parent's line (20.0 billion) only under a dimension. The rule infers
        // the interests from the nearest dates the filings give both (before and after), so the
        // wording says what those dates show, not what this date holds
        return {
          title: `${m}: left out, only the total with non-controlling interests`,
          text:
            `For ${date(d.missing_to)} the filings give only equity in total, non-controlling interests included (the latest: ${filingPhrase(n, "source")}), ` +
            "not the company's own shareholders' share. At the nearest dates the filings give both, the non-controlling interests are more than 5% of the shareholders' share, " +
            "so the total may not be read as it: the date is left out rather than mixed, and return on equity and debt to equity for it are left out too.",
        };
      }
      const years = num(d.repeated);
      return {
        title: years ? `${m}: the same quarter missing in ${years} years` : `${m}: missing quarter`,
        text:
          `No quarterly ${m.toLowerCase()} is reported or derivable from ${date(d.missing_from)} to ${date(d.missing_to)}` +
          (years ? `, and the same quarter is missing in ${years} fiscal years: the 10-K tags the year in a way the 10-Qs don't, often with the company's own tag. ` : ". ") +
          "TTM, year-over-year growth and charts that need that quarter are left blank rather than guessed.",
      };
    }
    case "net_debt_gap":
      return {
        title: "Net debt: left out",
        text: d.investments_end
          ? `Debt and cash are on file for ${pe}, but net debt is left out rather than guessed: short-term investments were last tagged at ${date(d.investments_end)}, and this balance sheet has room for them under a line the filing doesn't tag in a standard way. Check the filing's balance sheet.`
          : `Debt and cash are on file for ${pe}, but net debt is left out: interest expense is more than half of the debt tagged, so the tagged debt can only be part of it. Check the filing's debt note.`,
      };
    case "mistagged_fact": {
      const filed = d.filed ? ` filed ${date(d.filed)}` : "";
      if (str(d.rule) === "debt_parts_scale") {
        // 050: Bank First's 2019 10-K, current and noncurrent debt 1,000 times its own total
        const factor = num(d.factor);
        return {
          title: "Debt: left out, parts in the wrong scale",
          text: `The ${str(d.form) ?? "filing"}${filed} tags current and noncurrent debt for ${pe} that add up to ${factor ? `${factor.toLocaleString("en-US")} times` : "many times"} the total debt it tags for the same date, a scale slip in its XBRL. The parts aren't used.`,
        };
      }
      if (str(d.rule) === "regulatory_threshold") {
        // 193: First Hawaiian's 10-Qs, the standard CET1 tag on the 4.50% minimum, its own ratio
        // under an extension tag
        return {
          title: `${m}: left out, a regulatory minimum`,
          text: `The ${str(d.form) ?? "filing"}${filed} tags a CET1 ratio for ${pe} at exactly a regulatory threshold (4.5%, 6.5% or 7.0%): the requirement column of its capital table, not the bank's own ratio, which it tags under a tag of its own or not at all. The figure isn't used.`,
        };
      }
      return str(d.rule) === "debt_above_liabilities"
        ? {
            title: `${m}: left out, larger than total liabilities`,
            text: `The ${str(d.form) ?? "filing"}${filed} tags ${m.toLowerCase()} for ${pe} above the company's total liabilities at that date, which can't be right, usually a scale slip in its XBRL. The figure isn't used.`,
          }
        : {
            title: `${m}: left out, a period after its filing`,
            text: `The ${str(d.form) ?? "filing"}${filed} tags ${m.toLowerCase()} for ${pe}, a period that hadn't ended when it was filed, almost always a typing slip in its XBRL. The figure isn't used.`,
          };
    }
    case "tag_disagreement": {
      // 072: two tags of one line in one filing that can't both be right; the API sends the tags and
      // their ratio, never the figures
      const factor = num(d.factor);
      const tag = str(d.tag) ?? "one tag";
      const other = str(d.other_tag) ?? "another";
      const ratio = factor === null ? "many times" : factor >= 1 ? `${times(factor)} times` : `1/${times(1 / factor)} of`;
      const filing = `The ${str(d.form) ?? "filing"}${d.filed ? ` filed ${date(d.filed)}` : ""}`;
      const rule = str(d.rule);
      // 075: the two figures, read now for this reader; or the filing has been corrected since
      const figs = stated(d);
      if (d.corrected === true) {
        return {
          title: `${m}: two tags disagreed, since corrected`,
          text: `${filing} tagged ${m.toLowerCase()} for ${pe} as ${tag} and as ${other}, ${ratio} the first, when this check ran. Its figures have been corrected or reloaded since, so the two no longer stand side by side; the check clears at its next run.`,
        };
      }
      if (figs) {
        const [a, b] = figs as [{ tag: string; text: string }, { tag: string; text: string }];
        const apart = factor === null ? "" : ` (${factor >= 1 ? times(factor) : times(1 / factor)} times apart)`;
        const what =
          rule === "scale" ? "the same figure in two scales, thousands entered as units or the reverse"
            : rule === "same_line" ? "two names of one line that can't both be right"
              : `a total under its own part (${b.tag}), so one of the tags is likely on the wrong line`;
        return {
          title: rule === "scale" ? `${m}: one figure in two scales` : rule === "same_line" ? `${m}: two tags of one line disagree` : `${m}: a total smaller than its own part`,
          text: `${filing} gives ${m.toLowerCase()} for ${pe} as ${a.text} in one place and ${b.text} in another${apart}: ${what}. The figure shown here is the first; check the filing for which is right.`,
          figures: [{ text: a.text, tag: a.tag }, { text: b.text, tag: b.tag }],
        };
      }
      if (rule === "scale") {
        return {
          title: `${m}: one figure in two scales`,
          text: `${filing} tags ${m.toLowerCase()} for ${pe} as ${tag} and as ${other}, ${ratio} the first: the same figure in two scales (thousands entered as units, or the reverse). The figure shown is ${tag}'s; check the filing for which scale is right.`,
        };
      }
      if (rule === "same_line") {
        return {
          title: `${m}: two tags of one line disagree`,
          text: `${filing} tags ${m.toLowerCase()} for ${pe} under two names for the same line, ${tag} and ${other}, one ${ratio} the other. They can't both be right; the figure shown is ${tag}'s. Check the filing.`,
        };
      }
      return {
        title: `${m}: a total smaller than its own part`,
        text: `${filing} tags ${m.toLowerCase()} for ${pe} as ${tag}, and a part of that line (${other}) at ${ratio} it. A total can't be smaller than its part, so one of the tags is likely on the wrong line; the figure shown is the total as tagged. Check the filing.`,
      };
    }
    case "overlapping_quarters": {
      const days = num(d.overlap_days);
      return {
        title: `${m}: overlapping quarters`,
        text:
          `The quarter ending ${n.period_end ? day(n.period_end, true) : "?"} starts ${days !== null ? `${days} day${days === 1 ? "" : "s"}` : ""} before the previous one ends, ` +
          "usually a change of fiscal calendar. Quarter-on-quarter comparisons across it may be off.",
      };
    }
    case "calendar_collision": {
      const ends = Array.isArray(d.period_ends) ? d.period_ends.filter((x): x is string => typeof x === "string") : [];
      return {
        title: `${m}: two quarters in one calendar quarter`,
        text:
          `Fiscal quarters ending ${ends.map((e) => day(e, true)).join(" and ") || "on two dates"} both fall in calendar ${str(d.calendar_quarter) ?? "?"}. ` +
          "The calendar view shows one of them; the fiscal view shows both.",
      };
    }
    case "impossible_value": {
      const rule = str(d.rule);
      // 191: EPS times the quarter's share count is net income in size, not in sign
      if (rule === "sign") {
        return {
          title: `${m}: the sign contradicts net income`,
          text: `At ${pe}, ${m} times the quarter's share count matches net income in size but not in sign: a loss per share tagged as a profit, or the reverse, in the filing's XBRL. It is shown as filed; read its sign in the filing.`,
        };
      }
      // 195: EPS, net income and the share count a scale apart (BridgeBio Oncology prints 705.20)
      if (rule === "scale") {
        return {
          title: `${m}: net income per share at another scale`,
          text: `At ${pe}, ${m} times the share count is about 1,000 (or 1,000,000) times net income, or about a thousandth (or a millionth) of it, so one of the three is a scale slip, sometimes printed so in the filing itself (net income in dollars divided by shares in thousands), often a share count tagged in thousands. Each is shown as filed; check the filing before using them.`,
        };
      }
      // 251 (4): EPS above net income over the count, all as one filing gives them
      if (rule === "eps_above") {
        const x = num(d.factor);
        return {
          title: `${m} above net income per share`,
          text: `At ${pe}, ${m} is ${x !== null && Math.abs(x) < 100 ? `${x.toFixed(2)} times` : "far above"} net income over the quarter's share count, all three as one filing gives them. What lowers EPS beside net income (preferred dividends, the two-class method) never raises it, so the filing tags another figure as EPS (a business development company's net investment income per share, say) or as net income or the count. Each is shown as filed; read the filing's per-share lines before using it.`,
        };
      }
      // 251 (6): operating income above revenue, both from one filing
      if (rule === "operating_income > revenue") {
        const x = num(d.factor);
        return {
          title: "Operating income above revenue",
          text: `At ${pe}, operating income is ${x !== null && x < 1000 ? `${x.toFixed(1)} times` : "far above"} revenue, both from the same filing. Revenue less operating costs can't exceed revenue, so the revenue shown may be only part of it (one line the filing tags with a standard name while its total has its own), the operating income a loss tagged as a profit, or it counts gains (a sale, a fair value change). Margins built on them may not mean much; check the filing's income statement.`,
        };
      }
      // 194: the total holds the cash; a warning when the two come from filings on different bases
      if (rule === "cash > cash_and_restricted_cash") {
        return {
          title: "Cash exceeds cash and restricted cash",
          text: n.severity === "warning"
            ? `At ${pe}, cash is larger than cash and restricted cash, which holds it. The two come from different filings: the total from a later filing's comparative, on a basis that filing changed. Read both in the filings before using either.`
            : `At ${pe}, cash is larger than cash and restricted cash, which holds it, so one of the two is tagged wrongly in the filing's XBRL, often a scale slip (thousands tagged as units). Check the filing before using either.`,
        };
      }
      // 255: a quarter's gross profit, operating income or cost of revenue and its revenue from two
      // filings that disagree about the quarter (a later one re-presented it, tagging some lines)
      if (rule === "revenue_basis") {
        const x = num(d.factor);
        const ml = m.toLowerCase();
        const size = x === null ? "far from" : Math.abs(x) >= 1 ? `${Math.abs(x).toFixed(2)} times` : `${(Math.abs(x) * 100).toFixed(0)}% of`;
        const witness = str(d.witness) === "line"
          ? `the filing revenue comes from gives ${ml} ${size} the figure shown`
          : `the filing ${ml} comes from gives revenue ${size} the figure shown`;
        return {
          title: `${m}: on another basis than revenue`,
          text: `At ${pe}, ${ml} and revenue come from different filings that disagree about the quarter: ${witness}. A later filing re-presented the quarter (a business sold or discontinued, or a new presentation) and tagged only some of its lines, so the two are on different bases and no margin is shown on them. Read the later filing's income statement before comparing them.`,
        };
      }
      // 203: one quarter's basic and diluted EPS from two filings on two share bases
      if (rule === "basis") {
        const other = n.metric === "eps_basic" ? "diluted EPS" : "basic EPS";
        const x = num(d.factor);
        return {
          title: `${m}: from an earlier filing than ${other}`,
          text: `At ${pe}, ${m} is an earlier filing's figure${x !== null ? `, ${Math.abs(x) < 1 ? `${(1 / Math.abs(x)).toFixed(1)} times smaller than` : `${Math.abs(x).toFixed(1)} times`}` : `, far from`} the ${other} a later filing gives for the quarter. The later filing restated the quarter (for a reverse split, or in an amendment) and tagged only ${other}, so the two are on different share bases. Read both in the later filing before comparing them.`,
        };
      }
      // 203: diluted EPS above basic, which anti-dilution rules out but for one exception
      if (rule === "eps_diluted > eps_basic") {
        return n.severity === "info"
          ? {
              title: "Diluted EPS above basic, as filed",
              text: `At ${pe}, the filing prints diluted EPS above basic EPS. Dilution can't raise earnings per share, except when continuing operations and net income have opposite signs (one is a profit, the other a loss), or when the filing computes one of them wrongly. Both are shown as filed; read the filing's per-share note.`,
            }
          : {
              title: "Diluted EPS above basic, from two filings",
              text: `At ${pe}, diluted EPS is above basic EPS, which dilution can't do. The two come from different filings: a later one (often an amendment) restated one of them and not the other. Read both in the later filing before using either.`,
            };
      }
      // 203: gross profit isn't revenue less cost of revenue in the filing's own figures
      if (rule === "gross_identity") {
        const x = num(d.factor);
        return {
          title: `${m} isn't revenue less cost of revenue`,
          text: `At ${pe}, ${m.toLowerCase()} is ${x !== null ? `${(x * 100).toFixed(0)}% of` : "far from"} revenue less cost of revenue, all three from the same filing. One of them is another measure: a segment's profit tagged as gross profit, or a cost of revenue that leaves out depreciation or covers only part of the costs. The gross margin may not be what it seems; check the filing's income statement.`,
        };
      }
      if (rule && rule.includes(">")) {
        const [a, b] = rule.split(">").map((s) => metricLabel(s.trim()));
        return {
          title: `${a} exceeds ${b!.toLowerCase()}`,
          text: `At ${pe}, ${a!.toLowerCase()} is larger than ${b!.toLowerCase()}, which can't be right; one of them is likely tagged wrongly in the filing's XBRL. Check the filing before using either.`,
        };
      }
      return {
        title: `${m} is negative`,
        text: `${m} for ${pe} is below zero, which can't be right for this line; the filing's XBRL likely has a sign error. Check the filing before using it.`,
      };
    }
    case "sign_flip":
      // 050: a negative stock-based compensation quarter is a benefit as filed
      if (str(d.rule) === "benefit") {
        return {
          title: `${m}: a benefit this quarter`,
          text: `${m} for ${pe} is negative as filed, unlike the quarters around it: forfeited awards reversing expense booked earlier, or cash-settled awards remeasured. The filing's own year-to-date figures agree, so it isn't a slip.`,
        };
      }
      // 251 (3): income tax whose sign the quarter's pretax and net income deny
      if (str(d.rule) === "arithmetic") {
        return {
          title: `${m}: the sign its quarter denies`,
          text: `${m} for ${pe} is shown as filed, but pretax income less it misses net income while pretax income plus it gives net income exactly: the filing's XBRL tags it with the other sign (an expense as a benefit, or the reverse), and every filing that gives it does the same. Read its sign in the filing's income statement.`,
        };
      }
      // 226: any quarter of a cost or outflow below zero, not only one between two of the other sign
      if (str(d.rule) === "negative") {
        return {
          title: `${m}: below zero as filed`,
          text: `${m} for ${pe} is below zero as filed, which this line can't be: the filing's XBRL most likely reversed the sign (the amount itself is usually right). Check the filing before using it.`,
        };
      }
      return {
        title: `${m}: sign flips for one quarter`,
        text: `${m} for ${pe} has the opposite sign from the quarters around it, usually a sign convention slip in the filing's XBRL rather than a real change.`,
      };
    case "outlier": {
      const x = num(d.vs_neighbours);
      // 191: a quarter a thousandth (or a millionth) of the quarters around it
      // 203: the newest quarter, against the two before it (none after it yet)
      if (str(d.rule) === "scale" && d.side === "before") {
        const up = x !== null && Math.abs(x) > 1;
        const size = up
          ? (Math.abs(x!) > 100000 ? "about a million times" : "about a thousand times")
          : x !== null && Math.abs(x) < 0.00001 ? "about a millionth of" : "about a thousandth of";
        return {
          title: `${m}: the latest quarter at another scale`,
          text: up
            ? `${m} for ${pe}, the latest quarter, is ${size} the two quarters before it, which agree with each other: one side is a scale slip in the filings' XBRL (thousands tagged as units, or the reverse). Check the filings before using either.`
            : `${m} for ${pe}, the latest quarter, is ${size} the two quarters before it: almost always a scale slip in the filing's XBRL (thousands tagged as units), not a real change. Check the filing before using it.`,
        };
      }
      // 251 (2): a derived quarter made from a filing that gave an earlier quarter at another scale
      if (str(d.rule) === "scale" && d.side === "absorbed") {
        const v = num(d.vs_median);
        const slipped = str(d.slipped);
        return {
          title: `${m}: derived across a scale slip`,
          text: `${m} for ${pe} is derived (a year or year-to-date less the quarters before it), and ${slipped ? `the quarter ending ${day(slipped, true)}` : "a quarter before it"}, from the same filing, is at another scale than the company's other quarters, so this one takes up the difference${v !== null ? `: about ${v >= 1 ? `${v.toFixed(1)} times` : `1/${(1 / v).toFixed(1)} of`} its usual size` : ""}. Check the filings before using it.`,
        };
      }
      if (str(d.rule) === "scale") {
        const share = x !== null && Math.abs(x) < 0.00001 ? "a millionth" : "a thousandth";
        return {
          title: `${m}: one quarter at another scale`,
          text: `${m} for ${pe} is about ${share} of the quarters around it: almost always a scale slip in the filing's XBRL (thousands tagged as units), not a real change. Check the filing before using it.`,
        };
      }
      const size = `${x !== null ? `${Math.abs(x).toFixed(1)}×` : "many times"} the size of the quarters around it`;
      // 072: a line that swings by nature (a debt raise, an acquisition, a special dividend, a tax charge)
      if (str(d.rule) === "lumpy" && d.seasonal !== true) {
        return {
          title: `${m}: a large swing`,
          text: `${m} for ${pe} is ${size}. This line swings with one-off events (a debt raise or repayment, an acquisition, a special dividend, a tax charge or benefit), so a quarter like this is usually real; check the filing if it matters.`,
        };
      }
      return d.seasonal === true
        ? {
            title: `${m}: seasonal peak`,
            text: `${m} for ${pe} is ${size}, and the same quarter peaks in other years too: the business's season, not an error.`,
          }
        : {
            title: `${m}: one-quarter spike`,
            text: `${m} for ${pe} is ${size}, and other years' same quarter doesn't do this. That can be a one-off event, or a scale error (thousands entered as units) in the filing's XBRL: check the filing.`,
          };
    }
    case "derived_quarters": {
      const q = num(d.quarters) ?? 0;
      if (d.computed === true && d.net_sales === true) {
        // 155: Walmart and Costco, whose revenue includes membership fees and other income
        return {
          title: `${m}: net sales less cost of revenue`,
          text:
            `For ${q} quarter${q === 1 ? "" : "s"} between ${date(d.first_period_end)} and ${date(d.latest_period_end)} the filing prints no gross profit, so it's net sales less cost of revenue: ` +
            "revenue includes membership fees and other income that cost of sales doesn't carry, and the company states its gross margin on net sales. Ratios' gross margin is the same figure over net sales.",
        };
      }
      if (d.computed === true) {
        return {
          title: `${m}: revenue less cost of revenue`,
          text:
            `For ${q} quarter${q === 1 ? "" : "s"} between ${date(d.first_period_end)} and ${date(d.latest_period_end)} the filing prints no gross profit, so it's revenue less its cost of revenue. ` +
            "That only reads as a gross margin for some businesses, so it's left blank for banks, insurers, utilities, oil and gas, telecoms, restaurants and any quarter where cost is under 15% of revenue or the result looks out of line.",
        };
      }
      return {
        title: `${m}: ${q} derived quarter${q === 1 ? "" : "s"}`,
        text:
          `For ${q} quarter${q === 1 ? "" : "s"} between ${date(d.first_period_end)} and ${date(d.latest_period_end)} the filing reports only the year or year-to-date, ` +
          "so the quarter is the difference (fiscal Q4 = the 10-K's year minus the first nine months). Statements mark these values as derived.",
      };
    }
    case "statement_mismatch": {
      // 074: the filing's own statement table against the figure shown (which its XBRL states)
      const factor = num(d.factor);
      const line = str(d.line) === "liabilities_and_equity" ? "total liabilities and equity" : m.toLowerCase();
      const filing = `The ${str(d.form) ?? "filing"}${d.filed ? ` filed ${date(d.filed)}` : ""}`;
      const ratio = factor === null ? "" : factor >= 1 ? ` ${times(factor)} times the printed one` : ` 1/${times(1 / factor)} of the printed one`;
      return {
        title: str(d.rule) === "scale" ? `${m}: the statement prints another scale` : `${m}: the statement prints another figure`,
        text: `${filing} prints ${line} for ${pe} in its own statement as a different figure from the one shown here, which its XBRL states${ratio ? `; the figure shown is${ratio}` : ""}` +
          (str(d.rule) === "scale" ? ": the same figure in two scales. " : str(d.rule) === "sign" ? ": the same figure with the other sign. " : ". ") +
          "Either the XBRL is on the wrong line or Tributary misread the table; check the statement.",
      };
    }
    case "printed_mismatch": {
      // 167: the filing's inline XBRL prints, at the fact's own line, another number than the fact
      const factor = num(d.factor);
      const filing = `The ${str(d.form) ?? "filing"}${d.filed ? ` filed ${date(d.filed)}` : ""}`;
      const ratio = factor === null ? "" : factor >= 1 ? ` ${times(factor)} times the printed one` : ` 1/${times(1 / factor)} of the printed one`;
      return {
        title: `${m}: the filing prints another number`,
        text: `${filing} prints ${m.toLowerCase()} for ${pe} at its own line as a different number from its XBRL value${ratio ? `; the XBRL value is${ratio}` : ""}. ` +
          "The line is linked so you can read it; until they agree, the figure isn't marked as stated by the filing.",
      };
    }
    case "release_quarter": {
      // 248: a derived quarter (the year less the nine months, or a year-to-date less the quarters
      // before it) against the quarter the company's own results release prints
      const factor = num(d.factor);
      const filing = `The company's results release (the ${str(d.form) ?? "filing"}${d.filed ? ` filed ${date(d.filed)}` : ""})`;
      const ratio = factor === null || factor <= 0 ? "" : factor >= 1 ? `; the figure shown is ${times(factor)} times the printed one` : `; the figure shown is 1/${times(1 / factor)} of the printed one`;
      return {
        title: `${m}: the results release prints another quarter`,
        text: `${filing} prints ${m.toLowerCase()} for ${pe} as a different figure from the one shown here, which is derived from the company's other reports${ratio}. ` +
          "The two are usually on different bases (a year restated or re-presented after the release, operations sold since, the owners' share against the total), or the release was misread; check the release.",
      };
    }
    case "segment_negative_quarter": {
      // migration 200: a derived quarter (the year less the nine months) below zero for a member whose
      // reported quarters are all above zero: the two filings give the member on different bases
      const axis = AXES[str(d.axis) ?? ""] ?? "segments";
      const members = Array.isArray(d.members) ? d.members.length : 1;
      return {
        title: `${m}: a segment's quarter below zero`,
        text:
          `For ${pe}, ${members === 1 ? "one of the" : `${members} of the`} ${axis} comes out below zero ` +
          "although every quarter the filings report for it is above zero. The quarter is the year in one filing less the " +
          "first nine months in another, and the two give the segment on different bases: a recast the other filing never " +
          "made, or a row tagged with another member. Read the two filings linked here before using that quarter.",
      };
    }
    case "segment_over_revenue": {
      // migration 231: a member of revenue above three times the company's revenue for the quarter
      const axis = AXES[str(d.axis) ?? ""] ?? "segments";
      const members = Array.isArray(d.members) ? d.members.length : 1;
      const ratio = num(d.ratio);
      return {
        title: `${m}: a segment larger than the company`,
        text:
          `For ${pe}, ${members === 1 ? "one of the" : `${members} of the`} ${axis} is ` +
          `${ratio !== null ? `${times(ratio)} times` : "several times"} the company's revenue. A part can't be larger than the ` +
          "whole: the filing gives that line in another scale or on another basis (an investee's revenue, sales before " +
          "deductions), or the company's revenue is off. Read the filing linked here before comparing the segment with the total.",
      };
    }
    case "segment_high_quarter": {
      // migration 231: a derived quarter above five times the member's largest reported quarter within 400 days
      const axis = AXES[str(d.axis) ?? ""] ?? "segments";
      const members = Array.isArray(d.members) ? d.members.length : 1;
      const ratio = num(d.ratio);
      return {
        title: `${m}: a segment's quarter far above its others`,
        text:
          `For ${pe}, ${members === 1 ? "one of the" : `${members} of the`} ${axis} comes out at ` +
          `${ratio !== null ? `${times(ratio)} times` : "several times"} the largest quarter the filings report for it within a year. ` +
          "The quarter is a year (or year to date) in one filing less the months before it in another, and the two give the " +
          "segment on different bases or scales, or one tags a row with another member. Read the two filings linked here before " +
          "using that quarter.",
      };
    }
    default: {
      if (n.kind.startsWith("segment_sum_")) {
        const dev = num(d.deviation);
        const axis = AXES[str(d.axis) ?? ""] ?? "segments";
        // a segment's profit leaves out what no segment carries, so these two differing is normal
        const unallocated = n.metric === "operating_income";
        return {
          title: `${m}: ${axis} don't add up`,
          text:
            `For ${pe}, ${num(d.members) ?? "the"} ${axis} sum to ${dev !== null ? `${Math.abs(dev * 100).toFixed(1)}% ${dev > 0 ? "more" : "less"} than` : "something other than"} ` +
            `consolidated ${m.toLowerCase()}. ` +
            (unallocated
              ? "Costs no segment carries, such as unallocated corporate costs, usually explain this; the 10-K's segment note reconciles it."
              // migration 070: members that overlap (a parent beside its children, two cuts) aren't flagged,
              // so what's left is a member the filings don't name, or one on another basis
              : "No combination of them makes the reported figure: a member isn't tagged, or they're on another basis (sales between segments). Each share on the Segments tab is of consolidated revenue, so don't add them up."),
        };
      }
      return { title: `${m}: ${n.kind.replace(/_/g, " ")}`, text: `A data check flagged ${m.toLowerCase()} for ${pe}.` };
    }
  }
}

/** Filing roles as link labels. */
export const ROLE_LABEL: Record<NoteFiling["role"], string> = {
  source: "source",
  annual: "annual figure",
  quarter: "quarter",
  original: "original",
  restated: "restated in",
  missing: "on EDGAR",
  total: "consolidated",
  old_end: "last on the old year end",
  new_end: "first on the new year end",
  transition: "transition report",
};

/** EDGAR links only (the URLs come from the SEC's own index). */
export function edgarUrl(f: NoteFiling): string | null {
  return f.filing_url?.startsWith("https://www.sec.gov/") ? f.filing_url : null;
}

/** Notes by group, dropping empty groups. Notes keep the API's order (what matters first, then
 * newest), and the groups run by their most important note, then their newest: a tab opening on
 * a 2021 restatement above 2026 gaps reads as if nothing newer happened. Derived quarters aren't
 * events, so they stay last whatever their date. */
export function groupNotes(notes: DataNote[]): { key: string; label: string; notes: DataNote[] }[] {
  const newest = (g: { notes: DataNote[] }) => g.notes.reduce((d, n) => ((n.date ?? "") > d ? n.date ?? "" : d), "");
  const top = (g: { notes: DataNote[] }) => Math.min(...g.notes.map((n) => RANK_ORDER[rankOf(n)]));
  return NOTE_GROUPS.map((g) => ({ key: g.key, label: g.label, notes: notes.filter((n) => g.kinds(n.kind)) }))
    .concat([{ key: "other", label: "Other", notes: notes.filter((n) => !NOTE_GROUPS.some((g) => g.kinds(n.kind))) }])
    .filter((g) => g.notes.length > 0)
    .sort((a, b) => Number(a.key === "derived") - Number(b.key === "derived") || top(a) - top(b) || newest(b).localeCompare(newest(a)));
}

/** The summary line over a company's notes (the API's `summary`), or null from an older API. */
export function summaryText(s: { attention: number; note: number; minor: number; findings: number } | undefined): string | null {
  if (!s) return null;
  const parts = [
    s.attention ? `${s.attention} need${s.attention === 1 ? "s" : ""} attention` : "Nothing needs attention",
    s.note ? `${s.note} ${s.note === 1 ? "is" : "are"} worth a look` : null,
    s.minor ? `${s.minor} ${s.minor === 1 ? "is" : "are"} minor or old` : null,
  ].filter((p): p is string => !!p);
  const said = parts.length === 1 ? parts[0]! : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
  const notes = s.attention + s.note + s.minor;
  // what the second count is (Riley, test 10, finding 58: "from 84 check findings" was never explained)
  return `${said}. The ${notes.toLocaleString("en-US")} ${notes === 1 ? "note gathers" : "notes gather"} ` +
    `${s.findings.toLocaleString("en-US")} finding${s.findings === 1 ? "" : "s"} of the nightly data checks: a note is one check's findings across periods.`;
}
