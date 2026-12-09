"""M2 – Study Summaries & Free Resources Hub (STS 6.2)."""

from __future__ import annotations

import hashlib
import re
import sqlite3

import pytest

import config
from core.errors import AccessDenied, NotFound, StorageError, ValidationError
from data.repositories.resource_repo import ResourceRepository
from services.resource_service import UploadedFile
from tests.helpers import RESOURCE_FORM, make_pdf, upload

FILE_MESSAGE = re.escape("Only PDF and Word (.docx) files up to 10 MB are allowed")


def _pdf_of_size(size: int) -> bytes:
    base = make_pdf("Boundary")
    return base + b"%" * (size - len(base))


def test_upload_pdf_stored_unchanged(svc, accounts, pdf_bytes, gateway):  # TC-M2-01, FR-M2-06
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    row = gateway.query_one("SELECT * FROM resources WHERE resource_id = ?", (rid,))
    assert row["file_type"] == "pdf" and row["uploader_id"] == accounts["tb_prod01"].user_id
    stored = svc.resources.files.read(row["stored_name"])
    assert stored == pdf_bytes                       # original format kept byte-for-byte
    assert svc.resources.search(accounts["tb_cons01"]).items[0]["resource_id"] == rid


def test_upload_docx(svc, accounts, docx_bytes, gateway):  # TC-M2-02, FR-M2-05
    rid = upload(svc, accounts["tb_prod01"], docx_bytes, "notes.docx", category="Lecture Notes")
    assert gateway.query_one("SELECT file_type, category FROM resources WHERE resource_id = ?", (rid,)) == {
        "file_type": "docx", "category": "Lecture Notes"}


def test_file_size_boundary(svc, accounts):  # TC-M2-03, NFR-SEC-15
    ctx = accounts["tb_prod01"]
    upload(svc, ctx, _pdf_of_size(config.MAX_UPLOAD_BYTES), "exactly_10MB.pdf")
    with pytest.raises(ValidationError, match=FILE_MESSAGE):
        upload(svc, ctx, _pdf_of_size(config.MAX_UPLOAD_BYTES + 1), "over_10MB.pdf")
    assert len(svc.resources.files.list_names()) == 1


@pytest.mark.parametrize("name,data", [("slides.pptx", b"PK\x03\x04pptx"), ("legacy.doc", b"\xd0\xcf\x11\xe0"),
                                       ("empty.pdf", b""), ("fake.pdf", b"MZ\x90\x00executable"),
                                       ("broken.docx", b"PK\x03\x04not-a-docx")])
def test_disallowed_or_disguised_files(svc, accounts, name, data):  # TC-M2-04, TC-M2-05
    with pytest.raises(ValidationError, match=FILE_MESSAGE):
        upload(svc, accounts["tb_prod01"], data, name)
    assert svc.resources.files.list_names() == set()


def test_course_code_normalised(svc, accounts, pdf_bytes, gateway):  # TC-M2-06
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes, course_code="csc305")
    assert gateway.scalar("SELECT course_code FROM resources WHERE resource_id = ?", (rid,)) == "CSC 305"
    with pytest.raises(ValidationError):
        upload(svc, accounts["tb_prod01"], pdf_bytes, course_code="CSC 3055")


def test_title_and_description_lengths(svc, accounts, pdf_bytes):  # TC-M2-07
    ctx = accounts["tb_prod01"]
    upload(svc, ctx, pdf_bytes, title="t" * 150, description="d" * 1000)
    with pytest.raises(ValidationError):
        upload(svc, ctx, pdf_bytes, title="t" * 151)
    with pytest.raises(ValidationError):
        upload(svc, ctx, pdf_bytes, description="d" * 1001)


def test_missing_metadata(svc, accounts, pdf_bytes):  # TC-M2-08
    with pytest.raises(ValidationError):
        upload(svc, accounts["tb_prod01"], pdf_bytes, instructor_name="")
    with pytest.raises(ValidationError):
        upload(svc, accounts["tb_prod01"], pdf_bytes, category="")


def test_system_generated_storage_name(svc, accounts, pdf_bytes, gateway):  # TC-M2-09
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes, "الفصل ملخص.pdf", title="ملخص الفصل")
    row = gateway.query_one("SELECT stored_name, original_name, title FROM resources WHERE resource_id = ?", (rid,))
    assert len(row["stored_name"]) == 36 and row["stored_name"].endswith(".pdf")
    assert row["original_name"] == "الفصل ملخص.pdf" and row["title"] == "ملخص الفصل"


def test_upload_rollback_removes_file(svc, accounts, pdf_bytes, gateway, monkeypatch):  # TC-M2-10, NFR-REL-06
    def broken_insert(conn, data):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(ResourceRepository, "insert", staticmethod(broken_insert))
    with pytest.raises(StorageError, match="Upload failed. Please try again."):
        upload(svc, accounts["tb_prod01"], pdf_bytes)
    assert svc.resources.files.list_names() == set()
    assert gateway.scalar("SELECT COUNT(*) FROM resources") == 0


def test_list_paging_newest_first(svc, accounts, pdf_bytes, clock):  # TC-M2-11, FR-M2-08
    for i in range(12):
        upload(svc, accounts["tb_prod01"], pdf_bytes, title=f"Resource {i:02d}")
        clock.advance(minutes=1)
    page1 = svc.resources.search(accounts["tb_cons01"])
    assert page1.total == 12 and page1.pages == 2 and len(page1.items) == 10
    assert page1.items[0]["title"] == "Resource 11"
    assert len(svc.resources.search(accounts["tb_cons01"], page=2).items) == 2


def test_keyword_search_and_filters(svc, accounts, pdf_bytes):  # TC-M2-12, TC-M2-13
    ctx = accounts["tb_prod01"]
    upload(svc, ctx, pdf_bytes, title="Chapter summary", description="normalisation rules")
    upload(svc, ctx, pdf_bytes, title="Lab", course_code="CSC 210", course_name="Data Structures",
           instructor_name="Dr. Mona", category="Lab Sheet", description="Arrays and stacks")
    reader = accounts["tb_cons01"]
    assert svc.resources.search(reader, keyword="DATABASE").total == 0
    assert svc.resources.search(reader, keyword="NORMALISATION").total == 1
    assert svc.resources.search(reader, keyword="data structures").total == 1
    combined = svc.resources.search(reader, keyword="chapter", course_code="CSC 305", instructor="dr. ahmed",
                                    category="Summary", uploader_id=ctx.user_id)
    assert combined.total == 1
    assert svc.resources.search(reader, keyword="zzqx-nothing").total == 0       # TC-M2-14


def test_search_input_is_literal(svc, accounts, pdf_bytes):  # TC-M2-15, NFR-SEC-12
    upload(svc, accounts["tb_prod01"], pdf_bytes)
    assert svc.resources.search(accounts["tb_cons01"], keyword="%' OR 1=1 --").total == 0
    assert svc.resources.search(accounts["tb_cons01"], keyword="_").total == 0


def test_detail_view_count_and_activity(svc, accounts, pdf_bytes, gateway):  # TC-M2-16, FR-M2-15
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    reader = accounts["tb_cons01"]
    assert svc.resources.open_detail(reader, rid, count_view=True)["view_count"] == 1
    assert svc.resources.open_detail(reader, rid, count_view=False)["view_count"] == 1   # rerun
    assert svc.resources.open_detail(reader, rid, count_view=True)["view_count"] == 2    # reopened
    assert gateway.scalar("SELECT COUNT(*) FROM activities WHERE action = 'view'") == 2


def test_pdf_preview_is_the_original_file(svc, accounts, pdf_bytes, docx_bytes):  # TC-M2-17, FR-M2-13
    pdf_id = upload(svc, accounts["tb_prod01"], pdf_bytes)
    docx_id = upload(svc, accounts["tb_prod01"], docx_bytes, "notes.docx")
    preview = svc.resources.preview(accounts["tb_cons01"], pdf_id)
    assert preview.kind == "pdf" and preview.pdf_bytes == pdf_bytes   # rendered visually, never as text
    docx_preview = svc.resources.preview(accounts["tb_cons01"], docx_id)
    assert docx_preview.kind == "docx" and "ملخص قواعد البيانات" in docx_preview.paragraphs


def test_download_identical_bytes_and_counter(svc, accounts, pdf_bytes, gateway):  # TC-M2-18, FR-M2-14
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes, "summary_valid.pdf")
    data, name, mime = svc.resources.download_payload(accounts["tb_cons01"], rid)
    assert hashlib.sha256(data).hexdigest() == hashlib.sha256(pdf_bytes).hexdigest()
    assert (name, mime) == ("summary_valid.pdf", "application/pdf")
    svc.resources.record_download(accounts["tb_cons01"], rid)
    assert gateway.scalar("SELECT download_count FROM resources") == 1
    assert gateway.scalar("SELECT COUNT(*) FROM activities WHERE action = 'download'") == 1


def test_bookmark_resource(svc, accounts, pdf_bytes, gateway):  # TC-M2-20, FR-M2-16
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    reader = accounts["tb_cons01"]
    assert svc.bookmarks.toggle(reader, "resource", rid) is True
    assert svc.resources.open_detail(reader, rid)["is_bookmarked"]
    assert svc.bookmarks.toggle(reader, "resource", rid) is False
    actions = [r["action"] for r in gateway.query_all("SELECT action FROM activities ORDER BY activity_id")]
    assert actions == ["bookmark_add", "bookmark_remove"]


def test_engagement_hidden_from_producer(svc, accounts, pdf_bytes, gateway):  # TC-M2-21, BR-08
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    with pytest.raises(AccessDenied):
        svc.bookmarks.toggle(accounts["tb_prod02"], "resource", rid)
    with gateway.connection() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO resource_bookmarks VALUES (?, ?, '2026-11-24 10:00:00')",
                     (accounts["tb_prod02"].user_id, rid))


def test_edit_replaces_file(svc, accounts, pdf_bytes, docx_bytes, gateway):  # TC-M2-22, FR-M2-17
    ctx = accounts["tb_prod01"]
    rid = upload(svc, ctx, pdf_bytes)
    old_name = gateway.scalar("SELECT stored_name FROM resources")
    svc.resources.update(ctx, rid, {**RESOURCE_FORM, "title": "Updated title"}, UploadedFile("n.docx", docx_bytes))
    row = gateway.query_one("SELECT title, stored_name, file_type, updated_at FROM resources")
    assert row["title"] == "Updated title" and row["file_type"] == "docx" and row["updated_at"]
    assert svc.resources.files.list_names() == {row["stored_name"]} and old_name != row["stored_name"]


def test_edit_validation(svc, accounts, pdf_bytes):  # TC-M2-23
    ctx = accounts["tb_prod01"]
    rid = upload(svc, ctx, pdf_bytes)
    with pytest.raises(ValidationError):
        svc.resources.update(ctx, rid, {**RESOURCE_FORM, "course_code": "CSC30"})
    with pytest.raises(ValidationError, match=FILE_MESSAGE):
        big = UploadedFile("big.pdf", _pdf_of_size(config.MAX_UPLOAD_BYTES + 1))
        svc.resources.update(ctx, rid, RESOURCE_FORM, big)
    assert svc.resources.open_detail(ctx, rid)["title"] == RESOURCE_FORM["title"]


def test_delete_own_resource_cascades(svc, accounts, pdf_bytes, gateway):  # TC-M2-24, FR-M2-18, NFR-REL-11
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    for name in ("tb_cons01", "tb_cons02"):
        svc.bookmarks.toggle(accounts[name], "resource", rid)
    svc.resources.open_detail(accounts["tb_cons01"], rid, count_view=True)
    svc.resources.delete(accounts["tb_prod01"], rid)
    assert gateway.scalar("SELECT COUNT(*) FROM resources") == 0
    assert gateway.scalar("SELECT COUNT(*) FROM resource_bookmarks") == 0
    assert gateway.scalar("SELECT COUNT(*) FROM activities WHERE resource_id IS NOT NULL") == 0
    assert svc.resources.files.list_names() == set()
    with pytest.raises(NotFound):
        svc.resources.open_detail(accounts["tb_cons01"], rid)


def test_ownership_enforced(svc, accounts, pdf_bytes, gateway):  # TC-M2-26, BR-03, NFR-SEC-07
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    with pytest.raises(AccessDenied, match="only change content you created"):
        svc.resources.update(accounts["tb_prod02"], rid, {**RESOURCE_FORM, "title": "Hijacked"})
    with pytest.raises(AccessDenied):
        svc.resources.delete(accounts["tb_prod02"], rid)
    with pytest.raises(AccessDenied):
        svc.resources.delete(accounts["tb_cons01"], rid)
    assert gateway.scalar("SELECT title FROM resources") == RESOURCE_FORM["title"]
    assert not svc.resources.open_detail(accounts["tb_prod02"], rid)["is_owner"]


def test_consumer_cannot_upload_and_trigger_blocks(svc, accounts, pdf_bytes, gateway):  # TC-M1-24, TC-M2-27
    with pytest.raises(AccessDenied):
        upload(svc, accounts["tb_cons01"], pdf_bytes)
    with gateway.connection() as conn, pytest.raises(sqlite3.IntegrityError, match="Only Content Producers"):
        conn.execute("INSERT OR IGNORE INTO courses VALUES ('CSC 305', 'SE')")
        conn.execute("""INSERT INTO resources (uploader_id, course_code, title, instructor_name, category,
                        original_name, stored_name, file_type, file_size_bytes, uploaded_at)
                        VALUES (?, 'CSC 305', 't', 'i', 'Summary', 'a.pdf', 'x.pdf', 'pdf', 1, '2026-11-24')""",
                     (accounts["tb_cons01"].user_id,))


def test_missing_file_is_reported(svc, accounts, pdf_bytes, gateway):  # UC-07 E2
    rid = upload(svc, accounts["tb_prod01"], pdf_bytes)
    svc.resources.files.delete(gateway.scalar("SELECT stored_name FROM resources"))
    with pytest.raises(NotFound, match="no longer available"):
        svc.resources.download_payload(accounts["tb_cons01"], rid)
    assert svc.resources.preview(accounts["tb_cons01"], rid).kind == "none"


def test_orphan_files_reconciled(svc, accounts, pdf_bytes):  # NFR-REL-07
    svc.resources.files.save(pdf_bytes, "pdf")
    assert svc.resources.reconcile_files() == 1 and svc.resources.files.list_names() == set()
