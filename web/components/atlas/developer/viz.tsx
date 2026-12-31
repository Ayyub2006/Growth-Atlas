/* Developer-page visuals that the shared chart set does not have. Server-rendered HTML bars (no chart library, no client JS): text stays real text at
   every width, every mark carries its number in data-tip and in the row text, colour is never the only cue. */
import { inr } from "@/lib/format";
import { C } from "@/components/atlas/dash/charts";

export type GanttRow = { reg_no: string; label: string; start: number | null; end: number | null; status: string | null; units: number | null; pastDeclared: boolean; href?: string | null };
const STATUS_COLOR: Record<string, string> = { ongoing: C.teal, new: C.amber, completed: C.indigo };
/** GujRERA's own status words: "new" is a project registered as new under RERA, "ongoing" one that was already running at registration. Neither says where it stands today. */
export const STATUS_TEXT: Record<string, string> = { ongoing: "Registered as ongoing", new: "Registered as new", completed: "Marked completed" };

/** Declared start to declared completion per project on one shared year axis, a line at today, hatched when the declared date has passed. */
export function Gantt({ rows, today, label }: { rows: GanttRow[]; today: number; label: string }) {
  const shown = rows.slice(-40); // rows run oldest first: keep the newest 40
  const lo = Math.floor(Math.min(...shown.map((r) => r.start as number)));
  const hi = Math.ceil(Math.max(today + 0.2, ...shown.map((r) => r.end ?? r.start ?? 0)));
  const span = Math.max(1, hi - lo), P = (y: number) => `${(((y - lo) / span) * 100).toFixed(2)}%`;
  const step = span > 14 ? 4 : span > 8 ? 2 : 1;
  const ticks: number[] = [];
  for (let y = lo; y <= hi; y += step) ticks.push(y);
  return (
    <div className="gt" role="group" aria-label={label}>
      <div className="gt-ax" aria-hidden="true">{ticks.map((y) => <span key={y} style={{ left: P(y) }}>{y}</span>)}</div>
      <ol className="gt-l">
        {shown.map((r) => {
          const end = r.end ?? (r.start as number) + 0.15, w = `calc(${P(Math.max(end, (r.start as number) + 0.1))} - ${P(r.start as number)})`;
          const st = r.status ?? "new";
          const tip = `${r.label}: ${(STATUS_TEXT[st] ?? st).toLowerCase()}${r.units ? `, ${inr(r.units)} units` : ""}, declared ${Math.floor(r.start as number)} to ${r.end ? Math.floor(r.end) : "date not stated"}${r.pastDeclared ? ", past its declared completion date" : ""}`;
          return (
            <li key={r.reg_no} data-tip={tip}>
              <span className="sr-only">{tip}</span>
              <span className="hb-k">{r.href ? <a href={r.href}>{r.label}</a> : r.label}</span>
              <span className="gt-t">
                {ticks.map((y) => <u key={y} style={{ left: P(y) }} />)}
                <i className={r.pastDeclared ? "gt-past" : undefined} style={{ left: P(r.start as number), width: w, background: STATUS_COLOR[st] ?? C.slate }} />
                <b className="gt-now" style={{ left: P(today) }} />
              </span>
            </li>
          );
        })}
      </ol>
      <p className="gt-k" aria-hidden="true">
        <span><i style={{ background: C.teal }} />Registered as ongoing</span><span><i style={{ background: C.amber }} />Registered as new</span><span><i style={{ background: C.indigo }} />Marked completed</span>
        <span><i className="gt-past" style={{ background: C.slate }} />Past declared completion date</span><span><b className="gt-nowk" />Today</span>
      </p>
      {rows.length > shown.length ? <p className="dp-s" style={{ border: 0, paddingTop: 0 }}>Showing the {shown.length} most recent of {inr(rows.length)} projects. All are in the register below.</p> : null}
    </div>
  );
}

export type StackRow = { label: string; booked: number; total: number };
/** One row per project: bar length is the project's size, the filled part is the booked share. */
export function StackRows({ rows, label }: { rows: StackRow[]; label: string }) {
  const max = Math.max(1, ...rows.map((r) => r.total));
  return (
    <ol className="hb dv-sr" aria-label={label}>
      {rows.map((r, i) => {
        const share = r.total > 0 ? Math.round((r.booked / r.total) * 100) : 0;
        return (
          <li key={`${i}-${r.label}`} data-tip={`${r.label}: ${inr(r.booked)} of ${inr(r.total)} units booked (${share}%)`}>
            <span className="sr-only">{`${r.label}: ${inr(r.booked)} of ${inr(r.total)} units booked (${share}%)`}</span>
            <span className="hb-k">{r.label}</span>
            <span className="hb-t"><i style={{ width: `${Math.max(2, (r.total / max) * 100)}%`, background: C.slate, opacity: 0.35 }} /><i style={{ width: `${Math.max(0, (r.booked / max) * 100)}%`, background: C.teal }} /></span>
            <b className="hb-v">{share}% <small>of {inr(r.total)}</small></b>
          </li>
        );
      })}
    </ol>
  );
}

/** A figure against its reference on one scale: the builder, then the district, so the gap reads at a glance. */
export function Versus({ rows, label }: { rows: { label: string; v: number; text: string; color?: string }[]; label: string }) {
  const max = Math.max(1e-9, ...rows.map((r) => r.v));
  return (
    <ol className="hb vs" aria-label={label}>
      {rows.map((r) => (
        <li key={r.label} data-tip={`${r.label}: ${r.text}`}>
          <span className="hb-k">{r.label}</span>
          <span className="hb-t"><i style={{ width: `${Math.max(1.5, (r.v / max) * 100)}%`, background: r.color ?? C.teal }} /></span>
          <b className="hb-v">{r.text}</b>
        </li>
      ))}
    </ol>
  );
}

/** Own median declared build time beside the Gujarat median per start year: two bars per year, own first. */
export function PairedCols({ rows, label }: { rows: { year: number; own: number; market: number | null; n: number }[]; label: string }) {
  const max = Math.max(1, ...rows.flatMap((r) => [r.own, r.market ?? 0]));
  return (
    <div className="pc" role="group" aria-label={label}>
      <ol className="pc-l">
        {rows.map((r) => (
          <li key={r.year} data-tip={`${r.year}: this builder ${Math.round(r.own)} months (${r.n} ${r.n === 1 ? "project" : "projects"}), Gujarat median ${r.market != null ? Math.round(r.market) + " months" : "not enough projects"}`}>
            <span className="pc-y">{r.year}</span>
            <span className="pc-b"><i style={{ width: `${(r.own / max) * 76}%`, background: C.teal }} /><em>{Math.round(r.own)} mo</em></span>
            <span className="pc-b pc-m"><i style={{ width: `${((r.market ?? 0) / max) * 76}%`, background: C.slate }} /><em>{r.market != null ? `${Math.round(r.market)} mo` : "n/a"}</em></span>
          </li>
        ))}
      </ol>
      <p className="gt-k" aria-hidden="true"><span><i style={{ background: C.teal }} />This builder (median)</span><span><i style={{ background: C.slate }} />Gujarat median, same start year</span></p>
    </div>
  );
}
