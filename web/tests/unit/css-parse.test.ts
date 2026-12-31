import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import postcss from "postcss";
import { describe, expect, it } from "vitest";

// 2026-11-26: a stray "}" in app/boards-mobile.css passed lint and unit tests and only failed `next build` on the host.
describe("app stylesheets", () => {
  const dir = path.join(__dirname, "../../app");
  for (const f of readdirSync(dir).filter((n) => n.endsWith(".css"))) {
    it(`${f} parses`, () => {
      expect(() => postcss.parse(readFileSync(path.join(dir, f), "utf8"), { from: f })).not.toThrow();
    });
  }
});
