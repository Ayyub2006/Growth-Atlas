"use client";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { roleLabel } from "@/lib/console-types";
import { useConsole } from "./ConsoleProvider";

/** Overview: who you are, what you can open, and your password. */
export default function MemberOverview() {
  const { user } = useConsole();
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function changePassword(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget, f = new FormData(form);
    setBusy(true); setMsg("");
    const r = await authCall("/password", "POST", { current: f.get("current"), new: f.get("new") });
    setMsg(r.ok ? "Password changed. You were signed out of your other devices." : failText(r));
    if (r.ok) form.reset();
    setBusy(false);
  }

  return (
    <>
      <h1>Your account</h1>
      <p className="sub">{user.name ? `${user.name} · ` : ""}{user.email} · {roleLabel(user.role)}</p>
      <div className="cs-cards">
        {user.role === "analyst" ? <Link className="card cs-card" href="/account/admin/attention"><b>Needs attention</b></Link> : null}
        {user.role === "admin" ? <Link className="card cs-card" href="/account/admin"><b>Admin dashboard</b><span className="sub">Members, traffic, data and advertisers, live numbers.</span></Link> : null}
        {user.role === "advertiser" || user.role === "admin" ? <Link className="card cs-card" href="/account/ads"><b>My ads</b><span className="sub">Your advertiser area.</span></Link> : null}
        {user.role === "member" ? <div className="card cs-card"><b>Saved areas and alerts</b><span className="sub">Coming later. Nothing is stored for them yet.</span></div> : null}
      </div>
      {user.has_password ? (
        <form onSubmit={changePassword} className="card auth-card" aria-describedby="pw-msg">
          <h2 style={{ fontSize: "1.125rem" }}>Change password</h2>
          <div className="field"><label htmlFor="p-cur">Current password</label><input id="p-cur" name="current" type="password" autoComplete="current-password" required maxLength={128} /></div>
          <div className="field"><label htmlFor="p-new">New password (at least 10 characters)</label><input id="p-new" name="new" type="password" autoComplete="new-password" required minLength={10} maxLength={128} /></div>
          <p id="pw-msg" className="auth-msg" role="status" aria-live="polite">{msg}</p>
          <button className="btn" type="submit" disabled={busy}>Change password</button>
        </form>
      ) : null}
    </>
  );
}
