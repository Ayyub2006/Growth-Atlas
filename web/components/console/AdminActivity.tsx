"use client";
import { useEffect, useState } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { ist, type AdminWrite, type AuditEvent } from "@/lib/console-types";
import StepUp from "./StepUp";

function Body() {
  const [ev, setEv] = useState<AuditEvent[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { let live = true; authCall<{ events: AuditEvent[] }>("/admin/audit").then((r) => { if (!live) return; if (r.ok) setEv(r.data.events); else setErr(failText(r)); }); return () => { live = false; }; }, []);
  const [wr, setWr] = useState<AdminWrite[] | null>(null);
  useEffect(() => { let live = true; authCall<{ writes: AdminWrite[] }>("/admin/writes").then((r) => { if (live && r.ok) setWr(r.data.writes); }); return () => { live = false; }; }, []);
  if (err) return <p className="err" role="alert">{err}</p>;
  if (!ev) return <p className="sub" role="status">Loading</p>;
  return (
    <>
      <h1>Activity</h1>
      <p className="sub">The last {ev.length} account events: sign-ups, sign-ins, role and status changes, authenticator steps. Member ids only; no address is shown.</p>
      <div className="card"><div className="auth-scroll" role="region" aria-label="Activity" tabIndex={0}>
        <table className="plain-table"><thead><tr><th scope="col">When (IST)</th><th scope="col">Event</th><th scope="col">Member</th><th scope="col">By</th><th scope="col">Detail</th></tr></thead>
          <tbody>{ev.map((e, i) => <tr key={i}><td>{ist(e.at)}</td><th scope="row">{e.action.replace(/_/g, " ")}</th><td>{e.target ?? ""}</td><td>{e.actor ? `member ${e.actor}` : "the server"}</td><td>{e.detail ? Object.entries(e.detail).map(([k, v]) => `${k}: ${v}`).join(", ") : ""}</td></tr>)}</tbody></table>
      </div></div>
      {wr && wr.length ? (
        <section className="card" style={{ marginTop: 16 }} aria-labelledby="aw-h"><h2 id="aw-h" style={{ fontSize: "1.125rem" }}>Admin writes</h2>
          <div className="auth-scroll" role="region" aria-label="Admin writes" tabIndex={0}><table className="plain-table"><thead><tr><th scope="col">When (IST)</th><th scope="col">Route</th><th scope="col">Target</th><th scope="col">By</th></tr></thead>
            <tbody>{wr.map((w, i) => <tr key={i}><td>{ist(w.at)}</td><th scope="row"><code>{w.route}</code></th><td>{w.target ?? ""}</td><td>member {w.actor}</td></tr>)}</tbody></table></div>
        </section>
      ) : null}
    </>
  );
}
export default function AdminActivity() { return <StepUp><Body /></StepUp>; }
