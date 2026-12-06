"""Transport tests: auth frames, raw kwargs, and real handshake headers."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

from websockets.sync.server import serve  # noqa: E402

import config  # noqa: E402
import monterosa  # noqa: E402
import profiles  # noqa: E402
import transport  # noqa: E402


class FakeWS:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed = False
        self.recv_value: str | bytes = "hello"
        self.recv_error: Exception | None = None

    def send(self, frame: str) -> None:
        self.sent.append(frame)

    def recv(self, timeout: float | None = None):  # noqa: ANN201
        if self.recv_error is not None:
            raise self.recv_error
        return self.recv_value

    def close(self) -> None:
        self.closed = True


class AuthFrameTests(unittest.TestCase):
    def test_defaults_match_config(self) -> None:
        frame = monterosa.build_auth_frame("session-1")
        self.assertIn(
            f"|8|{config.ENMASSE_CLIENT},", frame
        )
        self.assertIn(
            f",{config.LVIS_CLIENT}", frame
        )
        self.assertIn("session-1", frame)

    def test_custom_client_and_ua_are_encoded(self) -> None:
        frame = monterosa.build_auth_frame(
            "session-2",
            "Mozilla/5.0 Test",
            "enmasse-test",
            "lvis-test",
        )
        self.assertIn("|8|enmasse-test,", frame)
        self.assertIn("Mozilla%2F5.0%20Test", frame)
        self.assertIn(",lvis-test", frame)


class RawTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = profiles.get_profile(
            "t0-chrome-win", profiles.default_profiles()
        )

    def test_open_passes_profile_identity(self) -> None:
        calls: dict[str, object] = {}
        ws = FakeWS()

        def fake_connect(**kwargs):
            calls.update(kwargs)
            return ws

        with transport.RawTransport(
            self.profile,
            url="ws://127.0.0.1:9999",
            proxy=None,
            session_id="session-x",
            connect_fn=fake_connect,
        ).open() as session:
            self.assertEqual(calls["url"], "ws://127.0.0.1:9999")
            self.assertEqual(calls["origin"], self.profile.origin)
            self.assertEqual(
                calls["user_agent_header"], self.profile.ua
            )
            self.assertEqual(
                calls["additional_headers"], self.profile.extra_headers
            )
            self.assertIsNone(calls["proxy"])

            session.send("frame")
            self.assertEqual(ws.sent, ["frame"])
            self.assertEqual(
                session.build_auth_frame(),
                monterosa.build_auth_frame(
                    "session-x",
                    self.profile.ua,
                    self.profile.enmasse_client,
                    self.profile.lvis_client,
                ),
            )

        self.assertTrue(ws.closed)

    def test_proxy_value_is_forwarded(self) -> None:
        calls: dict[str, object] = {}

        def fake_connect(**kwargs):
            calls.update(kwargs)
            return FakeWS()

        transport.RawTransport(
            self.profile,
            proxy="socks5://127.0.0.1:1080",
            connect_fn=fake_connect,
        ).open()
        self.assertEqual(
            calls["proxy"], "socks5://127.0.0.1:1080"
        )

    def test_baseline_keeps_library_default_ua(self) -> None:
        # The baseline profile intentionally keeps the Python handshake UA
        # while the auth frame claims a browser UA (mismatch control).
        calls: dict[str, object] = {}

        def fake_connect(**kwargs):
            calls.update(kwargs)
            return FakeWS()

        baseline = profiles.baseline_profile()
        transport.RawTransport(
            baseline,
            connect_fn=fake_connect,
        ).open()
        self.assertIsNone(calls["user_agent_header"])
        self.assertEqual(baseline.ua, config.DEFAULT_UA)

    def test_recv_decodes_bytes(self) -> None:
        ws = FakeWS()
        ws.recv_value = b"binary-frame"
        session = transport.RawTransportSession(
            ws, self.profile, session_id="sid"
        )
        self.assertEqual(session.recv(timeout=1), "binary-frame")

    def test_recv_propagates_timeout(self) -> None:
        ws = FakeWS()
        ws.recv_error = TimeoutError("no frame")
        session = transport.RawTransportSession(
            ws, self.profile, session_id="sid"
        )
        with self.assertRaises(TimeoutError):
            session.recv(timeout=0.1)

    def test_raw_transport_rejects_other_tiers(self) -> None:
        curl_profile = profiles.get_profile(
            "t1-chrome-win", profiles.default_profiles()
        )
        with self.assertRaises(ValueError):
            transport.RawTransport(curl_profile)

    def test_factory_returns_raw_and_curl(self) -> None:
        raw = transport.open_transport(self.profile)
        self.assertIsInstance(raw, transport.RawTransport)
        curl_profile = profiles.get_profile(
            "t1-chrome-win", profiles.default_profiles()
        )
        curl = transport.open_transport(curl_profile)
        self.assertIsInstance(curl, transport.CurlTransport)
        browser_profile = profiles.get_profile(
            "t2-edge-win", profiles.default_profiles()
        )
        with self.assertRaises(NotImplementedError):
            transport.open_transport(browser_profile)

    def test_factory_reports_missing_curl_cffi(self) -> None:
        curl_profile = profiles.get_profile(
            "t1-chrome-win", profiles.default_profiles()
        )
        with mock.patch(
            "profiles.profile_availability",
            return_value=(False, "curl_cffi unavailable"),
        ):
            with self.assertRaisesRegex(RuntimeError, "curl_cffi unavailable"):
                transport.open_transport(curl_profile)


class FakeCurlWS:
    def __init__(self) -> None:
        self.sent: list[tuple[str, object]] = []
        self.closed = False
        self.close_code: int | None = None
        self.close_reason: str | None = None
        self.recv_value: tuple[bytes, int] = (b"hello", 1)
        self.recv_error: Exception | None = None

    def send(self, payload, flags=None):  # noqa: ANN001
        self.sent.append((payload, flags))
        return len(payload)

    def recv(self, timeout=None):  # noqa: ANN001
        if self.recv_error is not None:
            raise self.recv_error
        return self.recv_value

    def close(self) -> None:
        self.closed = True
        if self.close_code is None:
            self.close_code = 1000
        if self.close_reason is None:
            self.close_reason = ""


class FakeCurlSession:
    def __init__(self) -> None:
        self.ws = FakeCurlWS()
        self.factory_kwargs: dict[str, object] = {}
        self.connect_kwargs: dict[str, object] = {}
        self.closed = False

    def ws_connect(self, url: str, **kwargs):  # noqa: ANN201
        self.connect_kwargs = {"url": url, **kwargs}
        return self.ws

    def close(self) -> None:
        self.closed = True


@unittest.skipUnless(
    profiles.availability()["curl_cffi"], "curl_cffi not installed"
)
class CurlTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = profiles.get_profile(
            "t1-chrome-win", profiles.default_profiles()
        )
        self.expected_impersonate = profiles.resolve_curl_impersonate(
            self.profile.tls_impersonate
        )
        self.session = FakeCurlSession()

    def _transport(self, **kwargs) -> transport.CurlTransport:
        kwargs.setdefault("ua_resolver", lambda _preset: "Resolved UA")

        def session_factory(**factory_kwargs):
            self.session.factory_kwargs.update(factory_kwargs)
            return self.session

        kwargs.setdefault("session_factory", session_factory)
        return transport.CurlTransport(
            self.profile,
            url="ws://127.0.0.1:9999",
            session_id="session-curl",
            **kwargs,
        )

    def test_open_passes_identity_and_impersonation(self) -> None:
        with self._transport(
            proxy="http://proxy.local:8080"
        ).open() as session:
            self.assertEqual(
                self.session.factory_kwargs["impersonate"],
                self.expected_impersonate,
            )
            self.assertFalse(self.session.factory_kwargs["trust_env"])
            self.assertEqual(
                self.session.factory_kwargs["proxy"],
                "http://proxy.local:8080",
            )
            connect = self.session.connect_kwargs
            self.assertEqual(connect["url"], "ws://127.0.0.1:9999")
            headers = connect["headers"]
            self.assertEqual(headers["Origin"], self.profile.origin)
            self.assertEqual(
                headers["Accept-Language"],
                self.profile.extra_headers["Accept-Language"],
            )
            self.assertNotIn("User-Agent", headers)
            self.assertEqual(
                connect["timeout"], config.WS_OPEN_TIMEOUT
            )
            self.assertEqual(session.user_agent, "Resolved UA")
            self.assertEqual(
                session.build_auth_frame(),
                monterosa.build_auth_frame(
                    "session-curl",
                    "Resolved UA",
                    self.profile.enmasse_client,
                    self.profile.lvis_client,
                ),
            )
        self.assertTrue(self.session.ws.closed)
        self.assertTrue(self.session.closed)
        self.assertEqual(session.close_code, 1000)

    def test_proxy_is_omitted_when_direct(self) -> None:
        with self._transport().open():
            self.assertNotIn("proxy", self.session.factory_kwargs)

    def test_send_uses_text_frame(self) -> None:
        with self._transport().open() as session:
            session.send("frame")
        payload, flags = self.session.ws.sent[0]
        self.assertEqual(payload, "frame")
        self.assertEqual(flags, transport.CurlWsFlag.TEXT)

    def test_recv_decodes_text_and_maps_timeout(self) -> None:
        with self._transport().open() as session:
            self.assertEqual(session.recv(timeout=1), "hello")
            self.session.ws.recv_error = transport.CurlWebSocketTimeout(
                "no frame"
            )
            with self.assertRaises(TimeoutError):
                session.recv(timeout=0.1)

    def test_close_code_is_logged_after_server_close(self) -> None:
        self.session.ws.close_code = 1008
        self.session.ws.close_reason = "bad vote frame"
        with self._transport().open() as session:
            pass
        self.assertEqual(session.close_code, 1008)
        self.assertEqual(session.close_reason, "bad vote frame")

    def test_curl_transport_rejects_other_tiers(self) -> None:
        raw_profile = profiles.get_profile(
            "t0-chrome-win", profiles.default_profiles()
        )
        with self.assertRaises(ValueError):
            transport.CurlTransport(raw_profile)

    def test_preset_fallback_keeps_browser_family(self) -> None:
        self.assertEqual(
            profiles.resolve_curl_impersonate("chrome999"),
            profiles.resolve_curl_impersonate("chrome"),
        )
        with self.assertRaises(ValueError):
            profiles.resolve_curl_impersonate("netscape42")


@unittest.skipUnless(
    profiles.availability()["curl_cffi"], "curl_cffi not installed"
)
class CurlTransportLocalServerTests(unittest.TestCase):
    """A real curl_cffi handshake against a loopback WebSocket server."""

    def test_handshake_ua_matches_auth_frame(self) -> None:
        profile = profiles.get_profile(
            "t1-chrome-win", profiles.default_profiles()
        )
        captured: dict[str, str] = {}
        received: list[object] = []
        message_event = threading.Event()

        def process_request(_connection, request):
            captured.update(
                {
                    key.lower(): value
                    for key, value in request.headers.items()
                }
            )
            return None

        def handler(ws):
            try:
                received.append(ws.recv(timeout=5))
                message_event.set()
                ws.send("authok")
            finally:
                ws.close()

        server = serve(
            handler,
            "127.0.0.1",
            0,
            process_request=process_request,
        )
        port = server.socket.getsockname()[1]
        thread = threading.Thread(
            target=server.serve_forever, daemon=True
        )
        thread.start()

        expected_ua = transport.resolve_preset_user_agent(
            profiles.resolve_curl_impersonate(profile.tls_impersonate)
        )
        try:
            with transport.CurlTransport(
                profile,
                url=f"ws://127.0.0.1:{port}/ws",
            ).open() as session:
                self.assertEqual(session.user_agent, expected_ua)
                self.assertEqual(captured.get("user-agent"), expected_ua)
                self.assertEqual(
                    captured.get("origin"), profile.origin
                )
                self.assertEqual(
                    captured.get("accept-language"),
                    profile.extra_headers["Accept-Language"],
                )
                auth_frame = session.build_auth_frame()
                self.assertIn(
                    "Mozilla%2F5.0", auth_frame
                )
                session.send(auth_frame)
                self.assertTrue(message_event.wait(5))
                self.assertIsInstance(received[0], str)
                self.assertEqual(received[0], auth_frame)
                self.assertEqual(session.recv(timeout=5), "authok")
        finally:
            server.shutdown()
            thread.join(timeout=5)


class ConnectWsTests(unittest.TestCase):
    @mock.patch("monterosa.connect")
    def test_explicit_identity_kwargs(self, connect_mock: mock.Mock) -> None:
        monterosa.connect_ws(
            origin="",
            user_agent_header="Test UA",
            additional_headers={"Accept-Language": "en-GB"},
            proxy=None,
        )
        args, kwargs = connect_mock.call_args
        self.assertEqual(args[0], config.WS_URL)
        self.assertNotIn("origin", kwargs)
        self.assertEqual(kwargs["user_agent_header"], "Test UA")
        self.assertEqual(
            kwargs["additional_headers"], {"Accept-Language": "en-GB"}
        )
        self.assertIsNone(kwargs["proxy"])

    @mock.patch("monterosa.connect")
    def test_defaults_preserve_old_behaviour(
        self, connect_mock: mock.Mock
    ) -> None:
        monterosa.connect_ws()
        _args, kwargs = connect_mock.call_args
        self.assertEqual(kwargs["origin"], config.WS_ORIGIN)
        self.assertNotIn("user_agent_header", kwargs)
        self.assertNotIn("additional_headers", kwargs)
        self.assertNotIn("proxy", kwargs)


class HandshakeHeaderTests(unittest.TestCase):
    def _capture_headers(
        self, profile: profiles.ClientProfile
    ) -> dict[str, str]:
        captured: dict[str, str] = {}

        def process_request(_connection, request):
            captured.update(
                {
                    key.lower(): value
                    for key, value in request.headers.items()
                }
            )
            return None

        def handler(ws):
            ws.close()

        server = serve(
            handler,
            "127.0.0.1",
            0,
            process_request=process_request,
        )
        port = server.socket.getsockname()[1]
        thread = threading.Thread(
            target=server.serve_forever, daemon=True
        )
        thread.start()
        try:
            with transport.RawTransport(
                profile,
                url=f"ws://127.0.0.1:{port}",
                proxy=None,
            ).open():
                pass
        finally:
            server.shutdown()
            thread.join(timeout=5)
        return captured

    def test_local_server_sees_profile_headers(self) -> None:
        profile = profiles.get_profile(
            "t0-chrome-win", profiles.default_profiles()
        )
        captured = self._capture_headers(profile)
        self.assertEqual(captured.get("user-agent"), profile.ua)
        self.assertEqual(captured.get("origin"), profile.origin)
        self.assertEqual(
            captured.get("accept-language"),
            profile.extra_headers["Accept-Language"],
        )
        self.assertEqual(
            captured.get("cache-control"), "no-cache"
        )
        self.assertEqual(captured.get("pragma"), "no-cache")

    def test_baseline_keeps_python_handshake_ua(self) -> None:
        profile = profiles.baseline_profile()
        captured = self._capture_headers(profile)
        self.assertTrue(
            captured.get("user-agent", "").startswith("Python/"),
            captured.get("user-agent"),
        )
        self.assertEqual(captured.get("origin"), profile.origin)


class ProxyPoolTests(unittest.TestCase):
    def _entry(self, line: str) -> transport.ProxyEntry:
        entry = transport.parse_proxy_line(line)
        assert entry is not None
        return entry

    def test_parse_supported_formats(self) -> None:
        http_auth = self._entry(
            "http://user:secret@proxy-a.example:8080"
        )
        self.assertEqual(http_auth.scheme, "http")
        self.assertEqual(http_auth.label, "proxy-a.example:8080")
        self.assertEqual(http_auth.username, "user")
        self.assertEqual(http_auth.password, "secret")
        self.assertTrue(http_auth.has_auth)

        https = self._entry("https://proxy-b.example:443")
        self.assertEqual(https.scheme, "https")
        self.assertFalse(https.has_auth)

        socks = self._entry("socks5://u:p@proxy-c.example:1080")
        self.assertEqual(socks.scheme, "socks5")
        self.assertEqual(socks.label, "proxy-c.example:1080")

        socksh = self._entry("socks5h://proxy-d.example:1080")
        self.assertEqual(socksh.scheme, "socks5h")

        default_http = self._entry("proxy-e.example:3128")
        self.assertEqual(default_http.scheme, "http")
        self.assertEqual(
            default_http.url, "http://proxy-e.example:3128"
        )

        auth_no_scheme = self._entry(
            "user:pass@proxy-f.example:8000"
        )
        self.assertEqual(auth_no_scheme.scheme, "http")
        self.assertEqual(
            auth_no_scheme.url,
            "http://user:pass@proxy-f.example:8000",
        )

        four_part = self._entry(
            "proxy-g.example:8081:user:secret"
        )
        self.assertEqual(four_part.scheme, "http")
        self.assertEqual(four_part.label, "proxy-g.example:8081")
        self.assertEqual(
            four_part.url,
            "http://user:secret@proxy-g.example:8081",
        )

    def test_comments_and_blanks_are_skipped(self) -> None:
        content = (
            "# local proxies\n"
            "\n"
            "; another comment\n"
            "http://proxy-a.example:8080\n"
            "   \n"
            "socks5://proxy-b.example:1080\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proxies.txt"
            path.write_text(content, encoding="utf-8")
            pool = transport.ProxyPool.from_file(
                path, mode="per_attempt"
            )
        self.assertEqual(
            pool.labels(),
            ["proxy-a.example:8080", "proxy-b.example:1080"],
        )

    def test_missing_and_empty_files_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.txt"
            with self.assertRaisesRegex(
                ValueError, "Không tìm thấy file proxy"
            ):
                transport.ProxyPool.from_file(
                    missing, mode="per_attempt"
                )
            # direct mode must keep working without a proxy file.
            direct = transport.ProxyPool.from_file(
                missing, mode="direct"
            )
            self.assertEqual(direct.mode, "direct")
            self.assertEqual(direct.entries, [])

            empty = Path(tmp) / "empty.txt"
            empty.write_text("# nothing here\n\n", encoding="utf-8")
            with self.assertRaisesRegex(
                ValueError, "không có proxy hợp lệ"
            ):
                transport.ProxyPool.from_file(
                    empty, mode="per_profile"
                )

    def test_parse_errors_do_not_echo_credentials(self) -> None:
        cases = [
            "ftp://user:secret@proxy.example:21",
            "http://user:secret@proxy.example",
            "socks4://user:secret@proxy.example:1080",
            "http://:secret@proxy.example:8080",
        ]
        for index, line in enumerate(cases, start=1):
            with self.subTest(line=index):
                with self.assertRaises(ValueError) as ctx:
                    transport.parse_proxy_line(line, index)
                message = str(ctx.exception)
                self.assertNotIn("secret", message)
                self.assertIn("proxies dòng", message)

    def test_selection_modes_are_deterministic(self) -> None:
        entries = [
            self._entry("http://proxy-a.example:8080"),
            self._entry("http://proxy-b.example:8080"),
        ]
        per_attempt = transport.ProxyPool(
            entries, mode="per_attempt"
        )
        self.assertEqual(
            [
                per_attempt.select(attempt_index=index).label
                for index in (1, 2, 3, 4)
            ],
            [
                "proxy-a.example:8080",
                "proxy-b.example:8080",
                "proxy-a.example:8080",
                "proxy-b.example:8080",
            ],
        )
        per_profile = transport.ProxyPool(
            entries, mode="per_profile"
        )
        self.assertEqual(
            [
                per_profile.select(
                    attempt_index=99, profile_index=index
                ).label
                for index in (0, 1, 2)
            ],
            [
                "proxy-a.example:8080",
                "proxy-b.example:8080",
                "proxy-a.example:8080",
            ],
        )
        direct = transport.ProxyPool([], mode="direct")
        self.assertIsNone(direct.select(attempt_index=1))
        with self.assertRaises(ValueError):
            transport.ProxyPool(entries, mode="random")
        with self.assertRaises(ValueError):
            transport.ProxyPool([], mode="per_attempt")

    def test_labels_and_public_metadata_are_redacted(self) -> None:
        entry = self._entry(
            "http://user:secret@proxy.example:8080"
        )
        self.assertEqual(
            entry.public(),
            {
                "label": "proxy.example:8080",
                "scheme": "http",
                "has_auth": True,
            },
        )
        self.assertNotIn("secret", repr(entry))
        self.assertNotIn("user", repr(entry))
        pool = transport.ProxyPool([entry], mode="per_attempt")
        self.assertEqual(pool.labels(), ["proxy.example:8080"])
        self.assertNotIn("secret", json.dumps(pool.public_entries()))
        self.assertEqual(
            pool.redact(
                "failed http://user:secret@proxy.example:8080"
            ),
            "failed ***",
        )

    def test_check_reports_failure_without_credentials(self) -> None:
        entry = self._entry(
            "http://user:secret@proxy.example:8080"
        )
        pool = transport.ProxyPool([entry], mode="per_attempt")
        with mock.patch(
            "transport.socket.create_connection",
            side_effect=OSError(
                "boom http://user:secret@proxy.example:8080"
            ),
        ):
            results = pool.check(timeout=0.1)
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["ok"])
        self.assertEqual(
            results[0]["label"], "proxy.example:8080"
        )
        self.assertNotIn("secret", json.dumps(results))


if __name__ == "__main__":
    unittest.main()
