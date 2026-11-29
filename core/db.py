"""SQLite storage shared by both projects."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (               -- Project 1
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone TEXT UNIQUE NOT NULL, name TEXT, email TEXT, language TEXT DEFAULT 'en',
    intent TEXT, interest TEXT, area TEXT, budget_bhd REAL, urgency TEXT, timeline TEXT,
    summary TEXT, score INTEGER DEFAULT 0, status TEXT DEFAULT 'new', crm_id TEXT,
    alerted INTEGER DEFAULT 0, source TEXT DEFAULT 'WhatsApp', created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, direction TEXT, body TEXT,
    wa_id TEXT UNIQUE, created_at TEXT
);
CREATE TABLE IF NOT EXISTS subscribers (         -- Project 2
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL, name TEXT, language TEXT DEFAULT 'en', interest TEXT, source TEXT,
    status TEXT DEFAULT 'active',                -- active / replied / converted / unsubscribed
    crm_id TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS drip (
    id INTEGER PRIMARY KEY AUTOINCREMENT, subscriber_id INTEGER NOT NULL, step INTEGER, step_name TEXT,
    due_at TEXT, sent_at TEXT, subject TEXT, body TEXT, ai_source TEXT,
    status TEXT DEFAULT 'pending'                -- pending / sent / skipped
);
CREATE TABLE IF NOT EXISTS crm_records (         -- the built-in "CRM" used when CRM_MODE=local
    crm_id TEXT PRIMARY KEY, kind TEXT, payload TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS outbox (              -- every WhatsApp message / email the system sends
    id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT, to_addr TEXT, subject TEXT, body TEXT,
    delivery TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS staff (               -- Project 3: the field employees
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT UNIQUE NOT NULL,
    status TEXT DEFAULT 'free',                  -- free / busy / off (busy/off set by the employee's WhatsApp reply)
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS staff_log (           -- what employees wrote to the business number
    id INTEGER PRIMARY KEY AUTOINCREMENT, staff_id INTEGER, body TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, staff_id INTEGER, service TEXT, area TEXT,
    location TEXT, day_text TEXT, time_text TEXT, slot TEXT, quote TEXT, customer_name TEXT, customer_phone TEXT,
    status TEXT DEFAULT 'assigned',              -- assigned / unassigned / cancelled / done
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS email_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT UNIQUE, mailbox TEXT, from_addr TEXT, subject TEXT,
    category TEXT, sheet_status TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS sheet_rows (          -- mirror of every row sent to the Google Sheet CRM
    id INTEGER PRIMARY KEY AUTOINCREMENT, tab TEXT, row_json TEXT, delivery TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS events (              -- activity log
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, kind TEXT, detail TEXT
);
"""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")      # microseconds: keeps chat order exact


@contextmanager
def conn():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


# columns added after the first release: (table, column, definition)
MIGRATIONS = [("leads", "stage", "TEXT DEFAULT 'enquiry'"), ("leads", "location", "TEXT"),
              ("leads", "pref_time", "TEXT"), ("leads", "quoted_service", "TEXT")]


def init() -> None:
    with conn() as c:
        c.executescript(SCHEMA)
        for table, col, ddl in MIGRATIONS:                       # keeps an older data/portfolio.db working
            have = [r["name"] for r in c.execute(f"PRAGMA table_info({table})").fetchall()]
            if col not in have:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def rows(sql: str, params=()) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def one(sql: str, params=()) -> dict | None:
    r = rows(sql, params)
    return r[0] if r else None


def execute(sql: str, params=()) -> int:
    with conn() as c:
        return c.execute(sql, params).lastrowid


def log_event(kind: str, detail: str) -> None:
    execute("INSERT INTO events (ts, kind, detail) VALUES (?,?,?)", (now(), kind, detail[:500]))


def reset_demo() -> None:
    """Empty every data table (staff stay, all set to free) - a clean slate before a demo."""
    init()
    with conn() as c:
        for t in ("leads", "messages", "jobs", "outbox", "events", "sheet_rows", "email_log", "subscribers",
                  "drip", "crm_records", "staff_log"):
            c.execute(f"DELETE FROM {t}")
        c.execute("UPDATE staff SET status='free'")
        c.execute("DELETE FROM sqlite_sequence WHERE name != 'staff'")
