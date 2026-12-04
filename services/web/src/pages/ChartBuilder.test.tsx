import { clearChartCache } from "../chart/cache";
import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { clearShared } from "../chart/fetch";
import { companyChart, emptyChart, type ChartState } from "../chart/model";
import { download } from "../download";
import { entry, NVDA, seg } from "../fixtures";
import { ChartBuilder } from "./ChartBuilder";

vi.mock("../download", () => ({ download: vi.fn() }));

const COLUMNS = {
  columns: [
    { key: "revenue_q", metric: "revenue", span: "quarter", unit: "USD" },
    { key: "revenue_ttm", metric: "revenue", span: "ttm", unit: "USD" },
    { key: "operating_margin_ttm", metric: "operating_margin", span: "ttm", unit: "ratio" },
    { key: "eps_diluted_q", metric: "eps_diluted", span: "quarter", unit: "USD/shares" },
  ],
  filer_categories: [],
  bands: [],
};

function point(key: number, period: string, value: string) {
  return {
    period, period_key: key, period_end: period.endsWith("Q1") ? "2026-04-26" : "2026-07-26", value, source_accessions: [],
    inputs: [{
      input: 0, period_start: null, period_end: "2026-07-26", value, value_source: "reported",
      citation: { accession_no: "0001045810-26-000075", form: "10-Q", filed: "2026-08-26", source_accessions: null, filing_url: null },
      freshness: { filed: "2026-08-26", ingested_at: "" },
    }],
  };
}

const bodies: { path: string; body: Record<string, string> }[] = [];
const searches: URL[] = [];

function respond(url: string, init?: RequestInit): Response {
  const path = new URL(url, "http://x").pathname;
  if (path.endsWith("/v1/screener/columns")) return Response.json(COLUMNS);
  if (path.endsWith("/v1/screener")) {
    return Response.json({ total: 1, rows: [{ ...entry(), filer_categories: null, state_of_incorporation: null }] });
  }
  if (path.endsWith("/v1/companies/search")) {
    searches.push(new URL(url, "http://x"));
    const q = (new URL(url, "http://x").searchParams.get("q") ?? "").toUpperCase();
    const all = [
      { company_id: NVDA, name: "Nvidia", matched_on: "ticker", matched_alias: "NVDA", is_current: true, tickers: ["NVDA"], access: ["financials"] },
      // far past any first page of names: the reason the list isn't loaded into the browser
      { company_id: "0001318605", name: "Tesla, Inc.", matched_on: "ticker", matched_alias: "TSLA", is_current: true, tickers: ["TSLA"], access: ["financials"] },
    ];
    return Response.json({ results: all.filter((r) => r.matched_alias.startsWith(q) || r.name.toUpperCase().startsWith(q)) });
  }
  if (path.endsWith("/filing-index")) {
    return Response.json({ filings: [
      { accession_no: "0001045810-26-000060", company_id: NVDA, name: "Nvidia", form: "10-Q", filed: "2026-05-28", accepted_at: null,
        period_of_report: "2026-04-26", filing_url: null, document_url: null, sections: null, sections_available: false },
    ] });
  }
  if (/\/v1\/companies\/\d+\/filings$/.test(path)) {
    return Response.json({ filings: [{ accession_no: "0001045810-26-000061", form: "8-K", filed: "2026-05-28", period_of_report: null,
      document_url: null, sections: [{ section_key: "2.02", title: "Results", chars: 10 }] }] });
  }
  const body = JSON.parse(String(init?.body ?? "{}"));
  bodies.push({ path, body });
  if (path.endsWith("/v1/formulas/validate")) {
    return body.formula.includes("TSLA")
      ? Response.json({ valid: false, errors: [{ code: "company", message: "TSLA isn't one of your companies", pos: 0, length: 4, hint: "Only companies granted to you can be charted" }] })
      : Response.json({ valid: true, unit: "ratio", alignment: "fiscal", ast: {}, inputs: [] });
  }
  if (path.endsWith("/v1/formulas/evaluate")) {
    if (body.formula.includes("TSLA")) {
      return Response.json({ detail: { errors: [{ code: "company", message: "TSLA isn't one of your companies", pos: 0, length: 4, hint: null }] } }, { status: 403 });
    }
    const margin = body.formula === "operating_margin";
    return Response.json({
      formula: body.formula, unit: margin ? "ratio" : "USD", basis: body.basis, view: body.view,
      alignment: body.basis, as_of: "2026-10-21T12:00:00Z",
      inputs: [{ input: 0, ref: body.formula, ticker: null, company_id: body.default_company ?? null, metric: "revenue", span: "quarter", lag_quarters: 0, unit: "USD" }],
      points: margin
        ? [point(8100, "FY2027 Q1", "0.61"), point(8101, "FY2027 Q2", "0.62")]
        : [point(8100, "FY2027 Q1", "44062000000"), point(8101, "FY2027 Q2", "46743000000")],
    });
  }
  return Response.json({ detail: "not found" }, { status: 404 });
}

let root: Root;
let container: HTMLDivElement;
let latest: ChartState;

function Harness({ initial }: { initial: ChartState }) {
  const [chart, set] = useState(initial);
  latest = chart;
  return <ChartBuilder token="t" chart={chart} setChart={(f) => set(f)} />;
}

beforeEach(() => {
  clearChartCache();
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => respond(url, init)));
  bodies.length = 0;
  searches.length = 0;
  vi.mocked(download).mockClear();
});

afterEach(() => {
  act(() => root.unmount());
  vi.unstubAllGlobals();
  vi.useRealTimers();
  document.body.innerHTML = "";
});

async function render(initial: ChartState) {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => root.render(<Harness initial={initial} />));
  for (let i = 0; i < 3; i++) await act(async () => {});
}

const $ = (sel: string) => container.querySelector<HTMLElement>(sel);
const button = (text: string) => [...container.querySelectorAll("button")].find((b) => b.textContent === text)!;
/** An item of one of the bar's menus (Export, Show: components/MenuButton, a non-modal Radix menu): opened
 * with ArrowDown on its button, as jsdom can't do Radix's pointerdown. */
const menuItem = async (menu: string, item: string): Promise<HTMLElement> => {
  for (let i = 0; i < 3; i++) await act(async () => new Promise((r) => setTimeout(r, 0)));
  const opener = [...container.querySelectorAll("button.more-btn")].find((b) => b.textContent?.startsWith(menu))!;
  await act(async () => { opener.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true })); });
  for (let i = 0; i < 3; i++) await act(async () => new Promise((r) => setTimeout(r, 0)));
  return [...document.querySelectorAll<HTMLElement>('[role="menuitem"], [role="menuitemcheckbox"]')].find((i) => i.textContent === item)!;
};

it("evaluates each layer through the formula API and draws them", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const evals = bodies.filter((b) => b.path.endsWith("/evaluate")).map((b) => b.body);
  expect(evals).toHaveLength(2);
  expect(evals[0]).toMatchObject({ formula: "revenue", default_company: NVDA, basis: "fiscal", view: "quarter" });
  expect(evals[1]).toMatchObject({ formula: "operating_margin", view: "ttm" });
  expect($(".ch-title")?.textContent).toBe("NVDA: revenue (quarterly) and operating margin (TTM)");
  expect([...container.querySelectorAll(".ch-legend text")].map((t) => t.textContent)).toEqual([
    "NVDA revenue",
    "NVDA operating margin (TTM, right axis)",
  ]);
  expect(container.querySelectorAll(".lchart-svg rect[fill='currentColor']")).toHaveLength(2);
  expect($(".ch-foot")?.textContent).toContain("Fiscal quarters");
  // the footer reads as a sentence: the company, a date a person would write, no accession number
  expect(container.textContent).toContain("Latest filing used: NVDA 10-Q filed Aug 26, 2026.");
  expect($(".ch-foot")?.textContent).not.toMatch(/\d{10}-\d{2}-\d{6}/);
});

it("draws a segment layer (saved from the Revenue view) from /segments, with its own transforms", async () => {
  clearShared();
  const segRows = [seg("x:CloudMember", "FY2027 Q1", "2026-04-26", "30"), seg("x:CloudMember", "FY2027 Q2", "2026-07-26", "40")];
  vi.mocked(fetch).mockImplementation(async (url: string | URL | Request, init?: RequestInit) =>
    String(url).includes("/segments") ? Response.json({ as_of: "2026-11-02T00:00:00Z", rows: segRows }) : respond(String(url), init));
  await render({
    ...emptyChart(), title: "Cloud", align: "fiscal", range: "max", nextId: 2,
    layers: [{ id: 1, kind: "segment", companyId: NVDA, metric: "revenue", segmentAxis: "business_segment", members: ["x:CloudMember"], transform: "q", type: "sbar", axis: "L", name: "Cloud" }],
  });
  const asked = vi.mocked(fetch).mock.calls.map(([u]) => new URL(String(u), "http://x")).filter((u) => u.pathname.endsWith("/segments"));
  expect(asked.map((u) => [u.searchParams.get("axis"), u.searchParams.get("view")])).toEqual([["business_segment", "quarter"]]);
  expect(bodies.filter((b) => b.path.endsWith("/evaluate"))).toEqual([]); // not the formula API
  expect([...container.querySelectorAll(".ch-legend text")].map((t) => t.textContent)).toEqual(["Cloud"]);
  const card = $(".layer")!;
  expect(card.textContent).toContain("Segments");
  expect(card.textContent).toContain("Revenue by business segment: Cloud");
  const transforms = [...card.querySelectorAll<HTMLOptionElement>('select[aria-label="Transform"] option')].map((o) => o.value);
  expect(transforms).toEqual(["q", "ttm", "yoy", "contrib"]);
});

it("shows each layer's value, period and source filing on hover", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const svg = $(".lchart-svg")!;
  svg.getBoundingClientRect = () => ({ left: 0, top: 0, width: 900, height: 400 }) as DOMRect;
  await act(async () => svg.dispatchEvent(new MouseEvent("mousemove", { clientX: 880, bubbles: true })));
  const tip = $(".tip")!;
  expect(tip.textContent).toContain("FY2027 Q2");
  expect(tip.textContent).toContain("$46.74B");
  expect(tip.textContent).toContain("62.0%");
  expect(tip.textContent).toContain("10-Q filed Aug 26, 2026\u00a0· 0001045810-26-000075");
});

it("switches transform and hides layers", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const transform = container.querySelector<HTMLSelectElement>('select[aria-label="Transform"]')!;
  await act(async () => {
    transform.value = "yoy";
    transform.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await act(async () => {});
  expect(latest.layers[0]!.transform).toBe("yoy");
  expect(bodies.at(-1)?.body.formula).toBe("(revenue) / (revenue)[-4q] - 1");
  await act(async () => button("Hide").click());
  expect(container.querySelectorAll(".ch-legend text")).toHaveLength(1);
});

it("calendar alignment when the fiscal toggle can't apply", async () => {
  const s = companyChart(emptyChart(), NVDA);
  s.layers.push({ id: 9, kind: "metric", companyId: "0000789019", metric: "revenue", transform: "q", type: "line", axis: "L" });
  await render(s);
  // what's highlighted is what's applied, and it says why
  const on = [...container.querySelectorAll<HTMLButtonElement>('[aria-label="Quarters"] button')];
  expect(on.map((b) => [b.textContent, b.getAttribute("aria-pressed"), b.disabled])).toEqual([["Calendar", "true", false], ["Fiscal", "false", true]]);
  expect($(".chart-why")?.textContent).toBe("Calendar quarters: fiscal years only line up within one company, and this chart reads 2.");
  expect(bodies.filter((b) => b.path.endsWith("/evaluate")).every((b) => b.body.basis === "calendar")).toBe(true);
  // the choice is kept: hide the other company and fiscal is back
  expect(latest.align).toBe("fiscal");
  await act(async () => container.querySelectorAll<HTMLButtonElement>('button[aria-label^="Hide"]')[2]!.click());
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect($(".chart-why")).toBeNull();
  expect(container.querySelector('[aria-label="Quarters"] button.on')?.textContent).toBe("Fiscal");
});

it("checks formulas inline and reports a company the user can't read", async () => {
  vi.useFakeTimers();
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "formula", formula: "", transform: "ttm", type: "line", axis: "R" }], nextId: 2 });
  const input = container.querySelector<HTMLInputElement>('input[aria-label="Formula"]')!;
  await act(async () => {
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    set.call(input, "TSLA.revenue / revenue");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await act(async () => vi.advanceTimersByTime(400));
  await act(async () => {});
  expect(bodies.some((b) => b.path.endsWith("/validate"))).toBe(true);
  expect($(".layer .err")?.textContent).toContain("TSLA isn't one of your companies");
  await act(async () => input.dispatchEvent(new FocusEvent("focusout", { bubbles: true })));
  await act(async () => {});
  await act(async () => {});
  expect(latest.layers[0]!.formula).toBe("TSLA.revenue / revenue");
  expect(container.querySelector(".lchart-svg")).toBeNull();
});

it("exports the plotted data as CSV with exact values and sources", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const csv = await menuItem("Export", "CSV, exact values");
  await act(async () => csv.click());
  const [name, blob] = vi.mocked(download).mock.calls[0]!;
  expect(name).toBe("nvda-revenue-quarterly-and-operating-margin-ttm.csv");
  const text = await new Promise<string>((resolve) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.readAsText(blob as Blob);
  });
  expect(text).toContain("FY2027 Q2,46743000000,0001045810-26-000075,0.62,0001045810-26-000075");
});

const select = async (label: string, value: string, i = 0) => {
  const el = container.querySelectorAll<HTMLSelectElement>(`select[aria-label="${label}"]`)[i]!;
  await act(async () => {
    el.value = value;
    el.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await act(async () => {});
};

it("renames, recolours and reorders layers from the keyboard-reachable controls", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const name = container.querySelector<HTMLInputElement>('input[aria-label="Layer name (legend)"]')!;
  expect(name.placeholder).toBe("NVDA revenue");
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(name, "Quarterly sales");
    name.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await act(async () => name.dispatchEvent(new FocusEvent("focusout", { bubbles: true })));
  expect(latest.layers[0]!.name).toBe("Quarterly sales");
  expect([...container.querySelectorAll(".ch-legend text")][0]!.textContent).toBe("Quarterly sales");

  // the colour is the swatch itself, drawn in the class the line draws with (Riley 15)
  const rose = container.querySelector<HTMLButtonElement>('[role="radiogroup"][aria-label="Colour of Quarterly sales"] button[aria-label="Rose"]')!;
  expect(rose.className).toBe("swatch c5");
  await act(async () => rose.click());
  expect(latest.layers[0]!.color).toBe(5);
  expect(rose.getAttribute("aria-checked")).toBe("true");
  expect(container.querySelector(".ch-legend g")!.getAttribute("class")).toBe("c5");

  const down = container.querySelector<HTMLButtonElement>('button[aria-label="Move Quarterly sales down"]')!;
  expect(container.querySelector<HTMLButtonElement>('button[aria-label="Move Quarterly sales up"]')!.disabled).toBe(true);
  await act(async () => down.click());
  expect(latest.layers.map((l) => l.metric)).toEqual(["operating_margin", "revenue"]);
  expect(latest.layers.map((l) => l.color)).toEqual([1, 5]); // colours stay with their layers
});

it("offers stacked types, QoQ and per share, and every range", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const types = [...container.querySelector<HTMLSelectElement>('select[aria-label="Type"]')!.options].map((o) => o.value);
  expect(types).toEqual(["line", "bar", "area", "sbar", "sarea"]);
  await select("Transform", "qoq");
  expect(bodies.at(-1)?.body).toMatchObject({ formula: "(revenue) / (revenue)[-1q] - 1", view: "quarter" });
  // per share needs a diluted share count in the catalog, which this one lacks
  expect(container.textContent).toContain("Per share isn't available");
  expect([...container.querySelector<HTMLSelectElement>('select[aria-label="Transform"]')!.options].map((o) => o.value)).not.toContain("ps");
  expect([...container.querySelectorAll('[aria-label="Range"] button')].map((b) => b.textContent)).toEqual(["1y", "3y", "5y", "10y", "Max", "Custom"]);
  await act(async () => button("Max").click());
  await act(async () => {});
  expect(latest.range).toBe("max");
  expect(bodies.at(-1)?.body).not.toHaveProperty("from");
});

it("opens the clicked point's filing in the reader, and shows the values as a table", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const svg = $(".lchart-svg")!;
  svg.getBoundingClientRect = () => ({ left: 0, top: 0, width: 900, height: 400 }) as DOMRect;
  await act(async () => svg.dispatchEvent(new MouseEvent("click", { clientX: 880, clientY: 300, bubbles: true })));
  expect(window.location.hash).toBe(`#/filing/${NVDA}/0001045810-26-000075`);

  // keyboard: focus, move, Enter
  window.location.hash = "";
  await act(async () => svg.dispatchEvent(new KeyboardEvent("keydown", { key: "Home", bubbles: true })));
  expect($(".tip")?.textContent).toContain("FY2027 Q1");
  await act(async () => svg.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })));
  expect(window.location.hash).toBe(`#/filing/${NVDA}/0001045810-26-000075`);

  await act(async () => button("View as table").click());
  const table = container.querySelector("table")!;
  expect(table.querySelector("caption")?.textContent).toContain("values by quarter");
  expect([...table.querySelectorAll("thead th")].map((t) => t.textContent)).toEqual([
    "Period", "NVDA revenue USD", "NVDA operating margin (TTM) %",
  ]);
  expect(table.querySelector("tbody tr")!.textContent).toContain("FY2027 Q2$46.74B62.0%");
  expect(table.querySelector("tbody td")!.getAttribute("title")).toContain("10-Q filed Aug 26, 2026");
  expect(container.querySelector(".lchart-svg")!.closest("[hidden]")).not.toBeNull();
});

it("draws 10-K/10-Q and 8-K results markers when turned on", async () => {
  // the chart's default range reaches back three years and a quarter from today: pinned, so the
  // fixture's 2026 filings stay inside it as time passes
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-01T12:00:00Z"));
  await render(companyChart(emptyChart(), NVDA));
  expect(container.querySelector(".ch-mk")).toBeNull();
  const box = await menuItem("Show", "Filing markers");
  await act(async () => box.click());
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(latest.markers).toBe(true);
  const marks = [...container.querySelectorAll(".ch-mk")];
  // filed days apart: the results letter is drawn, the 10-Q is its stem (its hover still names it)
  expect(marks.map((m) => m.querySelector("text")?.textContent ?? null)).toEqual([null, "8"]);
  expect(marks[0]!.querySelector("title")!.textContent).toContain("NVDA 10-Q filed May 28, 2026");
  await act(async () => (marks[1] as unknown as SVGElement).dispatchEvent(new MouseEvent("click", { bubbles: true })));
  expect(window.location.hash).toBe(`#/filing/${NVDA}/0001045810-26-000061`);
});

it("marks the filings of the company a formula names by ticker, whatever its default company", async () => {
  // the chart's default range reaches back three years and a quarter from today: pinned, so the
  // fixture's 2026 filings stay inside it as time passes
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-01T12:00:00Z"));
  // analyst test 4, finding 14: MSFT.capex / MSFT.revenue with another default company drew no marker
  const MSFT = "0000789019";
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    const path = new URL(url, "http://x").pathname;
    if (path.endsWith("/filing-index")) {
      return Response.json({ filings: [
        { accession_no: "0000950170-26-000100", company_id: MSFT, name: "Microsoft", form: "10-Q", filed: "2026-05-28", accepted_at: null,
          period_of_report: "2026-03-31", filing_url: null, document_url: null, sections: null, sections_available: false },
      ] });
    }
    if (!path.endsWith("/evaluate")) return res;
    const body = await res.json();
    return Response.json({ ...body, unit: "ratio", display: "percent", inputs: [
      { input: 0, ref: "MSFT.capex", ticker: "MSFT", company_id: MSFT, metric: "capex", span: "ttm", lag_quarters: 0, unit: "USD" },
      { input: 1, ref: "MSFT.revenue", ticker: "MSFT", company_id: MSFT, metric: "revenue", span: "ttm", lag_quarters: 0, unit: "USD" },
    ] });
  }));
  await render({ ...emptyChart(), markers: true, layers: [
    { id: 1, kind: "formula", formula: "MSFT.capex / MSFT.revenue", defaultCompany: NVDA, transform: "ttm", type: "bar", axis: "R" },
  ], nextId: 2 });
  for (let i = 0; i < 3; i++) await act(async () => {});
  const fetched = vi.mocked(fetch).mock.calls.map(([u]) => new URL(String(u), "http://x").pathname);
  expect(fetched.some((p) => p.includes(`/companies/${MSFT}/filing-index`))).toBe(true);
  expect(fetched.some((p) => p.includes(`/companies/${NVDA}/filing-index`))).toBe(false);
  const marks = [...container.querySelectorAll(".ch-mk")];
  expect(marks.length).toBeGreaterThan(0);
  expect(marks.map((m) => m.querySelector("title")!.textContent).join(" ")).toContain("10-Q filed May 28, 2026");
});

it("runs the axis to the answer's day, so a balance that stopped in 2022 shows its gap, never as TTM", async () => {
  // analyst test 4, finding 13: GS loans over 10 years ended the axis at CY2022 Q2 and read "loans (TTM)"
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    if (!new URL(url, "http://x").pathname.endsWith("/evaluate")) return res;
    const body = await res.json();
    const at = (key: number, period: string, end: string) => ({ ...point(key, period, "180000000000"), period_end: end });
    return Response.json({ ...body, as_of: "2026-10-21T12:00:00Z",
      points: [at(8088, "CY2022 Q1", "2022-03-31"), at(8089, "CY2022 Q2", "2022-06-30")] });
  }));
  await render({ ...emptyChart(), range: 10, layers: [
    { id: 1, kind: "metric", companyId: NVDA, metric: "loans", transform: "ttm", type: "line", axis: "L" },
  ], nextId: 2 });
  expect([...container.querySelectorAll(".ch-legend text")].map((t) => t.textContent)).toEqual(["NVDA loans"]);
  expect(container.querySelector<HTMLSelectElement>('select[aria-label="Transform"]')!.selectedOptions[0]!.textContent).toBe("Quarterly");
  expect([...container.querySelectorAll(".ch-axis text")].at(-1)!.textContent).toBe("CY2026 Q2");
  expect([...container.querySelectorAll(".ch-foot")].map((f) => f.textContent).join(" ")).toContain("NVDA loans: stops at CY2022 Q2 (nothing on file after it).");
});

const type = async (input: HTMLInputElement, text: string) => {
  await act(async () => {
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    set.call(input, text);
    if (input.type === "text") input.setSelectionRange(text.length, text.length);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
};
/** Past CompanySearch's debounce, and its answer. */
const wait = async () => {
  await act(async () => {
    await new Promise((r) => setTimeout(r, 170));
  });
  for (let i = 0; i < 2; i++) await act(async () => {});
};
const key = (el: Element, k: string) => act(async () => {
  el.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }));
});

it("autocompletes metrics and tickers in formulas, and stops at a complete name", async () => {
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "formula", formula: "", defaultCompany: NVDA, transform: "ttm", type: "line", axis: "R" }], nextId: 2 });
  const input = container.querySelector<HTMLInputElement>('input[aria-label="Formula"]')!;
  const options = () => [...container.querySelectorAll('[role="option"]')].map((o) => o.querySelector("b")!.textContent);
  await type(input, "oper");
  expect(input.getAttribute("aria-expanded")).toBe("true");
  expect(options()).toEqual(["operating_margin"]);
  await key(input, "Tab");
  expect(input.value).toBe("operating_margin");
  expect(input.getAttribute("aria-expanded")).toBe("false");
  await type(input, "operating_margin ");
  expect(options()).toEqual([]);
  await type(input, "operating_margin / NV");
  expect(options()).toEqual(["NVDA."]);
  await key(input, "ArrowDown");
  expect(input.getAttribute("aria-activedescendant")).toMatch(/-0$/);
  await key(input, "Enter"); // moved to it: Enter takes it
  expect(input.value).toBe("operating_margin / NVDA.");
  expect(options()).toEqual(["eps_diluted", "operating_margin", "revenue"]);
  await key(input, "Escape");
  expect(input.getAttribute("aria-expanded")).toBe("false");
  // Enter without moving applies the formula, as before
  await type(input, "operating_margin / NVDA.revenue");
  await key(input, "Enter");
  await act(async () => {});
  expect(latest.layers[0]!.formula).toBe("operating_margin / NVDA.revenue");
});

it("custom range and annual frequency change what is asked", async () => {
  await render(companyChart(emptyChart(), NVDA));
  await act(async () => button("Custom").click());
  const first = container.querySelector<HTMLInputElement>('input[aria-label="First period end"]')!;
  const last = container.querySelector<HTMLInputElement>('input[aria-label="Last period end"]')!;
  await type(first, "2020-01-01");
  await type(last, "2025-12-31");
  await act(async () => {});
  expect(latest).toMatchObject({ range: "custom", start: "2020-01-01", end: "2025-12-31" });
  // the chart's own range (a layer with nothing to draw also asks once over everything on file)
  const revenue = () => bodies.filter((b) => b.path.endsWith("/evaluate") && b.body.formula === "revenue" && b.body.from).at(-1)!.body;
  expect(revenue()).toMatchObject({ from: "2020-01-01", to: "2025-12-31", view: "quarter" });
  await act(async () => button("Annual").click());
  await act(async () => {});
  expect(latest.frequency).toBe("annual");
  // quarterly revenue becomes the year's total: the TTM at each Q4
  expect(revenue()).toMatchObject({ view: "ttm", from: "2020-01-01" });
  expect([...container.querySelector<HTMLSelectElement>('select[aria-label="Transform"]')!.options].find((o) => o.value === "qoq")!.disabled).toBe(true);
  // the mock has no fourth quarters: no full year, only the year in progress, marked partial (F5)
  expect(container.textContent).not.toContain("No full year on file for these layers.");
  expect(container.textContent).toContain("FY2027 Q2*");
  expect(container.textContent).toContain("* FY2027 Q2: the latest quarter, not a full fiscal year (the trailing twelve months to it).");
});

it("deck output: light chart with subtitle, units and the source footnote", async () => {
  await render(companyChart(emptyChart(), NVDA));
  expect(container.querySelector(".lchart.deck")).toBeNull();
  expect([...container.querySelectorAll(".ch-unit")].map((t) => t.textContent)).toEqual(["USD", "%"]);
  const box = await menuItem("Show", "Deck output");
  await act(async () => box.click());
  expect(latest.deck).toBe(true);
  expect(container.querySelector(".lchart.deck")).not.toBeNull();
  expect($(".ch-sub")?.textContent).toBe("Fiscal quarters, FY2027 Q1–FY2027 Q2 · USD (left), % (right)");
  const foot = [...container.querySelectorAll(".ch-foot")].map((t) => t.textContent);
  expect(foot[0]).toBe("Source: SEC filings via Tributary; 10-Q for NVDA; latest NVDA 10-Q filed Aug 26, 2026; as of Oct 21, 2026.");
  expect(foot[1]).toContain("Fiscal quarters; TTM = trailing four quarters");
  await type(container.querySelector<HTMLInputElement>('input[aria-label="Subtitle"]')!, "USD billions, fiscal quarters");
  expect($(".ch-sub")?.textContent).toBe("USD billions, fiscal quarters");
  const svgItem = await menuItem("Export", "SVG, for slides");
  await act(async () => svgItem.click());
  const svg = await new Promise<string>((resolve) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.readAsText(vi.mocked(download).mock.calls.at(-1)![1] as Blob);
  });
  expect(svg).toContain("USD billions, fiscal quarters");
  expect(svg).toContain("Source: SEC filings via Tributary");
  expect(svg).toContain(".ch-bg{fill:#fff}");
});

it("keeps chart data in memory: coming back asks the API nothing", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const evals = () => bodies.filter((b) => b.path.endsWith("/evaluate")).length;
  expect(evals()).toBe(2);
  act(() => root.unmount());
  await render(companyChart(emptyChart(), NVDA));
  expect(evals()).toBe(2);
  expect(container.querySelectorAll(".ch-legend text")).toHaveLength(2);
});

it("writes the title from the layers until the user types one, and says when it's theirs", async () => {
  await render(companyChart(emptyChart(), NVDA));
  const field = container.querySelector<HTMLInputElement>('input[aria-label="Chart title"]')!;
  expect(field.value).toBe("");
  expect(field.placeholder).toBe("NVDA: revenue (quarterly) and operating margin (TTM)");
  expect($(".title-mode")).toBeNull();
  // hide the margin: the title follows, in the drawing too
  await act(async () => container.querySelectorAll<HTMLButtonElement>('button[aria-label^="Hide"]')[1]!.click());
  for (let i = 0; i < 2; i++) await act(async () => {});
  expect($(".ch-title")?.textContent).toBe("NVDA: revenue");
  await type(field, "My chart");
  expect($(".ch-title")?.textContent).toBe("My chart");
  expect($(".title-mode")?.textContent).toContain("Custom title");
  const csvItem = await menuItem("Export", "CSV, exact values");
  await act(async () => csvItem.click());
  expect(vi.mocked(download).mock.calls[0]![0]).toBe("my-chart.csv");
  await act(async () => button("Use automatic").click());
  expect(latest.title).toBe("");
  expect($(".ch-title")?.textContent).toBe("NVDA: revenue");
});

it("with Annual on, the title and the transform say annual, and the table says years", async () => {
  await render({ ...companyChart(emptyChart(), NVDA), frequency: "annual" });
  const transform = container.querySelector<HTMLSelectElement>('select[aria-label="Transform"]')!;
  const labels = [...transform.options].map((o) => o.textContent);
  expect(labels).toContain("Annual");
  expect(labels).not.toContain("TTM");
  expect(labels).not.toContain("Quarterly");
  expect(labels.filter((l) => l === "Annual")).toHaveLength(1);
  expect(transform.selectedOptions[0]!.textContent).toBe("Annual");
  expect(container.querySelector<HTMLInputElement>('input[aria-label="Chart title"]')!.placeholder).toContain("annual");
  expect(container.querySelector<HTMLInputElement>('input[aria-label="Chart title"]')!.placeholder).not.toContain("TTM");
});

it("draws a formula as soon as it's valid, without leaving the box", async () => {
  vi.useFakeTimers();
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "formula", formula: "", defaultCompany: NVDA, transform: "ttm", type: "line", axis: "L" }], nextId: 2 });
  const input = container.querySelector<HTMLInputElement>('input[aria-label="Formula"]')!;
  expect(container.textContent).toContain("Type a formula in the layer to plot it");
  await act(async () => {
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    set.call(input, "revenue");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
  expect(latest.layers[0]!.formula).toBe(""); // a short wait first
  await act(async () => vi.advanceTimersByTime(400));
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(latest.layers[0]!.formula).toBe("revenue");
  expect(document.activeElement === input || document.activeElement === document.body).toBe(true);
  expect(container.querySelector(".lchart-svg")).not.toBeNull();
  expect(container.textContent).toContain("Valid");
});

it("shows every bad name with what it meant, once", async () => {
  vi.useFakeTimers();
  const problems = [
    { code: "unknown_metric", message: "Unknown metric 'ebitda'", pos: 0, length: 6, hint: "Start typing to see the metric names" },
    { code: "unknown_metric", message: "Unknown metric 'revnue'", pos: 9, length: 6, hint: "Did you mean revenue?" },
  ];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, "http://x").pathname;
    if (path.endsWith("/validate")) return Response.json({ valid: false, errors: problems });
    if (path.endsWith("/evaluate")) return Response.json({ detail: { errors: problems } }, { status: 422 });
    return respond(url, init);
  }));
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "formula", formula: "ebitda / revnue", defaultCompany: NVDA, transform: "ttm", type: "line", axis: "L" }], nextId: 2 });
  await act(async () => vi.advanceTimersByTime(400));
  for (let i = 0; i < 3; i++) await act(async () => {});
  const errors = [...container.querySelectorAll(".layer .err")].map((e) => e.textContent);
  expect(errors).toEqual([
    "Unknown metric 'ebitda'. Start typing to see the metric names",
    "Unknown metric 'revnue'. Did you mean revenue?",
  ]);
  expect(container.textContent).not.toContain("/v1/");
});

it("takes a formula off the chart while its new text doesn't check, title and legend too (Riley 16)", async () => {
  vi.useFakeTimers();
  const problems = [{ code: "unknown_metric", message: "Unknown metric 'revnue'", pos: 0, length: 6, hint: "Did you mean revenue?" }];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, "http://x").pathname;
    if (path.endsWith("/validate")) {
      const body = JSON.parse(String(init?.body ?? "{}")) as { formula: string };
      return Response.json(body.formula.includes("revnue") ? { valid: false, errors: problems } : { valid: true, unit: "USD", display: null, errors: [] });
    }
    return respond(url, init);
  }));
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "formula", formula: "revenue", defaultCompany: NVDA, transform: "ttm", type: "line", axis: "L" }], nextId: 2 });
  await act(async () => vi.advanceTimersByTime(400));
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(container.querySelector(".lchart-svg")).not.toBeNull();
  const input = container.querySelector<HTMLInputElement>('input[aria-label="Formula"]')!;
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, "revnue / 2");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await act(async () => vi.advanceTimersByTime(400));
  for (let i = 0; i < 3; i++) await act(async () => {});
  // the old formula's line is gone, not left under the new one's error
  expect(container.querySelector(".lchart-svg")).toBeNull();
  expect(container.textContent).toContain("Not on the chart until the formula checks.");
});

it("names the company a formula reads, not the one in the box", async () => {
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "formula", formula: "TSLA.net_income / TSLA.revenue", defaultCompany: NVDA, transform: "ttm", type: "line", axis: "L" }], nextId: 2 });
  expect($(".layer b.grow")?.textContent).toBe("Formula TSLA");
});

it("reads a dimensionless layer as the API says, and lets the user choose", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    if (!new URL(url, "http://x").pathname.endsWith("/evaluate")) return res;
    const body = await res.json();
    return Response.json({ ...body, unit: "ratio", display: "number", points: body.points.map((p: object) => ({ ...p, value: "41.5" })) });
  }));
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "formula", formula: "receivables / revenue * 365", defaultCompany: NVDA, transform: "ttm", type: "line", axis: "L", name: "Receivable days" }], nextId: 2 });
  const reads = () => container.querySelector<HTMLSelectElement>('select[aria-label="Reads as"]')!;
  expect(reads().selectedOptions[0]!.textContent).toBe("Automatic (plain number)");
  expect([...container.querySelectorAll(".ch-grid text")].map((t) => t.textContent)).toContain("40");
  expect(container.textContent).not.toContain("4150");
  await select("Reads as", "percent");
  expect(latest.layers[0]!.display).toBe("percent");
  expect([...container.querySelectorAll(".ch-grid text")].map((t) => t.textContent).join(" ")).toContain("%");
  await select("Reads as", "auto");
  expect(latest.layers[0]).not.toHaveProperty("display", "percent");
  // a metric with dollars has nothing to choose
  await select("Transform", "yoy");
  expect(container.querySelector('select[aria-label="Reads as"]')).toBeNull();
});

it("says where a layer ended up, and when it couldn't be drawn", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    if (!new URL(url, "http://x").pathname.endsWith("/evaluate")) return res;
    const body = await res.json();
    const unit = /[-]4q/.test(body.formula) ? "ratio" : body.formula === "eps_diluted" ? "USD/shares" : body.formula === "NVDA.revenue / MSFT.revenue" ? "ratio" : "USD";
    return Response.json({ ...body, unit, display: unit === "ratio" ? "multiple" : null });
  }));
  await render({ ...emptyChart(), layers: [
    { id: 1, kind: "metric", companyId: NVDA, metric: "revenue", transform: "q", type: "line", axis: "L" },
    { id: 2, kind: "metric", companyId: NVDA, metric: "eps_diluted", transform: "q", type: "line", axis: "L" },
    { id: 3, kind: "formula", formula: "NVDA.revenue / MSFT.revenue", defaultCompany: NVDA, transform: "q", type: "line", axis: "L" },
  ], nextId: 4 });
  const cards = [...container.querySelectorAll(".layer")];
  // the Axis control says where the layer is drawn, not what it asked for (analyst test 4, #21)
  // two buttons, Left and Right, the pressed one the side drawn on, its unit in its name (Riley 102)
  const axis = (i: number) => cards[i]!.querySelector<HTMLButtonElement>('[aria-label="Axis"] [aria-pressed="true"]')!.getAttribute("aria-label");
  expect(axis(0)).toBe("Left axis (USD)");
  expect(axis(1)).toBe("Right axis (USD per share)");
  expect(cards[1]!.textContent).toContain("On the right axis: the left one reads in USD.");
  expect(cards[2]!.textContent).toContain("Not drawn: both axes already read in other units");
  expect([...container.querySelectorAll(".ch-unit")].map((u) => u.textContent)).toEqual(["USD", "USD per share"]);
  expect([...container.querySelectorAll(".ch-foot")].map((f) => f.textContent).join(" ")).toContain("Not drawn:");
  // choosing the left for EPS moves its unit there, and dollars to the right
  await act(async () => cards[1]!.querySelector<HTMLButtonElement>('[aria-label="Axis"] button[aria-label^="Left"]')!.click());
  expect(latest.layers.map((l) => l.axis)).toEqual(["R", "L", "L"]);
  expect([...container.querySelectorAll(".ch-unit")].map((u) => u.textContent)).toEqual(["USD per share", "USD"]);
  expect(axis(0)).toBe("Right axis (USD)");
  expect(container.querySelector(".layer")!.textContent).not.toContain("On the");
});

it("draws two layers of one unit on one axis, and says so on the layer that asked for the other", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    if (!new URL(url, "http://x").pathname.endsWith("/evaluate")) return res;
    const body = await res.json();
    return Response.json({ ...body, unit: "ratio", display: "percent" });
  }));
  await render({ ...emptyChart(), layers: [
    { id: 1, kind: "metric", companyId: NVDA, metric: "operating_margin", transform: "ttm", type: "line", axis: "L" },
    { id: 2, kind: "formula", formula: "free_cash_flow / revenue", defaultCompany: NVDA, transform: "ttm", type: "line", axis: "R" },
  ], nextId: 3 });
  const cards = [...container.querySelectorAll(".layer")];
  expect(cards[1]!.querySelector('[aria-label="Axis"] [aria-pressed="true"]')!.getAttribute("aria-label")).toBe("Left axis (%)");
  expect(cards[1]!.textContent).toContain("On the left axis with the other layers in %: one unit, one axis.");
  expect([...container.querySelectorAll(".ch-unit")].map((u) => u.textContent)).toEqual(["%"]);
});

it("a template with work to lose keeps it for Restore; on an empty chart it doesn't", async () => {
  const onReplace = vi.fn();
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  function WithReplace({ initial }: { initial: ChartState }) {
    const [chart, set] = useState(initial);
    latest = chart;
    return <ChartBuilder token="t" chart={chart} setChart={(f) => set(f)} onReplace={onReplace} />;
  }
  await act(async () => root.render(<WithReplace initial={companyChart(emptyChart(), NVDA)} />));
  for (let i = 0; i < 3; i++) await act(async () => {});
  const margins = await menuItem("Replace with a template", "Margins");
  await act(async () => margins.click());
  expect(onReplace).toHaveBeenCalledWith("Replaced your layers with the Margins template.");
  expect(latest.title).toBe("");
  expect(latest.layers.map((l) => l.metric)).toEqual(["operating_margin"]);
});

it("says only what would help when a layer has nothing to draw", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    if (!new URL(url, "http://x").pathname.endsWith("/evaluate")) return res;
    const body = await res.json();
    return Response.json({ ...body, points: [] });
  }));
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "metric", companyId: NVDA, metric: "revenue", transform: "ttm", type: "line", axis: "L" }], nextId: 2 });
  for (let i = 0; i < 3; i++) await act(async () => {});
  // asked over everything on file too: nothing there, so no "try a longer range"
  expect(bodies.filter((b) => b.path.endsWith("/evaluate")).map((b) => !!b.body.from)).toEqual([true, false]);
  expect(container.textContent).toContain("No values on file for these layers.");
  expect(container.textContent).not.toContain("try Max");
});

it("the chart's footnote says nothing is on file when the layer does, not 'in this range'", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    if (!new URL(url, "http://x").pathname.endsWith("/evaluate")) return res;
    const body = await res.json();
    const asked = JSON.parse(String(init?.body ?? "{}")) as { formula?: string };
    return Response.json(asked.formula?.includes("dividends_paid") ? { ...body, points: [] } : body);
  }));
  await render({ ...emptyChart(), layers: [
    { id: 1, kind: "metric", companyId: NVDA, metric: "revenue", transform: "ttm", type: "line", axis: "L" },
    { id: 2, kind: "metric", companyId: NVDA, metric: "dividends_paid", transform: "ttm", type: "line", axis: "L" },
  ], nextId: 3 });
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(container.querySelectorAll(".layer")[1]?.textContent).toContain("No values on file.");
  const svgText = container.querySelector("svg.lchart-svg")?.textContent ?? "";
  expect(svgText).toContain("No values on file:");
  expect(svgText).not.toContain("No values in this range");
});

it("offers a longer range only when there is something in it", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const res = respond(url, init);
    if (!new URL(url, "http://x").pathname.endsWith("/evaluate")) return res;
    const body = await res.json();
    const asked = JSON.parse(String(init?.body ?? "{}")) as { from?: string };
    return Response.json(asked.from ? { ...body, points: [] } : body);
  }));
  await render({ ...emptyChart(), layers: [{ id: 1, kind: "metric", companyId: NVDA, metric: "revenue", transform: "ttm", type: "line", axis: "L" }], nextId: 2 });
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(container.textContent).toContain("No values for these layers in this range: try Max.");
  expect($(".layer")?.textContent).toMatch(/the latest is FY2027 Q2: try Max\./);
});

it("the box next to the title charts a typed company's revenue as a new layer", async () => {
  await render(emptyChart());
  const input = container.querySelector<HTMLInputElement>('input[aria-label="Chart a company"]')!;
  const options = () => [...container.querySelectorAll('[aria-label="Chart a company results"] [role="option"]')].map((o) => o.textContent);
  await type(input, "nvid");
  await wait();
  expect(options()).toEqual(["NVDANvidia"]);
  // readable companies only: asked of the API, never a list held in the browser
  expect(searches.at(-1)!.searchParams.get("access")).toBe("financials");
  await type(input, "zzz");
  await wait();
  expect(options()).toEqual([]);
  expect(container.querySelector(".co-none")?.textContent).toContain("No company matches “zzz”");
  await type(input, "NVDA");
  await wait();
  await key(input, "Enter");
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(input.value).toBe("");
  expect(latest.layers).toMatchObject([{ kind: "metric", companyId: NVDA, metric: "revenue", transform: "ttm" }]);
  expect(bodies.some((b) => b.path.endsWith("/evaluate") && b.body.default_company === NVDA)).toBe(true);
});

it("finds a company past any first page of names, and a layer's company is the same search", async () => {
  await render(companyChart(emptyChart(), NVDA));
  // nothing asks for a long list up front
  const screens = vi.mocked(fetch).mock.calls.map(([u]) => new URL(String(u), "http://x")).filter((u) => u.pathname.endsWith("/v1/screener"));
  expect(screens.every((u) => Number(u.searchParams.get("limit")) <= 2)).toBe(true);
  const change = container.querySelector<HTMLButtonElement>('button[aria-label^="Company: Nvidia"]')!;
  expect(change.textContent).toContain("NVDA");
  await act(async () => change.click());
  const box = container.querySelector<HTMLInputElement>('input[aria-label="Company"]')!;
  await type(box, "TSLA");
  await wait();
  const option = container.querySelector<HTMLButtonElement>('[aria-label="Company results"] [role="option"]')!;
  expect(option.textContent).toBe("TSLATesla");
  await act(async () => option.click());
  for (let i = 0; i < 3; i++) await act(async () => {});
  expect(latest.layers[0]!.companyId).toBe("0001318605");
  // the layer's legend name uses the pick's ticker at once, no CIK in between
  expect(container.querySelector<HTMLInputElement>('input[aria-label="Layer name (legend)"]')!.placeholder).toBe("TSLA revenue");
});
