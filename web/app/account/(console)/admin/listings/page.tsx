import type { Metadata } from "next";
import AdminListings from "@/components/console/AdminListings";

export const metadata: Metadata = { title: "Listings", robots: { index: false, follow: false } };

export default function ListingsPage() {
  return <AdminListings />;
}
