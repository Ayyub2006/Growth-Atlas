"use client";
import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";
import { authCall, failText, groupKey } from "@/lib/auth-client";
import { useConsole } from "./ConsoleProvider";

/** Admin pages open only with a fresh authenticator code. This gate shows the setup (QR + key) or the code box, and renders its children once the code was accepted. */
export default function StepUp({ children }: { children: ReactNode }) {
  const { user, reload } = useConsole();
  const [setup, setSetup] = useState<{ secret: string; uri: string; qr: string } | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  if (user.role !== "admin" && user.role !== "analyst") return <div className="card auth-card"><p>This area is for admins. <Link href="/account">Back to your overview</Link>.</p></div>;
  if (user.mfa_fresh) return <>{children}</>;

  async function begin() {
    setBusy(true); setMsg("");
    const r = await authCall<{ secret: string; uri: string; qr_svg: string }>("/admin/totp/begin", "POST");
    if (r.ok) setSetup({ secret: r.data.secret, uri: r.data.uri, qr: r.data.qr_svg }); else setMsg(failText(r));
    setBusy(false);
  }
  async function verify(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code") ?? "");
    setBusy(true); setMsg("");
    const r = await authCall("/admin/totp/verify", "POST", { code });
    if (r.ok) { setSetup(null); await reload(); } else setMsg(failText(r));
    setBusy(false);
  }

  return (
    <div className="card auth-card">
      <h2 style={{ fontSize: "1.125rem" }}>{user.totp_confirmed ? "Enter your authenticator code" : "Set up your authenticator"}</h2>
      {!user.totp_confirmed && !setup && !user.enrol_open ? <p>Authenticator setup is closed for this account. Ask the server owner to open it again (it stays open for 2 hours after an admin role is granted), then sign in again.</p> : null}
      {!user.totp_confirmed && !setup && user.enrol_open ? (
        <>
          <p className="sub">Admins confirm each sign-in with a 6-digit code from an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password and similar). Set it up once, within 2 hours of being made an admin.</p>
          <button className="btn" onClick={begin} disabled={busy}>Start setup</button>
        </>
      ) : null}
      {setup ? (
        <div className="auth-setup">
          <p>Scan this code with your authenticator app, or choose <b>Enter a setup key</b> and type the key below. It is shown once.</p>
          {setup.qr.includes("<svg") ? <p><img className="auth-qr" alt="QR code for the authenticator app" width={220} height={220} src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr)}`} /></p> : null}
          <p><code className="auth-key" data-testid="totp-secret">{groupKey(setup.secret)}</code></p>
          {setup.uri.startsWith("otpauth://") ? <p className="b-src">On a phone you can also <a href={setup.uri}>open it in your authenticator app</a>.</p> : null}
        </div>
      ) : null}
      {user.totp_confirmed || setup ? (
        <form onSubmit={verify} aria-describedby="mfa-msg">
          <div className="field"><label htmlFor="mfa-code">6-digit code</label><input id="mfa-code" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9 ]{6,8}" required maxLength={8} /></div>
          <p id="mfa-msg" className="err auth-msg" role="alert" aria-live="polite">{msg}</p>
          <button className="btn" type="submit" disabled={busy}>Confirm</button>
        </form>
      ) : <p className="err auth-msg" role="alert">{msg}</p>}
    </div>
  );
}
