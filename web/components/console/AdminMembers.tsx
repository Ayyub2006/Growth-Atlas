"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { ist, pl, roleLabel, type MemberRow } from "@/lib/console-types";
import { useConsole } from "./ConsoleProvider";
import StepUp from "./StepUp";

function Body() {
  const { user } = useConsole();
  const [rows, setRows] = useState<MemberRow[] | null>(null);
  const [q, setQ] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    const r = await authCall<{ users: MemberRow[] }>("/admin/users");
    if (r.ok) setRows(r.data.users); else setMsg(failText(r));
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function act(path: string, body: unknown) {
    setBusy(true); setMsg("");
    const r = await authCall(path, "POST", body);
    setMsg(r.ok ? "Saved." : failText(r));
    await load();
    setBusy(false);
  }
  const shown = useMemo(() => (rows ?? []).filter((r) => !q.trim() || `${r.name ?? ""} ${r.email}`.toLowerCase().includes(q.trim().toLowerCase())), [rows, q]);
  if (!rows) return <p className="sub" role="status">{msg || "Loading members"}</p>;
  return (
    <>
      <h1>Members</h1>
      <p className="sub">{pl(rows.length, "member")}. A role change signs that person out everywhere; a new admin sets up their own authenticator within 2 hours.</p>
      <div className="field" style={{ maxWidth: 360 }}><label htmlFor="mq">Search by name or email</label><input id="mq" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off" /></div>
      <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
      <div className="card"><div className="auth-scroll" role="region" aria-label="Members" tabIndex={0}>
        <table className="plain-table">
          <thead><tr><th scope="col">Member</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col">Joined (IST)</th><th scope="col">Last sign-in (IST)</th><th scope="col">Actions</th></tr></thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.id}>
                <th scope="row">{r.name ? <>{r.name}<br /></> : null}<span className="sub">{r.email}</span></th>
                <td>{r.id === user.id ? roleLabel(r.role) : (
                  <select aria-label={`Role of ${r.email}`} value={r.role} disabled={busy} onChange={(e) => act(`/admin/users/${r.id}/role`, { role: e.target.value })}>
                    <option value="member">Member</option>{r.role === "advertiser" ? <option value="advertiser">Advertiser</option> : null}<option value="analyst">Analyst (read only)</option><option value="admin">Admin</option>
                  </select>)}</td>
                <td>{r.status === "active" ? "Active" : "Disabled"}</td>
                <td>{ist(r.created_at)}</td><td>{ist(r.last_login_at)}</td>
                <td>{r.id === user.id ? <span className="sub">You</span> : <button className="btnlink" disabled={busy} onClick={() => act(`/admin/users/${r.id}/status`, { status: r.status === "active" ? "disabled" : "active" })}>{r.status === "active" ? "Disable" : "Enable"}</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div></div>
    </>
  );
}
export default function AdminMembers() { return <StepUp><Body /></StepUp>; }
