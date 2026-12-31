"use client";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { ADMIN_BASE, Failed, Loading, Table, num, useRead } from "./AdminReadKit";

interface Row {
  batch_id: string; source_id: string | null; outcome: string; reason: string | null; sha: string | null; as_of: string | null; date_basis: string;
  rows_in: number; inserted: number; quarantined: number; held: number; operator: string; created_at: string;
}
interface Src { sources: { id: string }[] }

/** Import ledger: newest 200 imports, optionally one source. Each outcome opens that import's report. */
function Body() {
  const [source, setSource] = useState("");
  const [draft, setDraft] = useState("");
  const list = useRead<{ rows: Row[] }>(`/admin/ledger?source=${encodeURIComponent(source)}`);
  const srcs = useRead<Src>("/admin/sources");
  const submit = (e: FormEvent) => { e.preventDefault(); setSource(draft.trim()); };
  return (
    <>
      <h1>Import ledger</h1>
      <p className="sub">The newest 200 imports: what was loaded, held or quarantined, and who ran it.</p>
      <form className="card" onSubmit={submit} style={{ maxWidth: 480 }}>
        <div className="field"><label htmlFor="lg-src">Source</label>
          <input id="lg-src" list="lg-src-list" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={80} autoComplete="off" placeholder="All sources" />
          <datalist id="lg-src-list">{srcs.data?.sources.map((s) => <option key={s.id} value={s.id} />)}</datalist></div>
        <button className="btn">Filter</button>
      </form>
      {list.err ? <Failed text={list.err} /> : !list.data ? <Loading /> : (
        <Table label="Import ledger" head={["When (IST)", "Source", "Stage / outcome", "File hash", "As of", "Date basis", "Rows", "Inserted", "Quarantined", "Held", "By"]}>
          {list.data.rows.map((r) => (
            <tr key={r.batch_id}>
              <td>{ist(r.created_at)}</td><td>{r.source_id ?? ""}</td>
              <td><Link href={`${ADMIN_BASE}/imports/${r.batch_id}`}>{r.outcome}</Link>{r.reason ? <><br /><span className="sub">{r.reason}</span></> : null}</td>
              <td><code>{(r.sha ?? "").slice(0, 12)}</code></td><td>{r.as_of ?? ""}</td><td>{r.date_basis}</td>
              <td>{num(r.rows_in)}</td><td>{num(r.inserted)}</td><td>{num(r.quarantined)}</td><td>{num(r.held)}</td><td>{r.operator}</td>
            </tr>
          ))}
        </Table>
      )}
      {list.data && list.data.rows.length === 0 ? <p className="sub">No imports match.</p> : null}
    </>
  );
}
export default function AdminLedgerRead() { return <StepUp><Body /></StepUp>; }
