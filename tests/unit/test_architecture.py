"""Maintainability and security checks on the code itself (TC-NFR-09, TC-NFR-17, NFR-MAIN-01 to 06)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SQL_RE = re.compile(r"\b(SELECT\s+.+\s+FROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|CREATE\s+TABLE)\b",
                    re.IGNORECASE)


def _py_files(folder: str) -> list[Path]:
    return sorted((ROOT / folder).rglob("*.py"))


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("path", _py_files("pages") + _py_files("ui") + [ROOT / "app.py"], ids=lambda p: p.name)
def test_presentation_has_no_sql_or_data_imports(path):  # NFR-MAIN-01, C-10
    imports = _imports(path)
    assert "sqlite3" not in imports
    assert not any(name == "data" or name.startswith("data.") for name in imports)
    assert not SQL_RE.search(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", _py_files("services"), ids=lambda p: p.name)
def test_services_build_no_sql(path):  # SDD 4.3 import rules
    assert not SQL_RE.search(path.read_text(encoding="utf-8"))
    assert not any(name.startswith(("pages", "ui", "streamlit")) for name in _imports(path))


@pytest.mark.parametrize("path", _py_files("data"), ids=lambda p: p.name)
def test_data_layer_does_not_import_upper_layers(path):  # SDD 4.3
    assert not any(name.startswith(("services", "pages", "ui", "streamlit")) for name in _imports(path))


def test_sql_uses_placeholders_not_user_strings():  # NFR-SEC-12
    """f-strings in SQL may only insert fixed identifiers (table/column names, '?' lists), never values."""
    allowed = {"table", "column", "', '.join('?' for _ in _COLUMNS)", "', '.join(_COLUMNS)",
               "', '.join(c + ' = ?' for c in _COLUMNS)", "', '.join('?' for _ in types)", "t"}
    for path in _py_files("data/repositories"):
        source = path.read_text(encoding="utf-8")
        assert ".format(" not in source and "%s" not in source
        for match in re.finditer(r'f"([^"]*)"', source):
            if SQL_RE.search(match.group(1)) or re.search(r"\b(WHERE|VALUES|SET)\b", match.group(1)):
                tokens = set(re.findall(r"\{([^}]*)\}", match.group(1)))
                assert tokens <= allowed, match.group(0)


@pytest.mark.parametrize("path", sorted((ROOT / "pages").glob("*.py")), ids=lambda p: p.name)
def test_every_page_starts_with_the_guard(path):  # FR-M1-16, C-08: guard before anything is rendered
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)) or (
                isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
            continue
        call = node.value if isinstance(node, (ast.Expr, ast.Assign)) else None
        assert isinstance(call, ast.Call) and getattr(call.func, "id", "") == "guard_page", (
            f"{path.name}: the first statement after the imports must call guard_page()")
        break


def test_every_screen_has_a_page_file():
    from ui.navigation import SCREENS

    for screen in SCREENS.values():
        assert (ROOT / screen.file).is_file(), screen.file


def test_no_ai_or_external_database_dependencies():  # project scope: no ML, no cloud DB
    banned = ("sklearn", "scikit", "tfidf", "cosine_similarity", "psycopg", "sqlalchemy", "DATABASE_URL")
    for path in ROOT.rglob("*.py"):
        if "tests" in path.parts or ".venv" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        assert not any(word in text for word in banned), path
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert not any(word in requirements for word in ("scikit", "psycopg", "plotly", "sqlalchemy"))


def test_requirements_are_pinned():  # NFR-SEC-23, D-04
    lines = [line.split("#")[0].strip() for line in (ROOT / "requirements.txt").read_text().splitlines()]
    assert all("==" in line for line in lines if line)


def test_secrets_and_storage_ignored():  # TC-NFR-09, C-07
    ignored = (ROOT / ".gitignore").read_text()
    for entry in (".streamlit/secrets.toml", "storage/", "*.db"):
        assert entry in ignored
    assert not (ROOT / ".streamlit" / "secrets.toml").exists()


def test_streamlit_upload_limit():  # FR-M2-03, SDD 4.2
    assert "maxUploadSize = 10" in (ROOT / ".streamlit" / "config.toml").read_text()


def test_no_unsafe_html_for_user_content():  # NFR-SEC-14, C-02
    for path in _py_files("pages") + _py_files("ui"):
        assert "unsafe_allow_html" not in path.read_text(encoding="utf-8"), path


def test_all_sources_compile():
    for path in ROOT.rglob("*.py"):
        if ".venv" not in path.parts:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
