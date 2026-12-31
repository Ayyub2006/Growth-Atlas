"use client";
import { useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { mappingToText, textToMapping } from "@/lib/console-types";
import StepUp from "./StepUp";

/** Column mapping of one source (the old admin's mapping form). The contact-column rule runs in the API; every save is written to the audit log. */
function Body() {
  const [sid, setSid] = useState("");
  const [loaded, setLoaded] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  async function load(e: FormEvent) {
    e.preventDefault(); setBusy(true); setMsg(""); setLoaded(null);
    const r = await authCall<{ mapping: Record<string, string> }>(`/admin/sources/${encodeURIComponent(sid.trim())}/mapping`);
    if (r.ok) { setText(mappingToText(r.data.mapping)); setLoaded(sid.trim()); } else setMsg(failText(r));
    setBusy(false);
  }
  async function save(e: FormEvent) {
    e.preventDefault();
    const parsed = textToMapping(text);
    if ("error" in parsed) { setMsg(parsed.error); return; }
    setBusy(true); setMsg("");
    const r = await authCall(`/admin/sources/${encodeURIComponent(loaded ?? "")}/mapping`, "POST", { mapping: parsed.mapping });
    setMsg(r.ok ? "Saved and recorded in the activity log." : failText(r));
    setBusy(false);
  }
  return (
    <>
      <h1>Source mapping</h1>
      <p className="sub">One line per field: our_field=file column. A mapping needs a source_key line; contact columns are refused.</p>
      <form className="card" onSubmit={load} style={{ maxWidth: 480 }}>
        <div className="field"><label htmlFor="sm-id">Source id</label><input id="sm-id" value={sid} onChange={(e) => setSid(e.target.value)} required maxLength={80} autoComplete="off" /></div>
        <button className="btn" disabled={busy}>Load mapping</button>
      </form>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
      {loaded ? (
        <form className="card" onSubmit={save}>
          <div className="field"><label htmlFor="sm-text">Mapping for {loaded}</label><textarea id="sm-text" rows={12} value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} style={{ fontFamily: "monospace", width: "100%" }} /></div>
          <button className="btn" disabled={busy}>Save mapping</button>
        </form>
      ) : null}
    </>
  );
}
export default function AdminMapping() { return <StepUp><Body /></StepUp>; }
