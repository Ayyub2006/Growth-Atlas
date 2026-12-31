/** Sibling area pages in one city, for the area map card. Two views of the SAME list:
 *  - index: every sibling page (keyed by slug), same-name pages kept apart and labelled with their slug;
 *  - dots: name -> href for map dots (map points are keyed by name), ambiguous names dropped so no dot opens the wrong page. */
export type Sibling = { name: string; slug: string; href: string; label: string };

export function siblingLinks(list: { name: string; slug: string }[], self: string, base: string): { index: Sibling[]; dots: Record<string, string> } {
  const ls = list.filter((l) => l.slug !== self);
  const count = new Map<string, number>();
  for (const l of ls) count.set(l.name, (count.get(l.name) ?? 0) + 1);
  const index = ls.map((l) => ({ name: l.name, slug: l.slug, href: `${base}/${l.slug}`, label: (count.get(l.name) ?? 0) > 1 ? `${l.name} (${l.slug})` : l.name }))
    .sort((a, b) => a.label.localeCompare(b.label));
  const dots = Object.fromEntries(index.filter((s) => count.get(s.name) === 1).map((s) => [s.name, s.href]));
  return { index, dots };
}
