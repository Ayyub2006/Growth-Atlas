import { afterEach, describe, expect, it } from "vitest";
import { dataPublic } from "@/lib/mode";

describe("site mode", () => {
  const saved = { ...process.env };
  afterEach(() => { process.env = { ...saved }; });
  it("is preview unless DATA_PUBLIC (or the full PUBLIC_LAUNCH) is exactly true", () => {
    delete process.env.DATA_PUBLIC; delete process.env.PUBLIC_LAUNCH;
    expect(dataPublic()).toBe(false);
    process.env.DATA_PUBLIC = "TRUE"; expect(dataPublic()).toBe(false);
    process.env.DATA_PUBLIC = "true"; expect(dataPublic()).toBe(true);
    delete process.env.DATA_PUBLIC; process.env.PUBLIC_LAUNCH = "true"; expect(dataPublic()).toBe(true);
  });
  it("drops the preview pill and tag on the boards in data-public mode", async () => {
    const { chrome } = await import("@/lib/boards/common");
    delete process.env.DATA_PUBLIC; delete process.env.PUBLIC_LAUNCH;
    expect(chrome().pill).toBe("Preview");
    process.env.DATA_PUBLIC = "true";
    expect(chrome().pill).toBe("");
  });
});
