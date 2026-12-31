/* Home map metric switch (r14, backlog item 1). Two stated metrics, each with its own legend and date, never blended:
   RERA projects registered by state (17 Mar 2025, the default: closest to "where activity is") and price-index market
   coverage. Native radios + CSS :has() — it works without JavaScript and from the keyboard (arrow keys). A browser without
   :has() shows both maps stacked and hides the switch. A link to an anchor inside the hidden panel selects that panel
   (OPEN_TARGET in app/layout.tsx). */
import type { ReactNode } from "react";

export default function IndiaMapSwitch({ rera, coverage }: { rera: ReactNode; coverage: ReactNode }) {
  return (
    <div id="india-map" data-map-switch="" style={{ flex: "1.5 1 520px", minWidth: 0, display: "flex", flexDirection: "column", gap: "12px", scrollMarginTop: "72px" }}>
      <fieldset className="mapswitch">
        <legend>Map shows</legend>
        <label><input type="radio" name="india-map-metric" id="ms-rera" defaultChecked /> RERA projects registered by state · 17 Mar 2025</label>
        <label><input type="radio" name="india-map-metric" id="ms-cov" /> Price-index market coverage</label>
      </fieldset>
      <div data-panel="rera" data-radio="ms-rera" data-rera-pair="" style={{ display: "flex", flexWrap: "wrap", gap: "20px", alignItems: "stretch" }}>{rera}</div>
      <div data-panel="cov" data-radio="ms-cov" style={{ display: "flex" }}>{coverage}</div>
    </div>
  );
}
