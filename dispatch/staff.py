"""The field employees: who is free, who is on a job, who is off."""
import json

from core import config, db


def seed() -> None:
    """Load staff.json into the database the first time (later edits happen in the dashboard / by WhatsApp)."""
    db.init()
    if db.one("SELECT 1 FROM staff"):
        return
    for s in json.loads(config.STAFF_PATH.read_text(encoding="utf-8"))["staff"]:
        db.execute("INSERT OR IGNORE INTO staff (name, phone, status, updated_at) VALUES (?,?,?,?)",
                   (s["name"], norm(s["phone"]), "free", db.now()))


def norm(phone: str) -> str:
    return "+" + "".join(ch for ch in phone if ch.isdigit())


def by_phone(phone: str) -> dict | None:
    seed()
    return db.one("SELECT * FROM staff WHERE phone=?", (norm(phone),))


def by_id(staff_id: int | None) -> dict | None:
    return db.one("SELECT * FROM staff WHERE id=?", (staff_id,)) if staff_id else None


def set_status(staff_id: int, status: str) -> None:
    db.execute("UPDATE staff SET status=?, updated_at=? WHERE id=?", (status, db.now(), staff_id))


def board() -> list[dict]:
    """Every employee with a computed state: off | busy | on job | free (+ the job they hold)."""
    seed()
    out = []
    for s in db.rows("SELECT * FROM staff ORDER BY id"):
        job = db.one("SELECT * FROM jobs WHERE staff_id=? AND status='assigned' ORDER BY id DESC", (s["id"],))
        state = "off" if s["status"] == "off" else "busy" if s["status"] == "busy" else "on job" if job else "free"
        out.append({**s, "state": state, "job_id": job["id"] if job else None,
                    "job": f"#{job['id']} {job['service']} · {job['area']} · {job['day_text']} {job['time_text']}" if job else ""})
    return out


def pick_free(slot: str, exclude: tuple = ()) -> dict | None:
    """A free employee with no other job in the same time slot; the least busy one first (fair rotation)."""
    seed()
    best, best_load = None, 10 ** 6
    for s in db.rows("SELECT * FROM staff WHERE status='free' ORDER BY id"):
        if s["id"] in exclude:
            continue
        jobs = db.rows("SELECT slot FROM jobs WHERE staff_id=? AND status='assigned'", (s["id"],))
        if any(j["slot"] == slot for j in jobs):
            continue
        if len(jobs) < best_load:
            best, best_load = s, len(jobs)
    return best
