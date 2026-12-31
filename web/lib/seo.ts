// SEO rules (Plan 2 Task 7). Pure functions so every rule has a unit test.
import type { CityGate, IndexNumber, LocalityCard, Tier } from "./api";

export type Robots = { index: boolean; follow: true };
export const INDEX: Robots = { index: true, follow: true };
export const NOINDEX: Robots = { index: false, follow: true };

export const siteUrl = (): string => (process.env.SITE_URL ?? "http://127.0.0.1:8088").replace(/\/$/, "");

/**
 * A locality page is indexable only when its city's gate (spec 16b.5) has passed AND its own
 * headline tier is at least `range`. While the gate fails it is noindex whatever its section count.
 */
/** Register-evidence eligibility (2026-11-27, Surat): the area page renders one named row per uniquely matched GujRERA
 *  project (its own declared start and completion dates, promoter-declared bounds, register link) plus start-year and
 *  completion-year charts, all scoped "GujRERA address names <area> and no other locality". At 5+ such projects the page
 *  carries several distinct dated records nobody else aggregates for that area; below that it is mostly template, so it
 *  stays noindex. A content floor, not a Google number (Google publishes none). Price claims are never implied. */
export const MIN_REGISTER_PROJECTS = 5;

/** ONE predicate for the area page's robots AND the locality sitemap (localityEntries): a published city (gate row, not
 *  updating), then EITHER a price range under a passed city price gate OR the register-evidence floor above. The price gate
 *  only governs the price path, so a city with register evidence but no ranges yet (Surat) is reachable. */
export function localityRobots(gate: CityGate | null, tier: Tier, projects: number | null = null): Robots {
  if (!gate || gate.updating) return NOINDEX;
  if (gate.gate_passed && (tier === "figure" || tier === "range")) return INDEX;
  return (projects ?? 0) >= MIN_REGISTER_PROJECTS ? INDEX : NOINDEX;
}

/** India, state and city pages are judged on their own real data: indexable when they have some. */
export const placeRobots = (hasData: boolean): Robots => (hasData ? INDEX : NOINDEX);

/** A project page is a thin register record: crawlable links, not indexed. */
export const projectRobots = (): Robots => NOINDEX;

export const robotsMeta = (r: Robots): { index: boolean; follow: boolean } => ({ index: r.index, follow: r.follow });

// ---- JSON-LD -------------------------------------------------------------------------------

export type Crumb = { name: string; path: string };
type Json = Record<string, unknown>;

export function breadcrumbLd(crumbs: Crumb[], base = siteUrl()): Json {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: crumbs.map((c, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: c.name,
      item: base + c.path,
    })),
  };
}

export function placeLd(name: string, path: string, kind: "Country" | "State" | "City" | "Place", parent?: Crumb, base = siteUrl()): Json {
  return {
    "@context": "https://schema.org",
    "@type": kind === "Place" ? "Place" : kind,
    name,
    url: base + path,
    ...(parent ? { containedInPlace: { "@type": "Place", name: parent.name, url: base + parent.path } } : {}),
  };
}

export const SITE_NAME = "Growth Atlas";

/** The one WebSite object, on the homepage only: the site name Google reads. No SearchAction (the site has no search URL to promise). */
export function websiteLd(base = siteUrl()): Json {
  return { "@context": "https://schema.org", "@type": "WebSite", name: SITE_NAME, url: `${base}/` };
}

/** Dataset over the real RBI index points shown on the page. No price series is ever described. */
export function datasetLd(name: string, path: string, points: IndexNumber[], base = siteUrl()): Json | null {
  if (points.length === 0) return null;
  const dates = points.map((p) => p.as_of).filter((d): d is string => !!d).sort();
  return {
    "@context": "https://schema.org",
    "@type": "Dataset",
    name,
    description: `${points[0].measure === "rbi_hpi" ? "RBI house price index (registered transactions)" : "NHB RESIDEX (lender valuations)"}, base ${points[0].base}, ${points.length} quarterly points. The latest RBI quarter is provisional.`,
    url: base + path,
    creator: { "@type": "Organization", name: points[0].measure === "rbi_hpi" ? "Reserve Bank of India" : "National Housing Bank" },
    isAccessibleForFree: true,
    ...(dates.length ? { temporalCoverage: `${dates[0]}/${dates[dates.length - 1]}` } : {}),
    variableMeasured: points[0].measure === "rbi_hpi" ? "House price index (registered transactions)" : "RESIDEX index",
  };
}

/** Structural check used by the tests: what Google's Rich Results needs, nothing invented. */
export function ldProblems(ld: Json): string[] {
  const out: string[] = [];
  if (ld["@context"] !== "https://schema.org") out.push("@context");
  const type = ld["@type"];
  if (typeof type !== "string") out.push("@type");
  if (type === "BreadcrumbList") {
    const items = ld.itemListElement as { position: number; name: string; item: string }[] | undefined;
    if (!items?.length) out.push("itemListElement empty");
    items?.forEach((it, i) => {
      if (it.position !== i + 1 || !it.name || !/^https?:\/\//.test(it.item)) out.push(`item ${i + 1}`);
    });
  } else if (type === "Dataset") {
    for (const k of ["name", "description", "creator"]) if (!ld[k]) out.push(k);
  } else if (!ld.name || !ld.url) out.push("name/url");
  if (JSON.stringify(ld).includes("FAQPage")) out.push("FAQPage is not allowed");
  return out;
}

/** Safe inline JSON for a <script type="application/ld+json"> tag. */
export const ldScript = (ld: Json): string => JSON.stringify(ld).replace(/</g, "\\u003c");

// ---- sitemaps ------------------------------------------------------------------------------

export type SitemapEntry = { path: string; lastmod?: string };
export const SITEMAP_LEVELS = ["country", "state", "city", "locality", "developer"] as const;
export type SitemapLevel = (typeof SITEMAP_LEVELS)[number];

/**
 * lastmod is the API's `changed` (page_state.changed_at: when the page's published content last changed) and nothing else: no clock reads,
 * so it cannot move when a publish reports no change. Missing = omitted, never "now".
 */
export const lastmodOf = (updated: string | null | undefined): string | undefined =>
  updated && /^\d{4}-\d{2}-\d{2}/.test(updated) ? updated.slice(0, 10) : undefined;

/** Only indexable localities; the sitemap never lists a noindex page. `rangedElsewhere` holds the slugs whose range is a house or plot range
 * (the card list is the flat one), so a locality with any typed range is listed exactly when its page is indexable. */
export function localityEntries(cards: LocalityCard[], gate: CityGate | null, statePath: string, citySlug: string, rangedElsewhere: ReadonlySet<string> = new Set()): SitemapEntry[] {
  return cards
    .filter((c) => localityRobots(gate, rangedElsewhere.has(c.slug) ? "range" : c.price.tier, c.supply.projects.value).index)
    .map((c) => ({ path: `${statePath}/${citySlug}/${c.slug}`, lastmod: lastmodOf(c.changed) }));
}

/** Newest locality update, used as the city page's lastmod (a publish changed one of its cards). */
export function newestUpdate(cards: LocalityCard[]): string | undefined {
  return cards.map((c) => lastmodOf(c.changed)).filter((d): d is string => !!d).sort().pop();
}

const xml = (s: string): string => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function urlsetXml(entries: SitemapEntry[], base = siteUrl()): string {
  const rows = entries
    .map((e) => `<url><loc>${xml(base + e.path)}</loc>${e.lastmod ? `<lastmod>${e.lastmod}</lastmod>` : ""}</url>`)
    .join("");
  return `<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${rows}</urlset>`;
}

export function sitemapIndexXml(levels: readonly string[], base = siteUrl()): string {
  const rows = levels.map((l) => `<sitemap><loc>${xml(`${base}/sitemaps/${l}`)}</loc></sitemap>`).join("");
  return `<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${rows}</sitemapindex>`;
}

/** A city page is indexable when it carries real evidence: reviewed areas, usable listings (the published totals already
 *  hide groups under 5), or a price index. Sparse cities stay honest on the page; they are not hidden from search. */
export type CityEvidence = { city: string; usable: number; indices: number };
export const cityIndexable = (e: { areas: number; usable: number; indices: number }): boolean =>
  e.areas > 0 || e.usable > 0 || e.indices > 0;

/** Every city with evidence, once: listing totals and index cities merged, sorted by name. */
export function stateCityEvidence(totals: { city: string; usable: number; n?: number }[], indexCities: { city: string; indices: unknown[] }[]): CityEvidence[] {
  const m = new Map<string, CityEvidence>();
  for (const t of totals) m.set(t.city, { city: t.city, usable: t.usable, indices: 0 });
  for (const c of indexCities) m.set(c.city, { city: c.city, usable: m.get(c.city)?.usable ?? 0, indices: c.indices.length });
  return [...m.values()].sort((a, b) => a.city.localeCompare(b.city));
}
