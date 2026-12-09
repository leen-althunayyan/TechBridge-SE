"""TrainingService (M5): add, list, search, detail, edit and delete training opportunities.

Entries whose application deadline is earlier than today (Asia/Riyadh) are closed and hidden
from the directory, but kept for their creator (BR-07, FR-M5-10). "Apply" only opens the
company's own URL in a new tab; TechBridge sends no application data (FR-M5-09).
"""

from __future__ import annotations

import logging
from datetime import date

import config
from core import timeutil
from core import validators as v
from core.errors import NotFound
from core.guards import require_login, require_owner, require_role
from core.session import UserContext
from data.repositories.training_repo import TrainingRepository
from services.activity_service import ActivityRecorder
from services.common import Page, like_pattern, page_bounds, read, unit_of_work

log = logging.getLogger("techbridge.services.training")


class TrainingService:
    """Business rules for the Training Company Directory."""

    def __init__(self, gateway, bookmarks):
        self.gateway = gateway
        self.bookmarks = bookmarks

    @staticmethod
    def status_of(entry: dict, today: str | None = None) -> str:
        """``Open`` or ``Closed`` on ``today`` (the deadline day itself is still open)."""
        today = today or timeutil.date_to_db(timeutil.today_riyadh())
        return "Closed" if entry["application_deadline"] < today else "Open"

    def _validate(self, form: dict, *, original_deadline: str | None = None) -> dict:
        errors = v.FieldErrors()
        training_type = v.choice(errors, "training_type", "Training type", form.get("training_type"),
                                 config.TRAINING_TYPES)
        city = v.text(errors, "city", "City", form.get("city"), required=False, max_len=config.CITY_MAX)
        if training_type == "In-person" and not city:
            errors.add("city", "Please enter the city for in-person training")
        data = {
            "company_name": v.text(errors, "company_name", "Company name", form.get("company_name"),
                                   max_len=config.COMPANY_MAX),
            "title": v.text(errors, "title", "Opportunity title", form.get("title"), max_len=config.TITLE_MAX),
            "specialisation": v.choice(errors, "specialisation", "Specialisation",
                                       form.get("specialisation"), config.SPECIALISATIONS),
            "training_type": training_type,
            "city": city or None,
            "duration": v.text(errors, "duration", "Duration", form.get("duration"),
                               max_len=config.DURATION_MAX),
            "application_url": v.http_url(errors, "application_url", "Application URL",
                                          form.get("application_url")),
            "eligibility": v.text(errors, "eligibility", "Eligibility", form.get("eligibility"),
                                  required=False, max_len=config.ELIGIBILITY_MAX) or None,
            "description": v.text(errors, "description", "Description", form.get("description"),
                                  max_len=config.DESCRIPTION_MAX),
        }
        deadline = form.get("application_deadline")
        if not isinstance(deadline, date):
            errors.add("application_deadline", "Application deadline is required.")
        else:
            deadline_db = timeutil.date_to_db(deadline)
            changed = original_deadline is None or deadline_db != original_deadline
            if changed and deadline < timeutil.today_riyadh():
                errors.add("application_deadline", "The application deadline cannot be in the past.")
            data["application_deadline"] = deadline_db
        errors.raise_if_any()
        return data

    def create(self, ctx: UserContext | None, form: dict) -> int:
        """Add a training opportunity (UC-19)."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        data = self._validate(form)
        with unit_of_work(self.gateway, "The entry could not be saved. Please try again.") as conn:
            training_id = TrainingRepository.insert(conn, {**data, "creator_id": ctx.user_id,
                                                           "created_at": timeutil.now_db()})
        log.info("Training entry %s created by %s", training_id, ctx.user_id)
        return training_id

    def directory(self, ctx: UserContext | None, *, keyword: str | None = None,
                  specialisation: str | None = None, training_type: str | None = None,
                  page: int = 1) -> Page:
        """Open entries, nearest deadline first, with keyword and filters (UC-20)."""
        require_login(ctx)
        page, limit, offset = page_bounds(page)
        rows, total = read(self.gateway, TrainingRepository.directory,
                           today=timeutil.date_to_db(timeutil.today_riyadh()),
                           keyword=like_pattern(keyword), specialisation=specialisation or None,
                           training_type=training_type or None, limit=limit, offset=offset)
        return Page(rows, total, page)

    def open_detail(self, ctx: UserContext | None, training_id: int, count_view: bool = False) -> dict:
        """Entry detail; a closed entry is visible only to its creator and its bookmarkers."""
        ctx = require_login(ctx)
        entry = read(self.gateway, TrainingRepository.get, int(training_id))
        if entry is None:
            raise NotFound("This training opportunity is no longer available.")
        entry["status"] = self.status_of(entry)
        entry["is_owner"] = entry["creator_id"] == ctx.user_id
        entry["is_bookmarked"] = self.bookmarks.is_bookmarked(ctx, "training", int(training_id))
        if entry["status"] == "Closed" and not (entry["is_owner"] or entry["is_bookmarked"]):
            raise NotFound("This training opportunity is closed.")
        if count_view:
            with unit_of_work(self.gateway) as conn:
                TrainingRepository.increment_view(conn, int(training_id))
                ActivityRecorder.record(conn, ctx, "view", "training", int(training_id))
        return entry

    def update(self, ctx: UserContext | None, training_id: int, form: dict) -> None:
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, TrainingRepository.get, int(training_id))
        if current is None:
            raise NotFound("This training opportunity is no longer available.")
        require_owner(ctx, current["creator_id"])
        data = self._validate(form, original_deadline=current["application_deadline"])
        with unit_of_work(self.gateway, "Changes could not be saved. Please try again.") as conn:
            TrainingRepository.update(conn, int(training_id), {**data, "updated_at": timeutil.now_db()})

    def delete(self, ctx: UserContext | None, training_id: int) -> None:
        """Owner deletes the entry with its bookmarks and related activities."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, TrainingRepository.get, int(training_id))
        if current is None:
            raise NotFound("This training opportunity is no longer available.")
        require_owner(ctx, current["creator_id"])
        with unit_of_work(self.gateway, "The entry could not be deleted. Please try again.") as conn:
            TrainingRepository.delete(conn, int(training_id))
        log.info("Training entry %s deleted by its owner %s", training_id, ctx.user_id)

    def by_creator(self, ctx: UserContext | None, creator_id: int, open_only: bool = True) -> list[dict]:
        require_login(ctx)
        return read(self.gateway, TrainingRepository.by_creator, int(creator_id),
                    today=timeutil.date_to_db(timeutil.today_riyadh()) if open_only else None)
