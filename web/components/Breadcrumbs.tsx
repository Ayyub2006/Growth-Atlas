import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { Crumb } from "@/lib/seo";

/** Visible breadcrumb; the last crumb is the current page. Names only, never a template string. */
export default function Breadcrumbs({ crumbs }: { crumbs: Crumb[] }) {
  if (crumbs.length === 0) return null;
  return (
    <nav className="crumbs ga-crumbs" aria-label="Breadcrumb">
      <ol>
        {crumbs.map((c, i) => {
          const isLast = i === crumbs.length - 1;
          return (
            <li key={c.path}>
              {i > 0 ? <ChevronRight size={14} strokeWidth={1.75} className="ga-crumb-sep" aria-hidden="true" /> : null}
              {isLast ? <span aria-current="page">{c.name}</span> : <Link href={c.path}>{c.name}</Link>}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
