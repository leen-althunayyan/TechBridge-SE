"""SCR-13 Event Detail (Producer, Consumer) — UC-17, UC-15, UC-08, FR-M4-08, FR-M4-12, FR-M4-13."""

import streamlit as st

from core import timeutil
from core.errors import DomainError, NotFound
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-13")
svc = state.services()
session = state.session()

event_id = ui.selected_id("event")
if event_id is None:
    ui.empty_state("Choose an event from the Events Schedule.")
    st.stop()

delete_action = f"delete:event:{event_id}"
if ui.confirmed(delete_action):
    try:
        svc.events.delete(ctx, event_id)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        session.flash("success", "Item deleted")
        ui.go("SCR-12")

token = session.view_token("event", event_id)
try:
    event = svc.events.open_detail(ctx, event_id, count_view=session.should_count_view(token))
except NotFound as exc:
    st.warning(exc.message)
    if st.button("Back to the schedule"):
        ui.go("SCR-12")
    st.stop()

if st.button("Back to the schedule", icon=":material/arrow_back:"):
    ui.go("SCR-12")

expired = event["status"] == "Expired"
st.title(event["title"])
if expired:
    st.warning("Expired — this event is read-only.", icon=":material/event_busy:")

st.markdown(f"**Type:** {event['event_type']}  \n**Starts:** {timeutil.display(event['start_at'])}  \n"
            f"**Ends / expires:** {timeutil.display(event['expires_at'])}")
if event["venue"]:
    st.markdown(f"**Venue:** {ui.plain(event['venue'])}")
st.markdown(f"**Organiser:** {ui.plain(event['organiser'])}  \n**Posted by:** "
            f"{ui.plain(event['creator_name'])} (@{ui.plain(event['creator_username'])})")
ui.show_plain(event["description"])

if not expired:
    links = st.columns(3)
    if event["registration_url"]:
        links[0].link_button("Register", event["registration_url"], type="primary", icon=":material/how_to_reg:")
    if event["online_url"]:
        links[1].link_button("Join online", event["online_url"], icon=":material/videocam:")

actions = st.columns(4)
if ctx.is_consumer:
    if actions[0].button("Remove bookmark" if event["is_bookmarked"] else "Bookmark", icon=":material/bookmark:"):
        try:
            saved = svc.bookmarks.toggle(ctx, "event", event_id)
        except DomainError as exc:
            ui.show_error(exc)
        else:
            session.flash("success", "Saved to your bookmarks" if saved else "Bookmark removed")
            if not saved and expired:
                ui.go("SCR-19")
            st.rerun()
if event["is_owner"]:
    if actions[1].button("Edit", icon=":material/edit:"):
        ui.start_edit("event", event_id)
    if actions[2].button("Delete", icon=":material/delete:"):
        ui.ask_confirmation("Delete this event permanently? Its bookmarks will also be removed.", delete_action)
