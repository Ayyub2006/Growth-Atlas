import { describe, expect, it } from "vitest";
import type { CityGate, IndexNumber, LocalityCard, PriceNumber } from "@/lib/api";
import { breadcrumbLd, datasetLd, ldProblems, ldScript, lastmodOf, localityEntries, localityRobots, newestUpdate, placeLd, placeRobots, sitemapIndexXml, urlsetXml } from "@/lib/seo";
import { cityIndexable, MIN_REGISTER_PROJECTS, stateCityEvidence } from "@/lib/seo";

const gate = (passed: boolean, over: Partial<CityGate> = {}): CityGate => ({ city: "Ahmedabad", localities_known: 80, localities_range_or_better: passed ? 40 : 0, share: passed ? 0.5 : 0, gate_share: 0.4, gate_passed: passed, updating: false, computed_at: "2026-11-25T00:00:00Z", ...over });
const price = (tier: PriceNumber["tier"]): PriceNumber => ({ value: null, low: null, high: null, tier, unit: "inr_per_sqft", measure: "asking_inr_sqft", as_of: null, date_basis: null, ptype: "flat", area_basis: null });
const card = (slug: string, tier: PriceNumber["tier"], changed: string | null, updated: string | null = "2025-01-01"): LocalityCard => ({
  slug, name: slug, city: "Ahmedabad", price: price(tier), evidence: tier === "range" ? "range" : "tracking", updated, changed, url: `/gujarat/ahmedabad/${slug}`,
  supply: { projects: { value: 2, count_kind: "projects", source_field: "x", as_of: null, status: "matched", wording: null }, projects_future_completion: { value: 2, count_kind: "projects", source_field: "x", as_of: null, status: "matched", wording: null } },
});
const point = (period: string, provisional: boolean): IndexNumber => ({ value: 100, unit: "index_points", measure: "rbi_hpi", base: "2022-23", period, as_of: "2026-06-30", provisional, yoy_pct: 2 });

describe("locality robots", () => {
  it("is noindex while the city gate fails, whatever the tier", () => {
    expect(localityRobots(gate(false), "range").index).toBe(false);
    expect(localityRobots(gate(false), "figure").index).toBe(false);
    expect(localityRobots(gate(false), "coming_soon").follow).toBe(true);
  });
  it("is noindex with no gate row at all", () => expect(localityRobots(null, "range").index).toBe(false));
  it("turns indexable once the gate passes and the tier is at least range", () => {
    expect(localityRobots(gate(true), "range").index).toBe(true);
    expect(localityRobots(gate(true), "coming_soon").index).toBe(false);
  });
  it("is noindex while a refresh is updating", () => expect(localityRobots(gate(true, { updating: true }), "range").index).toBe(false));
  it("judges India, state and city pages on their own data", () => {
    expect(placeRobots(true).index).toBe(true);
    expect(placeRobots(false).index).toBe(false);
  });
});

describe("sitemap", () => {
  it("excludes every noindex locality while the gate fails", () => {
    expect(localityEntries([card("bopal", "range", "2026-11-24")], gate(false), "/gujarat", "ahmedabad")).toEqual([]);
    expect(localityEntries([card("dholka", "coming_soon", "2026-11-24")], gate(false), "/gujarat", "ahmedabad", new Set(["dholka"]))).toEqual([]); // the city gate still decides
  });
  it("lists a locality whose only range is a house or plot range (flat card is Tracking) when the city gate passes", () => {
    const e = localityEntries([card("dholka", "coming_soon", "2026-11-24"), card("gota", "coming_soon", "2026-11-24")], gate(true), "/gujarat", "ahmedabad", new Set(["dholka"]));
    expect(e.map((x) => x.path)).toEqual(["/gujarat/ahmedabad/dholka"]);
  });
  it("lists only indexable localities once the gate passes", () => {
    const e = localityEntries([card("bopal", "range", "2026-11-24T10:00:00Z"), card("gota", "coming_soon", "2026-11-24")], gate(true), "/gujarat", "ahmedabad");
    expect(e).toEqual([{ path: "/gujarat/ahmedabad/bopal", lastmod: "2026-11-24" }]);
  });
  it("lastmod is unchanged when publish reports no change (same input, same output, no clock)", () => {
    const cards = [card("bopal", "range", "2026-11-24")];
    const first = JSON.stringify(localityEntries(cards, gate(true), "/gujarat", "ahmedabad"));
    const second = JSON.stringify(localityEntries(cards, gate(true), "/gujarat", "ahmedabad"));
    expect(second).toBe(first);
    expect(urlsetXml(localityEntries(cards, gate(true), "/gujarat", "ahmedabad"), "https://x")).toBe(urlsetXml(localityEntries(cards, gate(true), "/gujarat", "ahmedabad"), "https://x"));
  });
  it("omits lastmod when there is none instead of inventing today", () => {
    expect(lastmodOf(null)).toBeUndefined();
    expect(lastmodOf("garbage")).toBeUndefined();
    expect(urlsetXml([{ path: "/" }], "https://x")).not.toContain("lastmod");
  });
  it("takes the newest publish date for a city", () => expect(newestUpdate([card("a", "range", "2026-11-01"), card("b", "range", "2026-11-24")])).toBe("2026-11-24"));
  it("lists a sitemap per level in the index", () => {
    const xml = sitemapIndexXml(["country", "state", "city", "locality"], "https://x");
    for (const l of ["country", "state", "city", "locality"]) expect(xml).toContain(`https://x/sitemaps/${l}`);
  });
});

describe("JSON-LD", () => {
  const crumbs = [{ name: "India", path: "/" }, { name: "Gujarat", path: "/gujarat" }];
  it("builds valid Place, BreadcrumbList and Dataset", () => {
    for (const ld of [placeLd("India", "/", "Country", undefined, "https://x"), breadcrumbLd(crumbs, "https://x"), datasetLd("RBI", "/", [point("Q1.2026-27", true)], "https://x")!]) {
      expect(ldProblems(ld)).toEqual([]);
    }
  });
  it("emits no Dataset for an empty series", () => expect(datasetLd("x", "/", [], "https://x")).toBeNull());
  it("flags FAQPage and a malformed breadcrumb", () => {
    expect(ldProblems({ "@context": "https://schema.org", "@type": "FAQPage", name: "x", url: "u" })).toContain("FAQPage is not allowed");
    expect(ldProblems({ "@context": "https://schema.org", "@type": "BreadcrumbList", itemListElement: [{ position: 2, name: "a", item: "/relative" }] }).length).toBeGreaterThan(0);
  });
  it("escapes < in the inline script", () => expect(ldScript({ name: "</script>" })).not.toContain("</script>"));
});

describe("city indexability (release 3: every Gujarat city has a City board)", () => {
  it("indexes a city with usable listings but no reviewed areas (Surat)", () =>
    expect(cityIndexable({ areas: 0, usable: 4133, indices: 0 })).toBe(true));
  it("indexes a city with only a price index", () => expect(cityIndexable({ areas: 0, usable: 0, indices: 1 })).toBe(true));
  it("keeps a city with no evidence out", () => expect(cityIndexable({ areas: 0, usable: 0, indices: 0 })).toBe(false));
  it("lists every evidenced city once, from listing totals and index cities", () => {
    const got = stateCityEvidence(
      [{ city: "Ahmedabad", n: 19701, usable: 17683 }, { city: "Surat", n: 5738, usable: 4133 }],
      [{ city: "Gandhinagar", indices: [point("Mar-2025", false)] }, { city: "Surat", indices: [point("Mar-2025", false)] }],
    );
    expect(got).toEqual([
      { city: "Ahmedabad", usable: 17683, indices: 0 },
      { city: "Gandhinagar", usable: 0, indices: 1 },
      { city: "Surat", usable: 4133, indices: 1 },
    ]);
  });
});

describe("sitemap lastmod is the page change date, not the source date", () => {
  it("advances when content changed with the same source date (units-only change)", () => {
    expect(newestUpdate([card("bopal", "range", "2026-11-26T06:50:00Z", "2026-11-25")])).toBe("2026-11-26");
    expect(newestUpdate([card("bopal", "range", null, "2026-11-25")])).toBeUndefined(); // no change history: omitted
  });
});

// Register-evidence path (Surat, 2026-11-27): an area page whose own content is >= MIN_REGISTER_PROJECTS uniquely matched
// GujRERA projects (dated counts, start/completion years, project rows) is indexable WITHOUT a price range and even while
// the city's PRICE gate fails; a thin area (fewer matched projects, no range) stays noindex. Page and sitemap share it.
describe("locality robots: register-evidence path", () => {
  const withProjects = (slug: string, n: number) => { const c = card(slug, "coming_soon", "2026-11-27"); return { ...c, supply: { ...c.supply, projects: { ...c.supply.projects, value: n } } }; };
  it("indexes a rich unpriced area (Vesu-like, 137 projects) even when the price gate fails", () => {
    expect(localityRobots(gate(false), "coming_soon", 137).index).toBe(true);
    expect(localityRobots(gate(false), "coming_soon", MIN_REGISTER_PROJECTS).index).toBe(true);
  });
  it("keeps a thin unpriced area noindex (under the floor) and every area noindex while updating or without a gate row", () => {
    expect(localityRobots(gate(false), "coming_soon", MIN_REGISTER_PROJECTS - 1).index).toBe(false);
    expect(localityRobots(gate(true), "coming_soon", 4).index).toBe(false);
    expect(localityRobots(gate(false), "coming_soon", 137).follow).toBe(true);
    expect(localityRobots(gate(false, { updating: true }), "coming_soon", 137).index).toBe(false);
    expect(localityRobots(null, "coming_soon", 137).index).toBe(false);
  });
  it("the sitemap lists exactly the areas whose pages index (parity)", () => {
    const cards = [withProjects("vesu", 137), withProjects("thin", 3)];
    const listed = localityEntries(cards, gate(false), "/gujarat", "surat").map((e) => e.path);
    expect(listed).toEqual(["/gujarat/surat/vesu"]);
    for (const c of cards) expect(listed.includes(`/gujarat/surat/${c.slug}`)).toBe(localityRobots(gate(false), c.price.tier, c.supply.projects.value).index);
  });
});
