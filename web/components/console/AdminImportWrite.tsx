"use client";
import { useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";

/** Commit or roll back one import batch. The server applies each batch once; a second click is answered with the batch's current state. */
export function ImportCommitRollback({ batchId, outcome, onDone }: { batchId: string; outcome: string; onDone?: (outcome: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  async function act(verb: "commit" | "rollback") {
    if (verb === "rollback" && !window.confirm("Roll this import back? Its records are removed and the public pages refresh.")) return;
    setBusy(true); setMsg("");
    const r = await authCall<{ outcome?: string; refresh?: string }>(`/admin/imports/${encodeURIComponent(batchId)}/${verb}`, "POST", {});
    if (r.ok) { setMsg(r.data.refresh === "failed" ? "Done. The public refresh failed; affected prices stay hidden. Retry the refresh." : verb === "commit" ? "Committed." : "Rolled back."); onDone?.(r.data.outcome ?? verb); } else setMsg(failText(r));
    setBusy(false);
  }
  return (
    <span>
      {outcome === "staged" ? <button type="button" className="btn" disabled={busy} onClick={() => void act("commit")}>Commit</button> : null}
      {outcome === "committed" || outcome === "blocked" ? <button type="button" className="btn" disabled={busy} onClick={() => void act("rollback")}>Roll back</button> : null}
      <span className="auth-msg" role="status" aria-live="polite"> {msg}</span>
    </span>
  );
}

/** Upload a CSV for a source that already has a saved mapping. The file goes as the raw request body; the server checks type, size and contact columns. */
export function ImportUploadForm({ sources, maxMb = 20 }: { sources?: { id: string }[]; maxMb?: number }) {
  const [sid, setSid] = useState("");
  const [dated, setDated] = useState(false);
  const [asOf, setAsOf] = useState("");
  const [evidence, setEvidence] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [batch, setBatch] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    if (file.size > maxMb * 1024 * 1024) { setMsg(`That file is over ${maxMb} MB.`); return; }
    setBusy(true); setMsg(""); setBatch(null);
    const q = new URLSearchParams({ source_id: sid.trim(), date_known: dated ? "yes" : "no" });
    if (dated) q.set("as_of", asOf);
    try {
      const res = await fetch(`/api/v1/auth/admin/imports?${q}`, {
        method: "POST", credentials: "same-origin", cache: "no-store",
        headers: { "Content-Type": "text/csv", "X-Import-Filename": encodeURIComponent(file.name), "X-Import-Evidence": encodeURIComponent(evidence) },
        body: file,
      });
      const data = (await res.json().catch(() => ({}))) as { batch_id?: string; blocked_reason?: string | null; message?: string; error?: string };
      if (res.ok && data.batch_id) { setBatch(data.batch_id); setMsg(data.blocked_reason ? `Recorded but blocked: ${data.blocked_reason}` : "Staged. Review the report, then commit."); }
      else setMsg(data.message ?? (res.status === 413 ? `That file is over ${maxMb} MB.` : res.status === 429 ? "Too many changes. Wait a minute." : "That did not work. Check the file and the source."));
    } catch { setMsg("Could not reach the server. Try again."); }
    setBusy(false);
  }
  return (
    <form className="card" onSubmit={submit} style={{ maxWidth: 560 }}>
      <div className="field"><label htmlFor="iu-src">Source id</label>
        <input id="iu-src" list={sources ? "iu-sources" : undefined} value={sid} onChange={(e) => setSid(e.target.value)} required maxLength={80} autoComplete="off" />
        {sources ? <datalist id="iu-sources">{sources.map((s) => <option key={s.id} value={s.id} />)}</datalist> : null}</div>
      <div className="field"><label htmlFor="iu-file">CSV file (up to {maxMb} MB)</label>
        <input id="iu-file" type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required /></div>
      <div className="field"><label><input type="checkbox" checked={dated} onChange={(e) => setDated(e.target.checked)} /> The source&apos;s own collection date is known</label></div>
      {dated ? (<>
        <div className="field"><label htmlFor="iu-date">Collection date</label><input id="iu-date" type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} required /></div>
        <div className="field"><label htmlFor="iu-ev">How is the date known?</label><input id="iu-ev" value={evidence} onChange={(e) => setEvidence(e.target.value)} required minLength={5} maxLength={300} autoComplete="off" /></div>
      </>) : <p className="sub">Undated files seed price levels only and never drive an &quot;updated&quot; claim.</p>}
      <button className="btn" disabled={busy || !file || !sid.trim()}>Upload and stage</button>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
      {batch ? <p><a href={`/account/admin/imports/${batch}`}>Open the import report</a></p> : null}
    </form>
  );
}
