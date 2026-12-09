"""Shared in-process state for the Streamlit app and background workers."""

from __future__ import annotations

import copy
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import config
import discovery
import monitor_presence
import monterosa
from utils import now_ts


class ToolState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.polls: dict[str, dict] = {}
        self.monitor_status: dict[str, dict] = {}
        self.last_scan: dict | None = None
        self.scan_errors: list[str] = []
        # Last successful "fresh-session vote was counted" run, per poll.
        # A 0-delta A/B result is only called FIXED when a compatible baseline
        # exists on the same poll and vote-frame format.
        self.vulnerable_baselines: dict[str, dict] = {}
        self.job = None
        self.monitors_enabled = True
        self._monitor_manager = None

    # ------------------------------------------------------------------
    # Poll storage
    # ------------------------------------------------------------------

    @staticmethod
    def key(event_id: str, poll_id: int | str) -> str:
        return f"{event_id}:{poll_id}"

    def _refresh_poll(self, poll: dict) -> None:
        discovery.finalise_poll(poll)

    def merge_discovered(self, polls: list[dict], meta: dict | None = None) -> None:
        """Merge a discovery/scan result without regressing live counts."""
        with self.lock:
            for incoming in polls:
                poll_id = incoming.get("poll_id")
                event_id = incoming.get("event_id")
                if poll_id is None or not event_id:
                    continue
                key = self.key(event_id, poll_id)
                existing = self.polls.get(key)
                incoming = copy.deepcopy(incoming)
                if existing is None:
                    self._refresh_poll(incoming)
                    self.polls[key] = incoming
                    continue

                incoming_source = (incoming.get("counts") or {}).get("source")
                existing_source = (existing.get("counts") or {}).get("source")
                existing_live_ts = int(
                    (existing.get("live") or {}).get("updated_at") or 0
                )
                incoming_live_ts = int(
                    (incoming.get("live") or {}).get("updated_at") or 0
                )
                keep_existing_counts = (
                    existing_source == "live"
                    and (
                        incoming_source != "live"
                        or existing_live_ts >= incoming_live_ts
                    )
                )
                # Merge metadata first, but never let a history scan erase a
                # newer live snapshot.
                merged = copy.deepcopy(existing)
                for field in (
                    "event_name",
                    "opta_id",
                    "question",
                    "team_a",
                    "team_b",
                    "start_at",
                    "end_at",
                    "duration",
                    "extra_time",
                    "element_uuid",
                    "element_index",
                    "requires_validated_user",
                    "max_votes_per_user",
                    "history_counts",
                    "live",
                    "source",
                ):
                    if incoming.get(field) is not None:
                        merged[field] = incoming[field]
                if incoming.get("options") and (
                    len(incoming["options"]) >= len(merged.get("options") or [])
                    or not merged.get("options")
                ):
                    merged["options"] = incoming["options"]
                if keep_existing_counts:
                    merged["counts"] = existing.get("counts")
                    merged["live"] = existing.get("live")
                    merged["source"] = existing.get("source")
                    merged["status"] = existing.get("status")
                    merged["status_extra_until"] = existing.get(
                        "status_extra_until"
                    )
                    merged["seconds_left"] = existing.get("seconds_left")
                self._refresh_poll(merged)
                self.polls[key] = merged
            if meta:
                self.last_scan = dict(meta)
            self.scan_errors = list((meta or {}).get("errors") or [])

    def apply_create(self, event_id: str, create: dict) -> None:
        poll_id = create.get("poll_id")
        if poll_id is None:
            return
        with self.lock:
            key = self.key(event_id, poll_id)
            poll = self.polls.get(key)
            if poll is None:
                poll = {
                    "event_id": event_id,
                    "event_name": event_id,
                    "opta_id": None,
                    "poll_id": int(poll_id),
                    "element_uuid": create.get("element_uuid"),
                    "element_index": 1,
                    "timeline_index": None,
                    "question": create.get("question") or "",
                    "options": create.get("options") or [],
                    "team_a": create.get("team_a"),
                    "team_b": create.get("team_b"),
                    "start_at": None,
                    "end_at": None,
                    "duration": create.get("duration"),
                    "extra_time": 120,
                    "requires_validated_user": create.get(
                        "requires_validated_user", False
                    ),
                    "max_votes_per_user": create.get("max_votes_per_user"),
                    "history_counts": None,
                    "live": None,
                    "source": "live",
                    "raw_frames": [],
                }
                self.polls[key] = poll
            if create.get("options"):
                poll["options"] = create["options"]
            if create.get("question"):
                poll["question"] = create["question"]
            poll["element_uuid"] = (
                create.get("element_uuid") or poll.get("element_uuid")
            )
            poll["team_a"] = create.get("team_a") or poll.get("team_a")
            poll["team_b"] = create.get("team_b") or poll.get("team_b")
            poll["requires_validated_user"] = bool(
                create.get("requires_validated_user")
            )
            poll["max_votes_per_user"] = (
                create.get("max_votes_per_user")
                or poll.get("max_votes_per_user")
            )
            poll["create_revision"] = create.get("element_revision")
            if create.get("duration") and not poll.get("duration"):
                poll["duration"] = create.get("duration")
            poll["last_frame_at"] = now_ts()
            poll["raw_frames"] = (
                (poll.get("raw_frames") or []) + [create.get("raw_frame", "")]
            )[-40:]
            self._refresh_poll(poll)

    def apply_poll_meta(self, event_id: str, meta: dict) -> None:
        poll_id = meta.get("poll_id")
        if poll_id is None:
            return
        with self.lock:
            key = self.key(event_id, poll_id)
            poll = self.polls.get(key)
            if poll is None:
                poll = {
                    "event_id": event_id,
                    "event_name": event_id,
                    "opta_id": None,
                    "poll_id": int(poll_id),
                    "element_uuid": meta.get("element_uuid"),
                    "element_index": 1,
                    "timeline_index": None,
                    "question": "",
                    "options": [],
                    "team_a": None,
                    "team_b": None,
                    "start_at": meta.get("start_at"),
                    "end_at": None,
                    "duration": meta.get("duration"),
                    "extra_time": 120,
                    "requires_validated_user": False,
                    "max_votes_per_user": None,
                    "history_counts": None,
                    "live": None,
                    "source": "live",
                    "raw_frames": [],
                }
                self.polls[key] = poll
            if meta.get("start_at"):
                poll["start_at"] = meta["start_at"]
            if meta.get("duration"):
                poll["duration"] = meta["duration"]
                if poll.get("start_at"):
                    poll["end_at"] = poll["start_at"] + poll["duration"]
            poll["element_uuid"] = (
                meta.get("element_uuid") or poll.get("element_uuid")
            )
            poll["poll_revision"] = meta.get("revision")
            poll["last_frame_at"] = now_ts()
            poll["raw_frames"] = (
                (poll.get("raw_frames") or []) + [meta.get("raw_frame", "")]
            )[-40:]
            self._refresh_poll(poll)

    def apply_feedback(self, event_id: str, feedback: dict) -> None:
        poll_id = feedback.get("poll_id")
        if poll_id is None:
            return
        with self.lock:
            key = self.key(event_id, poll_id)
            poll = self.polls.get(key)
            if poll is None:
                poll = {
                    "event_id": event_id,
                    "event_name": event_id,
                    "opta_id": None,
                    "poll_id": int(poll_id),
                    "element_uuid": None,
                    "element_index": 1,
                    "timeline_index": None,
                    "question": "",
                    "options": [],
                    "team_a": None,
                    "team_b": None,
                    "start_at": None,
                    "end_at": None,
                    "duration": None,
                    "extra_time": 120,
                    "requires_validated_user": False,
                    "max_votes_per_user": None,
                    "history_counts": None,
                    "live": None,
                    "source": "live",
                    "raw_frames": [],
                }
                self.polls[key] = poll
            current_live = poll.get("live") or {}
            incoming_revision = feedback.get("revision")
            current_revision = current_live.get("revision")
            if (
                current_revision is not None
                and incoming_revision is not None
                and int(incoming_revision) < int(current_revision)
            ):
                return
            votes = list(feedback.get("votes") or [])
            total = int(feedback.get("total") or sum(votes))
            poll["live"] = {
                "votes": votes,
                "voters": int(feedback.get("voters") or total),
                "total": total,
                "percentages": [
                    (round(vote * 100.0 / total, 1) if total else 0.0)
                    for vote in votes
                ],
                "revision": feedback.get("revision"),
                "updated_at": now_ts(),
                "source": feedback.get("source") or "live",
            }
            poll["source"] = "live"
            poll["last_frame_at"] = now_ts()
            poll["raw_frames"] = (
                (poll.get("raw_frames") or []) + [feedback.get("raw_frame", "")]
            )[-40:]
            self._refresh_poll(poll)

    def add_poll(self, poll: dict) -> str:
        with self.lock:
            poll = copy.deepcopy(poll)
            self._refresh_poll(poll)
            key = self.key(poll["event_id"], poll["poll_id"])
            self.polls[key] = poll
            return key

    # ------------------------------------------------------------------
    # Snapshots / lookup
    # ------------------------------------------------------------------

    def snapshot_polls(self, include_raw_frames: bool = False) -> list[dict]:
        """Copy the polls for UI rendering.

        ``raw_frames`` is kept in the store for debugging but is deliberately
        omitted by default: creating full WebSocket payloads again on every
        2s UI tick was the most expensive part of the snapshot.
        """
        with self.lock:
            if include_raw_frames:
                polls = copy.deepcopy(list(self.polls.values()))
            else:
                polls = [
                    {
                        key: copy.deepcopy(value)
                        for key, value in poll.items()
                        if key != "raw_frames"
                    }
                    for poll in self.polls.values()
                ]
        return sorted(
            polls,
            key=lambda poll: (
                {"open": 0, "extra": 1, "scheduled": 2, "closed": 3}.get(
                    poll.get("status"), 4
                ),
                -(poll.get("start_at") or 0),
            ),
        )

    def get_poll(self, key: str) -> dict | None:
        with self.lock:
            poll = self.polls.get(key)
            return copy.deepcopy(poll) if poll else None

    def get_by_event(self, event_id: str) -> list[dict]:
        with self.lock:
            return [
                copy.deepcopy(poll)
                for poll in self.polls.values()
                if poll.get("event_id") == event_id
            ]

    def set_last_scan(self, meta: dict) -> None:
        with self.lock:
            self.last_scan = dict(meta)
            self.scan_errors = list(meta.get("errors") or [])

    # ------------------------------------------------------------------
    # Vulnerable baselines (for meaningful FIXED verdicts)
    # ------------------------------------------------------------------

    def record_vulnerable_baseline(
        self,
        event_id: str,
        poll_id: int | str,
        option_index: int,
        frame_format: str,
        detail: str = "",
    ) -> dict:
        with self.lock:
            baseline = {
                "event_id": event_id,
                "poll_id": int(poll_id),
                "option_index": int(option_index),
                "frame_format": frame_format,
                "at": now_ts(),
                "detail": detail,
            }
            self.vulnerable_baselines[self.key(event_id, poll_id)] = baseline
            return copy.deepcopy(baseline)

    def get_vulnerable_baseline(
        self, event_id: str, poll_id: int | str
    ) -> dict | None:
        with self.lock:
            baseline = self.vulnerable_baselines.get(
                self.key(event_id, poll_id)
            )
            return copy.deepcopy(baseline) if baseline else None

    # ------------------------------------------------------------------
    # Monitors
    # ------------------------------------------------------------------

    def monitor_manager(self):
        with self.lock:
            if self._monitor_manager is None:
                from monitor import MonitorManager

                self._monitor_manager = MonitorManager(self)
                self._monitor_manager.start_supervisor()
            return self._monitor_manager

    def monitors_are_enabled(self) -> bool:
        with self.lock:
            return self.monitors_enabled

    def set_monitors_enabled(self, enabled: bool) -> None:
        """Globally enable/disable background event monitors.

        Disabling stops only event monitors; an already-running vote job keeps
        its own observer and vote sockets.
        """
        enabled = bool(enabled)
        with self.lock:
            self.monitors_enabled = enabled
            manager = self._monitor_manager
        if not enabled:
            if manager is not None:
                manager.stop_all()
            return
        self.sync_monitors()

    def ensure_monitor(self, event_id: str) -> None:
        with self.lock:
            enabled = self.monitors_enabled
        if not enabled:
            self.set_monitor_status(
                event_id, "disabled", "monitor realtime đang tắt"
            )
            return
        self.monitor_manager().ensure(event_id)

    def ensure_monitors_for_polls(self, polls: list[dict]) -> None:
        event_ids = {
            poll.get("event_id")
            for poll in polls
            if poll.get("status") in ("open", "extra") and poll.get("event_id")
        }
        for event_id in event_ids:
            self.ensure_monitor(event_id)

    def sync_monitors(self) -> None:
        """Start/stop event monitors based on the current poll store.

        The supervisor calls this periodically, so a scheduled poll gets a
        monitor before it opens and a closed event releases its socket even if
        the UI is paused.  Only events known to the store are pruned; a monitor
        explicitly added for an unknown event is left alone.
        """
        with self.lock:
            enabled = self.monitors_enabled
            manager = self._monitor_manager
        if not enabled:
            if manager is not None:
                manager.stop_all()
            return

        if not monitor_presence.has_active_pages():
            if manager is not None:
                manager.stop_all("không có Vote Tool nào đang mở")
            return

        at_ts = now_ts()
        warmup_seconds = config.MONITOR_WARMUP_MINUTES * 60
        active: list[str] = []
        warm: list[str] = []
        keep_only: list[str] = []
        with self.lock:
            known_events = {
                str(poll["event_id"])
                for poll in self.polls.values()
                if poll.get("event_id")
            }
            for poll in self.polls.values():
                event_id = str(poll.get("event_id") or "")
                if not event_id:
                    continue
                status, end_at, extra_time = discovery.poll_timing(
                    poll, at_ts
                )
                if status in ("open", "extra"):
                    if event_id not in active:
                        active.append(event_id)
                elif status == "scheduled":
                    start_at = poll.get("start_at")
                    if (
                        start_at
                        and int(start_at) - at_ts <= warmup_seconds
                        and event_id not in active
                        and event_id not in warm
                    ):
                        warm.append(event_id)
                elif status == "unknown":
                    # Keep an existing monitor for a poll whose timing is not
                    # known yet (for example /fb/ arrived before /p/).
                    if event_id not in keep_only:
                        keep_only.append(event_id)
                elif (
                    status == "closed"
                    and end_at is not None
                    and at_ts
                    <= int(end_at)
                    + extra_time
                    + config.MONITOR_STOP_GRACE_SECONDS
                    and event_id not in keep_only
                ):
                    # Let an already-running monitor collect one last /fb/.
                    # This never starts a new monitor for a closed event.
                    keep_only.append(event_id)

        ensure_events = (active + warm)[: config.MAX_MONITORS]
        keep = (
            ensure_events
            + [event for event in keep_only if event not in ensure_events]
        )[: config.MAX_MONITORS]
        manager = self.monitor_manager()
        with self.lock:
            still_enabled = self.monitors_enabled
        if not still_enabled:
            manager.stop_all()
            return
        if not monitor_presence.has_active_pages():
            manager.stop_all("không có Vote Tool nào đang mở")
            return
        for event_id in ensure_events:
            manager.ensure(event_id)
        manager.prune(set(keep), known_events)

    def refresh_events_once(self, event_ids: list[str]) -> list[str]:
        """Fetch one fresh snapshot per event with short-lived WS probes.

        This is the manual-refresh path used when background monitors are
        disabled.  It is read-only: probes never send a vote.  Events are
        deduplicated and probed in parallel with the normal probe worker cap.
        """
        unique = list(
            dict.fromkeys(str(event_id) for event_id in event_ids if event_id)
        )[: config.MAX_PROBE_CANDIDATES]
        if not unique:
            return []
        errors: list[str] = []
        workers = max(1, min(config.PROBE_WORKERS, len(unique)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(monterosa.probe_event, event_id): event_id
                for event_id in unique
            }
            for future in as_completed(futures):
                event_id = futures[future]
                try:
                    probe = future.result()
                except Exception as exc:  # noqa: BLE001 - network boundary
                    errors.append(f"{event_id}: {exc}")
                    continue
                if probe.get("error"):
                    errors.append(f"{event_id}: {probe['error']}")
                for create in probe.get("creates") or []:
                    self.apply_create(event_id, create)
                for meta in probe.get("polls") or []:
                    self.apply_poll_meta(event_id, meta)
                for feedback in probe.get("feedbacks") or []:
                    self.apply_feedback(event_id, feedback)
        return errors

    def monitor_status_snapshot(self) -> dict:
        with self.lock:
            return copy.deepcopy(self.monitor_status)

    def set_monitor_status(
        self, event_id: str, state: str, error: str | None = None
    ) -> None:
        with self.lock:
            info = self.monitor_status.setdefault(event_id, {})
            info["state"] = state
            info["error"] = error
            info["updated_at"] = now_ts()
            if state == "connected":
                info["connected_at"] = now_ts()

    def note_frame(self, event_id: str) -> None:
        with self.lock:
            info = self.monitor_status.setdefault(event_id, {})
            info["last_frame_at"] = now_ts()
