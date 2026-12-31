import { describe, expect, it } from "vitest";
import { districtNote } from "@/lib/area-district";

describe("districtNote", () => {
  it("names the real district for Ahmedabad-market areas outside Ahmedabad district", () => {
    for (const a of ["Adalaj", "Bhat", "Gandhinagar", "Kalol", "Sargasan", "Zundal"]) expect(districtNote("Ahmedabad", a)?.district, a).toBe("Gandhinagar");
  });
  it("cites a source URL for every entry, and Zundal's source says it is a point check with Jundal as context (not proof)", () => {
    for (const a of ["Adalaj", "Bhat", "Gandhinagar", "Kalol", "Sargasan", "Zundal"]) expect(districtNote("Ahmedabad", a)?.sourceUrl, a).toMatch(/^https:\/\//);
    expect(districtNote("Ahmedabad", "Zundal")?.source).toMatch(/point check.*Jundal/);
    expect(districtNote("Ahmedabad", "Sargasan")?.source).toMatch(/Sargasan/);
    expect(districtNote("Ahmedabad", "Zundal")?.sourceUrl).toBe("https://nwdp.nwic.gov.in/dataset/district-boundary"); // the link matches the claimed source, not the BharatNet PDF
    expect(districtNote("Ahmedabad", "Sargasan")?.sourceUrl).toMatch(/bharatnet/);
  });
  it("is null for areas inside the city's district and for other cities", () => {
    expect(districtNote("Ahmedabad", "Paldi")).toBeNull();
    expect(districtNote("Ahmedabad", "Sanand")).toBeNull(); // Sanand is in Ahmedabad district
    expect(districtNote("Surat", "Adalaj")).toBeNull();
  });
});
