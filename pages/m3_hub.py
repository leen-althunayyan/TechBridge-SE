"""SCR-08 Video Hub (Producer, Consumer) — UC-10, FR-M3-06, FR-M3-07."""

import streamlit as st

from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-08")
svc = state.services()
ALL = "All"
FILTER_KEYS = ("vid_keyword", "vid_course", "vid_topic")

title_col, action_col = st.columns([4, 1], vertical_alignment="bottom")
title_col.title("Video Hub")
if ctx.is_producer and action_col.button("Add video", type="primary", icon=":material/video_call:"):
    ui.start_create("video")


def _clear() -> None:
    for key in FILTER_KEYS:
        st.session_state.pop(key, None)
    ui.reset_page("videos")


options = svc.videos.filter_options(ctx)
keyword = st.text_input("Search", key="vid_keyword", placeholder="Keyword in title, topic or description")
c1, c2, c3 = st.columns([1, 1, 0.5], vertical_alignment="bottom")
course = c1.selectbox("Course code", [ALL, *options["course_codes"]], key="vid_course")
topic = c2.selectbox("Topic", [ALL, *options["topics"]], key="vid_topic")
c3.button("Clear", on_click=_clear, icon=":material/filter_alt_off:")

criteria = (keyword, course, topic)
if st.session_state.get("vid_criteria") != criteria:
    st.session_state["vid_criteria"] = criteria
    ui.reset_page("videos")

result = svc.videos.search(ctx, keyword=keyword, course_code=None if course == ALL else course,
                           topic=None if topic == ALL else topic,
                           page=int(st.session_state.get("page_videos", 1)))

if result.total == 0:
    ui.empty_state("No videos match your search")
else:
    st.caption(f"{result.total} video(s) · newest first")
    columns = st.columns(2)
    for index, video in enumerate(result.items):
        with columns[index % 2].container(border=True):
            st.markdown(f"**{ui.plain(video['title'])}**")
            rating = (f"★ {video['avg_rating']:.1f} ({video['rating_count']})" if video["rating_count"]
                      else "No ratings yet")
            st.caption(f"{video['course_code']} · {ui.plain(video['topic'])} · by "
                       f"{ui.plain(video['producer_username'])} · {rating} · {ui.when(video['added_at'])}")
            if st.button("Watch", key=f"watch_{video['video_id']}", icon=":material/play_circle:"):
                ui.open_item("video", video["video_id"])
    ui.paginator("videos", result.pages)
