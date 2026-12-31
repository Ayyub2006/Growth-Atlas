"use client";
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { LEAD_STATUSES, ist, pl, type AdvCreative, type AdvLead } from "@/lib/console-types";
import { useConsole } from "./ConsoleProvider";

const label = (s: string) => s.replace(/_/g, " ");

function Leads() {
  const [rows, setRows] = useState<AdvLead[] | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    const r = await authCall<{ leads: AdvLead[] }>("/advertiser/leads");
    if (r.ok) setRows(r.data.leads); else setMsg(failText(r));
  }, []);
  useEffect(() => { void load(); }, [load]);
  async function save(e: FormEvent<HTMLFormElement>, id: number) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true); setMsg("");
    const r = await authCall(`/advertiser/leads/${id}`, "POST", { status: f.get("status"), notes: f.get("notes"), follow_up: f.get("follow_up") || null });
    setMsg(r.ok ? "Saved." : failText(r));
    await load();
    setBusy(false);
  }
  if (!rows) return <p className="sub" role="status">{msg || "Loading leads"}</p>;
  return (
    <section className="card" style={{ marginTop: 16 }} aria-labelledby="ml-h"><h2 id="ml-h" style={{ fontSize: "1.125rem" }}>Leads ({pl(rows.length, "lead")})</h2>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
      {rows.length ? (
        <div className="auth-scroll" role="region" aria-label="Leads" tabIndex={0}><table className="plain-table">
          <thead><tr><th scope="col">Received (IST)</th><th scope="col">Creative</th><th scope="col">Update</th></tr></thead>
          <tbody>{rows.map((l) => (
            <tr key={l.lead_id}>
              <th scope="row">{ist(l.received_at)}</th><td>{l.headline ?? ""}<br /><span className="sub">{l.page_path ?? ""}</span></td>
              <td>
                <form onSubmit={(e) => save(e, l.lead_id)} style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                  <select name="status" aria-label="Status" defaultValue={l.status}>{LEAD_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select>
                  <input name="notes" aria-label="Notes" defaultValue={l.notes} maxLength={2000} />
                  <input name="follow_up" type="date" aria-label="Follow up date" defaultValue={l.follow_up ?? ""} />
                  <button className="btn" disabled={busy}>Save</button>
                </form>
              </td>
            </tr>))}</tbody>
        </table></div>
      ) : <p className="sub">No leads yet.</p>}
    </section>
  );
}

function Creatives() {
  const [rows, setRows] = useState<AdvCreative[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { let live = true; authCall<{ creatives: AdvCreative[] }>("/advertiser/creatives").then((r) => { if (!live) return; if (r.ok) setRows(r.data.creatives); else setErr(failText(r)); }); return () => { live = false; }; }, []);
  if (err) return <p className="err" role="alert">{err}</p>;
  if (!rows) return <p className="sub" role="status">Loading creatives</p>;
  return (
    <section className="card" aria-labelledby="mc-h"><h2 id="mc-h" style={{ fontSize: "1.125rem" }}>Creatives ({pl(rows.length, "creative")})</h2>
      {rows.length ? (
        <div className="auth-scroll" role="region" aria-label="Creatives" tabIndex={0}><table className="plain-table">
          <thead><tr><th scope="col">Headline</th><th scope="col">Slot</th><th scope="col">Review</th><th scope="col">Updated (IST)</th></tr></thead>
          <tbody>{rows.map((c) => <tr key={c.ad_id}><th scope="row">{c.headline ?? "Untitled"}</th><td>{c.slot}</td><td>{label(c.status)}{c.reject_reason ? <><br /><span className="sub">{c.reject_reason}</span></> : null}</td><td>{ist(c.updated_at)}</td></tr>)}</tbody>
        </table></div>
      ) : <p className="sub">No creatives yet.</p>}
      <p className="b-src">Creating and editing a creative (with previews in every slot size) is still in the Advertiser tools. Nothing is shown on the site without an admin approval.</p>
      {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
      <p><a className="btn" href="/account/ads/creatives">Open the creative builder</a></p>
    </section>
  );
}

/** The advertiser area: own creatives and leads, read through the API with the visitor's session (the advertiser is never named in a request). */
export default function MyAds() {
  const { user } = useConsole();
  if (user.role !== "advertiser") return <div className="card auth-card"><p>The advertiser area is for advertiser accounts. <Link href="/account">Back to your overview</Link>.</p></div>;
  return (
    <>
      <h1>My ads</h1>
      <p className="sub">Your creatives and leads.</p>
      <Creatives />
      <Leads />
    </>
  );
}
