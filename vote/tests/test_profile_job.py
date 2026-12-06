"""Phase 4 tests: profile mix mode, attempt metadata, caps (no network)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

import attack  # noqa: E402
import config  # noqa: E402
import monterosa  # noqa: E402
import profiles  # noqa: E402
import transport  # noqa: E402
from state import ToolState  # noqa: E402

EVENT_ID = "11111111-2222-4333-8444-555555555555"
POLL_ID = 777


def make_poll() -> dict:
    return {
        "event_id": EVENT_ID,
        "event_name": "mock",
        "poll_id": POLL_ID,
        "element_uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
        "question": "Mock Player of the Match",
        "options": [
            {"index": 1, "name": "Alpha", "team": "Team A", "position": ""},
            {"index": 2, "name": "Beta", "team": "Team B", "position": ""},
        ],
        "counts": {},
    }


def feedback_frame(counts: list[int]) -> str:
    total = sum(counts)
    values = ":".join(str(value) for value in counts)
    return f"p-{EVENT_ID}/fb/1/{POLL_ID}|0|regular:{total}|{values}|1"


class FakeSession:
    """Scripted transport session: authok, /fb/, then vote + /fb/."""

    def __init__(self, profile: profiles.ClientProfile) -> None:
        self.profile = profile
        self.session_id = monterosa.new_session_id()
        self.user_agent = profile.ua or config.DEFAULT_UA
        self.origin = profile.origin
        self.sent: list[str] = []
        self.closed = False
        self.close_code: int | None = None
        self.close_reason: str | None = None
        self._queue: list[str] = []
        self._subscribed = False

    def build_auth_frame(self) -> str:
        return monterosa.build_auth_frame(
            self.session_id,
            self.user_agent,
            self.profile.enmasse_client,
            self.profile.lvis_client,
        )

    def send(self, frame: str) -> None:
        self.sent.append(frame)
        if "/authr/" in frame:
            self._queue.append("s-0/authok/1/")
        elif "/sub/" in frame and not self._subscribed:
            self._subscribed = True
            self._queue.append(feedback_frame([0, 0]))
        elif "/v/" in frame:
            self._queue.append(feedback_frame([1, 0]))

    def recv(self, timeout: float | None = None) -> str:  # noqa: ARG002
        if self._queue:
            return self._queue.pop(0)
        raise TimeoutError("no scripted frame")

    def close(self) -> None:
        self.closed = True
        if self.close_code is None:
            self.close_code = 1000
        if self.close_reason is None:
            self.close_reason = ""

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # noqa: ANN001
        self.close()


class FakeTransport:
    def __init__(self, profile: profiles.ClientProfile) -> None:
        self.profile = profile
        self.session = FakeSession(profile)
        self.resolved_impersonate = profile.tls_impersonate

    def open(self) -> FakeSession:
        return self.session


class ProfilePoolTests(unittest.TestCase):
    def _profiles(self) -> list[profiles.ClientProfile]:
        items = profiles.default_profiles()
        by_id = {item.id: item for item in items}
        return [by_id["t0-baseline"], by_id["t0-chrome-win"]]

    def _job(self, **kwargs) -> attack.VoteJob:
        defaults = {
            "store": ToolState(),
            "poll": make_poll(),
            "mode": "reproduce",
            "votes": 4,
            "option_index": 1,
            "concurrency": 1,
            "delay_ms": config.MIN_DELAY_MS,
            "post_vote_wait_ms": 200,
            "client_profiles": self._profiles(),
            "client_mode": "mix",
        }
        defaults.update(kwargs)
        return attack.VoteJob(**defaults)

    def test_mix_round_robin_profiles(self) -> None:
        job = self._job()
        picked = [
            job.profile_for_attempt(index).id for index in range(1, 5)
        ]
        self.assertEqual(
            picked,
            [
                "t0-baseline",
                "t0-chrome-win",
                "t0-baseline",
                "t0-chrome-win",
            ],
        )
        snapshot = job.snapshot(include_attempts=False)
        self.assertEqual(snapshot["client_mode"], "mix")
        self.assertEqual(
            [item["id"] for item in snapshot["client_profiles"]],
            ["t0-baseline", "t0-chrome-win"],
        )

    def test_single_mode_uses_first_profile_only(self) -> None:
        job = self._job(client_mode="single")
        self.assertEqual(
            [item.id for item in job.client_profiles], ["t0-baseline"]
        )
        self.assertEqual(
            job.profile_for_attempt(3).id, "t0-baseline"
        )

    def test_verify_mode_forces_baseline_control(self) -> None:
        job = self._job(
            mode="verify",
            verify_batch=2,
            client_mode="mix",
            client_profiles=[
                profiles.get_profile(
                    "t0-chrome-win", profiles.default_profiles()
                ),
                profiles.get_profile(
                    "t0-safari-macos", profiles.default_profiles()
                ),
            ],
        )
        self.assertEqual(
            job.verify_profile.id, profiles.BASELINE_PROFILE_ID
        )

    def test_caps_are_enforced(self) -> None:
        with self.assertRaises(ValueError):
            self._job(votes=config.MAX_VOTES_PER_JOB + 1)
        with self.assertRaises(ValueError):
            self._job(
                mode="verify",
                verify_batch=config.MAX_VOTES_PER_JOB,
            )
        job = self._job(
            concurrency=999,
            delay_ms=1,
        )
        self.assertEqual(job.concurrency, config.MAX_CONCURRENCY)
        self.assertEqual(job.delay_ms, config.MIN_DELAY_MS)
        self.assertLessEqual(
            config.MAX_VOTES_PER_JOB, config.MAX_VOTES_HARD
        )
        self.assertLessEqual(
            config.MAX_CONCURRENCY, config.MAX_CONCURRENCY_HARD
        )

    def test_rejects_unimplemented_browser_transport(self) -> None:
        t2 = profiles.get_profile(
            "t2-edge-win", profiles.default_profiles()
        )
        with self.assertRaises(ValueError):
            self._job(
                client_profiles=[t2],
                client_mode="single",
            )


class AttemptMetadataTests(unittest.TestCase):
    def _job(
        self,
        profiles_list: list[profiles.ClientProfile],
    ) -> attack.VoteJob:
        return attack.VoteJob(
            store=ToolState(),
            poll=make_poll(),
            mode="reproduce",
            votes=len(profiles_list) * 2,
            option_index=1,
            concurrency=1,
            delay_ms=config.MIN_DELAY_MS,
            post_vote_wait_ms=200,
            client_profiles=profiles_list,
            client_mode="mix",
        )

    def _run_attempts(
        self, job: attack.VoteJob, count: int
    ) -> list[dict]:
        records: list[dict] = []
        with mock.patch(
            "attack.transport.open_transport",
            side_effect=lambda profile, **_kw: FakeTransport(profile),
        ):
            for index in range(1, count + 1):
                records.append(
                    attack._vote_attempt(
                        index,
                        job,
                        attack.Pacer(0),
                        threading.Event(),
                        job.profile_for_attempt(index),
                    )
                )
        return records

    def test_mix_attempts_log_profile_and_network_metadata(self) -> None:
        items = profiles.default_profiles()
        by_id = {item.id: item for item in items}
        profiles_list = [by_id["t0-baseline"], by_id["t0-chrome-win"]]
        job = self._job(profiles_list)

        records = self._run_attempts(job, 4)

        self.assertEqual(
            [record["profile_id"] for record in records],
            [
                "t0-baseline",
                "t0-chrome-win",
                "t0-baseline",
                "t0-chrome-win",
            ],
        )
        self.assertTrue(all(record["status"] == "sent" for record in records))
        self.assertTrue(all(record["auth_ok"] for record in records))
        self.assertTrue(all(record["subscribed"] for record in records))
        self.assertTrue(
            all(record["vote_frame_sent"] for record in records)
        )
        for record in records:
            self.assertEqual(record["transport"], "raw")
            self.assertEqual(record["tier"], "raw")
            self.assertIsNone(record["proxy_label"])
            self.assertEqual(record["close_code"], 1000)
            self.assertEqual(record["origin_sent"], config.WS_ORIGIN)
            self.assertTrue(record["ua_sent"])
            self.assertIn("browser", record)
            self.assertIn("tls_impersonate", record)

    @unittest.skipUnless(
        profiles.availability()["curl_cffi"], "curl_cffi not installed"
    )
    def test_t1_attempt_logs_curl_metadata(self) -> None:
        t1 = profiles.get_profile(
            "t1-chrome-win", profiles.default_profiles()
        )
        job = self._job([t1])
        records = self._run_attempts(job, 1)
        record = records[0]
        self.assertEqual(record["profile_id"], "t1-chrome-win")
        self.assertEqual(record["tier"], "curl")
        self.assertEqual(record["transport"], "curl")
        self.assertEqual(record["tls_impersonate"], t1.tls_impersonate)
        self.assertIn("Mozilla/5.0", record["ua_sent"])

    def test_attempts_reach_round_robin_profile_selection(self) -> None:
        items = profiles.default_profiles()
        by_id = {item.id: item for item in items}
        profiles_list = [
            by_id["t0-baseline"],
            by_id["t0-chrome-win"],
            by_id["t0-edge-win"],
        ]
        job = self._job(profiles_list)
        records = self._run_attempts(job, 6)
        self.assertEqual(
            [record["profile_id"] for record in records],
            [
                "t0-baseline",
                "t0-chrome-win",
                "t0-edge-win",
                "t0-baseline",
                "t0-chrome-win",
                "t0-edge-win",
            ],
        )


class WaitForExpectedDeltaTests(unittest.TestCase):
    def test_final_wait_uses_expected_batch_delta(self) -> None:
        job = attack.VoteJob(
            store=ToolState(),
            poll=make_poll(),
            mode="reproduce",
            votes=3,
            option_index=1,
            concurrency=1,
            delay_ms=config.MIN_DELAY_MS,
            post_vote_wait_ms=200,
        )

        class FakeObserver:
            def __init__(self) -> None:
                self.min_delta: int | None = None

            def snapshot(self) -> dict:
                return {"votes": [0, 0], "total": 0}

            def wait_for_target(
                self,
                option_index: int,
                timeout: float,
                stop_event=None,
                min_delta: int = 1,
            ):
                self.min_delta = min_delta
                return {"votes": [3, 0], "total": 3}, True

        observer = FakeObserver()
        with mock.patch(
            "attack.monterosa.fetch_feedback", return_value=None
        ):
            final, changed, source, fresh_ok = job._wait_final_snapshot(
                observer, {"votes": [0, 0], "total": 0}, expected_delta=3
            )
        self.assertEqual(observer.min_delta, 3)
        self.assertEqual(final["votes"], [3, 0])
        self.assertTrue(changed)
        self.assertEqual(source, "observer")
        self.assertFalse(fresh_ok)


class ProxyJobTests(unittest.TestCase):
    """Phase 5: proxy pool selection, logging and failure behaviour."""

    def _entries(self) -> list[transport.ProxyEntry]:
        first = transport.parse_proxy_line(
            "http://user:secret@proxy-a.example:8080"
        )
        second = transport.parse_proxy_line(
            "socks5://proxy-b.example:1080"
        )
        assert first is not None and second is not None
        return [first, second]

    def _job(self, **kwargs) -> attack.VoteJob:
        defaults = {
            "store": ToolState(),
            "poll": make_poll(),
            "mode": "reproduce",
            "votes": 2,
            "option_index": 1,
            "concurrency": 1,
            "delay_ms": config.MIN_DELAY_MS,
            "post_vote_wait_ms": 200,
        }
        defaults.update(kwargs)
        return attack.VoteJob(**defaults)

    def test_per_attempt_proxy_round_robin_and_metadata(self) -> None:
        pool = transport.ProxyPool(
            self._entries(), mode="per_attempt"
        )
        job = self._job(proxy_pool=pool)
        calls: list[str | None] = []

        def fake_open(profile, **kwargs):
            calls.append(kwargs.get("proxy"))
            return FakeTransport(profile)

        records: list[dict] = []
        with mock.patch(
            "attack.transport.open_transport", side_effect=fake_open
        ):
            for index in (1, 2, 3):
                records.append(
                    attack._vote_attempt(
                        index,
                        job,
                        attack.Pacer(0),
                        threading.Event(),
                        job.profile_for_attempt(index),
                    )
                )

        self.assertEqual(
            calls,
            [
                "http://user:secret@proxy-a.example:8080",
                "socks5://proxy-b.example:1080",
                "http://user:secret@proxy-a.example:8080",
            ],
        )
        self.assertEqual(
            [record["proxy_label"] for record in records],
            [
                "proxy-a.example:8080",
                "proxy-b.example:1080",
                "proxy-a.example:8080",
            ],
        )
        self.assertEqual(records[0]["proxy_scheme"], "http")
        self.assertTrue(records[0]["proxy_has_auth"])
        self.assertFalse(records[1]["proxy_has_auth"])
        self.assertTrue(
            all(record["status"] == "sent" for record in records)
        )
        self.assertNotIn("secret", json.dumps(records))

    def test_per_profile_pins_proxy_to_profile(self) -> None:
        items = profiles.default_profiles()
        by_id = {item.id: item for item in items}
        baseline = by_id["t0-baseline"]
        chrome = by_id["t0-chrome-win"]
        pool = transport.ProxyPool(
            self._entries(), mode="per_profile"
        )
        job = self._job(
            client_profiles=[baseline, chrome],
            client_mode="mix",
            proxy_pool=pool,
        )
        self.assertEqual(
            job.proxy_for_attempt(1, baseline).label,
            "proxy-a.example:8080",
        )
        self.assertEqual(
            job.proxy_for_attempt(2, chrome).label,
            "proxy-b.example:1080",
        )
        self.assertEqual(
            job.proxy_for_attempt(3, baseline).label,
            "proxy-a.example:8080",
        )

    def test_proxy_fallback_is_explicit_and_redacted(self) -> None:
        pool = transport.ProxyPool(
            self._entries(),
            mode="per_attempt",
            allow_direct_fallback=True,
        )
        job = self._job(proxy_pool=pool)
        calls: list[str | None] = []

        def fake_open(profile, **kwargs):
            proxy = kwargs.get("proxy")
            calls.append(proxy)
            if proxy:
                raise OSError(
                    "cannot connect via "
                    "http://user:secret@proxy-a.example:8080"
                )
            return FakeTransport(profile)

        with mock.patch(
            "attack.transport.open_transport", side_effect=fake_open
        ):
            record = attack._vote_attempt(
                1,
                job,
                attack.Pacer(0),
                threading.Event(),
                job.profile_for_attempt(1),
            )

        self.assertEqual(record["status"], "sent", record)
        self.assertTrue(record["proxy_fallback"])
        self.assertEqual(record["proxy_label"], "direct (fallback)")
        self.assertEqual(
            record["proxy_attempted_label"],
            "proxy-a.example:8080",
        )
        self.assertEqual(
            calls,
            [
                "http://user:secret@proxy-a.example:8080",
                None,
            ],
        )
        self.assertNotIn("secret", json.dumps(record))

    def test_proxy_failure_without_fallback_is_error(self) -> None:
        pool = transport.ProxyPool(
            self._entries(), mode="per_attempt"
        )
        job = self._job(proxy_pool=pool)

        def fake_open(profile, **kwargs):
            raise OSError(
                "connect failed "
                "http://user:secret@proxy-a.example:8080"
            )

        with mock.patch(
            "attack.transport.open_transport", side_effect=fake_open
        ):
            record = attack._vote_attempt(
                1,
                job,
                attack.Pacer(0),
                threading.Event(),
                job.profile_for_attempt(1),
            )

        self.assertEqual(record["status"], "error")
        self.assertEqual(
            record["proxy_label"], "proxy-a.example:8080"
        )
        self.assertNotIn("secret", record["error"])
        self.assertIn("***", record["error"])
        self.assertFalse(record["vote_frame_sent"])

    def test_job_start_log_has_proxy_metadata(self) -> None:
        pool = transport.ProxyPool(
            self._entries(), mode="per_attempt"
        )
        job = self._job(proxy_pool=pool)
        job._log = mock.Mock()
        with mock.patch.object(job, "_run", lambda: None):
            job.start()
        payload = job._log.call_args_list[0].args[0]
        self.assertEqual(payload["type"], "job_start")
        self.assertEqual(payload["proxy_mode"], "per_attempt")
        self.assertEqual(payload["proxy_count"], 2)
        self.assertEqual(
            payload["proxy_labels"],
            ["proxy-a.example:8080", "proxy-b.example:1080"],
        )
        self.assertFalse(payload["allow_direct_fallback"])
        self.assertNotIn("secret", json.dumps(payload))

    def test_direct_job_keeps_direct_metadata(self) -> None:
        job = self._job()
        snapshot = job.snapshot(include_attempts=False)
        self.assertEqual(snapshot["proxy_mode"], "direct")
        self.assertEqual(snapshot["proxy_count"], 0)
        self.assertEqual(snapshot["proxy_labels"], [])
        self.assertIsNone(job.proxy_for_attempt(1))

    def test_rejects_non_pool_object(self) -> None:
        with self.assertRaises(TypeError):
            self._job(proxy_pool="http://proxy.example:8080")


class FakeCompareObserver:
    """Minimal observer for compare-cell tests (no network)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.votes = [0, 0]
        self.total = 0

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "poll_id": POLL_ID,
                "votes": list(self.votes),
                "total": self.total,
            }

    def wait_stable(
        self, quiet_seconds: float = 1.0, timeout: float = 5.0
    ) -> dict:  # noqa: ARG002
        return self.snapshot()

    def wait_for_target(
        self,
        option_index: int,
        timeout: float,
        stop_event=None,
        min_delta: int = 1,
    ):  # noqa: ANN001, ARG002
        return self.snapshot(), False


class CompareModeTests(unittest.TestCase):
    """Phase 6: per-profile compare cells and verdicts."""

    def _profiles(self) -> list[profiles.ClientProfile]:
        by_id = {item.id: item for item in profiles.default_profiles()}
        return [
            by_id["t0-baseline"],
            by_id["t0-chrome-win"],
            by_id["t0-edge-win"],
        ]

    def _job(self, **kwargs) -> attack.VoteJob:
        defaults = {
            "store": ToolState(),
            "poll": make_poll(),
            "mode": "reproduce",
            "votes": 1,
            "option_index": 1,
            "concurrency": 1,
            "delay_ms": config.MIN_DELAY_MS,
            "post_vote_wait_ms": 200,
            "client_profiles": self._profiles(),
            "client_mode": "compare",
            "compare_votes": 2,
        }
        defaults.update(kwargs)
        return attack.VoteJob(**defaults)

    def _run_compare(
        self,
        job: attack.VoteJob,
        deltas: dict[str, int],
    ) -> list[dict]:
        observer = FakeCompareObserver()
        logs: list[dict] = []
        job._log = lambda payload: logs.append(payload)  # noqa: ARG005

        def fake_attempts(
            count: int,
            observer_arg: FakeCompareObserver,
            label: str | None = None,
            forced_profile: profiles.ClientProfile | None = None,
        ) -> list[dict]:
            assert forced_profile is not None
            with observer_arg.lock:
                observer_arg.votes[0] += deltas.get(
                    forced_profile.id, 0
                )
                observer_arg.total = sum(observer_arg.votes)
            records = [
                {
                    "run_id": job.run_id,
                    "profile_id": forced_profile.id,
                    "status": "sent",
                    "auth_ok": True,
                    "vote_frame_sent": True,
                    "close_code": 1000,
                }
                for _ in range(count)
            ]
            with job.lock:
                job.attempted += count
                job.sent += count
            return records

        def fake_final(
            observer_arg: FakeCompareObserver,
            baseline: dict | None,
            expected_delta: int | None = None,
        ):  # noqa: ARG001
            return observer_arg.snapshot(), True, "fresh", True

        with mock.patch.object(
            job, "_run_attempts", side_effect=fake_attempts
        ), mock.patch.object(
            job, "_wait_final_snapshot", side_effect=fake_final
        ):
            job._run_compare(observer)
        return logs

    def test_three_profiles_two_votes_verdicts(self) -> None:
        job = self._job()
        logs = self._run_compare(
            job,
            {
                "t0-baseline": 2,
                "t0-chrome-win": 2,
                "t0-edge-win": 0,
            },
        )
        snapshot = job.snapshot()
        cells = snapshot["cells"]
        self.assertEqual(
            [cell["profile_id"] for cell in cells],
            [
                "t0-baseline",
                "t0-chrome-win",
                "t0-edge-win",
                "t0-baseline",
            ],
        )
        self.assertEqual(
            [cell["control_phase"] for cell in cells],
            ["start", None, None, "end"],
        )
        self.assertEqual(cells[0]["verdict"], "NOT_DETECTED")  # control start
        self.assertEqual(cells[1]["verdict"], "NOT_DETECTED")
        self.assertEqual(cells[2]["verdict"], "DETECTED")
        self.assertEqual(cells[3]["verdict"], "NOT_DETECTED")  # control end
        self.assertEqual(snapshot["verdict"], "DETECTED")
        self.assertEqual(snapshot["compare_votes"], 2)
        self.assertEqual(
            snapshot["compare_summary"]["detected"], ["t0-edge-win"]
        )
        self.assertEqual(
            snapshot["compare_summary"]["control_delta"], 2
        )
        self.assertEqual(
            snapshot["compare_summary"]["control_end_delta"], 2
        )

        cell_logs = [
            payload
            for payload in logs
            if payload.get("type") == "cell_result"
        ]
        self.assertEqual(len(cell_logs), 4)
        self.assertTrue(
            all(payload["run_id"] == job.run_id for payload in cell_logs)
        )
        self.assertEqual(
            cell_logs[2]["close_codes"], {"1000": 2}
        )
        self.assertEqual(cell_logs[2]["delta"]["target"], 0)
        self.assertEqual(cell_logs[2]["verdict"], "DETECTED")

    def test_zero_control_is_inconclusive(self) -> None:
        job = self._job()
        self._run_compare(
            job,
            {"t0-baseline": 0, "t0-chrome-win": 2},
        )
        snapshot = job.snapshot()
        self.assertEqual(snapshot["verdict"], "INCONCLUSIVE")
        self.assertEqual(
            snapshot["cells"][0]["verdict"], "INCONCLUSIVE"
        )
        self.assertEqual(
            snapshot["cells"][1]["verdict"], "INCONCLUSIVE"
        )
        self.assertTrue(
            snapshot["compare_summary"]["inconclusive"]
        )

    def test_compare_caps_and_target_validation(self) -> None:
        with self.assertRaises(ValueError):
            self._job(compare_votes=config.MAX_VOTES_PER_JOB)
        baseline = profiles.baseline_profile()
        with self.assertRaises(ValueError):
            self._job(client_profiles=[baseline])
        chrome = profiles.get_profile(
            "t0-chrome-win", profiles.default_profiles()
        )
        with self.assertRaises(ValueError):
            self._job(client_profiles=[chrome, chrome])
        job = self._job(
            compare_votes=config.MAX_VOTES_PER_JOB // 5,
            client_profiles=[chrome],
        )
        self.assertLessEqual(
            job.compare_votes * len(job.compare_plan),
            config.MAX_VOTES_PER_JOB,
        )

    def test_job_start_log_has_compare_metadata(self) -> None:
        job = self._job()
        job._log = mock.Mock()
        with mock.patch.object(job, "_run", lambda: None):
            job.start()
        payload = job._log.call_args_list[0].args[0]
        self.assertEqual(payload["type"], "job_start")
        self.assertEqual(payload["run_id"], job.run_id)
        self.assertEqual(payload["client_mode"], "compare")
        self.assertEqual(payload["compare_votes"], 2)
        self.assertEqual(len(payload["compare_plan"]), 4)
        self.assertEqual(
            payload["compare_plan"][0]["control_phase"], "start"
        )
        self.assertEqual(
            payload["compare_plan"][-1]["control_phase"], "end"
        )


if __name__ == "__main__":
    unittest.main()
