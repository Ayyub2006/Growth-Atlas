import type { ReactNode } from "react";

export default function Kpi({ tone = "teal", value, label, sub }: { tone?: "teal" | "coral" | "amber" | "indigo" | "slate"; value: ReactNode; label: string; sub?: string }) {
  return (
    <div className={`kpi kpi-${tone}`}>
      <div className="kpi-v">{value}</div>
      <div className="kpi-k">{label}</div>
      {sub ? <div className="kpi-s">{sub}</div> : null}
    </div>
  );
}
