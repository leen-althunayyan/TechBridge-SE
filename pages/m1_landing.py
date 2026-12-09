"""SCR-01 Landing Page (Guest) — UC-01, UC-02, FR-M1-18."""

import streamlit as st

from core.guards import guard_page
from ui import components as ui

guard_page("SCR-01")

st.title("TechBridge – your academic hub for technology students")
st.markdown("Study summaries, free resources, tutorial videos, academic events and field-training "
            "opportunities, shared by students for students — in one place.")

MODULES = [
    (":material/lock_person:", "Accounts & roles",
     "Register as a Content Producer or a Content Consumer and switch roles by logging out and in."),
    (":material/menu_book:", "Summaries & resources",
     "Producers upload PDF and Word files; everyone can search, preview and download them."),
    (":material/smart_display:", "Video hub",
     "YouTube and Google Drive videos with ratings, likes, comments and follows."),
    (":material/event:", "Events schedule",
     "Workshops, hackathons, seminars and deadlines in a list or a monthly calendar."),
    (":material/work:", "Training directory",
     "Field-training and co-op opportunities filtered by specialisation and type."),
    (":material/insights:", "Dashboards",
     "Analytics for Producers; bookmarks, activity and followed creators for Consumers."),
]
for row in (MODULES[:3], MODULES[3:]):
    for col, (icon, title, text) in zip(st.columns(3), row):
        with col.container(border=True):
            st.markdown(f"#### {icon} {title}")
            st.write(text)

left, right, _ = st.columns([1, 1, 3])
if left.button("Log in", type="primary", icon=":material/login:", width="stretch"):
    ui.go("SCR-03")
if right.button("Create account", icon=":material/person_add:", width="stretch"):
    ui.go("SCR-02")

st.caption("CSC 305 – Software Engineering · Team TechBridge · Free, non-commercial academic project")
