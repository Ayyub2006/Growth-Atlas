import { describe, expect, it } from "vitest";
import { count, dmy, fmtPeriod, inr, money, pct, shortPeriod, slugify, yoyLabel } from "@/lib/format";

describe("format", () => {
  it("groups digits the Indian way", () => { expect(inr(1234567)).toBe("12,34,567"); expect(inr(999)).toBe("999"); });
  it("never shows an unknown count as 0", () => { expect(count(null)).toBe("not known"); expect(count(0)).toBe("0"); });
  it("keeps the provisional marker as a short tick plus asterisk", () => {
    expect(shortPeriod("Q1.2026-27", true)).toBe("Q1 ’27*");
    expect(shortPeriod("Q4.2025-26", false)).toBe("Q4 ’26");
    expect(fmtPeriod("Q1.2026-27", true)).toBe("Q1 FY2026–27 (provisional)");
  });
  it("reads ISO dates without a timezone shift", () => { expect(dmy("2026-11-24")).toBe("24 Nov 2026"); expect(dmy(null)).toBe("date not stated"); });
  it("formats money and percent", () => { expect(money(3500000)).toBe("₹35 L"); expect(money(25000000)).toBe("₹2.5 Cr"); expect(pct(2.27)).toBe("+2.3%"); expect(pct(-1)).toBe("-1.0%"); });
  it("labels how a year-on-year figure came about", () => {
    expect(yoyLabel({ yoy_basis: "published" })).toBe("published by the source");
    expect(yoyLabel({ yoy_basis: "derived_from_index" })).toBe("derived from index values");
    expect(yoyLabel({ scope: "city" })).toBe("derived from index values");
    expect(yoyLabel({ scope: "india" })).toBeNull();
  });
  it("slugifies names", () => expect(slugify("South Bopal")).toBe("south-bopal"));
});
