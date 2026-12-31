import { CITY_COORDS, LOCALITY_COORDS } from "./coords";
import { areaPoint } from "./coords-osm";

const CITY_ALIASES: Record<string, string> = { "Chandigarh (Tricity)": "Chandigarh" };

export const cityCoords = (name: string): [number, number] | null => CITY_COORDS[name] ?? CITY_COORDS[CITY_ALIASES[name] ?? ""] ?? null;

/** The city whose areas LOCALITY_COORDS covers. Locality names are not unique across cities, so a position is only ever
 *  returned for that city; any other city's same-named area gets none (and is never called "nearby"). */
const LOCALITY_COORDS_CITY = "Ahmedabad";

/** A locality's position, CITY-QUALIFIED: the checked OSM point first, then the older Ahmedabad table; null elsewhere. */
export const localityCoords = (city: string, name: string): [number, number] | null =>
  areaPoint(city, name) ?? (city === LOCALITY_COORDS_CITY ? LOCALITY_COORDS[name] ?? null : null);

/** Nearest localities of ONE city by straight-line distance among those with a known position. */
export function nearest(city: string, name: string, names: string[], n: number): string[] {
  const here = localityCoords(city, name);
  const pool = names.filter((x) => x !== name);
  if (!here) return pool.slice(0, n);
  const d = (x: string) => {
    const c = localityCoords(city, x);
    return c ? (c[0] - here[0]) ** 2 + (c[1] - here[1]) ** 2 : Infinity;
  };
  return [...pool].sort((a, b) => d(a) - d(b)).slice(0, n);
}

/**
 * The localities to link from a locality page, with an honest kind. `nearby` is true ONLY when every name returned has a known
 * position in this city and the current locality has one too (ordered by straight-line distance). Otherwise the list is just
 * other localities of the same city, in the order given: it says nothing about distance or similarity.
 */
export function localitiesAround(city: string, name: string, names: string[], n: number): { names: string[]; nearby: boolean } {
  const pool = names.filter((x) => x !== name);
  if (localityCoords(city, name)) {
    const placed = nearest(city, name, pool.filter((x) => localityCoords(city, x)), n);
    if (placed.length) return { names: placed, nearby: true };
  }
  return { names: pool.slice(0, n), nearby: false };
}
