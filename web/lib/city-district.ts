/* Which GujRERA district a Gujarat city page reads its district-wide blocks from (supply, units, pipeline, Jantri, promoters).
   Most city pages are named like their district. The exceptions below are cities that sit inside a district with another name, so that
   Vapi shows Valsad district's register and Bhuj shows Kutch's instead of silently showing nothing. The page says "Valsad district" when it
   does, so a visitor is never told a district-wide figure belongs to the city alone. Source: Gujarat administrative districts. */
const DISTRICT_OF: Record<string, string> = {
  dholera: "Ahmedabad", // Dholera SIR, Ahmedabad district
  bhuj: "Kutch",
  gandhidham: "Kutch",
  kalol: "Gandhinagar", // the Kalol near Gandhinagar (Atlas point 23.245, 72.497), not Kalol in Panchmahal
  godhra: "Panchmahal",
  nadiad: "Kheda",
  palanpur: "Banaskantha",
  vapi: "Valsad",
};

/** District name (as the API spells it) for a city slug; the city's own name when it is a district of the same name. */
export function districtOfCity(slug: string, cityName: string): string {
  return DISTRICT_OF[slug] ?? cityName;
}

export const districtSlug = (district: string) => district.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
