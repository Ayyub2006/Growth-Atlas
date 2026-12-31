import type { ReactNode } from "react";
import LastUpdatedLabel from "./LastUpdatedLabel";
import SourceBadge, { type SourceTone } from "./SourceBadge";

export type StatTone = "default" | "forest" | "sage" | "amber";

export default function StatisticCard({
  label,
  value,
  sub,
  tone = "default",
  sourceLabel,
  sourceTone = "neutral",
  asOf,
  className = "",
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  tone?: StatTone;
  sourceLabel?: string;
  sourceTone?: SourceTone;
  asOf?: string | null;
  className?: string;
}) {
  return (
    <article className={`ga-stat ga-stat-${tone} ${className}`.trim()}>
      <div className="ga-stat-top">
        <span className="ga-stat-label">{label}</span>
        {sourceLabel ? <SourceBadge label={sourceLabel} tone={sourceTone} /> : null}
      </div>
      <div className="ga-stat-value">{value}</div>
      {sub ? <p className="ga-stat-sub">{sub}</p> : null}
      {asOf ? (
        <div className="ga-stat-foot">
          <LastUpdatedLabel date={asOf} />
        </div>
      ) : null}
    </article>
  );
}
