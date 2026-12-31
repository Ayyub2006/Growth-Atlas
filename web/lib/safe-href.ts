/** A link target only when it is a plain path on THIS site: one leading slash (never "//host", which browsers read as an
 *  external protocol-relative URL), lowercase slug characters, and resolving to the same origin. Else null (no link). */
export function sameSitePath(href: string, origin: string): string | null {
  if (!/^\/(?!\/)[a-z0-9/-]*$/.test(href)) return null;
  try {
    const u = new URL(href, origin);
    return u.origin === origin ? u.pathname : null;
  } catch {
    return null;
  }
}
