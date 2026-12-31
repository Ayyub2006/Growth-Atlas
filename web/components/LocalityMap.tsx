"use client";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import MapView, { type MapPin } from "./MapView";

const CENTER: [number, number] = [72.55, 23.04];
const OUTLINE = { url: "/geo/districts.json", kind: "districts" as const, plain: true, highlight: "Ahmedabad" };

type Hot = { name: string | null; from: "list" | "map" };

/**
 * The map island of the locality explorer. The list is plain HTML driven by lib/locality-html.ts; the two talk through
 * the window events `atlas:visible` (search result) and `atlas:hot` (row or pin under the pointer).
 */
export default function LocalityMap({ label, pins, previewNode }: { label: string; pins: MapPin[]; previewNode?: ReactNode }) {
  const [hot, setHot] = useState<string | null>(null);
  const [visible, setVisible] = useState<Set<string> | undefined>(undefined);

  useEffect(() => {
    const seen = (window as unknown as { __raVisible?: string[] | null }).__raVisible; // a search typed before hydration
    if (seen) setVisible(new Set(seen));
    const onVisible = (e: Event) => { const d = (e as CustomEvent<string[] | null>).detail; setVisible(d ? new Set(d) : undefined); };
    const onHot = (e: Event) => { const d = (e as CustomEvent<Hot>).detail; if (d.from === "list") setHot(d.name); };
    window.addEventListener("atlas:visible", onVisible);
    window.addEventListener("atlas:hot", onHot);
    return () => { window.removeEventListener("atlas:visible", onVisible); window.removeEventListener("atlas:hot", onHot); };
  }, []);

  const fromMap = useCallback((name: string | null) => {
    setHot(name);
    window.dispatchEvent(new CustomEvent<Hot>("atlas:hot", { detail: { name, from: "map" } }));
  }, []);

  return <MapView label={label} center={CENTER} zoom={10.6} basemap previewNode={previewNode} polygons={OUTLINE} pins={pins} visiblePins={visible} hot={hot} onHot={fromMap} attribution="Locality positions approximate" />;
}
