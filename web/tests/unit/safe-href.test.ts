import { describe, expect, it } from "vitest";
import { sameSitePath } from "@/lib/safe-href";

const origin = "https://growthatlas.in";
describe("same-site popup links", () => {
  it("links an internal page path", () => expect(sameSitePath("/gujarat/ahmedabad", origin)).toBe("/gujarat/ahmedabad"));
  it.each(["//evil", "//evil.com/x", "/\\evil.com", "https://evil.com", "javascript:alert(1)", "", "gujarat", "/a b"])("rejects %s", (h) =>
    expect(sameSitePath(h, origin)).toBeNull());
});
