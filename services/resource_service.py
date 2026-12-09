"""ResourceService (M2): upload, search, detail, preview, download, edit and delete resources.

Uploaded files are stored unchanged (FileStore), so a PDF keeps its original visual format;
the preview of a PDF returns the original bytes for in-browser rendering, never extracted text.
FR-M2-01 to FR-M2-19, BR-03, BR-08, UC-05 to UC-08.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from pathlib import PurePath

import config
from core import timeutil
from core import validators as v
from core.errors import DomainError, NotFound, StorageError, ValidationError
from core.guards import require_login, require_owner, require_role
from core.session import UserContext
from data.repositories.resource_repo import ResourceRepository
from services.activity_service import ActivityRecorder
from services.common import Page, like_pattern, page_bounds, read, unit_of_work

log = logging.getLogger("techbridge.services.resources")

FILE_RULE_MESSAGE = "Only PDF and Word (.docx) files up to 10 MB are allowed"
UPLOAD_FAILED = "Upload failed. Please try again."


@dataclass
class UploadedFile:
    """A file chosen in the uploader: original name and exact bytes."""

    name: str
    data: bytes


@dataclass
class Preview:
    """What the detail page shows: the original PDF bytes, or the paragraphs of a DOCX."""

    kind: str                      # "pdf", "docx" or "none"
    pdf_bytes: bytes | None = None
    paragraphs: list[str] | None = None


class ResourceService:
    """Business rules for study summaries and free resources."""

    def __init__(self, gateway, file_store, bookmarks):
        self.gateway = gateway
        self.files = file_store
        self.bookmarks = bookmarks

    # ------------------------------------------------------------------ validation
    def _validate_metadata(self, form: dict) -> dict:
        errors = v.FieldErrors()
        data = {
            "title": v.text(errors, "title", "Title", form.get("title"), max_len=config.TITLE_MAX),
            "course_code": v.course_code(errors, form.get("course_code")),
            "course_name": v.text(errors, "course_name", "Course name", form.get("course_name"),
                                  max_len=config.COURSE_NAME_MAX),
            "instructor_name": v.collapse_spaces(form.get("instructor_name")),
            "category": v.choice(errors, "category", "Category", form.get("category"),
                                 config.RESOURCE_CATEGORIES),
            "description": v.text(errors, "description", "Description", form.get("description"),
                                  required=False, max_len=config.DESCRIPTION_MAX) or None,
        }
        v.text(errors, "instructor_name", "Instructor name", data["instructor_name"],
               max_len=config.INSTRUCTOR_MAX)
        errors.raise_if_any()
        return data

    def _validate_file(self, upload: UploadedFile | None) -> tuple[str, str]:
        """Check size and signature; return (file_type, safe original name) (FR-M2-03, NFR-SEC-15)."""
        if upload is None or not upload.data:
            raise ValidationError(FILE_RULE_MESSAGE, {"file": FILE_RULE_MESSAGE})
        if len(upload.data) > config.MAX_UPLOAD_BYTES:
            raise ValidationError(FILE_RULE_MESSAGE, {"file": FILE_RULE_MESSAGE})
        file_type = self.files.sniff_type(upload.data, upload.name)
        if file_type is None:
            raise ValidationError(FILE_RULE_MESSAGE, {"file": FILE_RULE_MESSAGE})
        original = PurePath(upload.name.replace("\\", "/")).name[:150] or f"resource.{file_type}"
        return file_type, original

    # ------------------------------------------------------------------ upload (UC-05)
    def upload(self, ctx: UserContext | None, form: dict, upload: UploadedFile | None) -> int:
        """Validate, save the file under a UUID name, then insert the record; roll back the file on failure."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        data = self._validate_metadata(form)
        file_type, original = self._validate_file(upload)
        stored_name = self.files.save(upload.data, file_type)
        try:
            with unit_of_work(self.gateway, UPLOAD_FAILED) as conn:
                ResourceRepository.ensure_course(conn, data["course_code"], data["course_name"])
                resource_id = ResourceRepository.insert(conn, {
                    **data, "uploader_id": ctx.user_id, "original_name": original,
                    "stored_name": stored_name, "file_type": file_type,
                    "file_size_bytes": len(upload.data), "uploaded_at": timeutil.now_db(),
                })
        except DomainError:
            self.files.delete(stored_name)
            raise
        except Exception as exc:  # noqa: BLE001 - any failure must not leave an orphan file
            self.files.delete(stored_name)
            log.error("Upload failed: %s", exc)
            raise StorageError(UPLOAD_FAILED) from exc
        log.info("Resource %s uploaded by %s (%s, %d bytes)", resource_id, ctx.user_id, file_type,
                 len(upload.data))
        return resource_id

    # ------------------------------------------------------------------ list & search (UC-06)
    def search(self, ctx: UserContext | None, *, keyword: str | None = None,
               course_code: str | None = None, instructor: str | None = None,
               uploader_id: int | None = None, category: str | None = None, page: int = 1) -> Page:
        """Newest-first list with keyword and combined filters."""
        require_login(ctx)
        page, limit, offset = page_bounds(page)
        rows, total = read(self.gateway, ResourceRepository.search, keyword=like_pattern(keyword),
                           course_code=course_code or None, instructor=instructor or None,
                           uploader_id=int(uploader_id) if uploader_id else None,
                           category=category or None, limit=limit, offset=offset)
        return Page(rows, total, page)

    def filter_options(self, ctx: UserContext | None) -> dict:
        require_login(ctx)
        return read(self.gateway, ResourceRepository.filter_options)

    # ------------------------------------------------------------------ detail (UC-07)
    def open_detail(self, ctx: UserContext | None, resource_id: int, count_view: bool = False) -> dict:
        """Resource detail; ``count_view`` adds one view and a Consumer 'view' activity."""
        ctx = require_login(ctx)
        if count_view:
            with unit_of_work(self.gateway) as conn:
                if ResourceRepository.get(conn, int(resource_id)) is None:
                    raise NotFound("This resource is no longer available.")
                ResourceRepository.increment_view(conn, int(resource_id))
                ActivityRecorder.record(conn, ctx, "view", "resource", int(resource_id))
        resource = read(self.gateway, ResourceRepository.get, int(resource_id))
        if resource is None:
            raise NotFound("This resource is no longer available.")
        resource["is_owner"] = resource["uploader_id"] == ctx.user_id
        resource["is_bookmarked"] = self.bookmarks.is_bookmarked(ctx, "resource", int(resource_id))
        resource["file_available"] = self.files.exists(resource["stored_name"])
        return resource

    def preview(self, ctx: UserContext | None, resource_id: int) -> Preview:
        """PDF: the original bytes (rendered visually in the browser). DOCX: its paragraphs (FR-M2-13)."""
        require_login(ctx)
        resource = read(self.gateway, ResourceRepository.get, int(resource_id))
        if resource is None or not self.files.exists(resource["stored_name"]):
            return Preview("none")
        data = self.files.read(resource["stored_name"])
        if resource["file_type"] == "pdf":
            return Preview("pdf", pdf_bytes=data)
        try:
            from docx import Document

            document = Document(io.BytesIO(data))
            paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
            return Preview("docx", paragraphs=paragraphs) if paragraphs else Preview("none")
        except Exception as exc:  # noqa: BLE001 - a damaged DOCX still downloads
            log.warning("DOCX preview failed for resource %s: %s", resource_id, exc)
            return Preview("none")

    def download_payload(self, ctx: UserContext | None, resource_id: int) -> tuple[bytes, str, str]:
        """The original file bytes, a download name and its MIME type (FR-M2-14)."""
        require_login(ctx)
        resource = read(self.gateway, ResourceRepository.get, int(resource_id))
        if resource is None or not self.files.exists(resource["stored_name"]):
            log.error("File missing for resource %s", resource_id)
            raise NotFound("This file is no longer available")
        return (self.files.read(resource["stored_name"]), resource["original_name"],
                config.FILE_MIME[resource["file_type"]])

    def record_download(self, ctx: UserContext | None, resource_id: int) -> None:
        """Add one download and a Consumer 'download' activity (FR-M2-15, FR-M6-07)."""
        ctx = require_login(ctx)
        with unit_of_work(self.gateway) as conn:
            if ResourceRepository.get(conn, int(resource_id)) is None:
                raise NotFound()
            ResourceRepository.increment_download(conn, int(resource_id))
            ActivityRecorder.record(conn, ctx, "download", "resource", int(resource_id))

    # ------------------------------------------------------------------ edit & delete (UC-08)
    def update(self, ctx: UserContext | None, resource_id: int, form: dict,
               upload: UploadedFile | None = None) -> None:
        """Owner edits metadata and may replace the file (same validation as upload, FR-M2-17)."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, ResourceRepository.get, int(resource_id))
        if current is None:
            raise NotFound("This resource is no longer available.")
        require_owner(ctx, current["uploader_id"])
        data = self._validate_metadata(form)
        file_fields = {k: current[k] for k in ("original_name", "stored_name", "file_type")}
        file_fields["file_size_bytes"] = current["file_size_bytes"]
        new_stored = None
        if upload is not None and upload.data:
            file_type, original = self._validate_file(upload)
            new_stored = self.files.save(upload.data, file_type)
            file_fields = {"original_name": original, "stored_name": new_stored, "file_type": file_type,
                           "file_size_bytes": len(upload.data)}
        try:
            with unit_of_work(self.gateway, "Changes could not be saved. Please try again.") as conn:
                ResourceRepository.ensure_course(conn, data["course_code"], data["course_name"])
                ResourceRepository.update(conn, int(resource_id), {
                    **data, **file_fields, "updated_at": timeutil.now_db()})
        except Exception:
            if new_stored:
                self.files.delete(new_stored)
            raise
        if new_stored:
            self.files.delete(current["stored_name"])

    def delete(self, ctx: UserContext | None, resource_id: int) -> None:
        """Owner deletes the resource: row, bookmarks, activities, then the stored file (FR-M2-18)."""
        ctx = require_role(ctx, config.ROLE_PRODUCER)
        current = read(self.gateway, ResourceRepository.get, int(resource_id))
        if current is None:
            raise NotFound("This resource is no longer available.")
        require_owner(ctx, current["uploader_id"])
        with unit_of_work(self.gateway, "The resource could not be deleted. Please try again.") as conn:
            ResourceRepository.delete(conn, int(resource_id))
        self.files.delete(current["stored_name"])
        log.info("Resource %s deleted by its owner %s", resource_id, ctx.user_id)

    def course_name(self, course_code: str) -> str | None:
        """Known name of a course code (pre-fills the upload form)."""
        errors = v.FieldErrors()
        code = v.course_code(errors, course_code)
        if errors.errors:
            return None
        return read(self.gateway, ResourceRepository.course_name, code)

    # ------------------------------------------------------------------ maintenance
    def reconcile_files(self) -> int:
        """Delete stored files that no resource row references (e.g. after a crash); return the count."""
        referenced = read(self.gateway, ResourceRepository.stored_names)
        orphans = self.files.list_names() - referenced
        for name in orphans:
            self.files.delete(name)
        if orphans:
            log.warning("Removed %d orphan upload file(s)", len(orphans))
        return len(orphans)
