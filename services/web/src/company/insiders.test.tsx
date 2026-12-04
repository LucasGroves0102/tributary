import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";

import type { InsiderFiling, InsiderFilings } from "../types";
import NVDA from "./fixtures/nvda-insiders.json";
import { InsiderTable } from "./Insiders";
import { filingLine, lineValueText, nameCase, personName, signedShares, transactions } from "./insiders";

// the branch's /v1/companies/{NVIDIA}/insiders over five real NVIDIA filings (F7b scratchpad
// make_insider_fixture.py): regenerate, don't hand-edit
const DATA = NVDA as InsiderFilings;
const byAcc = (acc: string) => DATA.filings.find((f) => f.accession_no === acc)!;

it("#117: a filing's line in the index names the insider, their role and the trade", () => {
  expect(filingLine(byAcc("0001588670-26-000014"))).toBe(
    "Kress Colette, EVP & Chief Financial Officer · sold 34,918 shares ($7.65M) · shares withheld for tax or exercise price: 40,747 shares disposed of");
  expect(filingLine(byAcc("0001199039-26-000014"))).toBe("Mark A Stevens, Director · sold 1,022,239 shares ($235.6M)");
  expect(filingLine(byAcc("0001197647-26-000013"))).toBe("Tench Coxe, Director · gift: 500,000 shares disposed of");
  expect(filingLine(byAcc("0002152188-26-000003"))).toBe("Parker Nicholas P., EVP, Worldwide Field Ops · no securities listed");
});

it("a derivative trade is worded apart, never added to the shares (Aura Minerals, Calumet)", () => {
  // lines as stored on hermes (0002117905-26-000056, 0001823742-26-000007); summaries as the API
  // gives them: before, "sold 494,767 shares" with the swaps and receipts, "bought 255 shares"
  const base = byAcc("0001588670-26-000014");
  const ln = (n: number, derivative: boolean, title: string, code: string, label: string, shares: string) => ({
    ...base.lines[0]!, line: n, derivative, security_title: title, code, code_label: label, shares,
    acquired_disposed: code === "C" || code === "P" ? "A" as const : "D" as const });
  const swap = "Cash-Settled Total Return Swap", bdr = "Brazilian Depositary Receipts";
  const aura: InsiderFiling = { ...base, summary: {
    sold: { shares: "80000", value: "5394328.0000" }, other_acquired: { shares: "21600", value: "1462285.4700" },
    derivative: { transactions: 9, securities: [swap, bdr] } },
  lines: [ln(1, false, "Common Shares", "C", "Conversion of a derivative", "21600"),
    ln(2, false, "Common Shares", "S", "Open-market sale", "80000"),
    ln(3, true, swap, "P", "Open-market purchase", "372478"), ln(4, true, bdr, "C", "Conversion of a derivative", "2790"),
    ln(5, true, swap, "S", "Open-market sale", "24651"), ln(6, true, bdr, "S", "Open-market sale", "1501")] };
  expect(filingLine(aura)).toBe("Kress Colette, EVP & Chief Financial Officer · sold 80,000 shares ($5.39M)"
    + " · conversion of a derivative: 21,600 shares acquired"
    + " · Cash-Settled Total Return Swap: open-market purchase, open-market sale;"
    + " Brazilian Depositary Receipts: conversion of a derivative, open-market sale");
  const calumet: InsiderFiling = { ...base, summary: { derivative: { transactions: 1, securities: ["Call Option (right to buy)"] } },
    lines: [ln(1, true, "Call Option (right to buy)", "P", "Open-market purchase", "255")] };
  expect(filingLine(calumet)).toBe("Kress Colette, EVP & Chief Financial Officer · Call Option (right to buy): open-market purchase");
});

it("other trades are worded acquired and disposed of apart, never one total (Microsoft)", () => {
  // 0000789019-26-000153 as stored on hermes: 29,724 shares awarded, 18,080.548 withheld for tax;
  // one "other" total read 47,805 shares, neither what was received, given up nor the net
  const base = byAcc("0001588670-26-000014");
  const ln = (n: number, code: string, label: string, ad: "A" | "D", shares: string) => ({
    ...base.lines[0]!, line: n, code, code_label: label, acquired_disposed: ad, shares });
  const msft: InsiderFiling = { ...base, summary: {
    other_acquired: { shares: "29724", value: "0" }, other_disposed: { shares: "18080.548", value: "9284903.81444" } },
  lines: [ln(1, "A", "Grant or award", "A", "29724"), ln(2, "F", "Shares withheld for tax or exercise price", "D", "18080.548")] };
  expect(filingLine(msft)).toBe("Kress Colette, EVP & Chief Financial Officer · grant or award: 29,724 shares acquired"
    + " · shares withheld for tax or exercise price: 18,081 shares disposed of");
  // an older API's one total stays worded as it was
  const old: InsiderFiling = { ...msft, summary: { other: { shares: "47804.548", value: "9284903.81444" } } };
  expect(filingLine(old)).toBe("Kress Colette, EVP & Chief Financial Officer"
    + " · grant or award, shares withheld for tax or exercise price: 47,805 shares");
});

it("227: a price that is the trade's total shows why there is no value", () => {
  // SL Science's 4,545,306 shares "at" 2,272,653 (0001104659-26-112844): $10.3 trillion before
  const line = byAcc("0001588670-26-000014").lines[1]!;
  expect(lineValueText({ ...line, value: null, value_note: "price_looks_like_total" })).toBe("price looks like the total");
  expect(lineValueText({ ...line, value: "250.0", value_note: null })).toBe("$250");
});

it("#117: every trade, newest first, signed by direction; holdings stay in the filing", () => {
  const rows = transactions(DATA.filings);
  expect(rows).toHaveLength(13);
  expect(rows[0]!.line.transaction_date).toBe("2026-11-04");
  expect(rows.every((r) => r.line.kind === "transaction")).toBe(true);
  const award = rows.find((r) => r.line.code === "A")!.line;
  expect(signedShares(award)).toBe("+160,418");
  expect(signedShares(rows.find((r) => r.line.code === "S")!.line)).toMatch(/^-/);
});

it("#117: the insider table, and an older API's 404 says so instead of failing", async () => {
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  await act(async () => root.render(<InsiderTable load={{ state: "ok", data: DATA }} />));
  const first = [...container.querySelectorAll("tbody tr")].find((r) => r.textContent?.includes("Kress Colette"))!;
  const cells = [...first.querySelectorAll("td")].map((td) => td.textContent);
  // the day's first sale in filing order: 4,681 shares at $218.0144
  expect(cells.slice(1, 7)).toEqual(["Sep 17, 2026", "Open-market sale, 10b5-1 plan", "-4,681", "$218.01", "$1.02M", "795,340"]);
  expect(first.querySelector("a")?.getAttribute("href")).toBe("https://www.sec.gov/Archives/edgar/data/1045810/000158867026000014/");
  await act(async () => root.render(<InsiderTable load={{ state: "ok", data: null }} />));
  expect(container.textContent).toContain("aren't available on this server yet");
  act(() => root.unmount());
  container.remove();
});

it("pre-ship: older filings page on the API's cursor (never a day), and an older API offers no button", async () => {
  // the fixture split in two: the first page's three filings, the next page's two
  const firstPage: InsiderFilings = { ...DATA, filings: DATA.filings.slice(0, 3), has_more: true, next_cursor: "2026-09-18_0001588670-26-000014" };
  const nextPage: InsiderFilings = { ...DATA, filings: DATA.filings.slice(3), has_more: false, next_cursor: null };
  const fetched: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    fetched.push(url);
    return Response.json(nextPage);
  }));
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  await act(async () => root.render(<InsiderTable load={{ state: "ok", data: firstPage }} token="t" companyId="0001045810" />));
  expect(container.querySelector(".sub")!.textContent).toContain("3 most recent filings");
  expect(container.textContent).not.toContain("Mark A Stevens");
  const button = [...container.querySelectorAll("button")].find((b) => b.textContent === "Show older filings")!;
  await act(async () => button.click());
  await act(async () => new Promise((r) => setTimeout(r, 0)));
  expect(fetched).toHaveLength(1);
  const asked = new URL(fetched[0]!, "http://x");
  expect(asked.pathname).toBe("/api/query/v1/companies/0001045810/insiders");
  expect(asked.searchParams.get("cursor")).toBe("2026-09-18_0001588670-26-000014");
  expect(asked.searchParams.get("before")).toBeNull();
  expect(container.textContent).toContain("Mark A Stevens");
  // the name as the filing gives it stays in the hover
  expect([...container.querySelectorAll("td.first")].some((td) => td.getAttribute("title") === "As filed: STEVENS MARK A")).toBe(true);
  expect(container.querySelector(".sub")!.textContent).toContain("5 filings");
  expect([...container.querySelectorAll("button")].some((b) => b.textContent === "Show older filings")).toBe(false);
  // an API older than the cursor: has_more without next_cursor, so no button (it can't page)
  const olderApi: InsiderFilings = { ...firstPage, next_cursor: undefined };
  await act(async () => root.render(<InsiderTable load={{ state: "ok", data: olderApi }} token="t" companyId="0001045810" />));
  expect(container.querySelector(".sub")!.textContent).toContain("3 most recent filings");
  expect([...container.querySelectorAll("button")].some((b) => b.textContent === "Show older filings")).toBe(false);
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

it("analyst test 4 (finding 34): a name filed in capitals reads in name case, in the filing's order", () => {
  expect(nameCase("STEVENS MARK A")).toBe("Stevens Mark A");
  expect(nameCase("HUANG JEN HSUN")).toBe("Huang Jen Hsun");
  expect(nameCase("O'BRIEN PATRICK J III")).toBe("O'Brien Patrick J III");
  expect(nameCase("MCDONALD-SMITH ANNE")).toBe("McDonald-Smith Anne");
  expect(nameCase("MACDONALD ANGUS")).toBe("MacDonald Angus");
  expect(nameCase("MACK JOHN")).toBe("Mack John");
  expect(nameCase("MACHADO LUIS")).toBe("Machado Luis");
  expect(nameCase("D'ANGELO MARIA T.")).toBe("D'Angelo Maria T.");
  expect(nameCase("SMITH JOHN JR")).toBe("Smith John Jr.");
  expect(nameCase("SMITH JOHN, JR.")).toBe("Smith John, Jr.");
  expect(nameCase("GATES WILLIAM H II")).toBe("Gates William H II");
  expect(nameCase("DE LA CRUZ ROSA")).toBe("De La Cruz Rosa");
  // shown given name first, as a reader writes it (Riley 111: "Huang Jen Hsun"); the hover keeps the filing's
  expect(personName("HUANG JEN HSUN")).toBe("Jen Hsun Huang");
  expect(personName("SMITH JOHN, JR.")).toBe("John Smith Jr.");
  expect(personName("GATES WILLIAM H II")).toBe("William H Gates II");
  expect(personName("DE LA CRUZ ROSA")).toBe("Rosa De La Cruz");
  expect(personName("Jen-Hsun Huang")).toBe("Jen-Hsun Huang");
  expect(personName("BLACKROCK INC")).toBe(nameCase("BLACKROCK INC"));
  // the filer's own casing stays; a fund or company reads as a company's name does
  expect(nameCase("Parker Nicholas P.")).toBe("Parker Nicholas P.");
  expect(nameCase("Kress Colette")).toBe("Kress Colette");
  expect(nameCase("BERKSHIRE HATHAWAY INC")).toBe("Berkshire Hathaway");
  expect(nameCase("  COXE   TENCH ")).toBe("Coxe Tench");
});
