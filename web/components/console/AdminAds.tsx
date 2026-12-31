"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { authCall, failText } from "@/lib/auth-client";
import type { Overview } from "@/lib/console-types";
import StepUp from "./StepUp";

const n = (v: number) => v.toLocaleString("en-IN");

function Body() {
  const [o, setO] = useState<Overview | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { let live = true; authCall<Overview>("/admin/overview").then((r) => { if (!live) return; if (r.ok) setO(r.data); else setErr(failText(r)); }); return () => { live = false; }; }, []);
  if (err) return <p className="err" role="alert">{err}</p>;
  if (!o) return <p className="sub" role="status">Loading</p>;
  const a = o.ads;
  return (
    <>
      <h1>Advertisers</h1>
      <p className="sub">The advertiser pipeline today. Advertiser accounts are by invitation only: each is bound to one advertiser on the server.</p>
      <ul className="dk-row" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }} aria-label="Advertising numbers">
        <li className="dk"><b>{n(a.advertisers)}</b><span>advertisers</span></li>
        <li className="dk"><b>{n(Object.values(a.ads_by_status).reduce((x, y) => x + y, 0))}</b><span>creatives</span></li>
        <li className="dk"><b>{n(a.live_placements)}</b><span>live placements today</span></li>
        <li className="dk"><b>{n(a.leads)}</b><span>leads in the CRM</span></li>
      </ul>
      <section className="card" style={{ marginTop: 16 }}>
        <h2 style={{ fontSize: "1.125rem" }}>Creatives by review state</h2>
        {Object.keys(a.ads_by_status).length ? <ul className="auth-audit">{Object.entries(a.ads_by_status).map(([k, v]) => <li key={k}><b>{n(v)}</b> {k}</li>)}</ul> : <p className="sub">No creatives yet.</p>}
        <p className="b-src">Creative review and bookings are under <Link href="/account/admin/pilot/manage">Ads: review and bookings</Link>. Nothing is charged or published without an admin approval.</p>
      </section>
    </>
  );
}
export default function AdminAds() { return <StepUp><Body /></StepUp>; }
