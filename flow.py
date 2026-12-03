"""Maltpave WhatsApp bot - conversation logic.

Pure functions only: `handle()` takes the customer's session and one inbound
message and returns the updated session plus a list of actions to perform
(messages to the customer, a lead to save).
This keeps the flow easy to test without Infobip.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Harare")
SESSION_TIMEOUT = timedelta(minutes=30)

# --------------------------------------------------------------------------
# Business content (edit here)
# --------------------------------------------------------------------------
BUSINESS = {
    "address": "150 Uppereast Road, Mt Pleasant, Harare",
    "phones": "+263 242 783063 | +263 78 318 5010",
    "email": "sales@maltpave.co.zw",
    "web": "maltpave.co.zw",
    "instagram": "instagram.com/maltpave.zw",
    "hours_text": "Mon-Fri 08:00-17:00, Sat 08:00-13:00",
}

# id, list title (<=24 chars), list description (<=72), full reply text
SERVICES = [
    ("TAR", "Tar roads", "Residential, commercial and industrial roads",
     "Strong, smooth tar roads for residential, commercial and industrial areas, built for long-term performance."),
    ("DRIVE", "Driveways & paving", "Paved driveways, parking and walkways",
     "Durable, well-finished driveways and paving that add value and kerb appeal to your property."),
    ("POTHOLE", "Pothole patching", "Fast, lasting road repairs",
     "Fast, lasting pothole repairs for estates, business premises and access roads."),
    ("EPOXY", "Epoxy flooring", "Homes, showrooms, warehouses, workshops",
     "Seamless, hard-wearing epoxy floors for homes, showrooms, warehouses and workshops. Easy to clean."),
    ("COURTS", "Sports courts", "Tennis, basketball and volleyball courts",
     "All-weather tennis, basketball and volleyball courts for schools, clubs and homes. New builds and resurfacing."),
    ("POOLS", "Swimming pools", "New pools, finishing and resurfacing",
     "Safe, well-finished pools, from new construction to finishing and resurfacing."),
    ("GRASS", "Artificial grass", "Gardens, playgrounds and sports areas",
     "Premium synthetic turf for gardens, playgrounds and sports areas. Green all year, low maintenance."),
]
SERVICE_BY_ID = {s[0]: s for s in SERVICES}

MAIN_MENU_ROWS = [
    ("QUOTE", "Get a quotation", "Price for your project"),
    ("SERVICES", "Our services", "What we build"),
    ("VISIT", "Book a site visit", "Free assessment on site"),
    ("PROJECTS", "See our work", "Recent projects"),
    ("CONTACT", "Contact & location", "Phone, email, office"),
]

GREETINGS = {"hi", "hie", "hey", "hello", "helo", "menu", "0", "start", "hi maltpave",
             "hello maltpave", "good morning", "good afternoon", "good evening", "mhoro", "makadii"}
AGENT_WORDS = re.compile(r"\b(agent|human|person|call me|speak to|talk to someone|representative)\b", re.I)


# --------------------------------------------------------------------------
# Action builders
# --------------------------------------------------------------------------
def text(t):
    return {"kind": "text", "text": t}


def buttons(t, btns):
    return {"kind": "buttons", "text": t, "buttons": btns[:3]}


def lst(t, button, rows, section="Options"):
    return {"kind": "list", "text": t, "button": button, "sections": [{"title": section, "rows": rows}]}


MENU_BTNS = [("MENU", "Main menu")]


def main_menu(name=None, first=False):
    if first:
        hello = f"Hello {name}, welcome to Maltpave 👋" if name else "Hello, welcome to Maltpave 👋"
        body = (f"{hello}\nWe perfect every surface: roads, driveways, epoxy floors, sports courts, "
                "pools and artificial grass.\n\nHow can we help you today?")
    else:
        body = "How can we help you? Choose an option below."
    return lst(body, "View options", MAIN_MENU_ROWS, "Maltpave")


def services_list(prompt="Here's what Maltpave does. Pick one to learn more or get a price:"):
    return lst(prompt, "Choose service", [(s[0], s[1], s[2]) for s in SERVICES], "Services")


def is_business_hours(now: datetime) -> bool:
    now = now.astimezone(TZ)
    wd, t = now.weekday(), now.hour + now.minute / 60
    if wd < 5:
        return 8 <= t < 17
    if wd == 5:
        return 8 <= t < 13
    return False


# --------------------------------------------------------------------------
# Session helpers
# --------------------------------------------------------------------------
def new_session():
    return {"step": "START", "data": {}, "fallbacks": 0, "mode": "bot", "last_seen": None}


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------
def handle(session, msg, *, phone, profile_name=None, now=None, new_ref=None):
    """Process one inbound message.

    msg: {"type": "text"|"button"|"list"|"location"|"image"|"other",
          "text": str, "id": str, "lat": float, "lon": float, "url": str, "address": str}
    new_ref: callable returning a fresh lead reference (e.g. "MP-1042").
    Returns (session, actions).
    """
    now = now or datetime.now(TZ)
    s = session or new_session()
    expired = s.get("last_seen") and (now - datetime.fromisoformat(s["last_seen"]) > SESSION_TIMEOUT)
    if expired:
        s = new_session()
    s["mode"] = "bot"
    first_contact = s["step"] == "START"
    s["last_seen"] = now.isoformat()
    d = s["data"]
    name = d.get("name") or profile_name

    raw = (msg.get("text") or "").strip()
    low = raw.lower()
    choice = msg.get("id") if msg.get("type") in ("button", "list") else None

    # ---- global shortcuts ---------------------------------------------------
    if choice == "MENU" or low in GREETINGS or first_contact:
        if first_contact or choice == "MENU" or low in GREETINGS:
            s["step"] = "MENU"
            s["fallbacks"] = 0
            return s, [main_menu(name, first=first_contact or low in GREETINGS)]
    if choice == "AGENT" or (msg.get("type") == "text" and AGENT_WORDS.search(raw)):
        s["step"] = "MENU"
        s["fallbacks"] = 0
        return s, [text("I'm Maltpave's assistant and I can help you right here: get a quotation, book a free "
                        "site visit or learn about our services. Our team follows up on every request."),
                   main_menu(name)]

    step = s["step"]

    # ---- menu selections ------------------------------------------------------
    if choice in ("QUOTE", "GET_QUOTE"):
        return start_quote(s)
    if choice == "SERVICES":
        s["step"] = "SERVICES"
        return s, [services_list()]
    if choice in ("VISIT", "BOOK_VISIT"):
        return start_visit(s)
    if choice == "PROJECTS":
        s["step"] = "MENU"
        return s, [{"kind": "project_photos"},
                   buttons(f"More of our projects: https://{BUSINESS['web']}\nInstagram: {BUSINESS['instagram']}",
                           [("GET_QUOTE", "Get a quote"), ("MENU", "Main menu")])]
    if choice == "CONTACT":
        s["step"] = "MENU"
        return s, [{"kind": "office_location"},
                   buttons(f"📍 {BUSINESS['address']}\n📞 {BUSINESS['phones']}\n✉️ {BUSINESS['email']}\n"
                           f"🌐 {BUSINESS['web']}\n🕗 {BUSINESS['hours_text']}",
                           [("GET_QUOTE", "Get a quote"), ("MENU", "Main menu")])]

    # ---- services browsing -----------------------------------------------------
    if step == "SERVICES" and choice in SERVICE_BY_ID:
        sv = SERVICE_BY_ID[choice]
        d["service"] = sv[1]
        s["step"] = "MENU"
        return s, [buttons(f"*{sv[1]}*\n{sv[3]}", [("GET_QUOTE", "Get a quote"), ("MENU", "Main menu")])]

    # ---- quote flow ------------------------------------------------------------
    if step == "Q_SERVICE" and choice in SERVICE_BY_ID:
        d["service"] = SERVICE_BY_ID[choice][1]
        return ask_property(s)
    if step == "Q_PROPERTY" and choice in ("HOME", "BUSINESS", "INSTITUTION"):
        d["property_type"] = {"HOME": "Home", "BUSINESS": "Business", "INSTITUTION": "Institution"}[choice]
        s["step"] = "Q_SIZE"
        return s, [text("Roughly how big is the area? e.g. 120 m², or a 40 m driveway.\nNot sure? Reply \"not sure\".")]
    if step == "Q_SIZE" and msg.get("type") == "text" and raw:
        d["size"] = raw[:100]
        return ask_location(s, next_step="Q_PHOTOS")
    if step in ("Q_LOCATION", "V_LOCATION"):
        loc = location_from(msg)
        if loc:
            d["location"] = loc
            if step == "Q_LOCATION":
                s["step"] = "Q_PHOTOS"
                return s, [buttons("Please send 1-3 photos of the area if you can, or tap Skip.", [("SKIP", "Skip")])]
            return ask_day(s)
    if step == "Q_PHOTOS":
        if msg.get("type") == "image" and msg.get("url"):
            d.setdefault("photos", []).append(msg["url"])
            if len(d["photos"]) < 3:
                return s, [buttons(f"Got it ({len(d['photos'])} photo). Send another or tap Done.", [("DONE", "Done")])]
            return ask_timing(s)
        if choice in ("SKIP", "DONE") or low in ("skip", "done", "no"):
            return ask_timing(s)
    if step == "Q_TIMING" and choice in ("ASAP", "MONTH", "PLANNING"):
        d["timing"] = {"ASAP": "ASAP", "MONTH": "Within 1 month", "PLANNING": "Just planning"}[choice]
        if profile_name and not d.get("name"):
            s["step"] = "Q_NAME"
            return s, [buttons(f"What name should we put on the quote?\nTap below to use {profile_name[:40]}, or type another name.",
                               [("USE_PROFILE", "Use this name")])]
        s["step"] = "Q_NAME"
        return s, [text("What name should we put on the quote?")]
    if step == "Q_NAME":
        if choice == "USE_PROFILE" and profile_name:
            d["name"] = profile_name
        elif msg.get("type") == "text" and raw:
            d["name"] = raw[:60]
        else:
            return fallback(s, phone, name, now)
        return confirm_quote(s, phone, profile_name, new_ref)

    # ---- site visit flow ---------------------------------------------------------
    if step == "V_SERVICE" and choice in SERVICE_BY_ID:
        d["service"] = SERVICE_BY_ID[choice][1]
        return ask_location(s, next_step="V_DAY", step_name="V_LOCATION")
    if step == "V_DAY":
        if choice in ("THIS_WEEK", "NEXT_WEEK"):
            d["visit_day"] = "This week" if choice == "THIS_WEEK" else "Next week"
            return ask_slot(s)
        if choice == "PICK_DATE":
            s["step"] = "V_DATE"
            return s, [text("Please type your preferred date, e.g. 12 December.")]
    if step == "V_DATE" and msg.get("type") == "text" and raw:
        d["visit_day"] = raw[:40]
        return ask_slot(s)
    if step == "V_SLOT" and choice in ("MORNING", "AFTERNOON"):
        d["visit_slot"] = "Morning" if choice == "MORNING" else "Afternoon"
        return confirm_visit(s, phone, profile_name, new_ref)

    return fallback(s, phone, name, now)


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------
def start_quote(s):
    s["fallbacks"] = 0
    if s["data"].get("service"):
        return ask_property(s)
    s["step"] = "Q_SERVICE"
    return s, [services_list("Which service do you need?")]


def ask_property(s):
    s["step"] = "Q_PROPERTY"
    return s, [buttons(f"{s['data']['service']}. Is this for a home, business or institution (school, church, estate)?",
                       [("HOME", "Home"), ("BUSINESS", "Business"), ("INSTITUTION", "Institution")])]


def ask_location(s, next_step, step_name="Q_LOCATION"):
    s["step"] = step_name
    return s, [text("Where is the site? Share your location 📍 (tap + then Location) or type the suburb and town.")]


def ask_timing(s):
    s["step"] = "Q_TIMING"
    return s, [buttons("When would you like the work done?",
                       [("ASAP", "ASAP"), ("MONTH", "Within 1 month"), ("PLANNING", "Just planning")])]


def ask_day(s):
    s["step"] = "V_DAY"
    return s, [buttons("We offer a free site assessment in Harare and surrounds.\nWhich day suits you best?",
                       [("THIS_WEEK", "This week"), ("NEXT_WEEK", "Next week"), ("PICK_DATE", "Pick a date")])]


def ask_slot(s):
    s["step"] = "V_SLOT"
    return s, [buttons("Morning or afternoon?", [("MORNING", "Morning"), ("AFTERNOON", "Afternoon")])]


def start_visit(s):
    s["fallbacks"] = 0
    d = s["data"]
    if not d.get("service"):
        s["step"] = "V_SERVICE"
        return s, [services_list("Which service is the site visit for?")]
    if not d.get("location"):
        return ask_location(s, next_step="V_DAY", step_name="V_LOCATION")
    return ask_day(s)


def location_from(msg):
    if msg.get("type") == "location" and msg.get("lat") is not None:
        label = msg.get("address") or msg.get("name") or ""
        pin = f"https://maps.google.com/?q={msg['lat']},{msg['lon']}"
        return f"{label} {pin}".strip()
    if msg.get("type") == "text" and (msg.get("text") or "").strip():
        return msg["text"].strip()[:120]
    return None


def confirm_quote(s, phone, profile_name, new_ref):
    d = s["data"]
    if not d.get("ref") and new_ref:
        d["ref"] = new_ref()
    s["step"] = "MENU"
    msg = (f"Thanks {d.get('name')}! Here's your request:\n"
           f"• Service: {d.get('service')}\n• Property: {d.get('property_type')}\n"
           f"• Size: {d.get('size')}\n• Site: {d.get('location')}\n• Timing: {d.get('timing')}\n\n"
           f"Our team will contact you within 1 working day with next steps or to arrange a free site visit.\n"
           f"Reference: {d.get('ref')}")
    return s, [{"kind": "save_lead", "event": "quote"},
               buttons(msg, [("BOOK_VISIT", "Book site visit"), ("MENU", "Main menu")])]


def confirm_visit(s, phone, profile_name, new_ref):
    d = s["data"]
    if not d.get("ref") and new_ref:
        d["ref"] = new_ref()
    s["step"] = "MENU"
    msg = (f"Done ✅ We've noted a site visit for {d['visit_day']}, {d['visit_slot']} at {d.get('location')}.\n"
           f"Our team will call you to confirm the exact time.\nReference: {d.get('ref')}")
    return s, [{"kind": "save_lead", "event": "site_visit"},
               buttons(msg, MENU_BTNS)]


def fallback(s, phone, name, now):
    s["fallbacks"] = s.get("fallbacks", 0) + 1
    step = s["step"]
    if s["fallbacks"] >= 3:
        s["step"] = "MENU"
        s["fallbacks"] = 0
        return s, [text("Let's start again. Choose an option below and I'll take it from there."), main_menu(name)]
    hint = {
        "Q_SIZE": "Please type the approximate size, or \"not sure\".",
        "Q_LOCATION": "Please share your location or type the suburb and town.",
        "V_LOCATION": "Please share your location or type the suburb and town.",
        "Q_PHOTOS": "Please send a photo, or tap Skip.",
        "Q_NAME": "Please type your name.",
        "V_DATE": "Please type a date, e.g. 12 December.",
    }.get(step)
    if hint:
        return s, [text(hint + "\nType *menu* to start over.")]
    s["step"] = "MENU"
    return s, [text("Sorry, I didn't catch that. Please choose an option below."),
               main_menu(name)]

