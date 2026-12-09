"""Screen registry (SCR-01 to SCR-21) and the role-based sidebar menu (UI-02 to UI-05, FR-M1-15)."""

from __future__ import annotations

from dataclasses import dataclass

import config


@dataclass(frozen=True)
class Screen:
    """One screen: SRS identifier, page file, title, Material icon and URL path."""

    page_id: str
    file: str
    title: str
    icon: str
    url_path: str


SCREENS: dict[str, Screen] = {s.page_id: s for s in (
    Screen("SCR-01", "pages/m1_landing.py", "Home", ":material/home:", "home"),
    Screen("SCR-02", "pages/m1_register.py", "Create account", ":material/person_add:", "register"),
    Screen("SCR-03", "pages/m1_login.py", "Log in", ":material/login:", "login"),
    Screen("SCR-04", "pages/m1_profile.py", "My Profile", ":material/account_circle:", "profile"),
    Screen("SCR-05", "pages/m2_hub.py", "Summaries & Resources", ":material/menu_book:", "resources"),
    Screen("SCR-06", "pages/m2_detail.py", "Resource Detail", ":material/description:", "resource"),
    Screen("SCR-07", "pages/m2_upload.py", "Upload Resource", ":material/upload_file:", "upload-resource"),
    Screen("SCR-08", "pages/m3_hub.py", "Video Hub", ":material/smart_display:", "videos"),
    Screen("SCR-09", "pages/m3_video.py", "Video", ":material/play_circle:", "video"),
    Screen("SCR-10", "pages/m3_producer_profile.py", "Producer Profile", ":material/badge:", "producer"),
    Screen("SCR-11", "pages/m3_add_video.py", "Add Video", ":material/video_call:", "add-video"),
    Screen("SCR-12", "pages/m4_schedule.py", "Events", ":material/event:", "events"),
    Screen("SCR-13", "pages/m4_detail.py", "Event Detail", ":material/event_note:", "event"),
    Screen("SCR-14", "pages/m4_edit.py", "Create Event", ":material/edit_calendar:", "create-event"),
    Screen("SCR-15", "pages/m5_directory.py", "Training Directory", ":material/work:", "training"),
    Screen("SCR-16", "pages/m5_detail.py", "Training Detail", ":material/business_center:", "training-detail"),
    Screen("SCR-17", "pages/m5_edit.py", "Add Training", ":material/add_business:", "add-training"),
    Screen("SCR-18", "pages/m6_producer_dashboard.py", "Producer Dashboard", ":material/insights:",
           "producer-dashboard"),
    Screen("SCR-19", "pages/m6_consumer_dashboard.py", "Consumer Dashboard", ":material/dashboard:",
           "consumer-dashboard"),
    Screen("SCR-20", "pages/m1_access_denied.py", "Access Denied", ":material/block:", "access-denied"),
    Screen("SCR-21", "pages/m1_logged_out.py", "Logged out", ":material/logout:", "logged-out"),
    Screen("OPS", "pages/ops_maintenance.py", "Maintenance", ":material/build:", "maintenance"),
)}

# Sidebar menus per role (UI-03 to UI-05). The first entry is the role's home page.
MENU = {
    None: [("SCR-01", "Home"), ("SCR-03", "Log in"), ("SCR-02", "Create account")],
    config.ROLE_PRODUCER: [
        ("SCR-18", "Home (Dashboard)"), ("SCR-05", "Summaries & Resources"), ("SCR-08", "Video Hub"),
        ("SCR-12", "Events"), ("SCR-15", "Training Directory"), ("SCR-07", "Upload Resource"),
        ("SCR-11", "Add Video"), ("SCR-14", "Create Event"), ("SCR-17", "Add Training"),
        ("SCR-04", "My Profile"),
    ],
    config.ROLE_CONSUMER: [
        ("SCR-19", "Home (Dashboard)"), ("SCR-05", "Summaries & Resources"), ("SCR-08", "Video Hub"),
        ("SCR-12", "Events"), ("SCR-15", "Training Directory"), ("SCR-04", "My Profile"),
    ],
}

# Detail screens and the session key holding the selected item.
DETAIL_SCREENS = {"resource": "SCR-06", "video": "SCR-09", "event": "SCR-13", "training": "SCR-16"}
SELECTED_KEYS = {"resource": "selected_resource_id", "video": "selected_video_id",
                 "event": "selected_event_id", "training": "selected_training_id",
                 "producer": "selected_producer_id"}
EDIT_KEYS = {"resource": "edit_resource_id", "video": "edit_video_id", "event": "edit_event_id",
             "training": "edit_training_id"}
EDIT_SCREENS = {"resource": "SCR-07", "video": "SCR-11", "event": "SCR-14", "training": "SCR-17"}


def page_path(page_id: str) -> str:
    """File path of a screen, as accepted by ``st.switch_page``."""
    return SCREENS[page_id].file


def menu_for(role: str | None) -> list[tuple[str, str]]:
    """Menu entries (screen ID, label) permitted to a role."""
    return MENU.get(role, MENU[None])
