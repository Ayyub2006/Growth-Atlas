import { describe, expect, it } from "vitest";
import type { DatasetMeta, GujaratCoverage, GujaratRow } from "@/lib/api";
import { pageAll } from "@/lib/api";
import { cityHref, cityLines, gujJsonLd, gujView, knownCitySlugs, listNames, partialPreviewText, portalCityItems, sourceCompare } from "@/lib/gujarat-dataset";

const cov = (o: Partial<GujaratCoverage>): GujaratCoverage => ({ source_platform: "MagicBricks", city: "Ahmedabad", transaction_type: "Sale", segment: "residential", rows_total: 100, duplicates_removed: 40, listings: 60, rows_used: 50, rows_out_of_bounds: 4, rows_invalid: 6, ...o });
const row = (o: Partial<GujaratRow>): GujaratRow => ({ source_platform: "MagicBricks", city: "Ahmedabad", transaction_type: "Sale", segment: "residential", property_type: "flat", as_of: "2026-11-26", n: 30, price_p10: 4_000_000, price_median: 9_000_000, price_p90: 30_000_000, ...o });
const meta: DatasetMeta = { id: "gujarat_listing_summary", title: "t", grain: null, geo_keys: ["state", "city"], fields: [{ name: "city", type: "text" }], source: "s", as_of: "2026-11-26", caveats: "c", total: 5 };

describe("gujarat dataset model", () => {
  const rows = [row({}), row({ city: "Surat", n: 12 }), row({ as_of: "2026-11-25", n: 99 }), row({ property_type: "all", n: 500 }), row({ transaction_type: "Rent", n: 7 }), row({ segment: "commercial", n: 400 })];
  const v = gujView([cov({}), cov({ segment: "commercial", rows_total: 10, duplicates_removed: 0, listings: 10, rows_used: 8, rows_out_of_bounds: 1, rows_invalid: 1 })], rows);
  it("keeps residential and commercial coverage in separate groups and the totals a partition", () => {
    expect(v.groups.map((g) => g.segment).sort()).toEqual(["commercial", "residential"]);
    expect(v.repeats + v.listings).toBe(v.rows);
    expect(v.used + v.oob + v.invalid).toBe(v.listings);
  });
  it("names every delivered source, including one with no usable price, apart from the sources that have summaries", () => {
    const vv = gujView([cov({}), cov({ source_platform: "Houssed", rows_total: 50, duplicates_removed: 0, listings: 50, rows_used: 0, rows_out_of_bounds: 0, rows_invalid: 50 })], rows);
    expect(vv.delivered).toEqual(["Source A", "Source C"]);
    expect(vv.sources).toEqual(["Source A"]);
    const ld = gujJsonLd(meta, vv, "https://growthatlas.in") as Record<string, { name?: string; contentUrl?: string }[] & Record<string, unknown>>;
    expect(ld.description).toContain("Source C sent no usable price");
  });
  it("city lines: one source, one transaction, residential flats, newest date only, biggest first", () => {
    const t = cityLines(rows, "MagicBricks", "Sale");
    expect(t.asOf).toBe("2026-11-26"); // the 25 Nov rows are not mixed in
    expect(t.lines.map((l) => `${l.city}:${l.n}`)).toEqual(["Ahmedabad:30", "Surat:12"]); // no 'all', no commercial, no rent
    expect(cityLines(rows, "SquareYards", "Sale").lines).toEqual([]);
  });
  it("JSON-LD: capture dates as temporalCoverage, no licence, no dateModified, the JSON distribution", () => {
    const ld = gujJsonLd(meta, v, "https://growthatlas.in") as Record<string, { name?: string; contentUrl?: string }[] & Record<string, unknown>>;
    expect(ld.temporalCoverage).toBe("2026-11-25/2026-11-26");
    expect(ld).not.toHaveProperty("license");
    expect(ld).not.toHaveProperty("dateModified");
    expect(ld.distribution[0].contentUrl).toBe("https://growthatlas.in/api/v1/datasets/gujarat_listing_summary");
    expect(String(ld.description)).toContain("repeats of an advert are counted once per source");
    expect(String(ld.description)).toContain("not unique properties");
  });
});

describe("pageAll", () => {
  const data = Array.from({ length: 2500 }, (_, i) => i);
  const page = (offset: number) => Promise.resolve({ rows: data.slice(offset, offset + 1000), total: data.length });
  it("collects every row across pages in order", async () => {
    const r = await pageAll(page);
    expect(r?.rows.length).toBe(2500);
    expect(r?.rows[1999]).toBe(1999);
    expect(r?.complete).toBe(true);
  });
  it("reports an incomplete result (never a silent undercount) when the page bound stops it", async () => {
    const r = await pageAll(page, 2);
    expect(r?.rows.length).toBe(2000);
    expect(r?.complete).toBe(false);
    expect(await pageAll(() => Promise.resolve(null))).toBeNull();
  });
});

describe("cityHref", () => {
  const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  it("links only to city pages known to exist", () => {
    const known = new Set(["ahmedabad", "gandhinagar"]);
    expect(cityHref("Ahmedabad", known, slug)).toBe("/gujarat/ahmedabad");
    expect(cityHref("Dholera", known, slug)).toBeNull(); // no page: plain text, never a 404 link
  });
});

describe("knownCitySlugs", () => {
  const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const known = knownCitySlugs(["Ahmedabad", "GIFT City"], [{ city: "Bharuch", usable: 413 }, { city: "Jamnagar", usable: 266 }, { city: "Empty Town", usable: 0 }], slug);
  it("includes index cities and cities with usable listings, like the city route", () => {
    for (const c of ["Ahmedabad", "GIFT City", "Bharuch", "Jamnagar"]) expect(cityHref(c, known, slug)).toBe(`/gujarat/${slug(c)}`);
  });
  it("leaves a city with no usable listings as plain text", () => expect(cityHref("Empty Town", known, slug)).toBeNull());
});

describe("listNames", () => {
  it("joins names the way a sentence does", () => {
    expect(listNames(["IndiaProperty", "MagicBricks", "SquareYards"])).toBe("IndiaProperty, MagicBricks and SquareYards");
    expect(listNames(["A", "B"])).toBe("A and B");
    expect(listNames(["A"])).toBe("A");
  });
});

describe("portalCityItems", () => {
  const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const fmt = (n: number) => `Rs${Math.round(n / 1e5)}L`;
  const rows: GujaratRow[] = [
    row({ city: "Ahmedabad", n: 7427, price_median: 10_000_000 }),
    row({ city: "Godhra", n: 6, price_median: 3_000_000 }),
    row({ city: "Surat", n: 1166, price_median: 8_000_000, as_of: "2026-11-25" }), // an older capture: never mixed into the newest slice
    row({ city: "Surat", n: 900, price_median: 9_000_000 }),
    row({ city: "Surat", property_type: "all", n: 5000 }), // not flats
    row({ city: "Vapi", segment: "commercial", n: 400 }), // not residential
  ];
  const { asOf, items } = portalCityItems(rows, "MagicBricks", new Set(["ahmedabad", "surat"]), slug, fmt);
  it("one source, Sale, residential flats, newest single date: every city stays in", () => {
    expect(asOf).toBe("2026-11-26");
    expect(items.map((i) => `${i.name}:${i.n}`)).toEqual(["Ahmedabad:7427", "Surat:900", "Godhra:6"]);
  });
  it("a small-n city is marked 'few listings' but kept, plotted-able and (when its page exists) linked", () => {
    const g = items.find((i) => i.name === "Godhra")!;
    expect(g.few).toBe(true);
    expect(g.valueText).toContain("few listings");
    expect(g.tip).toContain("few: read with care");
    expect(g.href).toBeUndefined(); // no known page: plain text, not a guessed link
    expect(items.find((i) => i.name === "Ahmedabad")!.href).toBe("/gujarat/ahmedabad");
  });
  it("labels source, date and the portal-asking-price measure in the tooltip", () => {
    const a = items[0];
    expect(a.tip).toContain("Source A flats for sale");
    expect(a.tip).toContain("captured 2026-11-26");
    expect(a.tip).toContain("Source asking prices");
  });
});

describe("partialPreviewText", () => {
  it("is silent when the fetch is complete and says how much is shown when it is not", () => {
    expect(partialPreviewText(true, 367, 367)).toBeNull();
    const t = partialPreviewText(false, 2000, 5200)!;
    expect(t).toContain("Partial preview");
    expect(t).toContain("2,000 of 5,200");
    expect(t).toContain("some cities may be missing");
  });
});

describe("sourceCompare", () => {
  const r = (source: string, n: number, med: number, as_of = "2026-11-26", extra: Partial<GujaratRow> = {}): GujaratRow => row({ city: "Ahmedabad", source_platform: source, n, price_median: med, as_of, ...extra });
  it("one row per source for the newest date with two or more sources, biggest sample first, never sorted by price", () => {
    const c = sourceCompare([r("IndiaProperty", 30, 4_150_000), r("MagicBricks", 7427, 10_000_000), r("SquareYards", 49, 7_488_000), r("MagicBricks", 1122, 10_500_000, "2026-11-25")])!;
    expect(c.asOf).toBe("2026-11-26");
    expect(c.rows.map((x) => `${x.source}:${x.n}`)).toEqual(["Source A:7427", "Source B:49", "Source D:30"]);
    expect(c.span).toEqual({ lo: 4_150_000, hi: 10_000_000, sources: 3 }); // the span of the shown medians; the 25 Nov MagicBricks row is not in it
    expect(c.rows.find((x) => x.source === "Source D")!.few).toBe(false); // 30 is not 'few'
  });
  it("marks a small sample with a cue but keeps it", () => {
    const c = sourceCompare([r("MagicBricks", 1234, 5_000_000), r("IndiaProperty", 28, 3_700_500)])!;
    expect(c.rows.find((x) => x.source === "Source D")!.few).toBe(true);
    expect(c.rows).toHaveLength(2);
  });
  it("is null when no date has two sources, and ignores other segments, types and transactions", () => {
    expect(sourceCompare([r("MagicBricks", 100, 5_000_000)])).toBeNull();
    expect(sourceCompare([r("MagicBricks", 100, 5_000_000), r("SquareYards", 50, 4_000_000, "2026-11-26", { transaction_type: "Rent" })])).toBeNull();
    expect(sourceCompare([r("MagicBricks", 100, 5_000_000), r("SquareYards", 50, 4_000_000, "2026-11-25")])).toBeNull(); // two sources but on different days
    expect(sourceCompare([r("MagicBricks", 100, 5_000_000), r("SquareYards", 50, 4_000_000, "2026-11-26", { property_type: "house" })])).toBeNull();
  });
});
