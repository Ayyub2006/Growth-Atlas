"use client";
import "./globals.css";

export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <html lang="en">
      <body>
        <main id="main">
          <div className="wrap">
            <div className="statuspage">
              <h1>The Atlas could not load this page</h1>
              <p className="sub">Our data service did not answer. Nothing on this page is out of date or wrong; it just is not here yet. Try again in a moment.</p>
              <p><button type="button" className="btn" onClick={reset}>Try again</button></p>
            </div>
          </div>
        </main>
      </body>
    </html>
  );
}
