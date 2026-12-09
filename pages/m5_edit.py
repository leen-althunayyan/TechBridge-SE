"""SCR-17 Add / Edit Training Opportunity (Producer; edit: owner only) — UC-19, UC-08, FR-M5-01 to FR-M5-04."""

from datetime import timedelta

import streamlit as st

import config
from core import timeutil
from core.errors import DomainError
from core.guards import guard_page
from ui import components as ui
from ui import navigation as nav
from ui import state

ctx = guard_page("SCR-17")
svc = state.services()
session = state.session()

edit_id = st.session_state.get(nav.EDIT_KEYS["training"])
current = None
if edit_id is not None:
    try:
        current = svc.training.open_detail(ctx, edit_id)
    except DomainError as exc:
        st.session_state.pop(nav.EDIT_KEYS["training"], None)
        ui.show_error(exc)
        st.stop()
    if not current["is_owner"]:
        st.error("You can only change content you created")
        st.stop()

st.title("Edit training opportunity" if current else "Add training opportunity")
st.caption("Fields marked * are required. The city is required for in-person training.")


def value(field: str) -> str:
    return (current or {}).get(field) or ""


deadline_default = (timeutil.date_from_db(current["application_deadline"]) if current
                    else timeutil.today_riyadh() + timedelta(days=14))

with st.form("training_form"):
    company = st.text_input("Company name *", value=value("company_name"), max_chars=config.COMPANY_MAX)
    title = st.text_input("Opportunity title *", value=value("title"), max_chars=config.TITLE_MAX)
    specs = list(config.SPECIALISATIONS)
    specialisation = st.selectbox("Specialisation *", specs,
                                  index=specs.index(value("specialisation") or specs[0]))
    kinds = list(config.TRAINING_TYPES)
    training_type = st.radio("Training type *", kinds, horizontal=True,
                             index=kinds.index(value("training_type") or kinds[0]))
    city = st.text_input("City", value=value("city"), max_chars=config.CITY_MAX,
                         help="Required when the training type is In-person")
    duration = st.text_input("Duration *", value=value("duration"), max_chars=config.DURATION_MAX,
                             placeholder="for example 8 weeks")
    deadline = st.date_input("Application deadline *", value=deadline_default, format="DD/MM/YYYY")
    url = st.text_input("Application URL *", value=value("application_url"),
                        help="Must start with http:// or https://")
    eligibility = st.text_area("Eligibility", value=value("eligibility"), max_chars=config.ELIGIBILITY_MAX)
    description = st.text_area("Description *", value=value("description"), max_chars=config.DESCRIPTION_MAX)
    submit_col, cancel_col = st.columns(2)
    submitted = submit_col.form_submit_button("Save changes" if current else "Add", type="primary")
    cancelled = cancel_col.form_submit_button("Cancel")

if cancelled:
    st.session_state.pop(nav.EDIT_KEYS["training"], None)
    ui.go("SCR-16" if current else "SCR-15")

if submitted:
    form = {"company_name": company, "title": title, "specialisation": specialisation,
            "training_type": training_type, "city": city, "duration": duration,
            "application_deadline": deadline, "application_url": url, "eligibility": eligibility,
            "description": description}
    try:
        if current:
            svc.training.update(ctx, edit_id, form)
            training_id = edit_id
        else:
            training_id = svc.training.create(ctx, form)
    except DomainError as exc:
        ui.show_error(exc)
    else:
        st.session_state.pop(nav.EDIT_KEYS["training"], None)
        session.flash("success", "Changes saved" if current else "Training opportunity added")
        st.session_state[nav.SELECTED_KEYS["training"]] = training_id
        ui.go("SCR-16")
