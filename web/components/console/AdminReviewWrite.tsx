"use client";
import { useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";

/** One locality-review row: assign the name to a locality of its city, or reject it so it stays out of the queue. */
export function ReviewResolve({ rawName, cityAreaId, localities, onDone }: { rawName: string; cityAreaId: number | null; localities: string[]; onDone?: (attached: number) => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [loc, setLoc] = useState("");
  async function send(action: "assign" | "reject") {
    setBusy(true); setMsg("");
    const r = await authCall<{ attached?: number }>("/admin/review/resolve", "POST", { raw_name: rawName, action, city_area_id: cityAreaId, locality_name: action === "assign" ? loc : "" });
    if (r.ok) { setMsg(action === "assign" ? `Assigned; ${r.data.attached ?? 0} listings attached.` : "Rejected."); onDone?.(r.data.attached ?? 0); } else setMsg(failText(r));
    setBusy(false);
  }
  function assign(e: FormEvent) { e.preventDefault(); void send("assign"); }
  return (
    <form onSubmit={assign} aria-label={`Resolve ${rawName}`}>
      <label>Locality <select value={loc} onChange={(e) => setLoc(e.target.value)} required>
        <option value="">Choose</option>{localities.map((l) => <option key={l} value={l}>{l}</option>)}</select></label>{" "}
      <button className="btn" disabled={busy || !loc}>Assign</button>{" "}
      <button type="button" className="btn" disabled={busy} onClick={() => void send("reject")}>Reject</button>
      <span className="auth-msg" role="status" aria-live="polite"> {msg}</span>
    </form>
  );
}

/** Reveal one stored contact after giving a reason. The value is shown here only, never stored in the page state past this component, and every reveal is logged against the signed-in admin. */
export function ContactReveal({ contactId }: { contactId: number }) {
  const [reason, setReason] = useState("");
  const [value, setValue] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  async function reveal(e: FormEvent) {
    e.preventDefault(); setBusy(true); setMsg(""); setValue(null);
    const r = await authCall<{ value?: string }>(`/admin/contacts/${contactId}/reveal`, "POST", { reason });
    if (r.ok && r.data.value !== undefined) setValue(r.data.value); else setMsg(failText(r));
    setBusy(false);
  }
  return (
    <form onSubmit={reveal} aria-label={`Reveal contact ${contactId}`}>
      <label>Reason <input value={reason} onChange={(e) => setReason(e.target.value)} required maxLength={300} autoComplete="off" /></label>{" "}
      <button className="btn" disabled={busy || !reason.trim()}>Reveal</button>{" "}
      {value !== null ? <><output>{value}</output> <button type="button" className="btn" onClick={() => setValue(null)}>Hide</button></> : null}
      <span className="auth-msg" role="status" aria-live="polite"> {msg}</span>
    </form>
  );
}
