"""SCR-09 Video Page (Producer, Consumer) — UC-08, UC-10 to UC-15, FR-M3-08 to FR-M3-24."""

import streamlit as st

import config
from core.errors import DomainError, NotFound
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-09")
svc = state.services()
session = state.session()

video_id = ui.selected_id("video")
if video_id is None:
    ui.empty_state("Choose a video from the Video Hub.")
    if st.button("Go to the Video Hub", icon=":material/smart_display:"):
        ui.go("SCR-08")
    st.stop()


def run(action, success: str | None = None) -> None:
    """Call a service action, show its message and refresh the page."""
    try:
        action()
    except DomainError as exc:
        ui.show_error(exc)
        return
    if success:
        session.flash("success", success)
    st.rerun()


delete_action = f"delete:video:{video_id}"
if ui.confirmed(delete_action):
    try:
        svc.videos.delete(ctx, video_id)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        session.flash("success", "Item deleted")
        ui.go("SCR-08")
pending = st.session_state.get(ui.CONFIRMED_KEY)
if isinstance(pending, str) and pending.startswith("delete:comment:"):
    comment_id = int(pending.rsplit(":", 1)[1])
    if ui.confirmed(pending):
        run(lambda: svc.engagement.delete_comment(ctx, comment_id), "Comment deleted")

token = session.view_token("video", video_id)
try:
    video = svc.videos.open_detail(ctx, video_id, count_view=session.should_count_view(token))
except NotFound as exc:
    st.warning(exc.message)
    if st.button("Back to the Video Hub"):
        ui.go("SCR-08")
    st.stop()

if st.button("Back to the Video Hub", icon=":material/arrow_back:"):
    ui.go("SCR-08")

if video["reported_unavailable"]:
    st.warning("Reported as unavailable", icon=":material/report:")

st.title(video["title"])
ui.render_video(video["embed_url"], video["original_url"])

info, numbers = st.columns([3, 2])
with info:
    st.markdown(f"**Course:** {video['course_code']}  \n**Topic:** {ui.plain(video['topic'])}")
    st.markdown(f"**Author:** {ui.plain(video['producer_name'])} (@{ui.plain(video['producer_username'])})"
                f" · {video['followers']} follower(s)  \n**Added:** {ui.when(video['added_at'])}")
    if st.button("View author's profile", icon=":material/badge:"):
        ui.open_producer(video["producer_id"])
    if video["description"]:
        ui.show_plain(video["description"])
with numbers:
    a, b = st.columns(2)
    a.metric("Average rating", f"{video['avg_rating']:.1f}" if video["rating_count"] else "—",
             help=f"{video['rating_count']} rating(s)")
    b.metric("Views", video["view_count"])
    a.metric("Likes", video["likes"])
    b.metric("Dislikes", video["dislikes"])
    st.caption(f"{video['rating_count']} rating(s)")

if ctx.is_consumer:
    ui.section("Your engagement", ":material/favorite:")
    rate_col, react_col = st.columns(2)
    with rate_col:
        stars = st.radio("Your rating", [1, 2, 3, 4, 5], horizontal=True,
                         index=(video["my_rating"] - 1) if video["my_rating"] else None,
                         format_func=lambda n: "★" * n, key=f"stars_{video_id}")
        if st.button("Save rating", disabled=stars is None):
            run(lambda: svc.engagement.rate(ctx, video_id, stars), "Thank you for rating")
    with react_col:
        like_col, dislike_col = st.columns(2)
        if like_col.button(f"Like ({video['likes']})", icon=":material/thumb_up:",
                           type="primary" if video["my_reaction"] == "like" else "secondary"):
            run(lambda: svc.engagement.react(ctx, video_id, "like"))
        if dislike_col.button(f"Dislike ({video['dislikes']})", icon=":material/thumb_down:",
                              type="primary" if video["my_reaction"] == "dislike" else "secondary"):
            run(lambda: svc.engagement.react(ctx, video_id, "dislike"))

    f_col, b_col, r_col = st.columns(3)
    if f_col.button("Unfollow author" if video["is_following"] else "Follow author",
                    icon=":material/person_add:"):
        run(lambda: svc.engagement.toggle_follow(ctx, video["producer_id"]))
    if b_col.button("Remove bookmark" if video["is_bookmarked"] else "Bookmark", icon=":material/bookmark:"):
        run(lambda: svc.bookmarks.toggle(ctx, "video", video_id),
            "Bookmark removed" if video["is_bookmarked"] else "Saved to your bookmarks")
    with r_col.expander("Report broken link", icon=":material/report:"):
        if video["has_reported"]:
            st.caption("You have already reported this video")
        else:
            with st.form("report_form", clear_on_submit=True):
                reason = st.text_input("Reason (optional)", max_chars=config.REPORT_REASON_MAX)
                if st.form_submit_button("Submit report"):
                    run(lambda: svc.engagement.report_broken(ctx, video_id, reason),
                        "Thank you. The author has been informed.")
else:
    st.caption("Rating, comments and follows are available to Content Consumers")

if video["is_owner"]:
    edit_col, delete_col, _ = st.columns([1, 1, 3])
    if edit_col.button("Edit", icon=":material/edit:"):
        ui.start_edit("video", video_id)
    if delete_col.button("Delete", icon=":material/delete:"):
        ui.ask_confirmation("Delete this video permanently? Its ratings, reactions, comments, bookmarks "
                            "and reports will also be removed.", delete_action)

ui.section(f"Comments ({len(video['comments'])})", ":material/forum:")
if ctx.is_consumer:
    with st.form("comment_form", clear_on_submit=True):
        body = st.text_area("Add a comment", max_chars=config.COMMENT_MAX, help="1–500 characters")
        if st.form_submit_button("Post"):
            run(lambda: svc.engagement.post_comment(ctx, video_id, body))
if not video["comments"]:
    ui.empty_state("No comments yet.")
for comment in video["comments"]:
    with st.container(border=True):
        head, action = st.columns([5, 1])
        head.markdown(f"**{ui.plain(comment['full_name'])}** · {ui.when(comment['created_at'])}")
        if ctx.is_consumer and comment["consumer_id"] == ctx.user_id:
            if action.button("Delete", key=f"del_comment_{comment['comment_id']}"):
                ui.ask_confirmation("Delete this comment?", f"delete:comment:{comment['comment_id']}")
        ui.show_plain(comment["body"])
