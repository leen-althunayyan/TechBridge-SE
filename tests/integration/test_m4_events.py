"""M4 – Events Schedule (STS 6.4). The clock is fixed at T0 = 2026-11-24 10:00 Asia/Riyadh."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from core import timeutil
from core.errors import AccessDenied, NotFound, ValidationError
from tests.helpers import T0, event_form


def create(svc, ctx, start, **kw):
    return svc.events.create(ctx, event_form(start, **kw))


def insert_raw(gateway, creator_id, title, start, expires, event_type="Workshop"):
    """Insert an event directly (e.g. one that is already expired)."""
    with gateway.transaction() as conn:
        cur = conn.execute(
            """INSERT INTO events (creator_id, title, event_type, start_at, expires_at, venue, organiser,
                                   description, created_at)
               VALUES (?, ?, ?, ?, ?, 'Hall', 'Club', 'd', '2026-11-01 09:00:00')""",
            (creator_id, title, event_type, timeutil.to_db(start), timeutil.to_db(expires)))
        return cur.lastrowid


def test_create_in_person_and_online(svc, accounts):  # TC-M4-01, TC-M4-02
    ctx = accounts["tb_prod01"]
    create(svc, ctx, T0 + timedelta(days=2))
    eid = create(svc, ctx, T0 + timedelta(days=3), event_type="Seminar", venue="",
                 online_url="https://meet.example.org/ai", registration_url="https://forms.example.org/r1")
    event = svc.events.open_detail(accounts["tb_cons01"], eid)
    assert event["online_url"] and event["registration_url"]
    assert svc.events.upcoming(accounts["tb_cons01"]).total == 2


def test_mandatory_fields(svc, accounts):  # TC-M4-03
    for override in ({"title": ""}, {"organiser": ""}):
        with pytest.raises(ValidationError):
            create(svc, accounts["tb_prod01"], T0 + timedelta(days=1), **override)


def test_expiry_relative_to_start(svc, accounts):  # TC-M4-04
    ctx, start = accounts["tb_prod01"], T0 + timedelta(days=1)
    with pytest.raises(ValidationError, match="end after it starts"):
        svc.events.create(ctx, event_form(start, expires_at=start - timedelta(minutes=1)))
    with pytest.raises(ValidationError):
        svc.events.create(ctx, event_form(start, expires_at=start))
    svc.events.create(ctx, event_form(start, event_type="Deadline", venue="", expires_at=start))


def test_start_not_in_past(svc, accounts):  # TC-M4-05
    with pytest.raises(ValidationError):
        create(svc, accounts["tb_prod01"], T0 - timedelta(minutes=1))
    create(svc, accounts["tb_prod01"], T0 + timedelta(minutes=1))


def test_link_format(svc, accounts):  # TC-M4-06, FR-M4-04
    with pytest.raises(ValidationError, match="http"):
        create(svc, accounts["tb_prod01"], T0 + timedelta(days=1), online_url="www.iau.edu.sa")
    with pytest.raises(ValidationError, match="http"):
        create(svc, accounts["tb_prod01"], T0 + timedelta(days=1), registration_url="ftp://files.example.org")


def test_location_or_link_required(svc, accounts, gateway):  # TC-M4-07
    with pytest.raises(ValidationError, match="venue or an online link"):
        create(svc, accounts["tb_prod01"], T0 + timedelta(days=1), venue="")
    create(svc, accounts["tb_prod01"], T0 + timedelta(days=1), event_type="Deadline", venue="")
    with gateway.connection() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("""INSERT INTO events (creator_id, title, event_type, start_at, expires_at, organiser,
                        description, created_at) VALUES (?, 't', 'Workshop', '2026-12-01 10:00:00',
                        '2026-12-01 12:00:00', 'o', 'd', '2026-11-24 10:00:00')""",
                     (accounts["tb_prod01"].user_id,))


def test_list_order_and_filters(svc, accounts):  # TC-M4-08, TC-M4-10
    ctx = accounts["tb_prod01"]
    create(svc, ctx, datetime(2026, 12, 20, 10, tzinfo=timeutil.RIYADH), title="C", event_type="Hackathon")
    create(svc, ctx, datetime(2026, 12, 5, 10, tzinfo=timeutil.RIYADH), title="B", event_type="Hackathon")
    create(svc, ctx, datetime(2026, 11, 28, 10, tzinfo=timeutil.RIYADH), title="A")
    reader = accounts["tb_cons01"]
    assert [e["title"] for e in svc.events.upcoming(reader).items] == ["A", "B", "C"]
    assert svc.events.upcoming(reader, types=["Hackathon"]).total == 2
    assert [e["title"] for e in svc.events.upcoming(reader, types=["Hackathon"], date_from=date(2026, 12, 1),
                                                    date_to=date(2026, 12, 15)).items] == ["B"]


def test_calendar_view(svc, accounts):  # TC-M4-09
    create(svc, accounts["tb_prod01"], datetime(2026, 11, 30, 10, tzinfo=timeutil.RIYADH), title="Nov event")
    grid = svc.events.month_view(accounts["tb_cons01"], 2026, 11)
    assert [e["title"] for w in grid.weeks for c in w for e in c.events] == ["Nov event"]
    assert not [e for w in svc.events.month_view(accounts["tb_cons01"], 2026, 12).weeks for c in w for e in c.events]


def test_expired_events_hidden(svc, accounts, gateway):  # TC-M4-12, TC-M4-13, BR-06
    pid = accounts["tb_prod01"].user_id
    insert_raw(gateway, pid, "E06", T0 - timedelta(hours=2), T0 - timedelta(minutes=1))
    insert_raw(gateway, pid, "E07", T0 - timedelta(hours=2), T0 + timedelta(minutes=1))
    insert_raw(gateway, pid, "E08", T0 - timedelta(hours=2), T0)
    titles = [e["title"] for e in svc.events.upcoming(accounts["tb_cons01"]).items]
    assert titles == ["E07", "E08"] or sorted(titles) == ["E07", "E08"]
    grid = svc.events.month_view(accounts["tb_cons01"], 2026, 11)
    assert "E06" not in [e["title"] for w in grid.weeks for c in w for e in c.events]


def test_expiry_uses_riyadh_time(svc, accounts, gateway, clock):  # TC-M4-14
    clock.set(datetime(2026, 11, 24, 20, 31, tzinfo=timezone.utc).astimezone(timeutil.RIYADH))
    insert_raw(gateway, accounts["tb_prod01"].user_id, "E09", datetime(2026, 11, 24, 20, 0, tzinfo=timeutil.RIYADH),
               datetime(2026, 11, 24, 23, 30, tzinfo=timeutil.RIYADH))
    assert svc.events.upcoming(accounts["tb_cons01"]).total == 0


def test_expired_retained_for_creator_and_bookmarker(svc, accounts, clock, gateway):  # TC-M4-15, TC-M4-16
    eid = create(svc, accounts["tb_prod01"], T0 + timedelta(hours=1))
    svc.bookmarks.toggle(accounts["tb_cons01"], "event", eid)
    clock.advance(hours=4)
    assert svc.events.upcoming(accounts["tb_cons01"]).total == 0
    assert gateway.scalar("SELECT COUNT(*) FROM events") == 1
    assert svc.events.open_detail(accounts["tb_prod01"], eid)["status"] == "Expired"
    assert svc.bookmarks.list_for(accounts["tb_cons01"], "event")[0]["status"] == "Expired"
    assert svc.events.open_detail(accounts["tb_cons01"], eid)["status"] == "Expired"
    with pytest.raises(NotFound):
        svc.events.open_detail(accounts["tb_cons02"], eid)
    items = svc.dashboards.producer_dashboard(accounts["tb_prod01"]).items
    assert items.loc[items["item_type"] == "event", "status"].tolist() == ["Expired"]


def test_seven_day_highlight(svc, accounts):  # TC-M4-17, FR-M4-11
    create(svc, accounts["tb_prod01"], T0 + timedelta(days=6, hours=23), title="E10")
    create(svc, accounts["tb_prod01"], T0 + timedelta(days=7, hours=1), title="E11")
    flags = {e["title"]: e["this_week"] for e in svc.events.upcoming(accounts["tb_cons01"]).items}
    assert flags == {"E10": True, "E11": False}


def test_bookmark_edit_delete(svc, accounts, gateway):  # TC-M4-18, TC-M4-19
    ctx = accounts["tb_prod01"]
    eid = create(svc, ctx, T0 + timedelta(days=2))
    svc.bookmarks.toggle(accounts["tb_cons01"], "event", eid)
    start = T0 + timedelta(days=2)
    with pytest.raises(ValidationError):
        svc.events.update(ctx, eid, event_form(start, expires_at=start - timedelta(hours=1)))
    svc.events.update(ctx, eid, event_form(start, title="Git Advanced"))
    assert svc.events.open_detail(ctx, eid)["title"] == "Git Advanced"
    svc.events.delete(ctx, eid)
    assert gateway.scalar("SELECT COUNT(*) FROM events") == 0
    assert gateway.scalar("SELECT COUNT(*) FROM event_bookmarks") == 0


def test_edit_keeps_past_start_if_unchanged(svc, accounts, clock):  # SDD 5.2.5 (start checked only if changed)
    start = T0 + timedelta(hours=1)
    eid = create(svc, accounts["tb_prod01"], start, hours=5)
    clock.advance(hours=2)
    svc.events.update(accounts["tb_prod01"], eid, event_form(start, hours=5, title="Renamed"))


def test_event_ownership(svc, accounts):  # TC-M4-20, BR-03
    eid = create(svc, accounts["tb_prod01"], T0 + timedelta(days=2))
    with pytest.raises(AccessDenied):
        svc.events.update(accounts["tb_prod02"], eid, event_form(T0 + timedelta(days=2)))
    with pytest.raises(AccessDenied):
        svc.events.delete(accounts["tb_prod02"], eid)


def test_empty_schedule(svc, accounts):  # TC-M4-21
    assert svc.events.upcoming(accounts["tb_cons01"]).total == 0


def test_calendar_months_without_or_with_few_events(svc, accounts):  # SCR-12 fix
    reader = accounts["tb_cons01"]
    for year, month in ((2026, 11), (2026, 12), (2027, 1), (2027, 2)):
        grid = svc.events.month_view(reader, year, month)
        assert not [e for w in grid.weeks for c in w for e in c.events]
    create(svc, accounts["tb_prod01"], datetime(2027, 1, 31, 23, 30, tzinfo=timeutil.RIYADH), title="Late night")
    grid = svc.events.month_view(reader, 2027, 1)
    placed = [(c.day, e["title"]) for w in grid.weeks for c in w for e in c.events]
    assert placed == [(date(2027, 1, 31), "Late night")]
