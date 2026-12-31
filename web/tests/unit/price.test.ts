import { describe, expect, it } from "vitest";
import { formatPrice, formatPriceCue, hasPrice } from "@/lib/price";

const p = (tier: "figure" | "range" | "coming_soon" | "updating", over: { value?: number | null; low?: number | null; high?: number | null } = {}) => ({ tier, value: null, low: null, high: null, ...over });

describe("formatPrice", () => {
  it("never renders one number: a stale figure tier is shown as a +-5% range", () => expect(formatPrice(p("figure", { value: 5600 }))).toBe("₹5,300–₹5,900/sqft"));
  it("renders a range as two numbers with an en dash", () => expect(formatPrice(p("range", { low: 5200, high: 6100 }))).toBe("₹5,200–₹6,100/sqft"));
  it("renders a withheld price as the tracking copy", () => {
    expect(formatPrice(p("coming_soon"))).toBe("Tracking this area");
    expect(formatPrice(p("updating"))).toBe("Tracking this area");
  });
  it("renders null or undefined as the tracking copy", () => {
    expect(formatPrice(null)).toBe("Tracking this area");
    expect(formatPrice(undefined)).toBe("Tracking this area");
  });
  it("never renders ₹0 for null, zero or missing low/high/value", () => {
    for (const x of [p("range"), p("range", { low: 0, high: 0 }), p("range", { low: 5000 }), p("range", { high: 6000 }), p("figure"), p("figure", { value: 0 }), p("range", { low: Number.NaN, high: 1 })]) {
      const out = formatPrice(x);
      expect(out, JSON.stringify(x)).toBe("Tracking this area");
      expect(out).not.toMatch(/₹0/);
    }
  });
  it("a range tier never prints a single figure, and a figure tier needs its value", () => {
    expect(formatPrice(p("figure", { low: 1, high: 2 }))).toBe("Tracking this area");
    expect(formatPrice(p("range", { value: 5000 }))).toBe("Tracking this area");
  });
  it("the indicative cue is added only to a shown range", () => {
    expect(formatPriceCue({ ...p("range", { low: 4200, high: 5800 }), indicative: true })).toBe("₹4,200–₹5,800/sqft (indicative)");
    expect(formatPriceCue({ ...p("range", { low: 4200, high: 5800 }), indicative: false })).toBe("₹4,200–₹5,800/sqft");
    expect(formatPriceCue({ ...p("coming_soon"), indicative: true })).toBe("Tracking this area");
    expect(formatPriceCue({ ...p("range", { low: 3300, high: 82200 }), indicative: true, status_reasons: ["prices_vary_widely", "limited_data"] })).toBe("₹3,300–₹82,200/sqft (wide range)"); // one cue, the more useful one
  });
  it("hasPrice follows formatPrice", () => { expect(hasPrice(p("range", { low: 1, high: 2 }))).toBe(true); expect(hasPrice(p("coming_soon"))).toBe(false); });
});
