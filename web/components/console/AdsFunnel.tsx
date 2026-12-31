"use client";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { pl } from "@/lib/console-types";
import { AdsFrame, words, type AdsFunnelRow, type AdsPlacement } from "./AdsShared";

const n = (v: number) => v.toLocaleString("en-IN");

function Placements() {
  const [rows, setRows] = useState<AdsPlacement[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { let live = true; authCall<{ placements: AdsPlacement[] }>("/advertiser/placements").then((r) => { if (!live) return; if (r.ok) setRows(r.data.placements); else setErr(failText(r)); }); return () => { live = false; }; }, []);
  if (err) return <p className="err" role="alert">{err}</p>;
  if (!rows) return <p className="sub" role="status">Loading placements</p>;
  return (
    <section className="card" aria-labelledby="pl-h"><h2 id="pl-h" style={{ fontSize: "1.125rem" }}>Placements ({pl(rows.length, "placement")})</h2>
      {rows.length ? (
        <div className="auth-scroll" role="region" aria-label="Placements" tabIndex={0}><table className="plain-table">
          <thead><tr><th scope="col">Creative</th><th scope="col">Page</th><th scope="col">Slot</th><th scope="col">Dates (IST)</th><th scope="col">State</th></tr></thead>
          <tbody>{rows.map((p) => <tr key={p.placement_id}><th scope="row">{p.headline ?? "Untitled"}<br /><span className="sub">{words(p.ad_status)}</span></th><td><code>{p.page_path}</code></td><td>{p.slot}</td><td>{p.from} to {p.last_day}</td><td>{p.state}</td></tr>)}</tbody>
        </table></div>
      ) : <p className="sub">No placements yet. A placement is booked once a creative is approved.</p>}
    </section>
  );
}

function Funnel() {
  const [rows, setRows] = useState<AdsFunnelRow[] | null>(null);
  const [range, setRange] = useState<{ from: string; to: string } | null>(null);
  const [msg, setMsg] = useState("");
  const load = useCallback(async (from?: string, to?: string) => {
    const q = new URLSearchParams();
    if (from) q.set("from", from);
    if (to) q.set("to", to);
    const qs = q.toString();
    const r = await authCall<{ from: string; to: string; rows: AdsFunnelRow[] }>(`/advertiser/funnel${qs ? `?${qs}` : ""}`);
    if (r.ok) { setRows(r.data.rows); setRange({ from: r.data.from, to: r.data.to }); setMsg(""); } else setMsg(failText(r));
  }, []);
  useEffect(() => { void load(); }, [load]);
  function apply(e: FormEvent<HTMLFormElement>) { e.preventDefault(); const f = new FormData(e.currentTarget); void load(String(f.get("from") || ""), String(f.get("to") || "")); }
  return (
    <section className="card" style={{ marginTop: 16 }} aria-labelledby="fn-h"><h2 id="fn-h" style={{ fontSize: "1.125rem" }}>Funnel</h2>
      <form onSubmit={apply} style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "end" }}>
        <div className="field"><label htmlFor="fn-from">From</label><input id="fn-from" name="from" type="date" key={range?.from} defaultValue={range?.from} /></div>
        <div className="field"><label htmlFor="fn-to">To</label><input id="fn-to" name="to" type="date" key={range?.to} defaultValue={range?.to} /></div>
        <button className="btn" style={{ marginBottom: 8 }}>Show</button>
      </form>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
      {rows ? (rows.length ? (
        <div className="auth-scroll" role="region" aria-label="Funnel by placement" tabIndex={0}><table className="plain-table">
          <thead><tr><th scope="col">Creative and page</th><th scope="col">Eligible</th><th scope="col">Served</th><th scope="col">Viewable</th><th scope="col">Opens</th><th scope="col">Click rate</th><th scope="col">Form starts</th><th scope="col">Verified leads</th><th scope="col">Page forecast per day</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.placement_id}><th scope="row">{r.headline ?? "Untitled"}<br /><span className="sub">{r.page_path}, {r.slot}</span></th><td>{n(r.eligible)}</td><td>{n(r.served)}</td><td>{n(r.viewable)}</td><td>{n(r.opens)}</td><td>{r.ctr ?? "n/a"}</td><td>{n(r.form_starts)}</td><td>{n(r.verified_leads)}</td><td>{r.forecast_per_day === null ? "after 28 days" : n(r.forecast_per_day)}</td></tr>)}</tbody>
        </table></div>
      ) : <p className="sub">No placements in this range.</p>) : <p className="sub" role="status">Loading funnel</p>}
      <p className="b-src">Viewable impressions are reported by the visitor&apos;s browser. Days are IST. The forecast appears once the page has 28 days of measured views.</p>
    </section>
  );
}

/** Where the advertiser's creatives run, and what each stage of the funnel counted. Own placements only (the API reads the advertiser from the session). */
export default function AdsFunnel() {
  return <AdsFrame title="Placements and funnel" current="/account/ads/funnel"><Placements /><Funnel /></AdsFrame>;
}
