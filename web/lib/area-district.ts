/** Areas listed under a city's MARKET pages that lie in another district administratively (Third Eye point-in-polygon
 *  check of the OSM points against the Survey of India district polygons, 2026-11-27, plus official lists). Shown as a
 *  plain note; no URL, data or parent is moved until the taxonomy review (backlog 20) decides. */
export type DistrictNote = { district: string; source: string; sourceUrl: string };

const BHARATNET = "https://bharatnet.gujarat.gov.in/GFGNL_enhance/static/src/img/1551104979_Phase-1_GP_List.pdf";
const GNR = "https://gandhinagar.nic.in/about-district/";
const SOI_DISTRICTS = "https://nwdp.nwic.gov.in/dataset/district-boundary"; // the Survey of India district boundary dataset the point check used (web/public/geo/PROVENANCE.json)

const OUTSIDE: Record<string, Record<string, DistrictNote>> = {
  Ahmedabad: {
    Adalaj: { district: "Gandhinagar", source: "Gujarat BharatNet gram panchayat list", sourceUrl: BHARATNET },
    Bhat: { district: "Gandhinagar", source: "Gujarat BharatNet gram panchayat list", sourceUrl: BHARATNET },
    Gandhinagar: { district: "Gandhinagar", source: "Gandhinagar district website", sourceUrl: GNR },
    Kalol: { district: "Gandhinagar", source: "Gandhinagar district website (Kalol taluka)", sourceUrl: GNR },
    Sargasan: { district: "Gandhinagar", source: "Gujarat BharatNet gram panchayat list (Gandhinagar, Gandhinagar, Sargasan)", sourceUrl: BHARATNET },
    // Zundal: the OSM place point lies inside the Survey of India Gandhinagar district polygon (our point-in-polygon check, 2026-11-29); the BharatNet list
    // shows a "Jundal" gram panchayat under Gandhinagar, which is probably the same village but is a different spelling, so it is cited as context, not as proof.
    Zundal: { district: "Gandhinagar", source: "Survey of India district boundary dataset (point check); the BharatNet gram panchayat list shows a Jundal GP in Gandhinagar", sourceUrl: SOI_DISTRICTS },
  },
};

export const districtNote = (city: string, area: string): DistrictNote | null => OUTSIDE[city]?.[area] ?? null;
