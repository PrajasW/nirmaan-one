"""Nirmaan One: the app entry point and navigation.

    uv run streamlit run app/Home.py

Pages live in app/views/. The sidebar follows reference.html: a WORKSPACE section
for day-to-day work, INSIGHTS for reports and the map, DATA for the linking engine.
Each role sees only the pages it may use.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

from common import PAGES, ROLES, role, sidebar_chrome, sidebar_footer  # noqa: E402

st.set_page_config(page_title="Nirmaan One", page_icon=":material/hub:", layout="wide",
                   initial_sidebar_state="expanded")
st.session_state["_routed"] = True
sidebar_chrome()

allowed = ROLES[role()]
sections: dict[str, list] = {}
for key, (path, title, icon, section, cap) in PAGES.items():
    if cap in allowed:
        sections.setdefault(section, []).append(
            st.Page(path, title=title, icon=icon, url_path=key, default=(key == "dashboard")))

nav = st.navigation(sections, position="sidebar")
sidebar_footer()
nav.run()
