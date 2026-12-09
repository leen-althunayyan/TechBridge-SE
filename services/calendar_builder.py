"""CalendarBuilder (M4): a Sunday-to-Saturday month grid of events (FR-M4-06)."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date


@dataclass
class DayCell:
    """One calendar cell; ``day`` is None for padding cells outside the month."""

    day: date | None
    events: list[dict] = field(default_factory=list)


@dataclass
class MonthGrid:
    """Weeks of seven DayCells for one month."""

    year: int
    month: int
    weeks: list[list[DayCell]]

    @property
    def title(self) -> str:
        return date(self.year, self.month, 1).strftime("%B %Y")


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    """Move ``delta`` months forward (negative for backward)."""
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def build_month(year: int, month: int, events: list[dict]) -> MonthGrid:
    """Place each event on its start date; weeks start on Sunday."""
    by_day: dict[str, list[dict]] = {}
    for event in events:
        by_day.setdefault(str(event["start_at"])[:10], []).append(event)
    weeks = []
    for week in calendar.Calendar(firstweekday=6).monthdatescalendar(year, month):
        weeks.append([
            DayCell(d, by_day.get(d.isoformat(), [])) if d.month == month else DayCell(None)
            for d in week
        ])
    return MonthGrid(year, month, weeks)
