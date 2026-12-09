"""Shared pytest fixtures: a fresh database and upload folder per test, a fixed Riyadh clock
(T0 = 2026-11-24 10:00:00, STS 7.4) and the DS-ACC test accounts."""

from __future__ import annotations

import pytest

from core import timeutil
from services.registry import build_services
from tests.helpers import Clock, login, make_docx, make_pdf, register


@pytest.fixture
def clock(monkeypatch):
    fixed = Clock()
    monkeypatch.setattr(timeutil, "now_riyadh", fixed)
    return fixed


@pytest.fixture
def svc(tmp_path, clock, monkeypatch):
    monkeypatch.setenv("TECHBRIDGE_AUTH_PEPPER", "test-pepper")
    return build_services(tmp_path / "techbridge.db", tmp_path / "uploads")


@pytest.fixture
def gateway(svc):
    return svc.auth.gateway


@pytest.fixture
def accounts(svc):
    """DS-ACC: returns logged-in contexts keyed by username."""
    data = [("tb_prod01", "dual01@iau.edu.sa", "producer", "Prod1234"),
            ("tb_cons01", "dual01@iau.edu.sa", "consumer", "Cons1234"),
            ("tb_prod02", "prod02@iau.edu.sa", "producer", "Prod5678"),
            ("tb_cons02", "cons02@iau.edu.sa", "consumer", "Cons2345"),
            ("tb_cons03", "cons03@iau.edu.sa", "consumer", "Cons3456"),
            ("tb_cons04", "cons04@iau.edu.sa", "consumer", "Cons4567")]
    result = {}
    for username, email, role, password in data:
        register(svc, username, email, role, password, full_name=username.replace("_", " ").title())
        result[username] = login(svc, role, username, password)
    return result


@pytest.fixture
def pdf_bytes():
    return make_pdf("Chapter 5 Summary", ["Normalisation", "Keys"], pages=2)


@pytest.fixture
def docx_bytes():
    return make_docx("Lecture notes", ["First paragraph.", "ملخص قواعد البيانات"])
