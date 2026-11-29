"""Operations control room.  Run:  streamlit run dashboard.py

Sidebar navigation: only the selected page is computed (faster than rendering every tab on every click)."""
import base64
import html
import json
from pathlib import Path
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from core import config, db
from core import profile as profmod
from dispatch import flow
from dispatch import staff as staffmod
from email_intake import inbox
from lead_assistant import pipeline
from marketing_automation import campaign

PROF = profmod.load()
st.set_page_config(page_title=f"{PROF['business_name']} · Operations", page_icon="🏗️", layout="wide",
                   initial_sidebar_state="expanded")
db.init()
staffmod.seed()

PAGES = ["Overview", "Live operations", "Staff & jobs", "Enquiries", "Email → Sheet", "Marketing", "Outbox", "System"]
ICON = {"Overview": "▦", "Live operations": "◉", "Staff & jobs": "☰", "Enquiries": "✉", "Email → Sheet": "⇢",
        "Marketing": "✦", "Outbox": "⇪", "System": "⚙"}

# ------------------------------------------------------------------ company logo (assets/ndc_logo.png)
def _logo_uri() -> str:
    f = Path(__file__).parent / "assets" / "ndc_logo.png"
    try:
        return "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()
    except OSError:
        return ""


LOGO = _logo_uri()

# ------------------------------------------------------------------ design tokens (validated default palette)
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
:root{--surface:#ffffff;--page:#f2fbfa;--ink:#0d2b33;--ink2:#4f6b73;--hair:#dcecea;--navy:#ffffff;--navy2:#e8f6f5;
--accent:#0e9f9a;--accent2:#e0f7f4;--good:#0aac23;--good-ink:#067a1b;--warn:#fbb315;--crit:#dc3c3d;
--shadow:0 1px 2px rgba(13,43,51,.04),0 8px 22px rgba(14,159,154,.09)}
.stApp,.stApp p,.stApp label,.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp li,.stApp button,.stApp input,.stApp textarea,
.stApp [data-baseweb="select"] *,.stApp [data-baseweb="tab"]{font-family:"Inter","Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}
[data-testid="stAppViewContainer"]{background:var(--page)}
.block-container{padding-top:3.6rem;max-width:1280px}
[data-testid="stHeader"]{background:transparent}
[data-testid="stToolbarActions"],[data-testid="stAppDeployButton"],[data-testid="stDeployButton"],[data-testid="stMainMenu"]{display:none!important}
h1,h2,h3,h4,h5{color:var(--ink);letter-spacing:-.015em}
h5{font-size:1.02rem!important;font-weight:650!important;margin-top:.4rem}
/* sidebar controls: small icon-only hide button; labelled Menu pill when the sidebar is hidden */
[data-testid="stSidebarCollapseButton"]{opacity:1!important;visibility:visible!important}
[data-testid="stSidebarCollapseButton"] button{background:var(--navy2)!important;border-radius:9px!important}
[data-testid="stSidebarCollapseButton"] button *{color:var(--ink)!important}
[data-testid="stExpandSidebarButton"]{display:flex!important;visibility:visible!important;position:fixed!important;top:12px;left:14px;
 z-index:999995;align-items:center;gap:6px;background:var(--accent)!important;color:#fff!important;border-radius:999px!important;
 padding:7px 16px 7px 12px!important;width:auto!important;height:auto!important;box-shadow:0 6px 16px rgba(14,159,154,.35)}
[data-testid="stExpandSidebarButton"] *{color:#fff!important}
[data-testid="stExpandSidebarButton"]::after{content:"Menu";font-size:13px;font-weight:600;color:#fff}
/* top-right brand chip */
.ndc-top{position:fixed;top:10px;right:20px;z-index:999990;display:flex;align-items:center;gap:10px;
 background:#fff;border:1px solid var(--hair);border-radius:999px;padding:4px 16px 4px 4px;box-shadow:var(--shadow)}
.ndc-top img{width:38px;height:38px;border-radius:50%;display:block}
.ndc-top b{font-size:13px;color:var(--ink);line-height:1.15;display:block;font-weight:650}
.ndc-top span{font-size:11px;color:var(--ink2)}
@media (max-width:760px){.ndc-top b,.ndc-top span{display:none}.ndc-top{padding:4px}}
/* sidebar */
section[data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--hair)}
section[data-testid="stSidebar"] *{color:#41566b}
section[data-testid="stSidebar"] hr{border-color:var(--hair);margin:.9rem 0}
.brand{display:flex;gap:12px;align-items:center;margin:4px 0 2px}
.brand .logo{width:42px;height:42px;border-radius:12px;background:var(--accent);display:flex;align-items:center;
 justify-content:center;color:#fff!important;font-weight:700;font-size:17px}
.brand b{color:var(--ink)!important;font-size:14.5px;line-height:1.25;display:block;font-weight:650}
.brand span{font-size:11.5px;color:var(--ink2)}
section[data-testid="stSidebar"] div[role="radiogroup"]{gap:3px}
section[data-testid="stSidebar"] div[role="radiogroup"] label{padding:10px 14px;border-radius:999px;width:100%;transition:background .15s}
section[data-testid="stSidebar"] div[role="radiogroup"] label:not([data-selected="true"]):hover{background:var(--navy2)}
section[data-testid="stSidebar"] button[kind="primary"] *{color:#fff!important}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child{display:none}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] p{font-size:14px}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"]{background:var(--accent);box-shadow:0 4px 12px rgba(14,159,154,.35)}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] *{color:#fff!important;font-weight:600}
.st-key-menu_toggle button{background:var(--navy2)!important;border:1px solid var(--hair)!important;border-radius:999px;min-height:34px}
.st-key-menu_toggle button:hover{background:#d6efed!important}
.st-key-menu_toggle button *{color:var(--ink)!important;font-weight:500;font-size:13px}
.sys{font-size:12px;line-height:2}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:8px}
/* cards */
.card{background:var(--surface);border:1px solid var(--hair);border-radius:22px;padding:22px 24px;margin-bottom:16px;box-shadow:var(--shadow)}
.card h4{margin:0 0 14px;font-size:15px;font-weight:700;color:var(--ink)}
.kpi{background:#e0f7f4;border:0;border-radius:20px;padding:16px 18px 14px;min-height:118px}
[data-testid="stColumn"]:nth-child(2) .kpi{background:#e6f0ff}[data-testid="stColumn"]:nth-child(3) .kpi{background:#fff4dc}
[data-testid="stColumn"]:nth-child(4) .kpi{background:#fde8ec}[data-testid="stColumn"]:nth-child(5) .kpi{background:#ece8fd}
[data-testid="stColumn"]:nth-child(1) .kpi .l{color:#0f766e}[data-testid="stColumn"]:nth-child(2) .kpi .l{color:#1d4ed8}
[data-testid="stColumn"]:nth-child(3) .kpi .l{color:#a16207}[data-testid="stColumn"]:nth-child(4) .kpi .l{color:#be123c}[data-testid="stColumn"]:nth-child(5) .kpi .l{color:#6d28d9}
.kpi .l{font-size:11.5px;color:var(--ink2);text-transform:uppercase;letter-spacing:.07em;font-weight:650}
.kpi .v{font-size:32px;font-weight:700;color:var(--ink);line-height:1.15;margin-top:6px;letter-spacing:-.02em}
.kpi .s{font-size:12.5px;color:var(--ink2);margin-top:3px}
.pagehead{display:flex;justify-content:space-between;align-items:flex-end;margin:6px 0 18px}
.pagehead h2{margin:0;font-size:30px;font-weight:700;letter-spacing:-.02em}
.pagehead h2::after{content:"";display:block;width:38px;height:4px;border-radius:4px;background:var(--accent);margin-top:8px}
.pagehead p{margin:8px 0 0;color:var(--ink2);font-size:14px}
/* funnel */
.fr{display:flex;align-items:center;gap:12px;margin:11px 0;font-size:14px}
.fr .n{width:118px;color:var(--ink)}.fr .t{flex:1;background:#e3f3f1;border-radius:999px;height:14px}
.fr .b{height:14px;border-radius:999px;min-width:4px}.fr .c{width:36px;text-align:right;font-weight:700;color:var(--ink)}
/* staff */
.sgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(124px,1fr));gap:10px}
.sc{border:0;border-radius:16px;padding:11px 13px;background:#f2fbfa}
.sc b{font-size:14px;color:var(--ink);font-weight:650}.sc small{display:block;color:var(--ink2);font-size:11.5px;margin-top:2px}
.badge{display:inline-block;border-radius:999px;padding:2px 10px;font-size:11.5px;font-weight:600;margin-top:6px}
.b-free{background:#e3f6e7;color:var(--good-ink)}.b-job{background:#e0f7f4;color:#0f766e}
.b-busy{background:#fff1d0;color:#7a5400}.b-off{background:#eceff3;color:#5b6472}
/* activity */
.ev{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--hair);font-size:13.5px}
.ev:last-child{border-bottom:0}.ev .tm{color:var(--ink2);width:44px;flex:none}.ev .k{font-weight:600;width:150px;flex:none;color:var(--ink)}
.ev .d{color:var(--ink2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
/* phones */
.phone{background:#efeae2;border:1px solid var(--hair);border-radius:22px;overflow:hidden;box-shadow:var(--shadow)}
.phone .top{background:#0f5f55;color:#fff;padding:11px 15px;font-size:13px}
.phone .top b{display:block;font-size:14px;font-weight:650}.phone .top span{opacity:.75;font-size:11.5px}
.chat{display:flex;flex-direction:column-reverse;gap:6px;height:430px;overflow-y:auto;padding:12px}
.bub{max-width:86%;padding:7px 10px;border-radius:10px;font-size:13px;line-height:1.4;box-shadow:0 1px 1px rgba(0,0,0,.08)}
.bub small{display:block;text-align:right;font-size:10px;opacity:.55;margin-top:2px}
.me{align-self:flex-end;background:#d9fdd3;border-top-right-radius:2px}
.them{align-self:flex-start;background:#fff;border-top-left-radius:2px}
.empty{color:#7a7f87;font-size:12.5px;text-align:center;margin:auto}
/* checklist */
.ck{display:flex;gap:10px;padding:9px 0;border-bottom:1px solid var(--hair);font-size:14px}
.ck:last-child{border-bottom:0}.ck .i{width:22px;font-weight:700}.ck .x{color:var(--ink2);font-size:12.5px}
.ok{color:var(--good-ink)}.wr{color:#a86f00}
/* controls */
div[data-testid="stButton"] button,div[data-testid="stDownloadButton"] button{border-radius:999px;font-weight:600;border:1px solid var(--hair);
 background:#fff;color:var(--ink);transition:all .15s;min-height:40px}
div[data-testid="stButton"] button:hover,div[data-testid="stDownloadButton"] button:hover{border-color:var(--accent);color:var(--accent);
 box-shadow:0 2px 8px rgba(14,159,154,.18)}
div[data-testid="stButton"] button[kind="primary"]{background:var(--accent);border-color:var(--accent);color:#fff}
div[data-testid="stButton"] button[kind="primary"]:hover{background:#0b807c;color:#fff}
section[data-testid="stSidebar"] div[data-testid="stButton"] button[kind="primary"]{box-shadow:0 4px 12px rgba(14,159,154,.35)}
div[data-baseweb="input"],div[data-baseweb="select"] > div,div[data-baseweb="textarea"]{border-radius:10px!important;background:#fff}
div[data-testid="stTabs"] button[role="tab"]{font-weight:600;padding:10px 16px}
div[data-testid="stTabs"] button[aria-selected="true"]{color:var(--accent)}
div[data-testid="stMetric"]{background:#fff;border:1px solid var(--hair);border-radius:14px;padding:12px 16px;box-shadow:var(--shadow)}
div[data-testid="stDataFrame"]{border:1px solid var(--hair);border-radius:12px;overflow:hidden}
div[data-testid="stExpander"]{border:1px solid var(--hair);border-radius:12px;background:#fff}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)
if LOGO:
    st.markdown(f'<div class="ndc-top"><img src="{LOGO}" alt="NDC logo"><div><b>{html.escape(PROF["business_name"])}</b>'
                f'<span>Cleaning · AC · Design · 3D</span></div></div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers
def esc(x) -> str:
    return html.escape(str(x if x is not None else ""))


def kpi(col, label, value, sub=""):
    col.markdown(f'<div class="kpi"><div class="l">{esc(label)}</div><div class="v">{esc(value)}</div>'
                 f'<div class="s">{esc(sub)}</div></div>', unsafe_allow_html=True)


def card(title: str, body: str):
    st.markdown(f'<div class="card"><h4>{esc(title)}</h4>{body}</div>', unsafe_allow_html=True)


def head(title: str, sub: str):
    st.markdown(f'<div class="pagehead"><div><h2>{esc(title)}</h2><p>{esc(sub)}</p></div></div>', unsafe_allow_html=True)


STATE_UI = {"free": ("b-free", "● Free"), "on job": ("b-job", "◆ On job"), "busy": ("b-busy", "▲ Busy"), "off": ("b-off", "○ Off")}


def staff_cards(board: list[dict], detail: bool = True) -> str:
    out = []
    for s in board:
        cls, label = STATE_UI[s["state"]]
        extra = f"<small>{esc(s['job'])}</small>" if detail and s["job"] else (f"<small>{esc(s['phone'])}</small>" if detail else "")
        out.append(f'<div class="sc"><b>{esc(s["name"])}</b><br><span class="badge {cls}">{label}</span>{extra}</div>')
    return '<div class="sgrid">' + "".join(out) + "</div>"


def bubbles(items: list[tuple]) -> str:
    """items: (side, text, ts) oldest first -> newest sits at the bottom of the phone."""
    if not items:
        return '<div class="chat"><div class="empty">No messages yet</div></div>'
    parts = []
    for side, text, ts in reversed(items):
        cls = "me" if side == "me" else "them"
        parts.append(f'<div class="bub {cls}">{esc(text).replace(chr(10), "<br>")}<small>{esc(str(ts)[11:16])}</small></div>')
    return '<div class="chat">' + "".join(parts) + "</div>"


def phone(title: str, number: str, items: list[tuple]):
    st.markdown(f'<div class="phone"><div class="top"><b>{esc(title)}</b><span>{esc(number)}</span></div>'
                f'{bubbles(items)}</div>', unsafe_allow_html=True)


def norm_phone(p: str) -> str:
    return "+" + "".join(c for c in p if c.isdigit())


# ------------------------------------------------------------------ actions (callbacks)
def send_customer(text: str):
    if text and text.strip():
        pipeline.handle_incoming(st.session_state.get("cust_phone", "+97339990001"), text.strip())


def send_employee(cmd: str):
    board = {s["name"]: s["phone"] for s in staffmod.board()}
    name = st.session_state.get("emp_pick")
    if name in board:
        pipeline.handle_incoming(board[name], cmd)


def guided_demo():
    """Plays the whole story on a clean database, then opens Live operations."""
    db.reset_demo()
    staffmod.seed()
    c1, c2, c3 = "+97339990001", "+97339990002", "+97339990003"
    ali = staffmod.board()[0]
    steps = [(c1, "How much for AC cleaning?"), (c1, "Muharraq, tomorrow at 10am"),
             (c1, "location: https://maps.google.com/?q=26.2541,50.6119"), (c1, "yes confirm"),
             (ali["phone"], "late 20"), (c1, "sorry, cancel please"),
             (c2, "مرحبا كم سعر تنظيف المكيف؟"), (c3, "I need a 3D design and animation for my villa")]
    for phone_, text in steps:
        pipeline.handle_incoming(phone_, text)
    inbox.process(inbox.sample_items())
    st.session_state.update(nav="Live operations", cust_phone=c1, emp_pick=ali["name"])


def reset_all():
    db.reset_demo()
    staffmod.seed()


# ------------------------------------------------------------------ sidebar
def toggle_menu():
    st.session_state["menu_mini"] = not st.session_state.get("menu_mini", False)


with st.sidebar:
    mini = st.session_state.get("menu_mini", False)
    if mini:                                                   # minimized: icons only, narrow bar
        st.markdown("""<style>
        section[data-testid="stSidebar"],[data-testid="stSidebarContent"]{width:86px!important;min-width:86px!important}
        [data-testid="stSidebarContent"]{padding:0 6px}
        section[data-testid="stSidebar"] label[data-testid="stRadioOption"]{justify-content:center;padding:10px 0!important}
        section[data-testid="stSidebar"] label[data-testid="stRadioOption"] p{font-size:20px;text-align:center;width:100%}
        </style>""", unsafe_allow_html=True)
    st.button("▶" if mini else "◀  Shrink menu", on_click=toggle_menu, key="menu_toggle", width="stretch",
              help="Maximize the menu" if mini else "Shrink the menu to icons only")
    initials = "".join(w[0] for w in PROF["business_name"].split()[:2]).upper()
    mark = f'<img src="{LOGO}" style="width:42px;height:42px;border-radius:50%">' if LOGO else f'<div class="logo">{esc(initials)}</div>'
    if mini:
        st.markdown(f'<div class="brand" style="justify-content:center">{mark}</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="brand">{mark}<div><b>{html.escape(PROF["business_name"])}</b>'
                    f'<span>Operations control room</span></div></div>', unsafe_allow_html=True)
    st.markdown("---")
    nav = st.radio("Navigate", PAGES, key="nav", label_visibility="collapsed",
                   format_func=(lambda p: ICON[p]) if mini else (lambda p: f"{ICON[p]}  {p}"))
    st.markdown("---")
    if not mini:
        ai_on = config.LLM_PROVIDER != "mock"
        rows_ = [("AI", config.LLM_PROVIDER, ai_on), ("WhatsApp", config.WA_MODE, config.WA_MODE != "console"),
                 ("CRM", config.CRM_MODE, config.CRM_MODE != "local"), ("Email", config.EMAIL_MODE, config.EMAIL_MODE != "console"),
                 ("Sheet", "connected" if config.SHEETS_WEBHOOK_URL else "local", bool(config.SHEETS_WEBHOOK_URL))]
        st.markdown('<div class="sys">' + "".join(
            f'<div><span class="dot" style="background:{"#0aac23" if on else "#8a94a6"}"></span>{k}: <b>{esc(v)}</b></div>'
            for k, v, on in rows_) + '</div>', unsafe_allow_html=True)
        st.caption("Grey = safe offline demo mode (no keys needed).")
    st.button("▶" if mini else "▶  Run guided demo", on_click=guided_demo, type="primary", width="stretch",
              help="Resets the data, plays a full customer story, and opens Live operations.", key="demo_btn")

board = staffmod.board()

# ================================================================== Overview
if nav == "Overview":
    head("Operations overview", f"{PROF['tagline']}")
    leads = db.rows("SELECT * FROM leads")
    jobs = db.rows("SELECT * FROM jobs")
    cnt = lambda st_: sum(1 for j in jobs if j["status"] == st_)
    price_only = sum(1 for lead in leads if lead["stage"] in ("enquiry", "quoted", "details"))
    mails = db.one("SELECT COUNT(*) AS n FROM email_log WHERE category!='ignored'")["n"]
    free = sum(1 for s in board if s["state"] == "free")
    k = st.columns(5)
    kpi(k[0], "Staff available", f"{free} / {len(board)}", "free right now")
    kpi(k[1], "Active jobs", cnt("assigned") + cnt("unassigned"), f"{cnt('unassigned')} waiting for staff")
    kpi(k[2], "Price-only enquiries", price_only, "not booked yet")
    kpi(k[3], "Trips saved", cnt("cancelled"), "cancels told to staff")
    kpi(k[4], "Emails filed", mails, "service emails in the Sheet")
    st.write("")
    left, right = st.columns([1.1, 1])
    with left:
        quoted = sum(1 for lead in leads if lead.get("quoted_service"))
        booked = len({j["lead_id"] for j in jobs})
        stages = [("Enquiries", len(leads), "#7fdcd5"), ("Price sent", quoted, "#4fc6bf"),
                  ("Booked", booked, "#22b0a9"), ("Completed", cnt("done"), "#0e8a85")]
        top = max([n for _, n, _ in stages] + [1])
        rows = "".join(f'<div class="fr" title="{esc(name)}: {n}"><div class="n">{name}</div><div class="t">'
                       f'<div class="b" style="width:{100 * n / top:.0f}%;background:{col}"></div></div>'
                       f'<div class="c">{n}</div></div>' for name, n, col in stages)
        card("Customer funnel", rows or "—")
        card("Team availability", staff_cards(board, detail=False))
    with right:
        evs = db.rows("SELECT ts, kind, detail FROM events ORDER BY id DESC LIMIT 9")
        label = {"lead_created": "New customer", "lead_scored": "Lead scored", "job_created": "Booking received",
                 "job_assigned": "Employee assigned", "job_cancelled": "Booking cancelled", "job_done": "Job done",
                 "job_late": "Employee late", "job_unassigned": "No free staff", "design_enquiry": "Design enquiry",
                 "email_sorted": "Email filed", "crm_synced": "CRM synced", "sales_alerted": "Sales alerted"}
        body = "".join(f'<div class="ev"><div class="tm">{esc(e["ts"][11:16])}</div><div class="k">'
                       f'{esc(label.get(e["kind"], e["kind"]))}</div><div class="d">{esc(e["detail"])}</div></div>'
                       for e in evs) or '<div class="empty" style="padding:20px 0">No activity yet. Click <b>Run guided demo</b> in the sidebar.</div>'
        card("Recent activity", body)
    if not leads:
        st.info("Nothing here yet. Click **▶ Run guided demo** in the sidebar to see the full story in one click.")

# ================================================================== Live operations
elif nav == "Live operations":
    head("Live operations", "Three phones, one system: what the customer, the employee and the manager each see.")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Customer** — send a message as a customer")
        st.session_state.setdefault("cust_phone", "+97339990001")
        st.text_input("Customer phone", key="cust_phone")
        _lead = db.one("SELECT id FROM leads WHERE phone=?", (norm_phone(st.session_state.get("cust_phone", "")),))
        _job = db.one("SELECT j.id, s.name FROM jobs j LEFT JOIN staff s ON s.id=j.staff_id WHERE j.lead_id=? "
                      "AND j.status IN ('assigned','unassigned') ORDER BY j.id DESC", (_lead["id"],)) if _lead else None
        if _job:
            st.caption(f"📌 This number has an **active booking #{_job['id']}** ({_job['name'] or 'unassigned'}). "
                       "Cancel will tell that employee.")
        else:
            st.caption("📌 This number has **no active booking**, so Cancel has no employee to tell. "
                       "Check the number above is the one you booked with.")
        q = st.columns(3)
        q[0].button("💰 Price", on_click=send_customer, args=("How much for AC cleaning?",), width="stretch")
        q[1].button("🗓 Day & time", on_click=send_customer, args=("Muharraq, tomorrow at 10am",), width="stretch")
        q[2].button("📍 Location", on_click=send_customer, args=("location: https://maps.google.com/?q=26.2541,50.6119",), width="stretch")
        q = st.columns(3)
        q[0].button("✅ Confirm", on_click=send_customer, args=("yes confirm",), width="stretch", type="primary")
        q[1].button("❌ Cancel", on_click=send_customer, args=("sorry, cancel please",), width="stretch")
        q[2].button("🕑 2pm (too late)", on_click=send_customer, args=("Muharraq, tomorrow at 2pm",), width="stretch")
        more = {"Arabic price": "مرحبا كم سعر تنظيف المكيف؟", "3D design": "I need a 3D design and animation for my villa",
                "Complaint": "my AC is not working, worst service, I want a refund", "Spam": "WIN free crypto lottery click here"}
        with st.form("cust_form", clear_on_submit=True):
            txt = st.text_input("Or type your own message", placeholder="e.g. how much for sofa cleaning?")
            sb = st.columns([1, 1])
            sample = sb[0].selectbox("…or a sample", ["—"] + list(more), label_visibility="collapsed")
            if sb[1].form_submit_button("Send", width="stretch"):
                send_customer(txt or more.get(sample, ""))
    with c2:
        st.markdown("**Employee** — reply from an employee's WhatsApp")
        st.session_state.setdefault("emp_pick", board[0]["name"])
        st.selectbox("Employee", [s["name"] for s in board], key="emp_pick")
        e = st.columns(5)
        for col, cmd in zip(e, ["DONE", "LATE 20", "CANT", "BUSY", "FREE"]):
            col.button(cmd, on_click=send_employee, args=(cmd,), key=f"emp_{cmd}", width="stretch")
        st.caption("DONE frees them · LATE 20 tells the customer · CANT hands the job to the next free employee")
        mgr = st.columns(2)
        mgr[0].caption(f"Manager number: {config.MANAGER_PHONE}")

    # ---- the three phones
    cust = norm_phone(st.session_state.get("cust_phone", "+97339990001"))
    # customer's own messages come from `messages`; everything the system sent them (replies, lateness notices) from `outbox`
    lead = db.one("SELECT id FROM leads WHERE phone=?", (cust,))
    cust_items = sorted(
        ([("me", m["body"], m["created_at"]) for m in
          db.rows("SELECT * FROM messages WHERE lead_id=? AND direction='in'", (lead["id"],))] if lead else []) +
        [("them", m["body"], m["created_at"]) for m in db.rows("SELECT * FROM outbox WHERE to_addr=?", (cust,))],
        key=lambda x: x[2])
    emp = next((s for s in board if s["name"] == st.session_state.get("emp_pick")), board[0])
    emp_items = sorted(
        [("me", m["body"], m["created_at"]) for m in db.rows("SELECT * FROM staff_log WHERE staff_id=?", (emp["id"],))] +
        [("them", m["body"], m["created_at"]) for m in db.rows("SELECT * FROM outbox WHERE to_addr=?", (emp["phone"],))],
        key=lambda x: x[2])
    mgr_items = [("them", m["body"], m["created_at"]) for m in
                 db.rows("SELECT * FROM outbox WHERE to_addr=? ORDER BY id", (config.MANAGER_PHONE,))]
    p1, p2, p3 = st.columns(3)
    with p1:
        phone("Customer", cust, cust_items)
    with p2:
        phone(f"Employee · {emp['name']}", emp["phone"], emp_items)
    with p3:
        phone("Manager", config.MANAGER_PHONE, mgr_items)

# ================================================================== Staff & jobs
elif nav == "Staff & jobs":
    head("Staff & jobs", "Who is free, who is on a job, and every booking.")
    n = {k: sum(1 for x in board if x["state"] == k) for k in STATE_UI}
    st.markdown(
        f'<div class="card"><h4>Right now</h4><span class="badge b-job">◆ Working {n["on job"]}</span> &nbsp; '
        f'<span class="badge b-free">● Free {n["free"]}</span> &nbsp; <span class="badge b-busy">▲ Busy {n["busy"]}</span> &nbsp; '
        f'<span class="badge b-off">○ Off {n["off"]}</span></div>', unsafe_allow_html=True)
    card(f"Team ({len(board)})", staff_cards(board))

    # ---- manager override: see the employee's real state first, then change it
    st.markdown("##### Manager override")
    if st.session_state.get("ov_msg"):
        st.success(st.session_state.pop("ov_msg"))
    LBL = {"free": "🟢 Free", "on job": "🔵 Working", "busy": "🟠 Busy", "off": "⚪ Off"}
    by_name = {x["name"]: x for x in board}
    who = st.selectbox("Employee", list(by_name), key="ov_who", format_func=lambda nme: f"{nme}  ·  {LBL[by_name[nme]['state']]}")
    emp = by_name[who]
    if emp["state"] == "on job":
        st.info(f"**{who} is working now**: job {emp['job']}")
    elif emp["state"] == "free":
        st.success(f"**{who} is free** and can take the next job.")
    elif emp["state"] == "busy":
        st.warning(f"**{who} is marked busy**. No new jobs are given until set to Free.")
    else:
        st.warning(f"**{who} is off**. No new jobs are given until set to Free.")

    def _override(status: str):
        worker = db.one("SELECT * FROM staff WHERE id=?", (emp["id"],))
        if status == "done":
            flow.staff_command(worker, "DONE")
            msg = f"{who}'s job is marked done. {who} is free now."
        elif status == "off" and emp["job_id"]:
            flow.staff_command(worker, "CANT")          # off while holding a job: hand it to the next free employee
            msg = f"{who} is off. Their job was handed to the next free employee and the customer was told."
        else:
            staffmod.set_status(emp["id"], status)
            msg = f"{who} is now {status}."
            if status == "free" and emp["job_id"]:
                msg += f" Still holding job #{emp['job_id']}: press 'Job done' when finished."
        st.session_state["ov_msg"] = msg

    b = st.columns(4)
    b[0].button("🟢 Free", key="ov_free", width="stretch", on_click=_override, args=("free",))
    b[1].button("🟠 Busy", key="ov_busy", width="stretch", on_click=_override, args=("busy",))
    b[2].button("⚪ Off", key="ov_off", width="stretch", on_click=_override, args=("off",))
    b[3].button("✔ Job done", key="ov_done", width="stretch", on_click=_override, args=("done",),
                disabled=emp["state"] != "on job", help="Marks the job finished and frees the employee.")
    st.caption("Off while on a job hands that job to the next free employee and tells the customer.")

    st.markdown("##### Everyone at a glance")
    st.dataframe(pd.DataFrame([{"Employee": x["name"], "Status": LBL[x["state"]], "Current job": x["job"] or "-",
                                "Phone": x["phone"]} for x in board]), width="stretch", hide_index=True)
    jobs = pd.DataFrame(db.rows("""SELECT j.id, j.status, j.service, j.area, j.day_text AS day, j.time_text AS time,
        j.customer_name AS customer, j.customer_phone AS phone, s.name AS employee, j.location
        FROM jobs j LEFT JOIN staff s ON s.id=j.staff_id ORDER BY j.id DESC"""))
    st.markdown("##### Jobs")
    if len(jobs):
        st.dataframe(jobs, width="stretch", hide_index=True)
        st.download_button("⬇ Download jobs (CSV)", jobs.to_csv(index=False).encode("utf-8-sig"), "jobs.csv", "text/csv")
    else:
        st.caption("No jobs yet.")

# ================================================================== Enquiries
elif nav == "Enquiries":
    head("Enquiries", "Price-only customers to follow up, design projects, and every WhatsApp lead.")
    t1, t2, t3 = st.tabs(["Price-only follow-up", "Design / 3D / animation", "All WhatsApp leads"])
    with t1:
        df = pd.DataFrame(db.rows("SELECT name, phone, interest AS service, area, stage, updated_at FROM leads "
                                  "WHERE stage IN ('enquiry','quoted','details','cancelled') ORDER BY updated_at DESC"))
        st.caption("Customers who asked the price but did not book. Nobody is bothered about them automatically - this is your call-back list.")
        if len(df):
            st.dataframe(df, width="stretch", hide_index=True)
            st.download_button("⬇ Download (CSV)", df.to_csv(index=False).encode("utf-8-sig"), "price_only.csv", "text/csv")
        else:
            st.info("None.")
    with t2:
        df = pd.DataFrame(db.rows("SELECT name, phone, summary AS first_message, updated_at FROM leads WHERE stage='design' ORDER BY updated_at DESC"))
        st.caption("Routed to the design team with a manager alert. No employee is dispatched and no price is invented.")
        if len(df):
            st.dataframe(df, width="stretch", hide_index=True)
        else:
            st.info("None.")
    with t3:
        df = pd.DataFrame(db.rows("SELECT name, phone, status, score, intent, interest AS service, area, language, stage, crm_id "
                                  "FROM leads ORDER BY score DESC, updated_at DESC"))
        if len(df):
            st.dataframe(df, width="stretch", hide_index=True)
            st.text(pipeline.daily_summary())
        else:
            st.info("None.")

# ================================================================== Email -> Sheet
elif nav == "Email → Sheet":
    head("Email → Google Sheet", "Each service email goes to its own tab. Spam and invoices are ignored.")
    st.session_state.setdefault("email_res", None)
    b = st.columns([1, 1, 2])
    if b[0].button("Run with 6 sample emails", type="primary", width="stretch"):
        st.session_state["email_res"] = inbox.process(inbox.sample_items())
    if b[1].button(f"Check real mailboxes ({len(inbox.mailboxes())})", width="stretch"):
        st.session_state["email_res"] = inbox.run_daily()
    r = st.session_state["email_res"]
    if r:
        k = st.columns(4)
        kpi(k[0], "Checked", r["checked"])
        kpi(k[1], "Filed to Sheet", r["to_sheet"], ", ".join(f"{a}: {n}" for a, n in r["by_service"].items()))
        kpi(k[2], "Ignored", r["ignored"], "spam / invoices")
        kpi(k[3], "Already seen", r["duplicates"], "never processed twice")
        if r.get("mailbox_errors"):
            st.warning("Mailbox problems: " + ", ".join(r["mailbox_errors"]))
    rows_ = db.rows("SELECT tab, row_json, delivery FROM sheet_rows ORDER BY id DESC")
    if rows_:
        tab = st.selectbox("Sheet tab", sorted({x["tab"] for x in rows_}))
        df = pd.DataFrame([{**json.loads(x["row_json"]), "delivery": x["delivery"]} for x in rows_ if x["tab"] == tab])
        st.dataframe(df, width="stretch", hide_index=True)
        st.download_button("⬇ Download this tab (CSV)", df.to_csv(index=False).encode("utf-8-sig"), f"{tab}.csv", "text/csv")
    else:
        st.info("No rows yet.")

# ================================================================== Marketing
elif nav == "Marketing":
    head("Marketing automation", "Bilingual email drip for new leads. A reply, a sale or an unsubscribe stops it.")
    left, right = st.columns([1, 1.5])
    with left:
        st.markdown("**Add a lead (website form)**")
        email = st.text_input("Email", "sara@example.com")
        name = st.text_input("Name", "Sara")
        lang = st.selectbox("Email language", ["en", "ar", "both"], index=2)
        svc = st.selectbox("Interest", [None] + [s["key"] for s in PROF["services"]])
        if st.button("Submit lead form", type="primary"):
            try:
                res = campaign.subscribe(email, name, lang, svc)
                campaign.run_due()
                st.success("Already subscribed." if res["duplicate"] else "Subscribed. Welcome email sent.")
            except ValueError as exc:
                st.error(str(exc))
        st.markdown("**Fast-forward time**")
        days = st.slider("Days ahead", 0, 12, 3)
        if st.button("Run scheduler for that day"):
            r = campaign.run_due(datetime.now() + timedelta(days=days))
            st.success(f"{r['sent']} sent, {r['skipped']} skipped.")
        subs = pd.DataFrame(db.rows("SELECT * FROM subscribers ORDER BY id DESC"))
        if len(subs):
            who = st.selectbox("Mark an event for", subs["email"].tolist())
            kind = st.selectbox("Event", ["replied", "converted", "unsubscribed"])
            if st.button("Apply event"):
                campaign.mark(int(subs[subs["email"] == who].iloc[0]["id"]), kind)
                st.rerun()
    with right:
        f = campaign.funnel()
        k = st.columns(3)
        kpi(k[0], "Subscribers", f["subscribers"])
        kpi(k[1], "Emails sent", f["emails"].get("sent", 0))
        kpi(k[2], "Reply rate", f"{f['reply_rate_pct']}%")
        subs = pd.DataFrame(db.rows("SELECT email, name, language, interest, status FROM subscribers ORDER BY id DESC"))
        if len(subs):
            st.dataframe(subs, width="stretch", hide_index=True)
            drip = pd.DataFrame(db.rows("SELECT s.email, d.step_name AS step, d.due_at, d.status FROM drip d "
                                        "JOIN subscribers s ON s.id=d.subscriber_id ORDER BY d.subscriber_id, d.step"))
            st.dataframe(drip, width="stretch", hide_index=True)

# ================================================================== Outbox
elif nav == "Outbox":
    head("Outbox", "Every WhatsApp message and email the system sent.")
    ch = st.radio("Channel", ["all", "whatsapp", "email"], horizontal=True)
    sql = "SELECT * FROM outbox " + ("" if ch == "all" else "WHERE channel=? ") + "ORDER BY id DESC LIMIT 80"
    out = db.rows(sql, () if ch == "all" else (ch,))
    if not out:
        st.info("Nothing sent yet.")
    for m in out:
        icon = "💬" if m["channel"] == "whatsapp" else "✉️"
        with st.expander(f"{icon}  {m['created_at'][11:16]}  →  {m['to_addr']}   ·   {(m['subject'] or m['body'])[:70]}   [{m['delivery']}]"):
            st.text(m["body"])

# ================================================================== System
else:
    head("System", "Setup status, CRM records, activity log and demo controls.")
    price_sample = bool(PROF.get("price_is_sample"))
    default_staff = "+97366000" in json.dumps(json.loads(config.STAFF_PATH.read_text(encoding="utf-8")))
    checks = [
        (not price_sample, "Real price list", "Prices in business_profile.json are SAMPLE prices - replace with the real rate card."),
        (not default_staff, "Real employees", "staff.json still has the 14 sample employees - put the real names and WhatsApp numbers."),
        (config.MANAGER_PHONE not in ("+97330000001", "+97330000002"), "Manager number", "Set MANAGER_PHONE in .env to receive booking and cancel messages."),
        (config.LLM_PROVIDER != "mock", "AI provider", "Running on built-in rules. Add an AI key in .env for smarter understanding."),
        (config.WA_MODE != "console", "WhatsApp connection", "Messages are only printed/stored. Follow docs/WHATSAPP_SETUP.md to send for real."),
        (bool(config.SHEETS_WEBHOOK_URL), "Google Sheet", "Rows are stored locally. Follow docs/GOOGLE_SHEET_SETUP.md."),
        (bool(inbox.mailboxes()), "Company mailboxes", "No mailbox configured. Set MAILBOXES_JSON in .env."),
    ]
    body = "".join(f'<div class="ck"><div class="i {"ok" if ok else "wr"}">{"✔" if ok else "!"}</div><div><b>{esc(t)}</b>'
                   f'<div class="x">{"Ready" if ok else esc(why)}</div></div></div>' for ok, t, why in checks)
    card("Go-live checklist", body)
    t1, t2 = st.tabs(["CRM records", "Activity log"])
    with t1:
        recs = db.rows("SELECT * FROM crm_records ORDER BY updated_at DESC")
        if recs:
            st.dataframe(pd.DataFrame([{"crm_id": r["crm_id"], "kind": r["kind"], **json.loads(r["payload"])} for r in recs]),
                         width="stretch", hide_index=True)
        else:
            st.info(f"No local CRM records (CRM mode: {config.CRM_MODE}).")
    with t2:
        st.dataframe(pd.DataFrame(db.rows("SELECT ts, kind, detail FROM events ORDER BY id DESC LIMIT 200")),
                     width="stretch", hide_index=True)
    st.markdown("##### Demo controls")
    sure = st.checkbox("I understand this deletes all demo data (staff stay)")
    st.button("Reset all data", on_click=reset_all, disabled=not sure)
