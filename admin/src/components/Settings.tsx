"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { dateTime, formatPhone, initials } from "@/lib/format";
import { BotIcon, PauseIcon } from "./icons";
import { useMe } from "./Shell";

type Settings = {
  bot_paused: boolean; sender: string; staff_numbers: string[]; dry_run: boolean; hours: string; business_hours_now: boolean;
};
type User = { email: string; added_at: string; added_by: string | null; last_login_at: string | null };

export function SettingsView() {
  const me = useMe();
  const [s, setS] = useState<Settings | null>(null);
  const [users, setUsers] = useState<User[] | null>(null);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Settings>("settings").then(setS).catch((e) => setError(e.message));
    api<{ users: User[] }>("users").then((d) => setUsers(d.users)).catch((e) => setError(e.message));
  }, []);

  async function togglePause(running: boolean) {
    if (!running && !confirm("Pause the bot? Customers won't get automatic replies; staff phones get every new message instead.")) return;
    setBusy(true);
    try {
      setS(await api<Settings>("settings", { method: "POST", body: { bot_paused: !running } }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function addUser(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      setUsers((await api<{ users: User[] }>("users", { method: "POST", body: { email } })).users);
      setEmail("");
    } catch (err) {
      setError((err as Error).message === "invalid email" ? "Enter a valid email address." : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function removeUser(u: string) {
    if (!confirm(`Remove ${u}? They'll be signed out and can't sign in again.`)) return;
    setBusy(true);
    try {
      setUsers((await api<{ users: User[] }>(`users/${encodeURIComponent(u)}`, { method: "DELETE" })).users);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page" style={{ maxWidth: 820 }}>
      <div className="page-head"><div><span className="eyebrow">Control room</span><h1>Settings</h1></div></div>
      {error && <div className="alert alert-error" style={{ marginBottom: 16 }}>{error}</div>}

      <div className="stack">
        <section className="card card-pad">
          <div className="switch-row">
            <div className="status-banner">
              <div className={`icon ${s?.bot_paused ? "status-off" : "status-on"}`}>{s?.bot_paused ? <PauseIcon /> : <BotIcon />}</div>
              <div>
              <h2>{s?.bot_paused ? "Bot is paused" : "Bot is replying"}</h2>
              <p className="sub" style={{ margin: 0 }}>
                {s?.bot_paused
                  ? "Paused. New messages go to the staff phones and the inbox, and the bot doesn't answer."
                  : "On. The bot answers customers and hands over to the team when asked."}
              </p>
              </div>
            </div>
            <label className="switch">
              <input type="checkbox" role="switch" aria-label="Automatic replies" checked={s ? !s.bot_paused : false}
                disabled={!s || busy} onChange={(e) => togglePause(e.target.checked)} />
              <span />
            </label>
          </div>
          {s?.dry_run && (
            <div className="alert alert-warn" style={{ marginTop: 14 }}>
              Test mode is on (DRY_RUN=1), so replies are logged but not sent to WhatsApp.
            </div>
          )}
        </section>

        <section className="card card-pad">
          <h2>WhatsApp</h2>
          <p className="sub">Set on the server in /opt/maltpave-bot/.env.</p>
          {s && (
            <dl className="kv">
              <dt>Business number</dt><dd>{formatPhone(s.sender)}</dd>
              <dt>Staff phones</dt>
              <dd>{s.staff_numbers.length ? s.staff_numbers.map(formatPhone).join(", ") : "None"}</dd>
              <dt>Office hours</dt>
              <dd>{s.hours} <span className={`pill ${s.business_hours_now ? "pill-good" : ""}`} style={{ marginLeft: 6 }}>{s.business_hours_now ? "Open now" : "Closed now"}</span></dd>
            </dl>
          )}
          <p className="faint" style={{ fontSize: 13, marginBottom: 0 }}>
            Staff phones get lead alerts and can reply with <span className="mono">#2637XXXXXXXX message</span>. Each one
            should message the business number once a day to keep WhatsApp&apos;s 24-hour window open.
          </p>
        </section>

        <section className="card card-pad">
          <h2>People with access</h2>
          <p className="sub">They sign in with a code sent to their email.</p>
          {users?.map((u) => (
            <div className="user-row" key={u.email}>
              <div className="avatar" aria-hidden>{initials(u.email.split("@")[0].replace(/[._-]/g, " "), u.email)}</div>
              <div className="info">
                <div className="email">{u.email}{u.email === me && <span className="faint"> (you)</span>}</div>
                <div className="meta">Last sign-in: {dateTime(u.last_login_at)}{u.added_by && u.added_by !== "setup" ? ` · added by ${u.added_by}` : ""}</div>
              </div>
              {u.email !== me && (
                <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => removeUser(u.email)}>Remove</button>
              )}
            </div>
          ))}
          <form className="add-user" onSubmit={addUser}>
            <label htmlFor="new-user" className="sr-only">Email to add</label>
            <input id="new-user" className="input" type="email" placeholder="name@maltpave.co.zw" value={email}
              onChange={(e) => setEmail(e.target.value)} required />
            <button className="btn btn-primary" type="submit" disabled={busy || !email}>Add</button>
          </form>
        </section>
      </div>
    </div>
  );
}
