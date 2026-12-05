# MVP Predictor Dashboard

A tool that aggregates Premier League **Man of the Match (MOTM)** fan-voting data into a per-season player database and visualizes it in a web dashboard.

The vote data comes from the Monterosa CDN API. Each match records every player's vote count and vote share (%), plus which player won the MOTM vote. The pipeline downloads, cleans, aggregates, and displays this data, split by football season (e.g. `2025-2026`, `2026-2027`) so that statistics never leak across seasons.

## Project structure

```
main.py             Standalone Windows beep timer (unrelated to the dashboard; packaged via main.spec)
fetch_data.py       Downloads match data from the Monterosa API -> data/matches/{season}/{config_id}.json
seasons.py          Shared helpers: season detection (get_season) and valid-match check (is_valid_match)
build_db.py         Aggregates per-season match data -> data/players/{season}.json
app.py              Streamlit dashboard (season selector, team filter, sorting, MVP suggestion, comparison)
assets/             Team logo PNGs (used by the dashboard)
data/matches/       Raw per-match vote data, organized into season folders
data/players/       Aggregated per-season player statistics
```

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

# install dependencies
venv\Scripts\pip install -r requirements.txt
```

## 1. Fetch data

Downloads the match list and each match's vote history:

```powershell
venv\Scripts\python fetch_data.py
```

- Saves each match to `data/matches/{season}/{config_id}.json`.
- Skips events that are not valid MOTM matches (test data).
- Skips matches already downloaded, unless `FORCE_REFRESH = True` in `fetch_data.py`.

## 2. Build the player database

Aggregates all matches of a season into `data/players/{season}.json`:

```powershell
# build every season
venv\Scripts\python build_db.py

# build a single season only
venv\Scripts\python build_db.py --season 2026-2027
```

Each player entry contains:

| Field                  | Meaning                                        |
| ---------------------- | ---------------------------------------------- |
| `mvp_count`            | Times the player won the MOTM vote             |
| `total_votes`          | Total fan votes received                       |
| `total_percentage`     | Sum of vote-share percentages across matches   |
| `over_10_pct_matches`  | Matches where the player had >10% of votes     |
| `avg_pct`              | Average vote share per counted match           |

Run `fetch_data.py` again after new matches get votes, then rebuild with `build_db.py` to refresh the data.

## 3. Run the dashboard

```powershell
venv\Scripts\streamlit run app.py
```

Opens at `http://localhost:8501`. The sidebar lets you:

- Pick a **season** (defaults to the most recent one)
- Filter by **team** (logo updates automatically)
- Sort players by any metric (MVP count, votes, vote share, etc.)
- Use the **Compare Players** section to compare selected players side by side

## MOTM Vote QA tool

`vote/` is a separate internal QA tool for monitoring live Man of the Match polls and reproducing/verifying the vote-injection issue described in `vote/BAO-CAO-LO-HONG-VOTE-MOTM.md`. It sends real votes and must only be used on authorized test/staging polls.

```powershell
.\vote\run.ps1
```

See `vote/README.md` for safety limits, verification steps and troubleshooting.