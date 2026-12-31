/** View model for the unit-supply module (GujRERA filings). Pure: the board renders exactly what this returns. */
import type { UnitClass, UnitSupply } from "@/lib/api";
import { dmy, inr } from "@/lib/format";

// Board palette: one hue per class, the order the stacked bar draws them in.
const CLASS: Record<UnitClass, { label: string; color: string }> = {
  residential: { label: "Residential", color: "#2FC4B5" },
  commercial: { label: "Commercial", color: "#9A9DFF" },
  mixed: { label: "Mixed use", color: "#FFC857" },
  plot: { label: "Plot", color: "#F0825A" },
  other: { label: "Other or unstated", color: "#5B7389" },
};

export type UnitSupplyView = {
  where: string; date: string; badge: string | null; coverage: string; total: number;
  segments: { label: string; color: string; units: number; projects: number; pct: number }[];
  due: { year: number; units: number; projects: number; h: number }[]; dueNote: string; dueEarlier: string | null;
  booking: { value: string | null; note: string; scope: string } | null;
};

const DUE_LOOKBACK_YEARS = 3; // declared years older than this fold into one line, so the columns stay readable

/** The area's separate linked-register count (the hero's "registered projects"), named beside the unit-filing count: two
 *  sources and dates, never reconciled into a ratio until the cross-source relationship is verified (Third Eye 2026-11-26). */
export type LinkedRegister = { count: number; asOf: string | null };

export function unitSupplyView(u: UnitSupply | null, where: string, thisYear = new Date().getUTCFullYear(), linked?: LinkedRegister | null): UnitSupplyView | null {
  if (!u || u.mix.length === 0) return null;
  const total = u.mix.reduce((a, m) => a + m.units, 0);
  const segments = u.mix.map((m) => ({
    label: CLASS[m.unit_class]?.label ?? m.unit_class, color: CLASS[m.unit_class]?.color ?? "#5B7389",
    units: m.units, projects: m.projects, pct: total ? (m.units / total) * 100 : 0,
  }));
  const c = u.coverage;
  const coverage = !c ? "" : "registry_projects" in c
    ? `${inr(c.projects_with_units)} of ${inr(c.registry_projects)} registered projects in ${where} have unit lines in these filings (${inr(c.placed_projects)} are matched to an area).`
    : `Unit figures use filings for ${inr(c.projects)} matched project${c.projects === 1 ? "" : "s"} in ${where}` + (linked
      ? `; the ${inr(linked.count)} above is the separate linked-register count (GujRERA addresses matched to ${where}, ${linked.asOf ? dmy(linked.asOf) : "date not given"}).`
      : ".");
  const from = thisYear - DUE_LOOKBACK_YEARS;
  const early = u.due.filter((d) => d.year < from);
  const byYear = new Map(u.due.filter((d) => d.year >= from).map((d) => [d.year, d]));
  const years = [...byYear.keys()];
  // continuous axis: a year inside the range with no declared units is a real empty column, never skipped
  const shown = years.length ? Array.from({ length: Math.max(...years) - Math.min(...years) + 1 }, (_, i) => Math.min(...years) + i)
    .map((y) => byYear.get(y) ?? { year: y, units: 0, projects: 0 }) : [];
  const top = Math.max(1, ...shown.map((d) => d.units));
  const b = u.booking;
  const regN = u.coverage && "projects" in u.coverage ? u.coverage.projects : u.coverage && "registry_projects" in u.coverage ? u.coverage.registry_projects : null;
  const booking = !b ? null : {
    // the share covers ONLY the projects that report bookings: say so beside the figure, with the units behind it
    scope: `${inr(b.booked)} of ${inr(b.total)} units, counted only in the ${inr(b.projects_valid)} of ${regN != null ? inr(regN) : "the registered"} projects that report bookings`,
    value: b.share == null ? null : `${Math.round(b.share * 100)}%`,
    note: b.share == null
      ? `Too few projects report bookings here for a share: ${inr(b.projects_valid)} report a figure, ${inr(b.projects_none)} do not.`
      : `Of units in the ${inr(b.projects_valid)} projects that report bookings (${inr(b.projects_zero)} report zero). ${inr(b.projects_none)} projects report none${b.projects_over ? `; ${inr(b.projects_over)} report more booked than declared and are left out` : ""}.`,
  };
  return {
    where, total, segments, coverage, booking,
    date: u.collected_through ? `collected through ${dmy(u.collected_through)}` : "collection date not stated",
    badge: u.low_coverage ? "Few filings · indicative" : null,
    due: shown.map((d) => ({ ...d, h: d.units ? Math.max(2, Math.round((d.units / top) * 100)) : 0 })),
    dueEarlier: early.length ? `Declared before ${from}: ${inr(early.reduce((a, d) => a + d.units, 0))} units in ${inr(early.reduce((a, d) => a + d.projects, 0))} projects.` : null,
    dueNote: "By declared completion year as filed with GujRERA: a plan, not units delivered.",
  };
}

/** A readable title from a published file name: drops ".pdf", upload timestamps (8+ digit runs) and separators. */
export const noticeTitle = (file: string) =>
  file.replace(/\.pdf$/i, "").replace(/\d{8,}/g, "").replace(/[-_]+/g, " ").replace(/\s+/g, " ").trim();
