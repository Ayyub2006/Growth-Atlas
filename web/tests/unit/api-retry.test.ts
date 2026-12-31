import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet } from "@/lib/api";

const ok = () => new Response(JSON.stringify({ a: 1 }), { status: 200 });
afterEach(() => vi.unstubAllGlobals());

describe("apiGet survives a sub-second API restart, and still fails honestly when the API is down", () => {
  it("retries a refused connection and a 502, then returns the data", async () => {
    const f = vi.fn().mockRejectedValueOnce(new TypeError("fetch failed")).mockResolvedValueOnce(new Response("", { status: 502 })).mockResolvedValueOnce(ok());
    vi.stubGlobal("fetch", f);
    expect(await apiGet("/x")).toEqual({ a: 1 });
    expect(f).toHaveBeenCalledTimes(3);
  });
  it("gives up after 3 attempts with ApiUnavailable (a 500 page, never stale data)", async () => {
    const f = vi.fn().mockRejectedValue(new TypeError("fetch failed"));
    vi.stubGlobal("fetch", f);
    await expect(apiGet("/x")).rejects.toThrow("api unreachable");
    expect(f).toHaveBeenCalledTimes(3);
  });
  it("never retries a 404 or a 500 from the API itself", async () => {
    const f = vi.fn().mockResolvedValueOnce(new Response("", { status: 404 }));
    vi.stubGlobal("fetch", f);
    expect(await apiGet("/x")).toBeNull();
    const g = vi.fn().mockResolvedValueOnce(new Response("", { status: 500 }));
    vi.stubGlobal("fetch", g);
    await expect(apiGet("/x")).rejects.toThrow("api 500");
    expect(g).toHaveBeenCalledTimes(1);
  });
});

it("every attempt carries its own abort signal (timeout, and no shared memoized promise across retries)", async () => {
  const f = vi.fn().mockRejectedValueOnce(new TypeError("fetch failed")).mockResolvedValueOnce(ok());
  vi.stubGlobal("fetch", f);
  await apiGet("/x");
  const [a, b] = f.mock.calls.map((c) => (c[1] as RequestInit).signal);
  expect(a).toBeInstanceOf(AbortSignal);
  expect(b).toBeInstanceOf(AbortSignal);
  expect(a).not.toBe(b);
});
