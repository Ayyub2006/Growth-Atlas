#!/usr/bin/env node
/* Wiring audit: crawls every city page in the live sitemap and reports which blocks each one lacks (the page's own "What X does not have yet" list),
   plus any city with published areas whose page shows no area table. Usage: node scripts/coverage-audit.mjs [https://growthatlas.in] */
const base = process.argv[2] ?? "https://growthatlas.in";
const get = async (u) => (await fetch(u, { signal: AbortSignal.timeout(45000) })).text();
const urls = [...(await get(`${base}/sitemaps/city`)).matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
const reg = JSON.parse(await get(`${base}/api/v1/registry/area-cities`)).cities;
const tally = new Map(); const flags = [];
for (const u of urls) {
  const h = await get(u);
  const m = h.match(/data-missing-blocks=""[^>]*>([\s\S]*?)<\/ul>/);
  for (const b of m ? [...m[1].matchAll(/<b[^>]*>([^<]+)<\/b>/g)].map((x) => x[1]) : []) tally.set(b, (tally.get(b) ?? 0) + 1);
  const [state, city] = new URL(u).pathname.split("/").filter(Boolean);
  if (reg.some((c) => c.state === state && c.slug === city) && /Localities, areas|Areas, localities|Area prices, map/.test(m?.[1] ?? "")) flags.push(`${state}/${city}: has published areas but the page lists its area blocks as missing`);
}
console.log(`${urls.length} city pages, ${reg.length} with published areas`);
for (const [b, n] of [...tally].sort((a, b) => b[1] - a[1])) console.log(String(n).padStart(3), b);
if (flags.length) { console.log("\nWIRING GAPS:\n" + flags.join("\n")); process.exit(1); }
