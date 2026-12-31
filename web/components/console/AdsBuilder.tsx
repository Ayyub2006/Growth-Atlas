"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { AdsFrame, postForm, words, type AdsBuild, type AdsCreative, type AdsProfile } from "./AdsShared";

const mark = (ok: boolean | null) => (ok === true ? "Pass" : ok === false ? "Fix" : "Note");
const EDITABLE = ["draft", "rejected"];

/** The creative builder: new (no id) or edit/view (id). Live checklist and slot previews come from the server renderer (the same markup the public site draws; escaped there). */
export default function AdsBuilder({ id }: { id?: number }) {
  const [profile, setProfile] = useState<AdsProfile | null>(null);
  const [ad, setAd] = useState<AdsCreative | null>(null);
  const [loadErr, setLoadErr] = useState("");
  const [build, setBuild] = useState<AdsBuild | null>(null);
  const [live, setLive] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const seq = useRef(0);

  useEffect(() => {
    let alive = true;
    (async () => {
      const p = await authCall<AdsProfile>("/advertiser/profile");
      if (!alive) return;
      if (!p.ok) { setLoadErr(failText(p)); return; }
      if (id !== undefined) {
        const c = await authCall<{ creative: AdsCreative }>(`/advertiser/creatives/${id}`);
        if (!alive) return;
        if (!c.ok) { setLoadErr(c.status === 404 ? "That creative was not found." : failText(c)); return; }
        setAd(c.data.creative);
      }
      setProfile(p.data);
    })();
    return () => { alive = false; };
  }, [id]);

  const refresh = useCallback(async () => {
    if (!form.current) return;
    const mine = ++seq.current;
    const r = await postForm<AdsBuild>("/advertiser/creatives/preview", new FormData(form.current));
    if (mine !== seq.current) return;
    if (r.ok) { setBuild(r.data); setLive(""); } else setLive("The live check is unavailable; save the draft and the checklist reloads.");
  }, []);
  const later = useCallback(() => { if (timer.current) clearTimeout(timer.current); timer.current = setTimeout(() => void refresh(), 350); }, [refresh]);
  useEffect(() => { if (profile) void refresh(); return () => { if (timer.current) clearTimeout(timer.current); }; }, [profile, refresh]);

  if (loadErr) return <AdsFrame title="Creative" current="/account/ads/creatives"><p className="err" role="alert">{loadErr}</p><p><Link href="/account/ads/creatives">Back to creatives</Link></p></AdsFrame>;
  if (!profile) return <AdsFrame title="Creative" current="/account/ads/creatives"><p className="sub" role="status">Loading</p></AdsFrame>;

  const editable = !ad || EDITABLE.includes(ad.status);
  const project = profile.kind === "project";

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true); setMsg("");
    const r = await postForm<{ ad_id: number }>("/advertiser/creatives/save", new FormData(e.currentTarget));
    if (r.ok) { window.location.assign(`/account/ads/creatives/${r.data.ad_id}`); return; }
    setMsg(failText(r));
    setBusy(false);
  }
  async function submit() {
    if (!ad) return;
    setBusy(true); setMsg("");
    const r = await postForm(`/advertiser/creatives/${ad.ad_id}/submit`, null);
    if (r.ok) { window.location.assign(`/account/ads/creatives/${ad.ad_id}`); return; }
    setMsg(failText(r));
    setBusy(false);
  }

  return (
    <AdsFrame title={ad ? `Creative: ${ad.headline ?? "Untitled"}` : "New creative"} current="/account/ads/creatives">
      {ad ? <p className="sub">Review state: <b>{words(ad.status)}</b>{ad.reject_reason ? <> Reason: {ad.reject_reason}</> : null}{!editable ? " This creative is locked until it is reviewed." : ""}</p> : <p className="sub">Draft a creative for {profile.advertiser}. Nothing is shown on the site without an admin approval.</p>}
      <form ref={form} onSubmit={save} onInput={later} onChange={later} aria-label="Creative">
        {ad ? <input type="hidden" name="ad_id" value={ad.ad_id} /> : null}
        <fieldset disabled={!editable || busy} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
          <div className="field"><label htmlFor="cb-slot">Slot</label>
            <select id="cb-slot" name="slot" defaultValue={ad?.slot ?? "strip"}>{profile.slots.map((s) => <option key={s} value={s}>{profile.slot_labels[s] ?? s}</option>)}</select></div>
          <div className="field"><label htmlFor="cb-headline">Headline (up to 60 characters)</label><input id="cb-headline" name="headline" defaultValue={ad?.headline ?? ""} autoComplete="off" /></div>
          <div className="field"><label htmlFor="cb-body">Body text (up to 140 characters, optional)</label><textarea id="cb-body" name="body" rows={3} defaultValue={ad?.body ?? ""} /></div>
          <div className="field"><label htmlFor="cb-cta">Link (starts with https://)</label><input id="cb-cta" name="cta_url" type="url" inputMode="url" defaultValue={ad?.cta_url ?? ""} autoComplete="off" /></div>
          {project
            ? <div className="field"><label htmlFor="cb-rera">RERA project number</label><input id="cb-rera" name="rera_project_no" defaultValue={ad?.rera_project_no ?? ""} autoComplete="off" /></div>
            : <div className="field"><label htmlFor="cb-agent">RERA agent number</label><input id="cb-agent" name="rera_agent_no" defaultValue={ad?.rera_agent_no ?? ""} autoComplete="off" /></div>}
          {project ? <div className="field"><label htmlFor="cb-qr">GujRERA QR image (PNG, JPEG or WebP, up to 2 MB){ad?.rera_qr_asset ? " - one is saved; choose a file to replace it" : ""}</label><input id="cb-qr" name="qr" type="file" accept="image/png,image/jpeg,image/webp" /></div> : null}
          <div className="field"><label htmlFor="cb-image">Image (optional; PNG, JPEG or WebP, up to 2 MB){ad?.image_url ? " - one is saved; choose a file to replace it" : ""}</label><input id="cb-image" name="image" type="file" accept="image/png,image/jpeg,image/webp" /></div>
          {ad?.image_url ? <div className="field"><label><input type="checkbox" name="remove_image" value="yes" style={{ width: "auto", minHeight: 0, marginRight: 8 }} />Remove the saved image</label></div> : null}
        </fieldset>
        <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {editable ? <button className="btn" disabled={busy}>Save draft</button> : null}
          {ad && editable ? <button type="button" className="btn ghost" disabled={busy || !build?.ready} onClick={submit}>Submit for review</button> : null}
          <Link className="btn ghost" href="/account/ads/creatives">Back to creatives</Link>
        </div>
        {ad && editable ? <p className="b-src">Submit sends the saved draft; save your edits first. An admin checks it before anything is shown on the site.</p> : null}
      </form>
      <section className="card" style={{ marginTop: 16 }} aria-labelledby="cb-ck"><h2 id="cb-ck" style={{ fontSize: "1.125rem" }}>Checklist</h2>
        <p className="auth-msg" role="status" aria-live="polite">{live || (build ? (build.ready ? "All required checks pass." : "Some required checks are not met yet.") : "Checking")}</p>
        <ul className="auth-audit">{(build?.checklist ?? []).map((c) => (
          <li key={c.id}><b>{mark(c.ok)}</b> <strong>{c.label}</strong><br /><span className="sub">{c.detail}</span></li>))}</ul>
      </section>
      <section className="card" style={{ marginTop: 16 }} aria-labelledby="cb-pv"><h2 id="cb-pv" style={{ fontSize: "1.125rem" }}>Previews in every slot size</h2>
        <div style={{ display: "grid", gap: 16, gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 300px), 1fr))" }}>
          {(build?.previews ?? []).map((p) => (
            <div key={`${p.slot}-${p.format}`} style={{ minWidth: 0, gridColumn: p.slot === "strip" || p.slot === "band" ? "1 / -1" : undefined, overflow: "hidden" }}>
              <h3 style={{ fontSize: ".9375rem" }}>{p.label}</h3>
              {/* the server builds and escapes this markup (portal/render.py, the public site's own sponsored-slot HTML); it is inert so the preview button goes nowhere */}
              <div inert dangerouslySetInnerHTML={{ __html: p.html }} />
            </div>))}
        </div>
      </section>
    </AdsFrame>
  );
}
