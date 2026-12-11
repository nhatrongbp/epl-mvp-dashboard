"""Build the shared player registry from Monterosa match history.

The registry maps every player-name variant in the bundled match data to a
stable ``playerId`` plus the two Premier League photo URLs. Android bundles a
copy as an asset and the Python dashboard loads the desktop copy, so both apps
merge name variants the same way.

Run from anywhere with the project virtual environment:

    venv\\Scripts\\python android\\tools\\build-player-registry.py

The desktop history responses are cached per config id under
``android/.cache/player-registry/`` (git-ignored). Use ``--refresh`` to ignore
the cache and ``--offline`` to require a fully populated cache.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, OSError):
    pass

REPO_DIR = Path(__file__).resolve().parents[2]
ANDROID_DIR = REPO_DIR / "android"
MATCH_DIR = REPO_DIR / "data" / "matches"
REGISTRY_PATH = REPO_DIR / "data" / "player_registry.json"
ASSET_PATH = ANDROID_DIR / "app" / "src" / "main" / "assets" / "player_registry.json"
FIXTURE_PATH = (
    ANDROID_DIR / "app" / "src" / "test" / "resources" / "fixtures" / "player_registry.json"
)
DEFAULT_CACHE_DIR = ANDROID_DIR / ".cache" / "player-registry"

MATCH_DETAIL_API = "https://cdn.monterosa.cloud/events/{}/{}/history.json"
SOURCE = "monterosa history.json"
SCHEMA_VERSION = 1
USER_AGENT = "MVP-Predictor-Registry/1.0"

_thread_state = threading.local()


def _session() -> requests.Session:
    session = getattr(_thread_state, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "application/json,text/plain,*/*",
            }
        )
        _thread_state.session = session
    return session


# ---------------------------------------------------------------------------
# Input data
# ---------------------------------------------------------------------------


def load_seed_matches() -> dict[str, dict]:
    """Read every stored match, deduplicated by config id."""
    records: dict[str, dict] = {}
    for path in sorted(MATCH_DIR.glob("*.json")):
        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise SystemExit(f"Invalid JSON in {path.name}:{line_number}: {exc}")
                config_id = str(row.get("config_id") or "").strip()
                if not config_id:
                    continue

                names = [
                    str(player.get("name") or "").strip()
                    for player in row.get("players") or []
                    if str(player.get("name") or "").strip()
                ]
                existing = records.get(config_id)
                if existing is None:
                    records[config_id] = {
                        "config_id": config_id,
                        "start_at_iso": str(row.get("start_at_iso") or ""),
                        "names": set(names),
                    }
                else:
                    existing["names"].update(names)
                    existing["start_at_iso"] = max(
                        existing["start_at_iso"],
                        str(row.get("start_at_iso") or ""),
                    )

    if not records:
        raise SystemExit(f"No matches found in {MATCH_DIR}")
    return records


def cache_path(cache_dir: Path, config_id: str) -> Path:
    return cache_dir / f"{config_id}.json"


def fetch_detail(
    config_id: str,
    cache_dir: Path,
    refresh: bool,
    offline: bool,
    timeout: int,
    retries: int,
) -> dict:
    path = cache_path(cache_dir, config_id)
    if path.exists() and not refresh:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    if offline:
        raise RuntimeError(f"missing cached history for {config_id}")

    url = MATCH_DETAIL_API.format(config_id[:2], config_id)
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = _session().get(url, timeout=timeout)
            response.raise_for_status()
            payload = response.json()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            with tmp.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
            os.replace(tmp, path)
            return payload
        except Exception as exc:  # noqa: BLE001 - retry every transport error
            last_error = exc
            if attempt < retries - 1:
                time.sleep((2 ** attempt) + random.uniform(2, 4))
    raise RuntimeError(f"failed to fetch {config_id}: {last_error}")


def options_from_detail(detail: dict) -> list[dict]:
    try:
        options = detail["timeline"][0]["data"]["options"]["all"]
    except (KeyError, IndexError, TypeError):
        return []
    if not isinstance(options, list):
        return []
    return [option for option in options if isinstance(option, dict)]


# ---------------------------------------------------------------------------
# Registry building
# ---------------------------------------------------------------------------


def display_name(names: set[str]) -> str:
    """Shortest variant, then lexicographic for deterministic ties."""
    return min(names, key=lambda name: (len(name), name))


def latest_url(
    observations: list[tuple[tuple[str, str], str | None]],
) -> str | None:
    """Pick the URL from the most recent match that actually had one."""
    for _key, url in sorted(observations, key=lambda item: item[0], reverse=True):
        if url:
            return url
    return None


def build_registry(
    records: dict[str, dict],
    details: dict[str, dict],
) -> tuple[dict, list[str], list[str], list[tuple[str, list[str]]]]:
    names_by_id: dict[str, set[str]] = {}
    image_observations: dict[str, list[tuple[tuple[str, str], str | None]]] = {}
    stat_observations: dict[str, list[tuple[tuple[str, str], str | None]]] = {}
    name_to_ids: dict[str, set[str]] = {}
    all_names: set[str] = set()
    missing_images: set[str] = set()

    for config_id, detail in details.items():
        record = records[config_id]
        sort_key = (record["start_at_iso"], config_id)
        for option in options_from_detail(detail):
            name = str(option.get("text") or "").strip()
            player_id = str(option.get("playerId") or "").strip()
            if not name or not player_id:
                continue

            all_names.add(name)
            names_by_id.setdefault(player_id, set()).add(name)
            name_to_ids.setdefault(name, set()).add(player_id)

            image_url = str(option.get("imageUrl") or "").strip() or None
            stat_url = str(option.get("statImageUrl") or "").strip() or None
            image_observations.setdefault(player_id, []).append((sort_key, image_url))
            stat_observations.setdefault(player_id, []).append((sort_key, stat_url))
            if not image_url or not stat_url:
                missing_images.add(f"{config_id}: {name} ({player_id})")

    conflicts = sorted(
        (name, sorted(ids)) for name, ids in name_to_ids.items() if len(ids) > 1
    )

    players = []
    for player_id in sorted(names_by_id, key=_player_id_sort_key):
        names = sorted(names_by_id[player_id])
        entry = {
            "player_id": player_id,
            "display_name": display_name(names_by_id[player_id]),
            "names": names,
        }
        image_url = latest_url(image_observations.get(player_id, []))
        stat_url = latest_url(stat_observations.get(player_id, []))
        if image_url:
            entry["image_url"] = image_url
        if stat_url:
            entry["stat_image_url"] = stat_url
        players.append(entry)

    display_to_ids: dict[str, set[str]] = {}
    for player in players:
        display_to_ids.setdefault(player["display_name"], set()).add(player["player_id"])
    display_conflicts = sorted(
        (name, sorted(ids)) for name, ids in display_to_ids.items() if len(ids) > 1
    )

    split_groups = sorted(
        (
            (player["player_id"], player["names"])
            for player in players
            if len(player["names"]) > 1
        ),
        key=lambda item: _player_id_sort_key(item[0]),
    )

    payload = {
        "schema_version": SCHEMA_VERSION,
        "source": SOURCE,
        "match_count": len(records),
        "player_count": len(players),
        "name_count": len(all_names),
        "players": players,
    }

    problems = []
    for name, ids in conflicts:
        problems.append(f"name maps to multiple player ids: {name!r} -> {ids}")
    for name, ids in display_conflicts:
        problems.append(f"display name collision: {name!r} -> {ids}")
    return payload, problems, sorted(missing_images), split_groups


def _player_id_sort_key(player_id: str) -> tuple[int, int | str]:
    try:
        return (0, int(player_id))
    except ValueError:
        return (1, player_id)


def validate_coverage(records: dict[str, dict], payload: dict) -> list[str]:
    seed_names = {name for record in records.values() for name in record["names"]}
    registry_names = {
        name for player in payload["players"] for name in player.get("names") or []
    }
    missing = sorted(seed_names - registry_names)
    return missing


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(tmp, path)


def print_summary(
    payload: dict,
    split_groups: list[tuple[str, list[str]]],
    missing_images: list[str],
) -> None:
    print(
        f"Matches: {payload['match_count']} · players: {payload['player_count']} "
        f"· names: {payload['name_count']}"
    )
    print(f"Split groups: {len(split_groups)}")
    for player_id, names in split_groups:
        print(f"  {player_id}: {' | '.join(names)}")
    if missing_images:
        print(f"Options without both image URLs: {len(missing_images)}")
        for item in missing_images[:20]:
            print(f"  {item}")
        if len(missing_images) > 20:
            print(f"  … and {len(missing_images) - 20} more")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build data/player_registry.json from Monterosa match history"
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE_DIR,
        help="Directory for cached history.json responses",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Ignore cached history responses and fetch again",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Require every history response to already be in the cache",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="Parallel history requests (default: 6)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=20,
        help="Request timeout in seconds (default: 20)",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=5,
        help="Attempts per history request (default: 5)",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Write the registry even if some history requests failed",
    )
    args = parser.parse_args()

    records = load_seed_matches()
    cache_dir = args.cache_dir
    print(f"Loaded {len(records)} matches from {MATCH_DIR}")
    print(f"History cache: {cache_dir}")

    details: dict[str, dict] = {}
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(
                fetch_detail,
                config_id,
                cache_dir,
                args.refresh,
                args.offline,
                args.timeout,
                args.retries,
            ): config_id
            for config_id in records
        }
        for index, future in enumerate(as_completed(futures), 1):
            config_id = futures[future]
            try:
                details[config_id] = future.result()
            except Exception as exc:  # noqa: BLE001 - report and continue
                errors[config_id] = str(exc)
            if index % 50 == 0 or index == len(futures):
                print(
                    f"  {index}/{len(futures)} matches "
                    f"({len(details)} ok, {len(errors)} failed)",
                    flush=True,
                )

    if errors:
        print(f"History failures: {len(errors)}")
        for config_id, error in list(sorted(errors.items()))[:30]:
            print(f"  {config_id}: {error}")
        if len(errors) > 30:
            print(f"  … and {len(errors) - 30} more")
        if not args.allow_partial:
            raise SystemExit("Refusing to write a partial registry (use --allow-partial)")

    payload, problems, missing_images, split_groups = build_registry(records, details)
    missing_seed_names = validate_coverage(records, payload)

    print_summary(payload, split_groups, missing_images)

    if missing_seed_names:
        problems.append(
            "seed names missing from fetched history: " + ", ".join(missing_seed_names[:50])
        )
    if problems:
        print("Validation failed:")
        for problem in problems:
            print(f"  - {problem}")
        raise SystemExit(1)

    write_json(REGISTRY_PATH, payload)
    write_json(ASSET_PATH, payload)
    write_json(FIXTURE_PATH, payload)
    print(f"Wrote registry to {REGISTRY_PATH}")
    print(f"Wrote Android asset to {ASSET_PATH}")
    print(f"Wrote test fixture to {FIXTURE_PATH}")


if __name__ == "__main__":
    main()
