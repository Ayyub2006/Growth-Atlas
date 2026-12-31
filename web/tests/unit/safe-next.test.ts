import { describe, expect, it } from "vitest";
import { safeNext } from "@/lib/safe-next";

describe("safeNext", () => {
  it("keeps an account path with a query", () => {
    expect(safeNext("/account/accept-invite?token=abc_DEF-123")).toBe("/account/accept-invite?token=abc_DEF-123");
    expect(safeNext("/account/ads")).toBe("/account/ads");
  });
  it("refuses anything that could leave the site or the account area", () => {
    for (const bad of ["//evil.example", "https://evil.example", "/\\evil", "/account//evil.example", "/other", "javascript:alert(1)", "/account/../x", "", null, undefined])
      expect(safeNext(bad as string)).toBe("/account");
  });
});
