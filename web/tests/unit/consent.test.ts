import { describe, expect, it } from "vitest";
import vm from "node:vm";
import { CONSENT_BAR_JS, CONSENT_INIT_JS, CONSENT_KEY, NOTICE_VERSION } from "@/lib/consent";

const run = (stored: string | null) => {
  const d = { dataset: {} as Record<string, string> };
  const ctx = { document: { documentElement: d }, localStorage: { getItem: () => stored }, JSON, Date };
  vm.runInNewContext(CONSENT_INIT_JS, ctx);
  return d.dataset.consent;
};
const rec = (over: object) => JSON.stringify({ v: NOTICE_VERSION, exp: Date.now() + 1e6, ...over });

describe("consent init", () => {
  it("asks when nothing is stored, when the version changed, when expired or when storage is corrupt", () => {
    expect(run(null)).toBe("ask");
    expect(run(rec({ v: "old" }))).toBe("ask");
    expect(run(rec({ exp: Date.now() - 1 }))).toBe("ask");
    expect(run("{not json")).toBe("ask");
  });
  it("is set for a current, unexpired record", () => { expect(run(rec({}))).toBe("set"); });
  it("uses the shared storage key and the bar script is a no-op without the bar", () => {
    expect(CONSENT_KEY).toBe("ra-consent");
    expect(() => vm.runInNewContext(CONSENT_BAR_JS, { document: { documentElement: {}, getElementById: () => null } })).not.toThrow();
  });
});
