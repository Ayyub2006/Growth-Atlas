"use client";
import Link from "next/link";
import { useState } from "react";
import { dmy, money } from "@/lib/format";

export type CardProject = { id: number; name: string; ptype: string | null; declared: { min: number | null; max: number | null; swapped: boolean }; start: string | null; done: string | null };
const FIRST = 6;

const declared = (d: CardProject["declared"]) => (d.min === null || d.max === null ? "not stated" : `${money(d.min)} to ${money(d.max)}${d.swapped ? " (reordered)" : ""}`);

/** Stacked cards for phones: the 6 most recent, then a keyboard-operable reveal, so the Budget lens is reachable sooner. */
export default function ProjectCards({ projects, total }: { projects: CardProject[]; total: number | null }) {
  const [all, setAll] = useState(false);
  const shown = all ? projects : projects.slice(0, FIRST);
  const more = projects.length > FIRST;
  return (
    <div className="pcards-wrap">
      <ul className="pcards" aria-label="Projects" id="pcards">
        {shown.map((q) => (
          <li key={q.id}>
            <strong><Link href={`/projects/${q.id}`}>{q.name}</Link></strong>
            <span className="sub">{q.ptype ?? "not stated"}</span>
            <dl className="kv"><dt>Declared unit price</dt><dd>{declared(q.declared)}</dd><dt>Start</dt><dd>{dmy(q.start)}</dd><dt>Completion</dt><dd>{dmy(q.done)}</dd></dl>
          </li>
        ))}
      </ul>
      {more && (
        <div className="pcards-more">
          <button type="button" className="btn ghost" aria-expanded={all} aria-controls="pcards" onClick={() => setAll(!all)}>
            {all ? "Show fewer projects" : `See all ${projects.length} recent projects`}
          </button>
          <p className="sub">{total !== null && total > projects.length ? `Showing the ${projects.length} most recent of ${total} registered projects.` : `${projects.length} projects.`}</p>
        </div>
      )}
    </div>
  );
}
