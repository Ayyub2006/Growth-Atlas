import { describe, expect, it } from "vitest";
import { latestPeriod, periodKey } from "@/lib/period-key";

describe("periodKey / latestPeriod (Third Eye: lexicographic sort picked the wrong NHB quarter)", () => {
  it("orders month-year labels by time, not alphabetically", () => {
    expect(["Mar-2025", "Sep-2024"].sort().pop()).toBe("Sep-2024"); // the bug: alphabetical
    expect(latestPeriod(["Mar-2025", "Sep-2024"])).toBe("Mar-2025");
    expect(latestPeriod(["Dec-2024", "Jun-2025", "Sep-2024"])).toBe("Jun-2025");
  });
  it("understands ISO dates and ignores unknown labels", () => {
    expect(periodKey("2025-03-31")).toBe(202503);
    expect(periodKey("Q1.2026-27")).toBeNull();
    expect(latestPeriod(["nonsense", "Mar-2025"])).toBe("Mar-2025");
  });
});
