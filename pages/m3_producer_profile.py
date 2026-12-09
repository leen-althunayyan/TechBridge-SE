"""SCR-10 Producer Public Profile (Producer, Consumer) — UC-13, FR-M3-18, FR-M3-19.

The Producer's email is never shown here (NFR-SEC-20).
"""

import streamlit as st

from core.errors import DomainError
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-10")
svc = state.services()
session = state.session()

producer_id = ui.selected_id("producer")
if producer_id is None:
    ui.empty_state("Open a Producer's profile from one of their items.")
    st.stop()

try:
    profile = svc.auth.public_profile(producer_id)
except DomainError as exc:
    ui.show_error(exc)
    st.stop()

st.title(profile["full_name"])
st.caption(f"@{ui.plain(profile['username'])} · {ui.plain(profile['major'])} · Content Producer")
if profile["bio"]:
    ui.show_plain(profile["bio"])
st.metric("Followers", profile["followers"])

if ctx.is_consumer:
    following = svc.engagement.is_following(ctx, producer_id)
    if st.button("Unfollow" if following else "Follow", type="secondary" if following else "primary",
                 icon=":material/person_add:"):
        try:
            svc.engagement.toggle_follow(ctx, producer_id)
        except DomainError as exc:
            ui.show_error(exc)
        else:
            st.rerun()

content = svc.dashboards.producer_content(ctx, producer_id)
if not any(content.values()):
    ui.empty_state("This Producer has not published any content yet")
    st.stop()

TABS = [("resource", "Resources", "title", "uploaded_at"), ("video", "Videos", "title", "added_at"),
        ("event", "Events", "title", "start_at"), ("training", "Training", "title", "application_deadline")]
for (item_type, label, title_key, date_key), tab in zip(TABS, st.tabs([t[1] for t in TABS])):
    with tab:
        items = content[item_type]
        if not items:
            ui.empty_state(f"No current {label.lower()}.")
        for item in items:
            id_key = f"{item_type}_id"
            row, button = st.columns([5, 1], vertical_alignment="center")
            row.markdown(f"**{ui.plain(item[title_key])}** · {ui.plain(str(item[date_key])[:16])}")
            if button.button("Open", key=f"open_{item_type}_{item[id_key]}"):
                ui.open_item(item_type, item[id_key])
