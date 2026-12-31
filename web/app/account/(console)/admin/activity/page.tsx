import type { Metadata } from "next";
import AdminActivity from "@/components/console/AdminActivity";

export const metadata: Metadata = { title: "Activity", robots: { index: false, follow: false } };

export default function Activity() {
  return <AdminActivity />;
}
