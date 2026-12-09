"""Set-up script: creates an empty database and invents no data."""

from __future__ import annotations

import importlib

import config


def test_setup_script_creates_empty_database(tmp_path, monkeypatch, capsys):
    storage = tmp_path / "storage"
    monkeypatch.setattr(config, "STORAGE_DIR", storage)
    monkeypatch.setattr(config, "DB_PATH", storage / "techbridge.db")
    monkeypatch.setattr(config, "UPLOAD_DIR", storage / "uploads")
    seed = importlib.import_module("data.seed")
    seed.main([])
    gateway = seed.initialise()
    tables = [r["name"] for r in gateway.query_all(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    assert len(tables) == 16
    assert all(gateway.scalar(f'SELECT COUNT(*) FROM "{t}"') == 0 for t in tables)   # no invented data
    assert (storage / "uploads").is_dir() and not any((storage / "uploads").iterdir())
    assert "0 accounts" in capsys.readouterr().out
    seed.main(["--reset"])
    assert gateway.scalar("SELECT COUNT(*) FROM users") == 0
