"""Tests for poll timing, UI snapshots and monitor lifecycle decisions."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

TOOL_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(TOOL_DIR))

import discovery  # noqa: E402
import monitor_presence  # noqa: E402
import monterosa  # noqa: E402
from state import ToolState  # noqa: E402
from utils import now_ts  # noqa: E402


def make_poll(
    event_id: str,
    poll_id: int,
    start_at: int,
    duration: int = 3600,
    extra_time: int = 120,
) -> dict:
    return {
        "event_id": event_id,
        "event_name": event_id,
        "poll_id": poll_id,
        "question": "test",
        "options": [
            {"index": 1, "name": "A", "team": "X", "position": ""},
            {"index": 2, "name": "B", "team": "Y", "position": ""},
        ],
        "start_at": start_at,
        "duration": duration,
        "end_at": start_at + duration,
        "extra_time": extra_time,
        "history_counts": None,
        "live": None,
        "source": "live",
        "raw_frames": ["a-frame"],
    }


class PollTimingTests(unittest.TestCase):
    def test_boundaries_match_finalise_status(self):
        now = 10_000
        poll = make_poll("evt", 1, now, duration=600, extra_time=120)
        cases = [
            (now - 1, "scheduled"),
            (now, "open"),
            (now + 600, "open"),
            (now + 601, "extra"),
            (now + 720, "extra"),
            (now + 721, "closed"),
        ]
        for at_ts, expected in cases:
            status, _end_at, _extra = discovery.poll_timing(poll, at_ts)
            self.assertEqual(status, expected, at_ts)
            finalised = discovery.finalise_poll(dict(poll), at_ts=at_ts)
            self.assertEqual(finalised["status"], expected, at_ts)


class SnapshotTests(unittest.TestCase):
    def test_snapshot_omits_raw_frames_by_default(self):
        store = ToolState()
        store.add_poll(make_poll("evt", 1, now_ts() - 10))
        snapshot = store.snapshot_polls()
        self.assertEqual(len(snapshot), 1)
        self.assertNotIn("raw_frames", snapshot[0])

        full = store.snapshot_polls(include_raw_frames=True)
        self.assertEqual(full[0]["raw_frames"], ["a-frame"])
        self.assertEqual(
            store.get_poll("evt:1")["raw_frames"], ["a-frame"]
        )


class FakeManager:
    def __init__(self) -> None:
        self.ensured: list[str] = []
        self.keep: set[str] | None = None
        self.known: set[str] | None = None
        self.stopped = 0

    def ensure(self, event_id: str) -> None:
        self.ensured.append(event_id)

    def prune(self, keep: set[str], known: set[str]) -> None:
        self.keep = set(keep)
        self.known = set(known)

    def stop_all(self, reason: str = "") -> None:
        self.stopped += 1


class PresenceTests(unittest.TestCase):
    def tearDown(self) -> None:
        monitor_presence.set_stop_callback(None)
        monitor_presence.deactivate_client("presence-a")
        monitor_presence.deactivate_client("presence-b")

    def test_stop_callback_fires_only_when_last_client_leaves(self):
        calls: list[int] = []
        monitor_presence.set_stop_callback(lambda: calls.append(1))

        monitor_presence.activate_client("presence-a")
        monitor_presence.activate_client("presence-b")

        monitor_presence.deactivate_client("presence-a")
        self.assertEqual(calls, [])
        self.assertTrue(monitor_presence.has_active_pages())

        monitor_presence.deactivate_client("presence-b")
        self.assertEqual(calls, [1])
        self.assertFalse(monitor_presence.has_active_pages())

        monitor_presence.deactivate_client("presence-b")
        self.assertEqual(calls, [1])


class MonitorLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        monitor_presence.activate_client("test-monitor-lifecycle")

    def tearDown(self) -> None:
        monitor_presence.set_stop_callback(None)
        monitor_presence.deactivate_client("test-monitor-lifecycle")

    def test_sync_starts_live_and_warm_polls_and_prunes_closed(self):
        now = now_ts()
        store = ToolState()
        store.add_poll(make_poll("open", 1, now - 300))
        store.add_poll(
            make_poll(
                "extra",
                2,
                now - 3600,
                duration=3000,
                extra_time=7200,
            )
        )
        store.add_poll(make_poll("closed", 3, now - 10_000))
        # Closed 30s ago: outside extra time but inside the stop grace window.
        store.add_poll(
            make_poll("just_closed", 6, now - 3750, duration=3600)
        )
        store.add_poll(make_poll("soon", 4, now + 300))
        store.add_poll(make_poll("later", 5, now + 3600))

        fake = FakeManager()
        store._monitor_manager = fake
        store.sync_monitors()

        self.assertIn("open", fake.ensured)
        self.assertIn("extra", fake.ensured)
        self.assertIn("soon", fake.ensured)
        self.assertNotIn("closed", fake.ensured)
        self.assertNotIn("just_closed", fake.ensured)
        self.assertNotIn("later", fake.ensured)
        self.assertEqual(fake.keep, {"open", "extra", "soon", "just_closed"})
        self.assertEqual(
            fake.known,
            {"open", "extra", "closed", "just_closed", "soon", "later"},
        )

    def test_disable_stops_and_blocks_monitors_until_reenabled(self):
        store = ToolState()
        store.add_poll(make_poll("open", 1, now_ts() - 300))
        fake = FakeManager()
        store._monitor_manager = fake

        store.set_monitors_enabled(False)
        self.assertFalse(store.monitors_are_enabled())
        self.assertEqual(fake.stopped, 1)

        store.sync_monitors()
        self.assertEqual(fake.ensured, [])
        store.ensure_monitor("other")
        self.assertEqual(fake.ensured, [])
        self.assertEqual(
            store.monitor_status_snapshot()["other"]["state"], "disabled"
        )

        store.set_monitors_enabled(True)
        self.assertTrue(store.monitors_are_enabled())
        self.assertIn("open", fake.ensured)

    def test_no_vote_page_active_stops_instead_of_starting(self):
        store = ToolState()
        store.add_poll(make_poll("open", 1, now_ts() - 300))
        fake = FakeManager()
        store._monitor_manager = fake

        monitor_presence.deactivate_client("test-monitor-lifecycle")
        store.sync_monitors()

        self.assertEqual(fake.ensured, [])
        self.assertGreaterEqual(fake.stopped, 1)


class ManualRefreshTests(unittest.TestCase):
    def test_probe_once_applies_feedback_and_deduplicates_events(self):
        store = ToolState()

        def fake_probe(event_id, **_kwargs):
            return {
                "event_id": event_id,
                "creates": [],
                "polls": [],
                "feedbacks": [
                    {
                        "poll_id": 991,
                        "votes": [2, 3],
                        "voters": 5,
                        "total": 5,
                        "revision": 1,
                        "source": "regular",
                    }
                ],
                "error": None,
            }

        with mock.patch.object(
            monterosa, "probe_event", side_effect=fake_probe
        ) as probe:
            errors = store.refresh_events_once(["evt", "evt", ""])

        self.assertEqual(errors, [])
        self.assertEqual(probe.call_count, 1)
        poll = store.get_poll("evt:991")
        self.assertIsNotNone(poll)
        self.assertEqual(poll["counts"]["total"], 5)
        self.assertEqual(poll["counts"]["votes"], [2, 3])
        self.assertEqual(poll["counts"]["source"], "live")


if __name__ == "__main__":
    unittest.main()
