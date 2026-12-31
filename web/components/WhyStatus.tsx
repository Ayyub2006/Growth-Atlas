import { Info } from "lucide-react";
import type { ReactNode } from "react";
import type { PriceNumber } from "@/lib/api";
import { basisText, reasonLines } from "@/lib/reasons";

/** Native disclosure: keyboard-operable with Enter or Space, no script. Same pattern on every price card. */
export default function WhyStatus({ price, id, extra }: { price: Pick<PriceNumber, "tier" | "status_reasons" | "ptype" | "area_basis" | "date_basis">; id: string; extra?: ReactNode }) {
  const lines = reasonLines(price.status_reasons, price.tier);
  const facts = [
    price.ptype ? `property type: ${price.ptype}` : null,
    basisText(price.area_basis) ? `measured on ${basisText(price.area_basis)}` : null,
  ].filter((f): f is string => !!f);
  return (
    <details className="why" id={id}>
      <summary><Info size={16} strokeWidth={1.75} aria-hidden="true" /> {price.tier === "range" ? "About this range" : "About this status"}</summary>
      {lines.length > 0 && <ul className="plain">{lines.map((l) => <li key={l}>{l}</li>)}</ul>}
      {facts.length > 0 && <p className="sub" style={{ margin: 0 }}>{facts.join("; ")}.</p>}
      {extra}
      {lines.length === 0 && facts.length === 0 && <p className="sub" style={{ margin: 0 }}>A possible range, not an exact price.</p>}
    </details>
  );
}
