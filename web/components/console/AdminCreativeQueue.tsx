"use client";
import { useCallback, useEffect, useState } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { isAdAsset } from "@/lib/adimage";
import { httpsHref, ist, type QueueCreative } from "@/lib/console-types";

const STATUSES = ["submitted", "approved", "rejected", "draft", "paused", "all"] as const;
type Status = (typeof STATUSES)[number];

function Card({ c, onDone }: { c: QueueCreative; onDone: () => void }) {
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState(false);
  const base = `/admin/pilot/creatives/${c.ad_id}`;
  async function act(path: string, body: unknown, done: string) {
    setBusy(true); setMsg("");
    const r = await authCall(path, "POST", body);
    if (r.ok) { setMsg(done); onDone(); } else setMsg(failText(r));
    setBusy(false);
  }
  const href = httpsHref(c.cta_url);
  const waiting = c.status === "submitted";
  return (
    <article className="card" aria-labelledby={`cq-${c.ad_id}`} style={{ marginTop: 16 }}>
      <h2 id={`cq-${c.ad_id}`} style={{ fontSize: "1.125rem" }}>{c.headline}</h2>
      <p className="sub">{c.advertiser} &middot; {c.kind} &middot; slot {c.slot} &middot; creative {c.ad_id} &middot; <b>{c.status}</b> &middot; updated {ist(c.updated_at)}</p>
      {c.image_url && isAdAsset(c.image_url) ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={c.image_url} alt={`Image of the creative: ${c.headline}`} style={{ maxWidth: 320, width: "100%", height: "auto" }} />
      ) : c.image_url ? <p className="b-src">Image: <code>{c.image_url}</code> (not a stored asset, not shown)</p> : <p className="b-src">No image (text creative).</p>}
      {c.body ? <p>{c.body}</p> : null}
      <ul className="auth-audit">
        <li>Call to action: {href ? <a href={href} rel="noopener nofollow noreferrer" target="_blank">{href}</a> : <code>{c.cta_url}</code>}</li>
        <li>RERA {c.kind === "project" ? "project" : "agent"} number: <code>{c.rera_project_no ?? c.rera_agent_no ?? "none"}</code></li>
        <li>Verification: {c.verified ? "passes" : "NOT verified"}{c.kind === "project" ? `; QR ${c.qr_verified ? "decoded and matched" : "is decoded when you approve"}` : `; agent number ${c.agent_verified ? "checked by an admin" : "not checked yet"}`}</li>
        <li>Policy: {c.violations.length ? `violates: ${c.violations.join(", ")}` : "clean"}</li>
        {c.reject_reason ? <li>Rejection reason: {c.reject_reason}</li> : null}
      </ul>
      {c.history.length ? (
        <details><summary>Status history ({c.history.length})</summary>
          <ol className="auth-audit">{c.history.map((h, i) => <li key={i}>{ist(h.at)}: {h.from ?? "new"} to {h.to}{h.actor ? ` by ${h.actor}` : ""}</li>)}</ol>
        </details>
      ) : null}
      {waiting ? (
        <>
          {c.kind === "broker" && !c.agent_verified ? (
            <div className="field"><label><input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} /> I checked this RERA agent number on the register</label>{" "}
              <button type="button" className="btn" disabled={busy || !confirm} onClick={() => void act(`${base}/verify-agent`, { confirm: true }, "Agent number recorded as checked.")}>Mark agent verified</button></div>
          ) : null}
          <button type="button" className="btn" disabled={busy} onClick={() => void act(`${base}/approve`, {}, "Approved.")}>Approve</button>
          <div className="field"><label htmlFor={`cr-${c.ad_id}`}>Reason shown to the advertiser (required to reject)</label><input id={`cr-${c.ad_id}`} required value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></div>
          <button type="button" className="btn" disabled={busy || !reason.trim()} onClick={() => void act(`${base}/reject`, { reason }, "Rejected.")}>Reject</button>
        </>
      ) : null}
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
    </article>
  );
}

/** The review queue: creatives waiting for review (or any state), each with the full creative, checks and history, and approve / reject beside it. */
export default function AdminCreativeQueue() {
  const [status, setStatus] = useState<Status>("submitted");
  const [rows, setRows] = useState<QueueCreative[] | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(async () => {
    const r = await authCall<{ creatives: QueueCreative[] }>(`/admin/pilot/creatives?status=${status}`);
    if (r.ok) { setRows(r.data.creatives); setErr(""); } else setErr(failText(r));
  }, [status]);
  useEffect(() => { setRows(null); void load(); }, [load]);
  return (
    <>
      <h1>Creative review</h1>
      <p className="sub">A creative is approved only when its RERA number is verified and it passes the banned-claims policy. Changes are recorded in the activity log.</p>
      <div className="field"><label htmlFor="cq-s">Show</label>
        <select id="cq-s" value={status} onChange={(e) => setStatus(e.target.value as Status)}>{STATUSES.map((s) => <option key={s} value={s}>{s === "submitted" ? "waiting for review" : s}</option>)}</select></div>
      {err ? <p className="err" role="alert">{err}</p> : null}
      {rows === null && !err ? <p className="sub" role="status">Loading</p> : null}
      {rows?.length === 0 ? <p className="sub">Nothing {status === "submitted" ? "waiting for review" : `with status ${status}`}.</p> : null}
      {rows?.map((c) => <Card key={c.ad_id} c={c} onDone={() => void load()} />)}
    </>
  );
}
