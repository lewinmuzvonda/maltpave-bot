import { NextResponse, type NextRequest } from "next/server";
import { botFetch } from "@/lib/bot";
import { allow, clientIp } from "@/lib/ratelimit";
import { SESSION_COOKIE, createSession, sessionCookieOptions } from "@/lib/session";

export async function POST(request: NextRequest) {
  const { email: rawEmail, code } = await request.json().catch(() => ({}));
  const email = String(rawEmail ?? "").trim().toLowerCase();
  if (!allow(`verify:${clientIp(request.headers)}`, 20, 10 * 60_000)) {
    return NextResponse.json({ error: "Too many attempts. Try again in a few minutes." }, { status: 429 });
  }
  const res = await botFetch("auth/verify", { method: "POST", body: { email, code: String(code ?? "") } });
  if (!res.ok) return NextResponse.json({ error: "Sign-in is unavailable right now." }, { status: 502 });
  const data = await res.json();
  if (!data.ok) {
    const error = data.reason === "wrong_code"
      ? "That code isn't right. Check the email and try again."
      : "That code has expired. Request a new one.";
    return NextResponse.json({ error, reason: data.reason }, { status: 400 });
  }
  const response = NextResponse.json({ ok: true });
  response.cookies.set(SESSION_COOKIE, await createSession(data.email), sessionCookieOptions);
  return response;
}
