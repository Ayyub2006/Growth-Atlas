import type { Metadata } from "next";
import AdminDashboard from "@/components/console/AdminDashboard";

export const metadata: Metadata = { title: "Admin dashboard", robots: { index: false, follow: false } };

export default function Admin() {
  return <AdminDashboard />;
}
