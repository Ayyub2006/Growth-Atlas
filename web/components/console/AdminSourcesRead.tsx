"use client";
import Link from "next/link";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { ADMIN_BASE, Failed, Loading, Table, useRead } from "./AdminReadKit";
import { useConsole } from "./ConsoleProvider";
import { RefreshButton, SourceToggle } from "./AdminSourceWrite";

interface Data {
  refresh: { status: string; requested_at: string; finished_at: string | null; reason: string | null; changed_pages: number | null } | null;
  sources: { id: string; family: string; measure: string; enabled: boolean; has_mapping: boolean; last_committed: string | null }[];
}

/** Source registry: family, measure, on/off, mapping and last committed import, plus the state of the last public-pages refresh. */
function Body() {
  const canWrite = useConsole().user.role === "admin";
  const { data, err, reload } = useRead<Data>("/admin/sources");
  if (err) return <Failed text={err} />;
  if (!data) return <Loading />;
  const r = data.refresh;
  return (
    <>
      <h1>Source registry</h1>
      <p className="sub">Switching a source off removes it from every public number; the public pages are refreshed straight away.</p>
      {r?.status === "failed" ? <p className="err" role="alert"><strong>Public refresh FAILED at {ist(r.finished_at)}: {r.reason}; affected prices hidden.</strong></p>
        : r ? <p className="sub" role="status">Public pages refresh: {r.status === "done" ? `done at ${ist(r.finished_at)}${r.changed_pages != null ? ` (${r.changed_pages} pages changed)` : ""}` : `pending since ${ist(r.requested_at)}`}</p> : null}
      <p>{canWrite ? <RefreshButton onDone={reload} /> : null} <Link href={`${ADMIN_BASE}/imports/new`}>New import</Link></p>
      <Table label="Source registry" head={["Source", "Family", "Measure", "Last committed import", "Mapping", "Status"]}>
        {data.sources.map((s) => (
          <tr key={s.id}>
            <th scope="row">{s.id}</th><td>{s.family}</td><td>{s.measure}</td><td>{s.last_committed ? ist(s.last_committed) : "never"}</td>
            <td>{s.has_mapping ? <Link href={`${ADMIN_BASE}/mapping`}>edit</Link> : "none"}</td>
            <td>{s.enabled ? "ON" : "OFF"} {canWrite ? <SourceToggle sourceId={s.id} enabled={s.enabled} onDone={reload} /> : null}</td>
          </tr>
        ))}
      </Table>
    </>
  );
}
export default function AdminSourcesRead() { return <StepUp><Body /></StepUp>; }
