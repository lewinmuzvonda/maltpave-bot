# Maltpave WhatsApp bot

A small Python service that answers WhatsApp messages sent to Maltpave Services
(+263 79 088 6944) through YCloud (Infobip is still supported via `WA_PROVIDER=infobip`). It follows the flow in the "Maltpave WhatsApp Bot Template" doc:
the welcome menu, services, a quote request, booking a site visit, projects, contact details, handover to a person and a fallback.

## What it does

- **Menu bot.** Customers get WhatsApp lists and buttons. A quote request collects the service, property type, size, location, photos, timing and name, then gives the customer a reference number (MP-1001, MP-1002, …).
- **Leads.** Every quote, site visit and request for a person is saved in SQLite. They're sent to staff on WhatsApp straight away and can be downloaded as CSV from `/leads.csv?token=ADMIN_TOKEN`.
- **Handover to a person.** This account has no Infobip Conversations inbox, so staff work from their own WhatsApp:
  - When a customer asks for a person, or the bot fails to understand them three times, every number in `STAFF_NUMBERS` gets the details.
  - Staff reply by sending the bot number `#2637XXXXXXXX your message`, and the bot passes it on to the customer.
  - `#2637XXXXXXXX end` hands the customer back to the bot.
  - WhatsApp only lets the bot message a staff member who has written to it in the last 24 hours. **Each staff phone should send "hi" to +263 79 088 6944 every morning.**
- **After hours.** Outside Mon–Fri 08:00–17:00 and Sat 08:00–13:00 (Harare time), handover sends the after-hours message instead.
- **Template buttons.** Taps on the quick-reply buttons of the seven approved templates are handled too: Confirm, Reschedule, Accept quote, the feedback buttons, and so on.

## Run the tests

```
pip install -r requirements.txt
python test_bot.py
```

## Deploy (DigitalOcean droplet with Docker)

1. Point a DNS A record, e.g. `bot.maltpave.co.zw`, at the droplet's IP. Put the same name in `Caddyfile`.
2. Copy this folder to the droplet, then `cp .env.example .env` and fill it in (API key, staff numbers, two random tokens).
3. Run `docker compose up -d --build`. Caddy gets an HTTPS certificate automatically.
4. Check that `https://bot.maltpave.co.zw/health` returns `{"ok": true, ...}`.

## Connect it in YCloud

1. In `.env`, set `WA_PROVIDER=ycloud` and `YCLOUD_API_KEY` (YCloud → Developers → API key).
2. **YCloud → Developers → Webhooks → Add Endpoints:**
   - URL: `https://<bot-domain>/ycloud?token=<WEBHOOK_TOKEN>`
   - Event: `whatsapp.inbound_message.received`
   - Optional: copy the endpoint's signing secret into `YCLOUD_WEBHOOK_SECRET` and restart.
3. Run `docker compose up -d --build`, then send "Hi" to +263 79 088 6944. `/health` shows `"provider": "ycloud"`.

## Connect it in Infobip (previous provider)

Set `WA_PROVIDER=infobip`, then:


1. **Developer Tools → API Keys:** create a key with WhatsApp send permission and put it in `.env`.
2. **Developer Tools → Subscriptions Management:** create a subscription:
   - Channel: WhatsApp
   - Event: Inbound message
   - Webhook URL: `https://bot.maltpave.co.zw/webhook?token=<WEBHOOK_TOKEN>`
   - Numbers: 263790886944
3. **Channels and Numbers → Numbers → +263 79 088 6944 → WhatsApp → Inbound configuration:**
   - Forwarding action: **Apply subscription**
   - Untick **Conversations**. This account doesn't have it.
4. Send "Hi" to +263 79 088 6944 from a test phone. On the free trial, only verified numbers get replies. Add funds to go live.

## Editing the wording

All customer-facing text, services and business details are at the top of `flow.py`
(`BUSINESS`, `SERVICES`, `MAIN_MENU_ROWS`). After editing, restart with `docker compose up -d --build`.
