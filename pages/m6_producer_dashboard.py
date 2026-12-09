"""SCR-18 Producer Dashboard (Producer home, own data only) — UC-21, FR-M6-01 to FR-M6-06, FR-M4-10."""

import streamlit as st

from core import timeutil
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-18")
svc = state.services()

st.title("My dashboard")
st.caption(f"Analytics for {ui.plain(ctx.full_name)} · figures are computed live from the database")

QUICK_ACTIONS = [("resource", "Upload resource", ":material/upload_file:"),
                 ("video", "Add video", ":material/video_call:"),
                 ("event", "Create event", ":material/edit_calendar:"),
                 ("training", "Add training", ":material/add_business:")]
for col, (item_type, label, icon) in zip(st.columns(4), QUICK_ACTIONS):
    if col.button(label, icon=icon, width="stretch"):
        ui.start_create(item_type)

data = svc.dashboards.producer_dashboard(ctx)
if data.is_empty:
    ui.empty_state("You have not published any content yet — use the buttons above to start.")
    st.stop()

metrics = list(data.metrics.items())
for row in (metrics[:5], metrics[5:]):
    for col, (label, value) in zip(st.columns(5), row):
        col.metric(label, "—" if value is None else (f"{value:.1f}" if isinstance(value, float) else value),
                   border=True)

chart_left, chart_right = st.columns(2)
with chart_left:
    ui.section("Top 10 most-viewed items", ":material/bar_chart:")
    if data.top_views["views"].sum() == 0:
        ui.empty_state("No views yet.")
    else:
        ranked = data.top_views.assign(   # rank prefix keeps the bars in most-viewed order
            item=[f"{i + 1:02d}. {t[:40]}" for i, t in enumerate(data.top_views["title"])])
        st.bar_chart(ranked.set_index("item")["views"], horizontal=True, x_label="Views", y_label="",
                     color="#1D4ED8")
with chart_right:
    ui.section("Items published per month", ":material/show_chart:")
    # "YYYY-MM" keys sort chronologically on the axis.
    st.line_chart(data.monthly.set_index("month_key")["items"], x_label="Month", y_label="Items",
                  color="#0F766E")

ui.section("My content", ":material/table_view:")
table = data.items.assign(
    Date=data.items["published_at"].map(timeutil.display),
    Rating=data.items["avg_rating"],
)[["type", "title", "Date", "status", "views", "downloads", "likes", "dislikes", "Rating", "item_type", "item_id"]]
table = table.rename(columns={"type": "Type", "title": "Title", "status": "Status", "views": "Views",
                              "downloads": "Downloads", "likes": "Likes", "dislikes": "Dislikes"})
selection = st.dataframe(
    table.drop(columns=["item_type", "item_id"]), hide_index=True, width="stretch",
    on_select="rerun", selection_mode="single-row", key="my_content",
    column_config={"Rating": st.column_config.NumberColumn(format="%.1f")})
st.caption("Click a column heading to sort; select a row to open the item.")
rows = selection.selection.rows if selection and hasattr(selection, "selection") else []
if rows:
    chosen = table.iloc[rows[0]]
    ui.open_item(chosen["item_type"], int(chosen["item_id"]))

ui.section("Broken-link reports", ":material/report:")
if data.reports.empty:
    ui.empty_state("No broken-link reports on your videos.")
else:
    reports = data.reports.assign(Date=data.reports["reported_at"].map(timeutil.display))
    st.dataframe(reports.rename(columns={"video_title": "Video", "reason": "Reason"})[["Video", "Date", "Reason"]],
                 hide_index=True, width="stretch")
