import type { Metadata } from "next";
import AdminReviewRead from "@/components/console/AdminReviewRead";

export const metadata: Metadata = { title: "Locality review", robots: { index: false, follow: false } };

export default function ReviewPage() {
  return <AdminReviewRead />;
}
