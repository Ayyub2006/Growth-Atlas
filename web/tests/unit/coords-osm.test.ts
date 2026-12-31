import { describe, expect, it } from "vitest";
import { AREA_TOWNS_REVIEWED, OSM_AREA_POINTS } from "@/lib/coords-osm";

// Exact-name OSM matching picked homonyms elsewhere in Gujarat (Codex 2026-11-26): every area point must be in Ahmedabad.
const urban = ([lon, lat]: [number, number]) => lon >= 72.4 && lon <= 72.75 && lat >= 22.9 && lat <= 23.2;
describe("Ahmedabad area points", () => {
  it("are inside the urban box or a reviewed district town", () => {
    const off = Object.entries(OSM_AREA_POINTS).filter(([n, p]) => !urban(p) && !AREA_TOWNS_REVIEWED.includes(n)).map(([n]) => n);
    expect(off).toEqual([]);
  });
  it("never carry the known homonyms (Koba 178 km, Navrangpura 71 km, Hebatpur 61 km away)", () => {
    for (const n of ["Koba", "Navrangpura", "Hebatpur"]) expect(OSM_AREA_POINTS[n] === undefined || urban(OSM_AREA_POINTS[n]), n).toBe(true);
  });
  it("keeps reviewed district towns within the district (under 40 km)", () => {
    for (const n of AREA_TOWNS_REVIEWED) {
      const p = OSM_AREA_POINTS[n];
      if (p) expect(Math.hypot((p[0] - 72.5714) * 102.1, (p[1] - 23.0225) * 110.6), n).toBeLessThan(40);
    }
  });
});

describe("area points are city-qualified", () => {
  it("an Ahmedabad area name in another city gets no point (never an Ahmedabad position under the wrong city)", async () => {
    const { areaPoint, areaPointsFor } = await import("@/lib/coords-osm");
    expect(areaPoint("Ahmedabad", "Paldi")).toBeDefined();
    expect(areaPoint("Surat", "Paldi")).toBeUndefined();
    expect(areaPoint("GIFT City", "Paldi")).toBeUndefined();
    expect(Object.keys(areaPointsFor("Jamnagar"))).toHaveLength(0); // no checked set: no points at all
    expect(Object.keys(areaPointsFor("Rajkot"))).toHaveLength(4); // its own checked set (SoI Rajkot polygon; Ghanteshwar added 2026-11-30)
    expect(Object.keys(areaPointsFor("Gandhinagar"))).toHaveLength(17); // 14 + Uvarsad, Sargasan, Zundal (2026-11-29)
    expect(Object.keys(areaPointsFor("Bhavnagar"))).toHaveLength(4); // + Fulsar 2026-11-30
    expect(Object.keys(areaPointsFor("Valsad"))).toHaveLength(9); // + Sarigam, Valsad Town 2026-11-30
    expect(Object.keys(areaPointsFor("Anand"))).toHaveLength(13);
    expect(areaPoint("GIFT City", "Kudasan")).toBeUndefined(); // GIFT City is its own city: never borrows Gandhinagar points
    expect(Object.keys(areaPointsFor("Vadodara"))).toHaveLength(24); // its own checked set (SoI Vadodara polygon); + Karjan, Nandesari, Savli, Waghodia 2026-11-30
    // Surat has its OWN checked set (18, inside the SoI Surat district polygon); it never borrows Ahmedabad's
    expect(Object.keys(areaPointsFor("Surat"))).toHaveLength(20); // + Magdalla, Olpad 2026-11-30
    expect(areaPoint("Surat", "Adajan")).toBeDefined();
    expect(Object.keys(areaPointsFor("Surat")).some((n) => n in areaPointsFor("Ahmedabad") && areaPointsFor("Ahmedabad")[n] === areaPointsFor("Surat")[n])).toBe(false);
  });
});

describe("Ahmedabad points added 2026-11-29 (Bopal, South Bopal, Navrangpura, Lal Darwaja)", () => {
  const added: Record<string, [number, number]> = { Bopal: [72.4672, 23.0334], "South Bopal": [72.4705, 23.0235], Navrangpura: [72.5643, 23.036], "Lal Darwaja": [72.5769, 23.0256] };
  it("carry exactly the verified coordinates and sit inside the 2016 ward frame (so each is a visible dot, not a 'beyond the outlines' link)", () => {
    for (const [n, [lon, lat]] of Object.entries(added)) {
      expect(OSM_AREA_POINTS[n], n).toEqual([lon, lat]);
      expect(lon, n).toBeGreaterThan(72.4493); expect(lon, n).toBeLessThan(72.7015); // ward extent lon
      expect(lat, n).toBeGreaterThan(22.9139); expect(lat, n).toBeLessThan(23.1405); // ward extent lat
    }
  });
  it("keeps unverified areas unplotted (no road, lake, station or landmark stood in for an area)", () => {
    for (const n of ["Shela", "Satellite", "Science City", "Ambli", "CG Road", "SG Highway", "Koba", "Hebatpur"]) expect(OSM_AREA_POINTS[n], n).toBeUndefined();
  });
});

describe("Ahmedabad-market points in Gandhinagar district (2026-11-29, second batch)", () => {
  it("Zundal is inside the 2016 ward frame (a dot); Sargasan is beyond it (a link), both at their OSM place points", () => {
    expect(OSM_AREA_POINTS.Zundal).toEqual([72.5821, 23.1354]);
    expect(OSM_AREA_POINTS.Sargasan).toEqual([72.615, 23.1844]);
    expect(OSM_AREA_POINTS.Zundal[1]).toBeLessThan(23.1405); // ward extent max lat
    expect(OSM_AREA_POINTS.Sargasan[1]).toBeGreaterThan(23.1405);
  });
});

describe("2026-11-29 point review for the other cities", () => {
  it("Uvarsad is a Gandhinagar point; Rajkot's Kankot and Kothariya stay withheld (their exact-name OSM villages lie in Morbi district)", async () => {
    const { areaPoint } = await import("@/lib/coords-osm");
    expect(areaPoint("Gandhinagar", "Uvarsad")).toEqual([72.5874, 23.2091]);
    expect(areaPoint("Gandhinagar", "Sargasan")).toEqual([72.615, 23.1844]); // also an Ahmedabad-market row (same coordinates)
    expect(areaPoint("Gandhinagar", "Zundal")).toEqual([72.5821, 23.1354]);
    expect(areaPoint("Rajkot", "Kankot")).toBeUndefined();
    expect(areaPoint("Rajkot", "Kothariya")).toBeUndefined();
  });

  it("ward-centre points (2026-11-30) lie inside the AMC 2016 ward of the same name", async () => {
    const wards = JSON.parse((await import("node:fs")).readFileSync("public/geo/ahmedabad-wards-2016.json", "utf8")).features as { properties: { ward: string }; geometry: { type: string; coordinates: number[][][] | number[][][][] } }[];
    const inRing = ([x, y]: number[], r: number[][]) => r.reduce((c, a, i) => { const b = r[i + 1]; return b && (a[1] > y) !== (b[1] > y) && x < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0] ? !c : c; }, false);
    const want: Record<string, string> = { Ghatlodia: "Ghatlodia", "Saijpur Bogha": "Saijpur Bogha", Kubernagar: "Kubernagr", Nikol: "Nikol", Bapunagar: "Bapunagar", Gomtipur: "Gomtipur", Odhav: "Odhav" };
    for (const [area, ward] of Object.entries(want)) {
      const f = wards.find((w) => w.properties.ward === ward)!;
      const polys = (f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : [f.geometry.coordinates]) as number[][][][];
      expect(polys.some((p) => inRing(OSM_AREA_POINTS[area], p[0])), area).toBe(true);
    }
  });
});
