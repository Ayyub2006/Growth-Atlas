import type { ReactNode } from "react";

export type SourceTone = "official" | "registered" | "asking" | "estimate" | "indicative" | "corroborated" | "neutral";

/** Distinguishes data provenance (official index vs. registered filing vs. asking price vs. estimate). */
export default function SourceBadge({
  label,
  tone = "neutral",
  title,
  children,
  className = "",
}: {
  label?: string;
  tone?: SourceTone;
  title?: string;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <span className={`ga-source ga-source-${tone} ${className}`.trim()} title={title}>
      {children ?? label}
    </span>
  );
}
