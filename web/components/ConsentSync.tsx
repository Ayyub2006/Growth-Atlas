"use client";
import { useEffect } from "react";

/**
 * Re-applies html[data-consent] after hydration. When React recovers from a hydration error it re-renders the document on the
 * client and drops attributes that scripts set before hydration; this effect runs on that fresh render and restores the bar.
 */
export default function ConsentSync() {
  useEffect(() => {
    (window as unknown as { __atlasConsentSync?: () => void }).__atlasConsentSync?.();
  }, []);
  return null;
}
