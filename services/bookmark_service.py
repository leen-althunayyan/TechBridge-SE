"""BookmarkService (shared M2–M6): Consumer-only bookmarks for the four content types (UC-15)."""

from __future__ import annotations

import config
from core import timeutil
from core.errors import NotFound, ValidationError
from core.guards import require_role
from core.session import UserContext
from data.repositories.bookmark_repo import BookmarkRepository
from data.repositories.event_repo import EventRepository
from data.repositories.resource_repo import ResourceRepository
from data.repositories.training_repo import TrainingRepository
from data.repositories.video_repo import VideoRepository
from services.activity_service import ActivityRecorder
from services.common import read, unit_of_work

_GETTERS = {
    "resource": ResourceRepository.get,
    "video": VideoRepository.get,
    "event": EventRepository.get,
    "training": TrainingRepository.get,
}


class BookmarkService:
    """Toggle, remove and list bookmarks; every change is recorded as an activity."""

    def __init__(self, gateway):
        self.gateway = gateway

    @staticmethod
    def _check_type(item_type: str) -> None:
        if item_type not in config.ITEM_TYPES:
            raise ValidationError("Unknown content type.")

    def is_bookmarked(self, ctx: UserContext | None, item_type: str, item_id: int) -> bool:
        """True when the Consumer has bookmarked the item (always False for Producers)."""
        if ctx is None or not ctx.is_consumer:
            return False
        self._check_type(item_type)
        return read(self.gateway, BookmarkRepository.exists, ctx.user_id, item_type, int(item_id))

    def toggle(self, ctx: UserContext | None, item_type: str, item_id: int) -> bool:
        """Add or remove a bookmark; return True when the item is now bookmarked (BR-08)."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        self._check_type(item_type)
        with unit_of_work(self.gateway) as conn:
            if _GETTERS[item_type](conn, int(item_id)) is None:
                raise NotFound()
            if BookmarkRepository.exists(conn, ctx.user_id, item_type, int(item_id)):
                BookmarkRepository.remove(conn, ctx.user_id, item_type, int(item_id))
                ActivityRecorder.record(conn, ctx, "bookmark_remove", item_type, int(item_id))
                return False
            BookmarkRepository.add(conn, ctx.user_id, item_type, int(item_id), timeutil.now_db())
            ActivityRecorder.record(conn, ctx, "bookmark_add", item_type, int(item_id))
            return True

    def remove(self, ctx: UserContext | None, item_type: str, item_id: int) -> None:
        """Remove a bookmark from the Consumer dashboard (FR-M6-09)."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        self._check_type(item_type)
        with unit_of_work(self.gateway) as conn:
            if BookmarkRepository.exists(conn, ctx.user_id, item_type, int(item_id)):
                BookmarkRepository.remove(conn, ctx.user_id, item_type, int(item_id))
                ActivityRecorder.record(conn, ctx, "bookmark_remove", item_type, int(item_id))

    def list_for(self, ctx: UserContext | None, item_type: str) -> list[dict]:
        """The Consumer's bookmarks of one type, with Expired/Closed status labels."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        self._check_type(item_type)
        rows = read(self.gateway, BookmarkRepository.list_for, ctx.user_id, item_type)
        now, today = timeutil.now_db(), timeutil.date_to_db(timeutil.today_riyadh())
        for row in rows:
            if row.get("expires_at"):
                row["status"] = "Expired" if row["expires_at"] < now else "Active"
            elif row.get("deadline"):
                row["status"] = "Closed" if row["deadline"] < today else "Open"
            else:
                row["status"] = ""
        return rows
