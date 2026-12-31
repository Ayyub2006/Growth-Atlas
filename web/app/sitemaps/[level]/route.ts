import { entriesFor } from "@/lib/sitemaps";
import { SITEMAP_LEVELS, urlsetXml, type SitemapLevel } from "@/lib/seo";

export const dynamic = "force-dynamic";

export async function GET(_req: Request, { params }: { params: Promise<{ level: string }> }) {
  const level = (await params).level.replace(/\.xml$/, "");
  if (!(SITEMAP_LEVELS as readonly string[]).includes(level)) return new Response("not found", { status: 404 });
  try {
    return new Response(urlsetXml(await entriesFor(level as SitemapLevel)), { headers: { "content-type": "application/xml" } });
  } catch {
    return new Response("service unavailable", { status: 503 });
  }
}
