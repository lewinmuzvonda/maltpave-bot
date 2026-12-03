import os, tempfile, json
from datetime import datetime

os.environ.update(DRY_RUN="1", DB_PATH=tempfile.mktemp(suffix=".db"), STAFF_NUMBERS="263783185010",
                  ADMIN_TOKEN="adm", WEBHOOK_TOKEN="tok", ADMIN_EMAILS="Boss@Example.com")
from fastapi.testclient import TestClient  # noqa: E402
import app as bot  # noqa: E402
import flow  # noqa: E402

client = TestClient(bot.app)
CUST = "263771112233"
n = 0


def send(message, frm=CUST, name="Tendai"):
    global n
    n += 1
    bot.ib.sent.clear()
    r = client.post("/webhook?token=tok", json={"results": [{
        "from": frm, "to": "263790886944", "integrationType": "WHATSAPP", "messageId": f"m{n}",
        "contact": {"name": name}, "message": message}]})
    assert r.status_code == 200, r.text
    return list(bot.ib.sent)


def t(x): return {"type": "TEXT", "text": x}
def b(i, title=""): return {"type": "INTERACTIVE_BUTTON_REPLY", "id": i, "title": title}
def l(i, title=""): return {"type": "INTERACTIVE_LIST_REPLY", "id": i, "title": title}


def to(out, who): return [x for x in out if x[1]["to"] == who]


def show(label, out):
    print(f"\n--- {label}")
    for path, body in out:
        c = body["content"]
        kind = path.rsplit("/", 1)[-1]
        txt = c.get("text") or c.get("body", {}).get("text") or c.get("mediaUrl")
        extra = ""
        if kind == "buttons":
            extra = " [" + " | ".join(x["title"] for x in c["action"]["buttons"]) + "]"
        if kind == "list":
            extra = " {" + " | ".join(r["title"] for s in c["action"]["sections"] for r in s["rows"]) + "}"
        print(f"  -> {body['to']} ({kind}): {txt!r}{extra}")


# bad token rejected
assert client.post("/webhook", json={"results": []}).status_code == 401

out = send(t("Hi")); show("hi", out)
assert "list" in out[0][0] and "welcome to Maltpave" in out[0][1]["content"]["body"]["text"]

out = send(l("QUOTE")); show("quote", out)
out = send(l("EPOXY")); show("epoxy", out)
out = send(b("BUSINESS")); show("business", out)
out = send(t("150 m2")); show("size", out)
out = send({"type": "LOCATION", "latitude": -17.78, "longitude": 31.05, "address": "Msasa, Harare"}); show("loc", out)
out = send({"type": "IMAGE", "url": "https://example.com/p1.jpg"}); show("photo", out)
out = send(b("DONE")); show("done", out)
out = send(b("MONTH")); show("timing", out)
out = send(b("USE_PROFILE")); show("name", out)
assert any("MP-1001" in json.dumps(x[1]) for x in to(out, CUST))
assert not to(out, "263783185010"), "staff phones get no alerts"

out = send(b("BOOK_VISIT")); show("visit", out)
out = send(b("NEXT_WEEK")); show("day", out)
out = send(b("AFTERNOON")); show("slot", out)
assert "Next week, Afternoon" in json.dumps(out)

# fallback x3 stays with the bot and shows the menu
out = send(t("asdfgh")); show("fallback1", out)
out = send(t("qwerty")); show("fallback2", out)
out = send(t("zzz")); show("fallback3", out)
assert bot.load_session(CUST)["mode"] == "bot" and to(out, CUST) and not to(out, "263783185010")
assert "Let's start again" in json.dumps(out)

# asking for a person never hands over or shares a number
for ask in ("I want to talk to a human", "agent please", "Can someone call me"):
    out = send(t(ask)); show("ask person", out)
    assert bot.load_session(CUST)["mode"] == "bot" and not to(out, "263783185010")
    assert any(x[0].endswith("interactive/list") for x in to(out, CUST)), "bot answers with the menu"
    assert "318 5010" not in json.dumps(out)
out = send(b("AGENT")); assert bot.load_session(CUST)["mode"] == "bot" and to(out, CUST)
assert all(r[0] != "AGENT" for r in flow.MAIN_MENU_ROWS)

# a legacy session stuck in agent mode gets bot replies again
s = bot.load_session(CUST); s["mode"] = "agent"; bot.save_session(CUST, s)
out = send(t("Can you do it before Christmas?")); show("legacy agent", out)
assert to(out, CUST) and not to(out, "263783185010") and bot.load_session(CUST)["mode"] == "bot"

# a staff phone gets the bot like anyone else
out = send(t("hi"), frm="263783185010", name="Staff")
assert any(x[0].endswith("interactive/list") for x in to(out, "263783185010"))

# template quick reply
out = send({"type": "BUTTON", "text": "Confirm", "payload": "Confirm"}); show("template confirm", out)

# services browse for a new customer
C2 = "263779998877"
out = send(t("hello"), frm=C2, name="Rudo"); out = send(l("SERVICES"), frm=C2); show("services", out)
out = send(l("COURTS"), frm=C2); show("courts", out)
out = send(l("CONTACT"), frm=C2); show("contact", out)

# business hours
H = flow.TZ
assert flow.is_business_hours(datetime(2026, 12, 1, 10, 0, tzinfo=H))
assert not flow.is_business_hours(datetime(2026, 12, 6, 10, 0, tzinfo=H))  # Sunday
assert not flow.is_business_hours(datetime(2026, 12, 5, 14, 0, tzinfo=H))  # Sat afternoon

# length limits respected in everything sent
for row in flow.MAIN_MENU_ROWS: assert len(row[1]) <= 24 and len(row[2]) <= 72
for sv in flow.SERVICES: assert len(sv[1]) <= 24 and len(sv[2]) <= 72

csv_text = client.get("/leads.csv?token=adm").text
print("\n--- leads.csv\n" + csv_text)
assert "MP-1001" in csv_text

# admin API: key and allowlisted user required
K = {"x-admin-key": "adm"}
A = {**K, "x-admin-user": "boss@example.com"}
assert client.get("/admin/api/insights").status_code == 401
assert client.get("/admin/api/insights", headers=K).status_code == 403
assert client.get("/admin/api/insights", headers={**K, "x-admin-user": "x@y.com"}).status_code == 403

# email code login
assert client.post("/admin/api/auth/start", headers=K, json={"email": "nobody@x.com"}).json() == {"allowed": False}
r = client.post("/admin/api/auth/start", headers=K, json={"email": "BOSS@example.com"}).json()
assert r["allowed"] and len(r["code"]) == 6
assert "code" not in client.post("/admin/api/auth/start", headers=K, json={"email": "boss@example.com"}).json()
wrong = "000000" if r["code"] != "000000" else "111111"
assert client.post("/admin/api/auth/verify", headers=K, json={"email": "boss@example.com", "code": wrong}).json()["reason"] == "wrong_code"
assert client.post("/admin/api/auth/verify", headers=K, json={"email": "boss@example.com", "code": r["code"]}).json()["ok"]
assert not client.post("/admin/api/auth/verify", headers=K, json={"email": "boss@example.com", "code": r["code"]}).json()["ok"]

ins = client.get("/admin/api/insights?days=7", headers=A).json()
print("\n--- insights", ins["totals"], ins["by_service"])
assert ins["totals"]["conversations"] == 2 and ins["totals"]["messages_in"] > 10 and ins["totals"]["leads"] >= 2
assert len(ins["series"]) == 7 and sum(d["out"] for d in ins["series"]) == ins["totals"]["messages_out"]

convs = client.get("/admin/api/conversations", headers=A).json()["conversations"]
assert {c["phone"] for c in convs} == {CUST, C2}, "staff number is not listed"
c1 = next(c for c in convs if c["phone"] == CUST)
assert c1["unread"] > 0 and c1["window_open"] and c1["name"] == "Tendai"
th = client.get(f"/admin/api/conversations/{CUST}", headers=A).json()
assert th["messages"][0]["direction"] == "in"
assert any(m["kind"] == "list" and m["meta"]["rows"] for m in th["messages"])
assert next(c for c in client.get("/admin/api/conversations", headers=A).json()["conversations"] if c["phone"] == CUST)["unread"] == 0

bot.ib.sent.clear()
assert client.post(f"/admin/api/conversations/{C2}/send", headers=A, json={"text": "Hello from the office"}).json()["ok"]
assert bot.ib.sent[0][1]["to"] == C2 and bot.load_session(C2)["mode"] == "bot"
last = client.get(f"/admin/api/conversations/{C2}", headers=A).json()["messages"][-1]
assert last["sent_by"] == "admin:boss@example.com" and last["body"] == "Hello from the office"
out = send(t("Thanks, when can you come?"), frm=C2, name="Rudo")
assert to(out, C2) and not to(out, "263783185010"), "after an admin reply the bot still answers"
assert client.post(f"/admin/api/conversations/{C2}/takeover", headers=A).status_code in (404, 405)

# pause: bot stays quiet, nothing is relayed
client.post("/admin/api/settings", headers=A, json={"bot_paused": True})
out = send(t("hi"), frm="263770000099", name="New")
assert not out
client.post("/admin/api/settings", headers=A, json={"bot_paused": False})
assert to(send(t("hi"), frm="263770000099", name="New"), "263770000099")

# users
assert client.post("/admin/api/users", headers=A, json={"email": "bad"}).status_code == 400
users = client.post("/admin/api/users", headers=A, json={"email": "Ops@Example.com"}).json()["users"]
assert {u["email"] for u in users} == {"boss@example.com", "ops@example.com"}
assert client.delete("/admin/api/users/boss@example.com", headers=A).status_code == 400
assert client.delete("/admin/api/users/ops@example.com", headers=A).json()["users"][0]["email"] == "boss@example.com"

assert client.get("/admin/api/media?url=https://evil.example.com/x", headers=A).status_code == 400
assert "MP-1001" in client.get("/admin/api/leads.csv", headers=A).text
print("\nALL TESTS PASSED")
