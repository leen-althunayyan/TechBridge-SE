"""VideoLinkParser (M3): validate YouTube / Google Drive links and derive the embed URL.

Accepted formats (SDD Table 21, FR-M3-02):
* ``youtube.com/watch?v=ID`` (also ``www.`` and ``m.``), ``youtu.be/ID``,
  ``youtube.com/embed/ID``, ``youtube.com/shorts/ID`` — ID of exactly 11 ``[A-Za-z0-9_-]``
* ``drive.google.com/file/d/ID/view`` (or ``/preview``) — ID of 20+ ``[A-Za-z0-9_-]``
Anything else is rejected (FR-M3-03, NFR-REL-08). No video file is ever downloaded or stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

import config
from core.errors import ValidationError

ACCEPTED_FORMATS = (
    "https://www.youtube.com/watch?v=VIDEO_ID",
    "https://youtu.be/VIDEO_ID",
    "https://www.youtube.com/embed/VIDEO_ID",
    "https://www.youtube.com/shorts/VIDEO_ID",
    "https://drive.google.com/file/d/FILE_ID/view",
)
UNSUPPORTED_MESSAGE = "Only YouTube and Google Drive video links are accepted"

_YT_ID = re.compile(rf"^{config.YOUTUBE_ID_PATTERN}$")
_DRIVE_ID = re.compile(rf"^{config.DRIVE_ID_PATTERN}$")
_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}


@dataclass(frozen=True)
class ParsedVideo:
    """A validated link: platform, video/file ID and the URL used by the embedded player."""

    platform: str
    external_id: str
    embed_url: str


def _reject() -> None:
    raise ValidationError(UNSUPPORTED_MESSAGE, {"url": UNSUPPORTED_MESSAGE})


def parse_video_url(url: str) -> ParsedVideo:
    """Parse an accepted link or raise :class:`ValidationError`."""
    raw = (url or "").strip()
    if not raw or len(raw) > config.URL_MAX or " " in raw:
        _reject()
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    if parsed.scheme.lower() not in ("http", "https"):
        _reject()
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]

    video_id = None
    if host in _YT_HOSTS:
        if parts == ["watch"]:
            video_id = (parse_qs(parsed.query).get("v") or [None])[0]
        elif len(parts) == 2 and parts[0] in ("embed", "shorts"):
            video_id = parts[1]
    elif host == "youtu.be" and len(parts) == 1:
        video_id = parts[0]
    if video_id is not None:
        if not _YT_ID.match(video_id):
            _reject()
        return ParsedVideo("youtube", video_id, f"https://www.youtube.com/embed/{video_id}")

    if host == "drive.google.com" and len(parts) >= 3 and parts[0] == "file" and parts[1] == "d":
        file_id = parts[2]
        if len(parts) > 4 or (len(parts) == 4 and parts[3] not in ("view", "preview")):
            _reject()
        if not _DRIVE_ID.match(file_id):
            _reject()
        return ParsedVideo("drive", file_id, f"https://drive.google.com/file/d/{file_id}/preview")

    _reject()
    raise AssertionError("unreachable")  # pragma: no cover
