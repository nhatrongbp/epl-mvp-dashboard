# Parity with the desktop Python app

Android duplicates the desktop's data rules on purpose: the phone works
offline without a server, so `seasons.py`, `player_stats.py`,
`data_store.py` and `views/dashboard.py` have Kotlin equivalents.

When a rule changes on the desktop, update the Kotlin side **and** regenerate
the parity fixture before releasing either app.

## Rules that must stay identical

### Season (`seasons.py` / `data_store.py`)

- Parse `start_at_iso` like Python's `datetime.fromisoformat` after replacing
  `Z` with `+00:00`.
- `month >= 6` → season starts in that year; otherwise `year - 1`.
- Stored `season` wins; otherwise derive from the timestamp; otherwise
  `unknown`.
- Boundary cases: 31/05 is the previous season, 01/06 starts the new season.
- Display as `2025/2026`; `unknown` displays as `Unknown`.
- `name.startswith("MOTM")` is case-sensitive.

### Team codes (`player_stats.TEAM_NAME_MAP`)

- 23 clubs currently mapped; fallback is the first three characters of the
  team name (`teamName.take(3)`).
- Promote/relegate changes must update the map and logos in both projects.

### Player stats (`player_stats.build_player_stats`)

For every valid MOTM match:

- Skip players whose `percentage < 10`.
- Team is `teamA` when `index * 2 < players.size`, otherwise `teamB`
  (equivalent to `index < len(players) / 2`, including odd counts).
- Key is `"{team_code} {player_name}"`.
- Accumulate `total_votes`, `total_percentage`, `over_10_pct_matches`.
- Add one to `mvp_count` when `mvp_index == index`.
- `avg_pct = round(total_percentage / over_10_pct_matches, 2)` with Python's
  half-even rounding. Kotlin uses `BigDecimal` with `RoundingMode.HALF_EVEN`.

### Team list and sorting

- Teams come from the season's player stats, sorted by team code.
- Sort fields: `mvp_count`, `over_10_pct_matches`, `total_votes`,
  `total_percentage`, `avg_pct`.
- Default is `mvp_count` descending; ascending is a toggle.
- Player key is the final tie-break so results are deterministic.

### MVP suggestion

- Android intentionally improves on the desktop: the MVP card always uses the
  highest `mvp_count`, then highest `total_votes`, then player key.
- It does not follow the user's current sort field.

### Dates (`views/dashboard.py`)

- Display `dd/MM/yyyy`.
- Format in the ISO string's own offset; do not convert to the phone's timezone.

### Match browser

- Only valid MOTM matches for the selected team.
- Match by `team_prefix(teamA)` / `team_prefix(teamB)`.
- Newest `start_at_iso` first (stable order for equal timestamps).
- Home/Away is decided by `teamA`.
- Total votes is the sum of every player's votes.
- Winner is `mvp_index` when it is in range; otherwise there is no winner.
- The match detail list is sorted by votes descending (then stored index) for
  mobile readability. Team assignment and the winner still come from the
  original stored index, never from the display order.

### Fetch transform (`fetch_data.transform_match`)

- Listings are filtered by `name.startsWith("MOTM")` (case-sensitive).
- The listing id is the `config_id`; `custom_fields.all.optaId` becomes
  `opta_id`.
- `season` comes from `start_at_iso`; an absent timestamp stores `unknown`,
  an invalid timestamp fails that match.
- The detail `config.name` is the match name.
- `teamA` / `teamB` come from `timeline[0].custom_fields.all`.
- `options.all` and `results` must have the same length; a mismatch fails the
  match and does not stop the job.
- `mvp_index` is the first player with the highest `votes`; an empty poll
  stores `-1` like the desktop script.
- Retry counts and backoff match the desktop: listings 8 attempts, detail 3
  attempts, `2^attempt + random(2..4)` seconds between attempts.
- Save one match at a time (deduped by `config_id`, atomic file replace), so a
  killed process keeps completed matches and the next run skips them.

### Player identity and name merging (`player_registry.py` / `PlayerRegistry.kt`)

- `data/player_registry.json` is generated from every stored match detail by
  `android/tools/build-player-registry.py`; it maps each observed name variant
  to a stable `playerId`.
- Identity resolution: use the row's `player_id` when present; otherwise look
  up the exact name in the registry; otherwise fall back to the row name.
- Group players by `(team_code, identity)`. Never merge across teams.
- Display name: the registry `display_name` when known, otherwise the shortest
  observed name (then lexicographic). `display_name` itself is the shortest
  variant, chosen once by the generator so Python and Kotlin never disagree.
- Stats key remains `"{team_code} {display_name}"`.
- The generator fails on a name mapped to multiple ids or a duplicate display
  name; these would silently merge different players.
- New fetches persist `player_id`, `image_url`, `stat_image_url` on each player
  row (snake_case, omitted when empty). Legacy seed rows without these fields
  still merge through the registry.
- Match Detail uses the same canonical display name as the stats table.

### Player photos (Android only)

- Android bundles the registry as `assets/player_registry.json`.
- `image_url` (500×500) is used in the player detail sheet; `stat_image_url`
  (portrait crop) is used in the Suggested MVP and MOTM hero cards.
- Coil caches viewed photos for offline use; a missing/offline/failed image
  falls back to the team logo. The Streamlit dashboard does not show photos.

## Parity fixture

`app/src/test/resources/fixtures/2025-2026.json` is a copy of the desktop
season file. `2025-2026.expected-stats.json` is generated by the Python
engine; `player_registry.json` is a copy of the shared registry. The Android
`ParityTest` resolves the fixture through the registry, then must match every
player row and the team list.

Regenerate both when the desktop data or rules change:

```powershell
python android/tools/generate-parity-fixture.py
```

The script imports the desktop `player_stats` module and writes the fixture
into `android/app/src/test/resources/fixtures/`. Python is only needed during
development; the committed fixture keeps the Android build self-contained.
