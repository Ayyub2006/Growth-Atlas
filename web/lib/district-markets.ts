/** District-market area pages (2026-11-27): a Gujarat city whose areas come from GujRERA DISTRICT filings (Surat, Vadodara).
 *  One config drives the city map backdrop (SoI district outline, context only), the scope wording, the area location card
 *  and the point credit, so a new city is a data change, not new branches. Points live in lib/coords-osm.ts. */
export type DistrictMarket = {
  city: string; // display name as the API returns it
  district: string; // Survey of India district name in /geo/gujarat-districts.json
  corporation: string; // the municipal corporation the scope note names
  frame: [number, number, number, number] | null; // area-card frame (lon/lat box around the checked points); null = the card frames the area's own point
};

export const DISTRICT_MARKETS: Record<string, DistrictMarket> = {
  surat: { city: "Surat", district: "Surat", corporation: "Surat Municipal Corporation", frame: [72.6, 21.03, 73.0, 21.34] },
  anand: { city: "Anand", district: "Anand", corporation: "Anand city", frame: [72.62, 22.31, 73.22, 22.8] }, // Umreth, Borsad, Sojitra are district towns, not Anand city
  valsad: { city: "Valsad", district: "Valsad", corporation: "Valsad city", frame: [72.76, 20.16, 73.29, 20.81] }, // Vapi, Pardi, Umbergaon, Dharampur are district towns, not Valsad city
  bhavnagar: { city: "Bhavnagar", district: "Bhavnagar", corporation: "Bhavnagar Municipal Corporation", frame: [71.91, 21.57, 72.31, 21.89] },
  gandhinagar: { city: "Gandhinagar", district: "Gandhinagar", corporation: "Gandhinagar Municipal Corporation", frame: [72.37, 23.0, 72.89, 23.59] },
  rajkot: { city: "Rajkot", district: "Rajkot", corporation: "Rajkot Municipal Corporation", frame: [70.51, 22.01, 70.91, 22.52] },
  vadodara: { city: "Vadodara", district: "Vadodara", corporation: "Vadodara Municipal Corporation", frame: [72.95, 22.1, 73.4, 22.5] },
};

const OWN_COMPOSITION = new Set(["ahmedabad", "gift-city"]);
const titleCase = (slug: string) => slug.split("-").filter(Boolean).map((w) => w[0].toUpperCase() + w.slice(1)).join(" ");
/** A configured city keeps its tuned frame and wording; any other city with published areas gets the same market, derived from its name, so a city that arrives in a delivery needs no entry here. */
export const districtMarket = (citySlug: string): DistrictMarket | null => {
  if (!citySlug || OWN_COMPOSITION.has(citySlug)) return null; // Ahmedabad (ward outlines) and GIFT City (zones) have their own page composition
  const known = DISTRICT_MARKETS[citySlug];
  if (known) return known;
  const city = titleCase(citySlug);
  return { city, district: city, corporation: `${city} city`, frame: null };
};
export const districtMarketByName = (cityName: string): DistrictMarket | null =>
  Object.values(DISTRICT_MARKETS).find((m) => m.city === cityName) ?? (cityName ? districtMarket(cityName.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")) : null);
export const scopeNote = (m: DistrictMarket): string => `Areas are the ${m.city} district market from GujRERA filings; some lie beyond ${m.corporation} limits.`;
export const MIXED_POINT_CREDIT = "Points © OpenStreetMap contributors; GeoNames (CC BY 4.0)";
