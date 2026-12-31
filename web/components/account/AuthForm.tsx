"use client";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { safeNext } from "@/lib/safe-next";

/** Sign in and sign up on one component: the two forms differ by a name field, the password rules and the words. */
export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const reg = mode === "register";
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [show, setShow] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true); setMsg("");
    const r = await authCall(reg ? "/register" : "/login", "POST", reg ? { email: f.get("email"), password: f.get("password"), name: f.get("name") || null } : { email: f.get("email"), password: f.get("password") });
    if (r.ok) { window.location.assign(safeNext(new URLSearchParams(window.location.search).get("next"))); return; }
    setMsg(failText(r)); setBusy(false);
  }

  return (
    <form onSubmit={submit} className="card auth-card" noValidate aria-describedby="auth-msg">
      {reg ? (
        <div className="field"><label htmlFor="a-name">Name (optional)</label><input id="a-name" name="name" autoComplete="name" maxLength={80} /></div>
      ) : null}
      <div className="field"><label htmlFor="a-email">Email</label><input id="a-email" name="email" type="email" inputMode="email" autoComplete="email" required maxLength={254} /></div>
      <div className="field">
        <label htmlFor="a-pw">Password{reg ? " (at least 10 characters)" : ""}</label>
        <div className="auth-pw">
          <input id="a-pw" name="password" type={show ? "text" : "password"} autoComplete={reg ? "new-password" : "current-password"} required minLength={reg ? 10 : 1} maxLength={128} />
          <button type="button" className="btnlink" onClick={() => setShow((s) => !s)} aria-pressed={show}>{show ? "Hide" : "Show"}</button>
        </div>
      </div>
      <p id="auth-msg" className="err auth-msg" role="alert" aria-live="polite">{msg}</p>
      <button className="btn" type="submit" disabled={busy}>{busy ? "Please wait" : reg ? "Create account" : "Sign in"}</button>
      <p className="auth-alt">{reg ? <>Already have an account? <Link href="/login">Sign in</Link></> : <>New here? <Link href="/register">Create an account</Link></>}</p>
      {reg ? <p className="b-src">Your address is stored encrypted and is used only to sign you in. We send no email yet. By registering you accept the <Link href="/terms">terms</Link> and the <Link href="/privacy">privacy notice</Link>.</p> : null}
    </form>
  );
}
