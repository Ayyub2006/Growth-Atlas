// Map points for heat dots. Source: OpenStreetMap place points (ODbL, (c) OpenStreetMap contributors) read from the
// shipped Protomaps basemap gujarat-20261124.pmtiles (places layer: kind=locality for cities, neighbourhood/macrohood for
// Ahmedabad areas), extracted 2026-11-26 by exact name match, then GEOGRAPHICALLY CHECKED: an area point must lie in the
// Ahmedabad urban box (lon 72.40-72.75, lat 22.90-23.20) or be a reviewed district town (AREA_TOWNS_REVIEWED). Exact-name
// homonyms elsewhere in Gujarat (Koba, Navrangpura, Hebatpur) were withheld. Points, never boundaries; unmatched = no point.
export const OSM_CITY_POINTS: Record<string, [number, number]> = {"Ahmedabad": [72.5801, 23.0216], "Amreli": [71.2168, 21.6009], "Anand": [72.9626, 22.5585], "Bharuch": [72.9956, 21.7082], "Bhavnagar": [72.1417, 21.7719], "Bhuj": [69.6684, 23.2473], "Dahod": [74.2556, 22.836], "Dholera": [72.196, 22.2496], "Gandhidham": [70.1316, 23.0718], "Gandhinagar": [72.6492, 23.2234], "Godhra": [73.6245, 22.7784], "Jamnagar": [70.0554, 22.4732], "Junagadh": [70.4584, 21.5221], "Kalol": [72.4967, 23.2451], "Mehsana": [72.3869, 23.6014], "Morbi": [70.8347, 22.8176], "Nadiad": [72.8713, 22.6894], "Navsari": [72.9324, 20.9525], "Palanpur": [72.4366, 24.1709], "Patan": [72.1132, 23.8504], "Porbandar": [69.6111, 21.6408], "Rajkot": [70.8028, 22.3053], "Surat": [72.8318, 21.2094], "Surendranagar": [71.6484, 22.7233], "Vadodara": [73.1944, 22.2974], "Valsad": [72.9272, 20.6068], "Vapi": [72.9166, 20.3717]};
// 2026-11-29 additions (4, each also inside the Survey of India Ahmedabad district polygon and the 2016 ward frame; sourced per point):
//  Bopal [72.4672, 23.0334]: GeoNames IN populated place "Bopal", admin2 Ahmedabad (CC BY 4.0, IN.zip sha256 6bb7148d23be7fe6...).
//  Lal Darwaja [72.5769, 23.0256]: GeoNames IN populated place "Lal Darwaja", admin2 Ahmedabad; OSM's Lal Darwaja bus station lies ~150 m away.
//  South Bopal [72.4705, 23.0235]: OSM place=neighbourhood way "South Bopal" (way 574046220, centre), read 2026-11-29.
//  Navrangpura [72.5643, 23.0360]: OSM place=village node "Navrangpura" (node 1868642126) in the Ahmedabad urban box, read 2026-11-29; the earlier
//   homonym 71 km away stays withheld. Exact name or alias only; roads, lakes, stations and landmarks are not area points (Shela, Satellite,
//   Science City, CG Road ... stay unplotted until a place point exists). Koba (Gandhinagar district) and Hebatpur stay withheld.
// 2026-11-29 (second batch, 2): OSM place=suburb ways, centre, read 2026-11-29 from the Overpass API (ODbL): Zundal [72.5821, 23.1354] (way 993784184) and
//  Sargasan [72.615, 23.1844] (way 339747755). Both lie in the Survey of India GANDHINAGAR district polygon, like Adalaj and Bhat: they are Ahmedabad-market
//  table areas (source listings file them under Ahmedabad), kept here as Ahmedabad-market points until the taxonomy review. Zundal falls inside the 2016
//  ward frame (a dot); Sargasan lies beyond it (a link under the map). Koba (also Gandhinagar district) stays withheld: its only match was a train stop.
// 2026-11-30 (third batch, 7): AMC ward centroids. OSM/GeoNames hold no place point under these exact names (only roads, lakes, stations, parks), so each
//  area takes the centre of the Ahmedabad Municipal Corporation ward of the SAME name in public/geo/ahmedabad-wards-2016.json (area-weighted centroid of the
//  largest ring, verified inside it): Ghatlodia (ward 7), Saijpur Bogha (13), Kubernagar (14, ward spelled "Kubernagr"), Nikol (24), Bapunagar (26),
//  Gomtipur (38), Odhav (40). A ward centre, not a surveyed landmark: it sits within the ward, which is as precise as the claim. Cross-checked against OSM
//  features of the same name (Bapunagar police station, Odhav industrial estate, Kubernagar garden): all within ~1.2 km.
export const OSM_AREA_POINTS: Record<string, [number, number]> = {"Adalaj": [72.5822, 23.1647], "Ambawadi": [72.5491, 23.0226], "Asarwa": [72.6088, 23.0472], "Bapunagar": [72.631, 23.0324], "Bavla": [72.3683, 22.8278], "Bhat": [72.6329, 23.1027], "Bodakdev": [72.5173, 23.0446], "Bopal": [72.4672, 23.0334], "Chandkheda": [72.5811, 23.1101], "Chenpur": [72.5609, 23.1026], "Dholka": [72.4411, 22.7265], "Gandhinagar": [72.6492, 23.2234], "Ghatlodia": [72.5454, 23.0697], "Ghuma": [72.4506, 23.0295], "Gomtipur": [72.6174, 23.0189], "Gota": [72.5408, 23.101], "Isanpur": [72.6013, 22.9811], "Jivraj Park": [72.5365, 23.0063], "Jodhpur": [72.5204, 23.0169], "Juhapura": [72.5231, 23.0056], "Kalol": [72.4967, 23.2451], "Kankaria": [72.5941, 23.0018], "Khokhra": [72.6186, 23.0008], "Kubernagar": [72.6346, 23.0695], "Lal Darwaja": [72.5769, 23.0256], "Lapkaman": [72.4981, 23.1288], "Makarba": [72.5043, 22.9963], "Maninagar": [72.6067, 22.9977], "Memnagar": [72.5329, 23.0531], "Naranpura": [72.5509, 23.0567], "Naroda": [72.6508, 23.0733], "Navrangpura": [72.5643, 23.036], "Nikol": [72.6711, 23.0479], "Nirnay Nagar": [72.5524, 23.0698], "Odhav": [72.6612, 23.0233], "Paldi": [72.5635, 23.0146], "Prahlad Nagar": [72.5093, 23.0114], "Ranip": [72.5764, 23.0766], "Sabarmati": [72.5876, 23.084], "Saijpur Bogha": [72.6392, 23.0608], "Sanand": [72.3826, 22.9925], "Sargasan": [72.615, 23.1844], "Sarkhej": [72.5008, 22.9834], "Shahibaug": [72.5966, 23.0556], "Shilaj": [72.4721, 23.0544], "Sola": [72.5111, 23.0692], "South Bopal": [72.4705, 23.0235], "Thaltej": [72.5117, 23.0485], "Tragad": [72.5587, 23.1284], "Usmanpura": [72.5673, 23.0495], "Vasna": [72.5472, 23.002], "Vastral": [72.6624, 22.9949], "Vastrapur": [72.529, 23.0401], "Vejalpur": [72.5208, 23.0069], "Zundal": [72.5821, 23.1354]};
// 2026-11-30: 10 more district-market area points (Surat 2, Vadodara 4, Rajkot 1, Bhavnagar 1, Valsad 2): GeoNames IN populated places (CC BY 4.0, IN.zip fetched
//  2026-11-30, sha256 7ab620bc98f4...), area name equal to the place name or one of its Latin alternate names by the shared name matcher (exact or folded spelling),
//  exactly ONE such place inside the Survey of India polygon of the area's district (places within 1.5 km counted once). Ambiguous names (Vadodara: 1) and Rajkot Kothariya (earlier review: its exact-name villages lie in Morbi district) and areas with no
//  such place (Surat 47, Vadodara 42, Rajkot 35 ...) stay unplaced: listed in the table, never given an invented position.
export const AREA_TOWNS_REVIEWED = ["Bavla", "Dholka", "Gandhinagar", "Kalol", "Sanand"]; // outside the urban box, positions reviewed
// Gujarat city pages with no checked point in the basemap places (never given invented coordinates): listed, not plotted.
export const CITY_PAGES_WITHOUT_POINT = ["GIFT City"];
/** Surat district-market area points (2026-11-27): exact name or register alias (platform/seeds/gazetteer/surat.yaml) matched
 *  among OpenStreetMap place points (locality/neighbourhood, same shipped basemap) and GeoNames IN populated places
 *  (CC BY 4.0, IN.zip sha256 6bb7148d23be7fe6...), inside the Surat box (lon 72.62-72.98, lat 21.05-21.32) AND inside the
 *  Survey of India Surat district polygon: 18/18 kept. Gazetteer areas without a checked point are listed, never placed.
 *  Some points (Kamrej, Palsana, Kathor, Chalthan, Hazira) lie beyond Surat Municipal Corporation limits: district market. */
export const SURAT_AREA_POINTS: Record<string, [number, number]> = {"Adajan": [72.7936, 21.198], "Amroli": [72.8388, 21.2508], "Athwa": [72.7935, 21.173], "Bhestan": [72.858, 21.1239], "Chalthan": [72.961, 21.1546], "Dindoli": [72.8725, 21.1523], "Dumas": [72.7126, 21.0879], "Hazira": [72.6466, 21.0956], "Ichchhapor": [72.7365, 21.1931], "Kamrej": [72.9483, 21.2798], "Kathor": [72.9404, 21.2885], "Kosad": [72.8628, 21.2542], "Laskana": [72.9266, 21.2494], "Magdalla": [72.75, 21.1], "Olpad": [72.7516, 21.3365], "Palsana": [72.978, 21.0859], "Rander": [72.7954, 21.2218], "Sachin": [72.8805, 21.0853], "Udhna": [72.8398, 21.1651], "Utran": [72.8667, 21.2333]};
/** Points are city-scoped (names alone are not unique across cities): a city with no checked set gets no point,
 *  so its areas show as "location unverified" until city-specific points are checked. */
/** Vadodara district-market area points (2026-11-27): same method as Surat (OSM places + GeoNames IN, exact name or register
 *  alias from platform/seeds/gazetteer/vadodara.yaml, inside the box lon 72.95-73.40 lat 22.10-22.50 AND inside the SoI
 *  Vadodara district polygon): 20/20 kept. Padra, Por, Asoj and others lie beyond VMC limits: district market. */
export const VADODARA_AREA_POINTS: Record<string, [number, number]> = {"Alkapuri": [73.1757, 22.3102], "Asoj": [73.3921, 22.4643], "Bajwa": [73.1406, 22.3681], "Bhayli": [73.127, 22.2905], "Chapad": [73.1484, 22.2354], "Chhani": [73.1694, 22.3608], "Ellora Park": [73.1574, 22.3188], "Gorwa": [73.1486, 22.3355], "Gotri": [73.1388, 22.3142], "Jambuva": [73.1866, 22.217], "Karjan": [73.1181, 22.0467], "Koyali": [73.114, 22.3582], "Manjalpur": [73.1911, 22.2721], "Nandesari": [73.0952, 22.4062], "Padra": [73.0855, 22.2412], "Por": [73.1873, 22.1376], "Pratapnagar": [73.2147, 22.2826], "Ranoli": [73.1354, 22.4007], "Savli": [73.2232, 22.5619], "Sokhda": [73.1675, 22.4229], "Tandalja": [73.15, 22.2868], "Tarsali": [73.2167, 22.2563], "Undera": [73.1331, 22.3483], "Waghodia": [73.4002, 22.3051]};
/** Rajkot district-market area points (2026-11-27): same method (OSM places + GeoNames IN, exact name or register alias from
 *  platform/seeds/gazetteer/rajkot.yaml, inside the SoI Rajkot district polygon): 3 kept of 40 areas. Most Rajkot areas are
 *  road-named (University Road, Kalawad Road) or have no place point in the basemap, so they are listed, never placed.
 *  Taluka/revenue-division labels (Rajkot East/West/South, Gondal, Upleta ...) are not areas (rajkot.nic.in subdivision page). */
export const RAJKOT_AREA_POINTS: Record<string, [number, number]> = {"Gavridad": [70.793, 22.3963], "Ghanteshwar": [70.753, 22.3364], "Lodhika": [70.6322, 22.1328], "Munjka": [70.7397, 22.2877]};
/** Gandhinagar district-market area points (2026-11-27): same method, inside the SoI Gandhinagar district polygon, 14 of 24 areas
 *  (villages and the two numbered sectors an address names). GIFT City is its own city (gift_city.yaml, 21 projects) and is not
 *  here; Adalaj, Bhat, Kalol and Gandhinagar stay Ahmedabad-market areas until the taxonomy review (backlog 20). Kalol, Dehgam
 *  and Mansa talukas lie beyond Gandhinagar city: district market. No sector polygons are drawn or guessed. */
// 2026-11-29: Uvarsad [72.5874, 23.2091] added (OSM place=village way 997945867, centre, Overpass read 2026-11-29, ODbL; inside the Survey of India Gandhinagar
//  district polygon). Sargasan and Zundal (OSM place=suburb ways, see the Ahmedabad note above) are also rows of the Gandhinagar market and lie inside the same
//  Gandhinagar polygon, so they are placed here too. Rajkot candidates Kankot and Kothariya matched exact OSM village names but lie inside the Survey of India MORBI polygon: withheld.
export const GANDHINAGAR_AREA_POINTS: Record<string, [number, number]> = {"Chiloda": [72.6616, 23.1027], "Dhanap": [72.7531, 23.2611], "Khoraj": [72.5544, 23.1491], "Koba": [72.6399, 23.1505], "Kudasan": [72.6234, 23.1704], "Lekawada": [72.6942, 23.2635], "Mahudi": [72.7855, 23.4936], "Palaj": [72.7013, 23.2211], "Pethapur": [72.6739, 23.2631], "Randheja": [72.6381, 23.2917], "Santej": [72.4742, 23.1082], "Sargasan": [72.615, 23.1844], "Sector 26": [72.6406, 23.2543], "Sector 6": [72.6356, 23.2152], "Uvarsad": [72.5874, 23.2091], "Vavol": [72.6209, 23.2252], "Zundal": [72.5821, 23.1354]};
/** Bhavnagar district-market area points (2026-11-27): same method, inside the SoI Bhavnagar district polygon: 3 of 33 areas.
 *  The 11 talukas (Bhavnagar City, Bhavnagar Rural, Ghogha, Talaja, Mahuva, Jesar, Sihor, Umarala, Vallabhipur, Palitana, Gariyadhar) are administrative
 *  context (bhavnagar.nic.in), never areas; district towns are not areas unless explicit addresses and a checked point support them. */
export const BHAVNAGAR_AREA_POINTS: Record<string, [number, number]> = {"Adhewada": [72.1573, 21.7199], "Fulsar": [72.0331, 21.2808], "Sidsar": [72.1112, 21.7189], "Vartej": [72.0645, 21.7397]};
/** Valsad district-market area points (2026-11-27): same method, inside the SoI Valsad district polygon: 7 of 23 areas. Vapi, Pardi,
 *  Umbergaon and Dharampur are district towns, not Valsad city; taluka labels are never areas. */
export const VALSAD_AREA_POINTS: Record<string, [number, number]> = {"Atul": [72.9295, 20.5468], "Bhilad": [72.8814, 20.2754], "Dharampur": [73.1741, 20.5361], "Dungri": [72.9485, 20.69], "Pardi": [72.941, 20.5116], "Sarigam": [72.8503, 20.2885], "Tithal": [72.9042, 20.5892], "Valsad Town": [72.9343, 20.6101], "Vapi": [72.9166, 20.3716]};
/** Anand district-market area points (2026-11-27): same method, inside the SoI Anand district polygon: 13 of 20 areas (a same-named
 *  Vaso point outside the district was dropped by the polygon check). Umreth, Borsad and Sojitra are district towns, not Anand city. */
export const ANAND_AREA_POINTS: Record<string, [number, number]> = {"Bakrol": [72.9111, 22.5643], "Boriavi": [72.9325, 22.6098], "Borsad": [72.9053, 22.4094], "Gana": [72.9145, 22.5067], "Karamsad": [72.9049, 22.5416], "Lambhvel": [72.933, 22.5841], "Mogri": [72.9322, 22.5276], "Napad": [72.9778, 22.4815], "Ode": [73.1176, 22.6215], "Sarsa": [73.0668, 22.546], "Sojitra": [72.7193, 22.5391], "Umreth": [73.115, 22.6991], "Vallabh Vidyanagar": [72.9301, 22.5516]};
const AREA_POINTS_BY_CITY: Record<string, Record<string, [number, number]>> = { Ahmedabad: OSM_AREA_POINTS, Surat: SURAT_AREA_POINTS, Vadodara: VADODARA_AREA_POINTS, Rajkot: RAJKOT_AREA_POINTS, Gandhinagar: GANDHINAGAR_AREA_POINTS, Bhavnagar: BHAVNAGAR_AREA_POINTS, Valsad: VALSAD_AREA_POINTS, Anand: ANAND_AREA_POINTS };
export const AREA_POINT_CITIES = Object.keys(AREA_POINTS_BY_CITY);
export function areaPoint(cityName: string, area: string): [number, number] | undefined {
  return AREA_POINTS_BY_CITY[cityName]?.[area];
}
export const areaPointsFor = (cityName: string): Record<string, [number, number]> => AREA_POINTS_BY_CITY[cityName] ?? {};
