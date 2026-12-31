import { SITEMAP_LEVELS, sitemapIndexXml } from "@/lib/seo";

export const dynamic = "force-dynamic";
export function GET() {
  return new Response(sitemapIndexXml(SITEMAP_LEVELS), { headers: { "content-type": "application/xml" } });
}
