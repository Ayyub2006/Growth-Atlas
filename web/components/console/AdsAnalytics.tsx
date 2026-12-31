"use client";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { authCall, failText } from "@/lib/auth-client";
import { changeText, linePoints, pctText, presetRange, todayIst, type Analytics, type Preset } from "@/lib/ads-analytics";
import { AdsFrame } from "./AdsShared";

const n = (v: number) => v.toLocaleString("en-IN");
const KPIS = [
  { key: "served", label: "Impressions served", kind: "count" },
  { key: "viewable", label: "Viewable impressions", kind: "count" },
  { key: "clicks", label: "Clicks (ad opens)", kind: "count" },
  { key: "ctr", label: "CTR (clicks per viewable)", kind: "ctr" },
  { key: "leads", label: "Verified leads", kind: "count" },
] as const;
const W = 640, H = 180;

function Trend({ data }: { data: Analytics }) {
  const rows = data.daily;
  const max = Math.max(1, ...rows.map((r) => Math.max(r.viewable, r.clicks)));
  const first = rows[0]?.day ?? "", last = rows[rows.length - 1]?.day ?? "";
  return (
    <section className="card" style={{ marginTop: 16 }} aria-labelledby="an-tr">
      <h2 id="an-tr" style={{ fontSize: "1.125rem" }}>Per day, {first} to {last}</h2>
      <svg viewBox={`-36 -8 ${W + 48} ${H + 36}`} role="img" aria-labelledby="an-tt an-td" style={{ width: "100%", height: "auto", maxWidth: 760 }}>
        <title id="an-tt">Viewable impressions and clicks per day</title>
        <desc id="an-td">{`Line chart of ${rows.length} days. Peak is ${n(max)} in a day. The same numbers are in the table below the chart.`}</desc>
        <line x1="0" y1={H} x2={W} y2={H} stroke="currentColor" strokeOpacity="0.4" />
        <text x="-6" y="4" textAnchor="end" fontSize="11" fill="currentColor">{n(max)}</text>
        <text x="-6" y={H} textAnchor="end" fontSize="11" fill="currentColor">0</text>
        <polyline fill="none" stroke="var(--accent, #0b7a6f)" strokeWidth="2" points={linePoints(rows.map((r) => r.viewable), W, H, max)} />
        <polyline fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="5 4" points={linePoints(rows.map((r) => r.clicks), W, H, max)} />
        <text x="0" y={H + 16} fontSize="11" fill="currentColor">{first}</text>
        <text x={W} y={H + 16} textAnchor="end" fontSize="11" fill="currentColor">{last}</text>
      </svg>
      <p className="b-src"><b>Solid line</b>: viewable impressions. <b>Dashed line</b>: clicks.</p>
      <details><summary>Show the daily numbers as a table</summary>
        <div className="auth-scroll" role="region" aria-label="Daily numbers" tabIndex={0}><table className="plain-table">
          <thead><tr><th scope="col">Day</th><th scope="col">Served</th><th scope="col">Viewable</th><th scope="col">Clicks</th><th scope="col">CTR</th><th scope="col">Leads</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.day}><th scope="row">{r.day}</th><td>{n(r.served)}</td><td>{n(r.viewable)}</td><td>{n(r.clicks)}</td><td>{pctText(r.ctr)}</td><td>{n(r.leads)}</td></tr>)}</tbody>
        </table></div>
      </details>
    </section>
  );
}

function Table<T extends { served: number; viewable: number; clicks: number; leads: number; ctr: number | null }>({ id, title, first, rows, label }: { id: string; title: string; first: string; rows: T[]; label: (r: T) => string }) {
  return (
    <section className="card" style={{ marginTop: 16 }} aria-labelledby={id}><h2 id={id} style={{ fontSize: "1.125rem" }}>{title}</h2>
      {rows.length ? (
        <div className="auth-scroll" role="region" aria-label={title} tabIndex={0}><table className="plain-table">
          <thead><tr><th scope="col">{first}</th><th scope="col">Served</th><th scope="col">Viewable</th><th scope="col">Clicks</th><th scope="col">CTR</th><th scope="col">Leads</th></tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}><th scope="row">{label(r)}</th><td>{n(r.served)}</td><td>{n(r.viewable)}</td><td>{n(r.clicks)}</td><td>{pctText(r.ctr)}</td><td>{n(r.leads)}</td></tr>)}</tbody>
        </table></div>
      ) : <p className="sub">Nothing in this range.</p>}
    </section>
  );
}

function Body() {
  const [preset, setPreset] = useState<Preset>("28");
  const [range, setRange] = useState(() => presetRange(28, todayIst()));
  const [data, setData] = useState<Analytics | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(async (from: string, to: string) => {
    setData(null); setErr("");
    const r = await authCall<Analytics>(`/advertiser/analytics?from=${from}&to=${to}`);
    if (r.ok) setData(r.data); else setErr(failText(r));
  }, []);
  useEffect(() => { void load(range.from, range.to); }, [range, load]);

  function pick(p: Preset) {
    setPreset(p);
    if (p !== "custom") setRange(presetRange(Number(p), todayIst()));
  }
  function custom(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setRange({ from: String(f.get("from")), to: String(f.get("to")) });
  }
  const csv = (view: string) => `/account/ads/analytics.csv?view=${view}&from=${range.from}&to=${range.to}`;
  return (
    <>
      <div role="group" aria-label="Date range" style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
        {(["7", "28", "90", "custom"] as const).map((p) => <button key={p} type="button" className={preset === p ? "btn" : "btn ghost"} aria-pressed={preset === p} onClick={() => pick(p)}>{p === "custom" ? "Custom" : `Last ${p} days`}</button>)}
      </div>
      {preset === "custom" ? (
        <form onSubmit={custom} className="card" style={{ marginBottom: 12 }}>
          <div className="field"><label htmlFor="an-f">From</label><input id="an-f" name="from" type="date" required defaultValue={range.from} max={todayIst()} /></div>
          <div className="field"><label htmlFor="an-t">To</label><input id="an-t" name="to" type="date" required defaultValue={range.to} max={todayIst()} /></div>
          <button className="btn" type="submit">Show</button>
        </form>
      ) : null}
      {err ? <p className="err" role="alert">{err}</p> : null}
      {!data && !err ? <p className="sub" role="status">Loading</p> : null}
      {data ? (
        <>
          <p className="sub">{data.from} to {data.to} (IST), compared with {data.previous.from} to {data.previous.to}.</p>
          <ul aria-label="Key numbers" style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", listStyle: "none", padding: 0 }}>
            {KPIS.map((k) => (
              <li key={k.key} className="card">
                <span className="sub">{k.label}</span>
                <p style={{ fontSize: "1.5rem", margin: "4px 0" }}><b>{k.key === "ctr" ? pctText(data.totals.ctr) : n(data.totals[k.key])}</b></p>
                <span className="b-src">{changeText(data.change[k.key], k.kind)} vs the previous period</span>
              </li>
            ))}
          </ul>
          <Trend data={data} />
          <Table id="an-cr" title="By creative" first="Creative" rows={data.creatives} label={(r) => r.headline ?? `Creative ${r.ad_id}`} />
          <Table id="an-pg" title="By page" first="Page" rows={data.pages} label={(r) => r.page_path} />
          <section className="card" style={{ marginTop: 16 }} aria-labelledby="an-bl"><h2 id="an-bl" style={{ fontSize: "1.125rem" }}>Spend and billing</h2><p>{data.billing.message}</p></section>
          <p className="b-src">{data.note}</p>
          <p style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {(["daily", "creatives", "pages"] as const).map((v) => <a key={v} className="btn ghost" href={csv(v)} download>Download {v} (CSV)</a>)}
          </p>
        </>
      ) : null}
    </>
  );
}

export default function AdsAnalytics() {
  return <AdsFrame title="Analytics" current="/account/ads/analytics"><Body /></AdsFrame>;
}
