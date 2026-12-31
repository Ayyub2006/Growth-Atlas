import type { Metadata } from "next";
import Breadcrumbs from "@/components/Breadcrumbs";

export const metadata: Metadata = { title: "Area alerts", robots: { index: false, follow: false } };

/** A placeholder that promises nothing: there is no form and no sender yet. Add the form only when delivery really works. */
export default function Alerts() {
  return (
    <>
      <Breadcrumbs crumbs={[{ name: "India", path: "/" }, { name: "Area alerts", path: "/account/alerts" }]} />
      <h1>Area alerts</h1>
      <p className="headline">Area alerts are coming soon.</p>
      <p className="sub">They are not available yet, so there is nothing to sign up for and nothing is stored from this page.</p>
    </>
  );
}
