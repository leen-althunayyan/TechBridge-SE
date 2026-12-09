"""M3 – Educational Video Hub (STS 6.3)."""

from __future__ import annotations

import sqlite3

import pytest

from core.errors import AccessDenied, Conflict, NotFound, ValidationError
from services.video_service import DuplicateVideo
from tests.helpers import video_form


@pytest.fixture
def video(svc, accounts):
    return svc.videos.add(accounts["tb_prod01"], video_form())


def test_add_youtube_video_stores_link_only(svc, video, gateway):  # TC-M3-01, TC-M3-07, FR-M3-05
    row = gateway.query_one("SELECT platform, external_id, embed_url FROM videos")
    assert row == {"platform": "youtube", "external_id": "Xq3Lm9TzP0a",
                   "embed_url": "https://www.youtube.com/embed/Xq3Lm9TzP0a"}
    columns = {r["name"] for r in gateway.query_all("PRAGMA table_info(videos)")}
    assert not columns & {"file", "stored_name", "data", "blob"}


def test_add_drive_video(svc, accounts):  # TC-M3-03
    vid = svc.videos.add(accounts["tb_prod01"],
                         video_form("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUv/view"))
    assert svc.videos.open_detail(accounts["tb_cons01"], vid)["platform"] == "drive"


def test_unsupported_link_rejected(svc, accounts, gateway):  # TC-M3-04
    with pytest.raises(ValidationError, match="Only YouTube and Google Drive"):
        svc.videos.add(accounts["tb_prod01"], video_form("https://vimeo.com/123456"))
    assert gateway.scalar("SELECT COUNT(*) FROM videos") == 0


def test_duplicate_video(svc, accounts, video):  # TC-M3-06, FR-M3-04
    with pytest.raises(DuplicateVideo) as info:
        svc.videos.add(accounts["tb_prod02"], video_form("https://youtu.be/Xq3Lm9TzP0a"))
    assert info.value.existing_id == video


def test_list_search_and_filters(svc, accounts, video, clock):  # TC-M3-08, FR-M3-06, FR-M3-07
    clock.advance(minutes=1)
    svc.videos.add(accounts["tb_prod01"], video_form("https://youtu.be/Kd8Rt2VbN4w", title="Normalisation",
                                                     topic="Databases", course_code="CSC 210"))
    reader = accounts["tb_cons01"]
    assert svc.videos.search(reader).items[0]["title"] == "Normalisation"
    assert svc.videos.search(reader, keyword="normal").total == 1
    assert svc.videos.search(reader, course_code="CSC 305", topic="uml").total == 1


def test_view_count_once_per_opening(svc, accounts, video):  # TC-M3-11, FR-M3-10
    reader = accounts["tb_cons01"]
    svc.videos.open_detail(reader, video, count_view=True)
    svc.videos.open_detail(reader, video, count_view=False)
    assert svc.videos.open_detail(reader, video, count_view=True)["view_count"] == 2


def test_rate_and_rerate(svc, accounts, video, gateway):  # TC-M3-12, BR-04
    svc.engagement.rate(accounts["tb_cons01"], video, 4)
    summary = svc.engagement.rate(accounts["tb_cons01"], video, 2)
    assert summary["rating_count"] == 1 and summary["avg_rating"] == 2.0
    assert gateway.scalar("SELECT stars FROM video_ratings") == 2


@pytest.mark.parametrize("stars,ok", [(0, False), (1, True), (5, True), (6, False)])
def test_rating_boundaries(svc, accounts, video, stars, ok):  # TC-M3-13
    if ok:
        svc.engagement.rate(accounts["tb_cons01"], video, stars)
    else:
        with pytest.raises(ValidationError):
            svc.engagement.rate(accounts["tb_cons01"], video, stars)


def test_rating_check_constraint(gateway, accounts, video):  # TC-M3-13
    with gateway.connection() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO video_ratings VALUES (?, ?, 6, '2026-11-24 10:00:00')",
                     (video, accounts["tb_cons01"].user_id))


def test_average_rating_display(svc, accounts, video):  # TC-M3-14, FR-M3-12
    for name, stars in (("tb_cons01", 5), ("tb_cons02", 4), ("tb_cons03", 4)):
        svc.engagement.rate(accounts[name], video, stars)
    detail = svc.videos.open_detail(accounts["tb_cons04"], video)
    assert (detail["avg_rating"], detail["rating_count"]) == (4.3, 3)


def test_like_dislike_state_transitions(svc, accounts, video):  # TC-M3-15, BR-05
    ctx = accounts["tb_cons01"]
    states = [svc.engagement.react(ctx, video, kind) for kind in
              ("like", "like", "dislike", "like", "dislike", "dislike")]
    assert states == ["like", None, "dislike", "like", "dislike", None]
    detail = svc.videos.open_detail(ctx, video)
    assert (detail["likes"], detail["dislikes"], detail["my_reaction"]) == (0, 0, None)


@pytest.mark.parametrize("text,ok", [("a", True), ("c" * 500, True), ("", False), ("   ", False), ("c" * 501, False)])
def test_comment_length(svc, accounts, video, text, ok):  # TC-M3-16, FR-M3-15
    if ok:
        svc.engagement.post_comment(accounts["tb_cons01"], video, text)
    else:
        with pytest.raises(ValidationError, match="1 to 500"):
            svc.engagement.post_comment(accounts["tb_cons01"], video, text)


def test_comments_newest_first_and_plain_text(svc, accounts, video, clock):  # TC-M3-17, TC-M3-19
    for body in ("first", "<script>alert('x')</script><b>bold</b>", "third"):
        svc.engagement.post_comment(accounts["tb_cons01"], video, body)
        clock.advance(minutes=1)
    comments = svc.videos.open_detail(accounts["tb_cons01"], video)["comments"]
    assert [c["body"] for c in comments][0] == "third"
    assert comments[1]["body"] == "<script>alert('x')</script><b>bold</b>"   # stored verbatim, shown as text


def test_delete_own_comment_only(svc, accounts, video, gateway):  # TC-M3-18, FR-M3-17, BR-03
    own = svc.engagement.post_comment(accounts["tb_cons01"], video, "mine")
    other = svc.engagement.post_comment(accounts["tb_cons02"], video, "theirs")
    svc.engagement.delete_comment(accounts["tb_cons01"], own)
    with pytest.raises(AccessDenied):
        svc.engagement.delete_comment(accounts["tb_cons01"], other)
    assert [r["body"] for r in gateway.query_all("SELECT body FROM video_comments")] == ["theirs"]


def test_follow_and_unfollow(svc, accounts, video, gateway):  # TC-M3-20, FR-M3-18, FR-M3-19
    producer_id = accounts["tb_prod01"].user_id
    assert svc.engagement.toggle_follow(accounts["tb_cons01"], producer_id) is True
    assert svc.videos.open_detail(accounts["tb_cons01"], video)["followers"] == 1
    assert svc.auth.public_profile(producer_id)["followers"] == 1
    assert svc.engagement.toggle_follow(accounts["tb_cons01"], producer_id) is False
    assert gateway.scalar("SELECT COUNT(*) FROM follows") == 0


def test_bookmark_video(svc, accounts, video):  # TC-M3-21, FR-M3-20
    assert svc.bookmarks.toggle(accounts["tb_cons01"], "video", video)
    assert [b["item_id"] for b in svc.bookmarks.list_for(accounts["tb_cons01"], "video")] == [video]


def test_report_rules(svc, accounts, video):  # TC-M3-22, FR-M3-21
    assert svc.engagement.report_broken(accounts["tb_cons01"], video, "r" * 200) == 1
    with pytest.raises(Conflict, match="already reported"):
        svc.engagement.report_broken(accounts["tb_cons01"], video)
    with pytest.raises(ValidationError, match="200 characters"):
        svc.engagement.report_broken(accounts["tb_cons02"], video, "r" * 201)


def test_reported_as_unavailable_threshold(svc, accounts, video):  # TC-M3-23, FR-M3-22
    svc.engagement.report_broken(accounts["tb_cons01"], video)
    svc.engagement.report_broken(accounts["tb_cons02"], video)
    assert not svc.videos.open_detail(accounts["tb_cons04"], video)["reported_unavailable"]
    svc.engagement.report_broken(accounts["tb_cons03"], video)
    assert svc.videos.open_detail(accounts["tb_cons04"], video)["reported_unavailable"]


def test_producer_cannot_engage(svc, accounts, video, gateway):  # TC-M3-24, BR-08
    producer = accounts["tb_prod02"]
    for action in (lambda: svc.engagement.rate(producer, video, 5),
                   lambda: svc.engagement.react(producer, video, "like"),
                   lambda: svc.engagement.post_comment(producer, video, "hi"),
                   lambda: svc.engagement.report_broken(producer, video)):
        with pytest.raises(AccessDenied):
            action()
    with gateway.connection() as conn, pytest.raises(sqlite3.IntegrityError, match="Only Content Consumers"):
        conn.execute("INSERT INTO video_ratings VALUES (?, ?, 5, '2026-11-24 10:00:00')", (video, producer.user_id))


def test_edit_video_rederives_embed_and_clears_reports(svc, accounts, video, gateway):  # TC-M3-25, FR-M3-23
    svc.engagement.report_broken(accounts["tb_cons01"], video)
    svc.videos.update(accounts["tb_prod01"], video, video_form("https://www.youtube.com/shorts/Pq7Ws1ZxC3e"))
    assert gateway.scalar("SELECT embed_url FROM videos") == "https://www.youtube.com/embed/Pq7Ws1ZxC3e"
    assert gateway.scalar("SELECT COUNT(*) FROM video_reports") == 0
    with pytest.raises(ValidationError):
        svc.videos.update(accounts["tb_prod01"], video, video_form("https://vimeo.com/123456"))


def test_delete_video_cascades(svc, accounts, video, gateway):  # TC-M3-26, FR-M3-24, NFR-REL-11
    for name in ("tb_cons01", "tb_cons02", "tb_cons03"):
        svc.engagement.rate(accounts[name], video, 4)
        svc.engagement.report_broken(accounts[name], video)
    svc.engagement.react(accounts["tb_cons01"], video, "like")
    svc.engagement.post_comment(accounts["tb_cons01"], video, "nice")
    svc.bookmarks.toggle(accounts["tb_cons02"], "video", video)
    svc.videos.delete(accounts["tb_prod01"], video)
    for table in ("videos", "video_ratings", "video_reactions", "video_comments", "video_reports",
                  "video_bookmarks"):
        assert gateway.scalar(f"SELECT COUNT(*) FROM {table}") == 0, table
    assert gateway.scalar("SELECT COUNT(*) FROM activities WHERE video_id IS NOT NULL") == 0
    with pytest.raises(NotFound):
        svc.videos.open_detail(accounts["tb_cons01"], video)


def test_video_ownership(svc, accounts, video):  # TC-M3-27, BR-03
    with pytest.raises(AccessDenied):
        svc.videos.update(accounts["tb_prod02"], video, video_form(title="Hijacked"))
    with pytest.raises(AccessDenied):
        svc.videos.delete(accounts["tb_prod02"], video)
