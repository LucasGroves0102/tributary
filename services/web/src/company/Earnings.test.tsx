import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { EarningsResponse, EventsResponse, ScreenerRow } from "../types";
import { EarningsView } from "./Earnings";
import { EventsCard } from "./Events";
import VRT_EARNINGS from "./fixtures/vrt-earnings.json";
import VRT_EARNINGS_TABLES from "./fixtures/vrt-earnings-tables.json";
import VRT_EVENTS from "./fixtures/vrt-events.json";
import VRT_RECAP from "./fixtures/vrt-recap.json";
import VRT_ROW from "./fixtures/vrt-row.json";
import { Overview } from "./Overview";

// Vertiv as production serves it (recap, key stats) and as the branch's Query API answers from its
// real filings (events, earnings; captured read-only from hermes on 2026-11-08)
const VRT = "0001674101";
const RELEASE = "0001628280-26-067707";
const UIG = "0001628280-26-067393";
let earnings: EarningsResponse | null;
let events: EventsResponse | null;

function respond(url: string): Response {
  const p = new URL(url, "http://x").pathname.replace(/^\/api\/query/, "");
  if (p === `/v1/companies/${VRT}/earnings`) return earnings ? Response.json(earnings) : Response.json({ detail: "Not Found" }, { status: 404 });
  if (p === `/v1/companies/${VRT}/events`) return events ? Response.json(events) : Response.json({ detail: "Not Found" }, { status: 404 });
  if (p === "/v1/filings/0001628280-26-067893/recap") return Response.json(VRT_RECAP);
  if (p.endsWith("/financials")) return Response.json({ as_of: "", rows: [] });
  if (p.includes("/sections/1")) return Response.json({ sections: [] });
  return Response.json({ detail: "forbidden" }, { status: 403 });
}

let root: Root;
let container: HTMLDivElement;

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => respond(url)));
  earnings = structuredClone(VRT_EARNINGS) as EarningsResponse;
  events = structuredClone(VRT_EVENTS) as EventsResponse;
});

afterEach(() => {
  act(() => root.unmount());
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});

async function render(node: React.ReactNode) {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => root.render(node));
  for (let i = 0; i < 4; i++) await act(async () => {});
}

const $ = (sel: string) => container.querySelector<HTMLElement>(sel);
const $$ = (sel: string) => [...container.querySelectorAll<HTMLElement>(sel)];
const view = (over: Partial<Parameters<typeof EarningsView>[0]> = {}) => (
  <EarningsView token="t" companyId={VRT} name="Vertiv" canReadFilings canReadFinancials {...over} />
);

it("shows the release beside its 10-Q figures, its outlook and its adjustments, each with where to read it", async () => {
  await render(view());
  const seg = $$(".earnings-pick .seg button").map((b) => [b.textContent, b.getAttribute("aria-pressed")]);
  expect(seg).toEqual([["Sep 30, 2026", "true"], ["Jun 30, 2026", "false"]]);
  const release = $(".release-card")!;
  expect(release.querySelector(".release-headline")?.textContent).toMatch(/^Vertiv Reports Strong Third Quarter 2026 with Net Sales Growth of 61%/);
  expect(release.textContent).toContain("8-K filed Oct 28, 2026\u00a0· Results of operations, Regulation FD disclosure\u00a0· Exhibit 99.1");
  expect([...release.querySelectorAll("a")].find((a) => a.textContent === "Read the release")?.getAttribute("href"))
    .toBe(`#/filing/${VRT}/${RELEASE}/EX-99.1`);
  // the quarter's own figures from the 10-Q (the recap route), with the year-ago comparison
  const figures = $$("section.card").find((s) => s.querySelector("h3")?.textContent === "Reported figures")!;
  expect(figures.querySelector(".sub")?.textContent).toBe("10-Q filed Oct 28, 2026\u00a0· vs the same quarter a year ago");
  expect([...figures.querySelectorAll("thead th")].map((t) => t.firstChild?.textContent)).toEqual(["Reported figures", "FY2026 Q3", "FY2025 Q3", "YoY"]);
  const rows = [...figures.querySelectorAll("tbody tr")].map((r) => r.querySelector("td")?.textContent);
  expect(rows).toEqual(["Revenue", "Operating income", "Net income", "EPS (diluted)", "Free cash flow", "Gross margin", "Operating margin", "Net margin"]);
  expect(figures.querySelector("tbody tr td.n b")?.textContent).toBe("$4.31B");
  // the company asked about: a combined report is filed under each co-registrant (Southern Co's 10-Q)
  const asked = (vi.mocked(fetch).mock.calls as unknown as [string][]).map(([u]) => new URL(u, "http://x"))
    .filter((u) => u.pathname.endsWith("/v1/filings/0001628280-26-067893/recap"));
  expect(asked.map((u) => u.searchParams.get("company_id"))).toEqual([VRT]);
  // outlook: the release's own Guidance blocks, quoted line by line, each with its place in the release
  const blocks = $$(".release-block").filter((b) => b.closest("section")?.querySelector("h3")?.textContent === "Outlook stated in the release");
  expect(blocks.map((b) => b.querySelector(".rl.heading")?.textContent)).toEqual([
    "Fourth Quarter 2026 Guidance", "Full Year 2026 Guidance", "Updated Full Year and Fourth Quarter 2026 Guidance",
    "Fourth Quarter 2026 Guidance", "Full Year 2026 Guidance"]);
  expect([...blocks[3]!.querySelectorAll(".rl")].map((l) => l.textContent).slice(1, 3)).toEqual(["Net sales $4,313M - $4,513M", "Organic net sales growth(2)"]);
  const at = blocks[3]!.querySelector<HTMLAnchorElement>("a.reader-link")!.getAttribute("href")!;
  expect(at).toMatch(new RegExp(`^#/filing/${VRT}/${RELEASE}/EX-99\\.1\\?at=\\d+$`));
  expect(Number(at.split("at=")[1])).toBe(earnings!.quarters[0]!.outlook[3]!.citation.char_start);
  // adjustments: each reconciliation by its heading, its lines as written (folded until opened)
  const tables = $$(".release-table-box");
  expect(tables.map((t) => t.querySelector("summary")?.textContent)).toContain("Reconciliation from operating profit (loss) to adjusted operating profit (loss)");
  expect(tables[2]!.querySelector("pre")?.textContent).toContain("Adjusted operating profit (loss) $ 1,086.9 $ 595.6 $ 2,377.5 $ 1,421.6");
  // outside an analysis there's nothing to pin into
  expect($(".pin-btn")).toBeNull();
  // no beat or miss: the only mentions are the two that say there is none
  const said = container.textContent!.replace("no consensus or beat/miss in Tributary", "").replace("No beat or miss: Tributary holds no estimates.", "");
  expect(said).not.toMatch(/\bbeat|\bmiss|consensus/i);
});

it("shows the release's own tables as tables once the parser has them (parser v7, analyst test 4, finding 31)", async () => {
  earnings = structuredClone(VRT_EARNINGS_TABLES) as EarningsResponse;
  await render(view());
  const blocks = $$(".release-block").filter((b) => b.closest("section")?.querySelector("h3")?.textContent === "Outlook stated in the release");
  // the bullets stay lines; the guidance tables are tables: no more alternating label and value lines
  expect(blocks[0]!.querySelector("table")).toBeNull();
  const q4 = blocks[3]!.querySelector<HTMLTableElement>("table.release-grid")!;
  expect(blocks[3]!.querySelector(".rl")).toBeNull(); // its heading is the table's own head row
  expect([...q4.querySelectorAll("thead th")].map((t) => t.textContent)).toEqual(["", "Fourth Quarter 2026 Guidance"]);
  const rows = [...q4.querySelectorAll("tbody tr")].map((r) => [...r.querySelectorAll("td")].map((c) => c.textContent));
  expect(rows[0]).toEqual(["Net sales", "$4,313M - $4,513M"]);
  expect(rows.at(-1)).toEqual(["Adjusted diluted EPS growth(2)", "63% - 67%"]);
  // a reconciliation: columns as the release has them, its "$" with the figure, no monospace dump
  const box = $$(".release-table-box").find((t) => t.querySelector("summary")?.textContent === "Reconciliation from operating profit (loss) to adjusted operating profit (loss)")!;
  expect(box.querySelector("pre")).toBeNull();
  const recon = box.querySelector<HTMLTableElement>("table.release-grid")!;
  expect([...recon.querySelectorAll("thead th")].map((t) => t.textContent)).toEqual([
    "", "Three months ended September 30, 2026", "Three months ended September 30, 2025",
    "Nine months ended September 30, 2026", "Nine months ended September 30, 2025"]);
  const last = [...recon.querySelectorAll("tbody tr")].at(-1)!;
  expect([...last.querySelectorAll("td")].map((c) => c.textContent)).toEqual(["Adjusted operating profit (loss)", "$1,086.9", "$595.6", "$2,377.5", "$1,421.6"]);
  expect(last.className).toBe("total");
  // its heading is the summary's, not repeated over the table
  expect(box.querySelector(".rl.heading")).toBeNull();
});

it("switches quarters, and says what a quarter lacks instead of guessing", async () => {
  const q = earnings!.quarters[1]!;
  earnings!.quarters.push({ ...q, period_end: "2026-03-31", release: null, headline: null, outlook: [], adjustments: [],
    report: { accession_no: "0001628280-26-026556", form: "10-Q", filed: "2026-04-22" } });
  earnings!.quarters.unshift({ ...q, period_end: "2026-12-31", estimated: true, report: null, outlook: [], adjustments: [] });
  await render(view());
  // the newest quarter with a release opens: here the expected one, whose 10-K isn't filed yet; its results
  // are out, so it isn't "(expected)" beside its own release (Riley, test 10, finding 31)
  expect($(".release-card .sub")?.textContent).toMatch(/^Quarter ended Dec 31, 2026 \(results out .+; its 10-Q or 10-K isn't filed yet\)$/);
  expect(container.textContent).toContain("isn't filed yet, and the figures come from it");
  expect(container.textContent).toContain("This release has no section headed Outlook or Guidance");
  expect(container.textContent).toContain("No reconciliation table and no note with a dollar amount in the forms Tributary reads");
  expect(container.textContent).toContain("such as in a financial supplement filed as another exhibit");
  await act(async () => $$(".earnings-pick .seg button").find((b) => b.textContent?.startsWith("Mar 31, 2026"))!.click());
  expect($(".release-card")?.textContent).toContain("No earnings release (an 8-K with Item 2.02) for this quarter");
  expect(container.textContent).toContain("No release, so no outlook for this quarter.");
});

it("an older Query API without the route, and a plan without filings, each say so", async () => {
  earnings = null;
  await render(view());
  expect(container.textContent).toContain("Earnings releases aren't available here yet");
  act(() => root.unmount());
  await render(view({ canReadFilings: false }));
  expect(container.textContent).toContain("The earnings release is filing text, which your access doesn't include for Vertiv.");
  expect(vi.mocked(fetch).mock.calls.filter(([u]) => String(u).includes("/earnings"))).toHaveLength(1);
});

it("lists the 8-Ks since the last report and flags the balances an acquisition after it may have changed", async () => {
  await render(<EventsCard token="t" companyId={VRT} name="Vertiv" />);
  expect($(".events-card .sub")?.textContent).toBe("8-Ks filed after the quarter the latest 10-Q covers (ended Sep 30, 2026; filed Oct 28, 2026)");
  const box = $(".stale-box")!;
  expect(box.querySelector("b")?.textContent).toBe("⚑ Figures as of Sep 30, 2026 that a later 8-K may have changed");
  expect([...box.querySelectorAll("li")].map((l) => l.textContent)).toEqual([
    "Cash: before the Oct 27, 2026 8-K (Acquisition or disposition) and 1 more 8-K",
    "Debt: before the Oct 27, 2026 8-K (Acquisition or disposition) and 1 more 8-K",
    "Net debt: before the Oct 27, 2026 8-K (Acquisition or disposition) and 1 more 8-K",
    "Total assets: before the Oct 27, 2026 8-K (Acquisition or disposition) and 1 more 8-K"]);
  expect(box.textContent).toContain("no pro forma");
  const rows = $$("li.event");
  expect(rows.map((r) => r.querySelector(".event-date")?.textContent)).toEqual(["Oct 28, 2026", "Oct 27, 2026", "Oct 26, 2026"]);
  const uig = rows[1]!;
  expect([...uig.querySelectorAll(".event-head .tag")].map((t) => t.textContent)).toEqual([
    "8-K", "Acquisition or disposition", "Regulation FD disclosure", "may change cash, debt, net debt, total assets"]);
  expect(uig.querySelector(".event-excerpt")?.textContent).toMatch(/^Acquisition or disposition: “/);
  const read = [...uig.querySelectorAll("a")].find((a) => a.textContent === "Read the 8-K")!.getAttribute("href")!;
  expect(read).toMatch(new RegExp(`^#/filing/${VRT}/${UIG}/2\\.01\\?at=\\d+$`));
  expect([...uig.querySelectorAll("a")].find((a) => a.textContent === "Read the press release")?.getAttribute("href"))
    .toBe(`#/filing/${VRT}/${UIG}/EX-99.1`);
  expect(uig.querySelector("a.edgar-link")?.getAttribute("href")).toMatch(/^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/1674101\//);
  expect(uig.querySelector(".event-announced")).toBeNull(); // its 2.01 flags it
  // F1b: the Oct 26 8-K is Item 7.01 only; its press release says the KES acquisition is complete
  const kes = rows[2]!;
  expect([...kes.querySelectorAll(".event-head .tag")].map((t) => t.textContent)).toEqual([
    "8-K", "Regulation FD disclosure", "may change cash, debt, net debt, total assets"]);
  const note = kes.querySelector(".event-announced")!;
  expect(note.textContent).toMatch(/^⚑ A completed acquisition or disposition, read from its Item 7\.01 announcement \(it has no Item 2\.01\): the words “Completes Acquisition” in /);
  expect(note.querySelector("mark")?.textContent).toBe("“Completes Acquisition”");
  expect(note.textContent).toContain("“Vertiv Completes Acquisition of King Environmental Services Ltd.");
  expect(note.querySelector("a")?.getAttribute("href")).toMatch(new RegExp(`^#/filing/${VRT}/0001628280-26-067127/EX-99\\.1\\?at=\\d+$`));
  // the earnings release beside it (2.02 + 7.01) is never read
  expect(rows[0]!.querySelector(".event-announced")).toBeNull();
});

it("flags Vertiv's Sep 30 cash and net debt on the Overview's key stats, with the event, without a new figure", async () => {
  const row = VRT_ROW as unknown as ScreenerRow;
  await render(<Overview token="t" companyId={VRT} name="Vertiv" row={row} access={["financials", "filings"]} />);
  // Seal: a flagged balance is red with "*" (CSS: the text stays the figure), the event in the ledger's note
  const stat = (key: string) => $$(".ledger dl > div").find((d) => d.getAttribute("data-key") === key)!;
  expect(stat("net_debt_q").querySelector("dd")?.className).toContain("later");
  expect($$(".fnote p").map((p) => p.textContent)).toContain("*At Sep 30, 2026, before the Oct 27, 2026 8-K (Acquisition or disposition) and 1 more 8-K, which may have changed it.");
  // net debt is computed (debt less cash), so no mark (Riley 32): its card says how, and the flag
  expect(stat("net_debt_q").querySelector(".mk")).toBeNull();
  await act(async () => stat("net_debt_q").querySelector<HTMLElement>("dd button")!.click());
  const card = document.querySelector(".source-card")!.textContent!;
  expect(card).toContain("Net cash, computed: debt (long-term and due within a year) less cash and short-term investments.");
  expect(card).toContain("Net debt at Sep 30, 2026 is from before the Oct 27, 2026 8-K");
  expect(card).toContain("(net debt −$783.2M)");
  await act(async () => stat("net_debt_q").querySelector<HTMLElement>("dd button")!.click());
  // the figure itself is unchanged (a negative net debt reads as net cash, its exact figure in the hover)
  expect(stat("net_debt_q").querySelector("dt")?.textContent).toBe("Net cash");
  expect(stat("net_debt_q").querySelector(".figure")?.textContent).toBe("$783.2M");
  // cash is a balance the 10-Q states: ticked, agrees to the filing
  expect(stat("cash_q").querySelector(".mk-ok")).not.toBeNull();
  expect(stat("cash_q").querySelector("dd")?.className).toContain("later");
  // revenue leads in the hero, unflagged
  expect($(".ov-hero .flag-mark")).toBeNull();
  expect(stat("debt_to_equity_q").querySelector("dd")?.className ?? "").not.toContain("later"); // 2.01 doesn't list it
  expect($(".events-card h2")?.textContent).toBe("Since the last report");
  // the ledger already marks the figures: here the flags are one line, the no-pro-forma explanation its hover
  expect($(".events-card .stale-box")).toBeNull();
  expect($(".events-card .stale-line")?.textContent).toBe(
    "*Cash, debt, net debt and total assets are as of Sep 30, 2026; the Oct 27, 2026 8-K (Acquisition or disposition) and 1 more 8-K may have changed them.");
  expect($(".events-card .stale-line")?.getAttribute("title")).toContain("no pro forma");
  // one request for the card and the flags
  expect(vi.mocked(fetch).mock.calls.filter(([u]) => String(u).includes("/events"))).toHaveLength(1);
});

it("a foreign filer's 6-K results release beside its 20-F, worded as such (migration 095)", async () => {
  const q = earnings!.quarters[0]!;
  const sixK = { ...q.release!, form: "6-K", items: [], section_key: "EX-99.1" };
  // a Query API one release older recaps no 6-K (its 422): the quarter's figures read as before
  vi.stubGlobal("fetch", vi.fn(async (url: string) => (String(url).includes(`/filings/${RELEASE}/recap`)
    ? Response.json({ detail: "recaps are for 10-K and 10-Q filings" }, { status: 422 }) : respond(url))));
  earnings!.quarters = [
    { ...q, period_end: "2026-09-30", estimated: false, report: null, release: sixK,
      other_releases: [{ accession_no: "0001046179-26-000801", filed: "2026-11-13", filing_url: null }] },
    { ...q, period_end: "2025-12-31", estimated: false, release: null, headline: null, outlook: [], adjustments: [],
      other_releases: [], report: { accession_no: "0001628280-26-025362", form: "20-F", filed: "2026-04-16" } },
  ];
  await render(view());
  expect($(".release-card .sub")?.textContent).toBe("Period ended Sep 30, 2026");
  expect($(".release-card")?.textContent).toContain("6-K filed");
  expect($(".release-card")?.textContent).toContain("results release\u00a0· Exhibit 99.1");
  expect($(".release-card")?.textContent).toContain("Also stored for this period: 6-K of Nov 13, 2026");
  expect(container.textContent).toContain("files its annual report on Form 20-F or 40-F and its results on 6-K");
  await act(async () => $$(".earnings-pick .seg button").find((b) => b.textContent?.startsWith("Dec 31, 2025"))!.click());
  expect($(".release-card .sub")?.textContent).toBe("Fiscal year ended Dec 31, 2025");
  expect($(".release-card")?.textContent).toContain("No results release (a 6-K) stored for this year");
  // the 6-K's quarter was asked for by its end; no recap for a 20-F: its figures are by fiscal year, on the Financials tab
  expect(vi.mocked(fetch).mock.calls.filter(([u]) => String(u).includes("/recap")).map(([u]) => new URL(String(u), "http://x").search))
    .toEqual(["?period_end=2026-09-30"]);
});

it("an amended results release (a 6-K/A, stored since migration 258) is worded by its own form", async () => {
  const q = earnings!.quarters[0]!;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => (String(url).includes("/recap")
    ? Response.json({ detail: "recaps are for 10-K and 10-Q filings" }, { status: 422 }) : respond(url))));
  earnings!.quarters = [
    // beside a 6-K with figures, a 6-K/A of the quarter is listed by its own form
    { ...q, period_end: "2026-09-30", estimated: false, report: null,
      release: { ...q.release!, form: "6-K", items: [], section_key: "EX-99.1" },
      other_releases: [{ accession_no: "0001046179-26-000801", form: "6-K/A", filed: "2026-11-13", filing_url: null }] },
    // a quarter whose only results release is a 6-K/A (IAMGOLD's Q2 2024): its release, its recap asked for by its end
    { ...q, period_end: "2026-06-30", estimated: false, report: null,
      release: { ...q.release!, form: "6-K/A", items: [], section_key: "EX-99.1", filed: "2026-08-08" },
      other_releases: [] },
  ];
  await render(view());
  expect($(".release-card")?.textContent).toContain("Also stored for this period: 6-K/A of Nov 13, 2026");
  await act(async () => $$(".earnings-pick .seg button").find((b) => b.textContent?.startsWith("Jun 30, 2026"))!.click());
  expect($(".release-card")?.textContent).toContain("6-K/A filed Aug 8, 2026");
  expect($(".release-card")?.textContent).toContain("results release\u00a0· Exhibit 99.1");
  expect(vi.mocked(fetch).mock.calls.filter(([u]) => String(u).includes("/recap")).map(([u]) => new URL(String(u), "http://x").search))
    .toEqual(["?period_end=2026-09-30", "?period_end=2026-06-30"]);
});

it("a foreign filer's quarter read from its 6-K results release: the figures, no tick, the table and row (165)", async () => {
  const q = earnings!.quarters[0]!;
  earnings!.quarters = [{ ...q, period_end: "2026-09-30", estimated: false, report: null,
    release: { ...q.release!, form: "6-K", items: [], section_key: "EX-99.1" }, other_releases: [] }];
  const cell = (comparison: string, value: string, end: string, release: object | null, over = {}) => ({
    value, period_start: null, period_end: end, fiscal_period: comparison === "current" ? "FY2026 Q3" : "FY2025 Q3",
    calendar_period: null, value_source: "reported", freshness: { filed: "2026-10-15", ingested_at: "" },
    citation: { accession_no: RELEASE, form: "6-K", filed: "2026-10-15", xbrl_tag: release ? "release:EX-99.1/0/1/1" : "ifrs-full:Revenue",
      source_accessions: [RELEASE], filing_url: null, ...(release ? { release } : {}) }, ...over });
  const recap = { accession_no: RELEASE, company_id: VRT, form: "6-K", filed: "2026-10-15", period_end: "2026-09-30", as_of: "", note: "",
    flags: null, flags_unavailable: "one-time-item flags need filings access",
    metrics: [{ metric: "revenue", span: "quarter", unit: "TWD",
      current: cell("current", "1494243000000", "2026-09-30", { section: "EX-99.1", table: 0, row: 1, column: 1 }),
      prior_quarter: null,
      year_ago: cell("year_ago", "759690000000", "2025-09-30", null, { change: "734553000000", pct_change: "0.966913" }) }] };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => (String(url).includes(`/filings/${RELEASE}/recap`) ? Response.json(recap) : respond(url))));
  await render(view());
  const figures = $$(".card").find((c) => c.querySelector("h3")?.textContent === "Reported figures")!;
  expect(figures.querySelector(".sub")?.textContent).toBe("6-K filed Oct 15, 2026, against the same quarter a year ago");
  // in its own currency, never "$" (the recap ledger said "$1.49T" for New Taiwan dollars before)
  expect(figures.querySelector("tbody tr")?.textContent).toBe("RevenueTWD\u00a01.49TTWD\u00a0759.7B+96.7%");
  expect(figures.querySelector(".foot")?.textContent).toContain("read from its own tables where no XBRL covers the quarter, so those figures carry no tick");
  // the release's figure: no tick, its own words, the table and row, the reader at the release
  await act(async () => (figures.querySelector("td[data-cell]") as HTMLElement).click());
  const card = document.querySelector(".source-card")!;
  expect(card.querySelector(".mk-ok")).toBeNull();
  expect(card.querySelector(".sc-agree")?.textContent).toBe("from the press release");
  expect(card.textContent).toContain("EX-99.1, table 1, row 2");
  expect(card.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${VRT}/${RELEASE}/EX-99.1`);
});
