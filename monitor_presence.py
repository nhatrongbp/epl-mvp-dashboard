"""Track which Streamlit sessions currently display the Vote Tool.

Event monitor WebSockets should only run while at least one Vote Tool page is
open.  Presence is tracked per Streamlit session:

* The multipage entrypoint (or the standalone vote app) activates the session
  when the Vote Tool page is rendered and deactivates it on any other page.
* A session-scoped ``st.cache_resource`` entry with ``on_release`` removes the
  session when the browser tab disconnects.

The monitor manager registers a stop callback so the last deactivation can
close all event monitors immediately.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable

import streamlit as st

_CLIENT_ID_KEY = "_monitor_client_id"

_active_clients: set[str] = set()
_lock = threading.Lock()
_stop_callback: Callable[[], None] | None = None


# ---------------------------------------------------------------------------
# Registry (also used directly by tests)
# ---------------------------------------------------------------------------


def set_stop_callback(callback: Callable[[], None] | None) -> None:
    global _stop_callback
    with _lock:
        _stop_callback = callback


def activate_client(client_id: str) -> None:
    with _lock:
        _active_clients.add(client_id)


def deactivate_client(client_id: str) -> None:
    with _lock:
        was_active = client_id in _active_clients
        _active_clients.discard(client_id)
        should_stop = was_active and not _active_clients
        callback = _stop_callback
    if should_stop and callback is not None:
        callback()


def has_active_pages() -> bool:
    with _lock:
        return bool(_active_clients)


# ---------------------------------------------------------------------------
# Streamlit session integration
# ---------------------------------------------------------------------------


def _ensure_client_id() -> str:
    client_id = st.session_state.get(_CLIENT_ID_KEY)
    if not client_id:
        client_id = uuid.uuid4().hex
        st.session_state[_CLIENT_ID_KEY] = client_id
    return client_id


def _release_session(client_id: str) -> None:
    try:
        deactivate_client(client_id)
    except Exception:  # noqa: BLE001 - release hook must never raise
        pass


@st.cache_resource(scope="session", on_release=_release_session)
def _register_session(_client_id: str) -> str:
    return _client_id


def activate_current_page() -> None:
    """Mark the current Streamlit session as viewing the Vote Tool."""
    client_id = _ensure_client_id()
    _register_session(client_id)
    activate_client(client_id)


def deactivate_current_page() -> None:
    """Mark the current Streamlit session as no longer viewing Vote Tool."""
    client_id = st.session_state.get(_CLIENT_ID_KEY)
    if client_id:
        deactivate_client(client_id)
