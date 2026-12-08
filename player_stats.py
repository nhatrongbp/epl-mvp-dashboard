"""Derive per-season player statistics from raw match data.

The dashboard builds this on demand; player statistics are never persisted.
"""

from __future__ import annotations

from seasons import is_valid_match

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


def build_player_stats(matches: list[dict]) -> dict[str, dict]:
    """Aggregate matches into ``{team-prefixed player name: stats}``.

    A player only contributes to a match when their vote share is at least
    10%, matching the original aggregation behaviour.
    """
    players: dict[str, dict] = {}

    for match in matches:
        if not is_valid_match(match.get("name", "")):
            continue

        match_players = match.get("players") or []
        team_a = match.get("teamA") or ""
        team_b = match.get("teamB") or ""
        midpoint = len(match_players) / 2
        mvp_index = match.get("mvp_index")

        for index, player in enumerate(match_players):
            if player.get("percentage", 0) < 10:
                continue

            team_name = team_a if index < midpoint else team_b
            name = f"{team_prefix(team_name)} {player.get('name', 'Unknown')}"

            if name not in players:
                players[name] = {
                    "mvp_count": 0,
                    "total_votes": 0,
                    "total_percentage": 0,
                    "over_10_pct_matches": 0,
                }

            players[name]["total_votes"] += player.get("votes", 0)
            players[name]["total_percentage"] += player.get("percentage", 0)
            players[name]["over_10_pct_matches"] += 1

            if mvp_index == index:
                players[name]["mvp_count"] += 1

    return add_derived_metrics(players)


def add_derived_metrics(players: dict[str, dict]) -> dict[str, dict]:
    for player in players.values():
        matches = player["over_10_pct_matches"]
        if matches == 0:
            continue

        player["avg_pct"] = round(player["total_percentage"] / matches, 2)

    return players
