"""Background WebSocket monitors: one anonymous subscription per event."""

from __future__ import annotations

import threading
import time

import monterosa
from state import ToolState


class EventMonitor(threading.Thread):
    def __init__(self, event_id: str, store: ToolState) -> None:
        super().__init__(daemon=True, name=f"motm-monitor-{event_id[:8]}")
        self.event_id = event_id
        self.store = store
        self.stop_event = threading.Event()
        self._ws = None

    def stop(self) -> None:
        self.stop_event.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001 - shutdown best effort
                pass

    def run(self) -> None:
        backoff = 1.0
        while not self.stop_event.is_set():
            try:
                self.store.set_monitor_status(self.event_id, "connecting")
                with monterosa.connect_ws() as ws:
                    self._ws = ws
                    monterosa.subscribe(ws, self.event_id)
                    self.store.set_monitor_status(self.event_id, "connected")
                    backoff = 1.0
                    while not self.stop_event.is_set():
                        try:
                            raw = ws.recv(timeout=5)
                        except TimeoutError:
                            continue
                        if isinstance(raw, bytes):
                            raw = raw.decode("utf-8", errors="replace")
                        raw = str(raw)
                        self._handle(raw)
            except Exception as exc:  # noqa: BLE001 - reconnect loop
                if self.stop_event.is_set():
                    break
                self.store.set_monitor_status(
                    self.event_id, "error", f"{type(exc).__name__}: {exc}"
                )
                self.stop_event.wait(backoff)
                backoff = min(backoff * 2, 15.0)
            finally:
                self._ws = None

    def _handle(self, raw: str) -> None:
        self.store.note_frame(self.event_id)
        for part in monterosa.split_frames(raw):
            create = monterosa.parse_create_frame(part)
            if create:
                self.store.apply_create(self.event_id, create)
            meta = monterosa.parse_poll_frame(part)
            if meta:
                self.store.apply_poll_meta(self.event_id, meta)
            feedback = monterosa.parse_feedback_frame(part)
            if feedback:
                self.store.apply_feedback(self.event_id, feedback)


class MonitorManager:
    def __init__(self, store: ToolState) -> None:
        self.store = store
        self.lock = threading.Lock()
        self.monitors: dict[str, EventMonitor] = {}

    def ensure(self, event_id: str) -> EventMonitor:
        with self.lock:
            existing = self.monitors.get(event_id)
            if existing and existing.is_alive():
                return existing
            monitor = EventMonitor(event_id, self.store)
            self.monitors[event_id] = monitor
            monitor.start()
            return monitor

    def stop(self, event_id: str) -> None:
        with self.lock:
            monitor = self.monitors.pop(event_id, None)
        if monitor:
            monitor.stop()

    def stop_all(self) -> None:
        with self.lock:
            monitors = list(self.monitors.values())
            self.monitors.clear()
        for monitor in monitors:
            monitor.stop()
