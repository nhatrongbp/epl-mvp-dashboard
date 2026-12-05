"""Optional Microsoft Edge helpers (CDP).

This is deliberately not required for the main workflow.  It lets a tester
attach to a dedicated debug Edge window and map an open MOTM iframe back to its
eventId.  The normal polling data comes from the public API/WebSocket.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import requests
from websockets.sync.client import connect

import config


EDGE_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"
    ),
)


def find_edge_binary() -> str | None:
    for candidate in EDGE_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def debug_version(port: int = config.EDGE_DEBUG_PORT) -> dict | None:
    try:
        response = requests.get(
            f"http://127.0.0.1:{port}/json/version", timeout=1.5
        )
        if response.ok:
            return response.json()
    except requests.RequestException:
        pass
    return None


def launch_edge(
    port: int = config.EDGE_DEBUG_PORT,
    profile_dir: Path = config.EDGE_PROFILE_DIR,
    open_url: str | None = None,
) -> dict:
    existing = debug_version(port)
    if existing:
        if open_url:
            open_new_tab(port, open_url)
        return {
            "ok": True,
            "already_running": True,
            "port": port,
            "version": existing,
        }
    binary = find_edge_binary()
    if not binary:
        return {
            "ok": False,
            "error": "Không tìm thấy msedge.exe. Kiểm tra cài đặt Microsoft Edge.",
        }
    profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        binary,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1400,1000",
        "about:blank",
    ]
    try:
        process = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    except OSError as exc:
        return {"ok": False, "error": f"Không mở được Edge: {exc}"}

    deadline = time.monotonic() + config.EDGE_LAUNCH_TIMEOUT
    version = None
    while time.monotonic() < deadline:
        version = debug_version(port)
        if version:
            break
        time.sleep(0.3)
    if not version:
        return {
            "ok": False,
            "error": (
                "Edge đã mở nhưng chưa thấy debug port "
                f"{port}. Kiểm tra cửa sổ Edge mới."
            ),
            "pid": process.pid,
        }
    if open_url:
        open_new_tab(port, open_url)
    return {
        "ok": True,
        "already_running": False,
        "port": port,
        "pid": process.pid,
        "version": version,
    }


def _cdp_call(
    ws_url: str,
    method: str,
    params: dict | None = None,
    timeout: float = 3.0,
    command_id: int = 1001,
):
    with connect(
        ws_url,
        open_timeout=2,
        close_timeout=1,
        max_size=2 * 1024 * 1024,
    ) as ws:
        ws.send(
            json.dumps(
                {
                    "id": command_id,
                    "method": method,
                    "params": params or {},
                }
            )
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = max(0.05, deadline - time.monotonic())
            try:
                raw = ws.recv(timeout=remaining)
            except TimeoutError:
                break
            try:
                message = json.loads(raw)
            except (ValueError, TypeError):
                continue
            if message.get("id") != command_id:
                continue
            if "error" in message:
                raise RuntimeError(str(message["error"]))
            return message.get("result") or {}
    return {}


def open_new_tab(port: int, url: str) -> bool:
    # Use the browser-level CDP endpoint. The /json/new HTTP endpoint is
    # inconsistent across Edge/Chromium versions.
    version = debug_version(port) or {}
    browser_ws = version.get("webSocketDebuggerUrl")
    if browser_ws:
        try:
            result = _cdp_call(
                browser_ws,
                "Target.createTarget",
                {"url": url, "newWindow": False},
                timeout=4,
            )
            if result.get("targetId"):
                return True
        except Exception:  # noqa: BLE001 - fall through to HTTP
            pass
    # Fallback for older builds.
    for method in ("put", "get"):
        try:
            response = getattr(requests, method)(
                f"http://127.0.0.1:{port}/json/new?url={quote(url, safe='')}",
                timeout=3,
            )
            if response.ok:
                return True
        except requests.RequestException:
            continue
    return False


def _parse_widget_url(url: str) -> tuple[str | None, str | None]:
    try:
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        project_id = (query.get("p") or [None])[0]
        event_id = (query.get("e") or [None])[0]
        return project_id, event_id
    except Exception:  # noqa: BLE001
        return None, None


def _cdp_eval(ws_url: str, expression: str, timeout: float = 2.0) -> object:
    result = _cdp_call(
        ws_url,
        "Runtime.evaluate",
        {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": False,
        },
        timeout=timeout,
    )
    if "exceptionDetails" in result:
        raise RuntimeError(str(result["exceptionDetails"]))
    return (result.get("result") or {}).get("value")


def scan_tabs(port: int = config.EDGE_DEBUG_PORT) -> dict:
    version = debug_version(port)
    if not version:
        return {
            "ok": False,
            "error": (
                f"Edge chưa mở remote debugging trên port {port}. "
                "Dùng nút 'Mở Edge test' hoặc tự khởi động Edge với "
                "--remote-debugging-port."
            ),
            "tabs": [],
        }
    try:
        response = requests.get(
            f"http://127.0.0.1:{port}/json/list", timeout=3
        )
        response.raise_for_status()
        targets = response.json()
    except requests.RequestException as exc:
        return {"ok": False, "error": f"Không đọc được tab: {exc}", "tabs": []}

    tabs = []
    for target in targets:
        if target.get("type") != "page":
            continue
        url = target.get("url") or ""
        if not url or url.startswith("devtools://"):
            continue
        ws_url = target.get("webSocketDebuggerUrl")
        iframe_srcs: list[str] = []
        error = None
        if ws_url:
            try:
                value = _cdp_eval(
                    ws_url,
                    "Array.from(document.querySelectorAll('iframe'))"
                    ".map(function(f){return f.src})",
                    timeout=config.EDGE_SCAN_TIMEOUT,
                )
                if isinstance(value, list):
                    iframe_srcs = [str(item) for item in value if item]
            except Exception as exc:  # noqa: BLE001
                error = f"{type(exc).__name__}: {exc}"

        project_id = None
        event_id = None
        if "apps.monterosa.cloud" in url:
            project_id, event_id = _parse_widget_url(url)
        for src in iframe_srcs:
            if "apps.monterosa.cloud" not in src:
                continue
            src_project, src_event = _parse_widget_url(src)
            project_id = project_id or src_project
            event_id = event_id or src_event
        if event_id or "premierleague.com/en/man-of-the-match" in url:
            tabs.append(
                {
                    "title": target.get("title") or "",
                    "url": url,
                    "event_id": event_id,
                    "project_id": project_id,
                    "iframes": iframe_srcs,
                    "error": error,
                }
            )
    return {"ok": True, "tabs": tabs, "version": version}
