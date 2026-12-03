import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE, readSession } from "@/lib/session";

const BOT_URL = process.env.BOT_URL ?? "http://127.0.0.1:8090";

async function forward(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const email = await readSession(request.cookies.get(SESSION_COOKIE)?.value);
  if (!email) return NextResponse.json({ error: "signed_out" }, { status: 401 });

  if (request.method !== "GET") {
    const origin = request.headers.get("origin");
    if (origin && new URL(origin).host !== request.headers.get("host")) {
      return NextResponse.json({ error: "bad origin" }, { status: 403 });
    }
  }

  const { path } = await params;
  if (path[0] === "auth") return NextResponse.json({ error: "not found" }, { status: 404 });
  const target = `${BOT_URL}/admin/api/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;

  const headers: Record<string, string> = {
    "x-admin-key": process.env.BOT_ADMIN_KEY ?? "",
    "x-admin-user": email,
  };
  let body: string | undefined;
  if (request.method !== "GET" && request.method !== "DELETE") {
    body = await request.text();
    headers["content-type"] = "application/json";
  }
  const res = await fetch(target, { method: request.method, headers, body, cache: "no-store" });
  if (res.status === 401 || res.status === 403) {
    const out = NextResponse.json({ error: "signed_out" }, { status: 401 });
    out.cookies.delete(SESSION_COOKIE);
    return out;
  }
  const outHeaders = new Headers({ "content-type": res.headers.get("content-type") ?? "application/json" });
  const cache = res.headers.get("cache-control");
  outHeaders.set("cache-control", cache ?? "no-store");
  if (path[0] === "leads.csv") {
    outHeaders.set("content-disposition", `attachment; filename="maltpave-leads-${new Date().toISOString().slice(0, 10)}.csv"`);
  }
  return new NextResponse(res.body, { status: res.status, headers: outHeaders });
}

export { forward as GET, forward as POST, forward as DELETE };
