"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { harareNow, initials } from "@/lib/format";
import { ChartIcon, InboxIcon, LeadsIcon, LogoutIcon, SettingsIcon } from "./icons";

const MeContext = createContext("");
export const useMe = () => useContext(MeContext);

const NAV = [
  { href: "/", label: "Overview", short: "Overview", Icon: ChartIcon },
  { href: "/inbox", label: "Inbox", short: "Inbox", Icon: InboxIcon },
  { href: "/leads", label: "Leads", short: "Leads", Icon: LeadsIcon },
  { href: "/settings", label: "Settings", short: "Settings", Icon: SettingsIcon },
];

type Conv = { unread: number };

export function Shell({ email, children }: { email: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);
  const [paused, setPaused] = useState<boolean | null>(null);
  const [clock, setClock] = useState<ReturnType<typeof harareNow> | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () => {
      api<{ conversations: Conv[] }>("conversations")
        .then((d) => alive && setUnread(d.conversations.filter((c) => c.unread > 0).length))
        .catch(() => {});
      api<{ bot_paused: boolean }>("settings").then((d) => alive && setPaused(d.bot_paused)).catch(() => {});
    };
    load();
    const t = setInterval(load, 15_000);
    return () => { alive = false; clearInterval(t); };
  }, [pathname]);

  useEffect(() => {
    setClock(harareNow());
    const t = setInterval(() => setClock(harareNow()), 30_000);
    return () => clearInterval(t);
  }, []);

  const current = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));

  async function signOut() {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  const botLabel = paused === null ? "…" : paused ? "Paused" : "Replying";

  return (
    <MeContext.Provider value={email}>
      <div className="shell">
        <aside className="sidebar">
          <Link href="/" className="side-logo" aria-label="Maltpave overview">
            <img src="/brand/logo.png" alt="Maltpave, we perfect every surface" width={170} height={119} />
          </Link>
          <div className="side-title">WhatsApp desk</div>
          <div className="lane-divider" aria-hidden />
          <nav className="nav" aria-label="Main">
            {NAV.map(({ href, label, Icon }) => (
              <Link key={href} href={href} aria-current={current(href) ? "page" : undefined}>
                <Icon />
                {label}
                {href === "/inbox" && unread > 0 && <span className="badge" aria-label={`${unread} unread chats`}>{unread}</span>}
              </Link>
            ))}
          </nav>

          <div className="side-status" aria-live="polite">
            <div className="row">
              <span className="label">Bot</span>
              <b><span className={`dot${paused ? " dot-off" : ""}`} aria-hidden />{botLabel}</b>
            </div>
            <div className="row">
              <span className="label">Office</span>
              <b>
                <span className={`dot${clock?.open ? "" : " dot-closed"}`} aria-hidden />
                {clock ? `${clock.open ? "Open" : "Closed"} · ${clock.time}` : "…"}
              </b>
            </div>
          </div>

          <div className="side-user">
            <div className="avatar" aria-hidden>{initials(email.split("@")[0].replace(/[._-]/g, " "), email)}</div>
            <div className="who" title={email}>{email}</div>
            <button onClick={signOut} aria-label="Sign out" title="Sign out"><LogoutIcon /></button>
          </div>
        </aside>

        <header className="mobile-top">
          <Link href="/"><img src="/brand/logo.png" alt="Maltpave" width={54} height={38} /></Link>
          <span className="status">
            <span className={`dot${paused ? " dot-off" : ""}`} aria-hidden />Bot {botLabel.toLowerCase()}
          </span>
          <button onClick={signOut} aria-label="Sign out"><LogoutIcon /></button>
        </header>

        <main className="main">{children}</main>

        <nav className="tabbar" aria-label="Main">
          {NAV.map(({ href, short, Icon }) => (
            <Link key={href} href={href} aria-current={current(href) ? "page" : undefined}>
              <Icon />
              {short}
              {href === "/inbox" && unread > 0 && <span className="badge">{unread}</span>}
            </Link>
          ))}
        </nav>
      </div>
    </MeContext.Provider>
  );
}
