/* Public pages never name a listing portal. The raw source name stays inside the data layer (filters, API);
   everything a visitor reads goes through portalLabel(): a fixed neutral letter per portal, stable across pages and dates. */
const ORDER = ["magicbricks", "squareyards", "houssed", "indiaproperty"]; // append only: a letter must never move to another portal
const key = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
export function portalLabel(raw: string): string {
  const i = ORDER.indexOf(key(raw));
  return i >= 0 ? `Source ${String.fromCharCode(65 + i)}` : "Another source";
}
