/** Coverage notes in plain language: what the nightly coverage sweep (migration 076) found missing
 * from a company's figures or documents, and why. The Query API sends each gap's kind, cause,
 * reason and detail (dates, forms, metric names, counts); the words live here, once. A reason says
 * whose gap it is: Tributary's to fix, not in the SEC's structured data, or outside what Tributary
 * reads. Nothing here is a value. */

import { metricLabel } from "../chart/metrics";
import { day } from "../format";
import type { CoverageGap, CoverageReason } from "../types";

export interface CoverageWords {
  /** short heading, e.g. "Revenue starts in 2017" */
  title: string;
  /** one or two sentences: what is missing and why */
  text: string;
}

/** Each kind of gap in a phrase, in the order a page lists them (the status page's rows). */
export const GAP_KINDS: [string, string][] = [
  ["no_figures", "No figures at all"],
  ["re_registration", "Figures start at a re-registration whose earlier registration isn't linked"],
  ["history_short", "History cut short: figures start years after the first structured reports"],
  ["metric_missing", "A core figure (revenue, net income, assets, equity, operating cash flow) missing lately"],
  ["figures_behind", "Figures behind the latest 10-K, 10-Q, 20-F or 40-F"],
  ["statements_exhibit", "10-K statements outside the stored document"],
  ["documents_missing", "10-K and 10-Q documents not stored for reading and search"],
];

/** Whose gap it is, said once beside every coverage note. */
export const REASON_WORDS: Record<CoverageReason, string> = {
  fixable: "Tributary's gap: on the list to fix",
  not_in_sec_data: "Not in the SEC's structured data",
  out_of_scope: "Outside what Tributary reads",
};

const year = (iso: string | undefined): string => (iso ? iso.slice(0, 4) : "its first filings");
const on = (iso: string | undefined): string => (iso ? day(iso, true) : "an unknown date");

/** The gaps a page shows: a history cut short by a re-registration is said by the
 * re-registration's own note, not twice. */
export function shownGaps(gaps: CoverageGap[]): CoverageGap[] {
  const moved = gaps.some((g) => g.kind === "re_registration");
  return gaps.filter((g) => !(moved && g.kind === "history_short" && g.cause === "re_registration"));
}

/** What one gap means for a reader of `name`'s figures. `nameOf` turns a company id (a parent's)
 * into its name. */
export function coverageWords(g: CoverageGap, name: string, nameOf: (id: string) => string = (id) => id): CoverageWords {
  const d = g.detail ?? {};
  switch (g.kind) {
    case "no_figures":
      switch (g.cause) {
        case "fund":
          return { title: "No figures: an investment fund", text: `${name} files as a fund (N-CSR, N-PORT), not the 10-K and 10-Q financial statements Tributary reads.` };
        case "abs":
          return { title: "No figures: an asset-backed issuer", text: `${name} files distribution reports for its assets (10-D), not financial statements.` };
        case "filed_with_parent":
          return { title: "Figures filed with its parent", text: `${name}'s reports are part of ${d.parent ? nameOf(String(d.parent)) : "its parent"}'s combined filing, whose figures Tributary reads as the parent's.` };
        case "foreign":
          return { title: "Annual reports on Form 20-F or 40-F", text: `${name} files annual reports as a foreign issuer${d.last_foreign ? ` (latest ${on(d.last_foreign)})` : ""}, and Tributary doesn't read their figures for this company yet.` };
        case "no_xbrl":
          return { title: "No structured data in its reports", text: `${name}'s 10-K and 10-Q filings carry no XBRL, so there are no figures to read; the filings are on EDGAR.` };
        case "stopped":
          return { title: "No recent reports", text: `${name} hasn't filed a 10-K or 10-Q since ${on(d.last_10x)}.` };
        case "awaiting":
          return { title: "Figures on their way", text: `${name} filed its first reports recently; their figures usually reach Tributary within days.` };
        case "bank_regulator":
          return { title: "Reports to its bank regulator", text: `${name} files its annual and quarterly reports with its banking regulator, not the SEC, so the SEC has no figures for it.` };
        case "successor": // migration 201: a successor issuer with no report of its own yet
          return { title: "Reports under its earlier registration", text: `${name} took over another registrant's SEC registration on ${on(d.moved_on)} and hasn't filed a report of its own yet; the business's reports so far are under the registration it succeeded, which isn't linked here yet.` };
        case "no_reports_yet":
          return { title: "No reports yet", text: `${name} hasn't filed a 10-K, 10-Q, 20-F or 40-F with the SEC yet; figures appear after its first one.` };
        case "no_sec_reports":
          return { title: "No periodic reports with the SEC", text: `${name} files no annual or quarterly reports with the SEC.` };
        default:
          return { title: "No figures yet", text: `${name} files reports with structured data, but none of its figures have reached Tributary yet.` };
      }
    case "re_registration":
      if (g.cause === "predecessor") {
        // migration 213: a predecessor that moved without an 8-K12, found by its figures
        return {
          title: `Earlier reports under another registration`,
          text: `${name}'s figures start in ${year(d.figures_from)}. The business reported earlier under another SEC registration${d.cik ? ` (CIK ${d.cik})` : ""}, from ${year(d.predecessor_from)} until ${on(d.predecessor_to)}, whose figures for the same periods match these; it isn't linked here yet.`,
        };
      }
      return {
        title: `Figures start at its ${year(d.moved_on)} re-registration`,
        text: `${name} re-registered with the SEC on ${on(d.moved_on)}${d.form ? ` (${d.form})` : ""}. Its earlier reports are under its previous registration, which isn't linked here yet, so figures start in ${year(d.figures_from)}.`,
      };
    case "history_short":
      if (g.cause === "revenue_yearly") {
        return {
          title: `Quarterly revenue starts in ${year(d.revenue_from)}`,
          text: `${name}'s 10-Ks give its revenue for the year from ${year(d.revenue_years_from)}, but its 10-Qs don't tag the quarters' revenue, so quarterly revenue starts in ${year(d.revenue_from)}. Its other figures go back to ${year(d.figures_from)}.`,
        };
      }
      if (g.cause === "revenue_excise") {
        return {
          title: `Revenue starts in ${year(d.revenue_from)}`,
          text: `Before ${year(d.revenue_from)}, ${name}'s filings tag its sales before excise taxes as revenue and its net sales under its own tag, so Tributary leaves that revenue blank rather than show the gross figure. Its other figures go back to ${year(d.figures_from)}.`,
        };
      }
      if (g.cause === "revenue_predecessor") {
        return {
          title: `Revenue starts in ${year(d.revenue_from)}`,
          text: `Before ${year(d.revenue_from)}, this registration's filings are those of the company ${name} combined with, not of the business its figures follow, so its revenue starts in ${year(d.revenue_from)}.`,
        };
      }
      if (g.cause === "trust") {
        return {
          title: "A trust's statements",
          text: `${name} is a commodity trust: it states its net assets and the gains on what it holds, not the operating statements Tributary reads, so its figures start in ${year(d.figures_from)}.`,
        };
      }
      if (g.cause === "currency_change") {
        // migration 212: earlier reports in another currency, left out by gold's one currency
        const earlier = d.earlier_currency ?? "another currency";
        return {
          title: `Figures start in ${year(d.currency_from)}, after a change of currency`,
          text: `${name} reported in ${earlier} before it changed to ${d.currency ?? "its present currency"}. Tributary shows a company's figures in one currency, its latest reports', and never converts, so they start in ${year(d.currency_from)}; its ${earlier} figures from ${year(d.earlier_from)} are in its earlier filings on EDGAR.`,
        };
      }
      if (g.cause === "revenue_tag") {
        return {
          title: `Revenue starts in ${year(d.revenue_from)}`,
          text: `Revenue before ${year(d.revenue_from)} isn't under a revenue tag Tributary reads: an industry line it doesn't take as the total, ${name}'s own tag, or no revenue yet. Its other figures go back to ${year(d.figures_from)}.`,
        };
      }
      return {
        title: `Figures start in ${year(d.figures_from)}`,
        text: `${name} has filed reports with structured data since ${year(d.first_xbrl_report)}, but its figures before ${year(d.figures_from)} haven't reached Tributary yet; the filings are on EDGAR.`,
      };
    case "metric_missing": {
      // migration 218: revenue gold never read has no last day
      const ms = (d.metrics ?? []).map((m) => `${metricLabel(m.metric).toLowerCase()}${m.last ? ` after ${on(m.last)}` : ""}`);
      if (g.cause === "trust") {
        return {
          title: "A trust's statements",
          text: `${name} is a commodity trust: it states its net assets, not the balance-sheet totals and cash flows Tributary reads, so there is no ${list(ms)}.`,
        };
      }
      if (g.cause === "none_reported") {
        // migration 180: the latest 10-K or 10-Q's income statement has no revenue line
        return {
          title: "No revenue reported lately",
          text: `${name}'s latest report gives no revenue: its income statement has no revenue line, so there is no ${list(ms)}.`,
        };
      }
      if (g.cause === "revenue_tag") {
        // migration 218: the latest report prints revenue under a line Tributary reads at no company
        return {
          title: "Revenue under a line Tributary doesn't read yet",
          text: `${name}'s latest report prints its revenue under an industry or IFRS line that is only part of revenue at most companies, so Tributary doesn't read it as the total yet, and there is no ${list(ms)}.`,
        };
      }
      if (g.cause === "own_tag") {
        // migration 218: the latest report prints revenue only under the company's own tag
        return {
          title: "Revenue under the company's own tag",
          text: `${name}'s latest report tags its revenue only under a name of its own, which Tributary doesn't read yet, so there is no ${list(ms)}.`,
        };
      }
      if (g.cause === "partners_capital") {
        return {
          title: "Equity as partners' capital",
          text: `${name} files its equity as partners' or members' capital, which Tributary doesn't read as stockholders' equity yet, so there is no ${list(ms)}.`,
        };
      }
      return {
        title: ms.length === 1 ? `${metricLabel(d.metrics![0]!.metric)} missing lately` : "Figures missing lately",
        text: `${capital(list(ms))} ${ms.length === 1 ? "isn't" : "aren't"} in the figures Tributary reads from ${name}'s filings, though its other figures go on.`,
      };
    }
    case "figures_behind":
      return {
        title: "Figures behind its latest report",
        text: `Figures run to ${on(d.figures_to)}; ${name}'s ${d.form ?? "report"} for the period ending ${on(d.period_end)}, filed ${on(d.filed)}, ${g.cause === "no_xbrl" ? "has no structured data to read" : g.cause === "trust" ? "is a commodity trust's: it states net assets, not the operating statements Tributary reads" : "isn't in them yet"}.`,
      };
    case "statements_exhibit":
      return g.cause === "ex13"
        ? { title: "Statements in an exhibit", text: `${name}'s 10-K prints its financial statements in its annual report to shareholders (Exhibit 13), which Tributary doesn't store yet; the figures come from the filing's structured data.` }
        : { title: "Statements outside Item 8", text: `${name}'s latest 10-K keeps its financial statements outside Item 8, where Tributary looks for them; the figures come from the filing's structured data.` };
    case "documents_missing":
      return {
        title: g.cause === "none" ? "Documents not stored yet"
          : g.cause === "latest_annual" ? "Latest annual report not stored yet" : "Some documents not stored yet",
        text: (g.cause === "latest_annual" // migration 201: the latest 10-K (or 10-KT) has no document
          ? `${name}'s latest annual report${d.latest_annual ? ` (${d.latest_annual})` : ""} isn't stored for reading and search yet, so its sections, search and What changed run on the report before it. `
          : "") + `${d.stored ?? 0} of ${name}'s ${d.expected ?? "recent"} 10-K and 10-Q documents since 2016 are stored for reading and search; the figures don't depend on them.` +
          // migration 201: a combined filing stored under the other company that filed it
          ((d.elsewhere ?? 0) > 0
            ? ` ${d.elsewhere === 1 ? "One more is" : `${d.elsewhere} more are`} combined with another company's filing and stored under that company, so ${name}'s pages don't show ${d.elsewhere === 1 ? "it" : "them"} yet.`
            : ""),
      };
    default:
      return { title: "A gap in the data", text: `Something is missing from ${name}'s data here.` };
  }
}

function capital(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function list(items: string[]): string {
  if (items.length <= 1) return items[0] ?? "";
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}
