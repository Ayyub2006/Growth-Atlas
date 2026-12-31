import { existsSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { GEO_SHIPPED } from "@/lib/geo-shipped";
import { bboxOfOne, boundaryPreview } from "@/lib/preview";

// Each boundary level ships on its own proof (docs/platform/GEO_SOURCES.md, deploy/launch_check.sh check 4). States: verified
// Survey of India file with a receipt. Districts (34 incl. Vav-Tharad): still withheld, and GEO_SHIPPED (the district layers) off.
describe("withheld boundary geometry", () => {
  it("districts stay out of the served tree and their layers stay off", () => {
    expect(GEO_SHIPPED).toBe(false);
    expect(existsSync(path.join(__dirname, "../../public/geo", "districts.json"))).toBe(false);
  });
  it("the served states file is exactly the one its receipt describes", () => {
    const dir = path.join(__dirname, "../../public/geo");
    const raw = readFileSync(path.join(dir, "states.json"));
    const r = JSON.parse(readFileSync(path.join(dir, "PROVENANCE.json"), "utf8")).files["states.json"];
    expect(createHash("sha256").update(raw).digest("hex")).toBe(r.sha256);
    expect(JSON.parse(raw.toString()).features).toHaveLength(r.feature_count);
  });
  it("draws no polygon in the server-side preview", async () => {
    const p = await boundaryPreview({ file: "districts.json", key: "district", bbox: [68.1, 20.1, 74.5, 24.75] });
    expect(p.paths).toEqual([]);
  });
  it("answers a bbox without reading geometry", async () => {
    expect(await bboxOfOne("districts.json", "district", "Surat")).toEqual([68.1, 20.1, 74.5, 24.75]);
  });
});

describe("country sitemap while geometry is withheld", () => {
  it("lists / and never /india (it redirects to /)", async () => {
    const { vi } = await import("vitest");
    vi.resetModules();
    vi.doMock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), getCities: async () => ({ cities: [{ city: "Ahmedabad" }] }) }));
    const { entriesFor } = await import("@/lib/sitemaps");
    const paths = (await entriesFor("country")).map((e) => e.path);
    expect(paths).toEqual(["/"]);
    vi.doUnmock("@/lib/api");
  });
});
