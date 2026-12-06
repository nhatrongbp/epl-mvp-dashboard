"""WebSocket transports for MOTM client profiles.

Phase 2 implements T0 (``websockets``) and Phase 3 adds T1 (``curl_cffi``).
The interface is deliberately small so T2 (Playwright) can plug in later
without changing the vote job:

    with open_transport(profile).open() as session:
        session.send(session.build_auth_frame())
        frame = session.recv(timeout=5)

A session exposes ``send``, ``recv``, ``close``, ``close_code``,
``close_reason`` and ``build_auth_frame``.  ``recv`` raises ``TimeoutError``
when no frame arrives in time, matching the existing ``monterosa.iter_frames``
behaviour.
"""

from __future__ import annotations

import http.server
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit

import config
import monterosa
import profiles

# curl_cffi is optional: the UI/tests must keep working without it.
try:
    from curl_cffi.const import CurlWsFlag
    from curl_cffi.requests import Session as CurlSession
    from curl_cffi.requests.websockets import (
        WebSocketClosed as CurlWebSocketClosed,
    )
    from curl_cffi.requests.websockets import (
        WebSocketTimeout as CurlWebSocketTimeout,
    )
except ImportError:  # pragma: no cover - environment dependent
    CurlWsFlag = None  # type: ignore[assignment]
    CurlSession = None  # type: ignore[assignment]
    CurlWebSocketClosed = None  # type: ignore[assignment]
    CurlWebSocketTimeout = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Proxy pool (Phase 5)
# ---------------------------------------------------------------------------

PROXY_MODES = ("direct", "per_profile", "per_attempt")
PROXY_SCHEMES = ("http", "https", "socks5", "socks5h")


def _proxy_line_error(line_number: int | None, message: str) -> str:
    prefix = (
        f"proxies dòng {line_number}: " if line_number else "proxy: "
    )
    return prefix + message


@dataclass(frozen=True)
class ProxyEntry:
    """One proxy endpoint.

    ``url`` carries credentials for the transport libraries, while ``label``
    is the only value allowed in logs/UI.  ``repr`` is overridden so a casual
    ``print(entry)`` cannot leak a password.
    """

    url: str = field(repr=False)
    scheme: str
    host: str
    port: int
    username: str | None = field(default=None, repr=False)
    password: str | None = field(default=None, repr=False)

    @property
    def label(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{host}:{self.port}"

    @property
    def has_auth(self) -> bool:
        return bool(self.username)

    def public(self) -> dict[str, Any]:
        """Safe metadata for logs, the UI and unit tests."""
        return {
            "label": self.label,
            "scheme": self.scheme,
            "has_auth": self.has_auth,
        }

    def redact(self, text: str) -> str:
        result = str(text)
        secrets = [self.url]
        if self.username:
            auth = f"{self.username}:{self.password or ''}"
            secrets.extend((auth, unquote(auth)))
        if self.password:
            secrets.extend((self.password, unquote(self.password)))
        for secret in secrets:
            if secret:
                result = result.replace(secret, "***")
        return result

    def __repr__(self) -> str:
        return f"ProxyEntry({self.scheme}://{self.label})"


def parse_proxy_line(
    line: str, line_number: int | None = None
) -> ProxyEntry | None:
    """Parse one ``proxies.txt`` line.

    Accepted formats (``#``/``;`` starts a full-line comment)::

        http://user:pass@host:8080
        https://proxy.example:443
        socks5://user:pass@host:1080
        socks5h://host:1080
        host:8080
        user:pass@host:8080
        host:8080:user:pass

    A missing scheme defaults to ``http``.  Errors never echo the line
    because it may contain credentials.
    """
    text = line.strip()
    if not text or text.startswith("#") or text.startswith(";"):
        return None
    if "://" not in text:
        # Common proxy-list shape: host:port:user:pass.
        if (
            "@" not in text
            and not text.startswith("[")
            and text.count(":") == 3
        ):
            host, port, username, password = text.split(":", 3)
            if host and port and username:
                text = f"http://{username}:{password}@{host}:{port}"
            else:
                text = f"http://{text}"
        else:
            text = f"http://{text}"

    try:
        parts = urlsplit(text)
        host = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise ValueError(
            _proxy_line_error(line_number, f"URL proxy không hợp lệ: {exc}")
        ) from None

    scheme = (parts.scheme or "").lower()
    if scheme not in PROXY_SCHEMES:
        raise ValueError(
            _proxy_line_error(
                line_number,
                f"scheme {scheme!r} không hỗ trợ "
                f"(chỉ {', '.join(PROXY_SCHEMES)})",
            )
        )
    if not host:
        raise ValueError(
            _proxy_line_error(line_number, "thiếu host")
        )
    if parts.password is not None and not parts.username:
        raise ValueError(
            _proxy_line_error(
                line_number, "username proxy không được để trống"
            )
        )
    if port is None:
        raise ValueError(
            _proxy_line_error(line_number, "thiếu port")
        )
    if not 1 <= port <= 65535:
        raise ValueError(
            _proxy_line_error(line_number, f"port {port} không hợp lệ")
        )

    host_port = parts.netloc.rpartition("@")[2]
    auth = parts.netloc.rpartition("@")[0]
    normalized = (
        f"{scheme}://{auth + '@' if auth else ''}{host_port}"
    )
    return ProxyEntry(
        url=normalized,
        scheme=scheme,
        host=host,
        port=port,
        username=parts.username,
        password=parts.password,
    )


class ProxyPool:
    """Proxy selection for vote attempts.

    ``direct`` disables proxying.  ``per_attempt`` rotates proxies for every
    attempt, while ``per_profile`` pins one proxy to each selected profile.
    A failed proxy attempt fails visibly; the only silent-direct path is the
    explicit ``allow_direct_fallback`` flag (``MOTM_ALLOW_DIRECT_FALLBACK``).
    """

    def __init__(
        self,
        entries: list[ProxyEntry] | None = None,
        mode: str = "direct",
        allow_direct_fallback: bool = False,
    ) -> None:
        mode_value = str(mode).strip().lower()
        if mode_value not in PROXY_MODES:
            raise ValueError(
                f"proxy mode không hỗ trợ: {mode!r} "
                f"(chỉ {', '.join(PROXY_MODES)})"
            )
        self.mode = mode_value
        self.entries = list(entries or [])
        self.allow_direct_fallback = bool(allow_direct_fallback)
        if self.mode != "direct" and not self.entries:
            raise ValueError(
                "Chế độ proxy cần ít nhất 1 proxy trong file."
            )

    @classmethod
    def from_file(
        cls,
        path: str | Path | None = None,
        mode: str = "per_attempt",
        allow_direct_fallback: bool | None = None,
    ) -> "ProxyPool":
        """Load a proxy file; ``direct`` ignores the file entirely."""
        mode_value = str(mode).strip().lower()
        if mode_value not in PROXY_MODES:
            raise ValueError(
                f"proxy mode không hỗ trợ: {mode!r} "
                f"(chỉ {', '.join(PROXY_MODES)})"
            )
        fallback = (
            config.ALLOW_DIRECT_FALLBACK
            if allow_direct_fallback is None
            else bool(allow_direct_fallback)
        )
        if mode_value == "direct":
            return cls([], mode="direct", allow_direct_fallback=fallback)

        file_path = Path(path) if path is not None else config.PROXIES_FILE
        if not file_path.exists():
            raise ValueError(f"Không tìm thấy file proxy: {file_path}")
        try:
            lines = file_path.read_text(encoding="utf-8-sig").splitlines()
        except OSError as exc:
            raise ValueError(
                f"Không đọc được file proxy {file_path}: {exc}"
            ) from exc

        entries: list[ProxyEntry] = []
        for number, line in enumerate(lines, start=1):
            entry = parse_proxy_line(line, number)
            if entry is not None:
                entries.append(entry)
        if not entries:
            raise ValueError(f"File proxy {file_path} không có proxy hợp lệ")
        return cls(
            entries,
            mode=mode_value,
            allow_direct_fallback=fallback,
        )

    def labels(self) -> list[str]:
        return [entry.label for entry in self.entries]

    def public_entries(self) -> list[dict[str, Any]]:
        return [entry.public() for entry in self.entries]

    def select(
        self,
        attempt_index: int = 1,
        profile: profiles.ClientProfile | None = None,
        profile_index: int = 0,
    ) -> ProxyEntry | None:
        """Return the proxy for one attempt (``None`` means direct)."""
        del profile  # reserved for proxy_group pinning in a later phase
        if self.mode == "direct" or not self.entries:
            return None
        if self.mode == "per_attempt":
            index = max(1, int(attempt_index)) - 1
        else:
            index = max(0, int(profile_index))
        return self.entries[index % len(self.entries)]

    def redact(self, text: str) -> str:
        result = str(text)
        for entry in self.entries:
            result = entry.redact(result)
        return result

    def check(
        self, timeout: float | None = None
    ) -> list[dict[str, Any]]:
        """TCP reachability check for every proxy (no credentials logged).

        This is intentionally only a reachability probe: a proxy can accept a
        TCP connection and still reject the WebSocket handshake, which the
        attempt log records separately.  Run it only when
        ``MOTM_PROXY_CHECK=1``.
        """
        if not self.entries:
            return []
        wait = config.PROXY_CHECK_TIMEOUT if timeout is None else timeout

        def probe(entry: ProxyEntry) -> dict[str, Any]:
            result: dict[str, Any] = {**entry.public(), "ok": False}
            try:
                with socket.create_connection(
                    (entry.host, entry.port), timeout=wait
                ):
                    result["ok"] = True
            except OSError as exc:
                result["error"] = entry.redact(
                    f"{type(exc).__name__}: {exc}"
                )
            return result

        workers = min(8, len(self.entries))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(probe, self.entries))


class RawTransportSession:
    """A connected raw WebSocket session for one client profile."""

    def __init__(
        self,
        ws: Any,
        profile: profiles.ClientProfile,
        session_id: str | None = None,
    ) -> None:
        self.ws = ws
        self.profile = profile
        self.session_id = session_id or monterosa.new_session_id()
        self.user_agent = profile.ua or config.DEFAULT_UA
        self.origin = profile.origin

    def build_auth_frame(self) -> str:
        return monterosa.build_auth_frame(
            self.session_id,
            self.user_agent,
            self.profile.enmasse_client,
            self.profile.lvis_client,
        )

    def send(self, frame: str) -> None:
        self.ws.send(frame)

    def recv(self, timeout: float | None = None) -> str:
        raw = self.ws.recv(timeout=timeout)
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        return str(raw)

    @property
    def close_code(self) -> int | None:
        return getattr(self.ws, "close_code", None)

    @property
    def close_reason(self) -> str | None:
        reason = getattr(self.ws, "close_reason", None)
        return str(reason) if reason else None

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001 - close is best effort
            pass

    def __enter__(self) -> "RawTransportSession":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # noqa: ANN001
        self.close()


class RawTransport:
    """T0 transport: ``websockets`` with a profile's headers/origin/proxy."""

    def __init__(
        self,
        profile: profiles.ClientProfile,
        url: str = config.WS_URL,
        proxy: str | None = None,
        session_id: str | None = None,
        connect_fn: Callable[..., Any] | None = None,
    ) -> None:
        profiles.validate_profile(profile)
        if profile.tier != "raw":
            raise ValueError(
                f"RawTransport requires a raw profile, got {profile.tier!r}"
            )
        self.profile = profile
        self.url = url
        self.proxy = proxy
        self.session_id = session_id
        self.connect_fn = connect_fn or monterosa.connect_ws

    def open(self) -> RawTransportSession:
        # ``handshake_ua`` lets the baseline profile keep the historical
        # mismatch: empty string means "let websockets send its default UA".
        header_ua = self.profile.ua
        if self.profile.handshake_ua is not None:
            header_ua = self.profile.handshake_ua or None
        ws = self.connect_fn(
            url=self.url,
            origin=self.profile.origin,
            user_agent_header=header_ua,
            additional_headers=self.profile.extra_headers or None,
            # Explicit None disables websockets' implicit environment proxy.
            proxy=self.proxy,
        )
        return RawTransportSession(
            ws,
            self.profile,
            session_id=self.session_id,
        )


class CurlTransportSession:
    """A connected ``curl_cffi`` WebSocket session for one T1 profile."""

    def __init__(
        self,
        ws: Any,
        profile: profiles.ClientProfile,
        curl_session: Any,
        session_id: str | None = None,
        user_agent: str | None = None,
        impersonate: str | None = None,
    ) -> None:
        self.ws = ws
        self.profile = profile
        self.curl_session = curl_session
        self.session_id = session_id or monterosa.new_session_id()
        self.user_agent = user_agent or profile.ua or config.DEFAULT_UA
        self.origin = profile.origin
        self.impersonate = impersonate or profile.tls_impersonate

    def build_auth_frame(self) -> str:
        return monterosa.build_auth_frame(
            self.session_id,
            self.user_agent,
            self.profile.enmasse_client,
            self.profile.lvis_client,
        )

    def send(self, frame: str) -> None:
        # ``curl_cffi`` defaults to BINARY; the Monterosa protocol is text.
        if CurlWsFlag is not None:
            self.ws.send(frame, CurlWsFlag.TEXT)
        else:  # pragma: no cover - only possible with a broken install
            self.ws.send(frame)

    def recv(self, timeout: float | None = None) -> str:
        try:
            data, flags = self.ws.recv(timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - mapped below
            if (
                CurlWebSocketTimeout is not None
                and isinstance(exc, CurlWebSocketTimeout)
            ):
                raise TimeoutError(
                    "curl_cffi websocket receive timed out"
                ) from None
            raise
        if CurlWsFlag is not None and flags & CurlWsFlag.CLOSE:
            code = self.close_code or 1000
            raise CurlWebSocketClosed(
                f"Received close frame: {self.close_code} "
                f"{self.close_reason}",
                code,
            )
        if isinstance(data, bytes):
            data = data.decode("utf-8", errors="replace")
        return str(data)

    @property
    def close_code(self) -> int | None:
        return getattr(self.ws, "close_code", None)

    @property
    def close_reason(self) -> str | None:
        reason = getattr(self.ws, "close_reason", None)
        return str(reason) if reason else None

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001 - close is best effort
            pass
        try:
            self.curl_session.close()
        except Exception:  # noqa: BLE001 - close is best effort
            pass

    def __enter__(self) -> "CurlTransportSession":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # noqa: ANN001
        self.close()


_UA_CACHE: dict[str, str] = {}
_UA_CACHE_LOCK = threading.Lock()


class _UserAgentHandler(http.server.BaseHTTPRequestHandler):
    """Record the UA libcurl actually puts on the wire."""

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        self.server.captured_user_agent = self.headers.get(  # type: ignore[attr-defined]
            "User-Agent", ""
        )
        self.send_response(204)
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep the test/CLI output quiet.
        return


def _echo_preset_user_agent(preset: str) -> str:
    """Ask a loopback server which UA the installed preset really sends.

    ``curl_cffi`` applies browser default headers inside libcurl, so
    ``Session.headers`` is empty and the preset's UA is not exposed as Python
    data.  A loopback echo is offline, fast, and guarantees the auth frame UA
    matches the handshake instead of hardcoding a version that may not exist.
    """
    if CurlSession is None:
        raise RuntimeError(
            "Chưa cài curl_cffi (pip install curl_cffi>=0.14); "
            "profile T1 bị disable."
        )
    server = http.server.HTTPServer(("127.0.0.1", 0), _UserAgentHandler)
    server.captured_user_agent = ""  # type: ignore[attr-defined]
    thread = threading.Thread(
        target=server.serve_forever,
        daemon=True,
        name="motm-ua-echo",
    )
    thread.start()
    session = None
    try:
        session = CurlSession(impersonate=preset, trust_env=False)
        session.get(
            f"http://127.0.0.1:{server.server_port}/",
            timeout=5,
        )
        user_agent = str(
            getattr(server, "captured_user_agent", "") or ""
        ).strip()
        if not user_agent:
            raise RuntimeError(
                f"Không lấy được UA thật cho preset curl_cffi {preset!r}"
            )
        return user_agent
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:  # noqa: BLE001
                pass
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def resolve_preset_user_agent(preset: str) -> str:
    """Return (and cache) the UA sent by a curl_cffi impersonation preset."""
    with _UA_CACHE_LOCK:
        cached = _UA_CACHE.get(preset)
    if cached:
        return cached
    user_agent = _echo_preset_user_agent(preset)
    with _UA_CACHE_LOCK:
        _UA_CACHE[preset] = user_agent
    return user_agent


def _default_curl_session(**kwargs: Any) -> Any:
    if CurlSession is None:
        raise RuntimeError(
            "Chưa cài curl_cffi (pip install curl_cffi>=0.14); "
            "profile T1 bị disable."
        )
    return CurlSession(**kwargs)


class CurlTransport:
    """T1 transport: ``curl_cffi`` with a browser TLS/HTTP fingerprint."""

    def __init__(
        self,
        profile: profiles.ClientProfile,
        url: str = config.WS_URL,
        proxy: str | None = None,
        session_id: str | None = None,
        session_factory: Callable[..., Any] | None = None,
        ua_resolver: Callable[[str], str] | None = None,
    ) -> None:
        profiles.validate_profile(profile)
        if profile.tier != "curl":
            raise ValueError(
                f"CurlTransport requires a curl profile, got {profile.tier!r}"
            )
        self.profile = profile
        self.url = url
        self.proxy = proxy
        self.session_id = session_id
        self.session_factory = session_factory or _default_curl_session
        self.ua_resolver = ua_resolver or resolve_preset_user_agent
        self.resolved_impersonate: str | None = None

    def open(self) -> CurlTransportSession:
        self.resolved_impersonate = profiles.resolve_curl_impersonate(
            self.profile.tls_impersonate
        )
        user_agent = self.ua_resolver(self.resolved_impersonate)
        if not user_agent:
            raise RuntimeError(
                f"Không xác định được UA cho preset "
                f"{self.resolved_impersonate!r}"
            )

        session_kwargs: dict[str, Any] = {
            "impersonate": self.resolved_impersonate,
            # Explicitly ignore HTTP(S)_PROXY from the operator environment.
            "trust_env": False,
        }
        if self.proxy is not None:
            session_kwargs["proxy"] = self.proxy
        curl_session = self.session_factory(**session_kwargs)

        headers = dict(self.profile.extra_headers)
        if self.profile.origin and not any(
            key.lower() == "origin" for key in headers
        ):
            headers["Origin"] = self.profile.origin

        try:
            # Do not send an explicit User-Agent: libcurl's impersonation
            # already applies the preset's UA and browser header order.
            ws = curl_session.ws_connect(
                self.url,
                headers=headers or None,
                timeout=config.WS_OPEN_TIMEOUT,
                max_message_size=4 * 1024 * 1024,
                autoclose=True,
            )
        except Exception:
            try:
                curl_session.close()
            except Exception:  # noqa: BLE001
                pass
            raise

        return CurlTransportSession(
            ws,
            self.profile,
            curl_session,
            session_id=self.session_id,
            user_agent=user_agent,
            impersonate=self.resolved_impersonate,
        )


def open_transport(
    profile: profiles.ClientProfile,
    url: str = config.WS_URL,
    proxy: str | None = None,
    session_id: str | None = None,
) -> RawTransport | CurlTransport:
    """Return the transport for a profile.

    T2 (Playwright) will be added in Phase 7.  Failing loudly is better than
    silently sending another client while the operator thinks it is a browser.
    """
    profiles.validate_profile(profile)
    if profile.tier == "raw":
        return RawTransport(
            profile,
            url=url,
            proxy=proxy,
            session_id=session_id,
        )
    if profile.tier == "curl":
        available, reason = profiles.profile_availability(profile)
        if not available:
            raise RuntimeError(reason)
        return CurlTransport(
            profile,
            url=url,
            proxy=proxy,
            session_id=session_id,
        )
    raise NotImplementedError(
        f"transport tier {profile.tier!r} chưa được triển khai "
        "(T2 ở phase 7)"
    )


def sleep_jitter(milliseconds: int) -> None:
    """Small helper for future realistic-timing support."""
    if milliseconds <= 0:
        return
    time.sleep(milliseconds / 1000.0)
