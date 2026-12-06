"""Integration tests for the vote job against a local mock Monterosa server.

The mock mirrors the current wire format:

    p-<event>/v/<ts>/<pollId>|<option>:<count>|

It can delay feedback (the real server aggregates /fb/ every ~10-15s), accept
the frame without counting it (simulated fix), or reject the old element-id
frame by closing the socket.  These paths are what the real tool got wrong.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

from websockets.exceptions import ConnectionClosed  # noqa: E402
from websockets.sync.server import serve  # noqa: E402

import config  # noqa: E402
import monterosa  # noqa: E402
import profiles  # noqa: E402
from attack import VoteJob  # noqa: E402
from state import ToolState  # noqa: E402
from utils import now_ts  # noqa: E402

EVENT_ID = "11111111-2222-4333-8444-555555555555"
POLL_ID = 777
ELEMENT_UUID = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"


def create_frame() -> str:
    payload = {
        "type": "poll",
        "content_type": "motm-element",
        "fixed": True,
        "id": ELEMENT_UUID,
        "data": {
            "id": POLL_ID,
            "question": {"all": {"text": "Mock Player of the Match"}},
            "options": {
                "all": [
                    {"text": "Alpha", "team": "Team A"},
                    {"text": "Beta", "team": "Team B"},
                ]
            },
            "requires_validated_user": False,
            "max_votes_per_user": 1,
        },
    }
    return (
        f"l-{EVENT_ID}/create/1/"
        + json.dumps(payload, ensure_ascii=False)
    )


def poll_frame(start_at: int) -> str:
    return (
        f"p-{EVENT_ID}/p/1/{POLL_ID}|{start_at}|3600|Q|A0:A1"
        f"|{ELEMENT_UUID}|0|1|1|1"
    )


def feedback_frame(counts: list[int]) -> str:
    total = sum(counts)
    values = ":".join(str(value) for value in counts)
    return f"p-{EVENT_ID}/fb/1/{POLL_ID}|0|regular:{total}|{values}|1"


class MockServer:
    def __init__(
        self,
        feedback_delay: float = 0.0,
        accept_votes: bool = True,
    ) -> None:
        self.lock = threading.Lock()
        self.counts = [0, 0]
        self.connections: set = set()
        self.server = None
        self.thread = None
        self.start_at = now_ts() - 10
        self.feedback_delay = feedback_delay
        self.accept_votes = accept_votes
        self.accepted_votes = 0
        self.rejected_frames = 0

    def _broadcast(self) -> None:
        with self.lock:
            counts = list(self.counts)
            targets = list(self.connections)
        frame = feedback_frame(counts)
        for target in targets:
            try:
                target.send(frame)
            except Exception:  # noqa: BLE001 - a closed test client
                pass

    def _schedule_broadcast(self) -> None:
        if self.feedback_delay > 0:
            timer = threading.Timer(self.feedback_delay, self._broadcast)
            timer.daemon = True
            timer.start()
        else:
            self._broadcast()

    def handler(self, ws) -> None:
        with ws:
            with self.lock:
                self.connections.add(ws)
            sent_initial = False
            try:
                for raw in ws:
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8", errors="replace")
                    if "/authr/" in raw:
                        ws.send(f"s-0/authok/{now_ts()}/")
                    elif "/sub/" in raw and not sent_initial:
                        sent_initial = True
                        with self.lock:
                            counts = list(self.counts)
                        ws.send(
                            self._batch(
                                create_frame(),
                                poll_frame(self.start_at),
                                feedback_frame(counts),
                            )
                        )
                    elif "/v/" in raw:
                        # Current format: pollId|option:count|
                        match = re.search(
                            r"/v/\d+/"
                            + re.escape(str(POLL_ID))
                            + r"\|(\d+):(\d+)\|",
                            raw,
                        )
                        if not match:
                            with self.lock:
                                self.rejected_frames += 1
                            # The real server closes the socket on a bad frame.
                            ws.close(code=1008, reason="bad vote frame")
                            continue
                        option = int(match.group(1))
                        count = int(match.group(2))
                        if count != 1 or not 1 <= option <= len(self.counts):
                            with self.lock:
                                self.rejected_frames += 1
                            continue
                        if self.accept_votes:
                            with self.lock:
                                self.counts[option - 1] += 1
                                self.accepted_votes += 1
                        # Even in fixed mode we push a feedback with unchanged
                        # counts so the job exercises the "no delta" path.
                        self._schedule_broadcast()
            except ConnectionClosed:
                pass
            finally:
                with self.lock:
                    self.connections.discard(ws)

    @staticmethod
    def _batch(*frames: str) -> str:
        return "\x00".join(frames) + "\x00"

    def start(self) -> int:
        self.server = serve(
            self.handler, "127.0.0.1", 0, max_size=4 * 1024 * 1024
        )
        port = self.server.socket.getsockname()[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        return port

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
        if self.thread:
            self.thread.join(timeout=3)


def make_poll() -> dict:
    return {
        "event_id": EVENT_ID,
        "event_name": "mock",
        "poll_id": POLL_ID,
        "element_uuid": ELEMENT_UUID,
        "question": "Mock Player of the Match",
        "options": [
            {"index": 1, "name": "Alpha", "team": "Team A", "position": ""},
            {"index": 2, "name": "Beta", "team": "Team B", "position": ""},
        ],
        "team_a": "Team A",
        "team_b": "Team B",
        "start_at": now_ts() - 10,
        "end_at": now_ts() + 3600,
        "duration": 3600,
        "extra_time": 120,
        "counts": {
            "votes": [0, 0],
            "voters": 0,
            "total": 0,
            "percentages": [0.0, 0.0],
            "source": "live",
            "updated_at": now_ts(),
            "revision": 1,
        },
    }


class MockVoteJobTests(unittest.TestCase):
    def setUp(self):
        self.mock = MockServer()
        self.port = self.mock.start()
        self.local_url = f"ws://127.0.0.1:{self.port}/ws"
        self.original_connect = monterosa.connect_ws
        self.original_build_vote_frame = monterosa.build_vote_frame
        self.original_feedback_timeout = config.VOTE_FEEDBACK_TIMEOUT
        self.original_log_dir = config.LOG_DIR
        self.temp_log_dir = tempfile.TemporaryDirectory()
        config.LOG_DIR = Path(self.temp_log_dir.name)

        def local_connect(*args, **kwargs):
            return self.original_connect(
                url=self.local_url,
                open_timeout=5,
                origin=kwargs.get("origin"),
            )

        monterosa.connect_ws = local_connect

    def tearDown(self):
        monterosa.connect_ws = self.original_connect
        monterosa.build_vote_frame = self.original_build_vote_frame
        config.VOTE_FEEDBACK_TIMEOUT = self.original_feedback_timeout
        config.LOG_DIR = self.original_log_dir
        self.mock.stop()
        self.temp_log_dir.cleanup()

    def run_job(self, job: VoteJob, timeout: float = 30.0) -> dict:
        job.start()
        deadline = time.time() + timeout
        while time.time() < deadline:
            snapshot = job.snapshot()
            if snapshot["status"] not in ("running", "idle"):
                break
            time.sleep(0.1)
        return job.snapshot()

    def test_mock_vulnerable_path(self):
        store = ToolState()
        job = VoteJob(
            store=store,
            poll=make_poll(),
            mode="reproduce",
            votes=2,
            option_index=1,
            concurrency=2,
            delay_ms=50,
            post_vote_wait_ms=800,
        )
        snapshot = self.run_job(job)
        self.assertEqual(snapshot["status"], "done", snapshot)
        self.assertEqual(snapshot["sent"], 2, snapshot)
        self.assertEqual(snapshot["post_send_closed"], 0, snapshot)
        self.assertEqual(self.mock.counts, [2, 0])
        step = snapshot["steps"][0]
        self.assertEqual(step["delta"]["target"], 2, step)
        self.assertTrue(step["fresh_ok"], step)
        self.assertEqual(snapshot["verdict"], "VULNERABLE", snapshot)
        attempt = snapshot["attempts"][0]
        self.assertEqual(attempt["profile_id"], "job-default")
        self.assertEqual(attempt["tier"], "raw")
        self.assertEqual(attempt["ua_sent"], config.DEFAULT_UA)
        self.assertEqual(attempt["origin_sent"], config.WS_ORIGIN)
        baseline = store.get_vulnerable_baseline(EVENT_ID, POLL_ID)
        self.assertIsNotNone(baseline, store.vulnerable_baselines)
        self.assertEqual(baseline["frame_format"], config.VOTE_FRAME_FORMAT)

    def test_job_can_use_a_named_profile(self):
        profile = profiles.get_profile(
            "t0-chrome-win", profiles.default_profiles()
        )
        store = ToolState()
        job = VoteJob(
            store=store,
            poll=make_poll(),
            mode="reproduce",
            votes=1,
            option_index=1,
            concurrency=1,
            delay_ms=50,
            post_vote_wait_ms=300,
            client_profile=profile,
        )
        snapshot = self.run_job(job)
        self.assertEqual(snapshot["status"], "done", snapshot)
        self.assertEqual(snapshot["client_profile"]["id"], "t0-chrome-win")
        attempt = snapshot["attempts"][0]
        self.assertEqual(attempt["profile_id"], "t0-chrome-win")
        self.assertEqual(attempt["ua_sent"], profile.ua)
        self.assertEqual(attempt["origin_sent"], profile.origin)
        self.assertEqual(attempt["enmasse_client"], profile.enmasse_client)
        self.assertEqual(attempt["lvis_client"], profile.lvis_client)

    def test_delayed_feedback_still_counts(self):
        # The real server pushes /fb/ ~10-15s after the vote.  A 1.5s
        # wait_stable would end before this and falsely report BLOCKED.
        self.mock.feedback_delay = 2.0
        config.VOTE_FEEDBACK_TIMEOUT = 5.0
        store = ToolState()
        job = VoteJob(
            store=store,
            poll=make_poll(),
            mode="reproduce",
            votes=1,
            option_index=1,
            concurrency=1,
            delay_ms=50,
            post_vote_wait_ms=300,
        )
        snapshot = self.run_job(job)
        self.assertEqual(snapshot["verdict"], "VULNERABLE", snapshot)
        self.assertEqual(snapshot["steps"][0]["delta"]["target"], 1)
        self.assertEqual(self.mock.accepted_votes, 1)

    def test_old_element_frame_is_rejected(self):
        # Reproduce the old tool/report bug: the extra element id makes the
        # server close the socket, which must be INCONCLUSIVE, not BLOCKED.
        def old_frame(event_id, poll_id, option, count=1):
            return (
                f"p-{event_id}/v/{int(time.time())}/{poll_id}"
                f"|1:{int(option)}:{int(count)}|"
            )

        monterosa.build_vote_frame = old_frame
        config.VOTE_FEEDBACK_TIMEOUT = 0.5
        store = ToolState()
        job = VoteJob(
            store=store,
            poll=make_poll(),
            mode="reproduce",
            votes=1,
            option_index=1,
            concurrency=1,
            delay_ms=50,
            post_vote_wait_ms=300,
        )
        snapshot = self.run_job(job)
        self.assertEqual(snapshot["post_send_closed"], 1, snapshot)
        self.assertEqual(
            snapshot["attempts"][0].get("close_code"), 1008, snapshot
        )
        self.assertGreaterEqual(self.mock.rejected_frames, 1)
        self.assertEqual(snapshot["verdict"], "INCONCLUSIVE", snapshot)
        self.assertIn("đóng", snapshot["verdict_detail"])
        self.assertIsNone(
            store.get_vulnerable_baseline(EVENT_ID, POLL_ID), snapshot
        )

    def test_verify_without_baseline_is_inconclusive(self):
        self.mock.accept_votes = False
        config.VOTE_FEEDBACK_TIMEOUT = 0.5
        store = ToolState()
        job = VoteJob(
            store=store,
            poll=make_poll(),
            mode="verify",
            verify_batch=2,
            option_index=1,
            concurrency=2,
            delay_ms=50,
            post_vote_wait_ms=300,
        )
        snapshot = self.run_job(job)
        self.assertEqual(snapshot["verdict"], "INCONCLUSIVE", snapshot)
        self.assertIn("baseline", snapshot["verdict_detail"])

    def test_compare_mode_counts_each_profile(self):
        by_id = {
            profile.id: profile for profile in profiles.default_profiles()
        }
        store = ToolState()
        job = VoteJob(
            store=store,
            poll=make_poll(),
            mode="reproduce",
            votes=1,
            option_index=1,
            concurrency=1,
            delay_ms=50,
            post_vote_wait_ms=300,
            client_profiles=[
                by_id["t0-chrome-win"],
                by_id["t0-edge-win"],
            ],
            client_mode="compare",
            compare_votes=1,
        )
        snapshot = self.run_job(job, timeout=60)
        self.assertEqual(snapshot["status"], "done", snapshot)
        self.assertEqual(snapshot["verdict"], "NOT_DETECTED", snapshot)
        self.assertEqual(snapshot["attempted"], 4, snapshot)
        self.assertEqual(snapshot["sent"], 4, snapshot)
        self.assertEqual(
            [cell["profile_id"] for cell in snapshot["cells"]],
            [
                "t0-baseline",
                "t0-chrome-win",
                "t0-edge-win",
                "t0-baseline",
            ],
        )
        self.assertEqual(
            [cell["control_phase"] for cell in snapshot["cells"]],
            ["start", None, None, "end"],
        )
        self.assertTrue(
            all(
                cell["verdict"] == "NOT_DETECTED"
                for cell in snapshot["cells"]
            ),
            snapshot["cells"],
        )
        self.assertTrue(
            all(
                len(cell.get("session_ids") or []) == 1
                for cell in snapshot["cells"]
            ),
            snapshot["cells"],
        )
        self.assertEqual(self.mock.accepted_votes, 4)
        self.assertEqual(self.mock.counts, [4, 0])

        log_path = Path(snapshot["log_path"])
        events = [
            json.loads(line)
            for line in log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        cell_results = [
            event for event in events
            if event.get("type") == "cell_result"
        ]
        self.assertEqual(len(cell_results), 4)
        self.assertTrue(
            all(event.get("run_id") == snapshot["run_id"]
                for event in cell_results)
        )
        attempts = [
            event for event in events if event.get("type") == "attempt"
        ]
        self.assertEqual(len(attempts), 4)
        for attempt in attempts:
            self.assertEqual(attempt["run_id"], snapshot["run_id"])
            self.assertTrue(attempt.get("session_id"))
            self.assertIsNotNone(attempt.get("close_code"))

    def test_verify_with_baseline_is_fixed(self):
        # First establish a vulnerable baseline on this poll/option/format.
        store = ToolState()
        reproduce = VoteJob(
            store=store,
            poll=make_poll(),
            mode="reproduce",
            votes=1,
            option_index=1,
            concurrency=1,
            delay_ms=50,
            post_vote_wait_ms=300,
        )
        reproduce_snapshot = self.run_job(reproduce)
        self.assertEqual(
            reproduce_snapshot["verdict"], "VULNERABLE", reproduce_snapshot
        )

        # Then simulate the backend fix: the frame is accepted but the vote
        # is not counted, and feedback still arrives.
        self.mock.accept_votes = False
        config.VOTE_FEEDBACK_TIMEOUT = 0.5
        verify = VoteJob(
            store=store,
            poll=make_poll(),
            mode="verify",
            verify_batch=2,
            option_index=1,
            concurrency=2,
            delay_ms=50,
            post_vote_wait_ms=300,
        )
        snapshot = self.run_job(verify)
        self.assertEqual(snapshot["verdict"], "FIXED", snapshot)
        self.assertEqual(snapshot["post_send_closed"], 0, snapshot)
        self.assertTrue(snapshot["steps"][0]["fresh_ok"])
        self.assertTrue(snapshot["steps"][1]["fresh_ok"])


if __name__ == "__main__":
    unittest.main()
