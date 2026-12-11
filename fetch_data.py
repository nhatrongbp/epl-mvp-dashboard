import argparse
import random
import sys
import time
from typing import Callable

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, OSError):
    pass

import data_store
from seasons import get_season, is_valid_match

# =========================
# CONFIG
# =========================
MATCH_LIST_API = "https://cdn.monterosa.cloud/projects/0e/0ece2d8f-52d8-4b3d-a409-36bac21f2280/listings.json"
MATCH_DETAIL_API = "https://cdn.monterosa.cloud/events/{}/{}/history.json"

SLEEP_TIME_MIN = 2  # tránh spam request khi retry
SLEEP_TIME_MAX = 4


# =========================
# HTTP
# =========================
def fetch_with_retry(url, retries=8, timeout=8):
    for attempt in range(retries):
        try:
            res = requests.get(url, timeout=timeout)
            res.raise_for_status()
            return res.json()

        except requests.exceptions.RequestException as e:
            print(f"⚠️ Attempt {attempt+1} failed: {e}")

            if attempt < retries - 1:
                sleep_time = (2 ** attempt) + random.uniform(SLEEP_TIME_MIN, SLEEP_TIME_MAX)
                time.sleep(sleep_time)
            else:
                raise Exception("Max retries exceeded")


def fetch_match_list():
    print("Fetching match list...")
    return fetch_with_retry(MATCH_LIST_API).get("events", [])


def fetch_match_detail(config_id, retries=3):
    url = MATCH_DETAIL_API.format(config_id[:2], config_id)
    print(url)
    return fetch_with_retry(url)


# =========================
# TRANSFORM DATA
# =========================
def transform_match(event):
    config_id = event["id"]
    match_id = (
        event.get("custom_fields", {})
        .get("all", {})
        .get("optaId")
    )

    start_at_iso = event.get("start_at_iso")
    season = get_season(start_at_iso) if start_at_iso else None

    try:
        raw = fetch_match_detail(config_id)
    except Exception as e:
        print(f"❌ Failed match {config_id}: {e}")
        return None

    try:
        timeline = raw["timeline"][0]
        timeline_data = timeline["data"]
        players = timeline_data["options"]["all"]
        results = timeline_data["results"]

        if len(players) != len(results):
            raise ValueError(
                f"options/results length mismatch: "
                f"{len(players)} vs {len(results)}"
            )

        # build player list
        player_list = []

        max_votes = -1
        mvp_index = -1

        for i, player in enumerate(players):
            votes = results[i]["votes"]
            if votes > max_votes:
                max_votes = votes
                mvp_index = i

            player_row = {
                "name": player["text"],
                "votes": votes,
                "percentage": results[i]["percentage"],
            }
            player_id = str(player.get("playerId") or "").strip()
            image_url = player.get("imageUrl")
            stat_image_url = player.get("statImageUrl")
            if player_id:
                player_row["player_id"] = player_id
            if image_url:
                player_row["image_url"] = image_url
            if stat_image_url:
                player_row["stat_image_url"] = stat_image_url
            player_list.append(player_row)

        return {
            "opta_id": match_id,
            "config_id": config_id,
            "start_at_iso": start_at_iso,
            "season": season,
            "name": raw["config"]["name"],
            "teamA": timeline["custom_fields"]["all"]["teamA"],
            "teamB": timeline["custom_fields"]["all"]["teamB"],
            "mvp_index": mvp_index,
            "players": player_list
        }
    except Exception as e:
        print(f"❌ Bad data {config_id}: {e}")
        return None


# =========================
# FETCH RUN
# =========================
ProgressCallback = Callable[[dict], None]


def _emit(
    on_progress: ProgressCallback | None,
    stage: str,
    message: str,
    **fields,
) -> None:
    if on_progress is None:
        return
    event = {"stage": stage, "message": message}
    event.update(fields)
    on_progress(event)


def _event_season(event: dict) -> str:
    start_at_iso = event.get("start_at_iso")
    if not start_at_iso:
        return data_store.SEASON_UNKNOWN
    try:
        return get_season(start_at_iso)
    except (TypeError, ValueError):
        return data_store.SEASON_UNKNOWN


def run_fetch(
    force_refresh: bool = False,
    on_progress: ProgressCallback | None = None,
) -> dict:
    """Fetch every valid MOTM match and upsert it into the season NDJSON files.

    ``on_progress`` receives dict events with ``stage``, ``message`` and,
    for per-match events, ``position`` / ``total`` / ``config_id`` / ``season``.
    The final ``done`` event and the returned summary contain the counts.
    """
    _emit(on_progress, "start", "Fetching match list…")
    events = fetch_match_list()

    valid_events = [
        event for event in events if is_valid_match(event.get("name", ""))
    ]
    total = len(valid_events)
    summary = {
        "total_events": len(events),
        "valid_events": total,
        "not_motm": len(events) - total,
        "success": 0,
        "existing": 0,
        "failed": 0,
        "failed_matches": [],
        "seasons": set(),
    }

    print(f"Total events: {len(events)}")
    _emit(
        on_progress,
        "start",
        f"Total events: {len(events)} · MOTM matches: {total}",
        total=total,
    )

    indexes = data_store.load_indexes()

    for position, event in enumerate(valid_events, 1):
        config_id = event.get("id")
        season = _event_season(event)

        if not config_id:
            summary["failed"] += 1
            summary["failed_matches"].append(
                {
                    "config_id": "—",
                    "name": event.get("name") or "Unknown event",
                }
            )
            _emit(
                on_progress,
                "failed",
                f"❌ Event without id: {event.get('name')}",
                position=position,
                total=total,
                season=season,
            )
            continue

        if not force_refresh and config_id in indexes.get(season, {}):
            summary["existing"] += 1
            _emit(
                on_progress,
                "skip_existing",
                f"⏩ Skip {config_id} (already exists)",
                position=position,
                total=total,
                config_id=config_id,
                season=season,
            )
            continue

        print(f"\nProcessing {config_id}...")
        _emit(
            on_progress,
            "fetching",
            f"Processing {config_id}…",
            position=position,
            total=total,
            config_id=config_id,
            season=season,
        )

        match_data = transform_match(event)

        if not match_data:
            summary["failed"] += 1
            summary["failed_matches"].append(
                {
                    "config_id": config_id,
                    "name": event.get("name") or "Unknown match",
                }
            )
            _emit(
                on_progress,
                "failed",
                f"❌ Failed {config_id}",
                position=position,
                total=total,
                config_id=config_id,
                season=season,
            )
            continue

        saved_season = data_store.upsert_match(match_data, indexes)
        summary["success"] += 1
        summary["seasons"].add(saved_season)
        _emit(
            on_progress,
            "saved",
            f"✅ Saved {config_id} → {saved_season}.json",
            position=position,
            total=total,
            config_id=config_id,
            season=saved_season,
        )

    summary["seasons"] = sorted(summary["seasons"])

    _emit(
        on_progress,
        "done",
        (
            f"Done: {summary['success']} saved, "
            f"{summary['existing']} already present, "
            f"{summary['failed']} failed"
        ),
        total=total,
        summary=summary,
    )
    return summary


def _print_progress(event: dict) -> None:
    message = event.get("message")
    if message and event.get("stage") in ("start", "fetching", "failed"):
        print(message)


# =========================
# CLI
# =========================
def _print_migration_summary(summary: dict) -> None:
    print("✅ Migration done!")
    print(f"📄 Legacy files: {summary['legacy_files']}")
    print(f"➡️  Migrated rows: {summary['migrated']}")
    print(f"🔁 Duplicates: {summary['duplicates']}")
    print(f"❌ Errors: {summary['errors']}")
    for season, count in sorted(summary["seasons"].items()):
        print(f"   - {season}: {count} matches")
    if summary["removed_dirs"]:
        print("🗑️  Removed old folders: " + ", ".join(summary["removed_dirs"]))
    elif summary["legacy_files"]:
        print("ℹ️  Legacy folders kept (--keep-legacy).")


def main():
    parser = argparse.ArgumentParser(
        description="Fetch MOTM match data into per-season NDJSON files"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Refetch matches that already exist in the season NDJSON files",
    )
    parser.add_argument(
        "--migrate-legacy",
        action="store_true",
        help="Convert the old data/matches/{season}/{config_id}.json layout",
    )
    parser.add_argument(
        "--keep-legacy",
        action="store_true",
        help="With --migrate-legacy, keep the old per-match files",
    )
    args = parser.parse_args()

    if args.migrate_legacy:
        summary = data_store.migrate_legacy_matches(
            remove_legacy=not args.keep_legacy
        )
        _print_migration_summary(summary)
        return

    summary = run_fetch(
        force_refresh=args.force,
        on_progress=_print_progress,
    )

    print("\nDone!")
    print(f"✅ Success: {summary['success']}")
    print(f"⏩ Already present: {summary['existing']}")
    print(f"⏩ Skipped (not MOTM): {summary['not_motm']}")
    print(f"❌ Failed: {summary['failed']}")
    for item in summary.get("failed_matches") or []:
        print(f"   - {item['config_id']}: {item['name']}")


if __name__ == "__main__":
    main()
