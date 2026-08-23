import os
import json
import sys
import argparse

sys.stdout.reconfigure(encoding="utf-8")

from seasons import get_season, is_valid_match

MATCH_DIR = "data/matches"
PLAYERS_DIR = "data/players"
TEAM_NAME_MAP  = {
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
    "Ipswich Town": "IPS"
}


def load_matches():
    matches = []

    for root, _dirs, files in os.walk(MATCH_DIR):
        for file_name in files:
            if not file_name.endswith(".json"):
                continue

            path = os.path.join(root, file_name)

            with open(path, "r", encoding="utf-8") as f:
                try:
                    matches.append(json.load(f))
                except Exception as e:
                    print(f"❌ Error reading {file_name}: {e}")

    return matches


def get_match_season(match):
    season = match.get("season")
    if season:
        return season

    start_at_iso = match.get("start_at_iso")
    if start_at_iso:
        return get_season(start_at_iso)

    return None


def build_players_db(matches):
    players = {}

    for match in matches:
        print('Processing match ', match["config_id"])

        for i in range(len(match["players"])):
            p = match["players"][i]
            if p["percentage"] < 10:
                continue

            team_name = match["teamA"] if i < len(match["players"])/2 else match["teamB"]
            name = TEAM_NAME_MAP.get(team_name, team_name[:3]) + " " + p["name"]
            if name not in players:
                players[name] = {
                    # "team": team_name,
                    "mvp_count": 0,
                    "total_votes": 0,
                    "total_percentage": 0,
                    "over_10_pct_matches": 0
                }

            players[name]["total_votes"] += p["votes"]
            players[name]["total_percentage"] += p["percentage"]
            players[name]["over_10_pct_matches"] += 1

            if match["mvp_index"] == i:
                players[name]["mvp_count"] += 1

        # break # test 1 trận

    return players


def add_derived_metrics(players):
    for name, p in players.items():
        matches = p["over_10_pct_matches"]

        if matches == 0:
            continue

        # 📊 average vote %
        p["avg_pct"] = round(p["total_percentage"] / matches, 2)

        # 🏆 MVP rate
        # p["mvp_rate"] = round(p["mvp_count"] / matches, 3)

        # 📈 consistency (>10%)
        # p["consistency"] = round(p["over_10_pct_matches"] / matches, 3)

        # 🔥 bias score (secret weapon)
        # p["bias_score"] = round(p["avg_pct"] * p["consistency"], 2)

    return players


def save_players(players, season):
    path = os.path.join(PLAYERS_DIR, f"{season}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(players, f, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Build per-season player databases from match data")
    parser.add_argument("--season", help="Build only this season (e.g. 2026-2027). Default: build all seasons.")
    args = parser.parse_args()

    print("📦 Loading matches...")
    matches = load_matches()
    print(f"Total matches: {len(matches)}")

    seasons = {}
    for match in matches:
        if not is_valid_match(match.get("name", "")):
            print(f"⏩ Skip {match.get('config_id')} (not a valid MOTM match)")
            continue

        season = get_match_season(match)
        if not season:
            print(f"⚠️ Skip {match.get('config_id')} (no season info)")
            continue

        seasons.setdefault(season, []).append(match)

    if args.season:
        if args.season not in seasons:
            print(f"❌ No matches found for season {args.season}. Available: {sorted(seasons)}")
            sys.exit(1)
        seasons = {args.season: seasons[args.season]}

    os.makedirs(PLAYERS_DIR, exist_ok=True)

    for season in sorted(seasons):
        season_matches = seasons[season]
        print(f"\n🧠 Building {season} ({len(season_matches)} matches)...")
        players = build_players_db(season_matches)

        print("📊 Calculating metrics...")
        players = add_derived_metrics(players)

        print(f"💾 Saving {season}.json...")
        save_players(players, season)

    print("\n✅ Done!")


if __name__ == "__main__":
    main()