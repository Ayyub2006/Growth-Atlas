import { describe, expect, it } from "vitest";
import { emi, repoSteps } from "@/lib/boards/borrowing";

describe("borrowing costs", () => {
  it("EMI on a 50 lakh, 20-year loan at 8.25% is the standard annuity figure", () => {
    expect(Math.round(emi(5_000_000, 8.25, 20))).toBe(42603);
  });
  it("repo steps keep only the readings where the rate changed, with their dates", () => {
    const s = repoSteps([{ date: "2025-01-03", repo: 6.5 }, { date: "2025-01-10", repo: 6.5 }, { date: "2025-02-21", repo: 6.25 }, { date: "2025-03-07", repo: 6.25 }]);
    expect(s).toEqual([{ date: "2025-01-03", repo: 6.5 }, { date: "2025-02-21", repo: 6.25 }]);
  });
});

describe("reading gaps", () => {
  it("splits the series where weekly readings are more than 14 days apart (never bridged as if observed)", async () => {
    const { segments } = await import("@/lib/boards/borrowing");
    const s = segments([{ date: "2024-12-13", repo: 6.5 }, { date: "2024-12-20", repo: 6.5 }, { date: "2025-02-21", repo: 6.25 }, { date: "2025-02-28", repo: 6.25 }]);
    expect(s.runs.map((r) => r.map((p) => p.date))).toEqual([["2024-12-13", "2024-12-20"], ["2025-02-21", "2025-02-28"]]);
    expect(s.gaps).toEqual([{ from: "2024-12-20", to: "2025-02-21", days: 63 }]);
  });
});

describe("EMI over time (illustrative)", () => {
  it("is the EMI at each weekly reading's repo + spread, so it steps exactly when the repo rate does", async () => {
    const { emiSeries, emi, ILLUSTRATIVE_SPREAD } = await import("@/lib/boards/borrowing");
    const e = emiSeries([{ date: "2025-01-03", repo: 6.5 }, { date: "2025-02-21", repo: 6.25 }]);
    expect(e).toEqual([{ date: "2025-01-03", repo: Math.round(emi(5_000_000, 6.5 + ILLUSTRATIVE_SPREAD, 20)) }, { date: "2025-02-21", repo: Math.round(emi(5_000_000, 6.25 + ILLUSTRATIVE_SPREAD, 20)) }]);
    expect(e[0].repo).toBeGreaterThan(e[1].repo);
  });
});
