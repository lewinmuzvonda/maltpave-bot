import { NextResponse, type NextRequest } from "next/server";
import { botFetch } from "@/lib/bot";
import { sendLoginCode } from "@/lib/email";
import { allow, clientIp } from "@/lib/ratelimit";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export async function POST(request: NextRequest) {
  const { email: raw } = await request.json().catch(() => ({}));
  const email = String(raw ?? "").trim().toLowerCase();
  if (!EMAIL.test(email)) return NextResponse.json({ error: "Enter a valid email address." }, { status: 400 });
  if (!allow(`start:${clientIp(request.headers)}`, 10, 10 * 60_000)) {
    return NextResponse.json({ error: "Too many attempts. Try again in a few minutes." }, { status: 429 });
  }
  const res = await botFetch("auth/start", { method: "POST", body: { email } });
  if (!res.ok) return NextResponse.json({ error: "Sign-in is unavailable right now." }, { status: 502 });
  const data = await res.json();
  if (data.allowed && data.code) {
    try {
      await sendLoginCode(email, data.code, data.expires_minutes ?? 10);
    } catch (e) {
      console.error(e);
      return NextResponse.json({ error: "We couldn't send the email. Try again shortly." }, { status: 502 });
    }
  }
  return NextResponse.json({ ok: true });
}
