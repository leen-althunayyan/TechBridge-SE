"""TechBridge configuration: every limit, list, path and timeout is defined once here (NFR-MAIN-06)."""

from __future__ import annotations

import os
from pathlib import Path

# --------------------------------------------------------------------------- paths
BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = Path(os.environ.get("TECHBRIDGE_STORAGE", BASE_DIR / "storage"))
DB_PATH = STORAGE_DIR / "techbridge.db"
UPLOAD_DIR = STORAGE_DIR / "uploads"
SCHEMA_PATH = BASE_DIR / "data" / "sql" / "001_schema.sql"
SCHEMA_VERSION = 1

# --------------------------------------------------------------------------- time
TIMEZONE = "Asia/Riyadh"  # UTC+03:00, no daylight saving
DB_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DB_DATE_FORMAT = "%Y-%m-%d"
DISPLAY_DATETIME_FORMAT = "%d %b %Y %H:%M"  # 12 Nov 2026 14:30 (UI-15)
DISPLAY_DATE_FORMAT = "%d %b %Y"

# --------------------------------------------------------------------------- database
SQLITE_BUSY_TIMEOUT_MS = 5_000

# --------------------------------------------------------------------------- security (M1)
PBKDF2_ALGORITHM = "sha256"
PBKDF2_ITERATIONS = 210_000          # >= 100,000 required (FR-M1-07, NFR-SEC-01)
SALT_BYTES = 16                      # NFR-SEC-02
MAX_FAILED_LOGINS = 5                # FR-M1-12
LOCKOUT_MINUTES = 5
SESSION_IDLE_TIMEOUT_MIN = 30

ROLE_PRODUCER = "producer"
ROLE_CONSUMER = "consumer"
ROLES = (ROLE_PRODUCER, ROLE_CONSUMER)
ROLE_LABELS = {ROLE_PRODUCER: "Content Producer", ROLE_CONSUMER: "Content Consumer"}

MAJORS = (
    "Computer Science", "Information Technology", "Cybersecurity",
    "Artificial Intelligence", "Computer Engineering", "Other",
)

# Only official Imam Abdulrahman Bin Faisal University addresses may register (name@iau.edu.sa;
# university sub-domains such as name@sub.iau.edu.sa are also accepted).
UNIVERSITY_EMAIL_DOMAIN = "iau.edu.sa"
UNIVERSITY_EMAIL_MESSAGE = (
    "Please use your official Imam Abdulrahman Bin Faisal University email address (ending in @iau.edu.sa)."
)

FULL_NAME_MIN, FULL_NAME_MAX = 2, 100
USERNAME_MIN, USERNAME_MAX = 3, 30
PASSWORD_MIN = 8
BIO_MAX = 300

# --------------------------------------------------------------------------- M2 resources
MAX_UPLOAD_MB = 10
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024   # 10,485,760 bytes
ALLOWED_FILE_TYPES = ("pdf", "docx")
FILE_MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
RESOURCE_CATEGORIES = (
    "Summary", "Lecture Notes", "Exam Revision", "Lab Sheet", "Reference Material", "Other",
)
TITLE_MAX = 150
COURSE_NAME_MAX = 150
INSTRUCTOR_MAX = 100
DESCRIPTION_MAX = 1_000
COURSE_CODE_PATTERN = r"^([A-Za-z]{2,4}) ?(\d{3})$"

# --------------------------------------------------------------------------- M3 videos
TOPIC_MAX = 100
URL_MAX = 500
COMMENT_MAX = 500
REPORT_REASON_MAX = 200
REPORT_THRESHOLD = 3                 # FR-M3-22
YOUTUBE_ID_PATTERN = r"[A-Za-z0-9_-]{11}"
DRIVE_ID_PATTERN = r"[A-Za-z0-9_-]{20,}"

# --------------------------------------------------------------------------- M4 events
EVENT_TYPES = ("Workshop", "Hackathon", "Deadline", "Seminar", "Other")
VENUE_MAX = 200
ORGANISER_MAX = 100
UPCOMING_HIGHLIGHT_DAYS = 7          # FR-M4-11

# --------------------------------------------------------------------------- M5 training
SPECIALISATIONS = (
    "Software Engineering", "Cybersecurity", "Artificial Intelligence & Data Science",
    "Networks & Infrastructure", "Information Systems", "IT Support", "Other",
)
TRAINING_TYPES = ("In-person", "Remote")
COMPANY_MAX = 100
DURATION_MAX = 50
ELIGIBILITY_MAX = 500
CITY_MAX = 100

# --------------------------------------------------------------------------- lists & dashboards
PAGE_SIZE = 10                       # UI-09
RECENT_ACTIVITY_LIMIT = 20           # FR-M6-10
TOP_VIEWED_LIMIT = 10                # FR-M6-03
FOLLOWED_LATEST_ITEMS = 3            # FR-M6-11

ACTIVITY_ACTIONS = (
    "view", "download", "rate", "react", "comment", "bookmark_add", "bookmark_remove",
    "follow", "unfollow", "report",
)
ITEM_TYPES = ("resource", "video", "event", "training")
ITEM_TYPE_LABELS = {"resource": "Resource", "video": "Video", "event": "Event", "training": "Training"}


def get_secret(section: str, key: str, default: str = "") -> str:
    """Read a value from Streamlit secrets, falling back to an environment variable.

    Secrets live only in ``.streamlit/secrets.toml`` (git-ignored) or the Streamlit Cloud
    secrets box (C-07, NFR-SEC-18). The environment variable ``TECHBRIDGE_<SECTION>_<KEY>``
    is a fallback for tests and local scripts.
    """
    env_value = os.environ.get(f"TECHBRIDGE_{section}_{key}".upper())
    if env_value is not None:
        return env_value
    try:
        import streamlit as st  # imported lazily so services and tests run without Streamlit

        return str(st.secrets[section][key])
    except Exception:  # noqa: BLE001 - no secrets file or key: use the default
        return default


def get_pepper() -> str:
    """Return the password pepper (``[auth] pepper``); empty when none is configured."""
    return get_secret("auth", "pepper", "")


def get_maintenance_key() -> str:
    """Return the maintenance-page key (``[ops] maintenance_key``); empty disables the page."""
    return get_secret("ops", "maintenance_key", "")
