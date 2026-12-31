import { describe, expect, it } from "vitest";
import { priceTile } from "@/lib/boards/tiles";
import type { MarketCard } from "@/lib/api";

const card = (low: number, high: number, tl: number | null, th: number | null, n = 120) =>
  ({ low, high, typical_low: tl, typical_high: th, n_listings: n } as unknown as MarketCard);

describe("price tile", () => {
  it("states the typical range as the headline and labels both ends of the full range", () => {
    const t = priceTile(card(2_200_000, 21_000_000, 4_500_000, 12_000_000), "total")!;
    expect(t.typical).toBe("₹45 L – ₹1.2 Cr");
    expect([t.low, t.high]).toEqual(["₹22 L", "₹2.1 Cr"]);
    expect(t.n).toBe(120);
  });
  it("places the typical band inside its own full range (0-100%)", () => {
    const t = priceTile(card(1_000_000, 11_000_000, 3_000_000, 7_000_000), "total")!;
    expect([t.typLeft, t.typWidth]).toEqual([20, 40]);
  });
  it("uses the full range as the headline when there is no typical band, and says so", () => {
    const t = priceTile(card(9_000, 80_000, null, null, 12), "month")!;
    expect(t.typical).toBe("₹9,000 – ₹80,000");
    expect(t.hasTypical).toBe(false);
  });
  it("returns null without a range (unknown is not zero)", () => expect(priceTile(null, "total")).toBeNull());
});

describe("tile headline label", () => {
  it("says typical only when a typical band exists, observed range otherwise", async () => {
    const { tileTitle } = await import("@/lib/boards/tiles");
    const typ = priceTile(card(1, 10, 3, 7), "total"), sparse = priceTile(card(9_000, 80_000, null, null, 12), "month");
    expect(tileTitle("buy", typ)).toBe("Buy · typical asking price");
    expect(tileTitle("rent", sparse)).toBe("Rent · observed asking range per month");
    expect(tileTitle("buy", priceTile(card(1, 10, null, null), "total"))).toBe("Buy · observed asking range");
  });
});

describe("per-measure evidence note", () => {
  it("labels each measure with its own count: a 2-listing buy band is limited even beside a 20-listing rent band", async () => {
    const { measureNote } = await import("@/lib/boards/tiles");
    expect(measureNote(priceTile(card(4e6, 5e6, null, null, 2), "total"), true)).toBe("Limited evidence · 2 listings · observed range");
    expect(measureNote(priceTile(card(1e4, 4e4, 1.5e4, 3e4, 20), "month"), false)).toBe("20 listings · middle 80%");
    expect(measureNote(priceTile(card(1e4, 4e4, null, null, 12), "month"), false)).toBe("12 listings · observed range");
    expect(measureNote(priceTile(card(1e4, 4e4, null, null, 12), "month"), false, "2026-11-25")).toBe("12 listings · observed range · collected through 25 Nov 2026");
  });
});

describe("tile date", () => {
  it("carries each card's own collection date into the tile and its note", async () => {
    const { measureNote } = await import("@/lib/boards/tiles");
    const buy = priceTile({ ...card(4e6, 9e6, 5e6, 8e6, 40), price_as_of: "2026-11-25" } as unknown as MarketCard, "total")!;
    const rent = priceTile({ ...card(1e4, 4e4, 1.5e4, 3e4, 40), price_as_of: "2026-11-26" } as unknown as MarketCard, "month")!;
    expect([buy.asOf, rent.asOf]).toEqual(["2026-11-25", "2026-11-26"]);
    expect(measureNote(buy)).toBe("40 listings · middle 80% · collected through 25 Nov 2026");
  });
});
