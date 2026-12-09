"""SCR-05 Summaries & Resources Hub (Producer, Consumer) — UC-06, FR-M2-08 to FR-M2-11."""

import streamlit as st

import config
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-05")
svc = state.services()
ALL = "All"
FILTER_KEYS = ("res_keyword", "res_course", "res_instructor", "res_uploader", "res_category")

title_col, action_col = st.columns([4, 1], vertical_alignment="bottom")
title_col.title("Summaries & Resources")
if ctx.is_producer and action_col.button("Upload resource", type="primary", icon=":material/upload_file:"):
    ui.start_create("resource")


def _clear() -> None:
    for key in FILTER_KEYS:
        st.session_state.pop(key, None)
    ui.reset_page("resources")


options = svc.resources.filter_options(ctx)
uploaders = {u["user_id"]: u["username"] for u in options["uploaders"]}
keyword = st.text_input("Search", key="res_keyword", placeholder="Keyword in title, course name or description")
c1, c2, c3, c4, c5 = st.columns([1, 1, 1, 1, 0.6], vertical_alignment="bottom")
course = c1.selectbox("Course code", [ALL, *options["course_codes"]], key="res_course")
instructor = c2.selectbox("Instructor", [ALL, *options["instructors"]], key="res_instructor")
uploader = c3.selectbox("Uploader", [ALL, *uploaders], key="res_uploader",
                        format_func=lambda v: v if v == ALL else uploaders.get(v, v))
category = c4.selectbox("Category", [ALL, *config.RESOURCE_CATEGORIES], key="res_category")
c5.button("Clear", on_click=_clear, icon=":material/filter_alt_off:")

criteria = (keyword, course, instructor, uploader, category)
if st.session_state.get("res_criteria") != criteria:
    st.session_state["res_criteria"] = criteria
    ui.reset_page("resources")

page_no = int(st.session_state.get("page_resources", 1))
result = svc.resources.search(
    ctx, keyword=keyword, course_code=None if course == ALL else course,
    instructor=None if instructor == ALL else instructor,
    uploader_id=None if uploader == ALL else uploader,
    category=None if category == ALL else category, page=page_no)

if result.total == 0:
    ui.empty_state("No resources match your search")
else:
    st.caption(f"{result.total} resource(s) · newest first")
    for item in result.items:
        with st.container(border=True):
            info, open_col = st.columns([5, 1], vertical_alignment="center")
            info.markdown(f"**{ui.plain(item['title'])}**")
            info.caption(f"{item['course_code']} · {ui.plain(item['instructor_name'])} · {item['category']} · "
                         f"by {ui.plain(item['uploader_username'])} · {ui.when(item['uploaded_at'])} · "
                         f"{item['file_type'].upper()}")
            if open_col.button("Open", key=f"open_res_{item['resource_id']}", icon=":material/open_in_full:"):
                ui.open_item("resource", item["resource_id"])
    ui.paginator("resources", result.pages)
