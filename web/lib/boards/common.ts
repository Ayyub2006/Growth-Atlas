/** Values every reference board shares: links, the preview pill, the ad placements (unsold = said so, route-aware). */
import type { IndexNumber } from "@/lib/api";
import { dmy, inr } from "@/lib/format";
import { dataPublic } from "@/lib/mode";

export const LINKS = { main: "/", state: "/gujarat", city: "/gujarat/ahmedabad", area: "/gujarat/ahmedabad/bopal" };
export const preview = () => !dataPublic();

export function chrome() {
  const p = preview();
  // header directories: all states (India page), all Gujarat cities (State page), all Ahmedabad areas (City page)
  const nav = { states: "/#states", cities: "/gujarat#cities", areas: "/gujarat/ahmedabad#areas" };
  return { links: LINKS, nav, pill: p ? "Preview" : "", previewTag: p ? " · preview" : "" };
}

/** The five placements of every board. Until a sponsor books one, it says plainly that the space is available, for whom. */
export function ads(audience: string) {
  const cta = "Sponsor this space";
  return {
    label: "Available placement",
    A1: { t: `Reach people comparing homes in ${audience}`, b: `${cta} · shown to visitors reading ${audience} prices` },
    A2: { t: `Advertise to buyers in ${audience}`, b: "A labelled sponsor card, kept apart from every price.", cta, note: "Sponsored spaces never change a range or a ranking." },
    A3: { t: `Sponsor ${audience}`, b: "Reach people browsing this list" },
    A4: { t: `Your project in ${audience}`, b: cta },
    A5: { t: `Sponsor this page · ${audience}`, b: "Reach readers who have just compared prices here" },
  };
}

/** An index line in the board's 400×130 chart box: area path, solid line to the last firm point, dashed provisional tail. */
export function indexChart(points: IndexNumber[]) {
  if (points.length < 2) return null;
  const vals = points.map((p) => p.value);
  const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * 0.15 || 1;
  const y = (v: number) => (118 - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * 100).toFixed(1);
  const x = (i: number) => ((i / (points.length - 1)) * 400).toFixed(1);
  const xy = points.map((p, i) => `${x(i)},${y(p.value)}`);
  const firm = points.findIndex((p) => p.provisional);
  const cut = firm > 0 ? firm : points.length; // first provisional point index
  const solid = xy.slice(0, cut).join(" ");
  const prov = cut < points.length ? `M${xy.slice(cut - 1).map((s) => s.replace(",", " ")).join(" ")}` : "M0 0";
  const area = `M${xy.map((s) => s.replace(",", " ")).join(" ")}V130H0z`;
  const mid = points[Math.floor((points.length - 1) / 2)];
  const last = points[points.length - 1];
  const mon = (d: string | null) => (d ? new Date(d).toLocaleDateString("en-GB", { month: "short", year: "numeric" }) : "");
  return {
    area, line: solid, prov,
    hits: points.map((p, i) => ({ x: (i / (points.length - 1)) * 400, tip: `${p.period ?? mon(p.as_of)} (${mon(p.as_of)}): ${p.value.toFixed(1)} index points${p.provisional ? ", provisional" : ""}` })),
    x0: mon(points[0].as_of), x1: mon(mid.as_of), x2: `${mon(last.as_of)}${last.provisional ? " · provisional (dashed)" : ""}`,
    range: `${dmy(points[0].as_of)} to ${dmy(last.as_of)}`, n: points.length, last,
    latest: `${inr(Math.round(last.value))} index points`,
  };
}
