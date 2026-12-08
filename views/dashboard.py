import base64
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import data_store
import fetch_data
import player_stats

BASE_DIR = Path(__file__).resolve().parents[1]
LOGO_DIR = BASE_DIR / "assets"

st.set_page_config(page_title="MVP Predictor", layout="wide")


# =========================
# HELPERS
# =========================
def get_logo_path(team):
    path = LOGO_DIR / f"{team}.png"
    return str(path if path.exists() else LOGO_DIR / "NONE.png")


@st.cache_data(show_spinner=False)
def team_logo_data_uri(team):
    data = Path(get_logo_path(team)).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def render_team_logo(team):
    """Render an inline logo that has its box reserved before painting."""
    st.markdown(
        f'<div style="display:flex; justify-content:center;">'
        f'<img src="{team_logo_data_uri(team)}" width="200" height="200" '
        f'alt="{team} logo" '
        f'style="width:200px; max-width:100%; height:auto; aspect-ratio:1/1;">'
        f"</div>",
        unsafe_allow_html=True,
    )


def fmt_season(season):
    if season == data_store.SEASON_UNKNOWN:
        return "Unknown"
    return season.replace("-", "/")


@st.cache_data(show_spinner="Loading season data…")
def load_data(season, signature):
    """Build the player table from match data; signature invalidates the cache."""
    matches = data_store.load_matches(season)
    stats = player_stats.build_player_stats(matches)

    rows = []
    for name, player in stats.items():
        rows.append(
            {
                "player": name,
                "team": name[:3],
                "mvp_count": player["mvp_count"],
                "over_10_pct_matches": player["over_10_pct_matches"],
                "total_votes": player["total_votes"],
                "total_percentage": player["total_percentage"],
                "avg_pct": player["avg_pct"],
            }
        )

    return pd.DataFrame(rows)


def close_fetch_dialog():
    st.session_state["fetch_dialog_open"] = False
    st.session_state["fetch_phase"] = "idle"
    st.session_state.pop("fetch_error", None)


def open_fetch_dialog():
    st.session_state["fetch_dialog_open"] = True
    st.session_state["fetch_phase"] = "running"
    st.session_state.pop("fetch_error", None)


def run_fetch_ui():
    progress = st.progress(0.0, text="Fetching match list…")
    status = st.status("Fetching data…", expanded=True)
    last_position = 0

    def on_progress(event):
        nonlocal last_position
        stage = event.get("stage") or ""
        total = event.get("total") or 0
        position = event.get("position") or 0

        if total and position:
            should_update = (
                stage != "skip_existing"
                or position == total
                or position - last_position >= 5
            )
            if should_update:
                progress.progress(
                    min(position / total, 1.0),
                    text=f"{position}/{total} matches checked",
                )
                last_position = position

        message = event.get("message")
        if message and stage in ("start", "fetching", "saved", "failed", "done"):
            status.write(message)

    try:
        summary = fetch_data.run_fetch(
            force_refresh=False,
            on_progress=on_progress,
        )
    except Exception as exc:  # noqa: BLE001 - show the error in the dialog
        st.session_state["fetch_phase"] = "error"
        st.session_state["fetch_error"] = f"{type(exc).__name__}: {exc}"
        st.rerun()
        return

    st.session_state["last_fetch"] = {
        "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "summary": summary,
    }
    st.session_state["fetch_phase"] = "done"
    st.cache_data.clear()
    st.rerun()


def render_fetch_summary(summary):
    last = st.session_state.get("last_fetch") or {}
    if last.get("at"):
        st.caption(f"Fetched at {last['at']}")

    metrics = st.columns(4)
    metrics[0].metric("✅ Saved", summary.get("success", 0))
    metrics[1].metric("♻️ Already present", summary.get("existing", 0))
    metrics[2].metric("❌ Failed", summary.get("failed", 0))
    metrics[3].metric("🚫 Not MOTM", summary.get("not_motm", 0))

    st.caption(
        f"{summary.get('total_events', 0)} events · "
        f"{summary.get('valid_events', 0)} valid MOTM matches"
    )

    seasons_updated = summary.get("seasons") or []
    if seasons_updated:
        st.markdown(
            "**Seasons updated:** "
            + ", ".join(f"`{season}`" for season in seasons_updated)
        )

    failed_matches = summary.get("failed_matches") or []
    if failed_matches:
        with st.expander(f"Failed matches ({len(failed_matches)})"):
            st.dataframe(failed_matches, hide_index=True, width="stretch")


@st.dialog(
    "Fetch matches",
    icon="⬇️",
    width="large",
    on_dismiss=close_fetch_dialog,
)
def fetch_dialog():
    phase = st.session_state.get("fetch_phase", "running")

    if phase == "running":
        run_fetch_ui()
        return

    if phase == "error":
        st.error(
            "Fetch failed: "
            + str(st.session_state.get("fetch_error") or "Unknown error")
        )
        if st.button(
            "Close",
            type="primary",
            width="stretch",
            key="fetch_dialog_close_error",
        ):
            close_fetch_dialog()
            st.rerun()
        return

    summary = (st.session_state.get("last_fetch") or {}).get("summary")
    if summary:
        render_fetch_summary(summary)
    else:
        st.warning("No fetch summary available.")

    if st.button(
        "Close",
        type="primary",
        width="stretch",
        key="fetch_dialog_close_summary",
    ):
        close_fetch_dialog()
        st.rerun()


def render_last_fetch():
    last = st.session_state.get("last_fetch")
    if not last:
        return

    summary = last["summary"]
    st.caption(
        f"Last fetch {last['at']}: "
        f"{summary['success']} saved · "
        f"{summary['existing']} already present · "
        f"{summary['failed']} failed."
    )


# =========================
# PRE-RESOLVE SELECTIONS
# =========================
seasons = data_store.list_seasons()

selected_season = None
selected_team = None
df = pd.DataFrame()
teams: list[str] = []

if seasons:
    if st.session_state.get("season_select") not in seasons:
        st.session_state["season_select"] = seasons[0]
    selected_season = st.session_state["season_select"]

    df = load_data(
        selected_season,
        data_store.season_signature(selected_season),
    )

    if not df.empty:
        teams = sorted(df["team"].unique())
        if st.session_state.get("team_select") not in teams:
            st.session_state["team_select"] = teams[0]
        selected_team = st.session_state["team_select"]


# =========================
# SIDEBAR: LOGO + SEASON + FETCH + FILTER + SORT
# =========================
with st.sidebar:
    if selected_team:
        logo_col1, logo_col2, logo_col3 = st.columns([1, 2, 1])
        with logo_col2:
            with st.container(height=130, border=False):
                render_team_logo(selected_team)

    if not seasons:
        if st.button(
            "⬇️ Fetch matches",
            type="primary",
            width="stretch",
            key="fetch_matches_button",
        ):
            open_fetch_dialog()
        render_last_fetch()
    else:
        st.title("📅 Season")
        st.selectbox(
            "Season",
            seasons,
            key="season_select",
            format_func=fmt_season,
        )

        if st.button(
            "⬇️ Fetch matches",
            type="primary",
            width="stretch",
            key="fetch_matches_button",
        ):
            open_fetch_dialog()
        render_last_fetch()

        if not df.empty:
            st.title("🔍 Filter")
            st.selectbox("Select Team", teams, key="team_select")

            st.title("⚙️ Sort")
            sort_column = st.selectbox(
                "Sort by",
                [
                    "mvp_count",
                    "over_10_pct_matches",
                    "total_votes",
                    "total_percentage",
                    "avg_pct",
                ],
            )
            ascending = st.checkbox("Ascending", value=False)

if st.session_state.get("fetch_dialog_open"):
    fetch_dialog()

if not seasons:
    st.title("⚽ MVP Predictor Dashboard")
    st.info(
        "No match data yet. Use **Fetch matches** in the sidebar to download "
        "the latest MOTM data."
    )
    st.stop()

if df.empty:
    st.title("⚽ MVP Predictor Dashboard")
    st.warning(
        f"No player data for season {fmt_season(selected_season)}. "
        "Try fetching the matches again."
    )
    st.stop()

# =========================
# FILTER DATA
# =========================
team_df = df[df["team"] == selected_team].copy()
team_df = team_df.sort_values(by=sort_column, ascending=ascending)

# =========================
# MAIN UI
# =========================
st.title("⚽ MVP Predictor Dashboard")
st.subheader(f"📊 Season {fmt_season(selected_season)} — Team: {selected_team}")

if not team_df.empty:
    top_player = team_df.iloc[0]
    st.success(
        f"🔥 Suggested MVP: {top_player['player']} "
        f"(Total votes: {top_player['total_votes']})"
    )

# =========================
# TABLE DISPLAY
# =========================
display_df = team_df.drop(columns=["team"])
st.dataframe(
    display_df,
    width="stretch",
    hide_index=True,
)

# =========================
# QUICK COMPARE
# =========================
st.subheader("⚖️ Compare Players")

selected_players = st.multiselect(
    "Select players to compare",
    team_df["player"].tolist(),
)

if selected_players:
    compare_df = team_df[team_df["player"].isin(selected_players)].drop(
        columns=["team"]
    )
    st.dataframe(compare_df, width="stretch", hide_index=True)
