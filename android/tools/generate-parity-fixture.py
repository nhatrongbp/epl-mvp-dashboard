"""Regenerate the Android parity fixtures from the desktop Python engine.

Run from anywhere:

    python android/tools/generate-parity-fixture.py

The generated fixture is committed so Android unit tests never need Python.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ANDROID_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = ANDROID_DIR.parent
SEASON = "2025-2026"

sys.path.insert(0, str(REPO_DIR))

import player_registry  # noqa: E402
import player_stats  # noqa: E402


def main() -> None:
    source = REPO_DIR / "data" / "matches" / f"{SEASON}.json"
    source_registry = REPO_DIR / "data" / "player_registry.json"
    fixtures = ANDROID_DIR / "app" / "src" / "test" / "resources" / "fixtures"

    if not source_registry.exists():
        raise SystemExit(
            "Missing data/player_registry.json. Run "
            "`python android/tools/build-player-registry.py` first."
        )

    matches = [
        json.loads(line)
        for line in source.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    stats = player_stats.build_player_stats(matches, player_registry.load())

    players = []
    for key, values in sorted(stats.items()):
        players.append(
            {
                "player": key,
                "team": key[:3],
                "mvp_count": values["mvp_count"],
                "over_10_pct_matches": values["over_10_pct_matches"],
                "total_votes": values["total_votes"],
                "total_percentage": values["total_percentage"],
                "avg_pct": values["avg_pct"],
            }
        )

    payload = {
        "season": SEASON,
        "match_count": len(matches),
        "teams": sorted({player["team"] for player in players}),
        "players": players,
    }

    fixtures.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, fixtures / f"{SEASON}.json")
    shutil.copyfile(source_registry, fixtures / "player_registry.json")
    (fixtures / f"{SEASON}.expected-stats.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"Wrote {len(players)} player rows / {len(matches)} matches "
        f"to {fixtures}"
    )


if __name__ == "__main__":
    main()
