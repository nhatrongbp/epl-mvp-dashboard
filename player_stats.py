"""Derive per-season player statistics from raw match data.

The dashboard builds this on demand; player statistics are never persisted.

Names are resolved through ``player_registry`` so one player is not split into
two rows when Monterosa switches between a short and a full name. The identity
is the stable ``player_id`` (from the row or the registry), scoped to the team
code; without an id the name is used as the fallback identity.
"""

from __future__ import annotations

from seasons import is_valid_match

import player_registry

TEAM_NAME_MAP = {
    "Arsenal": "ARS",
    "Aston Villa": "AVL",
    "Bournemouth": "BOU",
    "Brentford": "BRE",
    "Brighton and Hove Albion": "BHA",
    "Chelsea": "CHE",
    "Crystal Palace": "CRY",
    "Everton": "EVE",
    "Fulham": "FUL",
    "Liverpool": "LIV",
    "Manchester City": "MCI",
    "Manchester United": "MUN",
    "Newcastle United": "NEW",
    "Nottingham Forest": "NFO",
    "Tottenham Hotspur": "TOT",
    "West Ham United": "WHU",
    "Wolverhampton Wanderers": "WOL",

    # 3 đội thăng hạng (từ Championship 2024–25)
    "Burnley": "BUR",
    "Leeds United": "LEE",
    "Sunderland": "SUN",

    # 3 đội thăng hạng (từ Championship 2025–26)
    "Coventry City": "COV",
    "Hull City": "HUL",
    "Ipswich Town": "IPS",
}


def team_prefix(team_name: str) -> str:
    return TEAM_NAME_MAP.get(team_name, team_name[:3])


def _display_name(
    identity: str,
    observed_names: set[str],
    registry: player_registry.PlayerRegistry,
) -> str:
    entry = registry.by_id.get(identity)
    if entry is not None:
        return entry.display_name
    if observed_names:
        return min(observed_names, key=lambda name: (len(name), name))
    return "Unknown"


def build_player_stats(
    matches: list[dict],
    registry: player_registry.PlayerRegistry | None = None,
) -> dict[str, dict]:
    """Aggregate matches into ``{team-prefixed player name: stats}``.

    A player only contributes to a match when their vote share is at least
    10%, matching the original aggregation behaviour. Rows without a
    ``player_id`` are resolved by name through the registry; rows for a new
    player keep their own id and name.
    """
    if registry is None:
        registry = player_registry.load()

    players: dict[tuple[str, str], dict] = {}

    for match in matches:
        if not is_valid_match(match.get("name", "")):
            continue

        match_players = match.get("players") or []
        team_a = match.get("teamA") or ""
        team_b = match.get("teamB") or ""
        midpoint = len(match_players) / 2
        mvp_index = match.get("mvp_index")

        for index, player in enumerate(match_players):
            if (player.get("percentage") or 0) < 10:
                continue

            team_name = team_a if index < midpoint else team_b
            team = team_prefix(team_name)
            entry = registry.resolve(player)
            raw_name = str(player.get("name") or "Unknown").strip() or "Unknown"
            player_id = (
                str(player.get("player_id") or "").strip()
                or (entry.player_id if entry else "")
            )
            display_name = entry.display_name if entry else raw_name
            identity = player_id or raw_name

            key = (team, identity)
            if key not in players:
                players[key] = {
                    "names": set(),
                    "mvp_count": 0,
                    "total_votes": 0,
                    "total_percentage": 0,
                    "over_10_pct_matches": 0,
                }

            stats = players[key]
            stats["names"].add(display_name)
            stats["total_votes"] += player.get("votes", 0)
            stats["total_percentage"] += player.get("percentage", 0)
            stats["over_10_pct_matches"] += 1

            if mvp_index == index:
                stats["mvp_count"] += 1

    result: dict[str, dict] = {}
    for (team, identity), values in players.items():
        names = values.pop("names")
        display_name = _display_name(identity, names, registry)
        key = f"{team} {display_name}"
        if key in result:
            raise ValueError(
                f"player key collision for {key!r}; regenerate the player "
                "registry and check for duplicate names"
            )
        result[key] = values

    return add_derived_metrics(result)


def add_derived_metrics(players: dict[str, dict]) -> dict[str, dict]:
    for player in players.values():
        matches = player["over_10_pct_matches"]
        if matches == 0:
            continue

        player["avg_pct"] = round(player["total_percentage"] / matches, 2)

    return players
