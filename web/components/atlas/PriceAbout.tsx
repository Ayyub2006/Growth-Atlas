/* "About this range" disclosure for board price cards (ERR-003: lost in the board redesign). Native <details>: works by
   keyboard (Tab, Enter) and without JS; brief, never naming or counting sources. */
export default function PriceAbout({ id, limited = false, children }: { id?: string; limited?: boolean; children?: React.ReactNode }) {
  return (
    <details className="why b-src" id={id} style={{ fontSize: "13px" }}>
      <summary style={{ cursor: "pointer", minHeight: "32px", display: "inline-flex", alignItems: "center", textDecoration: "underline", textUnderlineOffset: "3px" }}>About this range</summary>
      <ul style={{ margin: "6px 0 0", paddingLeft: "18px", display: "grid", gap: "4px" }}>
        <li>Asking-price data from public listings, not registered sale prices; asking prices often sit above what homes sell for.</li>
        <li>{limited ? "Limited data: with 2 to 4 listings only the observed range is shown, so treat it as a rough indication." : "With 20 or more listings the figure is the middle 80% of asking prices; with fewer it is the full observed range, which can be broad."}</li>
        <li>Prices vary widely by size, floor and condition: a range, not a valuation. Each figure shows its own listing count and collection date.</li>
      </ul>
      {children}
    </details>
  );
}
