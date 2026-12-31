import { describe, expect, it } from "vitest";
import { failText, STEP_UP_TEXT, type AuthResult } from "@/lib/auth-client";

const res = (status: number, data: AuthResult["data"]): AuthResult => ({ ok: false, status, data });

describe("failText", () => {
  it("tells the admin to confirm the authenticator code again when the step-up lapsed", () => {
    const t = failText(res(403, { error: "step_up_required", totp_confirmed: true }));
    expect(t).toBe(STEP_UP_TEXT);
    expect(t).toMatch(/Confirm your authenticator code again/);
    expect(t).not.toMatch(/Check what you entered/);
  });
  it("still uses the server's own sentence first, and the old fallbacks otherwise", () => {
    expect(failText(res(403, { error: "step_up_required", message: "Own words." }))).toBe("Own words.");
    expect(failText(res(400, {}))).toBe("That did not work. Check what you entered.");
    expect(failText(res(429, {}))).toMatch(/Too many/);
    expect(failText(res(500, {}))).toMatch(/our side/);
    expect(failText(res(401, {}))).toMatch(/Sign in again/);
  });
});
