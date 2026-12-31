import { describe, expect, it } from "vitest";
import { districtOfCity, districtSlug } from "@/lib/city-district";

describe("city to GujRERA district", () => {
  it("uses the city's own name when it is a district of the same name", () => {
    expect(districtOfCity("surat", "Surat")).toBe("Surat");
    expect(districtOfCity("ahmedabad", "Ahmedabad")).toBe("Ahmedabad");
  });
  it("maps the cities that sit inside a differently named district", () => {
    expect(districtOfCity("vapi", "Vapi")).toBe("Valsad");
    expect(districtOfCity("bhuj", "Bhuj")).toBe("Kutch");
    expect(districtOfCity("gandhidham", "Gandhidham")).toBe("Kutch");
    expect(districtOfCity("kalol", "Kalol")).toBe("Gandhinagar");
    expect(districtOfCity("godhra", "Godhra")).toBe("Panchmahal");
    expect(districtOfCity("nadiad", "Nadiad")).toBe("Kheda");
    expect(districtOfCity("palanpur", "Palanpur")).toBe("Banaskantha");
    expect(districtOfCity("dholera", "Dholera")).toBe("Ahmedabad");
  });
  it("slugifies a district name the way the API does", () => {
    expect(districtSlug("Kutch")).toBe("kutch");
    expect(districtSlug("Chhota Udaipur")).toBe("chhota-udaipur");
  });
});
