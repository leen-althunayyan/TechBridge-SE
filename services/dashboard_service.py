"""DashboardService (M6): Producer analytics and the Consumer dashboard.

Every figure is computed from the database on each load and shaped with Pandas (FR-M6-02);
every query is filtered by the logged-in account's ID (FR-M6-12, FR-M1-28, NFR-SEC-10).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

import config
from core import timeutil
from core.guards import require_role
from core.session import UserContext
from data.repositories.activity_repo import ActivityRepository
from data.repositories.analytics_repo import AnalyticsRepository
from data.repositories.engagement_repo import EngagementRepository
from data.repositories.event_repo import EventRepository
from data.repositories.resource_repo import ResourceRepository
from data.repositories.training_repo import TrainingRepository
from data.repositories.video_repo import VideoRepository
from services.common import read

ACTION_LABELS = {
    "view": "Viewed", "download": "Downloaded", "rate": "Rated", "react": "Reacted to",
    "comment": "Commented on", "bookmark_add": "Bookmarked", "bookmark_remove": "Removed bookmark",
    "follow": "Followed", "unfollow": "Unfollowed", "report": "Reported",
}


@dataclass
class ProducerDashboard:
    """Data for SCR-18."""

    metrics: dict
    top_views: pd.DataFrame
    monthly: pd.DataFrame
    items: pd.DataFrame
    reports: pd.DataFrame

    @property
    def is_empty(self) -> bool:
        return self.items.empty


@dataclass
class ConsumerDashboard:
    """Data for SCR-19."""

    recent_activity: pd.DataFrame
    followed: list[dict] = field(default_factory=list)
    likes: list[dict] = field(default_factory=list)
    dislikes: list[dict] = field(default_factory=list)


class DashboardService:
    """Builds both dashboards."""

    def __init__(self, gateway, bookmarks):
        self.gateway = gateway
        self.bookmarks = bookmarks

    # ------------------------------------------------------------------ Producer (UC-21)
    def producer_dashboard(self, ctx: UserContext | None) -> ProducerDashboard:
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        with self.gateway.connection() as conn:
            totals = AnalyticsRepository.producer_totals(conn, ctx.user_id)
            rows = AnalyticsRepository.producer_items(conn, ctx.user_id)
            reports = AnalyticsRepository.producer_reports(conn, ctx.user_id)

        items = pd.DataFrame(rows, columns=["item_type", "item_id", "title", "published_at", "views",
                                            "downloads", "likes", "dislikes", "avg_rating",
                                            "expires_at", "deadline"])
        now, today = timeutil.now_db(), timeutil.date_to_db(timeutil.today_riyadh())

        def status(row) -> str:
            if row["item_type"] == "event":
                return "Expired" if row["expires_at"] < now else "Active"
            if row["item_type"] == "training":
                return "Closed" if row["deadline"] < today else "Active"
            return "Active"

        if not items.empty:
            items["status"] = items.apply(status, axis=1)
            items["type"] = items["item_type"].map(config.ITEM_TYPE_LABELS)
        else:
            items["status"] = pd.Series(dtype="object")
            items["type"] = pd.Series(dtype="object")

        metrics = {
            "Resources": int(totals["resources"]), "Videos": int(totals["videos"]),
            "Events": int(totals["events"]), "Training entries": int(totals["trainings"]),
            "Views": int(totals["views"]), "Downloads": int(totals["downloads"]),
            "Likes": int(totals["likes"]),
            "Average rating": float(totals["avg_rating"]) if totals["avg_rating"] is not None else None,
            "Followers": int(totals["followers"]),
        }

        top = (items.nlargest(config.TOP_VIEWED_LIMIT, "views")[["title", "type", "views"]]
               .reset_index(drop=True) if not items.empty
               else pd.DataFrame(columns=["title", "type", "views"]))
        return ProducerDashboard(metrics, top, self._monthly(items), items,
                                 pd.DataFrame(reports, columns=["video_id", "video_title",
                                                                "reported_at", "reason"]))

    @staticmethod
    def _monthly(items: pd.DataFrame) -> pd.DataFrame:
        """Items published per month, zero-filled from the first month to this month (FR-M6-04)."""
        if items.empty:
            return pd.DataFrame(columns=["month", "month_key", "items"])
        months = pd.to_datetime(items["published_at"].str[:7], format="%Y-%m").dt.to_period("M")
        counts = months.value_counts()
        current = pd.Period(timeutil.today_riyadh().strftime("%Y-%m"), freq="M")
        full = pd.period_range(min(counts.index.min(), current), max(counts.index.max(), current), freq="M")
        series = counts.reindex(full, fill_value=0).sort_index()
        return pd.DataFrame({"month": [p.strftime("%b %Y") for p in series.index],
                             "month_key": [p.strftime("%Y-%m") for p in series.index],
                             "items": series.astype(int).to_numpy()})

    # ------------------------------------------------------------------ Consumer (UC-22)
    def consumer_dashboard(self, ctx: UserContext | None) -> ConsumerDashboard:
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        now, today = timeutil.now_db(), timeutil.date_to_db(timeutil.today_riyadh())
        with self.gateway.connection() as conn:
            activity = ActivityRepository.recent(conn, ctx.user_id, config.RECENT_ACTIVITY_LIMIT)
            followed = AnalyticsRepository.followed_producers(conn, ctx.user_id)
            for producer in followed:
                producer["latest"] = self._latest_items(conn, producer["user_id"], now, today)
            reactions = EngagementRepository.reactions_of(conn, ctx.user_id)
        frame = pd.DataFrame(activity, columns=["activity_id", "action", "detail", "occurred_at",
                                                "subject_type", "subject_id", "subject_title"])
        if not frame.empty:
            frame["Action"] = frame["action"].map(ACTION_LABELS)
            frame["Item"] = frame["subject_title"].fillna("(deleted item)")
            frame["Type"] = frame["subject_type"].map({**config.ITEM_TYPE_LABELS, "producer": "Producer"})
            frame["When"] = frame["occurred_at"].map(timeutil.display)
        return ConsumerDashboard(
            frame, followed,
            likes=[r for r in reactions if r["reaction_type"] == "like"],
            dislikes=[r for r in reactions if r["reaction_type"] == "dislike"],
        )

    @staticmethod
    def _latest_items(conn, producer_id: int, now: str, today: str) -> list[dict]:
        """The Producer's latest three visible items across the four modules."""
        limit = config.FOLLOWED_LATEST_ITEMS
        items = (
            [{"item_type": "resource", "item_id": r["resource_id"], "title": r["title"],
              "date": r["uploaded_at"]} for r in ResourceRepository.by_uploader(conn, producer_id, limit)]
            + [{"item_type": "video", "item_id": r["video_id"], "title": r["title"],
                "date": r["added_at"]} for r in VideoRepository.by_producer(conn, producer_id, limit)]
            + [{"item_type": "event", "item_id": r["event_id"], "title": r["title"],
                "date": r["created_at"]} for r in EventRepository.by_creator(conn, producer_id, now=now,
                                                                            limit=limit)]
            + [{"item_type": "training", "item_id": r["training_id"], "title": r["title"],
                "date": r["created_at"]} for r in TrainingRepository.by_creator(conn, producer_id,
                                                                               today=today, limit=limit)]
        )
        return sorted(items, key=lambda i: i["date"], reverse=True)[:limit]

    def producer_content(self, ctx: UserContext | None, producer_id: int) -> dict[str, list[dict]]:
        """Current (non-expired, open) items of a Producer for the public profile (SCR-10)."""
        require_role(ctx, set(config.ROLES))
        now, today = timeutil.now_db(), timeutil.date_to_db(timeutil.today_riyadh())
        with self.gateway.connection() as conn:
            return {
                "resource": ResourceRepository.by_uploader(conn, int(producer_id)),
                "video": VideoRepository.by_producer(conn, int(producer_id)),
                "event": EventRepository.by_creator(conn, int(producer_id), now=now),
                "training": TrainingRepository.by_creator(conn, int(producer_id), today=today),
            }

    def activity_count(self, ctx: UserContext | None) -> int:
        ctx = require_role(ctx, config.ROLE_CONSUMER)
        return read(self.gateway, ActivityRepository.count, ctx.user_id)
