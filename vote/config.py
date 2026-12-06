"""Configuration for the MOTM Vote QA Lab.

Everything here is intentionally local/tool-scoped.  The endpoint values are
public values used by the Premier League Monterosa widget (they also appear in
the public iframe URL and in the public CDN payloads).
"""

from __future__ import annotations

import os
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


TOOL_DIR = Path(__file__).resolve().parent
LOG_DIR = TOOL_DIR / "logs"
EDGE_PROFILE_DIR = TOOL_DIR / ".edge-profile"
# Optional local overrides; both are gitignored and may be absent.
PROFILES_FILE = Path(
    os.getenv("MOTM_PROFILES_FILE", str(TOOL_DIR / "profiles.local.json"))
)
PROXIES_FILE = Path(
    os.getenv("MOTM_PROXIES_FILE", str(TOOL_DIR / "proxies.txt"))
)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Monterosa / Premier League public endpoints
# ---------------------------------------------------------------------------

PROJECT_ID = os.getenv(
    "MOTM_PROJECT_ID", "0ece2d8f-52d8-4b3d-a409-36bac21f2280"
)
LISTINGS_URL = os.getenv(
    "MOTM_LISTINGS_URL",
    f"https://cdn.monterosa.cloud/projects/0e/{PROJECT_ID}/listings.json",
)
HISTORY_URL = os.getenv(
    "MOTM_HISTORY_URL",
    "https://cdn.monterosa.cloud/events/{prefix}/{event_id}/history.json",
)
WS_URL = os.getenv(
    "MOTM_WS_URL",
    "wss://edgeservers-nlb-europe.monterosa.cloud:443/ws",
)
# The real widget connects from apps.monterosa.cloud.  Sending the same Origin
# makes the QA traffic closer to the browser path (and tests Origin-based
# mitigations).  Set MOTM_WS_ORIGIN="" to omit it.
WS_ORIGIN = os.getenv("MOTM_WS_ORIGIN", "https://apps.monterosa.cloud")

# Values observed in the real widget handshake.
ENMASSE_CLIENT = os.getenv("MOTM_ENMASSE_CLIENT", "enmassejs-23.2.1")
LVIS_CLIENT = os.getenv("MOTM_LVIS_CLIENT", "lvis-24.2.0")
DEFAULT_UA = os.getenv(
    "MOTM_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36 Edg/158.0.0.0",
)

# App version used only by the optional "open widget in Edge" convenience.
# The official PL page embeds this path; override with MOTM_WIDGET_BASE if it
# changes.
WIDGET_BASE = os.getenv(
    "MOTM_WIDGET_BASE",
    "https://apps.monterosa.cloud/premier-league-interactive-experiences/"
    "v24.42.0-pl-120.2/index.html",
)

# ---------------------------------------------------------------------------
# Timeouts / discovery
# ---------------------------------------------------------------------------

HTTP_TIMEOUT = float(os.getenv("MOTM_HTTP_TIMEOUT", "10"))
HTTP_RETRIES = int(os.getenv("MOTM_HTTP_RETRIES", "2"))
WS_OPEN_TIMEOUT = float(os.getenv("MOTM_WS_OPEN_TIMEOUT", "12"))
WS_AUTH_TIMEOUT = float(os.getenv("MOTM_WS_AUTH_TIMEOUT", "8"))
WS_SUBSCRIBE_TIMEOUT = float(os.getenv("MOTM_WS_SUBSCRIBE_TIMEOUT", "10"))
WS_RECV_TIMEOUT = float(os.getenv("MOTM_WS_RECV_TIMEOUT", "15"))
PROBE_TIMEOUT = float(os.getenv("MOTM_PROBE_TIMEOUT", "5"))
PROBE_IDLE_AFTER = float(os.getenv("MOTM_PROBE_IDLE_AFTER", "0.8"))

DISCOVERY_LOOKBACK_HOURS = float(os.getenv("MOTM_LOOKBACK_HOURS", "6"))
DISCOVERY_LOOKAHEAD_HOURS = float(os.getenv("MOTM_LOOKAHEAD_HOURS", "12"))
LIVE_PROBE_LOOKBACK_MINUTES = float(
    os.getenv("MOTM_LIVE_PROBE_LOOKBACK_MINUTES", "10")
)
MAX_HISTORY_CANDIDATES = int(os.getenv("MOTM_MAX_HISTORY_CANDIDATES", "20"))
MAX_PROBE_CANDIDATES = int(os.getenv("MOTM_MAX_PROBE_CANDIDATES", "12"))
PROBE_WORKERS = int(os.getenv("MOTM_PROBE_WORKERS", "4"))

# ---------------------------------------------------------------------------
# Live monitor / UI refresh
# ---------------------------------------------------------------------------

# One anonymous WebSocket subscription is kept per event.  The supervisor
# starts monitors for open/extra polls (and polls starting soon) and stops
# monitors for events that no longer have anything live to follow.
MAX_MONITORS = int(os.getenv("MOTM_MAX_MONITORS", "20"))
MONITOR_WARMUP_MINUTES = float(os.getenv("MOTM_MONITOR_WARMUP_MINUTES", "10"))
MONITOR_SYNC_SECONDS = float(os.getenv("MOTM_MONITOR_SYNC_SECONDS", "15"))
# Keep a just-closed event's socket briefly so the final aggregated /fb/
# (server pushes ~10-15s) is not missed before the monitor is stopped.
MONITOR_STOP_GRACE_SECONDS = float(
    os.getenv("MOTM_MONITOR_STOP_GRACE_SECONDS", "60")
)

# The Streamlit UI reads from in-memory state; these do not add HTTP/WS load.
LIVE_REFRESH_SECONDS = float(os.getenv("MOTM_LIVE_REFRESH_SECONDS", "2.0"))
JOB_REFRESH_SECONDS = float(os.getenv("MOTM_JOB_REFRESH_SECONDS", "1.0"))
STALE_AFTER_SECONDS = float(os.getenv("MOTM_STALE_AFTER_SECONDS", "45"))

# Known long-running test event / poll from the vulnerability report.  Used for
# labelling and friction, not as a hard allow-list.
KNOWN_TEST_EVENT_IDS = {
    "e10d4851-47e9-4ac3-bcb3-199b84cd28f2",
}
KNOWN_TEST_POLL_IDS = {485511}

# ---------------------------------------------------------------------------
# Attack / safety limits
# ---------------------------------------------------------------------------

DEFAULT_EXTRA_TIME = 120

MAX_VOTES_HARD = int(os.getenv("MOTM_MAX_VOTES_HARD", "500"))
MAX_VOTES_PER_JOB = min(
    int(os.getenv("MOTM_MAX_VOTES", "100")), MAX_VOTES_HARD
)
DEFAULT_REPRODUCE_VOTES = int(os.getenv("MOTM_DEFAULT_VOTES", "20"))
DEFAULT_VERIFY_BATCH = int(os.getenv("MOTM_VERIFY_BATCH", "10"))
# Compare campaign: votes sent per profile cell (control runs first and last).
DEFAULT_COMPARE_VOTES = max(
    1, min(int(os.getenv("MOTM_COMPARE_VOTES", "3")), MAX_VOTES_PER_JOB)
)

MAX_CONCURRENCY_HARD = int(os.getenv("MOTM_MAX_CONCURRENCY_HARD", "20"))
MAX_CONCURRENCY = min(
    int(os.getenv("MOTM_MAX_CONCURRENCY", "10")), MAX_CONCURRENCY_HARD
)
DEFAULT_CONCURRENCY = min(int(os.getenv("MOTM_CONCURRENCY", "5")), MAX_CONCURRENCY)
DEFAULT_DELAY_MS = int(os.getenv("MOTM_DELAY_MS", "200"))
MIN_DELAY_MS = int(os.getenv("MOTM_MIN_DELAY_MS", "50"))
DEFAULT_POST_VOTE_WAIT_MS = int(os.getenv("MOTM_POST_VOTE_WAIT_MS", "1500"))

# The server aggregates vote counts and pushes /fb/ roughly every 10-15s
# (observed ~13s on the test poll).  A job must wait at least this long before
# it can conclude that no vote was counted.  Override for slow environments.
VOTE_FEEDBACK_TIMEOUT = float(os.getenv("MOTM_VOTE_FEEDBACK_TIMEOUT", "25"))

# Current Monterosa vote wire format: p-<event>/v/<ts>/<pollId>|<option>:<count>|
# There is no numeric element id in the vote body.  Bump this when the wire
# format changes so A/B comparisons never reuse a baseline from another format.
VOTE_FRAME_FORMAT = "poll-option-count-v2"

# ---------------------------------------------------------------------------
# Client diversity / detection lab
# ---------------------------------------------------------------------------
# These do not change the vote/concurrency caps above.  T2 is slower and uses
# a small internal browser-context pool so it cannot exhaust the machine.
BROWSER_HEADLESS = _env_bool("MOTM_BROWSER_HEADLESS", True)
BROWSER_CONTEXTS = max(
    1, min(int(os.getenv("MOTM_BROWSER_CONTEXTS", "2")), MAX_CONCURRENCY)
)
BROWSER_LAUNCH_TIMEOUT = float(os.getenv("MOTM_BROWSER_LAUNCH_TIMEOUT", "30"))
BROWSER_PAGE_TIMEOUT = float(os.getenv("MOTM_BROWSER_PAGE_TIMEOUT", "30"))
BROWSER_VOTE_TIMEOUT = float(os.getenv("MOTM_BROWSER_VOTE_TIMEOUT", "25"))

REALISTIC_TIMING = _env_bool("MOTM_REALISTIC_TIMING", False)
REALISTIC_CONNECT_JITTER_MS = int(
    os.getenv("MOTM_REALISTIC_CONNECT_JITTER_MS", "400")
)
REALISTIC_VOTE_DELAY_MIN_MS = int(
    os.getenv("MOTM_REALISTIC_VOTE_DELAY_MIN_MS", "1000")
)
REALISTIC_VOTE_DELAY_MAX_MS = int(
    os.getenv("MOTM_REALISTIC_VOTE_DELAY_MAX_MS", "5000")
)
REALISTIC_SOCKET_HOLD_MIN_MS = int(
    os.getenv("MOTM_REALISTIC_SOCKET_HOLD_MIN_MS", "3000")
)
REALISTIC_SOCKET_HOLD_MAX_MS = int(
    os.getenv("MOTM_REALISTIC_SOCKET_HOLD_MAX_MS", "10000")
)

# Proxy handling (phase 5).  A dead proxy should fail the attempt unless this
# is explicitly enabled; silent direct fallback would invalidate the test.
PROXY_CHECK = _env_bool("MOTM_PROXY_CHECK", False)
PROXY_CHECK_TIMEOUT = float(os.getenv("MOTM_PROXY_CHECK_TIMEOUT", "8"))
ALLOW_DIRECT_FALLBACK = _env_bool("MOTM_ALLOW_DIRECT_FALLBACK", False)

# One local tool user; keep the UI bound to 127.0.0.1 in run.ps1.
EDGE_DEBUG_PORT = int(os.getenv("MOTM_EDGE_PORT", "9222"))
EDGE_SCAN_TIMEOUT = float(os.getenv("MOTM_EDGE_SCAN_TIMEOUT", "2.0"))
EDGE_LAUNCH_TIMEOUT = float(os.getenv("MOTM_EDGE_LAUNCH_TIMEOUT", "12"))


def is_test_poll(poll: dict) -> bool:
    """Heuristic label used only to reduce confirmation friction."""
    event_id = str(poll.get("event_id") or "")
    poll_id = poll.get("poll_id")
    if event_id in KNOWN_TEST_EVENT_IDS:
        return True
    try:
        if poll_id is not None and int(poll_id) in KNOWN_TEST_POLL_IDS:
            return True
    except (TypeError, ValueError):
        pass
    text = " ".join(
        str(poll.get(k) or "")
        for k in ("event_name", "question", "name")
    ).lower()
    return any(token in text for token in ("test", "share image", "staging"))
