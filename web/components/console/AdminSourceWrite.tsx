"use client";
import { useState } from "react";
import { authCall, failText } from "@/lib/auth-client";

type Done = (result: { ok: boolean; message: string }) => void;

/** On/off switch for one source. Switching off hides the affected prices in the same database transaction, then refreshes the public pages. */
export function SourceToggle({ sourceId, enabled, onDone }: { sourceId: string; enabled: boolean; onDone?: Done }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  async function flip() {
    const next = enabled ? "off" : "on";
    if (enabled && !window.confirm("Switch this source off? Prices it supports are hidden until the pages refresh.")) return;
    setBusy(true); setMsg("Switching and refreshing the public pages. This takes about a minute.");
    const r = await authCall<{ refresh?: string }>(`/admin/sources/${encodeURIComponent(sourceId)}/enabled`, "POST", { value: next });
    const text = r.ok ? (r.data.refresh === "failed" ? "Switched. The public refresh failed; affected prices stay hidden. Retry the refresh." : `Switched ${next}.`) : failText(r);
    setMsg(text); setBusy(false);
    onDone?.({ ok: r.ok, message: text });
  }
  return (
    <span>
      <button type="button" className="btn" onClick={flip} disabled={busy} aria-busy={busy} aria-label={`Switch source ${sourceId} ${enabled ? "off" : "on"}`}>{enabled ? "Switch off" : "Switch on"}</button>
      <span className="auth-msg" role="status" aria-live="polite"> {msg}</span>
    </span>
  );
}

/** Recompute the public pages now (the old "Refresh public pages" button). */
export function RefreshButton({ onDone }: { onDone?: Done }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  async function go() {
    setBusy(true); setMsg("Refreshing the public pages. This takes about a minute.");
    const r = await authCall<{ refresh?: string }>("/admin/refresh", "POST", {});
    const text = r.ok ? (r.data.refresh === "done" ? "Public pages refreshed." : "The refresh failed; affected prices stay hidden. Try again.") : failText(r);
    setMsg(text); setBusy(false);
    onDone?.({ ok: r.ok && r.data.refresh === "done", message: text });
  }
  return (
    <span>
      <button type="button" className="btn" onClick={go} disabled={busy} aria-busy={busy}>Refresh public pages</button>
      <span className="auth-msg" role="status" aria-live="polite"> {msg}</span>
    </span>
  );
}
