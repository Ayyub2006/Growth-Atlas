import type { Metadata } from "next";
import AdminAttention from "@/components/console/AdminAttention";

export const metadata: Metadata = { title: "Needs attention", robots: { index: false, follow: false } };

export default function AttentionPage() {
  return <AdminAttention />;
}
