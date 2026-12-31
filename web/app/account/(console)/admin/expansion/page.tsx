import type { Metadata } from "next";
import AdminExpansionRead from "@/components/console/AdminExpansionRead";

export const metadata: Metadata = { title: "Expansion", robots: { index: false, follow: false } };

export default function ExpansionPage() {
  return <AdminExpansionRead />;
}
