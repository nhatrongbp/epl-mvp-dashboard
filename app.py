import streamlit as st
import json
import pandas as pd
import os
import glob

LOGO_DIR = "assets"

def get_logo_path(team):
    path = os.path.join(LOGO_DIR, f"{team}.png")
    return path if os.path.exists(path) else os.path.join(LOGO_DIR, "NONE.png")

PLAYERS_DIR = "data/players"

def get_seasons():
    files = glob.glob(os.path.join(PLAYERS_DIR, "*.json"))
    return sorted((os.path.splitext(os.path.basename(f))[0] for f in files), reverse=True)

def fmt_season(season):
    return season.replace("-", "/")

st.set_page_config(page_title="MVP Predictor", layout="wide")

# =========================
# LOAD DATA
# =========================
@st.cache_data
def load_data(season):
    with open(os.path.join(PLAYERS_DIR, f"{season}.json"), "r", encoding="utf-8") as f:
        data = json.load(f)

    rows = []
    for name, p in data.items():
        row = {
            "player": name,
            "team": name[:3],
            # "team": p.get("team", "Unknown"),
            "mvp_count": p["mvp_count"],
            "over_10_pct_matches": p["over_10_pct_matches"],
            "total_votes": p["total_votes"],
            "total_percentage": p["total_percentage"],
            "avg_pct": p["avg_pct"],
            # "consistency": p["consistency"],
            # "bias_score": p["bias_score"]
        }
        rows.append(row)

    return pd.DataFrame(rows)


seasons = get_seasons()
if not seasons:
    st.error("No season data found in data/players/. Run build_db.py first.")
    st.stop()

# =========================
# SIDEBAR SEASON FILTER
# =========================
with st.sidebar:
    col1, col2, col3 = st.columns([1,2,1])
    with col2:
        logo = st.image(get_logo_path("ARS"), width=200)

st.sidebar.title("📅 Season")
selected_season = st.sidebar.selectbox(
    "Season",
    seasons,
    index=0,
    format_func=fmt_season
)

df = load_data(selected_season)

st.sidebar.title("🔍 Filter")

teams = sorted(df["team"].unique())
selected_team = st.sidebar.selectbox("Select Team", teams)
logo.image(get_logo_path(selected_team))

# =========================
# FILTER DATA
# =========================
team_df = df[df["team"] == selected_team].copy()

# =========================
# SORT OPTION
# =========================
st.sidebar.title("⚙️ Sort")

sort_column = st.sidebar.selectbox(
    "Sort by",
    ["mvp_count", "over_10_pct_matches",
     "total_votes", "total_percentage", "avg_pct" #, "consistency", "bias_score"
     ]
)

ascending = st.sidebar.checkbox("Ascending", value=False)

team_df = team_df.sort_values(by=sort_column, ascending=ascending)

# =========================
# MAIN UI
# =========================
st.title("⚽ MVP Predictor Dashboard")

st.subheader(f"📊 Season {fmt_season(selected_season)} — Team: {selected_team}")

# Highlight top player
if not team_df.empty:
    top_player = team_df.iloc[0]
    st.success(
        f"🔥 Suggested MVP: {top_player['player']} "
        f"(Total votes: {top_player['total_votes']})"
    )

# =========================
# TABLE DISPLAY
# =========================
def zebra_rows(row):
    return ['background-color: #f9f9f9' if row.name % 2 == 0 else '' for _ in row]

display_df = team_df.drop(columns=["team"])#.style.apply(zebra_rows, axis=1)
st.dataframe(
    display_df,
    use_container_width=True,
    hide_index=True
)

# =========================
# OPTIONAL: QUICK COMPARE
# =========================
st.subheader("⚖️ Compare Players")

selected_players = st.multiselect(
    "Select players to compare",
    team_df["player"].tolist()
)

if selected_players:
    compare_df = (team_df[team_df["player"].isin(selected_players)]
                  .drop(columns=["team"])
                  # .style.apply(zebra_rows, axis=1)
                  )
    st.dataframe(compare_df, use_container_width=True, hide_index=True)