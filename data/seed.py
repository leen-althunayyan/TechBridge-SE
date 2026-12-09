"""Database set-up script: creates an empty TechBridge database (no sample data).

Usage (from the project folder):
    python -m data.seed            # create storage/, the uploads folder and the empty schema
    python -m data.seed --reset    # delete storage/ (all accounts, content and files) first

The application also does this automatically on first start, so running the script is optional.
All real content is added by users through the application.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from data.db import DatabaseGateway  # noqa: E402
from data.file_store import FileStore  # noqa: E402

log = logging.getLogger("techbridge.seed")


def initialise(reset: bool = False) -> DatabaseGateway:
    """Create (or reset) the storage folder and apply the schema; insert no data."""
    if reset and config.STORAGE_DIR.exists():
        shutil.rmtree(config.STORAGE_DIR)
        log.info("Storage folder deleted: %s", config.STORAGE_DIR)
    gateway = DatabaseGateway()
    gateway.initialise()
    FileStore().ensure()
    return gateway


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Create an empty TechBridge database.")
    parser.add_argument("--reset", action="store_true",
                        help="delete the storage folder (all data and uploaded files) first")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    gateway = initialise(reset=args.reset)
    tables = gateway.query_all("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    users = gateway.scalar("SELECT COUNT(*) FROM users")
    print(f"Database ready at {gateway.db_path} ({len(tables)} tables, {users} accounts).")
    print("Start the app with:  streamlit run app.py   — then create accounts on the Register page.")


if __name__ == "__main__":
    main()
