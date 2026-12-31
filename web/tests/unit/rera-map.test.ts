import { describe, expect, it } from "vitest";
import data from "@/lib/data/rera-states-2025-03-17.json";
import { reraBin } from "@/lib/boards/rera-map";
import { ALL_STATES } from "@/lib/states";

describe("RERA by state (17 Mar 2025 annexure)", () => {
  const s = data.states as Record<string, { projects: number; agents: number } | null>;
  it("covers all 36 states/UTs and its rows sum to the official totals", () => {
    expect(Object.keys(s).sort()).toEqual([...ALL_STATES].sort());
    const rows = Object.values(s).filter((v): v is { projects: number; agents: number } => v !== null);
    expect(rows.reduce((a, v) => a + v.projects, 0)).toBe(data.totals.projects);
    expect(rows.reduce((a, v) => a + v.agents, 0)).toBe(data.totals.agents);
  });
  it("keeps 'not reported' distinct from a reported zero, and neither gets a colour bin", () => {
    expect(s["Ladakh"]).toBeNull();
    expect(s["Lakshadweep"]).toEqual({ projects: 0, agents: 0 });
    expect(reraBin(0)).toBeNull();
    expect(reraBin(49061)).toBe(4);
    expect(reraBin(167)).toBe(0);
  });
});

describe("Gujarat aside on the national RERA card", () => {
  it("is shown only when the GujRERA export has rows and a stated date", async () => {
    const { gujaratRera } = await import("@/lib/boards/rera-map");
    expect(gujaratRera(0, "2026-11-20")).toBeNull();
    expect(gujaratRera(15112, null)).toBeNull();
    expect(gujaratRera(15112, "2026-11-20")).toEqual({ projects: "15,112", asOf: "20 Nov 2026" });
  });
});
