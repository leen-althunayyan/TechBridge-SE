"""Domain exceptions. Pages turn them into friendly messages without stack traces (NFR-SEC-21)."""

from __future__ import annotations


class DomainError(Exception):
    """Base class for every expected, user-facing error."""

    default_message = "Something went wrong. Please try again."

    def __init__(self, message: str | None = None, field_errors: dict[str, str] | None = None):
        self.message = message or self.default_message
        self.field_errors = field_errors or {}
        super().__init__(self.message)


class ValidationError(DomainError):
    """One or more input fields broke a rule; ``field_errors`` maps field name to message."""

    default_message = "Please correct the highlighted fields."


class AccessDenied(DomainError):
    """The user's role or ownership does not permit the action (BR-03, BR-08)."""

    default_message = "Access denied"


class NotFound(DomainError):
    """The requested item does not exist (or no longer exists)."""

    default_message = "This item is no longer available."


class Conflict(DomainError):
    """A uniqueness rule was broken (duplicate username, email, video link, report...)."""

    default_message = "This item already exists."


class AuthError(DomainError):
    """Login failed; the message is always generic (FR-M1-11)."""

    default_message = "Invalid username or password"


class AccountLocked(AuthError):
    """Too many consecutive failures (FR-M1-12)."""

    default_message = "Too many failed attempts. Try again in 5 minutes."


class StorageError(DomainError):
    """The database or file store failed; the operation was rolled back (NFR-REL-06)."""

    default_message = "The operation could not be completed. Please try again."
