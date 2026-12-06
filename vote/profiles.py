"""Client profiles for the MOTM vote QA lab.

The tool tests three client tiers:

* ``raw``     -- protocol-level WebSocket (current behaviour + UA/header spoof).
* ``curl``    -- ``curl_cffi`` WebSocket with browser TLS/HTTP fingerprints.
* ``browser`` -- Playwright Chrome/Edge/Firefox/WebKit (real browser network).

This module is intentionally data-only: transports live in ``transport.py``
(a later phase).  Keeping profile discovery separate makes it safe to import
from the Streamlit UI, tests and future CLI helpers.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any, get_args

import config

TIERS = ("raw", "curl", "browser")
BROWSER_KINDS = ("chromium", "firefox", "webkit")
CHROMIUM_CHANNELS = ("chrome", "msedge")

BASELINE_PROFILE_ID = "t0-baseline"

_CHROME_WIN_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)
_EDGE_WIN_UA = config.DEFAULT_UA
_SAFARI_MAC_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 "
    "Safari/605.1.15"
)
_SAFARI_IOS_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 "
    "Mobile/15E148 Safari/604.1"
)
_CHROME_ANDROID_UA = (
    "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
)
_FIREFOX_WIN_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:146.0) "
    "Gecko/20100101 Firefox/146.0"
)


@dataclass(frozen=True)
class ClientProfile:
    """One client identity/transport combination."""

    id: str
    label: str
    tier: str
    ua: str | None = None
    # None = use ``ua`` for the handshake; "" = use the library default
    # (intentional Python UA / auth UA mismatch for the baseline control).
    handshake_ua: str | None = None
    origin: str = config.WS_ORIGIN
    enmasse_client: str = config.ENMASSE_CLIENT
    lvis_client: str = config.LVIS_CLIENT
    extra_headers: dict[str, str] = field(default_factory=dict)
    tls_impersonate: str | None = None
    browser: str | None = None
    channel: str | None = None
    device: str | None = None
    proxy_group: str | None = None
    timing: dict[str, float] = field(default_factory=dict)
    notes: str = ""
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _browser_headers(language: str = "en-GB,en;q=0.9") -> dict[str, str]:
    """Headers a real browser sends on a WebSocket upgrade.

    The order cannot be controlled with ``websockets``, but the values still
    match the captured widget handshake.  ``curl_cffi`` (T1) supplies its own
    header order.
    """
    return {
        "Accept-Language": language,
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }


def _default_profiles() -> list[ClientProfile]:
    return [
        # ------------------------------------------------------------------
        # T0 -- protocol-level
        # ------------------------------------------------------------------
        ClientProfile(
            id=BASELINE_PROFILE_ID,
            label="T0 · Baseline (Python WS, UA mismatch)",
            tier="raw",
            ua=config.DEFAULT_UA,
            handshake_ua="",
            extra_headers={},
            notes=(
                "Giữ nguyên hành vi cũ: header handshake dùng UA mặc định "
                "của websockets (Python), còn auth frame khai UA Edge. "
                "Dùng làm control mismatch."
            ),
        ),
        ClientProfile(
            id="t0-chrome-win",
            label="T0 · Chrome / Windows",
            tier="raw",
            ua=_CHROME_WIN_UA,
            extra_headers=_browser_headers(),
            notes="Header UA được set khớp với UA trong auth frame.",
        ),
        ClientProfile(
            id="t0-edge-win",
            label="T0 · Edge / Windows",
            tier="raw",
            ua=_EDGE_WIN_UA,
            extra_headers=_browser_headers(),
        ),
        ClientProfile(
            id="t0-safari-macos",
            label="T0 · Safari / macOS",
            tier="raw",
            ua=_SAFARI_MAC_UA,
            extra_headers=_browser_headers(),
        ),
        ClientProfile(
            id="t0-safari-ios",
            label="T0 · Safari / iOS",
            tier="raw",
            ua=_SAFARI_IOS_UA,
            extra_headers=_browser_headers(),
        ),
        ClientProfile(
            id="t0-chrome-android",
            label="T0 · Chrome / Android",
            tier="raw",
            ua=_CHROME_ANDROID_UA,
            extra_headers=_browser_headers(),
        ),
        ClientProfile(
            id="t0-firefox-win",
            label="T0 · Firefox / Windows",
            tier="raw",
            ua=_FIREFOX_WIN_UA,
            extra_headers=_browser_headers(),
        ),
        # ------------------------------------------------------------------
        # T1 -- curl_cffi TLS/HTTP fingerprint
        # ------------------------------------------------------------------
        ClientProfile(
            id="t1-chrome-win",
            label="T1 · Chrome (curl_cffi)",
            tier="curl",
            tls_impersonate="chrome",
            extra_headers={"Accept-Language": "en-GB,en;q=0.9"},
            notes="UA thật lấy từ curl_cffi session khi kết nối.",
        ),
        ClientProfile(
            id="t1-edge-win",
            label="T1 · Edge/Chromium (curl_cffi)",
            tier="curl",
            tls_impersonate="chrome",
            extra_headers={"Accept-Language": "en-GB,en;q=0.9"},
            notes=(
                "curl_cffi chỉ có preset Edge 101 (cũ); dùng TLS Chrome "
                "(cùng engine Chromium) để fingerprint hiện đại hơn."
            ),
        ),
        ClientProfile(
            id="t1-safari-macos",
            label="T1 · Safari / macOS (curl_cffi)",
            tier="curl",
            tls_impersonate="safari",
            extra_headers={"Accept-Language": "en-GB,en;q=0.9"},
        ),
        ClientProfile(
            id="t1-safari-ios",
            label="T1 · Safari / iOS (curl_cffi)",
            tier="curl",
            tls_impersonate="safari_ios",
            extra_headers={"Accept-Language": "en-GB,en;q=0.9"},
        ),
        ClientProfile(
            id="t1-firefox-win",
            label="T1 · Firefox / Windows (curl_cffi)",
            tier="curl",
            tls_impersonate="firefox",
            extra_headers={"Accept-Language": "en-GB,en;q=0.9"},
        ),
        # ------------------------------------------------------------------
        # T2 -- real browser
        # ------------------------------------------------------------------
        ClientProfile(
            id="t2-edge-win",
            label="T2 · Edge / Windows (Playwright)",
            tier="browser",
            browser="chromium",
            channel="msedge",
            notes="Dùng Microsoft Edge hệ thống; headless UA được override.",
        ),
        ClientProfile(
            id="t2-chrome-win",
            label="T2 · Chrome / Windows (Playwright)",
            tier="browser",
            browser="chromium",
            channel="chrome",
            notes="Dùng Google Chrome hệ thống.",
        ),
        ClientProfile(
            id="t2-webkit-safari",
            label="T2 · WebKit / Safari (Playwright)",
            tier="browser",
            browser="webkit",
            notes=(
                "Endpoint hiện trả Sec-WebSocket-Extensions không hợp lệ với "
                "WebKit (close 1006). Có thể cần workaround riêng."
            ),
        ),
        ClientProfile(
            id="t2-webkit-iphone",
            label="T2 · WebKit / iPhone 15 (Playwright)",
            tier="browser",
            browser="webkit",
            device="iPhone 15",
            notes="Cùng giới hạn WebSocket như t2-webkit-safari.",
        ),
        ClientProfile(
            id="t2-firefox-win",
            label="T2 · Firefox / Windows (Playwright)",
            tier="browser",
            browser="firefox",
        ),
    ]


def validate_profile(profile: ClientProfile) -> None:
    """Raise ``ValueError`` when a profile cannot be used as configured."""
    if not isinstance(profile, ClientProfile):
        raise TypeError("profile must be a ClientProfile")
    if not profile.id or not profile.id.strip():
        raise ValueError("profile.id is required")
    if profile.tier not in TIERS:
        raise ValueError(
            f"{profile.id}: tier must be one of {TIERS}, got {profile.tier!r}"
        )
    if not isinstance(profile.label, str) or not profile.label.strip():
        raise ValueError(f"{profile.id}: label is required")
    if not profile.enmasse_client or not profile.lvis_client:
        raise ValueError(f"{profile.id}: enmasse/lvis client is required")

    if profile.tier == "raw" and not profile.ua:
        raise ValueError(f"{profile.id}: raw profile requires ua")
    if profile.handshake_ua is not None and not isinstance(
        profile.handshake_ua, str
    ):
        raise ValueError(
            f"{profile.id}: handshake_ua must be a string or None"
        )
    if profile.tier == "curl" and not profile.tls_impersonate:
        raise ValueError(f"{profile.id}: curl profile requires tls_impersonate")
    if profile.tier == "browser":
        if profile.browser not in BROWSER_KINDS:
            raise ValueError(
                f"{profile.id}: browser must be one of {BROWSER_KINDS}"
            )
        if profile.browser == "chromium":
            if profile.channel not in (None, *CHROMIUM_CHANNELS):
                raise ValueError(
                    f"{profile.id}: chromium channel must be None or "
                    f"one of {CHROMIUM_CHANNELS}"
                )
        elif profile.channel:
            raise ValueError(
                f"{profile.id}: channel is only valid for chromium"
            )

    for key, value in profile.extra_headers.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"{profile.id}: invalid header name {key!r}")
        if not isinstance(value, str):
            raise ValueError(
                f"{profile.id}: header {key!r} must be a string"
            )
    for key, value in profile.timing.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"{profile.id}: invalid timing key {key!r}")
        if not isinstance(value, (int, float)) or value < 0:
            raise ValueError(
                f"{profile.id}: timing {key!r} must be a non-negative number"
            )
    if profile.proxy_group is not None and not isinstance(
        profile.proxy_group, str
    ):
        raise ValueError(f"{profile.id}: proxy_group must be a string or None")


def default_profiles() -> list[ClientProfile]:
    """Return the built-in profile registry, validated."""
    result = _default_profiles()
    for profile in result:
        validate_profile(profile)
    return result


# Longest prefix first so ``safari_ios`` never resolves as ``safari``.
_CURL_FAMILY_ALIASES = (
    ("safari_ios", "safari_ios"),
    ("safari_beta", "safari_beta"),
    ("chrome_android", "chrome_android"),
    ("safari", "safari"),
    ("chrome", "chrome"),
    ("edge", "edge"),
    ("firefox", "firefox"),
    ("tor", "tor"),
)


def resolve_curl_impersonate(value: str | None) -> str:
    """Map a profile preset onto one supported by the installed curl_cffi.

    Aliases like ``chrome`` or ``safari_ios`` resolve to the canonical preset
    bundled with the installed version.  If a pinned version (e.g.
    ``chrome152``) is not available, fall back to the same browser family
    rather than silently using another engine.
    """
    if not value:
        raise ValueError("curl profile requires tls_impersonate")
    try:
        from curl_cffi.requests.impersonate import (
            REAL_TARGET_MAP,
            BrowserTypeLiteral,
        )
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "Chưa cài curl_cffi (pip install curl_cffi>=0.14); "
            "profile T1 bị disable."
        ) from exc

    supported = set(get_args(BrowserTypeLiteral))
    if value in supported:
        return REAL_TARGET_MAP.get(value, value)

    lowered = value.lower()
    for prefix, alias in _CURL_FAMILY_ALIASES:
        if lowered.startswith(prefix):
            fallback = REAL_TARGET_MAP.get(alias, alias)
            if fallback in supported:
                return fallback
            break
    raise ValueError(
        f"tls_impersonate {value!r} không được curl_cffi hỗ trợ và "
        "không tìm được fallback cùng family"
    )


_ALLOWED_FIELDS = {item.name for item in fields(ClientProfile)}


def _profile_data(item: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError("each profile entry must be an object")
    unknown = set(item) - _ALLOWED_FIELDS
    if unknown:
        raise ValueError(
            "unknown profile field(s): " + ", ".join(sorted(unknown))
        )
    return dict(item)


def load_profiles(path: str | Path | None = None) -> list[ClientProfile]:
    """Load ``profiles.local.json`` overrides on top of the defaults.

    Accepted shapes::

        [{"id": "t0-chrome-win", "label": "..."}]
        {"profiles": [{"id": "t0-chrome-win", "enabled": false}]}

    A matching ``id`` is merged onto the built-in profile.  Unknown ids must
    be complete profiles.  The file is optional; missing means defaults.
    """
    base = default_profiles()
    file_path = Path(path) if path is not None else config.PROFILES_FILE
    if not file_path.exists():
        return base

    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read profiles file {file_path}: {exc}") from exc

    if isinstance(raw, dict):
        items = raw.get("profiles")
    else:
        items = raw
    if not isinstance(items, list):
        raise ValueError(
            f"{file_path}: expected a list or {{'profiles': [...]}}"
        )

    by_id = {profile.id: profile for profile in base}
    seen: set[str] = set()
    for item in items:
        data = _profile_data(item)
        profile_id = data.get("id")
        if not isinstance(profile_id, str) or not profile_id:
            raise ValueError(f"{file_path}: every profile needs an id")
        if profile_id in seen:
            raise ValueError(f"{file_path}: duplicate profile id {profile_id!r}")
        seen.add(profile_id)

        if profile_id in by_id:
            try:
                merged = replace(by_id[profile_id], **data)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"{file_path}: invalid override for {profile_id!r}: {exc}"
                ) from exc
        else:
            try:
                merged = ClientProfile(**data)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"{file_path}: invalid profile {profile_id!r}: {exc}"
                ) from exc

        validate_profile(merged)
        by_id[profile_id] = merged

    return list(by_id.values())


def get_profile(
    profile_id: str,
    profiles: list[ClientProfile] | None = None,
) -> ClientProfile:
    for profile in profiles if profiles is not None else load_profiles():
        if profile.id == profile_id:
            return profile
    raise KeyError(f"unknown client profile: {profile_id}")


def baseline_profile(
    profiles: list[ClientProfile] | None = None,
) -> ClientProfile:
    return get_profile(BASELINE_PROFILE_ID, profiles)


def pick_profile(
    profiles: list[ClientProfile],
    index: int,
) -> ClientProfile:
    if not profiles:
        raise ValueError("no client profiles selected")
    return profiles[index % len(profiles)]


def enabled_profiles(
    profiles: list[ClientProfile] | None = None,
    require_available: bool = False,
) -> list[ClientProfile]:
    items = profiles if profiles is not None else load_profiles()
    result = [profile for profile in items if profile.enabled]
    if require_available:
        result = [
            profile
            for profile in result
            if profile_availability(profile)[0]
        ]
    return result


def profiles_for_tiers(
    tiers: set[str] | list[str] | tuple[str, ...],
    profiles: list[ClientProfile] | None = None,
    require_available: bool = False,
) -> list[ClientProfile]:
    wanted = set(tiers)
    return [
        profile
        for profile in enabled_profiles(profiles, require_available)
        if profile.tier in wanted
    ]


def _module_installed(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _browsers_dir() -> Path:
    env = os.getenv("PLAYWRIGHT_BROWSERS_PATH")
    if env and env != "0":
        return Path(env)
    if env == "0":
        try:
            import playwright  # type: ignore

            return (
                Path(playwright.__file__).resolve().parent
                / "driver"
                / "package"
                / ".local-browsers"
            )
        except Exception:  # noqa: BLE001 - best effort only
            pass
    local = os.getenv("LOCALAPPDATA")
    if local:
        return Path(local) / "ms-playwright"
    return Path.home() / ".cache" / "ms-playwright"


def _playwright_browser_installed(kind: str) -> bool:
    if not _module_installed("playwright"):
        return False
    directory = _browsers_dir()
    if not directory.is_dir():
        return False
    return any(
        item.is_dir() for item in directory.glob(f"{kind}-*")
    )


def _system_browser_path(channel: str) -> Path | None:
    names = {
        "chrome": ("chrome", "chrome.exe", "google-chrome", "google-chrome-stable"),
        "msedge": ("msedge", "msedge.exe", "microsoft-edge"),
    }.get(channel, ())
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)

    if os.name != "nt":
        return None
    program_files = os.environ.get("ProgramFiles")
    program_files_x86 = os.environ.get("ProgramFiles(x86)")
    local_appdata = os.environ.get("LOCALAPPDATA")
    candidates: list[str] = []
    if channel == "chrome":
        candidates = [
            os.path.join(program_files or "", "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(program_files_x86 or "", "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(local_appdata or "", "Google", "Chrome", "Application", "chrome.exe"),
        ]
    elif channel == "msedge":
        candidates = [
            os.path.join(program_files_x86 or "", "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(program_files or "", "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(local_appdata or "", "Microsoft", "Edge", "Application", "msedge.exe"),
        ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return Path(candidate)
    return None


def availability() -> dict[str, Any]:
    """Return dependency/browser availability for the UI."""
    return {
        "curl_cffi": _module_installed("curl_cffi"),
        "playwright": _module_installed("playwright"),
        "browsers": {
            "chrome": _system_browser_path("chrome") is not None,
            "msedge": _system_browser_path("msedge") is not None,
            "firefox": _playwright_browser_installed("firefox"),
            "webkit": _playwright_browser_installed("webkit"),
        },
        "browsers_dir": str(_browsers_dir()),
    }


def profile_availability(profile: ClientProfile) -> tuple[bool, str]:
    """Return ``(available, reason)`` for one profile."""
    if profile.tier == "raw":
        return True, ""
    if profile.tier == "curl":
        if not _module_installed("curl_cffi"):
            return False, "Chưa cài curl_cffi (pip install curl_cffi>=0.14)"
        try:
            resolve_curl_impersonate(profile.tls_impersonate)
        except (RuntimeError, ValueError) as exc:
            return False, str(exc)
        return True, ""
    if profile.tier == "browser":
        if not _module_installed("playwright"):
            return False, "Chưa cài playwright (pip install playwright)"
        if profile.browser == "chromium":
            if profile.channel in ("chrome", "msedge"):
                if _system_browser_path(profile.channel) is None:
                    return False, f"Không tìm thấy browser hệ thống: {profile.channel}"
                return True, ""
            if not _playwright_browser_installed("chromium"):
                return False, (
                    "Chưa cài Chromium "
                    "(python -m playwright install chromium)"
                )
            return True, ""
        if not _playwright_browser_installed(profile.browser or ""):
            return False, (
                f"Chưa cài {profile.browser} "
                f"(python -m playwright install {profile.browser})"
            )
        return True, ""
    return False, f"tier không hỗ trợ: {profile.tier}"
