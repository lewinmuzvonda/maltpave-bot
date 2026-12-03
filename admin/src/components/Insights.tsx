"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { EVENT_LABELS, chartDay, firstName, formatPhone, harareNow, initials, serviceImage, shortTime } from "@/lib/format";
import { DailyChart, type DayPoint } from "./DailyChart";
import { ArrowIcon, HandIcon } from "./icons";
import { useMe } from "./Shell";

type Data = {
  days: number;
  totals: {
    conversations: number; new_contacts: number; messages_in: number; messages_out: number; leads: number;
    quotes: number; site_visits: number; agent_requests: number; open_handovers: number; awaiting_reply: number;
  };
  series: DayPoint[];
  by_service: { service: string; count: number }[];
  bot_paused: boolean;
};
type Lead = { id: number; ref: string | null; created_at: string; event: string; phone: string; name: string | null; service: string | null; location: string | null };
type Conv = { phone: string; name: string | null; mode: string; last_direction: string | null; last_body: string | null; last_at: string | null; service: string | null };

const RANGES = [7, 14, 30];
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const EVENT_PILL: Record<string, string> = { quote: "pill-gold", site_visit: "pill-info", agent_request: "" };

export function Insights() {
  const me = useMe();
  const [days, setDays] = useState(14);
  const [data, setData] = useState<Data | null>(null);
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [waiting, setWaiting] = useState<Conv[] | null>(null);
  const [error, setError] = useState("");
  const [showTable, setShowTable] = useState(false);
  const [hello, setHello] = useState("Welcome back");

  useEffect(() => {
    const name = firstName(me);
    setHello(`${harareNow().greeting}${name ? `, ${name}` : ""}`);
  }, [me]);

  useEffect(() => {
    let alive = true;
    const load = () => {
      api<Data>(`insights?days=${days}`)
        .then((d) => { if (alive) { setData(d); setError(""); } })
        .catch((e) => alive && setError(e.message));
      api<{ leads: Lead[] }>("leads").then((d) => alive && setLeads(d.leads.slice(0, 6))).catch(() => {});
      api<{ conversations: Conv[] }>("conversations")
        .then((d) => alive && setWaiting(d.conversations.filter((c) => c.mode === "agent" && c.last_direction === "in")))
        .catch(() => {});
    };
    load();
    const t = setInterval(load, 30_000);
    return () => { alive = false; clearInterval(t); };
  }, [days]);

  const t = data?.totals;
  const maxService = Math.max(1, ...(data?.by_service.map((s) => s.count) ?? [1]));

  return (
    <div className="page">
      <section className="hero" style={{ ["--hero-img" as string]: "url(/brand/banner-court.jpg)" }}>
        <div className="hero-inner">
          <div className="hero-top">
            <div>
              <span className="eyebrow">Maltpave WhatsApp desk</span>
              <h1>{hello}</h1>
              <p>
                {data
                  ? data.bot_paused
                    ? "The bot is paused. New messages go straight to the team."
                    : t && t.awaiting_reply > 0
                      ? `${plural(t.awaiting_reply, "customer is", "customers are")} waiting for a reply from the team.`
                      : "The bot is answering customers on +263 79 088 6944."
                  : "Loading the latest from WhatsApp…"}
              </p>
            </div>
            <div className="segmented" role="group" aria-label="Date range">
              {RANGES.map((r) => (
                <button key={r} aria-pressed={days === r} onClick={() => setDays(r)}>{r}d</button>
              ))}
            </div>
          </div>
          <div className="hero-stats">
            <div className="hero-stat">
              <div className="label">Conversations</div>
              <div className="value">{t?.conversations ?? "–"}</div>
              <div className="note">{t ? <><b>{t.new_contacts}</b> new {t.new_contacts === 1 ? "contact" : "contacts"}</> : " "}</div>
            </div>
            <Link href="/leads" className="hero-stat">
              <div className="label">Leads captured</div>
              <div className="value">{t?.leads ?? "–"}</div>
              <div className="note">{t ? <><b>{t.quotes}</b> {t.quotes === 1 ? "quote" : "quotes"} · <b>{t.site_visits}</b> {t.site_visits === 1 ? "site visit" : "site visits"}</> : " "}</div>
            </Link>
            <div className="hero-stat">
              <div className="label">Messages in</div>
              <div className="value">{t?.messages_in ?? "–"}</div>
              <div className="note">{t ? <><b>{t.messages_out}</b> {t.messages_out === 1 ? "reply" : "replies"} sent</> : " "}</div>
            </div>
            <Link href="/inbox?f=team" className="hero-stat">
              <div className="label">With the team</div>
              <div className="value">{t?.open_handovers ?? "–"}</div>
              <div className="note">{t ? (t.awaiting_reply ? <><b>{t.awaiting_reply}</b> need a reply</> : "Nobody waiting") : " "}</div>
            </Link>
          </div>
        </div>
      </section>

      {error && <div className="alert alert-error" style={{ marginBottom: 16 }}>{error}</div>}

      <div className="grid-main">
        <div className="col">
          <section className="card card-pad">
            <div className="card-head">
              <div>
                <h2>WhatsApp traffic</h2>
                <p className="sub">Messages from customers and replies sent, last {days} days</p>
              </div>
              <button className="btn btn-sm" onClick={() => setShowTable((s) => !s)} aria-pressed={showTable}>
                {showTable ? "Chart" : "Table"}
              </button>
            </div>
            {data && !showTable && (
              <>
                <div className="chart-legend">
                  <span><i className="swatch" style={{ background: "var(--series-1)" }} />Received</span>
                  <span><i className="swatch" style={{ background: "var(--series-2)" }} />Sent</span>
                </div>
                <DailyChart data={data.series} />
              </>
            )}
            {data && showTable && (
              <div className="table-wrap" style={{ maxHeight: 300 }}>
                <table className="data">
                  <thead><tr><th>Day</th><th className="num">Received</th><th className="num">Sent</th><th className="num">Leads</th></tr></thead>
                  <tbody>
                    {[...data.series].reverse().map((d) => (
                      <tr key={d.day}><td>{chartDay(d.day, true)}</td><td className="num">{d.in}</td><td className="num">{d.out}</td><td className="num">{d.leads}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!data && !error && <div style={{ height: 250 }} />}
          </section>

          <section className="card card-pad">
            <div className="card-head">
              <div>
                <h2>Needs a reply</h2>
                <p className="sub">Customers handed to the team whose last message hasn&apos;t been answered</p>
              </div>
              <Link href="/inbox?f=waiting" className="btn btn-sm">Inbox <ArrowIcon /></Link>
            </div>
            {waiting && waiting.length === 0 && (
              <div className="empty" style={{ padding: "18px 0 6px" }}>
                <div className="icon"><HandIcon /></div>
                Nobody is waiting on the team right now.
              </div>
            )}
            <div className="jobs">
              {waiting?.slice(0, 5).map((c) => (
                <Link key={c.phone} href={`/inbox?c=${c.phone}`} className="job">
                  <div className="avatar" aria-hidden>{initials(c.name, c.phone)}</div>
                  <div style={{ minWidth: 0 }}>
                    <div className="job-title">{c.name || formatPhone(c.phone)}</div>
                    <div className="job-sub">{c.last_body?.split("\n")[0] || "Sent a message"}</div>
                  </div>
                  <div className="job-side"><span>{shortTime(c.last_at)}</span>{c.service && <span>{c.service}</span>}</div>
                </Link>
              ))}
            </div>
          </section>
        </div>

        <div className="col">
          <section className="card card-pad">
            <div className="card-head">
              <div>
                <h2>Demand by service</h2>
                <p className="sub">Leads per service, last {days} days</p>
              </div>
            </div>
            {data && data.by_service.length === 0 && (
              <div className="empty" style={{ padding: "18px 0" }}>No leads in this period yet.</div>
            )}
            <div className="svc-list">
              {data?.by_service.map((s) => {
                const img = serviceImage(s.service);
                return (
                  <div className="svc-row" key={s.service}>
                    {img ? <img className="thumb" src={img} alt="" /> : <span className="thumb" />}
                    <div style={{ minWidth: 0 }}>
                      <div className="svc-name" title={s.service}>{s.service}</div>
                      <div className="svc-track"><div className="svc-fill" style={{ width: `${(s.count / maxService) * 100}%` }} /></div>
                    </div>
                    <span className="svc-count">{s.count}</span>
                  </div>
                );
              })}
            </div>
            {t && (
              <div className="mix">
                <div><b>{t.quotes}</b>Quotes</div>
                <div><b>{t.site_visits}</b>Site visits</div>
                <div><b>{t.agent_requests}</b>Asked for a person</div>
              </div>
            )}
          </section>

          <section className="card card-pad">
            <div className="card-head">
              <div>
                <h2>Latest jobs</h2>
                <p className="sub">Newest leads from WhatsApp</p>
              </div>
              <Link href="/leads" className="btn btn-sm">All leads <ArrowIcon /></Link>
            </div>
            {leads && leads.length === 0 && <div className="empty" style={{ padding: "18px 0" }}>No leads yet.</div>}
            <div className="jobs">
              {leads?.map((l) => {
                const img = serviceImage(l.service);
                return (
                  <Link key={l.id} href={`/inbox?c=${l.phone}`} className="job">
                    {img ? <img className="thumb thumb-lg" src={img} alt="" /> : <div className="avatar" aria-hidden>{initials(l.name, l.phone)}</div>}
                    <div style={{ minWidth: 0 }}>
                      <div className="job-title">{l.name || formatPhone(l.phone)}</div>
                      <div className="job-sub">{[l.service, l.location?.replace(/\s*https:\/\/maps\.google\.com\/\?q=\S+$/, "")].filter(Boolean).join(" · ") || "No details yet"}</div>
                    </div>
                    <div className="job-side">
                      <span className={`pill ${EVENT_PILL[l.event] ?? ""}`}>{EVENT_LABELS[l.event] ?? l.event}</span>
                      {l.ref && <span className="ref">{l.ref}</span>}
                    </div>
                  </Link>
                );
              })}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
