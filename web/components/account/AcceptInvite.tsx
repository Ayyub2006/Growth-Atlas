"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { authCall, failText, type Member } from "@/lib/auth-client";

type Phase = "loading" | "signed_out" | "member" | "other" | "done";

/** Finishes an advertiser invite inside the console: the signed-in member links their account to the advertiser the admin named. The token comes from the link. */
export default function AcceptInvite() {
  const [phase, setPhase] = useState<Phase>("loading");
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setToken(new URLSearchParams(window.location.search).get("token") ?? "");
    authCall<{ user: Member | null }>("/me").then((r) => {
      const u = r.ok ? r.data.user : null;
      setPhase(!u ? "signed_out" : u.role === "member" ? "member" : "other");
    });
  }, []);

  async function accept() {
    setBusy(true); setMsg("");
    const r = await authCall("/advertiser/invite/accept", "POST", { token });
    if (r.ok) { setPhase("done"); window.setTimeout(() => window.location.assign("/account/ads"), 1500); } else setMsg(failText(r));
    setBusy(false);
  }

  const next = encodeURIComponent(`/account/accept-invite?token=${encodeURIComponent(token)}`);
  if (phase === "loading") return <p className="sub" role="status">Loading</p>;
  if (!token) return <div className="card auth-card"><h1>Advertiser invite</h1><p className="err" role="alert">This link has no invite in it. Ask for a new link.</p></div>;
  return (
    <div className="card auth-card">
      <h1>Advertiser invite</h1>
      {phase === "signed_out" ? (
        <>
          <p>Sign in, or create an account, with the email address this invite was sent to. You come back here to finish.</p>
          <p><Link className="btn" href={`/login?next=${next}`}>Sign in</Link> <Link className="btn ghost" href={`/register?next=${next}`}>Create an account</Link></p>
        </>
      ) : null}
      {phase === "member" ? (
        <>
          <p>Link this account to the advertiser named in your invite. It works once and only for the invited email address.</p>
          <p className="err auth-msg" role="alert" aria-live="polite">{msg}</p>
          <button className="btn" type="button" disabled={busy} onClick={() => void accept()}>{busy ? "Please wait" : "Accept the invite"}</button>
        </>
      ) : null}
      {phase === "other" ? <p>This account is already an admin or advertiser account, which cannot accept an invite. <Link href="/account">Back to your overview</Link>.</p> : null}
      {phase === "done" ? <p role="status">Done. Opening your advertiser area.</p> : null}
    </div>
  );
}
