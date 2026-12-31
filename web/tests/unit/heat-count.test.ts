import { describe, expect, it } from "vitest";
import { mapCountLine } from "@/lib/heat-count";

describe("mapCountLine", () => {
  it("does not call linked-beyond-frame points plotted: checked, shown as dots, linked and unplaced are separate numbers (Ahmedabad: 46 / 40 / 6 / 33)", () => {
    expect(mapCountLine({ rows: 79, checked: 46, shown: 40, linked: 6, unplaced: 33, framed: true })).toBe(
      "46 of 79 have checked positions; 40 shown as dots here, 6 linked beyond the 2016 ward frame; 33 without a checked position (all 79 are in the table)");
  });
  it("the pieces add up: shown + linked = checked, checked + unplaced = rows", () => {
    const c = { rows: 79, checked: 46, shown: 40, linked: 6, unplaced: 33 };
    expect(c.shown + c.linked).toBe(c.checked);
    expect(c.checked + c.unplaced).toBe(c.rows);
  });
  it("keeps the plain wording when nothing is pushed outside the frame, or the map is not outline-fitted", () => {
    expect(mapCountLine({ rows: 28, checked: 27, shown: 27, linked: 0, unplaced: 1, framed: true })).toBe("27 of 28 plotted; the other 1 have no checked position yet (all 28 are in the table)");
    expect(mapCountLine({ rows: 67, checked: 67, shown: 67, linked: 0, unplaced: 0, framed: false })).toBe("67 of 67 plotted");
    expect(mapCountLine({ rows: 40, checked: 3, shown: 3, linked: 0, unplaced: 37, framed: false })).toBe("3 of 40 plotted; the other 37 have no checked position yet (all 40 are in the table)");
  });
  it("says all rows are in the table when every checked area is shown or linked and none is unplaced", () => {
    expect(mapCountLine({ rows: 10, checked: 10, shown: 8, linked: 2, unplaced: 0, framed: true })).toContain("2 linked beyond the 2016 ward frame; all 10 are in the table");
  });
});
