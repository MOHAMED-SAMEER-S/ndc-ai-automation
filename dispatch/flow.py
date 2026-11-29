"""Booking + dispatch logic on top of the WhatsApp lead assistant (New Dimensional Contracting).

Customer side : price enquiry -> quote -> details (service, area, day, time, location) -> CONFIRM -> job
Employee side : free employee gets the job + location; CANCEL by the customer reaches the employee at once;
                employees reply DONE / LATE 20 / CANT from their own WhatsApp.

Prices always come from the rate card in business_profile.json - never from the AI."""
import re

from core import config, db, notify, sheets

from . import staff as staffmod

FIELD_ORDER = ["interest", "area", "timeline", "pref_time", "location"]

# ---------------------------------------------------------------- texts
ASK = {
    "interest": ("the service you need", "الخدمة المطلوبة"),
    "area": ("your area (e.g. Muharraq)", "منطقتك (مثال: المحرق)"),
    "timeline": ("the day (today, tomorrow, or a date)", "اليوم (اليوم، غداً، أو تاريخ)"),
    "pref_time": ("your preferred time", "الوقت المناسب لك"),
    "location": ("your location pin on WhatsApp 📍", "موقعك على الخريطة عبر واتساب 📍"),
}


def hours_text(prof: dict, ar: bool = False) -> str:
    def f(h):
        hh, mm = h.split(":")
        n = int(hh)
        return f"{n % 12 or 12}{'' if mm == '00' else ':' + mm}{('ص' if n < 12 else 'م') if ar else ('am' if n < 12 else 'pm')}"
    return (" و " if ar else " and ").join(f"{f(a)}-{f(b)}" for a, b in prof.get("working_hours", [["09:00", "13:00"], ["15:00", "19:00"]]))


def in_working_hours(hhmm: str, prof: dict) -> bool:
    for a, b in prof.get("working_hours", [["09:00", "13:00"], ["15:00", "19:00"]]):
        if a <= hhmm < b:
            return True
    return False


def _svc(prof: dict, key: str | None) -> dict | None:
    return next((s for s in prof["services"] if s["key"] == key), None)


def _label(prof, key, ar):
    s = _svc(prof, key)
    return (s["label_ar"] if ar else s["label"]) if s else ("الخدمة" if ar else "the service")


def _price(prof, key, ar):
    s = _svc(prof, key)
    return (s.get("price_ar") if ar else s.get("price_en")) if s else None


def missing_fields(lead: dict) -> list[str]:
    return [f for f in FIELD_ORDER if not lead.get(f)]


def _ask_list(missing: list[str], ar: bool) -> str:
    return "\n".join("• " + ASK[f][1 if ar else 0] for f in missing)


def _price_menu(prof: dict, ar: bool) -> str:
    lines = []
    for s in prof["services"]:
        p = s.get("price_ar" if ar else "price_en")
        lines.append(f"• {s['label_ar' if ar else 'label']}: {p}" if p else
                     f"• {s['label_ar' if ar else 'label']}: {'حسب المشروع' if ar else 'quote on request'}")
    return "\n".join(lines)


def _first_name(name: str | None) -> str:
    return (name or "").split()[0] if name else ""


# ---------------------------------------------------------------- helpers
def active_job(lead_id: int) -> dict | None:
    return db.one("SELECT * FROM jobs WHERE lead_id=? AND status IN ('assigned','unassigned') ORDER BY id DESC",
                  (lead_id,))


def _set(lead: dict, **cols) -> None:
    lead.update(cols)
    db.execute(f"UPDATE leads SET {', '.join(c + '=?' for c in cols)}, updated_at=? WHERE id=?",
               (*cols.values(), db.now(), lead["id"]))


def _customer_name(lead: dict) -> str:
    return lead.get("name") or lead["phone"]


def _job_text(job: dict) -> str:
    who = (job["customer_phone"] if job["customer_name"] == job["customer_phone"]
           else f"{job['customer_name']} ({job['customer_phone']})")
    return (f"#{job['id']} {job['service']} | {job['area']} | {job['day_text']} {job['time_text']}\n"
            f"Customer: {who}\nLocation: {job['location']}")


def _notify_manager(text: str) -> None:
    notify.send_whatsapp(config.MANAGER_PHONE, text)


# ---------------------------------------------------------------- customer messages
def process(lead: dict, info: dict, text: str, prof: dict) -> str | None:
    """Returns the customer reply, or None to let the normal assistant answer (greetings, complaints, small talk)."""
    staffmod.seed()
    ar = lead.get("language") == "ar"
    intent = lead["intent"]
    if intent in ("spam", "complaint", "support"):
        return None
    job = active_job(lead["id"])
    if intent == "cancel":
        return _cancel(lead, job, prof, ar)
    svc = _svc(prof, lead.get("interest"))
    if svc and svc.get("dispatch") is False:                  # design / 3D / animation: a project, not a field visit
        return _design(lead, text, prof, ar)
    if job:
        if intent == "pricing":
            return _quote(lead, prof, ar)
        who = staffmod.by_id(job["staff_id"])
        if job["status"] == "unassigned" or not who:
            return ("حجزك مسجل وسنؤكد الموظف قريباً. للإلغاء اكتب: إلغاء" if ar else
                    "Your booking is received and we are confirming a team member shortly. To cancel, reply CANCEL.")
        return (f"حجزك #{job['id']} مؤكد، الموظف {who['name']}. للإلغاء اكتب: إلغاء" if ar else
                f"Your booking #{job['id']} is confirmed with {who['name']}. To cancel, reply CANCEL.")

    if lead.get("stage") in ("cancelled", "done"):
        _set(lead, stage="enquiry")
    in_booking = (lead.get("stage") in ("quoted", "details") or intent in ("booking", "confirm")
                  or bool(lead.get("pref_time") and lead.get("area")))      # customer already gives booking details

    if intent == "pricing":
        return _quote(lead, prof, ar)
    if not in_booking:
        if intent == "inquiry" and lead.get("interest"):
            return _quote(lead, prof, ar)
        return None
    return _booking_step(lead, intent, prof, ar)


def _design(lead: dict, text: str, prof: dict, ar: bool) -> str:
    """Design, 3D and animation enquiries need a quote from the design team - no employee is dispatched."""
    label = _label(prof, lead["interest"], ar)
    if lead.get("stage") != "design":
        _set(lead, stage="design")
        sheets.append("Design Enquiries", {"date": db.now(), "name": lead.get("name") or "", "phone": lead["phone"],
                                           "service": _label(prof, lead["interest"], False), "message": text[:300],
                                           "status": "NEW"})
        _notify_manager(f"🎨 DESIGN ENQUIRY ({_label(prof, lead['interest'], False)})\n"
                        f"{_customer_name(lead)}{'' if _customer_name(lead) == lead['phone'] else ' (' + lead['phone'] + ')'}\n"
                        f"\"{text[:200]}\"\nPlease contact them with a quote.")
        db.log_event("design_enquiry", f"{lead['phone']} {lead['interest']}")
        return (f"شكراً لاهتمامك بـ {label}! يعتمد السعر على المشروع. سيتواصل معك فريق التصميم قريباً. "
                f"يمكنك إرسال التفاصيل أو أمثلة تعجبك هنا." if ar else
                f"Thank you for your interest in {label}! The price depends on the project, so our design team will "
                f"contact you shortly. Feel free to send details or reference examples here.")
    return ("تم استلام رسالتك وسيتواصل معك فريق التصميم قريباً." if ar else
            "Noted - our design team has your details and will contact you shortly.")


def _quote(lead: dict, prof: dict, ar: bool) -> str:
    key = lead.get("interest")
    missing = missing_fields(lead)
    if not key:
        reply = (("هذه أسعارنا:\n" + _price_menu(prof, True) + "\n\nأي خدمة تحتاج؟") if ar else
                 ("Our prices:\n" + _price_menu(prof, False) + "\n\nWhich service do you need?"))
        return reply
    price = _price(prof, key, ar)
    label = _label(prof, key, ar)
    if lead.get("stage") in (None, "enquiry", "cancelled", "done"):
        _set(lead, stage="quoted")
    if lead.get("quoted_service") != key:                     # first price quote for this service -> Sheet CRM
        _set(lead, quoted_service=key)
        sheets.append("Price Enquiries", {"date": db.now(), "name": lead.get("name") or "", "phone": lead["phone"],
                                          "service": _label(prof, key, False), "quoted_price": _price(prof, key, False) or "",
                                          "area": lead.get("area") or "", "status": "price only"})
    head = (f"{label}: {price}." if price else
            ("سيرسل فريقنا السعر الدقيق بعد معرفة التفاصيل." if ar else "Our team will confirm the exact price once we know the details."))
    if not missing:
        tail = "اكتب «تأكيد» لتأكيد الحجز." if ar else "Reply CONFIRM to book."
    else:
        tail = (f"للحجز أرسل:\n{_ask_list(missing, True)}\nساعات العمل: {hours_text(prof, True)}" if ar else
                f"To book, please send:\n{_ask_list(missing, False)}\nWorking hours: {hours_text(prof)}")
    return f"{head}\n\n{tail}"


def _booking_step(lead: dict, intent: str, prof: dict, ar: bool) -> str:
    if lead.get("stage") != "details":
        _set(lead, stage="details")
    if lead.get("pref_time") and not in_working_hours(lead["pref_time"], prof):
        bad = lead["pref_time"]
        _set(lead, pref_time=None)
        return (f"عذراً، الساعة {bad} خارج ساعات العمل ({hours_text(prof, True)}). اختر وقتاً ضمنها." if ar else
                f"Sorry, {bad} is outside our working hours ({hours_text(prof)}). Please choose a time within them.")
    missing = missing_fields(lead)
    if missing:
        return ((f"شكراً! ما زلت أحتاج:\n{_ask_list(missing, True)}") if ar else
                (f"Thank you! I still need:\n{_ask_list(missing, False)}"))
    if intent != "confirm":
        summary = _summary(lead, prof, ar)
        return (f"{summary}\n\nاكتب «تأكيد» لتأكيد الحجز." if ar else f"{summary}\n\nReply CONFIRM to book.")
    return _create_job(lead, prof, ar)


def _summary(lead: dict, prof: dict, ar: bool) -> str:
    key = lead["interest"]
    price = _price(prof, key, ar) or ("يؤكد الفريق السعر" if ar else "price confirmed by our team")
    if ar:
        return (f"ملخص الحجز:\n• الخدمة: {_label(prof, key, True)} ({price})\n• المنطقة: {lead['area']}\n"
                f"• الموعد: {lead['timeline']} {lead['pref_time']}")
    return (f"Booking summary:\n• Service: {_label(prof, key, False)} ({price})\n• Area: {lead['area']}\n"
            f"• When: {lead['timeline']} {lead['pref_time']}")


def _slot(day: str, hhmm: str) -> str:
    return f"{day.lower()}|{hhmm[:2]}"


def _create_job(lead: dict, prof: dict, ar: bool) -> str:
    key = lead["interest"]
    slot = _slot(lead["timeline"], lead["pref_time"])
    job_id = db.execute(
        "INSERT INTO jobs (lead_id, service, area, location, day_text, time_text, slot, quote, customer_name, "
        "customer_phone, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (lead["id"], _label(prof, key, False), lead["area"], lead["location"], lead["timeline"], lead["pref_time"],
         slot, _price(prof, key, False), _customer_name(lead), lead["phone"], "unassigned", db.now(), db.now()))
    _set(lead, stage="confirmed")
    db.log_event("job_created", f"#{job_id} {lead['phone']} {key} {lead['area']} {lead['timeline']} {lead['pref_time']}")
    worker = _assign(job_id, exclude=())
    job = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    sheets.append("Bookings", {"date": db.now(), "job_id": job_id, "customer": job["customer_name"], "phone": job["customer_phone"],
                               "service": job["service"], "area": job["area"], "day": job["day_text"], "time": job["time_text"],
                               "location": job["location"], "staff": worker["name"] if worker else "UNASSIGNED",
                               "status": "assigned" if worker else "unassigned"})
    if worker:
        return (f"تم تأكيد الحجز #{job_id} ✅ سيحضر {worker['name']} في {job['day_text']} الساعة {job['time_text']}. "
                f"للإلغاء اكتب: إلغاء" if ar else
                f"Booking #{job_id} confirmed ✅ {worker['name']} will come {job['day_text']} at {job['time_text']}. "
                f"To cancel, reply CANCEL.")
    return ("استلمنا حجزك #%d وسنؤكد الموظف قريباً جداً." % job_id if ar else
            f"We received your booking #{job_id}. A manager is assigning a team member and will confirm very shortly.")


def _assign(job_id: int, exclude: tuple) -> dict | None:
    job = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    worker = staffmod.pick_free(job["slot"], exclude)
    if not worker:
        db.execute("UPDATE jobs SET staff_id=NULL, status='unassigned', updated_at=? WHERE id=?", (db.now(), job_id))
        _notify_manager(f"⚠️ NO FREE STAFF for job\n{_job_text(job)}\nPlease assign manually.")
        db.log_event("job_unassigned", f"#{job_id}")
        return None
    db.execute("UPDATE jobs SET staff_id=?, status='assigned', updated_at=? WHERE id=?", (worker["id"], db.now(), job_id))
    notify.send_whatsapp(worker["phone"],
                         f"NEW JOB {_job_text(job)}\nQuote: {job['quote'] or 'n/a'}\n"
                         f"Reply DONE when finished, LATE 20 if delayed, CANT if you cannot go.")
    _notify_manager(f"✅ BOOKING CONFIRMED\n{_job_text(job)}\nAssigned to: {worker['name']}")
    db.log_event("job_assigned", f"#{job_id} -> {worker['name']}")
    return worker


def _cancel(lead: dict, job: dict | None, prof: dict, ar: bool) -> str:
    if not job:
        if lead.get("stage") in ("quoted", "details"):
            _set(lead, stage="cancelled")
            return ("تم إلغاء طلبك. تواصل معنا في أي وقت." if ar else "No problem, your request is cancelled. Message us any time.")
        return ("لا يوجد حجز نشط لإلغائه." if ar else "You have no active booking to cancel.")
    worker = staffmod.by_id(job["staff_id"])
    db.execute("UPDATE jobs SET status='cancelled', updated_at=? WHERE id=?", (db.now(), job["id"]))
    _set(lead, stage="cancelled")
    if worker:                                                 # the whole point: the employee hears it BEFORE leaving
        notify.send_whatsapp(worker["phone"],
                             f"❌ JOB #{job['id']} CANCELLED by the customer.\nDo NOT go to {job['area']} "
                             f"({job['day_text']} {job['time_text']}). You are free for the next job.")
    _notify_manager(f"❌ CANCELLED #{job['id']} {job['customer_name']} ({job['service']}, {job['area']}). "
                    f"{('Employee ' + worker['name'] + ' was notified.') if worker else 'No employee was assigned.'}")
    sheets.append("Cancellations", {"date": db.now(), "job_id": job["id"], "customer": job["customer_name"],
                                    "phone": job["customer_phone"], "service": job["service"], "area": job["area"],
                                    "staff": worker["name"] if worker else ""})
    db.log_event("job_cancelled", f"#{job['id']} staff notified: {worker['name'] if worker else 'none'}")
    return (f"تم إلغاء الحجز #{job['id']}. تم إبلاغ الموظف." if ar else
            f"Booking #{job['id']} is cancelled and our team member has been told. Message us any time to rebook.")


# ---------------------------------------------------------------- employee messages
def staff_command(worker: dict, text: str) -> str:
    """An employee wrote from their own WhatsApp. Returns (and sends) the answer to the employee."""
    t = text.strip().lower()
    db.execute("INSERT INTO staff_log (staff_id, body, created_at) VALUES (?,?,?)", (worker["id"], text[:300], db.now()))
    job = db.one("SELECT * FROM jobs WHERE staff_id=? AND status='assigned' ORDER BY id DESC", (worker["id"],))
    reply = None
    if re.match(r"^(done|finished|completed|complete|تم|خلص)\b", t):
        if not job:
            reply = "You have no active job."
        else:
            db.execute("UPDATE jobs SET status='done', updated_at=? WHERE id=?", (db.now(), job["id"]))
            db.execute("UPDATE leads SET stage='done' WHERE id=?", (job["lead_id"],))
            staffmod.set_status(worker["id"], "free")
            _notify_manager(f"✔ DONE #{job['id']} by {worker['name']} ({job['service']}, {job['area']}).")
            db.log_event("job_done", f"#{job['id']} {worker['name']}")
            reply = f"Thanks {worker['name']}, job #{job['id']} marked done. You are free."
    elif re.match(r"^(late|delay|delayed|متأخر|تأخر)", t):
        if not job:
            reply = "You have no active job."
        else:
            m = re.search(r"(\d{1,3})", t)
            mins = int(m.group(1)) if m else 15
            cust = db.one("SELECT language FROM leads WHERE id=?", (job["lead_id"],)) or {}
            ar = cust.get("language") == "ar"
            notify.send_whatsapp(job["customer_phone"],
                                 (f"نعتذر، الموظف {worker['name']} سيتأخر حوالي {mins} دقيقة." if ar else
                                  f"Sorry, {worker['name']} is running about {mins} minutes late. Thank you for your patience."))
            _notify_manager(f"⏱ LATE #{job['id']}: {worker['name']} ~{mins} min. Customer was informed.")
            db.log_event("job_late", f"#{job['id']} {worker['name']} {mins}min")
            reply = f"Noted. The customer was told you are ~{mins} minutes late."
    elif re.match(r"^(cant|can't|cannot|can not|unavailable|sick|off|مو قادر|ما اقدر)", t):
        staffmod.set_status(worker["id"], "off")
        reply = "OK, you are marked OFF (not available)."
        if job:
            new = _assign(job["id"], exclude=(worker["id"],))
            job = db.one("SELECT * FROM jobs WHERE id=?", (job["id"],))
            cust = db.one("SELECT language FROM leads WHERE id=?", (job["lead_id"],)) or {}
            if new:
                notify.send_whatsapp(job["customer_phone"],
                                     (f"تم تغيير الموظف، سيحضر {new['name']} في الموعد نفسه." if cust.get("language") == "ar" else
                                      f"A small change: {new['name']} will come to you at the same time."))
                reply += f" Job #{job['id']} was given to {new['name']}."
            else:
                reply += f" Job #{job['id']} could not be reassigned - the manager was alerted."
    elif re.match(r"^(busy)\b", t):
        staffmod.set_status(worker["id"], "busy")
        reply = "OK, you are marked BUSY. Reply FREE when available."
    elif re.match(r"^(free|available|back|متاح)\b", t):
        staffmod.set_status(worker["id"], "free")
        reply = "OK, you are marked FREE."
    else:
        reply = "Commands: DONE · LATE 20 · CANT · BUSY · FREE"
    notify.send_whatsapp(worker["phone"], reply)
    return reply
