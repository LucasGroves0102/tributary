import { describe, expect, it } from "vitest";

import type { DataNote } from "../types";
import { edgarUrl, explain, groupNotes, noteWhen, rankOf, ROLE_LABEL, summaryText } from "./notes";

const note = (kind: string, detail: Record<string, unknown> = {}, over: Partial<DataNote> = {}): DataNote => ({
  company_id: "0000320193", kind, severity: "warning", metric: "revenue", period_end: "2025-03-29", date: "2025-03-29",
  detail, checked_at: null, filings: [], ...over,
});

it.each([
  ["annual_sum", { deviation: -0.0421 }, "Revenue: quarters don't add up to the year",
    "The four quarters of revenue in the fiscal year ending Mar 29, 2025 sum to 4.2% less than the annual figure in the 10-K"],
  ["overlapping_quarters", { overlap_days: 7 }, "Revenue: overlapping quarters", "starts 7 days before the previous one ends"],
  ["calendar_collision", { calendar_quarter: "2025Q1", period_ends: ["2025-01-04", "2025-03-29"] },
    "Revenue: two quarters in one calendar quarter", "Fiscal quarters ending Jan 4, 2025 and Mar 29, 2025 both fall in calendar 2025Q1"],
  ["impossible_value", { rule: "negative" }, "Revenue is negative", "below zero"],
  ["impossible_value", { rule: "current_assets > total_assets" }, "Current assets exceeds total assets", "current assets is larger than total assets"],
  ["impossible_value", { rule: "debt > total_liabilities" }, "Debt exceeds total liabilities", "debt is larger than total liabilities"],
  ["impossible_value", { rule: "sign" }, "Revenue: the sign contradicts net income", "matches net income in size but not in sign"],
  ["sign_flip", {}, "Revenue: sign flips for one quarter", "opposite sign"],
  ["sign_flip", { rule: "negative" }, "Revenue: below zero as filed", "reversed the sign"],
  ["outlier", { vs_neighbours: 12.5 }, "Revenue: one-quarter spike", "12.5× the size of the quarters around it"],
  ["outlier", { vs_neighbours: 0.0010164, rule: "scale" }, "Revenue: one quarter at another scale", "about a thousandth of the quarters around it"],
  ["outlier", { vs_neighbours: 0.000001, rule: "scale" }, "Revenue: one quarter at another scale", "about a millionth of the quarters around it"],
  ["segment_sum_geography", { axis: "geography", members: 4, deviation: 0.031 }, "Revenue: geographic areas don't add up",
    "4 geographic areas sum to 3.1% more than consolidated revenue"],
  ["segment_negative_quarter", { axis: "product_service", members: ["zts:DogsAndCatsMember"], ratio: -2.67 },
    "Revenue: a segment's quarter below zero", "one of the products and services comes out below zero"],
  ["segment_over_revenue", { axis: "product_service", members: ["KOPN:MedicalMember"], ratio: 34.06 },
    "Revenue: a segment larger than the company", "one of the products and services is 34 times the company's revenue"],
  ["segment_high_quarter", { axis: "geography", members: ["us-gaap:EMEAMember"], ratio: 3330.7 },
    "Revenue: a segment's quarter far above its others", "one of the geographic areas comes out at 3,331 times the largest quarter"],
  ["something_new", {}, "Revenue: something new", "A data check flagged revenue"],
])("explains %s", (kind, detail, title, text) => {
  const e = explain(note(kind, detail));
  expect(e.title).toBe(title);
  expect(e.text).toContain(text);
});

describe("filings the XBRL data doesn't have yet", () => {
  const NOW = Date.parse("2026-11-06T12:00:00Z");
  const behind = (filings: { form: string; filed: string }[]) => note("companyfacts_behind",
    { missing_filings: filings.length, missing_filed: filings[0]!.filed, facts_latest_filed: "2026-05-01" },
    { filings: filings.map((f) => ({ role: "missing" as const, accession_no: "x", filing_url: null, ...f })) });

  it("doesn't date two filings by the newest one", () => {
    const { text, title } = explain(behind([{ form: "10-Q", filed: "2026-11-06" }, { form: "10-Q", filed: "2026-07-29" }]), NOW);
    expect(title).toBe("Newer filings aren't in the figures yet");
    expect(text).toContain("2 10-K/10-Q filings, the newest filed Nov 6, 2026 and the oldest Jul 29, 2026,");
    expect(text).not.toContain("2 10-K/10-Q filings filed");
  });

  it("promises the usual day or two only while that's true", () => {
    const fresh = explain(behind([{ form: "10-Q", filed: "2026-11-05" }]), NOW).text;
    expect(fresh).toContain("a 10-Q filed Nov 5, 2026");
    expect(fresh).toContain("usually within a day or two");
    const late = explain(behind([{ form: "10-Q", filed: "2026-07-29" }]), NOW).text;
    expect(late).toContain("It has been waiting 100 days, longer than the usual day or two");
    expect(late).not.toContain("usually within");
    const lateOldest = explain(behind([{ form: "10-Q", filed: "2026-11-06" }, { form: "10-Q", filed: "2026-07-29" }]), NOW).text;
    expect(lateOldest).toContain("The oldest has been waiting 100 days");
  });
});

it("explains restatements with both filings and a signed change", () => {
  const e = explain(note("restatement", { original_filed: "2025-05-01", restated_filed: "2026-02-01", change: -0.2 }, {
    metric: "cash",
    filings: [
      { role: "original", accession_no: "a", form: "10-Q", filed: "2025-05-01", filing_url: null },
      { role: "restated", accession_no: "b", form: "10-K/A", filed: "2026-02-01", filing_url: null },
    ],
  }));
  expect(e.title).toBe("Cash restated");
  expect(e.text).toBe(
    "Cash for the period ending Mar 29, 2025 was first reported in the 10-Q filed May 1, 2025 and changed by −20% in the 10-K/A filed Feb 1, 2026. " +
      "Tributary shows the latest figure; growth rates against the original would differ.",
  );
});

it("explains several missing filings and derived quarters", () => {
  const behind = explain(note("companyfacts_behind", { missing_filings: 2, missing_filed: "2026-08-27", facts_latest_filed: "2026-05-28" }, { metric: null }));
  expect(behind.text).toContain("EDGAR has 2 10-K/10-Q filings, the newest filed Aug 27, 2026");
  expect(behind.text).toContain("end with the filing of May 28, 2026");
  const derived = explain(note("derived_quarters", { quarters: 1, first_period_end: "2025-12-27", latest_period_end: "2025-12-27" }));
  expect(derived.title).toBe("Revenue: 1 derived quarter");
  expect(derived.text).toContain("For 1 quarter between Dec 27, 2025 and Dec 27, 2025");
});

it("never trusts detail types blindly", () => {
  const e = explain(note("outlier", { vs_neighbours: "<script>" }));
  expect(e.text).toContain("many times the size");
  expect(explain(note("series_gap", {})).text).toContain("from an unknown date to an unknown date");
});

it("groups run newest first, by their newest note, drop when empty, and derived quarters stay last", () => {
  const groups = groupNotes([
    note("derived_quarters", {}, { date: "2026-09-30" }),
    note("restatement", {}, { date: "2021-11-02" }),
    note("outlier", {}, { date: "2022-12-31" }),
    note("mystery", {}, { date: "2019-01-01" }),
    note("companyfacts_behind", {}, { date: "2026-11-03" }),
    note("stock_split", {}, { date: "2025-05-28" }),
  ]);
  expect(groups.map((g) => [g.key, g.notes.map((n) => n.kind)])).toEqual([
    ["freshness", ["companyfacts_behind"]],
    ["splits", ["stock_split"]],
    ["values", ["outlier"]],
    ["restated", ["restatement"]],
    ["other", ["mystery"]],
    ["derived", ["derived_quarters"]],
  ]);
});

describe("what a note can honestly say", () => {
  it("a stock split reads as a split, not a restatement", () => {
    const e = explain(note("stock_split", { split: "10-for-1", periods: 4, first_period_end: "2023-07-30", last_period_end: "2024-04-28" }, { metric: null }));
    expect(e.title).toBe("10-for-1 stock split");
    expect(e.text).toContain("4 periods from Jul 30, 2023 to Apr 28, 2024");
    expect(e.text).toContain("isn't a correction");
    expect(explain(note("stock_split", { split: "1-for-6", reverse: true, periods: 1 }, { metric: null })).title).toBe("1-for-6 reverse stock split");
  });

  it("a split is dated by when it took effect, never by a restating filing (analyst test 4)", () => {
    // NVIDIA's 10-for-1 of June 2024, as the API describes it on hermes; the last restating filing was May 28, 2025
    const ten = note("stock_split", {
      split: "10-for-1", periods: 4, first_period_end: "2023-07-30", last_period_end: "2024-04-28", restated_filed: "2025-05-28",
      effective_after: "2024-04-28", first_restated_accession: "0001045810-24-000264", first_restated_filed: "2024-08-28",
      first_restated_form: "10-Q", first_restated_period_end: "2024-07-28",
    }, { metric: null, date: "2024-07-28" });
    expect(noteWhen(ten)).toBe("took effect between Apr 28, 2024 and Jul 28, 2024");
    const e = explain(ten);
    expect(e.text).toMatch(/^It took effect between Apr 28, 2024 and Jul 28, 2024, as far as the filings show: the 10-Q for the period ended Jul 28, 2024, filed Aug 28, 2024, is the first on the new share basis\./);
    expect(`${noteWhen(ten)} ${e.text}`).not.toContain("May 28, 2025");
    // no report date in the index: the first filing on the new basis only
    const noPeriod = note("stock_split", { split: "4-for-1", periods: 4, first_restated_filed: "2021-08-20", first_restated_form: "10-Q" }, { metric: null });
    expect(explain(noPeriod).text).toMatch(/^It was first reported in the 10-Q filed Aug 20, 2021\./);
    expect(noteWhen(noPeriod)).toBeNull();
    // an older API's split (no effective dates) shows no date: its date was the last restating filing's
    expect(noteWhen(note("stock_split", { split: "4-for-1" }, { metric: null, date: "2022-05-27" }))).toBeNull();
    expect(noteWhen(note("restatement", {}, { date: "2022-05-27" }))).toBe("May 27, 2022");
  });

  it("a clean factor without the other side may be a split, and the note stays a restatement", () => {
    const e = explain(note("restatement", { change: -0.9, may_be_split: "10-for-1" }, { metric: "eps_diluted" }));
    expect(e.title).toBe("EPS (diluted) restated");
    expect(e.text).toContain("−90%");
    expect(e.text).toContain("may be a split");
  });

  it("a factor of a thousand is a unit, and a change of thousands of percent isn't a correction", () => {
    const unit = explain(note("restatement", { change: 999, unit_change: true }, { metric: "weighted_shares_basic" }));
    expect(unit.title).toContain("unit changed");
    const shell = explain(note("restatement", { change: -141.96 }, { metric: "stockholders_equity" }));
    expect(shell.title).toBe("Stockholders' equity restated");
    expect(shell.text).toContain("−14,196%");
    expect(shell.text).toContain("describe different things");
  });

  it("a real restatement stays what it is", () => {
    const e = explain(note("restatement", { change: 0.061 }, { metric: "net_income" }));
    expect(e.text).toContain("+6.1%");
    expect(e.text).toContain("growth rates against the original would differ");
  });

  it("a seasonal peak isn't called an error, and a one-off isn't called one for sure", () => {
    const seasonal = explain(note("outlier", { vs_neighbours: 12.1, seasonal: true }, { metric: "operating_cash_flow" }));
    expect(seasonal.title).toBe("Operating cash flow: seasonal peak");
    expect(seasonal.text).not.toContain("scale error");
    const spike = explain(note("outlier", { vs_neighbours: 17 }, { metric: "cash" }));
    expect(spike.title).toBe("Cash: one-quarter spike");
    expect(spike.text).toContain("one-off event, or a scale error");
  });

  it("segment operating income above the total says what usually explains it", () => {
    const e = explain(note("segment_sum_business_segment", { axis: "business_segment", members: 2, deviation: 0.0449 }, { metric: "operating_income" }));
    expect(e.text).toContain("sum to 4.5% more");
    expect(e.text).toContain("unallocated corporate costs");
  });
});

it("links only to EDGAR", () => {
  const f = { role: "source" as const, accession_no: "a", form: "10-Q", filed: null };
  expect(edgarUrl({ ...f, filing_url: "https://www.sec.gov/Archives/edgar/data/1/2/" })).toBe("https://www.sec.gov/Archives/edgar/data/1/2/");
  expect(edgarUrl({ ...f, filing_url: "javascript:alert(1)" })).toBeNull();
  expect(edgarUrl({ ...f, filing_url: null })).toBeNull();
});

describe("what gold leaves out reads as what it is", () => {
  it("names a period that hadn't ended when the filing was filed, not a gap to 2032", () => {
    const e = explain(note("mistagged_fact", { rule: "period_after_filing", form: "10-Q", filed: "2024-05-09" }, { metric: "income_tax", period_end: "2033-03-31" }));
    expect(e.title).toBe("Income tax: left out, a period after its filing");
    expect(e.text).toContain("10-Q filed May 9, 2024");
    expect(e.text).toContain("hadn't ended when it was filed");
  });

  it("names a debt figure above total liabilities as a scale slip", () => {
    const e = explain(note("mistagged_fact", { rule: "debt_above_liabilities", form: "10-K", filed: "2020-03-11" }, { metric: "long_term_debt", period_end: "2019-12-31" }));
    expect(e.title).toBe("Long-term debt: left out, larger than total liabilities");
    expect(e.text).toContain("scale slip");
  });

  it("says why net debt is left out, with or without an ended investments series", () => {
    const ended = explain(note("net_debt_gap", { investments_end: "2025-10-26" }, { metric: "net_debt", period_end: "2026-07-26" }));
    expect(ended.title).toBe("Net debt: left out");
    expect(ended.text).toContain("last tagged at Oct 26, 2025");
    const part = explain(note("net_debt_gap", {}, { metric: "net_debt", period_end: "2020-12-31" }));
    expect(part.text).toContain("interest expense is more than half");
  });

  it("files them with gaps and with values to double-check", () => {
    const groups = groupNotes([note("net_debt_gap", {}), note("mistagged_fact", {})]);
    expect(groups.map((g) => [g.key, g.notes.length]).sort()).toEqual([["periods", 1], ["values", 1]]);
  });
});

it("says when the same quarter is missing year after year", () => {
  const e = explain(note("series_gap", { missing_from: "2020-10-26", missing_to: "2021-01-31", repeated: 5 }, { metric: "capex" }));
  expect(e.title).toBe("Capex: the same quarter missing in 5 years");
  expect(e.text).toContain("the 10-K tags the year in a way the 10-Qs don't");
});

it("words a fiscal Q4 left out because a release proves another basis (239)", () => {
  const filings = [
    { accession_no: "0001628280-26-010153", role: "source" as const, form: "6-K", filed: "2026-02-20", filing_url: null },
    { accession_no: "0001628280-26-022120", role: "annual" as const, form: "40-F", filed: "2026-03-31", filing_url: null },
  ];
  const detail = { reason: "release_basis", missing_from: "2025-10-01", missing_to: "2025-12-31", tag: "ifrs-full:Revenue", ratio: 0.6598 };
  const e = explain(note("series_gap", detail, { severity: "info", period_end: "2025-12-31", filings }));
  expect(e.title).toBe("Revenue: fourth quarter left out");
  expect(e.text).toContain("from Oct 1, 2025 to Dec 31, 2025 would be the year in the 40-F filed Mar 31, 2026 less nine months");
  expect(e.text).toContain("but the 6-K filed Feb 20, 2026 prints the year and the quarter, which leave nine months 66% of the earlier release's");
  expect(e.text).not.toContain("same release");
  const other = explain(note("series_gap", { ...detail, basis_metric: "revenue" }, { metric: "net_income", filings }));
  expect(other.title).toBe("Net income: fourth quarter left out");
  expect(other.text).toContain("prints the year and the quarter of revenue");
  expect(other.text).toContain("This quarter's nine months come from the same release.");
});

it("words a fiscal Q4 left out because the year changed after its release (244)", () => {
  const filings = [
    { accession_no: "0000909037-24-000010", role: "source" as const, form: "6-K", filed: "2024-02-29", filing_url: null },
    { accession_no: "0000909037-24-000033", role: "annual" as const, form: "20-F", filed: "2024-04-30", filing_url: null },
  ];
  const detail = {
    reason: "release_basis", missing_from: "2023-10-01", missing_to: "2023-12-31",
    tag: "ifrs-full:ProfitLossAttributableToOwnersOfParent", year_change: -0.6021,
  };
  const e = explain(note("series_gap", detail, { severity: "info", metric: "net_income", period_end: "2023-12-31", filings }));
  expect(e.title).toBe("Net income: fourth quarter left out");
  expect(e.text).toContain("would be the year in the 20-F filed Apr 30, 2024 less nine months from an earlier results release");
  expect(e.text).toContain("but the 6-K filed Feb 29, 2024 prints the year and the quarter, on the nine months' basis, and its year isn't the annual report's");
  expect(e.text).toContain("the year changed after the release");
  expect(e.text).not.toContain("operations sold since");
  expect(e.text).not.toContain("%");
});

it("words a period left out for its sign (245)", () => {
  const filings = [{ accession_no: "0001171843-19-001915", role: "source" as const, form: "10-K", filed: "2019-03-22", filing_url: null }];
  const detail = {
    reason: "sign_slip", missing_from: "2017-01-01", missing_to: "2017-12-31", accession_no: "0001171843-19-001915",
    tag: "us-gaap:NetIncomeLoss", figures: 4,
  };
  const e = explain(note("series_gap", detail, { severity: "info", metric: "net_income", period_end: "2017-12-31", filings }));
  expect(e.title).toBe("Net income: left out, its sign in doubt");
  expect(e.text).toContain("give net income for Jan 1, 2017 to Dec 31, 2017 at one size with both signs (4 figures, the latest in the 10-K filed Mar 22, 2019)");
  expect(e.text).toContain("left out rather than guessed");
  const equity = explain(note("series_gap", { ...detail, missing_from: "2015-02-28", missing_to: "2015-02-28", figures: 2 },
    { metric: "stockholders_equity", period_end: "2015-02-28", filings }));
  expect(equity.text).toContain("stockholders' equity for Feb 28, 2015 at one size with both signs (2 figures,");
  const alone = explain(note("series_gap", { ...detail, missing_from: "2017-01-01", missing_to: "2017-03-31", figures: 1, twinned: false },
    { metric: "net_income", period_end: "2017-03-31", filings }));
  expect(alone.text).toContain(
    "The filings that give net income for Jan 1, 2017 to Mar 31, 2017 (the latest: the 10-K filed Mar 22, 2019) give other periods of it with the sign slipped");
  expect(alone.text).toContain("left out rather than trusted");
});

it("words a fiscal Q4 whose nine months a later filing recast again (264)", () => {
  const filings = [
    { accession_no: "0000773840-26-000143", role: "source" as const, form: "10-Q", filed: "2026-10-22", filing_url: null },
    { accession_no: "0000773840-26-000013", role: "annual" as const, form: "10-K", filed: "2026-02-17", filing_url: null },
  ];
  const detail = {
    reason: "recast_nine_months", missing_from: "2025-10-01", missing_to: "2025-12-31",
    tag: "us-gaap:CostOfGoodsAndServicesSold", accession_no: "0000773840-26-000143", annual_accession: "0000773840-26-000013",
  };
  const e = explain(note("series_gap", detail, { severity: "info", metric: "cost_of_revenue", period_end: "2025-12-31", filings }));
  expect(e.title).toBe("Cost of revenue: fourth quarter left out");
  expect(e.text).toContain("The quarter from Oct 1, 2025 to Dec 31, 2025 would be the year in the 10-K filed Feb 17, 2026 less the nine months before it");
  expect(e.text).toContain("the 10-Q filed Oct 22, 2026 recast the nine months again after the annual report");
  expect(e.text).toContain("left out rather than guessed");
  expect(e.text).not.toContain("No quarterly");
  expect(e.text).not.toContain("were filed before");
});

it("words a fiscal Q4 whose nine months were filed before the year's report, a reverse merger's (265)", () => {
  const filings = [
    { accession_no: "0001410578-23-002490", role: "source" as const, form: "10-Q", filed: "2023-11-14", filing_url: null },
    { accession_no: "0001213900-24-033052", role: "annual" as const, form: "10-K", filed: "2024-04-15", filing_url: null },
  ];
  const detail = {
    reason: "recast_nine_months", missing_from: "2022-10-01", missing_to: "2022-12-31",
    tag: "us-gaap:NetCashProvidedByUsedInInvestingActivitiesContinuingOperations",
    accession_no: "0001410578-23-002490", annual_accession: "0001213900-24-033052",
  };
  const e = explain(note("series_gap", detail, { severity: "info", metric: "investing_cash_flow", period_end: "2022-12-31", filings }));
  expect(e.title).toBe("Investing cash flow: fourth quarter left out");
  expect(e.text).toContain("The quarter from Oct 1, 2022 to Dec 31, 2022 would be the year in the 10-K filed Apr 15, 2024 less the nine months before it");
  expect(e.text).toContain("the nine months, in the 10-Q filed Nov 14, 2023, were filed before that annual report");
  expect(e.text).toContain("a reverse merger");
  expect(e.text).not.toContain("recast the nine months again");
  expect(e.text).toContain("left out rather than guessed");
});

it("words a balance sheet date whose equity is only the total with non-controlling interests (257)", () => {
  const filings = [{ accession_no: "0001404912-24-000019", role: "source" as const, form: "10-Q", filed: "2024-08-07", filing_url: null }];
  const detail = {
    reason: "equity_basis", missing_from: "2023-06-30", missing_to: "2023-06-30", accession_no: "0001404912-24-000019",
    tag: "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
  };
  const e = explain(note("series_gap", detail, { severity: "info", metric: "stockholders_equity", period_end: "2023-06-30", filings }));
  expect(e.title).toBe("Stockholders' equity: left out, only the total with non-controlling interests");
  expect(e.text).toContain("For Jun 30, 2023 the filings give only equity in total, non-controlling interests included (the latest: the 10-Q filed Aug 7, 2024)");
  expect(e.text).toContain("At the nearest dates the filings give both, the non-controlling interests are more than 5%");
  expect(e.text).toContain("left out rather than mixed");
  expect(e.text).not.toContain("would overstate");
  expect(e.text).not.toContain("No quarterly");
});

it("words a derived quarter its results release prints as another figure (248)", () => {
  const filings = [{ accession_no: "0001104659-17-011520", role: "source" as const, form: "6-K", filed: "2017-02-22", filing_url: null }];
  const detail = { tag: "us-gaap:OperatingIncomeLoss", factor: 0.7993, deviation: -0.2007, accession_no: "0001104659-17-011520", form: "6-K", filed: "2017-02-22", period_start: "2016-10-01", releases: 1 };
  const e = explain(note("release_quarter", detail, { metric: "operating_income", period_end: "2016-12-31", filings }));
  expect(e.title).toBe("Operating income: the results release prints another quarter");
  expect(e.text).toContain("The company's results release (the 6-K filed Feb 22, 2017) prints operating income for");
  expect(e.text).toContain("which is derived from the company's other reports; the figure shown is 1/1.3 of the printed one");
  expect(e.text).toContain("check the release");
  const sign = explain(note("release_quarter", { ...detail, factor: -4.36 }, { metric: "net_income" }));
  expect(sign.text).not.toContain("times the printed one");
  expect(sign.text).not.toContain("of the printed one");
});

it("words release net income left out on another basis than the years (240)", () => {
  const filings = [
    { accession_no: "0001628280-20-015001", role: "source" as const, form: "6-K", filed: "2020-10-28", filing_url: null },
    { accession_no: "0001628280-22-005943", role: "annual" as const, form: "40-F", filed: "2022-03-04", filing_url: null },
  ];
  const detail = {
    reason: "release_net_income", missing_from: "2020-07-01", missing_to: "2020-09-30", months: [3, 9], line: "owners",
    tag: "ifrs-full:ProfitLoss", evidence: "equity", share: 0.2028,
  };
  const e = explain(note("series_gap", detail, { severity: "info", metric: "net_income", period_end: "2020-09-30", filings }));
  expect(e.title).toBe("Net income: results release left out");
  expect(e.text).toContain("The 6-K filed Oct 28, 2020 gives net income for the quarter and the nine months to Sep 30, 2020 attributable to the company's owners");
  expect(e.text).toContain("(ifrs-full:ProfitLoss, in the 40-F filed Mar 4, 2022) is in total, non-controlling interests included");
  expect(e.text).toContain("their part of equity that year: 20%");
  expect(e.text).toContain("left out rather than converted");
  const total = explain(note("series_gap", { ...detail, line: "total", tag: "us-gaap:NetIncomeLoss", evidence: "net_income", share: 0.0794, months: [3] },
    { metric: "net_income", filings }));
  expect(total.text).toContain("for the quarter to Sep 30, 2020 in total, non-controlling interests included");
  expect(total.text).toContain("is the owners' share");
  expect(total.text).toContain("their part of net income that year: 8%");
  const q4 = explain(note("series_gap", {
    ...detail, missing_from: "2020-10-01", missing_to: "2020-12-31", months: undefined, derived: true, of_months: 12, less_months: 9,
  }, { metric: "net_income", period_end: "2020-12-31", filings }));
  expect(q4.title).toBe("Net income: fourth quarter left out");
  expect(q4.text).toContain(
    "from Oct 1, 2020 to Dec 31, 2020 would be the year in the 40-F filed Mar 4, 2022 (ifrs-full:ProfitLoss) less the nine months from the 6-K filed Oct 28, 2020");
  expect(q4.text).toContain("the year is shown as stated");
  const q2 = explain(note("series_gap", {
    ...detail, line: "total", missing_from: "2024-04-01", missing_to: "2024-06-30", months: undefined, derived: true, of_months: 6, less_months: 3,
  }, { metric: "net_income", period_end: "2024-06-30", filings }));
  expect(q2.title).toBe("Net income: quarter left out");
  expect(q2.text).toContain("would be the six months in the 40-F filed Mar 4, 2022 (ifrs-full:ProfitLoss) less the quarter from the 6-K");
  expect(q2.text).toContain("the longer period is shown as filed");
  const q4of3 = explain(note("series_gap", {
    ...detail, missing_from: "2022-01-01", missing_to: "2022-03-31", months: undefined, derived: true, of_months: 12, less_months: 3,
    share: 1.4,
  }, { metric: "net_income", period_end: "2022-03-31", filings }));
  expect(q4of3.title).toBe("Net income: fourth quarter left out");
  expect(q4of3.text).toContain("less its three quarters, one of them the quarter from the 6-K filed Oct 28, 2020");
  expect(q4of3.text).toContain("(that year its equity in total and the owners' share differ in sign)");
});

it("says a computed gross profit is revenue less cost", () => {
  const e = explain(note("derived_quarters", { quarters: 12, first_period_end: "2023-12-31", latest_period_end: "2026-09-30", computed: true }, { metric: "gross_profit" }));
  expect(e.title).toBe("Gross profit: revenue less cost of revenue");
  expect(e.text).toContain("the filing prints no gross profit");
});

describe("ranked and grouped notes (M2)", () => {
  it("says where else a grouped series was found", () => {
    const e = explain(note("segment_sum_product_service", { axis: "product_service", members: 6, deviation: 1, repeats: 24, first_period_end: "2021-03-31", last_period_end: "2026-06-30" }));
    expect(e.title).toBe("Revenue: products and services don't add up (24 periods)");
    expect(e.text).toContain("The same check found this in 24 periods, from Mar 31, 2021 to Jun 30, 2026; this is the newest.");
  });

  it("leaves a single finding's words alone", () => {
    expect(explain(note("outlier", { vs_neighbours: 12.5, repeats: 1 })).title).toBe("Revenue: one-quarter spike");
  });

  it("reads a note without a rank, from an older API, as a plain note", () => {
    expect(rankOf(note("outlier"))).toBe("note");
    expect(rankOf(note("outlier", {}, { rank: "minor" }))).toBe("minor");
  });

  it("puts the group with what needs attention first, whatever its date", () => {
    const groups = groupNotes([
      note("restatement", {}, { date: "2026-10-30", rank: "minor" }),
      note("impossible_value", { rule: "negative" }, { date: "2025-03-31", rank: "attention" }),
    ]);
    expect(groups.map((g) => g.key)).toEqual(["values", "restated"]);
  });

  it("summarises by rank, and says nothing from an older API", () => {
    expect(summaryText({ attention: 1, note: 3, minor: 40, findings: 312 })).toBe(
      "1 needs attention, 3 are worth a look and 40 are minor or old. The 44 notes gather 312 findings of the nightly data checks: a note is one check's findings across periods.");
    expect(summaryText({ attention: 0, note: 0, minor: 2, findings: 5 })).toBe(
      "Nothing needs attention and 2 are minor or old. The 2 notes gather 5 findings of the nightly data checks: a note is one check's findings across periods.");
    expect(summaryText(undefined)).toBeNull();
  });

  it("words a stock compensation benefit and debt parts in the wrong scale (050)", () => {
    const benefit = explain(note("sign_flip", { rule: "benefit" }, { metric: "stock_based_compensation", severity: "info" }));
    expect(benefit.title).toBe("Stock based compensation: a benefit this quarter");
    expect(benefit.text).toContain("isn't a slip");
    const parts = explain(note("mistagged_fact", { rule: "debt_parts_scale", form: "10-K", filed: "2020-03-11", factor: 1000 }, { metric: "long_term_debt_current", period_end: "2019-12-31" }));
    expect(parts.title).toBe("Debt: left out, parts in the wrong scale");
    expect(parts.text).toContain("add up to 1,000 times the total debt");
    const eps = explain(note("impossible_value", { rule: "scale" }, { metric: "eps_basic", period_end: "2026-06-30", severity: "error" }));
    expect(eps.title).toBe("EPS (basic): net income per share at another scale");
    expect(eps.text).toContain("one of the three is a scale slip");
    expect(eps.text).toContain("or about a thousandth (or a millionth) of it");
    const slip = explain(note("impossible_value", { rule: "cash > cash_and_restricted_cash", accession_no: "0001855644-26-000006" }, { metric: "cash_and_restricted_cash", period_end: "2026-06-30", severity: "error" }));
    expect(slip.title).toBe("Cash exceeds cash and restricted cash");
    expect(slip.text).toContain("scale slip");
    const apart = explain(note("impossible_value", { rule: "cash > cash_and_restricted_cash" }, { metric: "cash_and_restricted_cash", period_end: "2025-12-31", severity: "warning" }));
    expect(apart.text).toContain("different filings");
    expect(apart.text).not.toContain("tagged wrongly");
    const minimum = explain(note("mistagged_fact", { rule: "regulatory_threshold", form: "10-Q", filed: "2022-08-08", tag: "CommonEquityTierOneCapitalRatio" }, { metric: "cet1_ratio", period_end: "2022-06-30" }));
    expect(minimum.title).toBe("CET1 ratio: left out, a regulatory minimum");
    expect(minimum.text).toContain("10-Q filed Aug 8, 2022");
    expect(minimum.text).toContain("not the bank's own ratio");
  });
});

describe("203: the newest quarter, EPS pairs and gross profit", () => {
  it("words the latest quarter against the two before it, either way", () => {
    // Guided Therapeutics' shares outstanding at 2026-09-30: 98,188 after 96,537,000
    const down = explain(note("outlier", { vs_neighbours: 0.0010171, rule: "scale", side: "before" }, { metric: "shares_outstanding", period_end: "2026-09-30" }));
    expect(down.title).toBe("Shares outstanding: the latest quarter at another scale");
    expect(down.text).toContain("about a thousandth of the two quarters before it");
    // Geron's weighted shares: 672,293,000 after 670,696 and 669,375 (the two before slipped)
    const up = explain(note("outlier", { vs_neighbours: 1002.38, rule: "scale", side: "before" }, { metric: "weighted_shares_basic", period_end: "2026-09-30" }));
    expect(up.text).toContain("about a thousand times the two quarters before it");
    expect(up.text).toContain("one side is a scale slip");
  });
  it("words an EPS pair from two filings and diluted above basic", () => {
    // PAVmed's Q3 2025: diluted -0.29 (the quarter's 10-Q) beside basic -8.81 (restated a year on)
    const basis = explain(note("impossible_value", { rule: "basis", factor: 0.0329 }, { metric: "eps_diluted", period_end: "2025-09-30" }));
    expect(basis.title).toBe("EPS (diluted): from an earlier filing than basic EPS");
    expect(basis.text).toContain("30.4 times smaller than the basic EPS a later filing gives");
    const own = explain(note("impossible_value", { rule: "eps_diluted > eps_basic" }, { metric: "eps_diluted", period_end: "2026-06-30", severity: "info" }));
    expect(own.title).toBe("Diluted EPS above basic, as filed");
    expect(own.text).toContain("opposite signs");
    const two = explain(note("impossible_value", { rule: "eps_diluted > eps_basic" }, { metric: "eps_diluted", period_end: "2026-03-31" }));
    expect(two.title).toBe("Diluted EPS above basic, from two filings");
  });
  it("words a quarter's line on another basis than its revenue (Accendra's, Array's)", () => {
    // Accendra's Q1 2025: gross profit from the original 10-Q, whose revenue is 3.9 times the
    // recast 10-Q's served beside it
    const gp = explain(note("impossible_value", { rule: "revenue_basis", witness: "revenue", factor: 3.9058 }, { metric: "gross_profit", period_end: "2025-03-31" }));
    expect(gp.title).toBe("Gross profit: on another basis than revenue");
    expect(gp.text).toContain("the filing gross profit comes from gives revenue 3.91 times the figure shown");
    expect(gp.text).toContain("no margin is shown on them");
    // the other way round: revenue's filing gives the line at a fraction of the one shown
    const oi = explain(note("impossible_value", { rule: "revenue_basis", witness: "line", factor: 0.25 }, { metric: "operating_income", period_end: "2025-03-31" }));
    expect(oi.text).toContain("the filing revenue comes from gives operating income 25% of the figure shown");
  });
  it("words gross profit that isn't revenue less cost of revenue (LendingTree's segment profit)", () => {
    const g = explain(note("impossible_value", { rule: "gross_identity", factor: 0.2896 }, { metric: "gross_profit", period_end: "2026-09-30" }));
    expect(g.title).toBe("Gross profit isn't revenue less cost of revenue");
    expect(g.text).toContain("gross profit is 29% of revenue less cost of revenue");
    expect(g.title).not.toContain(">");
  });
});

describe("072: checks that say what they mean", () => {
  it("words a tag disagreement by its rule, with both tags and their ratio, never a figure", () => {
    const filed = { form: "10-Q", filed: "2026-08-14", accession_no: "x" };
    const scale = explain(note("tag_disagreement", { rule: "scale", tag: "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
      other_tag: "CashAndCashEquivalentsAtCarryingValue", factor: 1000, ...filed }));
    expect(scale.title).toBe("Revenue: one figure in two scales");
    expect(scale.text).toContain("The 10-Q filed Aug 14, 2026 tags revenue for the period ending Mar 29, 2025");
    expect(scale.text).toContain("1,000 times the first");
    const part = explain(note("tag_disagreement", { rule: "total_below_part", tag: "ReceivablesNetCurrent",
      other_tag: "AccountsReceivableNetCurrent", factor: 9.2356 }));
    expect(part.title).toBe("Revenue: a total smaller than its own part");
    expect(part.text).toContain("a part of that line (AccountsReceivableNetCurrent) at 9.2 times it");
    const same = explain(note("tag_disagreement", { rule: "same_line", tag: "EarningsPerShareBasic",
      other_tag: "EarningsPerShareBasicAndDiluted", factor: 0.001 }));
    expect(same.title).toBe("Revenue: two tags of one line disagree");
    expect(same.text).toContain("one 1/1,000 of the other");
    expect(groupNotes([note("tag_disagreement")])[0]!.key).toBe("values");
  });

  it("075: shows the two figures the API read for this reader, each as the filing states it", () => {
    const d = { rule: "scale", tag: "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
      other_tag: "CashAndCashEquivalentsAtCarryingValue", factor: 1000, form: "10-Q", filed: "2026-05-12",
      accession_no: "x", figures: [
        { tag: "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", value: "205134", unit: "USD" },
        { tag: "CashAndCashEquivalentsAtCarryingValue", value: "205134000", unit: "USD" }] };
    const e = explain(note("tag_disagreement", d, { metric: "cash" }));
    expect(e.title).toBe("Cash: one figure in two scales");
    expect(e.text).toContain("The 10-Q filed May 12, 2026 gives cash for the period ending Mar 29, 2025 as " +
      "$205,134 in one place and $205,134,000 in another (1,000 times apart): the same figure in two scales");
    expect(e.figures).toEqual([
      { text: "$205,134", tag: "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents" },
      { text: "$205,134,000", tag: "CashAndCashEquivalentsAtCarryingValue" }]);
    // in another currency, in its own
    const eur = explain(note("tag_disagreement", { ...d, figures: d.figures.map((f) => ({ ...f, unit: "EUR" })) }));
    expect(eur.text).toContain("€205,134 in one place and €205,134,000 in another");
    // corrected since the check ran: no figures, and says so
    const gone = explain(note("tag_disagreement", { ...d, figures: undefined, corrected: true }));
    expect(gone.title).toBe("Revenue: two tags disagreed, since corrected");
    expect(gone.text).toContain("Its figures have been corrected or reloaded since");
    expect(gone.figures).toBeUndefined();
    // an older API sends no figures: the tags-only wording
    expect(explain(note("tag_disagreement", { ...d, figures: undefined })).text).toContain("1,000 times the first");
  });

  it("says a swing on a lumpy line is usually real, and a year's restatement explains its quarters", () => {
    const lumpy = explain(note("outlier", { vs_neighbours: 42, rule: "lumpy" }, { severity: "info" }));
    expect(lumpy.title).toBe("Revenue: a large swing");
    expect(lumpy.text).toContain("is usually real");
    const year = explain(note("annual_sum", { deviation: 0.08, restated: "year" }, { severity: "info" }));
    expect(year.title).toBe("Revenue: quarters differ from a restated year");
    expect(year.text).toContain("the restatement is the difference, not an error");
    const quarter = explain(note("annual_sum", { deviation: 0.08, restated: "quarter" }, { severity: "info" }));
    expect(quarter.text).toContain("One of the year's quarters was restated");
  });
});

describe("a fiscal year change the labels don't follow (223)", () => {
  // the Query API's notes for gold.fiscal_year_changes' rows as recorded on hermes (2026-12-04)
  const l3harris = note("fiscal_year_changed", {
    old_end: "0628", new_end: "0103", current_end: "0102", old_first_period_end: "1994-06-30",
    old_period_end: "2019-06-28", old_form: "10-K", old_reports: 26, new_period_end: "2020-01-03", new_form: "10-KT",
    transition_period_end: "2020-01-03", transition_form: "10-KT", quarters_before: 46,
    example_period_end: "2018-12-28", example_fiscal_year: 2018,
  }, {
    company_id: "0000202058", severity: "info", metric: null, period_end: "2020-01-03", date: "2020-01-03", rank: "note",
    filings: [
      { role: "transition", accession_no: "0000202058-20-000011", form: "10-KT", filed: "2020-03-03", filing_url: "https://www.sec.gov/Archives/edgar/data/202058/000020205820000011/" },
      { role: "old_end", accession_no: "0000202058-19-000090", form: "10-K", filed: "2019-08-22", filing_url: "https://www.sec.gov/Archives/edgar/data/202058/000020205819000090/" },
    ],
  });
  const hrb = note("fiscal_year_changed", {
    old_end: "0430", new_end: "0630", current_end: "0630", old_first_period_end: "1994-04-30",
    old_period_end: "2021-04-30", old_form: "10-K", old_reports: 28, new_period_end: "2022-06-30", new_form: "10-K",
    transition_period_end: "2021-06-30", transition_form: "10-QT", quarters_before: 60,
    example_period_end: null, example_fiscal_year: null,
  }, { company_id: "0000012659", severity: "info", metric: null, period_end: "2022-06-30", date: "2022-06-30", rank: "note" });

  it("says the old and new ends, the transition report and what the labels make of the years before", () => {
    const e = explain(l3harris);
    expect(e.title).toBe("Fiscal year end changed");
    expect(e.text).toBe(
      "Its fiscal years ended around Jun 28 until the 10-K for the year ended Jun 28, 2019; its transition report, " +
      "the 10-KT for the period ended Jan 3, 2020, moved the year end to around Jan 3. " +
      "Fiscal years and quarters here are labelled by its current year end, so before the change they aren't the years and quarters it reported: " +
      "\"FY2018\" here is the four quarters to Dec 28, 2018, while its fiscal years then ended around Jun 28. " +
      "Compare those figures with its filings by period end, not by fiscal label.");
    expect(noteWhen(l3harris)).toBe("Jan 3, 2020");
  });

  it("names a transition report apart from the first year on the new end, and says when no year has a column", () => {
    const { text } = explain(hrb);
    expect(text).toContain("until the 10-K for the year ended Apr 30, 2021, and around Jun 30 from the 10-K for the year ended Jun 30, 2022. " +
      "The transition report, the 10-QT for the period ended Jun 30, 2021, covers the months between.");
    expect(text).toContain("None of its quarters before the change ends where a fiscal Q4 does today, so those years have no annual column here.");
    expect(text).not.toContain("FY");
  });

  it("never trusts the detail's types, and an older note without a transition says none", () => {
    const odd = explain(note("fiscal_year_changed", { old_end: "1399", new_end: "<b>", old_form: "10-K", old_period_end: "2019-06-28",
      new_form: "10-K", new_period_end: "2020-12-31", example_fiscal_year: "2018", example_period_end: "2018-12-28" }));
    expect(odd.text).toContain("ended around another date until the 10-K for the year ended Jun 28, 2019, and around another date from the 10-K for the year ended Dec 31, 2020. ");
    expect(odd.text).not.toContain("transition");
    expect(odd.text).not.toContain("FY2018");
    expect(odd.text).toContain("aren't the years and quarters it reported. Compare those figures");
  });

  it("words one report on the old end as that year, not years", () => {
    // Concrete Pumping: its SPAC's 10-K for 2017, the 10-KT to Dec 5, 2018, then October years
    const { text } = explain(note("fiscal_year_changed", {
      old_end: "1231", new_end: "1031", old_reports: 1, old_form: "10-K", old_period_end: "2017-12-31",
      new_form: "10-K", new_period_end: "2019-10-31", transition_form: "10-KT", transition_period_end: "2018-12-05", quarters_before: 6,
    }));
    expect(text).toMatch(/^Its year end was around Dec 31 in the 10-K for the year ended Dec 31, 2017, and around Oct 31 from the 10-K for the year ended Oct 31, 2019\. The transition report, the 10-KT for the period ended Dec 5, 2018, covers the months between\. /);
  });

  it("files it under its own group and labels its filings", () => {
    expect(groupNotes([l3harris, note("restatement")]).map((g) => g.key).sort()).toEqual(["fiscal_year", "restated"]);
    expect(l3harris.filings.map((f) => ROLE_LABEL[f.role])).toEqual(["transition report", "last on the old year end"]);
    expect(ROLE_LABEL.new_end).toBe("first on the new year end");
  });
});

describe("inflation accounting: figures in a later measuring unit (243)", () => {
  // the Query API's notes for Edenor (ARS) as hermes holds it on 2026-12-05: the company's
  // gold.measuring_unit_companies row, a restatement ops.check_financials found (every 2024 balance
  // in the 2025 20-F x1.3155) and the Q4 2024 revenue 243 leaves out
  const edenor = { company_id: "0001395213" };
  const unit = note("measuring_unit", {
    currency: "ARS", applies_from: "2018-07-01",
    basis: "Argentina's economy hyperinflationary under IAS 29 for reporting periods ending on or after 1 July 2018",
    first_period_end: "2015-12-31", last_period_end: "2026-09-30",
  }, { ...edenor, severity: "info", metric: null, period_end: "2026-09-30", date: "2026-09-30", rank: "note", filings: [] });
  const restated = note("restatement", {
    original_accession: "0001292814-25-001581", original_filed: "2025-04-22",
    restated_accession: "0001292814-26-002270", restated_filed: "2026-04-15", change: 0.3155, measuring_unit: "ARS",
  }, {
    ...edenor, severity: "info", metric: "cash", period_end: "2024-12-31", date: "2026-04-15", rank: "minor",
    filings: [
      { role: "original", accession_no: "0001292814-25-001581", form: "20-F", filed: "2025-04-22", filing_url: null },
      { role: "restated", accession_no: "0001292814-26-002270", form: "20-F", filed: "2026-04-15", filing_url: null },
    ],
  });
  const gap = note("series_gap", {
    reason: "measuring_unit", missing_from: "2024-10-01", missing_to: "2024-12-31", currency: "ARS",
    accession_no: "0001292814-25-001581", quarter_accessions: ["0001292814-24-004162"],
  }, {
    ...edenor, severity: "info", metric: "revenue", period_end: "2024-12-31", date: "2024-12-31",
    filings: [
      { role: "source", accession_no: "0001292814-25-001581", form: "20-F", filed: "2025-04-22", filing_url: null },
      { role: "quarter", accession_no: "0001292814-24-004162", form: "6-K", filed: "2024-11-12", filing_url: null },
    ],
  });

  it("says the currency, the day and what is left out, in its own group", () => {
    const e = explain(unit);
    expect(e.title).toBe("Inflation-adjusted figures");
    expect(e.text).toBe(
      "It reports in Argentine pesos, and from Jul 1, 2018 IAS 29, hyperinflation accounting applies to them: each annual or interim report states its figures, " +
      "earlier periods' included, in the purchasing power of Argentine pesos at its own period end. So two filings' figures for the same period differ, and figures " +
      "from two filings aren't in one unit. Each figure here is as its filing states it, and nothing is made from two filings' figures: a fourth quarter as the year " +
      "less nine months, a twelve-month total, a growth rate or a ratio across them is left out. This applies to its figures from Dec 31, 2015 to Sep 30, 2026; " +
      "compare figures from the same filing.");
    expect(groupNotes([unit, restated, gap]).map((g) => g.key).sort()).toEqual(["measuring_unit", "periods", "restated"]);
    expect(rankOf(unit)).toBe("note");
  });

  it("words a restatement into a later measuring unit as inflation, not a correction", () => {
    const e = explain(restated);
    expect(e.title).toBe("Cash restated for inflation");
    expect(e.text).toContain("changed by +32% in the 20-F filed Apr 15, 2026, which states Argentine pesos in their purchasing power at its own period end");
    expect(e.text).toContain("That's the currency's inflation between the two filings' period ends, not a correction.");
    expect(explain(note("restatement", { change: 0.3155 })).title).toBe("Revenue restated");
  });

  it("words a quarter left out for its measuring units, naming both filings", () => {
    const e = explain(gap);
    expect(e.title).toBe("Revenue: quarter left out");
    expect(e.text).toBe(
      "The quarter from Oct 1, 2024 to Dec 31, 2024 would be made from figures in the 20-F filed Apr 22, 2025 and the 6-K filed Nov 12, 2024, " +
      "which state Argentine pesos at different dates' purchasing power (IAS 29, hyperinflation accounting), so their difference isn't the quarter. " +
      "It's left out rather than mixed; each filing's own figures are shown as stated.");
    const lira = explain(note("series_gap", { reason: "measuring_unit", currency: "TRY" }, {
      filings: [{ role: "quarter", accession_no: "a", form: "6-K", filed: null, filing_url: null },
        { role: "quarter", accession_no: "b", form: "6-K", filed: null, filing_url: null }],
    }));
    expect(lira.text).toContain("and 2 earlier filings, which state Turkish lira");
    expect(explain(note("measuring_unit", { currency: "<b>" })).text).toContain("It reports in <b>,");
  });
});

it("words a scale slip a later filing restated (251)", () => {
  const filings = [
    { accession_no: "0001144204-12-029143", role: "original" as const, form: "10-Q", filed: "2012-05-14", filing_url: null },
    { accession_no: "0001571049-15-002039", role: "restated" as const, form: "10-K", filed: "2015-03-27", filing_url: null },
  ];
  const detail = { change: -0.999, rule: "scale", vs_median: 0.0011, original_filed: "2012-05-14", restated_filed: "2015-03-27",
    original_accession: "0001144204-12-029143", restated_accession: "0001571049-15-002039" };
  const r = explain(note("restatement", detail, { metric: "net_income", period_end: "2012-03-31", filings }));
  expect(r.title).toBe("Net income: restated to another scale");
  expect(r.text).toContain("changed by a factor of a thousand");
  expect(r.text).toContain("about a thousand times smaller than the company's other quarters");
  expect(r.text).not.toContain("730");
  const plain = explain(note("restatement", { change: 0.05 }, { metric: "net_income" }));
  expect(plain.title).toBe("Net income restated");
});

it("words a quarter derived across a scale slip (251)", () => {
  const a = explain(note("outlier", { rule: "scale", side: "absorbed", slipped: "2023-03-31", vs_median: 2.6063 }, { metric: "capex", period_end: "2023-06-30" }));
  expect(a.title).toBe("Capex: derived across a scale slip");
  expect(a.text).toContain("the quarter ending Mar 31, 2023, from the same filing, is at another scale");
  expect(a.text).toContain("about 2.6 times its usual size");
});

it("words income tax its quarter's arithmetic denies (251)", () => {
  const tax = explain(note("sign_flip", { rule: "arithmetic", tag: "us-gaap:IncomeTaxExpenseBenefit" }, { metric: "income_tax", period_end: "2023-06-30" }));
  expect(tax.title).toBe("Income tax: the sign its quarter denies");
  expect(tax.text).toContain("pretax income plus it gives net income exactly");
});

it("words EPS above net income per share (251)", () => {
  const eps = explain(note("impossible_value", { rule: "eps_above", factor: 1.7222 }, { metric: "eps_diluted", period_end: "2026-03-31" }));
  expect(eps.title).toBe("EPS (diluted) above net income per share");
  expect(eps.text).toContain("1.72 times net income over the quarter's share count");
  expect(eps.text).toContain("net investment income per share");
});

it("words operating income above revenue (251)", () => {
  const oi = explain(note("impossible_value", { rule: "operating_income > revenue", factor: 10.8817 }, { metric: "operating_income", period_end: "2024-06-30" }));
  expect(oi.title).toBe("Operating income above revenue");
  expect(oi.text).toContain("operating income is 10.9 times revenue");
  expect(oi.text).not.toContain("can't be right; one of them");
});

it("words a sign slip a later filing restated (251)", () => {
  const sign = explain(note("restatement", { change: 2, rule: "sign", original_filed: "2015-05-12", restated_filed: "2017-03-15" }, { metric: "operating_income", period_end: "2015-03-31" }));
  expect(sign.title).toBe("Operating income: restated to the other sign");
  expect(sign.text).toContain("gives it at the same size with the other sign, and the quarter's own pretax (or net) income has the first sign");
});
