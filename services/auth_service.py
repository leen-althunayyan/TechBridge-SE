"""AuthService (M1): registration, role-scoped login with lockout, profile and password change.

FR-M1-01 to FR-M1-29, BR-01, BR-09, UC-01 to UC-04, UC-24. Passwords are never logged.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import config
from core import timeutil
from core import validators as v
from core.errors import AccountLocked, AuthError, Conflict, NotFound, ValidationError
from core.guards import require_login
from core.security import PasswordHash, SecurityUtils
from core.session import UserContext
from data.repositories.user_repo import UserRepository
from services.common import read, unit_of_work

log = logging.getLogger("techbridge.services.auth")

_PUBLIC_FIELDS = ("user_id", "full_name", "email", "username", "major", "role", "bio",
                  "created_at", "last_login_at")
# A fixed dummy hash keeps the response time similar for unknown accounts.
_DUMMY = PasswordHash("0" * 64, "0" * 32, config.PBKDF2_ITERATIONS)


class AuthService:
    """Account lifecycle and authentication."""

    def __init__(self, gateway):
        self.gateway = gateway

    # ------------------------------------------------------------------ registration (UC-01)
    def register(self, form: dict) -> int:
        """Validate the form, check uniqueness, hash the password and create the account."""
        errors = v.FieldErrors()
        full_name = v.text(errors, "full_name", "Full name", form.get("full_name"),
                           min_len=config.FULL_NAME_MIN, max_len=config.FULL_NAME_MAX)
        email = v.email(errors, form.get("email"))
        username = v.username(errors, form.get("username"))
        password = v.password(errors, form.get("password"), form.get("password_confirm"))
        major = v.choice(errors, "major", "Academic major", form.get("major"), config.MAJORS)
        role = v.choice(errors, "role", "Role", form.get("role"), config.ROLES)
        bio = v.text(errors, "bio", "Bio", form.get("bio"), required=False, max_len=config.BIO_MAX)
        errors.raise_if_any()

        stored = SecurityUtils.hash_password(password)
        with unit_of_work(self.gateway, "Registration could not be completed. Please try again.") as conn:
            if UserRepository.exists_username(conn, username):
                raise Conflict("This username is already taken", {"username": "This username is already taken"})
            if UserRepository.exists_email_role(conn, email, role):
                raise Conflict("This email is already registered for this role",
                               {"email": "This email is already registered for this role"})
            user_id = UserRepository.insert(conn, {
                "full_name": full_name, "email": email, "username": username,
                "password_hash": stored.hash_hex, "password_salt": stored.salt_hex,
                "password_iterations": stored.iterations, "major": major, "role": role,
                "bio": bio or None, "created_at": timeutil.now_db(),
            })
        log.info("Account %s registered with role %s", user_id, role)
        return user_id

    # ------------------------------------------------------------------ login (UC-02)
    def login(self, role: str, identifier: str, password: str) -> dict:
        """Authenticate against the account of the selected role; return the public account row."""
        identifier = v.clean(identifier)
        if not identifier or not password:
            raise ValidationError("Please enter your username or email and password.")
        if role not in config.ROLES:
            raise ValidationError("Please select a role.")

        now = timeutil.now_riyadh()
        with unit_of_work(self.gateway) as conn:
            user = UserRepository.find_for_login(conn, identifier, role)
            if user is None:
                SecurityUtils.verify_password(password, _DUMMY)
                raise AuthError()
            locked_until = timeutil.from_db(user["locked_until"])
            if locked_until and locked_until > now:
                raise AccountLocked()
            stored = PasswordHash(user["password_hash"], user["password_salt"], user["password_iterations"])
            if not SecurityUtils.verify_password(password, stored):
                failures = int(user["failed_login_count"]) + 1
                if failures >= config.MAX_FAILED_LOGINS:
                    lock_end = timeutil.to_db(now + timedelta(minutes=config.LOCKOUT_MINUTES))
                    UserRepository.register_failure(conn, user["user_id"], 0, lock_end)
                    locked = True
                else:
                    UserRepository.register_failure(conn, user["user_id"], failures, None)
                    locked = False
            else:
                UserRepository.register_success(conn, user["user_id"], timeutil.to_db(now))
                user["last_login_at"] = timeutil.to_db(now)
                log.info("Account %s logged in", user["user_id"])
                return {k: user[k] for k in _PUBLIC_FIELDS}
        # Outside the transaction so the failure counter is committed before raising.
        log.info("Failed login for account %s", user["user_id"])
        if locked:
            raise AccountLocked()
        raise AuthError()

    # ------------------------------------------------------------------ profile (UC-04)
    def get_profile(self, ctx: UserContext | None) -> dict:
        """The logged-in user's own profile, including email (FR-M1-20)."""
        ctx = require_login(ctx)
        user = read(self.gateway, UserRepository.get, ctx.user_id)
        if user is None:
            raise NotFound("Account not found.")
        return {k: user[k] for k in _PUBLIC_FIELDS}

    def public_profile(self, producer_id: int) -> dict:
        """Public Producer profile without email (SCR-10, NFR-SEC-20)."""
        profile = read(self.gateway, UserRepository.public_profile, int(producer_id))
        if profile is None or profile["role"] != config.ROLE_PRODUCER:
            raise NotFound("This Producer profile is not available.")
        return profile

    def update_profile(self, ctx: UserContext | None, full_name: str, major: str, bio: str | None) -> None:
        """Edit full name, major and bio; username and role are read-only (FR-M1-21)."""
        ctx = require_login(ctx)
        errors = v.FieldErrors()
        full_name = v.text(errors, "full_name", "Full name", full_name,
                           min_len=config.FULL_NAME_MIN, max_len=config.FULL_NAME_MAX)
        major = v.choice(errors, "major", "Academic major", major, config.MAJORS)
        bio = v.text(errors, "bio", "Bio", bio, required=False, max_len=config.BIO_MAX)
        errors.raise_if_any()
        with unit_of_work(self.gateway) as conn:
            UserRepository.update_profile(conn, ctx.user_id, full_name, major, bio or None)

    def change_password(self, ctx: UserContext | None, current: str, new: str, confirm: str) -> None:
        """Verify the current password, apply the policy and store a new salted hash (FR-M1-22)."""
        ctx = require_login(ctx)
        errors = v.FieldErrors()
        new = v.password(errors, new, confirm, field="new_password")
        errors.raise_if_any()
        with unit_of_work(self.gateway) as conn:
            user = UserRepository.get(conn, ctx.user_id)
            stored = PasswordHash(user["password_hash"], user["password_salt"], user["password_iterations"])
            if not SecurityUtils.verify_password(current or "", stored):
                raise ValidationError("Current password is incorrect",
                                      {"current_password": "Current password is incorrect"})
            fresh = SecurityUtils.hash_password(new)
            UserRepository.update_password(conn, ctx.user_id, fresh.hash_hex, fresh.salt_hex,
                                           fresh.iterations)
        log.info("Account %s changed its password", ctx.user_id)

    def producers(self) -> list[dict]:
        """All Producers, for the uploader filter."""
        return read(self.gateway, UserRepository.producers)
