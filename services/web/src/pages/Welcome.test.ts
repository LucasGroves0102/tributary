import { describe, expect, it } from "vitest";

import type { DataStatus } from "../types";
import { proofFigures } from "./Welcome";

describe("the front door's figures", () => {
  const status = {
    coverage: { companies_with_financials: 6039, documents: 271793 },
    ingest: { p50_seconds: 45, p95_seconds: 20959, in_hours: 12189, in_hours_p50_seconds: 44, in_hours_p95_seconds: 96 },
    recorded: { citations: { figures: 128, figures_traced: 128 }, adversarial: { attacks: 59, leaks: 0 } },
  } as unknown as DataStatus;

  it("come from the public status route, and a missing one is left out", () => {
    expect(proofFigures(status).map((f) => f.value)).toEqual(["6,039", "271,793", "44 s", "128 of 128", "0 of 59"]);
    // the count is every stored primary document, foreign filers' included (finding 28)
    expect(proofFigures(status)[1]!.what).toBe("10-K, 10-Q, 8-K, 20-F, 40-F and 6-K documents stored");
    // 186: the p95 within EDGAR's listing hours, said as such; never the week's (EDGAR's overnight hold)
    expect(proofFigures(status)[2]!.what).toContain("95% within 1.6 min on weekdays 6 am-5:30 pm ET");
    expect(proofFigures(status)[2]!.what).not.toContain("5.8 h");
    // an older API without the in-hours figures: the typical time only
    const older = { ...status, ingest: { p50_seconds: 45, p95_seconds: 20959 } } as unknown as DataStatus;
    expect(proofFigures(older)[2]).toEqual({ value: "45 s", what: "typically from EDGAR to here" });
    const none = {
      ...status,
      coverage: { companies_with_financials: null, documents: null },
      ingest: { p50_seconds: null, p95_seconds: null },
    } as unknown as DataStatus;
    expect(proofFigures(none).map((f) => f.value)).toEqual(["128 of 128", "0 of 59"]);
  });

  it("say one company count, the catalog's, and what the attack suite is (Riley, test 10, findings 36, 69)", () => {
    const open = { ...status, coverage: { ...status.coverage, catalog_companies: 6630 } } as unknown as DataStatus;
    expect(proofFigures(open)[0]).toEqual({ value: "6,630", what: "companies to read: XBRL financials or a filing's text" });
    expect(proofFigures(open).at(-1)!.what).toBe("prompt attacks on the assistant leaked data, in recorded tests");
  });
});
