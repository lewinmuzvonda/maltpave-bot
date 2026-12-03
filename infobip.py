"""Thin Infobip WhatsApp API client."""
from __future__ import annotations

import logging

import httpx

log = logging.getLogger("infobip")


class Infobip:
    def __init__(self, base_url: str, api_key: str, sender: str, dry_run: bool = False):
        self.base = base_url if base_url.startswith("http") else f"https://{base_url}"
        self.sender = sender
        self.dry_run = dry_run
        self.sent: list[tuple[str, dict]] = []  # used by tests / dry-run
        self.on_send = None
        self.client = httpx.AsyncClient(
            base_url=self.base,
            headers={"Authorization": f"App {api_key}", "Content-Type": "application/json",
                     "Accept": "application/json"},
            timeout=20,
        )

    async def _post(self, path: str, to: str, content: dict):
        body = {"from": self.sender, "to": to, "content": content}
        if self.dry_run:
            self.sent.append((path, body))
            log.info("DRY RUN %s -> %s: %s", path, to, content)
            self._notify(path, to, content, "dry_run")
            return
        try:
            r = await self.client.post(path, json=body)
        except httpx.HTTPError as e:
            log.error("Infobip %s failed: %s", path, e)
            self._notify(path, to, content, "error")
            return
        if r.status_code >= 300:
            log.error("Infobip %s failed %s: %s", path, r.status_code, r.text[:500])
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

    async def text(self, to, text):
        await self._post("/whatsapp/1/message/text", to, {"text": text[:4096]})

    async def buttons(self, to, text, btns):
        await self._post("/whatsapp/1/message/interactive/buttons", to, {
            "body": {"text": text[:1024]},
            "action": {"buttons": [{"type": "REPLY", "id": i, "title": t[:20]} for i, t in btns[:3]]},
        })

    async def list(self, to, text, button, sections):
        await self._post("/whatsapp/1/message/interactive/list", to, {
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
            content["caption"] = caption[:3000]
        await self._post("/whatsapp/1/message/image", to, content)

    async def location(self, to, lat, lon, name=None, address=None):
        content = {"latitude": lat, "longitude": lon}
        if name:
            content["name"] = name[:1000]
        if address:
            content["address"] = address[:1000]
        await self._post("/whatsapp/1/message/location", to, content)


def normalize(result: dict) -> dict:
    """Turn one Infobip inbound `results[]` item into the flow's message dict."""
    m = result.get("message") or {}
    t = (m.get("type") or "").upper()
    if t == "TEXT":
        return {"type": "text", "text": m.get("text", "")}
    if t == "INTERACTIVE_BUTTON_REPLY":
        return {"type": "button", "id": m.get("id"), "text": m.get("title", "")}
    if t == "INTERACTIVE_LIST_REPLY":
        return {"type": "list", "id": m.get("id"), "text": m.get("title", "")}
    if t == "BUTTON":  # quick-reply button on a template message
        return {"type": "button", "id": (m.get("payload") or m.get("text") or "").upper(), "text": m.get("text", "")}
    if t == "LOCATION":
        return {"type": "location", "lat": m.get("latitude"), "lon": m.get("longitude"),
                "name": m.get("name"), "address": m.get("address")}
    if t == "IMAGE":
        return {"type": "image", "url": m.get("url"), "text": m.get("caption", "")}
    return {"type": "other", "text": m.get("text") or m.get("caption") or "", "url": m.get("url")}
