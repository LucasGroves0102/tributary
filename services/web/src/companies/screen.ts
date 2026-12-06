/** Screener filter state: what the Companies URL holds (`#/companies?band=1b-10b&margin=20`)
 * and how it maps to the Query API's /v1/screener parameters. `parseScreen` drops anything it
 * doesn't recognize, so a hand-edited URL can't send the API a malformed filter. */

export const BANDS = ["lt100m", "100m-1b", "1b-10b", "10b-100b", "gte100b"] as const;
export type Band = (typeof BANDS)[number];
export const BAND_LABELS: Record<Band, string> = {
  lt100m: "Under $100M",
  "100m-1b": "$100M to $1B",
  "1b-10b": "$1B to $10B",
  "10b-100b": "$10B to $100B",
  gte100b: "$100B and over",
};

export const FILER_CATEGORIES = ["large_accelerated", "accelerated", "non_accelerated"] as const;
export type FilerCategory = (typeof FILER_CATEGORIES)[number];
export const FILER_LABELS: Record<FilerCategory, string> = {
  large_accelerated: "Large accelerated",
  accelerated: "Accelerated",
  non_accelerated: "Non-accelerated",
};

export const EXCHANGES = ["NYSE", "Nasdaq", "CBOE", "OTC"] as const;

/** What each data-quality check flags (migrations 014, 018, 023, 041, 072: ops.check_financials). The
 * screener's "with a finding of this check" filter, and which status-page rows link to it (the page
 * words its rows itself, by check and severity). */
export const CHECKS: Record<string, string> = {
  impossible_value: "Impossible values: negative revenue, assets, debt or share counts, a part larger than its total, EPS of the wrong sign or scale, EPS above net income per share, or operating income above revenue",
  overlapping_quarters: "A quarter starting before the previous one ended",
  calendar_collision: "Two quarters of a metric in one calendar quarter",
  annual_sum: "Four quarters differing from the reported year by more than 1%",
  series_gap: "A quarter missing after two or more contiguous ones, or a fourth quarter withheld because a results release shows its year and nine months on different bases",
  sign_flip: "An expense or outflow below zero, or whose sign differs from both neighbouring quarters, or income tax whose sign its quarter's pretax and net income deny",
  outlier: "A one-quarter spike of 10× or more, or a drop to a thousandth: seasonal, a one-off, or a scale error in the filing",
  tag_disagreement: "Two tags of one line in one filing that can't both be right: one figure in two scales, or a total under a fifth of its own part",
  statement_mismatch: "A filing's own statement table printing another revenue, net income or total assets than the figure shown",
  printed_mismatch: "A figure whose XBRL value differs from the number its filing prints at that line",
  release_quarter: "A derived quarter its company's results release prints as another figure",
  mistagged_fact: "A figure kept out of the data: a period ending after its filing, debt above total liabilities, or a CET1 ratio at a regulatory minimum",
  net_debt_gap: "Debt and cash on file but no net debt: investments or debt can't be told apart from a gap",
  segment_sum_business_segment: "Business segments not adding up to the company total (±1%)",
  segment_sum_geography: "Geographic segments not adding up to the company total (±1%)",
  segment_sum_product_service: "Product and service lines not adding up to the company total (±1%)",
  segment_negative_quarter: "A segment's derived quarter below zero: its year and nine months come from filings on different bases",
  segment_over_revenue: "A segment's revenue above three times the company's for the quarter: another scale or basis",
  segment_high_quarter: "A segment's derived quarter above five times its reported ones: its year and nine months come from filings on different bases",
  restatement: "A figure a later filing changed by more than 0.5% (a warning where it is a scale or sign slip the company's other figures show)",
};

/** A check's description, or undefined when `check` isn't one: own keys only, so an address's
 * `issue=constructor` or `toString` (Object.prototype's) is no check. */
export function checkName(check: string | null | undefined): string | undefined {
  return check && Object.prototype.hasOwnProperty.call(CHECKS, check) ? CHECKS[check] : undefined;
}

/** Value columns the screener shows, in order. Ratios are fractions in the API. */
export const SCREEN_COLUMNS: { key: string; label: string; period: string; kind: "usd" | "pct" | "growth" | "x" }[] = [
  { key: "revenue_ttm", label: "Revenue", period: "TTM", kind: "usd" },
  { key: "revenue_growth_ttm", label: "Rev growth", period: "TTM YoY", kind: "growth" },
  { key: "gross_margin_ttm", label: "Gross mgn", period: "TTM", kind: "pct" },
  { key: "operating_margin_ttm", label: "Op mgn", period: "TTM", kind: "pct" },
  { key: "free_cash_flow_ttm", label: "FCF", period: "TTM", kind: "usd" },
  { key: "net_debt_q", label: "Net debt", period: "qtr end", kind: "usd" },
  { key: "debt_to_equity_q", label: "Debt/eq", period: "qtr end", kind: "x" },
];

/** Sorts on the Company and Industry columns; the value columns sort by their key. "sector" is
 * the grouping: by sector, then industry (migration 046). */
const META_SORTS = new Set(["name", "sic", "fiscal_year_end", "sector"]);
export const GROUP_SORT = "sector";
const SORTS = new Set([...META_SORTS, ...SCREEN_COLUMNS.map((c) => c.key)]);
export const DEFAULT_SORT = "-revenue_ttm";
export const PAGE_SIZE = 50;

export interface ScreenFilters {
  /** name contains, or exact ticker */
  q?: string;
  /** SIC description contains */
  industry?: string;
  /** one 4-digit SIC code (from clicking a row's industry) */
  sic?: string;
  /** sectors of Tributary's open grouping over SIC (/v1/sectors), and industries: a tree, as the
   * screener reads them together (an industry narrows its own sector, a sector none of whose
   * industries is chosen counts whole). The URL repeats the key; a saved screen keeps one as a string. */
  sector?: string[];
  sector_industry?: string[];
  band?: Band;
  /** minimum revenue growth, TTM YoY, in percent */
  growth?: number;
  /** minimum operating margin, TTM, in percent */
  margin?: number;
  /** fiscal year end month, 1-12 */
  fye?: number;
  exchange?: string;
  filer?: FilerCategory;
  /** a data check's name (CHECKS): companies with a finding of it, from the status page */
  issue?: string;
  /** with issue: only findings of this severity (the status page counts each check's companies
   * per severity: outlier warnings 2,703 companies, either severity 3,983 on 2026-12-03) */
  severity?: Severity;
  /** only companies whose financials the user can read */
  mine?: boolean;
  sort?: string;
  /** 0-based page of PAGE_SIZE rows */
  page?: number;
  /** the user's own metrics as columns (B2d): workspace item ids, at most MAX_METRICS */
  metric?: string[];
}

const KEYS = ["q", "industry", "sic", "sector", "sector_industry", "band", "growth", "margin", "fye",
  "exchange", "filer", "issue", "severity", "mine", "sort", "page"] as const;
/** a finding's severity (ops.quality_findings), the status page's rows */
export const SEVERITIES = ["error", "warning", "info"] as const;
export type Severity = (typeof SEVERITIES)[number];
const SEVERITY_WORDS: Record<Severity, string> = { error: "errors", warning: "warnings", info: "info" };
/** the screener's limits on the grouping's names (query-api ui.py, workspaces.ScreenState) */
export const MAX_SECTORS = 12;
export const MAX_INDUSTRIES = 20;
/** own metrics a screen evaluates (query-api screener.MAX_METRICS) */
export const MAX_METRICS = 5;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
/** an own metric's column key: m_<item id without dashes> */
const METRIC_KEY = /^m_[0-9a-f]{32}$/;

function text(v: string | null, max = 100): string | undefined {
  const t = v?.trim();
  return t ? t.slice(0, max) : undefined;
}

function num(v: string | null, lo: number, hi: number): number | undefined {
  if (v === null || v.trim() === "") return undefined;
  const n = Number(v);
  return Number.isFinite(n) && n >= lo && n <= hi ? n : undefined;
}

function int(v: string | null, lo: number, hi: number): number | undefined {
  const n = num(v, lo, hi);
  return n !== undefined && Number.isInteger(n) ? n : undefined;
}

/** Names from repeated keys: trimmed, each once, at most `count`; undefined when none. */
function names(vs: string[], max: number, count: number): string[] | undefined {
  const out = [...new Set(vs.map((v) => text(v, max)).filter((v): v is string => v !== undefined))].slice(0, count);
  return out.length ? out : undefined;
}

export function parseScreen(query: string): ScreenFilters {
  const p = new URLSearchParams(query);
  const f: ScreenFilters = {
    q: text(p.get("q")),
    industry: text(p.get("industry")),
    sic: /^\d{4}$/.test(p.get("sic") ?? "") ? p.get("sic")! : undefined,
    sector: names(p.getAll("sector"), 40, MAX_SECTORS),
    sector_industry: names(p.getAll("sector_industry"), 60, MAX_INDUSTRIES),
    band: (BANDS as readonly string[]).includes(p.get("band") ?? "") ? (p.get("band") as Band) : undefined,
    growth: num(p.get("growth"), -1000, 100000),
    margin: num(p.get("margin"), -1000, 100),
    fye: int(p.get("fye"), 1, 12),
    exchange: text(p.get("exchange"), 20),
    filer: (FILER_CATEGORIES as readonly string[]).includes(p.get("filer") ?? "")
      ? (p.get("filer") as FilerCategory)
      : undefined,
    issue: checkName(p.get("issue")) ? p.get("issue")! : undefined,
    severity: checkName(p.get("issue")) && (SEVERITIES as readonly string[]).includes(p.get("severity") ?? "")
      ? (p.get("severity") as Severity)
      : undefined,
    mine: p.get("mine") === "1" ? true : undefined,
    sort: sortable((p.get("sort") ?? "").replace(/^-/, "")) ? p.get("sort")! : undefined,
    page: int(p.get("page"), 1, 10000),
    metric: [...new Set(p.getAll("metric").map((m) => m.toLowerCase()).filter((m) => UUID.test(m)))].slice(0, MAX_METRICS),
  };
  return clean(f);
}

/** Drops unset fields and defaults, so equal screens serialize equally. */
export function clean(f: ScreenFilters): ScreenFilters {
  const out: ScreenFilters = {};
  for (const k of KEYS) {
    const v = f[k];
    if (v === undefined || v === "" || v === false) continue;
    if (k === "sort" && v === DEFAULT_SORT) continue;
    if (k === "page" && v === 0) continue;
    if (Array.isArray(v)) {
      if (v.length) (out as Record<string, unknown>)[k] = [...v];
      continue;
    }
    (out as Record<string, unknown>)[k] = v;
  }
  if (f.metric?.length) out.metric = [...f.metric];
  return out;
}

/** The URL query for a screen, in a fixed key order ("" when nothing is set). */
export function screenQuery(f: ScreenFilters): string {
  const c = clean(f);
  const p = new URLSearchParams();
  for (const k of KEYS) {
    const v = c[k];
    if (Array.isArray(v)) for (const x of v) p.append(k, x);
    else if (v !== undefined) p.set(k, v === true ? "1" : String(v));
  }
  for (const m of c.metric ?? []) p.append("metric", m);
  return p.toString();
}

export function isEmpty(f: ScreenFilters): boolean {
  return screenQuery({ ...f, sort: undefined, page: undefined }) === "";
}

/** How many filters are set: the count on the collapsed filter band. */
export function activeFilters(f: ScreenFilters): number {
  return [f.q, f.industry, f.sic, ...(f.sector ?? []), ...(f.sector_industry ?? []), f.band, f.growth, f.margin, f.fye, f.exchange, f.filer, f.issue, f.mine]
    .filter((v) => v !== undefined && v !== "" && v !== false).length;
}

/** Percent → fraction as a decimal string without float noise: 12.5 → "0.125". */
export function fraction(percent: number): string {
  return String(Number((percent / 100).toPrecision(12)));
}

type Params = Record<string, string | number | string[]>;

/** What the count above the table counts. Without a name or a data check, a company with none of
 * the shown columns isn't listed (the API's rule), so the count doesn't claim a row of blanks. */
export function countWords(f: ScreenFilters): string {
  return f.q || f.issue ? "" : " with figures in these columns";
}

/** Whether the screener sorts on this key (saved screens and URLs take only these): a value column,
 * a metadata sort, or an own metric's column (B2d). */
export const sortable = (key: string) => SORTS.has(key) || METRIC_KEY.test(key);

/** /v1/screener query parameters for a screen, reading these value columns. */
export function screenParams(f: ScreenFilters, columns: string[] = SCREEN_COLUMNS.map((c) => c.key)): Params {
  const where: string[] = [];
  if (f.growth !== undefined) where.push(`revenue_growth_ttm:gte:${fraction(f.growth)}`);
  if (f.margin !== undefined) where.push(`operating_margin_ttm:gte:${fraction(f.margin)}`);
  const p: Params = {
    columns,
    sort: f.sort ?? DEFAULT_SORT,
    limit: PAGE_SIZE,
    offset: (f.page ?? 0) * PAGE_SIZE,
  };
  if (where.length) p.where = where;
  if (f.q) p.q = f.q;
  if (f.industry) p.industry = f.industry;
  if (f.sic) p.sic = [f.sic];
  if (f.sector?.length) p.sector = [...f.sector];
  if (f.sector_industry?.length) p.sector_industry = [...f.sector_industry];
  if (f.band) p.revenue_band = f.band;
  if (f.fye) p.fiscal_year_end_month = f.fye;
  if (f.exchange) p.exchange = [f.exchange];
  if (f.filer) p.filer_category = [f.filer];
  if (f.issue) p.issue = f.issue;
  if (f.issue && f.severity) p.issue_severity = f.severity;
  if (f.mine) p.access = "financials";
  // own metrics: the API adds their columns (m_<id>) after these
  if (f.metric?.length) p.metric = f.metric;
  return p;
}

/** Whether a screen filters on values: ungranted companies can't match those. */
export function hasValueFilter(f: ScreenFilters): boolean {
  return f.growth !== undefined || f.margin !== undefined || f.band !== undefined;
}

/** A short description for the assistant's "Applied" line and the page subtitle. */
export function describe(f: ScreenFilters): string {
  const parts = [
    f.q && `name or ticker "${f.q}"`,
    f.industry && `industry contains "${f.industry}"`,
    f.sic && `SIC ${f.sic}`,
    sectorWords(f),
    f.band && `revenue ${BAND_LABELS[f.band]}`,
    f.growth !== undefined && `revenue growth ≥ ${f.growth}%`,
    f.margin !== undefined && `operating margin ≥ ${f.margin}%`,
    f.fye && `fiscal year ends in ${MONTHS[f.fye - 1]}`,
    f.exchange && `on ${f.exchange}`,
    f.filer && FILER_LABELS[f.filer].toLowerCase() + " filers",
    f.issue && `data check: ${issueWords(f)}`,
    f.mine && "only companies you can read",
  ].filter(Boolean);
  return parts.length ? parts.join(", ") : "no filters";
}

/** A screen's filters as a name: every one, tersely (Morgan 33: "Revenue $1B to $10B" named a screen
 * with growth and margin filters too), in `describe`'s order. */
export function nameClauses(f: ScreenFilters): string[] {
  return [
    f.q && `"${f.q}"`,
    f.industry && `industry "${f.industry}"`,
    f.sic && `SIC ${f.sic}`,
    sectorName(f),
    f.band && `revenue ${BAND_LABELS[f.band]}`,
    f.growth !== undefined && `growth ≥ ${f.growth}%`,
    f.margin !== undefined && `operating margin ≥ ${f.margin}%`,
    f.fye && `FY ends ${MONTHS[f.fye - 1]}`,
    f.exchange,
    f.filer && FILER_LABELS[f.filer].toLowerCase() + " filers",
    f.issue && `check: ${issueWords(f)}`,
    f.mine && "readable only",
  ].filter((x): x is string => typeof x === "string" && x !== "");
}

/** A data check in words, with its severity when the status page's link gave one. */
export function issueWords(f: ScreenFilters): string {
  const name = checkName(f.issue) ?? f.issue ?? "";
  return f.severity ? `${name} (${SEVERITY_WORDS[f.severity]})` : name;
}

/** The grouping's filters in words: one industry in its sector as before ("Energy: Coal"), else
 * the sectors and the industries, each listed. */
function sectorWords(f: ScreenFilters): string | undefined {
  const s = f.sector ?? [];
  const i = f.sector_industry ?? [];
  if (i.length === 1 && s.length <= 1) return `${s.length ? `${s[0]}: ` : ""}${i[0]}`;
  const parts = [
    s.length && `${s.length === 1 ? "sector" : "sectors"} ${s.join(", ")}`,
    i.length && `industries ${i.join(", ")}`,
  ].filter(Boolean);
  return parts.length ? parts.join("; ") : undefined;
}

/** The grouping in a screen's name: its industries (a sector with one industry is that industry, as
 * before), then any other sectors. */
function sectorName(f: ScreenFilters): string | undefined {
  const s = f.sector ?? [];
  const i = f.sector_industry ?? [];
  const shown = i.length && s.length <= 1 ? i : [...i, ...s];
  return shown.length ? shown.join(", ") : undefined;
}

export const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];

/** SEC fiscal year end "0126" (MMDD) → "January". A 52/53-week year ends up to a week into the next
 * month, so a day of 1-7 belongs to the month before: J&J's "0103" is December, Target's "0201"
 * January, and NVIDIA's "0131" stays January. silver.fiscal_year_end_month (migration 042), which the
 * screener's filter and sort use, is the same rule: change both. */
export function fyeMonth(fye: string | null): string | null {
  const m = Number(fye?.slice(0, 2));
  if (!(m >= 1 && m <= 12)) return null;
  const first = Number(fye?.slice(2, 4)) <= 7;
  return MONTHS[first ? (m + 10) % 12 : m - 1]!;
}
