import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { STATE_BY_LGD } from "@/lib/state-codes";
import { ALL_STATES } from "@/lib/states";
import { slugify } from "@/lib/format";

describe("state code join", () => {
  it("maps every one of India's 36 states and UTs exactly once", () => {
    expect(Object.values(STATE_BY_LGD).sort()).toEqual([...ALL_STATES].sort());
  });
  it("the built boundary file carries canonical names, slugs and its source name for all 36 codes", () => {
    const f = JSON.parse(readFileSync("public/geo/states.json", "utf8")).features as { properties: Record<string, string> }[];
    expect(f).toHaveLength(36);
    for (const { properties: p } of f) {
      expect(STATE_BY_LGD[p.lgd], p.src_name).toBe(p.name);
      expect(p.slug).toBe(slugify(p.name));
      expect(p.src_name).toBeTruthy();
    }
  });
});
