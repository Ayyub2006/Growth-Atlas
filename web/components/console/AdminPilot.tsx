"use client";
import { useEffect, useState } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { pct, pl, type PilotBookings, type PilotFunnel, type PilotGate } from "@/lib/console-types";
import StepUp from "./StepUp";

const n = (v: number) => v.toLocaleString("en-IN");


/** Release a booking: removed when it has not started, ended today when it is running. A reason is required and kept in the audit log. */
function Release({ id, onDone }: { id: number; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  async function go() {
    setBusy(true); setMsg("");
    const r = await authCall<{ outcome: string }>(`/admin/pilot/bookings/${id}/cancel`, "POST", { reason });
    if (r.ok) onDone(); else setMsg(failText(r));
    setBusy(false);
  }
  return (
    <details><summary>Release</summary>
      <div className="field"><label htmlFor={`rel-${id}`}>Reason</label><input id={`rel-${id}`} value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} /></div>
      <button type="button" className="btn" disabled={busy || !reason.trim()} onClick={() => void go()}>Cancel booking</button>
      <span role="alert" className="err">{msg}</span>
    </details>
  );
}

/** Pilot-ads views: launch gate, bookings and funnels. Every number comes from the admin API (admin session and a fresh authenticator code, checked again in the database). */
function Body() {
  const [gate, setGate] = useState<PilotGate | null>(null);
  const [book, setBook] = useState<PilotBookings | null>(null);
  const [fun, setFun] = useState<PilotFunnel | null>(null);
  const [err, setErr] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    const fail = (r: Parameters<typeof failText>[0]) => { if (live) setErr(failText(r)); };
    authCall<PilotGate>("/admin/pilot/gate").then((r) => { if (r.ok) { if (live) setGate(r.data); } else fail(r); });
    authCall<PilotBookings>("/admin/pilot/bookings").then((r) => { if (r.ok) { if (live) setBook(r.data); } else fail(r); });
    authCall<PilotFunnel>("/admin/pilot/funnels").then((r) => { if (r.ok) { if (live) setFun(r.data); } else fail(r); });
    return () => { live = false; };
  }, [tick]);
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  if (err) return <p className="err" role="alert">{err}</p>;
  if (!gate || !book || !fun) return <p className="sub" role="status">Loading</p>;
  return (
    <>
      <h1>Pilot ads</h1>
      <p className="sub">Launch gate, bookings and funnels for the pilot advertisers. Approving creatives and booking weeks is under Ads: review and bookings.</p>
      <section className="card" aria-labelledby="pg-h"><h2 id="pg-h" style={{ fontSize: "1.125rem" }}>Launch gate: {gate.ready ? "ready" : "not ready yet"}</h2>
        <ul className="auth-audit">{gate.checks.map((c) => <li key={c.id}><b>{c.ok ? "Pass" : "Not yet"}</b> {c.label}: {n(c.value)} of {n(c.need)} needed</li>)}</ul>
        <p className="b-src">The data checks only; the deploy script also checks provenance, performance and messaging.</p>
      </section>
      <section className="card" style={{ marginTop: 16 }} aria-labelledby="pf-h"><h2 id="pf-h" style={{ fontSize: "1.125rem" }}>Funnels, {fun.from} to {fun.to}</h2>
        {fun.totals.length ? (
          <div className="auth-scroll" role="region" aria-label="Funnel totals by advertiser" tabIndex={0}><table className="plain-table"><thead><tr><th scope="col">Advertiser</th><th scope="col">Eligible</th><th scope="col">Served</th><th scope="col">Viewable</th><th scope="col">Opens</th><th scope="col">Open rate</th><th scope="col">Form starts</th><th scope="col">Verified leads</th></tr></thead>
            <tbody>{fun.totals.map((t) => <tr key={t.advertiser}><th scope="row">{t.advertiser}</th><td>{n(t.eligible)}</td><td>{n(t.served)}</td><td>{n(t.viewable)}</td><td>{n(t.opens)}</td><td>{pct(t.opens, t.viewable)}</td><td>{n(t.form_starts)}</td><td>{n(t.verified_leads)}</td></tr>)}</tbody></table></div>
        ) : <p className="sub">No placements in this range.</p>}
        <p className="b-src">Viewability is reported by the visitor&apos;s browser (pilot). Days are IST.</p>
      </section>
      <section className="card" style={{ marginTop: 16 }} aria-labelledby="pb-h"><h2 id="pb-h" style={{ fontSize: "1.125rem" }}>Bookings ({pl(book.placements.length, "placement")}, {pl(book.approved_ads, "approved creative")}, {pl(book.holds.length, "live hold")})</h2>
        <div className="auth-scroll" role="region" aria-label="Placements" tabIndex={0}><table className="plain-table"><thead><tr><th scope="col">Advertiser</th><th scope="col">Page</th><th scope="col">Slot</th><th scope="col">Lane</th><th scope="col">From</th><th scope="col">To (exclusive)</th><th scope="col">Priority</th><th scope="col">Release</th></tr></thead>
          <tbody>{book.placements.map((p) => <tr key={p.id}><th scope="row">{p.advertiser}</th><td><code>{p.page_path}</code></td><td>{p.slot}</td><td>{p.lane}</td><td>{p.from}</td><td>{p.to_exclusive}</td><td>{p.priority ?? "standard"}</td><td>{p.to_exclusive > today ? <Release id={p.id} onDone={() => setTick((t) => t + 1)} /> : "ended"}</td></tr>)}</tbody></table></div>
      </section>
    </>
  );
}
export default function AdminPilot() { return <StepUp><Body /></StepUp>; }
