"""Poll discovery: listings + history + read-only WebSocket probes."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from urllib.parse import quote

import requests

import config
import monterosa
from utils import now_ts, parse_iso, percent


# ---------------------------------------------------------------------------
# Public JSON endpoints
# ---------------------------------------------------------------------------


def fetch_json(url: str, timeout: float = config.HTTP_TIMEOUT) -> Any:
    last_error: Exception | None = None
    for attempt in range(config.HTTP_RETRIES + 1):
        try:
            response = requests.get(
                url,
                timeout=timeout,
                headers={
                    "Accept": "application/json,text/plain,*/*",
                    "Cache-Control": "no-cache",
                    "User-Agent": config.DEFAULT_UA,
                },
            )
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001 - network boundary
            last_error = exc
            if attempt < config.HTTP_RETRIES:
                time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last_error}")


def fetch_listings() -> list[dict]:
    payload = fetch_json(config.LISTINGS_URL)
    events = payload.get("events", []) if isinstance(payload, dict) else []
    return [event for event in events if isinstance(event, dict)]


def fetch_history(event_id: str) -> dict | None:
    url = config.HISTORY_URL.format(prefix=event_id[:2], event_id=event_id)
    try:
        payload = fetch_json(url)
        return payload if isinstance(payload, dict) else None
    except Exception:  # noqa: BLE001 - an empty/missing history is common
        return None


# ---------------------------------------------------------------------------
# Poll normalisation
# ---------------------------------------------------------------------------


def _pick_lang(value: Any, default: Any = None) -> Any:
    return monterosa._localised(value, default)


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_zero(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def poll_key(poll: dict) -> str:
    return f"{poll.get('event_id')}:{poll.get('poll_id')}"


def parse_history_event(
    event_id: str,
    listing: dict | None,
    history: dict | None,
) -> list[dict]:
    """Convert one history.json into normalised poll dicts (no live data)."""
    if not history:
        return []
    cfg = history.get("config") or {}
    timeline = history.get("timeline") or []
    event_name = cfg.get("name") or (listing or {}).get("name") or event_id
    start_at = _int_or_none(cfg.get("start_at")) or parse_iso(
        cfg.get("start_at_iso")
    )
    end_at = _int_or_none(cfg.get("end_at")) or parse_iso(cfg.get("end_at_iso"))
    if start_at is None and listing:
        start_at = parse_iso(listing.get("start_at_iso"))
    if end_at is None and listing:
        end_at = parse_iso(listing.get("end_at_iso"))
    extra_time = _int_or_none(cfg.get("extra_time")) or config.DEFAULT_EXTRA_TIME
    opta_id = None
    if listing:
        custom = (listing.get("custom_fields") or {}).get("all") or {}
        opta_id = custom.get("optaId")

    polls: list[dict] = []
    poll_ordinal = 0
    for timeline_index, item in enumerate(timeline):
        if not isinstance(item, dict):
            continue
        data = item.get("data")
        if not isinstance(data, dict):
            continue
        poll_id = _int_or_none(data.get("id"))
        if poll_id is None:
            continue
        poll_ordinal += 1
        question = monterosa._question_text(data.get("question"))
        options = monterosa._options_list(data.get("options"))
        custom_fields = item.get("custom_fields")
        team_a, team_b = monterosa._team_fields(custom_fields)
        results = data.get("results") or []
        results_per_source = data.get("results_per_source") or []
        votes: list[int] = []
        percentages: list[float] = []
        for result in results:
            if not isinstance(result, dict):
                continue
            votes.append(_int_or_none(result.get("votes")) or 0)
            percentages.append(_float_or_zero(result.get("percentage")))
        voters = 0
        for source in results_per_source:
            if isinstance(source, dict) and source.get("source") == "regular":
                voters = _int_or_none(source.get("voters")) or 0
                break
        if not voters:
            voters = sum(votes)

        polls.append(
            {
                "event_id": event_id,
                "event_name": event_name,
                "opta_id": opta_id,
                "poll_id": poll_id,
                "element_uuid": item.get("id"),
                # Display/metadata only.  The SDK's voting enmasseId is the
                # poll's data.id, not this element order; the vote frame does
                # not carry an element index.
                "element_index": poll_ordinal,
                "timeline_index": timeline_index,
                "question": question,
                "options": options,
                "team_a": team_a,
                "team_b": team_b,
                "start_at": start_at,
                "end_at": end_at,
                "duration": (end_at - start_at)
                if start_at and end_at and end_at > start_at
                else _int_or_none(cfg.get("duration")),
                "extra_time": extra_time,
                "requires_validated_user": bool(
                    data.get("requires_validated_user")
                ),
                "max_votes_per_user": _int_or_none(
                    data.get("max_votes_per_user")
                ),
                "history_counts": {
                    "votes": votes,
                    "percentages": percentages,
                    "voters": voters,
                    "total": sum(votes),
                    "revision": item.get("version"),
                    "updated_at": parse_iso(item.get("updated_at_iso")),
                    "source": "history",
                },
                "live": None,
                "source": "history",
                "raw_frames": [],
            }
        )
    return polls


def _empty_poll(event_id: str, poll_id: int, listing: dict | None = None) -> dict:
    return {
        "event_id": event_id,
        "event_name": (listing or {}).get("name") or event_id,
        "opta_id": ((listing or {}).get("custom_fields") or {})
        .get("all", {})
        .get("optaId"),
        "poll_id": poll_id,
        "element_uuid": None,
        "element_index": 1,
        "timeline_index": None,
        "question": "",
        "options": [],
        "team_a": None,
        "team_b": None,
        "start_at": parse_iso((listing or {}).get("start_at_iso")),
        "end_at": parse_iso((listing or {}).get("end_at_iso")),
        "duration": None,
        "extra_time": config.DEFAULT_EXTRA_TIME,
        "requires_validated_user": False,
        "max_votes_per_user": None,
        "history_counts": None,
        "live": None,
        "source": "live",
        "raw_frames": [],
    }


def _merge_live_into_polls(
    event_id: str,
    listing: dict | None,
    polls: list[dict],
    probe: dict | None,
) -> list[dict]:
    """Merge create/poll/feedback frames into history-derived polls."""
    by_poll: dict[int, dict] = {int(p["poll_id"]): p for p in polls}
    if not probe:
        return polls

    for create in probe.get("creates") or []:
        poll_id = _int_or_none(create.get("poll_id"))
        if poll_id is None:
            continue
        poll = by_poll.get(poll_id)
        if poll is None:
            poll = _empty_poll(event_id, poll_id, listing)
            by_poll[poll_id] = poll
        if create.get("options"):
            poll["options"] = create["options"]
        if create.get("question"):
            poll["question"] = create["question"]
        poll["element_uuid"] = create.get("element_uuid") or poll.get(
            "element_uuid"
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

    for meta in probe.get("polls") or []:
        poll_id = _int_or_none(meta.get("poll_id"))
        if poll_id is None:
            continue
        poll = by_poll.get(poll_id)
        if poll is None:
            poll = _empty_poll(event_id, poll_id, listing)
            by_poll[poll_id] = poll
        poll["element_uuid"] = meta.get("element_uuid") or poll.get(
            "element_uuid"
        )
        if meta.get("start_at"):
            poll["start_at"] = meta["start_at"]
        if meta.get("duration"):
            poll["duration"] = meta["duration"]
            poll["end_at"] = meta["start_at"] + meta["duration"]
        poll["poll_revision"] = meta.get("revision")

    for feedback in probe.get("feedbacks") or []:
        poll_id = _int_or_none(feedback.get("poll_id"))
        if poll_id is None:
            continue
        poll = by_poll.get(poll_id)
        if poll is None:
            poll = _empty_poll(event_id, poll_id, listing)
            by_poll[poll_id] = poll
        votes = list(feedback.get("votes") or [])
        total = feedback.get("total") or sum(votes)
        poll["live"] = {
            "votes": votes,
            "voters": feedback.get("voters") or total,
            "total": total,
            "percentages": [
                percent(vote, total) for vote in votes
            ],
            "revision": feedback.get("revision"),
            "updated_at": now_ts(),
            "source": feedback.get("source") or "live",
        }
        poll["source"] = "live"

    return list(by_poll.values())


def poll_timing(
    poll: dict, at_ts: int | None = None
) -> tuple[str, int | None, int]:
    """Return ``(status, end_at, extra_time)`` for a poll at ``at_ts``.

    This is intentionally read-only so background workers can use it on the
    shared poll dict without mutating or deep-copying it.
    """
    at_ts = at_ts or now_ts()
    start_at = poll.get("start_at")
    duration = poll.get("duration")
    end_at = poll.get("end_at")
    if start_at and duration:
        end_at = int(start_at) + int(duration)
    elif start_at and end_at:
        pass
    extra_time = int(poll.get("extra_time") or config.DEFAULT_EXTRA_TIME)

    if start_at and end_at:
        if at_ts < int(start_at):
            status = "scheduled"
        elif at_ts <= int(end_at):
            status = "open"
        elif at_ts <= int(end_at) + extra_time:
            status = "extra"
        else:
            status = "closed"
    else:
        status = "unknown"
    return status, end_at, extra_time


def finalise_poll(poll: dict, at_ts: int | None = None) -> dict:
    """Compute status/counts from live and history data."""
    at_ts = at_ts or now_ts()
    status, end_at, extra_time = poll_timing(poll, at_ts)

    live = poll.get("live") or {}
    history = poll.get("history_counts") or {}
    if live:
        votes = list(live.get("votes") or [])
        voters = int(live.get("voters") or sum(votes))
        total = int(live.get("total") or sum(votes))
        percentages = [
            percent(vote, total) for vote in votes
        ]
        source = "live"
        updated_at = live.get("updated_at")
        revision = live.get("revision")
    elif history:
        votes = list(history.get("votes") or [])
        voters = int(history.get("voters") or sum(votes))
        total = int(history.get("total") or sum(votes))
        percentages = [
            _float_or_zero(value)
            for value in (history.get("percentages") or [])
        ]
        if len(percentages) != len(votes):
            percentages = [percent(vote, total) for vote in votes]
        source = "history"
        updated_at = history.get("updated_at")
        revision = history.get("revision")
    else:
        votes, voters, total, percentages = [], 0, 0, []
        source = poll.get("source") or "unknown"
        updated_at, revision = None, None

    # Pad counts to the option count when one side knows more.
    option_count = max(
        len(poll.get("options") or []),
        len(votes),
    )
    if option_count:
        votes = votes + [0] * (option_count - len(votes))
        percentages = percentages + [0.0] * (option_count - len(percentages))
        options = list(poll.get("options") or [])
        for index in range(len(options) + 1, option_count + 1):
            options.append(
                {
                    "index": index,
                    "name": f"Option {index}",
                    "team": "",
                    "position": "",
                    "player_id": "",
                    "image_url": None,
                }
            )
        poll["options"] = options

    poll["status"] = status
    poll["status_extra_until"] = (
        int(end_at) + extra_time if end_at is not None else None
    )
    poll["status_at"] = at_ts
    poll["counts"] = {
        "votes": votes,
        "voters": voters,
        "total": total,
        "percentages": percentages,
        "source": source,
        "updated_at": updated_at,
        "revision": revision,
    }
    poll["seconds_left"] = (
        int(end_at) + extra_time - at_ts if end_at is not None else None
    )
    return poll


# ---------------------------------------------------------------------------
# Discovery orchestration
# ---------------------------------------------------------------------------


def _candidate_events(events: list[dict]) -> list[dict]:
    now = now_ts()
    lookback = config.DISCOVERY_LOOKBACK_HOURS * 3600
    lookahead = config.DISCOVERY_LOOKAHEAD_HOURS * 3600
    candidates = []
    for event in events:
        event_id = event.get("id")
        if not event_id:
            continue
        start_at = parse_iso(event.get("start_at_iso"))
        end_at = parse_iso(event.get("end_at_iso"))
        if start_at is None or end_at is None:
            candidates.append(event)
            continue
        if end_at < now - lookback or start_at > now + lookahead:
            continue
        candidates.append(event)
    candidates.sort(
        key=lambda event: abs(
            (parse_iso(event.get("start_at_iso")) or now) - now
        )
    )
    return candidates[: config.MAX_HISTORY_CANDIDATES]


def _needs_live_probe(
    listing: dict,
    history_polls: list[dict],
    at_ts: int,
) -> bool:
    # Probe events that are currently open or just closed (extra-time window).
    start_at = parse_iso(listing.get("start_at_iso"))
    end_at = parse_iso(listing.get("end_at_iso"))
    recent = end_at is not None and end_at >= (
        at_ts - config.LIVE_PROBE_LOOKBACK_MINUTES * 60
    )
    upcoming = start_at is not None and start_at <= at_ts + 300
    if recent and upcoming:
        return True
    for poll in history_polls:
        finalised = finalise_poll(dict(poll), at_ts)
        if finalised["status"] in ("open", "extra"):
            return True
    # A live event with no usable history is exactly the orphan-test case.
    return bool(upcoming and not history_polls)


def discover_polls() -> dict:
    """Scan live/recent MOTM polls.

    Returns a JSON-safe dict consumed by the UI and the shared store.
    """
    started = time.monotonic()
    errors: list[str] = []
    try:
        listings = fetch_listings()
    except Exception as exc:  # noqa: BLE001
        return {
            "polls": [],
            "errors": [f"listings: {exc}"],
            "scanned_at": now_ts(),
            "elapsed": round(time.monotonic() - started, 2),
            "event_count": 0,
        }

    candidates = _candidate_events(listings)
    histories: dict[str, dict | None] = {}
    if candidates:
        with ThreadPoolExecutor(max_workers=min(8, len(candidates))) as pool:
            futures = {
                pool.submit(fetch_history, event_id): event_id
                for event_id in (
                    event.get("id") for event in candidates if event.get("id")
                )
            }
            for future in as_completed(futures):
                event_id = futures[future]
                try:
                    histories[event_id] = future.result()
                except Exception as exc:  # noqa: BLE001
                    histories[event_id] = None
                    errors.append(f"history {event_id}: {exc}")

    polls_by_event: dict[str, list[dict]] = {}
    for listing in candidates:
        event_id = listing.get("id")
        if not event_id:
            continue
        polls = parse_history_event(
            event_id, listing, histories.get(event_id)
        )
        polls_by_event[event_id] = polls

    at_ts = now_ts()
    probe_events = [
        listing
        for listing in candidates
        if listing.get("id")
        and _needs_live_probe(
            listing, polls_by_event.get(listing["id"], []), at_ts
        )
    ][: config.MAX_PROBE_CANDIDATES]

    probes: dict[str, dict] = {}
    if probe_events:
        with ThreadPoolExecutor(
            max_workers=max(
                1, min(config.PROBE_WORKERS, len(probe_events))
            )
        ) as pool:
            futures = {
                pool.submit(monterosa.probe_event, listing["id"]): listing[
                    "id"
                ]
                for listing in probe_events
            }
            for future in as_completed(futures):
                event_id = futures[future]
                try:
                    probes[event_id] = future.result()
                    if probes[event_id].get("error"):
                        errors.append(
                            f"probe {event_id}: {probes[event_id]['error']}"
                        )
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"probe {event_id}: {exc}")

    merged: dict[str, dict] = {}
    for listing in candidates:
        event_id = listing.get("id")
        if not event_id:
            continue
        polls = polls_by_event.get(event_id, [])
        if event_id in probes:
            polls = _merge_live_into_polls(
                event_id, listing, polls, probes[event_id]
            )
        for poll in polls:
            finalised = finalise_poll(poll, at_ts)
            merged[poll_key(finalised)] = finalised

    # A probe can reveal a poll in an event whose history is completely empty.
    for event_id, probe in probes.items():
        listing = next(
            (item for item in candidates if item.get("id") == event_id), None
        )
        for poll in _merge_live_into_polls(
            event_id, listing, [], probe
        ):
            finalised = finalise_poll(poll, at_ts)
            merged.setdefault(poll_key(finalised), finalised)

    polls = sorted(
        merged.values(),
        key=lambda poll: (
            {"open": 0, "extra": 1, "scheduled": 2, "closed": 3}.get(
                poll.get("status"), 4
            ),
            -(poll.get("start_at") or 0),
        ),
    )
    return {
        "polls": polls,
        "errors": errors,
        "scanned_at": now_ts(),
        "elapsed": round(time.monotonic() - started, 2),
        "event_count": len(candidates),
        "probe_count": len(probes),
    }


def discover_single_event(event_id: str) -> dict:
    """Manual refresh/add path for one event id.

    It still tries listings/history, then always does a read-only live probe.
    """
    listing = None
    try:
        listings = fetch_listings()
        listing = next(
            (event for event in listings if event.get("id") == event_id), None
        )
    except Exception:  # noqa: BLE001
        pass
    history = fetch_history(event_id)
    polls = parse_history_event(event_id, listing, history)
    probe = monterosa.probe_event(event_id)
    polls = _merge_live_into_polls(event_id, listing, polls, probe)
    at_ts = now_ts()
    polls = [finalise_poll(poll, at_ts) for poll in polls]
    return {
        "polls": polls,
        "error": probe.get("error"),
        "history_found": history is not None,
        "creates": len(probe.get("creates") or []),
        "feedbacks": len(probe.get("feedbacks") or []),
    }


def open_widget_url(event_id: str) -> str:
    """Optional convenience URL for viewing a poll's real widget."""
    return (
        f"{config.WIDGET_BASE}?p={quote(config.PROJECT_ID)}"
        f"&h=cdn.monterosa.cloud&e={quote(event_id)}&lang=en"
    )
