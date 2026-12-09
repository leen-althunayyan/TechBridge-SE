"""SCR-06 Resource Detail (Producer, Consumer) — UC-07, UC-08, UC-15, FR-M2-12 to FR-M2-19.

PDFs are previewed visually from the original, unchanged file; DOCX files show their text.
"""

import streamlit as st

from core.errors import DomainError, NotFound
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-06")
svc = state.services()
session = state.session()

resource_id = ui.selected_id("resource")
if resource_id is None:
    ui.empty_state("Choose a resource from the Summaries & Resources hub.")
    if st.button("Go to the hub", icon=":material/menu_book:"):
        ui.go("SCR-05")
    st.stop()

delete_action = f"delete:resource:{resource_id}"
if ui.confirmed(delete_action):
    try:
        svc.resources.delete(ctx, resource_id)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        session.flash("success", "Item deleted")
        ui.go("SCR-05")

token = session.view_token("resource", resource_id)
try:
    resource = svc.resources.open_detail(ctx, resource_id, count_view=session.should_count_view(token))
except NotFound as exc:
    st.warning(exc.message)
    if st.button("Back to the hub"):
        ui.go("SCR-05")
    st.stop()

if st.button("Back to the hub", icon=":material/arrow_back:"):
    ui.go("SCR-05")

st.title(resource["title"])
meta, stats = st.columns([3, 1])
with meta:
    st.markdown(f"**Course:** {resource['course_code']} – {ui.plain(resource['course_name'])}")
    st.markdown(f"**Instructor:** {ui.plain(resource['instructor_name'])}  \n**Category:** {resource['category']}")
    st.markdown(f"**Uploaded by:** {ui.plain(resource['uploader_name'])} (@{ui.plain(resource['uploader_username'])})"
                f" on {ui.when(resource['uploaded_at'])}")
    if st.button("View uploader's profile", icon=":material/badge:"):
        ui.open_producer(resource["uploader_id"])
    if resource["description"]:
        st.markdown("**Description**")
        ui.show_plain(resource["description"])
with stats:
    st.metric("Views", resource["view_count"])
    st.metric("Downloads", resource["download_count"])

actions = st.columns(4)
if resource["file_available"]:
    data, filename, mime = svc.resources.download_payload(ctx, resource_id)
    actions[0].download_button("Download", data=data, file_name=filename, mime=mime, type="primary",
                               icon=":material/download:",
                               on_click=svc.resources.record_download, args=(ctx, resource_id))
else:
    actions[0].warning("This file is no longer available")

if ctx.is_consumer:
    label = "Remove bookmark" if resource["is_bookmarked"] else "Bookmark"
    if actions[1].button(label, icon=":material/bookmark:"):
        try:
            now_saved = svc.bookmarks.toggle(ctx, "resource", resource_id)
        except DomainError as exc:
            ui.show_error(exc)
        else:
            session.flash("success", "Saved to your bookmarks" if now_saved else "Bookmark removed")
            st.rerun()

if resource["is_owner"]:
    if actions[2].button("Edit", icon=":material/edit:"):
        ui.start_edit("resource", resource_id)
    if actions[3].button("Delete", icon=":material/delete:"):
        ui.ask_confirmation("Delete this item permanently? The file, its bookmarks and related "
                            "activity will be removed.", delete_action)

ui.section("Preview", ":material/preview:")
preview = svc.resources.preview(ctx, resource_id)
if preview.kind == "pdf":
    ui.render_pdf(preview.pdf_bytes)
elif preview.kind == "docx":
    with st.container(border=True, height=520):
        for paragraph in preview.paragraphs:
            ui.show_plain(paragraph)
else:
    st.warning("Preview not available for this file. You can still download it.")
