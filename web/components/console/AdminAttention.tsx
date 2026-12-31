"use client";
import Link from "next/link";
import { ist } from "@/lib/console-types";
import StepUp from "./StepUp";
import { ADMIN_BASE, Failed, Loading, num, useRead } from "./AdminReadKit";

interface A { creatives_waiting: number; oldest_waiting: string | null; stale_cities: { city: string; days_old: number }[]; problem_deliveries: { id: string; problems: number }[] }

function Body() {
  const d = useRead<A>("/admin/attention");
  if (d.err) return <Failed text={d.err} />;
  if (!d.data) return <Loading />;
  const a = d.data;
  const clear = !a.creatives_waiting && !a.stale_cities.length && !a.problem_deliveries.length;
  return (
    <>
      <h1>Needs attention</h1>
      <p className="sub">Everything waiting on an admin right now.</p>
      {clear ? <p className="card" role="status">All clear. Nothing is waiting.</p> : null}
      {a.creatives_waiting ? (
        <section className="card" aria-labelledby="na-c"><h2 id="na-c" style={{ fontSize: "1.125rem" }}>Ads waiting for review: {num(a.creatives_waiting)}</h2>
          <p className="sub">Oldest has waited since {ist(a.oldest_waiting)}.</p><Link className="btn" href={`${ADMIN_BASE}/pilot/creatives`}>Open the review queue</Link></section>
      ) : null}
      {a.stale_cities.length ? (
        <section className="card" aria-labelledby="na-s"><h2 id="na-s" style={{ fontSize: "1.125rem" }}>Stale cities: {num(a.stale_cities.length)}</h2>
          <p className="sub">Newest listing is more than 7 days old.</p>
          <ul>{a.stale_cities.map((c) => <li key={c.city}>{c.city}: {c.days_old} days</li>)}</ul><Link href={`${ADMIN_BASE}/data-ops`}>Open data operations</Link></section>
      ) : null}
      {a.problem_deliveries.length ? (
        <section className="card" aria-labelledby="na-p"><h2 id="na-p" style={{ fontSize: "1.125rem" }}>Deliveries with a problem: {num(a.problem_deliveries.length)}</h2>
          <ul>{a.problem_deliveries.map((x) => <li key={x.id}><code>{x.id}</code>: {x.problems} table(s) to check</li>)}</ul><Link href={`${ADMIN_BASE}/data-ops`}>Open data operations</Link></section>
      ) : null}
    </>
  );
}
export default function AdminAttention() { return <StepUp><Body /></StepUp>; }
