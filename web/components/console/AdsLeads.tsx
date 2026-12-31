"use client";
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { LEAD_STATUSES, ist, type AdvCreative, type AdvLead } from "@/lib/console-types";
import { NO_FILTERS, leadsQuery, rangeText, togglePage, type LeadFilters } from "@/lib/leads-query";
import { AdsFrame } from "./AdsShared";

type Result = { total: number; leads: AdvLead[]; page: number; page_size: number; pages: number };
const label = (s: string) => s.replace(/_/g, " ");

function Body() {
  const [filters, setFilters] = useState<LeadFilters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  const [res, setRes] = useState<Result | null>(null);
  const [creatives, setCreatives] = useState<AdvCreative[]>([]);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [bulk, setBulk] = useState("contacted");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setErr("");
    const r = await authCall<Result>(`/advertiser/leads-search${leadsQuery(filters, page)}`);
    if (r.ok) setRes(r.data); else setErr(failText(r));
  }, [filters, page]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { authCall<{ creatives: AdvCreative[] }>("/advertiser/creatives").then((r) => { if (r.ok) setCreatives(r.data.creatives); }); }, []);

  function search(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setPicked(new Set()); setPage(1);
    setFilters({ q: String(f.get("q") ?? ""), status: String(f.get("status") ?? ""), ad_id: String(f.get("ad_id") ?? ""), from: String(f.get("from") ?? ""), to: String(f.get("to") ?? "") });
  }
  async function apply() {
    setBusy(true); setMsg("");
    const r = await authCall<{ changed: number }>("/advertiser/leads-bulk-status", "POST", { ids: [...picked], status: bulk });
    if (r.ok) { setMsg(`${r.data.changed} lead${r.data.changed === 1 ? "" : "s"} changed to ${label(bulk)}.`); setPicked(new Set()); await load(); } else setMsg(failText(r));
    setBusy(false);
  }
  const pageIds = res?.leads.map((l) => l.lead_id) ?? [];
  const allOn = pageIds.length > 0 && pageIds.every((i) => picked.has(i));
  return (
    <>
      <form className="card" onSubmit={search} aria-label="Search and filter leads">
        <div className="field"><label htmlFor="ld-q">Search notes, creative or page</label><input id="ld-q" name="q" maxLength={100} defaultValue={filters.q} /></div>
        <div className="field"><label htmlFor="ld-s">Status</label><select id="ld-s" name="status" defaultValue={filters.status}><option value="">Any</option>{LEAD_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></div>
        <div className="field"><label htmlFor="ld-a">Creative</label><select id="ld-a" name="ad_id" defaultValue={filters.ad_id}><option value="">Any</option>{creatives.map((c) => <option key={c.ad_id} value={c.ad_id}>{c.headline ?? `Creative ${c.ad_id}`}</option>)}</select></div>
        <div className="field"><label htmlFor="ld-f">Received from</label><input id="ld-f" name="from" type="date" defaultValue={filters.from} /></div>
        <div className="field"><label htmlFor="ld-t">Received to</label><input id="ld-t" name="to" type="date" defaultValue={filters.to} /></div>
        <button className="btn" type="submit">Search</button>{" "}
        <a className="btn ghost" href={`/account/ads/leads-filtered.csv${leadsQuery(filters)}`} download>Download these leads (CSV)</a>
      </form>
      {err ? <p className="err" role="alert">{err}</p> : null}
      {!res && !err ? <p className="sub" role="status">Loading leads</p> : null}
      {res ? (
        <section className="card" style={{ marginTop: 16 }} aria-labelledby="ld-h">
          <h2 id="ld-h" style={{ fontSize: "1.125rem" }}>Leads: {rangeText(res.page, res.page_size, res.total)}</h2>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", margin: "8px 0" }}>
            <label htmlFor="ld-b">Set selected ({picked.size}) to</label>
            <select id="ld-b" value={bulk} onChange={(e) => setBulk(e.target.value)}>{LEAD_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select>
            <button type="button" className="btn" disabled={busy || picked.size === 0 || picked.size > 100} onClick={() => void apply()}>Apply</button>
            {picked.size > 100 ? <span className="err">Choose at most 100 leads at a time.</span> : null}
          </div>
          <p className="auth-msg" role="status" aria-live="polite">{msg}</p>
          {res.leads.length ? (
            <div className="auth-scroll" role="region" aria-label="Leads" tabIndex={0}><table className="plain-table">
              <thead><tr><th scope="col"><input type="checkbox" aria-label="Select all leads on this page" checked={allOn} onChange={() => setPicked(togglePage(picked, pageIds))} /></th><th scope="col">Received (IST)</th><th scope="col">Creative</th><th scope="col">Status</th><th scope="col">Notes</th><th scope="col">Follow up</th></tr></thead>
              <tbody>{res.leads.map((l) => (
                <tr key={l.lead_id}>
                  <td><input type="checkbox" aria-label={`Select lead ${l.lead_id}`} checked={picked.has(l.lead_id)} onChange={() => setPicked(togglePage(picked, [l.lead_id]))} /></td>
                  <th scope="row">{ist(l.received_at)}</th><td>{l.headline ?? ""}<br /><span className="sub">{l.page_path ?? ""}</span></td><td>{label(l.status)}</td><td>{l.notes}</td><td>{l.follow_up ?? ""}</td>
                </tr>))}</tbody>
            </table></div>
          ) : <p className="sub">No leads match.</p>}
          <nav aria-label="Pages" style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 12 }}>
            <button type="button" className="btn ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
            <span>Page {res.page} of {res.pages}</span>
            <button type="button" className="btn ghost" disabled={page >= res.pages} onClick={() => setPage(page + 1)}>Next</button>
          </nav>
          <p className="b-src">To edit one lead&apos;s notes or follow-up date, use <Link href="/account/ads">My ads</Link>. Leads here carry no contact details.</p>
        </section>
      ) : null}
    </>
  );
}

export default function AdsLeads() {
  return <AdsFrame title="Leads" current="/account/ads/leads"><Body /></AdsFrame>;
}
