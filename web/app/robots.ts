import type { MetadataRoute } from "next";
import { siteUrl } from "@/lib/seo";

export const dynamic = "force-dynamic";

// The preview is reachable only over a loopback tunnel, so robots.txt does not need to hide it; each page's own
// robots meta decides indexing (locality pages are noindex while the city gate fails). Admin and the API stay out, EXCEPT the published
// dataset prefix: the Dataset JSON-LD on /datasets/* names /api/v1/datasets/... as its download (DataDownload.contentUrl), so that one public,
// read-only prefix must be crawlable. The longer Allow wins over Disallow: /api/ (RFC 9309), so nothing else under /api/ opens.
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", allow: ["/", "/api/v1/datasets"], disallow: ["/admin", "/api/"] }, sitemap: `${siteUrl()}/sitemap.xml` };
}
