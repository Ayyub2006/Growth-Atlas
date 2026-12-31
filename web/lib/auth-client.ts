/* Browser-side calls to the member API (same origin; the session is an HttpOnly cookie the page never sees). */
export type Member = { id: number; email: string; name: string | null; role: "member" | "advertiser" | "analyst" | "admin"; mfa_fresh: boolean; totp_confirmed: boolean; has_password: boolean; enrol_open: boolean };
export type AuthResult<T = Record<string, unknown>> = { ok: boolean; status: number; data: T & { error?: string; message?: string } };

export async function authCall<T = Record<string, unknown>>(path: string, method: "GET" | "POST" = "GET", body?: unknown): Promise<AuthResult<T>> {
  try {
    const res = await fetch(`/api/v1/auth${path}`, {
      method, credentials: "same-origin", cache: "no-store",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = (await res.json().catch(() => ({}))) as AuthResult<T>["data"];
    return { ok: res.ok, status: res.status, data };
  } catch {
    return { ok: false, status: 0, data: { error: "network", message: "Could not reach the server. Check your connection and try again." } as AuthResult<T>["data"] };
  }
}

/** The text shown for a failed call: the server's own sentence when it sent one, else a plain fallback. Never the address or the password. */
export const STEP_UP_TEXT = "Confirm your authenticator code again. Your check expired: reload this page, enter the 6-digit code from your authenticator app, then repeat the change.";
export const failText = (r: AuthResult): string =>
  r.data.message ?? (r.status === 403 && r.data.error === "step_up_required" ? STEP_UP_TEXT : r.status === 401 ? "Your session ended. Sign in again." : undefined) ?? (r.status === 429 ? "Too many attempts. Wait a while and try again." : r.status >= 500 || r.status === 0 ? "Something went wrong on our side. Try again in a minute." : "That did not work. Check what you entered.");

/** Spaces every four characters so a secret is easy to type into an authenticator app. */
export const groupKey = (s: string): string => s.replace(/(.{4})/g, "$1 ").trim();
