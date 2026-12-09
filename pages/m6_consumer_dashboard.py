"""SCR-19 Consumer Dashboard (Consumer home, own data only) — UC-22, FR-M6-07 to FR-M6-13.

Section order: 1) Followed creators  2) Bookmarks & Likes/Dislikes  3) History (recent activity).
"""

import streamlit as st

import config
from core import timeutil
from core.errors import DomainError
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-19")
svc = state.services()

st.title("My dashboard")
st.caption(f"Welcome back, {ui.plain(ctx.full_name)}")

data = svc.dashboards.consumer_dashboard(ctx)


def _run(action) -> None:
    """Call a service action and refresh the dashboard."""
    try:
        action()
    except DomainError as exc:
        ui.show_error(exc)
    else:
        st.rerun()


# ------------------------------------------------------------------ 1. Followed creators (FR-M6-11)
ui.section("Followed creators", ":material/group:")
if not data.followed:
    ui.empty_state("You are not following anyone yet")
for producer in data.followed:
    with st.container(border=True):
        head, profile_col, unfollow_col = st.columns([4, 1, 1], vertical_alignment="center")
        head.markdown(f"**{ui.plain(producer['full_name'])}** :gray[@{ui.plain(producer['username'])}]")
        if profile_col.button("Profile", key=f"prof_{producer['user_id']}", icon=":material/badge:",
                              width="stretch"):
            ui.open_producer(producer["user_id"])
        if unfollow_col.button("Unfollow", key=f"unf_{producer['user_id']}", icon=":material/person_remove:",
                               width="stretch"):
            _run(lambda pid=producer["user_id"]: svc.engagement.toggle_follow(ctx, pid))
        if producer["latest"]:
            latest = " · ".join(f"{config.ITEM_TYPE_LABELS[i['item_type']]}: {ui.plain(i['title'])}"
                                for i in producer["latest"])
            st.caption(f"Latest: {latest}")
        else:
            st.caption("No current items.")

# ------------------------------------------------------------------ 2. Bookmarks & Likes/Dislikes (FR-M6-08, FR-M6-09)
ui.section("Bookmarks", ":material/bookmarks:")
TABS = [("resource", "Resources"), ("video", "Videos"), ("event", "Events"), ("training", "Training")]
for (item_type, _label), tab in zip(TABS, st.tabs([t[1] for t in TABS])):
    with tab:
        items = svc.bookmarks.list_for(ctx, item_type)
        if not items:
            ui.empty_state("No bookmarks yet. Use Bookmark on any item to save it here.")
        for item in items:
            info, open_col, remove_col = st.columns([5, 1, 1], vertical_alignment="center")
            label = f" :gray-badge[{item['status']} · read-only]" if item["status"] in ("Expired", "Closed") else ""
            info.markdown(f"**{ui.plain(item['title'])}**{label}  \n:gray[{ui.plain(item['subtitle'])}]")
            if open_col.button("Open", key=f"bm_open_{item_type}_{item['item_id']}", width="stretch"):
                ui.open_item(item_type, item["item_id"])
            if remove_col.button("Remove", key=f"bm_remove_{item_type}_{item['item_id']}", width="stretch"):
                _run(lambda t=item_type, i=item["item_id"]: svc.bookmarks.remove(ctx, t, i))

ui.section("Likes & Dislikes", ":material/thumbs_up_down:")
like_col, dislike_col = st.columns(2)
for col, title, icon, rows in ((like_col, "Liked videos", ":material/thumb_up:", data.likes),
                               (dislike_col, "Disliked videos", ":material/thumb_down:", data.dislikes)):
    with col.container(border=True):
        st.markdown(f"{icon} **{title}** :gray[({len(rows)})]")
        if not rows:
            st.caption("None yet.")
        for row in rows:
            line, button = st.columns([4, 1], vertical_alignment="center")
            line.markdown(f"{ui.plain(row['title'])}  \n:gray[{row['course_code']} · "
                          f"{timeutil.display(row['reacted_at'])}]")
            if button.button("Open", key=f"react_{row['reaction_type']}_{row['video_id']}", width="stretch"):
                ui.open_item("video", row["video_id"])

# ------------------------------------------------------------------ 3. History (FR-M6-10)
ui.section(f"History — recent activity (last {config.RECENT_ACTIVITY_LIMIT})", ":material/history:")
if data.recent_activity.empty:
    ui.empty_state("No activity yet. Views, downloads, ratings, reactions, comments and bookmarks appear here.")
else:
    st.dataframe(data.recent_activity[["When", "Action", "Type", "Item", "detail"]].rename(
        columns={"detail": "Detail"}), hide_index=True, width="stretch")
