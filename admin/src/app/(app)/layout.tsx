import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Shell } from "@/components/Shell";
import { SESSION_COOKIE, readSession } from "@/lib/session";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const email = await readSession((await cookies()).get(SESSION_COOKIE)?.value);
  if (!email) redirect("/login");
  return <Shell email={email}>{children}</Shell>;
}
