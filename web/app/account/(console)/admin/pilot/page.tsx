import type { Metadata } from "next";
import AdminPilot from "@/components/console/AdminPilot";

export const metadata: Metadata = { title: "Pilot ads", robots: { index: false, follow: false } };

export default function Pilot() {
  return <AdminPilot />;
}
