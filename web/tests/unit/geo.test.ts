import { describe, expect, it } from "vitest";
import { localitiesAround, localityCoords } from "@/lib/geo";

const CITY = ["Bopal", "Shela", "Ambli", "Zzz Unplaced", "Aaa Unplaced", "Gota"];

describe("localitiesAround: an honest label for the locality-page link list", () => {
  it("is 'nearby' only for coordinate-backed candidates, nearest first, never an unplaced name", () => {
    const r = localitiesAround("Ahmedabad", "Bopal", CITY, 4);
    expect(r.nearby).toBe(true);
    expect(r.names).toEqual(["Ambli", "Shela", "Gota"]); // order follows the checked Bopal point (GeoNames, moved west in 2026-11-29); // placed only; the two unplaced names are not claimed as nearby
    expect(r.names).not.toContain("Bopal");
  });

  it("falls back to 'more localities' (not nearby) when the current locality has no position", () => {
    const r = localitiesAround("Ahmedabad", "Zzz Unplaced", CITY, 4);
    expect(r.nearby).toBe(false);
    expect(r.names).toEqual(["Bopal", "Shela", "Ambli", "Aaa Unplaced"]); // city order, no distance implied
  });

  it("falls back when no other locality has a position", () => {
    const r = localitiesAround("Ahmedabad", "Bopal", ["Bopal", "Zzz Unplaced", "Aaa Unplaced"], 4);
    expect(r).toEqual({ names: ["Zzz Unplaced", "Aaa Unplaced"], nearby: false });
  });
});

describe("locality positions are city-qualified (names are not unique across cities)", () => {
  it("an Ahmedabad name in another city gets NO point and is never called nearby", () => {
    expect(localityCoords("Ahmedabad", "Bopal")).not.toBeNull();
    expect(localityCoords("Pune", "Bopal")).toBeNull();
    expect(localityCoords("Pune", "Gota")).toBeNull();
    expect(localitiesAround("Pune", "Bopal", CITY, 4)).toEqual({ names: ["Shela", "Ambli", "Zzz Unplaced", "Aaa Unplaced"], nearby: false });
  });
});
