"""VideoService (M3): add, list, search, open, edit and delete video links (no file hosting, C-09).

FR-M3-01 to FR-M3-10, FR-M3-23, FR-M3-24, BR-03, BR-08, UC-08 to UC-10.
"""

from __future__ import annotations

import logging

import config
from core import timeutil
from core import validators as v
from core.errors import Conflict, NotFound
from core.guards import require_login, require_owner, require_role
from core.session import UserContext
from data.repositories.engagement_repo import EngagementRepository
from data.repositories.resource_repo import ResourceRepository
from data.repositories.video_repo import VideoRepository
from services.activity_service import ActivityRecorder
from services.common import Page, like_pattern, page_bounds, read, unit_of_work
from services.video_link import parse_video_url

log = logging.getLogger("techbridge.services.videos")
DUPLICATE_MESSAGE = "This video is already on TechBridge"


class DuplicateVideo(Conflict):
    """The link points to a video that is already listed; ``existing_id`` identifies it."""

    def __init__(self, existing_id: int):
        super().__init__(DUPLICATE_MESSAGE, {"url": DUPLICATE_MESSAGE})
        self.existing_id = existing_id


class VideoService:
    """Business rules for the Educational Video Hub."""

    def __init__(self, gateway, bookmarks):
        self.gateway = gateway
        self.bookmarks = bookmarks

    def _validate(self, form: dict) -> dict:
        errors = v.FieldErrors()
        data = {
            "title": v.text(errors, "title", "Title", form.get("title"), max_len=config.TITLE_MAX),
            "course_code": v.course_code(errors, form.get("course_code")),
            "topic": v.text(errors, "topic", "Topic", form.get("topic"), max_len=config.TOPIC_MAX),
            "description": v.text(errors, "description", "Description", form.get("description"),
                                  required=False, max_len=config.DESCRIPTION_MAX) or None,
        }
        url = v.clean(form.get("url"))
        if not url:
            errors.add("url", "Video URL is required.")
        errors.raise_if_any()
        parsed = parse_video_url(url)
        data.update(original_url=url, platform=parsed.platform, external_id=parsed.external_id,
                    embed_url=parsed.embed_url)
        return data

    # ------------------------------------------------------------------ add (UC-09)
    def add(self, ctx: UserContext | None, form: dict) -> int:
        """Validate the link and metadata, reject duplicates, store the link only."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        data = self._validate(form)
        with unit_of_work(self.gateway, "The video could not be saved. Please try again.") as conn:
            existing = VideoRepository.find_by_external(conn, data["platform"], data["external_id"])
            if existing:
                raise DuplicateVideo(existing["video_id"])
            ResourceRepository.ensure_course(conn, data["course_code"], data["course_code"])
            video_id = VideoRepository.insert(conn, {**data, "producer_id": ctx.user_id,
                                                     "added_at": timeutil.now_db()})
        log.info("Video %s added by %s (%s)", video_id, ctx.user_id, data["platform"])
        return video_id

    # ------------------------------------------------------------------ list (UC-10)
    def search(self, ctx: UserContext | None, *, keyword: str | None = None,
               course_code: str | None = None, topic: str | None = None, page: int = 1) -> Page:
        require_login(ctx)
        page, limit, offset = page_bounds(page)
        rows, total = read(self.gateway, VideoRepository.search, keyword=like_pattern(keyword),
                           course_code=course_code or None, topic=topic or None,
                           limit=limit, offset=offset)
        return Page(rows, total, page)

    def filter_options(self, ctx: UserContext | None) -> dict:
        require_login(ctx)
        return read(self.gateway, VideoRepository.filter_options)

    def open_detail(self, ctx: UserContext | None, video_id: int, count_view: bool = False) -> dict:
        """Video page data: summary, my rating/reaction, follow, bookmark, report and comments."""
        ctx = require_login(ctx)
        video_id = int(video_id)
        if count_view:
            with unit_of_work(self.gateway) as conn:
                if VideoRepository.get(conn, video_id) is None:
                    raise NotFound("This video is no longer available")
                VideoRepository.increment_view(conn, video_id)
                ActivityRecorder.record(conn, ctx, "view", "video", video_id)
        with self.gateway.connection() as conn:
            video = VideoRepository.get(conn, video_id)
            if video is None:
                raise NotFound("This video is no longer available")
            summary = EngagementRepository.summary(conn, video_id)
            video.update(summary)
            video["followers"] = EngagementRepository.follower_count(conn, video["producer_id"])
            video["comments"] = EngagementRepository.comments(conn, video_id)
            video["is_owner"] = video["producer_id"] == ctx.user_id
            video["reported_unavailable"] = summary["reports"] >= config.REPORT_THRESHOLD
            if ctx.is_consumer:
                video["my_rating"] = EngagementRepository.my_rating(conn, video_id, ctx.user_id)
                video["my_reaction"] = EngagementRepository.my_reaction(conn, video_id, ctx.user_id)
                video["is_following"] = EngagementRepository.is_following(conn, ctx.user_id,
                                                                          video["producer_id"])
                video["has_reported"] = EngagementRepository.has_reported(conn, video_id, ctx.user_id)
            else:
                video.update(my_rating=None, my_reaction=None, is_following=False, has_reported=False)
        video["is_bookmarked"] = self.bookmarks.is_bookmarked(ctx, "video", video_id)
        return video

    # ------------------------------------------------------------------ edit & delete (UC-08)
    def update(self, ctx: UserContext | None, video_id: int, form: dict) -> None:
        """Owner edits metadata/URL; a changed link is re-validated and its reports cleared (FR-M3-23)."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, VideoRepository.get, int(video_id))
        if current is None:
            raise NotFound("This video is no longer available")
        require_owner(ctx, current["producer_id"])
        data = self._validate(form)
        with unit_of_work(self.gateway, "Changes could not be saved. Please try again.") as conn:
            existing = VideoRepository.find_by_external(conn, data["platform"], data["external_id"])
            if existing and existing["video_id"] != int(video_id):
                raise DuplicateVideo(existing["video_id"])
            ResourceRepository.ensure_course(conn, data["course_code"], data["course_code"])
            link_changed = (data["platform"], data["external_id"]) != (current["platform"],
                                                                      current["external_id"])
            VideoRepository.update(conn, int(video_id), {**data, "updated_at": timeutil.now_db()})
            if link_changed:
                EngagementRepository.clear_reports(conn, int(video_id))

    def delete(self, ctx: UserContext | None, video_id: int) -> None:
        """Owner deletes the video with its ratings, reactions, comments, bookmarks and reports (FR-M3-24)."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, VideoRepository.get, int(video_id))
        if current is None:
            raise NotFound("This video is no longer available")
        require_owner(ctx, current["producer_id"])
        with unit_of_work(self.gateway, "The video could not be deleted. Please try again.") as conn:
            VideoRepository.delete(conn, int(video_id))
        log.info("Video %s deleted by its owner %s", video_id, ctx.user_id)

    def by_producer(self, ctx: UserContext | None, producer_id: int) -> list[dict]:
        require_login(ctx)
        return read(self.gateway, VideoRepository.by_producer, int(producer_id))
