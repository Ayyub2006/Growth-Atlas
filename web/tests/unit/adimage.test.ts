import { describe, expect, it } from "vitest";
import { isAdAsset, isQrAsset } from "@/lib/adimage";

const SHA = "a".repeat(64);
describe("ad asset paths", () => {
  it("accepts a content-addressed same-origin webp", () => expect(isAdAsset(`/ad-assets/${SHA}.webp`)).toBe(true));
  it("rejects other hosts, extensions, traversal and short hashes", () => {
    for (const s of [`https://evil.example/ad-assets/${SHA}.webp`, `/ad-assets/${SHA}.png`, `/ad-assets/../${SHA}.webp`, "/ad-assets/abc.webp", `//evil.example/${SHA}.webp`, `/ad-assets/${SHA}.webp?x=1`]) expect(isAdAsset(s), s).toBe(false);
  });
});

describe("RERA QR paths", () => {
  it("accepts a same-origin webp, png or jpg and nothing else", () => {
    for (const e of ["webp", "png", "jpg"]) expect(isQrAsset(`/ad-assets/${SHA}.${e}`)).toBe(true);
    for (const s of [`/ad-assets/${SHA}.svg`, `https://evil.example/ad-assets/${SHA}.png`, `/ad-assets/${SHA}.png?x=1`]) expect(isQrAsset(s), s).toBe(false);
  });
});
