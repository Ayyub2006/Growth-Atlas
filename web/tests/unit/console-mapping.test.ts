import { describe, expect, it } from "vitest";
import { mappingToText, textToMapping } from "@/lib/console-types";

describe("console mapping text", () => {
  it("round-trips lines", () => {
    const m = { source_key: "Project ID", name: "Name" };
    expect(textToMapping(mappingToText(m))).toEqual({ mapping: m });
  });
  it("keeps '=' inside the column", () => {
    expect(textToMapping("source_key=a=b")).toEqual({ mapping: { source_key: "a=b" } });
  });
  it("rejects a missing source_key and half lines", () => {
    expect("error" in textToMapping("name=Name")).toBe(true);
    expect("error" in textToMapping("source_key=id\nname")).toBe(true);
    expect("error" in textToMapping("source_key=id\n=x")).toBe(true);
  });
});
