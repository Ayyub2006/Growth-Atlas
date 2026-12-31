export const dynamic = "force-dynamic";
export function GET() {
  return new Response(`ok revision=${process.env.REVISION ?? "unknown"}`, { headers: { "content-type": "text/plain", "cache-control": "no-store" } });
}
