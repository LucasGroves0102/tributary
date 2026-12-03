import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { ACC, fin, NVDA, nvdaRow } from "../fixtures";
import PS_ANNUAL from "./fixtures/nvda-per-share-annual.json";
import PS_ANNUAL_FILED from "./fixtures/nvda-per-share-annual-filed.json";
import PS_QUARTER from "./fixtures/nvda-per-share-quarter.json";
import PS_TTM from "./fixtures/nvda-per-share-ttm.json";
import type { PerShare, Recap, RecapValue, SegmentRow } from "../types";
import {
  eightKItems,
  epsStat,
  howFiled,
  statFiled,
  figuresBehind,
  FINANCE_ARMS,
  financeArmNote,
  filingHeadings,
  fiscalYear,
  parsedNote,
  financialsCsv,
  filterChips,
  formMatches,
  formsOf,
  header,
  foreignReport,
  keyStats,
  metricTable,
  RATIOS,
  recapAccession,
  recapRows,
  segmentTables,
  STATEMENTS,
  BANK_STATEMENTS,
  NO_DEBT_TAG,
  opensIntoParts,
  listingLine,
  perShareTitle,
  withAnnualPerShare,
  withBridges,
  withPerShare,
  yearStory,
} from "./data";
import { rowCard, rowMark } from "./sources";
import { cellLinks, cellMark } from "./Tables";

describe("the header's listing line", () => {
  it("names the main ticker and counts the rest, whose tickers go in the hover", () => {
    expect(listingLine(["JPM", "JPM-PC", "JPM-PD", "VYLD"], ["NYSE"])).toEqual({
      text: "JPM on NYSE, and 3 other share classes or notes",
      more: "Also listed: JPM-PC, JPM-PD, VYLD",
    });
    expect(listingLine(["NVDA"], ["Nasdaq"])).toEqual({ text: "NVDA on Nasdaq", more: null });
    expect(listingLine([], [])).toEqual({ text: "", more: null });
  });
});

const SRC = { period_end: "2026-07-26", accession_no: ACC, form: "10-Q", filed: "2026-08-26" };

describe("header and key stats", () => {
  it("label every value with its period and source", () => {
    const stats = keyStats(nvdaRow());
    const by = (l: string) => stats.find((s) => s.label === l)!;
    expect(by("Revenue")).toMatchObject({ text: "$165.2B", period: "TTM to Jul 26, 2026" });
    expect(by("Revenue")!.title).toContain(`Source: 10-Q filed Aug 26, 2026, ${ACC}`);
    expect(by("Revenue growth")).toMatchObject({ text: "+69.0%", period: "TTM vs prior TTM, to Jul 26, 2026" });
    expect(by("EPS (diluted)")).toMatchObject({ text: "$1.08", period: "quarter to Jul 26, 2026" });
    expect(by("Cash")).toMatchObject({ period: "at Jul 26, 2026" });
    expect(by("Return on equity")).toMatchObject({ text: "—", period: "not reported" });
  });

  it("an old figure (035) is not the company's current one: not reported since its date, the figure in the hover", () => {
    // Deckers: net debt last tagged at Sep 30, 2014, debt-free since (analyst test 4, finding 2)
    const old = { period_end: "2014-09-30", accession_no: "0000910521-14-000040", form: "10-Q", filed: "2014-11-07" };
    const stats = keyStats(nvdaRow({
      latest_period: "2026-09-30",
      values: { net_debt_q: "-63097000", debt_to_equity_q: "0.0575" },
      sources: { net_debt_q: old, debt_to_equity_q: old },
      readings: { net_debt_q: { status: "old" }, debt_to_equity_q: { status: "old" } },
    }));
    const net = stats.find((s) => s.key === "net_debt_q")!;
    expect(net).toMatchObject({ label: "Net debt", text: "—", value: null, old: true, period: "not reported since Sep 30, 2014" });
    expect(net.title).toContain("The last figure on file, −$63.10M");
    expect(net.title).toContain("latest period is Sep 30, 2026");
    expect(stats.find((s) => s.key === "debt_to_equity_q")).toMatchObject({ text: "—", period: "not reported since Sep 30, 2014" });
  });

  it("names the company from public metadata", () => {
    expect(header(nvdaRow())).toEqual({
      name: "Nvidia", tickers: ["NVDA"], exchanges: ["Nasdaq"], industry: "Semiconductors & Related Devices",
      sic: "3674", fye: "January", filer: "Large accelerated", state: "DE", currency: null,
    });
  });

  it("a foreign private issuer is told apart by its figures' forms (analyst test 4: Birkenstock)", () => {
    const f20 = { ...SRC, form: "20-F" };
    const k6 = { ...SRC, form: "6-K" };
    expect(foreignReport(nvdaRow({ sources: { revenue_ttm: f20, revenue_q: k6 } }))).toBe("20-F");
    expect(foreignReport(nvdaRow({ sources: { revenue_ttm: { ...SRC, form: "40-F/A" } } }))).toBe("40-F");
    expect(foreignReport(nvdaRow({ sources: { revenue_q: k6 } }))).toBe("20-F or 40-F");
    // any 10-K or 10-Q figure: a US filer, whatever else it has filed
    expect(foreignReport(nvdaRow({ sources: { revenue_ttm: f20, revenue_q: SRC } }))).toBeNull();
    expect(foreignReport(nvdaRow())).toBeNull();
    expect(foreignReport(nvdaRow({ sources: {} }))).toBeNull();
  });

  it("recaps a 10-Q or 10-K, or a foreign filer's 6-K (165), never a 20-F's year", () => {
    expect(recapAccession(nvdaRow())).toBe(ACC);
    expect(recapAccession(nvdaRow({ sources: { revenue_q: { ...SRC, form: "6-K" } } }))).toBe(ACC);
    expect(recapAccession(nvdaRow({ sources: { revenue_q: { ...SRC, form: "20-F" } } }))).toBeNull();
    expect(recapAccession(nvdaRow({ sources: { revenue_q: { ...SRC, form: "8-K" } } }))).toBeNull();
    expect(recapAccession(nvdaRow({ sources: {} }))).toBeNull();
  });
});

describe("a figure read from a 6-K results release's table (165)", () => {
  const cell = { section: "EX-99.1", table: 0, row: 1, column: 1 };
  const release = fin("revenue", "2026-09-30", "1494243000000", "FY2026 Q3", {
    unit: "TWD", citation: { accession_no: ACC, form: "6-K", filed: "2026-10-15", xbrl_tag: "release:EX-99.1/0/1/1", source_accessions: [ACC],
      filing_url: null, release: cell } });

  it("carries no tick: the source card says it is from the press release, where, and opens the release", () => {
    expect(rowMark(release)).toBeNull();
    expect(rowMark(fin("revenue", "2026-07-26", "1", "FY2027 Q2"))).toBe("ok");
    // a derived figure stays derived, whatever it was worked out from
    expect(rowMark({ ...release, value_source: "derived" })).toBe("d");
    const card = rowCard(release, "Revenue", NVDA);
    expect([card.mark, card.words]).toEqual([null, "from the press release"]);
    expect(card.where).toEqual(["6-K filed Oct 15, 2026", "EX-99.1, table 1, row 2"]);
    expect(card.reader).toEqual({ href: `#/filing/${NVDA}/${ACC}/EX-99.1`, label: "Open the 6-K at its press release" });
    expect(card.value).toBe("TWD\u00a01,494,243\u00a0million");
  });

  it("in a statement: no mark, and its links open the release", () => {
    const table = metricTable([release], [["revenue", "Revenue", "usd"]], "q");
    const c = table.rows[0]!.cells[0]!;
    expect(c.source?.release).toEqual(cell);
    expect(cellMark(c)).toBeNull();
    expect(cellLinks(c, NVDA).reader).toBe(`#/filing/${NVDA}/${ACC}/EX-99.1`);
    // an XBRL figure's cell keeps its key and its tick
    const xbrl = metricTable([fin("revenue", "2026-07-26", "1", "FY2027 Q2")], [["revenue", "Revenue", "usd"]], "q").rows[0]!.cells[0]!;
    expect(xbrl.source && "release" in xbrl.source).toBe(false);
    expect(cellMark(xbrl)).toBe("ok");
  });
});

describe("168: a figure's printed line", () => {
  const line = { status: "agrees" as const, section_key: "I-1", char_start: 5455, char_end: 5461 };
  const row = fin("revenue", "2026-07-26", "96221000000", "FY2027 Q2");
  const lined = { ...row, citation: { ...row.citation, line } };

  it("its card opens the reader at the line, framed and ticked; without one, at the statements", () => {
    expect(rowCard(lined, "Revenue", NVDA).reader).toEqual({
      href: `#/filing/${NVDA}/${ACC}/I-1?at=5455&to=5461&fig=agrees`, label: "Open the 10-Q at this line" });
    expect(rowCard(row, "Revenue", NVDA).reader?.label).toBe("Open the 10-Q at its statements");
    // a line the gate found but no section holds: the statements, as before
    const outside = { ...row, citation: { ...row.citation, line: { status: "agrees" as const } } };
    expect(rowCard(outside, "Revenue", NVDA).reader?.label).toBe("Open the 10-Q at its statements");
  });

  it("a statement cell links to it; a figure its filing prints otherwise carries no tick and says so", () => {
    const c = metricTable([lined], [["revenue", "Revenue", "usd"]], "q").rows[0]!.cells[0]!;
    expect(cellLinks(c, NVDA)).toMatchObject({ reader: `#/filing/${NVDA}/${ACC}/I-1?at=5455&to=5461&fig=agrees`, line: true });
    expect(cellMark(c)).toBe("ok");
    const differs = { ...row, citation: { ...row.citation, line: { ...line, status: "disagrees" as const } } };
    expect(rowMark(differs)).toBeNull();
    expect(rowCard(differs, "Revenue", NVDA).note).toMatch(/prints another number/);
    const d = metricTable([differs], [["revenue", "Revenue", "usd"]], "q").rows[0]!.cells[0]!;
    expect(cellMark(d)).toBeNull();
    expect(cellLinks(d, NVDA).reader).toContain("fig=disagrees");
  });
});

describe("a restated figure (point in time, query_api/point_in_time.py)", () => {
  it("is marked, its hover giving the first figure, its filing, the day and what changed it", () => {
    const now = { ...fin("net_income", "2025-01-31", "-88252000", "FY2025 Q4"),
      original: { value: "-92282000", xbrl_tag: "us-gaap:NetIncomeLoss", accession_no: "0001535527-25-000008",
        form: "10-K", filed: "2025-03-10", known_from: "2025-03-10", filing_url: null, kind: "same_line" as const } };
    const t = metricTable([now, fin("revenue", "2025-01-31", "1058541000", "FY2025 Q4")], STATEMENTS.is.rows, "q");
    const net = t.rows.find((r) => r.metric === "net_income")!.cells[0]!;
    expect(net.restated).toBe("Restated: first reported as −$92.28M in the 10-K filed Mar 10, 2025 " +
      "(0001535527-25-000008); the company restated it since.");
    expect(net.title).toContain(net.restated!);
    expect(net.text).toBe("−$88.25M"); // the figure stays the cell's text
    expect(t.rows.find((r) => r.metric === "revenue")!.cells[0]!.restated).toBeUndefined();
  });
});

describe("a company reporting in euros (migration 056)", () => {
  const eur = (metric: string, end: string, value: string, fiscal: string) =>
    ({ ...fin(metric, end, value, fiscal), unit: metric === "eps_diluted" ? "EUR/shares" : "EUR" });

  it("its statements read in euros and say so", () => {
    const t = metricTable([eur("revenue", "2025-09-30", "2097429000", "FY2025 Q4"), eur("eps_diluted", "2025-09-30", "1.87", "FY2025 Q4")],
      STATEMENTS.is.rows, "q");
    expect(t.currency).toBe("EUR");
    expect(t.rows[0]!.cells[0]).toMatchObject({ text: "€2.10B" });
    expect(t.rows[1]!.cells[0]).toMatchObject({ text: "€1.87" });
    expect(metricTable([fin("revenue", "2026-07-26", "46743000000", "FY2027 Q2")], STATEMENTS.is.rows, "q").currency).toBeUndefined();
  });

  it("its header and key stats name the currency", () => {
    const row = nvdaRow({ values: { revenue_ttm: "2097429000" }, readings: { revenue_ttm: { status: "other_currency", unit: "EUR", reason: "reported in EUR" } } });
    expect(header(row).currency).toBe("EUR");
    expect(keyStats(row).find((s) => s.key === "revenue_ttm")!.text).toBe("€2.10B");
    expect(header(nvdaRow()).currency).toBeNull();
  });
});

describe("statements", () => {
  const rows = [
    fin("revenue", "2026-04-26", "44062000000", "FY2027 Q1"),
    fin("revenue", "2026-07-26", "46743000000", "FY2027 Q2"),
    fin("revenue", "2026-01-25", "39331000000", "FY2026 Q4", { value_source: "derived", citation: { ...fin("x", "", "", "").citation, source_accessions: ["a", "b"] } }),
    fin("eps_diluted", "2026-07-26", "1.08", "FY2027 Q2"),
  ];

  it("make a metric × period table, oldest first, with sources and derived marks", () => {
    const t = metricTable(rows, STATEMENTS.is.rows, "q");
    expect(t.columns.map((c) => c.label)).toEqual(["FY2026 Q4", "FY2027 Q1", "FY2027 Q2"]);
    expect(t.rows.map((r) => r.metric)).toEqual(["revenue", "eps_diluted"]); // empty rows dropped
    expect(t.rows[0]!.cells[0]).toMatchObject({ text: "$39.33B", derived: true });
    expect(t.rows[0]!.cells[0]!.title).toContain("derived (from a, b)");
    expect(t.rows[0]!.cells[2]!.title).toContain(`Source: 10-Q filed Aug 26, 2026, ${ACC}; reported, Revenues`);
    expect(t.rows[1]!.cells).toEqual([null, null, expect.objectContaining({ text: "$1.08" })]);
  });

  it("annual columns are the fiscal Q4s; TTM columns say TTM", () => {
    expect(metricTable(rows, STATEMENTS.is.rows, "a").columns.map((c) => c.label)).toEqual(["FY2026"]);
    expect(metricTable(rows, STATEMENTS.is.rows, "ttm").columns[0]!.label).toBe("TTM FY2026 Q4");
  });

  it("labels calendar columns CY, and annual calendar columns are the calendar Q4s", () => {
    const cal = [
      fin("revenue", "2025-10-26", "35082000000", "FY2026 Q3", { calendar_period: "CY2025 Q4" }),
      fin("revenue", "2026-01-25", "39331000000", "FY2026 Q4", { calendar_period: "CY2026 Q1" }),
    ];
    expect(metricTable(cal, STATEMENTS.is.rows, "q", "calendar").columns.map((c) => c.label)).toEqual(["CY2025 Q4", "CY2026 Q1"]);
    expect(metricTable(cal, STATEMENTS.is.rows, "a", "calendar").columns.map((c) => c.label)).toEqual(["CY2025"]);
    // a year says it runs to its end, so "CY2025" over a January date reads as the year that ended then (Riley, test 10, 56)
    expect(metricTable(cal, STATEMENTS.is.rows, "a", "calendar").columns[0]!.sub).toMatch(/^to [A-Z][a-z]{2} \d{1,2}, \d{4}$/);
    expect(metricTable(cal, STATEMENTS.is.rows, "a").columns.map((c) => c.label)).toEqual(["FY2026"]);
  });

  it("exports the table's values with their sources", () => {
    const t = metricTable(rows, STATEMENTS.is.rows, "q");
    const csv = financialsCsv(rows, t, "quarter").split("\r\n");
    expect(csv[0]).toBe("metric,view,fiscal_period,calendar_period,period_start,period_end,value,unit,value_source,accession_no,form,filed,xbrl_tag,source_accessions");
    expect(csv[1]).toBe(`eps_diluted,quarter,FY2027 Q2,,,2026-07-26,1.08,USD/shares,reported,${ACC},10-Q,2026-08-26,Revenues,`);
    expect(csv[2]).toBe(`revenue,quarter,FY2026 Q4,,,2026-01-25,39331000000,USD,derived,${ACC},10-Q,2026-08-26,Revenues,a b`);
    expect(csv).toHaveLength(6); // header, 4 values, trailing newline
  });
});

describe("recap", () => {
  const v = (value: string, fiscal: string, over: Partial<RecapValue> = {}): RecapValue => ({
    value, period_start: null, period_end: "2026-07-26", fiscal_period: fiscal, calendar_period: null,
    value_source: "reported",
    citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", xbrl_tag: null, source_accessions: null, filing_url: null },
    freshness: { filed: "2026-08-26", ingested_at: "" },
    ...over,
  });
  const recap: Recap = {
    accession_no: ACC, company_id: NVDA, form: "10-Q", filed: "2026-08-26", period_end: "2026-07-26", as_of: "", note: "",
    flags: null, flags_unavailable: "needs filings",
    metrics: [
      { metric: "operating_margin", span: "quarter", unit: "ratio", current: v("0.6", "FY2027 Q2"),
        prior_quarter: v("0.62", "FY2027 Q1", { change: "-0.02" }), year_ago: v("0.58", "FY2026 Q2", { change: "0.02" }) },
      { metric: "revenue", span: "quarter", unit: "USD", current: v("46743000000", "FY2027 Q2"),
        prior_quarter: v("44062000000", "FY2027 Q1", { change: "2681000000", pct_change: "0.060846" }),
        year_ago: v("30040000000", "FY2026 Q2", { change: "16703000000", pct_change: "0.556026" }) },
      { metric: "revenue", span: "ttm", unit: "USD", current: v("1", "x"), prior_quarter: null, year_ago: null },
    ],
  };

  it("shows quarters vs prior and year-ago: growth in percent, margins in basis points", () => {
    const { labels, rows } = recapRows(recap);
    expect(labels).toEqual(["FY2027 Q2", "FY2027 Q1", "FY2026 Q2"]);
    expect(rows.map((r) => r.label)).toEqual(["Revenue", "Operating margin"]); // TTM left out, fixed order
    expect(rows[0]).toMatchObject({ current: "$46.74B", prior: "$44.06B", qoq: { text: "+6.1%", sign: 1 }, yoy: { text: "+55.6%" } });
    expect(rows[1]).toMatchObject({ current: "60.0%", qoq: { text: "-200 bp", sign: -1 }, yoy: { text: "+200 bp" } });
    expect(rows[0]!.title).toContain(`FY2027 Q1: 10-Q filed Aug 26, 2026, ${ACC}`);
  });

  it("a change from a negative base reads n/m with the API's reason (JPMorgan's operating cash flow)", () => {
    const why = "the earlier figure is negative, so a percentage change from it says nothing";
    const { rows } = recapRows({
      ...recap,
      metrics: [{ metric: "operating_cash_flow", span: "quarter", unit: "USD", current: v("33160000000", "FY2026 Q3"),
        prior_quarter: v("-25280000000", "FY2026 Q2", { change: "58440000000", pct_change: null, pct_not_meaningful: why }),
        year_ago: v("-12130000000", "FY2025 Q3", { change: "45290000000", pct_change: null, pct_not_meaningful: why }) }],
    });
    expect(rows[0]).toMatchObject({ current: "$33.16B", prior: "−$25.28B", qoq: { text: "n/m", why }, yoy: { text: "n/m", why } });
    // an older API without the reason: no percentage, a blank as before
    const older = recapRows({ ...recap, metrics: [{ ...recap.metrics[1]!, prior_quarter: v("-1", "x", { change: "2", pct_change: null }) }] });
    expect(older.rows[0]!.qoq).toBeNull();
  });

  it("a margin that isn't meaningful reads n/m, moves no delta, and keeps its figure in the hover", () => {
    const margin = recap.metrics[0]!;
    const { rows } = recapRows({
      ...recap,
      metrics: [{ ...margin, current: { ...margin.current!, value: "20.9", not_meaningful: "the amount is more than ten times revenue" } }],
    });
    expect(rows[0]).toMatchObject({ current: "n/m", qoq: null, yoy: null });
    expect(rows[0]!.title).toContain("because the amount is more than ten times revenue");
    expect(rows[0]!.title).toContain("2090.0%");
  });
});

describe("segments", () => {
  const seg = (member: string, label: string, end: string, value: string, axis: SegmentRow["axis"] = "business_segment"): SegmentRow => ({
    axis, member, member_label: label, member_aliases: [], metric: "revenue", period_start: null, period_end: end,
    fiscal_period: null, calendar_period: null, value, unit: "USD", value_source: "reported",
    citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", xbrl_tag: "Revenues", xbrl_axis: "us-gaap:StatementBusinessSegmentsAxis",
      xbrl_member: member, source_accessions: null, filing_url: null },
    freshness: { filed: "", ingested_at: "" },
  });
  const ends = ["2025-07-27", "2025-10-26", "2026-01-25", "2026-04-26", "2026-07-26"];

  it("tables members by period with share and YoY, largest first, reconciliation left out", () => {
    const rows = [
      ...ends.map((e, i) => seg("nvda:GraphicsMember", "Graphics", e, String(4e9 + i * 1e8))),
      ...ends.map((e, i) => seg("nvda:ComputeMember", "Compute & Networking", e, String(2e10 + i * 2e9))),
      seg("us-gaap:CorporateMember", "Corporate", "2026-07-26", "-1000000", "reconciliation"),
      seg("country:US", "United States", "2026-07-26", "1000", "geography"),
    ];
    const [biz, geo] = segmentTables(rows);
    expect(biz!.title).toBe("Revenue by business segments");
    expect(biz!.columns.map((c) => c.label)).toEqual(["CY2025 Q2", "CY2025 Q3", "CY2025 Q4", "CY2026 Q1", "CY2026 Q2"]);
    expect(biz!.rows.map((r) => r.label)).toEqual(["Compute & Networking", "Graphics"]);
    expect(biz!.rows[0]!.share).toBeCloseTo(2.8e10 / 3.24e10);
    expect(biz!.rows[0]!.yoy).toBeCloseTo(0.4);
    expect(geo!.title).toBe("Revenue by geography");
    expect(segmentTables([])).toEqual([]);
  });

  // M8: Deckers reorganised in 2025 (UGG Wholesale and Direct to Consumer became UGG Brand) and has
  // reported gross profit, not operating income, by segment since; production rows, 2026-11-08
  const deck = (member: string, label: string, metric: string, end: string, value: number): SegmentRow =>
    ({ ...seg(member, label, end, String(value * 1e6)), metric });
  const QUARTERS = ["2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"];
  const DECK = [
    ...["2023-09-30", "2023-12-31", "2024-09-30", "2024-12-31"].flatMap((e, i) => [
      deck("deck:UGGWholesaleSegmentMember", "UGG Wholesale", "revenue", e, [512, 467, 512, 467][i]!),
      deck("deck:UGGWholesaleSegmentMember", "UGG Wholesale", "operating_income", e, [180, 170, 195, 190][i]!),
      deck("deck:DirectToConsumerSegmentMember", "Direct to Consumer", "operating_income", e, [130, 401, 143, 481][i]!),
    ]),
    deck("deck:SanukWholesaleSegmentMember", "Sanuk Wholesale", "revenue", "2024-09-30", 1),
    ...QUARTERS.map((e, i) => deck("deck:UGGBrandSegmentMember", "UGG Brand", "revenue", e, [1244, 374, 265, 759, 1305, 408, 278, 786][i]!)),
    ...QUARTERS.map((e, i) => deck("deck:UGGBrandSegmentMember", "UGG Brand", "gross_profit", e, [783, 226, 139, 421, 808, 253, 152, 480][i]!)),
  ];

  it("M8: a table that ended long ago says it isn't current, and YoY finds the year-ago quarter by date", () => {
    const tables = segmentTables(DECK);
    expect(tables.map((t) => t.title)).toEqual([
      "Revenue by business segments", "Gross profit by business segments", "Operating income by business segments",
    ]);
    const oi = tables[2]!;
    expect(oi.staleNote).toContain("Not current: the last operating income by business segments is for CY2024 Q4");
    expect(oi.staleNote).toContain("to Sep 30, 2026");
    // 2024-12-31 against 2023-12-31, with no quarter in between on file
    expect(oi.rows.find((r) => r.label === "UGG Wholesale")!.yoy).toBeCloseTo(190 / 170 - 1);
    expect(oi.rows.find((r) => r.label === "Direct to Consumer")!.yoy).toBeCloseTo(481 / 401 - 1);
    expect(tables[0]!.staleNote).toBeNull();
    expect(tables[1]!.staleNote).toBeNull();
  });

  it("M8: members that stopped read 'until' after the current ones; members out of the window aren't empty rows", () => {
    const [rev] = segmentTables(DECK);
    expect(rev!.rows.map((r) => [r.label, r.until])).toEqual([["UGG Brand", null], ["UGG Wholesale", "CY2024 Q4"]]);
    expect(rev!.rows.some((r) => r.label === "Sanuk Wholesale")).toBe(false); // only before the eight quarters shown
    expect(rev!.retiredNote).toContain("UGG Wholesale was last reported for CY2024 Q4");
    expect(rev!.rows[0]!.yoy).toBeCloseTo(786 / 759 - 1);
  });

  it("M8: a change from a year-ago loss isn't a growth rate (Teva Wholesale's -491.9%)", () => {
    const [t] = segmentTables([
      deck("deck:Other", "Other Wholesale", "operating_income", "2023-12-31", -1.36),
      deck("deck:Other", "Other Wholesale", "operating_income", "2024-12-31", 5.35),
    ]);
    expect(t!.rows[0]).toMatchObject({ yoy: null, yoyNotMeaningful: true });
  });
});

describe("figures behind the filing index (H9)", () => {
  // Humana, as the audit found it: revenue to Mar 31, 2026 while EDGAR had the June 10-Q of Jul 29
  const rows = [
    fin("revenue", "2025-12-31", "32515000000", "FY2025 Q4", { citation: { accession_no: "0000049071-26-000009", form: "10-K", filed: "2026-02-18", xbrl_tag: "Revenues", source_accessions: null, filing_url: null } }),
    fin("revenue", "2026-03-31", "39648000000", "FY2026 Q1", { citation: { accession_no: "0000049071-26-000023", form: "10-Q", filed: "2026-04-29", xbrl_tag: "Revenues", source_accessions: null, filing_url: null } }),
  ];
  const june = { form: "10-Q", accession_no: "0000049071-26-000050", filed: "2026-07-29", period_of_report: "2026-06-30" };
  const NOW = Date.parse("2026-11-06T12:00:00Z");

  it("says how far behind: the filing's period, when it was filed and how many days ago", () => {
    expect(figuresBehind(rows, june, NOW)).toEqual({
      form: "10-Q", accessionNo: june.accession_no, filed: "2026-07-29", period: "2026-06-30", through: "2026-03-31", days: 100, quarters: 1,
    });
  });

  it("isn't behind when the figures hold that period or cite that filing, or for an older or other filing", () => {
    expect(figuresBehind([...rows, fin("revenue", "2026-06-30", "40867000000", "FY2026 Q2")], june, NOW)).toBeNull();
    expect(figuresBehind(rows, { ...june, period_of_report: "2026-04-02" }, NOW)).toBeNull(); // within a week
    // a 20-F a year past the figures says so too (Riley, test 10, finding 2: TSMC)
    expect(figuresBehind(rows, { ...june, form: "20-F" }, NOW)).toMatchObject({ form: "20-F" });
    expect(figuresBehind(rows, { ...june, form: "8-K" }, NOW)).toBeNull();
    expect(figuresBehind(rows, { ...june, period_of_report: null }, NOW)).toBeNull();
    expect(figuresBehind(rows, { ...june, filed: "2026-04-01" }, NOW)).toBeNull(); // filed before what's cited
    expect(figuresBehind(rows, null, NOW)).toBeNull();
    expect(figuresBehind([], june, NOW)).toBeNull();
  });
});

it("labels 8-K items and filters forms", () => {
  expect(eightKItems(["2.02", "9.01", "EX-99.1", "5.02"])).toEqual(["2.02 Results of operations", "5.02 Officer or director change"]);
  expect(formMatches("10-K/A", "10-K")).toBe(true);
  expect(formMatches("10-Q", "10-K")).toBe(false);
  expect(formMatches("8-K", "all")).toBe(true);
});

it("counts a foreign filer's 20-F, 40-F and 6-K as reports, within the API's 20 forms", () => {
  for (const form of ["20-F", "20-F/A", "40-F", "40-F/A", "6-K", "6-K/A", "10-K", "10-Q", "8-K"]) {
    expect(formMatches(form, "reports")).toBe(true);
  }
  expect(formMatches("4", "reports")).toBe(false);
  expect(formMatches("DEF 14A", "reports")).toBe(false);
  // a foreign private issuer files no 10-K, 10-Q, 8-K or Forms 3-5: its own chips (Riley, test 10, finding 60)
  expect(filterChips("20-F").map(([, label]) => label)).toEqual(["Reports", "20-F", "6-K", "Proxy", "All"]);
  expect(filterChips("40-F").find(([f]) => f === "annual")?.[1]).toBe("40-F");
  expect(filterChips(null).map(([f]) => f)).toEqual(["reports", "10-K", "10-Q", "8-K", "proxy", "insider", "all"]);
  expect(formMatches("20-F/A", "annual")).toBe(true);
  expect(formMatches("6-K", "6-K")).toBe(true);
  expect(formsOf("reports").length).toBeLessThanOrEqual(20);
});

describe("banks on the tearsheet", () => {
  const BANK_METRICS = ["gross_margin", "operating_margin", "free_cash_flow", "fcf_margin", "net_debt", "debt_to_equity", "current_ratio"];
  it("key stats and ratio rows read n/a for what doesn't describe a bank, by the API's rule", () => {
    const reason = "this is a bank: deposits are its debt and lending its operations";
    const bank = nvdaRow({
      values: { revenue_ttm: "180000000000" },
      readings: { operating_margin_ttm: { status: "not_applicable", reason }, net_debt_q: { status: "not_applicable", reason } },
    });
    const stats = keyStats(bank);
    expect(stats.find((s) => s.label === "Operating margin")).toMatchObject({ text: "n/a (bank)", period: "not applicable" });
    expect(stats.find((s) => s.label === "Net debt")!.title).toContain("This is a bank");
    const rows = [fin("roe", "2026-07-26", "0.17", "FY2026 Q2"), fin("fcf_margin", "2026-07-26", "1.56", "FY2026 Q2")];
    const t = metricTable(rows, RATIOS, "ttm", "fiscal", BANK_METRICS);
    expect(t.rows.map((r) => r.metric)).toEqual(["gross_margin", "operating_margin", "fcf_margin", "roe", "debt_to_equity", "current_ratio"]);
    // a figure on file doesn't change what it reads: it moves to the hover
    const fcf = t.rows.find((r) => r.metric === "fcf_margin")!;
    expect(fcf.cells[0]).toMatchObject({ text: "n/a (bank)", url: "https://www.sec.gov/x/" });
    expect(fcf.cells[0]!.title).toContain("156.0%");
    expect(t.rows[0]).toMatchObject({ cells: [null], blanks: [{ text: "n/a (bank)" }] });
    // not a bank: empty rows are dropped as before
    expect(metricTable(rows, RATIOS, "ttm").rows.map((r) => r.metric)).toEqual(["fcf_margin", "roe"]);
  });
});

describe("Morgan, test 11: lines that say what they hold", () => {
  it("a bank's cash line is what its cash tags hold: cash and deposits with banks, defined", () => {
    const [metric, label, , opts] = BANK_STATEMENTS.bs.rows.find(([m]) => m === "cash")!;
    expect(metric).toBe("cash");
    expect(label).toBe("Cash and deposits with banks");
    expect(opts?.define).toContain("JPMorgan's cash and due from banks is $21.7B of its $343.3B");
  });

  it("gross profit on net sales and a debt of none say how they were read", () => {
    const rows = [
      fin("net_sales", "2026-01-31", "190000000000", "FY2026 Q4"),
      fin("gross_profit", "2026-01-31", "46000000000", "FY2026 Q4", {
        value_source: "derived",
        citation: { accession_no: ACC, form: "10-K", filed: "2026-03-13", xbrl_tag: "derived:net_sales-cost_of_revenue", source_accessions: [ACC], filing_url: null },
      }),
      // the API reports every `derived:` figure as derived (store.DERIVED_SHOWN, 155)
      fin("long_term_debt", "2026-01-31", "0", "FY2026 Q4", {
        value_source: "derived",
        citation: { accession_no: ACC, form: "10-K", filed: "2026-03-13", xbrl_tag: NO_DEBT_TAG, source_accessions: [ACC], filing_url: "https://www.sec.gov/x/" },
      }),
    ];
    const t = metricTable(rows, [...STATEMENTS.is.rows, ["long_term_debt", "Long-term debt", "usd"]], "q");
    const label = (m: string) => t.rows.find((r) => r.metric === m)!;
    expect(label("net_sales").label).toBe("Net sales");
    const gp = label("gross_profit").cells[0]!;
    expect(gp.title).toContain("net sales less cost of revenue");
    const none = label("long_term_debt").cells[0]!;
    expect(none.text).toBe("$0");
    expect(none.title).toContain("this filing tags no debt");
    expect(opensIntoParts(rows[2]!)).toBe(false);
    // the seal rule: a figure the filing doesn't state as shown is derived (italic, the arrow, no
    // seal: Tables.tsx draws the seal only when !cell.derived)
    expect(gp.derived).toBe(true);
    expect(none.derived).toBe(true);
    expect(label("net_sales").cells[0]!.derived).toBe(false);
  });

  it("a key stat a no-debt zero feeds is computed, never sealed", () => {
    // net debt and debt/equity read the no-debt zero; both are computed, so neither has a seal
    const src = { period_end: "2026-01-31", accession_no: ACC, form: "10-K", filed: "2026-03-13" };
    expect(statFiled({ key: "net_debt_q", source: src })).toMatchObject({ filed: false });
    expect(statFiled({ key: "debt_to_equity_q", source: src })).toMatchObject({ filed: false });
    expect(statFiled({ key: "gross_margin_ttm", source: src })).toMatchObject({ filed: false });
    expect(statFiled({ key: "cash_q", source: src })).toEqual({ filed: true });
  });

  it("a blank interest expense says why it's often blank (Apple since FY2024)", () => {
    const rows = [fin("revenue", "2026-09-26", "1", "FY2026 Q4"), fin("interest_expense", "2023-09-30", "1", "FY2023 Q4")];
    const t = metricTable(rows, [["revenue", "Revenue", "usd"], ["interest_expense", "Interest expense", "usd"]], "q");
    const interest = t.rows.find((r) => r.metric === "interest_expense")!;
    expect(interest.blanks.at(-1)!.title).toContain("other income or expense, net");
  });
});

describe("what a blank means in a period table", () => {
  it("no data in this period is ·; a fiscal Q4's EPS is not reported, and says why", () => {
    const rows = [
      fin("revenue", "2025-10-26", "57", "FY2026 Q3"), fin("revenue", "2026-01-25", "68", "FY2026 Q4"),
      fin("eps_diluted", "2025-10-26", "1.3", "FY2026 Q3"),
      fin("cash", "2025-10-26", "0", "FY2026 Q3"),
    ];
    const t = metricTable(rows, [["revenue", "Revenue", "usd"], ["eps_diluted", "EPS (diluted)", "eps"], ["cash", "Cash", "usd"]], "q");
    const eps = t.rows[1]!;
    expect(eps.cells[1]).toBeNull();
    expect(eps.blanks[1]).toMatchObject({ text: "—" });
    expect(eps.blanks[1]!.title).toContain("not derived here");
    const cash = t.rows[2]!;
    expect(cash.blanks[1]).toMatchObject({ text: "·" });
    // a real zero is a figure
    expect(cash.cells[0]!.text).toBe("$0");
  });

  it("TTM keeps the per-share rows when the pipeline gave none, saying why", () => {
    const rows = [fin("revenue", "2026-07-26", "302", "FY2027 Q2")];
    const t = metricTable(rows, [["revenue", "Revenue", "usd"], ["eps_diluted", "EPS (diluted)", "eps"]], "ttm");
    expect(t.rows.map((r) => r.metric)).toEqual(["revenue", "eps_diluted"]);
    expect(t.rows[1]!.blanks[0]).toMatchObject({ text: "n/a" });
    expect(t.rows[1]!.blanks[0]!.title).toContain("the four quarters' added");
  });

  it("the per-share pipeline's rows replace the statement's: split-adjusted, a derived Q4 and TTM (Riley 1, 6, 7)", () => {
    const quarter = PS_QUARTER as unknown as PerShare;
    const stale = [fin("eps_diluted", "2023-04-30", "0.82", "FY2024 Q1"), fin("revenue", "2026-01-25", "68", "FY2026 Q4")];
    const rows = withPerShare(stale, quarter.rows, "q", "fiscal");
    expect(rows.filter((r) => r.metric === "eps_diluted" && r.period_end === "2023-04-30")).toEqual([]);  // older than the window
    const t = metricTable(rows, [["revenue", "Revenue", "usd"], ["eps_diluted", "EPS (diluted)", "eps"]], "q", "fiscal", [], 12);
    const eps = t.rows[1]!;
    const q4 = eps.cells[t.columns.findIndex((c) => c.label === "FY2026 Q4")]!;
    expect(q4).toMatchObject({ text: "$1.76", derived: true });
    expect(q4.title).toMatch(/Derived: Q4 net income \$42\.96B ÷ Q4 diluted shares 24\.430B shares/);
    const ttm = PS_TTM as unknown as PerShare;
    const tt = metricTable(withPerShare([], ttm.rows, "ttm", "fiscal"), [["eps_diluted", "EPS (diluted)", "eps"]], "ttm");
    const last = tt.rows[0]!.cells.at(-1)!;
    expect(last.title).toContain("Derived: the four quarters' EPS added");
    const annual = PS_ANNUAL as unknown as PerShare;
    const fy19 = annual.rows.find((r) => r.metric === "eps_diluted" && r.period_end === "2019-01-27")!;
    expect(perShareTitle("EPS (diluted)", fy19)).toMatch(
      /Split-adjusted to today's share basis: \$6\.63 as filed in the 10-K filed .*divided for the 4-for-1 split \(on the new basis from Aug 20, 2021\) and the 10-for-1 split \(on the new basis from Aug 28, 2024\)/);
    expect(fy19.value).toBe("0.1658");
    const filed = PS_ANNUAL_FILED as unknown as PerShare;
    expect(filed.rows.find((r) => r.metric === "eps_diluted" && r.period_end === "2019-01-27")!.value).toBe("6.63");
  });

  it("Annual takes EPS from the 10-K, in the column of the year it ends, a day's difference allowed", () => {
    const ttm = [fin("revenue", "2026-01-25", "216", "FY2026 Q4"), fin("revenue", "2025-01-26", "130", "FY2025 Q4")];
    const annual = [
      fin("eps_diluted", "2026-01-26", "4.90", "", { fiscal_period: null }),
      fin("eps_diluted", "2019-01-27", "6.63", "", { fiscal_period: null }), // no such column
    ];
    const t = metricTable(withAnnualPerShare(ttm, annual, "fiscal"), [["revenue", "Revenue", "usd"], ["eps_diluted", "EPS (diluted)", "eps"]], "a");
    expect(t.columns.map((c) => c.label)).toEqual(["FY2025", "FY2026"]);
    expect(t.rows[1]!.cells.map((c) => c?.text ?? null)).toEqual([null, "$4.90"]);
  });

  it("a ratio on negative equity reads n/m, not as a gap, and a ratio the API calls n/m keeps its figure in the hover", () => {
    const rows = [
      { ...fin("debt_to_equity", "2026-04-26", "563.3", "FY2027 Q1"), not_meaningful: "debt is over 100 times equity, so equity is close to zero" },
      fin("stockholders_equity", "2026-04-26", "6700000", "FY2027 Q1"),
      fin("stockholders_equity", "2026-07-26", "-5000000", "FY2027 Q2"),
      fin("gross_margin", "2026-07-26", "0.7", "FY2027 Q2"),
    ];
    // the API's not_meaningful_periods says so (migration 035); the table doesn't read equity itself
    const said = [{ metric: "debt_to_equity", period_end: "2026-07-26", reason: "stockholders' equity is negative" }];
    const t = metricTable(rows, RATIOS, "ttm", "fiscal", [], undefined, said);
    const de = t.rows.find((r) => r.metric === "debt_to_equity")!;
    expect(de.cells[0]).toMatchObject({ text: "n/m" });
    expect(de.cells[0]!.title).toContain("over 100 times equity");
    expect(de.cells[0]!.title).toContain("563.30x");
    expect(de.cells[1]).toMatchObject({ text: "n/m" });
    expect(de.cells[1]!.title).toContain("equity is negative at Jul 26, 2026");
    // an older API, which doesn't say: a gap, as any other, never a rule re-derived here
    const older = metricTable(rows, RATIOS, "ttm").rows.find((r) => r.metric === "debt_to_equity")!;
    expect(older.cells[1]).toBeNull();
  });
});

describe("segment shares", () => {
  // NVIDIA's FY2027 Q2, as filed: Data Center is Hyperscale + AI Clouds, and with Edge is revenue
  const row = (member: string, label: string, value: string): SegmentRow => ({
    axis: "product_service", member, member_label: label, member_aliases: [], metric: "revenue", period_start: null,
    period_end: "2026-07-26", fiscal_period: null, calendar_period: null, value, unit: "USD", value_source: "reported",
    citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", xbrl_tag: "Revenues", xbrl_axis: "srt:ProductOrServiceAxis",
      xbrl_member: member, source_accessions: null, filing_url: null },
    freshness: { filed: "", ingested_at: "" },
  });
  const NVDA_ROWS = [
    row("nvda:DataCenterMember", "Data Center", "89023000000"),
    row("nvda:HyperscaleMember", "Hyperscale", "48710000000"),
    row("nvda:AICloudsMember", "AI Clouds", "40313000000"),
    row("nvda:EdgeComputingMember", "Edge Computing", "7198000000"),
  ];
  const REVENUE = [fin("revenue", "2026-07-26", "96221000000", "FY2027 Q2")];

  it("are of consolidated revenue, so a parent beside its children reads its true share", () => {
    const [t] = segmentTables(NVDA_ROWS, REVENUE);
    expect(t!.shareOf).toBe("consolidated");
    expect(t!.rows.find((r) => r.label === "Data Center")!.share).toBeCloseTo(0.9252, 3);
    expect(t!.rows.find((r) => r.label === "Hyperscale")!.share).toBeCloseTo(0.5062, 3);
    expect(t!.overlapNote).toContain("Hyperscale, AI Clouds are part of Data Center, indented under it");
    // the children straight after their parent (Riley 31: their shares read as slices on top of it)
    const order = t!.rows.map((r) => [r.label, r.parent ?? null]);
    const at = order.findIndex(([l]) => l === "Data Center");
    expect(order.slice(at, at + 3).map(([l]) => l)).toEqual(["Data Center", "Hyperscale", "AI Clouds"]);
    expect(t!.rows.filter((r) => r.overlaps).map((r) => r.label)).toEqual(["Hyperscale", "AI Clouds"]);
  });

  it("two cuts of the same revenue: Vertiv's Products read 84.3%, and the larger cut is the one kept", () => {
    const [t] = segmentTables([
      row("vrt:Products", "Products", "3637100000"),
      row("vrt:ProductExSpares", "Product excluding Spares", "3593800000"),
      row("vrt:ServicesAndSpares", "Services and Spares", "719000000"),
      row("vrt:Services", "Services", "675700000"),
    ], [fin("revenue", "2026-07-26", "4312800000", "FY2026 Q3")]);
    expect(t!.rows.find((r) => r.label === "Products")!.share).toBeCloseTo(0.8433, 3);
    expect(t!.rows.filter((r) => r.overlaps).map((r) => r.label)).toEqual(["Product excluding Spares", "Services and Spares"]);
  });

  it("without revenue: of the members' sum if nothing shows they overlap, and none if something does", () => {
    const [plain] = segmentTables([row("x:A", "A", "75"), row("x:B", "B", "25")]);
    expect(plain!.shareOf).toBe("members");
    expect(plain!.rows[0]!.share).toBeCloseTo(0.75);
  });

  it("#171: the filer's All Other is a last row, only in quarters where it and the segments make the total", () => {
    // NVIDIA's operating income as filed (production, 2026-11-09): in FY2025 Q3 the reconciling member is
    // All Other (22,081 + 1,502 - 1,714 = 21,869, the statement's figure); in FY2027 Q2 it carries the
    // segments' total (66,595) and doesn't tie, so it isn't shown as All Other
    const op = (axis: SegmentRow["axis"], member: string, label: string, end: string, value: string): SegmentRow => ({
      ...row(member, label, value), axis, metric: "operating_income", period_end: end,
    });
    const rows = [
      op("business_segment", "nvda:ComputeAndNetworkingSegmentMember", "Compute and Networking", "2024-10-27", "22081000000"),
      op("business_segment", "nvda:GraphicsSegmentMember", "Graphics", "2024-10-27", "1502000000"),
      op("reconciliation", "us-gaap:CorporateNonSegmentMember", "Corporate", "2024-10-27", "-1714000000"),
      op("business_segment", "nvda:ComputeAndNetworkingSegmentMember", "Compute and Networking", "2026-07-26", "62696000000"),
      op("business_segment", "nvda:GraphicsSegmentMember", "Graphics", "2026-07-26", "3899000000"),
      op("reconciliation", "us-gaap:CorporateNonSegmentMember", "Corporate", "2026-07-26", "66595000000"),
    ];
    const totals = [fin("operating_income", "2024-10-27", "21869000000", "FY2025 Q3"), fin("operating_income", "2026-07-26", "63734000000", "FY2027 Q2")];
    const [t] = segmentTables(rows, totals);
    expect(t!.rows.map((r) => r.label)).toEqual(["Compute and Networking", "Graphics", "All other"]);
    const other = t!.rows.at(-1)!;
    expect(other.reconciling).toBe(true);
    expect(other.cells.map((c) => c?.text ?? null)).toEqual(["−$1.71B", null]);
    expect(other.cells[0]!.title).toContain("reported outside the segments as Corporate");
    expect(other.share).toBeNull();
    // without the consolidated figure nothing can tie: no row
    expect(segmentTables(rows)[0]!.rows.map((r) => r.label)).toEqual(["Compute and Networking", "Graphics"]);
    // a reconciling member that's zero where it ties (NVIDIA's revenue) isn't a row either
    const rev = rows.map((r) => ({ ...r, metric: "revenue", value: r.axis === "reconciliation" ? "0" : r.value }));
    expect(segmentTables(rev, [fin("revenue", "2024-10-27", "23583000000", "FY2025 Q3")])[0]!.rows.some((r) => r.reconciling)).toBe(false);
  });

  it("a member bigger than reported revenue isn't a share: the two aren't on one basis", () => {
    const [t] = segmentTables([row("x:A", "A", "900000000"), row("x:B", "B", "20000000")], [fin("revenue", "2026-07-26", "114000000", "FY2026 Q3")]);
    expect(t!.rows[0]!.shareTooBig).toBe(true);
    expect(t!.rows[1]!.shareTooBig).toBe(false);
  });
});

describe("the Filings tab's headings and notes", () => {
  it("names a filing's fiscal year as gold does, 52/53-week ends included", () => {
    expect(fiscalYear("2026-07-26", "0126")).toBe(2027); // Nvidia's FY2027 Q2
    expect(fiscalYear("2026-01-25", "0126")).toBe(2026);
    expect(fiscalYear("2024-09-01", "0831")).toBe(2024); // Costco's year, a day past the nominal end
    expect(fiscalYear("2024-11-24", "0831")).toBe(2025);
    expect(fiscalYear("2026-12-31", "1231")).toBe(2026);
    expect(fiscalYear("2027-01-02", "1231")).toBe(2026); // a 53-week December year
  });

  it("heads a newest-first page with years that only move back", () => {
    const f = (form: string, filed: string, period_of_report: string | null = null) => ({ form, filed, period_of_report });
    const page = [
      f("10-Q", "2026-05-20", "2026-04-26"), // FY2027
      f("8-K", "2026-03-02", "2026-03-02"), // FY2027
      f("10-K", "2026-02-25", "2026-01-25"), // FY2026
      f("8-K", "2026-02-25", "2026-02-25"), // dated FY2027, but the page is past it: stays under FY2026
      f("4", "2026-01-30", "2020-01-01"), // not a reporting period: the date filed, FY2027, stays too
      f("10-Q", "2025-11-19", "2025-10-26"), // FY2026
      f("10-K", "2025-02-26", "2025-01-26"), // FY2025
    ];
    expect(filingHeadings(page, "0125")).toEqual(["FY2027", null, "FY2026", null, null, null, "FY2025"]);
    expect(filingHeadings(page.slice(5), null)).toEqual(["Filed in 2025", null]);
    expect(filingHeadings([], "0125")).toEqual([]);
  });

  it("says 'not parsed' only where a parsed filing was to be expected", () => {
    expect(parsedNote({ form: "4", sections: 0 })).toBeNull();
    expect(parsedNote({ form: "144", sections: null })).toBeNull();
    expect(parsedNote({ form: "10-Q", sections: 0 })).toBe("not parsed yet");
    // filed days ago and still no text: not waiting to be parsed, not kept (Riley, test 10, finding 29)
    const now = Date.parse("2026-11-17T12:00:00Z");
    expect(parsedNote({ form: "8-K", sections: 0, filed: "2025-07-01" }, now)).toBe("text not kept here");
    expect(parsedNote({ form: "8-K", sections: 0, filed: "2026-11-17" }, now)).toBe("not parsed yet");
    expect(parsedNote({ form: "20-F", sections: 0, filed: "2026-11-16" }, now)).toBe("not parsed yet");
    expect(parsedNote({ form: "8-K", sections: null })).toBe("index only");
    expect(parsedNote({ form: "10-K", sections: 12 })).toBe("12 sections");
  });
});

describe("what a statement's own lines can't say", () => {
  const row = (metric: string, value: string, extra: Partial<ReturnType<typeof fin>> = {}) =>
    fin(metric, "2026-09-30", value, "FY2026 Q3", extra);
  const table = (rows: ReturnType<typeof fin>[], kind: "is" | "bs") =>
    withBridges(metricTable(rows, STATEMENTS[kind].rows, "q"), rows, kind);

  it("bridges operating to net income where no pretax line is tagged (Guerrilla RF)", () => {
    const t = table([row("operating_income", "2428257"), row("interest_expense", "186257"), row("net_income", "-3731159")], "is");
    const bridge = t.rows.find((r) => r.metric === "other_items")!;
    expect(bridge.label).toBe("Other items, net");
    expect(bridge.cells[0]).toMatchObject({ text: "−$6.16M", derived: true, url: null });
    expect(bridge.cells[0]!.title).toContain("where the filing tags no pretax income");
    expect(t.rows.map((r) => r.metric)).toEqual(["operating_income", "interest_expense", "other_items", "net_income"]);
  });

  it("adds no bridge where a pretax line says it all", () => {
    const t = table([row("operating_income", "100"), row("pretax_income", "90"), row("net_income", "70")], "is");
    expect(t.rows.some((r) => r.metric === "other_items")).toBe(false);
  });

  it("says a bank's interest expense is already out of revenue", () => {
    const tag = { citation: { ...fin("revenue", "2026-09-30", "1", "FY2026 Q3").citation, xbrl_tag: "us-gaap:RevenuesNetOfInterestExpense" } };
    const t = table([row("revenue", "50170000000", tag), row("interest_expense", "26020000000")], "is");
    expect(t.rows.find((r) => r.metric === "interest_expense")!.label).toBe("Interest expense (already taken out of revenue)");
    const sum = { citation: { ...tag.citation, xbrl_tag: "us-gaap:InterestIncomeExpenseNet+NoninterestIncome" } };
    const t2 = table([row("revenue", "2791000000", sum), row("interest_expense", "1320000000")], "is");
    expect(t2.rows.find((r) => r.metric === "interest_expense")!.label).toContain("already taken out");
    const t3 = table([row("revenue", "100"), row("interest_expense", "5")], "is");
    expect(t3.rows.find((r) => r.metric === "interest_expense")!.label).toBe("Interest expense");
  });

  it("shows what assets less liabilities and equity leave, when it's real (Guerrilla RF's $20M)", () => {
    const t = table([row("total_assets", "23327718"), row("total_liabilities", "25742723"), row("stockholders_equity", "-22448560")], "bs");
    const gap = t.rows.find((r) => r.metric === "other_equity")!;
    expect(gap.label).toBe("Not itemised");
    expect(gap.cells[0]).toMatchObject({ text: "$20.03M", derived: true });
    expect(gap.cells[0]!.title).toContain("redeemable or mezzanine equity");
    const tied = table([row("total_assets", "100"), row("total_liabilities", "60"), row("stockholders_equity", "40")], "bs");
    expect(tied.rows.some((r) => r.metric === "other_equity")).toBe(false);
  });

  it("never puts a computed row in the CSV", () => {
    const rows = [row("operating_income", "100"), row("net_income", "70")];
    const csv = financialsCsv(rows, table(rows, "is"), "quarter");
    expect(csv).not.toContain("other_items");
    expect(csv).toContain("net_income");
  });
});

describe("debt that includes a finance arm (migration 055)", () => {
  it("Ford's and GM's pages say their net debt includes Ford Credit's and GM Financial's", () => {
    expect(financeArmNote("0000037996", "Ford Motor")).toBe("Ford Motor's debt and net debt are consolidated: they include " +
      "Ford Credit's borrowings, which fund its loans and leases to dealers and customers, as well as the automotive " +
      "business's own debt. The 10-K shows the two separately in its segment information.");
    expect(financeArmNote("0001467858", "General Motors")).toContain("they include GM Financial's borrowings");
    expect(financeArmNote(NVDA, "Nvidia")).toBeNull();
  });

  it("names exactly the companies whose debt 055 sums with a finance member", () => {
    const sql = readFileSync(`${process.cwd()}/../../db/migrations/055_filing_xbrl_facts.sql`, "utf8");
    const summed = new Set([...sql.matchAll(/\('(\d{10})', '(?:DebtCurrent|LongTermDebt\w*)\[[^\]]*(?:FordCredit|GmFinancial)Member/g)].map((m) => m[1]));
    expect([...summed].sort()).toEqual(Object.keys(FINANCE_ARMS).sort());
  });
});

describe("Seal: the year as a sentence and the ledger's net cash (analyst test 4)", () => {
  const SRC = { period_end: "2026-07-26", accession_no: ACC, form: "10-Q", filed: "2026-08-26" };
  const row = (values: Record<string, string | null>, sources = Object.fromEntries(Object.keys(values).map((k) => [k, SRC]))) =>
    nvdaRow({ values, sources });

  it("reads revenue, growth, net income and net cash for the same twelve months, in words", () => {
    const story = yearStory(row({ revenue_ttm: "302970000000", revenue_growth_ttm: "0.834", net_income_ttm: "192880000000", net_debt_q: "-66000000000" }))!;
    expect(story).toMatchObject({
      end: "2026-07-26", revenueLabel: "revenue", revenue: "$303.0\u00a0billion",
      growth: { text: "up 83.4%", rise: true }, netIncome: { text: "$192.9\u00a0billion", loss: false },
      balance: { text: "$66.00\u00a0billion", netCash: true },
    });
    expect(story.source.accession_no).toBe(ACC);
  });

  it("says a fall, a loss and net debt as such, and leaves out a figure from another period", () => {
    const old = { ...SRC, period_end: "2025-07-27" };
    const story = yearStory(nvdaRow({
      values: { revenue_ttm: "1000000000", revenue_growth_ttm: "-0.04", net_income_ttm: "-20000000", net_debt_q: "300000000" },
      sources: { revenue_ttm: SRC, revenue_growth_ttm: SRC, net_income_ttm: SRC, net_debt_q: old },
    }))!;
    expect(story.growth).toEqual({ text: "down 4.0%", rise: false });
    expect(story.netIncome).toEqual({ text: "$20.00\u00a0million", loss: true });
    expect(story.balance).toBeNull();
  });

  it("has no sentence without a current revenue figure, and skips a reading that isn't the plain figure", () => {
    expect(yearStory(row({ net_income_ttm: "1" }))).toBeNull();
    expect(yearStory(nvdaRow({ values: { revenue_ttm: "5" }, sources: { revenue_ttm: SRC }, readings: { revenue_ttm: { status: "old", reason: null } } }))).toBeNull();
    const story = yearStory(nvdaRow({
      values: { revenue_ttm: "1000000000", revenue_growth_ttm: "9.5" }, sources: { revenue_ttm: SRC, revenue_growth_ttm: SRC },
      readings: { revenue_growth_ttm: { status: "not_meaningful", reason: "the year before had no revenue" } },
    }))!;
    expect(story.growth).toBeNull();
  });

  it("labels a negative net debt as net cash, positive, with the signed figure in the hover", () => {
    const stats = keyStats(row({ net_debt_q: "-66000000000", cash_q: "22440000000", cash_and_investments_q: "98370000000" }));
    const net = stats.find((s) => s.key === "net_debt_q")!;
    expect(net).toMatchObject({ label: "Net cash", text: "$66.00B" });
    expect(net.title).toContain("Cash and short-term investments exceed debt by $66.00B (net debt −$66.00B)");
    expect(stats.find((s) => s.key === "cash_and_investments_q")).toMatchObject({ label: "Cash and short-term investments", text: "$98.37B" });
    // a positive net debt keeps its name
    expect(keyStats(row({ net_debt_q: "9930000000" })).find((s) => s.key === "net_debt_q")).toMatchObject({ label: "Net debt", text: "$9.93B" });
  });
});

describe("howFiled: which figures a seal may say were taken from the filing (Riley 32)", () => {
  const q = { form: "10-Q", period_end: "2026-07-26" };
  const k = { form: "10-K", period_end: "2026-01-25" };
  it("seals what a filing states: a balance, a quarter's flow from its 10-Q, the year from the 10-K", () => {
    expect(howFiled("cash_q", q)).toEqual({ filed: true });
    expect(howFiled("cash_q", k)).toEqual({ filed: true });
    expect(howFiled("eps_diluted_q", q)).toEqual({ filed: true });
    expect(howFiled("revenue_ttm", k)).toEqual({ filed: true });
  });
  it("doesn't seal a ratio, a difference, four quarters added up or a fourth quarter worked out", () => {
    expect(howFiled("gross_margin_ttm", k)).toMatchObject({ filed: false, how: expect.stringMatching(/^computed: gross profit ÷ revenue; .*on net sales: \(net sales − cost of revenue\) ÷ net sales$/) });
    expect(howFiled("roe_ttm", q)).toMatchObject({ filed: false, how: expect.stringContaining("average of stockholders' equity") });
    expect(howFiled("net_debt_q", q)).toMatchObject({ filed: false });
    expect(howFiled("free_cash_flow_ttm", k)).toMatchObject({ filed: false });
    expect(howFiled("revenue_ttm", q)).toEqual({ filed: false, how: "the four quarters to Jul 26, 2026 added up" });
    expect(howFiled("revenue_q", k)).toMatchObject({ filed: false, how: expect.stringContaining("year less the first three quarters") });
  });
});

describe("epsStat: the Overview's EPS is twelve months, from /per-share (Riley, test 10, finding 1)", () => {
  const quarter = keyStats(nvdaRow()).find((s) => s.key === "eps_diluted_q")!;
  it("reads /per-share's TTM: derived, so no seal, and says how", () => {
    const ttm = (PS_TTM as unknown as PerShare).rows.find((r) => r.metric === "eps_diluted")!;
    const s = epsStat([ttm], quarter);
    expect(s).toMatchObject({ key: "eps_diluted_ttm", label: "EPS (diluted)", period: `TTM to ${s.period.slice(7)}` });
    expect(s.value).toBe(Number(ttm.value));
    expect(statFiled(s)).toMatchObject({ filed: false, how: expect.stringContaining("four quarters' diluted EPS added, on today's share basis") });
    expect(statFiled(epsStat([ttm], quarter, "2024-01-31"))).toMatchObject({ how: expect.stringContaining("share basis of Jan 31, 2024") });
  });
  it("a year as its report states it is sealed; one a split was applied to isn't", () => {
    const year = fin("eps_diluted", "2025-12-31", "2.10", "FY2025", { citation: { ...fin("x", "", "", "").citation, form: "20-F" }, splits: [] });
    expect(statFiled(epsStat([year], quarter))).toEqual({ filed: true });
    const split = { ...year, as_filed: "4.20", splits: [{ label: "2-for-1", reverse: false, first_filed: "2026-03-01", first_accession: null }] };
    expect(statFiled(epsStat([split], quarter))).toMatchObject({ filed: false, how: expect.stringContaining("divided for the 2-for-1 split") });
  });
  it("twelve months ending before the latest quarter are old, not current (Exxon's 2014 TTM)", () => {
    const ttm = (PS_TTM as unknown as PerShare).rows.find((r) => r.metric === "eps_diluted")!;
    const stale = { ...ttm, period_end: "2014-09-30" };
    const s = epsStat([stale], quarter);
    expect(s).toMatchObject({ old: true, period: "not reported since Sep 30, 2014" });
    expect(epsStat([ttm], quarter).old).toBe(false);
  });
  it("loading, none on file, and an older API (the quarter, labelled a quarter)", () => {
    expect(epsStat(undefined, quarter)).toMatchObject({ text: "…", value: null });
    expect(epsStat([], quarter)).toMatchObject({ text: "—", period: "not reported", value: null });
    expect(epsStat(null, quarter)).toMatchObject({ key: "eps_diluted_q", label: "EPS (diluted), quarter", text: "$1.08" });
  });
});
