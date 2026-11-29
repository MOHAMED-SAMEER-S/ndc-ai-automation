"""Read the company mailboxes (IMAP) and sort service emails into the Google Sheet CRM.

Run once a day:  python run_daily.py    (Windows Task Scheduler, cron, or n8n calling POST /email/run)
Reads with BODY.PEEK and dedupes by Message-ID, so staff still see their mail as unread."""
import email
import imaplib
import json
import re
from datetime import datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr

from core import config, db, profile, sheets
from lead_assistant.analyzer import SPAM, parse_location

NOISE_SENDERS = ("no-reply", "noreply", "newsletter", "mailer-daemon", "notification", "donotreply")


def mailboxes() -> list[dict]:
    if not config.MAILBOXES_JSON:
        return []
    return json.loads(config.MAILBOXES_JSON)


def _text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                html = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                return re.sub(r"<[^>]+>", " ", html)
        return ""
    body = msg.get_payload(decode=True)
    return body.decode(msg.get_content_charset() or "utf-8", "replace") if body else ""


def parse_message(raw: bytes, mailbox: str) -> dict:
    msg = email.message_from_bytes(raw)
    name, addr = parseaddr(msg.get("From", ""))
    subject = str(make_header(decode_header(msg.get("Subject", ""))))
    return {"message_id": (msg.get("Message-ID") or f"{addr}|{subject}|{msg.get('Date')}").strip(),
            "mailbox": mailbox, "from_name": str(make_header(decode_header(name))) if name else "",
            "from_addr": addr.lower(), "subject": subject, "body": re.sub(r"\s+", " ", _text(msg)).strip(),
            "date": msg.get("Date", "")}


def fetch_recent(box: dict, days: int = 2) -> list[dict]:
    """Messages of the last `days` days from one mailbox (read-only)."""
    since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
    out = []
    with imaplib.IMAP4_SSL(box.get("host", "imap.gmail.com"), int(box.get("port", 993)), timeout=30) as M:
        M.login(box["user"], box["password"])
        M.select("INBOX", readonly=True)
        _, data = M.search(None, "SINCE", since)
        for num in data[0].split()[-200:]:
            _, parts = M.fetch(num, "(BODY.PEEK[])")
            out.append(parse_message(parts[0][1], box.get("name", box["user"])))
    return out


def classify(item: dict, prof: dict) -> str | None:
    """Service key the email is about (cleaning, ac_cleaning, ...) or None = not a service enquiry."""
    if any(n in item["from_addr"] for n in NOISE_SENDERS):
        return None
    text = f"{item['subject']} {item['body']}".lower()
    if profile.has_word(text, SPAM):
        return None
    for s in prof["services"]:                                # services are ordered most-specific first
        if profile.has_word(text, s["keywords"]):
            return s["key"]
    return None


def _details(item: dict, prof: dict) -> dict:
    text = f"{item['subject']} {item['body']}"
    phone = re.search(r"(?:\+?973[\s-]?)?\b([136]\d{3}[\s-]?\d{4})\b", text)
    area = next((a["en"] for a in prof["areas"] if a["en"].lower() in text.lower() or a["ar"] in text), "")
    return {"phone": ("+973" + re.sub(r"\D", "", phone.group(1))) if phone else "", "area": area,
            "location": parse_location(text) or ""}


def process(items: list[dict], prof: dict | None = None) -> dict:
    """Classify, dedupe and write each service email to its own Sheet tab (one tab per service)."""
    db.init()
    prof = prof or profile.load()
    result = {"checked": 0, "new": 0, "to_sheet": 0, "ignored": 0, "duplicates": 0, "by_service": {}}
    for item in items:
        result["checked"] += 1
        if db.one("SELECT 1 FROM email_log WHERE message_id=?", (item["message_id"],)):
            result["duplicates"] += 1
            continue
        result["new"] += 1
        key = classify(item, prof)
        if not key:
            db.execute("INSERT INTO email_log (message_id, mailbox, from_addr, subject, category, sheet_status, created_at) "
                       "VALUES (?,?,?,?,?,?,?)", (item["message_id"], item["mailbox"], item["from_addr"],
                                                  item["subject"][:200], "ignored", "-", db.now()))
            result["ignored"] += 1
            continue
        svc = next(s for s in prof["services"] if s["key"] == key)
        d = _details(item, prof)
        status = sheets.append(svc["label"], {
            "received": item["date"] or db.now(), "mailbox": item["mailbox"], "customer": item["from_name"],
            "email": item["from_addr"], "phone": d["phone"], "area": d["area"], "location": d["location"],
            "subject": item["subject"][:150], "message": item["body"][:400], "follow_up": "NEW"})
        db.execute("INSERT INTO email_log (message_id, mailbox, from_addr, subject, category, sheet_status, created_at) "
                   "VALUES (?,?,?,?,?,?,?)", (item["message_id"], item["mailbox"], item["from_addr"],
                                              item["subject"][:200], key, status, db.now()))
        db.log_event("email_sorted", f"{item['from_addr']} -> {svc['label']} [{status}]")
        result["to_sheet"] += 1
        result["by_service"][svc["label"]] = result["by_service"].get(svc["label"], 0) + 1
    return result


def run_daily() -> dict:
    """Check every configured mailbox. A broken mailbox is reported, never stops the others."""
    items, errors = [], []
    for box in mailboxes():
        try:
            items += fetch_recent(box)
        except Exception as exc:
            errors.append(f"{box.get('name', box.get('user'))}: {type(exc).__name__}")
            db.log_event("mailbox_error", f"{box.get('name')}: {exc}")
    res = process(items)
    res["mailbox_errors"] = errors
    res["mailboxes"] = len(mailboxes())
    return res


SAMPLE_EMAILS = [
    ("info", "Ahmed Khan", "ahmed@example.com", "AC cleaning quote", "Hello, I need 3 AC units cleaned in Muharraq. Call me 3912 3456. Location: Building 5 Road 12 Muharraq"),
    ("info", "Sara Ali", "sara@example.com", "Villa cleaning", "Hi, how much for cleaning a 4 bedroom villa in Riffa next week?"),
    ("sales", "Omar", "omar@example.com", "Sofa cleaning", "I have two sofas and a carpet to clean in Hidd."),
    ("sales", "Deals", "no-reply@promo.com", "50% OFF everything", "Click here to win a free lottery"),
    ("support", "Fatima", "fatima@example.com", "تنظيف مكيفات", "مرحبا أحتاج تنظيف مكيفات في المحرق"),
    ("info", "Layla", "layla@example.com", "3D design for our new villa", "Hello, we need a 3D design and a short walkthrough animation of our villa in Saar."),
    ("admin", "Supplier", "billing@supplier.com", "Invoice 2231", "Please find attached the invoice for last month."),
]


def sample_items() -> list[dict]:
    return [{"message_id": f"<sample-{i}@demo>", "mailbox": mb, "from_name": n, "from_addr": a, "subject": s,
             "body": b, "date": db.now()} for i, (mb, n, a, s, b) in enumerate(SAMPLE_EMAILS)]
