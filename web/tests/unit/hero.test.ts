import { describe, expect, it } from "vitest";
import { CLAIM_MAX, cityClaim, cityIndexClaim, indiaClaim, localityClaim, stateClaim, stateIndexClaim } from "@/lib/hero";

describe("hero claims", () => {
  it("states the measured counts, never a price", () => {
    expect(indiaClaim(15, 18)).toBe("Most measured cities rose over the year; no price level per sqft yet");
    expect(cityClaim("Ahmedabad", 80, 0)).toBe("80 localities tracked, 0 with a price range");
    expect(localityClaim("Bopal", 31, 79, false)).toBe("Bopal has project counts but no asking price yet");
    expect(stateClaim("Gujarat", { name: "Ahmedabad", n: 5432 })).toBe("Ahmedabad leads with 5,432 future-dated projects");
  });
  it("falls back to an honest line when a figure is missing", () => {
        expect(localityClaim("Shela", null, null, false)).toBe("Shela is being tracked: no matched projects yet");
    expect(localityClaim("Shela", null, 4, false)).toBe("Shela: 4 projects, future dates not known");
    expect(stateClaim("Gujarat", null)).toBe("Gujarat: district counts are not published yet");
    expect(indiaClaim(0, 0)).toBe("Housing evidence for India is being loaded");
  });
  it("never exceeds the length limit, even for long names", () => {
    const long = "Sardar Vallabhbhai Patel Nagar Extension Phase Two";
    for (const c of [cityClaim(long, 9, 3), localityClaim(long, 1234, 5678, false), localityClaim(long, 1, 2, true), stateClaim("Gujarat", { name: long, n: 12345678 })]) expect(c.length).toBeLessThanOrEqual(CLAIM_MAX);
  });
  it("never restates chip 1: no claim carries a percentage or the headline count word-for-word", () => {
    for (const c of [indiaClaim(15, 18), cityClaim("Ahmedabad", 80, 0), localityClaim("Bopal", 31, 79, false), stateClaim("Gujarat", { name: "Ahmedabad", n: 5432 })]) expect(c).not.toMatch(/%|\bof \d/);
    expect(indiaClaim(0, 5)).toBe("No measured city rose over the year; no price level per sqft yet");
    expect(indiaClaim(2, 5)).toContain("Fewer than half");
  });

  it("index-only city and state claims fit the claim width and never mention projects or prices", () => {
    for (const c of [cityIndexClaim("Mumbai"), cityIndexClaim("Thiruvananthapuram"), stateIndexClaim("Maharashtra", 12), stateIndexClaim("Tamil Nadu", 1)]) {
      expect(c.length, c).toBeLessThanOrEqual(CLAIM_MAX);
      expect(c).not.toMatch(/GujRERA|project|₹/);
    }
    expect(stateIndexClaim("Delhi", 1)).toMatch(/1 city/);
  });
});
