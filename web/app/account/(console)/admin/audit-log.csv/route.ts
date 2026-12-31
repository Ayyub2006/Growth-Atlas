/* The admin audit log as a CSV download. Hands the admin's session cookie to the API (admin + fresh authenticator step-up are checked there), which
   redacts, neutralises spreadsheet formulas and returns the same filtered page. Same-origin navigation only. */
export const dynamic = "force-dynamic";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
const FAIL = { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" };

export async function GET(request: Request): Promise<Response> {
  const site = request.headers.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") return new Response("Not allowed.", { status: 403, headers: FAIL });
  const cookie = request.headers.get("cookie");
  if (!cookie) return new Response("Sign in to download the audit log.", { status: 401, headers: FAIL });
  const src = new URL(request.url).searchParams;
  const q = new URLSearchParams({ fmt: "csv", size: "500" });
  for (const k of ["log", "q", "frm", "to", "page"]) { const v = src.get(k); if (v) q.set(k, v.slice(0, 100)); }
  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}/api/v1/auth/admin/audit-log?${q}`, { headers: { cookie, "sec-fetch-site": "same-origin" }, cache: "no-store", signal: AbortSignal.timeout(20_000) });
  } catch {
    return new Response("The download is unavailable right now. Try again in a minute.", { status: 503, headers: FAIL });
  }
  if (!upstream.ok) {
    const ok = [400, 401, 403, 429].includes(upstream.status);
    const text = upstream.status === 400 ? "Those filters are not valid." : upstream.status === 401 || upstream.status === 403 ? "Sign in as an admin and confirm your authenticator code, then try again." : upstream.status === 429 ? "Too many downloads. Wait a minute." : "The download is unavailable right now.";
    return new Response(text, { status: ok ? upstream.status : 502, headers: FAIL });
  }
  return new Response(upstream.body, {
    status: 200,
    headers: { "content-type": "text/csv; charset=utf-8", "content-disposition": 'attachment; filename="audit-log.csv"', "cache-control": "no-store", "x-content-type-options": "nosniff" },
  });
}
