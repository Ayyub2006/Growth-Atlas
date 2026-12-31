/** The footer of every report block, aware of what is being measured (Third Eye 2026-11-27): a sample size only where one exists.
 *  projects: "Matched projects: 59 of 2,684 · measure · date"; listings: "Listings n = 112 · measure · as of date";
 *  index: "source · period · coverage" (no N: an index has no sample here); context: "source · period · note". */
export type Basis =
  | { kind: "projects"; matched: number; total?: number | null; measure: string; date?: string | null; note?: string }
  | { kind: "listings"; n: number; measure: string; asOf?: string | null; note?: string }
  | { kind: "index"; source: string; period: string; coverage: string; note?: string }
  | { kind: "context"; source: string; period?: string | null; note?: string };

const n0 = (v: number) => v.toLocaleString("en-IN");

export function basisText(b: Basis): string {
  const tail = (...parts: (string | null | undefined)[]) => parts.filter((x): x is string => !!x).join(" · ");
  switch (b.kind) {
    case "projects": return tail(`Matched projects: ${n0(b.matched)}${b.total != null ? ` of ${n0(b.total)}` : ""}`, b.measure, b.date, b.note);
    case "listings": return tail(`Listings n = ${n0(b.n)}`, b.measure, b.asOf ? `as of ${b.asOf}` : null, b.note);
    case "index": return tail(b.source, b.period, b.coverage, b.note);
    case "context": return tail(b.source, b.period, b.note);
  }
}
