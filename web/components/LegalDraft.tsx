import type { ReactNode } from "react";
import { NOTICE_VERSION } from "@/lib/consent";

/** Shell for the legal pages: a visible draft notice, the notice version and a readable column. */
export default function LegalDraft({ title, children }: { title: string; children: ReactNode }) {
  return (
    <article className="legal">
      <h1>{title}</h1>
      <p className="draftnote" role="note">DRAFT, pending legal review. This is plain-language placeholder text and not yet the binding {title.toLowerCase()}.</p>
      <p className="sub">Version {NOTICE_VERSION}. When this version changes we ask for your privacy choices again.</p>
      {children}
    </article>
  );
}
