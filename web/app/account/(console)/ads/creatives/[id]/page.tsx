import type { Metadata } from "next";
import { notFound } from "next/navigation";
import AdsBuilder from "@/components/console/AdsBuilder";

export const metadata: Metadata = { title: "Creative", robots: { index: false, follow: false } };

export default async function Creative({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[0-9]{1,15}$/.test(id)) notFound(); // the API answers 404 for an id that is not yours; a non-number never reaches it
  return <AdsBuilder id={Number(id)} />;
}
