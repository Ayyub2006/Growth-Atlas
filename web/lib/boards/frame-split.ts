/** Map points that can be drawn: finite coordinates only (a NaN would make the frame NaN and push every point "outside"). */
export const finitePoints = <T extends { lng: number; lat: number }>(pts: T[]): T[] => pts.filter((p) => Number.isFinite(p.lng) && Number.isFinite(p.lat));

/** Points inside the drawn frame [minLng, minLat, maxLng, maxLat] (inclusive) are drawn; the rest are listed, never off-canvas. */
export function splitByFrame<T extends { lng: number; lat: number }>(pts: T[], f: [number, number, number, number]): { inside: T[]; outside: T[] } {
  const inside: T[] = [], outside: T[] = [];
  for (const p of pts) (p.lng >= f[0] && p.lat >= f[1] && p.lng <= f[2] && p.lat <= f[3] ? inside : outside).push(p);
  return { inside, outside };
}

/** Drawable points plus an unplaced list that ALSO names any point dropped for a non-finite coordinate, so a footer of
 *  "N plotted; M have no checked position" still adds up (the dropped place keeps its table row and link). */
export function placeable<T extends { name: string; lng: number; lat: number }>(pts: T[], unplaced: string[]): { points: T[]; unplaced: string[] } {
  const points = finitePoints(pts);
  const dropped = pts.filter((p) => !points.includes(p)).map((p) => p.name);
  return { points, unplaced: [...new Set([...unplaced, ...dropped])] };
}

/** A boundary extent is used only when it is four finite numbers with min < max on both axes; else the points' own frame. */
export function safeFrame(ext: number[] | null | undefined, fallback: [number, number, number, number]): [number, number, number, number] {
  return ext && ext.length === 4 && ext.every(Number.isFinite) && ext[0] < ext[2] && ext[1] < ext[3] ? [ext[0], ext[1], ext[2], ext[3]] : fallback;
}
