import type { Metadata } from "next";
import AdminImportRead from "@/components/console/AdminImportRead";

export const metadata: Metadata = { title: "Import report", robots: { index: false, follow: false } };

export default function ImportReportPage() {
  return <AdminImportRead />;
}
