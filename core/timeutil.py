"""Asia/Riyadh (UTC+03:00) clock and formatting helpers.

Every service reads the time through :func:`now_riyadh` / :func:`today_riyadh`, so tests can
fix the clock with ``monkeypatch.setattr(core.timeutil, "now_riyadh", ...)`` (STS 1.5).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import config

try:  # zoneinfo needs the tzdata package on Windows; Saudi Arabia has no DST, so +03:00 is exact
    from zoneinfo import ZoneInfo

    RIYADH = ZoneInfo(config.TIMEZONE)
except Exception:  # noqa: BLE001
    RIYADH = timezone(timedelta(hours=3), "Asia/Riyadh")


def now_riyadh() -> datetime:
    """Current date and time in Asia/Riyadh, timezone-aware, without microseconds."""
    return datetime.now(timezone.utc).astimezone(RIYADH).replace(microsecond=0)


def today_riyadh() -> date:
    """Current calendar date in Asia/Riyadh (uses :func:`now_riyadh`, so it follows a fixed clock)."""
    return now_riyadh().date()


def to_db(value: datetime) -> str:
    """Format a datetime for storage as ``YYYY-MM-DD HH:MM:SS`` Riyadh time."""
    if value.tzinfo is not None:
        value = value.astimezone(RIYADH)
    return value.strftime(config.DB_DATETIME_FORMAT)


def date_to_db(value: date) -> str:
    """Format a date for storage as ``YYYY-MM-DD``."""
    return value.strftime(config.DB_DATE_FORMAT)


def now_db() -> str:
    """Current Riyadh time, formatted for the database."""
    return to_db(now_riyadh())


def from_db(value: str | None) -> datetime | None:
    """Parse a stored timestamp into a timezone-aware Riyadh datetime."""
    if not value:
        return None
    return datetime.strptime(value, config.DB_DATETIME_FORMAT).replace(tzinfo=RIYADH)


def date_from_db(value: str | None) -> date | None:
    """Parse a stored ``YYYY-MM-DD`` date."""
    if not value:
        return None
    return datetime.strptime(value[:10], config.DB_DATE_FORMAT).date()


def combine(day: date, clock) -> datetime:
    """Combine a date and a time chosen in the UI into a Riyadh datetime."""
    return datetime.combine(day, clock).replace(tzinfo=RIYADH, second=0, microsecond=0)


def display(value: str | datetime | None) -> str:
    """Show a timestamp as ``12 Nov 2026 14:30`` (UI-15)."""
    parsed = from_db(value) if isinstance(value, str) else value
    return parsed.strftime(config.DISPLAY_DATETIME_FORMAT) if parsed else "—"


def display_date(value: str | date | None) -> str:
    """Show a date as ``12 Nov 2026``."""
    parsed = date_from_db(value) if isinstance(value, str) else value
    return parsed.strftime(config.DISPLAY_DATE_FORMAT) if parsed else "—"
