import { readFileSync, readdirSync } from "node:fs";
import { describe, expect, it } from "vitest";

// Board colours are theme variables (scripts/boards/theme_vars.py): an undefined one renders as nothing (invisible text).
const used = new Set<string>();
const files = [...readdirSync("components/tpl/boards").map((f) => `components/tpl/boards/${f}`), ...readdirSync("components/atlas").filter((f) => f.endsWith(".tsx")).map((f) => `components/atlas/${f}`), ...readdirSync("components/atlas/dash").map((f) => `components/atlas/dash/${f}`),
  "app/dash.css", "app/boards.css", "app/boards-mobile.css", "app/globals.css", "app/[state]/page.tsx", "app/[state]/[city]/page.tsx", "app/[state]/[city]/[locality]/page.tsx"];
for (const f of files) for (const m of readFileSync(f, "utf8").matchAll(/var\(--k-(\w+-[0-9A-F]{6})\)/g)) used.add(m[1]);
const theme = readFileSync("app/board-theme.css", "utf8");
const block = (sel: RegExp) => theme.match(sel)?.[1] ?? "";

describe("board theme variables", () => {
  it("every variable the boards use is defined for light (default) and dark", () => {
    const light = block(/^:root \{([^}]*)\}/m), dark = block(/:root\[data-theme="dark"\] \{([^}]*)\}/);
    const missing = [...used].filter((v) => !light.includes(`--k-${v}:`) || !dark.includes(`--k-${v}:`));
    expect(used.size).toBeGreaterThan(40);
    expect(missing).toEqual([]);
  });
  it("light is the default and the server never sets data-theme (React would reset it on hydration, ERR-007)", () => {
    const layout = readFileSync("app/layout.tsx", "utf8");
    expect(layout).toContain("var t='light'");
    expect(layout).not.toMatch(/<html[^>]*data-theme=/);
  });
});

describe("no raw colour left in board text/background/border styles", () => {
  it("style values in board TSX use theme variables (the codemod missed #fff and page-level colours once)", () => {
    const offenders: string[] = [];
    for (const f of files.filter((x) => x.endsWith(".tsx"))) {
      for (const m of readFileSync(f, "utf8").matchAll(/\b(color|background|backgroundColor|border\w*)\s*:\s*"([^"]*#[0-9A-Fa-f]{3,6}\b[^"]*)"/g)) offenders.push(`${f}: ${m[1]}: ${m[2]}`);
      for (const m of readFileSync(f, "utf8").matchAll(/\sstroke="#9A9DFF"/g)) offenders.push(`${f}: ${m[0]}`);
    }
    expect(offenders).toEqual([]);
  });
});
