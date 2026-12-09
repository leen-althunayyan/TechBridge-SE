"""Integration and data-integrity tests (STS 6.7) and security checks (STS 6.9)."""

from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from datetime import timedelta

import pytest

from core.errors import ValidationError
from services.registry import build_services
from tests.helpers import T0, event_form, training_form, upload, video_form

_ORPHAN = "SELECT COUNT(*) FROM {child} x LEFT JOIN {parent} p USING ({key}) WHERE p.{key} IS NULL"
CHILD_CHECKS = {
    child: _ORPHAN.format(child=child, parent=parent, key=key)
    for child, parent, key in (
        ("resource_bookmarks", "resources", "resource_id"), ("video_ratings", "videos", "video_id"),
        ("video_reactions", "videos", "video_id"), ("video_comments", "videos", "video_id"),
        ("video_reports", "videos", "video_id"), ("video_bookmarks", "videos", "video_id"),
        ("event_bookmarks", "events", "event_id"), ("training_bookmarks", "trainings", "training_id"),
    )
}
CHILD_CHECKS["activities"] = (
    "SELECT COUNT(*) FROM activities WHERE (resource_id IS NOT NULL AND resource_id NOT IN "
    "(SELECT resource_id FROM resources)) OR (video_id IS NOT NULL AND video_id NOT IN (SELECT video_id FROM videos))")


def test_resource_end_to_end(svc, accounts, pdf_bytes):  # TC-INT-01
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    c = accounts["tb_cons01"]
    assert svc.resources.search(c, keyword="chapter").total == 1
    svc.resources.open_detail(c, rid, count_view=True)
    svc.resources.record_download(c, rid)
    svc.bookmarks.toggle(c, "resource", rid)
    actions = svc.dashboards.consumer_dashboard(c).recent_activity["action"].tolist()
    assert sorted(actions) == ["bookmark_add", "download", "view"]
    metrics = svc.dashboards.producer_dashboard(accounts["tb_prod01"]).metrics
    assert (metrics["Views"], metrics["Downloads"]) == (1, 1)


def test_no_orphans_after_deletes(svc, accounts, pdf_bytes, gateway):  # TC-INT-03, NFR-REL-11
    p, c = accounts["tb_prod01"], accounts["tb_cons01"]
    rid = upload(svc, p, pdf_bytes)
    vid = svc.videos.add(p, video_form())
    eid = svc.events.create(p, event_form(T0 + timedelta(days=1)))
    tid = svc.training.create(p, training_form(T0.date() + timedelta(days=5)))
    for item_type, item_id in (("resource", rid), ("video", vid), ("event", eid), ("training", tid)):
        svc.bookmarks.toggle(c, item_type, item_id)
    svc.engagement.rate(c, vid, 5)
    svc.engagement.post_comment(c, vid, "x")
    svc.resources.delete(p, rid)
    svc.videos.delete(p, vid)
    svc.events.delete(p, eid)
    svc.training.delete(p, tid)
    for name, sql in CHILD_CHECKS.items():
        assert gateway.scalar(sql) == 0, name
    assert gateway.scalar("SELECT COUNT(*) FROM activities WHERE producer_id IS NULL") == 0
    assert svc.resources.files.list_names() == set()


def test_database_configuration(gateway):  # TC-INT-07, NFR-SEC-17
    assert gateway.pragma("journal_mode") == "wal"
    assert gateway.pragma("foreign_keys") == 1
    assert gateway.pragma("user_version") == 1


def test_startup_self_check_on_empty_storage(tmp_path):  # TC-INT-08, NFR-REL-07
    storage = tmp_path / "fresh" / "storage"
    svc = build_services(storage / "techbridge.db", storage / "uploads")
    assert (storage / "uploads").is_dir() and (storage / "techbridge.db").is_file()
    tables = svc.auth.gateway.query_all("SELECT name FROM sqlite_master WHERE type = 'table' "
                                        "AND name NOT LIKE 'sqlite_%'")
    assert len(tables) == 16
    indexes = svc.auth.gateway.query_all("SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'ix_%'")
    assert len(indexes) == 17                       # TC-NFR-08, NFR-PERF-10
    build_services(storage / "techbridge.db", storage / "uploads")   # second start is idempotent


@pytest.mark.parametrize("sql", [
    "INSERT INTO videos (producer_id, title, course_code, topic, original_url, platform, external_id, embed_url,"
    " added_at) VALUES (:c, 't', 'CSC 305', 'x', 'u', 'youtube', 'abcdefghijk', 'e', 'now')",
    "INSERT INTO follows VALUES (:p, :p2, 'now')",
    "INSERT INTO follows VALUES (:c, :c2, 'now')",
    "INSERT INTO activities (consumer_id, action, producer_id, occurred_at) VALUES (:p, 'follow', :p2, 'now')",
])
def test_role_enforcement_triggers(svc, accounts, gateway, sql):  # TC-INT-06, BR-08
    ids = {"c": accounts["tb_cons01"].user_id, "c2": accounts["tb_cons02"].user_id,
           "p": accounts["tb_prod01"].user_id, "p2": accounts["tb_prod02"].user_id}
    with gateway.connection() as conn:
        conn.execute("INSERT OR IGNORE INTO courses VALUES ('CSC 305', 'SE')")
        with pytest.raises(sqlite3.IntegrityError, match="Only Content|Activity history"):
            conn.execute(sql, ids)


def test_backup_and_restore(svc, accounts, pdf_bytes, gateway):  # TC-INT-09, NFR-REL-04, NFR-REL-05
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    archive = svc.backup.create_backup()
    svc.resources.delete(accounts["tb_prod01"], rid)
    assert gateway.scalar("SELECT COUNT(*) FROM resources") == 0
    manifest = svc.backup.restore(archive)
    assert manifest["row_counts"]["resources"] == 1
    assert gateway.scalar("SELECT COUNT(*) FROM resources") == 1
    data, _name, _mime = svc.resources.download_payload(accounts["tb_cons01"], rid)
    assert data == pdf_bytes
    assert svc.auth.login("consumer", "tb_cons01", "Cons1234")          # logins still work


def test_corrupt_backup_rejected(svc, accounts, pdf_bytes, gateway):  # TC-INT-10
    upload(svc, accounts["tb_prod01"], pdf_bytes)
    archive = zipfile.ZipFile(io.BytesIO(svc.backup.create_backup()))
    tampered = io.BytesIO()
    with zipfile.ZipFile(tampered, "w") as out:
        for item in archive.infolist():
            data = archive.read(item)
            if item.filename.startswith("uploads/"):
                data = data + b"tampered"
            out.writestr(item.filename, data)
    upload(svc, accounts["tb_prod01"], pdf_bytes, title="Added after backup")
    with pytest.raises(ValidationError, match="checksum mismatch"):
        svc.backup.restore(tampered.getvalue())
    assert gateway.scalar("SELECT COUNT(*) FROM resources") == 2          # live data untouched
    with pytest.raises(ValidationError):
        svc.backup.restore(b"not a zip")
    manifest = json.loads(archive.read("manifest.json"))
    assert set(manifest) == {"created_at", "db_sha256", "row_counts", "files"}


def test_secrets_never_logged(svc, accounts, caplog):  # TC-NFR-12, NFR-SEC-05
    caplog.set_level("DEBUG")
    with pytest.raises(Exception):
        svc.auth.login("consumer", "tb_cons01", "WrongSecret9")
    svc.auth.login("consumer", "tb_cons01", "Cons1234")
    text = caplog.text
    assert "WrongSecret9" not in text and "Cons1234" not in text and "test-pepper" not in text
