"""Google Sheet CRM through a tiny Google Apps Script web-app (free, no OAuth, see docs/GOOGLE_SHEET_SETUP.md).
Every row is also mirrored in the local `sheet_rows` table, so the dashboard works offline."""
import json

import httpx

from . import config, db


def _safe(v):
    """Email text goes into a spreadsheet: a cell starting with = + - @ would run as a formula, so force plain text."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v


def append(tab: str, row: dict) -> str:
    """Append one row to a tab (tab is created by the script if missing). Returns local | sent | failed: <why>."""
    delivery = "local"
    if config.SHEETS_WEBHOOK_URL:
        try:
            r = httpx.post(config.SHEETS_WEBHOOK_URL, json={"token": config.SHEETS_TOKEN, "tab": tab, "row": {k: _safe(v) for k, v in row.items()}},
                           timeout=20, follow_redirects=True)      # Apps Script answers with a redirect
            r.raise_for_status()
            if r.headers.get("content-type", "").startswith("application/json") and not r.json().get("ok", True):
                raise RuntimeError(r.json().get("error", "rejected"))
            delivery = "sent"
        except Exception as exc:
            delivery = f"failed: {type(exc).__name__}"
            db.log_event("sheet_error", f"{tab}: {exc}")
    db.execute("INSERT INTO sheet_rows (tab, row_json, delivery, created_at) VALUES (?,?,?,?)",
               (tab, json.dumps(row, ensure_ascii=False), delivery, db.now()))
    return delivery
