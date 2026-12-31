import { describe, expect, it } from "vitest";
import { createElement } from "react";
import promotersJson from "@/data/promoters.json";
import { renderToStaticMarkup } from "react-dom/server";
import DeveloperProfile from "@/components/atlas/developer/DeveloperProfile";
import { FACTS_AS_OF, getDeveloper, registry, totalsOf, type Developer } from "@/lib/developer-profile";

const TODAY = new Date("2026-12-12");
const html = (d: Developer) => renderToStaticMarkup(createElement(DeveloperProfile, { dev: d, market: registry().market, areaHref: () => null, asOf: FACTS_AS_OF, today: TODAY }));
const { devs } = registry();
const biggest = [...devs].sort((a, b) => b.projects.length - a.projects.length).find((d) => !/GOVERNMENT/.test(d.type)) as Developer;
const one = devs.find((d) => d.projects.length === 1) as Developer;
const five = devs.find((d) => d.projects.length === 5 && totalsOf(d, TODAY).invProjects >= 3) as Developer;

describe.each([["largest builder", biggest], ["one-project builder", one], ["five-project builder", five]])("profile page: %s", (_n, d) => {
  const out = html(d);
  it("has exactly one h1 and no duplicate ids", () => {
    expect((out.match(/<h1[ >]/g) ?? []).length).toBe(1);
    const ids = [...out.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]);
    expect(new Set(ids).size).toBe(ids.length);
  });
  it("every panel carries a source line", () => {
    const panels = (out.match(/<section[^>]*class="dp /g) ?? []).length, sources = (out.match(/class="dp-s"/g) ?? []).length;
    expect(panels).toBeGreaterThan(3);
    expect(sources).toBe(panels);
  });
  it("shows no contact detail, no NaN and no accusing wording", () => {
    expect(out).not.toMatch(/@[a-z0-9-]+\.[a-z]{2,}|tel:|mailto:|\+91|NaN|undefined|Infinity/i);
    expect(out.replace(/<[^>]+>/g, " ")).not.toMatch(/\b(delayed|late|avoid|score|worst|scam|fraud|blacklist)\b/i);
  });
  it("states the register snapshot date and that dates are not proof of delivery", () => {
    expect(out).toMatch(/Dates are the ones filed, not proof of delivery/);
    expect(out).toMatch(/data-dev-coverage/);
  });
});

describe("profile page content", () => {
  it("the largest builder lists every one of its projects in the register", () => {
    const out = html(biggest);
    expect((out.match(/<li><span class="dr-n">/g) ?? []).length).toBe(biggest.projects.length);
  });
  it("the one-project builder says research is not collected yet instead of inventing it", () => {
    expect(html(one)).toMatch(/Not collected yet/);
  });
  it("a builder with block inventory shows the booked-share panel and the district comparison", () => {
    const out = html(five);
    expect(out).toMatch(/Booked share, project by project/);
    expect(out).toMatch(/Against the district/);
  });
});

describe("city Developers block links to profiles", () => {
  it("links a builder's row to its profile only when that profile is indexable", async () => {
    const { default: DevelopersBlock } = await import("@/components/atlas/DevelopersBlock");
    const out = renderToStaticMarkup(createElement(DevelopersBlock, { district: "Ahmedabad", scopeName: "Ahmedabad", basePath: "/gujarat/ahmedabad" }));
    const links = [...out.matchAll(/data-developer-profile-link="" [^>]*href="([^"]+)"|href="([^"]+)"[^>]*data-developer-profile-link=""/g)];
    expect(links.length).toBeGreaterThan(5);
    for (const m of links) expect(getDeveloper((m[1] ?? m[2]).replace("/gujarat/developers/", ""))?.indexable).toBe(true);
  });
});

describe("research sections", () => {
  const web = { website_url: "https://alpha.example", founded_year: 1999, group_name: "Alpha Group", summary: "Residential builder in Ahmedabad.", source_url: "https://alpha.example/about", fetched_at: "2026-12-12T00:00:00Z" };
  const proj = { project_key: "p1", project_name: "Alpha Skyline", city: "Ahmedabad", status: "completed", units_total: 200, units_sold: 180, units_built: 200, area_planned_sqft: 300000, area_built_sqft: 300000, area_sold_sqft: 270000, source_url: "https://alpha.example/p1", as_of: "2026-11-01" };
  const men = (i: number) => ({ source_site: i % 2 ? "reddit" : "google-reviews", url: `https://r.example/${i}`, mentioned_on: "2026-11-02", excerpt: `Quote number ${i}`, topic: "handover", polarity: "positive" as const });
  const render = (research: unknown) => renderToStaticMarkup(createElement(DeveloperProfile, { dev: five, market: registry().market, areaHref: () => null, asOf: FACTS_AS_OF, today: TODAY, research: research as never }));
  it("shows the builder's website as an external link with nofollow, noopener and the source", () => {
    const out = render({ web, projects: [], mentions: [] });
    expect(out).toMatch(/href="https:\/\/alpha\.example"[^>]*rel="nofollow noopener noreferrer"|rel="nofollow noopener noreferrer"[^>]*href="https:\/\/alpha\.example"/);
    expect(out).toContain("Alpha Group");
    expect(out).toContain("https://alpha.example/about");
  });
  it("never links a javascript: or data: URL", () => {
    const out = render({ web: { ...web, website_url: "javascript:alert(1)" }, projects: [], mentions: [{ ...men(1), url: "data:text/html,x" }] });
    expect(out).not.toMatch(/href="(javascript|data):/i);
  });
  it("lists past and planned projects with sold and built figures", () => {
    const out = render({ web: null, projects: [proj], mentions: [] });
    expect(out).toContain("Alpha Skyline");
    expect(out).toMatch(/180/);
    expect(out).toMatch(/Completed/i);
  });
  it("labels mentions as opinion, dated and linked", () => {
    const out = render({ web: null, projects: [], mentions: [men(1), men(2), men(3), men(4), men(5)] });
    expect(out).toMatch(/opinions, not facts/i);
    expect(out).toContain("https://r.example/1");
    expect(out).toContain("Quote number 3");
    expect(out).toMatch(/2 Nov 2026/);
  });
  it("shows the honest empty state when nothing was collected", () => {
    expect(render(null)).toMatch(/Not collected yet/);
    expect(render({ web: null, projects: [], mentions: [] })).toMatch(/Not enough public mentions/);
  });
});

describe("review fixes", () => {
  it("the unit-type ring total and its percentage use the same basis and never exceed 100 percent", () => {
    const d = { ...five, projects: five.projects.map((p) => ({ ...p, units: 1000, classes: { residential: 10, commercial: 5 } })) };
    const out = html(d);
    const pct = Number(out.match(/(\d+)% of declared units are/)?.[1]);
    expect(pct).toBeLessThanOrEqual(100);
    expect(out).toContain(`>${(five.projects.length * 15).toLocaleString("en-IN")}<`); // ring centre = sum of the type counts
  });
  it("the timeline keeps the newest 40 projects, not the oldest", () => {
    const base = five.projects[0];
    const projects = Array.from({ length: 50 }, (_, i) => ({ ...base, reg_no: `R${i}`, name: `Proj ${i}`, start: 1990 + i, startDate: `${1990 + i}-01-01`, completion: `${1994 + i}-01-01` }));
    const out = html({ ...five, projects });
    const gantt = out.slice(out.indexOf('class="gt-l"'), out.indexOf('class="gt-k"'));
    expect(gantt).toContain(">Proj 49<");
    expect(gantt).not.toContain(">Proj 0<");
  });
  it("every cell of a register row has a name a screen reader can hear on desktop", () => {
    expect(html(five)).toMatch(/class="sr-only">Declared completion: /);
  });
  it("every builder with more than six registered projects carries all of them", () => {
    const raw = (promotersJson as unknown as { promoters: { id: string; district: string; projects: number; type: string }[] }).promoters;
    for (const p of raw.filter((x) => x.projects > 6 && x.type !== "COMPETENT AUTHORITY/ GOVERNMENT")) {
      const d = registry().devs.find((x) => x.id === p.id && x.district === p.district)!;
      expect(d.projects.length, `${p.id} ${p.district}`).toBe(p.projects);
    }
  });
  it("the five-project fixture exists", () => { expect(five).toBeDefined(); });
});
