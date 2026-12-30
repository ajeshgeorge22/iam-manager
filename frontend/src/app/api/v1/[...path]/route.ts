import type { NextRequest } from "next/server";
import { PUBLIC_URL } from "@/lib/oidc";
import { sameOrigin } from "@/lib/safe";
import { getSession } from "@/lib/session";

export const dynamic = "force-dynamic";
const API = process.env.API_URL ?? "http://api:8000";

const problem = (status: number, title: string) => Response.json({ title, status }, { status, headers: { "Content-Type": "application/problem+json" } });

/** The browser holds only a session cookie. This server adds the access token. */
async function forward(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  if (request.method !== "GET" && !sameOrigin(request.headers.get("origin"), PUBLIC_URL)) return problem(403, "This call did not come from the application");
  const session = await getSession();
  if (!session) return problem(401, "Sign in to continue");
  const path = (await context.params).path;
  if (path.some((p) => p === "." || p === "..")) return problem(400, "Invalid path");
  const headers: Record<string, string> = { Authorization: `Bearer ${session.accessToken}` };
  const type = request.headers.get("content-type");
  if (type) headers["Content-Type"] = type;
  try {
    const reply = await fetch(`${API}/api/v1/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`, {
      method: request.method, headers, body: request.method === "GET" ? undefined : await request.arrayBuffer(), signal: request.signal, cache: "no-store",
    });
    const passed = new Headers({ "Cache-Control": "no-store" });
    for (const name of ["content-type", "content-disposition"]) {
      const value = reply.headers.get(name);
      if (value) passed.set(name, value);
    }
    if (passed.get("content-type")?.startsWith("text/event-stream")) passed.set("X-Accel-Buffering", "no");
    return new Response(reply.body, { status: reply.status, headers: passed });
  } catch {
    return problem(503, "The API cannot be reached");
  }
}

export { forward as GET, forward as POST };
