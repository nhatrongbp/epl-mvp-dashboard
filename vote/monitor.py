"""Background WebSocket monitors: one anonymous subscription per event."""

from __future__ import annotations

import threading
import time

import config
import monitor_presence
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
        handled = False
        for part in monterosa.split_frames(raw):
            create = monterosa.parse_create_frame(part)
            if create:
                self.store.apply_create(self.event_id, create)
                handled = True
            meta = monterosa.parse_poll_frame(part)
            if meta:
                self.store.apply_poll_meta(self.event_id, meta)
                handled = True
            feedback = monterosa.parse_feedback_frame(part)
            if feedback:
                self.store.apply_feedback(self.event_id, feedback)
                handled = True
        # Only data frames count as "last frame"; protocol pings/keepalives
        # must not make a stale event look live in the UI.
        if handled:
            self.store.note_frame(self.event_id)


class MonitorManager:
    def __init__(self, store: ToolState) -> None:
        self.store = store
        self.lock = threading.Lock()
        self.monitors: dict[str, EventMonitor] = {}
        self._supervisor: threading.Thread | None = None
        monitor_presence.set_stop_callback(
            lambda: self.stop_all("không có Vote Tool nào đang mở")
        )

    def ensure(self, event_id: str) -> EventMonitor | None:
        if not self.store.monitors_are_enabled():
            self.store.set_monitor_status(
                event_id, "disabled", "monitor realtime đang tắt"
            )
            return None
        with self.lock:
            existing = self.monitors.get(event_id)
            if existing and existing.is_alive():
                return existing
            # Drop finished entries so a reconnect does not count against the
            # cap, then refuse new work instead of unbounded thread growth.
            for key in [
                key
                for key, monitor in self.monitors.items()
                if not monitor.is_alive()
            ]:
                self.monitors.pop(key, None)
            if len(self.monitors) >= config.MAX_MONITORS:
                self.store.set_monitor_status(
                    event_id,
                    "capped",
                    f"đã đạt giới hạn {config.MAX_MONITORS} monitor",
                )
                return None
            monitor = EventMonitor(event_id, self.store)
            self.monitors[event_id] = monitor
            monitor.start()
            return monitor

    def prune(self, keep: set[str], known: set[str]) -> None:
        """Stop monitors for known events that are no longer live."""
        with self.lock:
            stale = [
                event_id
                for event_id in self.monitors
                if event_id in known and event_id not in keep
            ]
        for event_id in stale:
            self.stop(event_id, "event đã đóng / không còn poll live")

    def stop(self, event_id: str, reason: str = "đã dừng theo dõi") -> None:
        with self.lock:
            monitor = self.monitors.pop(event_id, None)
        if monitor:
            monitor.stop()
            self.store.set_monitor_status(event_id, "stopped", reason)

    def stop_all(self, reason: str = "đã dừng theo dõi") -> None:
        with self.lock:
            monitors = list(self.monitors.items())
            self.monitors.clear()
        for event_id, monitor in monitors:
            monitor.stop()
            self.store.set_monitor_status(event_id, "stopped", reason)

    def start_supervisor(self) -> None:
        with self.lock:
            if self._supervisor and self._supervisor.is_alive():
                return
            self._supervisor = threading.Thread(
                target=self._supervise,
                args=(max(5.0, config.MONITOR_SYNC_SECONDS),),
                daemon=True,
                name="motm-monitor-supervisor",
            )
            self._supervisor.start()

    def _supervise(self, interval: float) -> None:
        while True:
            time.sleep(interval)
            try:
                if not monitor_presence.has_active_pages():
                    self.stop_all("không có Vote Tool nào đang mở")
                    continue
                self.store.sync_monitors()
            except Exception:  # noqa: BLE001 - supervisor must keep running
                pass
