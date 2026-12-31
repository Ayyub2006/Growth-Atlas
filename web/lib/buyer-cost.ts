/** Gujarat buyer cost planner: sums amounts the BUYER types in (from the official registration form / Jantri service).
 *  Nothing is prefilled and no rate is ever assumed; an empty field is reported as missing, never as zero. */
export type CostField = "price" | "stamp" | "registration" | "other";
export const REQUIRED: CostField[] = ["price", "stamp", "registration"];

// Plain digits, or correctly grouped: Indian (12,34,567) or Western (1,234,567). "1,,2" or "12,3" is a typo, not 12.
const RUPEES = /^(\d+|\d{1,2}(,\d{2})*,\d{3}|\d{1,3}(,\d{3})+)$/;
/** Rupees as typed. Signs, decimals, exponents, malformed grouping and amounts beyond safe integers are rejected. */
export function parseRupees(s: string): number | null {
  const t = s.trim();
  if (!RUPEES.test(t)) return null;
  const n = Number(t.replace(/,/g, ""));
  return Number.isSafeInteger(n) ? n : null;
}

/** The upfront total. `missing` = required fields left EMPTY; `invalid` = any field with text that is not an amount (incl. the
 *  optional one). While anything is invalid there is NO total: a sum that silently skips a typed charge looks complete. */
// A grouped amount still being typed: digits and single commas, no leading comma ("45,", "45,00,0"). Only for the field
// in focus; the same text after blur is invalid (Fable r17: a flashing error on every comma keystroke).
const TYPING = /^\d+(,\d+)*,?$/; // single commas only: "1,,2" is junk even while typing

export function upfrontTotal(v: Record<CostField, string>, focused?: CostField | null): { total: number | null; parts: [CostField, number][]; missing: CostField[]; invalid: CostField[]; pending: CostField[]; overflow?: true } {
  const parts = (["price", "stamp", "registration", "other"] as CostField[])
    .map((k) => [k, parseRupees(v[k] ?? "")] as const)
    .filter((p): p is readonly [CostField, number] => p[1] !== null)
    .map(([k, n]) => [k, n] as [CostField, number]);
  const bad = (["price", "stamp", "registration", "other"] as CostField[]).filter((k) => (v[k] ?? "").trim() !== "" && parseRupees(v[k]) === null);
  const pending = bad.filter((k) => k === focused && TYPING.test((v[k] ?? "").trim()));
  const invalid = bad.filter((k) => !pending.includes(k));
  const missing = REQUIRED.filter((k) => (v[k] ?? "").trim() === "");
  const sum = parts.reduce((a, [, n]) => a + n, 0);
  if (invalid.length) return { total: null, parts, missing, invalid, pending };
  if (!Number.isSafeInteger(sum)) return { total: null, parts, missing, invalid, pending, overflow: true }; // never format an imprecise total
  return { total: parts.length ? sum : null, parts, missing, invalid, pending };
}
