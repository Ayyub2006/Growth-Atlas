import type { Metadata } from "next";
import AdminSourcesRead from "@/components/console/AdminSourcesRead";

export const metadata: Metadata = { title: "Sources", robots: { index: false, follow: false } };

export default function SourcesPage() {
  return <AdminSourcesRead />;
}
