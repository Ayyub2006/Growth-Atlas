/* The signed-in advertiser's analytics as a CSV download (view=daily|creatives|pages, from, to). Hands the visitor's session cookie to the API, which reads
   the advertiser from the session (no id is accepted), neutralises spreadsheet formulas and rate-limits. Same-origin navigation only. */
export const dynamic = "force-dynamic";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
const FAIL = { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" };

export async function GET(request: Request): Promise<Response> {
  const site = request.headers.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") return new Response("Not allowed.", { status: 403, headers: FAIL });
  const cookie = request.headers.get("cookie");
  if (!cookie) return new Response("Sign in to download your analytics.", { status: 401, headers: FAIL });
  const src = new URL(request.url).searchParams;
  const q = new URLSearchParams();
  for (const k of ["view", "from", "to"]) { const v = src.get(k); if (v) q.set(k, v.slice(0, 20)); }
  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}/api/v1/auth/advertiser/analytics.csv?${q}`, { headers: { cookie, "sec-fetch-site": "same-origin" }, cache: "no-store", signal: AbortSignal.timeout(20_000) });
  } catch {
    return new Response("The download is unavailable right now. Try again in a minute.", { status: 503, headers: FAIL });
  }
  if (!upstream.ok) {
    const ok = [400, 401, 403, 429].includes(upstream.status);
    const text = upstream.status === 429 ? "Too many downloads. Wait a minute." : upstream.status === 400 ? "That date range or view is not valid." : ok ? "The analytics download is for signed-in advertiser accounts." : "The download is unavailable right now.";
    return new Response(text, { status: ok ? upstream.status : 502, headers: FAIL });
  }
  return new Response(upstream.body, {
    status: 200,
    headers: { "content-type": "text/csv; charset=utf-8", "content-disposition": upstream.headers.get("content-disposition") ?? 'attachment; filename="analytics.csv"', "cache-control": "no-store", "x-content-type-options": "nosniff" },
  });
}
