import Link from "next/link";
import type { Crumb } from "@/lib/seo";

/** Visible breadcrumb; the last crumb is the current page. Names only, never a template string. */
export default function Breadcrumbs({ crumbs }: { crumbs: Crumb[] }) {
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      {crumbs.map((c, i) => (
        <span key={c.path}>
          {i > 0 && " / "}
          {i === crumbs.length - 1 ? <span aria-current="page">{c.name}</span> : <Link href={c.path}>{c.name}</Link>}
        </span>
      ))}
    </nav>
  );
}
