"""YCloud transport tests: inbound webhook conversion, signature check, outbound payloads, message log."""
import hashlib
import hmac
import json
import os
import tempfile
import time

os.environ.update(DRY_RUN="1", DB_PATH=tempfile.mktemp(suffix=".db"), WA_PROVIDER="ycloud",
                  YCLOUD_API_KEY="test", WEBHOOK_TOKEN="tok", YCLOUD_WEBHOOK_SECRET="sec",
                  ADMIN_TOKEN="adm", STAFF_NUMBERS="")

from fastapi.testclient import TestClient  # noqa: E402
import app as bot  # noqa: E402
import ycloud  # noqa: E402

client = TestClient(bot.app)
CUST = "971562827543"
n = 0


def event(message):
    global n
    n += 1
    message.update({"from": f"+{CUST}", "to": "+263790886944", "wamid": f"wamid.{n}",
                    "customerProfile": {"name": "Tendai"}})
    return {"id": f"evt_{n}", "type": "whatsapp.inbound_message.received", "apiVersion": "v2",
            "whatsappInboundMessage": message}


def post(evt, secret="sec", token="tok"):
    raw = json.dumps(evt).encode()
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    return client.post(f"/ycloud?token={token}", content=raw,
                       headers={"YCloud-Signature": f"t={ts},s={sig}", "Content-Type": "application/json"})


def say(message):
    bot.ib.sent.clear()
    r = post(event(message))
    assert r.status_code == 200, r.text
    return [body for _, body in bot.ib.sent]


assert isinstance(bot.ib, ycloud.YCloud)
assert client.get("/health").json()["provider"] == "ycloud"

# Welcome
out = say({"type": "text", "text": {"body": "Hi"}})
assert out and out[0]["from"] == "+263790886944" and out[0]["to"] == f"+{CUST}"
assert out[0]["type"] == "interactive" and out[0]["interactive"]["type"] == "list"
assert "Tendai" in out[0]["interactive"]["body"]["text"]
rows = [r["id"] for s in out[0]["interactive"]["action"]["sections"] for r in s["rows"]]
assert "QUOTE" in rows

# List reply -> service list
out = say({"type": "interactive", "interactive": {"type": "list_reply",
                                                   "list_reply": {"id": "QUOTE", "title": "Get a quotation"}}})
assert out[0]["interactive"]["type"] == "list"
service_id = out[0]["interactive"]["action"]["sections"][0]["rows"][0]["id"]

# Pick a service, then expect buttons or list next
out = say({"type": "interactive", "interactive": {"type": "list_reply",
                                                   "list_reply": {"id": service_id, "title": "x"}}})
assert out, "no reply after choosing a service"
for b in out:
    if b["type"] == "interactive" and b["interactive"]["type"] == "button":
        for btn in b["interactive"]["action"]["buttons"]:
            assert btn["type"] == "reply" and btn["reply"]["id"] and len(btn["reply"]["title"]) <= 20

# Button reply works
out = say({"type": "interactive", "interactive": {"type": "button_reply",
                                                   "button_reply": {"id": "MENU", "title": "Main menu"}}})
assert out and out[0]["interactive"]["type"] == "list"

# Duplicate wamid is ignored
dup = event({"type": "text", "text": {"body": "Hi"}})
post(dup)
bot.ib.sent.clear()
post(dup)
assert not bot.ib.sent

# Status events are ignored, bad token/signature rejected
bot.ib.sent.clear()
assert post({"type": "whatsapp.message.updated", "whatsappMessage": {}}).status_code == 200 and not bot.ib.sent
assert post(event({"type": "text", "text": {"body": "Hi"}}), token="bad").status_code == 401
assert post(event({"type": "text", "text": {"body": "Hi"}}), secret="wrong").status_code == 401

# Converter: location, image, template button
r = ycloud.to_infobip_result(event({"type": "location", "location": {"latitude": -17.8, "longitude": 31.0,
                                                                       "address": "Borrowdale"}}))
assert bot.normalize(r) == {"type": "location", "lat": -17.8, "lon": 31.0, "name": None, "address": "Borrowdale"}
r = ycloud.to_infobip_result(event({"type": "image", "image": {"link": "https://api.ycloud.com/v2/x", "caption": "drive"}}))
assert bot.normalize(r) == {"type": "image", "url": "https://api.ycloud.com/v2/x", "text": "drive"}
r = ycloud.to_infobip_result(event({"type": "button", "button": {"payload": "Confirm", "text": "Confirm"}}))
assert bot.normalize(r)["type"] == "button"

# Outbound is logged for the admin inbox in the usual shape
with bot.db() as c:
    kinds = {row["kind"] for row in c.execute("SELECT kind FROM messages WHERE direction='out'")}
assert {"list", "buttons"} & kinds, kinds

# image/location payloads
import asyncio  # noqa: E402
bot.ib.sent.clear()
asyncio.run(bot.ib.image(CUST, "https://maltpave.co.zw/a.jpg", "Driveway"))
asyncio.run(bot.ib.location(CUST, -17.8, 31.0, "Maltpave", "43 Robson Manyika Ave"))
assert bot.ib.sent[0][1]["image"] == {"link": "https://maltpave.co.zw/a.jpg", "caption": "Driveway"}
assert bot.ib.sent[1][1]["location"]["address"] == "43 Robson Manyika Ave"

# the same message also forwarded by Infobip must not get a second reply
bot.ib.sent.clear()
r = client.post("/webhook?token=tok", json={"results": [{
    "from": CUST, "to": "263790886944", "integrationType": "WHATSAPP", "messageId": "ib-123",
    "contact": {"name": "Tendai"}, "message": {"type": "TEXT", "text": "hi"}}]})
assert r.status_code == 200 and r.json().get("ignored") and not bot.ib.sent
assert client.post("/webhook?token=bad", json={"results": []}).status_code == 401

print("ALL YCLOUD TESTS PASSED")
