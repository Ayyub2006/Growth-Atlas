import { describe, expect, it } from "vitest";
import { tidyLocality, detailPortal, furnishingRent, localityPriceVsSupply, mixShares, psfByBhk, psfByType, sizeByBhk, topLocalities, localitySpread } from "@/lib/city-detail";
import type { DetailFacet, DetailLocality, DetailSize } from "@/lib/api";

const S = (o: Partial<DetailSize>): DetailSize => ({ source_platform: "B", transaction_type: "Sale", property_type: "Residential", sub_type: "Apartment", bedrooms: "2", as_of: "2026-11-28", n: 100, area_p10: 600, area_median: 1000, area_p90: 1800, psf_p10: 5000, psf_median: 12000, psf_p90: 30000, ...o });
const Lc = (o: Partial<DetailLocality>): DetailLocality => ({ source_platform: "B", transaction_type: "Sale", locality_key: "x", locality: "X", as_of: "2026-11-28", n: 30, psf_p10: 1, psf_median: 10000, psf_p90: 2, price_median: 1, area_median: 1, lat: null, lon: null, geo_n: 0, total_localities: 100, ...o });
const F = (o: Partial<DetailFacet>): DetailFacet => ({ source_platform: "B", transaction_type: "Sale", scope: "all", facet: "seller", value: "Owner", as_of: "2026-11-28", n: 10, price_median: 1, psf_median: null, ...o });

describe("city detail blocks", () => {
  it("the source with the most sized listings is the detail source", () => {
    expect(detailPortal([S({ source_platform: "A", n: 50 }), S({ source_platform: "B", n: 500 })])).toBe("B");
    expect(detailPortal([])).toBeNull();
  });
  it("price per sq ft by type: sale, residential, all sizes, 20+ listings, dearest first, the labelled mix excluded", () => {
    const r = psfByType([S({ sub_type: "Apartment", bedrooms: "all", psf_median: 20000 }), S({ sub_type: "Builder Floor", bedrooms: "all", psf_median: 25000 }), S({ sub_type: "all", bedrooms: "all", psf_median: 1 }), S({ sub_type: "Villa", bedrooms: "all", n: 5 }), S({ sub_type: "Apartment", bedrooms: "all", transaction_type: "Rent" })], "B");
    expect(r.map((x) => x.label)).toEqual(["Builder Floor", "Apartment"]);
  });
  it("price per sq ft by bedrooms (apartments) and typical size by bedrooms", () => {
    const rows = [S({ bedrooms: "1", psf_median: 15000, area_median: 500 }), S({ bedrooms: "2" }), S({ bedrooms: "3", n: 10 }), S({ bedrooms: "all" })];
    expect(psfByBhk(rows, "B").map((x) => x.label)).toEqual(["1 BHK", "2 BHK"]);
    expect(sizeByBhk(rows, "B").map((x) => [x.label, x.median])).toEqual([["1 BHK", 500], ["2 BHK", 1000]]);
  });
  it("top localities by listings, and the spread between the dearest and cheapest well-listed localities", () => {
    const l = [Lc({ locality: "A", n: 90, psf_median: 40000 }), Lc({ locality: "B", n: 60, psf_median: 5000 }), Lc({ locality: "C", n: 14, psf_median: 90000 }), Lc({ locality: "D", n: 100, source_platform: "A" })];
    expect(topLocalities(l, "B", "n", 5).map((x) => x.locality)).toEqual(["A", "B", "C"]);
    expect(topLocalities(l, "B", "psf", 5).map((x) => x.locality)).toEqual(["A", "B"]); // C has 14 < 15 listings
    expect(localitySpread(l, "B")).toMatchObject({ hi: { locality: "A" }, lo: { locality: "B" } });
    expect(localitySpread([Lc({})], "B")).toBeNull();
  });
  it("price against supply keeps localities with 15+ listings only", () => {
    expect(localityPriceVsSupply([Lc({ n: 14 }), Lc({ n: 15, locality: "K" })], "B").map((d) => d.label)).toEqual(["K"]);
  });
  it("mix shares per facet: owner and broker, 10+ in total, with the share of each", () => {
    const m = mixShares([F({ value: "Owner", n: 20 }), F({ value: "Broker", n: 80 }), F({ facet: "nature", value: "Resale", n: 3 })], "B", "Sale", "seller");
    expect(m).toEqual([{ label: "Broker", n: 80, share: 0.8 }, { label: "Owner", n: 20, share: 0.2 }]);
    expect(mixShares([F({ n: 5 }), F({ value: "Broker", n: 4 })], "B", "Sale", "seller")).toEqual([]); // 9 listings: too few
  });
  it("furnishing on rent: 2 BHK apartment median rent by furnishing with the premium over unfurnished", () => {
    const f = furnishingRent([
      F({ transaction_type: "Rent", scope: "2bhk_apartment", facet: "furnishing", value: "Unfurnished", n: 40, price_median: 30000 }),
      F({ transaction_type: "Rent", scope: "2bhk_apartment", facet: "furnishing", value: "Furnished", n: 30, price_median: 39000 }),
      F({ transaction_type: "Rent", scope: "2bhk_apartment", facet: "furnishing", value: "Semi-Furnished", n: 5, price_median: 1 }),
    ], "B");
    expect(f.map((x) => x.label)).toEqual(["Unfurnished", "Furnished"]); // 5 listings: left out
    expect(f[1].premium).toBeCloseTo(0.3, 6);
    expect(f[0].premium).toBeNull();
  });
  it("roman-numeral suffixes of a locality are capitals", () => {
    expect(tidyLocality("Greater Kailash ii")).toBe("Greater Kailash II");
    expect(tidyLocality("Greater Kailash I")).toBe("Greater Kailash I");
    expect(tidyLocality("Ip Extension")).toBe("Ip Extension");
    expect(tidyLocality("Sector 4")).toBe("Sector 4");
  });
});
