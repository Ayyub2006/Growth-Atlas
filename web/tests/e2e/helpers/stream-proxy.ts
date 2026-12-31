import http from "http";
import type { AddressInfo } from "net";

// A tiny same-machine proxy in front of the preview that delivers HTML documents in small delayed chunks, the way a slow or lossy
// connection does, so layout that depends on "the rest of the document has not arrived yet" can be tested on every run.
// Everything that is not an HTML document passes through untouched. abortAfter destroys the connection after that many bytes of HTML
// (an errored response stream: the browser sees a truncated chunked body, not a clean end).
export type StreamOpts = {
  chunk?: number; delayMs?: number; abortAfter?: number;
  /** Cut the document before every match of this pattern (each cut is followed by delayMs), instead of every `chunk` bytes. This shows the
   *  browser every "the page has arrived up to HERE" state at element granularity, which random chunking only hits by luck. */
  cutBefore?: RegExp;
};

export async function startStreamProxy(upstream: string, opts: StreamOpts = {}) {
  const up = new URL(upstream);
  const { chunk = 2048, delayMs = 40, abortAfter, cutBefore } = opts;
  const server = http.createServer((req, res) => {
    const headers = { ...req.headers, host: up.host, "accept-encoding": "identity" };
    const out = http.request({ host: up.hostname, port: up.port, path: req.url, method: req.method, headers }, (r) => {
      const isHtml = String(r.headers["content-type"] ?? "").startsWith("text/html");
      if (!isHtml) { res.writeHead(r.statusCode ?? 502, r.headers); r.pipe(res); return; }
      const h = { ...r.headers }; delete h["content-length"];
      res.writeHead(r.statusCode ?? 502, h);
      const parts: Buffer[] = [];
      r.on("data", (d: Buffer) => parts.push(d));
      r.on("end", async () => {
        const body = Buffer.concat(parts);
        const text = body.toString("latin1"); // byte-for-byte: offsets in text are offsets in body
        const cuts = [0];
        if (cutBefore) { for (const m of text.matchAll(new RegExp(cutBefore.source, "g"))) cuts.push(m.index!); }
        else for (let i = chunk; i < body.length; i += chunk) cuts.push(i);
        cuts.push(body.length);
        for (let k = 0; k + 1 < cuts.length; k++) {
          if (abortAfter !== undefined && cuts[k] >= abortAfter) { res.destroy(); return; }
          if (res.destroyed) return;
          if (cuts[k + 1] > cuts[k]) res.write(body.subarray(cuts[k], cuts[k + 1]));
          await new Promise((ok) => setTimeout(ok, delayMs));
        }
        res.end();
      });
    });
    out.on("error", () => { res.statusCode = 502; res.end(); });
    req.pipe(out);
  });
  await new Promise<void>((ok) => server.listen(0, "127.0.0.1", ok));
  const origin = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  return { origin, close: () => new Promise<void>((ok) => { server.closeAllConnections(); server.close(() => ok()); }) };
}
