"use client";
import { lazy, Suspense, useEffect, useState, useSyncExternalStore } from "react";
import { toCreative } from "@/lib/ads";
import { usePathname } from "next/navigation";
import { getFeed, getServerFeed, routeKey, startFeed, subscribe } from "@/lib/adfeed";
import HouseSlot, { type SlotKind } from "./HouseSlot";
import type { AdCreative } from "./SponsoredAd";

// the creative, its observers and the beacon code are a separate chunk: a page with no sponsored ad never downloads them
const LiveAd = lazy(() => import("./LiveAd"));
const saveData = () => (navigator as unknown as { connection?: { saveData?: boolean } }).connection?.saveData === true;

/**
 * One reserved slot. It is a house tile on the server and until the page's ads arrive, and the sponsored creative takes the
 * same fixed box (no layout shift). The hold behind a creative is renewed when the slot nears the viewport; the view beacon
 * (50% visible for 1 s) is sent once, with the renewed token. A killed or unrenewable creative never beacons, and a killed one
 * is replaced by the house tile at once.
 */
export default function AdSlot({ slot, kind, index }: { slot: AdCreative["slot"]; kind: SlotKind; index: number }) {
  const feed = useSyncExternalStore(subscribe, getFeed, getServerFeed);
  const pathname = usePathname();
  const [killedHold, setKilledHold] = useState<string | null>(null);
  useEffect(() => { startFeed(pathname); }, [pathname]);
  // only this route's feed may render here: during a client-side navigation the previous route's slots are never shown
  const server = feed.page === routeKey(pathname) ? feed.slots[slot] : undefined;
  const creative = server && server.hold_id !== killedHold ? toCreative(server, saveData()) : null;
  const settled = feed.state === "done" && feed.page === routeKey(pathname); // the answer is in: an empty slot is now known to be empty
  // keyed by route + slot: a client-side navigation always starts the next page's slot at the full reserved size (never a compact one carried over)
  if (!server || !creative) return <HouseSlot key={`${routeKey(pathname)}:${slot}`} kind={kind} index={index} settled={settled} />;
  return (
    <Suspense fallback={<HouseSlot kind={kind} index={index} />}>{/* the same box while the chunk loads: nothing shifts */}
      <LiveAd key={server.hold_id} server={server} creative={creative} page={feed.page} sid={feed.sid} onKilled={() => setKilledHold(server.hold_id ?? null)} />
    </Suspense>
  );
}
