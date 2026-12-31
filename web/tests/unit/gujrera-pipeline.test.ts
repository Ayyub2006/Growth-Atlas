import { describe, expect, it } from "vitest";
import type { PipelineCoverage, PipelineRow } from "@/lib/api";
import { PIPE_API, PIPE_PATH, STATUS_COLOR, allPipelines, pipelineFor, pipelineJsonLd, segmentWidth } from "@/lib/gujrera-pipeline";

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const row = (o: Partial<PipelineRow>): PipelineRow => ({ state: "Gujarat", district: "Ahmedabad", status: "new", projects: 10, projects_with_units: 9, completion_passed: 0, units_residential: 100, units_commercial: 10, units_other: 5, units_booked: 0, units_unbooked: 0, projects_with_booking: 0, as_of_min: "2026-11-24", as_of: "2026-11-26", drop_id: "d1", ...o });
const cov = (o: Partial<PipelineCoverage> = {}): PipelineCoverage => ({ state: "Gujarat", district: "Ahmedabad", projects_total: 30, projects_with_status: 30, projects_with_units: 27, projects_with_booking: 0, drop_id: "d1", ...o });

describe("pipelineFor", () => {
  const rows = [row({}), row({ status: "ongoing", projects: 15, completion_passed: 12, units_residential: "400", as_of_min: "2026-11-25" }), row({ status: "completed", projects: 5, as_of: "2026-11-27" }), row({ district: "Surat", projects: 99 })];
  const p = pipelineFor(rows, [cov(), cov({ district: "Surat", projects_total: 99 })], "Ahmedabad", slug)!;
  it("sums the district's statuses in a fixed order with their share of the district", () => {
    expect(p.total).toBe(30);
    expect(p.statuses.map((s) => `${s.status}:${s.projects}`)).toEqual(["new:10", "ongoing:15", "completed:5"]);
    expect(Math.round(p.statuses[1].pct)).toBe(50);
  });
  it("carries the date comparison and declared units as numbers (units may arrive as strings from the API)", () => {
    expect(p.completionPassed).toBe(12);
    expect(p.units).toEqual({ residential: 600, commercial: 30, other: 15 }); // 100 + "400" + 100
    expect(p.withUnits).toBe(27); // from the coverage receipt
  });
  it("states the observation range and which districts have the enrichment", () => {
    expect(p.asOfMin).toBe("2026-11-24");
    expect(p.asOf).toBe("2026-11-27");
    expect(p.coveredDistricts).toEqual(["Ahmedabad", "Surat"]); // the rest have register data only
  });
  it("is null for a district without the enrichment", () => {
    expect(pipelineFor(rows, [cov()], "Rajkot", slug)).toBeNull();
  });
});

describe("STATUS_COLOR", () => {
  it("gives every recorded status its own colour, from theme variables", () => {
    const vals = Object.values(STATUS_COLOR);
    expect(new Set(vals).size).toBe(vals.length); // no two statuses share a swatch
    for (const c of vals) expect(c).toMatch(/^var\(--k-bg-[A-Za-z0-9]+\)$/); // no raw hex
    expect(Object.keys(STATUS_COLOR)).toEqual(["new", "ongoing", "completed", "other"]);
  });
});

describe("segmentWidth", () => {
  it("draws each segment at its real share, never inflated (0.3% stays 0.3%)", () => {
    expect(segmentWidth(0.3)).toBe("0.3%");
    expect(segmentWidth(78.6)).toBe("78.6%");
    expect(segmentWidth(-1)).toBe("0%");
    expect(segmentWidth(140)).toBe("100%");
  });
});

describe("dataset page model", () => {
  const rows = [row({}), row({ district: "Surat", projects: 7, as_of_min: "2026-11-26", as_of: "2026-11-27" })];
  const covs = [cov(), cov({ district: "Surat", projects_total: 7 })];
  const ps = allPipelines(rows, covs, slug);
  it("lists every covered district once, in name order, each with its own dates", () => {
    expect(ps.map((p) => p.district)).toEqual(["Ahmedabad", "Surat"]);
    expect(ps[1].asOfMin).toBe("2026-11-26");
  });
  it("builds Dataset JSON-LD with the observation range and the JSON download, and no licence or dateModified", () => {
    const ld = pipelineJsonLd("gujrera_pipeline_summary", ps, "https://x.test");
    expect(ld["@type"]).toBe("Dataset");
    expect(ld.url).toBe(`https://x.test${PIPE_PATH}`);
    expect(ld.temporalCoverage).toBe("2026-11-24/2026-11-27");
    expect((ld.distribution as { contentUrl: string }[])[0].contentUrl).toBe(`https://x.test${PIPE_API}`);
    expect(ld).not.toHaveProperty("license");
    expect(ld).not.toHaveProperty("dateModified");
    expect(String(ld.description)).toContain("Ahmedabad, Surat");
    expect(String(ld.description)).toContain("2 districts with this detail so far");
    expect((ld.spatialCoverage as { name: string }).name).toBe("Ahmedabad, Surat, Gujarat, India"); // derived from the rows, not a fixed four
  });
  it("uses a single date, not a range, when every district was observed the same day", () => {
    const one = allPipelines([row({ as_of_min: "2026-11-26", as_of: "2026-11-26" })], [cov()], slug);
    expect(pipelineJsonLd("x", one, "https://x.test").temporalCoverage).toBe("2026-11-26");
  });
});

describe("metadata follows the published districts", () => {
  it("names only the districts present and counts them, for one district and for four", () => {
    const one = pipelineJsonLd("x", allPipelines([row({})], [cov()], slug), "https://x.test");
    expect((one.spatialCoverage as { name: string }).name).toBe("Ahmedabad, Gujarat, India");
    expect(String(one.description)).toContain("1 district with this detail so far");
    const names = ["Ahmedabad", "Gandhinagar", "Surat", "Vadodara"];
    const four = pipelineJsonLd("x", allPipelines(names.map((district) => row({ district })), names.map((district) => cov({ district })), slug), "https://x.test");
    expect(String(four.description)).toContain("4 districts with this detail so far");
    expect(String(four.description)).not.toMatch(/Rajkot/);
  });
});

describe("booking", () => {
  const booked = [row({ projects_with_booking: 4, units_booked: 600, units_unbooked: 400 }), row({ status: "ongoing", projects_with_booking: 2, units_booked: 100, units_unbooked: 300 })];
  it("rolls booked and unbooked declared units up with a share and the project count behind it", () => {
    const p = pipelineFor(booked, [cov({ projects_with_booking: 6 })], "Ahmedabad", slug)!;
    expect(p.booking).toEqual({ booked: 700, unbooked: 700, projects: 6, bookedPct: 50 });
  });
  it("has no booking line when no project in the district reported one, never a 0% claim", () => {
    expect(pipelineFor([row({})], [cov()], "Ahmedabad", slug)!.booking).toBeNull();
  });
  it("accepts counts that arrive as strings from the API", () => {
    const p = pipelineFor([row({ projects_with_booking: 1, units_booked: "30" as unknown as number, units_unbooked: "10" as unknown as number })], [cov({ projects_with_booking: 1 })], "Ahmedabad", slug)!;
    expect(p.booking?.bookedPct).toBe(75);
  });
});
