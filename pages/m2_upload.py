"""SCR-07 Upload / Edit Resource (Producer; edit: owner only) — UC-05, UC-08, FR-M2-01 to FR-M2-07, FR-M2-17.

The chosen file is passed to the service byte-for-byte; it is stored unchanged, so a PDF keeps
its original visual format.
"""

import streamlit as st

import config
from core.errors import DomainError
from core.guards import guard_page
from services.resource_service import UploadedFile
from ui import components as ui
from ui import navigation as nav
from ui import state

ctx = guard_page("SCR-07")
svc = state.services()
session = state.session()

edit_id = st.session_state.get(nav.EDIT_KEYS["resource"])
current = None
if edit_id is not None:
    try:
        current = svc.resources.open_detail(ctx, edit_id)
    except DomainError as exc:
        st.session_state.pop(nav.EDIT_KEYS["resource"], None)
        ui.show_error(exc)
        st.stop()
    if not current["is_owner"]:
        st.error("You can only change content you created")
        st.stop()

st.title("Edit resource" if current else "Upload resource")
st.caption("Fields marked * are required.")


def value(field: str, default: str = "") -> str:
    return (current or {}).get(field) or default


with st.form("resource_form"):
    title = st.text_input("Title *", value=value("title"), max_chars=config.TITLE_MAX)
    code_col, name_col = st.columns([1, 2])
    course_code = code_col.text_input("Course code *", value=value("course_code"),
                                      help="2–4 letters and 3 digits, for example CSC 305")
    course_name = name_col.text_input("Course name *", value=value("course_name"),
                                      max_chars=config.COURSE_NAME_MAX)
    instructor = st.text_input("Instructor name *", value=value("instructor_name"),
                               max_chars=config.INSTRUCTOR_MAX)
    categories = list(config.RESOURCE_CATEGORIES)
    category = st.selectbox("Category *", categories,
                            index=categories.index(value("category", categories[0])))
    description = st.text_area("Description", value=value("description"), max_chars=config.DESCRIPTION_MAX,
                               help="Optional; maximum 1,000 characters")
    file_label = "Replacement file (optional)" if current else "File *"
    uploaded = st.file_uploader(file_label, type=list(config.ALLOWED_FILE_TYPES),
                                help="PDF or Word (.docx), max 10 MB. Files are stored exactly as uploaded.")
    if current:
        st.caption(f"Current file: {ui.plain(current['original_name'])}")
    submit_col, cancel_col = st.columns(2)
    submitted = submit_col.form_submit_button("Save changes" if current else "Upload", type="primary")
    cancelled = cancel_col.form_submit_button("Cancel")

if cancelled:
    st.session_state.pop(nav.EDIT_KEYS["resource"], None)
    ui.go("SCR-06" if current else "SCR-05")

if submitted:
    form = {"title": title, "course_code": course_code, "course_name": course_name,
            "instructor_name": instructor, "category": category, "description": description}
    upload = UploadedFile(uploaded.name, uploaded.getvalue()) if uploaded is not None else None
    try:
        if current:
            svc.resources.update(ctx, edit_id, form, upload)
            resource_id = edit_id
        else:
            resource_id = svc.resources.upload(ctx, form, upload)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        st.session_state.pop(nav.EDIT_KEYS["resource"], None)
        session.flash("success", "Changes saved" if current else "Resource uploaded successfully")
        st.session_state[nav.SELECTED_KEYS["resource"]] = resource_id
        ui.go("SCR-06")
