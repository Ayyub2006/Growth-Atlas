"use client";
// One fetch of the five slots per page view, shared by every AdSlot through useSyncExternalStore. The server snapshot is
// always "idle" (every slot a house tile), so the first paint never waits for an ad and the boxes are reserved from the start.
import { adFeedUrl, type ServerSlot, type SlotName } from "./ads";

export type Feed = { state: "idle" | "loading" | "done"; slots: Partial<Record<SlotName, ServerSlot>>; page: string; sid: string };
const IDLE: Feed = { state: "idle", slots: {}, page: "", sid: "" };
let feed: Feed = IDLE;
const subs = new Set<() => void>();
const set = (f: Feed) => { feed = f; subs.forEach((cb) => cb()); };

export const subscribe = (cb: () => void) => { subs.add(cb); return () => { subs.delete(cb); }; };
export const getFeed = (): Feed => feed;
export const getServerFeed = (): Feed => IDLE;

/** A random per-tab id (sessionStorage only, never persisted, never linked to a visitor): frequency counting and beacon dedupe. */
function tabId(): string {
  try {
    let id = sessionStorage.getItem("ra-sid");
    if (!id) { id = crypto.randomUUID().replace(/-/g, ""); sessionStorage.setItem("ra-sid", id); }
    return id;
  } catch { return crypto.randomUUID().replace(/-/g, ""); }
}

export const routeKey = (pathname: string): string => pathname.replace(/^\/+|\/+$/g, "").toLowerCase();

let ctl: AbortController | null = null;

async function load(page: string, signal: AbortSignal) {
  const sid = tabId();
  try {
    const res = await fetch(adFeedUrl(page, sid), { headers: { "x-atlas-session": sid }, cache: "no-store", signal });
    const body = res.ok ? ((await res.json()) as { slots?: ServerSlot[] }) : { slots: [] };
    if (signal.aborted || feed.page !== page) return; // a late answer for a route we already left is dropped
    const slots: Feed["slots"] = {};
    for (const s of body.slots ?? []) slots[s.slot] = s;
    set({ state: "done", slots, page, sid });
  } catch {
    if (!signal.aborted && feed.page === page) set({ state: "done", slots: {}, page, sid }); // an ad failure never reaches the page
  }
}

/**
 * Starts the fetch for this route once the page has loaded and the browser is idle (never on the critical path). The feed is
 * keyed by route: every slot of a visit calls this and only the first does anything; a client-side navigation to another
 * route aborts the previous route's request and fetches afresh (a return to a route is a new visit with new holds).
 */
export function startFeed(pathname: string): void {
  const page = routeKey(pathname);
  if (feed.page === page && feed.state !== "idle") return;
  ctl?.abort();
  const mine = (ctl = new AbortController());
  set({ ...IDLE, state: "loading", page, sid: tabId() });
  const go = () => { if (!mine.signal.aborted) void load(page, mine.signal); };
  const idle = () => (typeof requestIdleCallback === "function" ? requestIdleCallback(go, { timeout: 1500 }) : setTimeout(go, 200));
  if (document.readyState === "complete") idle(); else addEventListener("load", idle, { once: true });
}
