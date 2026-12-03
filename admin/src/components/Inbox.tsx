"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { clockTime, dayKey, dayLabel, formatPhone, initials, senderLabel, serviceImage, shortTime } from "@/lib/format";
import { BackIcon, BotIcon, SearchIcon, SendIcon } from "./icons";
import { useMe } from "./Shell";

type Conv = {
  phone: string; name: string | null; mode: "bot" | "agent"; step: string | null;
  last_body: string | null; last_kind: string | null; last_direction: "in" | "out" | null; last_at: string | null;
  unread: number; window_open: boolean; service: string | null;
};

type Msg = {
  id: number; phone: string; direction: "in" | "out"; kind: string; body: string | null;
  meta: { buttons?: string[]; rows?: string[]; button?: string; url?: string; lat?: number; lon?: number } | null;
  profile: string | null; sent_by: string | null; status: string | null; at: string;
};

type Thread = {
  phone: string; name: string | null; mode: "bot" | "agent"; step: string | null; data: Record<string, unknown>;
  window_open: boolean; last_inbound_at: string | null; messages: Msg[]; leads: { ref: string; event: string }[];
};

const FILTERS = [
  { id: "all", label: "All" },
  { id: "unread", label: "Unread" },
  { id: "team", label: "With team" },
  { id: "waiting", label: "Needs reply" },
] as const;
type Filter = (typeof FILTERS)[number]["id"];

function preview(c: Conv) {
  const body = c.last_body?.split("\n")[0] || (c.last_kind ? `[${c.last_kind}]` : "");
  if (c.last_direction === "out") return `↩ ${body}`;
  return body;
}

export function Inbox() {
  const params = useSearchParams();
  const router = useRouter();
  const selected = params.get("c");
  const [filter, setFilter] = useState<Filter>((params.get("f") as Filter) || "all");
  const [q, setQ] = useState("");
  const [convs, setConvs] = useState<Conv[] | null>(null);
  const [error, setError] = useState("");

  const loadConvs = useCallback(() => {
    api<{ conversations: Conv[] }>("conversations")
      .then((d) => { setConvs(d.conversations); setError(""); })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    loadConvs();
    const t = setInterval(loadConvs, 6000);
    return () => clearInterval(t);
  }, [loadConvs]);

  const visible = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (convs ?? []).filter((c) => {
      if (needle && !`${c.name ?? ""} ${c.phone} ${formatPhone(c.phone)}`.toLowerCase().includes(needle)) return false;
      if (filter === "unread") return c.unread > 0;
      if (filter === "team") return c.mode === "agent";
      if (filter === "waiting") return c.mode === "agent" && c.last_direction === "in";
      return true;
    });
  }, [convs, filter, q]);

  const counts = useMemo(() => {
    const all = convs ?? [];
    return {
      all: all.length,
      unread: all.filter((c) => c.unread > 0).length,
      team: all.filter((c) => c.mode === "agent").length,
      waiting: all.filter((c) => c.mode === "agent" && c.last_direction === "in").length,
    } as Record<Filter, number>;
  }, [convs]);

  return (
    <div className={`inbox${selected ? " has-thread" : ""}`}>
      <section className="inbox-list" aria-label="Conversations">
        <div className="inbox-list-head">
          <h1>Inbox</h1>
          <div className="search">
            <SearchIcon />
            <input className="input" type="search" placeholder="Search name or number" value={q}
              onChange={(e) => setQ(e.target.value)} aria-label="Search conversations" />
          </div>
          <div className="chips" role="group" aria-label="Filter">
            {FILTERS.map((f) => (
              <button key={f.id} className="chip" aria-pressed={filter === f.id} onClick={() => setFilter(f.id)}>
                {f.label}{counts[f.id] > 0 && f.id !== "all" && <span className="count">{counts[f.id]}</span>}
              </button>
            ))}
          </div>
        </div>
        <div className="conv-scroll">
          {error && <div className="alert alert-error" style={{ margin: 12 }}>{error}</div>}
          {convs && visible.length === 0 && (
            <div className="empty">
              <h3>{convs.length ? "Nothing here" : "No conversations yet"}</h3>
              {convs.length ? "Try another filter." : "Messages to +263 79 088 6944 will show up here."}
            </div>
          )}
          {visible.map((c) => (
            <Link key={c.phone} href={`/inbox?c=${c.phone}`} className="conv" aria-current={selected === c.phone}
              onClick={() => setConvs((all) => all?.map((x) => (x.phone === c.phone ? { ...x, unread: 0 } : x)) ?? null)}>
              <div className="avatar" aria-hidden>
                {initials(c.name, c.phone)}
                {c.mode === "agent" && <span className="mode" title="Team is handling this chat" />}
              </div>
              <div className="conv-main">
                <div className="conv-top">
                  <span className="conv-name">{c.name || formatPhone(c.phone)}</span>
                  {c.service && <span className="conv-svc">· {c.service}</span>}
                </div>
                <div className={`conv-preview${c.unread ? " unread" : ""}`}>{preview(c)}</div>
              </div>
              <div className="conv-side">
                <span>{shortTime(c.last_at)}</span>
                {c.unread > 0 ? <span className="unread-dot">{c.unread}</span> : <span style={{ height: 20 }} />}
              </div>
            </Link>
          ))}
        </div>
      </section>

      {selected ? (
        <ThreadView key={selected} phone={selected} onBack={() => router.push("/inbox")} onChanged={loadConvs} />
      ) : (
        <section className="thread">
          <div className="thread-empty">
            <div>
              <img src="/brand/logo.png" alt="" width={170} height={119} />
              <h3 style={{ margin: "0 0 4px", color: "var(--text)", fontFamily: "var(--font-display)" }}>Pick a conversation</h3>
              Read the chat, take over from the bot and reply as Maltpave.
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

function ThreadView({ phone, onBack, onChanged }: { phone: string; onBack: () => void; onChanged: () => void }) {
  const me = useMe();
  const [t, setT] = useState<Thread | null>(null);
  const [error, setError] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const lastId = useRef(0);

  const load = useCallback(() => {
    api<Thread>(`conversations/${phone}`)
      .then((d) => { setT(d); setError(""); })
      .catch((e) => setError(e.message));
  }, [phone]);

  useEffect(() => {
    load();
    const i = setInterval(load, 4000);
    return () => clearInterval(i);
  }, [load]);

  useLayoutEffect(() => {
    const el = scroller.current;
    const newest = t?.messages.at(-1)?.id ?? 0;
    if (el && newest !== lastId.current && stick.current) el.scrollTop = el.scrollHeight;
    lastId.current = newest;
  }, [t]);

  async function send(e?: React.FormEvent) {
    e?.preventDefault();
    const body = text.trim();
    if (!body || busy) return;
    setBusy(true);
    try {
      await api(`conversations/${phone}/send`, { method: "POST", body: { text: body } });
      setText("");
      stick.current = true;
      load();
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function setMode(action: "takeover" | "release") {
    if (action === "release" && !confirm("Hand this chat back to the bot? The customer gets the main menu button.")) return;
    setBusy(true);
    try {
      await api(`conversations/${phone}/${action}`, { method: "POST", body: {} });
      load();
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const d = (t?.data ?? {}) as Record<string, string | string[] | undefined>;
  const facts: [string, string][] = [
    ["Ref", d.ref as string], ["Service", d.service as string], ["Property", d.property_type as string],
    ["Size", d.size as string], ["Site", d.location as string], ["Timing", d.timing as string],
    ["Visit", d.visit_day ? `${d.visit_day}${d.visit_slot ? `, ${d.visit_slot}` : ""}` : ""],
  ].filter((f): f is [string, string] => Boolean(f[1]));

  let prevDay = "";

  return (
    <section className="thread" aria-label="Conversation">
      <header className="thread-head">
        <button className="btn btn-sm btn-ghost back" onClick={onBack} aria-label="Back to conversations"><BackIcon /></button>
        <div className="avatar" aria-hidden>
          {initials(t?.name, phone)}
          {t?.mode === "agent" && <span className="mode" />}
        </div>
        <div className="who">
          <b>{t?.name || formatPhone(phone)}</b>
          <span className="line">
            <a href={`https://wa.me/${phone}`} target="_blank" rel="noreferrer" >{formatPhone(phone)}</a>
            {t && (
              <span className={`status pill ${t.mode === "agent" ? "pill-gold" : "pill-info"}`}>
                {t.mode === "agent" ? "Team is handling" : "Bot is handling"}
              </span>
            )}
          </span>
        </div>
        <div className="actions">
          {t && (t.mode === "agent"
            ? <button className="btn btn-sm" disabled={busy} onClick={() => setMode("release")}><BotIcon />Hand back</button>
            : <button className="btn btn-sm btn-navy" disabled={busy} onClick={() => setMode("takeover")}>Take over</button>)}
        </div>
      </header>

      {facts.length > 0 && (
        <div className="jobcard">
          {serviceImage(d.service as string) && <img className="thumb" src={serviceImage(d.service as string)!} alt="" />}
          <div className="facts">
            {facts.map(([k, v]) => (
              <div className="fact" key={k}><span>{k}</span><b className={k === "Ref" ? "ref" : undefined}>{v.replace(/\s*https:\/\/maps\.google\.com\/\?q=\S+$/, "") || "Map pin"}</b></div>
            ))}
          </div>
        </div>
      )}

      <div className="msgs" ref={scroller}
        onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }}>
        {error && <div className="alert alert-error">{error}</div>}
        {t && t.messages.length === 0 && (
          <div className="empty">No messages recorded for this chat yet. History starts from when the inbox was switched on.</div>
        )}
        {t?.messages.map((m) => {
          const day = dayKey(m.at);
          const sep = day !== prevDay ? <div className="day-sep">{dayLabel(m.at)}</div> : null;
          prevDay = day;
          const who = m.direction === "out" ? (m.sent_by?.split(":")[0] ?? "bot") : "";
          return (
            <div key={m.id} style={{ display: "contents" }}>
              {sep}
              <div className={`msg ${m.direction} ${who}`}>
                <div className="bubble">
                  <MessageBody m={m} />
                </div>
                <div className="msg-meta">
                  {m.direction === "out" && <><span className="by">{senderLabel(m.sent_by, me)}</span><span aria-hidden>·</span></>}
                  <span>{clockTime(m.at)}</span>
                  {m.status && m.status !== "sent" && (
                    <><span aria-hidden>·</span><span className={m.status === "dry_run" ? "" : "fail"}>
                      {m.status === "dry_run" ? "test mode, not sent" : `not delivered (${m.status})`}
                    </span></>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className="composer">
        {t && !t.window_open ? (
          <div className="alert alert-warn">
            WhatsApp only allows free replies within 24 hours of the customer&apos;s last message. To reach them now,
            send an approved template from Infobip.
          </div>
        ) : (
          <>
            <form onSubmit={send}>
              <label htmlFor="reply" className="sr-only">Reply</label>
              <textarea id="reply" className="input" rows={1} placeholder="Reply as Maltpave…" value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
              <button className="btn btn-primary" type="submit" disabled={busy || !text.trim()} aria-label="Send">
                <SendIcon />
              </button>
            </form>
            <div className="hint">
              <BotIcon />
              {t?.mode === "agent"
                ? "The bot is paused for this chat. Hand it back when you're done."
                : "Sending a reply takes over from the bot for this chat."}
            </div>
          </>
        )}
      </div>
    </section>
  );
}

function MessageBody({ m }: { m: Msg }) {
  const meta = m.meta ?? {};
  if (m.kind === "image") {
    const src = meta.url && m.direction === "in" ? `/api/bot/media?url=${encodeURIComponent(meta.url)}` : meta.url;
    return (
      <>
        {src && (
          <a href={src} target="_blank" rel="noreferrer">
            <img className="photo" src={src} alt="Photo from the chat" loading="lazy" />
          </a>
        )}
        {m.body || (!src && "[photo]")}
      </>
    );
  }
  if (m.kind === "location") {
    const link = meta.lat !== undefined ? `https://maps.google.com/?q=${meta.lat},${meta.lon}` : null;
    return <>📍 {link ? <a href={link} target="_blank" rel="noreferrer">{m.body || "Location"}</a> : m.body}</>;
  }
  const options = meta.buttons ?? meta.rows;
  return (
    <>
      {m.body || (m.kind !== "text" ? `[${m.kind}]` : "")}
      {options && options.length > 0 && (
        <div className="opts">
          {meta.button && <span className="opt opt-menu">☰ {meta.button}</span>}
          {options.map((o) => <span key={o} className="opt">{o}</span>)}
        </div>
      )}
    </>
  );
}
