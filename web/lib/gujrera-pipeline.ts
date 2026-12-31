/* GujRERA "Project pipeline" for one district: the source's RECORDED registration status mix, the declared-completion-date comparison, declared units.
   Pure functions over the published dataset rows. Nothing here forecasts a delay or a delivery: months_delayed is not in the dataset (it is 0 everywhere). */
import type { PipelineCoverage, PipelineRow } from "@/lib/api";

export type StatusLine = { status: string; label: string; projects: number; pct: number };
export type Pipeline = {
  district: string; total: number; statuses: StatusLine[]; completionPassed: number; withUnits: number;
  units: { residential: number; commercial: number; other: number }; asOfMin: string; asOf: string; drop: string;
  booking: { booked: number; unbooked: number; projects: number; bookedPct: number } | null; // null when no project in the district reported a booking line
  coveredDistricts: string[]; // every district that has this enrichment: the rest have register data only
};

const ORDER = ["new", "ongoing", "completed", "other"];
const LABEL: Record<string, string> = { new: "New", ongoing: "Ongoing", completed: "Completed", other: "Other / unrecorded" };

export function pipelineFor(rows: PipelineRow[], coverage: PipelineCoverage[], district: string, slug: (s: string) => string): Pipeline | null {
  const mine = rows.filter((r) => slug(r.district) === slug(district));
  if (mine.length === 0) return null;
  const total = mine.reduce((a, r) => a + r.projects, 0);
  const cov = coverage.find((c) => slug(c.district) === slug(district));
  const statuses = ORDER.map((s) => mine.find((r) => r.status === s)).filter((r): r is PipelineRow => !!r)
    .map((r) => ({ status: r.status, label: LABEL[r.status] ?? r.status, projects: r.projects, pct: total ? (r.projects / total) * 100 : 0 }));
  const sum = (f: (r: PipelineRow) => number) => mine.reduce((a, r) => a + f(r), 0);
  const booked = sum((r) => Number(r.units_booked)), unbooked = sum((r) => Number(r.units_unbooked));
  const bookingProjects = cov?.projects_with_booking ?? sum((r) => r.projects_with_booking);
  const dates = mine.map((r) => r.as_of);
  return {
    district: mine[0].district, total, statuses, completionPassed: sum((r) => r.completion_passed), withUnits: cov?.projects_with_units ?? sum((r) => r.projects_with_units),
    units: { residential: sum((r) => Number(r.units_residential)), commercial: sum((r) => Number(r.units_commercial)), other: sum((r) => Number(r.units_other)) },
    booking: bookingProjects > 0 && booked + unbooked > 0 ? { booked, unbooked, projects: bookingProjects, bookedPct: (booked / (booked + unbooked)) * 100 } : null,
    asOfMin: mine.map((r) => r.as_of_min).sort()[0], asOf: dates.sort().reverse()[0], drop: mine[0].drop_id,
    coveredDistricts: [...new Set(rows.map((r) => r.district))].sort(),
  };
}

/** One distinct colour per recorded status, shared by the bar segments and the list swatches (board theme variables, no raw colours). */
export const STATUS_COLOR: Record<string, string> = { new: "var(--k-bg-FFC857)", ongoing: "var(--k-bg-2FC4B5)", completed: "var(--k-bg-9A9DFF)", other: "var(--k-bg-5B7389)" };

/** A bar segment is exactly its share of the district: never inflated to stay visible (the list swatch carries a tiny segment). */
export const segmentWidth = (pct: number): string => `${Math.max(0, Math.min(100, pct))}%`;

export const PIPE_PATH = "/datasets/gujrera-pipeline";
export const PIPE_API = "/api/v1/datasets/gujrera_pipeline_summary";

/** Every covered district's pipeline, in district-name order (the dataset page's four rows). */
export function allPipelines(rows: PipelineRow[], coverage: PipelineCoverage[], slug: (s: string) => string): Pipeline[] {
  const names = [...new Set(rows.map((r) => r.district))].sort();
  return names.map((n) => pipelineFor(rows, coverage, n, slug)).filter((p): p is Pipeline => !!p);
}

/** Dataset JSON-LD for the page. No licence and no dateModified: neither is something this dataset states. Coverage is the observation range. */
export const pipelineJsonLd = (id: string, ps: Pipeline[], base: string): Record<string, unknown> => {
  const lo = ps.map((p) => p.asOfMin).sort()[0];
  const hi = ps.map((p) => p.asOf).sort().reverse()[0];
  const list = ps.map((p) => p.district).join(", ");
  return {
    "@context": "https://schema.org",
    "@type": "Dataset",
    name: "GujRERA project pipeline by district: recorded status and declared units",
    description: `Counts of GujRERA-registered projects by the register's recorded status, the number whose declared completion date has passed while the recorded status is not completed, units declared in the register, and booked and unbooked units as declared by promoters, for ${list} (${ps.length} ${ps.length === 1 ? "district" : "districts"} with this detail so far). Every other district has the full register without it.`,
    url: base + PIPE_PATH,
    identifier: id,
    creator: { "@type": "Organization", name: "Growth Atlas", url: base },
    ...(lo && hi ? { temporalCoverage: lo === hi ? lo : `${lo}/${hi}` } : {}),
    spatialCoverage: { "@type": "Place", name: `${list}, Gujarat, India` },
    distribution: [{ "@type": "DataDownload", encodingFormat: "application/json", contentUrl: base + PIPE_API }],
    isAccessibleForFree: true,
  };
};
