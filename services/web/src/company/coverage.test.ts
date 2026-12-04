import { describe, expect, it } from "vitest";

import type { CoverageGap } from "../types";
import { coverageWords, GAP_KINDS, REASON_WORDS, shownGaps } from "./coverage";

const gap = (kind: string, cause: string, reason: CoverageGap["reason"], detail: CoverageGap["detail"] = {}): CoverageGap => ({
  kind, cause, reason, since: "2026-11-17", detail,
});

describe("coverage notes", () => {
  it.each([
    [gap("history_short", "revenue_tag", "fixable", { revenue_from: "2017-03-31", figures_from: "2009-06-30" }),
      "Revenue starts in 2017", "Revenue before 2017 isn't under a revenue tag Tributary reads: an industry line it doesn't take as the total, Church & Dwight's own tag, or no revenue yet. Its other figures go back to 2009."],
    [gap("history_short", "revenue_yearly", "not_in_sec_data", { revenue_from: "2018-03-31", revenue_years_from: "2012-12-31", figures_from: "2011-03-31" }),
      "Quarterly revenue starts in 2018", "Church & Dwight's 10-Ks give its revenue for the year from 2012, but its 10-Qs don't tag the quarters' revenue"],
    [gap("history_short", "revenue_excise", "not_in_sec_data", { revenue_from: "2017-07-31", figures_from: "2009-07-31" }),
      "Revenue starts in 2017", "Before 2017, Church & Dwight's filings tag its sales before excise taxes as revenue and its net sales under its own tag"],
    [gap("history_short", "revenue_predecessor", "out_of_scope", { revenue_from: "2017-07-01", figures_from: "2009-06-30" }),
      "Revenue starts in 2017", "this registration's filings are those of the company Church & Dwight combined with"],
    // 212: EDAP TMS, euros in its 20-Fs from 2009, dollars from its first 10-K
    [gap("history_short", "currency_change", "fixable", { currency: "USD", currency_from: "2024-12-31", earlier_currency: "EUR", earlier_from: "2009-12-31", earlier_reports: 20, figures_from: "2025-03-31" }),
      "Figures start in 2024, after a change of currency", "Church & Dwight reported in EUR before it changed to USD. Tributary shows a company's figures in one currency, its latest reports', and never converts, so they start in 2024; its EUR figures from 2009 are in its earlier filings on EDGAR."],
    [gap("metric_missing", "trust", "out_of_scope", { metrics: [{ metric: "operating_cash_flow", last: "2013-12-31" }] }),
      "A trust's statements", "is a commodity trust: it states its net assets, not the balance-sheet totals and cash flows Tributary reads, so there is no operating cash flow after Dec 31, 2013."],
    // 165: a commodity pool's short history and latest figures, as its missing metrics
    [gap("history_short", "trust", "out_of_scope", { figures_from: "2024-03-31", first_xbrl_report: "2020-05-08" }),
      "A trust's statements", "is a commodity trust: it states its net assets and the gains on what it holds, not the operating statements Tributary reads, so its figures start in 2024."],
    [gap("figures_behind", "trust", "out_of_scope", { form: "10-Q", period_end: "2026-09-30", filed: "2026-11-13", figures_to: "2025-12-31" }),
      "Figures behind its latest report", "is a commodity trust's: it states net assets, not the operating statements Tributary reads."],
    [gap("metric_missing", "partners_capital", "fixable", { metrics: [{ metric: "stockholders_equity", last: "2015-12-31" }] }),
      "Equity as partners' capital", "files its equity as partners' or members' capital"],
    [gap("no_figures", "bank_regulator", "not_in_sec_data"),
      "Reports to its bank regulator", "files its annual and quarterly reports with its banking regulator, not the SEC"],
    [gap("re_registration", "unlinked", "fixable", { moved_on: "2021-04-20", form: "8-K12B", figures_from: "2020-05-02" }),
      "Figures start at its 2021 re-registration", "re-registered with the SEC on Apr 20, 2021 (8-K12B)"],
    // 213: Texas Pacific Land Trust's reports, unlinked, for Texas Pacific Land Corp
    [gap("re_registration", "predecessor", "fixable", { cik: "0000097517", figures_from: "2018-12-31", predecessor_from: "2008-12-31", predecessor_to: "2020-11-05", equal: 20, shared: 21 }),
      "Earlier reports under another registration", "Church & Dwight's figures start in 2018. The business reported earlier under another SEC registration (CIK 0000097517), from 2008 until Nov 5, 2020, whose figures for the same periods match these; it isn't linked here yet."],
    [gap("metric_missing", "none_reported", "not_in_sec_data", { metrics: [{ metric: "revenue", last: "2023-12-31" }] }),
      "No revenue reported lately", "Church & Dwight's latest report gives no revenue: its income statement has no revenue line, so there is no revenue after Dec 31, 2023."],
    // 218: Volaris' transport services, never read; ONE Gas's regulated revenue, years to 2022
    [gap("metric_missing", "revenue_tag", "fixable", { metrics: [{ metric: "revenue", last: null }], concepts: ["ifrs-full:RevenueFromRenderingOfTransportServices"], accession_no: "0001292814-26-002559" }),
      "Revenue under a line Tributary doesn't read yet", "Church & Dwight's latest report prints its revenue under an industry or IFRS line that is only part of revenue at most companies, so Tributary doesn't read it as the total yet, and there is no revenue."],
    [gap("metric_missing", "revenue_tag", "fixable", { metrics: [{ metric: "revenue", last: "2022-12-31" }], concepts: ["us-gaap:RegulatedOperatingRevenue"] }),
      "Revenue under a line Tributary doesn't read yet", "and there is no revenue after Dec 31, 2022."],
    [gap("metric_missing", "own_tag", "fixable", { metrics: [{ metric: "revenue", last: null }], concepts: ["sb:NetRevenues"] }),
      "Revenue under the company's own tag", "tags its revenue only under a name of its own, which Tributary doesn't read yet, so there is no revenue."],
    [gap("metric_missing", "not_read", "fixable", { metrics: [{ metric: "net_income", last: "2015-12-31" }] }),
      "Net income missing lately", "Net income after Dec 31, 2015 isn't in the figures Tributary reads"],
    [gap("figures_behind", "companyfacts_lacks", "fixable", { form: "20-F", period_end: "2025-12-31", filed: "2026-04-16", figures_to: "2024-12-31" }),
      "Figures behind its latest report", "Figures run to Dec 31, 2024; Church & Dwight's 20-F for the period ending Dec 31, 2025, filed Apr 16, 2026, isn't in them yet."],
    [gap("statements_exhibit", "ex13", "fixable"), "Statements in an exhibit", "(Exhibit 13)"],
    [gap("documents_missing", "partial", "fixable", { expected: 40, stored: 12 }), "Some documents not stored yet", "12 of Church & Dwight's 40"],
    // Ferguson's 10-KT for the five months to 2025-12-31, never stored (migration 204)
    [gap("documents_missing", "latest_annual", "fixable", { expected: 10, stored: 9, latest_annual: "0002011641-26-000006" }), "Latest annual report not stored yet",
      "latest annual report (0002011641-26-000006) isn't stored"],
    [gap("documents_missing", "none", "fixable", { expected: 31, stored: 0, elsewhere: 30 }), "Documents not stored yet",
      "30 more are combined with another company's filing and stored under that company"],
    [gap("no_figures", "filed_with_parent", "out_of_scope", { parent: "0000065984" }), "Figures filed with its parent", "part of Entergy's combined filing"],
    [gap("no_figures", "successor", "fixable", { moved_on: "2026-11-19" }), "Reports under its earlier registration", "registration on Nov 19, 2026"],
  ])("words %#", (g, title, text) => {
    const w = coverageWords(g, "Church & Dwight", (id) => (id === "0000065984" ? "Entergy" : id));
    expect(w.title).toBe(title);
    expect(w.text).toContain(text);
  });

  it("names every kind and reason the sweep sends", () => {
    for (const [kind] of GAP_KINDS) {
      expect(coverageWords(gap(kind, "other", "fixable"), "Acme").title).not.toBe("A gap in the data");
    }
    expect(Object.keys(REASON_WORDS).sort()).toEqual(["fixable", "not_in_sec_data", "out_of_scope"]);
  });

  it("says a re-registration's short history once", () => {
    const gaps = [gap("re_registration", "unlinked", "fixable"), gap("history_short", "re_registration", "fixable"),
      gap("documents_missing", "none", "fixable")];
    expect(shownGaps(gaps).map((g) => g.kind)).toEqual(["re_registration", "documents_missing"]);
    expect(shownGaps([gap("history_short", "re_registration", "fixable")])).toHaveLength(1);
  });
});
