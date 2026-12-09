"""Service registry: builds every service once and runs the start-up self-check (NFR-REL-07).

Pages obtain services from here (through ``ui.state``), so the presentation layer never
imports the data-access layer or ``sqlite3``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from data.db import DatabaseGateway
from data.file_store import FileStore
from services.auth_service import AuthService
from services.backup_service import BackupService
from services.bookmark_service import BookmarkService
from services.dashboard_service import DashboardService
from services.engagement_service import EngagementService
from services.event_service import EventService
from services.resource_service import ResourceService
from services.training_service import TrainingService
from services.video_service import VideoService

log = logging.getLogger("techbridge.services")


@dataclass
class Services:
    """All application services, sharing one gateway and file store."""

    auth: AuthService
    bookmarks: BookmarkService
    resources: ResourceService
    videos: VideoService
    engagement: EngagementService
    events: EventService
    training: TrainingService
    dashboards: DashboardService
    backup: BackupService


def build_services(db_path: str | Path | None = None, upload_dir: str | Path | None = None,
                   *, initialise: bool = True) -> Services:
    """Create the gateway, file store and services; apply the schema and reconcile files."""
    gateway = DatabaseGateway(db_path)
    files = FileStore(upload_dir)
    if initialise:
        gateway.initialise()
        files.ensure()
    bookmarks = BookmarkService(gateway)
    services = Services(
        auth=AuthService(gateway),
        bookmarks=bookmarks,
        resources=ResourceService(gateway, files, bookmarks),
        videos=VideoService(gateway, bookmarks),
        engagement=EngagementService(gateway),
        events=EventService(gateway, bookmarks),
        training=TrainingService(gateway, bookmarks),
        dashboards=DashboardService(gateway, bookmarks),
        backup=BackupService(gateway, files),
    )
    if initialise:
        services.resources.reconcile_files()
    log.info("TechBridge services ready (database %s)", gateway.db_path)
    return services
