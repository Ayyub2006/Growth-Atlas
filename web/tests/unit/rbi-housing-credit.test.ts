import { describe, expect, it } from "vitest";
import d from "@/lib/data/rbi-housing-credit.json";
import { lakhCrore } from "@/lib/format";

describe("card 10: national housing credit (RBI Bulletin table 15)", () => {
  it("RBI's reported y-o-y matches its own two figures (to its rounding)", () => {
    expect(Math.round((d.outstanding / d.prev - 1) * 1000) / 10).toBe(d.yoyReported);
  });
  it("shows crore figures as lakh crore with two decimals", () => {
    expect(lakhCrore(3428453)).toBe("34.28");
    expect(lakhCrore(3081152)).toBe("30.81");
  });
});
