"""SCR-12 Events Schedule (Producer, Consumer) — UC-17, UC-18, FR-M4-05 to FR-M4-09, FR-M4-11.

Expired events are excluded at every page load using Asia/Riyadh time (BR-06).
"""

import streamlit as st

import config
from core import timeutil
from core.guards import guard_page
from services.calendar_builder import shift_month
from ui import components as ui
from ui import state

ctx = guard_page("SCR-12")
svc = state.services()

title_col, action_col = st.columns([4, 1], vertical_alignment="bottom")
title_col.title("Events Schedule")
if ctx.is_producer and action_col.button("Create event", type="primary", icon=":material/edit_calendar:"):
    ui.start_create("event")

view = st.radio("View", ["List", "Calendar"], horizontal=True, key="events_view")
f1, f2, f3 = st.columns([2, 1, 1])
types = f1.multiselect("Event type", config.EVENT_TYPES, key="events_types")
date_from = f2.date_input("From", value=None, key="events_from", format="DD/MM/YYYY")
date_to = f3.date_input("To", value=None, key="events_to", format="DD/MM/YYYY")

criteria = (tuple(types), date_from, date_to)
if st.session_state.get("events_criteria") != criteria:
    st.session_state["events_criteria"] = criteria
    ui.reset_page("events")


def event_line(event: dict) -> str:
    where = ui.plain(event["venue"]) if event["venue"] else ("Online" if event["online_url"] else "—")
    return (f"{event['event_type']} · {timeutil.display(event['start_at'])} · {where} · "
            f"{ui.plain(event['organiser'])}")


if view == "List":
    result = svc.events.upcoming(ctx, types=types, date_from=date_from, date_to=date_to,
                                 page=int(st.session_state.get("page_events", 1)))
    if result.total == 0:
        ui.empty_state("No upcoming events")
    for event in result.items:
        with st.container(border=True):
            info, button = st.columns([5, 1], vertical_alignment="center")
            badge = " :blue-badge[This week]" if event["this_week"] else ""
            info.markdown(f"**{ui.plain(event['title'])}**{badge}")
            info.caption(event_line(event))
            if button.button("Details", key=f"event_{event['event_id']}"):
                ui.open_item("event", event["event_id"])
    ui.paginator("events", result.pages)
else:
    # Calendar view (FR-M4-06): Sunday-first month grid in Asia/Riyadh time.
    today = timeutil.today_riyadh()
    year, month = st.session_state.get("cal_year"), st.session_state.get("cal_month")
    if not (isinstance(year, int) and isinstance(month, int) and 1 <= month <= 12):
        year, month = today.year, today.month
        st.session_state["cal_year"], st.session_state["cal_month"] = year, month

    def _move(delta: int) -> None:
        st.session_state["cal_year"], st.session_state["cal_month"] = shift_month(
            st.session_state["cal_year"], st.session_state["cal_month"], delta)

    def _this_month() -> None:
        st.session_state["cal_year"], st.session_state["cal_month"] = today.year, today.month

    grid = svc.events.month_view(ctx, year, month, types)
    month_events = [event for week in grid.weeks for cell in week for event in cell.events]

    prev_col, title_col, today_col, next_col = st.columns([1, 2, 1, 1], vertical_alignment="center")
    prev_col.button("Previous", icon=":material/chevron_left:", on_click=_move, args=(-1,), key="cal_prev",
                    width="stretch")
    title_col.subheader(f":blue[{grid.title}]")
    today_col.button("This month", icon=":material/today:", on_click=_this_month, key="cal_today",
                     width="stretch")
    next_col.button("Next", icon=":material/chevron_right:", on_click=_move, args=(1,), key="cal_next",
                    width="stretch")

    for col, name in zip(st.columns(7), ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]):
        col.markdown(f"**:gray[{name}]**")
    for week_no, week in enumerate(grid.weeks):
        for day_no, (col, cell) in enumerate(zip(st.columns(7), week)):
            if cell.day is None:          # padding day outside this month: leave the cell empty
                continue
            with col.container(border=True, height=140, key=f"cal_cell_{week_no}_{day_no}"):
                label = f"**:blue[{cell.day.day}]** · today" if cell.day == today else f"**{cell.day.day}**"
                st.markdown(label)
                for event in cell.events:
                    title = ui.plain(event["title"][:20] + ("…" if len(event["title"]) > 20 else ""))
                    if st.button(title, key=f"cal_{year}_{month}_{event['event_id']}",
                                 help=event_line(event), width="stretch"):
                        ui.open_item("event", event["event_id"])

    if not month_events:
        ui.empty_state(f"No upcoming events in {grid.title}")
    else:
        st.caption(f"{len(month_events)} upcoming event(s) in {grid.title}. Expired events are not shown.")
