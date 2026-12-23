export const dynamic = "force-dynamic";

/** Minimal liveness probe: no account or dependency details are exposed. */
export function GET() {
  return Response.json(
    { status: "ok" },
    { headers: { "Cache-Control": "no-store" } },
  );
}
