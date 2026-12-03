/** The assistant's UI actions (agent-api `action` events) applied to client state, and the
 * screen context sent with each question. Pure: the hook that applies them with Undo is
 * useUiActions. agent-api has already checked every company and metric as this user; the
 * chart then reads data through the Query API like any other layer, so nothing here can
 * widen access. */

import { clean, type ScreenFilters } from "../companies/screen";
import { AGENT_COLUMNS, cleanCompare, columnsOf, type CompareState } from "../compare/state";
import { metricLabel } from "../chart/metrics";
import { addLayer, MAX_LAYERS, type ChartState, type Layer, chartTitle } from "../chart/model";
import type { Route } from "../route";
import type { UiAction, UiContext, UiLayer, UiScreenFilters } from "../types";

type ChartAction = Extract<
  UiAction,
  { action: "set_chart_layers" | "add_chart_layer" | "remove_chart_layer" | "set_chart_options" }
>;

const CHART_ACTIONS = new Set(
  ["set_chart_layers", "add_chart_layer", "remove_chart_layer", "set_chart_options"],
);

export function isChartAction(a: UiAction): a is ChartAction {
  return CHART_ACTIONS.has(a.action);
}

function toLayer(l: UiLayer): Omit<Layer, "id"> {
  const style = { transform: l.transform, type: l.type, axis: l.axis };
  return l.kind === "formula"
    ? { kind: "formula", formula: l.formula ?? "", ...(l.company_id ? { defaultCompany: l.company_id } : {}), ...style }
    : { kind: "metric", companyId: l.company_id ?? undefined, metric: l.metric, ...style };
}

export function applyChartAction(s: ChartState, a: ChartAction): ChartState {
  switch (a.action) {
    case "set_chart_layers": {
      // no title of its own: the chart's automatic one, from these layers
      const empty: ChartState = { ...s, layers: [], title: a.title ?? "" };
      return a.layers.slice(0, MAX_LAYERS).reduce<ChartState>((acc, l) => addLayer(acc, toLayer(l)), empty);
    }
    case "add_chart_layer":
      return addLayer(s, toLayer(a.layer));
    case "remove_chart_layer":
      return {
        ...s,
        layers: s.layers.filter(
          (l) =>
            !(
              (a.company_id === null || l.companyId === a.company_id || l.defaultCompany === a.company_id) &&
              (a.metric === null || l.metric === a.metric)
            ),
        ),
      };
    case "set_chart_options": {
      const o = a.options;
      return {
        ...s,
        ...(o.range ? { range: o.range } : {}),
        ...(o.align ? { align: o.align } : {}),
        ...(o.title !== undefined ? { title: o.title } : {}),
        layers: s.layers.map((l) => ({
          ...l,
          ...(o.transform ? { transform: o.transform } : {}),
          ...(o.type ? { type: o.type } : {}),
        })),
      };
    }
  }
}

/** Comps after a set_compare action: its target and peers, and its columns or the current
 * ones. */
export function compareAfter(
  current: CompareState,
  a: Extract<UiAction, { action: "set_compare" }>,
): CompareState {
  return cleanCompare({
    target: a.target.company_id,
    peers: a.peers.map((p) => p.company_id),
    cols: a.columns ?? current.cols,
  });
}

/** Filters after a set_screen_filters action: merged into the current ones unless reset. The
 * agent's `sectors` and `industries` are the screen's sector and sector_industry (an empty list
 * clears one). */
export function screenAfter(current: ScreenFilters, filters: UiScreenFilters, reset: boolean): ScreenFilters {
  const { sectors, industries, ...rest } = filters;
  const grouping: Partial<ScreenFilters> = {
    ...(sectors ? { sector: sectors.length ? sectors : undefined } : {}),
    ...(industries ? { sector_industry: industries.length ? industries : undefined } : {}),
  };
  return clean({ ...(reset ? {} : current), ...(rest as ScreenFilters), ...grouping, page: undefined });
}

const MAX_CONTEXT = 3800; // agent-api refuses more than 4000 bytes

/** What the screen shows, for the agent: the page, its company, and the chart or screen when
 * that's the page. `name` labels companies the way the user sees them. */
export function uiContext(route: Route, chart: ChartState, name: (id: string) => string | null): UiContext {
  // the status page is an information page like About (agent-api's pages have no "status")
  // (and Settings: agent-api's pages have no "settings"; the assistant has no price tool; and
  // "Using the API": agent-api's pages have no "api")
  // an analysis project is a workspace to agent-api (its pages have no "analysis"): its thesis
  // and model steps are those pages; the alerts list is about the user's companies, like Home;
  // the portfolio is the user's own and the agent has no part of it: an information page too, as
  // is connecting an app (the consent screen)
  const ctx: UiContext = {
    // Your data (B2) is the user's own too: nothing of it goes to the assistant
    page: route.view === "status" || route.view === "settings" || route.view === "api" || route.view === "portfolio"
      || route.view === "data" || route.view === "connect" || route.view === "notfound" || route.view === "ticker" ? "about"
      : route.view === "alerts" ? "home"
      // a saved screen's link is Companies a moment later (agent-api's pages have no "screen")
      : route.view === "screen" ? "companies"
      : route.view === "analysis" ? (route.step === "thesis" || route.step === "model" ? route.step : "workspace")
      : route.view,
  };
  if (route.view === "company" || route.view === "filing") ctx.company_id = route.companyId;
  // agent-api's tabs predate Revenue: it is reported as the segments tab (same data family);
  // the Price tab ("Connect your data") as the overview (the agent can't read prices); Earnings
  // as filings (the release is an 8-K)
  if (route.view === "company" && route.tab) {
    ctx.tab = route.tab === "revenue" ? "segments" : route.tab === "price" ? "overview" : route.tab === "earnings" ? "filings" : route.tab;
  }
  if (route.view === "compare" && route.compare) {
    const c = route.compare;
    // agent-api's CompareColumn knows the first eleven columns only (F4's bank columns aren't
    // in it, and its UiContext is strict): send those
    ctx.compare = { ...(c.target ? { target: c.target } : {}), peers: c.peers ?? [], columns: columnsOf(c).filter((k) => AGENT_COLUMNS.includes(k)) };
  }
  if (route.view === "search" && route.search) {
    ctx.query = route.search.q;
    if (route.search.company) ctx.company_id = route.search.company;
  }
  if (route.view === "filing") {
    ctx.accession_no = route.accessionNo;
    if (route.section) ctx.section_key = route.section;
  }
  // agent-api's ScreenFilters is strict: no data check, grouping sort (F4) or own metrics (B2d:
  // nothing of Your data reaches the assistant) there; the screen's sector and sector_industry
  // are its `sectors` and `industries` (an agent-api without them refuses the context: `ask`
  // asks again without them)
  if (route.view === "companies" && route.screen) {
    const { sector, sector_industry, ...s } = route.screen;
    ctx.screen = { ...s, page: undefined, issue: undefined, severity: undefined, metric: undefined,
      ...(sector?.length ? { sectors: sector } : {}), ...(sector_industry?.length ? { industries: sector_industry } : {}),
      sort: s.sort?.replace(/^-/, "") === "sector" ? undefined : s.sort } as UiContext["screen"];
  }
  if (route.view === "chart") {
    // segment and price layers stay out: agent-api's context knows metric and formula layers
    // only (and a user's prices never go to the model)
    const shown = chart.layers.filter((l): l is typeof l & { kind: "metric" | "formula" } => l.kind === "metric" || l.kind === "formula");
    const layers = shown.map((l) => ({
      kind: l.kind,
      ...(l.companyId ? { company_id: l.companyId } : l.defaultCompany ? { company_id: l.defaultCompany } : {}),
      ...((l.companyId ?? l.defaultCompany) && name((l.companyId ?? l.defaultCompany)!)
        ? { label: name((l.companyId ?? l.defaultCompany)!)!.slice(0, 40) }
        : {}),
      ...(l.metric ? { metric: l.metric } : {}),
      ...(l.formula ? { formula: l.formula.slice(0, 300) } : {}),
      // contrib exists only on segment layers (left out above)
      transform: l.transform as Exclude<typeof l.transform, "contrib">,
      type: l.type,
      axis: l.axis,
      hidden: l.hidden ?? false,
    }));
    const title = chartTitle(chart, (id) => name(id) ?? "?", metricLabel).slice(0, 200);
    ctx.chart = { title, range: chart.range, frequency: chart.frequency ?? "quarterly", align: chart.align, layers };
    while (JSON.stringify(ctx).length > MAX_CONTEXT && ctx.chart.layers.length) ctx.chart.layers.pop();
  }
  return JSON.parse(JSON.stringify(ctx)) as UiContext; // drops undefined fields
}
