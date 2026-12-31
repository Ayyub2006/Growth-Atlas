"use client";
import { useEffect, useState, type ReactNode } from "react";
import { authCall, failText, type AuthResult } from "@/lib/auth-client";

/** Loads one admin read route (GET /api/v1/auth/<path>). Re-runs when the path changes; shows the server's own sentence on a failure. */
export function useRead<T extends object>(path: string): { data: T | null; err: string; status: number; reload: () => void } {
  const [tick, setTick] = useState(0);
  const [s, setS] = useState<{ data: T | null; err: string; status: number; path: string }>({ data: null, err: "", status: 0, path: "" });
  useEffect(() => {
    let live = true;
    authCall<T>(path).then((r) => { if (live) setS({ data: r.ok ? (r.data as T) : null, err: r.ok ? "" : failText(r as unknown as AuthResult), status: r.status, path }); });
    return () => { live = false; };
  }, [path, tick]);
  const reload = () => setTick((t) => t + 1);
  return s.path === path ? { data: s.data, err: s.err, status: s.status, reload } : { data: null, err: "", status: 0, reload };
}

/** A wide table that scrolls sideways inside its own card, so the page never scrolls sideways at 390px. */
export function Table({ label, head, children }: { label: string; head: string[]; children: ReactNode }) {
  return (
    <div className="card"><div className="auth-scroll" role="region" aria-label={label} tabIndex={0}>
      <table className="plain-table"><thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{children}</tbody></table>
    </div></div>
  );
}

export const Loading = () => <p className="sub" role="status">Loading</p>;
export const Failed = ({ text }: { text: string }) => <p className="err" role="alert">{text}</p>;
export const ADMIN_BASE = "/account/admin";
export const num = (n: number | null | undefined) => (n ?? 0).toLocaleString("en-IN");
