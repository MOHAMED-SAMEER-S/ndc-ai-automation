"""Daily job: read the company mailboxes and sort service emails into the Google Sheet CRM.
Schedule it once a day (Windows Task Scheduler: `python run_daily.py`)."""
from core import db
from email_intake import inbox

if __name__ == "__main__":
    db.init()
    print(inbox.run_daily())
