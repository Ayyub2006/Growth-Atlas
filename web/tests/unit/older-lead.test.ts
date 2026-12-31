import { describe, expect, it } from "vitest";
import { NO_OLDER, olderLead } from "@/lib/boards/area";

// Live Paldi QA: "From an earlier collection, dated date not stated." The lead branches on a missing date.
describe("olderLead: the 'Earlier evidence' sentence", () => {
  it("keeps the dated wording when the collection date is known", () => {
    expect(olderLead("2026-10-12")).toBe("From an earlier collection, dated 12 Oct 2026. Shown for context and never merged into today's range.");
  });
  it("says the date is unavailable instead of 'dated date not stated'", () => {
    for (const d of [null, undefined, "", "2026-13-01", "not a date"]) {
      const s = olderLead(d as string | null);
      expect(s).toBe("Collection date unavailable. Shown for context and never merged into today's range.");
      expect(s).not.toContain("undefined");
      expect(s).not.toContain("date not stated");
    }
  });
  it("no older range: its own sentence, without the 'shown for context' tail", () => {
    expect(NO_OLDER).toBe("No earlier collection for this area.");
    expect(NO_OLDER).not.toContain("Shown for context");
  });
});
