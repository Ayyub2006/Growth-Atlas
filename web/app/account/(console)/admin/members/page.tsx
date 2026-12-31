import type { Metadata } from "next";
import AdminMembers from "@/components/console/AdminMembers";

export const metadata: Metadata = { title: "Members", robots: { index: false, follow: false } };

export default function Members() {
  return <AdminMembers />;
}
