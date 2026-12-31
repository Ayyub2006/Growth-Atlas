/** @type {import('next').NextConfig} */
// Page-cache switch (PAGE_CACHE=on at build; default off = every page no-store, as before). Pages stay force-dynamic (the API is not
// reachable at build time, and a route-segment config cannot read an env var), so caching is by header: public pages become
// shareable for PAGE_CACHE_S seconds (default 300) with stale-while-revalidate, for a CDN or the browser. Signed-in, admin, advertiser,
// API and tracking paths are never cached.
const pageCache = process.env.PAGE_CACHE === "on";
const pageCacheS = Math.max(30, Number(process.env.PAGE_CACHE_S) || 300);
const nextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  // Metadata (title, description, robots) must be in the first bytes of <head>, not streamed into <body> later:
  // crawlers and Lighthouse's SEO audits read the head. Serve blocking metadata to every user agent.
  htmlLimitedBots: /.*/,
  // Inline the (small) critical CSS in the HTML: no render-blocking stylesheet request.
  experimental: { inlineCss: true },
  // GIFT City is its own city under Gujarat; its old Ahmedabad locality URL moves permanently (301/308 by Next: permanent).
  async headers() {
    if (!pageCache) return [];
    return [{
      source: "/((?!account|admin|advertiser|api|_next|healthz|e2e-stream-error).*)",
      headers: [{ key: "Cache-Control", value: `public, max-age=0, s-maxage=${pageCacheS}, stale-while-revalidate=${pageCacheS * 6}` }],
    }];
  },
  async redirects() {
    return [
      { source: "/gujarat/ahmedabad/gift-city", destination: "/gujarat/gift-city", permanent: true },
      // Umargam (Valsad) is the tehsil context, not an area (migration 0054): the parent route, not Umbergaon, since they are not proven one place
      { source: "/gujarat/valsad/umargam", destination: "/gujarat/valsad", permanent: true },
    ];
  },
};
export default nextConfig;
