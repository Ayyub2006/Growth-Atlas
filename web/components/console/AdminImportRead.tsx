"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { ADMIN_BASE, Failed, Loading, num, useRead } from "./AdminReadKit";
import { ImportCommitRollback } from "./AdminImportWrite";

interface Data {
  groups: string[];
  batch: { batch_id: string; source_id: string | null; outcome: string; reason: string | null; as_of: string | null; date_basis: string; sha: string | null; operator: string; created_at: string; evidence_note: string | null; acquired_at: string | null };
  rep: { rows_in: number; blocked_reason: string | null; reobserved: number; exact_dupes: number; already_present: number; versioned: number; held: number; quarantined: number; linked: number; to_insert: number; held_reasons: Record<string, number> };
}

/** One import: the counts the old report showed, each with its CSV download (rows as staged; contact data is never in them). */
function Body() {
  const id = String(useParams<{ id: string }>().id ?? "");
  const { data, err, status, reload } = useRead<Data>(`/admin/imports/${encodeURIComponent(id)}`);
  if (err) return <Failed text={status === 404 ? "No import with that id." : err} />;
  if (!data) return <Loading />;
  const { batch: b, rep: r } = data;
  const csv = (g: string) => <a href={`/api/v1/auth/admin/imports/${encodeURIComponent(b.batch_id)}/groups/${g}.csv`} download>CSV</a>;
  const lines: [string, string, number, string | null][] = [
    ["Rows in file", "rows_in", r.rows_in, null], ["Exact duplicates collapsed", "exact_dupes", r.exact_dupes, "exact_dupe"], ["Already present", "already_present", r.already_present, "present"],
    ["New dated versions", "versioned", r.versioned, "version"], ["Held for review (contradictions)", "held", r.held, "held"], ["Quarantined clusters", "quarantined", r.quarantined, "quarantined"],
    ["Cross-source links", "linked", r.linked, "linked"], ["Rows to insert", "to_insert", r.to_insert, "new"], ["Re-observed", "reobserved", r.reobserved, null],
  ];
  const rejected = r.blocked_reason ?? (b.outcome === "blocked" || b.outcome === "failed" ? b.reason : null);
  return (
    <>
      <h1>Import {b.source_id}</h1>
      <p className="sub">Batch {b.batch_id} · state <strong>{b.outcome}</strong> · as of {b.as_of} ({b.date_basis}{b.date_basis === "acquired_only" ? `: undated, received ${b.acquired_at}` : ""}) · by {b.operator} · file {(b.sha ?? "").slice(0, 12)} · run {ist(b.created_at)}</p>
      {rejected ? <p className="err" role="alert">Rejected: {rejected}. Recorded in the <Link href={`${ADMIN_BASE}/ledger`}>ledger</Link>; nothing was loaded.</p> : null}
      {b.evidence_note ? <p className="sub">Date evidence: {b.evidence_note}</p> : null}
      <div className="card"><div className="auth-scroll" role="region" aria-label="Import counts" tabIndex={0}>
        <table className="plain-table"><tbody>
          {lines.map(([label, key, n, group]) => <tr key={key}><th scope="row">{label}</th><td data-count={key}>{num(n)}</td><td>{group ? csv(group) : null}</td></tr>)}
        </tbody></table>
      </div></div>
      <ImportCommitRollback batchId={b.batch_id} outcome={b.outcome} onDone={() => reload()} />
      {Object.keys(r.held_reasons).length ? <p>Held reasons: {Object.entries(r.held_reasons).map(([k, n]) => `${k || "unspecified"} (${n})`).join(", ")}</p> : null}
      <p><Link href={`${ADMIN_BASE}/ledger`}>Back to the ledger</Link></p>
    </>
  );
}
export default function AdminImportRead() { return <StepUp><Body /></StepUp>; }
