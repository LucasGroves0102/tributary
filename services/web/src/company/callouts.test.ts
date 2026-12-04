import { describe, expect, it } from "vitest";

import { fin } from "../fixtures";
import type { Callout } from "../types";
import { calloutLines, calloutText } from "./callouts";
import { metricTable, STATEMENTS } from "./data";

// Production's callouts (hermes, 2026-12-04): Alnylam's newest diluted EPS 15.72 after 1.51 and 1.21,
// Iovance's diluted shares 455,919,000 after 418,511 and 450,189 (a filing's thousands read as shares)
const EPS: Callout = {
  metric: "eps_diluted", period_end: "2026-09-30", kind: "outlier", edge: true, value: 15.72, factor: 10.4,
  beside: [{ period_end: "2026-03-31", value: 1.51 }, { period_end: "2026-06-30", value: 1.21 }], seasonal: false,
};
const SHARES: Callout = {
  metric: "weighted_shares_diluted", period_end: "2026-09-30", kind: "outlier", edge: true, value: 455_919_000,
  factor: 1013, beside: [{ period_end: "2026-03-31", value: 418_511 }, { period_end: "2026-06-30", value: 450_189 }],
  seasonal: false,
};

describe("callouts read each figure as the row's cells do", () => {
  it("per share to the cent, a share count as shares, an amount in the table's currency", () => {
    expect(calloutText(EPS, "EPS (diluted)", "FY2026 Q3", 1, false, "eps")).toBe(
      "EPS (diluted), FY2026 Q3: $15.72, 10 times the two quarters before it, $1.51 and $1.21. The filing says why.");
    expect(calloutText(SHARES, "Diluted shares", "FY2026 Q3", 1, false, "shares")).toBe(
      "Diluted shares, FY2026 Q3: 455.9M, 1013 times the two quarters before it, 0.4M and 0.5M. The filing says why.");
    const revenue = { ...EPS, metric: "revenue", value: 6.05e9, beside: [{ period_end: "x", value: 2.42e8 }, { period_end: "y", value: 2.43e8 }] };
    expect(calloutText(revenue, "Revenue", "FY2026 Q3", 1, false, "usd", "EUR")).toBe(
      "Revenue, FY2026 Q3: €6.05B, 10 times the two quarters before it, €242.0M and €243.0M. The filing says why.");
  });

  it("in the list under an income statement, from the table's rows", () => {
    const ends = ["2026-03-31", "2026-06-30", "2026-09-30"];
    const rows = ends.flatMap((e, i) => [
      fin("eps_diluted", e, ["1.51", "1.21", "15.72"][i]!, `FY2026 Q${i + 1}`),
      fin("weighted_shares_diluted", e, ["418511", "450189", "455919000"][i]!, `FY2026 Q${i + 1}`, { unit: "shares" }),
    ]);
    const t = metricTable(rows, STATEMENTS.is.rows, "q", "fiscal", [], 3, [], [EPS, SHARES]);
    expect(t.rows.find((r) => r.metric === "eps_diluted")!.kind).toBe("eps");
    expect(calloutLines(t).map((l) => l.text)).toEqual([
      "EPS (diluted), FY2026 Q3: $15.72, 10 times the two quarters before it, $1.51 and $1.21. The filing says why.",
      "Diluted shares, FY2026 Q3: 455.9M, 1013 times the two quarters before it, 0.4M and 0.5M. The filing says why.",
    ]);
  });
});
