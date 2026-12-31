"use client";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import StepUp from "./StepUp";
import { ADMIN_BASE, Failed, Loading, Table, useRead } from "./AdminReadKit";

interface Res {
  members: { id: number; name: string | null; role: string; status: string }[];
  advertisers: { id: number; name: string; kind: string; status: string }[];
  listings: { ref: string; title: string | null; city: string | null; locality: string | null; type: string; source_id: string }[];
}

function Results({ q }: { q: string }) {
  const d = useRead<Res>(`/admin/search?q=${encodeURIComponent(q)}`);
  if (d.err) return <Failed text={d.err} />;
  if (!d.data) return <Loading />;
  const { members, advertisers, listings } = d.data;
  if (!members.length && !advertisers.length && !listings.length) return <p className="sub" role="status">Nothing matches &ldquo;{q}&rdquo;.</p>;
  return (
    <>
      {members.length ? <><h2 style={{ fontSize: "1.125rem" }}>Members</h2>
        <Table label="Members" head={["Id", "Name", "Role", "Status"]}>{members.map((m) => <tr key={m.id}><td>{m.id}</td><td><Link href={`${ADMIN_BASE}/members`}>{m.name ?? "No name"}</Link></td><td>{m.role}</td><td>{m.status}</td></tr>)}</Table></> : null}
      {advertisers.length ? <><h2 style={{ fontSize: "1.125rem" }}>Advertisers</h2>
        <Table label="Advertisers" head={["Id", "Name", "Kind", "Status"]}>{advertisers.map((a) => <tr key={a.id}><td>{a.id}</td><td><Link href={`${ADMIN_BASE}/ads`}>{a.name}</Link></td><td>{a.kind}</td><td>{a.status}</td></tr>)}</Table></> : null}
      {listings.length ? <><h2 style={{ fontSize: "1.125rem" }}>Listings</h2>
        <Table label="Listings" head={["Listing", "City", "Locality", "Type", "Source"]}>{listings.map((l) => <tr key={l.ref}><td><Link href={`${ADMIN_BASE}/listings/${l.ref}`}>{l.title ?? "Untitled"}</Link></td><td>{l.city ?? "–"}</td><td>{l.locality ?? "–"}</td><td>{l.type.replace(/_/g, " ")}</td><td>{l.source_id}</td></tr>)}</Table></> : null}
    </>
  );
}

function Body() {
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => { const p = new URLSearchParams(window.location.search).get("q") ?? ""; setDraft(p); setQ(p); }, []);
  const go = (e: FormEvent) => { e.preventDefault(); const v = draft.trim(); setQ(v); window.history.replaceState(null, "", v ? `?q=${encodeURIComponent(v)}` : window.location.pathname); };
  return (
    <>
      <h1>Search</h1>
      <p className="sub">Find a member, an advertiser or a listing. Members show name, role and status only. Type at least 2 characters.</p>
      <form className="card" onSubmit={go} style={{ display: "flex", gap: 12, alignItems: "end", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 260px" }}><label htmlFor="gs-q">Search</label><br /><input id="gs-q" type="search" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={80} style={{ width: "100%" }} /></div>
        <button className="btn">Search</button>
      </form>
      {q.length >= 2 ? <Results q={q} /> : null}
    </>
  );
}
export default function AdminSearch() { return <StepUp><Body /></StepUp>; }
