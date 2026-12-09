"""Field validators shared by all services (NFR-SEC-13).

Each check adds a message to a :class:`FieldErrors` collector, so a form can show every
problem at once; :meth:`FieldErrors.raise_if_any` then raises :class:`ValidationError`.
"""

from __future__ import annotations

import re
from typing import Iterable
from urllib.parse import urlparse

import config
from core.errors import ValidationError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(rf"^[A-Za-z0-9_]{{{config.USERNAME_MIN},{config.USERNAME_MAX}}}$")
COURSE_CODE_RE = re.compile(config.COURSE_CODE_PATTERN)


class FieldErrors:
    """Collects field-level validation messages."""

    def __init__(self) -> None:
        self.errors: dict[str, str] = {}

    def add(self, field: str, message: str) -> None:
        """Record the first error of ``field``."""
        self.errors.setdefault(field, message)

    def raise_if_any(self, message: str | None = None) -> None:
        """Raise :class:`ValidationError` when at least one field failed."""
        if self.errors:
            raise ValidationError(message or next(iter(self.errors.values())), dict(self.errors))


def clean(value) -> str:
    """Strip a text value; ``None`` becomes an empty string."""
    return "" if value is None else str(value).strip()


def collapse_spaces(value) -> str:
    """Strip and collapse runs of whitespace into one space."""
    return re.sub(r"\s+", " ", clean(value))


def text(errors: FieldErrors, field: str, label: str, value, *, required: bool = True,
         min_len: int = 1, max_len: int | None = None) -> str:
    """Validate a free-text field and return its cleaned value."""
    cleaned = clean(value)
    if not cleaned:
        if required:
            errors.add(field, f"{label} is required.")
        return ""
    if len(cleaned) < min_len:
        errors.add(field, f"{label} must be at least {min_len} characters.")
    if max_len is not None and len(cleaned) > max_len:
        errors.add(field, f"{label} must be at most {max_len:,} characters.")
    return cleaned


def choice(errors: FieldErrors, field: str, label: str, value, options: Iterable[str]) -> str:
    """Validate that ``value`` is one of ``options``."""
    cleaned = clean(value)
    if cleaned not in tuple(options):
        errors.add(field, f"Please select a valid {label.lower()}.")
    return cleaned


def is_university_email(address: str) -> bool:
    """True for an address at the IAU domain (``@iau.edu.sa``) or one of its sub-domains."""
    domain = address.rsplit("@", 1)[-1].lower() if "@" in address else ""
    root = config.UNIVERSITY_EMAIL_DOMAIN
    return domain == root or domain.endswith("." + root)


def email(errors: FieldErrors, value, *, university_only: bool = True) -> str:
    """Validate an email address and return it lower-cased (BR-09).

    Registration accepts only official Imam Abdulrahman Bin Faisal University addresses.
    """
    cleaned = clean(value).lower()
    if not cleaned:
        errors.add("email", "University email is required.")
    elif not EMAIL_RE.match(cleaned) or len(cleaned) > 254:
        errors.add("email", "Please enter a valid email address (for example name@iau.edu.sa).")
    elif university_only and not is_university_email(cleaned):
        errors.add("email", config.UNIVERSITY_EMAIL_MESSAGE)
    return cleaned


def username(errors: FieldErrors, value) -> str:
    """Validate a username: 3–30 letters, digits or underscores (FR-M1-04)."""
    cleaned = clean(value)
    if not cleaned:
        errors.add("username", "Username is required.")
    elif not USERNAME_RE.match(cleaned):
        errors.add("username", "Username must be 3–30 characters: letters, digits and underscores only.")
    return cleaned


def password(errors: FieldErrors, value, confirmation, field: str = "password") -> str:
    """Validate the password policy and confirmation (FR-M1-05)."""
    raw = "" if value is None else str(value)
    if len(raw) < config.PASSWORD_MIN:
        errors.add(field, f"Password must be at least {config.PASSWORD_MIN} characters.")
    elif not any(ch.isalpha() for ch in raw) or not any(ch.isdigit() for ch in raw):
        errors.add(field, "Password must contain at least one letter and one digit.")
    elif raw != ("" if confirmation is None else str(confirmation)):
        errors.add(f"{field}_confirm", "Password confirmation does not match.")
    return raw


def course_code(errors: FieldErrors, value) -> str:
    """Validate 2–4 letters + 3 digits with an optional space; return it as ``CSC 305`` (FR-M2-04)."""
    match = COURSE_CODE_RE.match(clean(value))
    if not match:
        errors.add("course_code", "Course code must be 2–4 letters and 3 digits, for example CSC 305.")
        return clean(value).upper()
    return f"{match.group(1).upper()} {match.group(2)}"


def http_url(errors: FieldErrors, field: str, label: str, value, *, required: bool = True) -> str:
    """Validate a link that must begin with http:// or https:// (FR-M4-04, FR-M5-04, CI-04)."""
    cleaned = clean(value)
    if not cleaned:
        if required:
            errors.add(field, f"{label} is required.")
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc or " " in cleaned:
        errors.add(field, "Links must start with http:// or https://")
    elif len(cleaned) > config.URL_MAX:
        errors.add(field, f"{label} must be at most {config.URL_MAX} characters.")
    return cleaned


def is_http_url(value) -> bool:
    """True when ``value`` is a valid http(s) link."""
    probe = FieldErrors()
    http_url(probe, "url", "Link", value)
    return not probe.errors


def escape_like(value: str) -> str:
    """Escape ``%``, ``_`` and ``\\`` so a keyword is matched literally in ``LIKE ... ESCAPE '\\'``."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
