import { describe, expect, it } from "vitest";
import { parseRupees, upfrontTotal } from "@/lib/buyer-cost";

describe("buyer cost planner (every amount buyer-entered; no rate is ever assumed)", () => {
  it("parses Indian-format rupee entries and rejects junk or negatives", () => {
    expect(parseRupees("45,00,000")).toBe(4500000);
    expect(parseRupees(" 12500 ")).toBe(12500);
    expect(parseRupees("")).toBeNull();
    expect(parseRupees("-5")).toBeNull();
    expect(parseRupees("abc")).toBeNull();
    expect(parseRupees("1e9")).toBeNull(); // digits and commas only
  });
  it("totals only the amounts the buyer entered, and says which are still missing", () => {
    const t = upfrontTotal({ price: "45,00,000", stamp: "2,20,500", registration: "", other: "15,000" });
    expect(t.total).toBe(4735500);
    expect(t.parts).toEqual([["price", 4500000], ["stamp", 220500], ["other", 15000]]);
    expect(t.missing).toEqual(["registration"]);
  });
  it("never invents a value: nothing entered means no total", () => {
    expect(upfrontTotal({ price: "", stamp: "", registration: "", other: "" })).toEqual({ total: null, parts: [], missing: ["price", "stamp", "registration"], invalid: [], pending: [] });
  });
});

describe("buyer cost planner: strict input", () => {
  it("accepts plain digits and correct Indian or Western grouping only", () => {
    expect(parseRupees("1,000")).toBe(1000);
    expect(parseRupees("12,34,567")).toBe(1234567);
    expect(parseRupees("1,234,567")).toBe(1234567);
    for (const bad of ["1,,2", "12,3", ",100", "100,", "1,00", "1,0000", "45,00,00"]) expect(parseRupees(bad), bad).toBeNull();
  });
  it("rejects an amount beyond safe integers, and a SUM that overflows gives no total", () => {
    expect(parseRupees("99999999999999999")).toBeNull();
    const big = String(Number.MAX_SAFE_INTEGER - 1);
    const t = upfrontTotal({ price: big, stamp: big, registration: "1", other: "" });
    expect(t.total).toBeNull();
    expect(t.overflow).toBe(true);
  });
});

describe("buyer cost planner: an invalid entered amount blocks the total (Third Eye 2026-11-26)", () => {
  const ok = { price: "45,00,000", stamp: "2,10,000", registration: "45,000" };
  it("a malformed optional 'other' (12,3) gives NO total and is named as invalid, never silently dropped", () => {
    const t = upfrontTotal({ ...ok, other: "12,3" });
    expect(t.total).toBeNull();
    expect(t.invalid).toEqual(["other"]);
    expect(t.missing).toEqual([]);
  });
  it("corrected to 12,300 it is included in the total", () => {
    const t = upfrontTotal({ ...ok, other: "12,300" });
    expect(t.invalid).toEqual([]);
    expect(t.total).toBe(4500000 + 210000 + 45000 + 12300);
  });
  it("a malformed REQUIRED field is invalid, not 'missing'; an empty one is missing", () => {
    const t = upfrontTotal({ ...ok, stamp: "2,1", registration: "", other: "" });
    expect(t.invalid).toEqual(["stamp"]);
    expect(t.missing).toEqual(["registration"]);
    expect(t.total).toBeNull();
  });
});

describe("buyer cost planner: typing commas is not an error while the field is in focus (Fable r17)", () => {
  const ok = { price: "45,00,000", stamp: "2,10,000", registration: "45,000" };
  it("a valid half-typed amount in the focused field is pending, not invalid, and is not summed", () => {
    for (const half of ["45,", "45,0", "45,00,0", "12,3"]) {
      const t = upfrontTotal({ ...ok, other: half }, "other");
      expect(t.invalid, half).toEqual([]);
      expect(t.pending, half).toEqual(["other"]);
      expect(t.total, half).toBe(4500000 + 210000 + 45000);
    }
  });
  it("the same text OUT of focus is invalid (no total); real junk is invalid even in focus", () => {
    expect(upfrontTotal({ ...ok, other: "12,3" }).invalid).toEqual(["other"]);
    expect(upfrontTotal({ ...ok, other: "12,3" }).total).toBeNull();
    expect(upfrontTotal({ ...ok, other: "1,,2" }, "other").invalid).toEqual(["other"]);
    expect(upfrontTotal({ ...ok, other: "-5" }, "other").invalid).toEqual(["other"]);
  });
});

