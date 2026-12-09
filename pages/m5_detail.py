"""SCR-16 Training Detail (Producer, Consumer) — UC-20, UC-15, UC-08, FR-M5-08, FR-M5-09, FR-M5-11, FR-M5-12.

"Apply" is a plain link to the company's page in a new tab; TechBridge sends no data (FR-M5-09).
"""

import streamlit as st

from core import timeutil
from core.errors import DomainError, NotFound
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-16")
svc = state.services()
session = state.session()

training_id = ui.selected_id("training")
if training_id is None:
    ui.empty_state("Choose an opportunity from the Training Directory.")
    st.stop()

delete_action = f"delete:training:{training_id}"
if ui.confirmed(delete_action):
    try:
        svc.training.delete(ctx, training_id)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        session.flash("success", "Item deleted")
        ui.go("SCR-15")

token = session.view_token("training", training_id)
try:
    entry = svc.training.open_detail(ctx, training_id, count_view=session.should_count_view(token))
except NotFound as exc:
    st.warning(exc.message)
    if st.button("Back to the directory"):
        ui.go("SCR-15")
    st.stop()

if st.button("Back to the directory", icon=":material/arrow_back:"):
    ui.go("SCR-15")

closed = entry["status"] == "Closed"
st.title(entry["title"])
st.subheader(entry["company_name"])
if closed:
    st.warning("Closed — the application deadline has passed. This entry is read-only.", icon=":material/lock:")

st.markdown(f"**Specialisation:** {entry['specialisation']}  \n**Type:** {entry['training_type']}  \n"
            f"**City:** {ui.plain(entry['city'] or '—')}  \n**Duration:** {ui.plain(entry['duration'])}  \n"
            f"**Application deadline:** {timeutil.display_date(entry['application_deadline'])}")
if entry["eligibility"]:
    st.markdown("**Eligibility**")
    ui.show_plain(entry["eligibility"])
st.markdown("**Description**")
ui.show_plain(entry["description"])
st.caption(f"Posted by {ui.plain(entry['creator_name'])} (@{ui.plain(entry['creator_username'])})")

actions = st.columns(4)
if not closed:
    actions[0].link_button("Apply", entry["application_url"], type="primary", icon=":material/open_in_new:")
if ctx.is_consumer:
    if actions[1].button("Remove bookmark" if entry["is_bookmarked"] else "Bookmark", icon=":material/bookmark:"):
        try:
            saved = svc.bookmarks.toggle(ctx, "training", training_id)
        except DomainError as exc:
            ui.show_error(exc)
        else:
            session.flash("success", "Saved to your bookmarks" if saved else "Bookmark removed")
            if not saved and closed:
                ui.go("SCR-19")
            st.rerun()
if entry["is_owner"]:
    if actions[2].button("Edit", icon=":material/edit:"):
        ui.start_edit("training", training_id)
    if actions[3].button("Delete", icon=":material/delete:"):
        ui.ask_confirmation("Delete this training opportunity permanently? Its bookmarks will also be "
                            "removed.", delete_action)
