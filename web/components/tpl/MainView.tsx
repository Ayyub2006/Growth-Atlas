"use client";
import { useState } from "react";
import MainBoard from "./boards/Main";
import { useBoardSearch } from "./useBoardSearch";
import type { MainData } from "@/lib/boards/main";

const LOOK = { g: ["#FFC857", "#0A1424", "0", "#FFC857"], i: ["#4B4FC9", "#FFFFFF", "0", "#9A9DFF"], n: ["transparent", "#B5C2D0", "1.5px dashed #5B7389", "#5B7389"] } as const;
type F = "all" | "data" | "none";

/** Main board with its two behaviours: the state filter tabs and the search form. Layout is the generated board. */
export default function MainView({ d, mapCard, extra }: { d: MainData; mapCard?: React.ReactNode; extra?: React.ReactNode }) {
  const [f, setF] = useState<F>("all");
  const onSearch = useBoardSearch();
  const states = d.states.map((s) => {
    const k = LOOK[s.kind];
    const on = f === "all" || (f === "data" ? s.kind !== "n" : s.kind === "n");
    return { ...s, bg: k[0], fg: k[1], bd: k[2], dot: k[3], op: on ? 1 : 0.25, rank: s.kind === "g" ? 0 : s.kind === "i" ? 1 : 2 };
  });
  const dir = [...states].sort((a, b) => a.rank - b.rank || a.name.localeCompare(b.name));
  const tab = (id: F, label: string) => ({ label, pick: () => setF(id), bg: f === id ? "#FFC857" : "#15263D", fg: f === id ? "#0A1424" : "#EAF0F6" });
  const heroExtra = (
    <div className="b-c hero-coverage" style={{ padding: "16px", gap: "10px" }} data-hero-coverage="">
      <div style={{ fontWeight: 600 }}>How many cities have a price index?</div>
      <div role="img" aria-label={d.venn.aria} style={{ display: "flex", height: "28px", borderRadius: "8px", overflow: "hidden", fontSize: "12px", fontWeight: 600, color: "var(--k-text-0A1424)" }}>
        <span style={{ flex: d.venn.r, background: "var(--k-bg-9A9DFF)", display: "flex", alignItems: "center", justifyContent: "center" }}>{d.venn.r}</span>
        <span style={{ flex: d.venn.b, background: "var(--k-bg-FFC857)", display: "flex", alignItems: "center", justifyContent: "center" }}>{d.venn.b} in both</span>
        <span style={{ flex: d.venn.n, background: "var(--k-bg-5EDCCB)", display: "flex", alignItems: "center", justifyContent: "center" }}>{d.venn.n}</span>
      </div>
      <div className="b-src" style={{ display: "flex", flexWrap: "wrap", gap: "4px 16px" }}><span>RBI · {d.venn.rbi} cities, registered sales</span><span>NHB · {d.venn.nhb} cities, lender valuations</span><span>{d.venn.all} distinct cities across {d.venn.states} states and UTs</span></div>
    </div>
  );
  const v = { ...d, mapCard, extra, heroExtra, states, dir1: dir.slice(0, d.nStates - d.nNone), dir2: dir.slice(d.nStates - d.nNone), onSearch,
    tabs: [tab("all", `All ${d.nStates}`), tab("data", `With data ${d.nStates - d.nNone}`), tab("none", `No data yet ${d.nNone}`)] };
  return <div className="tpl-board tpl-main"><MainBoard v={v} /></div>;
}
