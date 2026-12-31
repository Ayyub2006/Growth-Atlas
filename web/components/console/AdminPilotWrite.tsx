"use client";
import { useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import StepUp from "./StepUp";

function useCall() {
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  async function call(path: string, body: unknown, ok: (d: Record<string, unknown>) => string) {
    setBusy(true); setMsg("");
    const r = await authCall<Record<string, unknown>>(path, "POST", body);
    setMsg(r.ok ? ok(r.data) : failText(r));
    setBusy(false);
  }
  return { msg, busy, call };
}

function Onboard() {
  const { msg, busy, call } = useCall();
  const [invite, setInvite] = useState("");
  function go(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const f = new FormData(e.currentTarget); setInvite("");
    void call("/admin/pilot/advertisers", { name: f.get("name"), kind: f.get("kind"), email: f.get("email") }, (d) => { setInvite(`${window.location.origin}${String(d.invite_url ?? "")}`); return "Advertiser created. Send the invite link to the owner now; it is shown once. They open it, sign in with the invited email address and accept."; });
  }
  return (
    <form className="card" onSubmit={go} aria-labelledby="po-h"><h2 id="po-h" style={{ fontSize: "1.125rem" }}>Onboard an advertiser</h2>
      <div className="field"><label htmlFor="po-n">Name</label><input id="po-n" name="name" required maxLength={120} /></div>
      <div className="field"><label htmlFor="po-k">Kind</label><select id="po-k" name="kind"><option value="project">Project</option><option value="broker">Broker</option></select></div>
      <div className="field"><label htmlFor="po-e">Login email</label><input id="po-e" name="email" type="email" required maxLength={254} autoComplete="off" /></div>
      <button className="btn" disabled={busy}>Create and invite</button>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
      {invite ? <p>Invite link (one time): <output>{invite}</output></p> : null}
    </form>
  );
}

function Creative() {
  const { msg, busy, call } = useCall();
  const [id, setId] = useState("");
  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState(false);
  const base = `/admin/pilot/creatives/${encodeURIComponent(id)}`;
  return (
    <section className="card" aria-labelledby="pc-h"><h2 id="pc-h" style={{ fontSize: "1.125rem" }}>Review a creative</h2>
      <div className="field"><label htmlFor="pc-id">Creative number</label><input id="pc-id" inputMode="numeric" pattern="[0-9]+" value={id} onChange={(e) => setId(e.target.value)} /></div>
      <div className="field"><label><input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} /> I checked the broker&apos;s RERA agent number</label></div>
      <button type="button" className="btn" disabled={busy || !id || !confirm} onClick={() => void call(`${base}/verify-agent`, { confirm: true }, () => "Agent number recorded as checked.")}>Mark agent verified</button>{" "}
      <button type="button" className="btn" disabled={busy || !id} onClick={() => void call(`${base}/approve`, {}, () => "Approved.")}>Approve</button>
      <div className="field"><label htmlFor="pc-r">Reason (to reject)</label><input id="pc-r" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></div>
      <button type="button" className="btn" disabled={busy || !id || !reason.trim()} onClick={() => void call(`${base}/reject`, { reason }, () => "Rejected.")}>Reject</button>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
    </section>
  );
}

function Book() {
  const { msg, busy, call } = useCall();
  function go(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); const f = new FormData(e.currentTarget);
    void call("/admin/pilot/bookings", { ad_id: Number(f.get("ad_id")), page: f.get("page"), start: f.get("start"), lane: Number(f.get("lane") || 0), weeks: Number(f.get("weeks") || 1) }, (d) => `Booked (placement ${String(d.placement_id)}).`);
  }
  return (
    <form className="card" onSubmit={go} aria-labelledby="pb-h"><h2 id="pb-h" style={{ fontSize: "1.125rem" }}>Book guaranteed weeks</h2>
      <div className="field"><label htmlFor="pb-a">Approved creative number</label><input id="pb-a" name="ad_id" inputMode="numeric" required /></div>
      <div className="field"><label htmlFor="pb-p">Page path</label><input id="pb-p" name="page" required maxLength={200} placeholder="gujarat/ahmedabad/bopal" /></div>
      <div className="field"><label htmlFor="pb-s">Start (a Monday)</label><input id="pb-s" name="start" type="date" required /></div>
      <div className="field"><label htmlFor="pb-l">Lane</label><input id="pb-l" name="lane" type="number" min={0} defaultValue={0} /></div>
      <div className="field"><label htmlFor="pb-w">Weeks (1 to 26)</label><input id="pb-w" name="weeks" type="number" min={1} max={26} defaultValue={1} /></div>
      <button className="btn" disabled={busy}>Book</button>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
    </form>
  );
}

/** Pilot-ads writes from the old pilot admin: onboard an advertiser, verify/approve/reject a creative, book weeks. Each is audited against the signed-in admin. */
export default function PilotManage() {
  return <StepUp><h1>Pilot ads: manage</h1><p className="sub">Changes here are recorded in the activity log.</p><Onboard /><div style={{ height: 16 }} /><Creative /><div style={{ height: 16 }} /><Book /></StepUp>;
}
