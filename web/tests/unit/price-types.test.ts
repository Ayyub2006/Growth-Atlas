import { describe, expect, it } from "vitest";
import { othersText, typedPrices } from "@/lib/price-types";
import type { PriceNumber } from "@/lib/api";

const px = (over: Partial<PriceNumber> = {}): PriceNumber => ({ value: null, low: null, high: null, tier: "coming_soon", unit: "inr_per_sqft", measure: "asking_inr_sqft", as_of: null, date_basis: null, ptype: null, area_basis: null, status_reasons: [], ...over });
const range = (low: number, high: number, over: Partial<PriceNumber> = {}) => px({ tier: "range", low, high, ...over });

describe("typed prices", () => {
  it("leads with the flat range when there is one and lists the other types beside it", () => {
    const t = typedPrices(range(4200, 5800), { flat: range(4200, 5800), house: range(5600, 19900, { indicative: true }), plot: px() });
    expect(t.primary?.type).toBe("flat");
    expect(t.others.map((o) => o.type)).toEqual(["house"]);
    expect(othersText(t.others)).toBe("House ₹5,600–₹19,900/sqft (indicative)");
  });
  it("a locality with only a plot range leads with the plot, named, instead of showing Tracking", () => {
    const t = typedPrices(px(), { flat: px(), house: px(), plot: range(300, 500) });
    expect(t.primary).toMatchObject({ type: "plot" });
    expect(t.others).toEqual([]);
  });
  it("with no range of any type there is nothing to show; an old response without price_by_type still works", () => {
    expect(typedPrices(px(), { flat: px(), house: px(), plot: px() }).primary).toBeNull();
    expect(typedPrices(range(4200, 5800)).primary?.type).toBe("flat");
    expect(typedPrices(px()).primary).toBeNull();
  });
});

import { mergeTypedPrices } from "@/lib/price-types";
import { formatPriceTyped } from "@/lib/price";

describe("city list cards with typed prices", () => {
  const card = (slug: string, price: PriceNumber) => ({ slug, price });
  it("a locality whose only range is a plot range shows that range, named, instead of Tracking", () => {
    const merged = mergeTypedPrices(
      [card("dholka", px({ ptype: "flat" })), card("bopal", range(4200, 5800, { ptype: "flat" })), card("gota", px({ ptype: "flat" }))],
      [card("bopal", range(5600, 19900, { ptype: "house" }))],
      [card("dholka", range(300, 500, { ptype: "plot", indicative: true }))],
    );
    expect(formatPriceTyped(merged[0].price)).toBe("Plot ₹300–₹500/sqft (indicative)");
    expect(formatPriceTyped(merged[1].price)).toBe("₹4,200–₹5,800/sqft"); // flat stays flat and unprefixed
    expect(formatPriceTyped(merged[2].price)).toBe("Tracking this area"); // no range of any type
  });
  it("prefers house over plot when both exist and the flat card is Tracking", () => {
    const m = mergeTypedPrices([card("bavla", px({ ptype: "flat" }))], [card("bavla", range(2200, 5800, { ptype: "house" }))], [card("bavla", range(500, 800, { ptype: "plot" }))]);
    expect(formatPriceTyped(m[0].price)).toBe("House ₹2,200–₹5,800/sqft");
  });
});
