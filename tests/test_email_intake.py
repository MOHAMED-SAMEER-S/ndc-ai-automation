import json

import httpx

from core import config, db, sheets
from email_intake import inbox


def test_sample_emails_are_sorted_into_service_tabs():
    res = inbox.process(inbox.sample_items())
    assert res["to_sheet"] == 5 and res["ignored"] == 2
    assert res["by_service"] == {"AC cleaning": 2, "Cleaning": 1, "Sofa and carpet cleaning": 1, "3D design and animation": 1}
    tabs = {r["tab"] for r in db.rows("SELECT tab FROM sheet_rows")}
    assert tabs == {"AC cleaning", "Cleaning", "Sofa and carpet cleaning", "3D design and animation"}


def test_second_run_adds_nothing():
    inbox.process(inbox.sample_items())
    assert inbox.process(inbox.sample_items())["duplicates"] == 7
    assert len(db.rows("SELECT * FROM sheet_rows")) == 5


def test_details_are_extracted_from_the_email():
    inbox.process(inbox.sample_items())
    row = json.loads(db.one("SELECT row_json FROM sheet_rows WHERE tab='AC cleaning' ORDER BY id")["row_json"])
    assert row["phone"] == "+97339123456" and row["area"] == "Muharraq" and "Building 5" in row["location"]
    assert row["follow_up"] == "NEW" and row["email"] == "ahmed@example.com"


def test_noise_and_spam_are_ignored():
    item = {"message_id": "<1>", "mailbox": "x", "from_name": "", "from_addr": "no-reply@shop.com",
            "subject": "AC cleaning offer", "body": "x", "date": ""}
    assert inbox.classify(item, __import__("core.profile", fromlist=["x"]).load()) is None


def test_parse_real_rfc822_message():
    raw = (b"From: Ali Test <ali@test.com>\r\nSubject: =?utf-8?q?AC_cleaning?=\r\nMessage-ID: <abc@test>\r\n"
           b"Date: Mon, 1 Dec 2026 10:00:00 +0300\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nPlease clean my AC in Riffa")
    m = inbox.parse_message(raw, "info")
    assert m["from_addr"] == "ali@test.com" and m["subject"] == "AC cleaning" and "Riffa" in m["body"]
    res = inbox.process([m])
    assert res["by_service"] == {"AC cleaning": 1}


def test_a_broken_mailbox_does_not_stop_the_others(monkeypatch):
    monkeypatch.setattr(config, "MAILBOXES_JSON", json.dumps([{"name": "bad", "user": "x", "password": "y"},
                                                              {"name": "good", "user": "x", "password": "y"}]))

    def fake_fetch(box, days=2):
        if box["name"] == "bad":
            raise ConnectionError("login failed")
        return inbox.sample_items()[:1]
    monkeypatch.setattr(inbox, "fetch_recent", fake_fetch)
    res = inbox.run_daily()
    assert res["mailbox_errors"] == ["bad: ConnectionError"] and res["to_sheet"] == 1 and res["mailboxes"] == 2


def test_sheet_webhook_payload(monkeypatch):
    monkeypatch.setattr(config, "SHEETS_WEBHOOK_URL", "https://script.google.com/macros/s/X/exec")
    monkeypatch.setattr(config, "SHEETS_TOKEN", "tok")
    seen = {}

    def fake_post(url, json=None, **kw):
        seen.update(url=url, body=json, follow=kw.get("follow_redirects"))
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", url))
    monkeypatch.setattr(sheets.httpx, "post", fake_post)
    assert sheets.append("Bookings", {"a": 1}) == "sent"
    assert seen["body"] == {"token": "tok", "tab": "Bookings", "row": {"a": 1}} and seen["follow"] is True


def test_sheet_failure_is_logged_and_mirrored_locally(monkeypatch):
    monkeypatch.setattr(config, "SHEETS_WEBHOOK_URL", "https://script.google.com/macros/s/X/exec")

    def boom(*a, **k):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(sheets.httpx, "post", boom)
    assert sheets.append("Bookings", {"a": 1}).startswith("failed")
    assert db.one("SELECT * FROM sheet_rows") and db.one("SELECT * FROM events WHERE kind='sheet_error'")


def test_formula_injection_from_email_is_neutralised(monkeypatch):
    monkeypatch.setattr(config, "SHEETS_WEBHOOK_URL", "https://script.google.com/macros/s/X/exec")
    seen = {}

    def fake_post(url, json=None, **kw):
        seen.update(body=json)
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", url))
    monkeypatch.setattr(sheets.httpx, "post", fake_post)
    sheets.append("AC cleaning", {"message": "=HYPERLINK(\"http://evil\",\"x\")", "phone": "+97339123456", "n": 5})
    assert seen["body"]["row"]["message"].startswith("'=") and seen["body"]["row"]["phone"] == "'+97339123456"
    assert seen["body"]["row"]["n"] == 5
