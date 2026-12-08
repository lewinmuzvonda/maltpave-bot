"""YCloud WhatsApp API client - drop-in replacement for infobip.Infobip.

It exposes the same methods (text, buttons, list, image, location, media) and calls
`on_send(path, to, content, status)` with the same Infobip-style path/content, so the
message log and admin inbox in app.py work unchanged. Inbound YCloud webhook events are
converted to the Infobip `results[]` shape by `to_infobip_result`.

API: POST https://api.ycloud.com/v2/whatsapp/messages/sendDirectly, header X-API-Key,
body {"from", "to", "type", <type>: {...}} using Meta's Cloud API message objects.
"""
from __future__ import annotations

import hashlib
import hmac
import logging

import httpx

log = logging.getLogger("ycloud")

API_BASE = "https://api.ycloud.com"


def e164(n: str) -> str:
    n = (n or "").strip().replace(" ", "")
    return n if n.startswith("+") else f"+{n}"


def to_ycloud(path: str, content: dict) -> tuple[str, dict]:
    """Translate an Infobip-style (path, content) into a YCloud (type, payload)."""
    kind = path.rsplit("/", 1)[-1]
    if kind == "text":
        return "text", {"body": content["text"]}
    if kind == "buttons":
        return "interactive", {
            "type": "button",
            "body": content["body"],
            "action": {"buttons": [{"type": "reply", "reply": {"id": b["id"], "title": b["title"]}}
                                   for b in content["action"]["buttons"]]},
        }
    if kind == "list":
        return "interactive", {
            "type": "list",
            "body": content["body"],
            "action": {"button": content["action"]["title"], "sections": content["action"]["sections"]},
        }
    if kind == "image":
        img = {"link": content["mediaUrl"]}
        if content.get("caption"):
            img["caption"] = content["caption"][:1024]
        return "image", img
    if kind == "location":
        return "location", content
    raise ValueError(f"unsupported message kind {kind}")


class YCloud:
    def __init__(self, api_key: str, sender: str, dry_run: bool = False):
        self.base = API_BASE
        self.sender = sender
        self.dry_run = dry_run
        self.sent: list[tuple[str, dict]] = []  # used by tests / dry-run
        self.on_send = None
        self.client = httpx.AsyncClient(
            base_url=API_BASE + "/v2",
            headers={"X-API-Key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
            timeout=20,
        )

    async def _post(self, path: str, to: str, content: dict):
        kind, payload = to_ycloud(path, content)
        body = {"from": e164(self.sender), "to": e164(to), "type": kind, kind: payload}
        if self.dry_run:
            self.sent.append((path, body))
            log.info("DRY RUN %s -> %s: %s", kind, to, payload)
            self._notify(path, to, content, "dry_run")
            return
        try:
            r = await self.client.post("/whatsapp/messages/sendDirectly", json=body)
        except httpx.HTTPError as e:
            log.error("YCloud send %s failed: %s", kind, e)
            self._notify(path, to, content, "error")
            return
        if r.status_code >= 300:
            log.error("YCloud send %s to %s failed %s: %s", kind, to, r.status_code, r.text[:500])
        self._notify(path, to, content, "sent" if r.status_code < 300 else f"failed {r.status_code}")
        return r

    def _notify(self, path, to, content, status):
        if self.on_send:
            try:
                self.on_send(path, to, content, status)
            except Exception:
                log.exception("on_send hook failed")

    async def media(self, url: str):
        return await self.client.get(url, follow_redirects=True)

    # Same signatures and Infobip-style content as infobip.Infobip
    async def text(self, to, text):
        await self._post("/message/text", to, {"text": text[:4096]})

    async def buttons(self, to, text, btns):
        await self._post("/message/buttons", to, {
            "body": {"text": text[:1024]},
            "action": {"buttons": [{"type": "REPLY", "id": i, "title": t[:20]} for i, t in btns[:3]]},
        })

    async def list(self, to, text, button, sections):
        await self._post("/message/list", to, {
            "body": {"text": text[:1024]},
            "action": {
                "title": button[:20],
                "sections": [{"title": sec["title"][:24],
                              "rows": [{"id": i, "title": t[:24], "description": (desc or "")[:72]}
                                       for i, t, desc in sec["rows"][:10]]}
                             for sec in sections],
            },
        })

    async def image(self, to, url, caption=None):
        content = {"mediaUrl": url}
        if caption:
            content["caption"] = caption[:1024]
        await self._post("/message/image", to, content)

    async def location(self, to, lat, lon, name=None, address=None):
        content = {"latitude": lat, "longitude": lon}
        if name:
            content["name"] = name[:1000]
        if address:
            content["address"] = address[:1000]
        await self._post("/message/location", to, content)


def verify_signature(secret: str, raw_body: bytes, header: str | None) -> bool:
    """Check the YCloud-Signature header: t=<timestamp>,s=<hex HMAC-SHA256 of '<timestamp>.<body>'>."""
    if not secret:
        return True
    if not header:
        return False
    parts = dict(p.strip().split("=", 1) for p in header.split(",") if "=" in p)
    ts, sig = parts.get("t"), parts.get("s")
    if not ts or not sig:
        return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def to_infobip_result(event: dict) -> dict | None:
    """Convert a YCloud `whatsapp.inbound_message.received` event into an Infobip results[] item.

    Returns None for other events (message status updates, template reviews, ...).
    """
    if event.get("type") != "whatsapp.inbound_message.received":
        return None
    m = event.get("whatsappInboundMessage") or {}
    t = (m.get("type") or "").lower()
    if t == "text":
        msg = {"type": "TEXT", "text": (m.get("text") or {}).get("body", "")}
    elif t == "interactive":
        it = m.get("interactive") or {}
        br = it.get("button_reply") or it.get("buttonReply")
        lr = it.get("list_reply") or it.get("listReply")
        if br:
            msg = {"type": "INTERACTIVE_BUTTON_REPLY", "id": br.get("id"), "title": br.get("title", "")}
        elif lr:
            msg = {"type": "INTERACTIVE_LIST_REPLY", "id": lr.get("id"), "title": lr.get("title", "")}
        else:
            msg = {"type": "OTHER", "text": ""}
    elif t == "button":  # quick-reply button on a template
        b = m.get("button") or {}
        msg = {"type": "BUTTON", "payload": b.get("payload"), "text": b.get("text", "")}
    elif t == "location":
        loc = m.get("location") or {}
        msg = {"type": "LOCATION", "latitude": loc.get("latitude"), "longitude": loc.get("longitude"),
               "name": loc.get("name"), "address": loc.get("address")}
    elif t == "image":
        im = m.get("image") or {}
        msg = {"type": "IMAGE", "url": im.get("link"), "caption": im.get("caption", "")}
    else:
        media = m.get(t) if isinstance(m.get(t), dict) else {}
        msg = {"type": (t or "other").upper(), "text": media.get("caption", ""), "url": media.get("link")}
    return {
        "from": (m.get("from") or "").lstrip("+"),
        "to": (m.get("to") or "").lstrip("+"),
        "integrationType": "WHATSAPP",
        "messageId": m.get("wamid") or m.get("id") or event.get("id"),
        "contact": {"name": (m.get("customerProfile") or {}).get("name")},
        "message": msg,
    }
