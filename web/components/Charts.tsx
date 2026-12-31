import { shortPeriod, fmtPeriod } from "@/lib/format";

export type ChartLabel = { period: string; provisional: boolean };
export type ChartSeries = { name: string; cls: "ln" | "ln2"; values: (number | null)[] };

const DIMS = { wide: { W: 640, H: 260, step: 3 }, narrow: { W: 330, H: 240, step: 4 } } as const;
const L = 36, R = 12, T = 12, B = 34;

function Line({ id, labels, series, yLabel, source, size }: { id: string; labels: ChartLabel[]; series: ChartSeries[]; yLabel: string; source: string; size: keyof typeof DIMS }) {
  const { W, H, step } = DIMS[size];
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  const lo = Math.floor(Math.min(...all) - 2), hi = Math.ceil(Math.max(...all) + 2);
  const x = (i: number) => L + ((W - L - R) * i) / Math.max(1, labels.length - 1);
  const y = (v: number) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  const ticks = [lo, lo + (hi - lo) / 2, hi].map(Math.round);
  const last = labels.length - 1;
  const lastProvisional = labels[last]?.provisional ?? false;
  const showLabel = (i: number) => i === last || ((last - i) % step === 0 && !(lastProvisional && last - i < step));
  return (
    <svg className={`chart chart-${size}`} viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}t`}>
      <title id={`${id}t`}>{`${yLabel}. ${source}`}</title>
      {ticks.map((t) => (
        <g key={t}>
          <line className="gl" x1={L} x2={W - R} y1={y(t)} y2={y(t)} />
          <text x={L - 6} y={y(t) + 4} textAnchor="end">{t}</text>
        </g>
      ))}
      {labels.map((l, i) => showLabel(i) && (
        <text key={l.period} x={x(i)} y={H - 12} textAnchor={i === last ? "end" : "middle"}>{shortPeriod(l.period, l.provisional)}</text>
      ))}
      {series.map((s) => {
        const pts = s.values.map((v, i) => (v === null ? null : ([x(i), y(v)] as const))).filter((p): p is readonly [number, number] => p !== null);
        const solid = lastProvisional ? pts.slice(0, -1) : pts;
        const end = pts[pts.length - 1], prev = pts[pts.length - 2];
        return (
          <g key={s.name}>
            <polyline className={s.cls} points={solid.map((p) => p.join(",")).join(" ")} />
            {lastProvisional && end && prev && (
              <>
                <line className={s.cls} style={{ strokeDasharray: "3 3" }} x1={prev[0]} y1={prev[1]} x2={end[0]} y2={end[1]} />
                <circle cx={end[0]} cy={end[1]} r={4.5} fill="var(--surface)" stroke={s.cls === "ln" ? "var(--accent)" : "var(--ink2)"} strokeWidth={2}>
                  <title>{`${s.name}, ${fmtPeriod(labels[last].period, true)}: ${s.values[last]}. Hollow point and dashed segment mark the provisional quarter.`}</title>
                </circle>
              </>
            )}
          </g>
        );
      })}
      <text x={L} y={9}>{yLabel}</text>
    </svg>
  );
}

export function LineChart(props: { id: string; labels: ChartLabel[]; series: ChartSeries[]; yLabel: string; source: string }) {
  const last = props.labels[props.labels.length - 1];
  return (
    <div>
      <div className="chart-wide"><Line {...props} id={`${props.id}w`} size="wide" /></div>
      <div className="chart-narrow"><Line {...props} id={`${props.id}n`} size="narrow" /></div>
      {last?.provisional && (
        <p className="sub chart-caption" data-testid="provisional-caption">{`* Provisional: ${fmtPeriod(last.period, false)} (RBI). The last point is hollow and its segment dashed.`}</p>
      )}
      <div className="legendrow">
        {props.series.map((s) => (
          <span key={s.name}>
            <svg width="26" height="8" aria-hidden="true"><line x1="0" x2="26" y1="4" y2="4" className={s.cls} /></svg> {s.name}
          </span>
        ))}
      </div>
      <details className="alt">
        <summary>View as table</summary>
        <div className="tablewrap" tabIndex={0} role="region" aria-label="Chart data table (scrolls sideways on a small screen)">
          <table>
            <thead><tr><th>Quarter</th>{props.series.map((s) => <th key={s.name} className="num">{s.name}</th>)}</tr></thead>
            <tbody>
              {props.labels.map((l, i) => (
                <tr key={l.period}>
                  <th scope="row">{fmtPeriod(l.period, l.provisional)}</th>
                  {props.series.map((s) => <td key={s.name} className="num">{s.values[i] ?? ""}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

export function BarChart({ id, data, yLabel, unit }: { id: string; data: { key: string | number; projects: number }[]; yLabel: string; unit: string }) {
  if (data.length === 0) return <div className="empty">No dated projects to chart yet.</div>;
  const W = 640, H = 220, L2 = 28, R2 = 8, T2 = 14, B2 = 30;
  const mx = Math.max(...data.map((d) => d.projects)) * 1.1;
  const bw = (W - L2 - R2) / data.length;
  const y = (v: number) => T2 + (H - T2 - B2) * (1 - v / mx);
  const every = data.length > 14 ? 2 : 1;
  return (
    <div>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}t`}>
        <title id={`${id}t`}>{yLabel}</title>
        <line className="gl" x1={L2} x2={W - R2} y1={H - B2} y2={H - B2} />
        {data.map((d, i) => (
          <g key={d.key}>
            <rect className="bar" x={L2 + i * bw + 3} y={y(d.projects)} width={Math.max(1, bw - 6)} height={H - B2 - y(d.projects)}><title>{`${d.key}: ${d.projects} ${unit}`}</title></rect>
            {i % every === 0 && <text x={L2 + i * bw + bw / 2} y={H - 12} textAnchor="middle">{data.length > 8 && /^\d{4}$/.test(String(d.key)) ? `'${String(d.key).slice(2)}` : d.key}</text>}
            {every === 1 && <text x={L2 + i * bw + bw / 2} y={y(d.projects) - 3} textAnchor="middle">{d.projects}</text>}
          </g>
        ))}
        <text x={L2} y={9}>{yLabel}</text>
      </svg>
      <details className="alt">
        <summary>View as table</summary>
        <div className="tablewrap" tabIndex={0} role="region" aria-label="Chart data table (scrolls sideways on a small screen)">
          <table>
            <thead><tr><th>Year</th><th className="num">{unit}</th></tr></thead>
            <tbody>{data.map((d) => <tr key={d.key}><th scope="row">{d.key}</th><td className="num">{d.projects}</td></tr>)}</tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
