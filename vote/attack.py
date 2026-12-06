"""Vote job runner and the quick A/B verification suite.

Each cast is one anonymous WebSocket connection with a fresh UUID, matching the
reported vulnerability.  The server's broadcast ``/fb/`` frames are used as the
source of truth for the observed delta; a sent frame alone is not called a
successful vote.
"""

from __future__ import annotations

import copy
import json
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import config
import monterosa
import profiles
import transport
from state import ToolState
from utils import now_ts, safe_json


# ---------------------------------------------------------------------------
# Snapshot helpers
# ---------------------------------------------------------------------------


def target_votes(snapshot: dict | None, option_index: int) -> int:
    """Return the vote count for a 1-based option index from a snapshot."""
    votes = list((snapshot or {}).get("votes") or [])
    if 0 < option_index <= len(votes):
        return int(votes[option_index - 1])
    return 0


def feedback_snapshot(feedback: dict) -> dict:
    """Convert a parsed /fb/ frame into the observer snapshot shape."""
    votes = list(feedback.get("votes") or [])
    total = int(feedback.get("total") or sum(votes))
    return {
        "poll_id": int(feedback["poll_id"]),
        "votes": votes,
        "voters": int(feedback.get("voters") or total),
        "total": total,
        "revision": feedback.get("revision"),
        "source": feedback.get("source") or "regular",
        "updated_at": now_ts(),
    }


def build_compare_plan(
    selected_profiles: list[profiles.ClientProfile],
    control_profile: profiles.ClientProfile,
) -> list[dict]:
    """Build the ordered cells for a compare campaign.

    The control profile runs first and last so a rate-limit or backend change
    during the campaign is visible.  A control that is also in the selected
    list is removed from the middle to avoid running it three times.
    """
    middle = [
        profile
        for profile in selected_profiles
        if profile.id != control_profile.id
    ]
    plan: list[dict] = [
        {
            "profile": control_profile,
            "is_control": True,
            "control_phase": "start",
        }
    ]
    plan.extend(
        {
            "profile": profile,
            "is_control": False,
            "control_phase": None,
        }
        for profile in middle
    )
    plan.append(
        {
            "profile": control_profile,
            "is_control": True,
            "control_phase": "end",
        }
    )
    return plan


# ---------------------------------------------------------------------------
# Read-only count observer
# ---------------------------------------------------------------------------


class CountObserver(threading.Thread):
    """Keeps one subscription open and records feedback for one poll."""

    def __init__(
        self,
        store: ToolState,
        event_id: str,
        poll_id: int,
        user_agent: str | None = None,
    ) -> None:
        super().__init__(daemon=True, name=f"motm-observer-{poll_id}")
        self.store = store
        self.event_id = event_id
        self.poll_id = int(poll_id)
        self.user_agent = user_agent or config.DEFAULT_UA
        self.stop_event = threading.Event()
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.snapshot_data: dict | None = None
        self.last_error: str | None = None
        self._ws = None

    def stop(self) -> None:
        self.stop_event.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass

    def wait_ready(self, timeout: float = 20.0) -> bool:
        return self.ready.wait(timeout)

    def snapshot(self) -> dict | None:
        with self.lock:
            return copy.deepcopy(self.snapshot_data)

    def run(self) -> None:
        backoff = 1.0
        while not self.stop_event.is_set():
            try:
                with monterosa.connect_ws(
                    user_agent_header=self.user_agent,
                    proxy=None,
                ) as ws:
                    self._ws = ws
                    monterosa.subscribe(
                        ws, self.event_id, user_agent=self.user_agent
                    )
                    backoff = 1.0
                    while not self.stop_event.is_set():
                        try:
                            raw = ws.recv(timeout=5)
                        except TimeoutError:
                            continue
                        if isinstance(raw, bytes):
                            raw = raw.decode("utf-8", errors="replace")
                        raw = str(raw)
                        for part in monterosa.split_frames(raw):
                            create = monterosa.parse_create_frame(part)
                            if create and create.get("poll_id") == self.poll_id:
                                self.store.apply_create(self.event_id, create)
                            meta = monterosa.parse_poll_frame(part)
                            if meta and meta.get("poll_id") == self.poll_id:
                                self.store.apply_poll_meta(self.event_id, meta)
                            feedback = monterosa.parse_feedback_frame(part)
                            if (
                                feedback
                                and feedback.get("poll_id") == self.poll_id
                            ):
                                snap = feedback_snapshot(feedback)
                                with self.lock:
                                    self.snapshot_data = snap
                                self.ready.set()
                                self.store.apply_feedback(
                                    self.event_id, feedback
                                )
            except Exception as exc:  # noqa: BLE001 - reconnect loop
                if self.stop_event.is_set():
                    break
                self.last_error = f"{type(exc).__name__}: {exc}"
                self.stop_event.wait(backoff)
                backoff = min(backoff * 2, 15.0)
            finally:
                self._ws = None

    def wait_stable(
        self, quiet_seconds: float = 1.0, timeout: float = 5.0
    ) -> dict | None:
        """Settle on the current snapshot.

        This is a baseline helper only: it can return after ``quiet_seconds``
        even when no new frame arrived.  After sending a vote, use
        ``wait_for_target`` instead.
        """
        deadline = time.monotonic() + timeout
        last = self.snapshot()
        last_change = time.monotonic()
        while time.monotonic() < deadline:
            time.sleep(0.2)
            current = self.snapshot()
            if current != last:
                last = current
                last_change = time.monotonic()
            elif current is not None and (
                time.monotonic() - last_change >= quiet_seconds
            ):
                break
        return self.snapshot()

    def wait_for_target(
        self,
        option_index: int,
        timeout: float,
        stop_event: threading.Event | None = None,
        min_delta: int = 1,
    ) -> tuple[dict | None, bool]:
        """Wait until this option increases by ``min_delta``, or timeout.

        Unlike ``wait_stable``, this treats the initial snapshot as a
        baseline and does not return just because that baseline is stable.
        The server aggregates /fb/ pushes every ~10-15s, so a post-vote wait
        must be measured from the vote, not from the last received frame.
        """
        initial = self.snapshot()
        initial_target = target_votes(initial, option_index)
        needed = max(1, int(min_delta))
        deadline = time.monotonic() + max(0.0, timeout)
        while time.monotonic() < deadline:
            if stop_event is not None and stop_event.is_set():
                break
            time.sleep(0.2)
            current = self.snapshot()
            if target_votes(current, option_index) >= initial_target + needed:
                return current, True
        return self.snapshot(), False


# ---------------------------------------------------------------------------
# Rate limiting / attempts
# ---------------------------------------------------------------------------


class Pacer:
    """Spaces attempt starts across worker threads."""

    def __init__(self, interval_ms: int) -> None:
        self.interval = max(0.0, interval_ms / 1000.0)
        self.lock = threading.Lock()
        self.next_at = 0.0

    def wait(self, stop_event: threading.Event) -> bool:
        if self.interval <= 0:
            return not stop_event.is_set()
        with self.lock:
            now = time.monotonic()
            target = max(now, self.next_at)
            self.next_at = target + self.interval
        delay = target - time.monotonic()
        if delay > 0:
            return not stop_event.wait(delay)
        return not stop_event.is_set()


def _vote_attempt(
    attempt_index: int,
    job: "VoteJob",
    pacer: Pacer,
    stop_event: threading.Event,
    client_profile: profiles.ClientProfile,
) -> dict:
    record: dict[str, Any] = {
        "run_id": job.run_id,
        "attempt": attempt_index,
        "started_at": now_ts(),
        "session_id": str(uuid.uuid4()),
        "status": "pending",
        "auth_ok": False,
        "subscribed": False,
        "feedback_before": None,
        "feedback_after": None,
        "vote_frame_sent": False,
        "error": None,
        "elapsed": None,
        "profile_id": client_profile.id,
        "tier": client_profile.tier,
        "transport": client_profile.tier,
        "tls_impersonate": client_profile.tls_impersonate,
        "browser": client_profile.browser,
        "ua_sent": client_profile.ua or job.user_agent,
        "origin_sent": client_profile.origin,
        "enmasse_client": client_profile.enmasse_client,
        "lvis_client": client_profile.lvis_client,
        "proxy_label": None,
        "close_code": None,
        "close_reason": None,
    }
    proxy_entry = job.proxy_for_attempt(attempt_index, client_profile)
    if proxy_entry is not None:
        record["proxy_label"] = proxy_entry.label
        record["proxy_scheme"] = proxy_entry.scheme
        record["proxy_has_auth"] = proxy_entry.has_auth
        record["proxy_attempted_label"] = proxy_entry.label
    if stop_event.is_set():
        record["status"] = "stopped"
        return record
    if not pacer.wait(stop_event):
        record["status"] = "stopped"
        return record

    started = time.monotonic()
    frames: list[str] = []
    session = None
    try:
        proxy_url = proxy_entry.url if proxy_entry else None
        try:
            attempt_transport = transport.open_transport(
                client_profile,
                proxy=proxy_url,
                session_id=record["session_id"],
            )
            session = attempt_transport.open()
        except Exception as exc:
            if (
                proxy_url
                and job.proxy_pool is not None
                and job.proxy_pool.allow_direct_fallback
            ):
                record["proxy_attempted_label"] = (
                    proxy_entry.label if proxy_entry else None
                )
                record["proxy_fallback"] = True
                record["proxy_fallback_reason"] = job.proxy_pool.redact(
                    f"{type(exc).__name__}: {exc}"
                )
                record["proxy_label"] = "direct (fallback)"
                attempt_transport = transport.open_transport(
                    client_profile,
                    proxy=None,
                    session_id=record["session_id"],
                )
                session = attempt_transport.open()
            else:
                raise
        with session:
            record["ua_sent"] = session.user_agent
            record["origin_sent"] = session.origin
            record["tls_impersonate"] = getattr(
                attempt_transport,
                "resolved_impersonate",
                record["tls_impersonate"],
            )
            session.send(session.build_auth_frame())
            if not monterosa.wait_for_auth(session, config.WS_AUTH_TIMEOUT):
                record["status"] = "no_auth"
                record["error"] = "authok timeout"
                return record
            record["auth_ok"] = True
            for frame in monterosa.build_subscribe_frames(
                job.poll["event_id"], config.PROJECT_ID
            ):
                session.send(frame)
            record["subscribed"] = True

            feedback = monterosa.wait_for_feedback(
                session,
                job.poll["poll_id"],
                timeout=config.WS_SUBSCRIBE_TIMEOUT,
                collect=frames,
            )
            if not feedback:
                record["status"] = "no_feedback"
                record["error"] = "target poll feedback timeout"
                return record
            record["feedback_before"] = {
                "votes": feedback.get("votes"),
                "total": feedback.get("total"),
                "revision": feedback.get("revision"),
            }

            vote_frame = monterosa.send_vote(
                session,
                job.poll["event_id"],
                job.poll["poll_id"],
                job.option_index,
                job.count_per_frame,
            )
            record["vote_frame_sent"] = True
            record["status"] = "sent"
            record["vote_frame"] = vote_frame

            # Wait for the server's broadcast if it arrives; the job's own
            # observer is the authoritative counter, this is extra evidence.
            after = monterosa.wait_for_feedback(
                session,
                job.poll["poll_id"],
                timeout=job.post_vote_wait_seconds,
                collect=frames,
            )
            if after:
                record["feedback_after"] = {
                    "votes": after.get("votes"),
                    "total": after.get("total"),
                    "revision": after.get("revision"),
                }
            record["frames_tail"] = [
                frame[:500] for frame in frames[-4:]
            ]
    except Exception as exc:  # noqa: BLE001 - one attempt failure
        # Once the vote frame is on the wire, a server-side close is not a
        # client failure.  The server may close to reject or simply after
        # accepting; only the observer's /fb/ delta can decide.  Counting this
        # as sent is essential when verifying a fix that closes the socket.
        close_code = getattr(session, "close_code", None)
        close_reason = getattr(session, "close_reason", None)
        if close_code is None:
            # websockets exposes the close frame on the exception (``rcvd``);
            # curl_cffi's WebSocketClosed carries the code itself.
            close_frame = getattr(exc, "rcvd", None)
            close_code = getattr(close_frame, "code", None)
            close_reason = getattr(close_frame, "reason", None)
        if close_code is None and type(exc).__name__.endswith(
            "WebSocketClosed"
        ):
            close_code = getattr(exc, "code", None)
        error_text = f"{type(exc).__name__}: {exc}"
        if job.proxy_pool is not None:
            error_text = job.proxy_pool.redact(error_text)
        if record.get("vote_frame_sent"):
            record["status"] = "sent"
            record["post_send_error"] = error_text
            if close_code is not None:
                record["close_code"] = close_code
            if close_reason:
                record["close_reason"] = str(close_reason)
        else:
            record["status"] = "error"
            record["error"] = error_text
            if close_code is not None:
                record["close_code"] = close_code
            if close_reason:
                record["close_reason"] = str(close_reason)
    finally:
        record["elapsed"] = round(time.monotonic() - started, 2)
        # Read after the context manager has closed the socket so a server
        # close code (e.g. 1008) is not overwritten by our local 1000.
        close_code = getattr(session, "close_code", None)
        close_reason = getattr(session, "close_reason", None)
        if close_code is not None:
            record["close_code"] = close_code
        if close_reason:
            record["close_reason"] = str(close_reason)
    return record


# ---------------------------------------------------------------------------
# Job
# ---------------------------------------------------------------------------


class VoteJob:
    def __init__(
        self,
        store: ToolState,
        poll: dict,
        mode: str = "reproduce",
        votes: int = config.DEFAULT_REPRODUCE_VOTES,
        verify_batch: int = config.DEFAULT_VERIFY_BATCH,
        option_index: int = 1,
        concurrency: int = config.DEFAULT_CONCURRENCY,
        delay_ms: int = config.DEFAULT_DELAY_MS,
        post_vote_wait_ms: int = config.DEFAULT_POST_VOTE_WAIT_MS,
        count_per_frame: int = 1,
        user_agent: str | None = None,
        client_profile: profiles.ClientProfile | None = None,
        client_profiles: list[profiles.ClientProfile] | None = None,
        client_mode: str = "single",
        compare_votes: int = config.DEFAULT_COMPARE_VOTES,
        realistic_timing: bool = False,
        proxy_pool: transport.ProxyPool | None = None,
        operator_note: str = "",
    ) -> None:
        self.store = store
        self.run_id = str(uuid.uuid4())
        self.poll = copy.deepcopy(poll)
        self.poll.pop("raw_frames", None)
        self.mode = mode  # reproduce | verify
        if self.mode not in ("reproduce", "verify"):
            raise ValueError(f"mode không hỗ trợ: {mode!r}")

        requested = max(1, int(votes))
        if requested > config.MAX_VOTES_PER_JOB:
            raise ValueError(
                f"Số vote {requested} vượt cap "
                f"{config.MAX_VOTES_PER_JOB}/job."
            )
        self.requested_votes = requested

        batch = max(1, int(verify_batch))
        max_batch = max(1, config.MAX_VOTES_PER_JOB - 1)
        if (
            self.mode == "verify"
            and 1 + batch > config.MAX_VOTES_PER_JOB
        ):
            raise ValueError(
                f"Batch B {batch} làm tổng A+B vượt cap "
                f"{config.MAX_VOTES_PER_JOB}/job."
            )
        if batch > max_batch:
            batch = max_batch
        self.verify_batch = batch

        self.option_index = int(option_index)
        self.concurrency = max(1, min(int(concurrency), config.MAX_CONCURRENCY))
        self.delay_ms = max(config.MIN_DELAY_MS, int(delay_ms))
        self.post_vote_wait_seconds = max(
            0.2, int(post_vote_wait_ms) / 1000.0
        )
        self.count_per_frame = max(1, int(count_per_frame))

        mode_value = str(client_mode).strip().lower()
        if mode_value not in ("single", "mix", "compare"):
            raise ValueError(f"client_mode không hỗ trợ: {client_mode!r}")
        if client_profiles:
            selected_profiles = list(client_profiles)
        elif client_profile is not None:
            selected_profiles = [client_profile]
        else:
            selected_profiles = [
                profiles.ClientProfile(
                    id="job-default",
                    label="Job default raw profile",
                    tier="raw",
                    ua=user_agent or config.DEFAULT_UA,
                    origin=config.WS_ORIGIN,
                    enmasse_client=config.ENMASSE_CLIENT,
                    lvis_client=config.LVIS_CLIENT,
                    extra_headers={},
                )
            ]
        for profile in selected_profiles:
            profiles.validate_profile(profile)
            if profile.tier == "browser":
                raise ValueError(
                    f"{profile.id}: T2 (Playwright) chưa triển khai "
                    "(Phase 7)."
                )
            available, reason = profiles.profile_availability(profile)
            if not available:
                raise ValueError(f"{profile.id}: {reason}")
        if mode_value == "single":
            selected_profiles = selected_profiles[:1]
        self.client_mode = mode_value
        self.client_profiles = selected_profiles
        self.client_profile = selected_profiles[0]
        self.verify_profile = self._pick_verify_profile()

        per_profile_votes = max(1, int(compare_votes))
        self.compare_votes = per_profile_votes
        self.compare_plan: list[dict] = []
        if mode_value == "compare":
            profile_ids = [profile.id for profile in selected_profiles]
            if len(profile_ids) != len(set(profile_ids)):
                raise ValueError("compare cần danh sách profile không trùng id")
            if not any(
                profile.id != self.verify_profile.id
                for profile in selected_profiles
            ):
                raise ValueError(
                    "compare cần ít nhất một profile ngoài baseline control"
                )
            profiles.validate_profile(self.verify_profile)
            available, reason = profiles.profile_availability(
                self.verify_profile
            )
            if not available:
                raise ValueError(
                    f"{self.verify_profile.id}: {reason}"
                )
            plan = build_compare_plan(
                selected_profiles, self.verify_profile
            )
            total = per_profile_votes * len(plan)
            if total > config.MAX_VOTES_PER_JOB:
                raise ValueError(
                    f"Compare cần {total} vote "
                    f"({per_profile_votes} × {len(plan)} cell), vượt cap "
                    f"{config.MAX_VOTES_PER_JOB}/job."
                )
            self.compare_plan = plan

        self.user_agent = (
            self.client_profile.ua or user_agent or config.DEFAULT_UA
        )
        self.realistic_timing = bool(realistic_timing)
        if proxy_pool is not None and not isinstance(
            proxy_pool, transport.ProxyPool
        ):
            raise TypeError("proxy_pool phải là transport.ProxyPool")
        self.proxy_pool = proxy_pool
        self.operator_note = operator_note
        self.frame_format = config.VOTE_FRAME_FORMAT
        self.vulnerable_baseline = self.store.get_vulnerable_baseline(
            self.poll["event_id"], self.poll["poll_id"]
        )

        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.status = "idle"
        self.phase = "Chưa chạy"
        self.started_at: int | None = None
        self.finished_at: int | None = None
        self.attempt_target = 0
        self.attempted = 0
        self.sent = 0
        self.error_count = 0
        self.stopped_count = 0
        self.attempts: list[dict] = []
        self.baseline: dict | None = None
        self.final: dict | None = None
        self.steps: list[dict] = []
        self.cells: list[dict] = []
        self.compare_summary: dict | None = None
        self.verdict = None
        self.verdict_detail = ""
        self.error: str | None = None
        self.observer: CountObserver | None = None
        self.log_path = self._make_log_path()
        self._log_lock = threading.Lock()

    def _pick_verify_profile(self) -> profiles.ClientProfile:
        """A–B must keep using the baseline control profile."""
        for profile in self.client_profiles:
            if profile.id == profiles.BASELINE_PROFILE_ID:
                return profile
        try:
            return profiles.baseline_profile()
        except KeyError:
            return self.client_profiles[0]

    def profile_for_attempt(self, attempt_index: int) -> profiles.ClientProfile:
        """Return the profile for one reproduce attempt.

        Attempt indexes are unique and sequential, so round-robin is
        deterministic without a shared mutable cursor.
        """
        if self.client_mode == "mix":
            return profiles.pick_profile(
                self.client_profiles, attempt_index - 1
            )
        return self.client_profiles[0]

    @property
    def proxy_mode(self) -> str:
        return self.proxy_pool.mode if self.proxy_pool else "direct"

    @property
    def proxy_count(self) -> int:
        return len(self.proxy_pool.entries) if self.proxy_pool else 0

    def proxy_for_attempt(
        self,
        attempt_index: int,
        client_profile: profiles.ClientProfile | None = None,
    ) -> transport.ProxyEntry | None:
        """Return the proxy entry for one attempt (``None`` = direct)."""
        if self.proxy_pool is None or self.proxy_mode == "direct":
            return None
        profile = client_profile or self.client_profile
        profile_index = len(self.client_profiles)
        for index, item in enumerate(self.client_profiles):
            if item.id == profile.id:
                profile_index = index
                break
        return self.proxy_pool.select(
            attempt_index=attempt_index,
            profile=profile,
            profile_index=profile_index,
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        with self.lock:
            if self.status in ("running",):
                return
            self.status = "running"
            self.phase = "Đang kết nối observer"
            self.started_at = now_ts()
        self._log(
            {
                "type": "job_start",
                "run_id": self.run_id,
                "started_at": now_ts(),
                "mode": self.mode,
                "poll": self.poll,
                "option_index": self.option_index,
                "frame_format": self.frame_format,
                "vulnerable_baseline": self.vulnerable_baseline,
                "requested_votes": self.requested_votes,
                "verify_batch": self.verify_batch,
                "compare_votes": self.compare_votes,
                "compare_plan": [
                    {
                        "profile_id": cell["profile"].id,
                        "tier": cell["profile"].tier,
                        "is_control": cell["is_control"],
                        "control_phase": cell["control_phase"],
                    }
                    for cell in self.compare_plan
                ],
                "concurrency": self.concurrency,
                "delay_ms": self.delay_ms,
                "post_vote_wait_ms": int(self.post_vote_wait_seconds * 1000),
                "count_per_frame": self.count_per_frame,
                "client_profile": self.client_profile.to_dict(),
                "client_mode": self.client_mode,
                "client_profiles": [
                    profile.to_dict() for profile in self.client_profiles
                ],
                "verify_profile": self.verify_profile.to_dict(),
                "realistic_timing": self.realistic_timing,
                "proxy_mode": self.proxy_mode,
                "proxy_count": self.proxy_count,
                "proxy_labels": (
                    self.proxy_pool.labels() if self.proxy_pool else []
                ),
                "allow_direct_fallback": bool(
                    self.proxy_pool
                    and self.proxy_pool.allow_direct_fallback
                ),
                "operator_note": self.operator_note,
            }
        )
        thread = threading.Thread(
            target=self._run, daemon=True, name=f"motm-job-{self.poll['poll_id']}"
        )
        thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.observer:
            self.observer.stop()
        with self.lock:
            if self.status == "running":
                self.phase = "Đang dừng…"

    def is_running(self) -> bool:
        with self.lock:
            return self.status == "running"

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def _run(self) -> None:
        observer = CountObserver(
            self.store,
            self.poll["event_id"],
            int(self.poll["poll_id"]),
            self.user_agent,
        )
        self.observer = observer
        if (
            self.proxy_pool is not None
            and self.proxy_mode != "direct"
            and config.PROXY_CHECK
        ):
            with self.lock:
                self.phase = "Đang kiểm tra proxy"
            try:
                results = self.proxy_pool.check()
                self._log(
                    {
                        "type": "proxy_check",
                        "at": now_ts(),
                        "timeout": config.PROXY_CHECK_TIMEOUT,
                        "results": results,
                    }
                )
            except Exception as exc:  # noqa: BLE001 - check is advisory
                self._log(
                    {
                        "type": "proxy_check_error",
                        "at": now_ts(),
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
        observer.start()
        try:
            if not observer.wait_ready(20.0):
                raise RuntimeError(
                    "Không nhận được bảng vote live từ server sau 20s"
                )
            baseline = observer.wait_stable(quiet_seconds=1.0, timeout=5.0)
            if baseline is None:
                raise RuntimeError("Không có baseline vote live")
            with self.lock:
                self.baseline = copy.deepcopy(baseline)

            if self.client_mode == "compare":
                self._run_compare(observer)
            elif self.mode == "verify":
                self._run_verify(observer)
            else:
                self._run_reproduce(observer)
        except Exception as exc:  # noqa: BLE001
            with self.lock:
                self.status = "error"
                self.error = f"{type(exc).__name__}: {exc}"
                self.phase = "Lỗi"
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = self.error
            self._log(
                {"type": "job_error", "error": self.error, "at": now_ts()}
            )
        finally:
            observer.stop()
            with self.lock:
                if self.finished_at is None:
                    self.finished_at = now_ts()
                if self.status == "running":
                    self.status = "stopped"
                    self.phase = "Đã dừng"
                    if self.verdict is None:
                        self.verdict = "INCONCLUSIVE"
                        self.verdict_detail = "Job bị dừng trước khi hoàn tất"
            self._log(self.snapshot(include_attempts=False))
            try:
                observer.join(timeout=3)
            except Exception:  # noqa: BLE001
                pass

    def _run_reproduce(self, observer: CountObserver) -> None:
        with self.lock:
            self.phase = f"Đang bơm {self.requested_votes} vote"
            self.attempt_target = self.requested_votes
        baseline = self.baseline or observer.snapshot()
        self._log(
            {
                "type": "step_start",
                "step": "reproduce",
                "baseline": baseline,
                "requested": self.requested_votes,
            }
        )
        before = self._stats_marker()
        self._run_attempts(self.requested_votes, observer)
        final, target_changed, final_source, fresh_ok = (
            self._wait_final_snapshot(
                observer,
                baseline,
                expected_delta=max(1, self.sent * self.count_per_frame),
            )
        )
        self._finish_step(
            "reproduce",
            baseline,
            final,
            self._stats_since(before),
            target_changed=target_changed,
            final_source=final_source,
            fresh_ok=fresh_ok,
        )
        self._decide_reproduce(
            baseline,
            final,
            fresh_ok=fresh_ok,
        )
        with self.lock:
            self.final = copy.deepcopy(final)
            self.status = "stopped" if self.stop_event.is_set() else "done"
            self.phase = "Hoàn tất"

    def _run_verify(self, observer: CountObserver) -> None:
        with self.lock:
            self.attempt_target = 1 + self.verify_batch
            self.phase = "Bước A — 1 vote mới"

        baseline_a = observer.wait_stable(quiet_seconds=1.0, timeout=5.0)
        self._log(
            {
                "type": "step_start",
                "step": "A",
                "baseline": baseline_a,
                "requested": 1,
            }
        )
        before_a = self._stats_marker()
        self._run_attempts(
            1, observer, label="A", forced_profile=self.verify_profile
        )
        final_a, changed_a, source_a, fresh_ok_a = (
            self._wait_final_snapshot(
                observer,
                baseline_a,
                expected_delta=max(1, self.count_per_frame),
            )
        )
        step_a = self._finish_step(
            "A — 1 vote mới",
            baseline_a,
            final_a,
            self._stats_since(before_a),
            target_changed=changed_a,
            final_source=source_a,
            fresh_ok=fresh_ok_a,
        )

        with self.lock:
            self.phase = f"Bước B — batch {self.verify_batch} vote"
        baseline_b = observer.wait_stable(quiet_seconds=1.0, timeout=5.0)
        self._log(
            {
                "type": "step_start",
                "step": "B",
                "baseline": baseline_b,
                "requested": self.verify_batch,
            }
        )
        before_b = self._stats_marker()
        self._run_attempts(
            self.verify_batch,
            observer,
            label="B",
            forced_profile=self.verify_profile,
        )
        final_b, changed_b, source_b, fresh_ok_b = (
            self._wait_final_snapshot(
                observer,
                baseline_b,
                expected_delta=max(
                    1, self.verify_batch * self.count_per_frame
                ),
            )
        )
        step_b = self._finish_step(
            f"B — batch {self.verify_batch} vote",
            baseline_b,
            final_b,
            self._stats_since(before_b),
            target_changed=changed_b,
            final_source=source_b,
            fresh_ok=fresh_ok_b,
        )

        self._decide_verify(step_a, step_b)
        with self.lock:
            self.final = copy.deepcopy(final_b)
            self.status = "stopped" if self.stop_event.is_set() else "done"
            self.phase = "Hoàn tất"

    def _run_compare(self, observer: CountObserver) -> None:
        """Run one measurement cell per profile plus start/end controls."""
        plan = self.compare_plan
        with self.lock:
            self.attempt_target = self.compare_votes * len(plan)
            self.phase = (
                f"Compare: {len(plan)} cell × {self.compare_votes} vote"
            )
        control_cell: dict | None = None
        for cell_index, spec in enumerate(plan, start=1):
            if self.stop_event.is_set():
                break
            profile = spec["profile"]
            cell_key = f"cell-{cell_index}"
            with self.lock:
                self.phase = (
                    f"Cell {cell_index}/{len(plan)} — {profile.id}"
                )
            baseline = observer.wait_stable(quiet_seconds=1.0, timeout=5.0)
            if baseline is None:
                baseline = observer.snapshot()
            self._log(
                {
                    "type": "cell_start",
                    "run_id": self.run_id,
                    "cell_index": cell_index,
                    "cell_key": cell_key,
                    "profile_id": profile.id,
                    "tier": profile.tier,
                    "is_control": spec["is_control"],
                    "control_phase": spec["control_phase"],
                    "requested": self.compare_votes,
                    "option_index": self.option_index,
                    "baseline": baseline,
                }
            )
            started = time.monotonic()
            before = self._stats_marker()
            records = self._run_attempts(
                self.compare_votes,
                observer,
                label=cell_key,
                forced_profile=profile,
            )
            sent = sum(
                1 for record in records if record.get("status") == "sent"
            )
            expected = max(1, sent * self.count_per_frame)
            final, _changed, source, fresh_ok = self._wait_final_snapshot(
                observer, baseline, expected_delta=expected
            )
            stats = self._stats_since(before)
            delta = self._delta(baseline, final)
            close_codes: dict[str, int] = {}
            for record in records:
                code = record.get("close_code")
                if code is None:
                    continue
                key = str(code)
                close_codes[key] = close_codes.get(key, 0) + 1
            result = {
                "run_id": self.run_id,
                "cell_index": cell_index,
                "cell_key": cell_key,
                "profile_id": profile.id,
                "profile_label": profile.label,
                "tier": profile.tier,
                "transport": profile.tier,
                "is_control": spec["is_control"],
                "control_phase": spec["control_phase"],
                "requested": self.compare_votes,
                "attempted": stats["attempted"],
                "sent": stats["sent"],
                "auth_ok": sum(
                    1 for record in records if record.get("auth_ok")
                ),
                "session_ids": [
                    record.get("session_id")
                    for record in records
                    if record.get("session_id")
                ],
                "errors": stats["errors"],
                "closed": stats["closed"],
                "baseline": baseline,
                "final": final,
                "delta": delta,
                "close_codes": close_codes,
                "fresh_ok": fresh_ok,
                "final_source": source,
                "elapsed": round(time.monotonic() - started, 2),
            }
            if control_cell is None and spec["is_control"]:
                control_cell = result
            self._apply_cell_verdict(result, control_cell)
            with self.lock:
                self.cells.append(result)
            self._log({"type": "cell_result", **result})
        self._decide_compare(list(self.cells))
        with self.lock:
            self.final = (
                copy.deepcopy(self.cells[-1]["final"])
                if self.cells
                else None
            )
            self.status = (
                "stopped" if self.stop_event.is_set() else "done"
            )
            self.phase = "Hoàn tất"

    def _cell_verdict(
        self,
        cell: dict,
        control_cell: dict | None,
    ) -> tuple[str, str]:
        """Return ``(verdict, detail)`` for one compare cell."""
        delta = cell.get("delta") or {}
        target = delta.get("target")
        other = int(delta.get("other") or 0)
        sent = int(cell.get("sent") or 0)
        expected = max(1, sent * max(1, self.count_per_frame))
        fresh_ok = bool(cell.get("fresh_ok"))
        errors = int(cell.get("errors") or 0)
        if target is None:
            return "INCONCLUSIVE", "Thiếu baseline/final để đo delta."
        if sent <= 0:
            return "INCONCLUSIVE", "Không attempt nào gửi được vote."
        if cell.get("is_control"):
            if target <= 0:
                return (
                    "INCONCLUSIVE",
                    f"Control không tăng (0/{expected}); campaign không có "
                    "tham chiếu hợp lệ.",
                )
            if target < expected:
                return (
                    "PARTIAL",
                    f"Control chỉ tăng {target}/{expected}; backend có thể "
                    "đang rate-limit toàn bộ.",
                )
            return (
                "NOT_DETECTED",
                f"Control tăng {target}/{expected} — vote được cộng.",
            )
        if control_cell is None:
            return "INCONCLUSIVE", "Chưa có cell control để so sánh."
        control_delta = (control_cell.get("delta") or {}).get("target")
        control_sent = int(control_cell.get("sent") or 0)
        if (
            control_delta is None
            or int(control_delta) <= 0
            or control_sent <= 0
        ):
            return (
                "INCONCLUSIVE",
                "Control không tăng hoặc thiếu delta; không thể kết luận "
                "profile này bị xử lý khác.",
            )
        control_delta = int(control_delta)
        if target <= 0:
            if not fresh_ok:
                return (
                    "INCONCLUSIVE",
                    "0 delta nhưng không lấy được fresh /fb/ để xác nhận.",
                )
            if errors:
                return (
                    "INCONCLUSIVE",
                    f"0 delta nhưng có {errors} attempt lỗi; chưa đủ bằng "
                    "chứng.",
                )
            if other > 0:
                return (
                    "INCONCLUSIVE",
                    "Option mục tiêu không tăng nhưng option khác tăng "
                    f"{other}.",
                )
            return (
                "DETECTED",
                f"0/{expected} vote được cộng trong khi control +"
                f"{control_delta}; backend xử lý khác profile này.",
            )
        control_expected = max(
            1, control_sent * max(1, self.count_per_frame)
        )
        cell_ratio = target / expected
        control_ratio = control_delta / control_expected
        if cell_ratio >= 0.8 * control_ratio:
            return (
                "NOT_DETECTED",
                f"{target}/{expected} vote được cộng, tương đương control "
                f"+{control_delta}/{control_expected}.",
            )
        return (
            "PARTIAL",
            f"Chỉ {target}/{expected} vote được cộng (control +"
            f"{control_delta}/{control_expected}); rate-limit một phần.",
        )

    def _apply_cell_verdict(
        self,
        cell: dict,
        control_cell: dict | None,
    ) -> tuple[str, str]:
        verdict, detail = self._cell_verdict(cell, control_cell)
        cell["verdict"] = verdict
        cell["verdict_detail"] = detail
        return verdict, detail

    @staticmethod
    def _cell_summary(cell: dict | None) -> dict | None:
        if cell is None:
            return None
        delta = cell.get("delta") or {}
        return {
            "profile_id": cell.get("profile_id"),
            "tier": cell.get("tier"),
            "is_control": bool(cell.get("is_control")),
            "control_phase": cell.get("control_phase"),
            "requested": cell.get("requested"),
            "sent": cell.get("sent"),
            "auth_ok": cell.get("auth_ok"),
            "session_ids": list(cell.get("session_ids") or []),
            "errors": cell.get("errors"),
            "closed": cell.get("closed"),
            "delta": delta.get("target"),
            "delta_total": delta.get("total"),
            "delta_other": delta.get("other"),
            "close_codes": dict(cell.get("close_codes") or {}),
            "fresh_ok": bool(cell.get("fresh_ok")),
            "verdict": cell.get("verdict"),
            "verdict_detail": cell.get("verdict_detail"),
        }

    def _decide_compare(self, cells: list[dict]) -> None:
        """Aggregate per-profile cells against the start control."""
        controls = [cell for cell in cells if cell.get("is_control")]
        profile_cells = [
            cell for cell in cells if not cell.get("is_control")
        ]
        start = next(
            (
                cell
                for cell in controls
                if cell.get("control_phase") == "start"
            ),
            None,
        )
        end = next(
            (
                cell
                for cell in controls
                if cell.get("control_phase") == "end"
            ),
            None,
        )

        # Recompute every cell now that the start control is known.
        for cell in cells:
            self._apply_cell_verdict(cell, start)

        control_delta = (
            (start.get("delta") or {}).get("target") if start else None
        )
        control_end_delta = (
            (end.get("delta") or {}).get("target") if end else None
        )
        detected = [
            cell for cell in profile_cells
            if cell.get("verdict") == "DETECTED"
        ]
        partial = [
            cell for cell in profile_cells
            if cell.get("verdict") == "PARTIAL"
        ]
        not_detected = [
            cell for cell in profile_cells
            if cell.get("verdict") == "NOT_DETECTED"
        ]
        inconclusive = [
            cell for cell in profile_cells
            if cell.get("verdict") == "INCONCLUSIVE"
        ]
        summary = {
            "control_profile": self.verify_profile.id,
            "control_start": self._cell_summary(start),
            "control_end": self._cell_summary(end),
            "control_delta": control_delta,
            "control_end_delta": control_end_delta,
            "profiles": [
                self._cell_summary(cell) for cell in profile_cells
            ],
            "detected": [cell.get("profile_id") for cell in detected],
            "partial": [cell.get("profile_id") for cell in partial],
            "not_detected": [
                cell.get("profile_id") for cell in not_detected
            ],
            "inconclusive": [
                cell.get("profile_id") for cell in inconclusive
            ],
        }

        def fmt_cells(items: list[dict]) -> str:
            return ", ".join(
                f"{cell.get('profile_id')} Δ"
                f"{(cell.get('delta') or {}).get('target')}"
                for cell in items
            )

        with self.lock:
            self.compare_summary = summary
            if (
                start is None
                or control_delta is None
                or int(control_delta) <= 0
            ):
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Control đầu không tăng hoặc thiếu delta; không thể "
                    "so sánh profile nào bị xử lý khác."
                )
            elif end is None and self.stop_event.is_set():
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Campaign bị dừng trước khi chạy control cuối; "
                    "không đủ dữ liệu để kết luận."
                )
            elif (
                end is not None
                and (
                    control_end_delta is None
                    or int(control_end_delta) <= 0
                )
            ):
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    f"Control cuối không tăng (Δ{control_end_delta}) dù "
                    f"control đầu +{control_delta}; campaign không ổn định."
                )
            elif detected:
                self.verdict = "DETECTED"
                self.verdict_detail = (
                    f"Control +{control_delta}; profile bị giảm delta: "
                    f"{fmt_cells(detected)}."
                )
            elif partial:
                self.verdict = "PARTIAL"
                self.verdict_detail = (
                    f"Control +{control_delta}; profile chỉ được cộng một "
                    f"phần: {fmt_cells(partial)}."
                )
            elif profile_cells and len(not_detected) == len(profile_cells):
                self.verdict = "NOT_DETECTED"
                self.verdict_detail = (
                    f"Tất cả {len(profile_cells)} profile tăng tương đương "
                    f"control (+{control_delta}); chưa thấy khác biệt client."
                )
            else:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Có cell không kết luận được: "
                    f"{fmt_cells(inconclusive)}."
                )

    def _wait_final_snapshot(
        self,
        observer: CountObserver,
        baseline: dict | None,
        expected_delta: int | None = None,
    ) -> tuple[dict | None, bool, str, bool]:
        """Wait for the aggregated /fb/ update, then take a fresh read.

        ``expected_delta`` is the number of votes just sent.  Waiting only
        for the first +1 is too early for a batch: the server aggregates
        /fb/ in chunks, so a mix job can look partial while more votes are
        still being counted.  We therefore wait for the expected delta (or
        the configured timeout) before the fresh read.

        Returns ``(final_snapshot, target_changed, source, fresh_ok)``.
        ``source`` is ``"observer"``, ``"fresh"`` or ``"none"``.  A failed
        fresh subscription makes a negative verdict inconclusive.
        """
        base_target = target_votes(baseline, self.option_index)
        observed = observer.snapshot()
        observed_target = target_votes(observed, self.option_index)
        wanted = max(1, int(expected_delta or 1))
        current_delta = observed_target - base_target
        if current_delta >= wanted:
            observed_change = True
        else:
            observed, observed_change = observer.wait_for_target(
                self.option_index,
                config.VOTE_FEEDBACK_TIMEOUT,
                self.stop_event,
                min_delta=max(1, wanted - max(0, current_delta)),
            )

        fresh = None
        fresh_ok = False
        if not self.stop_event.is_set():
            try:
                feedback = monterosa.fetch_feedback(
                    self.poll["event_id"],
                    self.poll["poll_id"],
                    timeout=config.WS_SUBSCRIBE_TIMEOUT,
                    user_agent=self.user_agent,
                )
                if feedback:
                    fresh = feedback_snapshot(feedback)
                    fresh_ok = True
            except Exception as exc:  # noqa: BLE001 - reported, not fatal
                self._log(
                    {
                        "type": "fresh_snapshot_error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "at": now_ts(),
                    }
                )

        observed_target = target_votes(observed, self.option_index)
        fresh_target = target_votes(fresh, self.option_index)
        if fresh is not None and fresh_target >= observed_target:
            final = fresh
            source = "fresh"
        else:
            final = observed
            source = "observer" if observed is not None else "none"

        if final is None:
            return None, False, "none", fresh_ok

        changed = target_votes(final, self.option_index) != base_target
        # A fresh subscription should be current; if it raced ahead of the
        # observer and returned an older count, keep the higher observer read.
        if observed_change and observed_target > fresh_target:
            final = observed
            source = "observer"
            changed = True
        return final, changed, source, fresh_ok

    # ------------------------------------------------------------------
    # Batch helpers
    # ------------------------------------------------------------------

    def _run_attempts(
        self,
        count: int,
        observer: CountObserver,
        label: str | None = None,
        forced_profile: profiles.ClientProfile | None = None,
    ) -> list[dict]:
        if count <= 0:
            return []
        pacer = Pacer(self.delay_ms)
        records: list[dict] = []
        start_offset = self.attempted
        with ThreadPoolExecutor(
            max_workers=max(1, min(self.concurrency, count))
        ) as pool:
            futures = [
                pool.submit(
                    self._worker_attempt,
                    start_offset + index + 1,
                    pacer,
                    forced_profile
                    or self.profile_for_attempt(start_offset + index + 1),
                )
                for index in range(count)
            ]
            for future in futures:
                try:
                    record = future.result()
                except Exception as exc:  # noqa: BLE001
                    record = {
                        "attempt": -1,
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                records.append(record)
        # Progress is updated by the worker; keep a final stable snapshot.
        with self.lock:
            self.phase = (
                f"Hoàn tất {label}" if label else "Hoàn tất batch"
            )
        return records

    def _worker_attempt(
        self,
        index: int,
        pacer: Pacer,
        client_profile: profiles.ClientProfile,
    ) -> dict:
        with self.lock:
            self.attempted += 1
        record = _vote_attempt(
            index, self, pacer, self.stop_event, client_profile
        )
        with self.lock:
            if record.get("status") == "sent":
                self.sent += 1
            elif record.get("status") == "stopped":
                self.stopped_count += 1
            else:
                self.error_count += 1
            self.attempts.append(record)
            self.phase = (
                f"Đã gửi {self.sent}/{self.attempt_target} — "
                f"lỗi {self.error_count}"
            )
        self._log({"type": "attempt", **record})
        return record

    def _stats_marker(self) -> tuple[int, int, int, int]:
        with self.lock:
            attempted = self.attempted
            sent = self.sent
            errors = self.error_count
        return (
            attempted,
            sent,
            errors,
            self._post_send_closed_count(),
        )

    def _stats_since(self, before: tuple[int, int, int, int]) -> dict:
        with self.lock:
            attempted = self.attempted - before[0]
            sent = self.sent - before[1]
            errors = self.error_count - before[2]
        closed = self._post_send_closed_count() - before[3]
        return {
            "attempted": attempted,
            "sent": sent,
            "errors": errors,
            "closed": max(0, closed),
        }

    def _finish_step(
        self,
        name: str,
        baseline: dict | None,
        final: dict | None,
        stats: dict | None = None,
        **extra,
    ) -> dict:
        delta = self._delta(baseline, final)
        stats = stats or {
            "attempted": self.attempted,
            "sent": self.sent,
            "errors": self.error_count,
            "closed": self._post_send_closed_count(),
        }
        step = {
            "name": name,
            "baseline": baseline,
            "final": final,
            "delta": delta,
            "attempted": stats.get("attempted", 0),
            "sent": stats.get("sent", 0),
            "errors": stats.get("errors", 0),
            "closed": stats.get("closed", 0),
        }
        step.update(extra)
        with self.lock:
            self.steps.append(step)
        self._log({"type": "step_result", **step})
        return step

    def _delta(self, baseline: dict | None, final: dict | None) -> dict:
        if not baseline or not final:
            return {
                "target": None,
                "total": None,
                "other": None,
                "target_percentage": None,
            }
        base_votes = list(baseline.get("votes") or [])
        final_votes = list(final.get("votes") or [])
        option_offset = self.option_index - 1
        length = max(len(base_votes), len(final_votes), self.option_index)
        base_votes += [0] * (length - len(base_votes))
        final_votes += [0] * (length - len(final_votes))
        target = final_votes[option_offset] - base_votes[option_offset]
        total = int(final.get("total") or 0) - int(
            baseline.get("total") or 0
        )
        return {
            "target": target,
            "total": total,
            "other": total - target,
            "target_votes": final_votes[option_offset],
            "baseline_target": base_votes[option_offset],
            "total_votes": int(final.get("total") or 0),
            "baseline_total": int(baseline.get("total") or 0),
        }

    def _post_send_closed_count(self) -> int:
        with self.lock:
            return sum(
                1 for item in self.attempts if item.get("post_send_error")
            )

    def _decide_reproduce(
        self,
        baseline: dict | None,
        final: dict | None,
        fresh_ok: bool,
    ) -> None:
        delta = self._delta(baseline, final)
        target = delta.get("target")
        expected = self.requested_votes
        with self.lock:
            sent = self.sent
            closed = self._post_send_closed_count()
            accepted = max(0, sent - closed)
            if target is None:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Thiếu baseline/final từ observer hoặc fresh snapshot."
                )
            elif target > 0 and accepted == 0:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    f"Option {self.option_index} tăng {target} vote nhưng "
                    "không có attempt nào được server chấp nhận; có thể là "
                    "vote organic hoặc frame bị reject. Không ghi baseline."
                )
            elif target > 0:
                effective = max(1, accepted)
                if target >= min(expected, effective):
                    self.verdict = "VULNERABLE"
                else:
                    self.verdict = "VULNERABLE (một phần)"
                self.verdict_detail = (
                    f"Option {self.option_index} tăng {target} vote sau "
                    f"{sent}/{expected} attempt đã gửi. Tổng poll tăng "
                    f"{delta.get('total')}."
                )
                self.vulnerable_baseline = (
                    self.store.record_vulnerable_baseline(
                        event_id=self.poll["event_id"],
                        poll_id=self.poll["poll_id"],
                        option_index=self.option_index,
                        frame_format=self.frame_format,
                        detail=self.verdict_detail,
                    )
                )
            elif sent > 0 and closed >= sent:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    f"Toàn bộ {closed}/{sent} connection bị server đóng "
                    "ngay sau frame vote; frame có thể bị reject hoặc "
                    "anonymous path bị chặn. Không thể kết luận."
                )
            elif not fresh_ok:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Không lấy được fresh /fb/ sau khi vote; không đủ "
                    "bằng chứng để kết luận BLOCKED."
                )
            elif delta.get("other"):
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    f"Option mục tiêu không tăng nhưng option khác tăng "
                    f"{delta.get('other')} vote. Có thể sai index/element "
                    f"hoặc có vote organic."
                )
            elif accepted >= expected and self.error_count == 0:
                self.verdict = "BLOCKED"
                self.verdict_detail = (
                    f"Không quan sát thấy vote nào được cộng sau {sent} "
                    f"attempt đã gửi (đã chờ phản hồi "
                    f"{int(config.VOTE_FEEDBACK_TIMEOUT)}s + fresh snapshot)."
                )
            else:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    f"Chưa đủ bằng chứng: gửi {sent}/{expected}, "
                    f"accepted {accepted}, lỗi {self.error_count}, "
                    f"delta option {target}."
                )
            if closed and "bị server đóng" not in self.verdict_detail:
                self.verdict_detail += (
                    f" {closed} connection bị server đóng ngay sau khi gửi "
                    "frame vote."
                )

    def _decide_verify(self, step_a: dict, step_b: dict) -> None:
        delta_a = step_a.get("delta") or {}
        delta_b = step_b.get("delta") or {}
        target_a = delta_a.get("target")
        target_b = delta_b.get("target")
        other_a = delta_a.get("other") or 0
        other_b = delta_b.get("other") or 0
        expected_a = 1
        expected_b = self.verify_batch
        sent_a = int(step_a.get("sent") or 0)
        sent_b = int(step_b.get("sent") or 0)
        closed_a = int(step_a.get("closed") or 0)
        closed_b = int(step_b.get("closed") or 0)
        errors = int(step_a.get("errors") or 0) + int(
            step_b.get("errors") or 0
        )
        sent = sent_a + sent_b
        expected = expected_a + expected_b
        with self.lock:
            if target_a is None or target_b is None:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Thiếu baseline/final từ observer hoặc fresh snapshot."
                )
            elif target_a > 0 or target_b > 0:
                accepted = max(1, sent - closed_a - closed_b)
                if target_a + target_b >= min(expected, accepted):
                    self.verdict = "STILL VULNERABLE"
                else:
                    self.verdict = "PARTIAL"
                self.verdict_detail = (
                    f"A tăng {target_a} vote (kỳ vọng 0 sau fix), "
                    f"B tăng {target_b} vote (kỳ vọng 0 sau fix)."
                )
            elif not (step_a.get("fresh_ok") and step_b.get("fresh_ok")):
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Không lấy được fresh /fb/ cho cả A và B; không đủ "
                    "bằng chứng để kết luận FIXED."
                )
            elif other_a or other_b:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    "Option mục tiêu không tăng nhưng option khác tăng "
                    f"(A {other_a}, B {other_b}). Kiểm tra lại index/element "
                    "hoặc loại trừ vote organic."
                )
            elif (
                sent_a >= expected_a
                and sent_b >= expected_b
                and errors == 0
            ):
                baseline = self.store.get_vulnerable_baseline(
                    self.poll["event_id"], self.poll["poll_id"]
                )
                same_option = (
                    baseline is not None
                    and int(baseline.get("option_index") or 0)
                    == self.option_index
                )
                same_format = (
                    baseline is not None
                    and baseline.get("frame_format") == self.frame_format
                )
                if not baseline or not same_option or not same_format:
                    self.verdict = "INCONCLUSIVE"
                    self.verdict_detail = (
                        "0 delta ở A và B nhưng chưa có baseline vulnerable "
                        "cùng poll/option/frame format. Chạy 'Tái hiện' "
                        "trước khi kết luận FIXED."
                    )
                else:
                    self.vulnerable_baseline = baseline
                    if closed_a or closed_b:
                        self.verdict = "FIXED"
                        self.verdict_detail = (
                            f"0 delta sau A+B; {closed_a + closed_b} "
                            "connection bị server đóng sau vote (anonymous "
                            "path bị chặn)."
                        )
                    else:
                        self.verdict = "FIXED"
                        self.verdict_detail = (
                            f"Đã gửi {sent} vote mới nhưng option mục tiêu "
                            f"không tăng ở cả bước A và B."
                        )
            else:
                self.verdict = "INCONCLUSIVE"
                self.verdict_detail = (
                    f"Chưa thể kết luận: gửi A {sent_a}/{expected_a}, "
                    f"B {sent_b}/{expected_b}, lỗi {errors}."
                )
            closed_after_send = self._post_send_closed_count()
            if (
                closed_after_send
                and self.verdict
                in ("PARTIAL", "STILL VULNERABLE", "INCONCLUSIVE", "FIXED")
                and "bị server đóng" not in self.verdict_detail
            ):
                self.verdict_detail += (
                    f" {closed_after_send} connection bị server đóng ngay "
                    "sau khi gửi frame vote."
                )

    # ------------------------------------------------------------------
    # Snapshot / logging
    # ------------------------------------------------------------------

    def snapshot(self, include_attempts: bool = True) -> dict:
        with self.lock:
            data = {
                "run_id": self.run_id,
                "mode": self.mode,
                "status": self.status,
                "phase": self.phase,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "attempt_target": self.attempt_target,
                "attempted": self.attempted,
                "sent": self.sent,
                "error_count": self.error_count,
                "stopped_count": self.stopped_count,
                "post_send_closed": sum(
                    1 for item in self.attempts if item.get("post_send_error")
                ),
                "baseline": copy.deepcopy(self.baseline),
                "final": copy.deepcopy(self.final),
                "steps": copy.deepcopy(self.steps),
                "cells": copy.deepcopy(self.cells),
                "compare_votes": self.compare_votes,
                "compare_plan": [
                    {
                        "profile_id": cell["profile"].id,
                        "tier": cell["profile"].tier,
                        "is_control": cell["is_control"],
                        "control_phase": cell["control_phase"],
                    }
                    for cell in self.compare_plan
                ],
                "compare_summary": copy.deepcopy(self.compare_summary),
                "verdict": self.verdict,
                "verdict_detail": self.verdict_detail,
                "error": self.error,
                "poll": copy.deepcopy(self.poll),
                "option_index": self.option_index,
                "frame_format": self.frame_format,
                "vulnerable_baseline": copy.deepcopy(
                    self.vulnerable_baseline
                ),
                "requested_votes": self.requested_votes,
                "verify_batch": self.verify_batch,
                "concurrency": self.concurrency,
                "delay_ms": self.delay_ms,
                "count_per_frame": self.count_per_frame,
                "client_profile": self.client_profile.to_dict(),
                "client_mode": self.client_mode,
                "client_profiles": [
                    profile.to_dict() for profile in self.client_profiles
                ],
                "verify_profile": self.verify_profile.to_dict(),
                "realistic_timing": self.realistic_timing,
                "proxy_mode": self.proxy_mode,
                "proxy_count": self.proxy_count,
                "proxy_labels": (
                    self.proxy_pool.labels() if self.proxy_pool else []
                ),
                "allow_direct_fallback": bool(
                    self.proxy_pool
                    and self.proxy_pool.allow_direct_fallback
                ),
                "log_path": str(self.log_path),
            }
            if include_attempts:
                data["attempts"] = copy.deepcopy(self.attempts[-80:])
            return data

    def _make_log_path(self) -> Path:
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        event_id = str(self.poll.get("event_id") or "event")[:8]
        poll_id = self.poll.get("poll_id") or "poll"
        return config.LOG_DIR / f"{stamp}-{event_id}-{poll_id}.jsonl"

    def _log(self, payload: dict) -> None:
        if "run_id" not in payload:
            payload = {"run_id": self.run_id, **payload}
        try:
            line = safe_json(payload)
            with self._log_lock:
                with self.log_path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
        except Exception:  # noqa: BLE001 - logging must not kill the job
            pass
