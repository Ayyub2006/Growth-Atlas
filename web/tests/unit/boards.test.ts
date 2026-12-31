import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const dir = path.join(__dirname, "../../components/tpl/boards");
const boards = readdirSync(dir).filter((f) => f.endsWith(".tsx"));

describe("generated reference boards", () => {
  it.each(boards)("%s: every button has a handler, is a submit, or is disabled (no false affordance)", (f) => {
    const src = readFileSync(path.join(dir, f), "utf8");
    const buttons = src.match(/<button\b[^>]*>/g) ?? [];
    for (const b of buttons) expect(/onClick=|type="submit"|disabled=\{true\}/.test(b), b.slice(0, 120)).toBe(true);
  });
  it.each(boards)("%s: no mockup placeholder or bracketed sample value is left", (f) => {
    const src = readFileSync(path.join(dir, f), "utf8");
    expect(src).not.toMatch(/\[(low|high|N|DATE|lo|hi)\]|layout placeholder|Sponsor headline/);
  });
});

describe("placement copy", () => {
  it("never shows sizes or internal placement rules to visitors", async () => {
    const { ads } = await import("@/lib/boards/common");
    const text = JSON.stringify(ads("Bopal"));
    expect(text).not.toMatch(/\d+×\d+|\bnever above\b|sits between|beside a chart|one per list|before the footer/i);
  });
});
