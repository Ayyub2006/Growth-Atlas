"use client";
import StepUp from "./StepUp";
import { Failed, Loading, Table, useRead } from "./AdminReadKit";

type Gate = "ok" | "miss" | "expected";
interface Row {
  page: string; form: string; performance: number; accessibility: number; best_practices: number; seo: number; lcp_ms: number; cls: number; tbt_ms: number;
  inp_ms: number | null; total_kb: number; js_kb: number; spark: string; runs: number; noindex_by_design?: boolean;
  gates: { performance: Gate; accessibility: Gate; best_practices: Gate; seo: Gate };
}
interface Data {
  state: "none" | "incomplete" | "fail" | "pass"; rows: Row[];
  latest: { run_at?: string; git_sha?: string; found?: number; expected?: number; reasons?: string[]; missing?: string[]; invalid?: { file: string; reason: string }[] } | null;
}

const miss = (g: Gate) => (g === "miss" ? { color: "var(--danger, #b3261e)", fontWeight: 700 } : undefined);

/** Lighthouse scores per page and preset against the launch gates, with the last runs as a sparkline. */
function Body() {
  const { data, err } = useRead<Data>("/admin/performance");
  if (err) return <Failed text={err} />;
  if (!data) return <Loading />;
  const l = data.latest;
  return (
    <>
      <h1>Page load and scores</h1>
      {!l ? <p className="sub">No measurement yet. Run <code>npm run perf</code> in <code>web/</code>.</p> : (
        <>
          {data.state === "incomplete" ? (
            <div className="err" role="alert"><strong>Incomplete run: {l.found ?? "?"} of {l.expected ?? 30} reports.</strong>
              {(l.invalid ?? []).map((i) => <span key={i.file}><br />Invalid report: {i.file} ({i.reason}).</span>)}
              {l.missing?.length ? <><br />Missing or invalid: {l.missing.join(", ")}.</> : null} Scores below are measured values only; no pass is claimed.</div>
          ) : data.state === "fail" ? (
            <div className="err" role="alert"><strong>Gate: fail.</strong><ul>{(l.reasons ?? []).map((x) => <li key={x}>{x}</li>)}</ul></div>
          ) : <p role="status"><strong>Gate: pass</strong> (all {l.expected} reports, every median at or above its threshold).</p>}
          <p className="sub">Lighthouse run {l.run_at}, commit <code>{l.git_sha}</code>. Gates: performance 95 mobile and 98 desktop; accessibility, best practices and SEO 100. A bold red cell misses its gate. SEO on a page that is noindex by design is expected, not a failure.</p>
          <Table label="Lighthouse scores" head={["Page", "Preset", "Perf", "A11y", "Best practices", "SEO", "LCP ms", "CLS", "TBT ms", "INP ms", "Transfer KB", "JS KB", "Last runs (perf)"]}>
            {data.rows.map((r) => (
              <tr key={`${r.page}/${r.form}`}>
                <th scope="row">{r.page}</th><td>{r.form}</td>
                <td style={miss(r.gates.performance)}>{r.performance}{r.gates.performance === "miss" ? " (miss)" : ""}</td>
                <td style={miss(r.gates.accessibility)}>{r.accessibility}{r.gates.accessibility === "miss" ? " (miss)" : ""}</td>
                <td style={miss(r.gates.best_practices)}>{r.best_practices}{r.gates.best_practices === "miss" ? " (miss)" : ""}</td>
                <td style={miss(r.gates.seo)}>{r.seo}{r.gates.seo === "miss" ? " (miss)" : ""}{r.gates.seo === "expected" ? " (noindex by design)" : ""}</td>
                <td>{r.lcp_ms}</td><td>{r.cls}</td><td>{r.tbt_ms}</td><td>{r.inp_ms ?? "n/a"}</td><td>{r.total_kb}</td><td>{r.js_kb}</td>
                <td>{r.spark ? <svg viewBox="0 0 120 28" width="120" height="28" role="img" aria-label={`Performance score, last ${r.runs} runs`}><polyline points={r.spark} fill="none" stroke="currentColor" strokeWidth="2" /></svg> : `${r.runs} run`}</td>
              </tr>
            ))}
          </Table>
        </>
      )}
    </>
  );
}
export default function AdminPerformanceRead() { return <StepUp><Body /></StepUp>; }
