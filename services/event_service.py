"""EventService (M4): create, list, calendar, detail, edit and delete academic events.

Expired events (``expires_at`` earlier than now in Asia/Riyadh) are hidden from every list,
calendar and search, but kept in the database for their creator (BR-06, FR-M4-09, FR-M4-10).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import config
from core import timeutil
from core import validators as v
from core.errors import NotFound, ValidationError
from core.guards import require_login, require_owner, require_role
from core.session import UserContext
from data.repositories.bookmark_repo import BookmarkRepository
from data.repositories.event_repo import EventRepository
from services.activity_service import ActivityRecorder
from services.calendar_builder import MonthGrid, build_month
from services.common import Page, page_bounds, read, unit_of_work

log = logging.getLogger("techbridge.services.events")
DATES_MESSAGE = "The event must start in the future and end after it starts"


class EventService:
    """Business rules for the Events Schedule."""

    def __init__(self, gateway, bookmarks):
        self.gateway = gateway
        self.bookmarks = bookmarks

    @staticmethod
    def status_of(event: dict, now: str | None = None) -> str:
        """``Active`` or ``Expired`` at ``now`` (Riyadh time)."""
        now = now or timeutil.now_db()
        return "Expired" if event["expires_at"] < now else "Active"

    def _validate(self, form: dict, *, original_start: str | None = None) -> dict:
        errors = v.FieldErrors()
        event_type = v.choice(errors, "event_type", "Event type", form.get("event_type"), config.EVENT_TYPES)
        data = {
            "title": v.text(errors, "title", "Title", form.get("title"), max_len=config.TITLE_MAX),
            "event_type": event_type,
            "venue": v.text(errors, "venue", "Venue", form.get("venue"), required=False,
                            max_len=config.VENUE_MAX) or None,
            "online_url": v.http_url(errors, "online_url", "Online link", form.get("online_url"),
                                     required=False) or None,
            "organiser": v.text(errors, "organiser", "Organiser", form.get("organiser"),
                                max_len=config.ORGANISER_MAX),
            "description": v.text(errors, "description", "Description", form.get("description"),
                                  max_len=config.DESCRIPTION_MAX),
            "registration_url": v.http_url(errors, "registration_url", "Registration link",
                                           form.get("registration_url"), required=False) or None,
        }
        start, expiry = form.get("start_at"), form.get("expires_at")
        if not isinstance(start, datetime) or not isinstance(expiry, datetime):
            errors.add("start_at", "Start and expiry date and time are required.")
        else:
            start_db, expiry_db = timeutil.to_db(start), timeutil.to_db(expiry)
            start_changed = original_start is None or start_db != original_start
            if start_changed and start < timeutil.now_riyadh():
                errors.add("start_at", DATES_MESSAGE)
            if expiry < start or (expiry == start and event_type != "Deadline"):
                errors.add("expires_at", DATES_MESSAGE)
            data["start_at"], data["expires_at"] = start_db, expiry_db
        if event_type and event_type != "Deadline" and not data["venue"] and not data["online_url"]:
            errors.add("venue", "Please enter a venue or an online link.")
        errors.raise_if_any()
        return data

    # ------------------------------------------------------------------ create (UC-16)
    def create(self, ctx: UserContext | None, form: dict) -> int:
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        data = self._validate(form)
        with unit_of_work(self.gateway, "The event could not be saved. Please try again.") as conn:
            event_id = EventRepository.insert(conn, {**data, "creator_id": ctx.user_id,
                                                     "created_at": timeutil.now_db()})
        log.info("Event %s created by %s", event_id, ctx.user_id)
        return event_id

    # ------------------------------------------------------------------ list & calendar (UC-17, UC-18)
    def upcoming(self, ctx: UserContext | None, *, types: list[str] | None = None,
                 date_from=None, date_to=None, page: int = 1) -> Page:
        """Non-expired events in ascending start order; ``this_week`` marks the 7-day highlight."""
        require_login(ctx)
        now = timeutil.now_riyadh()
        page, limit, offset = page_bounds(page)
        rows, total = read(self.gateway, EventRepository.upcoming, now=timeutil.to_db(now),
                           types=list(types or []) or None,
                           date_from=timeutil.date_to_db(date_from) if date_from else None,
                           date_to=timeutil.date_to_db(date_to) if date_to else None,
                           limit=limit, offset=offset)
        horizon = timeutil.to_db(now + timedelta(days=config.UPCOMING_HIGHLIGHT_DAYS))
        for row in rows:
            row["this_week"] = row["start_at"] <= horizon
        return Page(rows, total, page)

    def month_view(self, ctx: UserContext | None, year: int, month: int,
                   types: list[str] | None = None) -> MonthGrid:
        require_login(ctx)
        events = read(self.gateway, EventRepository.in_month, now=timeutil.now_db(),
                      month_prefix=f"{int(year):04d}-{int(month):02d}", types=list(types or []) or None)
        return build_month(int(year), int(month), events)

    # ------------------------------------------------------------------ detail
    def open_detail(self, ctx: UserContext | None, event_id: int, count_view: bool = False) -> dict:
        """Event detail. An expired event is visible only to its creator and its bookmarkers (read-only)."""
        ctx = require_login(ctx)
        event = read(self.gateway, EventRepository.get, int(event_id))
        if event is None:
            raise NotFound("This event is no longer available.")
        event["status"] = self.status_of(event)
        event["is_owner"] = event["creator_id"] == ctx.user_id
        event["is_bookmarked"] = self.bookmarks.is_bookmarked(ctx, "event", int(event_id))
        if event["status"] == "Expired" and not (event["is_owner"] or event["is_bookmarked"]):
            raise NotFound("This event has expired.")
        if count_view:
            with unit_of_work(self.gateway) as conn:
                EventRepository.increment_view(conn, int(event_id))
                ActivityRecorder.record(conn, ctx, "view", "event", int(event_id))
        return event

    # ------------------------------------------------------------------ edit & delete (UC-08)
    def update(self, ctx: UserContext | None, event_id: int, form: dict) -> None:
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, EventRepository.get, int(event_id))
        if current is None:
            raise NotFound("This event is no longer available.")
        require_owner(ctx, current["creator_id"])
        data = self._validate(form, original_start=current["start_at"])
        with unit_of_work(self.gateway, "Changes could not be saved. Please try again.") as conn:
            EventRepository.update(conn, int(event_id), {**data, "updated_at": timeutil.now_db()})

    def delete(self, ctx: UserContext | None, event_id: int) -> None:
        """Owner deletes the event with its bookmarks and related activities."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, EventRepository.get, int(event_id))
        if current is None:
            raise NotFound("This event is no longer available.")
        require_owner(ctx, current["creator_id"])
        with unit_of_work(self.gateway, "The event could not be deleted. Please try again.") as conn:
            EventRepository.delete(conn, int(event_id))
        log.info("Event %s deleted by its owner %s", event_id, ctx.user_id)

    def by_creator(self, ctx: UserContext | None, creator_id: int, active_only: bool = True) -> list[dict]:
        require_login(ctx)
        return read(self.gateway, EventRepository.by_creator, int(creator_id),
                    now=timeutil.now_db() if active_only else None)

    def bookmark_count(self, event_id: int) -> int:
        return read(self.gateway, BookmarkRepository.count_for_item, "event", int(event_id))

    @staticmethod
    def check_types(types: list[str]) -> list[str]:
        """Keep only valid event types (filter input)."""
        bad = [t for t in types if t not in config.EVENT_TYPES]
        if bad:
            raise ValidationError("Unknown event type.")
        return types
