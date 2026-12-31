"use client";
import { useEffect, useState } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { STALE_DAYS, ageDays, ist, type Overview } from "@/lib/console-types";
import StepUp from "./StepUp";

const n = (v: number) => v.toLocaleString("en-IN");

type Cov = { tables: number; groups: { group: string; status: string; where: string; tables: number; rows: number }[] };
const STATUS: Record<string, string> = { read: "Shown on the site", planned: "Planned, not shown yet", not_a_block: "Not a block (reason given)", none: "NO DISPOSITION" };

function Body() {
  const [cov, setCov] = useState<Cov | null>(null);
  useEffect(() => { let live = true; authCall<Cov>("/admin/data-coverage").then((r) => { if (live && r.ok) setCov(r.data); }); return () => { live = false; }; }, []);
  const [o, setO] = useState<Overview | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { let live = true; authCall<Overview>("/admin/overview").then((r) => { if (!live) return; if (r.ok) setO(r.data); else setErr(failText(r)); }); return () => { live = false; }; }, []);
  if (err) return <p className="err" role="alert">{err}</p>;
  if (!o) return <p className="sub" role="status">Loading</p>;
  return (
    <>
      <h1>Data and imports</h1>
      <p className="sub">What is published, how fresh it is, and the latest deliveries from MacPc. City listings cover {n(o.data.city_listings.cities)} cities with {n(o.data.city_listings.listings_used)} usable listings.</p>
      <section className="card" aria-labelledby="ds-h"><h2 id="ds-h" style={{ fontSize: "1.125rem" }}>Published datasets ({o.data.datasets.length})</h2>
        <div className="auth-scroll" role="region" aria-label="Datasets" tabIndex={0}><table className="plain-table"><thead><tr><th scope="col">Dataset</th><th scope="col">Id</th><th scope="col">Captured</th><th scope="col">Age</th></tr></thead>
          <tbody>{o.data.datasets.map((d) => { const a = ageDays(d.as_of); return <tr key={d.id}><th scope="row">{d.title}</th><td><code>{d.id}</code></td><td>{d.as_of ?? "n/a"}</td><td>{a == null ? "n/a" : a > STALE_DAYS ? `${a} days (stale)` : `${a} days`}</td></tr>; })}</tbody></table></div>
      </section>
      {cov ? (
        <section className="card" style={{ marginTop: 16 }} aria-labelledby="cv-h"><h2 id="cv-h" style={{ fontSize: "1.125rem" }}>What every delivered table became ({n(cov.tables)} tables)</h2>
          <div className="auth-scroll" role="region" aria-label="Data coverage" tabIndex={0}><table className="plain-table"><thead><tr><th scope="col">Group</th><th scope="col">Status</th><th scope="col">Tables</th><th scope="col">Rows</th><th scope="col">Where it shows, or why not</th></tr></thead>
            <tbody>{cov.groups.map((g) => <tr key={g.group}><th scope="row">{g.group.replace(/^(planned|not_a_block): /, "")}</th><td>{STATUS[g.status] ?? g.status}</td><td>{n(g.tables)}</td><td>{n(g.rows)}</td><td>{g.where}</td></tr>)}</tbody></table></div>
          <p className="b-src">From the coverage ledger (intake/coverage.py). A table with no entry is listed first as NO DISPOSITION and fails the coverage check.</p>
        </section>
      ) : null}
      <section className="card" style={{ marginTop: 16 }} aria-labelledby="dr-h"><h2 id="dr-h" style={{ fontSize: "1.125rem" }}>Latest deliveries</h2>
        <div className="auth-scroll" role="region" aria-label="Deliveries" tabIndex={0}><table className="plain-table"><thead><tr><th scope="col">Drop</th><th scope="col">Status</th><th scope="col">Received (IST)</th><th scope="col">Tables</th><th scope="col">Rows</th></tr></thead>
          <tbody>{o.data.drops.map((d) => <tr key={d.id}><th scope="row"><code>{d.id}</code></th><td>{d.status}</td><td>{ist(d.received_at)}</td><td>{n(d.tables)}</td><td>{n(d.rows)}</td></tr>)}</tbody></table></div>
        <p className="b-src">Imports run on the server with the intake tool (stage, merge, report); each merge is gated on the recorded delivery and writes a dated receipt. A browser upload screen for deliveries is the next step.{Object.keys(o.data.imports_30d).length ? ` File imports in the last 30 days: ${Object.entries(o.data.imports_30d).map(([k, v]) => `${k} ${v}`).join(", ")}.` : ""}</p>
      </section>
    </>
  );
}
export default function AdminData() { return <StepUp><Body /></StepUp>; }
