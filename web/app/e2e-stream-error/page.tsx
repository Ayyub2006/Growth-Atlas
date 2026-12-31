import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

// TEST-ONLY. It exists so the cross-browser run can prove that a server error AFTER the first part of a page has been sent still ends
// in the global error page (app/global-error.tsx), not a half page or a blank one. It answers 404 unless the process was started with
// E2E_STREAM_ERROR_ROUTE=1, which only the throwaway container of tests/e2e/cross-browser.spec.ts sets: the preview and production
// never do, so there it is a plain not-found page.
export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Stream error test", robots: { index: false, follow: false } };

async function Late(): Promise<never> {
  await new Promise((r) => setTimeout(r, 400));
  throw new Error("e2e: the stream failed after the shell was sent");
}

export default function StreamErrorTest() {
  if (process.env.E2E_STREAM_ERROR_ROUTE !== "1") notFound();
  return (
    <div>
      <h1 data-testid="shell">Shell sent</h1>
      <Suspense fallback={<p data-testid="pending">Loading the rest of the page.</p>}>
        <Late />
      </Suspense>
    </div>
  );
}
