"use client";
import { useState, type FormEvent } from "react";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { Failed, Loading, Table, num, useRead } from "./AdminReadKit";

interface Data {
  area: string; choices: string[]; found: { id: number; level: string; name: string } | null; gaps: string[];
  sources: { id: string; measure: string; enabled: boolean; records: number; last_ok: string | null; route: string | null; last_fail: string | null; fail_reason: string | null }[];
}

/** Expansion view: every source with the records it holds for a state or city, and the gaps against the data checklist. */
function Body() {
  const [area, setArea] = useState("Ahmedabad");
  const [draft, setDraft] = useState("Ahmedabad");
  const { data, err } = useRead<Data>(`/admin/expansion?area=${encodeURIComponent(area)}`);
  const submit = (e: FormEvent) => { e.preventDefault(); setArea(draft.trim()); };
  return (
    <>
      <h1>Expansion view</h1>
      <p className="sub">What each source holds for a state or city, and what is still missing.</p>
      <form className="card" onSubmit={submit} style={{ maxWidth: 480 }}>
        <div className="field"><label htmlFor="ex-area">State or city</label>
          <input id="ex-area" list="ex-areas" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={80} autoComplete="off" required />
          <datalist id="ex-areas">{data?.choices.map((c) => <option key={c} value={c} />)}</datalist></div>
        <button className="btn">Show</button>
      </form>
      {err ? <Failed text={err} /> : !data ? <Loading /> : !data.found ? <p className="err" role="alert">No state or city named &quot;{data.area}&quot;.</p> : (
        <>
          <h2 style={{ fontSize: "1.125rem" }}>{data.found.name} ({data.found.level})</h2>
          <Table label="Sources for this area" head={["Source", "Measure", "Status", "Records here", "Last success", "Route", "Last failure"]}>
            {data.sources.map((s) => (
              <tr key={s.id}>
                <th scope="row">{s.id}</th><td>{s.measure}</td><td>{s.enabled ? "on" : "off"}</td><td>{num(s.records)}</td>
                <td>{s.last_ok ? ist(s.last_ok) : ""}</td><td>{s.route ?? ""}</td>
                <td>{s.last_fail ? ist(s.last_fail) : ""}{s.fail_reason ? <><br /><span className="sub">{s.fail_reason}</span></> : null}</td>
              </tr>
            ))}
          </Table>
          <section className="card" aria-labelledby="ex-gaps"><h3 id="ex-gaps" style={{ fontSize: "1rem" }}>Gaps against the checklist</h3>
            <ul>{data.gaps.map((g) => <li key={g}>{g}</li>)}</ul></section>
        </>
      )}
    </>
  );
}
export default function AdminExpansionRead() { return <StepUp><Body /></StepUp>; }
