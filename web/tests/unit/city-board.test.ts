import { describe, expect, it } from "vitest";
import { mapCaption, tileSlots, WHOLE_CITY_BADGE } from "@/lib/boards/city";

describe("City board area grid", () => {
  it("lays a non-Ahmedabad city out alphabetically, row by row, with no river gap", () => {
    const names = ["Vesu", "Adajan", "Pal", "Athwa", "Citylight", "Dumas", "Katargam", "Piplod", "Rander", "Udhna", "Varachha", "Althan"];
    const slots = tileSlots("surat", names);
    const sorted = [...names].sort((a, b) => a.localeCompare(b));
    expect(sorted.map((n) => slots.get(n))).toEqual([
      "1,1", "1,2", "1,3", "1,4", "1,5", "1,6", "1,7", "1,8", "1,9", "1,10", "1,11", "2,1",
    ]);
  });

  it("keeps Ahmedabad's reviewed schematic positions (Bopal west of the river)", () => {
    expect(tileSlots("ahmedabad", ["Bopal", "Maninagar"]).get("Bopal")).toBe("6,1");
    expect(tileSlots("ahmedabad", ["Bopal", "Maninagar"]).get("Maninagar")).toBe("5,8");
  });

  it("captions only Ahmedabad with the river; other cities say the grid is not a map", () => {
    expect(mapCaption("ahmedabad")).toMatch(/river/);
    expect(mapCaption("surat")).not.toMatch(/river|west|east/);
    expect(mapCaption("surat")).toMatch(/alphabetical, not a map/);
  });

  it("labels the whole-city fallback card as having no area range", () => {
    expect(WHOLE_CITY_BADGE).toBe("No area range yet");
  });
});
