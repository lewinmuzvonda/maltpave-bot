"""Maltpave WhatsApp bot - web service.

Infobip posts inbound WhatsApp messages to POST /webhook. The bot replies through
the Infobip WhatsApp API. Sessions, leads and the message log are kept in SQLite.
The admin app talks to /admin/api/* with the X-Admin-Key header.
"""
from __future__ import annotations

import contextvars
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response

import flow
from infobip import Infobip, normalize

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("maltpave-bot")

SENDER = os.getenv("WA_SENDER", "263790886944")
STAFF = [n.strip().lstrip("+") for n in os.getenv("STAFF_NUMBERS", "").split(",") if n.strip()]
WEBHOOK_TOKEN = os.getenv("WEBHOOK_TOKEN", "")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
ADMIN_EMAILS = [e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()]
DB_PATH = os.getenv("DB_PATH", "maltpave_bot.db")
PROJECT_IMAGES = [u.strip() for u in os.getenv("PROJECT_IMAGE_URLS", "").split(",") if u.strip()]
OFFICE_LAT, OFFICE_LON = os.getenv("OFFICE_LAT"), os.getenv("OFFICE_LON")

CODE_TTL = timedelta(minutes=10)
CODE_RESEND_AFTER = timedelta(seconds=60)
CODE_MAX_ATTEMPTS = 5
WINDOW = timedelta(hours=24)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ib = Infobip(os.getenv("INFOBIP_BASE_URL", "api.infobip.com"), os.getenv("INFOBIP_API_KEY", ""), SENDER,
             dry_run=os.getenv("DRY_RUN", "0") == "1")
app = FastAPI(title="Maltpave WhatsApp bot")

# Who caused an outbound message: "bot", "staff:<phone>" or "admin:<email>"
sent_by = contextvars.ContextVar("sent_by", default="bot")

# Quick-reply buttons on the approved templates -> what the bot should do
TEMPLATE_BUTTONS = {
    "book site visit": "BOOK_VISIT", "talk to us": "AGENT", "ask a question": "AGENT",
    "accept quote": "T_ACCEPT", "go ahead": "T_ACCEPT", "adjust quote": "AGENT", "reschedule": "AGENT",
    "confirm": "T_CONFIRM", "not now": "T_NOT_NOW",
    "excellent": "T_FEEDBACK", "good": "T_FEEDBACK", "could be better": "T_FEEDBACK_LOW",
}


# --------------------------------------------------------------------------
# Storage
# --------------------------------------------------------------------------
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def utcnow():
    return datetime.now(timezone.utc)


def init_db():
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS sessions (phone TEXT PRIMARY KEY, data TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS seen (message_id TEXT PRIMARY KEY, at TEXT)")
        c.execute("""CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT, created_at TEXT, event TEXT, phone TEXT,
            name TEXT, service TEXT, property_type TEXT, size TEXT, location TEXT, photos TEXT,
            timing TEXT, visit_day TEXT, visit_slot TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, phone TEXT NOT NULL, direction TEXT NOT NULL,
            kind TEXT, body TEXT, meta TEXT, profile TEXT, sent_by TEXT, status TEXT, at TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS messages_phone ON messages(phone, id)")
        c.execute("CREATE INDEX IF NOT EXISTS messages_at ON messages(at)")
        c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS reads (phone TEXT PRIMARY KEY, last_id INTEGER)")
        c.execute("""CREATE TABLE IF NOT EXISTS admin_users (
            email TEXT PRIMARY KEY, added_at TEXT, added_by TEXT, last_login_at TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS login_codes (
            email TEXT PRIMARY KEY, code_hash TEXT, expires_at TEXT, attempts INTEGER, sent_at TEXT)""")
        for e in ADMIN_EMAILS:
            c.execute("INSERT OR IGNORE INTO admin_users(email, added_at, added_by) VALUES(?,?,?)",
                      (e, utcnow().isoformat(), "setup"))


init_db()


def load_session(phone):
    with db() as c:
        row = c.execute("SELECT data FROM sessions WHERE phone=?", (phone,)).fetchone()
    return json.loads(row["data"]) if row else None


def save_session(phone, s):
    with db() as c:
        c.execute("INSERT INTO sessions(phone,data) VALUES(?,?) ON CONFLICT(phone) DO UPDATE SET data=excluded.data",
                  (phone, json.dumps(s)))


def already_seen(message_id):
    if not message_id:
        return False
    with db() as c:
        if c.execute("SELECT 1 FROM seen WHERE message_id=?", (message_id,)).fetchone():
            return True
        c.execute("INSERT INTO seen VALUES(?,?)", (message_id, datetime.utcnow().isoformat()))
    return False


def new_ref():
    with db() as c:
        n = c.execute("SELECT COUNT(DISTINCT ref) FROM leads").fetchone()[0]
    return f"MP-{1001 + n}"


def save_lead(event, phone, profile, d):
    with db() as c:
        c.execute("""INSERT INTO leads(ref,created_at,event,phone,name,service,property_type,size,location,photos,
                     timing,visit_day,visit_slot) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (d.get("ref"), datetime.now(flow.TZ).strftime("%Y-%m-%d %H:%M"), event, phone,
                   d.get("name") or profile, d.get("service"), d.get("property_type"), d.get("size"),
                   d.get("location"), " ".join(d.get("photos", [])), d.get("timing"), d.get("visit_day"),
                   d.get("visit_slot")))


def get_setting(key, default=None):
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, value))


def bot_paused():
    return get_setting("bot_paused", "0") == "1"


# --------------------------------------------------------------------------
# Message log
# --------------------------------------------------------------------------
def log_message(phone, direction, kind, body, meta=None, profile=None, by=None, status=None):
    with db() as c:
        c.execute("""INSERT INTO messages(phone,direction,kind,body,meta,profile,sent_by,status,at)
                     VALUES(?,?,?,?,?,?,?,?,?)""",
                  (phone, direction, kind, body, json.dumps(meta) if meta else None, profile, by, status,
                   utcnow().isoformat()))


def describe_outbound(path, content):
    kind = path.rsplit("/", 1)[-1]
    if kind == "text":
        return "text", content.get("text", ""), None
    if kind == "buttons":
        return "buttons", content["body"]["text"], {"buttons": [b["title"] for b in content["action"]["buttons"]]}
    if kind == "list":
        rows = [r["title"] for sec in content["action"]["sections"] for r in sec["rows"]]
        return "list", content["body"]["text"], {"button": content["action"]["title"], "rows": rows}
    if kind == "image":
        return "image", content.get("caption", ""), {"url": content.get("mediaUrl")}
    if kind == "location":
        return "location", content.get("address") or content.get("name") or "", \
            {"lat": content.get("latitude"), "lon": content.get("longitude")}
    return kind, json.dumps(content)[:500], None


def on_send(path, to, content, status):
    kind, body, meta = describe_outbound(path, content)
    log_message(to, "out", kind, body, meta, by=sent_by.get(), status=status)


ib.on_send = on_send


def log_inbound(phone, profile, msg):
    meta = {k: msg[k] for k in ("id", "url", "lat", "lon", "name", "address") if msg.get(k) is not None}
    body = msg.get("text") or ""
    if msg["type"] == "location":
        body = msg.get("address") or msg.get("name") or "Shared a location"
    log_message(phone, "in", msg["type"], body, meta or None, profile=profile)


# --------------------------------------------------------------------------
# Action runner
# --------------------------------------------------------------------------
async def run(actions, phone, profile, session):
    for a in actions:
        k = a["kind"]
        if k == "text":
            await ib.text(phone, a["text"])
        elif k == "buttons":
            await ib.buttons(phone, a["text"], a["buttons"])
        elif k == "list":
            await ib.list(phone, a["text"], a["button"], a["sections"])
        elif k == "notify_staff":
            for st in STAFF:
                await ib.text(st, a["text"])
        elif k == "save_lead":
            save_lead(a["event"], phone, profile, session["data"])
        elif k == "project_photos":
            for url in PROJECT_IMAGES[:3]:
                await ib.image(phone, url)
        elif k == "office_location" and OFFICE_LAT and OFFICE_LON:
            await ib.location(phone, float(OFFICE_LAT), float(OFFICE_LON), "Maltpave", flow.BUSINESS["address"])


async def release_chat(customer):
    s = load_session(customer)
    if s:
        s["mode"] = "bot"
        s["step"] = "MENU"
        save_session(customer, s)
    await ib.buttons(customer, "Thanks for chatting with Maltpave. Is there anything else we can help with?",
                     [("MENU", "Main menu")])


async def handle_staff(staff_phone, msg):
    cmd = flow.parse_staff(msg.get("text"))
    if not cmd:
        await ib.text(staff_phone, "Maltpave bot staff mode.\nReply to a customer with: #2637XXXXXXXX your message\n"
                                   "End a chat with: #2637XXXXXXXX end\n(Send any message here daily to keep this line open.)")
        return
    customer, body = cmd
    if body.lower() == "end":
        sent_by.set(f"staff:{staff_phone}")
        await release_chat(customer)
        sent_by.set("bot")
        await ib.text(staff_phone, f"Chat with +{customer} ended; they're back with the bot.")
        return
    if not body:
        return
    sent_by.set(f"staff:{staff_phone}")
    await ib.text(customer, body)
    sent_by.set("bot")
    s = load_session(customer)
    if s and s.get("mode") != "agent":
        s["mode"] = "agent"
        save_session(customer, s)
    for st in STAFF:
        if st != staff_phone:
            await ib.text(st, f"(sent to +{customer} by +{staff_phone})\n{body}")


async def handle_template_button(phone, profile, tag, s):
    if tag == "T_CONFIRM":
        await ib.text(phone, "Thank you, that's confirmed. See you then!")
        for st in STAFF:
            await ib.text(st, f"✅ +{phone} confirmed their site visit.")
        return s
    if tag == "T_ACCEPT":
        for st in STAFF:
            await ib.text(st, f"💰 +{phone} ({profile or ''}) accepted / wants to go ahead with their quote. Please follow up.")
        await ib.text(phone, "Great, thank you! Our team will contact you shortly to arrange the next steps.")
        return s
    if tag == "T_NOT_NOW":
        await ib.buttons(phone, "No problem. We're here whenever you're ready.", [("MENU", "Main menu")])
        return s
    if tag in ("T_FEEDBACK", "T_FEEDBACK_LOW"):
        for st in STAFF:
            await ib.text(st, f"⭐ Feedback from +{phone}: {'Could be better' if tag == 'T_FEEDBACK_LOW' else 'Positive'}")
        if tag == "T_FEEDBACK_LOW":
            await ib.text(phone, "Thank you for telling us. What could we have done better? A manager will follow up with you.")
        else:
            await ib.text(phone, "Thank you! We'd love it if you shared Maltpave with friends who need a new surface.")
        return s
    return None


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"ok": True, "sender": SENDER, "staff": len(STAFF)}


@app.post("/webhook")
async def webhook(request: Request):
    if WEBHOOK_TOKEN and request.query_params.get("token") != WEBHOOK_TOKEN \
            and request.headers.get("x-webhook-token") != WEBHOOK_TOKEN:
        raise HTTPException(401, "bad token")
    payload = await request.json()
    for r in payload.get("results", []):
        if r.get("integrationType", "WHATSAPP") != "WHATSAPP" or already_seen(r.get("messageId")):
            continue
        phone = (r.get("from") or "").lstrip("+")
        profile = (r.get("contact") or {}).get("name")
        msg = normalize(r)
        sent_by.set("bot")
        try:
            log_inbound(phone, profile, msg)
            if phone in STAFF:
                await handle_staff(phone, msg)
                continue
            s = load_session(phone)
            if bot_paused() and not (s and s.get("mode") == "agent"):
                body = msg.get("text") or msg.get("url") or f"[{msg['type']} message]"
                for st in STAFF:
                    await ib.text(st, f"💬 {profile or ''} (+{phone}) [bot paused]:\n{body}\n\nReply with: #{phone} your message")
                continue
            if msg["type"] == "button" and (msg.get("text") or "").lower() in TEMPLATE_BUTTONS:
                tag = TEMPLATE_BUTTONS[msg["text"].lower()]
                if tag.startswith("T_"):
                    s = await handle_template_button(phone, profile, tag, s or flow.new_session())
                    s["last_seen"] = datetime.now(flow.TZ).isoformat()
                    if s["step"] == "START":
                        s["step"] = "MENU"
                    save_session(phone, s)
                    continue
                msg["id"] = tag
            s, actions = flow.handle(s, msg, phone=phone, profile_name=profile, new_ref=new_ref)
            save_session(phone, s)
            await run(actions, phone, profile, s)
        except Exception:
            log.exception("failed handling message from %s", phone)
    return {"ok": True}


@app.get("/leads.csv", response_class=PlainTextResponse)
def leads_csv(token: str = ""):
    if not ADMIN_TOKEN or not hmac.compare_digest(token, ADMIN_TOKEN):
        raise HTTPException(401, "bad token")
    return leads_as_csv()


def leads_as_csv():
    with db() as c:
        rows = c.execute("SELECT * FROM leads ORDER BY id DESC").fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    if rows:
        w.writerow(rows[0].keys())
        w.writerows([tuple(r) for r in rows])
    return out.getvalue()


# --------------------------------------------------------------------------
# Admin API (called only by the admin app, server to server)
# --------------------------------------------------------------------------
def admin_key(request: Request):
    key = request.headers.get("x-admin-key", "")
    if not ADMIN_TOKEN or not hmac.compare_digest(key, ADMIN_TOKEN):
        raise HTTPException(401, "bad admin key")


def admin_user(request: Request, _=Depends(admin_key)):
    email = (request.headers.get("x-admin-user") or "").strip().lower()
    with db() as c:
        if not email or not c.execute("SELECT 1 FROM admin_users WHERE email=?", (email,)).fetchone():
            raise HTTPException(403, "not an admin")
    return email


def hash_code(email, code):
    return hmac.new(ADMIN_TOKEN.encode(), f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


@app.post("/admin/api/auth/start", dependencies=[Depends(admin_key)])
async def auth_start(request: Request):
    email = str((await request.json()).get("email", "")).strip().lower()
    now = utcnow()
    with db() as c:
        if not c.execute("SELECT 1 FROM admin_users WHERE email=?", (email,)).fetchone():
            return {"allowed": False}
        row = c.execute("SELECT sent_at FROM login_codes WHERE email=?", (email,)).fetchone()
        if row and now - datetime.fromisoformat(row["sent_at"]) < CODE_RESEND_AFTER:
            wait = CODE_RESEND_AFTER - (now - datetime.fromisoformat(row["sent_at"]))
            return {"allowed": True, "retry_after": int(wait.total_seconds()) + 1}
        code = f"{secrets.randbelow(1_000_000):06d}"
        c.execute("""INSERT INTO login_codes(email,code_hash,expires_at,attempts,sent_at) VALUES(?,?,?,0,?)
                     ON CONFLICT(email) DO UPDATE SET code_hash=excluded.code_hash, expires_at=excluded.expires_at,
                     attempts=0, sent_at=excluded.sent_at""",
                  (email, hash_code(email, code), (now + CODE_TTL).isoformat(), now.isoformat()))
    return {"allowed": True, "code": code, "expires_minutes": int(CODE_TTL.total_seconds() // 60)}


@app.post("/admin/api/auth/verify", dependencies=[Depends(admin_key)])
async def auth_verify(request: Request):
    body = await request.json()
    email = str(body.get("email", "")).strip().lower()
    code = re.sub(r"\D", "", str(body.get("code", "")))
    now = utcnow()
    with db() as c:
        row = c.execute("SELECT * FROM login_codes WHERE email=?", (email,)).fetchone()
        allowed = c.execute("SELECT 1 FROM admin_users WHERE email=?", (email,)).fetchone()
        if not row or not allowed or datetime.fromisoformat(row["expires_at"]) < now \
                or row["attempts"] >= CODE_MAX_ATTEMPTS:
            return {"ok": False, "reason": "expired"}
        if not hmac.compare_digest(row["code_hash"], hash_code(email, code)):
            c.execute("UPDATE login_codes SET attempts=attempts+1 WHERE email=?", (email,))
            left = CODE_MAX_ATTEMPTS - row["attempts"] - 1
            return {"ok": False, "reason": "wrong_code" if left > 0 else "expired"}
        c.execute("DELETE FROM login_codes WHERE email=?", (email,))
        c.execute("UPDATE admin_users SET last_login_at=? WHERE email=?", (now.isoformat(), email))
    return {"ok": True, "email": email}


def harare_day(iso):
    return datetime.fromisoformat(iso).astimezone(flow.TZ).date().isoformat()


@app.get("/admin/api/insights")
def insights(days: int = 14, _=Depends(admin_user)):
    days = max(1, min(days, 90))
    today = datetime.now(flow.TZ).date()
    start_day = today - timedelta(days=days - 1)
    start_utc = datetime.combine(start_day, datetime.min.time(), flow.TZ).astimezone(timezone.utc).isoformat()
    staff = set(STAFF)
    with db() as c:
        msgs = [m for m in c.execute("SELECT phone, direction, at FROM messages WHERE at >= ?", (start_utc,))
                if m["phone"] not in staff]
        first_seen = {r["phone"]: r["first"] for r in
                      c.execute("SELECT phone, MIN(at) AS first FROM messages WHERE direction='in' GROUP BY phone")}
        leads = [dict(r) for r in c.execute("SELECT event, service, created_at FROM leads WHERE created_at >= ?",
                                            (start_day.isoformat(),))]
        sessions = [(r["phone"], json.loads(r["data"])) for r in c.execute("SELECT phone, data FROM sessions")]
        last_dir = {r["phone"]: r["direction"] for r in c.execute(
            "SELECT phone, direction FROM messages WHERE id IN (SELECT MAX(id) FROM messages GROUP BY phone)")}

    series = {(start_day + timedelta(days=i)).isoformat(): {"in": 0, "out": 0, "leads": 0} for i in range(days)}
    contacts = set()
    for m in msgs:
        d = harare_day(m["at"])
        if d in series:
            series[d][m["direction"]] += 1
        if m["direction"] == "in":
            contacts.add(m["phone"])
    for l in leads:
        d = l["created_at"][:10]
        if d in series:
            series[d]["leads"] += 1
    new_contacts = sum(1 for p, first in first_seen.items() if p not in staff and first >= start_utc)
    by_event, by_service = {}, {}
    for l in leads:
        by_event[l["event"]] = by_event.get(l["event"], 0) + 1
        if l["service"]:
            by_service[l["service"]] = by_service.get(l["service"], 0) + 1
    handovers = [p for p, s in sessions if s.get("mode") == "agent" and p not in staff]
    return {
        "days": days,
        "totals": {
            "conversations": len(contacts),
            "new_contacts": new_contacts,
            "messages_in": sum(v["in"] for v in series.values()),
            "messages_out": sum(v["out"] for v in series.values()),
            "leads": len(leads),
            "quotes": by_event.get("quote", 0),
            "site_visits": by_event.get("site_visit", 0),
            "agent_requests": by_event.get("agent_request", 0),
            "open_handovers": len(handovers),
            "awaiting_reply": sum(1 for p in handovers if last_dir.get(p) == "in"),
        },
        "series": [{"day": d, **v} for d, v in series.items()],
        "by_service": sorted(({"service": k, "count": v} for k, v in by_service.items()),
                             key=lambda x: -x["count"]),
        "bot_paused": bot_paused(),
    }


def window_open(last_in_at):
    return bool(last_in_at) and utcnow() - datetime.fromisoformat(last_in_at) < WINDOW


@app.get("/admin/api/conversations")
def conversations(q: str = "", _=Depends(admin_user)):
    staff = set(STAFF)
    with db() as c:
        last = {r["phone"]: dict(r) for r in c.execute(
            "SELECT * FROM messages WHERE id IN (SELECT MAX(id) FROM messages GROUP BY phone)")}
        last_in = {r["phone"]: r["at"] for r in c.execute(
            "SELECT phone, MAX(at) AS at FROM messages WHERE direction='in' GROUP BY phone")}
        names = {r["phone"]: r["profile"] for r in c.execute(
            "SELECT phone, profile FROM messages WHERE id IN "
            "(SELECT MAX(id) FROM messages WHERE profile IS NOT NULL GROUP BY phone)")}
        lead_names = {r["phone"]: r["name"] for r in c.execute(
            "SELECT phone, name FROM leads WHERE id IN (SELECT MAX(id) FROM leads WHERE name IS NOT NULL GROUP BY phone)")}
        lead_services = {r["phone"]: r["service"] for r in c.execute(
            "SELECT phone, service FROM leads WHERE id IN (SELECT MAX(id) FROM leads WHERE service IS NOT NULL GROUP BY phone)")}
        unread = {r["phone"]: r["n"] for r in c.execute(
            "SELECT m.phone, COUNT(*) AS n FROM messages m LEFT JOIN reads r ON r.phone=m.phone "
            "WHERE m.direction='in' AND m.id > COALESCE(r.last_id, 0) GROUP BY m.phone")}
        sessions = {r["phone"]: json.loads(r["data"]) for r in c.execute("SELECT * FROM sessions")}
    out = []
    for phone in set(last) | set(sessions):
        if phone in staff:
            continue
        s = sessions.get(phone) or {}
        m = last.get(phone) or {}
        name = (s.get("data") or {}).get("name") or lead_names.get(phone) or names.get(phone)
        item = {
            "phone": phone, "name": name, "mode": s.get("mode", "bot"), "step": s.get("step"),
            "service": (s.get("data") or {}).get("service") or lead_services.get(phone),
            "last_body": m.get("body"), "last_kind": m.get("kind"), "last_direction": m.get("direction"),
            "last_at": m.get("at") or s.get("last_seen"), "unread": unread.get(phone, 0),
            "window_open": window_open(last_in.get(phone)),
        }
        if q and q.lower() not in f"{phone} {name or ''}".lower():
            continue
        out.append(item)
    out.sort(key=lambda x: x["last_at"] or "", reverse=True)
    return {"conversations": out}


@app.get("/admin/api/conversations/{phone}")
def conversation(phone: str, after_id: int = 0, _=Depends(admin_user)):
    phone = phone.lstrip("+")
    with db() as c:
        msgs = [dict(r) for r in c.execute(
            "SELECT * FROM messages WHERE phone=? AND id>? ORDER BY id DESC LIMIT 500", (phone, after_id))]
        leads = [dict(r) for r in c.execute("SELECT * FROM leads WHERE phone=? ORDER BY id DESC", (phone,))]
        last_in = c.execute("SELECT MAX(at) AS at FROM messages WHERE phone=? AND direction='in'", (phone,)).fetchone()
        top = c.execute("SELECT MAX(id) AS id FROM messages WHERE phone=?", (phone,)).fetchone()["id"] or 0
        c.execute("INSERT INTO reads(phone,last_id) VALUES(?,?) ON CONFLICT(phone) DO UPDATE SET last_id=excluded.last_id",
                  (phone, top))
    for m in msgs:
        m["meta"] = json.loads(m["meta"]) if m["meta"] else None
    msgs.reverse()
    s = load_session(phone) or {}
    name = None
    for m in reversed(msgs):
        if m.get("profile"):
            name = m["profile"]
            break
    return {
        "phone": phone,
        "name": (s.get("data") or {}).get("name") or name,
        "mode": s.get("mode", "bot"),
        "step": s.get("step"),
        "data": s.get("data") or {},
        "window_open": window_open(last_in["at"]),
        "last_inbound_at": last_in["at"],
        "messages": msgs,
        "leads": leads,
    }


@app.post("/admin/api/conversations/{phone}/send")
async def admin_send(phone: str, request: Request, user=Depends(admin_user)):
    phone = phone.lstrip("+")
    text = str((await request.json()).get("text", "")).strip()
    if not text:
        raise HTTPException(400, "empty message")
    sent_by.set(f"admin:{user}")
    await ib.text(phone, text)
    sent_by.set("bot")
    s = load_session(phone)
    if s and s.get("mode") != "agent":
        s["mode"] = "agent"
        save_session(phone, s)
    return {"ok": True}


@app.post("/admin/api/conversations/{phone}/takeover")
def admin_takeover(phone: str, _=Depends(admin_user)):
    phone = phone.lstrip("+")
    s = load_session(phone) or flow.new_session()
    s["mode"] = "agent"
    if s["step"] == "START":
        s["step"] = "MENU"
    s["last_seen"] = datetime.now(flow.TZ).isoformat()
    save_session(phone, s)
    return {"ok": True, "mode": "agent"}


@app.post("/admin/api/conversations/{phone}/release")
async def admin_release(phone: str, user=Depends(admin_user)):
    sent_by.set(f"admin:{user}")
    await release_chat(phone.lstrip("+"))
    sent_by.set("bot")
    return {"ok": True, "mode": "bot"}


@app.get("/admin/api/leads")
def admin_leads(_=Depends(admin_user)):
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM leads ORDER BY id DESC")]
    return {"leads": rows}


@app.get("/admin/api/leads.csv", response_class=PlainTextResponse)
def admin_leads_csv(_=Depends(admin_user)):
    return leads_as_csv()


@app.get("/admin/api/settings")
def admin_settings(_=Depends(admin_user)):
    return {
        "bot_paused": bot_paused(),
        "sender": SENDER,
        "staff_numbers": STAFF,
        "dry_run": ib.dry_run,
        "hours": flow.BUSINESS["hours_text"],
        "business_hours_now": flow.is_business_hours(datetime.now(flow.TZ)),
    }


@app.post("/admin/api/settings")
async def admin_update_settings(request: Request, _=Depends(admin_user)):
    body = await request.json()
    if "bot_paused" in body:
        set_setting("bot_paused", "1" if body["bot_paused"] else "0")
    return admin_settings()


@app.get("/admin/api/users")
def admin_users(_=Depends(admin_user)):
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM admin_users ORDER BY added_at")]
    return {"users": rows}


@app.post("/admin/api/users")
async def admin_add_user(request: Request, user=Depends(admin_user)):
    email = str((await request.json()).get("email", "")).strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "invalid email")
    with db() as c:
        c.execute("INSERT OR IGNORE INTO admin_users(email, added_at, added_by) VALUES(?,?,?)",
                  (email, utcnow().isoformat(), user))
    return admin_users()


@app.delete("/admin/api/users/{email}")
def admin_remove_user(email: str, user=Depends(admin_user)):
    email = email.strip().lower()
    if email == user:
        raise HTTPException(400, "you can't remove yourself")
    with db() as c:
        c.execute("DELETE FROM admin_users WHERE email=?", (email,))
        c.execute("DELETE FROM login_codes WHERE email=?", (email,))
    return admin_users()


@app.get("/admin/api/media")
async def admin_media(url: str, _=Depends(admin_user)):
    if urlparse(url).hostname != urlparse(ib.base).hostname:
        raise HTTPException(400, "only Infobip media can be fetched")
    r = await ib.media(url)
    if r.status_code >= 300:
        raise HTTPException(502, "media fetch failed")
    return Response(r.content, media_type=r.headers.get("content-type", "application/octet-stream"),
                    headers={"Cache-Control": "private, max-age=3600"})
