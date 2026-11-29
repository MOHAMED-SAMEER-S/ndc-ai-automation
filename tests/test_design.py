from core import config, db
from dispatch import staff as staffmod
from lead_assistant import pipeline

MANAGER = config.MANAGER_PHONE


def say(phone, text):
    return pipeline.handle_incoming(phone, text)


def test_company_name_spelling():
    from core import profile
    assert profile.load()["business_name"] == "New Dimensional Contracting"


def test_design_enquiry_goes_to_design_team_not_to_cleaners():
    r = say("97339990001", "Hi, I need a 3D design and animation for my villa")
    assert "design team" in r and "BHD" not in r                 # no invented price
    assert not db.rows("SELECT * FROM jobs") and all(s["state"] == "free" for s in staffmod.board())
    assert any("DESIGN ENQUIRY" in m["body"] for m in db.rows("SELECT * FROM outbox WHERE to_addr=?", (MANAGER,)))
    assert db.one("SELECT * FROM sheet_rows WHERE tab='Design Enquiries'")


def test_design_manager_alert_only_once_per_customer():
    say("97339990001", "I need 3D animation")
    say("97339990001", "it is for a hotel lobby")
    alerts = [m for m in db.rows("SELECT * FROM outbox WHERE to_addr=?", (MANAGER,)) if "DESIGN ENQUIRY" in m["body"]]
    assert len(alerts) == 1


def test_design_price_question_gets_quote_on_request_not_a_number():
    r = say("97339990001", "how much for 3d design?")
    assert "design team" in r and "BHD" not in r


def test_arabic_design_enquiry():
    assert "فريق التصميم" in say("97339990001", "أحتاج تصميم ثلاثي الأبعاد وانيميشن")


def test_price_menu_lists_design_as_quote_on_request():
    r = say("97339990002", "how much")
    assert "3D design and animation: quote on request" in r and "AC cleaning: from BHD 5" in r


def test_cleaning_still_dispatches_after_design_chat():
    say("97339990001", "I need 3D design")
    say("97339990001", "how much for AC cleaning?")
    say("97339990001", "Muharraq, tomorrow at 10am")
    say("97339990001", "location: https://maps.google.com/?q=1,2")
    assert "confirmed" in say("97339990001", "yes confirm")
