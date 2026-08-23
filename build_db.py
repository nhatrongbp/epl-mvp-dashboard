import os
import json

MATCH_DIR = "data/matches"
OUTPUT_FILE = "data/players.json"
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
    "Sunderland": "SUN"
}


def load_matches():
    matches = []

    for file_name in os.listdir(MATCH_DIR):
        if not file_name.endswith(".json"):
            continue

        path = os.path.join(MATCH_DIR, file_name)

        with open(path, "r", encoding="utf-8") as f:
            try:
                matches.append(json.load(f))
            except Exception as e:
                print(f"❌ Error reading {file_name}: {e}")

    return matches


def build_players_db(matches):
    players = {}

    for match in matches:
        print('Processing match ', match["config_id"])

        for i in range(len(match["players"])):
            p = match["players"][i]
            if p["percentage"] < 10:
                continue

            team_name = match["teamA"] if i < len(match["players"])/2 else match["teamB"]
            name = TEAM_NAME_MAP [team_name] + " " + p["name"]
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


def save_players(players):
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(players, f, ensure_ascii=False, indent=2)


def main():
    print("📦 Loading matches...")
    matches = load_matches()
    print(f"Total matches: {len(matches)}")

    print("🧠 Building player database...")
    players = build_players_db(matches)

    print("📊 Calculating metrics...")
    players = add_derived_metrics(players)

    print("💾 Saving players.json...")
    save_players(players)

    print("✅ Done!")


if __name__ == "__main__":
    main()