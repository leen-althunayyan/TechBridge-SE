"""Unit tests for core/: security, validators, time, session and the access guard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import config
from core import guards, timeutil
from core import validators as v
from core.errors import AccessDenied, ValidationError
from core.security import SecurityUtils
from core.session import AUTH_KEY, FLASH_KEY, SessionManager, UserContext
from tests.helpers import T0

PRODUCER = UserContext(1, "tb_prod01", "Huda", "producer", "2026-11-24 10:00:00")
CONSUMER = UserContext(2, "tb_cons01", "Sara", "consumer", "2026-11-24 10:00:00")


# ------------------------------------------------------------------ SecurityUtils (TC-M1-12, NFR-SEC-01..03)
def test_hash_is_salted_pbkdf2_with_enough_iterations():  # FR-M1-07, NFR-SEC-01, NFR-SEC-02
    a = SecurityUtils.hash_password("Same1234", pepper="p")
    b = SecurityUtils.hash_password("Same1234", pepper="p")
    assert len(a.hash_hex) == 64 and len(a.salt_hex) == 32
    assert a.hash_hex != b.hash_hex and a.salt_hex != b.salt_hex
    assert a.iterations >= 100_000 and config.PBKDF2_ITERATIONS >= 210_000
    assert "Same1234" not in repr(a)


def test_verify_password_and_pepper():  # FR-M1-10, NFR-SEC-03
    stored = SecurityUtils.hash_password("Cons1234", pepper="pepper-1")
    assert SecurityUtils.verify_password("Cons1234", stored, pepper="pepper-1")
    assert not SecurityUtils.verify_password("Cons1235", stored, pepper="pepper-1")
    assert not SecurityUtils.verify_password("Cons1234", stored, pepper="other")


# ------------------------------------------------------------------ validators
@pytest.mark.parametrize("name,ok", [("ab", False), ("abc", True), ("u_" + "a" * 28, True),
                                     ("u_" + "a" * 29, False), ("sara-01", False), ("sara 01", False),
                                     ("سارة01", False), ("sara.01", False), ("Sara_01", True)])
def test_username_rules(name, ok):  # TC-M1-05, TC-M1-06, FR-M1-04
    errors = v.FieldErrors()
    v.username(errors, name)
    assert (not errors.errors) is ok


@pytest.mark.parametrize("password,confirm,ok", [("Pass12a", "Pass12a", False), ("Pass123a", "Pass123a", True),
                                                 ("Password", "Password", False), ("12345678", "12345678", False),
                                                 ("Cons1234", "Cons1235", False)])
def test_password_policy(password, confirm, ok):  # TC-M1-07, TC-M1-08, FR-M1-05
    errors = v.FieldErrors()
    v.password(errors, password, confirm)
    assert (not errors.errors) is ok


@pytest.mark.parametrize("email,ok", [("sara.iau.edu.sa", False), ("sara@", False), ("dual01@iau.edu.sa", True)])
def test_email_format(email, ok):  # TC-M1-04, FR-M1-03
    errors = v.FieldErrors()
    v.email(errors, email)
    assert (not errors.errors) is ok


@pytest.mark.parametrize("code,expected", [("csc305", "CSC 305"), ("CS 101", "CS 101"), ("CSC 305", "CSC 305"),
                                           ("COMPS 305", None), ("C 305", None), ("CSC 30", None),
                                           ("CSC 3055", None)])
def test_course_code(code, expected):  # TC-M2-06, FR-M2-04
    errors = v.FieldErrors()
    result = v.course_code(errors, code)
    assert (result if not errors.errors else None) == expected


@pytest.mark.parametrize("url,ok", [("www.iau.edu.sa", False), ("ftp://files.example.org", False),
                                    ("mailto:hr@example.com", False), ("https://meet.example.org/ai", True),
                                    ("http://example.com", True), ("javascript:alert(1)", False)])
def test_http_url(url, ok):  # TC-M4-06, TC-M5-05, CI-04
    assert v.is_http_url(url) is ok


def test_field_errors_raise():
    errors = v.FieldErrors()
    v.text(errors, "title", "Title", "", max_len=10)
    with pytest.raises(ValidationError) as info:
        errors.raise_if_any()
    assert "title" in info.value.field_errors


def test_escape_like_treats_wildcards_literally():  # TC-M2-15
    assert v.escape_like("%' OR 1=1 --") == "\\%' OR 1=1 --"
    assert v.escape_like("_") == "\\_"


# ------------------------------------------------------------------ time (Asia/Riyadh)
def test_riyadh_is_utc_plus_three():
    utc = datetime(2026, 11, 24, 20, 31, tzinfo=timezone.utc)
    assert utc.astimezone(timeutil.RIYADH).strftime("%Y-%m-%d %H:%M") == "2026-11-24 23:31"


def test_time_formatting():  # UI-15, CI-06
    assert timeutil.to_db(T0) == "2026-11-24 10:00:00"
    assert timeutil.display("2026-11-12 14:30:00") == "12 Nov 2026 14:30"
    assert timeutil.display_date("2026-11-12") == "12 Nov 2026"
    assert timeutil.from_db("2026-11-24 10:00:00") == T0


# ------------------------------------------------------------------ session (TC-M1-27, TC-M1-30)
def _session(clock):
    session = SessionManager({})
    session.start({"user_id": 1, "username": "tb_prod01", "full_name": "Huda", "role": "producer"})
    return session


def test_session_start_and_destroy(clock):  # FR-M1-13, FR-M1-26, NFR-SEC-09
    session = _session(clock)
    session.state["selected_resource_id"] = 5
    session.state["filters_resources"] = {"keyword": "db"}
    assert session.current_user().username == "tb_prod01"
    session.destroy()
    assert session.current_user() is None and set(session.state) <= {FLASH_KEY}


def test_idle_timeout(clock):  # TC-M1-30, NFR-SEC-08
    session = _session(clock)
    clock.advance(minutes=29)
    assert session.touch() and session.current_user() is not None
    clock.advance(minutes=31)
    assert not session.touch()
    assert session.current_user() is None
    assert ("warning", "Session expired. Please log in again.") in session.pop_flashes()


def test_view_token_counts_once_per_opening(clock):  # TC-M2-16, FR-M2-15
    session = _session(clock)
    token = session.enter_view("resource", 7)
    assert session.should_count_view(token)
    assert not session.should_count_view(session.view_token("resource", 7))   # rerun
    assert session.should_count_view(session.enter_view("resource", 7))       # reopened


def test_new_login_replaces_previous_session(clock):  # UC-24, NFR-SEC-08
    session = _session(clock)
    session.state["edit_resource_id"] = 3
    session.start({"user_id": 2, "username": "tb_cons01", "full_name": "Sara", "role": "consumer"})
    assert session.current_user().role == "consumer" and "edit_resource_id" not in session.state
    assert session.state[AUTH_KEY]["user_id"] == 2


# ------------------------------------------------------------------ access guard (TC-M1-22..26)
@pytest.mark.parametrize("page", ["SCR-05", "SCR-09", "SCR-18"])
def test_guest_redirected_to_login(page):  # TC-M1-23, BR-02
    decision = guards.decide(page, None)
    assert not decision.allowed and decision.redirect == "SCR-03"


def test_consumer_blocked_from_producer_pages():  # TC-M1-24
    for page in ("SCR-07", "SCR-11", "SCR-14", "SCR-17", "SCR-18"):
        decision = guards.decide(page, CONSUMER)
        assert not decision.allowed and decision.redirect == "SCR-20"


def test_producer_blocked_from_consumer_dashboard():  # TC-M1-25, FR-M6-12
    decision = guards.decide("SCR-19", PRODUCER)
    assert not decision.allowed and decision.redirect == "SCR-20"


def test_guest_only_pages_redirect_logged_in_users():  # TC-M1-26
    assert guards.decide("SCR-02", PRODUCER).redirect == "SCR-18"
    assert guards.decide("SCR-03", CONSUMER).redirect == "SCR-19"


def test_shared_pages_open_to_both_roles():
    for page in ("SCR-04", "SCR-05", "SCR-06", "SCR-08", "SCR-09", "SCR-10", "SCR-12", "SCR-13", "SCR-15", "SCR-16"):
        assert guards.decide(page, PRODUCER).allowed and guards.decide(page, CONSUMER).allowed


def test_logged_out_page_only_right_after_logout():
    assert guards.decide("SCR-21", None, just_logged_out=True).allowed
    assert not guards.decide("SCR-21", None).allowed


def test_require_role_and_owner():  # BR-03, BR-08, NFR-SEC-06, NFR-SEC-07
    guards.require_role(PRODUCER, "producer")
    with pytest.raises(AccessDenied):
        guards.require_role(CONSUMER, "producer")
    with pytest.raises(AccessDenied):
        guards.require_role(None, "consumer")
    guards.require_owner(PRODUCER, 1)
    with pytest.raises(AccessDenied, match="only change content you created"):
        guards.require_owner(PRODUCER, 99)


def test_page_access_matrix_covers_every_screen():
    from ui.navigation import SCREENS  # noqa: PLC0415 - pure data module

    assert set(SCREENS) == set(guards.PAGE_ACCESS)
    assert sum(1 for s in SCREENS if s.startswith("SCR-")) == 21


def test_home_pages():
    assert guards.home_page(PRODUCER) == "SCR-18" and guards.home_page(CONSUMER) == "SCR-19"
    assert guards.home_page(None) == "SCR-01"
    assert timedelta(minutes=config.SESSION_IDLE_TIMEOUT_MIN) == timedelta(minutes=30)


# ------------------------------------------------------------------ IAU email rule (registration)
@pytest.mark.parametrize("email,ok", [
    ("2220001234@iau.edu.sa", True), ("Sara.Ali@IAU.EDU.SA", True), ("staff@ccsit.iau.edu.sa", True),
    ("sara@gmail.com", False), ("sara@iau.edu.sa.evil.com", False), ("sara@notiau.edu.sa", False),
    ("sara@iau.edu", False), ("sara@ksu.edu.sa", False),
])
def test_only_iau_emails_accepted(email, ok):  # registration: official IAU addresses only
    errors = v.FieldErrors()
    v.email(errors, email)
    assert (not errors.errors) is ok
    if not ok and "@" in email and "." in email.split("@")[1]:
        assert errors.errors["email"] == config.UNIVERSITY_EMAIL_MESSAGE
