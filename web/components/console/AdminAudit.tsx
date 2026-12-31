"use client";
import { useState, type FormEvent } from "react";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { Failed, Loading, Table, num, useRead } from "./AdminReadKit";

interface Row { log: string; at: string; actor: string | null; action: string; target: string | null; detail: Record<string, unknown> | null }
const SIZE = 50;
const LOGS = [["all", "All logs"], ["admin", "Admin changes"], ["ads", "Advertising"], ["members", "Members"]] as const;
const blank = { log: "all", q: "", frm: "", to: "" };

function Body() {
  const [q, setQ] = useState(blank);
  const [draft, setDraft] = useState(blank);
  const [page, setPage] = useState(1);
  const qs = new URLSearchParams({ ...Object.fromEntries(Object.entries(q).filter(([, v]) => v)), page: String(page), size: String(SIZE) }).toString();
  const d = useRead<{ total: number; rows: Row[] }>(`/admin/audit-log?${qs}`);
  const apply = (e: FormEvent) => { e.preventDefault(); setQ(draft); setPage(1); };
  const set = (k: keyof typeof draft) => (e: { target: { value: string } }) => setDraft({ ...draft, [k]: e.target.value });
  const pages = d.data ? Math.max(1, Math.ceil(d.data.total / SIZE)) : 1;
  const csv = `/account/admin/audit-log.csv?${new URLSearchParams({ ...Object.fromEntries(Object.entries(q).filter(([, v]) => v)), page: String(page) })}`;
  return (
    <>
      <h1>Audit log</h1>
      <p className="sub">Every recorded change: admin edits, advertising actions and member events. The logs are append-only. Newest first.</p>
      <form className="card" onSubmit={apply} style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "end" }}>
        <div><label htmlFor="au-log">Log</label><br /><select id="au-log" value={draft.log} onChange={set("log")}>{LOGS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></div>
        <div style={{ flex: "1 1 220px" }}><label htmlFor="au-q">Action, target or actor id</label><br /><input id="au-q" value={draft.q} onChange={set("q")} maxLength={80} style={{ width: "100%" }} /></div>
        <div><label htmlFor="au-f">From</label><br /><input id="au-f" type="date" value={draft.frm} onChange={set("frm")} /></div>
        <div><label htmlFor="au-t">To</label><br /><input id="au-t" type="date" value={draft.to} onChange={set("to")} /></div>
        <button className="btn">Apply</button>
        <button type="button" className="btn ghost" onClick={() => { setDraft(blank); setQ(blank); setPage(1); }}>Reset</button>
      </form>
      {d.err ? <Failed text={d.err} /> : !d.data ? <Loading /> : (
        <>
          <p className="sub" role="status">{num(d.data.total)} entries · page {page} of {num(pages)} · <a href={csv} download>Download this page (CSV)</a></p>
          {d.data.rows.length ? (
            <Table label="Audit log" head={["When (IST)", "Log", "Actor", "Action", "Target", "Detail"]}>
              {d.data.rows.map((r, i) => (
                <tr key={`${r.log}-${r.at}-${i}`}><td>{ist(r.at)}</td><td>{r.log}</td><td>{r.actor ?? "system"}</td><td><code>{r.action}</code></td><td>{r.target ?? "–"}</td>
                  <td style={{ maxWidth: 360, wordBreak: "break-word" }}>{r.detail && Object.keys(r.detail).length ? <code>{JSON.stringify(r.detail)}</code> : "–"}</td></tr>
              ))}
            </Table>
          ) : <p className="sub">Nothing matches those filters.</p>}
          <nav aria-label="Pages" style={{ display: "flex", gap: 12 }}>
            <button className="btn ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
            <button className="btn ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
          </nav>
        </>
      )}
    </>
  );
}
export default function AdminAudit() { return <StepUp><Body /></StepUp>; }
