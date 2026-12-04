import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { excerpt } from "../company/Overview";
import type { StatementView } from "../company/statementView";
import { download } from "../download";
import { ACC, entry, fin, NVDA, nvdaRow, TESLA, TSLA } from "../fixtures";
import type { CompanyTab } from "../route";
import { ScopeContext, type Scope } from "../scope";
import { clearNewest } from "../thesis/useRevisit";
import type { ReleaseCell, ScreenerRow } from "../types";
import type { Saved } from "../workspaces/useSaved";
import { Company } from "./Company";

vi.mock("../download", () => ({ download: vi.fn() }));

const AAPL = "0000320193";
const K_ACC = "0001045810-26-000021";
const EIGHT_K = "0001045810-26-000080";
const tesla: ScreenerRow = { ...TESLA, filer_categories: null, state_of_incorporation: null };
const recapValue = (value: string, fiscal: string, over = {}) => ({
  value, period_start: null, period_end: "2026-07-26", fiscal_period: fiscal, calendar_period: null, value_source: "reported",
  citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", xbrl_tag: null, source_accessions: null, filing_url: null },
  freshness: { filed: "2026-08-26", ingested_at: "" }, ...over,
});
const RECAP = {
  accession_no: ACC, company_id: NVDA, form: "10-Q", filed: "2026-08-26", period_end: "2026-07-26", as_of: "", note: "",
  metrics: [{ metric: "revenue", span: "quarter", unit: "USD", current: recapValue("46743000000", "FY2027 Q2"),
    prior_quarter: recapValue("44062000000", "FY2027 Q1", { change: "2681000000", pct_change: "0.060846" }),
    year_ago: recapValue("30040000000", "FY2026 Q2", { change: "16703000000", pct_change: "0.556026" }) }],
  flags: [{ flag: "restructuring", section_key: "I-2", title: "Restructuring", matches: ["restructuring"],
    snippet: "a $184 million restructuring charge", citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", section_key: "I-2" } }],
};
const FILINGS = [
  { accession_no: EIGHT_K, form: "8-K", filed: "2026-08-26", period_of_report: "2026-08-26", document_url: null,
    sections: [{ section_key: "2.02", title: "Results", chars: 100 }, { section_key: "9.01", title: null, chars: 10 }, { section_key: "EX-99.1", title: null, chars: 9000 }] },
  { accession_no: ACC, form: "10-Q", filed: "2026-08-26", period_of_report: "2026-07-26", document_url: null,
    sections: [{ section_key: "I-2", title: "MD&A", chars: 30000 }] },
  { accession_no: K_ACC, form: "10-K", filed: "2026-02-26", period_of_report: "2026-01-25", document_url: null,
    sections: [{ section_key: "1", title: "Business", chars: 30000 }] },
];
const indexRow = (accession_no: string, form: string, filed: string, sections: number | null, over = {}) => ({
  accession_no, company_id: NVDA, name: "Nvidia", form, filed, accepted_at: null, period_of_report: null,
  filing_url: `https://www.sec.gov/Archives/edgar/data/1045810/${accession_no.replace(/-/g, "")}/`,
  document_url: null, sections, sections_available: !!sections, ...over,
});
const INDEX = [
  indexRow(EIGHT_K, "8-K", "2026-08-26", 3, { period_of_report: "2026-08-26" }),
  indexRow(ACC, "10-Q", "2026-08-26", 1, { period_of_report: "2026-07-26" }),
  indexRow("0001045810-26-000070", "4", "2026-08-20", 0),
  indexRow(K_ACC, "10-K", "2026-02-26", 1, { period_of_report: "2026-01-25" }),
];
let indexReadable = true;
let newerIndex: ReturnType<typeof indexRow>[] = [];
const CHANGES = {
  company_id: NVDA, accession_no: ACC, basis: "prior", as_of: "",
  sections: [{
    section_key: "II-1A", title: "Risk Factors", basis: "prior", stale: false,
    compared_to: { accession_no: "0001045810-26-000050", form: "10-Q", filed: "2026-05-28", period_of_report: null, section_key: "II-1A", document_url: null, filing_url: null },
    summary: { paragraphs: 40, prior_paragraphs: 39, unchanged: 37, minor_edits: 1, numbers_only: 0, new: 1, removed: 0, rewritten: 1 },
    changes: [
      { kind: "new", similarity: null, text: "Export controls on our data center products may tighten.", prior_text: null, words: null,
        citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", period_of_report: null, section_key: "II-1A", document_url: null, char_start: 0, char_end: 10 }, prior_citation: null },
      { kind: "rewritten", similarity: 0.7, text: "x", prior_text: "y", words: [["=", "Demand"], ["-", "may"], ["+", "could"], ["=", "fall."]],
        citation: null, prior_citation: null },
    ],
    freshness: { filed: "", ingested_at: "", computed_at: "" },
  }],
};

const note = (kind: string, severity: string, over = {}) => ({
  company_id: NVDA, kind, severity, metric: "revenue", period_end: "2025-04-27", date: "2025-04-27", detail: {}, checked_at: null, filings: [], ...over,
});
const NOTES = {
  company_id: NVDA, as_of: "", checked_at: new Date(Date.now() - 3 * 3600_000).toISOString(),
  notes: [
    note("companyfacts_behind", "warning", { metric: null, period_end: null, date: "2026-08-27",
      detail: { missing_filings: 1, missing_filed: "2026-08-27", facts_latest_filed: "2026-05-28" },
      filings: [{ role: "missing", accession_no: "0001045810-26-000099", form: "10-Q", filed: "2026-08-27",
        filing_url: "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000099/" }] }),
    note("restatement", "info", { date: "2026-02-26",
      detail: { original_accession: "0001045810-25-000050", original_filed: "2025-05-28", restated_accession: K_ACC, restated_filed: "2026-02-26", change: 0.0123 },
      filings: [
        { role: "original", accession_no: "0001045810-25-000050", form: "10-Q", filed: "2025-05-28", filing_url: "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000050/" },
        { role: "restated", accession_no: K_ACC, form: "10-K", filed: "2026-02-26", filing_url: null },
      ] }),
    note("derived_quarters", "info", { period_end: "2026-01-25", detail: { quarters: 9, first_period_end: "2017-01-29", latest_period_end: "2026-01-25" } }),
    note("series_gap", "warning", { metric: "capex", period_end: "2019-07-28", detail: { missing_from: "2019-01-28", missing_to: "2019-04-28" } }),
  ],
};

let rowFor: (id: string) => ScreenerRow = () => nvdaRow();
/** a test's own answer for a request, or null for the usual one */
let override: ((u: URL) => Response | null) | null = null;

function respond(url: string): Response {
  const u = new URL(url, "http://x");
  const p = u.pathname;
  if (p === "/api/query/v1/screener") {
    return Response.json({ as_of: "", total: 1, limit: 1, offset: 0, sort: "name", columns: [], rows: [rowFor(u.searchParams.get("company_id")!)] });
  }
  if (p.endsWith("/expected-filings")) {
    return Response.json({ company_id: NVDA, as_of: "2026-10-21", method: "Estimate, not a filing.", expected: [entry().next_expected] });
  }
  const ungranted = p.includes(TSLA);
  if (p.endsWith("/recap")) return ungranted ? Response.json({ detail: "no" }, { status: 403 }) : Response.json(RECAP);
  if (p.includes("/sections/1")) {
    return Response.json({ sections: [{ section_key: "1", title: "Business", text: "NVIDIA pioneered accelerated computing. We sell GPUs.", truncated: true,
      total_chars: 30000, citation: { accession_no: K_ACC, form: "10-K", filed: "2026-02-26", document_url: null } }] });
  }
  if (p.endsWith("/filing-index")) {
    // public metadata: every user gets it; sections only where filings are readable
    const forms = u.searchParams.getAll("form");
    const offset = Number(u.searchParams.get("offset") ?? 0);
    const rows = [...newerIndex, ...INDEX].filter((f) => !forms.length || forms.includes(f.form))
      .map((f) => (indexReadable ? f : { ...f, sections: null, sections_available: false }));
    return Response.json({ as_of: "", forms, from: null, to: null, limit: 25, offset, has_more: offset === 0 && !forms.length, filings: rows });
  }
  if (ungranted) return Response.json({ detail: "not permitted" }, { status: 403 });
  if (override) {
    const r = override(u);
    if (r) return r;
  }
  if (p.endsWith("/financials")) {
    const view = u.searchParams.get("view");
    const metrics = u.searchParams.getAll("metrics");
    return Response.json({ as_of: "", rows: [
      fin("revenue", "2026-04-26", "44062000000", "FY2027 Q1"),
      fin("revenue", "2026-07-26", "46743000000", "FY2027 Q2"),
      fin("operating_margin", "2026-07-26", "0.6", "FY2027 Q2"),
      ...(view === "ttm" ? [fin("revenue", "2026-01-25", "130497000000", "FY2026 Q4")] : []),
    ].filter((r) => metrics.includes(r.metric) && !(noMargin && r.metric === "operating_margin")) });
  }
  if (p.endsWith("/segments")) return Response.json({ as_of: "", rows: [] });
  if (p.endsWith("/data-notes")) return Response.json(NOTES);
  if (p.endsWith("/changes")) return Response.json(CHANGES);
  if (p.endsWith("/filings")) return Response.json({ filings: FILINGS });
  if (p.endsWith("/peers")) {
    return Response.json({ company_id: NVDA, as_of: "", columns: [], method: "Same 4-digit SIC first.",
      company: { ...nvdaRow(), revenue_band: ">=$100B" },
      peers: [
        { ...nvdaRow({ ...entry({ company_id: AAPL, name: "Apple", tickers: ["AAPL"] }), filer_categories: null, state_of_incorporation: null }),
          match: { sic_level: 3, same_filer_category: true, revenue_band: ">=$100B", same_revenue_band: true } },
        { ...tesla, match: { sic_level: 2, same_filer_category: false, revenue_band: null, same_revenue_band: false } },
        ...Array.from({ length: morePeers }, (_, i) => ({
          ...nvdaRow({ ...entry({ company_id: String(1000000000 + i), name: `Peer ${i}`, tickers: [`P${i}`] }), filer_categories: null, state_of_incorporation: null }),
          match: { sic_level: 2, same_filer_category: false, revenue_band: null, same_revenue_band: false },
        })),
      ] });
  }
  return Response.json({ detail: "not found" }, { status: 404 });
}

let root: Root;
let container: HTMLDivElement;
const onWatch = vi.fn(async () => {});
const onChart = vi.fn();
const onChartMany = vi.fn();
const onAsk = vi.fn();
let noMargin = false;
let morePeers = 0;
/** the Filings tab opened by an alert's link (`?changes=<accession>`) */
let changesFor: string | undefined;

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => respond(url)));
  rowFor = () => nvdaRow({ access: ["filings", "financials"] });
  indexReadable = true;
  changesFor = undefined;
  newerIndex = [];
  clearNewest();
  noMargin = false;
  morePeers = 0;
  override = null;
  [onWatch, onChart, onChartMany, onAsk].forEach((f) => f.mockClear());
});

afterEach(() => {
  act(() => root.unmount());
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
  window.location.hash = "";
});

async function render(tab: CompanyTab = "overview", companyId = NVDA, scope: Scope | null = null, statements?: StatementView, asOf?: string) {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () =>
    root.render(
      <ScopeContext.Provider value={scope}>
        <Company token="t" companyId={companyId} tab={tab} statements={statements} changes={changesFor} asOf={asOf} watched={false} onWatch={onWatch}
          onChart={onChart} onChartMany={onChartMany} onAsk={onAsk} />
      </ScopeContext.Provider>,
    ),
  );
  for (let i = 0; i < 3; i++) await act(async () => {});
}

const $ = (sel: string) => container.querySelector<HTMLElement>(sel);
const paths = () => vi.mocked(fetch).mock.calls.map(([u]) => new URL(String(u), "http://x"));
const button = (text: string) => [...container.querySelectorAll("button")].find((b) => b.textContent === text)!;
/** The Statements view menu (a Radix DropdownMenu: ArrowDown opens it), then one of its options. */
const viewItem = async (text: string) => {
  for (let i = 0; i < 3; i++) await act(async () => new Promise((r) => setTimeout(r, 0)));
  await act(async () => { $(".view-menu")!.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true })); });
  for (let i = 0; i < 3; i++) await act(async () => new Promise((r) => setTimeout(r, 0)));
  return [...document.querySelectorAll<HTMLElement>('[role="menuitemcheckbox"]')].find((i) => i.textContent === text);
};
const click = (el: Element | null | undefined) => act(async () => (el as HTMLElement).click());
/** Opens a figure's source card (a click) and returns it; clicking again closes it. */
const cardOf = async (el: Element | null | undefined) => {
  await click(el);
  return document.querySelector<HTMLElement>(".source-card");
};
/** The header's More menu (a Radix DropdownMenu: ArrowDown on its button opens it), then one of its items. */
const moreItem = async (text: string) => {
  // a menu closed a moment ago returns focus to its button on a timer: let it, or it closes this one
  for (let i = 0; i < 3; i++) await act(async () => new Promise((r) => setTimeout(r, 0)));
  await act(async () => { $('button[aria-label="More actions"]')!.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true })); });
  for (let i = 0; i < 3; i++) await act(async () => new Promise((r) => setTimeout(r, 0)));
  const items = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')];
  return items.find((i) => i.textContent === text);
};

it("L5: the header offers the analysis beside New thesis and New model, and the forms say which is which", async () => {
  const PID = "22222222-2222-4222-8222-222222222222";
  const savedWith = (workspaces: object[]) => ({ list: { state: "ok", workspaces }, version: 0 }) as unknown as Saved;
  const show = async (saved: Saved) => {
    container = document.createElement("div");
    document.body.append(container);
    root = createRoot(container);
    await act(async () => root.render(
      <Company token="t" companyId={NVDA} tab="overview" watched={false} onWatch={onWatch} onChart={onChart}
        onChartMany={onChartMany} onAsk={onAsk} saved={saved} />,
    ));
    for (let i = 0; i < 3; i++) await act(async () => {});
  };
  await show(savedWith([]));
  const start = [...container.querySelectorAll("a.btn")].find((a) => a.textContent === "Start an analysis")!;
  expect(start.getAttribute("href")).toBe(`#/analysis?start=${NVDA}`);
  expect(start.getAttribute("title")).toContain("New thesis and New model make a single item instead");
  // Chart, Ask, New thesis and New model sit in the header's ··· menu (Compare is a button beside it)
  await click(await moreItem("New thesis"));
  expect($("form.save-form")?.textContent).toContain("A thesis on its own, in a workspace");
  expect($(".new-work-why a")?.getAttribute("href")).toBe(`#/analysis?start=${NVDA}`);
  act(() => root.unmount());
  await show(savedWith([{ workspace_id: PID, name: "Nvidia", created_at: "", updated_at: "", items: [],
    project: { companyId: NVDA, peers: [], notes: "", done: [] } }]));
  expect([...container.querySelectorAll("a.btn")].find((a) => a.textContent === "Open analysis")?.getAttribute("href")).toBe(`#/analysis/${PID}`);
});

it("heads the page with public metadata, the next expected filing and the tabs", async () => {
  await render();
  const screen = paths().find((u) => u.pathname === "/api/query/v1/screener")!;
  expect(screen.searchParams.getAll("company_id")).toEqual([NVDA]);
  expect($("h1")?.textContent).toBe("Nvidia");
  const head = $(".co-head")!.textContent!;
  // Seal: each fact its own item in the meta row (no dotted string); where it's incorporated in words
  expect($(".co-head .co-listing")?.textContent).toBe("NVDA on Nasdaq");
  const facts = [...$(".co-head .co-meta")!.children].map((c) => c.textContent);
  expect(facts).toEqual(expect.arrayContaining(["Fiscal year ends in January", "Large accelerated filer", "Incorporated in Delaware"]));
  // the SEC's industry and its code in the crumb (spec §4)
  expect($(".co-head .crumb")?.textContent).toContain("Semiconductors & Related Devices");
  expect(head).not.toContain("incorporated in DE");
  expect(head).toContain("Next 10-Q, for the period ending Oct 25, 2026, expected around Nov 19, 2026");
  expect([...container.querySelectorAll(".tabs a")].map((a) => [a.textContent, a.getAttribute("href")])).toEqual([
    ["Overview", `#/company/${NVDA}`], ["Earnings", `#/company/${NVDA}/earnings`], ["Statements", `#/company/${NVDA}/statements`], ["Revenue", `#/company/${NVDA}/revenue`],
    ["Segments", `#/company/${NVDA}/segments`],
    ["Ratios", `#/company/${NVDA}/ratios`], ["Filings", `#/company/${NVDA}/filings`], ["Data notes", `#/company/${NVDA}/notes`],
    ["Peers", `#/company/${NVDA}/peers`],
  ]);
  expect($('.tabs a[aria-current="page"]')?.textContent).toBe("Overview");
  await click(button("+ Watch"));
  expect(onWatch).toHaveBeenCalledWith(true);
  expect([...container.querySelectorAll(".co-acts a.btn")].find((a) => a.textContent === "Compare")?.getAttribute("href")).toBe(`#/compare?target=${NVDA}`);
  await click(await moreItem("Chart"));
  expect(onChart).toHaveBeenCalledWith();
});

it("overview: a slow recap says so plainly and can be retried", async () => {
  let answers = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const u = new URL(url, "http://x");
    if (u.pathname.endsWith("/recap")) {
      answers += 1;
      return answers === 1
        ? Response.json({ detail: "query took longer than 5s; narrow it (fewer companies, columns or periods)" }, { status: 503 })
        : Response.json(RECAP);
    }
    return respond(url);
  }));
  await render();
  for (let i = 0; i < 3; i++) await act(async () => {});
  const panel = container.querySelector(".errpanel")!;
  expect(panel.textContent).toContain("The server didn't answer in time.");
  expect(container.textContent).not.toMatch(/narrow|Query API/);
  await act(async () => panel.querySelector("button")!.click());
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(container.querySelector(".errpanel")).toBeNull();
  expect($(".flags")?.textContent).toContain("restructuring");
});

it("overview: without flags the recap still renders and says why", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const u = new URL(url, "http://x");
    if (u.pathname.endsWith("/recap")) {
      return Response.json({ ...RECAP, flags: null, flags_unavailable: "one-time-item flags couldn't be read just now" });
    }
    return respond(url);
  }));
  await render();
  for (let i = 0; i < 3; i++) await act(async () => {});
  const recap = [...container.querySelectorAll("table")].find((t) => t.textContent?.includes("QoQ"))!;
  expect(recap.querySelector("tbody tr")?.textContent).toContain("$46.74B");
  expect(container.textContent).toContain("One-time-item flags couldn't be read just now.");
});

it("overview and balance sheet: Ford's net debt says it includes Ford Credit's borrowings (055, consolidated)", async () => {
  const FORD = "0000037996";
  rowFor = () => nvdaRow({ ...entry({ company_id: FORD, name: "Ford Motor", tickers: ["F"] }), access: ["filings", "financials"] });
  await render("overview", FORD);
  expect($(".debt-note")?.textContent).toContain("include Ford Credit's borrowings");
  // net debt is computed, so no seal (Riley 32): the row's hover carries how, the source and the note
  const stat = [...container.querySelectorAll(".ledger dl > div")].find((d) => d.getAttribute("data-key") === "net_debt_q")!;
  expect((await cardOf(stat.querySelector("dd button")))?.textContent).toContain("include Ford Credit's borrowings");
  await act(async () => root.unmount());
  container.remove();
  await render("statements", FORD, null, { kind: "bs" });
  expect($(".debt-note")?.getAttribute("role")).toBe("note");
  await act(async () => root.unmount());
  container.remove();
  rowFor = () => nvdaRow({ access: ["filings", "financials"] });
  await render("overview");
  expect($(".debt-note")).toBeNull();  // NVIDIA has no finance arm
});

it("overview: a 20-F filer's sections say it files 20-Fs and 6-Ks, and ask for no 8-Ks (analyst test 4)", async () => {
  const BIRK = "0001977102";
  const f20 = { period_end: "2025-12-31", accession_no: "0001977102-26-000004", form: "6-K", filed: "2026-02-12" };
  rowFor = () => nvdaRow({ ...entry({ company_id: BIRK, name: "Birkenstock Holding", tickers: ["BIRK"] }), access: ["filings", "financials"],
    sources: { revenue_ttm: { ...f20, form: "20-F" }, revenue_q: f20, cash_q: f20, eps_diluted_q: f20, revenue_growth_ttm: f20 } });
  // its latest quarter is a 6-K's: a Query API one release older recaps none (its 422), so the panel says why as before
  vi.stubGlobal("fetch", vi.fn(async (url: string) => (new URL(url, "http://x").pathname.endsWith("/recap")
    ? Response.json({ detail: "recaps are for 10-K and 10-Q filings" }, { status: 422 }) : respond(url))));
  await render("overview", BIRK);
  const folio = (name: string) => [...container.querySelectorAll(".folio")].find((f) => f.querySelector(".rubric")?.textContent?.startsWith(name));
  expect(folio("Latest quarter")?.textContent).toContain("Birkenstock Holding files as a foreign private issuer: annual reports on Form 20-F and interim reports on Form 6-K");
  expect(folio("Latest quarter")?.textContent).not.toContain("No 10-Q or 10-K values");
  expect(folio("Since the last report")?.textContent).toContain("current reports on Form 6-K, not 8-Ks");
  expect(folio("Business")?.textContent).toContain("describes its business in its 20-F annual report");
  // no 8-K list and no 10-K Item 1 asked for a company that files none; the 6-K's quarter, once
  expect(paths().some((u) => u.pathname.endsWith("/events") || u.pathname.includes("/sections"))).toBe(false);
  expect(paths().filter((u) => u.pathname.includes("/recap")).map((u) => u.pathname + u.search)).toEqual([`/api/query/v1/filings/${f20.accession_no}/recap`]);
});

it("overview: a foreign filer's quarter read from its 6-K results release, in its currency, without the tick (165)", async () => {
  const TSMC = "0001046179";
  const SIX_K = "0001046179-26-000726";
  const s6k = { period_end: "2026-09-30", accession_no: SIX_K, form: "6-K", filed: "2026-10-15" };
  rowFor = () => nvdaRow({ ...entry({ company_id: TSMC, name: "Taiwan Semiconductor", tickers: ["TSM"] }), access: ["filings", "financials"],
    sources: { revenue_ttm: s6k, revenue_q: s6k, revenue_growth_ttm: s6k, cash_q: { ...s6k, form: "20-F", period_end: "2025-12-31" } } });
  const cite = (acc: string, form: string, release?: ReleaseCell) => ({ accession_no: acc, form, filed: form === "20-F" ? "2026-04-16" : "2026-10-15",
    xbrl_tag: release ? "release:EX-99.1/0/1/1" : "ifrs-full:Revenue", source_accessions: [acc], filing_url: null, ...(release ? { release } : {}) });
  const cell = { section: "EX-99.1", table: 0, row: 1, column: 1 };
  const value = (v: string, end: string, fiscal: string, citation: object, over = {}) => ({ value: v, period_start: null, period_end: end, fiscal_period: fiscal,
    calendar_period: null, value_source: "reported", citation, freshness: { filed: "2026-10-15", ingested_at: "" }, ...over });
  const RELEASE_RECAP = { ...RECAP, accession_no: SIX_K, company_id: TSMC, form: "6-K", filed: "2026-10-15", period_end: "2026-09-30", flags: [],
    metrics: [{ metric: "revenue", span: "quarter", unit: "TWD",
      current: value("1494243000000", "2026-09-30", "FY2026 Q3", cite(SIX_K, "6-K", cell)),
      prior_quarter: value("1270400000000", "2026-06-30", "FY2026 Q2", cite("0001046179-26-000451", "6-K", { ...cell, table: 2 }), { change: "223843000000", pct_change: "0.176199" }),
      year_ago: value("759690000000", "2025-09-30", "FY2025 Q3", cite("0001046179-25-000300", "6-K"), { change: "734553000000", pct_change: "0.966913" }) }] };
  // the twelve months: three quarters from the releases, the fiscal Q4 the 20-F's year less nine months
  const q = (end: string, v: string, fiscal: string, citation: ReturnType<typeof cite>, over = {}) => fin("revenue", end, v, fiscal, { unit: "TWD", citation, ...over });
  const quarters = [
    q("2025-12-31", "868460000000", "FY2025 Q4", cite("0001046179-26-000210", "20-F"), { value_source: "derived" }),
    q("2026-03-31", "1134100000000", "FY2026 Q1", cite("0001046179-26-000199", "6-K", cell)),
    q("2026-06-30", "1270400000000", "FY2026 Q2", cite("0001046179-26-000451", "6-K", cell)),
    q("2026-09-30", "1494243000000", "FY2026 Q3", cite(SIX_K, "6-K", cell)),
  ];
  const ttm = q("2026-09-30", "4767203000000", "FY2026 Q3", cite(SIX_K, "6-K"), {
    value_source: "derived", inputs: { quarters: quarters.map((r) => ({ period_end: r.period_end, value: r.value, accession_no: r.citation.accession_no })) } });
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const u = new URL(url, "http://x");
    if (u.pathname.endsWith(`/filings/${SIX_K}/recap`)) return Response.json(RELEASE_RECAP);
    if (u.pathname.endsWith("/financials")) return Response.json({ as_of: "", currency: "TWD", rows: u.searchParams.get("view") === "ttm" ? [ttm] : quarters });
    return respond(url);
  }));
  await render("overview", TSMC);
  const folio = (name: string) => [...container.querySelectorAll(".folio")].find((f) => f.querySelector(".rubric")?.textContent?.startsWith(name))!;
  // the latest quarter: the 6-K's, its release figures in New Taiwan dollars, the foot saying why there is no tick
  const latest = folio("Latest quarter");
  expect(latest.textContent).toContain("6-K filed Oct 15, 2026");
  expect(latest.textContent).not.toContain("no quarterly recap here");
  expect(latest.querySelector("th .src")?.textContent).toBe("6-K Oct 15, 2026");
  expect(latest.querySelector("tbody tr")?.textContent).toBe("RevenueTWD\u00a01.49TTWD\u00a01.27T+17.6%TWD\u00a0759.7B+96.7%");
  expect(latest.querySelector(".foot")?.textContent).toContain("A 6-K's figures are read from its results release's own tables");
  const card = (await cardOf(latest.querySelector("td[data-cell]")))!;
  expect(card.querySelector(".mk-ok")).toBeNull();
  expect(card.querySelector(".sc-agree")?.textContent).toBe("from the press release");
  expect(card.textContent).toContain("TWD\u00a01,494,243\u00a0million");
  expect(card.textContent).toContain("EX-99.1, table 1, row 2");
  expect(card.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${TSMC}/${SIX_K}/EX-99.1`);
  await click(latest.querySelector("td[data-cell]"));
  // the year-ago quarter is a 6-K's own XBRL: it keeps the tick
  const ago = (await cardOf(latest.querySelectorAll("td[data-cell]")[2]))!;
  expect(ago.querySelector(".mk-ok")).not.toBeNull();
  await click(latest.querySelectorAll("td[data-cell]")[2]);
  // the footing: release quarters unmarked, the fiscal Q4 derived from the 20-F, both said on the legend's line
  const terms = [...container.querySelectorAll(".footing .term:not(.tot)")];
  expect(terms.map((t) => [t.querySelector(".v")?.textContent, !!t.querySelector(".mk")])).toEqual([
    ["0.87", true], ["1.13", false], ["1.27", false], ["1.49", false]]);
  expect(terms[0]!.querySelector(".mk-d")).not.toBeNull();
  const legend = $(".ov-hero .mk-legend")!.textContent!;
  expect(legend).toContain("derived: the 20-F's year less its first three quarters");
  expect(legend).toContain("no mark: read from the press release's table");
  expect($(".qbars-key")?.textContent).toContain("Fiscal Q4, derived from the 20-F");
});

it("overview: a once-a-year filer's revenue chart says why it has no quarters (Riley, test 10, finding 28)", async () => {
  const BIRK = "0001977102";
  const f20 = { period_end: "2025-12-31", accession_no: "0001977102-26-000004", form: "20-F", filed: "2026-02-12" };
  rowFor = () => nvdaRow({ ...entry({ company_id: BIRK, name: "Birkenstock Holding", tickers: ["BIRK"] }), access: ["filings", "financials"],
    sources: { revenue_ttm: f20, revenue_q: f20, cash_q: f20 } });
  override = (u) => (u.pathname.endsWith("/financials") ? Response.json({ as_of: "", rows: [] }) : null);
  await render("overview", BIRK);
  expect(container.textContent).toContain("Birkenstock Holding reports once a year (Form 20-F), so there is no quarterly revenue to chart.");
});

it("overview: a company with figures but no revenue says no revenue is reported, never that there is no data", async () => {
  override = (u) => (u.pathname.endsWith("/financials") ? Response.json({ as_of: "", rows: [] }) : null);
  await render("overview");
  expect(container.textContent).toContain("No revenue reported: Nvidia's filings state no revenue figure yet, or none could be read.");
});

const TTM_EPS = fin("eps_diluted", "2026-07-26", "4.9085", "FY2027 Q2", {
  value_source: "derived", as_filed: null, splits: [],
  derivation: { method: "ttm_eps", inputs: [
    { role: "FY2026 Q3", metric: "eps_diluted", period_end: "2025-10-26", value: "1.3", accession_no: ACC, form: "10-Q" },
    { role: "FY2026 Q4", metric: "eps_diluted", period_end: "2026-01-25", value: "1.7585", accession_no: K_ACC, form: "10-K", derived: true },
    { role: "FY2027 Q1", metric: "eps_diluted", period_end: "2026-04-26", value: "2.39", accession_no: ACC, form: "10-Q" },
    { role: "FY2027 Q2", metric: "eps_diluted", period_end: "2026-07-26", value: "2.46", accession_no: ACC, form: "10-Q" }] },
});
const perShareTtm = (u: URL) => u.pathname.endsWith("/per-share") && u.searchParams.get("view") === "ttm"
  ? Response.json({ company_id: NVDA, view: "ttm", shares: "adjusted", splits: [], rows: [TTM_EPS] }) : null;

it("overview: key stats with periods, the latest quarter recap with flags, and Item 1", async () => {
  override = perShareTtm;
  await render();
  // the hero: twelve-month revenue with its mark, Σ for four quarters added up from a 10-Q (spec §5); its card says how
  const hero = $(".ov-hero .fig-hero")!;
  expect(hero.querySelector(".v")?.textContent).toBe("$165.2B");
  expect(hero.querySelector(".mk-sum")).not.toBeNull();
  expect((await cardOf(hero))?.textContent).toContain("Revenue, the four quarters to Jul 26, 2026 added up.");
  await click(hero);
  expect($(".ov-label")?.textContent).toBe("Revenue\u00a0· the twelve months to Jul 26, 2026\u00a0· USD");
  // the rest of the twelve months: a ledger, each figure a button with its mark; the period they share is in its line
  expect([...container.querySelectorAll(".rubric")].find((r) => r.textContent?.startsWith("The rest of the twelve months"))?.textContent).toContain("As filed, to Jul 26, 2026");
  expect([...container.querySelectorAll(".ledger dl > div")].some((d) => d.getAttribute("data-key") === "revenue_ttm")).toBe(false);
  // EPS for the twelve months like the block's other flows (Riley, test 10, finding 1: it was the quarter's,
  // sealed): /per-share's TTM, the four quarters added: Σ, never the tick
  const eps = [...container.querySelectorAll(".ledger dl > div")].find((d) => d.getAttribute("data-key") === "eps_diluted_ttm")!;
  expect(eps.querySelector("dt")?.textContent).toBe("EPS (diluted)");
  expect(eps.querySelector(".figure")?.textContent).toBe("$4.91");
  expect(eps.querySelector(".mk-sum")).not.toBeNull();
  expect(eps.querySelector(".mk-ok")).toBeNull();
  const epsCard = (await cardOf(eps.querySelector("dd button")))!.textContent!;
  expect(epsCard).toContain("EPS (diluted), the four quarters' diluted EPS added, on today's share basis");
  expect(epsCard).toContain("FY2026 Q4 $1.76 (derived)");
  await click(eps.querySelector("dd button"));
  expect(paths().find((u) => u.pathname.endsWith("/per-share"))?.searchParams.get("quarters")).toBe("1");
  // a balance stays the quarter end's, ticked: it agrees to its 10-Q, and its card opens that filing at its statements
  const cash = [...container.querySelectorAll(".ledger dl > div")].find((d) => d.getAttribute("data-key") === "cash_q")!;
  expect(cash.querySelector(".mk-ok")).not.toBeNull();
  const cashCard = (await cardOf(cash.querySelector("dd button")))!;
  expect(cashCard.textContent).toContain("agrees to the filing");
  expect(cashCard.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${ACC}/I-1`);
  await click(cash.querySelector("dd button"));
  // the legend under the ledger says what each mark means, and that an unmarked figure is a ratio or difference
  expect($(".ov-rest .mk-legend")?.textContent).toContain("agrees to the filing");
  // a figure that isn't a plain one reads as a dash and a letter, explained on the same line
  expect($(".ov-rest .mk-legend")?.textContent).toContain("a not reported");
  // the year as a sentence, without a mark of its own (the hero carries it)
  expect($(".story")?.textContent).toContain("In the twelve months to July 26, 2026, Nvidia reported revenue of $165.2\u00a0billion, up 69.0% on the year before.");
  expect($(".story a.seal-link")).toBeNull();
  expect(paths().some((u) => u.pathname === `/api/query/v1/filings/${ACC}/recap`)).toBe(true);
  // the latest quarter: a ledger whose columns name their quarter, end and filing; a change coloured by its direction
  const recap = [...container.querySelectorAll("table")].find((t) => t.textContent?.includes("QoQ"))!;
  expect([...recap.querySelectorAll("th")].map((t) => t.firstChild?.textContent)).toEqual(["Latest quarter", "FY2027 Q2", "FY2027 Q1", "QoQ", "FY2026 Q2", "YoY"]);
  expect(recap.querySelector("th .src")?.textContent).toBe("10-Q Aug 26, 2026");
  expect(recap.querySelector("tbody tr")?.textContent).toBe("Revenue$46.74B$44.06B+6.1%$30.04B+55.6%");
  expect(recap.querySelectorAll("td.gain")).toHaveLength(2);
  // one tab stop for the table; its figures open their cards
  expect(recap.querySelectorAll('[data-cell][tabindex="0"]')).toHaveLength(1);
  expect((await cardOf(recap.querySelector("td[data-cell]")))?.textContent).toContain("$46,743\u00a0million");
  expect($(".flags")?.textContent).toContain("a $184 million restructuring charge");
  expect($(".flags a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${ACC}/I-2`);
  expect($(".excerpt")?.textContent).toBe("NVIDIA pioneered accelerated computing. We sell GPUs.");
  expect([...container.querySelectorAll("a")].find((a) => a.textContent === "Read Item 1")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${K_ACC}/1`);
  // revenue by quarter: bars at their value, the latest in ink, the same figures as a table on request
  const bars = $(".qbars")!;
  expect(bars.getAttribute("aria-label")).toBe("Revenue by quarter, USD billions: FY2027 Q1 44.06, FY2027 Q2 46.74".replace("FY2027 Q1", "Q1 FY27").replace("FY2027 Q2", "Q2 FY27"));
  expect(bars.querySelectorAll(".qbar")).toHaveLength(2);
  expect(bars.querySelector(".qbar.last i")?.textContent).toBe("46.74");
  await click(button("View as table"));
  expect([...container.querySelectorAll(".ov-bars-t tbody td[data-cell]")].map((td) => td.textContent)).toEqual(["44.06", "46.74"]);
  const fin = paths().find((u) => u.pathname.endsWith("/financials") && u.searchParams.get("view") === "quarter")!;
  expect(fin.searchParams.getAll("metrics")).toEqual(["revenue"]);
});

it("an ungranted company shows its metadata and says what its plan doesn't cover", async () => {
  rowFor = () => tesla;
  await render("overview", TSLA);
  expect($("h1")?.textContent).toBe("Tesla");
  // no access marks in the masthead: a plan short of a tier says so quietly in words; the CIK's hover is the CIK's (Riley, test 10, 74)
  expect($(".tier")).toBeNull();
  expect($(".co-access")?.textContent).toBe("Your plan: metadata only");
  expect($(".co-cik")?.getAttribute("title")).toBe("The SEC's number for this company (its Central Index Key)");
  expect(container.textContent).toContain("Financials for Tesla aren't included in your access");
  expect(container.textContent).toContain("The recap needs financials for Tesla");
  expect(container.textContent).toContain("needs the pro plan and a grant for Tesla");
  // no value or text requests for it at all
  expect(paths().some((u) => /recap|financials|sections/.test(u.pathname))).toBe(false);
  expect(await moreItem("Chart")).toBeUndefined();
});

it("statements: what's chosen comes from the address and goes back to it", async () => {
  await render("statements", NVDA, null, { kind: "cf", period: "ttm", basis: "calendar", range: "5y" });
  const q = paths().find((u) => u.pathname.endsWith("/financials"))!;
  expect(q.searchParams.get("view")).toBe("ttm");
  // 5y = 20 columns; cash flow asks for 4 more, for the cash at the start of the first (F5)
  expect(q.searchParams.get("quarters")).toBe("24");
  expect(q.searchParams.get("basis")).toBe("calendar");
  expect(q.searchParams.getAll("metrics")).toEqual(expect.arrayContaining(["capex", "investing_cash_flow", "financing_cash_flow", "change_in_cash", "cash_and_restricted_cash"]));
  // callouts are for quarters: a TTM view doesn't ask
  expect(q.searchParams.get("callouts")).toBeNull();
  // the range and basis are the view menu's (spec §6: "8 quarters · Fiscal ▾"), the menu says which
  expect($(".view-menu")?.textContent).toBe("5 years\u00a0· Calendar");
  await click(await viewItem("All periods"));
  expect(window.location.hash).toBe(`#/company/${NVDA}/statements?kind=cf&period=ttm&basis=calendar&range=max`);
  await click(button("Income statement"));
  expect(window.location.hash).toBe(`#/company/${NVDA}/statements?period=ttm&basis=calendar&range=5y`);
});

it("as of a past day: the key figures and the statements read it, a note says so, and today is one click away", async () => {
  await render("statements", NVDA, null, { kind: "bs" }, "2025-06-30");
  const fin = paths().find((u) => u.pathname.endsWith("/financials"))!;
  expect(fin.searchParams.get("as_of")).toBe("2025-06-30");
  expect(fin.searchParams.get("originals")).toBe("true");
  // the key figures as of the day; the confidence mark from today's row (it has no past)
  expect(paths().filter((u) => u.pathname.endsWith("/screener")).map((u) => u.searchParams.get("as_of")))
    .toEqual(expect.arrayContaining(["2025-06-30", null]));
  const note = $(".co-asof-note")!;
  expect(note.textContent).toContain("As of Jun 30, 2025: the Overview's year and key figures, Statements and Ratios read the filings filed by the end of that day");
  expect(note.textContent).toContain("Every other tab and section, the header's dates and your holding are today's, and say so");
  expect($(".co-asof")?.className).toBe("co-asof on");
  expect(note.querySelector("a")!.getAttribute("href")).toBe(`#/company/${NVDA}/statements?kind=bs`);
  expect(($(".co-asof-field input") as HTMLInputElement).value).toBe("2025-06-30");
  // the tabs keep the day
  expect([...container.querySelectorAll(".co-tabs a")].map((a) => a.getAttribute("href"))).toContain(`#/company/${NVDA}/ratios?asof=2025-06-30`);
});

it("As of says why a typed day can't be shown (Marek 40)", async () => {
  await render("statements", NVDA, null, undefined, "2025-06-30");
  const input = $(".co-asof-field input") as HTMLInputElement;
  const type = async (v: string) => {
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, v);
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
  };
  const later = new Date().getFullYear() + 5;  // always after today
  await type(`${later}-02-30`);
  expect($(".asof-problem")?.textContent).toBe("Not a day on the calendar");
  await type(`${later}-02-28`);
  expect($(".asof-problem")?.textContent).toBe("A day before today");
  await type("2025-06-3");
  expect($(".asof-problem")).toBeNull();
  await type("2025-06-30");
  expect($(".asof-problem")).toBeNull();
});

it("as of a past day: no today-based 'not in these figures yet' notice, the share basis is that day's, and restated marks say why none show", async () => {
  // a 10-Q filed long after the day: today's index, not missing from the day's figures (Riley, test 10, finding 3)
  newerIndex = [indexRow("0001045810-26-000090", "10-Q", "2026-11-19", 1, { period_of_report: "2026-10-25" })];
  override = (u) => u.pathname.endsWith("/financials") ? Response.json({ as_of: "", history: false,
    rows: [fin("revenue", "2025-04-27", "44062000000", "FY2026 Q1"), fin("eps_diluted", "2025-04-27", "0.76", "FY2026 Q1")] })
    : u.pathname.endsWith("/per-share") ? Response.json({ company_id: NVDA, view: "quarter", shares: "adjusted", splits: [], rows: [] }) : null;
  await render("statements", NVDA, null, {}, "2025-06-30");
  expect($(".stale-note")).toBeNull();
  expect(paths().some((u) => u.pathname.endsWith("/filing-index"))).toBe(false);
  expect(container.textContent).toContain("split-adjusted to the share basis of Jun 30, 2025, as it stood then");
  expect(container.textContent).not.toContain("every period on today's share basis");
  // finding 8: no history kept yet, so no figure can be marked; the page says so
  expect($(".restated-pending")?.textContent).toContain("Restated figures aren't marked for Nvidia yet");
});

it("as of a past day with no history kept yet: the Overview says so instead of 'not reported', and today's sections say they're today's", async () => {
  override = (u) => u.pathname.endsWith("/restatements") ? Response.json({ company_id: NVDA, as_of: "", history: false, rows: [] }) : null;
  rowFor = () => nvdaRow({ access: ["filings", "financials"], values: {}, sources: {} });
  await render("overview", NVDA, null, undefined, "2025-06-30");
  const kept = $(".asof-not-kept")!;
  expect(kept.textContent).toContain("Nvidia's figures as they stood on Jun 30, 2025 aren't kept here yet");
  expect(kept.querySelector("a")?.getAttribute("href")).toBe(`#/company/${NVDA}/statements?asof=2025-06-30`);
  expect($(".ledger")).toBeNull();
  // Riley, test 10, finding 7: no "No 10-Q or 10-K values for Nvidia yet"
  expect(container.textContent).not.toContain("No 10-Q or 10-K values");
  // finding 18: the rest is today's, and each section says so; no EPS asked while nothing is kept
  expect([...container.querySelectorAll(".asof-today")].length).toBeGreaterThan(2);
  expect($(".asof-today")?.textContent).toBe("Today's, not as it stood on Jun 30, 2025.");
  expect($(".asof-today-k")?.textContent).toBe("Today:");
  expect(paths().some((u) => u.pathname.endsWith("/per-share"))).toBe(false);
  // Morgan 10: today's revenue chart, but its way to the statements keeps the day
  const toStatements = [...container.querySelectorAll("a")].find((a) => a.textContent === "The statements");
  expect(toStatements?.getAttribute("href")).toBe(`#/company/${NVDA}/statements?asof=2025-06-30`);
});

it("as of a past day, a tab of today's data says so (Peers, Riley, test 10, finding 19)", async () => {
  await render("peers", NVDA, null, undefined, "2025-06-30");
  expect($(".tab-today")?.textContent).toContain("This tab shows today's peers and their figures, not as it stood on Jun 30, 2025");
  expect($(".tab-today a")?.getAttribute("href")).toBe(`#/company/${NVDA}/peers`);
  await act(async () => root.unmount());
  container.remove();
  await render("ratios", NVDA, null, undefined, "2025-06-30");
  expect($(".tab-today")).toBeNull();
});

it("results day: the Overview opens on the release when an 8-K with results follows the last 10-Q (Riley, test 10, finding 21)", async () => {
  const release = "0001045810-26-000101";
  override = (u) => u.pathname.endsWith("/events") ? Response.json({
    company_id: NVDA, as_of: "", since: "2026-07-26", window: "since_report", more: false, stale: [], method: "",
    latest_report: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", period_end: "2026-07-26" },
    events: [{ accession_no: release, form: "8-K", filed: "2026-11-17", accepted_at: null, event_date: "2026-11-17",
      items: [{ item: "2.02", title: "Results of Operations and Financial Condition", kind: "earnings" }], items_from: "parsed",
      material: true, amendment: false, affects: [], sections_available: true, excerpt: null,
      release: { section_key: "EX-99.1", title: "Press release" }, filing_url: null, document_url: null }],
  }) : null;
  await render();
  const top = $(".results-out")!;
  expect(top.textContent).toContain("Nvidia released its results on November 17, 2026.");
  expect(top.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${release}/EX-99.1`);
  // the header's one notice, above the tabs (spec §4), on every tab
  expect(top.closest(".co-head")).not.toBeNull();
});

it("results announced before the 10-Q (NVIDIA, Nov 17): the Overview's figures and the statements say why they end at the last report", async () => {
  const release = "0001045810-26-000101";
  const asked: URL[] = [];
  override = (u) => {
    if (!u.pathname.endsWith("/earnings")) return null;
    asked.push(u);
    return Response.json({ company_id: NVDA, as_of: "", method: "", quarters: [{ period_end: "2026-10-25", estimated: true, report: null,
      release: { accession_no: release, form: "8-K", filed: "2026-11-17", accepted_at: null, items: [], section_key: "EX-99.1", title: null,
        total_chars: null, document_url: null, filing_url: null }, headline: null, outlook: [], adjustments: [], other_releases: [] }] });
  };
  await render();
  const line = $(".results-pending")!;
  expect(line.textContent).toBe("Results for the quarter ended Oct 25, 2026 were announced on Nov 17 (8-K). Detailed figures arrive with the 10-Q.");
  expect(line.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${release}/EX-99.1`);
  expect(asked[0]!.searchParams.get("quarters")).toBe("1");
  expect(asked[0]!.searchParams.get("tables")).toBeNull();
  await act(async () => root.unmount());
  container.remove();
  await render("statements");
  expect($(".statements .results-pending")?.textContent).toContain("Detailed figures arrive with the 10-Q.");
  // once the header's notice says results are out, the figures and the statement don't say it again
  const earnings = override;
  override = (u) => u.pathname.endsWith("/events") ? Response.json({
    company_id: NVDA, as_of: "", since: "2026-07-26", window: "since_report", more: false, stale: [], method: "",
    latest_report: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", period_end: "2026-07-26" },
    events: [{ accession_no: release, form: "8-K", filed: "2026-11-17", accepted_at: null, event_date: "2026-11-17",
      items: [{ item: "2.02", title: "Results of Operations and Financial Condition", kind: "earnings" }], items_from: "parsed",
      material: true, amendment: false, affects: [], sections_available: true, excerpt: null,
      release: { section_key: "EX-99.1", title: "Press release" }, filing_url: null, document_url: null }],
  }) : earnings(u);
  for (const tab of ["overview", "statements"] as const) {
    await act(async () => root.unmount());
    container.remove();
    await render(tab);
    expect($(".results-out")?.textContent).toContain("Nvidia released its results on November 17, 2026.");
    expect($(".results-pending")).toBeNull();
  }
});

it("names the company from the directory while its figures load (Riley, test 10, finding 15)", async () => {
  // the header's figures take a while; the directory's identity-only request doesn't
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const u = new URL(url, "http://x");
    if (u.pathname === "/api/query/v1/screener" && u.searchParams.getAll("columns").length > 1) return new Promise<Response>(() => {});
    return respond(url);
  }));
  await render();
  expect($(".co-name-early")?.textContent).toBe("Nvidia");
  expect($(".skeleton, [aria-busy]")).not.toBeNull();
});

it("today: no note, and the statements still ask for each restated figure's first version", async () => {
  await render("statements");
  expect($(".co-asof-note")).toBeNull();
  const fin = paths().find((u) => u.pathname.endsWith("/financials"))!;
  expect(fin.searchParams.get("as_of")).toBeNull();
  expect(fin.searchParams.get("originals")).toBe("true");
});

it("statements: a balance sheet has no TTM, so it shows quarters and says why", async () => {
  await render("statements", NVDA, null, { kind: "bs", period: "ttm" });
  const q = paths().find((u) => u.pathname.endsWith("/financials"))!;
  expect(q.searchParams.get("view")).toBe("quarter");
  expect(q.searchParams.getAll("metrics")).toContain("total_assets");
  expect($('[aria-label="Period"] [aria-checked="true"]')?.textContent).toBe("Quarterly");
  const ttm = button("TTM") as HTMLButtonElement;
  expect(ttm.disabled).toBe(true);
  expect(ttm.title).toContain("point in time");
});

it("statements say how far behind EDGAR they are, and promise nothing (H9)", async () => {
  await render("statements");
  expect(container.textContent).not.toContain("Not in these figures yet");
  act(() => root.unmount());
  clearNewest();
  newerIndex = [indexRow("0001045810-26-000120", "10-Q", "2026-11-20", 0, { period_of_report: "2026-10-25" })];
  await render("statements");
  const notice = $(".stale-note")!;
  expect(notice.textContent).toContain("Not in these figures yet: Nvidia's 10-Q for the quarter ending Oct 25, 2026, filed Nov 20, 2026");
  expect(notice.textContent).toContain("These figures end with the period ending Jul 26, 2026");
  expect(notice.textContent).not.toMatch(/usually|day or two|soon/);
  expect(notice.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/0001045810-26-000120/I-1`);
});

it("statements: range is for Quarterly and TTM; Annual has its ten years", async () => {
  await render("statements", NVDA, null, { period: "a" });
  // the view menu says ten years, and its ranges are there but off, each saying why (Riley, test 10, finding 79)
  expect($(".view-menu")?.textContent).toBe("10 years\u00a0· Fiscal");
  const range = await viewItem("8 quarters");
  expect(range?.getAttribute("aria-disabled") ?? range?.getAttribute("data-disabled")).not.toBeNull();
  expect(range?.getAttribute("title")).toContain("Annual shows the last ten years");
  const q = paths().find((u) => u.pathname.endsWith("/financials"))!;
  expect(q.searchParams.get("quarters")).toBe("40");
});

it("statements: quarterly, annual and TTM, each value cited, CSV export", async () => {
  await render("statements");
  const q = paths().find((u) => u.pathname.endsWith("/financials"))!;
  expect(q.searchParams.get("view")).toBe("quarter");
  expect(q.searchParams.getAll("metrics")).toContain("cost_of_revenue");
  const cell = [...container.querySelectorAll("td.n")].find((td) => td.textContent === "$46.74B")!;
  // the column names its filing (spec §5.1: tables don't put marks in cells); the cell's text stays the figure
  const col = [...cell.parentElement!.children].indexOf(cell);
  expect(container.querySelectorAll("thead th")[col]?.querySelector(".src")?.textContent).toBe("10-Q Aug 26, 2026");
  expect(cell.textContent).toBe("$46.74B");
  // #113: the figure opens its card: the filing printed as shown (ticked), the 10-Q's statements in the reader, EDGAR
  const card = (await cardOf(cell))!;
  expect(card.textContent).toContain("$46,743\u00a0million");
  expect(card.textContent).toContain("agrees to the filing");
  expect(card.textContent).toContain("10-Q filed Aug 26, 2026");
  expect(card.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${ACC}/I-1`);
  expect(card.querySelector("a.sc-edgar")?.getAttribute("href")).toBe("https://www.sec.gov/x/");
  expect(card.querySelector("a.sc-edgar")?.getAttribute("target")).toBe("_blank");
  await click(cell);
  // one tab stop per ledger (spec §4)
  expect(container.querySelectorAll('.t.statement [data-cell][tabindex="0"]')).toHaveLength(1);
  await click(button("Annual"));
  expect(window.location.hash).toBe(`#/company/${NVDA}/statements?period=a`);
  act(() => root.unmount());
  await render("statements", NVDA, null, { period: "a" });
  const a = paths().filter((u) => u.pathname.endsWith("/financials")).at(-1)!;
  expect([a.searchParams.get("view"), a.searchParams.get("quarters")]).toEqual(["ttm", "40"]);
  expect([...container.querySelectorAll("thead th")].map((t) => t.firstChild?.textContent)).toEqual(["Income statement", "FY2026"]);
  await click(button("Export CSV"));
  expect(vi.mocked(download).mock.calls.at(-1)![0]).toBe("nvda-is-a.csv");
  // calendar basis: asked of the API, said in the header, named in the export
  expect(paths().filter((u) => u.pathname.endsWith("/financials")).every((u) => !u.searchParams.has("basis"))).toBe(true);
  await click(await viewItem("Calendar"));
  expect(window.location.hash).toBe(`#/company/${NVDA}/statements?period=a&basis=calendar`);
  act(() => root.unmount());
  await render("statements", NVDA, null, { period: "a", basis: "calendar" });
  expect(paths().filter((u) => u.pathname.endsWith("/financials")).at(-1)!.searchParams.get("basis")).toBe("calendar");
  // an annual table's margin says years, and each year runs to its date (Riley, test 10, finding 56)
  expect(container.textContent).toContain("Calendar years");
  act(() => root.unmount());
  await render("statements", NVDA, null, { basis: "calendar" });
  expect(container.textContent).toContain("Calendar quarters");
  await click(button("Export CSV"));
  expect(vi.mocked(download).mock.calls.at(-1)![0]).toBe("nvda-is-q-calendar.csv");
});

it("ratios read TTM values; segments say honestly when none are loaded", async () => {
  await render("ratios");
  const r = paths().find((u) => u.pathname.endsWith("/financials"))!;
  expect(r.searchParams.get("view")).toBe("ttm");
  expect(container.textContent).toContain("Operating margin");
  expect(container.textContent).toContain("60.0%");
  act(() => root.unmount());
  await render("segments");
  expect(container.textContent).toContain("No segment data for Nvidia yet");
});

it("filings: form filters, 8-K items, the reader, and what changed", async () => {
  await render("filings");
  const rows = () => [...container.querySelectorAll("table.t tbody tr:not(.year-h)")];
  // reports first: the insider forms and the rest are one click away
  expect(paths().find((u) => u.pathname.endsWith("/filing-index"))!.searchParams.getAll("form")).toContain("10-K");
  expect(rows()).toHaveLength(3);
  await click(button("All"));
  expect(paths().filter((u) => u.pathname.endsWith("/filing-index")).at(-1)!.searchParams.getAll("form")).toEqual([]);
  expect(rows()).toHaveLength(4);
  // headed by fiscal year, the same years as the statements (FYE Jan: Aug 2026 is FY2027)
  expect([...container.querySelectorAll(".year-h th")].map((t) => t.textContent)).toEqual(["FY2027", "FY2026"]);
  expect(rows()[0]!.textContent).toContain("2.02 Results of operations");
  expect(rows()[0]!.textContent).not.toContain("9.01");
  expect(rows()[0]!.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${EIGHT_K}`);
  // a Form 4 is never parsed: no note saying so on every row, and it links to EDGAR
  expect(rows()[2]!.textContent).not.toContain("not parsed");
  expect(rows()[2]!.querySelector("a")?.getAttribute("href")).toMatch(/^https:\/\/www\.sec\.gov\//);
  // the form filter and paging run on the server
  await click(button("Older"));
  expect(paths().filter((u) => u.pathname.endsWith("/filing-index")).at(-1)!.searchParams.get("offset")).toBe("25");
  await click(button("10-K"));
  const last = paths().filter((u) => u.pathname.endsWith("/filing-index")).at(-1)!;
  expect(last.searchParams.getAll("form")).toEqual(["10-K", "10-K/A", "10-KT"]);
  expect(last.searchParams.get("offset")).toBeNull();
  expect(rows()).toHaveLength(1);
  await click(button("All"));
  // a row's What changed opens the reader in that mode (spec §6); an alert's link opens it here
  const link = [...rows()[1]!.querySelectorAll("a")].find((a) => a.textContent === "What changed")!;
  expect(link.getAttribute("href")).toBe(`#/filing/${NVDA}/${ACC}?view=changes`);
  act(() => root.unmount());
  changesFor = ACC;
  await render("filings");
  for (let i = 0; i < 2; i++) await act(async () => {});
  expect(paths().some((u) => u.pathname === `/api/query/v1/companies/${NVDA}/filings/${ACC}/changes`)).toBe(true);
  const diff = $(".diff")!;
  expect(diff.textContent).toContain("Risk Factors");
  expect(diff.textContent).toContain("1 new");
  expect(diff.textContent).toContain("37 unchanged or minor, hidden"); // unchanged already counts minor edits
  expect(diff.querySelector("p.new")?.textContent).toContain("Export controls");
  expect(diff.querySelector("p.rewritten ins")?.textContent).toBe("could ");
  expect(diff.querySelector("p.rewritten del")?.textContent).toBe("may ");
});

it("filings: a free plan sees the whole index with EDGAR links, no reader", async () => {
  rowFor = () => nvdaRow({ access: ["financials"] });
  indexReadable = false;
  await render("filings");
  await click(button("All"));
  const rows = [...container.querySelectorAll("table.t tbody tr:not(.year-h)")];
  expect(rows).toHaveLength(4);
  expect(rows.map((r) => r.querySelector(".tag")?.textContent)).toEqual(["8-K", "10-Q", "4", "10-K"]);
  expect(container.querySelector('a[href^="#/filing/"]')).toBeNull();
  expect(rows[1]!.querySelector("a")?.textContent).toBe("EDGAR ↗");
  expect(rows[1]!.textContent).not.toContain("What changed");
  expect(rows[0]!.textContent).toContain("index only");
  expect(container.textContent).toContain("Reading parsed text needs filings access");
  // no parsed-filings request without filings access
  expect(paths().some((u) => u.pathname === `/api/query/v1/companies/${NVDA}/filings`)).toBe(false);
});

it("what changed from an alert's link says which filing it is, in words, and closes when a filter hides the row", async () => {
  changesFor = ACC;
  await render("filings");
  for (let i = 0; i < 2; i++) await act(async () => {});
  const row = [...container.querySelectorAll("table.t tbody tr:not(.year-h)")].find((r) => r.textContent?.includes("What changed"))!;
  expect(row.className).toBe("sel");
  const head = () => [...container.querySelectorAll(".card-h")].find((h) => h.textContent?.startsWith("What changed"))!;
  expect(head().textContent).toMatch(/10-Q filed Aug 26, 2026/);
  // F3: the comparison is the card's first line, in words (this mock is an older API's answer)
  expect(container.querySelector(".changes-basis")?.textContent).toBe("Compared with the 10-Q filed May 28, 2026.");
  expect(head().querySelector(".sub")?.getAttribute("title")).toContain("Accession ");
  expect(head().querySelector(".mono")).toBeNull();
  await click(button("10-K"));
  expect(head()).toBeUndefined();
  expect(button("Close")).toBeUndefined();
});

it("the header keeps one main ticker, whatever else a company lists", async () => {
  await render("overview");
  expect(container.querySelector(".co-head .co-listing")?.textContent).toBe("NVDA on Nasdaq");
});

it("peers: an older API's SIC and size suggestions still read, into Compare and the chart builder", async () => {
  await render("peers");
  const body = [...container.querySelectorAll("tbody tr:not(.agg)")];
  expect(body.map((r) => r.querySelector(".co b")?.textContent)).toEqual(["Nvidia", "Apple", "Tesla"]);
  expect(body[1]!.textContent).toContain("same 3-digit SIC group; same filer category; similar size");
  expect(container.querySelector(".card-h .sub")?.textContent).toBe("by SIC code and size");
  expect(body[2]!.className).toBe("masked");
  await click(button("Chart margins"));
  expect(onChartMany).toHaveBeenCalledWith([NVDA, AAPL], "operating_margin", "ttm");
  await click(button("Open in Compare"));
  expect(window.location.hash).toBe(`#/compare?target=${NVDA}&peers=${AAPL},${TSLA}`);
});

it("peers: sort by a column like Compare, then back to the suggested order", async () => {
  await render("peers");
  const names = () => [...container.querySelectorAll("tbody tr:not(.agg)")].map((r) => r.querySelector(".co b")?.textContent);
  const head = (label: string) => [...container.querySelectorAll<HTMLButtonElement>("thead .th-sort")].find((b) => b.textContent?.startsWith(label))!;
  await click(head("Company"));
  expect(names()).toEqual(["Apple", "Nvidia", "Tesla"]);
  expect(head("Company").closest("th")?.getAttribute("aria-sort")).toBe("ascending");
  await click(head("Company"));
  expect(names()).toEqual(["Tesla", "Nvidia", "Apple"]);
  await click(head("Company"));
  expect(names()).toEqual(["Nvidia", "Apple", "Tesla"]);
  await click(head("Revenue"));
  expect(head("Revenue").closest("th")?.getAttribute("aria-sort")).toBe("descending");
  expect(names().at(-1)).toBe("Tesla"); // no values to read: last whichever way
});

it("peers: says when a chart can carry only some of them", async () => {
  morePeers = 9; // with the company and Apple, 11 it could read
  await render("peers");
  const chart = [...container.querySelectorAll("button")].find((b) => b.textContent?.startsWith("Chart margins"))!;
  expect(chart.textContent).toBe("Chart margins (first 8 of 11)");
  expect(chart.title).toContain("the first 8");
});

it("overview: the footing adds the twelve months' quarters as the API gives them, each with its own mark and card", async () => {
  const TTM = fin("revenue", "2026-07-26", "165200000000", "FY2027 Q2", { value_source: "ttm" as "reported",
    inputs: { quarters: [
      { period_end: "2025-10-26", value: 35000000000, accession_no: ACC }, { period_end: "2026-01-25", value: 39400000000, accession_no: K_ACC },
      { period_end: "2026-04-26", value: 44062000000, accession_no: ACC }, { period_end: "2026-07-26", value: 46743000000, accession_no: ACC }] } });
  override = (u) => {
    if (!u.pathname.endsWith("/financials")) return null;
    if (u.searchParams.get("view") === "ttm") return Response.json({ as_of: "", rows: [TTM] });
    return Response.json({ as_of: "", rows: [
      fin("revenue", "2025-10-26", "35000000000", "FY2026 Q3"),
      fin("revenue", "2026-01-25", "39400000000", "FY2026 Q4", { value_source: "derived", citation: { ...fin("revenue", "", "", "").citation, accession_no: K_ACC, form: "10-K" } }),
      fin("revenue", "2026-04-26", "44062000000", "FY2027 Q1"), fin("revenue", "2026-07-26", "46743000000", "FY2027 Q2")] });
  };
  await render();
  const footing = $(".footing")!;
  expect(footing.getAttribute("aria-label")).toBe("How $165.2B adds up, USD billions");
  const terms = [...footing.querySelectorAll("button.term")];
  expect(terms.map((t) => t.querySelector(".v")?.textContent)).toEqual(["35.00", "39.40", "44.06", "46.74", "165.20"]);
  expect(terms.map((t) => t.querySelector("small")?.textContent)).toEqual(["Q3 FY26", "Q4 FY26", "Q1 FY27", "Q2 FY27", "USD billions"]);
  // a reported quarter is ticked, the derived fiscal Q4 is d and italic, the total Σ: the API's twelve months, not re-added
  expect(terms.map((t) => t.querySelector(".mk")?.className.replace(/mk mk-(\w+).*/, "$1"))).toEqual(["ok", "d", "ok", "ok", "sum"]);
  expect(terms[1]!.className).toContain("derived");
  const q4 = (await cardOf(terms[1]))!.textContent!;
  expect(q4).toContain("Derived: the 10-K's fiscal year to Jan 25, 2026 less the three 10-Qs before it.");
  expect(q4).toContain("$39,400\u00a0million");
  await click(terms[1]);
  // a term outlines its bar in the chart
  await act(async () => terms[3]!.dispatchEvent(new FocusEvent("focus", { bubbles: false })));
  await act(async () => (terms[3] as HTMLElement).focus());
  expect(container.querySelector(".qbar.last")?.className).toContain("hl");
  expect($(".ov-hero .mk-legend")?.textContent).toContain("derived: the 10-K's year less its 10-Qs");
});

it("peers: by SIC and size, the Why column says there is no business text and why (Intel's cross-reference)", async () => {
  vi.mocked(fetch).mockImplementation(async (url) => {
    const r = respond(String(url));
    if (!new URL(String(url), "http://x").pathname.endsWith("/peers")) return r;
    return Response.json({ ...(await r.json()), basis: "sic", basis_reason: "cross_reference" });
  });
  await render("peers");
  const body = [...container.querySelectorAll("tbody tr:not(.agg)")];
  const why = body[1]!.querySelector("td.why .why-basis")!;
  expect(why.textContent).toBe("by SIC and size (Nvidia's Business section is a cross-reference)");
  expect(why.getAttribute("title")).toContain("only as a cross-reference to pages elsewhere in the report");
  expect(body[1]!.querySelector("td.why")!.textContent).toContain("same 3-digit SIC group");
  expect(body[0]!.querySelector("td.why")!.textContent).toBe("this company");
  expect($(".peers-basis")?.textContent).toBe("Nvidia's latest annual report gives its Business section only as a cross-reference to " +
    "pages elsewhere in the report, so there is no business text to compare. These peers are by SIC code and size instead.");
  // never one company's quoted line (Intel's "Pages 3-5") under another's name
  expect($(".peers-basis")?.textContent).not.toContain("Pages 3-5");
});

it("peers: a named user's ranking covers every company", async () => {
  await render("peers");
  const q = paths().find((u) => u.pathname.endsWith("/peers"))!;
  expect(q.searchParams.get("access")).toBeNull();
});

it("peers: a demo sandbox ranks only its companies, and says so kindly when none match", async () => {
  vi.mocked(fetch).mockImplementation(async (url) => {
    const r = respond(String(url));
    if (!new URL(String(url), "http://x").pathname.endsWith("/peers")) return r;
    return Response.json({ ...(await r.json()), peers: [] });
  });
  await render("peers", NVDA, { ids: new Set([NVDA, AAPL]) });
  const q = paths().find((u) => u.pathname.endsWith("/peers"))!;
  expect(q.searchParams.get("access")).toBe("financials");
  expect($(".empty")?.textContent).toContain("None of the other companies in your demo share Nvidia's industry.");
  expect($(".empty a")?.getAttribute("href")).toBe(`#/compare?target=${NVDA}`);
});

it("data notes: plain-language notes by group, each with its filings", async () => {
  await render("notes");
  expect(paths().some((u) => u.pathname === `/api/query/v1/companies/${NVDA}/data-notes`)).toBe(true);
  expect([...container.querySelectorAll(".notes-group h3")].map((h) => h.textContent)).toEqual([
    "Freshness (1)", "Restated figures (1)", "Gaps and overlapping periods (1)", "Derived quarters (1)",
  ]);
  const text = container.textContent!;
  expect(text).toContain("EDGAR has a 10-Q filed Aug 27, 2026 that the SEC's XBRL data (companyfacts) doesn't include yet");
  expect(text).toContain("Revenue for the period ending Apr 27, 2025 was first reported in the 10-Q filed May 28, 2025 and changed by +1.2% in the 10-K filed Feb 26, 2026");
  expect(text).toContain("No quarterly capex is reported or derivable from Jan 28, 2019 to Apr 28, 2019");
  expect(text).toContain("last checked 3 h ago");
  const links = [...container.querySelectorAll(".note-f a")].map((a) => [a.textContent, a.getAttribute("href"), a.getAttribute("title")]);
  expect(links).toEqual([
    ["on EDGAR: 10-Q Aug 27, 2026 ↗", "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000099/", "10-Q 0001045810-26-000099, filed Aug 27, 2026"],
    ["original: 10-Q May 28, 2025", `#/filing/${NVDA}/0001045810-25-000050`, "10-Q 0001045810-25-000050, filed May 28, 2025"],
    ["restated in: 10-K Feb 26, 2026", `#/filing/${NVDA}/${K_ACC}`, `10-K ${K_ACC}, filed Feb 26, 2026`],
  ]);
});

it("data notes: denied without financials, like every value tab", async () => {
  rowFor = () => tesla;
  await render("notes", TSLA);
  expect(container.textContent).toContain("Data notes for Tesla aren't included in your access");
});

it("cuts the business description at a sentence", () => {
  const text = "First sentence here. ".repeat(60);
  const out = excerpt(text, 100);
  expect(out.endsWith(". …")).toBe(true);
  expect(out.length).toBeLessThanOrEqual(104);
  expect(excerpt("Short.")).toBe("Short.");
});

it("F4 peers: by what they do, each with why, a named competitor linked to its sentence", async () => {
  const cite = { accession_no: "0001045810-26-000021", section_key: "1", char_start: 4200, char_end: 4400 };
  const base = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (url, init) => {
    if (!new URL(String(url), "http://x").pathname.endsWith("/peers")) return base(String(url), init);
    const r = await (await base(String(url), init)).json();
    return Response.json({ ...r, basis: "business", method: "By business: how alike the two 10-Ks' Business sections are.",
      columns: [{ key: "revenue_ttm", metric: "revenue", span: "ttm", unit: "USD", balance: false }],
      business: { accession_no: cite.accession_no, section_key: "1", filed: "2026-02-25", terms: ["accelerated computing", "gpus"], computed_at: null },
      peers: [{ ...r.peers[0], match: { ...r.peers[0].match, similarity: 0.25, terms: ["cpus", "gpus"], named_by_target: cite, names_target: null, same_industry: false } },
        r.peers[1]] });
  });
  await render("peers");
  expect(container.querySelector(".card-h .sub")?.textContent).toContain("by what they do");
  // the words quoted, as the filing's (Marek 22)
  expect($(".peers-basis")?.textContent).toContain("the words “accelerated computing”, “gpus”");
  const apple = [...container.querySelectorAll("tbody tr:not(.agg)")][1]!;
  const why = apple.querySelector("td.why")!;
  // short pencil tags (spec §6), every reason whole on the hover
  expect(why.textContent).toBe("very similar\u00a0· named as a competitor\u00a0· similar size");
  expect(why.getAttribute("title")).toBe("named as a competitor in Nvidia's 10-K; business: cpus, gpus; similar size (>=$100B)");
  expect(why.querySelector("a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${cite.accession_no}/1?at=4200`);
  // only the answer's columns: here just revenue, with its median's n of N
  expect([...container.querySelectorAll("thead th.n")].map((th) => th.textContent)).toEqual(["Revenue TTM"]);
  expect(container.querySelector("tr.agg .count")?.textContent).toBe("1 of 2");
});

it("F4 bank: a bank's statements and key stats are its own lines, and say what isn't shown", async () => {
  const JPM = "0000019617";
  rowFor = () => ({ ...nvdaRow({ ...entry({ company_id: JPM, name: "JPMorgan", tickers: ["JPM"] }) }), not_applicable: ["gross_margin", "operating_margin"],
    values: { revenue_ttm: "180000000000", net_interest_income_ttm: "102908000000", efficiency_ratio_ttm: "0.519", deposits_q: "2780793000000", cet1_ratio_q: null } });
  await render("overview", JPM);
  // the ledger: a bank's own amounts first, then its rates
  const keys = [...container.querySelectorAll(".ledger dt")].map((k) => k.firstChild?.textContent);
  expect($(".ov-label")?.textContent).toMatch(/^Net revenue\u00a0· /);
  expect(keys.slice(0, 3)).toEqual(["Net interest income", "Provision for credit losses", "Net income"]);
  expect(keys).toContain("Efficiency ratio");
  expect(container.textContent).toContain("51.9%");
  expect($(".bank-note")?.textContent).toContain("Not shown: net interest margin");
  const asked = paths().find((u) => u.pathname.endsWith("/screener"))!.searchParams.getAll("columns");
  expect(asked).toEqual(expect.arrayContaining(["net_interest_income_ttm", "cet1_ratio_q", "gross_margin_ttm"]));
  act(() => root.unmount());
  await render("statements", JPM);
  const metrics = paths().filter((u) => u.pathname.endsWith("/financials")).at(-1)!.searchParams.getAll("metrics");
  expect(metrics.slice(0, 5)).toEqual(["net_interest_income", "noninterest_income", "revenue", "noninterest_expense", "provision_for_credit_losses"]);
  expect($(".bank-note")?.textContent).toContain("is a bank, so it is shown with a bank's own lines");
  act(() => root.unmount());
  // Riley 58: a bank's Ratios are its own (efficiency, CET1), not six rows of n/a (bank)
  await render("ratios", JPM);
  const ratios = paths().filter((u) => u.pathname.endsWith("/financials")).at(-1)!.searchParams.getAll("metrics");
  expect(ratios.slice(0, 2)).toEqual(["efficiency_ratio", "cet1_ratio"]);
  expect(ratios).not.toContain("gross_margin");
  expect(ratios).not.toContain("current_ratio");
});

it("F4 bank: an older API that refuses the bank metrics still shows the standard statement", async () => {
  const JPM = "0000019617";
  rowFor = () => ({ ...nvdaRow({ ...entry({ company_id: JPM, name: "JPMorgan", tickers: ["JPM"] }) }), not_applicable: ["gross_margin"] });
  const base = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (url, init) => {
    const u = new URL(String(url), "http://x");
    const older = (u.pathname.endsWith("/financials") && u.searchParams.getAll("metrics").includes("net_interest_income"))
      || (u.pathname.endsWith("/screener") && u.searchParams.getAll("columns").includes("net_interest_income_ttm"));
    return older ? Response.json({ detail: "unknown metrics" }, { status: 422 }) : base(String(url), init);
  });
  await render("statements", JPM);
  const asked = paths().filter((u) => u.pathname.endsWith("/financials")).map((u) => u.searchParams.getAll("metrics")[0]);
  expect(asked).toEqual(["net_interest_income", "revenue"]);
  expect($(".bank-note")).toBeNull();
  expect(container.textContent).toContain("Revenue");
});

it("F4 #135: a company that files one combined 10-K with another says it isn't a duplicate", async () => {
  const UTIL = "0000075488", CORP = "0001004980";
  rowFor = () => ({ ...nvdaRow({ ...entry({ company_id: UTIL, name: "PACIFIC GAS & ELECTRIC Co", tickers: ["PCG-PA"] }) }),
    sector: "Utilities", sector_industry: "Multi-utilities", sic: "4931", industry: "Electric & Other Services Combined",
    co_registrants: [{ company_id: CORP, name: "PG&E Corp", accession_no: "0001004980-26-000009", filed: "2026-02-12", filed_by: CORP }] });
  await render("overview", UTIL);
  // Tributary's sector and the SEC's industry, with its code, are the header's crumb
  expect($(".co-head .crumb")?.textContent).toBe("Companies / Utilities, Multi-utilities\u00a0· Electric & Other Services Combined\u00a0· SIC 4931");
  expect($(".joint-note")?.textContent).toContain("Not a duplicate: Pacific Gas & Electric and PG&E file one combined 10-K as separate SEC registrants");
  expect($(".joint-note a")?.getAttribute("href")).toBe(`#/company/${CORP}`);
});

// --- F5: the cash flow statement, its callouts, and a standardised line opened into its parts ---

const cf = (metric: string, end: string, value: string, fiscal: string, start: string | null, over = {}) =>
  fin(metric, end, value, fiscal, { period_start: start, ...over });
const NVDA_CF = [
  cf("cash_and_restricted_cash", "2026-01-25", "10605000000", "FY2026 Q4", null),
  cf("operating_cash_flow", "2026-04-26", "50340000000", "FY2027 Q1", "2026-01-26"),
  cf("change_in_cash", "2026-04-26", "-660000000", "FY2027 Q1", "2026-01-26"),
  cf("cash_and_restricted_cash", "2026-04-26", "9945000000", "FY2027 Q1", null),
  cf("dividends_paid", "2026-04-26", "243000000", "FY2027 Q1", "2026-01-26"),
  cf("operating_cash_flow", "2026-07-26", "24080000000", "FY2027 Q2", "2026-04-27"),
  cf("change_in_cash", "2026-07-26", "13477000000", "FY2027 Q2", "2026-04-27"),
  cf("cash_and_restricted_cash", "2026-07-26", "23422000000", "FY2027 Q2", null),
  cf("dividends_paid", "2026-07-26", "6047000000", "FY2027 Q2", "2026-04-27", { value_source: "derived" }),
  cf("free_cash_flow", "2026-07-26", "21400000000", "FY2027 Q2", "2026-04-27",
    { inputs: { operating_cash_flow: 24080000000, capex: 2680000000 }, citation: { ...fin("x", "2026-07-26", "1", "x").citation, xbrl_tag: null as unknown as string } }),
];
const DIVIDEND_CALLOUT = { metric: "dividends_paid", period_end: "2026-07-26", kind: "outlier", edge: true, value: 6047e6, factor: 24.9,
  beside: [{ period_end: "2026-01-25", value: 242e6 }, { period_end: "2026-04-26", value: 243e6 }], seasonal: false };
const COMPONENTS = {
  company_id: NVDA, metric: "free_cash_flow", span: "quarter", period_end: "2026-07-26", how: "derived",
  definition: "operating_cash_flow - capex", parts: [], facts: [],
  figure: { metric: "free_cash_flow", period_start: "2026-04-27", period_end: "2026-07-26", fiscal_period: "FY2027 Q2", value: "21400000000",
    unit: "USD", value_source: "computed", how: "derived", citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", xbrl_tag: null, source_accessions: [ACC], filing_url: null } },
  components: [
    { metric: "operating_cash_flow", role: "+", value: "24080000000", used: true, note: null, parts: [],
      figure: { metric: "operating_cash_flow", period_start: "2026-04-27", period_end: "2026-07-26", fiscal_period: "FY2027 Q2", value: "24080000000", unit: "USD",
        value_source: "derived", how: "ytd", citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", xbrl_tag: "us-gaap:NetCashProvidedByUsedInOperatingActivities", source_accessions: [ACC], filing_url: "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/" } },
      facts: [] },
    { metric: "capex", role: "-", value: "2680000000", used: true, note: null, parts: [],
      figure: { metric: "capex", period_start: "2026-04-27", period_end: "2026-07-26", fiscal_period: "FY2027 Q2", value: "2680000000", unit: "USD",
        value_source: "derived", how: "ytd", citation: { accession_no: ACC, form: "10-Q", filed: "2026-08-26", xbrl_tag: "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment", source_accessions: [ACC], filing_url: null } },
      facts: [
        { tag: "PaymentsToAcquirePropertyPlantAndEquipment", taxonomy: "us-gaap", priority: 1, line: true, period_start: "2026-04-27",
          period_end: "2026-07-26", value: "2680000000", accession_no: ACC, form: "10-Q", filed: "2026-08-26", filing_url: null, filings: 1, used: true },
        { tag: "PaymentsToAcquireProductiveAssets", taxonomy: "us-gaap", priority: 2, line: true, period_start: "2026-04-27",
          period_end: "2026-07-26", value: "2700000000", accession_no: ACC, form: "10-Q", filed: "2026-08-26", filing_url: null, filings: 1, used: false }] },
  ],
};

it("F5: the cash flow statement has its subtotals, starts and ends with cash, and marks the dividends step", async () => {
  override = (u) => (u.pathname.endsWith("/financials")
    ? Response.json({ as_of: "", rows: NVDA_CF.filter((r) => u.searchParams.getAll("metrics").includes(r.metric)),
      ...(u.searchParams.get("callouts") === "true" ? { callouts: [DIVIDEND_CALLOUT] } : {}) })
    : null);
  await render("statements", NVDA, null, { kind: "cf" });
  const q = paths().find((x) => x.pathname.endsWith("/financials"))!;
  expect(q.searchParams.get("callouts")).toBe("true");
  expect(q.searchParams.get("quarters")).toBe("12");
  const rows = [...container.querySelectorAll(".t.statement tbody tr")].map((tr) => tr.querySelector("td.first")!.textContent);
  expect(rows).toEqual(["Net cash from operating activities", "Dividends paid", "Change in cash", "Cash at beginning of period",
    "Cash at end of period", "Beginning + change = end?", "Free cash flow (operating cash flow less capex)"]);
  const dividends = [...container.querySelectorAll(".t.statement tbody tr")].find((tr) => tr.textContent!.startsWith("Dividends paid"))!;
  // one unit across a row (moneyRow), the smaller one where a figure would read under one of the larger (Riley, test 10, 80);
  // the quarter before the first only gives it its starting cash, here shown too.
  // Seal: an outflow (negative since F5) reads in parentheses, as the statement prints it; the hover keeps the sign
  expect([...dividends.querySelectorAll("td.n")].map((td) => td.textContent)).toEqual(["·", "($243M)", "($6,047M)"]);
  const called = dividends.querySelector("td.called")!;
  expect((await cardOf(called))?.textContent).toContain("Dividends paid, FY2027 Q2: −$6.05B, 25 times the two quarters before it");
  await click(called);
  expect($(".callouts")?.textContent).toContain("Worth a look");
  expect($(".callouts a")?.getAttribute("href")).toBe(`#/filing/${NVDA}/${ACC}/I-1`);
  expect(container.textContent).toContain("Outflows (capex, dividends, buybacks) are shown negative");
  const ties = [...container.querySelectorAll("td.tone-ok")].map((td) => td.textContent);
  expect(ties).toEqual(["✓ ties", "✓ ties"]);
});

it("F5: a standardised line opens into its lines across the periods and, below, what one period is made of", async () => {
  override = (u) => {
    if (u.pathname.endsWith("/financials")) return Response.json({ as_of: "", rows: NVDA_CF.filter((r) => u.searchParams.getAll("metrics").includes(r.metric)) });
    if (u.pathname.endsWith("/components")) return Response.json(COMPONENTS);
    return null;
  };
  await render("statements", NVDA, null, { kind: "cf" });
  await click($(".open-row"));
  for (let i = 0; i < 3; i++) await act(async () => {});
  const asked = paths().find((x) => x.pathname.endsWith("/components"))!;
  expect([asked.searchParams.get("metric"), asked.searchParams.get("period_end"), asked.searchParams.get("view")]).toEqual(["free_cash_flow", "2026-07-26", "quarter"]);
  expect([...container.querySelectorAll("tr.input-line td.first")].map((td) => td.textContent)).toEqual(["+ Net cash from operating activities", "− Capital expenditure"]);
  const panel = $(".components-panel")!;
  expect(panel.textContent).toContain("What free cash flow (operating cash flow less capex) is made of");
  expect(panel.textContent).toContain("Free cash flow (operating cash flow less capex), FY2027 Q2 (Jul 26, 2026): $21.40B");
  expect(panel.textContent).toContain("us-gaap:PaymentsToAcquireProductiveAssets");
  expect(panel.textContent).toContain("not used: PaymentsToAcquirePropertyPlantAndEquipment comes first");
  expect([...panel.querySelectorAll("tr.comp-line td:nth-child(2)")].map((td) => td.textContent)).toEqual(["+", "−"]);
  await click([...panel.querySelectorAll("button")].find((b) => b.textContent === "Close"));
  expect($(".components-panel")).toBeNull();
});

it("F5: against an API older than 049 the statement asks again without its metrics, and a figure doesn't open", async () => {
  override = (u) => {
    if (u.pathname.endsWith("/financials")) {
      const metrics = u.searchParams.getAll("metrics");
      if (metrics.includes("change_in_cash")) return Response.json({ detail: "unknown metrics: ['change_in_cash']" }, { status: 422 });
      return Response.json({ as_of: "", rows: NVDA_CF.filter((r) => metrics.includes(r.metric)) });
    }
    if (u.pathname.endsWith("/components")) return Response.json({ detail: "Not Found" }, { status: 404 });
    return null;
  };
  await render("statements", NVDA, null, { kind: "cf" });
  const asks = paths().filter((x) => x.pathname.endsWith("/financials"));
  expect(asks.at(-1)!.searchParams.getAll("metrics")).not.toContain("change_in_cash");
  expect(container.textContent).toContain("Net cash from operating activities");
  await click($(".open-row"));
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect($(".components-panel")?.textContent).toContain("Not available for this period, or not here yet");
});
