"""Unit tests for pure business-logic helpers: video link parser and calendar builder."""

from __future__ import annotations

from datetime import date

import pytest

from core.errors import ValidationError
from data.file_store import FileStore
from services.calendar_builder import build_month, shift_month
from services.video_link import parse_video_url

ID = "Xq3Lm9TzP0a"


@pytest.mark.parametrize("url", [
    f"https://www.youtube.com/watch?v={ID}", f"https://youtu.be/{ID}", f"https://www.youtube.com/embed/{ID}",
    f"https://www.youtube.com/shorts/{ID}", f"https://m.youtube.com/watch?v={ID}",
    f"youtube.com/watch?v={ID}&t=30s",
])
def test_youtube_formats(url):  # TC-M3-01, TC-M3-02, FR-M3-02
    parsed = parse_video_url(url)
    assert (parsed.platform, parsed.external_id) == ("youtube", ID)
    assert parsed.embed_url == f"https://www.youtube.com/embed/{ID}"


def test_drive_format():  # TC-M3-03
    parsed = parse_video_url("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUv/view")
    assert parsed.platform == "drive"
    assert parsed.embed_url == "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUv/preview"


@pytest.mark.parametrize("url", [
    "https://vimeo.com/123456", "https://drive.google.com/drive/folders/1XyZabcdefghijklmnopqrst",
    "javascript:alert(1)", f"https://www.youtube.com/watch?v={ID[:10]}", f"https://youtu.be/{ID}x",
    "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQr/view", "", "ftp://youtu.be/" + ID,
])
def test_rejected_links(url):  # TC-M3-04, TC-M3-05, FR-M3-03, NFR-REL-08
    with pytest.raises(ValidationError, match="Only YouTube and Google Drive"):
        parse_video_url(url)


def test_calendar_weeks_start_on_sunday():  # FR-M4-06, TC-M4-09
    events = [{"event_id": 1, "title": "A", "start_at": "2026-11-24 10:00:00"}]
    grid = build_month(2026, 11, events)
    assert grid.title == "November 2026"
    assert all(len(week) == 7 for week in grid.weeks)
    first_week = grid.weeks[0]
    assert first_week[0].day == date(2026, 11, 1)            # 1 Nov 2026 is a Sunday
    cell = next(c for w in grid.weeks for c in w if c.day == date(2026, 11, 24))
    assert [e["event_id"] for e in cell.events] == [1]


def test_shift_month():
    assert shift_month(2026, 12, 1) == (2027, 1)
    assert shift_month(2026, 1, -1) == (2025, 12)


def test_file_signature_sniffing(pdf_bytes, docx_bytes):  # NFR-SEC-15, TC-M2-05
    assert FileStore.sniff_type(pdf_bytes, "a.pdf") == "pdf"
    assert FileStore.sniff_type(docx_bytes, "a.docx") == "docx"
    assert FileStore.sniff_type(b"MZ\x90\x00" + b"0" * 100, "fake.pdf") is None
    assert FileStore.sniff_type(pdf_bytes, "a.pptx") is None
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "x")
    assert FileStore.sniff_type(buffer.getvalue(), "broken.docx") is None


@pytest.mark.parametrize("year", [2026, 2027, 2028])
def test_every_month_builds_without_errors(year):  # SCR-12 calendar: any month, empty or not
    for month in range(1, 13):
        grid = build_month(year, month, [])
        days = [c.day for w in grid.weeks for c in w if c.day]
        assert len(grid.weeks) in (4, 5, 6) and all(len(w) == 7 for w in grid.weeks)
        assert days[0].day == 1 and days[-1].month == month and len(days) == len(set(days))


def test_month_navigation_across_years():
    year, month = 2026, 11
    for _ in range(3):
        year, month = shift_month(year, month, 1)
    assert (year, month) == (2027, 2)
    for _ in range(14):
        year, month = shift_month(year, month, -1)
    assert (year, month) == (2025, 12)
