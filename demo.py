"""Offline end-to-end demo of BOTH projects (no keys, no internet needed).
Run:  python demo.py      (uses a throw-away database, your real data is untouched)"""
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from core import config, db

config.DB_PATH = Path(tempfile.mkdtemp()) / "demo.db"
os.environ.setdefault("WA_MODE", "console")
db.init()

from lead_assistant import pipeline          # noqa: E402
from marketing_automation import campaign    # noqa: E402

print("=" * 70, "\nPROJECT 1 - WhatsApp AI Assistant + staff dispatch (New Dimensional Contracting)\n" + "=" * 70)
from dispatch import staff as staffmod          # noqa: E402
from email_intake import inbox                  # noqa: E402

CUSTOMER, ALI = "+97339990001", "+97366000101"   # Ali = employee #1 in staff.json
chat = [
    (CUSTOMER, "Hi, how much for AC cleaning?"),
    (CUSTOMER, "Muharraq, tomorrow at 10am"),
    (CUSTOMER, "location: https://maps.google.com/?q=26.25,50.61"),
    (CUSTOMER, "yes confirm"),                    # -> free employee gets the job, manager is told
    (ALI, "late 20"),                             # employee is late -> customer is told
    (CUSTOMER, "sorry, cancel please"),           # -> employee told at once: do NOT go
    ("+97339990002", "WIN free crypto lottery click here"),
    ("+97339990003", "مرحبا كم سعر تنظيف المكيف؟"),
]
for phone, text in chat:
    print(f"\n{'EMPLOYEE' if phone == ALI else 'CUSTOMER'} {phone}: {text}")
    print("REPLY:", pipeline.handle_incoming(phone, text) or "(no reply)")
print("\nStaff board:", [(s["name"], s["state"]) for s in staffmod.board()][:4], "...")
print("\n" + pipeline.daily_summary())

print("\n" + "=" * 70, "\nDAILY EMAIL CHECK -> Google Sheet tabs\n" + "=" * 70)
print(inbox.process(inbox.sample_items()))

print("\n" + "=" * 70, "\nPROJECT 2 - Bilingual Marketing Automation\n" + "=" * 70)
s = campaign.subscribe("sara@example.com", "Sara", "both", "cleaning")
campaign.subscribe("omar@example.com", "عمر", "ar", "pest_control")
print("\nDay 0:", campaign.run_due())
print("Day 3:", campaign.run_due(datetime.now() + timedelta(days=3)))
campaign.mark(s["id"], "replied")
print("Sara replied -> remaining emails stop. Day 10:", campaign.run_due(datetime.now() + timedelta(days=10)))
print("Funnel:", campaign.funnel())
