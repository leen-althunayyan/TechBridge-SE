"""Test helpers: fixed clock, account helpers and valid form data (STS Section 7)."""

from __future__ import annotations

import io
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import timeutil  # noqa: E402
from core.session import SessionManager  # noqa: E402
from services.resource_service import UploadedFile  # noqa: E402

T0 = datetime(2026, 11, 24, 10, 0, 0, tzinfo=timeutil.RIYADH)


class Clock:
    """A controllable Asia/Riyadh clock patched into ``core.timeutil.now_riyadh``."""

    def __init__(self, start: datetime = T0):
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now = self.now + timedelta(**kwargs)

    def set(self, value: datetime) -> None:
        self.now = value


def register(svc, username, email, role, password, full_name="Test User", major="Computer Science"):
    return svc.auth.register({"full_name": full_name, "email": email, "username": username,
                              "password": password, "password_confirm": password, "major": major,
                              "role": role})


def login(svc, role, identifier, password):
    return SessionManager({}).start(svc.auth.login(role, identifier, password))


RESOURCE_FORM = {"title": "Database Systems – Chapter 5 Summary", "course_code": "CSC 305",
                 "course_name": "Software Engineering", "instructor_name": "Dr. Ahmed",
                 "category": "Summary", "description": "Normalisation and keys."}


def upload(svc, ctx, data: bytes, name: str = "summary.pdf", **overrides) -> int:
    return svc.resources.upload(ctx, {**RESOURCE_FORM, **overrides}, UploadedFile(name, data))


def video_form(url="https://www.youtube.com/watch?v=Xq3Lm9TzP0a", **overrides):
    return {"url": url, "title": "UML in 15 minutes", "course_code": "CSC 305", "topic": "UML",
            "description": "Class diagrams", **overrides}


def event_form(start: datetime, hours: float = 2, **overrides):
    return {"title": "Workshop: Git Basics", "event_type": "Workshop", "start_at": start,
            "expires_at": start + timedelta(hours=hours), "venue": "CCSIT Hall A",
            "online_url": "", "organiser": "ACM Club", "description": "Hands-on Git",
            "registration_url": "", **overrides}


def training_form(deadline, **overrides):
    return {"company_name": "Gulf Data Co.", "title": "Summer Co-op – Data Analyst",
            "specialisation": "Artificial Intelligence & Data Science", "training_type": "In-person",
            "city": "Dammam", "duration": "8 weeks", "application_deadline": deadline,
            "application_url": "https://careers.example.com/coop", "eligibility": "",
            "description": "Python data pipelines and dashboards.", **overrides}


# ------------------------------------------------------------------ test files (built in memory)
def make_pdf(title: str, lines: list[str] | None = None, pages: int = 1) -> bytes:
    """Build a small, valid PDF with visible text (used for demo data and tests)."""
    lines = lines or []
    objects: list[bytes] = []
    page_ids = [3 + i * 2 for i in range(pages)]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    font_id = 3 + pages * 2
    for index in range(pages):
        text = [f"BT /F1 20 Tf 72 740 Td ({_pdf_escape(title)}) Tj ET"]
        text.append(f"BT /F1 11 Tf 72 712 Td (Page {index + 1} of {pages}) Tj ET")
        for n, line in enumerate(lines[:40]):
            text.append(f"BT /F1 12 Tf 72 {680 - 18 * n} Td ({_pdf_escape(line)}) Tj ET")
        stream = "\n".join(text).encode("latin-1", "replace")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {page_ids[index] + 1} 0 R"
                       f" /Resources << /Font << /F1 {font_id} 0 R >> >> >>".encode())
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_docx(title: str, paragraphs: list[str]) -> bytes:
    """Build a DOCX file with python-docx."""
    from docx import Document

    document = Document()
    document.add_heading(title, level=1)
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
