import { describe, expect, it } from "vitest";
import vm from "node:vm";
import type { LocalityCard } from "@/lib/api";
import { COMPARE_JS, esc, ISLAND_JS, listHtml, orderRows, toolbarHtml } from "@/lib/locality-html";

const count = (v: number | null) => ({ value: v, count_kind: "projects", source_field: "x", as_of: null, status: "ok", wording: null });
const card = (name: string, n: number | null, f: number | null): LocalityCard => ({
  slug: name.toLowerCase().replace(/\W+/g, "-"), name, city: "Ahmedabad", url: `/gujarat/ahmedabad/${name.toLowerCase()}`,
  price: { value: null, low: null, high: null, tier: "coming_soon", unit: "", measure: "", as_of: null, date_basis: null, ptype: null, area_basis: null },
  evidence: "tracking", supply: { projects: count(n), projects_future_completion: count(f) } as LocalityCard["supply"], updated: null,
});

describe("locality list as plain HTML", () => {
  it("escapes every dynamic value", () => {
    expect(esc(`<a href="x">&'`)).toBe("&lt;a href=&quot;x&quot;&gt;&amp;&#39;");
    const html = listHtml([card(`Evil"><script>alert(1)</script>`, 1, 1)], `City<b>`);
    expect(html).not.toContain("<script>");
    expect(html).not.toContain("<b>");
  });

  it("orders by projects descending, unknown last, ties keep the API order in either direction", () => {
    const cs = [card("A", 5, 0), card("B", null, 0), card("C", 5, 0), card("D", 9, 0)];
    expect(orderRows(cs, "projects", -1).map((r) => r.c.name)).toEqual(["D", "A", "C", "B"]);
    expect(orderRows(cs, "projects", 1).map((r) => r.c.name)).toEqual(["B", "A", "C", "D"]);
    expect(orderRows(cs, "name", 1).map((r) => r.c.name)).toEqual(["A", "B", "C", "D"]);
  });

  it("renders one row per locality with plain links, a compare checkbox and no unknown-as-zero", () => {
    const html = listHtml([card("Bopal", 12, null), card("Shela", null, null)], "Ahmedabad");
    expect(html.match(/<tr role="row" data-key=/g)).toHaveLength(2);
    expect(html).toContain('<a href="/gujarat/ahmedabad/bopal">Bopal</a>');
    expect(html).toContain('aria-label="Compare Bopal"');
    expect(html).toContain("not known");
    expect(html).toContain('aria-sort="descending" data-th="projects"');
  });

  it("has a Map and a List button and a labelled search box", () => {
    const t = toolbarHtml();
    expect(t).toContain('for="locq"');
    expect(t).toContain(">Map</button>");
    expect(t).toContain(">List</button>");
  });

  it("ships a script that parses and does nothing without the explorer", () => {
    const ctx = { document: { querySelector: () => null } };
    expect(() => vm.runInNewContext(ISLAND_JS, ctx)).not.toThrow();
  });
});

describe("compare tray URL state", () => {
  const known = { bopal: true, shela: true, "south-bopal": true, gota: true } as Record<string, boolean>;
  const run = (expr: string) => vm.runInNewContext(`${COMPARE_JS};${expr}`, { known });
  it("round-trips: what the tray writes is what a reload reads", () => {
    const search = run(`compareSearch("", ["bopal","shela","south-bopal"])`) as string;
    expect(search).toBe("?compare=bopal,shela,south-bopal");
    expect(run(`parseCompare(${JSON.stringify(search)}, known, 3)`)).toEqual(["bopal", "shela", "south-bopal"]);
  });
  it("drops invalid slugs before the cap, repeats and case, and never throws on a malformed URL", () => {
    expect(run(`parseCompare("?compare=nope,BOPAL,bopal,%3Cscript%3E,shela,gota,south-bopal", known, 3)`)).toEqual(["bopal", "shela", "gota"]);
    expect(run(`parseCompare("?compare=constructor,__proto__,toString", known, 3)`)).toEqual([]);
    expect(run(`parseCompare("?compare=%E0%A4%A", known, 3)`)).toEqual([]);
    expect(run(`parseCompare("?x=1", known, 3)`)).toEqual([]);
    expect(run(`parseCompare("", known, 3)`)).toEqual([]);
  });
  it("keeps other query parameters and removes compare when the tray is empty", () => {
    expect(run(`compareSearch("?a=1&compare=old&b=2", ["gota"])`)).toBe("?compare=gota&a=1&b=2");
    expect(run(`compareSearch("?a=1&compare=old", [])`)).toBe("?a=1");
    expect(run(`compareSearch("?compare=old", [])`)).toBe("");
  });
  it("tray rows carry the GujRERA as-of, label counts as projects not units, and keep Tracking for a missing price", () => {
    const withDate = card("Bopal", 12, 3);
    withDate.supply.projects.as_of = "2026-11-24";
    const html = listHtml([withDate, card("Shela", null, null)], "Ahmedabad");
    expect(html).toContain('data-asof="24 Nov 2026"');
    expect(html).toContain("Tracking this area");
    expect(ISLAND_JS).toContain("projects, not units");
    expect(ISLAND_JS).toContain("GujRERA, as of ");
    expect(ISLAND_JS).toContain("GujRERA: not known");
    expect(ISLAND_JS).toContain("Copy comparison link");
  });
});

describe("island survives a re-created DOM", () => {
  it("boots again on fresh explorer nodes (hydration recovery) and only once per node", () => {
    expect(ISLAND_JS).toContain("root.__ra");
    expect(ISLAND_JS).toContain("new MutationObserver(boot)");
    const ctx = { document: { querySelector: () => null, body: {} } };
    expect(() => vm.runInNewContext(ISLAND_JS, ctx)).not.toThrow();
  });
});
