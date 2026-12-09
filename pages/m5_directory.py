"""SCR-15 Training Directory (Producer, Consumer) — UC-20, UC-18, FR-M5-05 to FR-M5-07, FR-M5-10.

Closed entries (deadline earlier than today, Asia/Riyadh) are excluded at every load (BR-07).
"""

import streamlit as st

import config
from core import timeutil
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-15")
svc = state.services()
ALL = "All"
FILTER_KEYS = ("trn_keyword", "trn_spec", "trn_type")

title_col, action_col = st.columns([4, 1], vertical_alignment="bottom")
title_col.title("Training Directory")
if ctx.is_producer and action_col.button("Add training", type="primary", icon=":material/add_business:"):
    ui.start_create("training")


def _clear() -> None:
    for key in FILTER_KEYS:
        st.session_state.pop(key, None)
    ui.reset_page("training")


keyword = st.text_input("Search", key="trn_keyword", placeholder="Company, title or description")
c1, c2, c3 = st.columns([2, 2, 1], vertical_alignment="bottom")
specialisation = c1.selectbox("Specialisation", [ALL, *config.SPECIALISATIONS], key="trn_spec")
training_type = c2.radio("Training type", [ALL, *config.TRAINING_TYPES], horizontal=True, key="trn_type")
c3.button("Clear", on_click=_clear, icon=":material/filter_alt_off:")

criteria = (keyword, specialisation, training_type)
if st.session_state.get("trn_criteria") != criteria:
    st.session_state["trn_criteria"] = criteria
    ui.reset_page("training")

result = svc.training.directory(ctx, keyword=keyword,
                                specialisation=None if specialisation == ALL else specialisation,
                                training_type=None if training_type == ALL else training_type,
                                page=int(st.session_state.get("page_training", 1)))
if result.total == 0:
    ui.empty_state("No training opportunities match your search")
else:
    st.caption(f"{result.total} open opportunit{'y' if result.total == 1 else 'ies'} · nearest deadline first")
    for entry in result.items:
        with st.container(border=True):
            info, button = st.columns([5, 1], vertical_alignment="center")
            info.markdown(f"**{ui.plain(entry['title'])}** — {ui.plain(entry['company_name'])}")
            city = ui.plain(entry["city"]) if entry["city"] else "—"
            info.caption(f"{entry['specialisation']} · {entry['training_type']} · {city} · "
                         f"Deadline {timeutil.display_date(entry['application_deadline'])}")
            if button.button("Details", key=f"training_{entry['training_id']}"):
                ui.open_item("training", entry["training_id"])
    ui.paginator("training", result.pages)
