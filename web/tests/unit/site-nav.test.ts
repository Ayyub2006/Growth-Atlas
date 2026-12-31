import { describe, expect, it } from "vitest";
import { activeNav } from "@/components/site-nav";

describe("activeNav: the same rule the board headers hard-code", () => {
  it("India on the home page and /india", () => { expect(activeNav("/")).toBe("india"); expect(activeNav("/india")).toBe("india"); });
  it("States / Cities / Areas by depth", () => {
    expect(activeNav("/maharashtra")).toBe("states");
    expect(activeNav("/maharashtra/mumbai")).toBe("cities");
    expect(activeNav("/gujarat/ahmedabad/bopal")).toBe("areas");
    expect(activeNav("/gujarat/ahmedabad/")).toBe("cities");
  });
  it("no item on pages that are not a place", () => {
    for (const p of ["/housing-finance", "/datasets/city-listings", "/datasets/gujarat-listings", "/data-credits", "/account", "/privacy", "/projects/12", "/search"]) expect(activeNav(p), p).toBeNull();
  });
  it("no item deeper than an area", () => { expect(activeNav("/a/b/c/d")).toBeNull(); });
});
