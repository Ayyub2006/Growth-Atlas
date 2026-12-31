import { describe, expect, it } from "vitest";
import { developerSitemapEntries, getDeveloperByKey, listDevelopers, registry } from "@/lib/developer-profile";
import { SITEMAP_LEVELS, sitemapIndexXml } from "@/lib/seo";

describe("developer sitemap", () => {
  it("lists the index page and exactly the builders with 3 or more projects", () => {
    const e = developerSitemapEntries();
    expect(e[0].path).toBe("/gujarat/developers");
    expect(e.length).toBe(listDevelopers().length + 1);
    expect(new Set(e.map((x) => x.path)).size).toBe(e.length);
    expect(e.every((x) => x.path.startsWith("/gujarat/developers"))).toBe(true);
  });
  it("never lists a noindex builder", () => {
    const small = registry().devs.find((d) => d.projects.length < 3)!;
    expect(developerSitemapEntries().some((x) => x.path.endsWith("/" + small.slug))).toBe(false);
  });
  it("the sitemap index names the developer level", () => {
    expect(SITEMAP_LEVELS).toContain("developer");
    expect(sitemapIndexXml(SITEMAP_LEVELS, "https://x")).toContain("https://x/sitemaps/developer");
  });
  it("finds a builder by the promoters id and district the city block holds", () => {
    const d = listDevelopers()[0];
    expect(getDeveloperByKey(d.id, d.district)?.slug).toBe(d.slug);
    expect(getDeveloperByKey("nobody|company", "Nowhere")).toBeNull();
  });
});
