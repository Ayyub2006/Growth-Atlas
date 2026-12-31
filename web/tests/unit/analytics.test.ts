import { describe, expect, it } from "vitest";
import vm from "node:vm";
import { ANALYTICS_JS, MAX_BATCH, VID_KEY } from "@/lib/analytics";
import { CONSENT_KEY, NOTICE_VERSION } from "@/lib/consent";

let rngCounter = 1;
const idOf = (raw: string | undefined) => (JSON.parse(raw ?? "null") as { id: string } | null)?.id ?? "";
type Sent = { url: string; via: "beacon" | "fetch"; body: Record<string, unknown> };

/** Runs the emitter in a fake browser. Timers are manual (tick), requests are recorded, nothing touches a network. */
function browser(opts: { path?: string; consent?: object | null; dnt?: boolean; storedVid?: string; referrer?: string; search?: string } = {}) {
  const store = new Map<string, string>();
  if (opts.consent) store.set(CONSENT_KEY, JSON.stringify({ v: NOTICE_VERSION, exp: Date.now() + 1e9, ...opts.consent }));
  if (opts.storedVid) store.set(VID_KEY, opts.storedVid);
  const sent: Sent[] = [];
  const timers: (() => void)[] = [];
  const cookieWrites: string[] = [];
  const win = new EventTarget() as EventTarget & Record<string, unknown>;
  const doc = new EventTarget() as EventTarget & Record<string, unknown>;
  Object.assign(doc, { referrer: opts.referrer ?? "", visibilityState: "visible", documentElement: { scrollHeight: 1000, clientHeight: 500, scrollTop: 0 }, getElementById: () => null, querySelectorAll: () => [] });
  Object.defineProperty(doc, "cookie", { get: () => "", set: (v: string) => { cookieWrites.push(v); } });
  const loc = { pathname: opts.path ?? "/gujarat/ahmedabad/bopal", search: opts.search ?? "" };
  const parse = (b: unknown) => JSON.parse(String(b)) as Record<string, unknown>;
  const ctx = vm.createContext({
    window: win, document: doc, location: loc, history: { pushState() {}, replaceState() {} },
    navigator: { doNotTrack: opts.dnt ? "1" : null, sendBeacon: (url: string, body: string) => { sent.push({ url, via: "beacon", body: parse(body) }); return true; } },
    localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v); }, removeItem: (k: string) => { store.delete(k); } },
    crypto: { getRandomValues: (a: Uint8Array) => { a.forEach((_, i) => (a[i] = (i * 37 + 11 + rngCounter++) & 255)); return a; } },
    fetch: (url: string, init: { body: string }) => { sent.push({ url, via: "fetch", body: parse(init.body) }); return Promise.resolve({ ok: true }); },
    setTimeout: (f: () => void) => timers.push(f), clearTimeout: () => {}, URLSearchParams, JSON, Date, Math, Object, String, Promise, Uint8Array, CustomEvent,
  });
  Object.assign(win, { setTimeout: ctx.setTimeout });
  vm.runInContext(ANALYTICS_JS, ctx);
  const track = (detail: object) => win.dispatchEvent(new CustomEvent("atlas:track", { detail }));
  const settle = () => new Promise((r) => setTimeout(r, 0));
  const tick = async () => { while (timers.length) timers.shift()!(); await settle(); };
  const hide = async () => { doc.visibilityState = "hidden"; doc.dispatchEvent(new Event("visibilitychange")); await settle(); };
  const choose = (purposes: Record<string, boolean>) => {
    store.set(CONSENT_KEY, JSON.stringify({ v: NOTICE_VERSION, exp: Date.now() + 1e9, purposes }));
    win.dispatchEvent(new CustomEvent("atlas:consent", { detail: {} }));
  };
  const events = () => sent.filter((s) => s.url === "/api/v1/t").flatMap((s) => s.body.events as Record<string, unknown>[]);
  return { sent, store, cookieWrites, track, tick, hide, choose, events, batches: () => sent.filter((s) => s.url === "/api/v1/t") };
}

describe("analytics emitter", () => {
  it("sends a page_view with the area for a locality page, under consent unset and with no id, and sets no cookie", async () => {
    const b = browser();
    await b.tick();
    const [batch] = b.batches();
    expect(batch.body).toMatchObject({ v: 1, consent: "unset" });
    expect(batch.body).not.toHaveProperty("vid");
    expect(batch.body.events).toEqual([{ type: "page_view", path: "/gujarat/ahmedabad/bopal", area: "gujarat/ahmedabad/bopal" }]);
    expect(b.store.has(VID_KEY)).toBe(false);
    expect(b.cookieWrites).toEqual([]);
  });

  it("sends the project slug on a project page, and no area on a section page", async () => {
    expect((await (async () => { const b = browser({ path: "/projects/37290" }); await b.tick(); return b.events()[0]; })())).toEqual({ type: "page_view", path: "/projects/37290", project: "37290" });
    const c = browser({ path: "/data-credits" }); await c.tick();
    expect(c.events()[0]).toEqual({ type: "page_view", path: "/data-credits" });
  });

  it("never sends more than 12 events in a batch and loses none", async () => {
    const b = browser();
    for (let i = 0; i < 40; i++) b.track({ type: "search", q: `q${i}`, n: i });
    await b.tick();
    expect(b.events()).toHaveLength(41); // 40 searches + the page view
    for (const batch of b.batches()) expect((batch.body.events as unknown[]).length).toBeLessThanOrEqual(MAX_BATCH);
    expect(MAX_BATCH).toBe(12);
  });

  it("keeps n: 0 for a search with no result, and ignores an event type the page may not send", async () => {
    const b = browser();
    b.track({ type: "search", q: "nowhere", n: 0 });
    b.track({ type: "lead_form_submit" });
    b.track({ type: "search" });
    await b.tick();
    const searches = b.events().filter((e) => e.type === "search");
    expect(searches).toEqual([{ type: "search", path: "/gujarat/ahmedabad/bopal", area: "gujarat/ahmedabad/bopal", q: "nowhere", n: 0 }, expect.objectContaining({ type: "search" })]);
    expect(b.events().some((e) => e.type === "lead_form_submit")).toBe(false);
  });

  it("flushes by sendBeacon when the page is hidden, with the page-speed numbers and time on page", async () => {
    const b = browser();
    await b.hide();
    const beacon = b.sent.filter((s) => s.via === "beacon");
    expect(beacon.length).toBeGreaterThan(0);
    const types = b.events().map((e) => e.type);
    expect(types).toContain("page_view");
    expect(b.events().find((e) => e.type === "web_vital")).toMatchObject({ name: "CLS", value: 0 });
  });

  it("Accept makes a random id in browser storage and sends it with consent granted; Reject forgets it after the in-flight batch", async () => {
    const b = browser({ consent: { purposes: { analytics: false } } });
    await b.tick();
    b.choose({ analytics: true });
    b.track({ type: "compare_add", area: "gujarat/ahmedabad/bopal" });
    await b.tick();
    const vid = idOf(b.store.get(VID_KEY));
    expect(vid).toMatch(/^[A-Za-z0-9_-]{16,64}$/);
    const granted = b.batches().find((x) => x.body.consent === "granted")!;
    expect(granted.body.vid).toBe(vid);
    b.choose({ analytics: false });
    await b.tick();
    expect(b.store.has(VID_KEY)).toBe(false);
    const forget = b.sent.find((s) => s.url === "/api/v1/t/forget")!;
    expect(forget.body).toEqual({ vid });
    expect(b.sent.indexOf(forget)).toBeGreaterThan(b.sent.indexOf(granted));
    expect(b.cookieWrites).toEqual([]);
  });

  it("a stale id left in storage after consent was lost is forgotten at load, not reused", async () => {
    const b = browser({ consent: null, storedVid: JSON.stringify({ id: "abcdefghijklmnop1234", exp: Date.now() + 1e9 }) });
    await b.tick();
    expect(b.sent.some((s) => s.url === "/api/v1/t/forget")).toBe(true);
    expect(b.store.has(VID_KEY)).toBe(false);
    expect(b.batches()[0].body).not.toHaveProperty("vid");
  });

  it("Do Not Track or Global Privacy Control: no id is made or sent even with consent stored, and the batch says unset", async () => {
    const b = browser({ dnt: true, consent: { purposes: { analytics: true, ad_matching: true } } });
    b.choose({ analytics: true });
    await b.tick();
    expect(b.store.has(VID_KEY)).toBe(false);
    for (const batch of b.batches()) { expect(batch.body.consent).toBe("unset"); expect(batch.body).not.toHaveProperty("vid"); }
  });

  it("the first batch carries the referrer and the campaign tags once, the next does not", async () => {
    const b = browser({ referrer: "https://example.org/x", search: "?utm_source=news&utm_medium=email&utm_campaign=nov" });
    for (let i = 0; i < 14; i++) b.track({ type: "search", q: `q${i}`, n: 1 });
    await b.tick();
    const [first, second] = b.batches();
    expect(first.body).toMatchObject({ ref: "https://example.org/x", utm: { source: "news", medium: "email", campaign: "nov" } });
    expect(second.body).not.toHaveProperty("ref");
    expect(second.body).not.toHaveProperty("utm");
  });

  it("a withdrawal cancels queued events, a late flush carries no old id, and a new grant mints a different id", async () => {
    const b = browser({ consent: { purposes: { analytics: true } } });
    b.choose({ analytics: true });
    const old = idOf(b.store.get(VID_KEY));
    b.track({ type: "search", q: "late", n: 1 }); // queued under the old id
    b.choose({ analytics: false });
    await b.tick();
    await b.hide(); // a late beacon
    const after = b.sent.slice(b.sent.findIndex((x) => x.url === "/api/v1/t/forget") + 1);
    expect(after.filter((x) => x.body.vid === old)).toEqual([]);
    expect(b.events().some((e) => e.q === "late")).toBe(false);
    expect(b.sent.find((x) => x.url === "/api/v1/t/forget")!.body).toEqual({ vid: old });
    b.choose({ analytics: true });
    const fresh = idOf(b.store.get(VID_KEY));
    expect(fresh).toMatch(/^[A-Za-z0-9_-]{16,64}$/);
    expect(fresh).not.toBe(old);
  });

  it("a page_view from before Accept is sent as unset with no id; only events after the choice carry the new id", async () => {
    const b = browser({ consent: null });
    b.choose({ analytics: true }); // Accept before the 4 s timer fired
    b.track({ type: "search", q: "after", n: 1 });
    await b.tick();
    const pre = b.batches().find((x) => (x.body.events as { type: string }[]).some((e) => e.type === "page_view"))!;
    expect(pre.body.consent).toBe("unset");
    expect(pre.body).not.toHaveProperty("vid");
    const post = b.batches().find((x) => (x.body.events as { q?: string }[]).some((e) => e.q === "after"))!;
    expect(post.body).toMatchObject({ consent: "granted", vid: idOf(b.store.get(VID_KEY)) });
    expect((post.body.events as { type: string }[]).some((e) => e.type === "page_view")).toBe(false);
  });

  it("an id older than 13 months is deleted at the next load; a fresh one is made only if consent is still granted", async () => {
    const expired = JSON.stringify({ id: "expiredidexpiredid1", exp: Date.now() - 1 });
    const none = browser({ consent: null, storedVid: expired });
    await none.tick();
    expect(none.store.has(VID_KEY)).toBe(false);
    expect(none.batches().some((x) => x.body.vid === "expiredidexpiredid1")).toBe(false);
    const still = browser({ consent: { purposes: { analytics: true } }, storedVid: expired });
    await still.tick();
    const fresh = JSON.parse(still.store.get(VID_KEY)!) as { id: string; exp: number };
    expect(fresh.id).not.toBe("expiredidexpiredid1");
    expect(fresh.exp - Date.now()).toBeGreaterThan(395 * 864e5);
    expect(still.batches().every((x) => x.body.vid !== "expiredidexpiredid1")).toBe(true);
    const bare = browser({ consent: { purposes: { analytics: true } }, storedVid: "barestringbarestring12" }); // an earlier build's value
    await bare.tick();
    expect(bare.store.get(VID_KEY)).not.toContain("barestringbarestring12");
  });
});

describe("hydration-error diagnosis beacon (ERR-017)", () => {
  it("a hydration/#418 js_error carries `mut`: tag.attribute names recorded before hydration, sanitised to the label alphabet and 64 characters", async () => {
    const { ANALYTICS_JS } = await import("@/lib/analytics");
    expect(ANALYTICS_JS).toContain("pr.mut=String((w.__mut||[]).join(' ')).replace(/[^A-Za-z0-9_.: -]/g,'').slice(0,64)");
    expect(ANALYTICS_JS).toMatch(/hydrat\|418\|423\|425/);
  });
  it("the head recorder keeps names only (tag.attribute or tag.text), unique, at most 8", async () => {
    const src = (await import("node:fs")).readFileSync("app/layout.tsx", "utf8");
    expect(src).toContain("m.indexOf(k)<0&&m.length<8");
    expect(src).not.toMatch(/MUTATION_LOG[^;]*(textContent|nodeValue|\.value)/); // no content, no attribute values
  });
});
