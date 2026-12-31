import { Clock } from "lucide-react";

/** Honest freshness label. Never invents a date; renders nothing if no date is supplied. */
export default function LastUpdatedLabel({
  date,
  prefix = "As of",
  className = "",
}: {
  date?: string | null;
  prefix?: string;
  className?: string;
}) {
  if (!date || !date.trim()) return null;
  return (
    <span className={`ga-updated ${className}`.trim()}>
      <Clock size={13} strokeWidth={1.8} aria-hidden="true" />
      <span>
        {prefix} {date}
      </span>
    </span>
  );
}
