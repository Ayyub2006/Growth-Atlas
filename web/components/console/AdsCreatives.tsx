"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { ist, pl } from "@/lib/console-types";
import { AdsFrame, words, type AdsCreativeRow } from "./AdsShared";

/** The advertiser's creatives with their review state, and the way into the builder. */
export default function AdsCreatives() {
  const [rows, setRows] = useState<AdsCreativeRow[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { let live = true; authCall<{ creatives: AdsCreativeRow[] }>("/advertiser/creatives").then((r) => { if (!live) return; if (r.ok) setRows(r.data.creatives); else setErr(failText(r)); }); return () => { live = false; }; }, []);
  return (
    <AdsFrame title="Creatives" current="/account/ads/creatives">
      <p><Link className="btn" href="/account/ads/creatives/new">New creative</Link></p>
      {err ? <p className="err" role="alert">{err}</p> : !rows ? <p className="sub" role="status">Loading creatives</p> : (
        <section className="card" aria-labelledby="cr-h"><h2 id="cr-h" style={{ fontSize: "1.125rem" }}>Your creatives ({pl(rows.length, "creative")})</h2>
          {rows.length ? (
            <div className="auth-scroll" role="region" aria-label="Creatives" tabIndex={0}><table className="plain-table">
              <thead><tr><th scope="col">Headline</th><th scope="col">Slot</th><th scope="col">Format</th><th scope="col">Review</th><th scope="col">Updated (IST)</th></tr></thead>
              <tbody>{rows.map((c) => <tr key={c.ad_id}><th scope="row"><Link href={`/account/ads/creatives/${c.ad_id}`}>{c.headline ?? "Untitled"}</Link></th><td>{c.slot}</td><td>{words(c.creative_format)}</td><td>{words(c.status)}{c.reject_reason ? <><br /><span className="sub">{c.reject_reason}</span></> : null}</td><td>{ist(c.updated_at)}</td></tr>)}</tbody>
            </table></div>
          ) : <p className="sub">No creatives yet.</p>}
          <p className="b-src">Nothing is shown on the site without an admin approval. Draft and rejected creatives can be edited; once submitted a creative is locked until it is reviewed.</p>
        </section>
      )}
    </AdsFrame>
  );
}
