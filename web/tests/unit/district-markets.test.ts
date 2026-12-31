import { describe, expect, it } from "vitest";
import { districtMarket, districtMarketByName } from "@/lib/district-markets";

describe("district markets are derived from the city, not listed per city", () => {
  it("keeps a configured city's tuned frame", () => {
    expect(districtMarket("surat")?.frame).toEqual([72.6, 21.03, 73.0, 21.34]);
  });
  it("gives a city that is in no list the same market from its name", () => {
    const m = districtMarket("junagadh");
    expect(m).toMatchObject({ city: "Junagadh", district: "Junagadh", corporation: "Junagadh city", frame: null });
    expect(districtMarketByName("Porbandar")?.district).toBe("Porbandar");
  });
  it("leaves Ahmedabad and GIFT City on their own compositions", () => {
    expect(districtMarket("ahmedabad")).toBeNull();
    expect(districtMarket("gift-city")).toBeNull();
  });
});
