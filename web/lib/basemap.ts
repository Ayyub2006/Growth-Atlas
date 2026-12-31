// Self-hosted basemap: Protomaps layers over /tiles/basemap.pmtiles (our own origin), restyled to the
// DESIGN.md tokens. Nothing here names a third-party host; the CSP stays 'self'.
import { layers, namedFlavor, type Flavor } from "@protomaps/basemaps";
import type { StyleSpecification } from "maplibre-gl";

export const BASEMAP_PATH = "/tiles/basemap.pmtiles";
export const ATTRIBUTION = "© OpenStreetMap contributors · Protomaps";
export const BOUNDARY_CREDIT = "Boundary source being verified";

type Theme = "light" | "dark";

/** Token-derived overrides on the stock flavour: calm greens and greys, one teal accent for water. */
export function flavorFor(theme: Theme): Flavor {
  const base = namedFlavor(theme);
  if (theme === "light") {
    return {
      ...base,
      background: "#e7ecea", earth: "#f2f5f4", water: "#c5dad8", buildings: "#dfe5e2",
      park_a: "#e1ebe6", park_b: "#e1ebe6", wood_a: "#d9e6e0", wood_b: "#d9e6e0",
      major: "#ffffff", highway: "#ffffff", minor_a: "#ffffff", minor_b: "#ffffff", other: "#ffffff",
      boundaries: "#46524f", city_label: "#16201e", city_label_halo: "#f2f5f4",
      subplace_label: "#46524f", subplace_label_halo: "#f2f5f4", state_label: "#46524f", state_label_halo: "#f2f5f4",
      roads_label_major: "#46524f", roads_label_major_halo: "#f2f5f4", roads_label_minor: "#46524f", roads_label_minor_halo: "#f2f5f4",
      ocean_label: "#2c7f78",
    };
  }
  return {
    ...base,
    background: "#162120", earth: "#0e1514", water: "#16302f", buildings: "#1d2c2a",
    park_a: "#13211f", park_b: "#13211f", wood_a: "#13211f", wood_b: "#13211f",
    major: "#2c3b39", highway: "#2c3b39", minor_a: "#233130", minor_b: "#233130", other: "#233130",
    boundaries: "#a9b8b4", city_label: "#e7eeec", city_label_halo: "#0e1514",
    subplace_label: "#a9b8b4", subplace_label_halo: "#0e1514", state_label: "#a9b8b4", state_label_halo: "#0e1514",
    roads_label_major: "#a9b8b4", roads_label_major_halo: "#0e1514", roads_label_minor: "#a9b8b4", roads_label_minor_halo: "#0e1514",
    ocean_label: "#5cc1b4",
  };
}

export function basemapStyle(origin: string, theme: Theme, withTiles: boolean): StyleSpecification {
  const bg = theme === "dark" ? "#162120" : "#e7ecea";
  const style: StyleSpecification = {
    version: 8,
    sources: {},
    layers: [{ id: "bg", type: "background", paint: { "background-color": bg } }],
  };
  if (withTiles) {
    // Only attach glyphs/sprites when Protomaps tiles are present (the boundary-only fallback has no symbol layers).
    style.glyphs = `${origin}/map-assets/fonts/{fontstack}/{range}.pbf`;
    style.sprite = `${origin}/map-assets/sprites/v4/${theme}`;
    style.sources.protomaps = { type: "vector", url: `pmtiles://${origin}${BASEMAP_PATH}`, attribution: ATTRIBUTION };
    style.layers.push(...(layers("protomaps", flavorFor(theme), { lang: "en" }) as StyleSpecification["layers"]));
  }
  return style;
}
