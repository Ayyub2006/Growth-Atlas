"use client";
import type { Map as MlMap, Marker } from "maplibre-gl";
import { Info, MapPin } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ATTRIBUTION, BOUNDARY_CREDIT, BASEMAP_PATH, basemapStyle } from "@/lib/basemap";
import { SHIPPED_GEO_URLS } from "@/lib/geo-shipped";

import { sameSitePath } from "@/lib/safe-href";

export type MapPoint = { name: string; lng: number; lat: number; bin?: number; accent?: boolean; r?: number; tip: string; href?: string };
export type MapPin = { name: string; lng: number; lat: number; count: number; bin: number; tip: string };
export type Fill = { bin: number | null; tip: string; href?: string };
export type Polygons = { url: string; kind: "states" | "districts" | "wards"; fills?: Record<string, Fill>; highlight?: string; plain?: boolean; choropleth?: boolean; credit?: string; context?: boolean };

type Props = {
  label: string;
  center: [number, number];
  zoom: number;
  basemap?: boolean;
  polygons?: Polygons;
  points?: MapPoint[];
  pins?: MapPin[];
  visiblePins?: Set<string>;
  previewNode?: ReactNode; // server-rendered static preview, shown until the interactive map has drawn
  hot?: string | null;
  onHot?: (name: string | null) => void;
  focus?: { lng: number; lat: number; zoom: number; tip: string; n: number } | null;
  attribution?: string;
  fitToPoints?: boolean;
  bbox?: [[number, number], [number, number]]; // open framed on this box (e.g. all of India), phone-aware padding // open framed on every point (padding for phones), instead of the fixed center/zoom
};

const SCALE = ["--s1", "--s2", "--s3", "--s4", "--s5"];
/** A theme token as a colour MapLibre can parse. The Astryx theme defines tokens with light-dark() / color-mix(), which MapLibre
 *  cannot read ("Could not parse color"), so such values are resolved by the browser (a probe element) and flattened to rgb()
 *  through a 1x1 canvas. Plain values (hex, rgb, numbers, "none") pass through unchanged. */
const NEEDS_RESOLVE = /light-dark\(|color-mix\(|var\(/;
let probeCtx: CanvasRenderingContext2D | null = null;
const css = (n: string) => {
  const raw = getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  if (!NEEDS_RESOLVE.test(raw)) return raw;
  const el = document.createElement("span");
  el.style.cssText = `position:absolute;visibility:hidden;color:var(${n})`;
  document.body.appendChild(el);
  const resolved = getComputedStyle(el).color;
  el.remove();
  probeCtx ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  if (!probeCtx) return resolved;
  probeCtx.clearRect(0, 0, 1, 1);
  probeCtx.fillStyle = "#000";
  probeCtx.fillStyle = resolved;
  probeCtx.fillRect(0, 0, 1, 1);
  const [r, g, b, a] = probeCtx.getImageData(0, 0, 1, 1).data;
  return `rgba(${r},${g},${b},${+(a / 255).toFixed(3)})`;
};
const scaleColor = (i: number) => css(SCALE[Math.max(0, Math.min(4, i))]);

/** The boundary file, or null when it is missing, not JSON, or has no usable polygon features (the map then still finishes
 *  loading, says boundaries are unavailable, and the page's table keeps every link). */
async function loadPolygons(url: string): Promise<GeoJSON.FeatureCollection | null> {
  try {
    const r = await fetch(url, { signal: AbortSignal.timeout(10_000) }); // a stalled file must not block the points
    if (!r.ok) return null;
    const fc = await r.json();
    const ok = Array.isArray(fc?.features) && fc.features.length > 0 &&
      fc.features.every((f: { geometry?: { type?: string }; properties?: unknown }) => f && f.properties && /Polygon$/.test(f.geometry?.type ?? ""));
    return ok ? fc : null;
  } catch {
    return null;
  }
}

const polygonsShipped = (p: Polygons) => SHIPPED_GEO_URLS.includes(p.url);

/** Popup text plus an optional internal link, built as DOM nodes (never HTML from names). Only same-site paths are linked. */
function popupNode(tip: string, href: string): HTMLElement {
  const box = document.createElement("div");
  box.textContent = tip;
  const safe = sameSitePath(href, location.origin);
  if (safe) {
    const a = document.createElement("a");
    a.href = safe;
    a.textContent = "Open page";
    a.style.cssText = "display:block;margin-top:6px;font-weight:600";
    box.appendChild(a);
  }
  return box;
}

/** White or near-black, whichever reads better on this fill (WCAG contrast). */
function bestText(fill: string): string {
  const c = document.createElement("canvas").getContext("2d")!;
  c.fillStyle = fill;
  const hex = c.fillStyle as string;
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  const L = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return 1.05 / (L + 0.05) >= (L + 0.05) / 0.062 ? "#ffffff" : "#06201d";
}

function hatchImage(): ImageData {
  const c = document.createElement("canvas");
  c.width = c.height = 8;
  const x = c.getContext("2d")!;
  x.fillStyle = css("--pv-none-bg") || css("--nomap");  // same "none yet" hatch as the static preview and legend
  x.fillRect(0, 0, 8, 8);
  x.strokeStyle = css("--pv-none-line") || css("--hatch");
  x.lineWidth = 1.2;
  x.beginPath();
  x.moveTo(-1, 9); x.lineTo(9, -1); x.moveTo(-1, 1); x.lineTo(1, -1); x.moveTo(7, 9); x.lineTo(9, 7);
  x.stroke();
  return x.getImageData(0, 0, 8, 8);
}

function useResolvedTheme(): string {
  const [theme, setTheme] = useState("light");
  useEffect(() => {
    const read = () => {
      const t = document.documentElement.dataset.theme;
      setTheme(t ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
    };
    read();
    const mo = new MutationObserver(read);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => mo.disconnect();
  }, []);
  return theme;
}

export default function MapView(props: Props) {
  const { label, center, zoom, basemap, polygons, points, pins, visiblePins, focus, hot, onHot, previewNode, fitToPoints, bbox } = props;
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MlMap | null>(null);
  const markers = useRef<{ name: string; el: HTMLElement; mk: Marker }[]>([]);
  const [down, setDown] = useState(false);
  const [polyDown, setPolyDown] = useState(false);
  const [polysOk, setPolysOk] = useState(false); // boundaries actually drawn in this load (drives the boundary credit) // boundary file failed: the map shows without shapes and says so
  const [tiles, setTiles] = useState<"pending" | "pmtiles" | "none">("pending"); // "none" only after a real attempt
  const loadBtn = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false); // keyboard focus was on "Load interactive map" when it was replaced by the map
  const [go, setGo] = useState(false); // the visitor has interacted (or asked): only then is the heavy map code fetched
  const [near, setNear] = useState(false); // the map code and tiles load only when the map nears the viewport
  const [ready, setReady] = useState(false); // the interactive map has drawn; the static preview steps aside
  const [drawn, setDrawn] = useState(false); // the street basemap actually loaded
  const onHotRef = useRef(onHot);
  onHotRef.current = onHot;
  const theme = useResolvedTheme();

  useEffect(() => {
    if (go) return;
    const wake = () => setGo(true);
    const events = ["pointerdown", "pointermove", "touchstart", "keydown", "wheel", "scroll"] as const;
    events.forEach((e) => window.addEventListener(e, wake, { once: true, passive: true }));
    return () => events.forEach((e) => window.removeEventListener(e, wake));
  }, [go]);

  const downNote = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!refocus.current) return;
    // keep a keyboard user's place when "Load interactive map" is replaced: focus moves into the map, or onto the unavailable notice
    if (ready) { refocus.current = false; box.current?.focus(); }
    else if (down) { refocus.current = false; downNote.current?.focus(); }
  }, [ready, down]);

  useEffect(() => {
    const el = box.current;
    if (!el || near) return;
    if (typeof IntersectionObserver === "undefined") {
      // No IntersectionObserver: never flip near=true for a hidden (0px) box, which the 0px guard would undo at once (a tight
      // retry loop). Load when the box has width: watch it with ResizeObserver, else re-check on the events that can reveal
      // it (a radio/select change, a hash jump, a resize). Bounded: no polling.
      // ponytail: with NEITHER observer, a box revealed by anything other than change/hashchange/resize (a <details> toggle,
      // a click-driven class) never loads. Accepted: MapLibre itself needs ResizeObserver, so it cannot draw there anyway.
      // Upgrade path: a MutationObserver on the nearest hidden ancestor if a no-RO browser ever matters.
      const wide = () => el.clientWidth > 0 && (setNear(true), true);
      if (wide()) return;
      if (typeof ResizeObserver !== "undefined") { const ro = new ResizeObserver(() => { if (wide()) ro.disconnect(); }); ro.observe(el); return () => ro.disconnect(); }
      const evs = ["change", "hashchange", "resize"] as const;
      const check = () => requestAnimationFrame(() => { wide(); }); // after the CSS has applied the change
      evs.forEach((e) => window.addEventListener(e, check));
      return () => evs.forEach((e) => window.removeEventListener(e, check));
    }
    const io = new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting && e.boundingClientRect.width > 0)) { setNear(true); io.disconnect(); } }, { rootMargin: "200px" }); // a hidden (display:none) container has no width: not near
    io.observe(el);
    return () => io.disconnect();
  }, [near]);

  useEffect(() => {
    if (!near || !go) return;
    let cancelled = false;
    if (box.current) box.current.dataset.attempts = String(Number(box.current.dataset.attempts ?? 0) + 1); // QA hook: load attempts (never reset)
    setDown(false);
    for (const k of ["ready", "polys", "inView", "points"]) delete box.current?.dataset[k]; // QA hooks describe THIS attempt only
    setPolyDown(false); // a new load attempt starts clean: a past boundary failure must not outlive a successful retry
    setPolysOk(false);
    setDrawn(false);
    setReady(false);
    (async () => {
      const el = box.current;
      if (!el) return;
      let ml: typeof import("maplibre-gl");
      try {
        // @ts-expect-error CSS side-effect import, loaded with the map chunk only
        await import("maplibre-gl/dist/maplibre-gl.css");
        ml = await import("maplibre-gl");
      } catch {
        if (!cancelled) { refocus.current = document.activeElement === loadBtn.current; setDown(true); }
        return;
      }
      if (cancelled) return;
      let m: MlMap;
      let haveTiles = false;
      try {
        // The street basemap is optional: without the .pmtiles file the boundary layers draw alone.
        if (basemap) {
          try {
            haveTiles = (await fetch(BASEMAP_PATH, { method: "HEAD" })).ok;
          } catch {
            haveTiles = false;
          }
          if (cancelled) return;
          if (haveTiles) {
            const { Protocol } = await import("pmtiles");
            if (!(window as unknown as { __pmtiles?: boolean }).__pmtiles) {
              ml.addProtocol("pmtiles", new Protocol().tile);
              (window as unknown as { __pmtiles?: boolean }).__pmtiles = true;
            }
          }
        }
        if (cancelled) return; // unmounted or theme-switched while pmtiles loaded: never create an orphan map (WebGL leak)
        // Hidden while loading (e.g. the home map switch moved to the other panel): never create a 0px map (the bbox fit is
        // lost). Re-arm the observer instead; it only fires once the container has width again.
        if (!el.clientWidth) { setNear(false); return; }
        setTiles(haveTiles ? "pmtiles" : "none");
        m = new ml.Map({
          container: el,
          style: basemapStyle(location.origin, theme === "dark" ? "dark" : "light", haveTiles),
          center,
          zoom,
          ...(bbox ? { bounds: bbox, fitBoundsOptions: { padding: el.clientWidth < 520 ? 8 : 24 } } : {}),
          ...(fitToPoints && points && points.length > 1
            ? {
                bounds: [
                  [Math.min(...points.map((p) => p.lng)), Math.min(...points.map((p) => p.lat))],
                  [Math.max(...points.map((p) => p.lng)), Math.max(...points.map((p) => p.lat))],
                ] as [[number, number], [number, number]],
                fitBoundsOptions: { padding: el.clientWidth < 520 ? 28 : 56, maxZoom: 11.5 },
              }
            : {}),
          attributionControl: false,
          dragRotate: false,
          cooperativeGestures: true,
          fadeDuration: 0,
        });
        m.addControl(new ml.NavigationControl({ showCompass: false }), "top-left");
        m.touchZoomRotate.disableRotation();
        if (haveTiles) {
          m.on("sourcedata", (e) => { if (e.sourceId === "protomaps" && e.isSourceLoaded) setDrawn(true); });
          m.on("error", (e) => { if ((e as { sourceId?: string }).sourceId === "protomaps") setDrawn(false); });
        }
      } catch {
        if (!cancelled) { refocus.current = document.activeElement === loadBtn.current; setDown(true); } // no WebGL: the list beside the map carries the same data
        return;
      }
      mapRef.current = m;
      m.on("load", async () => {
       try {
        if (cancelled) return;
        if (polygons && polygonsShipped(polygons)) { // each level ships on its own proof (lib/geo-shipped.ts)
          const fc = await loadPolygons(polygons.url);
          if (cancelled) return;
          if (!fc) { el.dataset.polys = "failed"; setPolyDown(true); } else {
          if (!m.hasImage("hatch")) m.addImage("hatch", hatchImage(), { pixelRatio: 1 });
          const key = polygons.kind === "states" ? "name" : polygons.kind === "wards" ? "ward" : "district";
          const feats = (fc.features as (GeoJSON.Feature & { properties: Record<string, string> })[]).filter((f) => f.properties[key]).map((f) => {
            const name = f.properties[key];
            const fill = polygons.fills?.[name];
            const has = fill && fill.bin != null ? 1 : 0;
            return { ...f, properties: { ...f.properties, has, col: has ? scaleColor(fill!.bin!) : "#000", href: fill?.href ?? "", tip: fill ? fill.tip : polygons.context ? f.properties.tip ?? name : `${name}: no records in this export (coverage unknown)` } };
          });
          m.addSource("poly", { type: "geojson", data: { ...fc, features: feats } });
          el.dataset.polys = String(feats.length); // QA hook: polygons actually drawn
          setPolysOk(true);
          if (polygons.context) { // context outlines (e.g. 2016 wards): no metric, no link, hover names the unit
            m.addLayer({ id: "p-ctx", type: "fill", source: "poly", paint: { "fill-color": css("--accent"), "fill-opacity": 0.04 } });
            const hover = new ml.Popup({ closeButton: false, closeOnClick: false, offset: 8, maxWidth: "260px" });
            m.on("mousemove", "p-ctx", (e) => {
              // over a dot inside this ward: the dot's tooltip wins, and this one must go (mouseleave never fires: the dot is inside)
              if (m.getLayer("pts") && m.queryRenderedFeatures(e.point, { layers: ["pts"] }).length) { hover.remove(); return; }
              const f = e.features?.[0]; if (f) hover.setLngLat(e.lngLat).setText(String(f.properties.tip)).addTo(m);
            });
            m.on("mouseleave", "p-ctx", () => hover.remove());
          } else if (polygons.choropleth) { // JobLens-style: one numeric metric in five labelled bins, neutral fill for none, every shape links
            // "none" is a HATCH, never a flat tint that can pass for the lowest bin (Fable 2026-11-26: 1.004 contrast in light)
            m.addLayer({ id: "p-none", type: "fill", source: "poly", filter: ["==", ["get", "has"], 0], paint: { "fill-pattern": "hatch" } });
            m.addLayer({ id: "p-fill", type: "fill", source: "poly", paint: { "fill-color": ["case", ["==", ["get", "has"], 1], ["get", "col"], "#000"], "fill-opacity": ["case", ["==", ["get", "has"], 1], 0.95, 0] } });
            const hover = new ml.Popup({ closeButton: false, closeOnClick: false, offset: 8, maxWidth: "260px" });
            m.on("mousemove", "p-fill", (e) => {
              if (m.getLayer("pts") && m.queryRenderedFeatures(e.point, { layers: ["pts"] }).length) { hover.remove(); return; } // a dot's own tooltip wins
              const f = e.features?.[0];
              m.getCanvas().style.cursor = f?.properties.href ? "pointer" : "";
              if (f) hover.setLngLat(e.lngLat).setText(String(f.properties.tip)).addTo(m);
            });
            m.on("mouseleave", "p-fill", () => { m.getCanvas().style.cursor = ""; hover.remove(); });
            m.on("click", "p-fill", (e) => {
              const href = sameSitePath(String(e.features?.[0]?.properties.href ?? ""), location.origin);
              if (href) location.assign(href);
            });
          } else if (polygons.kind === "states") {
            m.addLayer({ id: "p-hatch", type: "fill", source: "poly", filter: ["!=", ["get", "name"], polygons.highlight ?? ""], paint: { "fill-pattern": "hatch" } });
            m.addLayer({ id: "p-fill", type: "fill", source: "poly", filter: ["==", ["get", "name"], polygons.highlight ?? ""], paint: { "fill-color": css("--surface2") } });
          } else if (!polygons.plain) {
            m.addLayer({ id: "p-hatch", type: "fill", source: "poly", filter: ["==", ["get", "has"], 0], paint: { "fill-pattern": "hatch" } });
            m.addLayer({ id: "p-fill", type: "fill", source: "poly", filter: ["==", ["get", "has"], 1], paint: { "fill-color": ["get", "col"] } });
          }
          if (polygons.plain) {
            m.addLayer({
              id: "p-plain", type: "fill", source: "poly",
              paint: {
                "fill-color": ["case", ["==", ["get", "district"], polygons.highlight ?? ""], css("--accent-soft"), css("--surface")],
                "fill-opacity": haveTiles ? 0 : 1,
              },
            });
          }
          m.addLayer({ id: "p-line", type: "line", source: "poly", paint: { "line-color": polygons.choropleth ? css("--pv-line") : polygons.context ? css("--accent") : css("--ink2"), "line-width": polygons.plain ? 1.1 : polygons.choropleth ? 0.8 : polygons.context ? 1 : 0.6, "line-opacity": polygons.context ? 0.55 : 1 } });
          // a plain (outline-only) map has neither layer: listening on a missing layer would make every click an error
          if (m.getLayer("p-fill") && !polygons.choropleth && !polygons.context) m.on("click", "p-fill", (e) => {
            const f = e.features?.[0];
            if (f) new ml.Popup({ offset: 10, maxWidth: "260px" }).setLngLat(e.lngLat).setText(String(f.properties.tip)).addTo(m);
          });
          if (m.getLayer("p-hatch")) m.on("click", "p-hatch", (e) => {
            const f = e.features?.[0];
            if (f && polygons.kind === "districts") new ml.Popup({ offset: 10, maxWidth: "260px" }).setLngLat(e.lngLat).setText(String(f.properties.tip)).addTo(m);
          });
        }
        }
        if (points && points.length) {
          m.addSource("pts", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: points.map((p) => ({
                type: "Feature" as const,
                properties: { tip: p.tip, href: p.href ?? "", col: p.accent ? css("--accent") : p.bin == null ? "#5B7389" : scaleColor(p.bin)  /* no value = grey, never a mid colour */, r: p.r ?? 7,
                  // the two lightest bins nearly vanish on a pale basemap: a neutral keyline (the same ink as the static preview) keeps them findable; the fills stay the five-bin scale
                  stroke: !p.accent && p.bin != null && p.bin <= 1 ? css("--ink2") : css("--surface"), sw: !p.accent && p.bin != null && p.bin <= 1 ? 1.6 : 1.5 },
                geometry: { type: "Point" as const, coordinates: [p.lng, p.lat] },
              })),
            },
          });
          m.addLayer({ id: "pts", type: "circle", source: "pts", paint: { "circle-radius": ["get", "r"], "circle-color": ["get", "col"], "circle-stroke-color": ["get", "stroke"], "circle-stroke-width": ["get", "sw"], "circle-opacity": 0.92 } });
          // hover: the dot's name and figure (tip), pointer only when it links; cleared on leave. Taps still navigate in one go
          // (click below); touch and keyboard users have the linked table/list beside the map.
          const ptHover = new ml.Popup({ closeButton: false, closeOnClick: false, offset: 10, maxWidth: "260px", className: "pt-hover" });
          m.on("mousemove", "pts", (e) => {
            const f = e.features?.[0];
            if (!f) return;
            m.getCanvas().style.cursor = f.properties.href ? "pointer" : "";
            ptHover.setLngLat((f.geometry as GeoJSON.Point).coordinates as [number, number]).setText(String(f.properties.tip)).addTo(m);
          });
          m.on("mouseleave", "pts", () => { m.getCanvas().style.cursor = ""; ptHover.remove(); });
          // a back-forward cache restore must not show a stale tooltip; the listener goes with this map (theme/prop rebuilds
          // remove the old map, so listeners never accumulate)
          const onPageHide = () => ptHover.remove();
          addEventListener("pagehide", onPageHide);
          m.once("remove", () => removeEventListener("pagehide", onPageHide));
          m.on("click", "pts", (e) => {
            const f = e.features?.[0];
            if (!f) return;
            const go = sameSitePath(String(f.properties.href ?? ""), location.origin);
            if (go) location.assign(go); // one tap to the place (Codex 2026-11-26); hover shows its tooltip (above)
            else { ptHover.remove(); new ml.Popup({ offset: 10, maxWidth: "260px" }).setLngLat(e.lngLat).setDOMContent(popupNode(String(f.properties.tip), "")).addTo(m); } // one popup, not two
          });
        }
        markers.current = (pins ?? []).map((p) => {
          const wrap = document.createElement("div");
          wrap.className = "pinwrap";
          const b = document.createElement("button");
          b.className = "pin";
          b.type = "button";
          b.textContent = String(p.count);
          b.style.background = scaleColor(p.bin);
          b.style.color = bestText(b.style.background);
          b.setAttribute("aria-label", p.tip);
          b.onclick = () => new ml.Popup({ offset: 16, maxWidth: "260px" }).setLngLat([p.lng, p.lat]).setText(p.tip).addTo(m);
          const lab = document.createElement("span");
          lab.className = "pinlabel";
          lab.textContent = p.name;
          lab.setAttribute("aria-hidden", "true");
          wrap.append(b, lab);
          for (const [ev, v] of [["mouseenter", p.name], ["focus", p.name], ["mouseleave", null], ["blur", null]] as const) b.addEventListener(ev, () => onHotRef.current?.(v));
          const mk = new ml.Marker({ element: wrap }).setLngLat([p.lng, p.lat]).addTo(m);
          const b2 = wrap;
          return { name: p.name, el: b2, mk };
        });
        const syncLabels = () => el.classList.toggle("labels", m.getZoom() >= 11.3);
        m.on("zoom", syncLabels);
        syncLabels();
        if (points) { // how many points the current view shows (QA hook: the framed map must show all of them)
          el.dataset.points = String(points.length); // QA: total plotted, so framing tests are data-relative (no hard-coded counts)
          const inView = () => { const b = m.getBounds(); el.dataset.inView = String(points.filter((p) => b.contains([p.lng, p.lat])).length); };
          inView();
          m.on("moveend", inView);
        }
        el.dataset.ready = "1";
        refocus.current = document.activeElement === loadBtn.current; // the button is about to unmount: its focus must not fall to the page top
        setReady(true);
       } catch {
        // a layer/image error must not leave a dead "Load" button and an endless preview: say the map is unavailable
        if (!cancelled) { el.dataset.ready = "failed"; setDown(true); }
       }
      });
    })();
    return () => {
      cancelled = true;
      mapRef.current?.remove();
      mapRef.current = null;
      markers.current = [];
    };
    // the map is rebuilt when its inputs or the theme change; arrays are stable props from the page
  }, [near, go, theme, basemap, center, zoom, polygons, points, pins, fitToPoints, bbox]);

  useEffect(() => {
    markers.current.forEach((m) => m.el.classList.toggle("hot", m.name === hot));
  }, [hot, pins, theme]);

  useEffect(() => {
    markers.current.forEach((m) => { m.el.style.display = !visiblePins || visiblePins.has(m.name) ? "" : "none"; });
  }, [visiblePins, pins, theme]);

  useEffect(() => {
    const m = mapRef.current;
    if (!m || !focus) return;
    import("maplibre-gl").then((ml) => {
      m.flyTo({ center: [focus.lng, focus.lat], zoom: focus.zoom });
      new ml.Popup({ offset: 10, maxWidth: "260px" }).setLngLat([focus.lng, focus.lat]).setText(focus.tip).addTo(m);
    });
  }, [focus]);

  const fallback = basemap && tiles === "none"; // never before the tile check has settled
  const boundariesDrawn = polysOk; // only after a successful polygon load in the current attempt
  return (
    <div className="mapwrap">
      {polyDown && (
        <p className="mapnote" role="status">
          <Info size={16} strokeWidth={1.75} aria-hidden="true" /> Boundaries could not load right now. Every place is still listed in the table below.
        </p>
      )}
      {fallback && (
        <p className="mapnote" role="status">
          <Info size={16} strokeWidth={1.75} aria-hidden="true" /> Street map unavailable: showing {boundariesDrawn ? (polygons?.context ? (polygons.kind === "wards" ? "the area points and ward outlines" : polygons.kind === "districts" ? "the points and district outlines" : "the points and geographic outlines") : "the points and boundaries") : "the points on a plain background"}
        </p>
      )}
      <div className="mapbox" data-basemap={tiles} data-poly-mode={polygons ? (polygons.plain ? "outline" : polygons.kind === "districts" ? "district-fills" : "state-fills") : undefined}>
        <div className="map" ref={box} role="group" aria-label={label} tabIndex={-1} />
        {previewNode && !ready && !down && previewNode}
        {down && (
          <div ref={downNote} className="mapdown" role="status" tabIndex={-1}>
            <strong>Map unavailable</strong>
            <span>The list beside it has the same localities and stays usable.</span>
          </div>
        )}
        <div className="attrib">
          {[drawn ? ATTRIBUTION : null, boundariesDrawn ? (polygons?.credit ?? BOUNDARY_CREDIT) : null, props.attribution ?? null].filter(Boolean).join(" · ")}
        </div>
      </div>
      {/* ERR-009: the load button lives BELOW the map, never over it: an overlay sat on southern India and swallowed clicks on
          the preview's state links (with and without JS). The row keeps its height after load, so nothing below shifts. */}
      {previewNode && (
        <div className="maprow">
          {!ready && !down ? (
            <button ref={loadBtn} type="button" className="btn ghost loadmap" onClick={() => setGo(true)}>
              <MapPin size={18} strokeWidth={1.75} aria-hidden="true" /> Load interactive map
            </button>
          ) : (
            <span className="maprow-hint">{down ? "Use the list below the map" : "Drag to move, pinch or scroll to zoom"}</span>
          )}
        </div>
      )}
    </div>
  );
}
