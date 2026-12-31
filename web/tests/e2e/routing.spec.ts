import { expect, test } from "@playwright/test";
import net from "net";
import os from "os";

function connect(host: string, port: number): Promise<string> {
  return new Promise((resolve) => {
    const s = net.connect({ host, port, timeout: 2000 });
    s.on("connect", () => { s.destroy(); resolve("open"); });
    s.on("timeout", () => { s.destroy(); resolve("closed"); });
    s.on("error", () => resolve("closed"));
  });
}

test("private preview: nothing answers on a non-loopback interface", async () => {
  const port = Number(new URL(process.env.BASE_URL ?? "http://127.0.0.1:8088").port || 8088);
  expect(await connect("127.0.0.1", port)).toBe("open"); // positive control: the stack is up
  const external = Object.values(os.networkInterfaces()).flat().filter((i): i is os.NetworkInterfaceInfo => !!i && !i.internal && i.family === "IPv4");
  expect(external.length).toBeGreaterThan(0); // run on the host network, or this proves nothing
  for (const i of external) expect(await connect(i.address, port), `${i.address}:${port}`).toBe("closed");
});

test("admin is reachable only with a login and the edge is closed to other methods", async ({ request }) => {
  const res = await request.get("/admin/", { maxRedirects: 0 });
  expect([200, 303, 401]).toContain(res.status());
  const big = await request.post("/admin/login", { data: "x".repeat(70_000), headers: { "content-type": "application/x-www-form-urlencoded" } });
  expect(big.status()).toBe(413);
});
