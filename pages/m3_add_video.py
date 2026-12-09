"""SCR-11 Add / Edit Video (Producer; edit: owner only) — UC-09, UC-08, FR-M3-01 to FR-M3-05, FR-M3-23.

Only the link and its metadata are stored; no video file is uploaded (C-09).
"""

import streamlit as st

import config
from core.errors import DomainError
from core.guards import guard_page
from services.video_link import ACCEPTED_FORMATS, parse_video_url
from services.video_service import DuplicateVideo
from ui import components as ui
from ui import navigation as nav
from ui import state

ctx = guard_page("SCR-11")
svc = state.services()
session = state.session()

edit_id = st.session_state.get(nav.EDIT_KEYS["video"])
current = None
if edit_id is not None:
    try:
        current = svc.videos.open_detail(ctx, edit_id)
    except DomainError as exc:
        st.session_state.pop(nav.EDIT_KEYS["video"], None)
        ui.show_error(exc)
        st.stop()
    if not current["is_owner"]:
        st.error("You can only change content you created")
        st.stop()

st.title("Edit video" if current else "Add video")
st.caption("Fields marked * are required. Paste a link — videos are played from YouTube or Google Drive.")


def value(field: str) -> str:
    return (current or {}).get(field) or ""


with st.form("video_form"):
    url = st.text_input("Video URL *", value=value("original_url"),
                        help="Accepted: " + " · ".join(ACCEPTED_FORMATS))
    title = st.text_input("Title *", value=value("title"), max_chars=config.TITLE_MAX)
    code_col, topic_col = st.columns(2)
    course_code = code_col.text_input("Course code *", value=value("course_code"),
                                      help="2–4 letters and 3 digits, for example CSC 305")
    topic = topic_col.text_input("Topic *", value=value("topic"), max_chars=config.TOPIC_MAX)
    description = st.text_area("Description", value=value("description"), max_chars=config.DESCRIPTION_MAX)
    preview_col, submit_col, cancel_col = st.columns(3)
    preview = preview_col.form_submit_button("Preview link")
    submitted = submit_col.form_submit_button("Save changes" if current else "Add", type="primary")
    cancelled = cancel_col.form_submit_button("Cancel")

if cancelled:
    st.session_state.pop(nav.EDIT_KEYS["video"], None)
    ui.go("SCR-09" if current else "SCR-08")

if preview:
    try:
        parsed = parse_video_url(url)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        ui.render_video(parsed.embed_url, url)

if submitted:
    form = {"url": url, "title": title, "course_code": course_code, "topic": topic,
            "description": description}
    try:
        if current:
            svc.videos.update(ctx, edit_id, form)
            video_id = edit_id
        else:
            video_id = svc.videos.add(ctx, form)
    except DuplicateVideo as exc:
        st.session_state["duplicate_video_id"] = exc.existing_id
    except DomainError as exc:
        ui.show_error(exc)
        if "url" in exc.field_errors:
            st.caption("Accepted formats: " + " · ".join(ACCEPTED_FORMATS))
    else:
        st.session_state.pop(nav.EDIT_KEYS["video"], None)
        session.flash("success", "Changes saved" if current else "Video added")
        st.session_state.pop("duplicate_video_id", None)
        st.session_state[nav.SELECTED_KEYS["video"]] = video_id
        ui.go("SCR-09")

duplicate_id = st.session_state.get("duplicate_video_id")
if duplicate_id:
    st.warning("This video is already on TechBridge")
    if st.button("Open the existing video", icon=":material/play_circle:"):
        st.session_state.pop("duplicate_video_id", None)
        ui.open_item("video", duplicate_id)
