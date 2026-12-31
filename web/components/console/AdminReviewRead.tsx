"use client";
import { useEffect, useState, type FormEvent } from "react";
import StepUp from "./StepUp";
import { Failed, Loading, Table, num, useRead } from "./AdminReadKit";
import { useConsole } from "./ConsoleProvider";
import { ReviewResolve } from "./AdminReviewWrite";

interface Data {
  total: number; q: string;
  rows: { raw_name: string; city_area_id: number | null; city: string | null; source_id: string | null; first_seen: string }[];
  names: { parent_id: number; name: string }[];
}

/** Locality review queue: names the importer could not place, newest first (200 at most), with a literal name filter. */
function Body() {
  const canWrite = useConsole().user.role === "admin";
  const [q, setQ] = useState("");
  const [draft, setDraft] = useState("");
  const [attached, setAttached] = useState<string | null>(null);
  useEffect(() => { setAttached(new URLSearchParams(window.location.search).get("attached")); }, []);
  const { data, err, reload } = useRead<Data>(`/admin/review?q=${encodeURIComponent(q)}`);
  const submit = (e: FormEvent) => { e.preventDefault(); setQ(draft.trim()); };
  return (
    <>
      <h1>Locality review queue</h1>
      <p className="sub">{data ? `${num(data.total)} unmatched names. Showing up to 200.` : "Unmatched locality names."} Assign adds an alias for the locality and attaches matching listings; reject keeps the name out of the queue.</p>
      {attached != null ? <p role="status">Attached {attached} listing(s) to their locality.</p> : null}
      <form className="card" onSubmit={submit} style={{ maxWidth: 480 }}>
        <div className="field"><label htmlFor="rv-q">Filter names</label><input id="rv-q" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={80} autoComplete="off" /></div>
        <button className="btn">Filter</button>
      </form>
      {err ? <Failed text={err} /> : !data ? <Loading /> : (
        <Table label="Locality review queue" head={["Name seen", "City", "Source", "First seen", "Decide"]}>
          {data.rows.map((r) => <tr key={`${r.raw_name}/${r.city_area_id}/${r.source_id}`}><th scope="row">{r.raw_name}</th><td>{r.city ?? ""}</td><td>{r.source_id ?? ""}</td><td>{r.first_seen}</td><td>{canWrite ? <ReviewResolve rawName={r.raw_name} cityAreaId={r.city_area_id} localities={data.names.filter((n) => n.parent_id === r.city_area_id).map((n) => n.name)} onDone={() => reload()} /> : "Admin only"}</td></tr>)}
        </Table>
      )}
      {data && data.rows.length === 0 ? <p className="sub">Nothing in the queue{q ? " matches that filter" : ""}.</p> : null}
    </>
  );
}
export default function AdminReviewRead() { return <StepUp><Body /></StepUp>; }
