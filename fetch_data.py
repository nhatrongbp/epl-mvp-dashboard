import random
import requests
import os
import json
import time
import sys

sys.stdout.reconfigure(encoding="utf-8")

from seasons import get_season, is_valid_match

# =========================
# CONFIG
# =========================
MATCH_LIST_API = "https://cdn.monterosa.cloud/projects/0e/0ece2d8f-52d8-4b3d-a409-36bac21f2280/listings.json"
MATCH_DETAIL_API = "https://cdn.monterosa.cloud/events/{}/{}/history.json"

OUTPUT_DIR = "data/matches"
# FORCE_REFRESH = True # fetch cả những trận đã fetch
FORCE_REFRESH = False # fetch những trận chưa fetch
SLEEP_TIME_MIN = 2  # tránh spam request
SLEEP_TIME_MAX = 4  # tránh spam request

# =========================
# SETUP
# =========================
os.makedirs(OUTPUT_DIR, exist_ok=True)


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


# =========================
# FETCH MATCH LIST
# =========================
def fetch_match_list():
    print("Fetching match list...")
    return fetch_with_retry(MATCH_LIST_API).get("events", [])


# =========================
# FETCH MATCH DETAIL
# =========================
def fetch_match_detail(config_id, retries=3):
    url = MATCH_DETAIL_API.format(config_id[:2], config_id)
    print(url)
    return fetch_with_retry(url)


# =========================
# TRANSFORM DATA
# =========================
def transform_match(event):
    config_id = event["id"]
    match_id = event["custom_fields"]["all"]["optaId"]

    start_at_iso = event.get("start_at_iso")
    season = get_season(start_at_iso) if start_at_iso else None

    try:
        raw = fetch_match_detail(config_id)
    except Exception as e:
        print(f"❌ Failed match {config_id}: {e}")
        return None

    try:
        timeline = raw["timeline"][0]["data"]
        players = timeline["options"]["all"]
        results = timeline["results"]
    except Exception as e:
        print(f"❌ Bad data {config_id}: {e}")
        return None

    # build player list
    player_list = []

    max_votes = -1
    mvp_index = -1

    for i in range(len(players)):
        votes = results[i]["votes"]
        if votes > max_votes:
            max_votes = votes
            mvp_index = i

    for i in range(len(players)):
        player_list.append({
            "name": players[i]["text"],
            "votes": results[i]["votes"],
            "percentage": results[i]["percentage"]
        })

    return {
        "opta_id": match_id,
        "config_id": config_id,
        "start_at_iso": start_at_iso,
        "season": season,
        "name": raw["config"]["name"],
        "teamA": raw["timeline"][0]["custom_fields"]["all"]["teamA"],
        "teamB": raw["timeline"][0]["custom_fields"]["all"]["teamB"],
        "mvp_index": mvp_index,
        "players": player_list
    }


# =========================
# SAVE FILE
# =========================
def save_match(match_data):
    season = match_data.get("season") or "unknown"
    season_dir = os.path.join(OUTPUT_DIR, season)
    os.makedirs(season_dir, exist_ok=True)

    match_id = match_data["config_id"] or match_data["match_id"]
    path = os.path.join(season_dir, f"{match_id}.json")

    with open(path, "w", encoding="utf-8") as f:
        json.dump(match_data, f, ensure_ascii=False, indent=2)


def file_exists(event):
    file_id = event["id"]
    start_at_iso = event.get("start_at_iso")
    season = get_season(start_at_iso) if start_at_iso else "unknown"
    path = os.path.join(OUTPUT_DIR, season, f"{file_id}.json")
    return os.path.exists(path)


# =========================
# MAIN
# =========================
def main():
    events = fetch_match_list()

    print(f"Total events: {len(events)}")

    success, skipped, failed = 0, 0, 0

    for event in events:
        config_id = event["id"]

        # 🔥 SKIP TEST / NON-MOTM EVENTS
        if not is_valid_match(event.get("name", "")):
            print(f"⏩ Skip {config_id} (not a valid MOTM match)")
            skipped += 1
            continue

        # 🔥 CHECK EXISTING FILE
        if not FORCE_REFRESH and file_exists(event):
            print(f"⏩ Skip {config_id} (already exists)")
            skipped += 1
            continue

        print(f"\nProcessing {config_id}...")

        match_data = transform_match(event)

        if match_data:
            save_match(match_data)
            success += 1
        else:
            failed += 1

        # if success == 10: # test thử 1 trận
        #     break

    print("\nDone!")
    print(f"✅ Success: {success}")
    print(f"⏩ Skipped: {skipped}")
    print(f"❌ Failed: {failed}")


if __name__ == "__main__":
    main()