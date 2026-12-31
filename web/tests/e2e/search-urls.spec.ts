import { expect, test } from "@playwright/test";

// Search must never offer a dead URL: every suggestion for a common query opens a real page (an index-only city is a valid page too).
// API_BASE points at the API when it is not served on the same origin as the web app (default: same origin, as behind the proxy).
const API = process.env.API_BASE ?? "";
const QUERIES = Array.from(new Set(["india", "gujarat", "maharashtra", "karnataka", "delhi", "mumbai", "navi mumbai", "pune", "delhi", "bengaluru", "chennai", "kolkata", "hyderabad", "ahmedabad", "bopal", "sanand", "guj", "ahm"]));

test("a state name and India are navigable search results", async ({ request }) => {
  for (const [q, url] of [["gujarat", "/gujarat"], ["maharashtra", "/maharashtra"], ["india", "/"]] as const) {
    const results = ((await (await request.get(`${API}/api/v1/search?q=${q}`)).json()) as { results: { url: string }[] }).results;
    expect(results[0]?.url, q).toBe(url);
  }
});

for (const q of QUERIES) {
  test(`every search suggestion for "${q}" is a live page`, async ({ request }) => {
    const res = await request.get(`${API}/api/v1/search?q=${encodeURIComponent(q)}`);
    expect(res.status(), "search itself answers").toBe(200);
    const results = ((await res.json()) as { results: { name: string; url: string }[] }).results;
    for (const r of results) {
      const page = await request.get(r.url);
      expect(page.status(), `${r.name} -> ${r.url}`).toBe(200);
    }
  });
}
