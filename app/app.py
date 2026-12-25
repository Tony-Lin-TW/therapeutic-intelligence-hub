"""Therapeutic Intelligence Hub. Start with: streamlit run app/app.py"""

import sys
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent
for path in (HERE, HERE.parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import ui  # noqa: E402

st.set_page_config(page_title="Therapeutic Intelligence Hub", page_icon=":material/clinical_notes:", layout="wide")
ui.inject_css()

PAGES = {
    "home": st.Page("views/home.py", title="Search", icon=":material/search:", default=True),
    "disease": st.Page("views/disease.py", title="Diseases", icon=":material/clinical_notes:", url_path="disease"),
    "therapy": st.Page("views/therapy.py", title="Therapies", icon=":material/science:", url_path="therapy"),
    "updates": st.Page("views/updates.py", title="What's new", icon=":material/update:", url_path="updates"),
    "saved": st.Page("views/saved.py", title="Saved", icon=":material/bookmark:", url_path="saved"),
    "about": st.Page("views/about.py", title="About", icon=":material/info:", url_path="about"),
}
st.session_state["_pages"] = PAGES

page = st.navigation(list(PAGES.values()), position="top")
page.run()
ui.disclaimer()
