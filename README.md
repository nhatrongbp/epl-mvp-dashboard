# MVP Predictor Dashboard

A tool that aggregates Premier League **Man of the Match (MOTM)** fan-voting data into per-season player statistics and visualizes it in a web dashboard.

The vote data comes from the Monterosa CDN API. Each match records every player's vote count and vote share (%), plus which player won the MOTM vote. The pipeline downloads, cleans and aggregates this data, split by football season (e.g. `2025-2026`, `2026-2027`) so that statistics never leak across seasons.

## Project structure

```
app.py              Streamlit multipage entrypoint (Dashboard + Vote Tool)
monitor_presence.py Per-session Vote Tool presence tracking for monitor auto-stop
views/dashboard.py  Dashboard page: data fetch, season/team filters, sorting, MVP suggestion, player comparison, match browser
data_store.py       Per-season NDJSON storage helpers and legacy-layout migration
fetch_data.py       Downloads match data from the Monterosa API -> data/matches/{season}.json
seasons.py          Shared helpers: season detection (get_season) and valid-match check (is_valid_match)
player_stats.py     Derives per-season player statistics from match data at runtime
player_registry.py  Loads the shared player-id/name/photo registry used to merge name variants
assets/             Team logo PNGs (used by the dashboard)
data/matches/       One NDJSON file per season, one match per line
data/player_registry.json  Shared playerId -> name variants + photo URLs
vote/               MOTM Vote QA tool, also available as a page in the dashboard
```

Player statistics are **not stored**. They are computed from `data/matches/{season}.json` every time the dashboard loads a season.

## Season rule

A match belongs to season `202x-202(y)` when it took place between **June 1 of 202x** and **June 1 of 202(x+1)**. For example:

- `2025-12-14` -> `2025-2026`
- `2026-08-22` -> `2026-2027`

Only matches whose name starts with `MOTM` are counted as valid real matches; test/repurposed events are skipped during both fetching and aggregation.

## Setup

Requires Python 3.10+ on Windows.

```powershell
# create a virtual environment (once)
python -m venv venv

# activate it
venv\Scripts\Activate.ps1

# install dependencies (dashboard + vote tool)
venv\Scripts\pip install -r requirements.txt
```

## 1. Fetch data

The dashboard has a **⬇️ Fetch matches** button in the sidebar. It opens a dialog with live progress and a summary when done:

- Fetches only matches that are not stored yet.
- Shows saved / already-present / failed counts, updated seasons and failed match IDs.
- To refetch every match (useful for final vote counts), use the CLI with `--force` below.

The CLI does the same:

```powershell
# fetch new matches only
venv\Scripts\python fetch_data.py

# refetch every match
venv\Scripts\python fetch_data.py --force
```

Data layout:

- `data/matches/{season}.json` — NDJSON, one compact JSON object per line.
- A refetched match replaces its old line (deduplicated by `config_id`).
- New fetches also store each player's `player_id`, `image_url` and
  `stat_image_url` when the API provides them; old rows without these fields
  still work.
- Writes are atomic, so an interrupted fetch does not corrupt the season file.
- Events that are not valid MOTM matches (test data) are skipped.

### Player registry

`data/player_registry.json` maps every observed player-name variant to a stable
`playerId`, plus the 500×500 and stat photo URLs. It is generated from the
current match data:

```powershell
venv\Scripts\python android\tools\build-player-registry.py
```

The generator caches `history.json` responses under
`android/.cache/player-registry/`, validates that no name maps to two player
ids, and writes the desktop, Android-asset and parity-fixture copies. Refresh
it after fetching new matches (and before building the Android seed).

### Migrating the old per-match layout

If the repo still has `data/matches/{season}/{config_id}.json` folders, run once:

```powershell
venv\Scripts\python fetch_data.py --migrate-legacy
```

This consolidates the files into `data/matches/{season}.json` and removes the old folders. Add `--keep-legacy` to keep the old files.

## 2. Player statistics (derived)

There is no build step. The dashboard reads the season's matches and aggregates them in memory:

| Field                  | Meaning                                        |
| ---------------------- | ---------------------------------------------- |
| `mvp_count`            | Times the player won the MOTM vote             |
| `total_votes`          | Total fan votes received                       |
| `total_percentage`     | Sum of vote-share percentages across matches   |
| `over_10_pct_matches`  | Matches where the player had at least 10%      |
| `avg_pct`              | Average vote share per counted match           |

Only matches where a player had at least 10% of the votes contribute to that player's totals.

Player rows are merged by stable `player_id` (falling back to a registry lookup
by name for older rows), then grouped per team. This prevents one player from
appearing twice when Monterosa switches between a short and a full name (for
example `Bruno Fernandes` / `Bruno Borges Fernandes`). The match browser uses
the same canonical name.

## 3. Run the dashboard

```powershell
venv\Scripts\streamlit run app.py
```

or

```
.\venv\Scripts\python.exe -m streamlit run app.py --server.port 8501
```

Opens at `http://localhost:8501`. The top navigation has two pages:

- **Dashboard** (`/`) — data fetch, season selector, team filter, sorting, MVP suggestion, player comparison, and a **Matches** tab listing every match of the selected team in the selected season.
- **Vote Tool** (`/vote`) — the MOTM vote QA lab described below.

## MOTM Vote QA tool

`vote/` is a separate internal QA tool for monitoring live Man of the Match polls and reproducing/verifying the vote-injection issue described in `vote/BAO-CAO-LO-HONG-VOTE-MOTM.md`. It sends real votes and must only be used on authorized test/staging polls.

Live event monitors only run while at least one Vote Tool page is open. Leaving the page or closing the tab stops their WebSockets; returning reconnects them. A running vote job is not stopped.

It can be opened from the multipage app or run standalone:

```powershell
.\vote\run.ps1
```

See `vote/README.md` for safety limits, verification steps and troubleshooting.
