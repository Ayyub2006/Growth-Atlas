"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { dmy, inr, MISSING } from "@/lib/format";
import { basisLabel, hasEvidence, LENS_TYPES, nearbyWithData, pickType, typeLabel, type LensData, type LensType, type NearbyResult } from "@/lib/lens";
import { formatPrice } from "@/lib/price";

const cap1 = (x: string): string => (x ? x[0].toUpperCase() + x.slice(1) : x);

const PROBE_BUDGET = 10_000_000; // availability only: whether a range exists does not depend on the budget
type Probe = Record<LensType, LensData | null>;
const getJson = (url: string, signal: AbortSignal) => fetch(url, { signal }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))));
const MIN_LAKH = 5, MAX_LAKH = 1000, COMMIT_IDLE_MS = 600;
/** A whole number of lakh inside the allowed range, else null. Only such a value may become the committed budget. */
const validLakh = (draft: string): number | null => (/^\d{1,4}$/.test(draft.trim()) && Number(draft) >= MIN_LAKH && Number(draft) <= MAX_LAKH ? Number(draft) : null);
const lensUrl = (budget: number, areas: string[], city: string, type: LensType) => `/api/v1/budget-lens?budget_inr=${budget}&areas=${areas.join(",")}&city=${encodeURIComponent(city)}&type=${type}`;

export default function BudgetLens({ city, options, initial, initialType }: { city: string; options: { slug: string; name: string }[]; initial: string[]; initialType?: LensType }) {
  const [lakh, setLakh] = useState(75); // the COMMITTED budget: the only value a request or a result ever uses
  const [draft, setDraft] = useState("75"); // what the field shows while it is being edited
  const idle = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [areas, setAreas] = useState<string[]>(initial);
  const [type, setType] = useState<LensType>(initialType ?? "flat"); // the page names a lead property type: the lens starts on it
  const [probe, setProbe] = useState<Probe | null>(null);
  const [lens, setLens] = useState<{ type: LensType; budget: number; data: LensData } | null>(null);
  const [nearby, setNearby] = useState<NearbyResult | null>(null);
  const [error, setError] = useState(false);

  // 1. which property types have evidence for the chosen areas (one request per type, each carrying `type`)
  useEffect(() => {
    const ctl = new AbortController();
    setProbe(null); setLens(null); setNearby(null); setError(false);
    Promise.all(LENS_TYPES.map((t) => getJson(lensUrl(PROBE_BUDGET, areas, city, t.id), ctl.signal) as Promise<LensData>))
      .then((all) => setProbe({ flat: all[0], house: all[1], plot: all[2] }))
      .catch((e) => { if (e.name !== "AbortError") setError(true); });
    return () => ctl.abort();
  }, [areas, city]);

  const avail: Record<LensType, boolean> = { flat: hasEvidence(probe?.flat), house: hasEvidence(probe?.house), plot: hasEvidence(probe?.plot) };
  const noEvidence = !!probe && !avail.flat && !avail.house && !avail.plot;
  const active = probe ? pickType(avail, type) : null;

  useEffect(() => { if (active && active !== type) setType(active); }, [active, type]);

  // 2. the result for the chosen type and budget
  useEffect(() => {
    if (!active) return;
    const ctl = new AbortController();
    getJson(lensUrl(lakh * 100000, areas, city, active), ctl.signal)
      .then((data: LensData) => setLens({ type: active, budget: lakh, data }))
      .catch((e) => { if (e.name !== "AbortError") setError(true); });
    return () => ctl.abort();
  }, [lakh, areas, city, active]);

  // 3. with no evidence anywhere: nearby areas that have some, from the city lists (only fetched in this state)
  useEffect(() => {
    if (!noEvidence) return;
    const ctl = new AbortController();
    Promise.all(LENS_TYPES.map((t) => getJson(`/api/v1/cities/${encodeURIComponent(city)}/localities?sort=projects&type=${t.id}`, ctl.signal).then((j: { localities: { slug: string; name: string; url: string; price: { tier: string } }[] }) => [t.id, j.localities.map((l) => ({ slug: l.slug, name: l.name, url: l.url, tier: l.price.tier }))] as const)))
      .then((all) => setNearby(nearbyWithData(Object.fromEntries(all), options.map((o) => o.slug), areas, 3)))
      .catch((e) => { if (e.name !== "AbortError") setNearby({ nearby: [], other: [] }); });
    return () => ctl.abort();
  }, [noEvidence, city, areas, options]);

  /** Edit freely; a valid draft is committed after a short pause (spinner clicks included), an invalid one never is. */
  const onDraft = (v: string) => {
    setDraft(v);
    if (idle.current) clearTimeout(idle.current);
    const ok = validLakh(v);
    if (ok !== null) idle.current = setTimeout(() => setLakh(ok), COMMIT_IDLE_MS);
  };
  /** Blur or Enter: clamp an out-of-range number, restore the last committed value for an empty/garbage one, and commit now. */
  const commitDraft = () => {
    if (idle.current) clearTimeout(idle.current);
    const n = Number(draft);
    const next = draft.trim() === "" || !Number.isFinite(n) ? lakh : Math.min(MAX_LAKH, Math.max(MIN_LAKH, Math.round(n)));
    setDraft(String(next));
    setLakh(next);
  };
  useEffect(() => () => { if (idle.current) clearTimeout(idle.current); }, []);

  const toggle = (slug: string, on: boolean) => {
    if (on && areas.length >= 3) return;
    if (!on && areas.length <= 1) return;
    setAreas(on ? [...areas, slug] : areas.filter((a) => a !== slug));
  };
  const settled = draft.trim() === String(lakh); // the field shows exactly the committed budget
  const shown = settled && lens && lens.type === active && lens.budget === lakh ? lens.data : null; // a result is never shown under another type or under a budget the field does not show
  const names = options.filter((o) => areas.includes(o.slug)).map((o) => o.name);

  return (
    <div>
      <h2>Budget lens</h2>
      <p className="sub">What size range a budget buys, from asking-price ranges only. Pick 1 to 3 areas.</p>
      <div className="lens-body">
        {!probe && !error && <p className="sub" role="status">Checking which property types have prices for these areas.</p>}
        {error && <div className="empty">The Budget lens is unavailable right now. The rest of the page is unaffected.</div>}
        {probe && !noEvidence && (
          <div className="toolbar">
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="bl-b">Budget (₹ lakh)</label>
              <input id="bl-b" type="number" min={MIN_LAKH} max={MAX_LAKH} step={5} value={draft} style={{ width: 140 }} onChange={(e) => onDraft(e.target.value)} onBlur={commitDraft} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commitDraft(); } }} />
            </div>
            <div className="field" style={{ margin: 0 }}>
              <label htmlFor="bl-t">Property type</label>
              <select id="bl-t" value={active ?? type} onChange={(e) => setType(e.target.value as LensType)}>
                {LENS_TYPES.map((t) => <option key={t.id} value={t.id} disabled={!avail[t.id]}>{avail[t.id] ? t.label : `${t.label} (No data yet)`}</option>)}
              </select>
            </div>
          </div>
        )}
      </div>
      <fieldset className="areas">
        <legend>Areas (up to 3)</legend>
        {options.map((o) => (
          <label key={o.slug} className="check">
            <input type="checkbox" checked={areas.includes(o.slug)} onChange={(e) => toggle(o.slug, e.target.checked)} />
            {o.name}
          </label>
        ))}
      </fieldset>
      <div className="lens-after">{/* reserved: the result, its label and the assumptions arrive in stages and must not push the page down */}
      {noEvidence && (
        <div className="card tight" role="status" data-testid="lens-nodata">
          <strong>Prices for these areas are still being tracked</strong>
          <p className="sub" style={{ margin: "4px 0 8px" }}>{names.join(", ")}: we do not have price data yet for a flat, house or plot, so there is nothing a budget could buy to show. A range appears here as soon as we do.</p>
          <p><Link className="btn" href="/how-we-calculate#tracking">See how price tracking works</Link></p>
          {nearby === null ? <p className="sub">Looking for nearby areas with prices.</p> : (
            <>
              {nearby.nearby.length > 0 ? <AreaList heading="Nearby areas with prices:" items={nearby.nearby} /> : <p className="sub">No nearby area has an asking-price range yet.</p>}
              {nearby.nearby.length === 0 && nearby.other.length > 0 && <AreaList heading="Other areas in this city with prices:" items={nearby.other} />}
            </>
          )}
        </div>
      )}
      {probe && !noEvidence && (
        <>
          {active && <p className="sub" data-testid="lens-label">Showing {active}: each area uses the one area basis it states, and types are never mixed.</p>}
          {!settled && <p className="sub" role="status" data-testid="lens-pending">Press Enter or leave the field to update the result for {draft.trim() === "" ? "your budget" : `${draft.trim()} lakh`}.</p>}
          <div aria-live="polite" className="lens-grid">
            {shown?.areas.map((a) => {
              const typ = a.typical_sizes ?? [];
              const typical = typ.length > 0 ? (
                <ul className="lens-rows">
                  {typ.map((t, i) => (
                    <li key={t.area_basis}>
                      <span className={i === 0 ? "bigv" : "midv"}>{inr(t.size_sqft.low)} – {inr(t.size_sqft.high)} sqft</span>
                      <span className="sub">{cap1(basisLabel(t.area_basis))} · typical {formatPrice({ tier: "range", value: null, low: t.price_typical.low, high: t.price_typical.high })} · {t.n_listings ? `${inr(t.n_listings)} listings` : ""} · {dmy(t.as_of)}</span>
                    </li>
                  ))}
                </ul>
              ) : null;
              if (!("size_sqft_range" in a)) {
                return (
                  <div key={a.slug} className="card tight">
                    <strong>{a.name}</strong>
                    {typical ?? (
                      <p style={{ margin: "4px 0 0" }}>
                        <span className="tag">{a.status === "tracking" ? MISSING : "Updating this area"}</span>
                        <br />Not enough {active} data to show what this budget buys.
                      </p>
                    )}
                  </div>
                );
              }
              return (
                <div key={a.slug} className="card tight">
                  <strong>{a.name}</strong>
                  {typical}
                  {typical ? (
                    <span className="sub lens-full">Full range seen {inr(a.size_sqft_range.low)} – {inr(a.size_sqft_range.high)} sqft{a.area_basis === "unknown" ? ", area measure not stated" : ""}. Indicative.</span>
                  ) : (
                    <>
                      <p className="bigv">about {inr(a.size_sqft_range.low)} to {inr(a.size_sqft_range.high)} sqft</p>
                      <span className="sub">{typeLabel(active ?? "flat", a.area_basis)}: at {formatPrice({ tier: "range", value: null, low: a.price_range.low, high: a.price_range.high })}{a.area_basis === "unknown" ? "" : ` (${basisLabel(a.area_basis)})`}{a.indicative ? ". Indicative range." : ""}</span>
                    </>
                  )}
                </div>
              );
            })}
          </div>
          <details className="alt" open>
            <summary>Assumptions</summary>
            <ul className="plain">
              {(shown?.assumptions ?? ["Asking prices, not sale prices.", "No stamp duty, registration, GST, loan or forecast is included."]).map((t) => <li key={t}>{t}</li>)}
            </ul>
          </details>
        </>
      )}
      </div>
    </div>
  );
}

function AreaList({ heading, items }: { heading: string; items: { slug: string; name: string; url: string; types: string[] }[] }) {
  return (
    <>
      <p style={{ margin: "8px 0 4px" }}>{heading}</p>
      <ul className="plain">{items.map((n) => <li key={n.slug}><a href={n.url}>{n.name}</a> <span className="sub">({n.types.map((t) => t[0].toUpperCase() + t.slice(1)).join(", ")})</span></li>)}</ul>
    </>
  );
}
