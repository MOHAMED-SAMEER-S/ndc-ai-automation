from core import db
from dispatch import staff as staffmod
from lead_assistant import pipeline
from streamlit.testing.v1 import AppTest

PAGES = ["Overview", "Live operations", "Staff & jobs", "Enquiries", "Email → Sheet", "Marketing", "Outbox", "System"]


def test_reset_demo_clears_data_but_keeps_staff():
    pipeline.handle_incoming("97339990001", "how much for AC cleaning")
    staffmod.set_status(1, "off")
    db.reset_demo()
    assert not db.rows("SELECT * FROM leads") and not db.rows("SELECT * FROM outbox")
    assert len(db.rows("SELECT * FROM staff")) == 14 and all(s["status"] == "free" for s in db.rows("SELECT * FROM staff"))


def test_timestamps_sort_correctly_inside_one_second():
    a, b = db.now(), db.now()
    assert a <= b and len(a) > 19                                  # microseconds -> chat order is exact


def test_every_dashboard_page_renders_after_the_guided_demo():
    at = AppTest.from_file("../dashboard.py", default_timeout=60).run()
    assert not at.exception
    [b for b in at.sidebar.button if "guided" in b.label][0].click()
    at.run()
    assert not at.exception and at.sidebar.radio[0].value == "Live operations"
    for page in PAGES:
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, (page, [e.value for e in at.exception])
    assert db.rows("SELECT * FROM jobs") and db.rows("SELECT * FROM staff_log")


def test_dashboard_buttons_drive_the_flow():
    at = AppTest.from_file("../dashboard.py", default_timeout=60).run()
    at.sidebar.radio[0].set_value("Live operations").run()
    for label in ("Price", "Day & time", "Location", "Confirm"):
        [b for b in at.button if label in b.label][0].click()
        at.run()
    assert db.one("SELECT status FROM jobs")["status"] == "assigned"
    [b for b in at.button if b.label == "LATE 20"][0].click()
    at.run()
    assert not at.exception
    [b for b in at.button if "Cancel" in b.label][0].click()
    at.run()
    assert db.one("SELECT status FROM jobs")["status"] == "cancelled"


def test_customer_phone_panel_shows_system_notices_like_lateness():
    from dispatch import flow
    at = AppTest.from_file("../dashboard.py", default_timeout=60).run()
    at.sidebar.radio[0].set_value("Live operations").run()
    for label in ("Price", "Day & time", "Location", "Confirm"):
        [b for b in at.button if label in b.label][0].click()
        at.run()
    [b for b in at.button if b.label == "LATE 20"][0].click()
    at.run()
    html_ = " ".join(m.value for m in at.markdown)
    assert "20 minutes late" in html_                           # the employee's delay notice is visible on the customer's phone
    assert html_.count("Booking #1 confirmed") == 1             # and replies are not shown twice


def test_manager_override_shows_working_state_and_job_done_frees_employee():
    at = AppTest.from_file("../dashboard.py", default_timeout=60).run()
    at.sidebar.radio[0].set_value("Live operations").run()
    for label in ("Price", "Day & time", "Location", "Confirm"):
        [b for b in at.button if label in b.label][0].click()
        at.run()
    job = db.one("SELECT * FROM jobs")
    assert job["status"] == "assigned"
    worker = staffmod.by_id(job["staff_id"])
    at.sidebar.radio[0].set_value("Staff & jobs").run()
    assert not at.exception
    at.selectbox(key="ov_who").set_value(worker["name"]).run()
    assert any("is working now" in i.value for i in at.info)            # the manager sees the employee is on a job
    [b for b in at.button if b.key == "ov_done"][0].click()
    at.run()
    assert db.one("SELECT status FROM jobs")["status"] == "done"
    assert staffmod.board()[worker["id"] - 1]["state"] == "free"
    assert any("is free" in s.value for s in at.success)


def test_manager_override_off_hands_job_to_next_free_employee():
    at = AppTest.from_file("../dashboard.py", default_timeout=60).run()
    at.sidebar.radio[0].set_value("Live operations").run()
    for label in ("Price", "Day & time", "Location", "Confirm"):
        [b for b in at.button if label in b.label][0].click()
        at.run()
    first = db.one("SELECT staff_id FROM jobs")["staff_id"]
    at.sidebar.radio[0].set_value("Staff & jobs").run()
    at.selectbox(key="ov_who").set_value(staffmod.by_id(first)["name"]).run()
    [b for b in at.button if b.key == "ov_off"][0].click()
    at.run()
    assert not at.exception
    now = db.one("SELECT staff_id, status FROM jobs")
    assert now["status"] == "assigned" and now["staff_id"] != first
    assert staffmod.by_id(first)["status"] == "off"
