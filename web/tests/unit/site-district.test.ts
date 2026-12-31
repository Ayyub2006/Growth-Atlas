import { describe, expect, it } from "vitest";
import { cityDistrict } from "@/lib/site";

describe("cityDistrict", () => {
  it("maps GIFT City to Gandhinagar district so its map never shows Ahmedabad", () => {
    expect(cityDistrict("GIFT City")).toBe("Gandhinagar");
    expect(cityDistrict("gift-city")).toBe("Gandhinagar");
  });
  it("leaves every other city on its own name", () => {
    expect(cityDistrict("Ahmedabad")).toBe("Ahmedabad");
  });
});
