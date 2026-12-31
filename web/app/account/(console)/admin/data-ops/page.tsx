import type { Metadata } from "next";
import AdminDataOps from "@/components/console/AdminDataOps";

export const metadata: Metadata = { title: "Data operations", robots: { index: false, follow: false } };

export default function DataOpsPage() {
  return <AdminDataOps />;
}
