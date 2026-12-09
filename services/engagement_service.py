"""EngagementService (M3): ratings, reactions, comments, follows and broken-link reports.

All actions are Consumer-only (BR-08); every one is written to the activity history.
FR-M3-11 to FR-M3-22, BR-04, BR-05, UC-11 to UC-14.
"""

from __future__ import annotations

import config
from core import timeutil
from core import validators as v
from core.errors import Conflict, NotFound, ValidationError
from core.guards import require_owner, require_role
from core.session import UserContext
from data.repositories.engagement_repo import EngagementRepository
from data.repositories.user_repo import UserRepository
from data.repositories.video_repo import VideoRepository
from services.activity_service import ActivityRecorder
from services.common import read, unit_of_work

GONE = "This video is no longer available"


class EngagementService:
    """Consumer engagement with videos and Producers."""

    def __init__(self, gateway):
        self.gateway = gateway

    @staticmethod
    def _video(conn, video_id: int) -> dict:
        video = VideoRepository.get(conn, int(video_id))
        if video is None:
            raise NotFound(GONE)
        return video

    def rate(self, ctx: UserContext | None, video_id: int, stars: int) -> dict:
        """Store or replace the Consumer's 1–5 star rating; return the new summary (BR-04)."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        try:
            stars = int(stars)
        except (TypeError, ValueError):
            stars = 0
        if not 1 <= stars <= 5:
            raise ValidationError("Please choose a rating from 1 to 5 stars.")
        with unit_of_work(self.gateway) as conn:
            self._video(conn, video_id)
            EngagementRepository.upsert_rating(conn, int(video_id), ctx.user_id, stars, timeutil.now_db())
            ActivityRecorder.record(conn, ctx, "rate", "video", int(video_id), f"{stars} stars")
            return EngagementRepository.summary(conn, int(video_id))

    def react(self, ctx: UserContext | None, video_id: int, kind: str) -> str | None:
        """Like/dislike toggle: none → kind; same → none; other → kind (BR-05). Return the new state."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        if kind not in ("like", "dislike"):
            raise ValidationError("Unknown reaction.")
        with unit_of_work(self.gateway) as conn:
            self._video(conn, video_id)
            current = EngagementRepository.my_reaction(conn, int(video_id), ctx.user_id)
            if current == kind:
                EngagementRepository.clear_reaction(conn, int(video_id), ctx.user_id)
                new_state = None
            else:
                EngagementRepository.set_reaction(conn, int(video_id), ctx.user_id, kind, timeutil.now_db())
                new_state = kind
            ActivityRecorder.record(conn, ctx, "react", "video", int(video_id), new_state or f"{kind} removed")
        return new_state

    def post_comment(self, ctx: UserContext | None, video_id: int, text: str) -> int:
        """Post a 1–500 character comment, shown as plain text (FR-M3-15, NFR-SEC-14)."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        body = v.clean(text)
        if not 1 <= len(body) <= config.COMMENT_MAX:
            raise ValidationError("Comments must be 1 to 500 characters", {"comment": "1–500 characters"})
        with unit_of_work(self.gateway) as conn:
            self._video(conn, video_id)
            comment_id = EngagementRepository.add_comment(conn, int(video_id), ctx.user_id, body,
                                                          timeutil.now_db())
            ActivityRecorder.record(conn, ctx, "comment", "video", int(video_id))
        return comment_id

    def delete_comment(self, ctx: UserContext | None, comment_id: int) -> None:
        """A Consumer deletes their own comment only (FR-M3-17, BR-03)."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        with unit_of_work(self.gateway) as conn:
            comment = EngagementRepository.get_comment(conn, int(comment_id))
            if comment is None:
                raise NotFound("This comment no longer exists.")
            require_owner(ctx, comment["consumer_id"])
            EngagementRepository.delete_comment(conn, int(comment_id))

    def toggle_follow(self, ctx: UserContext | None, producer_id: int) -> bool:
        """Follow or unfollow a Producer; return True when now following (FR-M3-18)."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        with unit_of_work(self.gateway) as conn:
            producer = UserRepository.get(conn, int(producer_id))
            if producer is None or producer["role"] != config.ROLE_PRODUCER:
                raise NotFound("This Producer profile is not available.")
            if EngagementRepository.is_following(conn, ctx.user_id, int(producer_id)):
                EngagementRepository.unfollow(conn, ctx.user_id, int(producer_id))
                ActivityRecorder.record(conn, ctx, "unfollow", "producer", int(producer_id))
                return False
            EngagementRepository.follow(conn, ctx.user_id, int(producer_id), timeutil.now_db())
            ActivityRecorder.record(conn, ctx, "follow", "producer", int(producer_id))
            return True

    def is_following(self, ctx: UserContext | None, producer_id: int) -> bool:
        if ctx is None or not ctx.is_consumer:
            return False
        return read(self.gateway, EngagementRepository.is_following, ctx.user_id, int(producer_id))

    def follower_count(self, producer_id: int) -> int:
        return read(self.gateway, EngagementRepository.follower_count, int(producer_id))

    def report_broken(self, ctx: UserContext | None, video_id: int, reason: str | None = None) -> int:
        """Report a broken link once per Consumer per video; return the number of distinct reports."""
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        reason = v.clean(reason) or None
        if reason and len(reason) > config.REPORT_REASON_MAX:
            raise ValidationError("Reason must be 200 characters or fewer",
                                  {"reason": "Reason must be 200 characters or fewer"})
        with unit_of_work(self.gateway) as conn:
            self._video(conn, video_id)
            if EngagementRepository.has_reported(conn, int(video_id), ctx.user_id):
                raise Conflict("You have already reported this video")
            EngagementRepository.add_report(conn, int(video_id), ctx.user_id, reason, timeutil.now_db())
            ActivityRecorder.record(conn, ctx, "report", "video", int(video_id), reason)
            return EngagementRepository.summary(conn, int(video_id))["reports"]
