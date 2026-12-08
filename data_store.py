"""NDJSON storage for per-season match data.

Each season is stored in ``data/matches/{season}.json`` with exactly one
compact JSON object per line.  The file is rewritten atomically and rows are
de-duplicated by ``config_id`` so refetching a match replaces its old row.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Iterable

from seasons import get_season

BASE_DIR = Path(__file__).resolve().parent
MATCH_DIR = BASE_DIR / "data" / "matches"
SEASON_UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Paths / seasons
# ---------------------------------------------------------------------------


def season_path(season: str) -> Path:
    return MATCH_DIR / f"{season}.json"


def list_seasons() -> list[str]:
    """Return seasons newest-first, with the 'unknown' bucket last."""
    if not MATCH_DIR.exists():
        return []

    seasons = sorted(
        (
            path.stem
            for path in MATCH_DIR.glob("*.json")
            if path.is_file()
        ),
        reverse=True,
    )
    known = [season for season in seasons if season != SEASON_UNKNOWN]
    if SEASON_UNKNOWN in seasons:
        known.append(SEASON_UNKNOWN)
    return known


def season_signature(season: str) -> tuple[int, int]:
    """Cheap fingerprint used to invalidate dashboard caches after a fetch."""
    try:
        stat = season_path(season).stat()
    except OSError:
        return (0, 0)
    return (stat.st_mtime_ns, stat.st_size)


def get_match_season(match: dict, fallback: str | None = None) -> str:
    season = match.get("season")
    if season:
        return str(season)

    start_at_iso = match.get("start_at_iso")
    if start_at_iso:
        try:
            return get_season(start_at_iso)
        except (TypeError, ValueError):
            pass

    return fallback or SEASON_UNKNOWN


# ---------------------------------------------------------------------------
# Read / write
# ---------------------------------------------------------------------------


def load_matches(season: str) -> list[dict]:
    """Read one season file, skipping blank or malformed lines."""
    path = season_path(season)
    if not path.exists():
        return []

    matches: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                match = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"⚠️ Skip {path.name}:{line_number}: {exc}")
                continue
            if not isinstance(match, dict) or not match.get("config_id"):
                print(f"⚠️ Skip invalid match at {path.name}:{line_number}")
                continue
            matches.append(match)
    return matches


def load_indexes() -> dict[str, dict[str, dict]]:
    """Load every season into ``{season: {config_id: match}}``."""
    return {
        season: {match["config_id"]: match for match in load_matches(season)}
        for season in list_seasons()
    }


def save_season(season: str, matches: Iterable[dict]) -> Path:
    """Write a season file atomically, deduplicated and deterministically sorted."""
    MATCH_DIR.mkdir(parents=True, exist_ok=True)
    path = season_path(season)

    unique: dict[str, dict] = {}
    for match in matches:
        config_id = match.get("config_id")
        if config_id:
            unique[str(config_id)] = match

    ordered = sorted(
        unique.values(),
        key=lambda match: (
            str(match.get("start_at_iso") or ""),
            str(match.get("config_id") or ""),
        ),
    )

    tmp_path = path.with_name(f"{path.name}.tmp")
    try:
        with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
            for match in ordered:
                handle.write(
                    json.dumps(
                        match,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                )
                handle.write("\n")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    return path


def upsert_match(
    match: dict,
    indexes: dict[str, dict[str, dict]] | None = None,
) -> str:
    """Insert or replace one match. Returns the season it was written to."""
    config_id = match.get("config_id")
    if not config_id:
        raise ValueError("match is missing config_id")

    season = get_match_season(match)
    match["season"] = season

    if indexes is None:
        indexes = load_indexes()

    season_index = indexes.setdefault(season, {})
    season_index[str(config_id)] = match
    save_season(season, season_index.values())
    return season


# ---------------------------------------------------------------------------
# One-time migration from the old per-match folder layout
# ---------------------------------------------------------------------------


def migrate_legacy_matches(remove_legacy: bool = True) -> dict:
    """Move ``data/matches/{season}/{config_id}.json`` files into NDJSON files.

    Returns a summary dict for the CLI.  When ``remove_legacy`` is true, the
    old match files and now-empty season folders are deleted after a successful
    write.
    """
    summary = {
        "legacy_files": 0,
        "migrated": 0,
        "duplicates": 0,
        "errors": 0,
        "seasons": {},
        "removed_dirs": [],
    }

    if not MATCH_DIR.exists():
        return summary

    indexes = load_indexes()
    legacy_dirs = sorted(
        path for path in MATCH_DIR.iterdir() if path.is_dir()
    )

    for legacy_dir in legacy_dirs:
        for path in sorted(legacy_dir.glob("*.json")):
            summary["legacy_files"] += 1
            try:
                with path.open("r", encoding="utf-8") as handle:
                    match = json.load(handle)
            except Exception as exc:  # noqa: BLE001 - report and continue
                print(f"❌ Error reading {path}: {exc}")
                summary["errors"] += 1
                continue

            if not isinstance(match, dict) or not match.get("config_id"):
                print(f"❌ Invalid match data in {path}")
                summary["errors"] += 1
                continue

            season = get_match_season(match, fallback=legacy_dir.name)
            match["season"] = season

            season_index = indexes.setdefault(season, {})
            if match["config_id"] in season_index:
                summary["duplicates"] += 1
            season_index[match["config_id"]] = match

            summary["migrated"] += 1
            summary["seasons"][season] = (
                summary["seasons"].get(season, 0) + 1
            )

    for season, season_index in indexes.items():
        save_season(season, season_index.values())

    if remove_legacy:
        for legacy_dir in legacy_dirs:
            for path in legacy_dir.glob("*.json"):
                path.unlink()
            try:
                legacy_dir.rmdir()
                summary["removed_dirs"].append(legacy_dir.name)
            except OSError:
                # Directory still contains non-json files; leave it alone.
                pass

    return summary
