"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { authCall, type Member } from "@/lib/auth-client";

type Ctx = { user: Member; reload: () => Promise<void> };
const C = createContext<Ctx | null>(null);

/** Loads who is signed in once for the whole console; sends a signed-out visitor to /login. Everything under /account (console) reads it. */
export function ConsoleProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Member | null | undefined>(undefined);
  const reload = useCallback(async () => {
    const r = await authCall<{ user: Member | null }>("/me");
    if (r.ok && r.data.user) setUser(r.data.user);
    else window.location.replace("/login");
  }, []);
  useEffect(() => { void reload(); }, [reload]);
  if (user === undefined) return <p className="sub" role="status">Loading your console</p>;
  if (user === null) return null;
  return <C.Provider value={{ user, reload }}>{children}</C.Provider>;
}

export function useConsole(): Ctx {
  const v = useContext(C);
  if (!v) throw new Error("useConsole outside ConsoleProvider");
  return v;
}
