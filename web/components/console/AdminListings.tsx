"use client";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { authCall } from "@/lib/auth-client";
import { ist, pl } from "@/lib/console-types";
import StepUp from "./StepUp";
import { ADMIN_BASE, Failed, Loading, Table, num, useRead } from "./AdminReadKit";

interface Facets { total: number; with_contacts: number; cities: { city: string; n: number }[]; types: string[]; sources: string[]; bhks: string[] }
interface Row { ref: string; source_id: string; listing_type: string; city: string | null; locality: string | null; property_type: string | null; title: string | null; price_inr: number | null;
  price_per_sqft: number | null; area_sqft: number | null; bhk: string | null; usable: boolean | null; last_seen: string | null; contacts: number }
interface Detail { listing: Record<string, unknown> & { ref: string; source_id: string; extra: Record<string, unknown> | null }; history: { on: string; price_inr: number | null; area_sqft: number | null }[];
  contacts_hidden?: boolean; contacts: { id: number; kind: string; name: string | null; role: string | null; company: string | null; agent_reg_no: string | null; observed_at: string | null }[] }

const inr = (n: number | null | undefined) => (n == null ? "–" : `₹${Math.round(n).toLocaleString("en-IN")}`);
const crore = (n: number | null | undefined) => (n == null ? "–" : n >= 1e7 ? `₹${(n / 1e7).toFixed(2)} Cr` : n >= 1e5 ? `₹${(n / 1e5).toFixed(2)} L` : inr(n));
const kindLabel = (t: string) => t.replace(/_/g, " ");
const SIZE = 50;

function List() {
  const f = useRead<Facets>("/admin/listings/facets");
  const [q, setQ] = useState({ q: "", city: "", type: "", source: "", min: "", max: "", bhk: "", usable: "", sort: "recent" });
  const [draft, setDraft] = useState(q);
  const [page, setPage] = useState(1);
  const qs = new URLSearchParams({ ...Object.fromEntries(Object.entries(q).filter(([, v]) => v)), page: String(page), size: String(SIZE) }).toString();
  const list = useRead<{ total: number; rows: Row[] }>(`/admin/listings?${qs}`);
  const apply = (e: FormEvent) => { e.preventDefault(); setQ(draft); setPage(1); };
  const reset = () => { const z = { q: "", city: "", type: "", source: "", min: "", max: "", bhk: "", usable: "", sort: "recent" }; setDraft(z); setQ(z); setPage(1); };
  const set = (k: keyof typeof draft) => (e: { target: { value: string } }) => setDraft({ ...draft, [k]: e.target.value });
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / SIZE)) : 1;
  return (
    <>
      <h1>Listings</h1>
      <p className="sub">Every individual listing we hold: search, filter and open one for its full captured detail, price history and contacts. Sources are shown as Source A, B, … only.</p>
      {f.data ? (
        <div className="card" style={{ display: "flex", flexWrap: "wrap", gap: "12px 32px" }} aria-label="Listing totals">
          <div><b style={{ fontSize: "1.5rem" }}>{num(f.data.total)}</b><br /><span className="sub">listings</span></div>
          <div><b style={{ fontSize: "1.5rem" }}>{num(f.data.cities.length)}</b><br /><span className="sub">cities</span></div>
          <div><b style={{ fontSize: "1.5rem" }}>{num(f.data.with_contacts)}</b><br /><span className="sub">with contacts</span></div>
        </div>
      ) : null}
      <form className="card" onSubmit={apply} role="search" aria-label="Filter listings" style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))" }}>
        <div className="field" style={{ gridColumn: "span 2" }}><label htmlFor="ls-q">Search title, locality or listing id</label><input id="ls-q" value={draft.q} onChange={set("q")} maxLength={80} autoComplete="off" /></div>
        <div className="field"><label htmlFor="ls-city">City</label><select id="ls-city" value={draft.city} onChange={set("city")}><option value="">All</option>{f.data?.cities.map((c) => <option key={c.city} value={c.city}>{c.city} ({num(c.n)})</option>)}</select></div>
        <div className="field"><label htmlFor="ls-type">Type</label><select id="ls-type" value={draft.type} onChange={set("type")}><option value="">All</option>{f.data?.types.map((t) => <option key={t} value={t}>{kindLabel(t)}</option>)}</select></div>
        <div className="field"><label htmlFor="ls-src">Source</label><select id="ls-src" value={draft.source} onChange={set("source")}><option value="">All</option>{f.data?.sources.map((s) => <option key={s}>{s}</option>)}</select></div>
        <div className="field"><label htmlFor="ls-bhk">BHK</label><select id="ls-bhk" value={draft.bhk} onChange={set("bhk")}><option value="">Any</option>{f.data?.bhks.map((b) => <option key={b}>{b}</option>)}</select></div>
        <div className="field"><label htmlFor="ls-min">Min price (₹)</label><input id="ls-min" inputMode="numeric" value={draft.min} onChange={set("min")} /></div>
        <div className="field"><label htmlFor="ls-max">Max price (₹)</label><input id="ls-max" inputMode="numeric" value={draft.max} onChange={set("max")} /></div>
        <div className="field"><label htmlFor="ls-use">Quality</label><select id="ls-use" value={draft.usable} onChange={set("usable")}><option value="">All</option><option value="yes">Usable</option><option value="no">Flagged</option></select></div>
        <div className="field"><label htmlFor="ls-sort">Sort</label><select id="ls-sort" value={draft.sort} onChange={set("sort")}><option value="recent">Newest seen</option><option value="price_asc">Price, low to high</option><option value="price_desc">Price, high to low</option></select></div>
        <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}><button className="btn">Apply</button><button type="button" className="btn" onClick={reset}>Reset</button></div>
      </form>
      {list.err ? <Failed text={list.err} /> : !list.data ? <Loading /> : (
        <>
          <p className="sub" role="status">{pl(list.data.total, "listing")}{list.data.total ? ` · page ${page} of ${pages}` : ""}</p>
          <Table label="Listings" head={["Listing", "City / locality", "Type", "Price", "Area", "Per sq ft", "BHK", "Source", "Seen", "Contacts"]}>
            {list.data.rows.map((r) => (
              <tr key={r.ref}>
                <th scope="row"><Link href={`${ADMIN_BASE}/listings/${r.ref}`}>{r.title ?? "Untitled"}</Link>{r.usable === false ? <><br /><span className="sub">Flagged by the parser</span></> : null}</th>
                <td>{r.city ?? "–"}<br /><span className="sub">{r.locality ?? ""}</span></td>
                <td>{kindLabel(r.listing_type)}{r.property_type ? <><br /><span className="sub">{r.property_type}</span></> : null}</td>
                <td><b>{crore(r.price_inr)}</b></td><td>{r.area_sqft ? `${num(r.area_sqft)} sq ft` : "–"}</td><td>{inr(r.price_per_sqft)}</td><td>{r.bhk ?? "–"}</td>
                <td>{r.source_id}</td><td>{ist(r.last_seen)}</td><td>{r.contacts ? pl(r.contacts, "contact") : "–"}</td>
              </tr>
            ))}
          </Table>
          {list.data.rows.length === 0 ? <p className="sub">No listings match these filters.</p> : null}
          <nav aria-label="Pages" style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button className="btn" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
            <span className="sub">Page {page} of {num(pages)}</span>
            <button className="btn" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
          </nav>
        </>
      )}
    </>
  );
}
export default function AdminListings() { return <StepUp><List /></StepUp>; }

function Spark({ pts }: { pts: { on: string; price_inr: number | null }[] }) {
  const v = pts.filter((p) => p.price_inr != null) as { on: string; price_inr: number }[];
  if (v.length < 2) return <p className="sub">One capture so far: no trend yet.</p>;
  const lo = Math.min(...v.map((p) => p.price_inr)), hi = Math.max(...v.map((p) => p.price_inr)), span = hi - lo || 1;
  const xy = v.map((p, i) => `${(i / (v.length - 1)) * 300},${50 - ((p.price_inr - lo) / span) * 44 - 3}`).join(" ");
  return <svg viewBox="0 0 300 50" role="img" aria-label={`Price from ${crore(v[0].price_inr)} to ${crore(v[v.length - 1].price_inr)} over ${v.length} captures`} style={{ width: "100%", maxWidth: 420, height: 64 }}><polyline points={xy} fill="none" stroke="currentColor" strokeWidth="2" /></svg>;
}

function Field({ k, v }: { k: string; v: React.ReactNode }) { return <div><dt className="sub">{k}</dt><dd style={{ margin: 0 }}>{v ?? "–"}</dd></div>; }

function Contact({ c }: { c: Detail["contacts"][number] }) {
  const [reason, setReason] = useState("");
  const [value, setValue] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  async function reveal(e: FormEvent) {
    e.preventDefault();
    const r = await authCall<{ value?: string; message?: string }>(`/admin/listings/contacts/${c.id}/reveal`, "POST", { reason });
    if (r.ok && r.data.value) { setValue(r.data.value); setMsg(""); } else setMsg((r.data as { message?: string }).message ?? "Could not read this contact.");
  }
  return (
    <li className="card" style={{ listStyle: "none" }}>
      <b>{c.kind}</b> · {c.name ?? "Name not given"}{c.role ? ` (${c.role})` : ""}{c.company ? ` · ${c.company}` : ""}{c.agent_reg_no ? ` · RERA agent ${c.agent_reg_no}` : ""}
      <br /><span className="sub">Last captured {ist(c.observed_at)}</span>
      {value ? <p><code>{value}</code></p> : (
        <form onSubmit={reveal} style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
          <label className="sub" htmlFor={`rs-${c.id}`}>Reason</label>
          <input id={`rs-${c.id}`} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} required placeholder="Why you need this contact" style={{ flex: "1 1 240px" }} />
          <button className="btn">Show contact</button>
        </form>
      )}
      {msg ? <p className="err" role="alert">{msg}</p> : null}
    </li>
  );
}

function DetailBody({ refId }: { refId: string }) {
  const d = useRead<Detail>(`/admin/listings/${refId}`);
  if (d.err) return <><p><Link href={`${ADMIN_BASE}/listings`}>Back to listings</Link></p><Failed text={d.status === 404 ? "This listing is not in the data." : d.err} /></>;
  if (!d.data) return <Loading />;
  const l = d.data.listing as Record<string, never> & Detail["listing"];
  const raw = (l.extra?.raw ?? {}) as Record<string, unknown>;
  const more = (l.extra?.extra ?? {}) as Record<string, unknown>;
  return (
    <>
      <p><Link href={`${ADMIN_BASE}/listings`}>← All listings</Link></p>
      <h1>{String(l.title ?? "Untitled listing")}</h1>
      <p className="sub">{String(l.city ?? "")}{l.locality ? ` · ${String(l.locality)}` : ""} · {kindLabel(String(l.listing_type))} · {String(l.source_id)}</p>
      <div className="card" style={{ display: "flex", flexWrap: "wrap", gap: "12px 32px" }}>
        <div><b style={{ fontSize: "1.75rem" }}>{crore(l.price_inr as number | null)}</b><br /><span className="sub">{String(l.price_basis ?? "price")}</span></div>
        <div><b style={{ fontSize: "1.25rem" }}>{l.area_sqft ? `${num(l.area_sqft as number)} sq ft` : "–"}</b><br /><span className="sub">{String(l.area_kind ?? "area")}</span></div>
        <div><b style={{ fontSize: "1.25rem" }}>{inr(l.price_per_sqft as number | null)}</b><br /><span className="sub">per sq ft</span></div>
        <div><b style={{ fontSize: "1.25rem" }}>{String(l.bhk ?? "–")}</b><br /><span className="sub">BHK</span></div>
      </div>
      <section className="card" aria-labelledby="ld-d"><h2 id="ld-d" style={{ fontSize: "1.125rem" }}>Listing details</h2>
        <dl style={{ display: "grid", gap: "10px 24px", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", margin: 0 }}>
          <Field k="Property type" v={String(l.property_type ?? "")} /><Field k="Segment" v={String(l.segment ?? "")} /><Field k="Listed" v={String(l.listed_date ?? "")} />
          <Field k="Price range" v={l.price_low || l.price_high ? `${crore(l.price_low as number | null)} to ${crore(l.price_high as number | null)}` : null} />
          <Field k="Locality key" v={<code>{String(l.locality_key ?? "")}</code>} /><Field k="Source listing id" v={<code>{String(l.native_id ?? "")}</code>} />
          <Field k="Parser verdict" v={l.usable === false ? "Flagged: not used in the numbers" : "Usable"} /><Field k="Needs review" v={l.needs_review ? "Yes" : "No"} />
          <Field k="Issues" v={String(l.issues ?? "")} /><Field k="First seen" v={ist(l.first_seen as string | null)} /><Field k="Last seen" v={ist(l.last_seen as string | null)} />
          <Field k="Possession" v={more.possession ? String(more.possession) : null} /><Field k="Area basis" v={more.area_basis ? String(more.area_basis) : null} />
          <Field k="Listing link" v={l.link ? <code style={{ wordBreak: "break-all" }}>{String(l.link)}</code> : null} />
        </dl></section>
      <section className="card" aria-labelledby="ld-h"><h2 id="ld-h" style={{ fontSize: "1.125rem" }}>Price history</h2>
        <Spark pts={d.data.history} />
        {d.data.history.length ? (
          <Table label="Price history" head={["Captured", "Price", "Area"]}>
            {d.data.history.map((h) => <tr key={h.on}><td>{h.on}</td><td>{crore(h.price_inr)}</td><td>{h.area_sqft ? `${num(h.area_sqft)} sq ft` : "–"}</td></tr>)}
          </Table>
        ) : null}</section>
      <section className="card" aria-labelledby="ld-c"><h2 id="ld-c" style={{ fontSize: "1.125rem" }}>Contacts</h2>
        {d.data.contacts_hidden ? <p className="sub">Contact details are visible to admins only.</p> : d.data.contacts.length ? <ul style={{ padding: 0, display: "grid", gap: 8 }}>{d.data.contacts.map((c) => <Contact key={c.id} c={c} />)}</ul>
          : <p className="sub">No contact details have been delivered for this listing yet. When they are, they appear here, stored encrypted and shown only on request with a reason that is logged.</p>}</section>
      <section className="card" aria-labelledby="ld-r"><h2 id="ld-r" style={{ fontSize: "1.125rem" }}>As captured</h2>
        <dl style={{ display: "grid", gap: "8px 24px", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", margin: 0 }}>
          {Object.entries(raw).map(([k, v]) => <Field key={k} k={k} v={typeof v === "string" ? v : JSON.stringify(v)} />)}
        </dl></section>
    </>
  );
}
export function AdminListingDetail({ refId }: { refId: string }) { return <StepUp><DetailBody refId={refId} /></StepUp>; }
