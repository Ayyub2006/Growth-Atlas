"use client";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";
import { pickSearchTarget } from "@/lib/search-pick";

/** The board's search form: an exact or single same-site match opens directly; anything else opens the /search list (lib/search-pick). */
export function useBoardSearch() {
  const router = useRouter();
  return async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const input = form.elements.namedItem("q") as HTMLInputElement | null;
    const q = input?.value.trim() ?? "";
    if (!input || q.length < 2) return;
    input.setCustomValidity("");
    try {
      const res = await fetch(`/api/v1/search?q=${encodeURIComponent(q)}`);
      const json = res.ok ? ((await res.json()) as { results?: { name: string; url: string }[] }) : null;
      const rs = json?.results ?? [];
      if (!json) { form.submit(); return; } // the client API is unreachable: let the server search page answer (GET /search)
      const t = pickSearchTarget(q, rs); // same rule as the server page: exact/single and same-site only, else the list
      router.push("go" in t ? t.go : t.list);
      return;
    } catch {
      form.submit(); return; // same: the server page is the fallback, not a dead end
    }
  };
}
