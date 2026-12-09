"""FileStore: private storage for uploaded PDF/DOCX files (FR-M2-06, NFR-SEC-15, NFR-SEC-16).

Files are written **byte-for-byte unchanged** under system-generated names
(``uuid4().hex`` + extension) in ``storage/uploads/``, which is never served publicly: users
get the original file only through the download button, so a PDF keeps its exact visual
format. The user-supplied file name is never used on disk.
"""

from __future__ import annotations

import io
import logging
import re
import uuid
import zipfile
from pathlib import Path

import config

log = logging.getLogger("techbridge.data")
STORED_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(pdf|docx)$")


class FileStore:
    """Save, read and delete uploaded files."""

    def __init__(self, upload_dir: str | Path | None = None):
        self.upload_dir = Path(upload_dir or config.UPLOAD_DIR)

    def ensure(self) -> None:
        """Create the upload folder if missing."""
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def sniff_type(data: bytes, filename: str) -> str | None:
        """Return ``pdf`` or ``docx`` when extension AND file signature agree, else None."""
        ext = Path(filename or "").suffix.lower().lstrip(".")
        if ext == "pdf":
            return "pdf" if data.startswith(b"%PDF-") else None
        if ext == "docx":
            if not data.startswith(b"PK"):
                return None
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    names = set(archive.namelist())
            except (zipfile.BadZipFile, OSError):
                return None
            return "docx" if {"word/document.xml", "[Content_Types].xml"} <= names else None
        return None

    def _path(self, stored_name: str) -> Path:
        if not STORED_NAME_RE.match(stored_name or ""):
            raise ValueError("Invalid stored file name")
        return self.upload_dir / stored_name

    def save(self, data: bytes, file_type: str) -> str:
        """Write the file under a new UUID name and return that name."""
        self.ensure()
        stored_name = f"{uuid.uuid4().hex}.{file_type}"
        path = self._path(stored_name)
        path.write_bytes(data)
        return stored_name

    def read(self, stored_name: str) -> bytes:
        """Return the exact bytes that were uploaded."""
        return self._path(stored_name).read_bytes()

    def exists(self, stored_name: str) -> bool:
        """True when the stored file is present."""
        try:
            return self._path(stored_name).is_file()
        except ValueError:
            return False

    def delete(self, stored_name: str) -> None:
        """Remove a stored file; a missing file is not an error."""
        try:
            self._path(stored_name).unlink(missing_ok=True)
        except (OSError, ValueError) as exc:
            log.warning("Could not delete stored file %s: %s", stored_name, exc)

    def list_names(self) -> set[str]:
        """Names of all stored files (used by reconciliation and backups)."""
        if not self.upload_dir.exists():
            return set()
        return {p.name for p in self.upload_dir.iterdir() if STORED_NAME_RE.match(p.name)}
