/** LGD district codes (Gujarat) -> Atlas canonical district names (the API's /states/gujarat/districts). Boundary files join
 *  on this code, never on their own spelling ("Ahmadabad", "Banas Kantha", "Kachchh", "Mahesana", "Dohad" ...). Checked
 *  2026-11-26 against the Survey of India district file via NWDP (2025): 33 codes. Vav-Tharad (created 2 Oct 2025) has no
 *  polygon in that file; it lies inside Banaskantha (441), which is disclosed wherever the map is shown. */
export const GJ_DISTRICT_BY_LGD: Record<string, string> = {
  "438": "Ahmedabad", "439": "Amreli", "440": "Anand", "441": "Banaskantha", "442": "Bharuch", "443": "Bhavnagar", "444": "Dang",
  "445": "Dahod", "446": "Gandhinagar", "447": "Jamnagar", "448": "Junagadh", "449": "Kutch", "450": "Kheda", "451": "Mehsana",
  "452": "Narmada", "453": "Navsari", "454": "Panchmahal", "455": "Patan", "456": "Porbandar", "457": "Rajkot", "458": "Sabarkantha",
  "459": "Surat", "460": "Surendranagar", "461": "Vadodara", "462": "Valsad", "641": "Tapi", "668": "Chhota Udaipur",
  "669": "Mahisagar", "672": "Aravalli", "673": "Morbi", "674": "Devbhumi Dwarka", "675": "Gir Somnath", "676": "Botad",
};
/** Districts with no own polygon in the shipped file, and the polygon that contains them. */
export const GJ_DISTRICT_INSIDE: Record<string, string> = { "Vav-Tharad": "Banaskantha" };
export const GJ_DISTRICT_DISCLOSURE =
  "District boundaries: Survey of India file, May 2025 (33 districts). Vav-Tharad, created 2 Oct 2025, is not yet separate here and lies inside Banaskantha.";
