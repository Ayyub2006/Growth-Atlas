/** Which primary-nav item is current. Same rule the board headers hard-code: India on the home page, States on a state page,
 *  Cities on a city page, Areas on an area page; none on any other page (data sets, legal, account, ...). */
export type NavKey = "india" | "states" | "cities" | "areas";

/** Top-level routes that are NOT a state slug (every app/<name> folder next to app/[state]). */
const RESERVED = new Set(["account", "cookies", "data-credits", "datasets", "design", "e2e-stream-error", "healthz", "housing-finance", "how-we-calculate", "login", "privacy", "projects", "register", "search", "terms", "sitemap.xml", "sitemaps"]);

export function activeNav(pathname: string): NavKey | null {
  const seg = pathname.split(/[?#]/)[0].split("/").filter(Boolean);
  if (seg.length === 0) return "india";
  if (seg[0] === "india") return seg.length === 1 ? "india" : null;
  if (RESERVED.has(seg[0])) return null;
  return seg.length === 1 ? "states" : seg.length === 2 ? "cities" : seg.length === 3 ? "areas" : null;
}
