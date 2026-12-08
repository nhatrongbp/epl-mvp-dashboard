"""MVP Predictor — Streamlit multipage entrypoint."""

import streamlit as st

navigation = st.navigation(
    [
        st.Page(
            "views/dashboard.py",
            title="Dashboard",
            icon="⚽",
            default=True,
        ),
        st.Page(
            "vote/app.py",
            title="Vote Tool",
            icon="🗳️",
            url_path="vote",
        ),
    ],
    position="top",
)

navigation.run()
