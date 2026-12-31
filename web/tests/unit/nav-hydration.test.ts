import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// ERR-017 (dev probe, 2026-11-29 IST): the layout's inline head script set data-checked / data-more on the server-rendered
// `.tpl-board header nav` BEFORE hydration, so React's dev build reported an attribute mismatch on 42 of 42 home loads. The marker
// now lives in a client effect (components/NavOverflowCue.tsx). Nothing in the head script may touch those navs again.
describe("header nav overflow cue", () => {
  const layout = readFileSync("app/layout.tsx", "utf8");
  it("the layout's pre-hydration script no longer mutates the header nav", () => {
    expect(layout).not.toContain("setAttribute('data-checked'");
    expect(layout).not.toContain("toggleAttribute('data-more'");
  });
  it("the marker runs after hydration, from a client component mounted in the layout", () => {
    const cue = readFileSync("components/NavOverflowCue.tsx", "utf8");
    expect(cue.startsWith('"use client"')).toBe(true);
    expect(cue).toContain("useEffect");
    expect(cue).toContain('setAttribute("data-checked"');
    expect(cue).toContain('toggleAttribute("data-more"');
    expect(layout).toContain("<NavOverflowCue />");
  });
});
