import streamlit as st
import json
import pandas as pd
import os

LOGO_DIR = "assets"

def get_logo_path(team):
    path = os.path.join(LOGO_DIR, f"{team}.png")
    return path if os.path.exists(path) else os.path.join(LOGO_DIR, "NONE.png")

DATA_FILE = "data/players.json"

st.set_page_config(page_title="MVP Predictor", layout="wide")

# =========================
# LOAD DATA
# =========================
@st.cache_data
def load_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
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


df = load_data()

# =========================
# SIDEBAR FILTER
# =========================
with st.sidebar:
    col1, col2, col3 = st.columns([1,2,1])
    with col2:
        logo = st.image(get_logo_path("ARS"), width=200)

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

st.subheader(f"📊 Team: {selected_team}")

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