# Interview guide (short) - New Dimensional Contracting

## The problem you solved (say this first)
"A 14-person cleaning company in Muharraq. Most customers only ask the price and leave. Staff were driving to jobs the customer had already cancelled, and some customers cancelled because staff were late or unavailable. Emails to 4 mailboxes were sorted by hand. I automated all four."

## Demo order (5 min) - dashboard "Dispatch & Staff" tab
1. *Act as customer*: "How much for AC cleaning?" -> price from the rate card + what is needed to book. (Price-only chats are logged, manager is NOT disturbed.)
2. Send area/day/time, then a location pin -> bot shows a summary and waits for **CONFIRM** (employee is never sent before the customer confirms).
3. "yes confirm" -> staff board shows Ali **on job**; Outbox shows the job + location sent to Ali and the manager notified.
4. *Act as employee* Ali: "LATE 20" -> customer is told. Then customer "cancel" -> Outbox: Ali gets **"Do NOT go"** instantly, board shows Ali free again.
5. Employee "CANT" -> job moves to the next free employee, customer informed.
6. Send a time like 2pm -> refused (working hours 9-1, 3-7).
7. *Email -> Sheet* tab -> sample emails land in separate tabs (AC cleaning / Cleaning / Sofa...), spam ignored.

## Extra questions for this project
- **Why not let the AI quote prices?** A wrong price is a real loss. Prices come from a rate card; AI only understands the message.
- **What if all 14 are busy?** Job is saved as unassigned and the manager gets a "NO FREE STAFF" alert.
- **Limits you know about?** Slots are matched on day text + hour, not real calendar dates; WhatsApp templates are needed for first contact with staff; live WhatsApp/IMAP/Sheet were tested with mocks, not with the company's accounts yet.

# General interview guide


## 60-second pitch
"I built two automation projects for a Bahrain service business. First: a WhatsApp AI lead assistant — a customer writes in English or Arabic, AI understands the request, scores the lead, saves it to Zoho CRM, alerts sales on WhatsApp if it's hot, and replies in the customer's language. Second: a bilingual email drip for new leads that stops automatically when they reply or unsubscribe. It works with Claude, OpenAI or Gemini, and falls back to rules if the AI is down, so the automation never stops."

## Demo order (5 minutes)
1. Dashboard → P1 → "Hot English" → Send. Show: score, reasons (Activity log), alert in Outbox, CRM record.
2. Send the Arabic sample → reply comes in Arabic, asks the next missing detail.
3. Send Spam → no reply. Send Complaint → goes to the manager, not sales.
4. P2 → submit a "both" lead → open Outbox (EN + AR block, RTL) → fast-forward 3 days → mark "replied" → run scheduler: drip stops.

## Questions you will get
- **Why a fallback?** AI/CRM can be down; losing a customer reply is worse than a simpler reply. CRM errors are logged and never block the reply.
- **How do you stop duplicates?** WhatsApp retries webhooks; messages are deduped by `wa_id`; CRM upsert dedupes by phone/email.
- **Security?** Meta HMAC signature check, unsubscribe links are HMAC-signed, AI output is validated (intent/interest whitelists), customer text is treated as data not instructions, HTML escaped in emails.
- **WhatsApp 24-hour rule?** Free-form replies only within 24h of the customer's message; outside that window (e.g. alerts to staff) you need approved templates.
- **Make vs n8n vs Zapier?** n8n: self-host free, code nodes. Make: visual, good free tier. Zapier: biggest app catalogue, costs more at volume. Same logic in all three — see the rebuild guide.
- **What would you improve?** Real templates for WhatsApp, media (voice notes/photos), human hand-over, A/B subject lines, analytics.

## Be honest
Say which parts you tested live (the demo) and which you only unit-tested (Zoho/Meta/Twilio with your own account) — interviewers respect that.
