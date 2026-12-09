"""MVP Predictor — Streamlit multipage entrypoint."""

import streamlit as st

import monitor_presence

dashboard_page = st.Page(
    "views/dashboard.py",
    title="Dashboard",
    icon="⚽",
    default=True,
)

vote_page = st.Page(
    "vote/app.py",
    title="Vote Tool",
    icon="🗳️",
    url_path="vote",
)

navigation = st.navigation(
    [dashboard_page, vote_page],
    position="top",
)

# Event monitors only run while at least one Vote Tool page is open.
if navigation.url_path == vote_page.url_path:
    monitor_presence.activate_current_page()
else:
    monitor_presence.deactivate_current_page()

navigation.run()
