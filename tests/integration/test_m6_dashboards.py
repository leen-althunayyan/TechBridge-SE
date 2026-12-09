"""M6 – Personalised Dashboards & Shared Engagement (STS 6.6)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from core import timeutil
from core.errors import AccessDenied
from tests.helpers import T0, event_form, login, register, training_form, upload, video_form


@pytest.fixture
def producer_content(svc, accounts, pdf_bytes):
    """DS-DASH-like data for tb_prod01."""
    p = accounts["tb_prod01"]
    rids = [upload(svc, p, pdf_bytes, title=f"R{i}") for i in range(3)]
    vids = [svc.videos.add(p, video_form(f"https://youtu.be/{vid}", title=f"V{i}"))
            for i, vid in enumerate(("Xq3Lm9TzP0a", "Kd8Rt2VbN4w"))]
    svc.events.create(p, event_form(T0 + timedelta(days=2)))
    svc.training.create(p, training_form(date(2026, 12, 10)))
    return {"resources": rids, "videos": vids}


def test_producer_metrics_match_sql_oracle(svc, accounts, producer_content, gateway):  # TC-M6-01, FR-M6-01
    register(svc, "tb_cons05", "cons05@iau.edu.sa", "consumer", "Cons5678")
    accounts["tb_cons05"] = login(svc, "consumer", "tb_cons05", "Cons5678")
    readers = [accounts[n] for n in ("tb_cons01", "tb_cons02", "tb_cons03", "tb_cons04", "tb_cons05")]
    rid, vid = producer_content["resources"][0], producer_content["videos"][0]
    for reader in readers:
        svc.resources.open_detail(reader, rid, count_view=True)
        svc.resources.record_download(reader, rid)
        svc.engagement.react(reader, vid, "like")
        svc.engagement.toggle_follow(reader, accounts["tb_prod01"].user_id)
    for reader, stars in zip(readers, (5, 4, 4, 4, 4)):
        svc.engagement.rate(reader, vid, stars)
    metrics = svc.dashboards.producer_dashboard(accounts["tb_prod01"]).metrics
    oracle_avg = gateway.scalar("""SELECT ROUND(AVG(stars), 1) FROM video_ratings r JOIN videos v
                                   ON v.video_id = r.video_id WHERE v.producer_id = ?""",
                                (accounts["tb_prod01"].user_id,))
    assert metrics == {"Resources": 3, "Videos": 2, "Events": 1, "Training entries": 1, "Views": 5,
                       "Downloads": 5, "Likes": 5, "Average rating": oracle_avg, "Followers": 5}
    assert oracle_avg == 4.2


def test_fresh_figures(svc, accounts, producer_content):  # TC-M6-02
    before = svc.dashboards.producer_dashboard(accounts["tb_prod01"]).metrics["Likes"]
    svc.engagement.react(accounts["tb_cons02"], producer_content["videos"][0], "like")
    assert svc.dashboards.producer_dashboard(accounts["tb_prod01"]).metrics["Likes"] == before + 1


def test_top_ten_chart(svc, accounts, pdf_bytes):  # TC-M6-03
    p, reader = accounts["tb_prod01"], accounts["tb_cons01"]
    for i in range(12):
        rid = upload(svc, p, pdf_bytes, title=f"Item {i:02d}")
        for _ in range(i):
            svc.resources.open_detail(reader, rid, count_view=True)
    top = svc.dashboards.producer_dashboard(p).top_views
    assert len(top) == 10 and top["views"].tolist() == sorted(top["views"], reverse=True)
    assert top["title"].iloc[0] == "Item 11"


def test_monthly_chart_zero_filled(svc, accounts, pdf_bytes, clock):  # TC-M6-04, FR-M6-04
    p = accounts["tb_prod01"]
    for month, count in ((9, 2), (11, 3)):
        clock.set(datetime(2026, month, 10, 9, tzinfo=timeutil.RIYADH))
        for i in range(count):
            upload(svc, p, pdf_bytes, title=f"{month}-{i}")
    monthly = svc.dashboards.producer_dashboard(p).monthly
    assert dict(zip(monthly["month"], monthly["items"])) == {"Sep 2026": 2, "Oct 2026": 0, "Nov 2026": 3}


def test_content_table_and_reports(svc, accounts, producer_content):  # TC-M6-05, TC-M6-06
    vid = producer_content["videos"][0]
    for name in ("tb_cons01", "tb_cons02", "tb_cons03"):
        svc.engagement.report_broken(accounts[name], vid, f"broken for {name}")
    data = svc.dashboards.producer_dashboard(accounts["tb_prod01"])
    assert set(data.items["type"]) == {"Resource", "Video", "Event", "Training"}
    assert set(data.items["status"]) == {"Active"}
    assert len(data.reports) == 3 and set(data.reports["video_title"]) == {"V0"}


def test_activity_recording(svc, accounts, producer_content, gateway):  # TC-M6-07, FR-M6-07
    c = accounts["tb_cons01"]
    rid, vid = producer_content["resources"][0], producer_content["videos"][0]
    svc.resources.open_detail(c, rid, count_view=True)
    svc.resources.record_download(c, rid)
    svc.engagement.rate(c, vid, 5)
    svc.engagement.react(c, vid, "like")
    svc.engagement.post_comment(c, vid, "hi")
    svc.bookmarks.toggle(c, "video", vid)
    svc.engagement.toggle_follow(c, accounts["tb_prod01"].user_id)
    svc.engagement.report_broken(c, vid)
    rows = gateway.query_all("SELECT action, occurred_at FROM activities WHERE consumer_id = ?", (c.user_id,))
    assert sorted(r["action"] for r in rows) == sorted(
        ["view", "download", "rate", "react", "comment", "bookmark_add", "follow", "report"])
    assert all(r["occurred_at"] == "2026-11-24 10:00:00" for r in rows)


def test_producer_actions_not_logged(svc, accounts, producer_content, gateway):  # TC-M6-08, BR-08
    rid = producer_content["resources"][0]
    svc.resources.open_detail(accounts["tb_prod02"], rid, count_view=True)
    svc.resources.record_download(accounts["tb_prod02"], rid)
    assert gateway.scalar("SELECT view_count + download_count FROM resources WHERE resource_id = ?", (rid,)) == 2
    assert gateway.scalar("SELECT COUNT(*) FROM activities") == 0


def test_consumer_bookmarks_by_type_and_remove(svc, accounts, producer_content, gateway):  # TC-M6-09, TC-M6-10
    c = accounts["tb_cons01"]
    for rid in producer_content["resources"][:2]:
        svc.bookmarks.toggle(c, "resource", rid)
    svc.bookmarks.toggle(c, "video", producer_content["videos"][0])
    assert len(svc.bookmarks.list_for(c, "resource")) == 2 and len(svc.bookmarks.list_for(c, "video")) == 1
    svc.bookmarks.remove(c, "video", producer_content["videos"][0])
    assert svc.bookmarks.list_for(c, "video") == []
    assert gateway.scalar("SELECT action FROM activities ORDER BY activity_id DESC LIMIT 1") == "bookmark_remove"


def test_twenty_most_recent_activities(svc, accounts, producer_content, clock):  # TC-M6-11, FR-M6-10
    c, rid = accounts["tb_cons01"], producer_content["resources"][0]
    for _ in range(25):
        svc.resources.open_detail(c, rid, count_view=True)
        clock.advance(minutes=1)
    frame = svc.dashboards.consumer_dashboard(c).recent_activity
    assert len(frame) == 20
    assert frame["occurred_at"].tolist() == sorted(frame["occurred_at"], reverse=True)
    assert frame["occurred_at"].iloc[-1] == "2026-11-24 10:05:00"


def test_followed_creators_latest_three(svc, accounts, pdf_bytes, clock):  # TC-M6-12, FR-M6-11
    c = accounts["tb_cons01"]
    for i in range(5):
        upload(svc, accounts["tb_prod01"], pdf_bytes, title=f"P1-{i}")
        clock.advance(minutes=1)
    upload(svc, accounts["tb_prod02"], pdf_bytes, title="P2-0")
    svc.engagement.toggle_follow(c, accounts["tb_prod01"].user_id)
    svc.engagement.toggle_follow(c, accounts["tb_prod02"].user_id)
    followed = {f["username"]: [i["title"] for i in f["latest"]] for f in svc.dashboards.consumer_dashboard(c).followed}
    assert followed == {"tb_prod01": ["P1-4", "P1-3", "P1-2"], "tb_prod02": ["P2-0"]}


def test_per_account_isolation(svc, accounts, producer_content):  # TC-M6-13, FR-M1-28, NFR-SEC-10
    svc.bookmarks.toggle(accounts["tb_cons01"], "resource", producer_content["resources"][0])
    svc.bookmarks.toggle(accounts["tb_cons02"], "resource", producer_content["resources"][1])
    mine = svc.bookmarks.list_for(accounts["tb_cons01"], "resource")
    assert [b["item_id"] for b in mine] == [producer_content["resources"][0]]
    assert len(svc.dashboards.consumer_dashboard(accounts["tb_cons01"]).recent_activity) == 1
    with pytest.raises(AccessDenied):
        svc.dashboards.consumer_dashboard(accounts["tb_prod01"])
    with pytest.raises(AccessDenied):
        svc.dashboards.producer_dashboard(accounts["tb_cons01"])


def test_empty_dashboards(svc, accounts):  # TC-M6-14, FR-M6-13
    data = svc.dashboards.producer_dashboard(accounts["tb_prod02"])
    assert data.is_empty and data.metrics["Average rating"] is None and data.monthly.empty
    consumer = svc.dashboards.consumer_dashboard(accounts["tb_cons04"])
    assert consumer.recent_activity.empty and consumer.followed == []


def test_closed_training_labelled_on_dashboard(svc, accounts, clock):  # FR-M4-10, FR-M5-10
    svc.training.create(accounts["tb_prod01"], training_form(date(2026, 11, 24)))
    clock.advance(days=1)
    items = svc.dashboards.producer_dashboard(accounts["tb_prod01"]).items
    assert items["status"].tolist() == ["Closed"]


def test_consumer_likes_and_dislikes(svc, accounts, producer_content):  # SCR-19 Likes & Dislikes section
    c = accounts["tb_cons01"]
    liked, disliked = producer_content["videos"]
    svc.engagement.react(c, liked, "like")
    svc.engagement.react(c, disliked, "dislike")
    data = svc.dashboards.consumer_dashboard(c)
    assert [r["video_id"] for r in data.likes] == [liked]
    assert [r["video_id"] for r in data.dislikes] == [disliked]
    svc.engagement.react(c, liked, "like")                     # toggled off
    assert svc.dashboards.consumer_dashboard(c).likes == []
    assert svc.dashboards.consumer_dashboard(accounts["tb_cons02"]).dislikes == []   # own data only
