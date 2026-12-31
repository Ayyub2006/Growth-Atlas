import { describe, expect, it } from "vitest";
import type { DatasetMeta } from "@/lib/api";
import { ageDays, datasetJsonLd, datasetView, freshnessLine } from "@/lib/city-dataset";

const cov = (o: Record<string, unknown>) => ({ source_platform: "MagicBricks", transaction_type: "Sale", as_of: "2026-11-27", state: "Rajasthan", city: "Jaipur", rows_total: 100, rows_used: 90, rows_out_of_bounds: 6, rows_invalid: 4, ...o }) as never;
const meta: DatasetMeta = { id: "city_listing_summary", title: "t", grain: null, geo_keys: ["state", "city"], fields: [{ name: "city", type: "text" }, { name: "price_median", type: "numeric", unit: "INR" }], source: "s", as_of: "2026-11-27", caveats: "c", total: 5 };

describe("city listings dataset page model", () => {
  const v = datasetView([cov({}), cov({ as_of: "2026-11-26", rows_total: 50, rows_used: 49, rows_out_of_bounds: 1, rows_invalid: 0 }), cov({ source_platform: "SquareYards", city: "Lucknow", state: "Uttar Pradesh" })]);
  it("sums the receipt as a partition and lists cities, sources and dates once", () => {
    expect(v.delivered).toBe(250);
    expect(v.used + v.outOfBounds + v.invalid).toBe(v.delivered); // no listing counted twice
    expect(v.cities).toEqual(["Jaipur", "Lucknow"]);
    expect(v.sources).toEqual(["Source A", "Source B"]);
    expect(v.dates).toEqual(["2026-11-26", "2026-11-27"]);
  });
  it("JSON-LD states only substantiated facts: dates, places, the JSON distribution, no licence", () => {
    const ld = datasetJsonLd(meta, v, "https://growthatlas.in") as Record<string, { name?: string; contentUrl?: string }[] & Record<string, unknown>>;
    expect(ld["@type"]).toBe("Dataset");
    expect(String(ld.description).length).toBeGreaterThan(50);
    expect(ld.temporalCoverage).toBe("2026-11-26/2026-11-27");
    expect(ld.spatialCoverage.map((p: { name?: string }) => p.name)).toEqual(["Jaipur", "Lucknow"]);
    expect(ld.distribution[0].contentUrl).toBe("https://growthatlas.in/api/v1/datasets/city_listing_summary");
    expect(ld.creator.name).toBe("Growth Atlas");
    expect(ld).not.toHaveProperty("license"); // never an invented licence
    expect(ld).not.toHaveProperty("dateModified"); // the catalog date is a capture date, never a modification time
    expect(ld.temporalCoverage).toBe("2026-11-26/2026-11-27");
    expect(ld.description).toContain("240 of 250".replace("240", String(v.used)).replace("250", "250"));
  });
});

describe("freshness", () => {
  const now = new Date("2026-11-29T01:00:00Z");
  it("counts whole UTC days and says today / yesterday / N days", () => {
    expect(ageDays("2026-11-29", now)).toBe(0);
    expect(freshnessLine(["2026-11-27"], now).text).toContain("2 days ago");
    expect(freshnessLine(["2026-11-28"], now).text).toContain("1 day ago");
  });
  it("flags a dataset older than 14 days as stale in words, without hiding it", () => {
    const f = freshnessLine(["2026-11-01"], now);
    expect(f.stale).toBe(true);
    expect(f.text).toContain("Older snapshot"); expect(f.text).toContain("still shown");
    expect(freshnessLine(["2026-11-20"], now).stale).toBe(false);
  });
});
