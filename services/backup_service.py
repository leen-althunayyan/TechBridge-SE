"""BackupService (operations): ZIP backup and verified restore of the database and uploads.

SDD Table 42, NFR-REL-04, NFR-REL-05. A backup ZIP holds a consistent SQLite snapshot (online
backup API), every uploaded file and ``manifest.json`` with row counts and SHA-256 checksums.
A restore is verified first (checksums, ``PRAGMA integrity_check``, row counts); if any check
fails the live data is left untouched.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from core import timeutil
from core.errors import ValidationError
from data.file_store import STORED_NAME_RE
from data.repositories.analytics_repo import AnalyticsRepository

log = logging.getLogger("techbridge.services.backup")
DB_ENTRY = "techbridge.db"
MANIFEST = "manifest.json"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BackupService:
    """Create and restore backups."""

    def __init__(self, gateway, file_store):
        self.gateway = gateway
        self.files = file_store

    def create_backup(self) -> bytes:
        """Return a ZIP with the database snapshot, the uploads and a manifest."""
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / DB_ENTRY
            with self.gateway.connection() as live:
                dest = sqlite3.connect(snapshot)
                try:
                    live.backup(dest)
                    counts = AnalyticsRepository.table_counts(dest)
                finally:
                    dest.close()
            db_bytes = snapshot.read_bytes()
        buffer = io.BytesIO()
        manifest = {"created_at": timeutil.now_db(), "db_sha256": _sha256(db_bytes),
                    "row_counts": counts, "files": {}}
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(DB_ENTRY, db_bytes)
            for name in sorted(self.files.list_names()):
                data = self.files.read(name)
                manifest["files"][name] = _sha256(data)
                archive.writestr(f"uploads/{name}", data)
            archive.writestr(MANIFEST, json.dumps(manifest, indent=2))
        log.info("Backup created: %d tables, %d files", len(counts), len(manifest["files"]))
        return buffer.getvalue()

    def restore(self, zip_bytes: bytes) -> dict:
        """Verify a backup ZIP, then replace the live database and uploads; return the manifest."""
        try:
            archive = zipfile.ZipFile(io.BytesIO(zip_bytes))
        except zipfile.BadZipFile as exc:
            raise ValidationError("This is not a TechBridge backup file.") from exc
        with archive, tempfile.TemporaryDirectory() as tmp:
            names = set(archive.namelist())
            if MANIFEST not in names or DB_ENTRY not in names:
                raise ValidationError("The backup is incomplete (manifest or database missing).")
            manifest = json.loads(archive.read(MANIFEST))
            db_bytes = archive.read(DB_ENTRY)
            if _sha256(db_bytes) != manifest.get("db_sha256"):
                raise ValidationError("Backup verification failed: database checksum mismatch.")
            uploads: dict[str, bytes] = {}
            for name, digest in manifest.get("files", {}).items():
                if not STORED_NAME_RE.match(name) or f"uploads/{name}" not in names:
                    raise ValidationError(f"Backup verification failed: file {name} is missing.")
                data = archive.read(f"uploads/{name}")
                if _sha256(data) != digest:
                    raise ValidationError(f"Backup verification failed: checksum mismatch for {name}.")
                uploads[name] = data
            snapshot = Path(tmp) / DB_ENTRY
            snapshot.write_bytes(db_bytes)
            check = sqlite3.connect(snapshot)
            try:
                if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValidationError("Backup verification failed: database integrity check.")
                if AnalyticsRepository.table_counts(check) != manifest.get("row_counts"):
                    raise ValidationError("Backup verification failed: row counts differ from the manifest.")
            finally:
                check.close()

            # Verified: swap the live data.
            source = sqlite3.connect(snapshot)
            try:
                with self.gateway.connection() as live:
                    source.backup(live)
            finally:
                source.close()
            self.files.ensure()
            for name in self.files.list_names() - set(uploads):
                self.files.delete(name)
            for name, data in uploads.items():
                (self.files.upload_dir / name).write_bytes(data)
        log.info("Backup from %s restored", manifest.get("created_at"))
        return manifest

    def wipe_uploads_for_test(self) -> None:  # pragma: no cover - used only by the restore drill
        """Remove the uploads folder (restore drill helper)."""
        shutil.rmtree(self.files.upload_dir, ignore_errors=True)
