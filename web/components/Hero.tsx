import type { ReactNode } from "react";

/** s: one short source/date line shown on the chip; src: the full source detail, kept in the sources disclosure. */
export type Chip = { v: ReactNode; k: string; s: string; src: ReactNode };
export type PriceRow = { k: string; v: ReactNode; n: ReactNode };

/**
 * The first screen of a data page, in the order a visitor needs it on a 360 px phone: one claim, the price/status row (what is
 * and is not measured), the page's actions and jump links, two compact data chips (a short source/date line each), the full
 * source detail in one disclosure, then the caveat. Pure server markup: no script, so the hero adds nothing to hydration.
 * The price row states what is not measured; it never implies a number.
 */
export default function Hero({ claim, chips, caveat, price, actions, side }: { claim: string; chips: [Chip, Chip]; caveat?: ReactNode; price?: PriceRow; actions?: ReactNode; side?: ReactNode }) {
  if (side) {
    // Market-led hero: the citywide/area market card IS the first insight (data-hero="price"), so the single-locality price row is not
    // repeated here (it lives in the locality list). Flat DOM + CSS grid areas: on phones the card sits right under the claim; on
    // desktop the claim, actions and the two index chips fill the left column beside the card.
    return (
      <section className="hero has-side" aria-label="Key figures">
        <p className="headline h-head">{claim}</p>
        <div className="h-side" data-hero="price">{side}</div>
        <div className="h-act">{actions}</div>
        <div className="chips h-chips">
          {chips.map((c, i) => (
            <div key={i} className="chip">
              <div className="cv">{c.v}</div>
              <div className="ck">{c.k}</div>
              <div className="cs">{c.s}</div>
            </div>
          ))}
        </div>
        <details className="alt chipsrc h-src">
          <summary>Source detail for both figures</summary>
          <ul className="plain">{chips.map((c, i) => <li key={i}><strong>{c.v}</strong> {c.k}: {c.src}</li>)}</ul>
        </details>
        {caveat ? <div className="caveat h-cav">{caveat}</div> : null}
      </section>
    );
  }
  return (
    <section className="hero" aria-label="Key figures">
      <div className="hero-claim">
        <p className="headline">{claim}</p>
        {price ? (
          <div className="pricerow" data-hero="price">
            <span className="pk">{price.k}</span>
            <strong className="pv">{price.v}</strong>
            <div className="pn">{price.n}</div>
          </div>
        ) : null}
        {actions}
      </div>
      <div className="hero-evidence">
      {side}
      <div className="chips">
        {chips.map((c, i) => (
          <div key={i} className="chip">
            <div className="cv">{c.v}</div>
            <div className="ck">{c.k}</div>
            <div className="cs">{c.s}</div>
          </div>
        ))}
      </div>
      <details className="alt chipsrc">
        <summary>Source detail for both figures</summary>
        <ul className="plain">{chips.map((c, i) => <li key={i}><strong>{c.v}</strong> {c.k}: {c.src}</li>)}</ul>
      </details>
      {caveat ? <div className="caveat">{caveat}</div> : null}
      </div>
    </section>
  );
}
