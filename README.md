# AI Automation Portfolio — New Dimensional Contracting edition

Cleaning company in Muharraq, Bahrain · 14 field staff · built for an "AI Agents & Business Automation" role.
Everything runs **offline with no keys** (mock AI, console WhatsApp/email, local CRM, local "sheet"). Add keys later to go live.

## What the company asked for → what is built

| Company need | Feature | Where |
|---|---|---|
| Most customers only ask the **price**, then contact details | Bot answers from the **rate card** (never from AI), collects area / day / time / 📍 location. Price-only chats are tracked separately (stage `quoted`) and written to a **Price Enquiries** sheet tab — they never bother the manager | `dispatch/flow.py`, `business_profile.json` |
| Customer books | Customer must reply **CONFIRM** → a **free employee** gets the job + location pin on WhatsApp, the **manager** gets a notification, row goes to the **Bookings** tab | `dispatch/flow.py` |
| Customer **cancels** → employee wastes a trip | **CANCEL** (English or Arabic) → the assigned employee gets *"Do NOT go"* at once and is freed; manager notified; **Cancellations** tab | `dispatch/flow.py` |
| Staff sometimes busy / late / unavailable | Each of the 14 has a status. Employee replies **DONE**, **LATE 20** (customer is told), **CANT** (job moves to another free employee, customer told), **BUSY**, **FREE** | `dispatch/flow.py` |
| Working hours 9–1 and 3–7 | A time outside them is refused with the hours | `business_profile.json` |
| Daily email check of 4 mailboxes → cleaning emails into their own sheet | `run_daily.py` reads the mailboxes (IMAP, read-only), sorts each service enquiry to its **own Google Sheet tab** (AC cleaning / Cleaning / …), ignores spam and invoices | `email_intake/inbox.py`, `docs/GOOGLE_SHEET_SETUP.md` |

Plus from the earlier JD portfolio: Arabic + English replies, lead scoring, Zoho CRM sync, bilingual email drip (Project 2), n8n skeleton workflows.

## Run it (Windows)
1. Install Python 3.11+ (tick "Add to PATH").  2. Double-click **START_HERE.bat** (first run installs packages once; later runs start in seconds. Run `START_HERE.bat test` to also run the tests).
3. In the dashboard sidebar click **▶ Run guided demo**: it resets the data and plays the whole story (price → booking → confirm → employee late → cancel → Arabic customer → 3D design enquiry → 6 emails sorted), then opens **Live operations** showing three phones side by side: the customer's, the employee's and the manager's.
4. Then try it yourself in **Live operations**: quick buttons for the customer (Price, Day & time, Location, Confirm, Cancel) and for the employee (DONE, LATE 20, CANT, BUSY, FREE).
5. **Reset all data** is on the System page (also shows the go-live checklist).

Command line: `python demo.py` · `python -m pytest` (90 tests) · `streamlit run dashboard.py` · `uvicorn server:app --port 8000` (API docs at /docs) · `python run_daily.py`.

## Before a REAL customer uses it (important)
- **`business_profile.json` prices are SAMPLE prices** (the dashboard shows a warning). Put New Dimensional's real rate card there.
- **`staff.json` has 14 SAMPLE employees** with dummy numbers (+973 6600 01xx). Put the real names and WhatsApp numbers.
- Set `MANAGER_PHONE` in `.env` (gets every booking / cancel / "no free staff" message).
- Free-slot logic is simple: an employee is skipped if busy/off or already has a job at the same *day text + hour*. It does not know real calendar dates (e.g. "tomorrow" vs "Sunday" are different slots).

## Go live (all optional, set in `.env`, copy from `.env.example`)
- **AI**: `LLM_PROVIDER=anthropic` + key, or `openai` + `OPENAI_BASE_URL` (Gemini / Groq free tiers). AI only helps *understand* messages; prices and booking decisions never come from the AI.
- **WhatsApp**: `docs/WHATSAPP_SETUP.md` · **Google Sheet + mailboxes**: `docs/GOOGLE_SHEET_SETUP.md` · **Zoho CRM**: `docs/ZOHO_SETUP.md`

## Honest status
- **Tested here** (90 automated tests + live server check + dashboard run): quote / booking / confirm / cancel / staff commands / reassignment / 14-staff capacity / working hours / Arabic flow, email sorting + dedupe + RFC822 parsing, Sheet webhook request shape (mock), Meta + Twilio webhooks, Zoho request shape (mock), drip campaign.
- **NOT tested live**: real WhatsApp sending (Meta/Twilio), real IMAP login to the 4 mailboxes, the Google Apps Script, Zoho, a real LLM key, importing the n8n JSON. The code fails safe (logged, never crashes) but verify each once with your own accounts.
- WhatsApp rule: free-form messages to staff/customers only work within 24 h of their last message; the first message to an employee who has not written to the business needs an approved **template** (Meta) or sandbox join (Twilio).
- The n8n files are skeletons (CRM/WhatsApp/email nodes are placeholders).

## JD requirement → where it is covered

| JD asks for | Where |
|---|---|
| Practical AI agents + live business integrations | `lead_assistant/pipeline.py`, `marketing_automation/campaign.py`, `core/ai.py` (Claude / OpenAI / Gemini / Groq + safe fallback) |
| n8n / Make / Power Automate / Zapier | `n8n/*.json` skeleton workflows (see honesty note) + `docs/REBUILD_IN_MAKE_ZAPIER_POWERAUTOMATE.md` |
| Python / JavaScript, APIs, webhooks, JSON | FastAPI webhooks in `server.py` (Meta verify + HMAC signature, Twilio TwiML), JS code nodes in n8n JSON |
| CRM, marketing, sales automation | `core/crm.py` (Zoho CRM + local), lead scoring, drip campaign, funnel |
| English + Arabic content | Arabic NLP in the analyzer, Arabic replies, RTL emails, bilingual mode |
| Zoho / Google Workspace / M365 / WhatsApp Business | `ZohoCRM` upsert (OAuth refresh token), SMTP (Gmail/M365 app password), Meta WhatsApp Cloud API + Twilio sandbox |
