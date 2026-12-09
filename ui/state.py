"""Access to the shared services and the session from the presentation layer."""

from __future__ import annotations

import logging

import streamlit as st

from core.session import SessionManager
from services.registry import Services, build_services


@st.cache_resource(show_spinner=False)
def _services() -> Services:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return build_services()


def services() -> Services:
    """The application's services (built once per server process; no user data is cached)."""
    return _services()


def session() -> SessionManager:
    """The SessionManager of the current browser tab."""
    return SessionManager()
