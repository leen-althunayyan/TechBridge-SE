"""M1 – Authentication & Role Management (STS 6.1)."""

from __future__ import annotations

import sqlite3

import pytest

from core import timeutil
from core.errors import AccountLocked, AuthError, Conflict, ValidationError
from tests.helpers import login, register


def test_register_consumer_and_producer(svc, gateway):  # TC-M1-01, TC-M1-02, FR-M1-08
    cid = register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    pid = register(svc, "tb_prod02", "prod02@iau.edu.sa", "producer", "Prod5678")
    rows = {r["user_id"]: r for r in gateway.query_all("SELECT user_id, role, created_at FROM users")}
    assert rows[cid]["role"] == "consumer" and rows[pid]["role"] == "producer"
    assert rows[cid]["created_at"] == "2026-11-24 10:00:00"


def test_mandatory_fields_refused(svc, gateway):  # TC-M1-03, FR-M1-03
    with pytest.raises(ValidationError) as info:
        svc.auth.register({"full_name": "", "email": "a@b.co", "username": "abc", "password": "Pass1234",
                           "password_confirm": "Pass1234", "major": "Computer Science", "role": "consumer"})
    assert "full_name" in info.value.field_errors
    assert gateway.scalar("SELECT COUNT(*) FROM users") == 0


def test_duplicate_username_case_insensitive(svc):  # TC-M1-09, BR-09
    register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    with pytest.raises(Conflict, match="username is already taken"):
        register(svc, "TB_CONS01", "other@iau.edu.sa", "consumer", "Cons1234")


def test_duplicate_email_same_role(svc):  # TC-M1-10, BR-09
    register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    with pytest.raises(Conflict, match="already registered for this role"):
        register(svc, "tb_cons09", "DUAL01@IAU.EDU.SA", "consumer", "Cons1234")


def test_same_email_other_role_is_separate_account(svc, gateway):  # TC-M1-11, FR-M1-24, BR-01
    register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    register(svc, "tb_prod01", "dual01@iau.edu.sa", "producer", "Prod1234")
    rows = gateway.query_all("SELECT role, password_hash, password_salt FROM users WHERE email = ?",
                             ("dual01@iau.edu.sa",))
    assert {r["role"] for r in rows} == {"producer", "consumer"}
    assert rows[0]["password_hash"] != rows[1]["password_hash"]


def test_no_plain_text_password_stored(svc, gateway):  # TC-M1-12, NFR-SEC-01, NFR-SEC-05
    register(svc, "user_a", "a@iau.edu.sa", "consumer", "Same1234")
    register(svc, "user_b", "b@iau.edu.sa", "consumer", "Same1234")
    rows = gateway.query_all("SELECT * FROM users")
    assert all("Same1234" not in str(r) for r in rows)
    assert rows[0]["password_hash"] != rows[1]["password_hash"]
    assert all(len(r["password_hash"]) == 64 and len(r["password_salt"]) == 32 for r in rows)
    assert all(r["password_iterations"] >= 210_000 for r in rows)


def test_login_with_username_and_email(svc):  # TC-M1-13, TC-M1-14, FR-M1-09
    register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    register(svc, "tb_prod02", "prod02@iau.edu.sa", "producer", "Prod5678")
    assert login(svc, "consumer", "tb_cons01", "Cons1234").role == "consumer"
    user = svc.auth.login("producer", "PROD02@iau.edu.sa", "Prod5678")
    assert user["username"] == "tb_prod02" and "password_hash" not in user


def test_generic_error_for_wrong_password_and_unknown_account(svc, gateway):  # TC-M1-15, TC-M1-16
    register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    with pytest.raises(AuthError) as wrong:
        svc.auth.login("consumer", "tb_cons01", "Wrong999")
    with pytest.raises(AuthError) as unknown:
        svc.auth.login("consumer", "ghost_user", "whatever1")
    assert wrong.value.message == unknown.value.message == "Invalid username or password"
    assert gateway.scalar("SELECT failed_login_count FROM users") == 1


def test_role_scoped_authentication(svc):  # TC-M1-17, FR-M1-25, NFR-SEC-11
    register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    register(svc, "tb_prod01", "dual01@iau.edu.sa", "producer", "Prod1234")
    with pytest.raises(AuthError):
        svc.auth.login("consumer", "dual01@iau.edu.sa", "Prod1234")
    assert svc.auth.login("consumer", "dual01@iau.edu.sa", "Cons1234")["role"] == "consumer"


def test_lockout_after_five_failures_and_expiry(svc, clock, gateway):  # TC-M1-18, TC-M1-19, FR-M1-12
    register(svc, "tb_lock01", "lock01@iau.edu.sa", "consumer", "Lock1234")
    for _ in range(4):
        with pytest.raises(AuthError) as info:
            svc.auth.login("consumer", "tb_lock01", "Wrong999")
        assert not isinstance(info.value, AccountLocked)
    with pytest.raises(AccountLocked, match="Try again in 5 minutes"):
        svc.auth.login("consumer", "tb_lock01", "Wrong999")
    assert gateway.scalar("SELECT locked_until FROM users") == "2026-11-24 10:05:00"
    with pytest.raises(AccountLocked):
        svc.auth.login("consumer", "tb_lock01", "Lock1234")
    clock.advance(minutes=4, seconds=59)
    with pytest.raises(AccountLocked):
        svc.auth.login("consumer", "tb_lock01", "Lock1234")
    clock.advance(seconds=2)
    assert svc.auth.login("consumer", "tb_lock01", "Lock1234")["username"] == "tb_lock01"
    assert gateway.scalar("SELECT failed_login_count FROM users") == 0


def test_failures_must_be_consecutive(svc, gateway):  # TC-M1-20
    register(svc, "tb_lock01", "lock01@iau.edu.sa", "consumer", "Lock1234")
    for _ in range(4):
        with pytest.raises(AuthError):
            svc.auth.login("consumer", "tb_lock01", "Wrong999")
    svc.auth.login("consumer", "tb_lock01", "Lock1234")
    with pytest.raises(AuthError):
        svc.auth.login("consumer", "tb_lock01", "Wrong999")
    assert gateway.scalar("SELECT failed_login_count FROM users") == 1


def test_creation_and_last_login_timestamps(svc, clock, gateway):  # TC-M1-21, FR-M1-23
    register(svc, "tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234")
    clock.advance(minutes=5)
    svc.auth.login("consumer", "tb_cons01", "Cons1234")
    row = gateway.query_one("SELECT created_at, last_login_at FROM users")
    assert row == {"created_at": "2026-11-24 10:00:00", "last_login_at": "2026-11-24 10:05:00"}


def test_profile_edit_and_bio_boundary(svc, accounts):  # TC-M1-31, TC-M1-32, FR-M1-20, FR-M1-21
    ctx = accounts["tb_cons01"]
    svc.auth.update_profile(ctx, "Sara Al-Qahtani", "Cybersecurity", "b" * 300)
    profile = svc.auth.get_profile(ctx)
    assert profile["bio"] == "b" * 300 and profile["major"] == "Cybersecurity"
    with pytest.raises(ValidationError):
        svc.auth.update_profile(ctx, "Sara", "Cybersecurity", "b" * 301)


def test_public_profile_hides_email(svc, accounts):  # TC-M1-31, NFR-SEC-20
    profile = svc.auth.public_profile(accounts["tb_prod01"].user_id)
    assert "email" not in profile and profile["username"] == "tb_prod01"


def test_change_password(svc, accounts):  # TC-M1-33, FR-M1-22
    ctx = accounts["tb_cons01"]
    with pytest.raises(ValidationError, match="Current password is incorrect"):
        svc.auth.change_password(ctx, "Bad00000", "Cons9876", "Cons9876")
    svc.auth.change_password(ctx, "Cons1234", "Cons9876", "Cons9876")
    with pytest.raises(AuthError):
        svc.auth.login("consumer", "tb_cons01", "Cons1234")
    assert svc.auth.login("consumer", "tb_cons01", "Cons9876")


def test_role_username_email_immutable_trigger(svc, accounts, gateway):  # TC-M1-34, BR-01
    with gateway.connection() as conn, pytest.raises(sqlite3.IntegrityError, match="cannot be changed"):
        conn.execute("UPDATE users SET role = 'producer' WHERE username = 'tb_cons01'")
    assert gateway.scalar("SELECT role FROM users WHERE username = 'tb_cons01'") == "consumer"


def test_sql_injection_at_login(svc, accounts):  # TC-M1-35, NFR-SEC-12
    with pytest.raises(AuthError):
        svc.auth.login("consumer", "' OR '1'='1' --", "x")


def test_empty_login_fields(svc):  # UC-02 E4
    with pytest.raises(ValidationError, match="Please enter your username or email and password"):
        svc.auth.login("consumer", "", "")


def test_session_isolated_after_role_switch(svc, accounts):  # TC-M1-29, UC-24
    from core.session import SessionManager

    session = SessionManager({})
    session.start(svc.auth.login("producer", "tb_prod01", "Prod1234"))
    session.state["edit_resource_id"] = 1
    session.destroy()
    ctx = session.start(svc.auth.login("consumer", "dual01@iau.edu.sa", "Cons1234"))
    assert ctx.role == "consumer" and "edit_resource_id" not in session.state
    assert timeutil.now_db() == "2026-11-24 10:00:00"


def test_registration_rejects_non_university_email(svc, gateway):  # IAU email rule
    with pytest.raises(ValidationError) as info:
        register(svc, "outsider", "outsider@gmail.com", "consumer", "Pass1234")
    assert "Imam Abdulrahman Bin Faisal University" in info.value.field_errors["email"]
    assert gateway.scalar("SELECT COUNT(*) FROM users") == 0
