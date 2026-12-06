"""Monterosa "enmasse" protocol helpers.

The protocol was documented in ``vote/BAO-CAO-LO-HONG-VOTE-MOTM.md``.  This
module deliberately keeps parsing separate from the UI so it can be tested
with captured frames.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable
from urllib.parse import quote

import websockets
from websockets.sync.client import connect

import config


# ---------------------------------------------------------------------------
# Wire-format helpers
# ---------------------------------------------------------------------------


def _ts() -> int:
    return int(time.time())


def new_session_id() -> str:
    return str(uuid.uuid4())


def build_auth_frame(
    session_id: str,
    user_agent: str | None = None,
    enmasse_client: str | None = None,
    lvis_client: str | None = None,
) -> str:
    ua = quote(user_agent or config.DEFAULT_UA, safe="")
    enmasse = enmasse_client or config.ENMASSE_CLIENT
    lvis = lvis_client or config.LVIS_CLIENT
    return (
        f"s-0/authr/{_ts()}/{session_id}|8|"
        f"{enmasse},{ua},{lvis}"
    )


def build_subscribe_frames(
    event_id: str, project_id: str = config.PROJECT_ID
) -> list[str]:
    ts = _ts()
    return [
        f"l-{project_id}/sub/{ts}/",
        f"p-{event_id}/sub/{ts}/",
        f"l-{event_id}/sub/{ts}/",
    ]


def build_vote_frame(
    event_id: str,
    poll_id: int | str,
    option: int,
    count: int = 1,
) -> str:
    """Build the current Monterosa vote frame.

    The live widget SDK sends ``[pollId, "option:count", ""]`` on the
    ``p-<event>/v/`` channel, which serialises to::

        p-<event>/v/<ts>/<pollId>|<option>:<count>|

    ``pollId`` is the SDK's ``enmasseId`` (``data.id`` in the create frame);
    there is **no** numeric element id in the vote body.  An older report
    documented an extra ``<elementId>:`` prefix, but the server rejects that
    frame and closes the socket without counting the vote.
    """
    return (
        f"p-{event_id}/v/{_ts()}/{poll_id}|"
        f"{int(option)}:{int(count)}|"
    )


def split_frames(raw: str) -> list[str]:
    """Split a server message into logical frames.

    Monterosa batches multiple logical frames into one WebSocket message and
    separates them with NUL bytes, e.g.::

        p-<event>/p/<rev>/<poll>|...\0p-<event>/fb/<rev>/<poll>|...\0

    Treating the whole message as one frame makes the /fb/ parser miss the
    vote table, so every consumer goes through here.
    """
    if not raw:
        return []
    return [part for part in raw.split("\x00") if part]


def frame_kind(raw: str) -> str:
    """Return a coarse kind for logs/UI (create, p, fb, auth, ...)."""
    frames = split_frames(raw)
    first = frames[0] if frames else raw
    if "/authok" in first:
        return "authok"
    if "/auth" in first and "/authr" not in first:
        return "auth"
    if "/create/" in first:
        return "create"
    if "/fb/" in first:
        return "fb"
    if "/p/" in first:
        return "poll"
    if "/eoc/" in first:
        return "eoc"
    if "/ping/" in first:
        return "ping"
    return "other"


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------


def _localised(value: Any, default: Any = None) -> Any:
    """Pick a useful language value from {'all': ..., 'en': ...}."""
    if isinstance(value, dict):
        for key in ("all", "en"):
            if key in value:
                return value[key]
        for item in value.values():
            if item is not None:
                return item
        return default
    return value if value is not None else default


def _question_text(question: Any) -> str:
    q = _localised(question, {})
    if isinstance(q, dict):
        return str(q.get("text") or q.get("title") or "")
    return str(q or "")


def _options_list(options: Any) -> list[dict]:
    opts = _localised(options, [])
    if not isinstance(opts, list):
        return []
    result = []
    for index, option in enumerate(opts, start=1):
        if not isinstance(option, dict):
            continue
        result.append(
            {
                "index": index,
                "name": str(option.get("text") or option.get("name") or ""),
                "team": str(option.get("team") or ""),
                "position": str(option.get("position") or ""),
                "player_id": str(option.get("playerId") or ""),
                "image_url": option.get("imageUrl"),
            }
        )
    return result


def _team_fields(custom_fields: Any) -> tuple[str | None, str | None]:
    cf = _localised(custom_fields, {})
    if not isinstance(cf, dict):
        return None, None
    return cf.get("teamA"), cf.get("teamB")


def parse_create_frame(raw: str) -> dict | None:
    """Parse ``l-<event>/create/<rev>/<json>``.

    The JSON may be followed by another frame/null byte, so we use
    ``JSONDecoder.raw_decode`` rather than ``json.loads``.
    """
    if not isinstance(raw, str) or "/create/" not in raw:
        return None
    # Search rather than match: the same WebSocket message can also contain
    # earlier logical frames (listings/poll/feedback).
    match = re.search(r"l-([^/]+)/create/(\d+)/", raw)
    if not match:
        return None
    event_id = match.group(1)
    revision = int(match.group(2))

    json_start = raw.find("{", match.end())
    if json_start < 0:
        return None
    try:
        payload, _end = json.JSONDecoder().raw_decode(raw[json_start:])
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None

    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    poll_id = data.get("id")
    try:
        poll_id = int(poll_id)
    except (TypeError, ValueError):
        return None

    custom_fields = payload.get("custom_fields")
    team_a, team_b = _team_fields(custom_fields)
    if not team_a or not team_b:
        data_teams = data.get("custom_fields")
        ta, tb = _team_fields(data_teams)
        team_a = team_a or ta
        team_b = team_b or tb

    options = _options_list(data.get("options"))
    question = _question_text(data.get("question"))
    element_uuid = payload.get("id")

    return {
        "event_id": event_id,
        "poll_id": poll_id,
        "element_uuid": element_uuid,
        "element_revision": revision,
        "question": question,
        "options": options,
        "team_a": team_a,
        "team_b": team_b,
        "duration": _to_int(payload.get("duration")),
        "published_at": _to_int(payload.get("published_at")),
        "updated_at": _to_int(payload.get("updated_at")),
        "content_type": payload.get("content_type"),
        "type": payload.get("type"),
        "requires_validated_user": bool(data.get("requires_validated_user")),
        "min_options_per_vote": _to_int(data.get("min_options_per_vote")),
        "max_options_per_vote": _to_int(data.get("max_options_per_vote")),
        "max_votes_per_user": _to_int(data.get("max_votes_per_user")),
        "max_votes_per_option": _to_int(data.get("max_votes_per_option")),
        "raw_frame": raw,
    }


def parse_poll_frame(raw: str) -> dict | None:
    """Parse ``p-<event>/p/<rev>/<poll>|start|duration|...``."""
    if not isinstance(raw, str):
        return None
    match = re.match(r"^p-([^/]+)/p/(\d+)/(.*)$", raw)
    if not match:
        return None
    event_id = match.group(1)
    revision = int(match.group(2))
    parts = match.group(3).split("|")
    if len(parts) < 3:
        return None
    try:
        poll_id = int(parts[0])
    except ValueError:
        return None
    start_at = _to_int(parts[1])
    duration = _to_int(parts[2])
    answer_ids = parts[4].split(":") if len(parts) > 4 and parts[4] else []
    element_uuid = parts[5] if len(parts) > 5 else None
    return {
        "event_id": event_id,
        "poll_id": poll_id,
        "element_uuid": element_uuid,
        "revision": revision,
        "start_at": start_at,
        "duration": duration,
        "answer_ids": answer_ids,
        "option_count": len(answer_ids),
        "raw_frame": raw,
    }


def parse_feedback_frame(raw: str) -> dict | None:
    """Parse ``p-<event>/fb/<rev>/<poll>|flag|regular:voters|counts|rev``.

    The parser is intentionally tolerant of the source/counts layout because
    the widget SDK and captured frames are not identical in every version.
    """
    if not isinstance(raw, str):
        return None
    match = re.match(r"^p-([^/]+)/fb/(\d+)/(.*)$", raw)
    if not match:
        return None
    event_id = match.group(1)
    channel_revision = int(match.group(2))
    parts = match.group(3).split("|")
    if len(parts) < 3:
        return None
    try:
        poll_id = int(parts[0])
    except ValueError:
        return None

    source_field: str | None = None
    counts_field: str | None = None
    for index, field_value in enumerate(parts[2:], start=2):
        if source_field is None and re.fullmatch(
            r"[A-Za-z_][\w-]*:\d+(?:,[A-Za-z_][\w-]*:\d+)*", field_value
        ):
            source_field = field_value
            continue
        if (
            source_field is not None
            and counts_field is None
            and re.fullmatch(r"\d+(?::\d+)*", field_value)
        ):
            counts_field = field_value
            continue
    if counts_field is None:
        # Fallback: a counts field may be present without a source field.
        for field_value in reversed(parts[2:]):
            if re.fullmatch(r"\d+(?::\d+)*", field_value) and ":" in field_value:
                counts_field = field_value
                break
    if counts_field is None:
        return None

    try:
        votes = [int(item) for item in counts_field.split(":") if item != ""]
    except ValueError:
        return None

    voters = sum(votes)
    source = "regular"
    if source_field:
        source_voters = 0
        source_names = []
        for item in source_field.split(","):
            name, _, number = item.partition(":")
            source_names.append(name)
            try:
                source_voters += int(number)
            except ValueError:
                pass
        if source_names:
            source = source_names[0]
        if source_voters:
            voters = source_voters
    total = sum(votes)

    revision = None
    for field_value in reversed(parts[2:]):
        if re.fullmatch(r"\d+", field_value):
            revision = int(field_value)
            break
    if revision is None:
        revision = channel_revision

    return {
        "event_id": event_id,
        "poll_id": poll_id,
        "votes": votes,
        "voters": voters,
        "total": total,
        "source": source,
        "revision": revision,
        "raw_frame": raw,
    }


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------


_UNSET = object()


def connect_ws(
    url: str = config.WS_URL,
    open_timeout: float = config.WS_OPEN_TIMEOUT,
    origin: str | None = None,
    user_agent_header: str | None = None,
    additional_headers: dict[str, str] | None = None,
    proxy: Any = _UNSET,
):
    """Open a WebSocket with optional client-identity overrides.

    Defaults preserve the old behaviour for monitors/discovery: no explicit
    UA header, no extra headers, and websockets' default proxy handling.
    ``proxy=None`` is meaningful: it disables environment proxies.
    """
    origin_value = config.WS_ORIGIN if origin is None else origin
    kwargs = {}
    if origin_value:
        kwargs["origin"] = origin_value
    if user_agent_header is not None:
        kwargs["user_agent_header"] = user_agent_header
    if additional_headers:
        kwargs["additional_headers"] = additional_headers
    if proxy is not _UNSET:
        kwargs["proxy"] = proxy
    return connect(
        url,
        open_timeout=open_timeout,
        close_timeout=3,
        ping_interval=20,
        ping_timeout=20,
        max_size=4 * 1024 * 1024,
        **kwargs,
    )


def iter_frames(ws, deadline: float) -> Iterable[str]:
    """Yield text frames until the monotonic deadline; timeout ends quietly."""
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        try:
            raw = ws.recv(timeout=remaining)
        except TimeoutError:
            return
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        yield str(raw)


def wait_for_auth(ws, timeout: float = config.WS_AUTH_TIMEOUT) -> bool:
    deadline = time.monotonic() + timeout
    for raw in iter_frames(ws, deadline):
        if "/authok" in raw:
            return True
    return False


def subscribe(
    ws,
    event_id: str,
    project_id: str = config.PROJECT_ID,
    user_agent: str | None = None,
    session_id: str | None = None,
    enmasse_client: str | None = None,
    lvis_client: str | None = None,
) -> str:
    """Perform auth + subscribe and return the client session id."""
    sid = session_id or new_session_id()
    ws.send(
        build_auth_frame(
            sid,
            user_agent,
            enmasse_client,
            lvis_client,
        )
    )
    if not wait_for_auth(ws):
        raise TimeoutError("authok not received")
    for frame in build_subscribe_frames(event_id, project_id):
        ws.send(frame)
    return sid


def wait_for_feedback(
    ws,
    poll_id: int | None,
    timeout: float = config.WS_SUBSCRIBE_TIMEOUT,
    collect: list[str] | None = None,
) -> dict | None:
    deadline = time.monotonic() + timeout
    for raw in iter_frames(ws, deadline):
        for part in split_frames(raw):
            if collect is not None:
                collect.append(part)
            feedback = parse_feedback_frame(part)
            if feedback and (
                poll_id is None or feedback["poll_id"] == int(poll_id)
            ):
                return feedback
    return None


def probe_event(
    event_id: str,
    wait: float = config.PROBE_TIMEOUT,
    project_id: str = config.PROJECT_ID,
    user_agent: str | None = None,
) -> dict:
    """Read-only event probe.

    Subscribes anonymously and collects create/poll/feedback frames.  It never
    sends a vote.  This is what lets the tool see the still-live test poll even
    when its public history.json has an empty timeline.
    """
    result: dict[str, Any] = {
        "event_id": event_id,
        "creates": [],
        "polls": [],
        "feedbacks": [],
        "frames": [],
        "error": None,
        "started_at": int(time.time()),
    }
    started = time.monotonic()
    last_relevant = started
    got_relevant = False
    try:
        with connect_ws() as ws:
            subscribe(ws, event_id, project_id=project_id, user_agent=user_agent)
            hard_deadline = started + max(1.0, wait)
            while True:
                now = time.monotonic()
                if got_relevant and now - last_relevant >= config.PROBE_IDLE_AFTER:
                    break
                deadline = min(hard_deadline, now + 1.0)
                if now >= hard_deadline:
                    break
                for raw in iter_frames(ws, deadline):
                    for part in split_frames(raw):
                        if len(part) < 30_000:
                            result["frames"].append(part)
                        create = parse_create_frame(part)
                        if create:
                            result["creates"].append(create)
                            got_relevant = True
                            last_relevant = time.monotonic()
                        poll = parse_poll_frame(part)
                        if poll:
                            result["polls"].append(poll)
                            got_relevant = True
                            last_relevant = time.monotonic()
                        feedback = parse_feedback_frame(part)
                        if feedback:
                            result["feedbacks"].append(feedback)
                            got_relevant = True
                            last_relevant = time.monotonic()
                if got_relevant and time.monotonic() - last_relevant >= config.PROBE_IDLE_AFTER:
                    break
    except Exception as exc:  # network/protocol failure is reported, not raised
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["elapsed"] = round(time.monotonic() - started, 2)
    return result


def preflight(
    event_id: str,
    poll_id: int | None = None,
    timeout: float = 10.0,
    project_id: str = config.PROJECT_ID,
    user_agent: str | None = None,
) -> dict:
    """Connect, auth, subscribe, and wait for the target poll's feedback.

    No vote is sent.  This proves the anonymous observer path still works after
    a backend change, independently of whether a vote is accepted.
    """
    started = time.monotonic()
    frames: list[str] = []
    creates: list[dict] = []
    polls: list[dict] = []
    feedback = None
    error = None
    try:
        with connect_ws() as ws:
            subscribe(ws, event_id, project_id=project_id, user_agent=user_agent)
            deadline = time.monotonic() + timeout
            for raw in iter_frames(ws, deadline):
                for part in split_frames(raw):
                    if len(part) < 30_000:
                        frames.append(part)
                    create = parse_create_frame(part)
                    if create:
                        creates.append(create)
                    poll = parse_poll_frame(part)
                    if poll:
                        polls.append(poll)
                    fb = parse_feedback_frame(part)
                    if fb and (
                        poll_id is None or fb["poll_id"] == int(poll_id)
                    ):
                        feedback = fb
                if feedback is not None:
                    break
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    return {
        "ok": feedback is not None and error is None,
        "error": error,
        "event_id": event_id,
        "poll_id": poll_id,
        "creates": creates,
        "polls": polls,
        "feedback": feedback,
        "frames": frames,
        "elapsed": round(time.monotonic() - started, 2),
    }


def send_vote(
    ws,
    event_id: str,
    poll_id: int | str,
    option: int,
    count: int = 1,
) -> str:
    frame = build_vote_frame(event_id, poll_id, option, count)
    ws.send(frame)
    return frame


def fetch_feedback(
    event_id: str,
    poll_id: int | str,
    timeout: float = config.WS_SUBSCRIBE_TIMEOUT,
    project_id: str = config.PROJECT_ID,
    user_agent: str | None = None,
) -> dict | None:
    """Open a fresh anonymous subscription and return the current /fb/.

    The server aggregates feedback, so an already-open observer may not see a
    new /fb/ for ~10-15s.  A fresh subscription receives the current counts
    immediately after subscribe and is therefore the authoritative final read
    used by the vote job.
    """
    ua = user_agent or config.DEFAULT_UA
    with connect_ws(user_agent_header=ua, proxy=None) as ws:
        subscribe(ws, event_id, project_id=project_id, user_agent=ua)
        return wait_for_feedback(ws, poll_id, timeout=timeout)
