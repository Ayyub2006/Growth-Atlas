"use client";
import { useEffect, useRef } from "react";
import { applyRenewal, renewBody, viewBody, type Renewal, type ServerSlot } from "@/lib/ads";
import SponsoredAd, { type AdCreative } from "./SponsoredAd";

const VIEW_MS = 1000, VIEW_RATIO = 0.5, NEAR_MARGIN = "300px", STALE_MS = 90_000;
const post = (url: string, body: unknown) => fetch(url, { method: "POST", keepalive: true, headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

/** The sponsored creative with its hold renewal and view beacon. Loaded only when an ad actually arrives (see AdSlot). */
export default function LiveAd({ server, creative, page, sid, onKilled }: { server: ServerSlot; creative: AdCreative; page: string; sid: string; onKilled: () => void }) {
  const root = useRef<HTMLDivElement>(null);
  const creds = useRef({ slot: server, at: Date.now(), billable: true });
  const sent = useRef(false);
  const killedCb = useRef(onKilled);
  killedCb.current = onKilled;

  useEffect(() => {
    const el = root.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    let renewing: Promise<boolean> | null = null, timer: ReturnType<typeof setTimeout> | undefined, ratio = 0, dead = false;
    const renew = (): Promise<boolean> => {
      if (renewing && Date.now() - creds.current.at < STALE_MS) return renewing;
      renewing = (async () => {
        try {
          const res = await post("/api/v1/ads/hold/renew", renewBody(page, creds.current.slot));
          const r = (await res.json()) as Renewal;
          if (r.status === "killed") { creds.current.billable = false; if (!dead) killedCb.current(); return false; }
          const next = applyRenewal(creds.current.slot, r);
          if (!next) { creds.current.billable = false; return false; } // unavailable: keep showing, never beacon
          creds.current = { slot: next, at: Date.now(), billable: true };
          return true;
        } catch { creds.current.billable = false; return false; }
      })();
      return renewing;
    };
    const fire = async () => {
      timer = undefined;
      if (sent.current || !(await renew()) || sent.current || dead || ratio < VIEW_RATIO || document.visibilityState !== "visible") return;
      sent.current = true; // one view beacon per hold
      void post("/api/v1/ads/events", viewBody(sid, page, creds.current.slot, VIEW_MS, ratio)).catch(() => undefined);
    };
    const arm = () => { // a FRESH full second, only while the slot is at least half visible in a visible tab
      if (!timer && !sent.current && ratio >= VIEW_RATIO && document.visibilityState === "visible") timer = setTimeout(() => void fire(), VIEW_MS);
    };
    const disarm = () => { clearTimeout(timer); timer = undefined; };
    const near = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { near.disconnect(); void renew(); } }, { rootMargin: NEAR_MARGIN });
    const view = new IntersectionObserver((es) => {
      ratio = es[es.length - 1].intersectionRatio;
      if (ratio >= VIEW_RATIO) arm(); else disarm();
    }, { threshold: [0, 0.25, VIEW_RATIO, 0.75, 1] });
    // the observer does not fire again when a hidden tab returns at the same scroll position, so the tab state is tracked here
    const onVisibility = () => { if (document.visibilityState === "visible") arm(); else disarm(); };
    document.addEventListener("visibilitychange", onVisibility);
    near.observe(el); view.observe(el);
    return () => { dead = true; disarm(); document.removeEventListener("visibilitychange", onVisibility); near.disconnect(); view.disconnect(); };
  }, [page, sid]);

  const open = () => { if (creds.current.billable) void post("/api/v1/ads/events", viewBody(sid, page, creds.current.slot, 0, 1, "open")).catch(() => undefined); };
  return <SponsoredAd ad={creative} rootRef={root} onOpen={open} />;
}
