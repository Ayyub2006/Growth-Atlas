import type { Metadata } from "next";
import AdminPerformanceRead from "@/components/console/AdminPerformanceRead";

export const metadata: Metadata = { title: "Performance", robots: { index: false, follow: false } };

export default function PerformancePage() {
  return <AdminPerformanceRead />;
}
