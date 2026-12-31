import { ANALYTICS_JS } from "@/lib/analytics";

/** The first-party analytics emitter (lib/analytics.ts). Server markup only: an inline script, no React, no hydration cost. */
export default function Analytics() {
  return <script dangerouslySetInnerHTML={{ __html: ANALYTICS_JS }} />;
}
