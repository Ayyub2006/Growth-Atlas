import type { Metadata } from "next";
import { AdminListingDetail } from "@/components/console/AdminListings";

export const metadata: Metadata = { title: "Listing", robots: { index: false, follow: false } };

export default async function ListingPage({ params }: { params: Promise<{ ref: string }> }) {
  const { ref } = await params;
  return <AdminListingDetail refId={ref} />;
}
