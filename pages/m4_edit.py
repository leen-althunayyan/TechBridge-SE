"""SCR-14 Create / Edit Event (Producer; edit: owner only) — UC-16, UC-08, FR-M4-01 to FR-M4-04."""

from datetime import time, timedelta

import streamlit as st

import config
from core import timeutil
from core.errors import DomainError
from core.guards import guard_page
from ui import components as ui
from ui import navigation as nav
from ui import state

ctx = guard_page("SCR-14")
svc = state.services()
session = state.session()

edit_id = st.session_state.get(nav.EDIT_KEYS["event"])
current = None
if edit_id is not None:
    try:
        current = svc.events.open_detail(ctx, edit_id)
    except DomainError as exc:
        st.session_state.pop(nav.EDIT_KEYS["event"], None)
        ui.show_error(exc)
        st.stop()
    if not current["is_owner"]:
        st.error("You can only change content you created")
        st.stop()

st.title("Edit event" if current else "Create event")
st.caption("Fields marked * are required. Times are Asia/Riyadh (UTC+03:00).")

now = timeutil.now_riyadh()
start_default = timeutil.from_db(current["start_at"]) if current else (now + timedelta(days=1)).replace(
    hour=10, minute=0)
expiry_default = timeutil.from_db(current["expires_at"]) if current else start_default + timedelta(hours=2)


def value(field: str) -> str:
    return (current or {}).get(field) or ""


with st.form("event_form"):
    title = st.text_input("Title *", value=value("title"), max_chars=config.TITLE_MAX)
    types = list(config.EVENT_TYPES)
    event_type = st.selectbox("Event type *", types, index=types.index(value("event_type") or types[0]))
    s1, s2, e1, e2 = st.columns(4)
    start_day = s1.date_input("Start date *", value=start_default.date(), format="DD/MM/YYYY")
    start_time = s2.time_input("Start time *", value=time(start_default.hour, start_default.minute))
    expiry_day = e1.date_input("Expiry date *", value=expiry_default.date(), format="DD/MM/YYYY")
    expiry_time = e2.time_input("Expiry time *", value=time(expiry_default.hour, expiry_default.minute),
                                help="Not earlier than the start; may equal the start for type Deadline")
    venue = st.text_input("Event location (venue)", value=value("venue"), max_chars=config.VENUE_MAX,
                          help="A venue or an online link is required, except for type Deadline")
    online_url = st.text_input("Meeting link", value=value("online_url"), help="Must start with http:// or https://")
    organiser = st.text_input("Organiser *", value=value("organiser"), max_chars=config.ORGANISER_MAX)
    description = st.text_area("Description *", value=value("description"), max_chars=config.DESCRIPTION_MAX)
    registration_url = st.text_input("Registration link", value=value("registration_url"),
                                     help="Optional; must start with http:// or https://")
    submit_col, cancel_col = st.columns(2)
    submitted = submit_col.form_submit_button("Save changes" if current else "Publish", type="primary")
    cancelled = cancel_col.form_submit_button("Cancel")

if cancelled:
    st.session_state.pop(nav.EDIT_KEYS["event"], None)
    ui.go("SCR-13" if current else "SCR-12")

if submitted:
    form = {"title": title, "event_type": event_type,
            "start_at": timeutil.combine(start_day, start_time),
            "expires_at": timeutil.combine(expiry_day, expiry_time),
            "venue": venue, "online_url": online_url, "organiser": organiser,
            "description": description, "registration_url": registration_url}
    try:
        if current:
            svc.events.update(ctx, edit_id, form)
            event_id = edit_id
        else:
            event_id = svc.events.create(ctx, form)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        st.session_state.pop(nav.EDIT_KEYS["event"], None)
        session.flash("success", "Changes saved" if current else "Event published")
        st.session_state[nav.SELECTED_KEYS["event"]] = event_id
        ui.go("SCR-13")
