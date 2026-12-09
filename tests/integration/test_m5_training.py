"""M5 – Training Company Directory (STS 6.5). D0 = 2026-11-24 (Asia/Riyadh)."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

import config
from core.errors import AccessDenied, NotFound, ValidationError
from tests.helpers import training_form

D0 = date(2026, 11, 24)


def add(svc, ctx, deadline=D0 + timedelta(days=10), **kw):
    return svc.training.create(ctx, training_form(deadline, **kw))


def test_add_in_person_and_remote(svc, accounts):  # TC-M5-01, TC-M5-03
    add(svc, accounts["tb_prod01"])
    add(svc, accounts["tb_prod01"], training_type="Remote", city="")
    assert svc.training.directory(accounts["tb_cons01"]).total == 2


def test_fixed_lists():  # TC-M5-02
    assert config.SPECIALISATIONS == ("Software Engineering", "Cybersecurity", "Artificial Intelligence & Data Science",
                                      "Networks & Infrastructure", "Information Systems", "IT Support", "Other")
    assert config.TRAINING_TYPES == ("In-person", "Remote")


def test_in_person_requires_city(svc, accounts, gateway):  # TC-M5-04
    with pytest.raises(ValidationError, match="city"):
        add(svc, accounts["tb_prod01"], city="")
    with gateway.connection() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("""INSERT INTO trainings (creator_id, company_name, title, specialisation, training_type,
                        duration, application_deadline, application_url, description, created_at)
                        VALUES (?, 'c', 't', 'Other', 'In-person', '8 weeks', '2026-12-01', 'https://x.com',
                        'd', '2026-11-24 10:00:00')""", (accounts["tb_prod01"].user_id,))


def test_application_url_format(svc, accounts):  # TC-M5-05
    for url in ("careers.example.com", "mailto:hr@example.com"):
        with pytest.raises(ValidationError):
            add(svc, accounts["tb_prod01"], application_url=url)


def test_deadline_on_create(svc, accounts):  # TC-M5-06
    with pytest.raises(ValidationError, match="past"):
        add(svc, accounts["tb_prod01"], deadline=D0 - timedelta(days=1))
    add(svc, accounts["tb_prod01"], deadline=D0)


def test_directory_order_search_filters(svc, accounts):  # TC-M5-07, TC-M5-08, TC-M5-09
    ctx = accounts["tb_prod01"]
    add(svc, ctx, D0 + timedelta(days=3), title="Middle", description="Data analyst role")
    add(svc, ctx, D0 + timedelta(days=1), title="First", company_name="Gulf Security",
        specialisation="Cybersecurity", training_type="Remote", city="", description="SOC analyst role")
    add(svc, ctx, D0 + timedelta(days=20), title="Last", description="python")
    reader = accounts["tb_cons01"]
    assert [t["title"] for t in svc.training.directory(reader).items] == ["First", "Middle", "Last"]
    assert svc.training.directory(reader, keyword="gulf").total == 3
    assert svc.training.directory(reader, keyword="PYTHON").total == 1
    assert svc.training.directory(reader, keyword="soc", specialisation="Cybersecurity",
                                  training_type="Remote").total == 1


def test_closed_entries_hidden(svc, accounts, clock, gateway):  # TC-M5-12, TC-M5-13, BR-07
    ctx = accounts["tb_prod01"]
    closing = add(svc, ctx, D0, title="T05")
    tomorrow = add(svc, ctx, D0 + timedelta(days=1), title="T04")
    svc.bookmarks.toggle(accounts["tb_cons01"], "training", closing)
    assert svc.training.directory(accounts["tb_cons01"]).total == 2      # deadline day still open
    clock.advance(days=1)
    assert [t["training_id"] for t in svc.training.directory(accounts["tb_cons01"]).items] == [tomorrow]
    assert gateway.scalar("SELECT COUNT(*) FROM trainings") == 2
    assert svc.training.open_detail(ctx, closing)["status"] == "Closed"
    assert svc.bookmarks.list_for(accounts["tb_cons01"], "training")[0]["status"] == "Closed"
    with pytest.raises(NotFound):
        svc.training.open_detail(accounts["tb_cons02"], closing)


def test_bookmark_training(svc, accounts):  # TC-M5-14
    tid = add(svc, accounts["tb_prod01"])
    assert svc.bookmarks.toggle(accounts["tb_cons01"], "training", tid)
    assert not svc.bookmarks.toggle(accounts["tb_cons01"], "training", tid)


def test_edit_delete_and_ownership(svc, accounts, gateway):  # TC-M5-15, BR-03
    ctx = accounts["tb_prod01"]
    tid = add(svc, ctx)
    other = add(svc, ctx, title="T02", training_type="Remote", city="")
    with pytest.raises(ValidationError):
        svc.training.update(ctx, tid, training_form(D0 + timedelta(days=10), city=""))
    svc.training.update(ctx, tid, training_form(D0 + timedelta(days=10), title="Renamed"))
    svc.training.delete(ctx, tid)
    with pytest.raises(AccessDenied):
        svc.training.delete(accounts["tb_prod02"], other)
    assert [r["title"] for r in gateway.query_all("SELECT title FROM trainings")] == ["T02"]
