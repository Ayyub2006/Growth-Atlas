/* The honest footer of a city page: which blocks this city does not show yet, and why. A block with no data is hidden (a visitor moving between cities
   never meets an empty chart); this list says so once, in one place, and each item appears again on its own as soon as its data arrives. */
export type MissingBlock = { block: string; why: string };

export default function DataCoverage({ name, missing }: { name: string; missing: MissingBlock[] }) {
  if (missing.length === 0) return null;
  return (
    <section id="data-coverage" style={{ padding: "48px 0 0" }} aria-labelledby="dc-h">
      <div className="b-w" style={{ display: "grid", gap: "12px" }}>
        <div>
          <span className="b-e" style={{ color: "var(--k-text-FFC857)" }}>Coverage</span>
          <h2 id="dc-h" className="b-h" style={{ fontSize: "24px", fontWeight: 700, marginTop: "4px" }}>What {name} does not have yet</h2>
          <p className="b-src" style={{ margin: "6px 0 0", maxWidth: "70ch" }}>No data available yet for these blocks, so they are not shown. Each one appears here automatically when its data is published.</p>
        </div>
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "10px" }} data-missing-blocks="">
          {missing.map((m) => (
            <li key={m.block} style={{ border: "1px dashed var(--k-border-3A5270)", borderRadius: "12px", padding: "12px 14px", display: "grid", gap: "2px" }}>
              <b style={{ fontSize: "14px" }}>{m.block}</b>
              <span className="b-src" style={{ margin: 0 }}>{m.why}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
