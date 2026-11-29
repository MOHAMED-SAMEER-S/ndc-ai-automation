import json

import pytest

from core import config, db
from dispatch import flow, staff as staffmod
from lead_assistant import analyzer, pipeline

MANAGER = config.MANAGER_PHONE
LOC = "location: https://maps.google.com/?q=26.25,50.61"


def say(phone, text):
    return pipeline.handle_incoming(phone, text)


def sent_to(phone):
    return [m["body"] for m in db.rows("SELECT * FROM outbox WHERE to_addr=? ORDER BY id", (phone,))]


def book(phone, service="AC cleaning", when="tomorrow at 10am", area="Muharraq"):
    say(phone, f"How much for {service}?")
    say(phone, f"{area}, {when}")
    say(phone, LOC)
    return say(phone, "yes confirm")


# ---------- parsing ----------
@pytest.mark.parametrize("text,expected", [
    ("tomorrow at 10am", "10:00"), ("4:30 pm", "16:30"), ("at 3", "15:00"), ("15:00", "15:00"),
    ("the AC is 3 years old, BHD 80", None), ("I have 3 ACs", None), ("at 12 pm", "12:00"), ("الساعة 4 مساء", "16:00")])
def test_parse_time(text, expected):
    assert analyzer.parse_time(text) == expected


def test_parse_location():
    assert analyzer.parse_location("here https://maps.google.com/?q=1,2 thanks") == "https://maps.google.com/?q=1,2"
    assert analyzer.parse_location("Address: Building 5 Road 12") == "Building 5 Road 12"
    assert analyzer.parse_location("hello") is None


def test_working_hours():
    prof = {"working_hours": [["09:00", "13:00"], ["15:00", "19:00"]]}
    assert flow.in_working_hours("09:00", prof) and flow.in_working_hours("12:59", prof) and flow.in_working_hours("18:30", prof)
    assert not flow.in_working_hours("13:00", prof) and not flow.in_working_hours("14:00", prof)
    assert not flow.in_working_hours("19:00", prof) and not flow.in_working_hours("08:00", prof)


# ---------- staff ----------
def test_fourteen_staff_seeded_once():
    staffmod.seed()
    staffmod.seed()
    assert len(db.rows("SELECT * FROM staff")) == 14
    assert all(s["state"] == "free" for s in staffmod.board())


# ---------- price-only ----------
def test_price_quote_comes_from_rate_card_and_is_tracked_once():
    r = say("97339990001", "How much for AC cleaning?")
    assert "from BHD 5 per AC unit" in r and "Working hours: 9am-1pm and 3pm-7pm" in r
    assert db.one("SELECT stage FROM leads")["stage"] == "quoted"
    say("97339990001", "how much for AC cleaning?")
    assert len(db.rows("SELECT * FROM sheet_rows WHERE tab='Price Enquiries'")) == 1
    assert not db.rows("SELECT * FROM jobs")                       # a price enquiry never creates a job
    assert not sent_to(MANAGER)                                    # and never bothers the manager


def test_price_without_service_lists_all_prices():
    r = say("97339990001", "how much")
    assert "AC cleaning" in r and "Deep cleaning" in r and "BHD" in r


def test_arabic_price_quote():
    r = say("97339990001", "كم سعر تنظيف المكيف؟")
    assert "ابتداءً من 5 دنانير" in r and "9" in r and "ص" in r


# ---------- booking ----------
def test_full_booking_flow_assigns_free_employee_and_notifies():
    r = book("97339990001")
    assert "confirmed" in r and "Ali" in r
    job = db.one("SELECT * FROM jobs")
    assert job["status"] == "assigned" and job["day_text"] == "tomorrow" and job["time_text"] == "10:00"
    ali = staffmod.board()[0]
    assert ali["name"] == "Ali" and ali["state"] == "on job"
    msg = sent_to(ali["phone"])[0]
    assert "NEW JOB" in msg and "maps.google.com" in msg and "Muharraq" in msg and "DONE" in msg
    assert any("BOOKING CONFIRMED" in m for m in sent_to(MANAGER))
    assert db.one("SELECT * FROM sheet_rows WHERE tab='Bookings'")


def test_customer_must_confirm_before_any_employee_is_sent():
    say("97339990001", "How much for AC cleaning?")
    say("97339990001", "Muharraq, tomorrow at 10am")
    r = say("97339990001", LOC)
    assert "Reply CONFIRM" in r and not db.rows("SELECT * FROM jobs") and not sent_to(staffmod.board()[0]["phone"])


def test_missing_details_are_asked_together():
    say("97339990001", "How much for AC cleaning?")
    r = say("97339990001", "Muharraq")
    assert "the day" in r and "preferred time" in r and "location pin" in r and "area" not in r.split("still need")[1]


def test_time_outside_working_hours_is_refused():
    say("97339990001", "How much for AC cleaning?")
    r = say("97339990001", "Muharraq, tomorrow at 2pm")
    assert "outside our working hours" in r and "9am-1pm and 3pm-7pm" in r
    r2 = say("97339990001", LOC)
    assert "preferred time" in r2 and not db.rows("SELECT * FROM jobs")   # bad time was cleared, asked again
    say("97339990001", "at 4pm")
    assert "confirmed" in say("97339990001", "confirm")


def test_arabic_booking_flow():
    say("97339990001", "كم سعر تنظيف المكيف؟")
    say("97339990001", "المحرق غدا الساعة 10 صباحا")
    say("97339990001", LOC)
    r = say("97339990001", "نعم تأكيد")
    assert "تم تأكيد الحجز" in r and "Ali" in r


def test_same_slot_goes_to_different_employees_and_15th_is_unassigned():
    for i in range(15):
        book(f"9733999{1000 + i}")
    jobs = db.rows("SELECT * FROM jobs ORDER BY id")
    assert len({j["staff_id"] for j in jobs if j["staff_id"]}) == 14
    assert jobs[-1]["status"] == "unassigned"
    assert any("NO FREE STAFF" in m for m in sent_to(MANAGER))


def test_different_time_slot_can_reuse_the_same_employee():
    book("97339990001", when="tomorrow at 10am")
    book("97339990002", when="tomorrow at 4pm")
    assert all(j["status"] == "assigned" for j in db.rows("SELECT * FROM jobs"))


# ---------- cancel ----------
def test_cancel_reaches_the_employee_immediately_and_frees_them():
    book("97339990001")
    ali = staffmod.board()[0]
    r = say("97339990001", "cancel please")
    assert "cancelled" in r
    msg = sent_to(ali["phone"])[-1]
    assert "CANCELLED" in msg and "Do NOT go" in msg and "Muharraq" in msg
    assert staffmod.board()[0]["state"] == "free"
    assert any("Employee Ali was notified" in m for m in sent_to(MANAGER))
    assert db.one("SELECT * FROM sheet_rows WHERE tab='Cancellations'")
    assert db.one("SELECT status FROM jobs")["status"] == "cancelled"


def test_arabic_cancel():
    book("97339990001")
    assert "تم إلغاء" in say("97339990001", "الغاء الحجز")
    assert "CANCELLED" in sent_to(staffmod.board()[0]["phone"])[-1]


def test_cancel_before_booking_just_closes_the_request():
    say("97339990001", "How much for AC cleaning?")
    assert "cancelled" in say("97339990001", "cancel")
    assert not sent_to(MANAGER)


def test_cancel_with_nothing_to_cancel():
    assert "no active booking" in say("97339990001", "cancel")


def test_can_rebook_after_cancel_and_freed_employee_is_reused():
    book("97339990001")
    say("97339990001", "cancel")
    r = book("97339990002")
    assert "Ali" in r                                              # Ali is free again


def test_confirmed_customer_gets_status_instead_of_a_second_booking():
    book("97339990001")
    assert "confirmed with Ali" in say("97339990001", "yes confirm")
    assert len(db.rows("SELECT * FROM jobs")) == 1


# ---------- employee WhatsApp commands ----------
def test_employee_message_is_not_a_customer_lead():
    ali = staffmod.board()[0]["phone"]
    say(ali, "hello")
    assert not db.rows("SELECT * FROM leads")


def test_done_frees_employee_and_tells_manager():
    book("97339990001")
    ali = staffmod.board()[0]["phone"]
    say(ali, "done")
    assert staffmod.board()[0]["state"] == "free" and db.one("SELECT status FROM jobs")["status"] == "done"
    assert any("DONE" in m for m in sent_to(MANAGER))


def test_late_informs_the_customer():
    book("97339990001")
    say(staffmod.board()[0]["phone"], "late 25")
    assert "25 minutes late" in sent_to("+97339990001")[-1]


def test_cant_reassigns_the_job_and_tells_customer():
    book("97339990001")
    ali = staffmod.board()[0]
    say(ali["phone"], "can't")
    assert staffmod.board()[0]["state"] == "off"
    job = db.one("SELECT * FROM jobs")
    assert job["staff_id"] != ali["id"] and job["status"] == "assigned"
    assert "will come to you" in sent_to("+97339990001")[-1]


def test_busy_and_free_commands():
    ali = staffmod.board()[0]["phone"]
    say(ali, "busy")
    assert staffmod.board()[0]["state"] == "busy"
    r = book("97339990001")
    assert "Hassan" in r                                           # busy Ali was skipped
    say(ali, "free")
    assert staffmod.board()[0]["state"] == "free"


def test_unknown_employee_command_shows_help():
    assert "Commands:" in say(staffmod.board()[0]["phone"], "hmm")
