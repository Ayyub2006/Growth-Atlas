import type { Metadata } from "next";
import StepUp from "@/components/console/StepUp";
import { ImportUploadForm } from "@/components/console/AdminImportWrite";

export const metadata: Metadata = { title: "New import", robots: { index: false, follow: false } };

export default function NewImport() {
  return (
    <StepUp>
      <h1>New import</h1>
      <p className="sub">Pick a source that already has a saved mapping, then upload its CSV. Files with contact columns are refused.</p>
      <ImportUploadForm />
    </StepUp>
  );
}
