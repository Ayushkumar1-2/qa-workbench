"""Entry point of the browser app: navigation and the storage indicator."""

import streamlit as st

from workbench.items import format_size
from workbench.store import browser_bridge, load_items

st.set_page_config(page_title="Browser app | qa-workbench", layout="centered")

# One plain list: with sections, Streamlit puts headings inside the <ul>, which screen readers cannot follow.
page = st.navigation(
    [
        st.Page("views/start.py", title="Start", default=True),
        st.Page("views/evaluate.py", title="Evaluate answers"),
        st.Page("views/compare.py", title="Compare two runs"),
        st.Page("views/dataset.py", title="Build a dataset"),
        st.Page("views/your_data.py", title="Your data"),
    ]
)
page.run()

saved = (await load_items(browser_bridge())).items  # type: ignore[top-level-await]  # stlite allows this
with st.sidebar:
    if saved:
        noun = "item" if len(saved) == 1 else "items"
        size = format_size(sum(item.size for item in saved))
        st.markdown(f":small[{len(saved)} {noun} saved in this browser ({size})]")
    else:
        st.markdown(":small[Nothing saved in this browser]")
    st.markdown(":small[Press ? for keyboard shortcuts]")
